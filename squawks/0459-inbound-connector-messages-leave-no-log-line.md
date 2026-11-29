# Squawk 0459: An inbound connector message leaves no log line, so a dropped message can't be diagnosed

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
Since sortie 23, a Discord or Telegram message that no agent owns is dropped silently. The server log at the default `INFO` level shows nothing for inbound traffic: a DM from an unowned peer returns with no log line, and a channel with no owner logs only at `DEBUG`. When an operator asks "why didn't my agent answer?", there is no record. Operator ruling (2026-11-29): log metadata only.

Expected: each inbound envelope that reaches `dispatch_inbound` logs one `INFO` line with its outcome. The line carries the connector id, the kind (`dm` or `channel`), the platform channel and peer ids, and one of these outcomes:
- routed to `<agent>`
- not mentioned (no reply)
- `/new`
- paired to `<agent>`
- dropped: no owner

The line never contains the message text, the sender's name or username, or a pairing code.

Scope gate: log lines in `the_one/connectors/inbound.py` only. A change to routing, admission, the log configuration or any other module means escalating.

## Evidence
- `the_one/connectors/inbound.py::dispatch_inbound`, at the comment `# A stranger or an unowned peer: silence, EXCEPT a correct live pairing code.`: returns with no log line.
- The same function, at `logger.debug("dispatch_inbound: connector %s channel %s is not switched on for an agent", ...)`: logged at DEBUG only.
- `the_one/config.py`: `log_level: str = "INFO"`.

## Corrective Action
`the_one/connectors/inbound.py`: a new `_log_outcome` helper logs one `INFO` line per envelope that reaches the routing stage of `dispatch_inbound`, with `%`-style args and metadata only:
`connector inbound: connector=<id> kind=<dm|channel> channel=<id> peer=<id> outcome=<outcome>`.
Outcomes: `routed to <agent>` (after `should_reply` passes), `not mentioned (no reply)`, `/new`, `paired to <agent>` (`(no agent)` for a code made without one), `dropped: no owner` (an unowned or unknown DM peer including a wrong pairing code, and an unowned channel). The unowned-channel `logger.debug` became this line. The text, `peer_name`, `peer_username` and pairing codes are never logged. Later failures keep their existing `logger.exception` lines. Routing, admission, return values and log configuration are unchanged. `the_one/connectors/README.md` states the line. Tests in `tests/test_connectors_inbound.py`: one parametrised test over six outcomes, a paired test, and a privacy test over every level of `the_one.connectors`.

## Verification
- `scripts/run-tests.sh tests/test_connectors_inbound.py tests/test_inbound_session_updated.py -x --timeout 60`: 82 passed.
- Falsified by editing: logging at `DEBUG` failed all 8 new cases; appending `envelope.text` to the stranger-DM outcome failed the stranger case and the privacy test. Fix restored.
- `THE_ONE_TEST_NETNS=1 make test-unit`: 12582 passed, 15 skipped (the expected skip count).
- `ruff check` and `ruff format --check` on the touched Python files: clean.

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet), diff-scoped review. It found:
- every return in `dispatch_inbound` logs exactly one outcome line;
- the logged ids are numeric on Telegram and snowflakes on Discord, so they carry no text or names, and the pairing code never reaches the log helper;
- routing and admission are unchanged.

It re-ran `tests/test_connectors_inbound.py` (70 passed). One non-blocking note: `/new` logs after `_handle_new` returns, so a raise there writes no outcome line, though the existing exception handling covers it.
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/0459-inbound-connector-log-line`)
