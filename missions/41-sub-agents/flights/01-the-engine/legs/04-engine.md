# Leg: engine

**Status**: completed
**Flight**: [The engine](../flight.md)

## Objective

A sub-agent can be built from a parent's stored config and run to any of its endings under a manager that enforces the per-chat limit, queues the rest, stops runs safely under any cancel and records every step and ending; all driven from unit tests, with no tool and no web wiring yet.

## Context

- This leg is the first half of what the flight spec calls "Leg 4 `engine`". The Developer design review (2026-12-17, in the flight log) found the whole too large for one pass and split it at its own seam: **this leg** is the loop change, the record's transitions, the sub-agent's build, the manager and the driver; **leg 5 `subagent-tools`** is the four tools, their provider and factory hook, the refused names and the result sizing.
- Flight decisions this leg implements: **DD1** (the loop change), **DD6** (the manager), **DD9** (the copied config and `build_subagent`), **DD10** (what is shared and what is a sub-agent's own), the engine side of **DD12** (the record's writes, the quiet ending), the manager's side of **DD13** (`end_turn`, `stop_chat`, `stop_agent`, the startup sweep and the drain as functions; nothing calls them yet outside tests), and **DD14** (endings). Read them in the flight spec first; this leg does not restate their rationale.
- Not in this leg: the four tools, `TurnContext.subagent_runs`, the tool names, the tool provider, the factory's provider hook, the refused set, the governor (all leg 5); any edit under `the_one/interfaces/web/` (leg 6 `turn-wiring`); `evals/` (leg 7).
- Nothing built here is reachable from a running app: no tool starts a sub-agent until leg 5 and nothing ends one with its turn until leg 6. The three legs land on one flight branch that merges only after the HAT.
- The sub-agent text is **platform prompt text** that only a sub-agent sees. The default prompt must not change (pins are listed under the criteria); the eval run that tunes it is leg 7.
- Leg 2 landed the store `the_one/db/_subagent_runs.py`: `create_run(conn, *, session_id, name, task, provider_name, provider_type, model, tool_call_id, state=WAITING) -> dict`, `append_step(conn, run_id, encoded) -> int | None`, `list_for_chat`, `get(conn, session_id, run_id)`, `steps`, `delete_for_chat`, `set_agent_settings`, the state constants with `LIVE_STATES` and `ENDING_STATES`. Its write lock is not re-entrant: none of its writers may be called inside another `write_transaction`.
- `the_one/agent/factory.py` is 748 lines with no size allowance (limit 800). Leg 5 adds about 40 more. Keep this leg's additions to the factory small; if the file passes 800, add an `ALLOWANCE` entry at its exact count with a reason.

## Inputs

- Legs 1 to 3 landed (uncommitted) in the working tree; the last gate green.
- Schema v64 with `subagent_runs` and `subagent_steps`; `AgentConfig.subagents_enabled` and `subagents_limit`.

## Outputs

- `the_one/tools/base.py`, `the_one/agent/core.py`: the per-tool time limit (DD1).
- `the_one/db/_subagent_runs.py`: the transitions and two small reads.
- `the_one/subagents/` (new package): `prompt.py`, `config.py`, `manager.py`, `driver.py` (the split is the Developer's, no module over 800 lines).
- `the_one/agent/factory.py`: `build_subagent`; `the_one/agent/prompt_layers.py`: `include_notes`.
- `tests/conftest.py`: the manager's per-test reset. `tests/test_subagents_*.py`: new.
- `the_one/agents.md`: the engine part of "Sub-agents (M41)". The MCP probe's result in the flight log.

## Acceptance Criteria

**The MCP probe (first, before anything relies on it)**

- [ ] Two concurrent `call_tool` calls on one pooled connection to the repo's stdio test server both return their own correct results. Recorded in the flight log (how it was run, what came back); kept as a unit test if it runs in the unit tier without new infrastructure. If the calls do not both return, stop and report `[BLOCKED:mcp-concurrency]` (a flight divert criterion).

**The loop change (DD1)**

- [ ] `Tool` has a class attribute `call_timeout_seconds: float | None = None`. `Agent._execute_tool` computes its timeout as `getattr(tool, "call_timeout_seconds", None) or _get_tool_call_timeout()`; `git diff -- the_one/agent/core.py` shows that one changed line and, at most, its comment.
- [ ] A tool declaring 0.2 is timed out at 0.2 seconds with the existing message format; a tool that declares it as a property (read at call time) works the same; a tool without the attribute, and a stub object that has no such attribute, get the environment's limit.

**The record's transitions (DD12, DD13, DD14)**

- [ ] `the_one/db/_subagent_runs.py` gains:
  - `new_run_id()` and an optional `run_id` on `create_run`, so a caller knows the id before its first `await`;
  - mark a `waiting` run `running` (sets `started_at`), written only if the row is still `waiting`;
  - end a run (state, reason, report, token counts, `ended_at`), **written only if the row is still `waiting` or `running`**, returning whether it wrote;
  - mark runs delivered and clear a delivery (for leg 5), each by run id;
  - mark every live run `interrupted` with a reason (the startup sweep), returning the count;
  - `agent_settings(conn, name) -> (enabled, limit) | None`;
  - `chat_owner(conn, session_id) -> (agent_name, platform) | None`, one `SELECT agent_name, platform FROM chat_sessions WHERE id = ?` (never the repository's `get`, which reads the messages).
  Each write is one `write_transaction`.
- [ ] `append_step` writes only while the run is `waiting` or `running`, and returns `None` (nothing written, nothing raised) for an ended run as it already does for a gone one. Leg 2's tests for it are updated to match, by editing.
- [ ] An ending is written once: ending an already-ended run changes nothing and returns false.
- [ ] **The shared write lock in tests.** `the_one/db/_write_lock.py`'s module-level lock binds to the first event loop that waits on it, so a test that contends on it must call `_write_lock.reset_for_test()` in its fixture, before and after (the pattern in `tests/test_chat_search_merge.py`). Leg 2's `tests/test_subagent_runs_store.py` fixture lacks it, and `test_concurrent_creates_never_share_a_seq` failed once under xdist in leg 3's gate with "bound to a different event loop": add the reset to that fixture. Every fixture of this leg's tests that runs sub-agents or concurrent writers does the same (the autouse manager reset may do it for them).

**The copied config and the build (DD9)**

- [ ] A function in `the_one/subagents/config.py` builds the sub-agent's `AgentConfig` from the parent's **stored** config: same name; `provider_config_id` and `llm_model` as chosen; `system_prompt` the fixed sub-agent text; `notes_enabled`, `routines_self_config_enabled`, `subagents_enabled` and `rich_visuals` false; the self-configuration surface's source id removed from `mcp_source_ids` (found with `is_surface_row`) and its key removed from `mcp_overrides` if present; every other field unchanged (`max_iterations`, `disabled_tools`, `tool_overrides`, `kb_ids`, `secret_ids`, the other MCP sources and overrides). Changed list and dict fields are fresh containers, never the parent config's own. A source id whose row cannot be loaded is left in place.
- [ ] `AgentFactory.build_subagent(config)` returns `await self._build(config, subagent=True)`. In that mode the only difference in `_build` is that `build_system_prompts` is called with `include_notes=False`. `build_system_prompts(..., include_notes: bool = True)` skips the notes read and the notes layer when false, and its output is unchanged for every existing caller.
- [ ] A build that raises or is cancelled after the provider client was created closes that client (for every build, not only a sub-agent's), done with a thin wrapper and not by re-indenting `_build`'s body. If this cannot be done in a few lines, leave it, and record the known limit (a cancel mid-build can leave one client to the garbage collector) in the flight log and `agents.md`.
- [ ] For a parent with notes on (and notes saved), routines on, self-configuration on, a persona, rules and granted secrets: the built sub-agent's tool registry is the parent's minus the notes tools, the routine tools and the `mcp__self-configuration__*` tools, with nothing else missing or added; its system text contains the sub-agent text, the operator's rules and the granted secrets' names, and contains neither the persona, nor any note text, nor the notes block; no connection to the self-configuration surface is opened. (Leg 5 extends this test with the sub-agent tools.)
- [ ] A sub-agent build does not change the parent's cached per-agent tool rows: after a parent build and a sub-agent build, the parent's next build lists the same tools.

**The manager (DD6, DD13)**

- [ ] `the_one/subagents/manager.py` imports nothing from `the_one/interfaces/`. One process-wide instance behind `get_manager()`; nothing bound to an event loop is created at import. `reset_for_test()` cancels and forgets everything live; an autouse fixture in `tests/conftest.py` calls it after each test, beside the existing session-registry and MCP-pool resets.
- [ ] `submit(...)` takes a created run row, its built `Agent`, the task, the chat's agent name and the limit the caller just read, and is **synchronous** (no `await`): it registers the live run, then either creates the driver task or queues the run. It returns whether the run started.
- [ ] Per chat, never more than the limit run at once; the rest are `waiting` and begin in start order as slots free. When a slot frees, the limit is re-read from the agent's row before the next queued run starts. Two chats of one agent have independent counts. Lowering the limit stops nothing.
- [ ] Three sub-agents that each take a fixed delay (a scripted fake that sleeps) finish in less than twice one delay.
- [ ] **One finish path.** Ending a run is one idempotent routine, reached from the driver's own exit, from a done-callback on its task, and from a stopper's backstop: write the ending (conditional, as above), then release the slot and resolve the run's ended future (synchronous, always both), then close the built agent with `aclose()` bounded by a short timeout. It runs as its own task, held strongly by the manager, and the driver awaits it through `asyncio.shield`; a second cancel of the driver cannot interrupt it. A stuck close cannot delay the record or the slot.
- [ ] A task cancelled before it took its first step (created, then cancelled with no `await` between) still ends in that finish path: its client is closed, its slot is free, its future is resolved and its row is ended.
- [ ] **One stop path** for `end_turn(run_ids)`, `stop_run(session_id, run_id, state)`, `stop_chat(session_id)` and `stop_agent(agent_name)`:
  1. before its first `await`: for each named live run, set the run's stop state only if none is set (the first stopper wins), remove it from the queue if it is queued, and cancel its task if it has one;
  2. then, in an inner task held by the manager and awaited through `asyncio.shield`: wait at most 5 seconds on the runs' ended futures (`asyncio.wait`, which cancels nothing), then write the stop state for any named row still live and run the finish path for it.
  A cancel of the caller during step 2 abandons only the shield; the inner task still completes. Waiters and stoppers wait on ended futures, never on driver tasks.
- [ ] `end_turn` tolerates an id with no live run (it writes the row's ending if the row is live) and an id with no row (skipped silently); `end_turn([])` returns at once. It stops exactly the listed runs: another turn's runs in the same chat keep running. A listed queued run is never started by another run's slot release during the call.
- [ ] A run whose tool swallows the cancel: its row stays `stopped_with_turn`, its slot is already free, and the driver stops at its next step (it checks the run's stop state after each stored step, and `append_step` returns `None` for the ended run), so it makes no further model call. A test uses a tool that swallows `CancelledError` and a script with a further model call, and asserts that call never happens.
- [ ] The startup sweep marks every `waiting` or `running` row `interrupted` with "The app stopped while this sub-agent was running." The drain stops everything live with the stop path and returns when all are ended or after a short wait.
- [ ] Manager functions are never called inside a `write_transaction` block (stated in the module docstring and in `agents.md`, for leg 6's call sites).
- [ ] The app log carries run ids, states and counts, never a task, a report or a step's text.

**The driver (DD10, DD12, DD14)**

- [ ] Each sub-agent runs as its own task. Before anything else its coroutine sets `current_turn` to a new `TurnContext(session_id=<the parent's chat id>)` and `current_chat_session_id` to that id, and resets both on exit. A run started from the queue by another run's slot release sees its own context and the parent's chat id. The parent's `TurnContext` object is never mutated by a sub-agent.
- [ ] Steps are stored from `agent.messages`, not from what `step` yields: the driver notes `len(agent.messages)` before calling `step`, skips the task message `step` appends, and after each yielded message and once after the loop ends stores every message not yet stored, in order. (So a `continue` result, which is appended and never yielded, and a rewritten closing message are stored; the task itself is not, it is on the run row.) The step loop runs under `contextlib.aclosing`.
- [ ] A stored step is the message encoded as a chat message is (`message_to_dict`), with: no `images` entry; any image placeholder line in a tool result replaced by `[image not kept in this record]` (no image id in the stored text); and no metadata that carries a URL or token. The Developer lists the metadata keys tool results carry today and records which are kept. A stored step decodes and renders through `messages_to_ui_events`.
- [ ] When a step write returns `None` (the run was ended, or it or its chat was deleted) the driver stops quietly: no error-level log, the client closed, the slot freed.
- [ ] Endings, decided in this order after `step` returns, each reaching the record with its `state`, a plain `reason` where one applies, the report (the last non-empty assistant text of the run, or none) and token counts summed over the run's assistant messages:
  1. `needs_sign_in`: the loop left deferred tool calls (an MCP sign-in). The reason names the server (from the paused tool result's metadata `source_name`). The paused call's stored result is the plain sentence "This tool needs a sign-in, and a sub-agent cannot sign in." with no metadata (no consent URL is stored); each later deferred call of that message gets a stored tool-result step "Not run." so every stored call has a result. Nothing is broadcast to the chat.
  2. `step_limit`: `Agent.stopped_at_step_limit` is true.
  3. `out_of_room`: `turn_cut_off` finds a cut-off reply among the run's messages.
  4. `done`.
  - `error`: `step` raised; the reason is the exception's message, clipped to 500 characters; steps stored before the error are kept. A provider error at the first model call is this ending with no steps.
  - `stopped_by_agent`, `stopped_with_turn`, `stopped_by_operator`: the stop state set by the stopper (the last has no caller until Flight 2; the stop path accepts it).
  - `interrupted`: only from the startup sweep.
- [ ] The provider client is closed on every ending, including a stop while `waiting`, a cancel before the first step, and a quiet stop.

**Trust and secrets (DD11, the engine's part)**

- [ ] A sub-agent's own tool call fills a secret the parent is granted (the grant resolves through the chat id on the driver's turn context to the parent's name), and its stored step holds the placeholder and the masked result, never the value.
- [ ] `the_one/agent/taint.py` and `the_one/secret_store/` are unchanged in this leg.

**Pins, docs, gate**

- [ ] Unchanged: `tests/_platform_prompt_pins.py`, `tests/test_evals_fingerprint.py::DEFAULT_MEASURE_PROMPT_FINGERPRINT`, the trusted-tools pin in `tests/test_notes_tools.py`, `tests/test_evals_freeze.py`'s digests. If one fails, stop and report `[BLOCKED:...]`.
- [ ] `the_one/agents.md` "Sub-agents (M41)" gains: the package's modules; the manager's contract (submit, the one finish path, the one stop path, the slot rule, the write-once ending, never inside a write transaction, the per-test reset); the driver's context rule, with "EVERY new `agent.step` call site must set a turn context" updated to name the driver; how steps are stored; the ending order; the copied config; known limits (a parent renamed mid-run; a cancel mid-build if not fixed). The `TurnContext` docstring's claim that a tool runs "in a copied context" is corrected for Python 3.12 (same task, same context); the rule that tool bodies mutate the object and never call `ContextVar.set` stays.
- [ ] No file under `the_one/interfaces/web/` or `evals/` changes. No new module is over 800 lines.
- [ ] `ruff check` and `ruff format --check` pass; `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes, its query and `capped:` / `left out:` lines in the flight log.
- [ ] The flight-log entry states the manager's and the store's public functions with their exact signatures, for leg 5 to build on.

## Verification Steps

- Unit tests with `FakeLLM`, `StubTool` and scripted stand-ins (`tests/conftest.py`), databases from the session template, real chat and agent rows, no real model and no server. Sub-agents in the manager and driver tests are hand-built `Agent`s on `FakeLLM`; the build tests use the real factory.
- Timing tests use short real delays (tenths of a second) with generous bounds, or events; the 5-second wait and the close timeout are parameters a test can shorten. No test adds load.
- Falsify once each, by editing and restoring by editing, and report yes or no per test: the write-once ending; the finish path's done-callback (the cancel-before-first-step test); the shield on the stop path's tail (a second cancel during the wait); the queue removal in the stop path; the driver's stop check (the swallowed-cancel test); the context set inside the driver; `include_notes=False`; the surface source dropped; the image placeholder.
- `git diff -- the_one/agent/core.py` is the one expression.
- `make test-unit`, then the standard gate.

## Implementation Guidance

1. **Read first.** The flight's DD1, DD6, DD9 to DD14. `the_one/agents.md`: "Agent notes" (the turn-context rule), "Secrets (sortie 10)", "MCP F2 Client Foundation" (the pool), "Sub-agents (M41)" as leg 2 left it. Code: `the_one/agent/core.py` in full (`step`, `_run_iterations`, `_dispatch_tool_calls`, `_execute_tool`, the auth pause, `stopped_at_step_limit`, `aclose`), `the_one/agent/factory.py::_build`, `the_one/agent/prompt_layers.py`, `the_one/db/codec.py`, `the_one/llm/_stop_reason.py`, `the_one/db/_write_lock.py`.

2. **Order of work** (each step ends with its tests green): the MCP probe; DD1; the store transitions; the sub-agent text and the config copy; `include_notes` and `build_subagent`; the manager's finish and stop paths with a trivial driver; the real driver and its endings; docs and the gate.

3. **What `step` does** (from the design review; confirm as you read):
   - It appends the user message to `agent.messages` and never yields it. Every message is appended before it is yielded. A `continue` call's result is appended and not yielded. A degraded closing reply replaces `messages[-1]`.
   - After it returns: a sign-in pause leaves `agent._deferred_tool_calls` as `tcs[i:]`, which **includes** the paused call; that call already has a placeholder result as the last message, whose `metadata` holds `source_name`, `source_id`, `consent_url`. Only `tcs[i+1:]` have no result message.
   - A provider exception propagates out of the generator; a tool's exception is caught inside `_execute_tool`.
   - `aclose()` sets its closed flag before awaiting the client's close, so an interrupted close is not redone: hence the shielded finish path.
   - On Python 3.12 `asyncio.wait_for` runs the tool in the caller's task and context.

4. **The sub-agent text** (`the_one/subagents/prompt.py`; a starting draft, tuned in leg 7):
   > You are a sub-agent: a worker that another agent started for one task. The task is the first message. Nobody reads your work as you go and you cannot ask questions, so when something is unclear, decide, and say in your report what you assumed. Do only the task. When you finish, reply with your report: what you did, what you found, and anything that failed or is left undone. That reply is all the other agent receives, so put everything it needs in it.

5. **The live run.** One object per run in the manager: the row's id, chat id, agent name, the built agent, the task text, the driver task (none while queued), the stop state (none until a stopper sets it), the ended future (created on the running loop at submit), a finished flag. The stop reason travels on this object, set before `task.cancel()`; never through the exception.

6. **The driver**, in outline:
   ```python
   async def _drive(run):
       turn_tok = current_turn.set(TurnContext(session_id=run.session_id))
       chat_tok = current_chat_session_id.set(run.session_id)
       state = reason = None
       try:
           await store.mark_running(conn, run.id)
           base = len(run.agent.messages) + 1          # skip the task message
           async with aclosing(run.agent.step(run.task)) as steps:
               async for _ in steps:
                   if not await _store_new(run, base) or run.stop is not None:
                       return                            # ended or deleted: stop quietly
           await _store_new(run, base)
           state, reason = decide_ending(run)
       except asyncio.CancelledError:
           raise                                         # the stopper set run.stop
       except Exception as exc:
           state, reason = ERROR, clip(str(exc))
       finally:
           current_chat_session_id.reset(chat_tok); current_turn.reset(turn_tok)
           await asyncio.shield(manager.finish(run, state, reason))
   ```
   `finish` uses `run.stop` when it is set, else the driver's state; the task's done-callback calls it too, for a task that never ran its body.

7. **Slot release and the queue.** Releasing a slot schedules a manager-held task that reads the agent's limit (`agent_settings`) and starts queued runs of that chat while the running count is under it. A queued run keeps its built agent (and open client) while it waits; stopping it closes it.

8. **The process connection.** Use the same accessor `build_system_prompts` falls back to when `conn` is `None`; do not open a second connection.

9. **Gate.** Query suggestion: `'a per-tool time limit in the agent loop; a new sub-agents package with a manager and driver that run agents as tasks, store their steps and stop them; the notes layer is now optional in prompt assembly and the agent factory can build a sub-agent; agent builds, prompt assembly, tool timeouts, secrets in tool calls and MCP tool calls could break'`.

## Edge Cases

- **The parent agent is deleted while sub-agents run**: the cascade deletes the chat and its runs; each driver stops quietly at its next step write.
- **The parent is renamed while sub-agents run**: the sub-agent was built under the old name, so its later secret grants and MCP pool key resolve by a name that no longer exists. Record as a known limit; do not solve it.
- **A queued run stopped before it started**: ended with its stop state, its built agent closed, never `running`.
- **Two stoppers race** (an agent's stop and the turn's end): the first to set the stop state wins; the row's conditional write keeps one ending.
- **A sub-agent whose last assistant message is empty** (it ended on a tool result at the step limit): the report is its last non-empty assistant text, or none.
- **The step limit reached with a cut-off reply earlier in the run**: `step_limit` (the order above).
- **`mark_running` finds the row already ended** (a stop landed between submit and the first step): the driver stops quietly without calling the model.
- **The event loop differs between tests**: nothing from one test's loop survives into the next (the reset).

## Files Affected

- `the_one/tools/base.py`, `the_one/agent/core.py` - DD1
- `the_one/db/_subagent_runs.py` - transitions, `agent_settings`, `chat_owner`, the conditional `append_step`
- `the_one/subagents/__init__.py`, `prompt.py`, `config.py`, `manager.py`, `driver.py` - new
- `the_one/agent/factory.py` - `build_subagent`, `subagent=` on `_build`, the client close on a failed build
- `the_one/agent/prompt_layers.py` - `include_notes`
- `the_one/agent/_context.py` - docstring correction only
- `the_one/agents.md`
- `tests/conftest.py` - the manager reset fixture
- `tests/test_subagent_runs_store.py` - the conditional `append_step`, the new transitions
- `tests/test_subagents_*.py` - new
- `tests/test_python_module_size.py` - only if the factory passes 800

## Citation Audit

Checked by the Flight Director at base `8150cea1`, and by the Developer design review of 2026-12-17 (rows marked R), against the working tree with legs 1 and 2 landed.

- `the_one/agent/core.py::Agent._execute_tool` - `timeout = _get_tool_call_timeout()` then `asyncio.wait_for(tool.execute(**args), timeout=timeout)`; the timeout branch formats `f"tool {tool_call.name} timed out after {timeout:.0f}s"`; `self._secrets.prepare(tool_call.name, args)` runs before the call; no other watchdog bounds a tool call (R) - verified
- `the_one/agent/core.py::Agent.step` and helpers - the user message is appended and not yielded; messages are appended before they are yielded; a `continue` result is appended and not yielded; `_deferred_tool_calls = tcs[i:]` includes the paused call; `stopped_at_step_limit`; `aclose()` sets `_closed` before awaiting the client's close (R) - verified
- `the_one/llm/_stop_reason.py::turn_cut_off(messages, start)` - returns the cut-off message of a turn or `None` - verified
- `the_one/tools/base.py::Tool` - a plain ABC with class attributes `truncation_direction`, `Config`, `summary`; no per-tool timeout - verified
- `the_one/agent/_context.py` - `TurnContext` is a mutable dataclass; `current_turn`, `current_chat_session_id`, `current_tool_call_id` live there; `step` touches only `current_tool_call_id`; `SecretResolver._grant_agent` reads `current_turn` inside `prepare` and resolves `chat_sessions.agent_name` (R) - verified
- `the_one/agent/factory.py::_build(config, *, gleepglorp=False)` - the provider client is a local created by `get_provider` before the MCP and prompt awaits; the notes tool provider is gated only on `config.notes_enabled`; rules, the secrets block, `connector_bound`, knowledge tools and `current_time` resolve by agent name or chat id, so a sub-agent gets the parent's; `rich_visuals` changes only the prompt; the per-agent MCP tool cache write (`put_if_unchanged`) is keyed by name with the same overrides (R) - verified
- `the_one/agent/prompt_layers.py::build_system_prompts` - keyword-only options `conn, tool_available, now, knowledge, time_tool, exec_tools, tools_preloaded, visuals`; notes load through `AgentNoteRepository(conn).list_if_enabled(agent_name)`, which reads the agent's stored switch by name - verified
- `the_one/agent/config.py::AgentConfig` - `extra="ignore"`, no validators; `model_copy(update=...)` is shallow and does not validate (R) - verified
- `the_one/self_configuration/constants.py::is_surface_row`, `override_for` - the surface is attached only through `mcp_source_ids`; `override_for` ignores surface rows - verified
- `chat_sessions` - a connector's chat has `platform IS NOT NULL` (columns `platform, connector_id, channel_id, thread_id, peer_id`); a GleepGlorp chat is a row with `agent_name = 'GleepGlorp'`; a routine run's chat is a normal row with `platform` NULL (R) - verified
- `the_one/db/codec.py::message_to_dict` - writes image metadata only (never bytes) and `metadata`; `messages_to_ui_events` ignores `images`; a tool result's text already holds the image placeholder line with the image id (R) - verified; the exact placeholder format is the Developer's to read
- `the_one/db/_write_lock.py` - a fair `asyncio.Lock`, not re-entrant by task; a cancelled writer rolls back and releases (R) - verified
- `the_one/db/_subagent_runs.py` - leg 2's functions as listed under Context (leg 2's report and flight-log entry) - verified
- `the_one/mcp/_pool.py` - key `(agent_name, source_id)`, connections `interactive=False`, no client lock; `mcp/oauth/handlers.py` raises `SignInNotAvailable` before broadcasting for a non-interactive connection (R) - verified; concurrent calls on one connection are this leg's probe

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
