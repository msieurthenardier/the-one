# Leg: wake-and-continue

**Status**: completed
**Flight**: [Sub-agents left running](../flight.md)

## Objective

The agent wakes when its sub-agents return, on the server.
- A scheduler in the web layer collects the returns that the manager's wake hook reports.
- When the chat is idle, the scheduler starts one self-started turn. The turn's marked message names the returned handles.
- When a hold is running, the hold continues after its answer, and its `done` carries `continues: true`.
- While background runs live, the scheduler starts a check-in turn every interval.
- After 20 self-started turns in a row with no operator message, the scheduler stops waking the chat and says so in the dock's read.
- Stopping, deleting, resetting and switching off drop the scheduler's state. At shutdown the scheduler closes first.

Nothing under `static/` changes; leg 4 draws all of this.

## Context

- Flight decisions this leg implements:
  - **DD1**, last two bullets: the deferred re-check, the release hook and the two done-callbacks (moved here from leg 2).
  - **DD4**: the scheduler, the settle window, the predicate, the spawn, the message built inside the lock, the empty wake.
  - **DD5**, server side: the pending check, `continues`, `run_hold`, the `_running_tasks` step, fresh budgets.
  - **DD6**: the check-in.
  - **DD8**: the cap and `wakes_paused`.
  - **DD11**: the wiring's drops; the scheduler closed first at shutdown.
  - **DD12**: the `app.py` budget.
  - **DD13**: the `agents.md`, `SECURITY-MODEL.md` and `.env.example` parts.
- Leg 2 (landed) provides these. The names are as leg 2 actually landed them; re-check them when this leg starts.
  - `Hold`, `current_hold` and `live_hold()`.
  - The wiring's hold scope: `subagents_wiring.hold_scope(session_id, source)` sets the hold and calls `end_hold` in its `finally`. `Hold.leaves_running()` decides between leaving and stopping.
  - The clean flag, `turn_key` and `untrusted_sources`.
  - The `subagent_wake` mark: `codec.read_subagent_wake`, the user event, and `_bind_turn_user_marks(wake=)`.
  - `subagents_running`.
- What this leg **adds** to leg 2's shapes:
  - Two `Hold` fields: `continuations: int = 0` and `next: list[str]`. `next` is cleared at the start of every call, so a stale list is never reused.
  - The scheduler's part of the hold's end, placed where `end_hold` runs: `forget`, and arming the check-in.
- Leg 1 provides these:
  - The manager's wake hook, `set_wake_hook`, called synchronously from the finish path for `WAKE_STATES` after the ending is written. This leg adds the agent name to its arguments.
  - `background_ids`, `live_count`, `leave_running`, `stop_background_nowait` and the agent-off mark.
  - The claim.
- The texts:
  - The wake and check-in sentences are platform prompt text (DD15). They are written in `the_one/subagents/results.py` as final-looking plain text.
  - Leg 5 settles their wording with the eval run.
  - This leg changes no tool description. No pin covers these texts.
- Between legs 3 and 4 the client is unchanged, and the flight is released as a whole. Accepted until leg 4:
  - The client treats a `done` with `continues: true` as a plain `done`. It frees the composer, and any held message is sent and then queues for the lock behind the continuation (the server runs it after the continuation, as DD5 says).
  - The client draws the continuation's `user` frame as an ordinary bubble.
  - No browser test returns a sub-agent after a reply (leg 2's audit), so no browser test notices.
- Not in this leg: anything under `static/` (leg 4); the tool descriptions and evals (leg 5).

## Inputs

- Legs 1 and 2 landed (uncommitted on the branch).
- `results.py::checkin_seconds()` already exists. Use it.
- The `app.py` line count at leg 2's landing, recorded in the flight log. This is the budget left for this leg (DD12).

## Outputs

- `the_one/interfaces/web/_subagents_wake.py`:
  - `WakeScheduler`, `install` / `uninstall` / `get_scheduler`;
  - the predicate;
  - `build_wake`;
  - `run_hold`, and the between-calls step factory.
- `the_one/sessions/_locks.py`: the release hook.
- `the_one/interfaces/web/mcp_oauth_flow.py`: the resume's done-callback.
- `the_one/interfaces/web/app.py`, call lines only:
  - `install` and `uninstall`;
  - `_spawn_subagent_turn`;
  - the `_register_turn_task` done-callback;
  - the `run_hold` call in `_locked_message_processing`;
  - the pending read and `continues` in `_process_and_broadcast`.
- `the_one/interfaces/web/_subagents_wiring.py`:
  - the scheduler's drops;
  - the hold end's scheduler part;
  - `wakes_paused(session_id)`.
- `the_one/interfaces/web/subagents_api.py`: `wakes_paused` in the `?current=1` read.
- `the_one/subagents/results.py`: `wake_text` and `checkin_text`.
- `the_one/subagents/manager.py`:
  - the wake hook passes `run.agent_name` as a third argument;
  - a public `is_agent_off(name)`;
  - leg 1's hook tests updated for the third argument.
- `tests/conftest.py`: the autouse reset clears the release hook, the scheduler registration and the manager's wake hook, beside its `set_turn_end_hook(None)` (about line 492).
- `the_one/agents.md`, `SECURITY-MODEL.md`, `.env.example`.
- Tests, listed below.

## Acceptance Criteria

**The scheduler (DD4)**

- [ ] `_subagents_wake.py` defines `WakeScheduler`, reachable through `get_scheduler()` (`None` when none is registered).
  - It imports neither `app` nor `api`. It may import `db`, `subagents.results`, `subagents.manager.get_manager` and `sessions`.
  - Per-chat state is created only by `on_return` and by a hold end that left runs background. It is read with `.get`, never a `defaultdict`, so a chat that never had a background run or a return has no entry.
  - The per-chat state:
    - `returned`: run ids the hook reported, not yet announced;
    - `announced`: run ids named in a message;
    - the agent name;
    - the settle task, the re-check task and the check-in timer;
    - `self_started` (int);
    - `generation`, a counter bumped by every drop.
  - Constants: `WAKE_SETTLE_SECONDS = 2.0`, `MAX_CONTINUATIONS = 5`, `MAX_SELF_STARTED = 20`.
- [ ] **Registration lives in `_subagents_wake.py`.**
  - `install(*, is_session_busy, sessions, resuming, get_or_restore, spawn) -> WakeScheduler` builds the scheduler and its predicate from `app.py`'s objects. It registers `get_manager().set_wake_hook(scheduler.on_return)` and `set_turn_release_hook(scheduler.turn_ended)`.
  - `async uninstall()` calls `close()`, then clears both hooks and the registration.
  - The lifespan has exactly two lines for this: `_subagents_wake.install(...)` at startup, and `await _subagents_wake.uninstall()` as the **first** shutdown step, before `_routine_scheduler.stop()`.
  - The predicate is one source of truth:
    - `is_paused_cached(sid)`: `sessions.get(sid)` has an agent whose `_deferred_tool_calls is not None`.
    - `is_busy(sid)`: `is_session_busy(sid)`, or `is_paused_cached(sid)`, or `sid in resuming`.
  - Tests use fakes for every argument.
- [ ] `on_return(session_id, run_id, agent_name)` is synchronous and a no-op once closed.
  - It records the agent name, and adds the id to `returned` unless it is already in `announced`.
  - It starts the chat's settle task if none is pending. The settle task waits `WAKE_SETTLE_SECONDS`, then calls `try_wake(sid, "returned")`.
- [ ] `turn_ended(sid)` is synchronous and a no-op once closed.
  - It returns at once when the chat has no state. It runs on every turn of every chat: connector, REST and GleepGlorp.
  - Otherwise it schedules one re-check after `WAKE_SETTLE_SECONDS`. A pending re-check is not duplicated.
  - The re-check:
    - re-arms the check-in timer if the chat has background runs; otherwise it cancels the timer, and drops the chat's state when nothing is left in it;
    - calls `try_wake(sid, "returned")` if `returned − announced` is non-empty.
- [ ] `try_wake(sid, kind)` runs these steps in order. A failure anywhere is logged and leaves the ids in `returned`.
  1. It returns without starting anything when:
     - `is_busy(sid)` is true (the ids stay; the hold's continuation or the next re-check takes them);
     - the cap is reached (DD8);
     - `get_manager().is_agent_off(agent_name)` is true (a switched-off agent never gets a wake, even if a drop raced);
     - for `returned`, none of `returned − announced` still has `delivered_at IS NULL` (one store read; those ids are dropped from `returned`).
  2. It checks `is_paused_cached(sid)` **before** any restore. If the chat is paused, it returns.
  3. It notes the chat's `generation`, then restores the chat through `get_or_restore`. A chat that is gone, or restored degraded, drops its state (logged with ids only).
  4. **After the restore** it checks again:
     - not closed;
     - the chat's state still exists with the same `generation`;
     - not `is_paused_cached`;
     - not `is_busy`;
     - the cap;
     - the off mark.
  5. It calls `spawn(session, {"subagent_wake": {"kind": kind}})` **with no await between the step 4 checks and the spawn** (the `_schedule_resume` pattern).
- [ ] `take_pending(sid) -> list[str]` (async) is the only way ids leave `returned` to be named.
  - It takes `returned − announced` and keeps only the ids whose report is still undelivered (one store read).
  - It moves the kept ids to `announced` and removes the others from `returned`.
  - On a store failure it returns `[]` and moves nothing.
- [ ] `forget(session_id, run_ids)` removes the ids from `returned`. The hold's end calls it when the hold does not leave its runs running, so a stopped hold wakes nothing for its own runs.
- [ ] `drop_chat(sid)` and `drop_agent(name)`:
  - drop the state, bump `generation`, and cancel the chat's settle, re-check and timer tasks, **except** `asyncio.current_task()` (a task that drops its own chat must not cancel itself);
  - `drop_agent` does this for every chat whose recorded agent is `name`.
- [ ] `close()` sets `closed = True` **first**. It then cancels every task the scheduler owns and waits for them, bounded at 1 s. Once closed, `on_return`, `turn_ended` and `try_wake` are no-ops.
- [ ] **Task contexts.** The scheduler's tasks are created from the manager's finish task or from a done-callback, so they inherit that context: `current_hold`, `current_turn` and `current_chat_session_id`.
  - The scheduler creates every task with `ctx = contextvars.copy_context()`, then `ctx.run(current_hold.set, None)` and `ctx.run(current_turn.set, None)`, and passes `context=ctx`.
  - It does not use an empty `Context()`, which would drop variables that a later change may add.
  - A test asserts `current_hold.get() is None` and `current_turn.get() is None` at the spawned wake turn's first statement, before the hold scope sets its own hold.
- [ ] **The release hook** (`sessions/_locks.py`):
  - `_turn_release_hook: Callable[[str], None] | None` and `set_turn_release_hook(fn)`, beside `_turn_end_hook`.
  - `track_turn` calls it synchronously in its outer `finally`, after the end notify, when `entered`.
  - `hold_session_lock` calls it after the lock is released.
  - A failure is logged and never propagates. A cancel before `entered` calls nothing.
  - `_locks.py` imports nothing new; the hook is a plain callable.
  - Tests go in `tests/test_track_turn.py`, beside its hook-order tests (about lines 167–229). They check that the hook is:
    - called when `entered`;
    - not called when cancelled before the lock;
    - called after the end notify, with the lock free (`session_locks[sid].locked()` is false inside it);
    - swallowed when it raises;
    - called by `hold_session_lock` too.
- [ ] **Two done-callbacks.** Both go through `get_scheduler()` and are no-ops with none.
  - `_register_turn_task` adds `turn_ended(session.id)` **after** `_clear_session_inflight`. This covers a task cancelled before it took the lock. A test checks that `_session_inflight` is already cleared when the callback runs.
  - `mcp_oauth_flow._schedule_resume` adds one after its `_resuming.discard`.

**The wake turn (DD4)**

- [ ] `app.py::_spawn_subagent_turn(session, turn_info) -> asyncio.Task` mirrors `_spawn_routine_turn`.
  - It calls `_spawn_message_processing(session, "", "subagent", None, turn_info)`, created with the same cleared context as above.
  - It registers the task through `_register_turn_task`.
  - So the chat shows busy, Stop cancels the turn, and shutdown drains it.
  - `_RoutineTurnHost.spawn_turn` does **not** gain a branch. The scheduler spawns through `install`'s `spawn` argument, and no other caller exists. The flight's DD14 sibling note is answered: nothing calls the host for a wake.
- [ ] **The wake builder.** Inside the lock and before the first call, a hold whose source is `subagent` builds its message through `_subagents_wake.build_wake(sid, kind)` (async).
  - For `returned`, it calls `take_pending`.
  - For `checkin`, it takes the chat's background runs (`background_ids` and the store rows: `name`, `model`, `started_at`, the step count) plus any `take_pending` ids.
  - An empty result ends the hold. It sets `turn.record = False`, sends no frames, does not count toward the cap and ends. `end_hold` gets no runs. A test checks that an empty wake starts no second wake and adds no count.
  - Otherwise it returns `(text, mark)`:
    - `text` comes from `results.wake_text(rows)` or `results.checkin_text(rows, pending_rows)`;
    - `mark` is `{"kind": kind, "handles": [...], "names": [...]}`, read back through `codec.read_subagent_wake`.
  - The call then runs with `user_input=text` and `turn_info={"subagent_wake": mark}`, and the self-started count goes up by one.
- [ ] **The texts** in `results.py`:
  - `wake_text`: one fixed sentence, then a line per run, then `Collect their reports with wait_for_subagents(ids=[...]).` Each line gives the handle, the name and the ending in the dock's words, through `ending_words` **without** the reason.
  - `checkin_text`: a line per background run, one fixed sentence, then the returned lines when there are any.
    - Each line gives the handle, the name, the model, `elapsed_words` of the run time (or "waiting" when `started_at` is null) and the step count.
    - The fixed sentence: wait for them, stop one with `stop_subagent`, or carry on; you will be told when they return.
  - The `name` is model-chosen free text. It is clipped and has its newlines stripped, in the text and in the mark.
  - The number of lines is capped at the per-call start bound (20), with "and N more" after it.
  - Neither text contains **sub-agent-derived** text: no last tool name, error reason, report or task. The texts' own tool names (`wait_for_subagents`, `stop_subagent`) are intended.
  - Unit tests plant a last-tool name, a reason, a report and a task in the rows, and assert each is absent.
- [ ] The wake turn's own sub-agents follow DD1: its source is `subagent`, so they may be left running.

**The continuation (DD5)**

- [ ] **The pending read.** In `_process_and_broadcast`, as the step **before** the clean flag (still inside the `try`): when the call would be clean, `hold.source in ("web", "subagent")` and `hold.continuations < MAX_CONTINUATIONS`, it sets `hold.next = await scheduler.take_pending(sid)`.
  - The read swallows its own failures.
  - A cancel during the read goes to the existing `except CancelledError`, which sends `cancelled`.
  - The clean flag stays the last statement of the `try` body.
- [ ] **`continues`.** The `done` frame (sent after the save, outside the `try`) carries `"continues": True` when the hold is live and `hold.next` is non-empty.
  - No other frame changes.
  - The turn-end hook, unread and `pending_revision` run at the end of the hold, as today (`track_turn`).
- [ ] **`run_hold`.** `_subagents_wake.run_hold(hold, first_call, next_call, between)` drives the hold.
  - It runs `first_call()`.
  - It then calls `between()` **synchronously, before any await**. `between` is built by a factory in `_subagents_wake.py`, which takes `app.py`'s `_running_tasks` and `_cancel_tokens`. It removes the current task from `_running_tasks` and, when the chat's token exists, sets its `running` to `False`.
  - Only then, while the last call was clean, `hold.next` is non-empty and `hold.continuations < MAX_CONTINUATIONS`, it repeats these steps:
    1. builds the wake text for `hold.next` (kind `returned`);
    2. increments `hold.continuations`;
    3. runs `next_call(text, mark)`;
    4. calls `between()` again.
  - So a Stop at any await between two calls, including the build's store read, the save, `apply_pending_revision` and the `done` send, is answered by `_spawn_message_processing`'s `CancelledError` handler with exactly one `cancelled`. Removing the task from `_running_tasks` is what counts; the token only exists after a cancel.
  - In `app.py`, `_locked_message_processing` has one call line: `await _subagents_wake.run_hold(...)`, with two closures over `_process_and_broadcast`.
  - A continuation passes no `exclude_user_echo` and no `page`. It gets a fresh `turn_info` holding only `subagent_wake`.
- [ ] **Cancel tests.** Each of these sends exactly one `cancelled` and stops the hold's runs:
  - a cancel during the first call's post-`try` section (the save);
  - a cancel during the wake-text build between calls;
  - a cancel before the continuation's `try`;
  - a cancel during the pending read.
  - `run_hold` also gets a unit test driven by fake calls, without `app.py`.
- [ ] Each call has its own `TurnContext`, so the note and routine budgets are fresh per call. A test shows that a second call's budget is full.
- [ ] Tests of the continuation:
  - A return during a hold continues it:
    - the first `done` has `continues: true`, and the last has none;
    - one USER message with the mark is stored;
    - a later continuation does not re-name the run.
  - A sub-agent that ended unwaited during the hold wakes the agent once.
  - The bound: five continuations, then the re-check after the lock takes the rest. A test may lower `MAX_CONTINUATIONS`.

**The check-in (DD6)**

- [ ] **The timer.** The hold's end arms it when the hold left any run background, and the re-check re-arms it.
  - It fires after `checkin_seconds()`. If the chat still has background runs, it calls `try_wake(sid, "checkin")`.
  - A busy or paused chat skips the check-in, and the next re-check re-arms the timer.
  - It is cancelled when no background run is left, by the drops and by `close()`.
- [ ] A test runs the check-in with a fake clock injected into the scheduler, or with a lowered interval. It shows the check-in fires, and stops once no background run is left.

**The cap (DD8)**

- [ ] **The count.** It goes up by one for each wake or check-in hold that ran; an empty wake does not count.
  - It resets to 0 when a `web` hold starts, through `scheduler.operator_hold_started(sid)`. That call creates no state for a chat that has none (GleepGlorp drawer chats are `web` and have no sub-agents).
  - A message sent through the REST chat route has no hold and does **not** reset the count (Flight Director call: DD8 counts from "the last hold the operator started"; the REST route is for outside tools; recorded in `agents.md`).
  - At `MAX_SELF_STARTED`, `try_wake` starts nothing.
  - The 20th hold's own continuations still run (DD8: up to 120 calls).
- [ ] **`wakes_paused`.** `_subagents_wiring.wakes_paused(sid) -> bool` returns False with no scheduler. The `?current=1` read in `subagents_api.py` gains `"wakes_paused": <bool>` at its top level.
- [ ] Tests of the cap:
  - the 20th self-started hold is the last;
  - returns stay in `returned`, and the operator's next message's hold continues with them;
  - the count resets;
  - `wakes_paused` reads true, then false;
  - a REST message does not reset the count.
  - A test may lower `MAX_SELF_STARTED`.

**Ends and drops (DD11)**

- [ ] **The wiring.**
  - `stop_chat` and `reset_chat` call `drop_chat`.
  - `stop_agent` and `stop_background` call `drop_agent`.
  - The hold's end (in `hold_scope` / `end_hold`):
    - when the hold does not leave its runs running, it calls `forget(hold.session_id, hold.run_ids)`;
    - when it does, it arms the check-in if the chat has background runs.
  - Every call goes through `get_scheduler()` and is a no-op with none.
  - No delete, purge or reset site gains its own drop.
- [ ] **Shutdown.** `await _subagents_wake.uninstall()` is the first shutdown step.
  - A source-order pin checks it, beside `tests/test_subagents_wiring_guards.py::test_the_shutdown_drain_follows_the_resume_tasks_and_precedes_every_other_drain` (about line 107): `uninstall` precedes `_routine_scheduler.stop()`.
  - A test: a clean shutdown with a background run ends it `interrupted` with leg 1's reason, and starts no wake turn.

**Through the real path**

- [ ] **Real-path tests.** These go through the real `_spawn_subagent_turn`, `_register_turn_task` and `_locked_message_processing`, using leg 2's apparatus. Each is its own test:
  - A return with the chat idle starts one wake turn: one stored marked USER message, one reply.
  - Two returns inside the settle window make one turn that names both.
  - A dock stop and the agent's own `stop_subagent` wake nothing.
  - A return while the cached chat is paused neither rebuilds its agent (the same `agent` object) nor starts a turn.
  - A return while `_resuming` holds the chat waits, and the resume's done-callback leads to the wake.
  - A return that lands between a hold's pending read and its end is taken by the re-check after the lock.
  - A `wait_for_subagents` that claimed the report first leaves it out. If no report is left, the turn records nothing.
  - A note written inside a wake turn is flagged untrusted.
  - A deleted chat, a reset and the switch turned off drop the pending wakes: no turn after the settle window.
  - A switched-off agent gets no wake even when the drop is skipped (the off-mark check).
  - Two chats keep independent state: one chat's cap and timer do not affect the other.

**Docs**

- [ ] `the_one/agents.md` "Sub-agents (M41)" covers:
  - the scheduler and its state, and `install` / `uninstall`;
  - the re-check and its three triggers;
  - the wake turn and the builder;
  - the continuation, `continues` and the between-calls step;
  - the check-in;
  - the cap, `wakes_paused` and the REST rule;
  - the drops and the shutdown order;
  - accepted: ids taken for a continuation that never runs (a Stop or a failed save) are announced and not re-named; their reports stay undelivered and reachable by handle (DD4).
- [ ] `SECURITY-MODEL.md` "Sub-agents (Mission 41)" gets DD13's paragraph "Background sub-agents and the wake turn". Merge it into whatever leg 1 already wrote there rather than duplicating it.
- [ ] `.env.example`: the check-in comment says the agent is woken each interval while background sub-agents run.

## Verification Steps

1. The unit tests named above. The scheduler's own tests use fakes and a fake or short clock. No test sleeps longer than the settle window, which a test may lower.
2. Enumerating tests updated in this leg:
   - `tests/test_subagents_live_api.py` (about line 95): its exact `?current=1` dict `{"subagents": [], "limit": 5}` gains `wakes_paused`. Grep the tests for other exact asserts on the read.
   - `tests/conftest.py`: the autouse reset.
   - `tests/test_track_turn.py`: the release-hook cases.
   - `tests/test_subagents_wiring_guards.py`: the new shutdown pin. The existing `finally` pin stays green.
   - Leg 1's wake-hook tests (`tests/test_subagents_background.py`): the third argument.
   - `tests/test_cancel.py`: unchanged and green. A single-call hold's one-`cancelled` behaviour does not change.
   - `tests/test_subagents_wiring.py` and leg 2's hold tests: the hold's end also calls the scheduler; with no scheduler, nothing changes.
   - `tests/test_turn_host.py` and `tests/test_routines_runner.py`: unchanged (no host branch).
   - The `done` key asserts. The design review grepped the tests: no exact-equality assert on a server `done` frame exists. The exact `{"type": "done"}` hits are client-side frames in browser tests, plus stubs in `test_self_configuration_write.py` and `test_mcp_oauth_chat_sign_in_completion.py`, so none is affected. Re-run the grep and record the result.
3. Browser tests: none change. Confirm with leg 2's audit grep and record the result.
4. Falsify each new test: remove the fix by editing, see the test fail, then put the fix back by editing. Report yes or no for each test.
5. `make test-unit`, then the standard gate with a query that names this leg's behaviour. For example: `'the sub-agent wake scheduler (_subagents_wake.py install, uninstall, run_hold, build_wake) starting a self-started subagent turn when a background sub-agent returns, continuing a running chat turn with done continues true, the between-calls step removing the task from _running_tasks, the check-in timer, the 20 self-started turn cap and wakes_paused in the sub-agent dock read, the release hook in sessions/_locks.py, the turn task done-callback and resume done-callback, the shutdown order, the manager wake hook agent name; chat turns, cancel and Stop, routine and proposal turns, the OAuth resume and the sub-agent dock could break'`. Record in the flight log the query, every `standard gate:` line, and the tree fingerprint before and after.

## Implementation Guidance

1. Write the `results.py` texts first, with their tests.
2. Build `WakeScheduler` with injected callables and an injectable clock. Unit-test it alone, covering:
   - settle and coalescing;
   - take and forget;
   - drops (including self-drop) and `generation`;
   - the cap;
   - `close()`;
   - the check-in timer;
   - task contexts.
3. Change the manager's hook to pass the agent name, and add `is_agent_off`. Update leg 1's hook tests.
4. Add the release hook in `_locks.py`, the two done-callbacks, and the `conftest.py` reset.
5. Add `install` / `uninstall` and the lifespan's two lines, then `_spawn_subagent_turn`.
6. Add `Hold.continuations` and `Hold.next`, `build_wake`, `run_hold` and the `between` factory, and the one `run_hold` call line in `_locked_message_processing` (with `operator_hold_started` for `web`).
7. In `_process_and_broadcast`, add the pending read before the clean flag, and `continues` on `done`.
8. In the wiring, add the drops, the hold end's scheduler part and `wakes_paused`. Then change `subagents_api.py`.
9. Write the real-path tests, then the docs, then run the gate.
10. **The `app.py` budget.** `app.py` was 4084 lines at leg 2's landing, against 4041 at the flight's start: 43 of the flight's 60 lines are used, and the divert line is 90.
    - This leg's target is **25 lines or fewer** in `app.py`, which takes the flight past its 60-line budget but stays well under the divert line. Record the overrun in the flight log.
    - The plan above keeps `app.py` to call lines; everything else is in `_subagents_wake.py`.
    - If the flight total would pass 90, stop and report before going further.
    - `tests/test_tool_images_types.py` (about line 255) carries its own copy of the `app.py` ceiling. Raise it with the allowance.
    - Raise the `app.py` ceiling, and any other, by exactly the lines added, with a reason. Say which ceilings changed.

## Edge Cases

- **A return between a hold's pending read and its end.** The re-check after the lock takes it (tested above).
- **A hold's own run returns during the hold, and the hold then fails.** `forget` removes it, so no wake follows. The report can still be reached by handle.
- **Ids taken for a continuation that never runs.** They are announced and not re-named (accepted; see Docs).
- **A wake turn spawned, then its chat deleted before it takes the lock.** Eviction cancels the turn (leg 1). `drop_chat` clears the state and bumps `generation`.
- **The session object.** A `try_wake` whose restore returned while a drop or an eviction replaced the cached session sees a changed `generation` (or no state), and starts nothing.
- **The check-in firing during a resume.** `is_busy` covers `_resuming`, and the resume's done-callback leads to a re-check, which re-arms the timer.
- **`close()` racing a `try_wake` past its last check.** The spawn is synchronous after the last check. Either the turn is registered, and shutdown's in-flight cancel drains it, or it never starts.
- **An empty check-in with no background runs.** It ends empty, and the re-check cancels the timer and drops the state.

## Files Affected

- `the_one/interfaces/web/_subagents_wake.py`, `_subagents_wiring.py`, `app.py`, `mcp_oauth_flow.py`, `subagents_api.py`
- `the_one/sessions/_locks.py`
- `the_one/subagents/results.py`, `manager.py`
- `the_one/agents.md`, `SECURITY-MODEL.md`, `.env.example`
- Tests:
  - new: `tests/test_subagents_wake.py` (the scheduler alone);
  - the real-path tests, in a new file or in leg 2's hold test file;
  - `tests/conftest.py`, `tests/test_track_turn.py`, `tests/test_subagents_wiring_guards.py`, `tests/test_subagents_live_api.py`, `tests/test_subagents_background.py`, `tests/test_python_module_size.py`.

## Citation Audit

Checked on 2026-12-20 against the tree with leg 1 landed and leg 2 in progress. The design review checked this audit again. Re-check the leg 2 names (`hold_scope`, `leaves_running`, the `Hold` fields) once leg 2 lands.

- `app.py::_spawn_message_processing` (about line 1252):
  - its `CancelledError` handler is silent when the task is in `_running_tasks`, or when the token's `running` is true;
  - its `finally` discards the task from the three sets.
  - Verified.
- `app.py::_spawn_routine_turn` and `_spawn_proposal_turn` create the task, then call `_register_turn_task`. Verified.
- `app.py::_register_turn_task` has the `_clear_session_inflight` done-callback, which drops the token when the set empties. Verified.
- The cancel bookkeeping in `app.py` (about lines 950–960):
  - `_running_tasks.add(_me)` in `_process_and_broadcast`, before its `try`;
  - `_cancel_session_tasks` creates the token at cancel time, with `running` taken from `_running_tasks`.
  - Verified.
- The lifespan shutdown order: the routine scheduler stops first, then the push teardown, the in-flight cancel, the resume tasks, `subagents_wiring.shutdown_drain()`, the viewing marks, and `set_turn_end_hook(None)`. Verified.
- `sessions/_locks.py`:
  - `track_turn`'s outer `finally` runs the turn-end hook, then the end notify, when `entered`;
  - `hold_session_lock` is a bare lock holder.
  - Verified.
- `tests/conftest.py` resets `set_turn_end_hook(None)` per test (about line 492). Verified by the design review.
- `mcp_oauth_flow.py::_schedule_resume` has a done-callback that discards the id from `_resuming`. Verified.
- `subagents/manager.py`:
  - `set_wake_hook(fn(session_id, run_id))`, called synchronously from the finish path;
  - `LiveRun.agent_name` exists;
  - the store has no agent column.
  - Verified.
- `db/_subagent_runs.py` `_COLUMNS` holds `name`, `model`, `started_at` (null while waiting) and the step count. Verified by the design review.
- `subagents/results.py`: `checkin_seconds()`, `ending_words`, `elapsed_words` and `handle_of`. Verified.
- `tests/test_subagents_live_api.py` (about line 95) has an exact `?current=1` dict. Verified by the design review.
