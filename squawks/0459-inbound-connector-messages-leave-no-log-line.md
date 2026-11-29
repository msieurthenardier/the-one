# Squawk 0459: An inbound connector message leaves no log line, so a dropped message can't be diagnosed

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-11-29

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

## Verification

## Sign-Off
