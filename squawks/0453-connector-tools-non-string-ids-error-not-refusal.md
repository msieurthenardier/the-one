# Squawk 0453: Connector tools give an API or sqlite error for a non-string channel or thread id

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
When a model passes `channel_id` or `thread_id` as a number, or another non-string, to the connector send or history tools, the call fails with an API or sqlite error instead of a clean refusal. Authorization is not bypassed. The model just gets an unhelpful error and may retry blindly. Expected: the tools coerce a number to a string, or refuse other types with a plain message, before the authorization lookup. The sortie 23 flight review accepted this as non-blocking. Scope gate: the fix is type validation at the tool boundary only. If it needs any change to `authorized_agent_for`'s rules, escalate.

## Evidence
- `sorties/23-connectors-per-agent/flight-log.md` — flight review, "Accepted non-blocking".
- `the_one/tools/connector_send.py`, `the_one/tools/connector_history.py` — argument handling ahead of `authorized_agent_for` (`the_one/connectors/delivery.py`).
- Verify with a unit test per tool: `channel_id=12345` (an int) gets a clean refusal or a coerced send, and never raises.

## Corrective Action
New `coerce_target_id` in `the_one/tools/connector_send.py`: a string passes, an int becomes its decimal string, absent or empty is none, and a bool, float, list or dict is refused with `[error] target.<field> must be a string`. Applied to `channel_id`, `peer_id` and `thread_id` in the send tool and to `channel_id` and `peer_id` in `connector_history.py`, before `authorized_agent_for`. `connector_lookup.py` takes no ids (only `query` and `connector_id`, both already type-checked). `authorized_agent_for`, descriptions and schemas are untouched.

## Verification
- Tests in `tests/test_connector_send_tool.py` and `tests/test_connector_history_tool.py`: int coerced and authorized like its string (owner allowed, other agent refused), and bool, float, list, dict refused cleanly per id field.
- Falsified: yes for the refusal tests (17 failures with the helper reduced to the old `or None`, including the repository test). The int-coercion tests failed only on the send tool; for history, sqlite already coerced the int, so that test is a regression guard.
- Targeted run 286 passed; `THE_ONE_TEST_NETNS=1 make test-unit`: 12573 passed, 15 skipped (includes module-size test and prompt pins); ruff check and format clean.

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet tier: sits beside connector authorization), one batch review of the 2026-11-29 turnaround (0449-0458). Confirmed:
- every model-supplied id is coerced before `authorized_agent_for`;
- `bool` is refused;
- an int is authorized exactly like its string;
- `authorized_agent_for`, the descriptions and the schemas are unchanged (prompt pins green).

Noted, not acted on: the int `0` now becomes `"0"` rather than none. It is harmless, because it simply fails authorization.
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
