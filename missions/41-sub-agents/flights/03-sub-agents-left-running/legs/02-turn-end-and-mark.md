# Leg: turn-end-and-mark

**Status**: completed
**Flight**: [Sub-agents left running](../flight.md)

## Objective

The turn-end protocol and the wake message's mark, with nothing waking yet. A web turn the app runs under the chat lock becomes a *hold*: at its end, if its last call was clean and nothing cancelled or failed it, the sub-agents it started that are still running are left running (background); otherwise they are stopped as today. The REST path, the sign-in resume, routine and proposal turns keep stopping them. `start_subagent` files a hold's runs under one dock record. The `subagent_wake` mark exists on `Message`, round-trips through the codec and the replay, is left out of the chat search, and makes a turn untrusted from its first message, the current turn included. The Chats list payloads say how many sub-agents a chat has running.

## Context

- Flight decisions this leg implements: **DD1** (the hold, `current_hold`, the per-call clean flag, the unchanged `finally`, `end_hold`), **DD2**'s "the record's key becomes the hold" (`TurnContext.turn_key`), **DD9** (the mark, codec, replay, taint, GleepGlorp's reader, the search skip), **DD10**'s list field (server side only), and the `agents.md` part of **DD13** for these pieces. Read them in the flight spec.
- **Moved to leg 3 (Flight Director, at this leg's design):** DD1's release hook in `sessions/_locks.py` and the two done-callbacks. They exist only to trigger the scheduler's re-check, which leg 3 builds; adding them here would add hooks with nothing behind them. Recorded in the flight log.
- Not in this leg: the scheduler, wake turns, continuations, `done` with `continues`, the check-in, the cap (leg 3); anything under `static/`, including `instance-render.js::toSessionSummary` (leg 4); tool descriptions (leg 5).
- After this leg, a clean web reply leaves running sub-agents running and nothing wakes the agent; the agent can still collect them with `wait_for_subagents(ids=[...])` in a later turn, and the dock lists them with `background: true` (leg 1). `start_subagent`'s description still says they are stopped until leg 5; the flight is released as a whole.
- Leg 1's outputs this leg uses: `SubagentManager.leave_running`, `live_count`, the agent-off mark (a switched-off agent's hold runs are stopped by `leave_running`).
- Flight 1 and 2 rules that bind here: the call's `finally` is synchronous and ends with `subagents_wiring.end_turn(turn_ctx)` (pinned); no manager call inside a `write_transaction`; `the_one/subagents/` imports nothing from `interfaces/`; `agent/core.py` is not changed.

## Inputs

- Leg 1 landed (uncommitted on the branch): `leave_running`, `background_ids`, `live_count`, `set_agent_off`, the wake hook, the claim.
- `interfaces/web/app.py` and `api.py` ceilings as leg 1 left them.

## Outputs

- `the_one/interfaces/web/_subagents_wake.py` (new): `Hold` and `current_hold`.
- `the_one/interfaces/web/_subagents_wiring.py`: `end_turn` reads the hold; `end_hold`; `subagents_running(session_id)`.
- `the_one/interfaces/web/app.py`: `_locked_message_processing` (the hold), `_process_and_broadcast` (the clean flag, `turn_key`, `untrusted_sources`, the wake mark on the user event and in `_bind_turn_user_marks`), `_session_to_list_payload`, `_build_session_joined_ok`.
- `the_one/interfaces/web/api.py`: `_session_summary`.
- `the_one/agent/_context.py`: `TurnContext.turn_key`, `TurnContext.untrusted_sources`.
- `the_one/subagents/tools.py`: `turn_key=`.
- `the_one/llm/base.py`, `the_one/db/codec.py`: `Message.subagent_wake`.
- `the_one/agent/taint.py`, `the_one/gleepglorp/outside.py`, `the_one/db/_chat_search.py`.
- `the_one/agents.md`.
- Tests (below).

## Acceptance Criteria

**The hold (DD1)**
- [ ] `_subagents_wake.py` defines `Hold` (a small dataclass: `session_id`, `source`, `run_ids: list[str]`, `last_clean: bool = False`, `failed: bool = False`, `closed: bool = False`) and a module ContextVar `current_hold: ContextVar[Hold | None]` (default `None`), with a helper `live_hold(session_id) -> Hold | None` returning the current hold only when it is set, not `closed` and for that chat. The module imports neither `app` nor `api`.
- [ ] `_locked_message_processing`, inside `track_turn`, creates `Hold(session.id, source)` and sets `current_hold` as its first statements (before `turn.ran = True`). Everything after that in the body — `turn.ran`, `turn_info["started"]`, the resync, the GleepGlorp block, the `current_chat_session_id` token and the existing `try / except CancelledError / except Exception / finally` — sits inside a new **outer** `try / except BaseException / finally` that encloses the existing structure (an `except BaseException` beside the existing handlers would never see their re-raise). The outer `except BaseException` sets `hold.failed = True` and re-raises (it catches a cancel's re-raise and anything raised past the inner handlers, e.g. from the GleepGlorp branch's `get_connection()` or from `_process_and_broadcast`'s save, `apply_pending_revision` or `done` section). The existing inner `except Exception` (which logs and sends "An error occurred…") also sets `hold.failed = True`. The outer `finally`, still inside the lock: `subagents_wiring.end_hold(hold, leave_running=…)` (which sets `hold.closed`), then `current_hold.reset(token)`. Every early `return` (the GleepGlorp not-ready paths) passes through it.
- [ ] `leave_running` is true exactly when `not hold.failed and hold.last_clean and hold.source in ("web", "subagent")`. A clean reply followed by a failure after the `try` (a save, `apply_pending_revision`) stops the runs: intended (DD1, "the body finished without a cancel or an exception"); recorded in `agents.md`.
- [ ] `subagents_wiring.end_hold(hold, *, leave_running: bool) -> None` (synchronous, catches and logs its own failure, waits for nothing, a no-op for `None`): sets `hold.closed = True` first; then with `leave_running`, `get_manager().leave_running(hold.run_ids)`; else `get_manager().end_turn_nowait(hold.run_ids, hold.session_id)`. Returns after the close for an empty list. (Leg 3 adds the scheduler's part.) Recorded in `agents.md`: a failed hold's runs are now stopped after the save and `done`, where the old `finally` stopped them before; the stop is asynchronous either way, so the order is not to be "fixed".
- [ ] `subagents_wiring.end_turn(turn)` uses `live_hold(turn.session_id)`: when it returns a hold, it appends `turn.subagent_runs` to `hold.run_ids` (no duplicates) and stops nothing; otherwise (no hold, another chat's hold, or a closed hold inherited by a task created during it) it stops them as today. Tests: `end_turn` with a closed same-chat hold stops the runs; a task created inside a hold that calls `end_turn` for the same chat after the hold ended stops its runs. (Today only `_process_and_broadcast` and `_resume_paused_session` call `end_turn`, and `drive` only sets `current_turn`: checked at leg design.) The call stays the last statement of `_process_and_broadcast`'s `finally` (`tests/test_subagents_wiring_guards.py::test_the_turns_finally_is_synchronous_and_ends_with_the_wiring_call` unchanged and green).
- [ ] Callers with no hold: the REST chat path (whatever `source` its payload sends, `"web"` included), `_resume_paused_session` (own `finally`), connector turns, and any direct call of `_process_and_broadcast`: they keep stopping a turn's sub-agents at its end. A test sends a REST chat with `"source": "web"` whose turn starts a long sub-agent and replies: the run ends `stopped_with_turn`.
- [ ] `turn_info` keeps the "passed only when given" rule; `tests/test_cancel.py`'s fixed-signature stand-ins (`slow_pb`, `slow1`, `slow2`) stay green unchanged.

**The clean flag (DD1)**
- [ ] `_process_and_broadcast` reads `hold = live_hold(session.id)`. At its start it sets `hold.last_clean = False`. As the **last statement of its `try` body** (after `hit_step_limit` and `cut_off_msg` are computed; they sit after the step loop, so a pause's `break` still reaches them), it sets `hold.last_clean = True` only when: not `paused`, not `hit_step_limit`, `cut_off_msg` is falsy, and `getattr(session.agent, "_deferred_tool_calls", None) is None` (redundant with `paused`, kept as a guard; a comment says so). The `except CancelledError` and `except Exception` branches never set it.
- [ ] Tests, through `_locked_message_processing`, using the existing apparatus in `tests/test_subagents_wiring.py` (`world`, `Frames`, `StubParent`, `starts`, `pause_message`, `make_session`; patch `_resync_session_from_db` and `get_connection` as that file does) and `tests/test_subagents_wiring_routines.py` (`routine_app`, `BranchingLLM`) for the routine case, a turn that starts a long-running sub-agent and then: replies cleanly → the run is live with `background` set after the hold; is cancelled → `stopped_with_turn`; raises → `stopped_with_turn`; pauses for a sign-in → `stopped_with_turn`; stops at its step limit → `stopped_with_turn`; is cut off → `stopped_with_turn`; is a `routine` turn or a `proposal` turn that replies cleanly → `stopped_with_turn`; replies cleanly and is then cancelled after `_process_and_broadcast` set its clean flag (patch `_save_session_to_db` to await a gate, then cancel) → `stopped_with_turn`. A queued run (limit 1, two starts) of a clean hold → the queued one `stopped_with_turn`, the started one background. A switched-off agent's clean hold → `stopped_with_turn` (leg 1's mark). A GleepGlorp not-ready return passes through `end_hold` (the hold is closed).

**`turn_key` (DD2)**
- [ ] `TurnContext` gains `turn_key: object | None = None`. `_process_and_broadcast` sets it to the hold (same chat) when one is set. `tools.py` passes `turn_key=turn.turn_key if turn.turn_key is not None else turn` to `submit`. Two `_process_and_broadcast` calls under one hold that each start a run produce one dock record holding both ids (a unit test; leg 3's continuations are the real case).

**The mark (DD9)**
- [ ] `Message.subagent_wake: dict | None = None` (`llm/base.py`, beside the proposal marks). Shape: `{"kind": "returned" | "checkin", "handles": [str, …], "names": [str, …]}`.
- [ ] Codec (`db/codec.py`): written when not `None`; read back by a public `read_subagent_wake(value) -> dict | None` that returns a clean dict only when `value` is a dict whose `kind` is one of the two values and whose `handles` and `names` are lists of strings (else `None`; unknown keys dropped). Emitted by the replay projection (`routine_spread`, so a reloaded user event carries `subagent_wake`). Round-trip and unknown-value tests, following `tests/test_page_projection.py` and `tests/test_db_codec.py`'s patterns for a stored dict field. `tests/test_llm_provider_cross_provider_history.py::test_routine_marker_and_flag_snapshot_never_reach_a_provider` gains a `subagent_wake` case (a planted handle and name never reach any provider's payload).
- [ ] `_process_and_broadcast` reads `codec.read_subagent_wake(turn_info.get("subagent_wake"))` (so the live event and the stored mark cannot differ in shape); when not `None`, the live `user_event` carries `subagent_wake` and `session_id`, and `_bind_turn_user_marks` gains a trailing keyword `wake: dict | None = None` (it is called positionally with three arguments by `tests/_routine_tools_env.py`) that sets `msg.subagent_wake` on the turn's USER message. The cancel path's bind passes it too.
- [ ] The wake message's `content` stays in the live and replayed user event (the agent's history needs it, and leg 3's text holds only handles, names and endings, no sub-agent-derived text); leg 4's client draws the notice and never the content. Recorded in `agents.md`.
- [ ] `TurnContext` gains `untrusted_sources: list[str]` (default empty). `_process_and_broadcast` sets `["subagent:report"]` when its `source` is `"subagent"`.
- [ ] `agent/taint.py::compute_taint`: a USER message with `subagent_wake` adds the source `subagent:report`; for the current turn, each of `turn.untrusted_sources` is added. A test: a note written inside a call whose source is `subagent` (the current turn) is untrusted, and so is one written in a later ordinary turn of the same chat (the stored mark). The trusted-tools pin in `tests/test_notes_tools.py` does not move.
- [ ] `gleepglorp/outside.py`: `_typed_text` returns `None` for a message with `subagent_wake`; `collect`'s skip-the-current-USER rule also applies when `turn.untrusted_sources` is non-empty.
- [ ] `db/_chat_search.py::extract` skips a `user` message dict that carries `subagent_wake` (it is model-facing text the transcript does not show); positions stay stable (the skip is a `continue`), and the backfill reads through the same function. Its docstring ("Pinned to `codec.messages_to_ui_events`") says the wake event is the one user event not indexed. `tests/test_chat_search_index.py`: `_fixture_messages()` gains a wake message; `test_extract_texts_rules`'s exact position set is extended on purpose; `test_extract_positions_match_the_transcript` skips events carrying `subagent_wake` when it compares.
- [ ] `agent/core.py` is unchanged.

**The list field (DD10, server side)**
- [ ] `_subagents_wiring.subagents_running(session_id) -> int` (the manager's `live_count`, 0 on any failure). `app.py::_session_to_list_payload`, `app.py::_build_session_joined_ok` and `api.py::_session_summary` each carry `"subagents_running": subagents_wiring.subagents_running(<id>)`. `busy` is unchanged. `tests/test_web_list_sessions_projection.py::test_projection_shape_is_exactly_fourteen_keys` gains an `M41_FIELDS = ("subagents_running",)` tuple in its expected set and is renamed for fifteen keys; `tests/test_db_api.py::test_session_summary_keys_are_a_subset_of_the_ws_list_payload`'s exact set (about line 3951) gains the key. If a test pins `session_joined`'s exact keys (none found at design), it gets the key too.

**Docs**
- [ ] `the_one/agents.md` "Sub-agents (M41)": the turn-end protocol (the hold, the clean flag, who leaves sub-agents running and who stops them), `turn_key`, the `subagent_wake` mark and its taint source, the list field. The Flight 2 debrief's two client patterns are left to leg 4 (they are client patterns).

## Verification Steps

1. The unit tests named in the criteria, through the real `_locked_message_processing` (and, for the REST case, the REST route through `shared_app()`), not a direct call of `_process_and_broadcast` unless a criterion says so.
2. Enumerating tests updated in this leg: `tests/test_subagents_wiring.py::test_every_way_a_turn_ends_stops_its_sub_agents` (calls `_process_and_broadcast` directly, so it drives the no-hold path: rename it to say so and keep its cases; the hold cases go in the new tests); `tests/test_subagents_wiring_guards.py` (unchanged, green); `tests/test_web_list_sessions_projection.py`; `tests/test_db_api.py` (the exact set); `tests/test_chat_search_index.py` (two tests); the codec tests; `tests/test_llm_provider_cross_provider_history.py`; the replay projection tests; the taint tests; `tests/test_gleepglorp_outside.py` (the current-turn skip, pattern at about line 308); `tests/test_cancel.py` (unchanged, green); `tests/test_subagents_wiring_routines.py` (routine turns still stop their runs); `tests/_routine_tools_env.py` and `tests/test_routine_tools_taint.py` (unchanged, green with the trailing keyword).
3. Browser tests: the design review read every mock script that starts a sub-agent (`test_flow_chats_subagents.py`, `_dock.py`, `_view.py`, `_tool_line.py`, `test_ui_turn_work_contract.py`): each waits with `wait_for_subagents` before its reply, ends in a cancel, or starts a refused run, so none needs an expectation change. Confirm with the same grep and record the result; a browser test of the leave-running case belongs to leg 4. `tests/test_evals_subagents.py` and `evals/harness.py` call the manager's `end_turn` directly (no hold) and are unaffected.
4. Falsify each new test (remove the fix by editing, see it fail, put it back by editing) and report yes or no per test.
5. `make test-unit`, then the standard gate, with a query that names this leg's behaviour, for example: `'a web chat turn under the chat lock leaving its running sub-agents in the background after a clean reply, stopping them after a cancel, error, sign-in pause, step limit, cut-off, routine or REST turn; the subagent_wake message mark in the codec, replay, taint and chat search; subagents_running in the Chats list payloads; the chat transcript, the sub-agent dock and the Chats list could break'`. Record the query, every `standard gate:` line and the tree fingerprint before and after in the flight log.

## Implementation Guidance

1. `TurnContext` fields, then `Message.subagent_wake` and the codec, then taint, `outside.py` and the search skip (each with its tests). These are independent of the hold.
2. `_subagents_wake.py` (`Hold`, `current_hold`), then the wiring (`end_turn` reads the hold, `end_hold`, `subagents_running`).
3. `_locked_message_processing`: create and set the hold first thing inside `track_turn`; wrap the rest. Keep the existing structure (the GleepGlorp branch, the `current_chat_session_id` token) inside the new `try`. Mind that `turn.ran = True` and `turn_info["started"]` stay where they are.
4. `_process_and_broadcast`: the hold read and the `last_clean` reset near the top; `turn_ctx` gets `turn_key` and `untrusted_sources`; the clean flag as the try body's last statement; the wake mark on the user event and the bind (both bind sites).
5. `tools.py`'s `turn_key`.
6. The three list builders.
7. Docs; the ceiling of `app.py` (and `api.py`) raised by exactly the lines added, with a reason. Budget: the flight allows `app.py` 60 lines for the whole flight (divert at 90); this leg should use about 25. If it needs much more, move logic into `_subagents_wake.py` or the wiring.
8. Tests, then the gate.

## Edge Cases

- A hold whose first call is refused before `_process_and_broadcast` (GleepGlorp not ready): no runs, `end_hold` returns at once.
- `end_turn` with a hold set for a **different** chat (a nested context should never do this, but `current_hold` is a ContextVar inherited by tasks spawned inside the hold): the chat check makes it stop the runs as today. Sub-agent driver tasks are created inside the hold and inherit `current_hold`; they set their own `TurnContext` and must not append to the parent's hold — check that `drive` does not call `end_turn` (it does not today; confirm, and add a test if any code path under a sub-agent's task reads `current_hold`).
- A cancel arriving after `_process_and_broadcast` returned but before `end_hold` (in the lock's `finally` path): `hold.failed` is set by the `except BaseException`, so the runs are stopped.
- A clean call whose agent stopped at its step limit leaves `hit_step_limit` true: not clean (operator decision).
- The REST path with no `turn_info` dict and no hold: unchanged.
- `_build_session_joined_ok` is called often (every join): `live_count` is an in-memory count, no I/O.

## Files Affected

- New: `the_one/interfaces/web/_subagents_wake.py`
- `the_one/interfaces/web/_subagents_wiring.py`, `app.py`, `api.py`
- `the_one/agent/_context.py`, `the_one/agent/taint.py`
- `the_one/subagents/tools.py`
- `the_one/llm/base.py`, `the_one/db/codec.py`, `the_one/db/_chat_search.py`
- `the_one/gleepglorp/outside.py`
- `the_one/agents.md`
- Tests: the turn-path tests (new file, e.g. `tests/test_subagents_hold.py`), `tests/test_subagents_wiring.py`, codec, replay, taint, search, outside tests, `tests/test_web_list_sessions_projection.py`, `tests/test_db_api.py`, `tests/test_python_module_size.py`, and any browser test from Verification step 3

## Citation Audit

Checked against `57c9a011` (leg 1 not yet landed) on 2026-12-20; re-check after leg 1 lands:

- `app.py::_locked_message_processing` (about line 1291): `async with track_turn(session.id) as turn`, `turn.ran = True`, the GleepGlorp not-ready early returns, the `current_chat_session_id` token, `extra = {} if turn_info is None else {"turn_info": turn_info}`, `except CancelledError: raise`, `except Exception` logs and sends the error line without returning. Verified.
- `app.py::_spawn_web_message` passes no `turn_info` unless there is a page; `_spawn_routine_turn` / `_spawn_proposal_turn` pass sources `routine` / `proposal`. Verified.
- `app.py::_process_and_broadcast` (about line 2656): `turn_ctx = TurnContext(...)` and `current_turn.set` (about line 2836); `paused = True` on `is_auth_required` and `break`; `hit_step_limit` and `cut_off_msg` computed as the try body's last statements; `except CancelledError` (repairs, saves, re-raises); `except Exception` sends "Agent error" and returns normally; `finally` resets the turn token and calls `subagents_wiring.end_turn(turn_ctx)`; `_bind_turn_user_marks` after the `finally` and in the cancel path; `done` sent after the save when not paused. Verified.
- `app.py::_bind_turn_user_marks(session, pre_step_len, routine, proposal=None)`. Verified.
- `agent/_context.py::TurnContext` fields (`peer`, `session_id`, `routine_sources`, `page`, `subagent_runs`). Verified.
- `agent/taint.py::compute_taint`: stored USER marks (`peer_name`, `routine_untrusted_sources`) and the current turn's `peer` and `routine_sources`. Verified.
- `gleepglorp/outside.py::_typed_text` and `collect`'s skip rule on `turn.peer` / `routine_sources` / `routine_id`. Verified.
- `db/_chat_search.py::extract` indexes `user` and `assistant` message dicts. Verified.
- `db/codec.py`: the proposal and routine marks written (about lines 234–240), read (about 317–321), and the replay's `routine_spread` (about 487–513). `llm/base.py::Message` marks (about 269–274). Verified.
- `app.py::_session_to_list_payload` (about 2251), `app.py::_build_session_joined_ok` (about 2282), `api.py::_session_summary` (about 3775, `"busy": is_session_busy(...)`). Verified.
- `sessions/_locks.py::track_turn`: the end hook runs when `turn.ran and turn.record and not cancelled`. Verified.
