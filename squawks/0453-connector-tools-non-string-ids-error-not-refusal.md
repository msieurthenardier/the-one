# Squawk 0453: Connector tools give an API or sqlite error for a non-string channel or thread id

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
When a model passes `channel_id` or `thread_id` as a number, or another non-string, to the connector send or history tools, the call fails with an API or sqlite error instead of a clean refusal. Authorization is not bypassed. The model just gets an unhelpful error and may retry blindly. Expected: the tools coerce a number to a string, or refuse other types with a plain message, before the authorization lookup. The sortie 23 flight review accepted this as non-blocking. Scope gate: the fix is type validation at the tool boundary only. If it needs any change to `authorized_agent_for`'s rules, escalate.

## Evidence
- `sorties/23-connectors-per-agent/flight-log.md` — flight review, "Accepted non-blocking".
- `the_one/tools/connector_send.py`, `the_one/tools/connector_history.py` — argument handling ahead of `authorized_agent_for` (`the_one/connectors/delivery.py`).
- Verify with a unit test per tool: `channel_id=12345` (an int) gets a clean refusal or a coerced send, and never raises.

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:
