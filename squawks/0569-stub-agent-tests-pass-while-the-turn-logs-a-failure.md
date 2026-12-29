# Squawk 0569: Some stub-agent tests pass while the turn logs a failure

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-28

## Report
Several web-turn and resume tests use a stub agent that lacks `stopped_at_step_limit`. The turn code reads it inside a broad `except`, so the test takes the failure path, logs an error, and still passes on work done after the `except`. These tests cannot see a break in the code the failure skips. The app itself is not affected: the real `Agent` has the attribute.

## Evidence
- `the_one/interfaces/web/app.py::_process_and_broadcast` reads `session.agent.stopped_at_step_limit`, then logs "Agent step failed for session"; `_resume_paused_session` does the same and logs "Resume after auth failed for session".
- No mention of the attribute in `tests/test_self_configuration_write.py`, `test_last_usage_persistence.py`, `test_last_usage_round_trip.py`, `test_ws_storage_edge_shim_visibility.py` or `test_tool_result_truncation_alignment.py`.
- Traced in the code by the sortie 39 debrief, not run. It is why that sortie's first gate failed.
- Sortie 40 gave the attribute to the stubs in `test_self_configuration_write.py`, `test_last_usage_persistence.py` and `test_ws_storage_edge_shim_visibility.py`: they had been passing on the failure path. The other two files and the shared guard remain.
- Do this before squawk 0570, which changes the code these tests skip.

## Corrective Action

## Verification
The stubs carry what the turn code reads. A shared guard fails a test that logs either line, unless the test says it expects the failure. The guard is seen to fail on today's stubs first.
