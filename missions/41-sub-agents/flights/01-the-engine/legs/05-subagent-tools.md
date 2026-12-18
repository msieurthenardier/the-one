# Leg: subagent-tools

**Status**: completed
**Flight**: [The engine](../flight.md)

## Objective

An agent with the switch on gets four tools (`list_subagent_models`, `start_subagent`, `wait_for_subagents`, `stop_subagent`) that start sub-agents on any provider and model, wait for their reports within the parent's own result budget, and stop them; an agent with the switch off sees nothing new.

## Context

- This leg is the second half of what the flight spec calls "Leg 4 `engine`" (split at the Developer design review of 2026-12-17). Leg 4 `engine` landed the manager, the driver, the sub-agent build and the record's transitions; this leg is the tool family on top of them.
- Flight decisions this leg implements: **DD3** (the gated tool family), **DD4** (`start_subagent`), **DD5** (`list_subagent_models`), **DD7** (`wait_for_subagents`, `stop_subagent`), **DD8** (limits), **DD11** (trust and secrets). Read them in the flight spec first.
- **One narrowing of DD3**, decided at leg design and recorded in the flight log: `start_subagent` and `list_subagent_models` re-read the switch on every call and refuse when it is off or the agent is gone; `wait_for_subagents` and `stop_subagent` refuse only when the agent is gone, so an agent whose switch is turned off mid-turn can still collect reports and stop what it started. An agent built after the switch is off has none of the four tools.
- Not in this leg: any edit under `the_one/interfaces/web/` (leg 6 `turn-wiring` calls `end_turn` and the stop sites; until it lands, a sub-agent started in a real chat would outlive its turn, so do not start a dev server and try it by hand); the threat-model section of `SECURITY-MODEL.md` (leg 6); `evals/` (leg 7).
- The four tool descriptions and parameter schemas are **platform prompt text**, seen only by an agent with the switch on. The default prompt must not change (pins below); the eval run that tunes these texts is leg 7. Write them plainly and briefly.
- Leg 4's flight-log entry gives the exact signatures of the manager (`submit`, `end_turn`, `stop_run`, the ended futures) and of the store's transitions (`new_run_id`, `create_run(run_id=...)`, the ending write, mark and clear delivered, `agent_settings`, `chat_owner`). Build on those; if one is missing or shaped differently from what this leg needs, add to it here and say so in the flight log.

## Inputs

- Legs 1 to 4 landed (uncommitted); the last gate green.

## Outputs

- `the_one/agent/tool_names.py`: the four names. `the_one/agent/_context.py`: `TurnContext.subagent_runs`.
- `the_one/subagents/tools.py`, `tool_provider.py`, `results.py` (the split is the Developer's).
- `the_one/agent/factory.py`: the `subagents_provider` hook and the GleepGlorp assert.
- `the_one/agent/_governor.py`: the shared budget function.
- `the_one/secret_store/refused.py`: the four names.
- `.env.example`: `THE_ONE_SUBAGENT_CHECKIN_SECONDS`. `the_one/agents.md`.
- Unit tests under `tests/test_subagents_*.py`.

## Acceptance Criteria

**The family (DD3)**

- [ ] `the_one/agent/tool_names.py` exports `LIST_SUBAGENT_MODELS_TOOL_NAME`, `START_SUBAGENT_TOOL_NAME`, `WAIT_FOR_SUBAGENTS_TOOL_NAME`, `STOP_SUBAGENT_TOOL_NAME` and `SUBAGENT_TOOL_NAMES` (`list_subagent_models`, `start_subagent`, `wait_for_subagents`, `stop_subagent`), and imports nothing new.
- [ ] `TurnContext` gains `subagent_runs: list[str]` (default empty, a fresh list per context): the ids of the runs this turn started.
- [ ] `AgentFactory.__init__` takes `subagents_provider`, defaulting (by a lazy import, as the notes and routines providers do) to the package's provider constructed with the factory itself, so a sub-agent is built by the factory that built its parent. `_build` asks it for tools as it asks the routines provider: registered outside the `disabled_names` and `is_tool_enabled` filters, their schemas seeded into the starting set, `bind_agent(agent)` called on each after construction. Each tool carries `_agent_name` (`tests/test_factory.py::test_agent_name_threads_to_tools`).
- [ ] The provider returns the four tools only when `config.subagents_enabled` is true and the name is not reserved; otherwise `[]` with no database call. So a sub-agent (its copied config has the switch off) and GleepGlorp get none, and the GleepGlorp build path asserts `subagents_enabled` is off beside its existing assert.
- [ ] An agent with the switch off has none of the four names in its registry or its starting schemas, and its system prompts and starting schemas are byte-identical to the working tree before this leg.
- [ ] The four names are in no built-in tool list: not in `_TOOL_CLASSES`, not returned by the route that lists built-in tools, no static file changes; a `tool_overrides` or `disabled_tools` entry naming one has no effect on registration.
- [ ] Leg 4's registry test is extended: for a parent with notes, routines, self-configuration and sub-agents all on, the built sub-agent has none of the four families and nothing else missing.

**`start_subagent` (DD4)**

- [ ] Parameters: `name` (required; trimmed; empty, over 60 characters, or holding a control character refused), `task` (required; empty refused), `provider` (optional), `model` (optional). No provider and no model means the parent's stored provider and model; `model` alone means the parent's provider; `provider` is matched by name, trimmed, ignoring case; an unknown name, or a name two providers share, is refused with the list of provider names.
- [ ] It returns one line as soon as the run is recorded and submitted (it never waits for a model call): the handle (`s1`, `s2`, ... per chat), the label, the provider and model, and "running" or "waiting for a free slot".
- [ ] Refused as a tool error, each with its own plain sentence, **with no row created and the run id removed from `turn.subagent_runs`** (so a refused start does not count against the cap and a later wait sees no phantom): no turn context or no chat id on it (the CLI); the turn has a connector peer; the factory has no agent store; the switch is off or the agent is gone; the chat row does not exist; the chat belongs to a connector (`platform` is not null); the chat belongs to another agent; the provider is unknown or ambiguous; the build fails or takes longer than 100 seconds (the sentence is plain, never the raw exception text); the built provider answers `supports_tools()` false (a `supports_tools()` that raises counts as true); the turn has already started 20 (counted before the id is appended).
- [ ] **No run without an owner.** The run id comes from `new_run_id()` and is appended to `turn.subagent_runs` before the tool's first `await`. Every refusal check runs before the row is inserted. After the insert the only steps are the synchronous `manager.submit(...)` and building the return line. If the call is cancelled or times out at any `await`: a built agent's client is closed; a row that was (or may have been) inserted is ended as `stopped_with_turn` through the conditional ending write; the id stays in `turn.subagent_runs`; the cancel is re-raised. No task is left running and no row is left `waiting` or `running`. A test injects a cancel at each await point, the row insert included.
- [ ] The switch and the limit are read in one query (`agent_settings`) before the build; that limit is what `submit` is given.
- [ ] The record holds the parent's tool call id (`current_tool_call_id`), the provider's name and type and the model.

**`list_subagent_models` (DD5)**

- [ ] With no `provider`: the app's providers (name and type), and which provider and model the agent itself runs on. With `provider` (matched as in `start_subagent`): that provider's models through `the_one.llm.model_listing.list_models_for_provider`, filtered by `search` (case-insensitive substring of id or name) when given, each line with the context window and tool support **where the listing has them** (absent fields are omitted, not guessed), at most 100 lines, then a count of the rest.
- [ ] A listing failure (`ModelListingError` or any exception) is a plain tool error saying the provider could not be reached and that a model can still be named directly. Neither the tool's text nor the log carries `ModelListingError.detail`, the exception text, a provider's key or its base URL.

**`wait_for_subagents` and `stop_subagent` (DD7)**

- [ ] `wait_for_subagents(ids?)`: `ids` is an optional list of handles (`s1`; case-insensitive; duplicates treated once). Omitted, it means the runs in `turn.subagent_runs`. If that is empty, or `ids` is an empty list, the result says there is nothing to wait for and that earlier sub-agents can be named by handle. A handle that is not a run of this chat is named as unknown without failing the rest; an id in `turn.subagent_runs` with no row is skipped silently.
- [ ] It returns when every named run has ended, or when the check-in interval has passed, whichever is first; a named run that had already ended returns at once. The interval is `THE_ONE_SUBAGENT_CHECKIN_SECONDS` (default 900, floor 5), read at call time. The tool waits on the manager's ended futures with its own timeout and never lets a `TimeoutError` escape; its `call_timeout_seconds` is a property returning the interval plus 60 (the loop's limit is only a backstop). It re-reads the rows after waking.
- [ ] The result has, for each ended run not yet delivered: handle, label, the ending in plain words (DD14's table) and the report; for each already delivered: one line saying so; for each still live: handle, label, model, state, how long it has run, its step count and its last tool call's name.
- [ ] **Delivered once, and only if returned.** The text is built first (no `await`), then the delivered marks are written, then the tool returns. The mark write is shielded; if the call is cancelled around it, the marks it wrote are cleared again (best effort under a double cancel, and said so in `agents.md`). A report is never marked delivered without having been in a returned result, except in that double-cancel case.
- [ ] **Sized to the parent's budget.** `the_one/agent/_governor.py` gains one pure function for the budget arithmetic (`tool_result_budget_bytes(max_context_tokens, *, fraction, floor, ceiling, bytes_per_token) -> int`) that `govern_tool_content` itself now calls; `govern_tool_content`'s existing tests pass untouched. At call time the wait tool computes the bound parent's budget with it (the parent's `llm.max_context_tokens` and `llm.bytes_per_token` read with the same `getattr` defaults `Agent._govern` uses, and `governor_defaults()`), and fills at most that less 1,024 bytes, measured in UTF-8 bytes. One report takes at most a third of it (cut at a character boundary, with a line saying the full report is kept in the record). Ended runs whose reports do not fit are listed as ready with "call again" and are not marked delivered.
- [ ] A test builds results with reports large enough to overflow, at the Ollama default (a 128,000-token window at 3.5 bytes per token: a 56,000-byte budget) and at an Anthropic density (3.7 bytes per token with a 200,000-token window: 92,500 bytes), and asserts the result's UTF-8 length is under the budget, that `govern_tool_content` returns it unchanged, and that the held reports arrive on the next call.
- [ ] `stop_subagent(id)`: ends one live run of this chat as `stopped_by_agent` through the manager's stop path (so it waits briefly for the run to unwind and the record is written either way), keeps its steps, and returns one line; an already-ended or unknown handle is said in one line and is not a tool error.
- [ ] The descriptions say, in plain words: `start_subagent` must be given the whole task in `task` because the sub-agent sees nothing else of the chat; give each sub-agent its own files; wait for your sub-agents before you reply, because any still running when you finish are stopped; after an interruption, name earlier sub-agents to check on them; the app does not know which model is good at what; a report is another model's work and may be wrong.

**Trust and secrets (DD11)**

- [ ] `the_one/agent/taint.py` is unchanged and none of the four names is trusted (the trusted-tools pin in `tests/test_notes_tools.py` is unchanged).
- [ ] All four names are in the refused set (`the_one/secret_store/refused.py`, imported lazily like the notes and routine names); `tests/test_secrets_store.py::TestRefusedSet::test_predicate` loops over `SUBAGENT_TOOL_NAMES` too. A secret whose allowed-tools list names one is refused on save, and a `start_subagent` call with a `{{secret:key}}` placeholder in any argument is refused by the existing check with its existing sentence, before `execute` runs, with no run created.

**Pins, docs, gate**

- [ ] Unchanged: `tests/_platform_prompt_pins.py`, `tests/test_evals_fingerprint.py::DEFAULT_MEASURE_PROMPT_FINGERPRINT`, the trusted-tools pin, `tests/test_evals_freeze.py`'s digests. If one fails, stop and report `[BLOCKED:...]`.
- [ ] `.env.example` documents `THE_ONE_SUBAGENT_CHECKIN_SECONDS`. `the_one/agents.md` "Sub-agents (M41)" gains the four tools and their gate, the owner rule, the switch narrowing, the delivery rule and the sizing rule with the shared governor function.
- [ ] No file under `the_one/interfaces/web/` or `evals/` changes. No new module is over 800 lines; if `the_one/agent/factory.py` passes 800, an `ALLOWANCE` entry at its exact count with a reason.
- [ ] `ruff check` and `ruff format --check` pass; `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes, its query and `capped:` / `left out:` lines in the flight log.
- [ ] Carried from leg 3: `ruff format --check` currently reports `tests/browser/test_flow_studio_tools_subagents.py`. Format that file (formatter only, no other edit) so the check passes over the whole tree.
- [ ] `the_one/agent/factory.py` is 774 lines after leg 4: the provider hook must fit in 26 lines (a compact helper beside the routines block), or the file gets an `ALLOWANCE` entry at its exact count with a reason.

## Verification Steps

- Unit tests with `FakeLLM`, `StubTool` and scripted stand-ins, databases from the session template, no real model and no server. A test plays the web layer: it sets `current_turn` to a `TurnContext(session_id=<a real chat row's id>)`, runs the parent's tools through `Agent._execute_tool` or `step`, and calls `end_turn(turn.subagent_runs)` itself.
- The flight's Technical Approach lists the cases under "Leg 4 `engine`"; the tool-side bullets there (the start's return and first request, the refusals and the cap, a cancel at each await, the wait's scope, check-in, delivery and sizing, `stop_subagent`, a cancel during a wait, the placeholder refusal) are each a test here.
- The check-in test passes an interval under a second through a seam on the wait, not through load or a long sleep; the environment reader's default and floor are tested on their own.
- Falsify once each, by editing and restoring by editing, and report yes or no per test: the id appended before the first await; a refusal removing its id; the cancel handler ending an inserted row; the provider's switch gate; the refused names; the result staying under the budget; delivered-only-if-returned.
- `make test-unit`, then the standard gate.

## Implementation Guidance

1. **Read first.** The flight's DD3, DD4, DD5, DD7, DD8, DD11; leg 4's flight-log entry (the signatures). `the_one/agents.md`: "Routines (M33)" (a gated tool family end to end), "Tool exposure (sortie 11)", "Secrets (sortie 10)". Code: `the_one/routines/tool_provider.py` and `routines/tools.py` (the family to mirror, `_RoutineToolBase` for `_agent_name` and `bind_agent`), the routines block in `AgentFactory._build`, `the_one/agent/_governor.py`, `the_one/secret_store/runtime.py::prepare`, `the_one/llm/model_listing.py`.

2. **The start tool's order**: read `current_turn` and make the await-free refusals (no context, no chat id, a peer, the cap, bad `name` or `task`); `run_id = new_run_id()`; `turn.subagent_runs.append(run_id)`; then inside `try / except BaseException`: `agent_settings` (switch and limit), `chat_owner`, resolve the provider, load the parent's stored config, build the copy, `factory.build_subagent` under `asyncio.timeout(100)`, `supports_tools()`, `create_run(run_id=run_id, ...)`, `manager.submit(...)`, return the line. On a refusal: close a built agent, remove the id, return the sentence. On a cancel: close a built agent, call the conditional ending write for `run_id` (harmless when no row exists), re-raise.

3. **Providers.** Load provider rows with `LLMProviderRepository(conn, get_encryptor(settings.data_dir)).list()`; the row is passed only into the factory or the listing function. Provider names are not unique in the schema, hence the ambiguity refusal.

4. **Model listing fields** vary by provider type: a context length is present for most cloud types and may be `None`; tool support is a `capabilities` list containing `"tools"` only for Ollama and OpenRouter. Show what is there.

5. **The wait**: `asyncio.wait(futures, timeout=interval)` on the manager's ended futures (it cancels nothing). On a cancel of the turn the `CancelledError` passes through the loop untouched and the turn's `finally` (leg 6) ends the runs.

6. **Gate.** Query suggestion: `'a new gated family of four sub-agent tools registered by the agent factory for agents with the switch on; a turn context field listing started runs; four names added to the secrets refused set; the tool governor budget is now a shared function; agent builds, tool exposure and search_tools, routine and notes tools, secrets refusal and tool result truncation could break'`.

## Edge Cases

- **Two starts in one assistant message** run one after the other (the loop runs tool calls in sequence); both are live after the second returns.
- **The switch is turned off while sub-agents run**: runs already started carry on for the rest of the turn; `start_subagent` and `list_subagent_models` refuse; `wait_for_subagents` and `stop_subagent` still answer.
- **The limit is lowered between two starts**: the later start queues; nothing is stopped.
- **A wait names a run of an earlier turn that ended long ago**: its ending is returned at once, or "already delivered".
- **A wait with a mix of unknown, delivered, ended and live handles**: one result with a line for each.
- **A report that is exactly at the third-of-budget cut**: not cut.
- **A multi-byte character at the cut**: the cut falls on a character boundary and the result still fits.
- **A store-less factory** (`AgentFactory()` in a test or the CLI): `start_subagent` refuses plainly.

## Files Affected

- `the_one/agent/tool_names.py`, `the_one/agent/_context.py`
- `the_one/subagents/tools.py`, `tool_provider.py`, `results.py` - new
- `the_one/agent/factory.py` - the provider hook, the GleepGlorp assert
- `the_one/agent/_governor.py` - the shared budget function
- `the_one/secret_store/refused.py`
- `.env.example`, `the_one/agents.md`
- `tests/test_subagents_*.py` - new; `tests/test_secrets_store.py` - the refused pin; `tests/test_python_module_size.py` - only if the factory passes 800

## Citation Audit

Checked by the Flight Director at base `8150cea1` and by the Developer design review of 2026-12-17 (rows marked R). Rows marked † are re-checked against leg 4's flight-log entry before this leg is marked `ready`.

- `the_one/agent/factory.py` - `__init__` takes `notes_provider` and `routines_provider`, each defaulting to a lazily imported provider; the routines provider's tools are registered outside the filters, seeded into `loaded_schemas` and `loaded_tool_names`, and bound with `bind_agent(agent)` after construction; seeded names are left out of `exposure_names`; `search_tools` lists registry tools; the GleepGlorp branch asserts `not (config.mcp_source_ids or config.kb_ids or config.routines_self_config_enabled)`; `AgentFactory` is constructed in the CLI, `app.py` (twice), `api.py` and `evals/harness.py`, all with the defaults (R) - verified
- `the_one/routines/tool_provider.py::RoutineToolProvider.get_tools_for_agent(config, *, agent_name)` - returns `[]` for a reserved name or the switch off - verified
- `tests/test_factory.py::test_agent_name_threads_to_tools` - asserts `_agent_name` on every registered tool (R) - verified
- `the_one/secret_store/refused.py` - `_FIXED_REFUSED` plus the notes and routine names, imported lazily and cached; `runtime.py::prepare` runs before `tool.execute`, scans every string argument, and refuses with "Secret `key` can't be used with the tool `<name>`." (R) - verified
- `the_one/agent/tool_names.py` - a leaf module; `NOTES_TOOL_NAMES`, `ROUTINE_TOOL_NAMES`, `__all__` - verified
- `the_one/agent/_governor.py::govern_tool_content` - `budget = int(fraction * max_context_tokens * bytes_per_token)` after flooring the window to 128,000, then clamped to `[floor, ceiling]` (defaults 1/8, 8192, 262144); compares UTF-8 byte length; content at or under the budget is returned unchanged (R) - verified
- `the_one/llm/model_listing.py::list_models_for_provider(provider)`, `ModelListingError(status, detail)` - `detail` can be the raw exception text (R) - verified
- `the_one/llm/base.py::LLMProvider.supports_tools` - async, default `True` - verified
- Web turns build `TurnContext(peer=None, session_id=...)` even in a connector's chat; only the connector inbound path sets a peer, so both the peer check and the `platform` check are needed (R) - verified
- Leg 4's signatures, as landed (re-checked 2026-12-17 against its report, its flight-log entry and `the_one/subagents/manager.py`): `get_manager()`; `submit(row, agent, task, agent_name, limit) -> bool` (synchronous); `async end_turn(run_ids)`; `async stop_run(session_id, run_id, state) -> bool`; `ended_future(run_id) -> Future | None` (`None` once the run has ended and been forgotten, so a waiter re-reads the row); the store's `new_run_id()`, `create_run(..., run_id=None)`, `end_run(conn, run_id, *, state, reason=None, report=None, input_tokens=0, output_tokens=0) -> bool`, `mark_delivered(conn, run_ids)`, `clear_delivered(conn, run_ids)`, `agent_settings(conn, name)`, `chat_owner(conn, session_id)`; `subagent_config(parent, *, provider_config_id, llm_model)` in `the_one/subagents/config.py`; `AgentFactory.build_subagent(config)`. `the_one/agent/factory.py` is 774 lines - verified

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
