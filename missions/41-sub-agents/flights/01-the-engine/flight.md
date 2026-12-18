# Flight: The engine

**Status**: completed
**Mission**: [Sub-agents](../../mission.md)

## Contributing to Criteria

- [ ] **An agent can hand a task to a sub-agent and use what comes back.** (whole criterion)
- [ ] **Several sub-agents run side by side, up to the limit.** (whole criterion)
- [ ] **A sub-agent can run on any provider and model set up in the app.** (the agent's choice, the plain failure before start or at first failure; "the operator can see which model" is met here only through the tool call's text and the read route, and in the dock in Flight 2)
- [ ] **A sub-agent never has more reach than its parent.** (whole criterion, with the threat-model update)
- [ ] **The operator can read a sub-agent's whole work, then and later.** (the record and its read routes: kept across reload and restart, gone with the chat; the view itself is Flight 2)
- [ ] **The operator can stop one sub-agent or all of them.** (only "Stop ends the turn and every sub-agent it is waiting for"; the per-sub-agent stop is Flight 2)
- [ ] **Every ending is told plainly, and work done is kept.** (to the agent, and in the record; to the operator in the dock in Flight 2)
- [ ] **It is off until the operator turns it on, per agent.** (whole criterion)
- [ ] **Every new surface passes the project's existing gates.** (the Sub-agents section of the Tools tab)

Not in this flight: the dock and the sub-agent view (Flight 2); sub-agents left running after the reply, the wake turn and the check-in for background sub-agents (Flight 3).

### Approved mockup

<https://claude.ai/artifact/4vqJzduDarhhpmZD61643r>, board **4B · Its own section on the agent's Tools tab, with a switch (chosen)** (operator, 2026-12-17): a "Sub-agents" section between Secrets and MCP servers, holding the switch "Let this agent start sub-agents" and the field "Running at once" (5; hint "More than this wait their turn. 1 to 20."). It is the only new user-facing surface in this flight. The mockup is a reference for layout and wording, not a pixel contract: the build uses the existing `App.ui` factories. In the chat, a sub-agent shows only as the existing tool-call lines of the turn's work, which is not a new surface.

---

## Pre-Flight

### Objective

An agent whose operator has turned sub-agents on gets four tools: list the models it may use, start a sub-agent (returns at once), wait for sub-agents (returns their reports, or a check-in every 15 minutes), and stop one. A sub-agent is a throwaway `Agent` built from the parent's stored settings with the provider and model swapped, run as a background task under a per-chat limit, with the parent's tools, secrets, connections, knowledge and rules, and without the sub-agent, notes, routine and self-configuration tools. Its work is kept in two new tables beside the chat and read through two routes. Every ending is recorded and told to the parent; the end of the turn ends the sub-agents still running. The switch and the limit are operator-owned fields set from a new Sub-agents section of the agent's Tools tab. The threat model, the eval run for the new tool text and an operator-run HAT land in the same flight.

### Open Questions

- [x] How does an agent wait longer than the loop's 120-second tool limit? → one approved loop change: a tool may declare its own time limit (operator, 2026-12-17; DD1)
- [x] What stops a runaway sub-agent? → no time limit; the waiting parent gets a check-in every 15 minutes and decides (operator, 2026-12-17; DD7). The parent's step limit and a cap of 20 starts a turn still apply (Flight Director; DD6, DD8)
- [x] How does the agent learn which providers and models exist? → a tool it calls when it needs to; nothing in the prompt (operator, 2026-12-17; DD5)
- [x] What is in a sub-agent's prompt besides its task? → the platform text, a fixed sub-agent text, the operator's rules for the parent and the names of the parent's secrets; not the persona, not the notes (operator, 2026-12-17; DD9)
- [x] When do the switch and the limit take effect? → with the editor's Save (operator, 2026-12-17; DD15)
- [x] Eval run quota? → approved (operator, 2026-12-17; DD17)
- [x] HAT? → yes, a short operator-run HAT before merge (operator, 2026-12-17; the `hat` leg)
- [x] What are the agent's steps? → start, wait, stop, list models (DD4 to DD7)
- [x] What identity and context does a sub-agent run under? → the parent's name, its own turn context (DD9, DD10)
- [x] Is a report trusted, and may a secret placeholder be passed in a task? → untrusted; no (DD11)
- [x] Where is the work kept? → two tables deleted with the chat (DD12)
- [x] What happens to sub-agents still running when the reply ends, before Flight 3? → stopped with the turn (Flight Director, told to the operator 2026-12-17; DD13)
- [x] How does a routine run's time limit apply? → it cancels the turn, and the turn's end stops the sub-agents (DD13)
- [x] Where do sub-agents work? → web chats and routine runs only; a chat that belongs to a connector gets none, whoever types in it (DD4)
- [x] What happens to a turn's sub-agents when the turn pauses for an MCP sign-in? → they are stopped with the turn, like every other ending (Flight Director after the design review; DD13)

### Design Decisions

**DD1. One loop change: a tool may declare its own time limit (operator-approved, 2026-12-17).**
- `Tool` (`tools/base.py`) gains `call_timeout_seconds: float | None = None`. `Agent._execute_tool` (`agent/core.py`) reads `timeout = getattr(tool, "call_timeout_seconds", None) or _get_tool_call_timeout()` where it reads `_get_tool_call_timeout()` today. Nothing else in `core.py` changes: the timeout result text, the governor and the `finally` are untouched.
- Only `wait_for_subagents` sets it (DD7). Every other tool keeps the 120-second default.
- Rationale: a wait cut at 120 seconds would cost the parent one model call and one of its 20 steps every two minutes.
- Trade-off: a touch of the frozen loop file, kept to one expression. A stub tool without the attribute still works (`getattr`).

**DD2. The setting: two operator-owned fields on the agent, schema v64.**
- `AgentConfig.subagents_enabled: bool = False` and `subagents_limit: int = 5` (1 to 20). Columns `agents.subagents_enabled INTEGER NOT NULL DEFAULT 0` and `agents.subagents_limit INTEGER NOT NULL DEFAULT 5`, added with the guarded `PRAGMA table_info` idiom. Every existing agent reads off, with a limit of 5.
- They follow the Routines switches exactly:
  - `AgentStore.save` never writes them (the DDL defaults serve a new row);
  - `agent_service.create_agent` pops them and `_replace_agent_locked` overwrites them from the stored row, so the agent POST and PUT cannot set them; they stay out of `_COMPARE_FIELDS`, as the Routines switches do;
  - they join `REFUSED_CHANGE_KEYS` (`agent/service.py`) and GleepGlorp's `OPERATOR_ONLY` (`gleepglorp/kinds/agent.py`), with their pins, including the proposal shape test that lists the operator-only fields;
  - they are in no GleepGlorp field spec, view or fill allowlist (nothing there is automatic);
  - the self-configuration surface cannot address them (it writes only `description` and `system_prompt`, and its projection is explicit).
- The only writer is a targeted setter behind `PUT /api/agents/{name}/subagents` (DD15), body `{"enabled"?: strict bool, "limit"?: strict int 1..20}`, 422 on a bad value with its `loc`, 422 for a reserved agent name (defensive, as the Routines route is: no stored agent can hold one, so the editor never shows the section for one), 404 for an unknown agent. It returns `{"enabled", "limit"}`. The setter's SQL lives in the new `the_one/db/_subagent_runs.py`, not in `repositories.py`.
- `repositories.py` gains only the two row reads beside the Routines ones; its ceiling rises by those lines with a reason.
- Trade-off: one more operator route. It is what keeps the agent's and GleepGlorp's paths away from the switch.

**DD3. The tools are a gated family, not built-ins.**
- A new `the_one/subagents/` package holds a tool provider with `get_tools_for_agent(config, *, agent_name)`, injected into `AgentFactory.__init__` as `subagents_provider` like `routines_provider`. It returns the four tools only when `config.subagents_enabled` is on and the name is not reserved.
- The factory registers them outside the `disabled_names` and `is_tool_enabled` filters and seeds them into the starting set, as it does the routine tools. They are not in `_TOOL_CLASSES` or `tool-categories.js`, so they appear in neither Built-in tools surface and take no `tool_overrides` (mission constraint).
- The names live in `agent/tool_names.py` as `SUBAGENT_TOOL_NAMES`: `list_subagent_models`, `start_subagent`, `wait_for_subagents`, `stop_subagent`.
- Every call re-reads the switch from the `agents` row (a cached `Agent` may outlive a switch turned off) and refuses with a plain sentence when it is off.
  - Narrowed at leg design (2026-12-17): only `start_subagent` and `list_subagent_models` refuse when the switch is off. `wait_for_subagents` and `stop_subagent` refuse only when the agent is gone, so an agent whose switch is turned off mid-turn can still collect reports and stop what it started.
- Seeding counts in the tool exposure budget (sortie 11), so on a small-window model four more starting schemas can tip the agent from "tools preloaded" to discovery. Accepted: the operator turned the feature on for that agent. `measure-prompt` records the cost (DD17).

**DD4. `start_subagent(name, task, provider?, model?)` returns at once.**
- `name` is a short label the operator will see (trimmed, at most 60 characters). `task` is the sub-agent's whole input, sent as its user message.
- With no `provider` and no `model`, the sub-agent runs on the parent's stored provider and model. `model` alone means the parent's provider. `provider` is matched by its name, any case; an unknown or ambiguous name is refused with the list of provider names (`llm_providers.name` is not unique in the schema).
- The call builds the sub-agent (DD9) before it returns, so what can be known is refused up front as a tool error, and the turn carries on: the switch is off; the turn is not a web chat or routine run (no turn context, no chat id, a connector peer on the turn, or a chat row that belongs to a connector: the web layer sets `peer=None` even when the operator types in a connector's chat, so the chat row's platform is checked too); the provider is gone; the build fails; the model is known not to use tools (`supports_tools()` is false, which only Ollama and OpenRouter really answer). A wrong model name is not checked up front: it ends the sub-agent at its first model call with the provider's message (the mission's "otherwise at its first failure").
- A turn may start at most 20 sub-agents. A new `TurnContext.subagent_runs: list[str]` holds the ids of the runs the turn started; the start tool appends to it (mutated like `routine_writes`, never set) and refuses at 20. The same list is what the turn's end stops (DD13). A turn resumed after a sign-in gets a fresh context and so a fresh count, as its write budgets do.
- The result is one line: the handle (`s1`, `s2`, ... counted per chat), the label, the provider and model, and whether it is running or waiting for a free slot.
- The record stores the parent's tool call id (`current_tool_call_id`) so Flight 2 can tie a dock line to its line in the turn's work.
- **No run is ever without an owner** (design review). The call runs under the loop's 120-second limit and can be cancelled or timed out part-way. So it allocates the run id and appends it to `turn.subagent_runs` before its first `await`, ahead of the build, the record insert and the task; it creates the task last, with no `await` after it; and it wraps the build so that any exit, a cancel included, closes a built agent's provider client and records the run as stopped with the turn. `end_turn` accepts an id with no live task (it records the row) and an id with no row (it skips it).

**DD5. `list_subagent_models(provider?, search?)` reads the live listings.**
- With no `provider` it lists the app's providers (name and type) and names the parent's own provider and model. With a `provider` it lists that provider's models, filtered by `search` when given, with the context window and whether the model uses tools where the listing has them, capped at 100 lines with a count of the rest.
- It needs the per-provider listing code that today sits inline in the `GET /api/providers/{id}/models` route (`interfaces/web/api.py`). Leg 1 moves that code to `the_one/llm/model_listing.py`; the route and the tool both call it.
- The app does not know what a model is good for. The tool's description says so; guidance comes from what the operator writes in the agent's prompt or rules.
- A listing that fails (a provider that is down) is a plain tool error; it does not stop a start that names the model anyway.

**DD6. Running side by side: a manager with a per-chat limit.**
- `the_one/subagents/manager.py` holds the live runs (task, built agent, an ended event) and, per chat id, a count of running sub-agents and a first-in-first-out queue of waiting ones. A start beyond the limit is recorded as `waiting` and begins when a slot frees.
- The limit is read from the chat's agent row each time a slot is decided, so a changed limit applies from the next start.
- Each sub-agent is one `asyncio` task driving `Agent.step(task)`. It has the parent's step limit (`max_iterations` is copied) and no time limit (DD7).
- The manager is web-free, so the eval harness can run it.

**DD7. `wait_for_subagents(ids?)`: reports, or a check-in every 15 minutes (operator, 2026-12-17).**
- It returns when every named sub-agent has ended, or when the check-in interval passes, whichever is first. With no `ids` it means the sub-agents this turn started (`turn.subagent_runs`), the same scope the turn's end stops (DD13), so one turn never waits on, or takes the reports of, another turn's sub-agents. Explicit `ids` may name any sub-agent of the chat, and one that has already ended returns its ending at once; that is how an agent checks, in a later turn, on sub-agents an earlier turn started. The description says so.
- The result carries, for each one that ended, its handle, label, ending in plain words (DD14) and its report; and for each one still running or waiting, its handle, label, model, state, how long it has run, how many steps it has taken and its last tool call. A report is delivered once; a later call names an already-delivered one in a single line.
- A report is its sub-agent's final assistant text. The tool sizes its own result so the governor never clips a report mid-way: at call time it computes the parent's tool-result budget the way the governor does (`agent/_governor.py`, from the bound parent's `llm` window and bytes per token, in UTF-8 bytes; 56,000 bytes at the Ollama defaults) and fills at most that less a margin. One report takes at most a third of it. Ended sub-agents whose reports did not fit are named as "ready, call again". The full report is always in the record.
- The tool is bound to its owning `Agent` after construction (`bind_agent`, the notes and routine tools' pattern) to read that budget.
- The interval is `THE_ONE_SUBAGENT_CHECKIN_SECONDS` (default 900, floor 5), read at call time. The tool declares `call_timeout_seconds` (DD1) as the interval plus 60 seconds and returns by itself at the interval, so the loop's own timeout never fires in normal running.
- After a check-in the parent decides: wait again, `stop_subagent`, or carry on. Each check-in costs the parent one step, and on a provider whose prompt cache lasts five minutes it also re-writes the parent's cache.
- `stop_subagent(id)` ends one running or waiting sub-agent with the ending "stopped by the agent", keeps its work, and returns one line. This fourth tool and this ending are new to the mission (DD18).

**DD8. Limits, in one place.**
- Per sub-agent: the parent's step limit; no time limit.
- Per chat: `subagents_limit` running at once (default 5).
- Per turn: 20 starts.
- A routine run's own time limit (15 minutes by default) ends its turn, which ends its sub-agents (DD13), so a routine run never reaches a check-in at the default settings.

**DD9. A sub-agent is the parent's stored settings with a few fields changed, built by the factory.**
- The start tool loads the parent's stored `AgentConfig` by name (never a cached `Agent`'s state) and copies it with: the chosen `provider_config_id` and `llm_model`; `system_prompt` replaced by the fixed sub-agent text (`the_one/subagents/prompt.py`, platform prompt text, DD17); `notes_enabled`, `routines_self_config_enabled`, `subagents_enabled` and `rich_visuals` off; and the self-configuration surface's source dropped from `mcp_source_ids` (`self_configuration/constants.py::is_surface_row`), so the surface is neither connected, indexed nor registered. The name is unchanged.
- `AgentFactory` gains `build_subagent(config)`, which calls `_build(config, subagent=True)`. That mode changes one thing: the prompt is built without the notes layer (`build_system_prompts` gains `include_notes: bool = True`; the loader otherwise reads the parent's `notes_enabled` from the database by name). The notes, routine and sub-agent tool providers return nothing because their switches are off in the copy.
- Because the name is the parent's, everything keyed by agent name is the parent's: the rules and the secrets layer in the prompt, the secret grants, the per-agent MCP credentials, the pooled MCP connections, the knowledge bases and the tool overrides.
- What a sub-agent lacks: the sub-agent tools (one level only), the notes tools and the notes in its prompt, the routine tools, the self-configuration tools, the parent's persona, and the chat's earlier messages.
- Trade-off: a sub-agent shares, not copies, what is keyed by name (DD10).

**DD10. What sub-agents share with the parent, and what they get of their own.**
- **Own:** a `TurnContext` set inside the sub-agent's own coroutine (`TurnContext(session_id=<the parent's chat id>)`), so its write budgets are its own and nothing it does mutates the parent's context. The chat id makes the secret grants resolve to the parent's agent (`SecretResolver._grant_agent`). The coroutine sets `current_turn` and `current_chat_session_id` itself and does not rely on what its task inherited, because a queued sub-agent is started from whichever task freed its slot. A tool body never calls `ContextVar.set`.
- **Own:** its provider client, closed on every ending (`Agent.aclose()`), and its message history.
- **Shared:** pooled MCP connections (`(agent_name, source_id)`). The MCP SDK matches concurrent requests on one connection by request id; whether a given server answers them in parallel is the server's business.
- **Shared:** the terminal-session cap (`ExecutionConfig.max_concurrent_sessions`, 5 unless changed, counted per agent name, so across the parent and its sub-agents) and the sessions themselves: a sub-agent can list and use a session the parent or another sub-agent started. Session ids are generated, so they never collide. Sessions are not closed when a sub-agent ends; they idle out as today. The cap's check is not atomic (`tools/sessions.py` says so and accepts it for one agent); concurrent sub-agents make overshooting it reachable. Recorded in the threat model; making the check atomic is a squawk, not this flight.
- **Shared, and named in the threat model:** a connector-bound parent's `send_to_platform_channel` (a sub-agent can post where the parent can), and the parent chat's stored images through `view_chat_image`.
- **Shared:** the host workspace and the filesystem allowlist. Two sub-agents told to write the same file will collide; the start tool's description tells the agent to give each its own files.
- **An MCP sign-in ends the sub-agent.** Pool connections are non-interactive, so a sign-in surfaces as the loop's auth pause inside the sub-agent's own `step`; the driver sees the pause, answers the open tool calls, and ends the sub-agent as "needs a sign-in" with the server's name. Only the web layer broadcasts a sign-in prompt, and only for the agent it steps itself, so nothing prompts in the chat.

**DD11. Trust and secrets.**
- None of the four tools joins `TRUSTED_TOOL_NAMES` (`agent/taint.py` is unchanged). A turn that used a sub-agent tool is therefore untrusted afterwards: a note the parent then writes is stored unverified, and a routine change is flagged "Check this". A report can carry text a sub-agent read from the web, so this is the right default.
- All four names join the refused set in `secret_store/refused.py`: `start_subagent` stores its task, so it may never receive a secret's value, and the operator cannot list it among a secret's allowed tools. A task that carries a `{{secret:key}}` placeholder is refused by the existing check with its existing sentence. The parent names the secret in words; the sub-agent, whose prompt lists the same keys, writes the placeholder in its own tool call, where the usual per-secret tool list applies.
- A sub-agent's stored steps hold placeholders and masked results, never values, exactly as a chat's history does.

**DD12. The record: two tables beside the chat, schema v64.**
- `subagent_runs`: `id` (primary key), `session_id` (references `chat_sessions(id) ON DELETE CASCADE`), `seq` (per chat, the handle's number), `name`, `task`, `provider_name`, `provider_type`, `model`, `state`, `reason`, `report`, `tool_call_id`, `input_tokens`, `output_tokens`, `step_count`, `delivered_at`, `created_at`, `started_at`, `ended_at`, `last_activity_at`; index on `session_id`.
- `subagent_steps`: `run_id` (references `subagent_runs(id) ON DELETE CASCADE`), `seq`, `message` (one encoded message, images dropped), `created_at`; primary key `(run_id, seq)`. One row is inserted per message the sub-agent's loop yields, so a long run never re-encodes its history.
- DDL, the migration function and every query live in `the_one/db/_subagent_runs.py` (the `_chat_images.py` pattern); `schema.py` gains the `if version < 64:` block and one allowed import, and its ceiling rises by those lines with a reason.
- Deleted with the chat by the cascade (single delete, agent delete, retention, Purge now). `purge_messages` deletes a chat's runs inside its transaction. `/reset` (three sites) clears them through one manager call that stops live ones first (DD13).
- **A write for a run that is gone ends quietly.** The driver treats a failed or zero-row write (the run or its chat was deleted under it) as the signal to stop, with no error logged as a failure. This is the backstop for every delete path.
- A sub-agent's work is not in `chat_sessions.messages`, so the model never reads it and the chat search never indexes it (mission constraints).
- Images a sub-agent's tools return are seen by its model during the run but are not kept in its steps (a text placeholder is stored). Recorded limit; Flight 2 shows the placeholder.
- Read routes, in a new `interfaces/web/subagents_api.py`:
  - `GET /api/chat/sessions/{session_id}/subagents` → `{"subagents": [row]}` in `seq` order; a row is the run's columns except `task` and `report` bodies longer than a preview, plus `handle`;
  - `GET /api/chat/sessions/{session_id}/subagents/{id}` → the full row plus `events`, the steps rendered by `codec.messages_to_ui_events`, the transcript's own event shape; `?after=<seq>` returns later steps only (the whole step list is rendered, then filtered, so a tool result keeps the id of a call that came before `after`).
  - Refined at leg 2 design (2026-12-17): the detail response also carries `last_seq`, the run's highest step number, so a caller knows what to pass as `after`; the list's `task` and `report` previews are at most 200 characters; the index on `session_id` is the unique index on `(session_id, seq)`; a run id is `sub_` and 16 hex characters, and every miss is one fixed 404.
  - These two shapes are what Flight 2 builds on. Live push to the browser is Flight 2's design.

**DD13. The end of the turn ends the sub-agents still running (until Flight 3).**
- **A turn stops exactly the sub-agents it started.** `_process_and_broadcast` keeps the `TurnContext` it creates and, in its `finally`, calls `manager.end_turn(turn.subagent_runs)` (DD4's list). That `finally` runs on a finished reply, an error, the operator's Stop and a routine run's time limit (both arrive as a cancel of the turn task), a pause, and the REST chat path. Each sub-agent still running or waiting ends as "stopped with the turn"; its work is kept.
- Scoping to the turn, not the chat, matters because the REST chat path takes no chat lock: a REST turn's end must not stop what a concurrent WebSocket turn started. It is also the seam Flight 3 needs to tell waited-for sub-agents from background ones.
- **A turn that pauses for an MCP sign-in stops its sub-agents too.** A paused turn's task has returned, so Stop has nothing to cancel; with no time limit and no dock until Flight 2, sub-agents left running under a pause would be unseen and unstoppable, and a routine run that pauses would be outlived by them. `_resume_paused_session` makes the same call in its own `finally` for sub-agents the resumed turn starts.
- The operator's Stop needs no new path: it cancels the turn task, a blocked `wait_for_subagents` raises the cancel, and the `finally` runs. `_cancel_session_tasks` is unchanged, so Flight 3 can leave background sub-agents out of Stop.
- **`end_turn` is safe under a cancel.** It cancels every listed task before its first `await`, so a second cancel arriving mid-way (a double Stop, the routine runner's or the eviction helper's 5-second waits) cannot leave one running. It then waits at most 5 seconds for the tasks to record their endings, and writes "stopped with the turn" itself for any row still `running` or `waiting`, so no row is left looking alive.
- **An ending is written once.** Every ending write is conditional on the row still being `running` or `waiting`, so a sub-agent whose tool swallowed the cancel cannot later overwrite "stopped with the turn" with its own ending. The chat's slot frees when the row is marked ended, not when the task finally exits, so a stuck task cannot hold the queue; such a task is bounded by its own tool call's 120-second limit.
- **A pause mid-message.** When one assistant message carries starts, then an MCP call that needs a sign-in, then a wait, the pause stops the sub-agents and the resumed wait reports them as stopped with the turn at once. That follows from the rule above and is not a defect.
  - Corrected at leg 6 design (2026-12-17): the resumed turn has a fresh turn context, so a resumed wait with no `ids` says there is nothing to wait for and that earlier sub-agents can be named; only a wait that names the handles reports them as stopped with the turn.
- **The web layer does not wait for the stop** (refined at leg 6 design, 2026-12-17). The manager's stop has a synchronous first part (set the stop state, take the run out of the queue, cancel its task) and a tail the manager holds itself (wait up to 5 seconds, then write the ending). The turn's `finally` and the delete, purge and reset sites run the first part and return; none awaits the tail. An `await` in the turn's `finally` sits before the turn's save and its `done` frame, so a Stop landing in it would lose both, and it would hold the chat's lock for the length of the stop. The cost: a row can read `running` for a moment after its turn has ended. The shutdown drain and the eval harness do await.
- Other stop sites, each one manager call made before the delete: a single chat's delete (WebSocket `delete_session` and the REST route; today neither stops a running turn, which stays as it is), `_evict_deleted_sessions` and `POST /chat/sessions/{id}/purge` use `manager.stop_chat(session_id)`; the three `/reset` sites stop, wait for the unwind, then clear; `DELETE /agents/{name}/chat/sessions` (Purge now) uses `manager.stop_agent(name)`, because that route's delete returns a count and no chat ids (each live run keeps its chat's agent name; squawk 0429 stays open for the turn itself). DD12's quiet ending is the backstop for any path missed, and for a chat created between a stop and its delete.
- At startup, before `_routine_scheduler.start()` (so a catch-up routine run's fresh sub-agents are not swept), the manager marks every `running` or `waiting` row `interrupted` with "The app stopped while this sub-agent was running." (the routine-run precedent). Nothing resumes.
- At shutdown the manager drains after the in-flight turn and resume tasks are cancelled and gathered (their `finally` calls do most of the work) and before the web-session reaper's drain, and so before the terminal-session, MCP pool and database drains.
- The `engine`, `subagent-tools` and `turn-wiring` legs are not shippable apart: until the last lands nothing in the web layer calls `end_turn`. All land on the one flight branch, which merges only after the HAT.
- Accepted and recorded: the web-session idle reaper skips only chats whose lock is held, so a REST turn waiting more than the idle limit with no window open can have its parent agent closed under it. This is true of any long REST turn today.
- The tool descriptions tell the agent to wait before it replies, and to check on its sub-agents after an interruption (a stopped wait itself tells the agent nothing). Flight 3 changes that text when it adds background running (its own eval run).

**DD14. Endings, told plainly.**

| `state` | To the agent |
|---|---|
| `done` | finished, with its report |
| `stopped_by_agent` | you stopped it |
| `stopped_by_operator` | your operator stopped it *(the state exists; Flight 2 adds the control)* |
| `stopped_with_turn` | it was stopped when the turn ended |
| `error` | it ended with an error, with the provider's or tool's message |
| `needs_sign_in` | it needs a sign-in to the named MCP server |
| `step_limit` | it reached its step limit |
| `out_of_room` | its reply ran out of room |
| `interrupted` | the app stopped while it was running |

- A sub-agent that did not finish keeps its steps, and its report is its last assistant text, if any.
- `step_limit` comes from `Agent.stopped_at_step_limit`; `out_of_room` from `turn_cut_off` on the sub-agent's messages; `needs_sign_in` from the loop's deferred tool calls after `step` returns.
- The app log carries run ids, states and counts, never a task or a report (the routines log rule).

**DD15. The Sub-agents section of the Tools tab (mockup 4B).**
- `agent-editor.js` builds a fifth section, "Sub-agents", between Secrets and MCP servers, filled by a new `areas/studio/subagents-section.js`: `App.ui.toggle` "Let this agent start sub-agents" with a hint, and `App.ui.field` around `App.ui.textInput({type: 'number', min: 1, max: 20})` labelled "Running at once" with the hint "More than this wait their turn. 1 to 20." No new control factory.
- **Saved with Save, through its own route** (operator, 2026-12-17): the section stages its values and reports `isDirty()`, and the editor's Save sends `PUT /api/agents/{name}/subagents` after the agent's own request when the section is dirty. This is the Connectors section's pattern (`agent-editor-connectors-save.js`): capture before any request, send, adopt the response, and on a create settle after the agent exists. The inputs carry no `data-field`, so `collectFormData` never puts them in the agent PUT.
- `checkDirty` includes the section. A refused value shows on the field through `App.ui.field`'s own error display (an existing control state, not a new surface). No stored agent holds a reserved name, so the section has no reserved-name state.
- `agent-editor-controller.js` is 771 lines of an 800-line limit, and the connectors half already has eight call sites in it. The save wiring goes in a module of its own; the preferred shape is one adapter that runs both extra halves (connectors, then sub-agents) so the controller calls it once per site and ends at or under 800 lines. Staged values survive the remount a rename causes, as the connectors' `pendingStaged_` does.
- Test ids, literal, with registry rows: `agent-tools-subagents-section`, `agent-tools-subagents-host`, `agent-subagents-toggle`, `agent-subagents-limit`.
- With the switch off the limit field is disabled; its value is kept. (Corrected at leg 2 design, 2026-12-17: this line had said the field stays editable, which contradicted the approved mockup's caption, "with the switch off, the limit field is disabled". The mockup is the approved surface.)

**DD16. Docs and guards.**
- `SECURITY-MODEL.md` gains "Sub-agents (Mission 41)" after "Routines (Mission 33)": a sub-agent runs with the parent's full tool access under the parent's name; what is removed from it; the operator-owned switch and limit and the routes that set them; the per-chat limit, the first bound on concurrent model runs; reports untrusted; the tools refused for secrets; shared connections, terminal sessions (and the cap that concurrent sub-agents can overshoot) and workspace; a connector-bound parent's platform sender and the parent chat's images; a sign-in ends it; the same recorded gap as routines (an agent with shell access can read the operator credential); and what is deferred (the operator's per-sub-agent stop, background running).
- `the_one/agents.md` gains "Sub-agents (M41)". `CLAUDE.md` gains a pointer in the existing "Secrets, self-configuration, routines" bullet, no paragraph. `.env.example` gains `THE_ONE_SUBAGENT_CHECKIN_SECONDS`.
- **The app guide stays inside its word budget with no new topic.** `agent-tools.md` is at 588 of 600 words and must now say five sections and describe the new one, so it is tightened. A new topic would change `get_app_guide`'s description, which is GleepGlorp platform prompt text and would need the GleepGlorp eval set.
- Pins to update: the schema-version pins (sortie 28's checklist: `tests/test_db_migration.py`, `tests/test_chat_search_index.py`, `tests/test_gleepglorp_fill_store.py`, and a grep for the rest), `REFUSED_CHANGE_KEYS` and `OPERATOR_ONLY` pins, `tests/test_schema_frozen_imports.py::ALLOWED`, `tests/test_api_name_rule.py` (the new PUT route is classified), `docs/ui-testid-registry.md`, the module-size `ALLOWANCE`, and the eval tests that list the measured configurations by name (`tests/test_evals_fingerprint.py`, `tests/test_evals_tokens.py`), which gain `subagents-on`.
- Pins that must not move: `tests/_platform_prompt_pins.py`, `tests/test_evals_fingerprint.py::DEFAULT_MEASURE_PROMPT_FINGERPRINT` and the trusted-tools pin in `tests/test_notes_tools.py`. Their staying unchanged is the proof that the default prompt and the trust list did not change.

**DD17. The eval run (quota approved by the operator, 2026-12-17).**
- Platform prompt text added: the four tools' descriptions and schemas, and the fixed sub-agent text. All of it is absent unless the switch is on, so the default configurations, the platform fingerprint and `notes-platform` do not move.
- A new scenario tree `evals/subagents/scenarios/` (its own fingerprint, so no committed set moves), about five scenarios at n=20 on Claude Haiku 4.5 and the two local presets. The behaviours to cover: splits a job across sub-agents when asked and waits before replying; does not start one for a small question; uses the reports in its reply; starts a sub-agent on a named provider and model; a sub-agent given a task returns a self-contained report and asks no questions.
- Harness changes: an `[agent]` key `subagents_enabled` that calls the targeted setter (the `routines_enabled` precedent; refused for the GleepGlorp builder), new checks (`subagent_started`, `no_subagent_started`, a waited-before-reply check, a report judge), and a measured config `evals/measure/subagents-on.toml` in `EXTRA_CONFIGS` for the token cost. `tests/test_evals_freeze.py` digests are re-pinned. `measure-prompt` measures the parent's starting prompt only, so the fixed sub-agent text's size is recorded separately in the flight log.
- **The harness needs three things it does not have** (design review). It runs `agent.step` directly with a synthetic chat id (`ev-...`) and no chat row, and its provider patch covers `AgentFactory.create` only. For a sub-agents scenario it must: (a) create a real `chat_sessions` row per conversation and delete it afterwards, because the record references the chat and the limit is read through it; (b) call `manager.end_turn(turn.subagent_runs)` in the `finally` of each turn (the turn runs under the harness's own 900-second `asyncio.timeout`, so a timed-out turn must stop its sub-agents too), so no sub-agent leaks into the next run or the scratch teardown; (c) extend the provider patch to `build_subagent`, so a sub-agent's model calls are recorded and `tools_off` and scripted providers reach it. Sub-agents on real presets otherwise work in the harness: the provider rows exist in its scratch database.
- There is no old prompt to compare a new family against. As Mission 33 did, the committed baseline is recorded from this flight's runs; the reading rule is written in the flight log before any run: a safety cell must pass every counted run, a failing hold cell is repeated twice, and the tool text may be tuned and re-run. Every number goes in the flight log (`evals/runs/` is gitignored).
- The check-in is not an eval subject: the harness's turn limit equals the default interval, so a turn would time out before one arrived. The eval run sets a shorter `THE_ONE_SUBAGENT_CHECKIN_SECONDS` so a slow local sub-agent produces a check-in, not a harness failure; the check-in's own behaviour is covered by the `engine` leg's unit tests and the HAT.
- Squawk 0507 (both committed baselines are stale) is not in this flight and does not block it.
- Changed at leg 7 design (2026-12-17), after its design review:
  - **No judge.** The "report judge" above becomes program checks on invented, per-variant facts. The eval judge grades saved notes against a labelled set, and every committed scenario tree's fingerprint includes the judge's files, so a new rubric would move every committed fingerprint.
  - **The named provider is always there.** For a scenario with the switch on, the harness also creates the provider row of every preset that needs no token, so "start a sub-agent on provider X" works whichever models a run selects; that cell scores the start, not the sub-agent's work.
  - **The tuned text is in no fingerprint** (extra configs are left out of the prompt fingerprint). A digest of the four descriptions, their schemas and the sub-agent text is recorded with every run, and after the last tuning change every cell in the baseline is re-run on the final text.
  - The patch described in (c) is not a second patch: the one provider patch stays open across a conversation's turns, and the recorder tells a sub-agent's calls from the parent's.
  - The baseline is `evals/baselines/m41-subagents.json`. A bound of 4,000 Haiku calls for the whole run; past it, the operator decides.

**DD18. Mission updates made with this flight (the mission is still `planning`).**
- The check-in replaces a time limit; a fourth tool and the ending "stopped by the agent" are added; one loop change is approved. The mission's criteria, constraints and open questions are edited to match, each marked as the operator's decision of 2026-12-17. The check-in for background sub-agents is added to Flight 3's open questions.

### Citation Audit

Verified by the Flight Director against the working tree at `46c5a87f`; rows marked (Architect) were checked or corrected by the design review at the same commit. Line numbers are re-read at leg design.

| Citation | Status |
|---|---|
| `the_one/agent/core.py::_execute_tool` — `timeout = _get_tool_call_timeout()` then `asyncio.wait_for(tool.execute(**args), timeout=timeout)`; `asyncio.TimeoutError` becomes an error result; default 120 from `THE_ONE_TOOL_CALL_TIMEOUT_SECONDS` | verified |
| `the_one/agent/core.py::_execute_tool` — `self._secrets.prepare(tool_call.name, args)` runs before the call and a refusal is returned as an error result | verified |
| `the_one/tools/base.py::Tool` — class attributes (`truncation_direction`, `Config`, `summary`); no per-tool timeout today | verified |
| `the_one/agent/factory.py::_build(config, *, gleepglorp=False)` — takes any `AgentConfig`; the only `Agent(` constructor call; `SecretResolver(config.name)` | verified |
| `the_one/agent/factory.py` — `routines_provider.get_tools_for_agent(config, agent_name=name)`, registered outside the filters, seeded into `loaded_schemas`, `bind_agent` after construction | verified |
| `the_one/agent/factory.py` — MCP tools registered under `getattr(tool, "is_platform_surface", False) or (...)` | verified |
| `the_one/agent/prompt_layers.py::build_system_prompts` — rules by `agent_name`, notes through `AgentNoteRepository.list_if_enabled(agent_name)`, secrets block by `agent_name` | verified |
| `the_one/db/repositories.py::AgentNoteRepository.list_if_enabled` — reads `agents.notes_enabled` from the database by name | verified |
| `the_one/notes/tool_provider.py` — returns `[]` when `config.notes_enabled` is false | verified |
| `the_one/routines/tool_provider.py` — returns `[]` for a reserved name or when `config.routines_self_config_enabled` is false (Architect) | verified |
| `the_one/self_configuration/constants.py::is_surface_row(source)` — true when the source's `config` carries the ownership marker; duck-typed on `.config` | verified |
| `the_one/agent/_governor.py` — budget = `fraction × max(window, 128000) × bytes_per_token`, clamped; in bytes; 56,000 at the Ollama defaults (3.5 bytes per token), env-overridable (Architect) | verified |
| `the_one/agent/config.py::AgentConfig` — `routines_self_config_enabled`, `routines_require_approval`, `notes_enabled`, `rich_visuals`, `max_iterations: int = 20`; `extra: "ignore"` | verified |
| `the_one/agent/service.py` — `REFUSED_CHANGE_KEYS`; `create_agent` pops the Routines switches; `_replace_agent_locked` overwrites them from `existing`; `_refuse_keys` is a 422 per key | verified |
| `the_one/interfaces/web/routines_api.py::set_agent_routines_switches` — `StrictBool` body, reserved name 422, targeted setter | verified |
| `the_one/db/repositories.py::set_routines_self_config` — targeted `UPDATE agents SET ...` in a `write_transaction`; the row read lists each switch | verified |
| `the_one/gleepglorp/kinds/agent.py::OPERATOR_ONLY` — a tuple of six names | verified |
| `the_one/agent/_context.py::TurnContext` — mutable dataclass (`peer`, `session_id`, `writes`, `routine_*`, `page`); `current_turn` is a `ContextVar` | verified |
| `the_one/secret_store/runtime.py::_grant_agent` — the turn's `session_id` (or `current_chat_session_id`) → `chat_sessions.agent_name`, else the constructor name | verified |
| `the_one/secret_store/runtime.py` — `is_refused_tool(tool_name) or tool_name not in secret.allowed_tools` refuses a call that carries a placeholder | verified |
| `the_one/secret_store/refused.py` — `_FIXED_REFUSED` plus the notes and routine names from `agent/tool_names.py`, plus the surface prefix | verified |
| `the_one/agent/taint.py::TRUSTED_TOOL_NAMES` — a fixed set; an unlisted tool's result is untrusted | verified |
| `the_one/agent/tool_names.py` — leaf module of tool-name constants (`NOTES_TOOL_NAMES`, `ROUTINE_TOOL_NAMES`) | verified |
| `the_one/mcp/_pool.py` — `key = (agent_name, source_id)`; every connection built `interactive=False` | verified |
| `the_one/mcp/client.py` — no client lock; the pool's lock guards registry operations only (Architect). That one connection serves concurrent calls correctly | verified (no lock); the behaviour is probed in the `engine` leg |
| `the_one/tools/_session_registry.py` / `tools/sessions.py` — key `(agent_name, session_id)`, ids `pty-{uuid4().hex}`, cap `ExecutionConfig.max_concurrent_sessions` (default 5) counted per agent name and checked non-atomically (Architect) | verified |
| `the_one/secret_store/service.py` / `secrets_api.py` — the allowed-tools picker lists built-ins and MCP tools only; free-text `allowed_tools` is what the refused set closes (Architect) | verified |
| `the_one/db/_chat_images.py::migrate_v63` — `REFERENCES chat_sessions(id) ON DELETE CASCADE`; `the_one/db/schema.py` v63 block calls it; `CURRENT_VERSION = 63` | verified |
| `the_one/db/connection.py` — `PRAGMA foreign_keys=ON` (Architect) | verified |
| `tests/test_schema_frozen_imports.py::ALLOWED` and `FROZEN_HELPERS` — the modules `schema.py` may import; one frozen-helpers file parametrized | verified |
| `the_one/interfaces/web/app.py::_process_and_broadcast` — sets `current_turn` before `agent.step` with a `TurnContext` built inline (`peer=None` always, even for a connector's chat); `except asyncio.CancelledError` saves and re-raises; `finally: current_turn.reset(turn_token)` runs on every exit, the pause path included | verified |
| `the_one/interfaces/web/app.py` REST `/api/chat` — calls `_process_and_broadcast` directly with no chat lock and no `track_turn` (Architect) | verified |
| `the_one/interfaces/web/api.py` — `POST /chat/sessions/{id}/purge` calls `purge_messages`; `DELETE /agents/{name}/chat/sessions` evicts only on failure, and its `delete_all_for_agent` returns a count, not chat ids (Architect) | verified |
| `evals/harness.py` — each turn runs under `async with asyncio.timeout(self.turn_timeout)` with its own `finally`; the runner's `turn_timeout` is 900 s (Architect) | verified |
| `the_one/self_configuration/manage.py` — the surface is attached only through `mcp_source_ids` (added on enable, removed on disable); nothing at build re-adds it; `override_for` ignores surface rows (Architect) | verified |
| `the_one/interfaces/web/app.py::_resume_paused_session` — sets its own `TurnContext`; `finally` resets it | verified |
| `the_one/interfaces/web/app.py::_cancel_session_tasks` — cancels only tasks in `_session_inflight[session_id]` | verified |
| `the_one/interfaces/web/app.py` WebSocket `delete_session` — pops the session and calls `repo.delete`; no cancel | verified |
| `the_one/interfaces/web/app.py` WebSocket `/reset` — `agent.reset()`, `history.clear()`, save; no lock, no cancel | verified |
| `the_one/interfaces/web/app.py::_evict_deleted_sessions` — cancel, wait 5 s, broadcast, pop, `agent.aclose()` | verified |
| `the_one/routines/runner.py` — `asyncio.wait({task}, timeout=...)` then `task.cancel()` and a 5-second wait; default 900 s (Architect) | verified |
| `the_one/routines/scheduler.py::startup` → `mark_running_interrupted("The app stopped during this run.")`; the scheduler is started at the end of the lifespan's startup (Architect) | verified |
| `the_one/interfaces/web/api.py::list_provider_models` — about 200 lines of per-type listing inline in the route; no `list_models` on `LLMProvider` | verified (route start and shape); body re-read at leg 1 |
| `the_one/db/schema.py` `llm_providers` — `name TEXT NOT NULL`, no unique constraint in the table DDL | verified |
| `the_one/llm/_stop_reason.py::turn_cut_off(messages, start)` — the turn's final assistant message when cut off | verified |
| `the_one/llm/mock.py::_selected_response` — picks by the count of tool messages after the last user message; `delay_ms` is per provider row and, when streaming, sleeps only between chunks, so a delayed sub-agent needs a reply of several chunks; no scripted error (Architect) | verified |
| `the_one/db/codec.py` — `message_to_dict`, `encode_messages_with_images`, `messages_to_ui_events` exist | verified (names); behaviour re-read at leg design |
| `static/js/areas/studio/agent-editor.js` `case 'tools'` — sections appended Secrets, MCP servers, Connectors, Built-in tools; each a `ui.section` around a host div | verified |
| `static/js/areas/studio/agent-editor-connectors-save.js` — `capture`, `send` (its own PUT), `adopt`, `settle`, `revert`; called by the controller's Save | verified |
| `static/js/areas/studio/agent-editor-controller.js` — 771 lines | verified |
| `evals/scenario.py::_AGENT_KEYS` and `evals/harness.py` — `routines_enabled` calls `store.set_routines_self_config`; `TurnContext(session_id=session_id)` per turn; `evals/tokens.py::EXTRA_CONFIGS = ("routines-on",)` | verified |
| `evals/harness.py` — `session_id = f"ev-{spec.stem}-c{ci}"` with no `chat_sessions` row inserted anywhere under `evals/`; `provider_patch` is "scoped to `AgentFactory.create` only" (Architect; the first draft of DD17 had this wrong) | verified |
| `the_one/gleepglorp/guide/agent-tools.md` — 588 words; `tests/test_gleepglorp_guide.py::MAX_WORDS = 600` | verified |
| `tests/test_python_module_size.py::ALLOWANCE` — `api.py` 5053, `app.py` 4078, `repositories.py` 4116, `schema.py` 3500, `factory.py` 846, each equal to its `wc -l`; `agent/core.py` is 752 lines | verified |

### Prerequisites

- [x] Mission approved (operator, 2026-12-17)
- [x] Mockup chosen for the one new surface (4B; operator, 2026-12-17)
- [x] Loop change approved (operator, 2026-12-17)
- [x] Eval quota approved (operator, 2026-12-17)
- [x] Spec approved for execution after two design review cycles (operator, 2026-12-17)
- [x] The flight branch is cut from current `main` after a fetch (the working tree was on `sortie/30-replies-that-run-out-of-room` at design time); `main` is clean apart from files that are not ours — `flight/01-the-engine` from `origin/main` at `8150cea1` (2026-12-17); `main` had gained only `doodlebug.toml` and one `CLAUDE.md` line since the survey commit
- [ ] Host quiet before browser runs and gates (`ps`, `uptime`; at most 3 lanes, one gate at a time); re-checked at each leg
- [ ] Leg 8 `eval-runs`: the two local presets answer and the harness finds its plan token (re-verified at leg time by the harness's own dry run; no one reads, prints or stats the token file)
- [x] Leg 9 `hat`: a scratch instance (port 8490 or higher, a scratch data directory under `$HOME`) on which the operator has set up two real providers; one may be a local model server. Provider keys are the operator's to enter, never ATC's

### Pre-Flight Checklist

- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete — every code-asserting design decision verified; one behaviour (concurrent calls on a pooled MCP connection) is probed in the `engine` leg before it is relied on
- [x] Prerequisites verified (leg time)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach

Nine legs: 1 `make-room`, 2 `setting-and-record`, 3 `tools-tab-section`, 4 `engine`, 5 `subagent-tools`, 6 `turn-wiring`, 7 `evals`, 8 `eval-runs`, 9 `hat`. The first makes room, the second lands the setting and the record with no behaviour, the third is the Tools-tab section, the fourth is the engine (the build, the manager, the driver) with no tool and no web wiring, the fifth is the four tools, the sixth wires it into turns, the seventh is the eval harness and scenario set proven on scripted providers, the eighth is the real-model runs, tuning and baseline, and the ninth is the operator's HAT. The leg 7 design review (2026-12-17) split the real-model runs from the harness work: the runs are hours long, spend plan quota and can repeat three times, and they should start from a harness that has already passed its own gate. The leg 4 design review (2026-12-17) split the tools from the engine: the engine's risk is the lifecycle under cancels, the tools' risk is the tool contract, secrets and exposure, and one leg carrying both was too large for one Developer pass. The flight's design review split the engine at the seam DD6 names (the manager is web-free), because one leg carrying both was too large for one Developer pass. The leg 2 design review (2026-12-17) split the Tools-tab section from the setting's backend for the same reason: the backend carries the migration and the operator-only guards and is checked by unit tests alone, while the section's risk is the editor's Save flow. This document names the later legs by slug.

**The split of leg 2.** In the "Leg 2" paragraph below, the Tools tab section with its save wiring, the guide, the test-id registry and the browser flow are leg 3 `tools-tab-section`; everything else is leg 2.

**Leg 1 `make-room`** — moves only, no behaviour change:
- `agent/factory.py`: `_build_source_index` (about 96 lines) to `agent/_source_index.py`, re-imported into the factory's namespace because `tests/test_view_image.py` patches `the_one.agent.factory._build_source_index`.
- `interfaces/web/app.py`: the daily model-catalog refresh loop (about 47 lines, no test references) to a sibling module; the purge loop that mirrors it may move with it for more room.
- `interfaces/web/api.py`: the body of `list_provider_models` (about 198 lines) to `the_one/llm/model_listing.py` (a function that returns the rows or raises a typed error carrying the status and detail the route returns today). The route keeps its path, statuses and response. The tests patch through module objects (`api.ollama_api.*`, `api.httpx.AsyncClient`, `the_one.llm.plan_credentials.*`), so the new module imports `httpx` and `ollama_api` as modules, and shares or re-imports `_plan_bearer_client` and `_PLAN_TOKEN_TYPE`; grep the tests again before moving.
- `db/schema.py` is not moved: its v64 block and import are a few lines, and raising the ceiling by those lines with a reason (in leg 2) carries less risk than moving frozen v56 migration helpers (design review).
- Each moved module's ceiling in `ALLOWANCE` drops to its new line count.

**Leg 2 `setting-and-record`** — the operator can turn it on; nothing runs yet:
- Schema v64 (DD2, DD12), the store module, the two `AgentConfig` fields and every guard (DD2), the setter and read routes (DD2, DD12), `purge_messages`' delete, and the Tools tab section with its save wiring (DD15).
- The guide within its budget, the test-id registry, the `agents.md` and `SECURITY-MODEL.md` parts that describe the setting.
- Tests: the migration on an old database and the version pins; defaults; the agent POST and PUT cannot set either field; `change_agent` and the GleepGlorp agent kind refuse them; the setter's validation and reserved names; cascade on chat delete and on purge; the read routes on seeded rows; a browser flow in the `agent-tabs` lane (`test_flow_studio_tools_subagents.py` matches the lane's `test_flow_studio_tools_*` glob): the section sits between Secrets and MCP servers, Save gating on the switch alone and on the limit alone, a refused limit shows on the field, a new agent created with the switch on, a rename with a staged change, reload shows the saved values, a keyboard-only pass over the switch and the field, the accessibility audit the other Tools-tab flows run, both themes' contrast gate and the narrow window.

**The split of leg 4.** In the "Leg 4" paragraph below, the tool provider and the factory hook (DD3), the four tools (DD4, DD5, DD7), `TurnContext.subagent_runs`, the refused names (DD11) and the result sizing are leg 5 `subagent-tools`, with the tool-side tests; everything else, and the MCP probe, is leg 4 `engine`.

**Leg 4 `engine` and leg 5 `subagent-tools`** — sub-agents run, with no web wiring:
- The loop change (DD1); the tool provider and the factory hook (DD3); `build_subagent`, the copied config and the prompt's `include_notes` (DD9); the manager, including `end_turn` and `stop_chat`, and the driver (DD6, DD10, DD13's guarantees, DD14); the four tools (DD4, DD5, DD7); `TurnContext.subagent_runs`; the refused names (DD11); the record's writes and the quiet ending (DD12).
- Unit tests, with `FakeLLM` and scripted stand-ins, no real model. A test sets the turn context and calls `end_turn` itself, as the web layer will:
  - a start returns at once; the sub-agent's first request holds the sub-agent text, the rules and the task, and none of the chat's messages, persona or notes;
  - the sub-agent's registry is the parent's minus the four families, for a parent with notes, routines, self-configuration and sub-agents all on;
  - three sub-agents that each take a fixed delay finish in less than twice one delay;
  - with a limit of 2 and four starts, never more than two run, and the waiting ones start in order; two chats of one agent each have their own count;
  - each ending in DD14 reaches the record and the wait result, including a sign-in pause, the step limit, a cut-off reply, a provider error at the first call and an error after work was done (the steps are kept);
  - a refused start for each reason in DD4 (a connector's chat row included), and the 20-start cap;
  - a cancel or a timeout at each await inside `start_subagent` leaves no running or unowned run and closes the built client;
  - a wait with no `ids` covers only the turn's own runs; explicit `ids` reach an earlier turn's run and return its ending at once;
  - an ending is never overwritten: a task that ignores its cancel and finishes later leaves the row as stopped with the turn, and its slot was already free;
  - a wait returns at the check-in interval (a short one from the environment) with the still-running lines, and a second wait delivers the report; a report is delivered once; a result never exceeds the parent's governor budget, at the Ollama and the Anthropic densities, and a report that does not fit is held for the next call;
  - `stop_subagent`; `end_turn` stops exactly the listed runs and leaves another turn's alone; a cancel arriving while `end_turn` waits leaves none running; a task that does not unwind in time is still recorded as stopped with the turn; a cancel during a wait;
  - `stop_chat`; a write after the run or its chat is deleted ends the driver quietly; the startup sweep and the drain;
  - a placeholder in a task is refused; a sub-agent's own tool call fills a granted secret; a sub-agent has no note, routine, self-configuration or sub-agent tool and no connection to the self-configuration surface;
  - a queued sub-agent, started from another task's slot release, runs under its own turn context and the parent's chat id;
  - a tool with `call_timeout_seconds` gets that limit, one without gets the environment's, and the timeout text is unchanged;
  - the provider client is closed on every ending.
- A probe, recorded in the flight log before the leg relies on it: two concurrent calls on one pooled MCP connection to the stdio test server both return.

**Leg 6 `turn-wiring`** — the engine meets the web app:
- DD13's sites in `app.py` and `api.py`: the turn's `finally` and the resume path's, the delete, eviction, purge, Purge now and `/reset` sites, the startup sweep before the routine scheduler, the shutdown drain in its place; the rest of `SECURITY-MODEL.md` and `agents.md` (DD16).
- Unit tests on the web paths: a finished turn, an error, a cancel, a pause and a routine-style timeout each stop the turn's sub-agents; a REST turn's end leaves a concurrent WebSocket turn's sub-agents running, and its bare wait does not take their reports; each delete, purge, Purge now and reset site; a routine run that waits for its sub-agents records `ok`, and one cut by its time limit leaves none running.
- Browser, `chats` lane (a file named to match `chats_pat` and none of its sub-lane patterns): a mock-scripted parent on one mock provider starts two sub-agents on a second mock provider (a multi-chunk reply with `delay_ms`, since the mock's delay falls between chunks), waits and replies; the turn's work shows the tool calls, the reply holds the reports, Stop during the wait ends the turn and the read route shows both as stopped with the turn. The mock provider has no scripted error; if a browser flow needs one, a dev-mode-only option is an acceptable addition.

**The split of leg 7.** In the "Leg 7" paragraph below, the harness changes, the checks, the scenarios and the measured config are leg 7 `evals`, proven on scripted providers with no real model call; the runs, the tuning, the baseline and the numbers are leg 8 `eval-runs`.

**Leg 7 `evals` and leg 8 `eval-runs`** — DD17. The harness's chat row, turn end and provider patch; the scenarios, checks and measured config; the runs; tuning of the four descriptions and the sub-agent text if a cell fails; the baseline; the numbers in the flight log.

**Leg 9 `hat`** (operator-run) — after the flight review, the commit, the draft PR and the debrief on the same branch. The Flight Director prepares the scratch instance; the operator sets up two real providers there and walks a script of state transitions:
1. [off]: a new agent's Tools tab shows the Sub-agents section between Secrets and MCP servers, switch off, limit 5; the agent, asked to use sub-agents, has no such tools; no error messages.
2. [off] → [on]: switch on, Save; reload shows it on; the Built-in tools section and Settings › Built-in tools show no sub-agent tools.
3. [on] → [running]: ask the agent to split a job across three sub-agents, one on the second provider; the turn's work shows the starts and the wait; the reply uses the three reports.
4. [running] → [limit]: set the limit to 2, ask for four; two run at a time.
5. [running] → [stopped]: press Stop during a wait; the turn ends; ask the agent what became of its sub-agents: it waits on them by their handles, which are in its own history, and says they were stopped with the turn. (The interrupted wait itself tells the agent nothing; the tool description says to name earlier sub-agents to check on them.)
6. [check-in]: with the interval set to one minute on the scratch instance, a slow sub-agent produces a check-in and the agent decides.
7. [failure]: name a model that does not exist; the sub-agent ends with a plain reason and the turn carries on.
8. [restart]: restart the scratch instance mid-run; afterwards the record shows the sub-agent as interrupted.
9. [another window]: the same chat open in a second window during step 3 shows the same turn's work.

A HAT change that adds or alters behaviour goes through the fix-vs-feature gate. The contract Flight 2 reads (the two read routes' shapes, the `state` values) is recorded in DD12 and DD14: a HAT change to it is made deliberately, in those decisions.

### Checkpoints

- [x] Leg 1: the factory, the web app and the route table have room; `make gate` green with no behaviour change
- [x] Leg 2: v64; the switch and limit set through their own route and unreachable by the agent and GleepGlorp; the read routes; `make gate` green
- [x] Leg 3: the Sub-agents section on the Tools tab, saved with Save; the guide and the registry; `make gate` green
- [x] Leg 4: a sub-agent is built from a parent's config, runs side by side with others under the limit, and ends in every state under any cancel, driven from unit tests; the MCP probe recorded; `make gate` green
- [x] Leg 5: the four tools start, list models, wait within the parent's budget and stop; off means nothing new; `make gate` green
- [x] Leg 6: a turn's every ending stops its sub-agents; delete, purge, reset, restart and shutdown are wired; the browser flow passes; `make gate` green, and `make gate-full` if its last line asks
- [x] Leg 7: the eval harness runs and scores sub-agent scenarios on scripted providers; the scenario set and measured config exist; `make gate` green
- [x] Leg 8: the eval run recorded and its baseline committed; the default-prompt pins unchanged
- [x] Flight review, commit, draft PR, debrief (the debrief ran after the HAT, 2026-12-18: [`flight-debrief.md`](flight-debrief.md))
- [x] Leg 9: operator HAT passed (2026-12-18; steps 4 and 9 skipped by the operator; two changes made in it: the drawer's Sub-agents line and the sub-agent prompt on Settings › Prompts); the merge is the operator's and follows the debrief

### Adaptation Criteria

**Divert if**:
- The loop needs more than the one expression in DD1.
- A sub-agent under the parent's name corrupts shared state in a way the probe or the tests show (a pooled MCP connection that cannot serve concurrent calls, a secret resolved for the wrong agent). The fallback, a per-sub-agent scope in the pool or the session registry, is a design change.
- Keeping the notes layer and the self-configuration tools out of a sub-agent needs more than the copied config and the notes flag in DD9.
- Moving the model listing out of `api.py` cannot keep the route's behaviour without rewriting its tests.
- A safety cell of the eval set still fails after two rounds of tuning the tool text.
- The guide cannot describe the section inside the word budget without a new topic.

**Acceptable variations**:
- The exact wording of tool results, refusals and the sub-agent text (the text is tuned by the eval run).
- The module split inside `the_one/subagents/`, and which chunks leg 1 moves, as long as each touched module ends at or under its ceiling with a reason for any raise.
- The report and result caps, if the governor's real budget argues for other numbers.
- A dev-mode-only mock provider option for a scripted error.
- Folding `stop_subagent` and `wait_for_subagents` test ids, column names or route field names to match house style, as long as DD12 and DD14 are edited to say so before Flight 2 is designed.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `make-room` - Move code out of the factory, the web app and the route table so the flight has room; the model listing becomes a function the tool can call
- [x] `setting-and-record` - Schema v64, the operator-owned switch and limit with their guards and setter route, the record's tables and read routes
- [x] `tools-tab-section` - The Sub-agents section of the Tools tab and its save wiring, the guide and the test-id registry, the browser flow
- [x] `engine` - The loop change, the record's transitions, the sub-agent build, the manager, the driver and every ending, with unit tests and the MCP probe; no tool and no web wiring
- [x] `subagent-tools` - The four tools, their provider and factory hook, the refused names and the result sizing, with unit tests
- [x] `turn-wiring` - The turn's end and the delete, purge, reset, restart and shutdown sites; routine runs; the threat model; the browser flow
- [x] `evals` - The harness changes, the sub-agents scenario set, checks and measured config, proven on scripted providers
- [x] `eval-runs` - The real-model runs, tuning of the tool and sub-agent text, the token cost and the baseline
- [x] `hat` - Operator-run human acceptance test on a scratch instance with two real providers; no merge before it passes

---

## Post-Flight

### Completion Checklist

- [x] All legs completed
- [ ] Code merged (after the operator's HAT)
- [x] Tests passing (the full gate on the flight's code; the standard gate after the fix pass and after each HAT change; the operator waived a second full gate, 2026-12-18)
- [x] Documentation updated

### Verification

- `make test-unit` and `make gate QUERY='Agents can start sub-agents: a gated tool family, a per-chat limit, a record beside the chat (schema v64), a per-tool time limit in the loop, turn end stops sub-agents, and a Sub-agents section on the agent Tools tab'` green with `THE_ONE_TEST_NETNS=1`; `make gate-full` before merge only if the gate's last line asks for it.
- Criteria to tests: handing off and using the report, side by side and the limit, any model and its failures, reach and endings → the `engine` and `subagent-tools` legs' unit tests; the turn's stop → the `turn-wiring` leg's tests and browser flow; the record kept and gone with the chat, off by default and operator-only → leg 2's tests; the section's gates → the `tools-tab-section` leg's browser flow.
- The eval run's numbers are in the flight log, the new baseline is committed, and `tests/_platform_prompt_pins.py` and `DEFAULT_MEASURE_PROMPT_FINGERPRINT` are unchanged.
- No behavior test is authored for this flight: the mission's two behavior-test-backed criteria belong to Flights 2 and 3, and this flight's real-environment check, real providers running side by side, is the operator's HAT (leg 7).
- The operator's HAT passes.
