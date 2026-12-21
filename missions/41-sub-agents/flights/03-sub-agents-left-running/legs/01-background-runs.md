# Leg: background-runs

**Status**: completed
**Flight**: [Sub-agents left running](../flight.md)

## Objective

The manager and route side of background sub-agents, landed with nothing in the app making a run background yet: the manager can mark a chat's running runs as background, report them, stop a switched-off agent's runs instead of leaving them, call a (still unregistered) wake hook on each returning ending and push the Chats list's change notice when a chat's live runs change. Reports are claimed before the wait builds its text. Stop all counts only what it stopped. Turning the switch off stops background runs. Deleting a chat (both sites) and Purge now cancel the chats' running turns. A clean shutdown ends background runs as `interrupted` with their own reason and waits for their clients to close. No browser code, no turn-end change, no scheduler.

## Context

- Flight decisions this leg implements: **DD2** (all of it except "the record's key becomes the hold", which is leg 2), **DD3**, **DD7**'s Stop all count (squawk 0523), and from **DD11**: the switch off (the manager side and the route call), the two delete sites (squawk 0515), Purge now (squawk 0429), and the drain (`interrupted` with a reason, the finish-task wait). Read them in the flight spec; this leg does not restate their rationale.
- Not in this leg: `Hold`, `current_hold`, `end_hold`, the clean flag (leg 2); the scheduler, its drops at the wiring's stop functions and `close()` (leg 3); the list payload field (leg 2); anything under `static/` (leg 4); tool descriptions (leg 5).
- After this leg, nothing in the app calls `leave_running` and no hook is registered: `background` is never true outside unit tests. The leg lands and passes the gate on its own.
- Flight 1 and 2 rules that bind here: first ending wins and late writes end quietly; stop by recording first and waiting second; **no manager call and no broadcast inside a `write_transaction`**; the store's write lock is not re-entrant; code in `the_one/subagents/` imports nothing from `the_one/interfaces/`; every `_subagents_wiring` function catches and logs its own failure and waits for no stop.
- Unit apparatus: `tests/_subagent_env.py` (`ScriptLLM` with delay and hold, `make_world`), `tests/_subagent_tools_env.py`, the autouse `_reset_subagent_manager` (`tests/conftest.py`), `tests/test_subagents_api.py`, `tests/test_subagents_live_api.py` (API-client fixtures use `tests/_api_app.py::shared_app()`), `tests/test_subagents_wiring.py`, `tests/test_subagents_wiring_guards.py`.
- The test map does not cover Flight 1's server files (deferred to the mission's end): the gate's query must name this leg's files and behaviours, and the leg's own edited tests are picked as edited tests.

## Inputs

- `flight/03-sub-agents-left-running` at `57c9a011` (main `83242553` plus the design commit).
- `interfaces/web/app.py` 4041 and `api.py` 4856 lines, both at their `ALLOWANCE` ceilings (`tests/test_python_module_size.py`).

## Outputs

- `the_one/subagents/driver.py`: `LiveRun.background`, `LiveRun.stop_reason`.
- `the_one/subagents/manager.py`: `leave_running`, `background_ids`, `live_count`, the agent-off mark, the wake hook, the live-count push, the `interrupted` stop with a reason, Stop all's count, the drain.
- `the_one/db/_subagent_runs.py`: `claim_delivered`, `release_delivered` (replacing `mark_delivered` and `clear_delivered`).
- `the_one/subagents/wait_tools.py`: claim before build.
- `the_one/interfaces/web/_subagents_wiring.py`: `stop_background`, `allow_agent`.
- `the_one/interfaces/web/subagents_api.py`: the switch's calls; `?current=1`'s set and the `background` key.
- `the_one/interfaces/web/app.py`: the WebSocket delete site.
- `the_one/interfaces/web/api.py`: the REST delete site, Purge now.
- `the_one/db/repositories.py`: Purge now's ids.
- Squawks 0515, 0429, 0523: corrective action and verification recorded, status `in-progress` (the Flight Director completes them at the flight's commit).
- Tests (below).

## Acceptance Criteria

**Background runs (DD2)**
- [ ] `LiveRun` gains `background: bool = False` and `stop_reason: str | None = None`.
- [ ] `SubagentManager.leave_running(run_ids: Sequence[str]) -> None` is synchronous. For each listed id with a live run: a run already stopping or finishing (`stop_state` set or `finishing` set) is left alone; else if the run's agent is marked off (below), it is stopped as `stopped_with_turn`; else a started run (`runner is not None`) gets `background = True`; a queued run (`runner is None`) is stopped as `stopped_with_turn`. Ids with no live run are ignored. A background run is therefore always a started one. The stops go through the one stop path (`_begin`), held by the manager, not awaited.
- [ ] `background_ids(session_id) -> list[str]` (live runs of the chat with `background` set) and `live_count(session_id) -> int` (live runs of the chat, queued or started).
- [ ] The agent-off mark: `set_agent_off(agent_name: str, off: bool) -> None` keeps a set of agent names; `leave_running` consults it. `reset_for_test` clears it. A chat's turn is otherwise unaffected (a running turn may still wait for and stop what it started).

**The wake hook (DD2)**
- [ ] `set_wake_hook(fn: Callable[[str, str], None] | None)` on the manager (default `None`; `reset_for_test` clears it). In `_finish`: `wrote = False` is initialised before the `try`; the hook is called **after** the `try/finally` that calls `_release` (so the run is out of `_runs`, its slot is free, `live_count` is already lower and `ended` is resolved) and **before** `aclose`, beside `notify_changed`, when `wrote and not run.abandoned and final in WAKE_STATES` (`final` being the state written; `WAKE_STATES` = `done`, `error`, `needs_sign_in`, `step_limit`, `out_of_room`, a module constant). It is called with `(session_id, run_id)`, synchronously, outside any `write_transaction`, wrapped so a hook failure is logged and never reaches the finish path. Called for every such run, background or not. Never for a stopped run (`final` is then its stop state), an `interrupted` run, a write that did not land, or an abandoned run. A test pins the order: inside the hook, `live_ids(session_id)` no longer holds the run.

**The live-count push (DD2)**
- [ ] When a chat's live count changes the manager calls `the_one.db._session_changes.notify_sessions_changed()` (a synchronous leaf that calls the listeners; the app's listener, `_sessions_push.notify`, coalesces and schedules — confirm). In `submit`: after the run is registered and `_start_ready` has run. In `_release`: after `del self._runs[run.id]`, and only when `self._runs.get(run.id) is run` held at entry (so a run `reset_for_test` already forgot pushes nothing). One call per change, outside any `write_transaction`. Tests: one push per submit and per release; none for a reset run.

**The dock's set (DD2)**
- [ ] `GET /api/chat/sessions/{id}/subagents?current=1` lists the rows whose ids are in `turn_runs(id)` **or** in `live_ids(id)` (union, seq order, missing rows skipped). Each row gains `background: true|false`: true while the run is live and `background` is set, else false. The rest of the current read is unchanged (`tool_calls`, `activity`, `limit`). The plain list (no `current`) is unchanged.

**Claimed reports (DD3)**
- [ ] `store.claim_delivered(conn, run_ids) -> list[str]`: in one `write_transaction`, `SELECT id … WHERE delivered_at IS NULL AND id IN (…)`, then `UPDATE … SET delivered_at = ? WHERE delivered_at IS NULL AND id IN (<those ids>)`; returns the selected ids in input order. No `RETURNING`. Empty input: returns `[]` with no transaction.
- [ ] `store.release_delivered(conn, run_ids) -> None` sets `delivered_at = NULL` for exactly the given ids (empty input: no transaction). `mark_delivered` and `clear_delivered` are removed; their tests in `tests/test_subagent_runs_store.py` are rewritten for the new pair (renamed, so blame shows the shift).
- [ ] `WaitForSubagentsTool.execute`, after its waits, its `_reread` (rows that ended during the wait) and its `recent_steps` reads, claims the ended rows with `delivered_at` empty among its targets as its **last await before** `build_wait_result`. The claim runs as a held task (`hold(...)`) awaited through `asyncio.shield`, so the won ids are known even if the call is cancelled during the claim. A row it did not win is treated as delivered (its `delivered_at` set in the item it builds from, so the text says the report was already received). After the build, the claimed ids not in `delivered` are released. If the call is cancelled during or after the claim, a held, shielded undo waits for the claim's result and releases every id this call won; a release failure is logged. If the claim itself fails (not a cancel), the tool refuses with `DELIVERY_FAILED` as today.
- [ ] Tests: two concurrent waits on the same ended run — exactly one text carries its report, the other says it was already received; a cancel during the claim (one cancel, and two cancels, adapted from the slow-mark test at about line 152 of `tests/test_subagents_wait_tool.py`) leaves every won id released; a budget-left-out id is released.
- [ ] Recorded (docs): a waiter that lost the claim says "already received" even if the winner later releases (budget or cancel); the report is still reachable by handle at the next wait.

**Stop all's count (DD7, squawk 0523)**
- [ ] `_begin_stop` returns whether it gave the run a stop state: False for a run already finishing, and False for a run whose `stop_state` was already set (an earlier stopper; the drain's `interrupted` included), whether or not it is finishing yet. `_begin` returns `(task, count)` (the count of True results); `_stop` and `_stop_nowait` pass the count out alongside or instead of what they return today, and `stop_chat` and `stop_agent` return it. `stop_agent`/`stop_agent_nowait` still forget the chats' turn records. `POST /api/chat/sessions/{id}/subagents/stop` with one run finishing and one running returns `{"stopped": 1}`, and the finishing run keeps its own ending.

**The switch turned off (DD11)**
- [ ] `_subagents_wiring.stop_background(agent_name)`: marks the agent off (`set_agent_off(name, True)`), then stops every live run of that agent with `background` set as `stopped_by_operator`, without waiting (a new manager method `stop_background_nowait(agent_name)`, the `_stop_nowait` shape). Background runs are always started ones (`leave_running` stops queued runs), so this covers every background run. A running turn's own runs, started or queued, are left to that turn; with the mark set, the turn's end will stop them (leg 2 calls `leave_running`). `_subagents_wiring.allow_agent(agent_name)` clears the mark. Both catch and log their own failure.
- [ ] `subagents_api.py::set_agent_subagents`, only after `set_agent_settings` succeeds (a body with both `enabled` and `limit` writes both, then acts on `enabled`): `enabled is False` → `stop_background(name)`; `enabled is True` → `allow_agent(name)`; `enabled` omitted → neither. A limit-only body changes nothing here.

**Deleting a chat (DD11, squawk 0515)**
- [ ] WebSocket `delete_session` (`app.py`) takes this shape: `_viewing_reg.clear_shows_if(ws, sid)` (kept); delete the row (as today); then, for the calling socket only, `remove_subscriber(sid, ws)` and `session = None` when it was bound to that chat; then `_evict_deleted_sessions([sid])`, which now does the cache pop (the branch no longer pops `_sessions` itself, so the helper can read the session to send the cancelled notice and close its agent), cancels a running turn on that chat from any window, stops its sub-agents and broadcasts `session_deleted` to the remaining subscribers; then the direct `session_deleted` reply to `ws`, as today. The branch's own `stop_chat` call goes (the helper does it). The deleting socket gets exactly one `session_deleted`; another window bound to the chat gets one.
- [ ] Recorded as accepted: the eviction runs after the row delete (as agent delete does), so a turn saving during its cancel window could write; the test below checks that no chat row is left after the cancel.
- [ ] `api.py::delete_chat_session`: after the delete succeeds, `_evict_deleted_sessions([session_id])` (lazy import from `app`, as the other api sites do). A 404 path evicts nothing.
- [ ] A unit test per site: a chat with a turn task in `_session_inflight` (a held fake turn), deleted through the site, has the task cancelled within the helper's wait, the session gone from `_sessions` and no chat row left; for the WS site, the deleting socket gets one `session_deleted` and a second socket bound to the chat gets one.

**Purge now (DD11, squawk 0429)**
- [ ] A new sibling `ChatSessionRepository.delete_all_for_agent_with_ids(agent_name) -> tuple[int, list[str]]` (mirroring `delete_older_than`) calls `delete_chats_chunked(self.conn, agent_name, ids)` with its own `ids` list and returns `(the chunked function's count, ids)`. `delete_all_for_agent` and its int return are unchanged (its pins in `tests/test_session_changes.py`, `tests/test_db_repositories.py`, `tests/test_chat_search_chunks.py`, `tests/test_chat_images.py` stay green). The route `DELETE /api/agents/{name}/chat/sessions` uses the sibling, keeps `deleted` = the count (the response is unchanged), and calls `_evict_deleted_sessions(ids)` after the delete. The partial-failure path (`_evict_partial_chats`) is unchanged. A unit test: a chat of the agent with a held turn task is cancelled and evicted by Purge now.

**The drain (DD11)**
- [ ] `_begin` accepts `interrupted` (from `the_one.db._subagent_runs`) as a stop state alongside `STOP_STATES`, only through a new keyword the drain uses (so no route or tool can stop a run as interrupted); `_begin_stop` records a `reason` into `stop_reason` when it sets the stop state. `_finish` writes `reason=run.stop_reason if run.stop_state else reason`.
- [ ] `drain(wait_seconds=3.0)`: live runs with `background` set are stopped as `interrupted` with the reason `"The app closed while this sub-agent was running."` (a module constant beside `SWEPT_REASON`); the others as `stopped_with_turn` (no reason), as today. After the stop tail returns, it waits on the `finishing` tasks of the runs it touched (those that exist), bounded at `close_timeout_seconds + 1`. A run already stopping keeps its first stop state. The total is at most `wait_seconds + close_timeout_seconds + 1` (about 9 s with the defaults); confirm the lifespan has no smaller outer timeout around `shutdown_drain`, and write the bound into `agents.md`. A test that `stop_run(..., "interrupted")` still raises `ValueError` (only the drain's keyword allows it).
- [ ] The dock, the view and the work header already read `interrupted` as "Stopped when the app closed" (Flight 2): confirmed by reading the client's ending words, no client change.
- [ ] `tests/test_subagents_wiring_guards.py`'s lifespan source-order pins still pass unchanged (this leg does not move the drain).

**Docs**
- [ ] `the_one/agents.md` "Sub-agents (M41)": the sentence "Deleting one chat does not cancel that chat's running turn (squawk 0515) and Purge now does not stop a turn (squawk 0429) …" (about line 3471) is corrected; the `mark_delivered`/`clear_delivered` mention (about line 3455) becomes the claim and release; and it gains the background flag, `leave_running` (unused by the app until leg 2), the wake hook and its endings, the agent-off mark, the claim, Stop all's count, the drain's two endings. `SECURITY-MODEL.md`: the 0515 and 0429 fixes (the deleted chat's and Purge now's turns are cancelled); the sentence about what does not stop a turn today is corrected for these two. No platform prompt text changes.

## Verification Steps

1. Unit tests (new or extended): `tests/test_subagents_manager*.py` (or the file that holds the manager's tests) for `leave_running` (started → background; queued → stopped; agent off → stopped; unknown id ignored), `background_ids`, `live_count`, the hook (called once per wake ending with the right ids; not for each stop state; not when the write did not land; a raising hook is logged), the live-count push (a spy listener on `_session_changes` sees one call per submit and per release), `_begin_stop`'s count, the drain (a background run ends `interrupted` with the reason; a turn's run ends `stopped_with_turn`; the drain returns after the finish tasks, bounded; a slow `aclose` past the bound does not hang it).
2. `tests/test_subagent_runs_store.py`: the claim and release pair (claim twice → second gets `[]`; release then claim again → wins; empty inputs).
3. `tests/test_subagents_wait_tool.py`: claim-before-build (a row claimed by another caller reads "already received"); the budget-left-out release; the cancel release (adapt the existing slow-mark test at about line 152 to the claim); the concurrent pair.
4. `tests/test_subagents_live_api.py` (or `test_subagents_api.py`): Stop all `{"stopped": 1}` with one finishing run; `?current=1` lists a live run from an earlier turn with `background: true`, and a row from the record with `background: false`; the switch off stops a background run as `stopped_by_operator` and leaves a non-background live run running; the switch on clears the mark (a later `leave_running` makes it background again).
5. Delete and Purge now tests as in the criteria (the WS site through the socket test apparatus the project already uses for `delete_session`; find it with `grep -rn '"delete_session"' tests/`).
6. Pins and enumerating tests, updated in this leg where the change breaks them: `tests/test_subagents_wiring_sites.py` (parametrized over every delete, purge and Purge-now site: the `websocket-delete`, `rest-delete` and `purge-now` rows change); `tests/test_ws_start_session.py` (about lines 478, 512) and `tests/test_viewing.py` (about line 231), which drive the WS delete; `tests/test_agent_delete_cascade.py`; `tests/test_subagents_live_api.py` (`test_current_lists_only_the_turns_runs_with_the_limit` at about line 80 — check its seeding creates no live run outside the record, else update it to the union — and the `{"stopped": N}` pins at about lines 303 and 309); `tests/test_subagents_live_record.py` (about lines 258 and 330, `stop_chat(...) == 1`); `tests/test_subagents_engine.py` (about line 480, a parametrized `stop_chat`); `tests/test_subagents_wait_tool.py` (line 72 uses `store.mark_delivered` as setup; line 152's test); `tests/test_subagent_runs_store.py` (198–206); `tests/test_subagents_wiring_guards.py` (the drain's place and any drain tests that seed live rows); `tests/browser/test_flow_chats_subagents*.py` (the extra `background` key). Grep again for `mark_delivered`, `clear_delivered`, `"stopped"`, `stop_chat(` and `delete_all_for_agent(` before the gate.
7. Falsify each new test (remove the fix by editing, see it fail, put it back by editing) and report yes or no per test.
8. `make test-unit`, then the standard gate with a query naming this leg's behaviour, for example: `'sub-agent manager background runs, the wake hook and live-count push, claimed reports in wait_for_subagents, Stop all count, the sub-agents switch stopping background runs, deleting a chat or Purge now cancelling its running turn, the shutdown drain ending background runs as interrupted; the sub-agent dock current read and the delete routes could break'`. Record the query, every `standard gate:` line and the tree fingerprint before and after in the flight log.

## Implementation Guidance

1. Driver fields first, then the manager: `_begin_stop` gains `reason` and returns a bool; `_begin` gains an `allow_interrupted` keyword; `stop_chat`/`stop_agent` count from the bools. Then `leave_running`, the reads, the agent-off set, the hook, the push (in `submit` after the run is registered; in `_release` when the run was in `_runs`). Keep `manager.py` under about 600 lines; if it passes, move the background pieces into `the_one/subagents/background.py` as functions over the manager (the flight's acceptable variation).
2. The store pair, then the wait tool. Keep the claim the last await before the pure build; the release of the left-out ids may await after the build.
3. The wiring's two functions, then the switch route.
4. The current read's union and `background` key.
5. The delete sites and Purge now. Read `_evict_deleted_sessions` and the WS branch first; the WS branch runs inside the socket loop, so the helper's wait (up to 5 s) blocks that socket's loop for the deleting window only, which is acceptable (agent delete already does the same from a route); say so in the flight log if you see a reason it is not.
6. The drain.
7. Docs, then tests, then the gate.
8. `app.py` (4041), `api.py` (4856) and `db/repositories.py` (4119) are at their `ALLOWANCE` ceilings in `tests/test_python_module_size.py`: raise each by exactly the lines added, with a reason naming squawks 0515 and 0429 (and Purge now's ids for `repositories.py`). Confirm `subagents_api.py`, `_subagents_wiring.py` and `manager.py` are not ceilinged (or are well under).

## Edge Cases

- `leave_running` on a run that is finishing (its body returned, `_finish` running) or stopping (`stop_state` set, its runner cancelled but not yet unwound): leave it alone (not background, not stopped again); its ending lands normally and the hook fires if it is a wake ending. A test covers the stopping case.
- A run marked background whose agent is then switched off: `stop_background` stops it as `stopped_by_operator`; no hook (not a wake ending).
- Stop all on a chat with background runs: they stop as `stopped_by_operator`; no hook.
- The hook fires from `_finish`, which can run at shutdown: leg 3's scheduler makes it a no-op after `close()`; in this leg no hook is registered in the app.
- `claim_delivered` with ids that are not ended: the caller passes only ended rows; the store does not check state (say so in its docstring).
- A delete of a chat that has no cached session and no task: the helper is a no-op for it, and the reply to the deleting socket is unchanged.
- Purge now failing mid-way: `_evict_partial_chats` already evicts the committed chunks; unchanged.
- The drain with no live run: returns at once (no wait).

## Files Affected

- `the_one/subagents/driver.py`, `manager.py` (and possibly a new `background.py`), `wait_tools.py`
- `the_one/db/_subagent_runs.py`, `the_one/db/repositories.py`
- `the_one/interfaces/web/_subagents_wiring.py`, `subagents_api.py`, `app.py`, `api.py`
- `the_one/agents.md`, `SECURITY-MODEL.md`
- `squawks/0515-*.md`, `squawks/0429-*.md`, `squawks/0523-*.md`
- Tests: `tests/test_subagent_runs_store.py`, `tests/test_subagents_wait_tool.py`, the manager's test file(s), `tests/test_subagents_live_api.py` / `test_subagents_api.py`, `tests/test_subagents_wiring.py`, the delete and Purge now route tests, `tests/test_python_module_size.py`

## Citation Audit

Checked against `57c9a011` on 2026-12-20:

- `subagents/manager.py`: `STOP_STATES` (line 49) excludes `interrupted`; `_begin` raises `ValueError` outside it; `_finish` writes `reason=None if run.stop_state else reason`; `_release` resolves `ended` before `_finish` closes the client; `drain(wait_seconds=3.0)` stops all as `stopped_with_turn`; `stop_chat` returns `len(runs)`; `_begin_stop` returns early for a finishing run; `stop_agent_nowait` forgets turn records and stops every live run. Verified.
- `subagents/wait_tools.py::_deliver` marks then undoes on cancel; `execute` builds with `build_wait_result` then delivers. `results.py::build_wait_result` returns the delivered ids and reads `row["delivered_at"]` for "already received". Verified.
- `db/_subagent_runs.py::mark_delivered` / `clear_delivered` (the latter unconditional); their only callers are `wait_tools.py` and two test files. Verified.
- `subagents_api.py::set_agent_subagents` writes and stops nothing; `list_chat_subagents` `?current=1` reads `turn_runs` only; `stop_chat_subagents` returns `{"stopped": stopped}`. Verified.
- `_subagents_wiring.py`: `end_turn`, `stop_chat`, `stop_agent`, `reset_chat`, `shutdown_drain`. Verified.
- `app.py::_evict_deleted_sessions` (cancel, wait, `stop_chat`, broadcast `session_deleted`, evict); WS `delete_session` branch calls `stop_chat`, removes the cache entry and deletes the row, then replies `session_deleted` to the socket. `api.py::delete_chat_session` calls `stop_chat` then deletes; `delete_agent_chat_sessions` calls `stop_agent` then `repo.delete_all_for_agent(name)` (returns a count from `delete_chats_chunked(self.conn, agent_name, [])`). Verified.
- `db/_chat_chunks.py::delete_chats_chunked` appends processed ids to `ids_out`. `db/_session_changes.py::notify_sessions_changed` is synchronous and never raises. Verified.
- Lifespan (`app.py` about 560–615): routine scheduler stop, in-flight cancel and gather, resume tasks, then `subagents_wiring.shutdown_drain()`. Verified.
