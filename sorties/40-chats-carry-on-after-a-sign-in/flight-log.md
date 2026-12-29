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

### Leg 01 review, cycle 1 (fixed in leg 02's pass)

1. **Blocking: a second Stop interrupted the first.** Confirmed by failing tests (no `cancelled`, chat left busy, finished work lost). The Stop handling now runs as its own task (`_resume._uninterrupted`, kept in `_inflight_resume_tasks`); the resume task keeps the chat's lock until it ends, then re-raises. The ordinary turn and `_cancel_session_tasks` are unchanged (squawk 0570). The same double Stop was checked for a task waiting for the lock, `_end_wait_after` and a chat that only waits. Also found: two Stops on the pausing turn's tail made two pending enders, and the first, holding the replaced token, would send a second `cancelled`; one ender per wait now collects the tokens (`_ending`). Accepted: a resume task that has not started yet is answered once per `cancel` frame by `_cancel_session_tasks`, as before. This replaces point 8's first half.
2. **Tagging on Stop.** `close_pause` takes the turn's start, captured before the resume, so a `continue` result of an earlier iteration is operator-only. The failure path already tagged correctly (`settle` tags from `turn_start`); both are now tested.
3. **`cancelled` behind the lock.** A chat that only waits is answered at once and saved in the background; `_end_wait_after` now also sends before it takes the lock.
4. **"Resuming…".** The line is removed on `turn_resumed`, `wait_ended` and `cancelled` (so it is gone before any `done`); `wait_ended` checks `data.session_id` as `turn_resumed` does. New browser test (another writer changes the row, no window told).
5. **Test gaps.** Added: Stop with a web message right behind it. The "no unanswered call" assertion now holds for the lock case too, so the exemption is gone.

### Leg 02, the-wait-survives-a-join (Developer, 2026-12-29)

**Design check**: no high-severity finding. Settled by the Developer:
1. A turn can finish and pause while the join reads the row, so what the chat waits on is read before the row (`seen`); a pause newer than that keeps the cached session, both before the factory and after it.
2. The joined history is built from the agent's messages with only the sign-in placeholders dropped, looked for after the calling message (call ids repeat across turns). The calls still waiting are not "repaired", which would show two results after the resume.
3. "Overtaken" is the re-sync's own test: the row's messages under the title this session saved them with. So a rename (chat or agent) keeps the wait, and the join takes the row's names.
4. The reaper's limit for a waiting chat is 24 hours, or the configured TTL when that is longer. After it, a late sign-in draws the wait-ended line (accepted).
5. A proposal, the wake scheduler, the routine host and REST keep the old lookup (`keep_wait` defaults to False).

**Verification** (unit: `tests/test_wait_survives_a_join.py`, 11 cases; browser: the same file as leg 01, three new cases of `test_opening_a_waiting_chat_again_keeps_the_wait`):
- AC1, AC2, AC3: two windows join, then sign in: same agent, deferred calls, no factory call; thinking and three calls in history with one result (no placeholder); stored and joined results one per call. AC1 also through `start_session`. Steps left and loaded tools live on the agent object that is kept; not asserted separately.
- AC4: changed row rebuilds with no card, then `wait_ended`; rename of chat and agent keeps the wait.
- AC4b: routine host and REST rebuild. AC5: pause during the row read and during the factory.
- AC6: join after a resume, and after a new message, rebuilds. AC7: 2000 s, 23 h, 25 h. AC8: delete, then a sign-in calls no model.
- AC9: browser reload, chat switch (New chat, then back) and second window, then sign in: one reply, one tool call with one result, no card, no wait-ended line.
- AC10: `agents.md` (join, reaper, Stop, re-sync known edge); by reading, no test.

**Falsification**: 6 of the new unit cases failed before the server code; the rest, and each rule, were seen to fail under a mutation on a scratch copy (join or `start_session` without `keep_wait`, every lookup keeping, stale row used, no check after the factory, rename ending the wait, changed row kept, history with the placeholder or not redrawn, wait kept after it ended, no long limit, never reaped, delete without eviction). Browser: without `keep_wait` on `join` the three cases fail. Review fixes: without the separate task, one ender per Stop, `cancelled` behind the lock, tagging from the last call, and (browser) without dropping "Resuming…". Deliberate failures are tagged infra.

**Contract changes to existing tests**: `test_join_during_resume.py`: the resume-starts-while-building case now uses a lookup that does not keep the wait (a join of a waiting chat builds nothing), and the rebinding case joins with `keep_wait=True`. Lookup stubs in `test_ws_start_session.py` and `test_subagents_wiring_sites.py` accept the new argument. `_Paused` in `test_mcp_oauth_chat_sign_in_completion.py` gained `agent.messages`, which the resume now reads.

**Before the gate**: the 84 unit files touching these paths, 2270 passed; the 46 browser files, three runs at once, 385 + 309 passed, and 280 passed with one failure, `test_a_restored_count_is_never_zeroed_by_a_zero_maximum` (the chat's own context-window fetch overwrote the injected maximum under load; passes alone; tagged flaky).

**Gate** (covers leg 01's review fixes and leg 02): `make gate`, passed, exit 0 (label agent:developer). Unit tier 15300 passed, 17 skipped. `PARALLEL_RESULT rc=0 total=88s lanes=3 engines=chromium failed=-`. Load 6.18 before, 8.58 after. Tree fingerprint `2d51b911654790957dc20fea0476dbec998f7b36450994c24706268eb35e0cc4` before and after.
- `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 3, ranked 70)`
- `standard gate: left out: ranked 219 file(s) not reached of 270`
- `standard gate: engines: chromium`
- `standard gate: query: A join now keeps a chat waiting for a sign-in instead of rebuilding its agent, the reaper keeps it a day, and Stop during a sign-in resume survives a second Stop, which could break chat join, history replay, resume, cancel, reaping or the sign-in card.`
- `standard gate: ranked: doodlebug 0.7.0 (fused), 270 files ranked, 0 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 27, edited 3, ranked 70); nothing more to run`

**Files**: new `tests/test_wait_survives_a_join.py`; changed `app.py` (3992 lines), `_resume.py`, chat `sign-in.js` and `turn-frames.js`, `agents.md`, `test_resume_is_a_turn.py`, `test_join_during_resume.py`, the leg 01 browser file and the three stub tests above.

### Review fixes after leg 02, and v1.7.4 prep (Developer, 2026-12-29)

- A Stop from another window moves focus from the removed Sign in card to the composer (`signIn.removeCard`, shared with `auth_resolved`).
- "Resuming…" stays until the resumed turn's first output or end (tool result, text, thinking, call, `done`, `cancelled`, system error, `auth_required`); no new live region.
- The wait-ended line is drawn only when no further re-join will redraw the log: `!again`, and also not while the reply answers a `session_updated` re-join with a turn still running (that one re-joins again when the turn ends).
- The delete test's empty assertion is gone.
- Browser: both new assertions seen to fail (the line: before the fix; focus: with the focus line removed). Failing records are tagged infra.
- `__version__` 1.7.4 and `docs/releases/v1.7.4.md`. The notes say **Stop** ends a wait only where the button shows (the sending window, until it reopens the chat): a window that opens a waiting chat has no Stop button.
- Checks: ruff and format clean; the 29 unit files for version, release notes, chat JS, UI and size guards, 1096 passed; the 35 browser files that touch the sign-in card, Stop or cancel, 848 passed. No standard gate; the release gate runs on the final commit.

### Release gate on 72e5413b: not passed, and three fixes (Developer, 2026-12-29)

`make gate-release`, exit 2, 47 min 4 s, load 5.88 before and 5.07 after (12.24 on the 15-minute figure). Unit 15301 passed, 17 skipped. `PARALLEL_RESULT rc=1 total=2499s lanes=27 engines=chromium,webkit failed=routing,agents`. Browser 5794: 5785 passed, 7 skipped, 1 failed, 1 error. HEAD and tree unchanged apart from doodlebug records.
- `test_store.py::test_invalidate_during_flight_does_not_cache_stale_response[chromium]`, tagged **flaky**: `page.wait_for_function("() => true")` does not wait for the route handler, so `held` could still be empty (the squawk 0171 pattern in a sibling test). Passed alone; `store.js` unchanged.
- `test_flow_agents_root_heading.py::test_start_pages_do_not_overflow_at_1024[chromium]`, tagged **infra**: setup only, `seed_mock_agent`'s 5 s `POST /api/agents` timed out with three lanes running. Passed alone.

Fixes before the next run:
- The store test polls for the captured request; 20 runs alone, 20 passed. The file had no other use of the no-op wait.
- `tests/browser/seeders.py`: every setup call that had 5 or 10 s now has `SEED_TIMEOUT` (30 s). No asserted timeout touched.
- Lost wait-ended line (accessibility re-check): a system error that ends the turn ran `clearLiveRefresh`, which dropped the owed line before the re-join that should draw it. `handleSystem` now keeps it for that re-join, or draws it at once when none follows (not reachable today, so untested). The `cancelled` branch does not clear it: nothing to change. New browser test with scripted frames; seen to fail first (no line), records tagged infra.
- Checks: ruff and format clean; the sign-in file and `test_store.py`, 29 passed; 23 unit files (chat JS, UI, size, navigation and release guards), 912 passed; `test_flow_agents_root_heading.py` (unchanged, uses the seeder), 13 passed.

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
