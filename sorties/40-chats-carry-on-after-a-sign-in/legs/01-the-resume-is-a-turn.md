# Leg: the-resume-is-a-turn

**Status**: landed
**Flight**: [Chats carry on after a sign-in](../flight.md)

## Objective
A chat that carries on after a sign-in runs under the chat's lock as an ordinary turn: it shows as working, Stop ends it, other messages wait, and it settles in the ordinary order.

## Context
Flight DD1, DD2, DD4 and DD5 are the design. `_spawn_message_processing`, `_locked_message_processing` and the end of `_process_and_broadcast` are the pattern to follow. Risk: high (turn lifecycle). The Developer checks this design against the code first and stops only for a high-severity finding.

## Acceptance Criteria
- [x] AC1: The resume task is in `_session_inflight` from the moment it is scheduled and holds the chat's lock while it runs. Two sign-ins that finish together start one resume. A second pause can be claimed while the first resume is still finishing.
- [x] AC2: A web message sent during the resume starts after it, and the stored history has one result per call, in order. The same holds for a connector turn.
- [x] AC3: Stop sends exactly one `cancelled` in each case: task not started, waiting for the lock, before `resume_after_auth`, during it, during the save, and on a chat that only waits. Afterwards `_deferred_tool_calls is None`, no call is unanswered, finished work is kept, and a join shows no card.
- [x] AC4: An overtaken wait never runs the paused call. With the chat idle it sends one `done` with `wait_ended`; with another turn running it sends nothing. Cases: a connector turn before the sign-in finishes, a connector turn that holds the lock when it finishes, and a web message. The later messages are kept and the next message works.
- [x] AC5: A rename during the wait does not end it.
- [x] AC6: After `turn_resumed`, `done`, `cancelled` or `auth_required` always follows: on a failure, and when `/reset` lands in the gap.
- [x] AC7: In the browser, after `turn_resumed` the chat shows Stop and the working group, a typed message is held and sent after `done`, and a window that joins during the resume shows the same.
- [x] AC8: In the browser, `wait_ended` draws the DD2 line, it is still there after the re-join that a connector turn causes, and a held message is sent, not discarded.
- [x] AC9: The Sign in card is not replayed for a claimed pause (a join while the model loads), and is replayed for a new pause in the same resume.
- [x] AC10: In a connector chat, every message the resume adds is stored with the right visibility: the first result is operator-only, and a deferred `send_to_platform_channel` that succeeds is not. The live frames carry the same value (squawk 0565).
- [x] AC11: The settle order is DD5's. The save lands before `done`. `_broadcast_one` sends `thinking`.
- [x] AC12: `_turn_running` is gone and squawk 0568's three tests pass (their docstring is updated). The reaper skips a resume that is scheduled but has no lock yet.
- [x] AC13: The documents in the flight's "Contracts that change on purpose" are true for this leg, `_subagents_wake.py`'s annotation and `record_resume`'s docstring included.

## Verification Steps
- Unit tests go through the real `_schedule_resume`, `track_turn`, `Agent` and database (`tests/test_join_during_resume.py` has the rig). Stubs only where a stub proves something the real parts cannot.
- Browser tests through a real server and the stub sign-in service; `tests/browser/test_flow_chat_start_flow.py` and `tests/test_mcp_oauth_chat_sign_in_completion.py` show the two halves. The stub connector gives the connector turn.
- Each new test is seen to fail once.
- `make gate` closes the leg.

## Edge Cases
- The resume waits for a connector turn that holds the lock: the re-sync comes after the lock is taken, never before.
- The save at the pause failed: the fingerprint and the row are both old and equal, so the wait goes on.
- `/reset`, a delete or an eviction during the wait or the resume.
- A message already queued on the server when a resume pauses again: it runs and abandons the second wait, as for any turn.

## Files Affected
- `the_one/interfaces/web/_resume.py` (new), `app.py` (ceiling 4115, not raised), `mcp_oauth_flow.py`, `_subagents_wake.py`, `the_one/db/_read_state.py` (docstring)
- `static/js/areas/chat/turn-frames.js`, `socket.js`, and `sign-in.js` if needed
- `the_one/agents.md`, squawk 0565
- Tests: a new unit file and a new browser file, plus the existing tests whose contract changes
