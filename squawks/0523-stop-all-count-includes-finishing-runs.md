# Squawk 0523: Stop all's `stopped` count includes a run that was already finishing

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-20
**Completed**: —

## Report
`POST /api/chat/sessions/{id}/subagents/stop` returns `{"stopped": N}`, where N is the number of live runs snapshotted before the stop. Flight 2's race fix leaves a run that was already finishing with its own ending (it is not stopped). The count still includes that run, so N can be one too high. No UI shows the number today. Found by Mission 41 Flight 2's code Reviewer (non-blocking note 2).

## Evidence
- `the_one/subagents/manager.py` `stop_chat`: `runs = [...]; await self._stop(...); return len(runs)`.
- `the_one/interfaces/web/subagents_api.py` (about lines 239-240): `stopped = await get_manager().stop_chat(...)`, returned as `{"stopped": stopped}`.
- The race fix: `_begin_stop` returns early for a run whose `finishing` is set.

## Corrective Action
*(written at completion)*

Suggested: count only the runs the stop path actually gave a stop state (those `_begin_stop` did not skip), and return that. `stop_agent`'s count has the same shape; fix it the same way if it shares the code. If that needs more than the manager's stop path, escalate.

## Verification
`tests/test_subagents_live_api.py` gains a case: with one run finishing and one running, Stop all returns `{"stopped": 1}`, and the finishing run keeps its own ending.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
