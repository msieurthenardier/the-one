# Flight: Sub-agents left running

**Status**: completed
**Mission**: [Sub-agents](../../mission.md)

## Contributing to Criteria

- [ ] **The agent can leave sub-agents running and be woken when they return.** (whole criterion: the reply ends while background sub-agents work on and the composer is free; a return wakes the agent, which takes a turn on its own; returns that come together are taken in one turn; a return during a turn the operator started is handed in inside that turn; the self-started turn is marked and its reply marks the chat unread. Behavior-test-backed.)
- [ ] **The operator can stop one sub-agent or all of them.** ("Background sub-agents can be stopped after the reply without starting a turn")
- [ ] **The operator can see every sub-agent while it runs.** (the dock lists background runs; the Chats list says how many run after the reply, DD10)
- [ ] **Every ending is told plainly, and work done is kept.** (a background run's endings reach the agent in a wake or check-in; "a server restart ends running sub-agents; afterwards the chat says so and shows none as running" for background runs)
- [ ] **Every new surface passes the project's existing gates.** (the Background badge, the returned and check-in lines, the Chats list text)

Not in this flight: an error kind beside the free-text reason (Flight 2 DD9, deferred again); a bound on background runs across chats beyond the per-chat limit; any change to `agent/core.py`.

### Approved mockup

<https://claude.ai/artifact/4vqJzduDarhhpmZD61643r#artboard-Background> (operator, 2026-12-17), board **"3 · Background sub-agents and the agent waking up"**, and the **Background** badge on board "3 · Every state of a line and of the work header". What this flight builds from them:

- **Case 1** ("The reply is finished; two sub-agents are still running"): the reply ends and the composer is free. **The notice under the reply is not built** (operator, 2026-12-20): the dock carries it, each line with a Background badge and the dock's Stop all.
- **Case 2** ("A sub-agent returns and the agent continues on its own"): a line where a message from the operator would stand, with the chip "Sub-agent returned" and "{name} finished · {time}"; "{N} sub-agents returned" when several are taken together. The agent then collects the reports itself (DD4).
- **Case 3** ("The Chats list while they run"): the row reads "{agent} · {N} sub-agents running". **Changed (operator, 2026-12-20):** an unread mark wins over the working dots when no turn is running (DD10); the board showed working for as long as any sub-agent runs.
- **Case 4** ("You send a message first"): a return during the operator's turn is handed to the agent inside it; no second turn starts (DD5).

Pieces with no board (the check-in line, the dock header's background wording, the badge in the smallest window, and the dock's cap line, DD8) are reviewed by the operator in the HAT, on screen in both themes (operator, 2026-12-20: "we can just review the screens in the hat"). No screenshot approval before leg 4's review; a keep-or-change call in the HAT goes through the HAT's fix-vs-feature gate.

---

## Pre-Flight

### Objective

An agent with sub-agents on may finish its reply while sub-agents it started are still running: they run on in the background, the composer is free, the dock lists them with a Background badge, and the Chats list says how many run. When one returns, the agent wakes. If the chat is idle it takes a turn of its own, started by a marked "Sub-agent returned" message that names the returned sub-agents; the agent collects their reports with `wait_for_subagents`. If a turn is running, that turn continues once its answer is done. Returns that come together are taken in one turn. While background sub-agents run, the agent is woken every check-in interval with their status. A self-started turn is untrusted from its first message, and after 20 self-started turns in a row with no message from the operator the chat stops waking itself. The operator stops background sub-agents from the dock without starting a turn; turning the switch off, deleting or purging the chat (squawks 0515 and 0429 folded in), deleting the agent and quitting the app stop them. The tool text tells the agent it may leave sub-agents running, with an eval run against the sub-agents baseline. An operator HAT and a behavior test close the flight.

### Open Questions

- [x] Can the agent end its turn while sub-agents run on? → yes, as the mission describes (operator, 2026-12-20, after first choosing "always wait" on a misunderstanding; DD1)
- [x] Which endings leave sub-agents running? → only a reply that ends normally; an error, a cancel, a sign-in pause, the step limit and running out of room stop them, as today (operator, 2026-12-20; DD1)
- [x] A return while a turn is running? → that turn finishes its answer, then continues in place: one turn, the composer busy throughout, no loop change (operator, 2026-12-20, "finish, then continue"; DD5)
- [x] What does the wake message carry? → the handles and endings only; the agent collects the reports with `wait_for_subagents`, so reports stay tool results (not searched, not in the user's position) (operator, 2026-12-20; DD4)
- [x] Does a check-in wake the agent, and how often? → yes, once per check-in interval while background sub-agents of the chat run (operator, 2026-12-20; DD6)
- [x] A bound on self-started turns? → 20 in a row with no message from the operator; then the chat stops waking itself until the operator writes (operator, 2026-12-20; DD8)
- [x] The operator's Stop? → it ends the whole turn, continuations included, and every sub-agent started in it; background ones from earlier turns run on, stopped from the dock (operator agreed, 2026-12-20; DD7)
- [x] Unattended-turn rules for a self-started turn? → the same tools and secret rules as any turn; the turn is untrusted from its first message (operator agreed, 2026-12-20; DD9)
- [x] The switch turned off? → background sub-agents are stopped as stopped by the operator; a running turn's own sub-agents are left to that turn, as in Flight 1 (operator agreed to stopping background ones, 2026-12-20; scope by the Flight Director; DD11)
- [x] Leaving the chat or closing the window? → no warning; quitting the app stops them, "Stopped when the app closed" (operator agreed, 2026-12-20; DD11)
- [x] A deleted or purged chat? → its sub-agents stop and its running turn is cancelled (squawks 0515 and 0429 folded in) (operator agreed, 2026-12-20; DD11)
- [x] Unread or working in the Chats list? → unread wins when no turn is running; the text still says how many sub-agents run (operator, 2026-12-20; DD10)
- [x] A message the operator sends while a continuation runs? → it waits for the continuation, as any message sent during a turn does (Flight Director, follows from "one turn"; DD5)
- [x] The notice under the reply on board 3? → not built; the dock only (operator, 2026-12-20)
- [x] Eval quota? → approved, the Flight 1 bound of 4,000 Haiku calls (operator, 2026-12-20; DD15)
- [x] HAT? → yes, short, plus the behavior test (operator, 2026-12-20; the `06-hat` leg)

### Design Decisions

**DD1. The turn-end protocol (the spine of this flight).** Five later decisions depend on it, so it is stated once here.
- **The lock hold.** A turn the web app runs under the chat lock is one *hold*: `_locked_message_processing` (`interfaces/web/app.py`) inside `track_turn`. A hold runs one `_process_and_broadcast` call, then zero or more continuations (DD5). From the operator's view a hold is one turn.
- **The hold record travels in a ContextVar, not in `turn_info`.** `_locked_message_processing` creates a `Hold` (in `_subagents_wake.py`: the chat id, the hold's source, its run ids, `last_clean`, the continuation count) and sets a module ContextVar `current_hold` for the hold's body. Nothing else sets it: the REST chat path (whatever `source` its payload sends), `_resume_paused_session` and connector turns run with no hold. `turn_info` keeps today's "passed only when given" rule, so the fixed-signature stand-ins in `tests/test_cancel.py` are untouched.
- **The clean signal, per call.** `_process_and_broadcast` sets `hold.last_clean = False` at the start of every call and `hold.last_clean = True` as the last statement of its `try` body, only when `agent.step` returned without an exception or a cancel, the turn did not pause for a sign-in (`session.agent._deferred_tool_calls is None` after the step), it did not stop at its step limit and its reply did not run out of room. The `except Exception` branch, which sends "Agent error" and returns normally, never sets it. The `finally` cannot tell these cases apart without this flag. A continuation passes no `exclude_user_echo` and no `page`, and gets a fresh per-call `turn_info` holding only `subagent_wake`.
- **The call's `finally` is unchanged in shape.** `subagents_wiring.end_turn(turn_ctx)` stays its last statement (pinned by `tests/test_subagents_wiring_guards.py::test_the_turns_finally_is_synchronous_and_ends_with_the_wiring_call`). The wiring reads `current_hold`: with a hold, it appends `turn_ctx.subagent_runs` to the hold and stops nothing; with none, it stops them as today. `tests/test_subagents_wiring.py::test_every_way_a_turn_ends_stops_its_sub_agents` drives the no-hold path; it is renamed to say so and gains a hold case.
- **The end of the hold.** `_locked_message_processing` wraps the hold's body in `try/except BaseException/finally`, recording whether the body ended by a cancel or an exception, and in the `finally` calls `subagents_wiring.end_hold(hold, leave_running=...)` once, still inside the lock. `leave_running` is true only when the body finished without a cancel or an exception, the last call was clean, and the hold's source is `web` or `subagent` (DD4); never for `routine` or `proposal`. With it true, the hold's runs that are still running become background runs (DD2) and ones still waiting for a slot are stopped as `stopped_with_turn` (a queued run would otherwise start unseen). With it false, every live run of the hold is stopped as `stopped_with_turn`, as today, and the scheduler forgets the hold's runs that returned during it (DD4): a stopped turn wakes nothing.
- **After the lock: a deferred re-check.** The scheduler's `turn_ended(sid)` schedules a re-check of the chat after `WAKE_SETTLE_SECONDS`, never a synchronous one (the calling task is still counted in flight). It is called from a release hook in `sessions/_locks.py` (beside `_turn_end_hook`, run when `track_turn` or `hold_session_lock` releases), from a done-callback `_register_turn_task` adds after `_clear_session_inflight` (covers a task cancelled before it started), and from a done-callback `_schedule_resume` adds after its `_resuming.discard`. The re-check re-arms the check-in timer (DD6) and starts a wake turn if returns are pending (DD4). This covers whatever a hold that did not continue left pending: a routine or proposal hold, a hold past its continuation bound, a wake that found the chat busy, a pause or a resume. Tests go through the real spawn and registration, not a direct call of `_spawn_message_processing`.
- **Connector chats** never have sub-agents (`subagents/tools.py` refuses `CONNECTOR_CHAT`), so connector turns need nothing beyond the release hook.
- Rationale: one place decides, it sees the whole operator-visible turn, and the REST path cannot reach it. Trade-off: the background decision waits for the end of the hold, so the operator's Stop during a continuation also stops the sub-agents their own message started (DD7), which is what "one turn" means.

**DD2. The manager's background set; the dock reads the chat's live runs.**
- `LiveRun` (`subagents/driver.py`) gains `background: bool = False`. `SubagentManager.leave_running(run_ids)` sets it on listed live runs that are started and stops the queued ones (DD1); for an agent the manager has marked off (DD11) it stops them all instead. A run is background from then until it ends; `end_turn` of a later hold never names it (it is not in that hold's runs).
- New reads: `background_ids(session_id)`, `live_count(session_id)` (live runs of the chat, any hold).
- **The dock's set** (`GET …/subagents?current=1`) becomes the chat's live runs (any hold, background included) plus the latest hold's record (`turn_runs`, Flight 2 DD7) for the endings it shows. Each row gains `background: true|false` (true while the live run is background). The record's key becomes the hold (leg 3 of this flight, with DD1): `TurnContext` gains `turn_key`, set from `current_hold` and defaulting to the context itself, and `start_subagent` passes `turn_key=turn.turn_key`, so a continuation's starts join the operator's message's. Recorded: `MAX_STARTS_PER_TURN` (20) counts per call, so a hold may start up to 120, while the record keeps the first `MAX_TURN_RUNS` (20) for the dock's endings.
- **The wake hook.** `_finish`, after the ending's write lands, calls a registered hook `(session_id, run_id)` for **every** run (background or not) whose ending is `done`, `error`, `needs_sign_in`, `step_limit` or `out_of_room`. Not for `stopped_by_operator` (the mission: a stop from the dock starts no turn), `stopped_by_agent`, `stopped_with_turn` or `interrupted`. The scheduler decides what to do with it (DD4). The manager stays web-free (the hook is a plain callable, `None` in tests and the eval harness, so leg 1 lands with it dormant).
- **`sessions_changed`.** The manager pushes the Chats list's change notice whenever a chat's live count changes (a run starts, a run releases), through the same leaf `the_one.db._session_changes.notify_sessions_changed` `track_turn` uses.

**DD3. Reports are claimed, not marked after the fact (Flight 1 debrief recommendation 4).**
- `store.claim_delivered(conn, run_ids) -> list[str]`: inside one `write_transaction`, select the ids with `delivered_at IS NULL`, then `UPDATE … SET delivered_at = ? WHERE delivered_at IS NULL AND id IN (…)`, and return the selected ids. **No `RETURNING`** (`db/repositories.py`: the frozen bundle's SQLite version is not pinned).
- `wait_for_subagents` claims the ended runs it may report **before** it builds its text, as the last await before the pure build (after its `recent_steps` reads), puts only the ids it won in the text, and releases any claimed id the size budget left out (named as "ready, call again"). `store.release_delivered(conn, run_ids)` clears only the given ids; the cancel undo releases only the ids this call won.
- Two takers (a wait in a REST turn and one in a WebSocket turn of the same chat) can no longer both deliver one report.

**DD4. The wake: a scheduler in the web layer, a message that names handles.**
- **The scheduler** is a new module `interfaces/web/_subagents_wake.py` (imports neither `app` nor `api`; `app.py` registers it in its lifespan, as it does `TurnHost`). It holds the `Hold` record and `current_hold` (DD1) and, per chat, two sets and two counters: **returned** (run ids the hook reported, not yet announced), **announced** (run ids named in a wake message or continuation), the check-in timer (DD6) and the self-started count (DD8). It is the one place that decides whether a return is named: the continuation check (DD5), the re-check after a hold (DD1) and the wake builder all take from **returned** minus **announced**, and move what they name to **announced**. A hold that ends with `leave_running` false removes its own runs from **returned** (DD1).
- **The settle window.** On a new returned id it waits `WAKE_SETTLE_SECONDS = 2.0` so returns that come together are named together, then tries to wake.
- **When it may start a turn.** Not while `is_session_busy(sid)` (a turn holds the lock or is in flight), not while the chat's **cached** session is paused for a sign-in (`_sessions.get(sid)`'s agent has `_deferred_tool_calls is not None`), not while a resume runs (`mcp_oauth_flow._resuming`) and not past the cap (DD8). `app.py` passes the scheduler one predicate that checks these. A busy chat keeps its ids: a running hold takes them (DD5); otherwise the deferred re-check after the lock (DD1) retries.
- **Starting it.** The pause is checked on the cached session (`_sessions.get(sid)`) **before** any restore, because `_restore_session` rebuilds a cached chat's agent whenever no turn is running, and a paused chat runs none (verified at `app.py::_restore_session`). If paused, nothing starts. Otherwise the chat is restored through `TurnHost.get_or_restore` as a routine run's is (so config edits apply; an uncached chat cannot hold a pause, since pause state lives only in memory). Then check the predicate and spawn with no `await` in between (the `_schedule_resume` pattern): a new `_spawn_subagent_turn(session, turn_info)` spawns `_spawn_message_processing(session, <placeholder>, "subagent", None, {"subagent_wake": {...}})`, registered through `_register_turn_task` like a routine turn, so the chat shows busy, Stop cancels it and shutdown drains it. ~~`_RoutineTurnHost.spawn_turn` gains the third branch.~~ (Leg 3 design review: the scheduler spawns through its own `spawn` argument and nothing calls the host for a wake, so the host gains no branch.) A chat that is gone, or restored degraded, drops its ids (logged with ids only). Before spawning, the scheduler reads which of the ids still have an undelivered report (`delivered_at IS NULL`) and spawns nothing if none.
- **The message is built inside the lock.** After `_locked_message_processing` holds the lock, it takes the chat's returned-not-announced ids whose reports are still undelivered (a report the agent took with `wait_for_subagents` meanwhile is left out). If none is left (rare after the pre-check), the hold sets `turn.record = False` (the approval precedent), sends no frames and ends: no reply, no unread; it does not count toward the cap. `track_turn`'s start and end pushes may flash the row busy for that instant; accepted.
- **The text names handles, not reports** (operator, 2026-12-20): one fixed sentence, then a line per run: handle, name and ending in the dock's words (no error reason: that is sub-agent-derived text and stays in the wait result), then "Collect their reports with wait_for_subagents(ids=[...])." The reports stay tool results of the agent's own wait: they are not indexed by the chat search (`db/_chat_search.py::extract` indexes user and assistant text only), they keep the wait's sizing and claim, and no sub-agent-derived text sits in the user's position. Cost: one more model call per wake. The ids move to **announced** when the message is built; a wake turn stopped before its step stored the message does not name them again (the reports stay undelivered, reachable by handle). Recorded as accepted.
- **A wake turn's own sub-agents** follow DD1 (its source is `subagent`).

**DD5. A return during a running hold: finish, then continue (operator, 2026-12-20).**
- **Decided before `done`, inside the `try`.** `_process_and_broadcast`, when its call was clean and `current_hold` allows continuations (source `web` or `subagent`, under `MAX_CONTINUATIONS`), asks the scheduler for the chat's returned-not-announced ids with an undelivered report, as the last step of its `try` body (so a cancel there is handled by the existing `except CancelledError` and sends `cancelled`). If there are any, it sends `done` with `continues: true` and leaves them for the hold.
- **The continuation.** The hold's loop (in `_subagents_wake.py`, `run_hold(...)`, called by `_locked_message_processing` with narrow callables) then runs another call with the handles' wake message (DD4's text) and `source="subagent"`, under the same lock and the same `track_turn`; and asks again. At most `MAX_CONTINUATIONS = 5` per hold; anything left is retried by the deferred re-check after the lock (DD1).
- **The client.** `turn-frames.js` treats `done` with `continues: true` as "the reply is drawn, the turn goes on": the composer stays busy, `inFlightSessions` and `ownTurn` stay set, and a message held in the client stays held. Every other `done` consumer decides on `continues` explicitly: `refreshAfterTurn`/`rejoinForUpdate`, `proposalCards.turnEnded`, `fillReceipts.turnEnded`, `refreshSessionList` and `pendingCutOff` act on the hold's last `done` only (the hold's last call is what they describe). The continuation's `user` frame (with `session_id` and `subagent_wake`) is drawn as the returned line (DD10). What the operator sees live matches the stored order after a reload.
- **A message sent meanwhile** waits for the lock as any message sent during a turn does, and runs after the continuation.
- **Stop between calls.** The continuation runs through an `app.py` wrapper that drops the task from `_running_tasks` and resets the cancel token's `running` mark first, so a Stop during the continuation's first awaits (before its `try`) still sends `cancelled` through `_spawn_message_processing`'s handler. Unit tests cover a cancel before the continuation's `try`, one between continuations, and one during the pending-returns read.
- **Each call has its own turn context** (`TurnContext`): fresh note and routine budgets per call, so a hold with five continuations has up to six of each. Recorded.
- **Unread** is recorded once, by `track_turn`'s end hook at the end of the hold.

**DD6. The check-in wake: once per interval while background sub-agents run.**
- Per chat, one timer while the chat has background runs: armed when a run becomes background, re-armed by the deferred re-check after any hold or resume of the chat (DD1), cancelled when no background run is left, when the chat is deleted, purged or reset, when the switch goes off and by the scheduler's `close()`.
- When it fires (`THE_ONE_SUBAGENT_CHECKIN_SECONDS`, default 900), if background runs are live and the self-started cap (DD8) allows, it wakes the agent the same way as DD4 with a check-in message: a line per background run (handle, name, model, how long it has run, its step count) and one fixed sentence: wait for them, stop one with `stop_subagent`, or carry on; you will be told when they return. No tool name and no reason: those are sub-agent-derived text and stay out of the user's position (the wait result carries them). Returns pending at that moment are named in the same message. A busy or paused chat skips the check-in; the timer re-arms at the next re-check (a pause re-arms when its resume ends).
- Cost, recorded: one model call per interval per chat while background runs run, each marking the chat unread; at most four an hour.

**DD7. Stopping background sub-agents.**
- **The dock** lists them with a Background badge; each line's Stop and the dock's Stop all use Flight 2's routes (`stopped_by_operator`), which stop any live run of the chat and start no turn. No new route.
- **The composer's Stop** cancels the running hold (an operator turn, its continuations or a wake turn); `end_hold` with `leave_running` false stops every sub-agent started in that hold. Background runs from earlier holds run on.
- **The agent** can stop one with `stop_subagent` in a later turn (Flight 1); `wait_for_subagents` with handles reports on it.
- **Stop all's count** (squawk 0523, folded in): it counts only the runs the stop path gave a stop state.

**DD8. At most 20 self-started turns in a row (operator, 2026-12-20).**
- The scheduler counts, per chat, wake and check-in turns that ran (an empty wake does not count) since the last hold the operator started (a `web` hold). The count resets when an operator hold starts. At 20, the chat stops waking itself: no wake turn, no check-in. Running background sub-agents carry on, their returns stay pending, and the operator's next message's hold takes them as a continuation (DD5) after its answer.
- **Where it shows: the dock, not the transcript.** Every stored message reaches the model, and the replay drops system messages, so a stored transcript notice would need a new mechanism (possibly in `agent/core.py`). The cap matters only while background runs live, which is exactly while the dock shows. So the dock's current read gains `wakes_paused: true` and the dock draws a muted line under its header: "{agent} stopped continuing on its own. Sub-agents that return are handed over with your next message." (wording settled in the HAT). It survives a reload (it is in the read), and a restart has no background runs.
- Continuations inside an operator hold do not count; the count is in memory.
- Recorded: up to 20 self-started holds of up to 6 calls each, so up to 120 self-started model calls between two messages from the operator.
- Rationale: an unattended loop of self-started turns (a wake that leaves new sub-agents running, which wake it again) had no bound across cycles; the per-turn start cap, the per-chat limit and the step limits bound only one cycle.

**DD9. A self-started turn is untrusted from its first message.**
- The wake and check-in messages carry a new mark, `Message.subagent_wake: {"kind": "returned" | "checkin", "handles": [...], "names": [...]}` (`llm/base.py`), written and read by the codec (`db/codec.py`, both directions, unknown values dropped), emitted by the replay projection (the `routine_spread` block in `codec.py`, so a reloaded chat draws the line: restored events have `source: "restored"`, so the client keys on the mark, the `proposal_event` precedent), and bound before each save by `_bind_turn_user_marks`.
- `TurnContext` (`agent/_context.py`) gains `untrusted_sources: list[str]`. `_process_and_broadcast` sets `["subagent:report"]` on it for a call whose source is `subagent` (a wake turn or a continuation). `agent/taint.py::compute_taint` reads it for the current turn, as it reads `turn.peer` and `turn.routine_sources`, and reads the USER mark for later turns, so a note or routine written in the wake turn itself, and in every later turn of the chat, is flagged. A unit test writes a note inside a wake turn. No change to `agent/core.py`.
- Otherwise a self-started turn is an ordinary turn: the agent's tools, the per-secret tool lists, fresh budgets, the step limit.
- `gleepglorp/outside.py::_typed_text` treats a message with the mark as not operator-typed, and `outside.py::collect`'s skip-current-USER rule also keys on `turn.untrusted_sources` (defense in depth; GleepGlorp has no sub-agents).
- The chat search: `extract` skips USER messages with the mark (model-facing text the transcript does not show), so nothing a wake writes is searched.

**DD10. The transcript, the dock and the Chats list.**
- **The returned line** (board 3, case 2): `transcript.js`'s `addUserEvent` draws an event with `subagent_wake` as a notice, not a bubble (the approval line's precedent): the chip "Sub-agent returned" and "{name} finished · {time}", or "{N} sub-agents returned · {time}"; the check-in kind reads "Check-in · {N} sub-agents still running · {time}". The model-facing text is not shown. A name opens the view (Flight 2's view, by handle).
- **The dock:** a line whose row has `background: true` shows a "Background" badge after the name (the States board); the header reads "Sub-agents · {N} running in the background" when every running line is background; the cap line (DD8) when `wakes_paused`. Stop all unchanged. The testid registry's dock row ("hidden while no run of the chat's latest turn is waiting or running") and the control inventory row are updated.
- **The Chats list** (board 3, case 3, as changed): the list payloads gain `subagents_running` (the manager's `live_count`): `app.py::_session_to_list_payload`, `app.py::_build_session_joined_ok` and `api.py::_session_summary`, through one wiring helper. `instance-render.js::toSessionSummary` carries the key. The row's state: working while `busy` (a turn); otherwise unread when unread; the meta text reads "{agent} · {N} sub-agents running" while the count is above zero, whatever the state. `busy` keeps its meaning, so the composer stays free. The count is pushed on every change (DD2).
- **Unread and viewing** are unchanged: a self-started hold records `reply_seq` once through `track_turn`'s end hook; an open chat is being viewed.

**DD11. What ends background sub-agents, and what the chat says.**
- **The scheduler's drops live in the wiring.** `subagents_wiring.stop_chat`, `reset_chat`, `stop_agent` and `stop_background` each tell the scheduler to drop the chat's (or agent's chats') returned and announced ids, timer and count. Every site below already calls one of them (the retention sweep and `_evict_partial_chats` included), so no site gains its own drop.
- **The switch turned off:** `subagents_api.py::set_agent_subagents` with `enabled: false` calls a new `subagents_wiring.stop_background(name)`: the manager marks the agent off (in memory, synchronously), the agent's **background** runs are stopped as `stopped_by_operator`, and the scheduler drops its chats' wakes. A running hold's own runs are left to that hold (Flight 1: an agent switched off mid-turn can still collect and stop what it started), but when that hold ends, `leave_running` stops them instead of leaving them (DD2), so nothing outlives the switch. Turning the switch on clears the mark. (The manager's `stop_agent`, which stops every live run, is not used here.)
- **Deleting a chat:** both delete sites (WebSocket `delete_session`, `api.py::delete_chat_session`) go through `_evict_deleted_sessions([sid])` after the row is deleted, as agent delete does, so the chat's running turn (a wake turn or a continuation included) is cancelled. Squawk 0515 folded in.
- **Purge now** (`DELETE /api/agents/{name}/chat/sessions`): a new id-returning sibling of `db/_chat_chunks.py::delete_chats_chunked` (as `delete_older_than` returns ids) gives the deleted chat ids, then `_evict_deleted_sessions(ids)`. Squawk 0429 folded in.
- **Purging one chat's messages** (`POST /chat/sessions/{id}/purge`) and **`/reset`**: stop the chat's sub-agents (Flight 1) and drop its wakes. Whether they cancel a running turn is unchanged from today.
- **Deleting the agent:** stops its runs (Flight 1) and drops its chats' wakes.
- **Quitting the app (a clean shutdown):** the scheduler's `close()` is the **first** shutdown step in the lifespan, before `_routine_scheduler.stop()` (cancels its settle tasks, re-checks and timers; afterwards `turn_ended` and the hook are no-ops), so a routine hold cancelled by the shutdown cannot start a wake. A source-order pin beside `test_the_shutdown_drain_follows_the_resume_tasks...` in `tests/test_subagents_wiring_guards.py`. Then the drain ends background runs as `interrupted` with the reason "The app closed while this sub-agent was running." (they belong to no turn); runs still in a hold keep `stopped_with_turn` (Flight 2 DD12). This needs the stop path to accept `interrupted` and to carry a reason past `_finish`'s `reason=None if run.stop_state` rule. The drain waits on the runs' finish tasks (which include the close), bounded at the close timeout plus one second (Flight 2 debrief: `ended` resolves before `aclose`, so waiting on it never covered the close). A drain-order test, as Flight 1 had.
- **A restart:** the startup sweep marks them `interrupted` (Flight 1); no wake.
- **Leaving the chat or closing the window:** nothing happens and nothing warns.

**DD12. The size ceilings.**
- **Extraction planned up front.** The hold record, `current_hold`, the continuation loop (`run_hold`), the empty-wake branch, the pending-returns read and the busy predicate's logic live in `_subagents_wake.py`; `app.py` passes narrow callables (the call wrapper, the frame sender, the session lookup). `app.py` keeps only call lines: the clean flag's two lines, the hold body's `try` and `end_hold`, the `run_hold` call, the `_running_tasks` wrapper, `_spawn_subagent_turn` and the host branch, the `user_event` keys, the `_bind_turn_user_marks` parameter, the `TurnContext` fields, the done-callback, the predicate, the scheduler's registration and `close()`, the list field and the delete sites.
- `app.py` (4041, at its ceiling): **budget 60 lines; divert at 90** (stop and extract more). The ceiling rises by the real count with a reason.
- `api.py` (4856, at its ceiling): the summary field, the delete site and Purge now's eviction: about 8 lines. The switch-off call is in `subagents_api.py`.
- New code: `interfaces/web/_subagents_wake.py`; manager methods; `results.py` texts. `manager.py` is 448 lines; past about 600 the background set moves to its own module. `turn-work.js` (606 of 800) is not touched.

**DD13. Docs, guards and the guide.**
- `SECURITY-MODEL.md` "Sub-agents (Mission 41)": the "Deferred to later flights" line becomes a "Background sub-agents and the wake turn" paragraph: a sub-agent may outlive its turn with the parent's reach and no time limit; what ends it (DD11); wake and check-in turns are unattended turns with the agent's full tool access, untrusted from their first message (DD9), whose messages name handles only (reports stay tool results); at most 20 in a row without the operator (DD8) and one check-in per interval; the per-chat limit still bounds concurrency, nothing bounds background runs across chats; the 0515 and 0429 fixes; the "What does not stop a turn today" sentence is removed.
- `the_one/agents.md` "Sub-agents (M41)" gains the turn-end protocol, the background set, the scheduler, the continuation, the claim and the cap. Project Conventions gain the Flight 2 debrief's two client patterns ("a content-free frame, then a re-read; every path that changes runs sends it" and "hide by a class on a container whose children rewrite their own `hidden`").
- The app guide (`agents.md`, `overview.md` pages of `the_one/gleepglorp/guide/`) says the agent may leave sub-agents running and continues when they return, within the word budgets (no new topic).
- `.env.example`: the `THE_ONE_SUBAGENT_CHECKIN_SECONDS` comment gains the check-in wake.

**DD14. Enumerating tests and sibling surfaces (squawk 0518's checks).**
- Tests that enumerate what this flight changes, each updated in the leg that changes the shape: `tests/test_web_list_sessions_projection.py::test_projection_shape_is_exactly_fourteen_keys` (becomes fifteen), `tests/test_db_api.py::test_session_summary_keys_are_a_subset_of_the_ws_list_payload`, the codec round-trip and unknown-field tests, the replay projection tests, the taint tests (the trusted-tools pin in `tests/test_notes_tools.py` must not move), the turn-frames tests, the dock contract (`test_ui_subagent_dock_contract.py`), Flight 2's DD12 browser test ("working" while a sub-agent runs; changed on purpose: working now means a turn), the drain-order test, the module-size `ALLOWANCE`, `tests/test_api_name_rule.py` (no new route), `tests/test_subagents_wiring_guards.py` (the `finally`'s last statement and the lifespan source-order pins), `tests/test_subagents_wiring.py::test_every_way_a_turn_ends_stops_its_sub_agents` (renamed for the no-hold path, DD1), `tests/test_run_tests_lanes.py` (a lane glob for any new browser file in `scripts/run-tests.sh`), and the `done` consumers in `turn-frames.js` (DD5).
- Sibling surfaces of the new message mark (the routine and proposal marks): the codec, the replay projection, the transcript, the GleepGlorp outside reader (`_typed_text` and `collect`), the chat search's `extract` (skips it), the title derivation (a wake is never a chat's first message), the unread hook. Of the new list key (`busy`, `unread`): the three payload builders and `toSessionSummary`. Of the new turn source (`routine`, `proposal`): `_RoutineTurnHost.spawn_turn`, `turn-frames.js`'s in-flight rule, `transcript.js`'s source prefix. GleepGlorp's agent view lists the switch and limit (Flight 2 DD13), unchanged.

**DD15. The tool text and the eval run (quota approved, 2026-12-20).**
- `start_subagent`'s description drops "any still running when you finish are stopped" and says: wait with `wait_for_subagents` when your reply needs their reports; otherwise you may reply and leave them running, and you will be told when they return (collect the reports with `wait_for_subagents` and their handles) and at each check-in interval while they run (the text does not state the interval: it is `THE_ONE_SUBAGENT_CHECKIN_SECONDS`); one still waiting for a slot when you reply is stopped. `wait_for_subagents`' description gains that a wake message names the returned handles.
- The wake and check-in texts (DD4, DD6) are platform prompt text (model-facing sentences the platform writes; the dock's cap line is not model-facing and is not). They live in `the_one/subagents/results.py`.
- The `evals/subagents/scenarios/` set gains scenarios: "replies and leaves them running when the operator asks for a quick answer", "still waits when its reply needs the reports" and "acts on a wake message" (a scripted wake turn: collects the named reports, then answers). The set changes, so `evals/baselines/m41-subagents.json` is re-recorded on the new set; the old set is also run on the new text for comparison (never compared across sets). Haiku 4.5, n=20; the two local presets for the safety cells; the bound of 4,000 Haiku calls; the reading rule written in the flight log before any run, as in Flight 1. `measure-prompt` records the token cost (`subagents-on`). The eval plan token is re-checked when the leg starts.

**DD16. Verification.**
- Unit and browser tests on the mock provider: a clean reply leaves a running sub-agent running; a cancel, an error, a pause, the step limit, a cut-off, a routine run, a proposal turn and the REST path (with `"source": "web"` in its payload) stop it; a queued one is stopped; a sub-agent that ended during the turn unwaited wakes the agent once (never re-named by later continuations); a dock stop or the agent's own stop wakes nothing; a return with the chat idle starts one wake turn, through the real spawn and registration; two inside the settle window make one; a wake while paused neither rebuilds the agent nor starts a turn, and one while resuming waits for the resume; a Stop between continuations or a later call's error stops the hold's sub-agents (no stale clean flag); the switch turned off during a hold stops that hold's sub-agents at its end; a return during a hold continues it (`done` with `continues: true`, one reply recorded, held client message stays held); a cancel before the continuation's `try` sends `cancelled`; an empty wake records nothing; a wait that took the report first leaves it out; the check-in fires at a short interval and stops when none are left; the cap stops wakes at 20 and an operator message resets it; the switch off stops only background runs; a delete, a purge, Purge now and a reset stop the turn and drop wakes; a clean shutdown ends background runs `interrupted` with the reason and starts no wake; a note written inside a wake turn is flagged; the dock badge; the Chats list count with the composer free and unread winning.
- The behavior test `subagents-background-wake` (drafted with this design): real providers, a background return, a return during the operator's own turn, a check-in at a short interval, Stop all after the reply, the Chats list in a second window.
- The HAT: the operator walks the same with their own providers (re-checked at the leg: the providers' sign-ins can expire).

### Citation Audit

Verified against the working tree at `83242553` (main after PR #450), 2026-12-20; rows marked (cycle 1) were corrected or added after the first Architect review:

| Citation | Status |
|---|---|
| `interfaces/web/app.py::_process_and_broadcast` — its `except Exception` sends "Agent error" and returns normally; its `finally` calls `subagents_wiring.end_turn(turn_ctx)`; a sign-in pause returns normally too (cycle 1) | verified |
| `interfaces/web/app.py::_locked_message_processing` — runs `_process_and_broadcast` inside `async with track_turn(session.id) as turn`; its `except Exception` logs and does not return early (cycle 1) | verified |
| `interfaces/web/app.py::_spawn_web_message` — passes no `turn_info` unless there is a page (cycle 1) | verified |
| `interfaces/web/app.py` REST chat path — `source = payload.get("source", "api")`, takes no chat lock, passes its own `turn_info` (cycle 1) | verified |
| `interfaces/web/app.py::_resume_paused_session` — its own `finally` calls `subagents_wiring.end_turn(resume_ctx)`; it runs with no lock and no `track_turn`; `mcp_oauth_flow._resuming` holds the chat id while it runs (cycle 1) | verified |
| `interfaces/web/app.py::_spawn_routine_turn` / `_spawn_proposal_turn` / `_RoutineTurnHost.spawn_turn` — server turns go through `_spawn_message_processing` and `_register_turn_task`; the host branches on `"proposal" in turn_info` | verified |
| `interfaces/web/app.py::_bind_turn_user_marks` — binds the routine and proposal marks onto the turn's USER message before each save | verified |
| `interfaces/web/app.py::_session_to_list_payload`, `app.py::_build_session_joined_ok`, `api.py::_session_summary` — `busy` from `is_session_busy`; key-subset pins in `tests/test_db_api.py` and `tests/test_web_list_sessions_projection.py` (cycle 1: the joined builder is in `app.py`) | verified |
| `sessions/_locks.py::track_turn` — the turn-end hook runs once in the `finally` when `turn.ran`, `turn.record` and not cancelled; `is_session_busy` is lock held or in-flight | verified |
| `sessions/turn_host.py::TurnHost.get_or_restore` — the seam a server-side starter uses to load a chat with no window | verified |
| `agent/_context.py::TurnContext` — has `peer`, `routine_sources`, `subagent_runs`; `agent/taint.py::compute_taint` reads `turn.peer` and `turn.routine_sources` for the current turn and USER marks for stored messages (cycle 1) | verified |
| `subagents/manager.py` — `_finish` writes `reason=None if run.stop_state`, then `_release` (resolves `ended`), then `notify_changed`, then `aclose`; `_begin` raises on a state outside `STOP_STATES`; `drain(wait_seconds=3.0)`; `stop_agent_nowait` stops every live run of the agent and forgets its turn records (cycle 1) | verified |
| `subagents/driver.py::LiveRun` — a dataclass with `runner` (None while queued), `stop_state`, `finishing`, `holds_slot` | verified |
| `subagents/tools.py` — `submit(..., turn_key=turn)`; the start description says sub-agents still running when you finish are stopped | verified |
| `subagents/wait_tools.py::WaitForSubagentsTool.execute` — builds the text, then marks delivered (`_deliver`); `store.mark_delivered` is `UPDATE … WHERE delivered_at IS NULL`; `store.clear_delivered` clears unconditionally (cycle 1) | verified |
| `db/repositories.py` — the comment "never `RETURNING`" for the unpinned bundle SQLite (cycle 1) | verified |
| `db/_chat_search.py::extract` — indexes user and assistant text only, so tool results (reports) are not searched today (cycle 1) | verified |
| `interfaces/web/subagents_api.py::set_agent_subagents` — writes through `set_agent_settings` and stops nothing | verified |
| `llm/base.py::Message` and `db/codec.py` — the routine and proposal marks, both directions, and the replay projection's `routine_spread` (cycle 1) | verified |
| `static/js/areas/chat/transcript.js::addUserEvent`, `turn-frames.js` (a `user` frame with `source === 'routine'` and a `session_id` marks a turn in flight; `done` frees the composer or sends a held message), `instance-render.js::toSessionSummary` (narrows rows to known keys) (cycle 1) | verified |
| WebSocket `delete_session` in `app.py` and `api.py::delete_chat_session` — neither calls `_evict_deleted_sessions` (squawk 0515); `DELETE /api/agents/{name}/chat/sessions` evicts nothing (squawk 0429) | verified |
| `gleepglorp/outside.py::_typed_text` — decides which messages count as operator-typed (cycle 1) | verified |
| `tests/test_python_module_size.py::ALLOWANCE` — `app.py` 4041 and `api.py` 4856, both equal to their line counts | verified |
| `interfaces/web/app.py::_restore_session` — rebuilds a cached session's agent unless a turn is processing or in flight, so a paused chat's agent is rebuilt (cycle 2; squawk 0526) | verified |
| `sessions/_locks.py` — `_turn_end_hook` / `set_turn_end_hook` exist; `track_turn` and `hold_session_lock` are the two lock holders (cycle 2) | verified |
| `subagents/tools.py` — `CONNECTOR_CHAT` refuses a start in a chat a connector owns (cycle 2) | verified |
| `db/_chat_chunks.py::delete_chats_chunked` and `db/repositories.py::delete_older_than` (returns the deleted ids) (cycle 2) | verified |
| `mcp_oauth_flow._schedule_resume` — adds the id to `_resuming` and discards it in a done-callback (cycle 2) | verified |

### Prerequisites

- [x] Flights 1 and 2 merged (PRs #443, #451); squawk 0518's prompt checks on `main` (PR #450).
- [x] Eval quota approved (operator, 2026-12-20). The eval plan token is re-checked when leg 5 starts.
- [ ] The operator sets up two providers on the HAT's scratch instance (as for Flight 2: Claude Oauth with Haiku 4.5, and Ollama), re-checked when the HAT starts.
- [ ] The behavior test's apparatus (two browser contexts, the scratch instance with `THE_ONE_SUBAGENT_CHECKIN_SECONDS=120`) probed before the HAT.
- [ ] The test map does not cover Flight 1's server files (deferred to the mission's end, operator 2026-12-20): every gate in this flight carries a specific query, and each leg names the tests that cover its code.

### Pre-Flight Checklist

- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete — every code-asserting design decision verified
- [ ] Prerequisites verified
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach

The server first: the manager's background set, its hook and the claim (leg 1), with the stops of DD11 that live in the manager and the routes. Then the turn-end protocol, the mark and its taint (leg 2), after which sub-agents can outlive a reply. Then the scheduler, the wake and check-in turns, the continuation and the cap (leg 3). Then the browser (leg 4), the tool text and the eval run (leg 5), and the HAT with the behavior test (leg 6).

### Checkpoints

- [ ] A clean reply leaves running sub-agents running; every other ending stops them; a queued one is stopped; the REST path never leaves any.
- [ ] A return with the chat idle starts one marked wake turn naming handles; returns inside the settle window share it; a report taken by a wait is not announced; nothing wakes during a pause or resume.
- [ ] A return during a hold continues it, with `continues: true`; one reply recorded; a Stop at any point sends `cancelled`.
- [ ] The check-in wakes the agent at the interval while background runs run, and stops when none are left; the cap stops wakes at 20.
- [ ] The switch off, a delete, a purge, Purge now, a reset, an agent delete and a clean shutdown each end what they should with the right state, and no wake follows.
- [ ] A note written in a wake turn, or later, is flagged.
- [ ] The dock badge and cap line, the returned and check-in lines and the Chats list text render in both themes and the smallest window.
- [ ] The eval run passes the reading rule; the baseline is re-recorded.
- [ ] The behavior test passes; the HAT is walked.

### Adaptation Criteria

**Divert if**:
- The continuation or the clean signal cannot be done without changing `agent/core.py`.
- `app.py` would grow past 90 lines in this flight (DD12): stop and move more into `_subagents_wake.py` first.

**Acceptable variations**:
- The settle window's length, the continuation bound and the texts' wording.
- The background set in its own module if `manager.py` grows past about 600 lines.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned
> and created one at a time as the flight progresses.

- [ ] `01-background-runs` — the manager's background set, reads, the agent-off mark, live-count push and the dormant wake hook (DD2), the claim and the wait's change (DD3), Stop all's count (DD7), the manager and route side of DD11 (switch off, delete with 0515, Purge now with 0429, purge, reset, the `interrupted` stop with its reason and the drain). Lands on its own: the hook is `None`, `leave_running` is driven by unit tests only, `background` is never set in the app. High risk (lifecycle).
- [ ] `02-turn-end-and-mark` — the turn-end protocol (DD1: `Hold`, `current_hold`, the per-call clean flag, `end_hold`; the release hook and done-callbacks moved to leg 3 at leg design), the record keyed by the hold (`TurnContext.turn_key`, DD2), the mark, codec, replay, search skip and taint (DD9), the Chats list field (DD10). After it, clean replies leave sub-agents running; nothing wakes yet. High risk (lifecycle, a shared message shape).
- [ ] `03-wake-and-continue` — the release hook and done-callbacks (DD1), the scheduler (DD4), the wake turn, the continuation and `continues` (DD5, server side), the check-in (DD6), the cap and `wakes_paused` (DD8), the wiring's drops and the shutdown order (DD11), the threat model and agents.md (DD13). High risk (lifecycle, security).
- [ ] `04-background-in-the-browser` — the returned and check-in lines, the dock's badge, header and cap line, the Chats list state and text, `turn-frames.js`'s `continues` and every `done` consumer (DD5, DD10), the guide pages. The pieces with no board are reviewed in the HAT.
- [ ] `05-tool-text-and-evals` — the descriptions, the wake and check-in texts' final wording, the scenarios and the eval run, the baseline (DD15).
- [ ] `06-hat` — the operator's walk, including the screens with no board in both themes and the smallest window, and the behavior test `subagents-background-wake`.

---

## Post-Flight

### Completion Checklist

- [ ] All legs completed
- [ ] Code merged
- [ ] Tests passing
- [ ] Documentation updated

### Verification

- The standard gate per leg and a flight-level gate with a flight-level query (`make gate QUERY='...'`).
- The eval run against the re-recorded baseline (DD15).
- `/mission-control:behavior-test subagents-background-wake` passes.
- The operator's HAT.
