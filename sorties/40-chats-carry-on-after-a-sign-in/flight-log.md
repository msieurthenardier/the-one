# Flight Log: Chats carry on after a sign-in

**Sortie**: [flight.md](flight.md)

## Leg Progress

### Leg 01, the-resume-is-a-turn (Developer, 2026-12-29)

**Design check**: no high-severity finding. Smaller points, settled by the Developer:
1. A `done` with `wait_ended` would be dropped by the client's frame gate while a re-join is in flight. The frame carries `session_id` and `socket.js` takes it above the gate.
2. The claim's release callback is added before `_register_turn_task`; added after, its `wake_recheck` would see the claim and lose the sub-agent wake.
3. Stop never saves before a re-sync (it would write over connector messages), also for a chat that only waits.
4. The Sign in card stayed in the DOM after a Stop; `cancelled` now removes it.
5. A failed resume (model load included) also clears the deferral and answers the open calls.
6. If another turn paused again before the resume got the lock, nothing is sent: that pause has its card.
7. Stop on a paused turn that is still finishing (its save, after the card is out) sent nothing and left the card: DD5 did not cover it, and the new browser test hit it. `stop_chat` now ends the wait once the cancelled tasks are gone, and sends `cancelled` if they did not. Added to AC3 by a unit test.
8. Accepted: a second Stop during the stop-save could interrupt it (as in an ordinary turn); a stale second sign-in flow finishing after a successful resume would draw the wait-ended line (other flows for the key are cancelled, so practically unreachable).
9. Until leg 02, a join of a waiting chat rebuilds the agent, so a sign-in after a reload draws the wait-ended line.

**Verification** (unit: `tests/test_resume_is_a_turn.py`, 24 cases; browser: `tests/browser/test_flow_chat_sign_in_resume.py`, 3 tests, `chats` lane):
- AC1: two sign-ins one resume; registered before it runs; second pause claimed; reaper skips it.
- AC2: web message and a stand-in connector turn (lock plus row rewrite) during the resume.
- AC3: not started, lock, before, during, save, waiting; pausing turn still saving; no write over a connector turn; nothing after `done`.
- AC4: connector turn before, holding the lock, web message; nothing while another turn runs. AC5: rename.
- AC6: failed resume, failed model load, reset in the gap. AC9: card not replayed for a claimed pause, replayed for a new one.
- AC7: browser test 1 (a window watching from before the pause, and one that joins during the resume). Stop: browser test 2.
- AC8: browser test 3, with a real connector turn holding the chat while the sign-in finishes.
- AC10: connector tagging and live frame visibility. AC11: save before `done`, `thinking`; `cut_off` and `step_limit` before `done` by `test_cut_off_notice.py` and `test_step_limit_web.py`.
- AC12: `_turn_running` removed; `test_join_during_resume.py` passes (docstring updated). AC13: `agents.md`, testid registry, `_subagents_wake.py`, `record_resume`; by reading, no test.

**Falsification**: the 24 unit cases were each seen to fail under a targeted mutation, run on a copy of the tree in the session scratchpad (claim refusal, claim by chat id, no lock, not registered, Stop only cancels, no tail end, no stop branch, stop saves unsynced, no answered mark, no overtaken check, re-sync always overtaken, no wait-ended frame, frame while busy, no failure close, model load outside, no done after failure, no done when cleared, card rules (two), tag from reply, done before save, no thinking). Browser: without the `turn_resumed` branch (test 1), without the card clear on `cancelled` (test 2), without the `wait_ended` branch and without the line after the re-join (test 3); those records are tagged infra. The unit tests were written before the server code but first run after it.

**Contract changes to existing tests**: stub agents in `test_last_usage_persistence.py`, `test_ws_storage_edge_shim_visibility.py`, `test_self_configuration_write.py` gained `max_iterations` and `stopped_at_step_limit` (without them the resume raised `AttributeError` inside its `try` and the tests still passed, the squawk 0569 pattern); `_Paused` in `test_mcp_oauth_chat_sign_in_completion.py` gained `db_fingerprint` and `history`, and two frame lists now include `turn_resumed`; `test_cut_off_notice.py`'s resume `cut_off` on a connector chat now carries `visibility: operator` (test renamed). The OAuth stub gained `mcp_gate_methods`.

**Before the gate**: the unit files touching sign-in, pause, resume, cancel or join with the UI and size guards, 2246 passed; the browser files doing the same, three runs at once, 309 + 385 + 277 passed.

**Gate**: `make gate`, passed, exit 0 (label agent:developer). Unit tier 15276 passed, 17 skipped. `PARALLEL_RESULT rc=0 total=147s lanes=3 engines=chromium failed=-`. Load 24.3 before, 31.0 after (other projects' processes were running on the host). Tree fingerprint `def813b6d84a822daa33a17c9f826db595ab0ca64b72f5a02c073351e0df6d4c` before and after. A first run was stopped within seconds to fix one stale `_turn_running` mention in `agents.md`.
- `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 3, ranked 70)`
- `standard gate: left out: ranked 219 file(s) not reached of 270`
- `standard gate: engines: chromium`
- `standard gate: query: A chat that resumes after a sign-in is now a locked, registered turn with Stop, turn_resumed and wait_ended frames and Sign in card changes, which could break resume, cancel, join, live rendering, held messages or connector chat visibility.`
- `standard gate: ranked: doodlebug 0.7.0 (fused), 270 files ranked, 0 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 27, edited 3, ranked 70); nothing more to run`

**Files**: new `interfaces/web/_resume.py`, the two test files; changed `app.py` (3974 lines), `mcp_oauth_flow.py`, `_subagents_wake.py`, `db/_read_state.py`, `db/codec.py`, chat `instance.js`, `session-flow.js`, `socket.js`, `transcript.js`, `turn-frames.js`, `turn-work.js`, `agents.md`, `docs/ui-testid-registry.md`, squawk 0565, the tests above.

## Decisions

### Flight Director Notes
- 2026-12-29: planned from the five neighbours in squawk 0568 and squawk 0565. One outcome and one cluster of decisions (how a resume counts as a turn), so a sortie. No active mission or sortie overlaps.
- 2026-12-29: the operator agreed the charter and asked for the work to be taken through to v1.7.4. That is taken as approval for the design, the merge and the release. A new product choice still goes to the operator.
- 2026-12-29, Architect (Opus), cycle 1: approve with changes. All three high and all seven medium issues taken, and the low ones. Main changes: the wait is kept only for joins, not routines or REST; Stop ends a wait; the overtaken-wait line rides on `done`, so a re-join cannot wipe it; claims are compared by identity.
- Flight Director's own decision from M4: Stop on a chat that only waits ends the wait. Today it is shown and does nothing. The charter's constraint on sending a message was imprecise and is corrected; the operator is told.
- No second Architect cycle: the changes are the reviewer's own fixes or follow from them, and the Developer checks the design against the code before building.
- Two legs and one cluster of decisions: still a sortie. Both legs are high risk.

## Deviations

## Anomalies
