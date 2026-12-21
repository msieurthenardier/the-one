# Squawk 0523: Stop all's `stopped` count includes a run that was already finishing

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-20
**Completed**: 2026-12-20

## Report
`POST /api/chat/sessions/{id}/subagents/stop` returns `{"stopped": N}`, where N is the number of live runs snapshotted before the stop. Flight 2's race fix leaves a run that was already finishing with its own ending (it is not stopped). The count still includes that run, so N can be one too high. No UI shows the number today. Found by Mission 41 Flight 2's code Reviewer (non-blocking note 2).

## Evidence
- `the_one/subagents/manager.py` `stop_chat`: `runs = [...]; await self._stop(...); return len(runs)`.
- `the_one/interfaces/web/subagents_api.py` (about lines 239-240): `stopped = await get_manager().stop_chat(...)`, returned as `{"stopped": stopped}`.
- The race fix: `_begin_stop` returns early for a run whose `finishing` is set.

## Corrective Action
Mission 41 Flight 3 leg 1. `_begin_stop` returns whether it gave the run its stop state (False for a finishing run and for one already stopping); `_begin` returns `(tail, count)`; `_stop`, `stop_chat` and `stop_agent` return that count.

Suggested (original): count only the runs the stop path actually gave a stop state (those `_begin_stop` did not skip), and return that. `stop_agent`'s count has the same shape; fix it the same way if it shares the code. If that needs more than the manager's stop path, escalate.

## Verification
Done: `tests/test_subagents_live_api.py::test_stop_all_counts_only_what_it_stopped` (one finishing, one running: `{"stopped": 1}`, the finishing run keeps `done`), `tests/test_subagents_background.py::test_stop_chat_counts_only_the_runs_it_stopped` and `test_a_run_already_stopping_is_not_counted_again`. Falsified. Planned: `tests/test_subagents_live_api.py` gains a case: with one run finishing and one running, Stop all returns `{"stopped": 1}`, and the finishing run keeps its own ending.

## Sign-Off
*(written at completion)*
**Reviewer**: Mission 41 Flight 3 flight Reviewer (Sonnet, security-sensitive tier), 2026-12-20
**Verdict**: confirmed
**Commit**: the Mission 41 Flight 3 flight commit (`flight/3: Sub-agents left running`) on `flight/03-sub-agents-left-running`; its sha is recorded in the flight log
