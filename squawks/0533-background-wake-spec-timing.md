# Squawk 0533: The background-wake behavior spec does not name the timing each step needs

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-21
**Completed**: —

## Report
`tests/behavior/subagents-background-wake.md` uses one placeholder model for paths that need different timing. With the 120 s check-in, a sub-agent model slower than the check-in sends the run down the check-in path, and step 6 then has no "Sub-agent returned" line to judge. In its first run, steps 2 to 6 had to be rerun with a task sized to about 30 s. The spec also misses three outcomes and judgements the run met:
- the agent stopping its run in the check-in turn (`stopped_by_agent`);
- step 9 judged from the status text, because the dock hides once every run ends;
- the `continue` call after the reply.

Found by the run's Validator (closing notes) and the Mission 41 Flight 3 debrief.

## Evidence
- The run log `tests/behavior/subagents-background-wake/runs/2026-12-21-14-04-12.md`, Orchestrator Notes and the Validator's closing summary, notes 1 to 8.

## Corrective Action
*(written at completion)*

Suggested edits to the spec only:
- Name the fast model with a sized task (about 30 s) for steps 2 and 7, and the slow model for step 8 and for step 9's click window.
- Add `stopped_by_agent` to steps 8 and 10.
- In step 5, describe the check-in path.
- In step 9, say it is judged from the status text and that its 10 s window starts at the click.
- Note the `continue` call in step 2.
- In step 1, say the window may open on a restored chat.
- Under Out of Scope, name the mock-backed browser tests as the coverage for a return during the answer (`test_flow_chats_subagents_background.py::test_a_return_during_the_turn_continues_it_and_the_held_message_waits`) and the merged line (`test_flow_chats_subagents_wake_frames.py`).

## Verification
A reviewer reads the spec against the run log's notes; the next run of the spec needs no placeholder resolved by the Orchestrator.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
