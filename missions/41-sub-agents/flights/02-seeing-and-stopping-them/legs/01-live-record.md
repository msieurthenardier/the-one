# Leg: live-record

**Status**: completed
**Flight**: [Seeing and stopping them](../flight.md)

## Objective

The server side of watching and stopping sub-agents: every change to a chat's sub-agents sends a content-free `subagents_changed` frame to that chat's windows; the list route can return just the chat's latest turn's runs with what a dock line needs; the detail route's `?after=` reads only new steps; the operator can stop one sub-agent or all of a chat's without ending the turn; and GleepGlorp's agent view shows the setting. No browser code.

## Context

- Flight decisions this leg implements: **DD1** (the frame), **DD3** (the stop routes and the race fix), **DD4** (activity, running tokens, tool-call counts, the limit, `?after=`, hand parsing), the manager's record in **DD7**, the premise check in **DD12**, GleepGlorp's row in **DD13**, and **DD10**/**DD11** (no line in `interfaces/web/app.py` or `api.py`; no platform prompt text). Read them in the flight spec; this leg does not restate their rationale.
- Not in this leg: any file under `the_one/interfaces/web/static/` (legs 2 to 4); the guide pages (leg 4).
- Flight 1 rules that bind here (flight 1 debrief, Key Learnings): first ending wins and late writes end quietly; stop by recording first and waiting second; **no manager call and no broadcast inside a `write_transaction`**; the store's write lock is not re-entrant; code in `the_one/subagents/` imports nothing from `the_one/interfaces/`.
- Unit apparatus: `tests/_subagent_env.py` (`ScriptLLM` with delay and hold, `make_world`), `tests/_subagent_tools_env.py`, the autouse `_reset_subagent_manager` (`tests/conftest.py`), and `tests/test_subagents_api.py` for the routes (API-client fixtures use `tests/_api_app.py::shared_app()`).

## Inputs

- `main` at `6bb6e16b` plus the flight's design commit: Flight 1's engine, schema v64, the two read routes.
- `interfaces/web/app.py` 4041 and `api.py` 4856 lines, both at their `ALLOWANCE` ceilings.

## Outputs

- `the_one/subagents/notify.py` (new): `notify_changed(session_id)`.
- `the_one/subagents/manager.py`: the per-chat turn record and its accessors; the orphan chat id; the race fix; frames from `_finish` and `_stop_tail`.
- `the_one/subagents/driver.py`, `tools.py`: frames; tokens passed to `append_step`; the turn key passed to `submit`.
- `the_one/db/_subagent_runs.py`: `append_step` token arguments; reads for `activity` and tool-call counts.
- `the_one/interfaces/web/_subagents_wiring.py`: `end_turn` passes the chat id.
- `the_one/interfaces/web/subagents_api.py`: `?current=1`, the new `?after=` rule, the two stop routes.
- `the_one/gleepglorp/view_agents.py`, `view_core.py`: the two fields.
- `SECURITY-MODEL.md`: one sentence. `the_one/agents.md`: the WS protocol row; the sub-agent routes' description; the Flight 1 debrief's five patterns and the "no manager call inside a `write_transaction`" rule under "Project Conventions".
- Tests (below).

## Acceptance Criteria

**The frame (DD1)**
- [ ] `the_one/subagents/notify.py::notify_changed(session_id)` is synchronous; it spawns a held task (kept in a module-level set until done, as the manager's `_aux` does) that awaits `the_one.sessions._broadcast.broadcast_to_session(session_id, {"type": "subagents_changed", "session_id": session_id})`, imported at call time. It never raises into its caller; a send failure is logged at debug. It imports nothing from `the_one.subagents.manager`, `driver` or `tools`.
- [ ] A frame is sent:
  - after `get_manager().submit(...)` in `tools.py::_start` (the chat id is in hand; nothing awaits between `submit` and the return);
  - after the driver's `mark_running`;
  - after each `_store_new` call that stored at least one step, a replacement append included (compare `run.stored` and the replacement flag before and after, or change its return value);
  - after `_decide`'s write;
  - in `manager._finish` right after the `try/finally` that calls `_release` and **before** `await asyncio.wait_for(run.agent.aclose(), ...)` (the close can take 5 s), on both the write-failed and write-succeeded paths;
  - for each orphan `_stop_tail` ends, only when `end_run` returned True and the chat id is known;
  - when `tools.py::_undo` ends a row: `_undo` gains a `session_id` argument (its caller `execute` has `turn.session_id`), and the frame is sent only when `end_run` returned True.
  None is sent inside a `write_transaction` or while a store write is open, and nothing on the sub-agent's path awaits a socket. The startup sweep sends none; an abandoned run (`finish_task` returns `None`) sends none.
- [ ] `manager.end_turn_nowait` takes the chat id (`end_turn_nowait(run_ids, session_id=None)`), and `_subagents_wiring.end_turn` passes `turn.session_id`, so orphan endings carry their chat and send a frame. Existing callers without it keep working.
- [ ] `the_one/agents.md`'s WebSocket protocol table has a `subagents_changed` row (server → client, `{type, session_id}`, no content, sent to the chat's subscribers).

**The turn record and `?current=1` (DD7, DD4)**
- [ ] The manager holds `_turn_runs: dict[str, tuple[object, list[str]]]` (chat → turn object, run ids). `submit` gains a keyword `turn_key=None` (`None` = no record). `tools.py` passes the **`TurnContext` object itself** (not `id()`, which can be reused after collection): `execute` passes `turn` into `_start`, which passes it to `submit`. A different object than the record's replaces the record; the same object appends. One strong reference per chat, replaced each turn. At most `MAX_STARTS_PER_TURN` ids. A sign-in resume turn is a new `TurnContext`, so it replaces the record (flight decision).
- [ ] A public `forget_turn_runs(session_id)` clears a chat's record. It is called from `_subagents_wiring.stop_chat` (chat delete and purge) and `reset_chat`; `stop_agent` / `stop_agent_nowait` clear the record of each chat whose runs they stop; `reset_for_test` clears all. **Not** cleared by `stop_chat` / `stop_chat_nowait` themselves (Stop all uses `stop_chat` and must keep the stopped runs listed), by `end_turn` / `end_turn_nowait`, or by a run's `_release`.
- [ ] Public `turn_runs(session_id) -> list[str]` (a copy) and `limit_for(session_id) -> int` (`_limits`, else the default limit constant) on the manager.
- [ ] `GET /api/chat/sessions/{id}/subagents?current=1` returns `{"subagents": [...], "limit": N}`: the existing `subagents` list holding only the rows whose ids are in `turn_runs(id)` (seq order; a missing row is skipped), each with `activity` and `tool_calls`, and a top-level `limit` that only the current read carries. Without `current`, the route answers exactly as today (`tests/test_subagents_api.py`, `tests/browser/test_flow_chats_subagents.py::_runs` and `tests/test_subagents_wiring_routines.py` read `["subagents"]` and stay green).
- [ ] `current` and `after` are parsed by hand with fixed sentences (no typed `Query`): `current` accepts exactly `1`; anything else is a 422 with a fixed sentence that does not echo the value.
- [ ] `activity` is present only on `running` rows: `{"kind": "waiting_for_model"}` with no stored steps; `{"kind": "tool", "name": <first unanswered tool's name>, "count": <unanswered calls>}` when the last assistant step has tool calls not all answered by the tool results stored after it; otherwise `{"kind": "thinking"}`. It is derived by a targeted read, never the whole step list and not `recent_steps(limit=6)` (after parallel calls the assistant step can sit further back): the last assistant step with tool calls (`WHERE run_id=? AND json_array_length(json_extract(message,'$.tool_calls'))>0 ORDER BY seq DESC LIMIT 1`), plus the `tool_result.tool_call_id`s of the tool steps after it. The encoded step is `json.dumps(message_to_dict(...))`: an assistant step has `role`, `content` and, only when it has calls, `tool_calls`; a tool step has `role: "tool"` and `tool_result.tool_call_id`.
- [ ] `tool_calls` is the number of tool calls across the run's stored assistant steps: one SQL aggregate per current read, `SUM(COALESCE(json_array_length(json_extract(message,'$.tool_calls')),0))` over steps whose `json_extract(message,'$.role')='assistant'`, grouped by run (a missing key must not drop the row or null the sum). On the current read only.

**Running tokens (DD4)**
- [ ] `append_step(conn, run_id, encoded, *, input_tokens=0, output_tokens=0)` adds the two to the row's totals in the same write. The driver passes the stored assistant message's `usage`; a replacement append in `_store_new` passes none. `end_run` still writes the ending's totals from `summarize`, which overwrite.

**`?after=` reads only new steps (DD4)**
- [ ] **Steps are numbered by seq in both reads.** `codec.messages_to_ui_events` already takes `index_offset`, which cannot express a slice with a gap. It gains an optional explicit per-message index list (backward compatible: omitted, it behaves exactly as today for every other caller). The detail route passes `seq - 1` for each decoded step in **both** the full read and the `?after=` read, so an assistant step's id is `replay-msg-{seq-1}` whatever failed to decode.
- [ ] `GET …/subagents/{run_id}?after=N` decodes only the steps with seq > N plus the last step at or before N that holds tool calls (the same SQL as `activity`'s read), renders them with their seq indices, and returns only the events of steps with seq > N, so a leading tool result keeps its call's `parent_message_id`. A unit test compares, for every N over a run with parallel tool calls split across the cut **and an undecodable step**, the `?after=N` events with the full read's events of steps after N; and the full read's events are unchanged for a run with no undecodable step.

**Stopping (DD3)**
- [ ] `POST /api/chat/sessions/{id}/subagents/{run_id}/stop`: an unknown chat is the chat route's existing 404; an unknown run or another chat's run is a 404 with the fixed "Sub-agent not found."; an ended run is a 409 with a fixed plain sentence; otherwise it calls `manager.stop_run(id, run_id, "stopped_by_operator")`, re-reads the row and returns its view (200). The returned state may be another ending if that one won.
- [ ] `POST /api/chat/sessions/{id}/subagents/stop` calls `manager.stop_chat(id, state="stopped_by_operator")` and returns `{"stopped": N}` (200), 0 when none run. It does not cancel the chat's turn.
- [ ] **Race fix**: `_begin_stop` returns at once, changing nothing, for a run whose `finishing` is already set, so a finishing run keeps its own ending (`done`, `step_limit`, …); `stop_run` still returns True and the route returns that ending. Unit tests hold a run between `finish_task` and `_finish`'s first step and stop it through `stop_run`, `stop_chat` and `drain`, and assert the row reads the driver's ending, the agent's wait reads it too, and the run's `ended` future still resolves.
- [ ] After an operator stop, the parent's next `wait_for_subagents` result carries `results.py`'s `stopped_by_operator` words ("your operator stopped it"), and the parent turn is still running.
- [ ] Both routes are behind the credential gate (a test without the credential gets 401), are classified as non-name-setting wherever `tests/test_api_name_rule.py` and the credential-gate route sweeps require every POST route to be (check both), and live in `subagents_api.py`; `interfaces/web/app.py` and `api.py` are unchanged (`git diff --stat` shows neither).
- [ ] `SECURITY-MODEL.md` says, beside the sub-agents section, that the operator can stop a sub-agent through the local API and that nothing else new is reachable.

**DD12 premise**
- [ ] The leg establishes, and records in the flight log with evidence, whether a clean SIGTERM of `the-one serve` with an open WebSocket joined to a chat runs `_subagents_wiring.shutdown_drain` before the process exits (so live runs read `stopped_with_turn`) or not (`interrupted` after the next start). Done on a scratch instance (port 8492 or higher, data directory under `$HOME`, never 8484/8485 or the default data directory), or by an automated test if one fits the existing harness. The leg does not change shutdown behavior; it reports.

**GleepGlorp (DD13)**
- [ ] `view_agents` detail adds `subagents_enabled` and `subagents_limit` beside `rich_visuals`; `view_core.ALLOWED` and `OPERATOR_PATHS` gain both paths; `tests/test_gleepglorp_views_provenance.py`, `tests/test_gleepglorp_views.py` (the agent detail assertions; add the two fields) and `tests/test_self_configuration_projection.py` pass. No GleepGlorp tool description changes.
- [ ] Existing callers stay green with the new defaults: `submit(..., turn_key=None)` in `tests/_subagent_env.py`; `end_turn_nowait(ids, session_id=None)` in `tests/test_subagents_wiring.py`.

**Gates**
- [ ] `make test-unit` passes (expected skip count 17 under `THE_ONE_TEST_NETNS=1`); the leg's gate (`THE_ONE_TEST_NETNS=1 make gate QUERY='...'`) passes; `tests/test_python_module_size.py` passes with no new `ALLOWANCE` entry unless a file passes 800 (none should).

## Verification Steps

- New unit tests (suggested files: `tests/test_subagents_notify.py`, `tests/test_subagents_turn_record.py`, additions to `tests/test_subagents_api.py`, `tests/test_subagents_engine.py`):
  - patch `the_one.sessions._broadcast.broadcast_to_session` (the call-time seam) and assert one frame per change and per ending path, including the orphan path and `_undo`; assert none from the sweep; assert a slow send does not delay `_release` (a send that blocks forever leaves the slot freed and the future resolved).
  - the turn record across: two starts in one turn; a second turn's first start replacing it; `end_turn` keeping it; **Stop all keeping it** (`?current=1` still lists the stopped runs); chat delete, reset and agent stop clearing it.
  - `append_step` token arguments in `tests/test_subagent_runs_store.py`.
  - `activity` for no steps, an unanswered single call, two calls with one answered, all answered; none on `waiting` and ended rows.
  - running tokens after two stored assistant steps; no double count on a replacement; the ending's totals.
  - `?after=` equivalence (above).
  - stop routes: 200, 404 for another chat's run, 409 for an ended run, 401 without the credential, stop-all count, the turn still running, the race fix.
  - GleepGlorp view fields.
- `git diff --stat main -- the_one/interfaces/web/app.py the_one/interfaces/web/api.py` prints nothing.
- Gate query suggestion: "sub-agent manager, driver and the sub-agents API: a subagents_changed frame on every change, a current-turn list with activity and tokens, operator stop routes, ?after= reading new steps; what could break: sub-agent endings, the wait tool's results, the chat sub-agents browser flow and GleepGlorp's agent view".
- Name in the gate query or run directly: `tests/test_subagents_api.py`, `tests/test_subagents_engine.py`, `tests/test_subagent_runs_store.py`, `tests/test_subagents_wiring.py`, `tests/test_subagents_wiring_routines.py`, `tests/browser/test_flow_chats_subagents.py`, `tests/test_gleepglorp_views_provenance.py`, `tests/test_gleepglorp_views.py`, `tests/test_self_configuration_projection.py`, `tests/test_api_name_rule.py`, `tests/test_credential_gate.py`, `tests/test_python_module_size.py`.

## Implementation Guidance

1. **Read the ending paths first** (the design review's focus): `manager.finish_task` / `_finish` / `_release` / `_begin_stop` / `_stop_tail`, `driver.drive` / `_store_new` / `_decide`, `tools.py`'s submit and `_undo`. Place each `notify_changed` call after the write it reports, outside any transaction.
2. **notify.py** mirrors `gleepglorp/status_rows.py`'s call-time import. Keep the held-task set so tasks are not garbage-collected; `reset_for_test` in the manager need not touch it, but a test helper that drains it is fine.
3. **The record** lives in the manager (in memory) and stores the turn object itself (see the criterion). Document the clear rule in the docstring.
4. **The routes** follow the module's existing style: `_require_chat`, `RUN_ID_RE`, `MSG_*` sentences, call-time `_api` lookup. Keep `subagents_api.py` well under 800 lines.
5. **The SIGTERM check**: read `app.py`'s lifespan around `shutdown_drain` and uvicorn's shutdown order first. Note in the report that `drain` waits 3 s while each run's close may take up to `close_timeout_seconds` (5 s), so a drain may exit early on a slow close; then confirm on a scratch instance with a mock-provider agent (dev mode) whose sub-agent is slow (`stream_chunks` + `delay_ms`), an open browser or a WebSocket client joined to the chat, SIGTERM by recorded PID, restart, read the run's state. Stop only the PIDs you recorded.

## Edge Cases

- **A stop for a queued run**: `_begin_stop` finishes it directly; the record keeps it; the frame fires from `_finish`.
- **A frame for a deleted chat**: `broadcast_to_session` with no subscribers is a no-op.
- **`?current=1` after a restart**: the record is empty → an empty list, never the chat's history.
- **A run in the record that has since been deleted** (reset): reset clears the record; if a row is missing, it is skipped, not a 500.
- **`stop_run` on a run of another chat that happens to be live**: the 404 is decided from the row's `session_id` before calling the manager.

## Files Affected

- `the_one/subagents/notify.py` (new), `manager.py`, `driver.py`, `tools.py`
- `the_one/db/_subagent_runs.py`
- `the_one/interfaces/web/_subagents_wiring.py`, `subagents_api.py`
- `the_one/gleepglorp/view_agents.py`, `view_core.py`
- `SECURITY-MODEL.md`, `the_one/agents.md`
- Tests as above

## Citation Audit

Checked by the Flight Director against `6bb6e16b` (2026-12-19): `manager.submit(row, agent, task, agent_name, limit)`, `_runs`, `_limits`, `end_turn_nowait` (orphans `(None, i)`), `stop_run(session_id, run_id, state)` (returns bool; a non-live run goes to the orphan path), `stop_chat(session_id, state=STOPPED_WITH_TURN)`, `finish_task` (sets `run.finishing`), `_finish` (`final = run.stop_state or state or …` first; `_release` in `finally`), `_release` (deletes from `_runs`), `_begin_stop` (sets `stop_state` if unset), `_stop_tail` (orphans ended with `store.end_run(conn, run_id, state=state)`), `live_ids`; `driver.summarize`, `_store_new` (replacement append), `_decide`, `drive` → `store.mark_running`; `store.append_step(conn, run_id, encoded)`, `recent_steps`, `end_run`; `tools.py:337` `Started s{seq} "{label}" on {provider} / {model}: {slot}.` and `turn.subagent_runs.append(run_id)` before the first await; `_subagents_wiring.end_turn(turn)` → `end_turn_nowait(list(turn.subagent_runs))`; `subagents_api.py` docstring (hand parsing, no typed `Query`); `view_agents.py` detail (`rich_visuals`, `self_configuration`); `view_core.ALLOWED`, `OPERATOR_PATHS` (`agents.detail.rich_visuals`). Sizes: manager 393, driver 197, tools 426, store 376, subagents_api 142, wiring 77, view_core 632, view_agents 106.
