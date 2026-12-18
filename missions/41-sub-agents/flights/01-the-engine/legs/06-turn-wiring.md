# Leg: turn-wiring

**Status**: completed
**Flight**: [The engine](../flight.md)

## Objective

In the running app, every way a turn can end stops the sub-agents that turn started, and every way a chat can be deleted, purged or reset stops and clears its sub-agents, with a startup sweep and a shutdown drain; a browser flow shows an agent starting two sub-agents on another provider, waiting, replying, and being stopped.

## Context

- Flight decisions this leg implements: **DD13** (the web layer's side: the turn's end, the resume path, the delete, eviction, purge, Purge now and `/reset` sites, startup, shutdown) and the rest of **DD16** (`SECURITY-MODEL.md`, the `CLAUDE.md` pointer, the remaining `agents.md` part). Read DD13 in full first.
- **The web layer never waits for a stop** (decided at this leg's design review, 2026-12-17, and noted in DD13). The manager's stop has two parts: a synchronous first part (set each run's stop state, take it out of the queue, cancel its task) and a tail the manager holds itself (wait for the runs to end, write the ending for any that did not). Every web call site runs the first part and returns; none awaits the tail. Why:
  - an `await` in the turn's `finally` sits before the turn's save and its `done` frame, so a Stop landing in it would lose the save and leave the browser "thinking" (the task is already marked running, so no `cancelled` frame is sent for it);
  - an awaited stop would hold the chat's lock, or the WebSocket's receive loop, for the stop's 5-second wait plus a 5-second close per stuck run;
  - the guarantee that matters at the site is already given by the first part: no listed run can make another model call or start from the queue. The record catches up within the tail's wait.
  So a row can read `running` for a moment after its turn's `done` frame; tests await the returned tail or the test world's settle before they read rows.
- Legs 4 and 5 landed the manager and the four tools. The manager today: `get_manager()`; `async end_turn(run_ids)`; `async stop_run(session_id, run_id, state) -> bool`; `async stop_chat(session_id, state=STOPPED_WITH_TURN) -> int`; `async stop_agent(agent_name, state=STOPPED_WITH_TURN) -> int`; `async sweep_startup() -> int`; `async drain(wait_seconds=3.0)`; `live_ids(session_id=None)`; `ended_future(run_id)`; internally `_begin_stop` (the synchronous part) and `_stop_tail` (the held tail). This leg adds the no-wait entry points; it does not change what the awaited ones do.
- **Room.** `the_one/interfaces/web/app.py` (4029 lines) and `api.py` (4851) are each exactly at their size ceiling. The wiring's logic lives in one new small module so each call site is one line; each ceiling is raised by exactly the lines added, with a reason.
- Two things stay as they are, by decision (DD13): deleting one chat does not cancel that chat's running turn (squawk 0515), and Purge now does not stop a turn either (squawk 0429). This leg stops the sub-agents at those sites; it does not fix the turn.
- The operator's Stop needs no new path: it cancels the turn task, a blocked `wait_for_subagents` raises the cancel, and the turn's `finally` runs. `_cancel_session_tasks` is unchanged.
- This leg changes no platform prompt text: no tool description, schema or prompt edit. If a test seems to need one, stop and report.

## Inputs

- Legs 1 to 5 landed (uncommitted); the last gate green.

## Outputs

- `the_one/subagents/manager.py`: the no-wait entry points.
- `the_one/interfaces/web/_subagents_wiring.py` (new) and one-line call sites in `app.py` and `api.py`.
- `SECURITY-MODEL.md` "Sub-agents (Mission 41)"; the `CLAUDE.md` pointer; `the_one/agents.md`.
- Unit tests on the web paths; a browser flow in the `chats` lane.

## Acceptance Criteria

**The manager's no-wait entry points**

- [ ] `end_turn_nowait(run_ids)`, `stop_chat_nowait(session_id)` and `stop_agent_nowait(agent_name)` are synchronous. Each runs the stop path's first part for its runs (first stopper wins, queue removal, task cancel) and starts the same manager-held tail the awaited calls use, returning that task, or `None` when it found nothing to do (no listed id, or no live run and nothing that could be a live row). The awaited `end_turn`, `stop_chat` and `stop_agent` are unchanged in behaviour and are these plus an await of the tail. Leg 4's tests pass untouched.
- [ ] `end_turn_nowait` still covers a listed id that has no live run but may have a live row (the tail writes that row's ending), and skips an id with no row.
- [ ] `stop_chat_nowait` for a chat with no live run spawns no task (the daily purge sweep can pass thousands of ids).

**The wiring module** (`the_one/interfaces/web/_subagents_wiring.py`)

- [ ] Its functions catch and log their own exceptions (ids only, never a cancel), so every call site is one line with no `try`:
  - `end_turn(turn)`: synchronous; returns at once when `turn.subagent_runs` is empty (before touching the manager), else `end_turn_nowait`;
  - `stop_chat(session_id)`, `stop_agent(name)`: synchronous, the no-wait calls;
  - `async reset_chat(session_id)`: `stop_chat`, then delete the chat's runs in one `write_transaction` (`delete_for_chat` is a plain statement for the caller's transaction);
  - `async startup_sweep()`, `async shutdown_drain()`: the manager's `sweep_startup()` and `drain()`.
- [ ] It imports neither `app` nor `api`.

**The turn's end**

- [ ] `_process_and_broadcast` keeps the `TurnContext` it creates, and its `finally` becomes: reset `current_turn`, then `subagents_wiring.end_turn(turn_ctx)`. No `await` is added to that `finally`. This covers a finished reply, an agent error, the operator's Stop and a routine run's time limit (both arrive as a cancel of the turn task), a turn that pauses for an MCP sign-in (the pause leaves the `try` normally), and the REST chat path (the same function, no lock).
- [ ] `_resume_paused_session` does the same in its own `finally`, after its two resets, for sub-agents the resumed turn starts.
- [ ] The turn's own ending is exactly as today: its messages are saved, its `done` or `cancelled` frame is sent and its lock is released in the same order and at the same points. A double Stop, a Stop that lands just as the reply finishes, and a Stop followed by a chat delete each leave the chat usable (the composer enabled, the turn saved or cancelled as today) and no run live after a settle.
- [ ] A turn stops exactly its own: a REST turn's end leaves a concurrent WebSocket turn's sub-agents in the same chat running, and a bare `wait_for_subagents` in one turn does not take the other turn's reports.
- [ ] After each of those endings and a settle: no row of that turn is `waiting` or `running`; each row that was live is `stopped_with_turn` with its steps kept; every sub-agent's provider client is closed.
- [ ] **A pause mid-message** (DD13, corrected): one assistant message carries two starts, then an MCP call that needs a sign-in, then a wait. The pause stops both sub-agents. The resumed turn has a fresh `TurnContext`, so its bare `wait_for_subagents` says there is nothing to wait for and that earlier sub-agents can be named; a wait naming the two handles reports both as stopped with the turn at once. One test, both cases.
- [ ] A routine run whose agent starts sub-agents and waits for them records its run as today for a normal reply (`ok`); one cut by its time limit records as today for a timeout (`failed`, the timeout reason) and leaves none running after a settle. The tests in `tests/test_routines_runner.py` that pin outcomes pass untouched.
- [ ] **Every `agent.step(` and `resume_after_auth(` call site under `the_one/`** is listed in `agents.md` with whether a sub-agent can be started there and what ends it: `interfaces/web/app.py` (the turn and the resume, ended by the wiring; two self-test turns, a start refused: no chat id), `connectors/inbound.py` (refused: the turn has a peer, and the chat has a platform), `interfaces/cli.py` (refused: no turn context, and its factory has no store), `subagents/driver.py` (a sub-agent has no sub-agent tools). A unit test (an AST scan with `tests/_source_scan.py`, as `tests/test_db_write_lock.py` scans) compares the per-file counts of those calls under `the_one/` with a list, and fails when a site appears that is not in it.

**Delete, purge, reset** (each call synchronous, outside any `write_transaction` and outside `_sessions_lock`)

- [ ] `stop_chat(session_id)` first, then the existing delete: the WebSocket `delete_session` action (before the `_sessions_lock` block); `DELETE /api/chat/sessions/{id}`; `POST /api/chat/sessions/{id}/purge` (the purge then deletes the runs, leg 2).
- [ ] `stop_agent(name)` first: `DELETE /api/agents/{name}/chat/sessions` (Purge now, before `delete_all_for_agent`), and the agent delete route (before the store's delete).
- [ ] `_evict_deleted_sessions`: `stop_chat` for each id, after the turn tasks are cancelled and waited for and before the `session_deleted` broadcast. This is the stop for the paths that delete first (the agent delete cascade, the chunked deletes' partial-failure eviction, the daily purge sweep): the rows are already gone, the call cancels the live tasks, and their clients close.
- [ ] The three `/reset` sites (the REST chat path, `POST /api/chat/reset`, the WebSocket loop) call `await subagents_wiring.reset_chat(session.id)`: after it the chat's record is empty and its next sub-agent is `s1`.
- [ ] After each site and a settle: no task of that chat is running, no client is open, and (where the chat survives) no row is live. A step or ending write that lands after a delete or a reset is a quiet no-op (leg 4's backstop), with no error-level log.

**Startup and shutdown**

- [ ] Startup: `await subagents_wiring.startup_sweep()` immediately before the routine scheduler block (`_routine_runner.registry.reopen()` / `_routine_scheduler.start()`), so every `waiting` or `running` row left by a stopped app reads `interrupted` with its reason and a catch-up routine run's fresh sub-agents are not swept. A failure is logged and never blocks boot. The order is pinned by a source-order test in the pattern of `tests/test_lifespan.py::test_warm_up_scheduled_after_connector_manager_start_in_source`, and the behaviour by a test of the sweep on seeded rows.
- [ ] Shutdown: `await subagents_wiring.shutdown_drain()` immediately after the in-flight resume tasks are cancelled and gathered and before `_viewing_reg.drain_marks()`, so every ending is written before the reaper, session-registry, MCP pool and database drains. Pinned by a source-order test.

**The browser flow** (`tests/browser/test_flow_chats_subagents.py`: it matches the `chats` lane's pattern and none of its sub-lanes)

- [ ] Setup from `app_clean` with `seed_mock_provider` / `seed_mock_agent`: two parent agents, each on its own mock provider with its own script (a script is per provider row and restarts at each user message), and two sub-agent mock providers, one fast and one slow (many chunks with `delay_ms`). Each parent's switch is turned on through `PUT /api/agents/{name}/subagents` before its chat starts. Every scripted `start_subagent` call names both `provider` and `model`.
- [ ] As state transitions:
  1. [idle] → [running] → [replied], first parent: the operator sends a message; the scripted parent calls `start_subagent` twice on the fast provider, then `wait_for_subagents`, then replies with fixed text. The turn's work shows the three kinds of tool call, and the `wait_for_subagents` result shown there holds both reports; the read route (`GET /api/chat/sessions/{id}/subagents`, with the credential helper) lists two runs on the fast provider, `done`, each with a report and `delivered_at`; the composer is enabled; no error messages.
  2. [idle] → [running] → [stopped], second parent: its script starts two sub-agents on the slow provider and waits. Once the `wait_for_subagents` call shows in the turn's work, the operator presses Stop (`chat-stop-btn`); the stopped marker shows (`chat-stopped`); the read route, polled, shows both `stopped_with_turn`; the composer is enabled; no error messages.
- [ ] No addition to `the_one/llm/mock.py` (the design review found it scripts tool calls with arguments, per-provider scripts and chunk delays today). No snapshot assertions.

**Docs**

- [ ] `SECURITY-MODEL.md` gains `## Sub-agents (Mission 41)` between `## Routines (Mission 33)` and `## Ollama library and registry fetches`, covering each point DD16 lists: a sub-agent runs with the parent's full tool access under the parent's name; what is removed from it (notes, routines, self-configuration, starting sub-agents, the persona); the operator-owned switch and limit and the route that sets them; the per-chat limit as the first bound on concurrent model runs; reports are untrusted; the four tools are refused for secrets; what is shared (MCP connections, terminal sessions and the cap concurrent sub-agents can overshoot (squawk 0514), the workspace, a connector-bound parent's platform sender, the parent chat's images); a sign-in ends it; a turn's end stops its sub-agents, and what does not stop a turn today (squawks 0515, 0429); the same recorded gap as routines (an agent with shell access can read the operator credential); what is deferred to Flights 2 and 3.
- [ ] `CLAUDE.md`: `"Sub-agents (M41)"` is added to the list of section names inside the existing "Secrets, self-configuration, routines" bullet. A few words, no new paragraph.
- [ ] `the_one/agents.md` "Sub-agents (M41)" gains: the wiring module; each call site and why it is where it is; why no site waits; the startup and shutdown positions; the `agent.step` call-site list; and the accepted gaps:
  - a row can read `running` briefly after its turn's `done`;
  - the web-session idle reaper skips only chats whose lock is held, so a REST turn (DD13) or a resumed turn (neither takes the lock) that waits on sub-agents with no window open can have its parent agent closed under it;
  - an agent renamed while its sub-agents run: `stop_agent` matches the name the run was started under, so Purge now under the new name misses them until their next step write ends them quietly;
  - a REST turn that starts a sub-agent after the shutdown drain;
  - the daily purge sweep's id list can include a chat that is still active, whose sub-agents are then stopped (it already cancels that chat's turn).
- [ ] The app guide is unchanged (no page, form or label changes).

**Pins, gate**

- [ ] `tests/_platform_prompt_pins.py`, `DEFAULT_MEASURE_PROMPT_FINGERPRINT`, the trusted-tools pin and the eval freeze digests are unchanged.
- [ ] `tests/test_python_module_size.py`: the `app.py` and `api.py` ceilings are raised by exactly the lines the final diff adds (expected about 10 and 5), each with its reason; no other ceiling moves.
- [ ] `ruff check` and `ruff format --check` pass; the `chats` lane is run once by hand and its pass count and wall time recorded; `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes with its query and `capped:` / `left out:` lines in the flight log. If the gate's last line asks for `make gate-full`, say so in the report (do not run it; the Flight Director runs it once for the flight).

## Verification Steps

- Unit tests drive the real web functions with the existing patterns: `tests/test_cancel.py` (a stub `Session` through `_process_and_broadcast` and `_spawn_message_processing`), `tests/test_app_websocket_pause_resume.py` and `tests/test_resume_records_reply.py` (`_resume_paused_session`), `tests/test_ws_start_session.py` (`FakeWebSocket` with `delete_session`, `cancel` and `/reset` scripts), `tests/test_agent_delete_cascade.py`, the `routine_app` fixture of `tests/test_routines_runner.py`, and the routes through the shared API app. Parents are real `Agent`s on the scripted LLM of `tests/_subagent_env.py`; sub-agents are its scripted fakes that block on an event or sleep briefly. Each ending in "The turn's end" is one parametrized case. Use leg 5's real tools where the case is about the tools (the pause case, the turn-scoping case), and the test world's launch helper where it is only about the wiring.
- Tests await the tail task the no-wait call returns, or the test world's settle, before reading rows or clients.
- Falsify once each, by editing and restoring by editing, and report yes or no per test: the wiring call in the turn's `finally` (the Stop case must then leave a run live); the resume path's call; one delete site's `stop_chat`; the reset's delete; the startup sweep's position; the call-site guard (add a scratch `agent.step(` call in a scratch module under `the_one/`, see it fail, remove the module).
- Browser: `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/browser/test_flow_chats_subagents.py -m browser -x --timeout 60` while iterating; then the `chats` lane; then the gate.

## Implementation Guidance

1. **Read first.** DD13 and DD16; legs 4 and 5's flight-log entries; `the_one/subagents/manager.py` (`_begin_stop`, `_stop`, `_stop_tail`, `drain`). Code: `_process_and_broadcast` in full, `_resume_paused_session`, `_spawn_message_processing`, `_cancel_session_tasks`, `_evict_deleted_sessions`, the lifespan's startup and shutdown blocks, the three `/reset` sites, the routes in `api.py`, `routines/runner.py::run_routine`.

2. **The shape of `_process_and_broadcast`** (from the design review; confirm as you read): `turn_token = current_turn.set(TurnContext(...))`; a nested `_save_and_notify_cancel`; then `try:` around `session.agent.step(` (the pause `break` is inside it); `except asyncio.CancelledError:` (partial text, `await _save_and_notify_cancel()`, `raise`); `except Exception` (log, "Agent error" frame); `finally: current_turn.reset(turn_token)`. Nothing awaits between the `set` and the `try`. On a finished reply the `finally` runs before the save and the `done` frame. Name the context (`turn_ctx = TurnContext(...)`), set it, and add the one synchronous call after the reset.

3. **Imports.** `app.py` imports the wiring as it imports `_catalog_refresh`; `api.py` may import it at the top (the wiring imports neither).

4. **The reset's delete** uses `write_transaction` from `the_one.db._write_lock` (`tests/test_db_write_lock.py` forbids a bare commit).

5. **Site by site**, as a table in the flight log: site, the call added, the lines it cost, the test that covers it.

6. **The browser flow's scripts.** A mock provider's `responses` entry is chosen by the count of tool messages after the last user message. With one `start_subagent` call per assistant message the parent's entries are: start, start, wait, final text. Leave `stream_chunks` unset on a parent (with it set, a response's own content is ignored). For the slow provider, about 40 chunks at 700 ms each gives time to press Stop; a cancel unwinds the delay at once. The four tools are in no built-in list, and the transcript renders an unknown tool name as an ordinary call.

7. **Gate.** Query suggestion: `'the web chat turn now stops its sub-agents in its finally, on a finished reply, an error, Stop, a pause and a routine time limit; chat delete, purge, Purge now, reset, agent delete, startup and shutdown call the sub-agent manager; chat turns, Stop, MCP sign-in resume, routine runs, chat deletion and app shutdown could break'`.

## Edge Cases

- **A turn with no sub-agents**: the wiring call returns before touching the manager, so the many existing tests that drive stub sessions are unaffected.
- **A turn ended while a sub-agent is queued**: the queued run ends `stopped_with_turn` and is never started.
- **`/reset` while a turn is waiting on sub-agents**: the runs stop and their rows are deleted; the turn carries on as `/reset` mid-turn does today. Assert only that the turn continues and no run is live (the wait's wording is leg 5's).
- **A chat deleted by another window while its sub-agents run**: stopped at the delete site; anything missed ends quietly.
- **Shutdown with a wait in progress**: the turn task is cancelled first, its `finally` stops its runs, and the drain waits for the endings.
- **A new turn starts while the last turn's sub-agents are still unwinding**: its starts queue behind them if the limit is reached, and run when the slots free.

## Files Affected

- `the_one/subagents/manager.py` - the three no-wait entry points
- `the_one/interfaces/web/_subagents_wiring.py` - new
- `the_one/interfaces/web/app.py`, `the_one/interfaces/web/api.py` - one-line call sites
- `SECURITY-MODEL.md`, `CLAUDE.md`, `the_one/agents.md`
- `tests/test_subagents_wiring*.py` - new (the web paths, the call-site guard, the source-order pins)
- `tests/browser/test_flow_chats_subagents.py` - new
- `tests/test_python_module_size.py`

## Citation Audit

Checked by the Flight Director against the working tree on 2026-12-17, and by the Developer design review of the same day with legs 1 to 4 landed (rows marked R). Line numbers move; symbols are the anchor.

- `app.py::_process_and_broadcast` - the shape in guidance step 2; on a finished reply or an error the `finally` runs before `tag_post_step_visibility`, the save, the usage write and the `done` frame; on a cancel the `cancelled` frame is sent before the `finally`; a pause leaves the `try` by `break` and returns with no `done`; the REST `chat()` handler calls it directly and takes no lock (R) - verified
- `app.py::_spawn_message_processing` - skips `_notify_cancelled_once` for a task already in `_running_tasks`, so a cancel raised after the turn's `try` sends no `cancelled` frame (R) - verified
- `app.py::_resume_paused_session` - sets `current_chat_session_id` and a fresh `TurnContext(peer=None, session_id=session.id)`; its `done` frame is sent inside the `try`; `finally: current_turn.reset(turn_token); current_chat_session_id.reset(csid_token)`; the save follows; it takes no chat lock (R) - verified
- Routine runs - `routines/runner.py::run_routine` → the host's `spawn_turn` → `_spawn_routine_turn` → `_spawn_message_processing` → `_process_and_broadcast` with `routine` in `turn_info`; the limit is `asyncio.wait({task}, timeout=...)`, then `task.cancel()`, then a 5-second wait; a timed-out run is classified `failed` whether or not the task has finished unwinding (R) - verified
- `app.py::_cancel_session_tasks`, `_evict_deleted_sessions` - as in the first draft; `_evict_deleted_sessions` also serves `_evict_partial_chats` and the daily sweep (`retention.run_purge_sweep`) (R) - verified
- `app.py` WebSocket `delete_session` - `_viewing_reg.clear_shows_if`, an `async with _sessions_lock` block, then `repo.delete(sid)`; cancels nothing and does not close the cached agent (an existing leak, not this leg's) (R) - verified
- `app.py` `/reset` - three sites, each `agent.reset()`, `history.clear()`, title reset, a "Context cleared." frame, `_save_session_to_db`, `clear_unread_via`; none takes a lock (R) - verified
- `app.py::lifespan` - the routine scheduler block is the last startup step before `yield`; at shutdown: the routine scheduler stops, in-flight turn tasks then resume tasks are cancelled and gathered, `_viewing_reg.drain_marks()`, the watch and indexing managers, the web-session reaper drain, the purge loop drain, the catalog refresh drain, the session registry drain, the MCP pool drain, `close_connection()` (R) - verified
- `app.py::_reap_web_sessions_once` - skips sessions with subscribers or whose lock is held (R) - verified
- `api.py` - `delete_chat_session` (`repo.delete`), `delete_agent_chat_sessions` (`repo.delete_all_for_agent(name)`, chunked, returns counts), `purge_chat_messages` (`repo.purge_messages`); the agent delete route deletes through the store, then calls `_evict_deleted_sessions(chat_ids)` (R) - verified
- `agent.step(` / `resume_after_auth(` under `the_one/`: `connectors/inbound.py` (1), `interfaces/cli.py` (1), `subagents/driver.py` (1), `interfaces/web/app.py` (4: the turn, the resume, two self-tests) (R) - verified
- `the_one/llm/mock.py::MockProvider` - config per provider row: `models`, `response`, `responses` (chosen by the count of tool messages after the last user message, clamped to the last entry), `stream_chunks`, `delay_ms` (between chunks); a response can carry `tool_calls` with arguments (R) - verified
- `scripts/run-tests.sh` - `test_flow_chats_subagents.py` matches `chats_pat` and no sub-lane pattern (R) - verified
- `tests/browser/seeders.py::seed_mock_provider`, `seed_mock_agent`; `browser._credential_registry.auth_headers_for`; `_chats.current_session_id`, `_chats.turn_texts`; test ids `chat-stop-btn`, `chat-stopped` (R) - verified
- `SECURITY-MODEL.md` - `## Routines (Mission 33)` followed by `## Ollama library and registry fetches`; no test pins its headings (R). `CLAUDE.md` - the "Secrets, self-configuration, routines" bullet lists `agents.md` section names (R) - verified
- `tests/test_python_module_size.py::ALLOWANCE` - `"interfaces/web/api.py": 4851`, `"interfaces/web/app.py": 4029` - verified
- `the_one/subagents/manager.py` - the signatures under Context; `_begin_stop` runs before the first await of `_stop`; `_stop_tail` waits on ended futures, then awaits each unfinished run's finish task; `_release` resolves the ended future before the client's close (R) - verified
- Leg 5's tools, as landed (re-checked 2026-12-17 against its report and flight-log entry): `start_subagent` and `list_subagent_models` in `the_one/subagents/tools.py`, `wait_for_subagents` and `stop_subagent` in `the_one/subagents/wait_tools.py`; `start_subagent(name, task, provider?, model?)` refuses a `provider` without a `model`, and returns one line such as `Started s1 "label" on <provider> / <model>: running.`; a bare wait with no runs on the turn says there is nothing to wait for; `wait_for_subagents` and `stop_subagent` need a turn context with a chat id; `TurnContext.subagent_runs` exists; test apparatus in `tests/_subagent_tools_env.py` and `tests/_subagent_env.py` - verified

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
