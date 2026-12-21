# Mission: Sub-agents

**Status**: completed

## Outcome

An agent can hand parts of a larger job to sub-agents, so one chat can orchestrate
work across several workers, each with its own context and its own model.

- **Throwaway workers.** The agent starts a sub-agent for one task, with a prompt it
  writes on the spot. The sub-agent works in its own context, returns a report and is
  gone. It is not a stored agent and has no row in Agents or Chats.
- **Any model.** The agent may run each sub-agent on any provider and model set up in
  the app, so a strong model can plan and cheaper or local models can do the legwork.
- **Never more reach than the parent.** A sub-agent has the parent's tools and nothing
  more.
- **Side by side.** Several sub-agents run at once, up to a limit the operator sets per
  agent (5 unless changed). The agent may wait for them, or leave them running, finish
  its reply and be woken when they return.
- **Nothing hidden.** The operator sees every sub-agent while it runs, can stop one or
  all, and can read each one's whole work later.

The approved mockup is the design reference:
<https://claude.ai/artifact/4vqJzduDarhhpmZD61643r> (layouts chosen by the operator on
2026-12-17; its "Decided" note lists the choices below). It is a reference for layout and
wording, not a pixel contract: the control library's own classes decide spacing.

## Context

The operator asked for this on 2026-12-17: agents should be able to spin up sub-agents
dynamically, with their own context and prompts, on any available provider and model,
"much the way Claude Code does it", so a parent agent can orchestrate more complicated
work. Mission 01 deferred "multi-agent coordination (agents delegating to each other)"
to a future mission; nothing since has planned it.

Facts about the codebase that shape the design. They come from a survey at `46c5a87f`
and the Architect's review of this draft; each flight design re-verifies them.

**The loop and tools**

- **The loop already runs without a chat window.** `Agent.step()`
  (`the_one/agent/core.py`) has no web dependency; the CLI, connectors and evals call it
  directly.
- **The loop is frozen.** A touch of `agent/core.py` needs the operator's approval
  (Missions 23, 27, 28). New tool families are added through the factory's provider
  hooks, not by changing the loop (Mission 33).
- **Tool calls in one assistant message run one after another**, each with a timeout
  (120 seconds unless `THE_ONE_TOOL_CALL_TIMEOUT_SECONDS` says otherwise), and each
  result is clipped by the governor (`agent/_governor.py`). A sub-agent run inside one
  blocking tool call would be killed, clipped and never run beside another. A tool that
  starts a sub-agent and returns at once escapes all three without a loop change.
- **A tool cannot report progress.** It returns one string at the end. The only
  out-of-band broadcast from inside a tool is the MCP sign-in prompt.
- **The loop's one pause has no owner inside a sub-agent.** A tool result marked
  sign-in-required makes the loop park its remaining tool calls and return; the web
  layer resumes it. A sub-agent that hits an MCP sign-in has nobody to resume it, and
  its prompt would be routed to the parent chat.
- **No tool calls a model today.** The only callers of `get_provider` and `.stream`
  outside `the_one/llm/` are the factory and the loop. The self-configuration read tools
  deliberately avoid building an `Agent` inside a tool call.

**Building a sub-agent**

- **An agent can be built from a config that is not stored.**
  `AgentFactory._build(AgentConfig)` (`the_one/agent/factory.py`) is how GleepGlorp is
  built. It still reads providers, tool configs and bindings from the database.
- **Reach follows the name and the turn's context, not a stored row.** MCP connections
  are pooled by `(agent_name, source_id)` (`mcp/_pool.py`) and terminal sessions by
  `(agent_name, session_id)`, with at most 5 terminal sessions per agent
  (`tools/_session_registry.py`). Secret grants are looked up from the chat the turn's
  context names (`secret_store/runtime.py`). Sub-agents under the parent's name share
  the parent's connections, terminal cap and terminal ids.
- **A nested run shares the parent's turn context by reference** (`agent/_context.py`):
  the session id, routine information and the note and routine write budgets are one
  mutable object unless the sub-agent is given its own.
- **Each built agent owns a provider client** that must be closed on every ending
  (`Agent.aclose`).
- **An agent has exactly one provider and one model** (`agents.provider_config_id`,
  `llm_model`). Nothing scopes which providers an agent may use, so "available" means
  every `llm_providers` row and every model its live listing returns
  (`GET /api/providers/{id}/models`).
- **There is no single capability record for a model.** Limits come from the model
  catalog (`llm/model_catalog.py`). Whether a model can use tools is only really known
  for Ollama and OpenRouter (`supports_tools`, which answers yes when it cannot tell).
- **An agent's step limit exists**: `max_iterations`, 20 unless changed.

**Chats, turns and stopping**

- **A chat is one `chat_sessions` row with its history in one JSON blob**, re-encoded
  whole on every save (`_save_session_to_db`, `interfaces/web/app.py`). The chat search
  index reads messages by their position in it (`db/_chat_search.py`). There is no
  parent or child link and no kind column. Images already live beside the chat in their
  own table that is deleted with it (`chat_images`).
- **A turn is driven by the web app.** `_process_and_broadcast` turns the loop's yields
  into WebSocket frames under a per-chat lock that is not re-entrant and is held only
  while a turn runs (`sessions/_locks.py`). "Working" in the Chats list means the lock
  is held or a turn is in flight; a sub-agent still running after the reply holds
  neither.
- **Turns that no operator message starts already have a seam.** `TurnHost`
  (`sessions/turn_host.py`) lets a server-side caller start a turn; routine runs use it
  (`routines/runner.py`), and an approved GleepGlorp proposal starts one too.
- **Every finished turn passes one hook**, `track_turn`, which also records the reply
  that makes a chat unread (`reply_seq`, Mission 38).
- **Stop is one per chat.** A WebSocket `cancel` cancels the chat's task; partial text
  is saved and unanswered tool calls are repaired.

**The browser**

- **The transcript shows a turn's work as one closed group** (`App.ui.turnWork`), with
  three item kinds; an unknown kind throws. A tool call is a line of text. There is no
  per-tool progress, duration or stop.
- **The chat area can already run more than one transcript** (`App.chat.create`, the
  GleepGlorp drawer profile).
- **The agent's Tools tab is a stack of sections**: Secrets, MCP servers, Connectors,
  then Built-in tools, ticked per agent in category tiles (`agent-editor.js`,
  `tools-tab.js`).

**Settings, safety and process**

- **A built-in tool is on for every agent unless ticked off** (`enabled_tools` empty
  means all on, `agent/config.py`). The precedent for "off until the operator turns it
  on, with its own limit" is routines: operator-owned fields on `AgentConfig`
  (`routines_*`) that the agent's own self-configuration and GleepGlorp's fills are
  kept away from (`agent/service.py`).
- **Nothing counts or caps model calls.** There is no rate limiting, no registry of
  running agents and no cost accounting. Token usage is kept per assistant message and
  shown only in the composer's context gauge.
- **The threat model treats unattended turns as the risk to control**
  (`SECURITY-MODEL.md`, routines): secrets are granted per agent with a list of tools
  that may receive them, and tools that store or publish what they are given are
  refused. A new tool's result is untrusted unless listed as trusted
  (`agent/taint.py`), which limits what the agent may write afterwards.
- **A built-in tool's description and schema are platform prompt text.** They land with
  an eval run compared against the baselines, including token cost (`evals/README.md`).
- **Three touched modules are exactly at their size ceilings**:
  `interfaces/web/app.py`, `db/schema.py` and `agent/factory.py`
  (`tests/test_python_module_size.py`).

## Success Criteria

- [x] **An agent can hand a task to a sub-agent and use what comes back.**
  - The agent writes the sub-agent's task and instructions itself, in the turn.
  - The sub-agent starts with only what the agent gave it: none of the chat's earlier
    messages are in its context.
  - Its report comes back to the agent whole enough to act on, and the agent's own
    context holds the report, not the sub-agent's working steps.
- [x] **Several sub-agents run side by side, up to the limit.**
  - Three sub-agents started together finish in less time than the three would take
    one after another.
  - No more than the limit run at once in one chat; the rest wait and start as others
    end.
  - The limit is 5 unless the operator changes it for that agent. It counts per chat:
    two busy chats of one agent each have their own.
- [x] **A sub-agent can run on any provider and model set up in the app.**
  - The agent can choose a different provider and model for each sub-agent, including
    ones other than its own.
  - The operator can see which model each sub-agent ran on.
  - A choice that cannot work ends that sub-agent with a plain reason the agent can act
    on, and the turn carries on: before it starts when that can be known (the model is
    gone, or is known not to use tools), otherwise at its first failure.
- [x] **A sub-agent never has more reach than its parent.**
  - It can use the tools, secrets, connections and knowledge the parent can, and no
    others.
  - It cannot start sub-agents, write the parent's notes, create or change its routines,
    or revise its prompt.
  - An agent without the setting cannot start one by any route, and neither the agent
    nor GleepGlorp can turn the setting on or raise the limit.
  - *(Checked against the threat model, which is updated in the same flight.)*
- [x] **The agent can leave sub-agents running and be woken when they return.**
  - The agent may finish its reply while sub-agents it left in the background are still
    working; the composer is free.
  - When one returns, the agent starts a turn on its own, reads the result and carries
    on. Sub-agents that return together are taken in one turn.
  - If the operator sends a message first, a returning sub-agent is handed to the agent
    inside that turn; no second turn starts.
  - The self-started turn is marked in the transcript as started by a returning
    sub-agent, and its reply marks the chat unread as any reply does.
  - *(Behavior-test-backed: a background sub-agent returns after the reply.)*
- [x] **The operator can see every sub-agent while it runs.**
  - While any sub-agent of a chat is running, the chat shows each one's name, model,
    state, what it is doing and how long it has run.
  - The Chats list shows the chat as working for as long as the agent or any of its
    sub-agents is running.
  - A window opened or reloaded mid-run shows the same.
- [x] **The operator can read a sub-agent's whole work, then and later.**
  - Opening a sub-agent shows its task, its steps, its report and the tokens it used,
    read-only, with a way back to the chat.
  - It follows a running sub-agent live.
  - It is still readable after a reload, a server restart and an app restart, for as
    long as the chat exists, and is gone when the chat is deleted or cleared.
- [x] **The operator can stop one sub-agent or all of them.**
  - Stop ends the turn and every sub-agent it is waiting for.
  - Each running or waiting sub-agent has its own stop; the agent is told that one was
    stopped and carries on with the rest.
  - Background sub-agents can be stopped after the reply without starting a turn.
  - *(Behavior-test-backed: one of several is stopped mid-run.)*
- [x] **Every ending is told plainly, and work done is kept.**
  - Done, stopped by the operator, stopped by the agent, stopped with the turn, ended
    with an error, needs a sign-in, reached its step limit and ran out of room each read
    as such, to the operator and to the agent.
  - A sub-agent that did not finish keeps the work it did.
  - A server restart ends running sub-agents; afterwards the chat says so and shows
    none as running.
- [x] **It is off until the operator turns it on, per agent.**
  - After upgrading, no existing agent can start sub-agents, and a new agent cannot
    either.
  - The operator turns it on with a switch, and sets the limit, in a Sub-agents section
    of the agent's Tools tab, above MCP servers. It is not one tick among the built-in
    tools.
  - There is no app-wide switch and no app-wide default for the limit, and sub-agents
    do not appear among the built-in tools, in Settings or on the agent's Tools tab.
- [x] **Every new surface passes the project's existing gates**: keyboard and screen
  reader use, the contrast gates in both themes, and the smallest supported window with
  no sideways scroll.

## Stakeholders

- **The operator** (the app's single user): wants an agent to take on larger jobs by
  splitting them up, on the models that suit each part, without losing sight of what is
  running or what it did.
- **Operators of small local models**: a sub-agent on a local model must fail plainly,
  not hang, when the model cannot do the job. A local server that serves one request at
  a time will run sub-agents one after another whatever the limit says.
- **Future flights touching chats, tools or the loop**: inherit the record of a
  sub-agent's work, the way a turn can start with no message from the operator, and
  whatever the loop gains.

## Constraints

- **Sub-agents are not agents.** No stored agent, no row in Agents or Chats, no reuse of
  a sub-agent after it returns, and no messaging one while it runs (the agent's task is
  its only input).
- **One level only.** A sub-agent cannot start sub-agents.
- **No per-agent list of allowed models, and no spending cap.** Any provider and model
  set up in the app may be chosen (operator decision, 2026-12-17). Cost accounting and
  rate limiting are out of scope; token counts are shown per sub-agent.
- **No app-wide setting** (operator decision, 2026-12-17): the switch and the limit are
  per agent, and they are the operator's. The agent's own self-configuration cannot
  change them.
- **Not listed as a built-in tool** (operator decision, 2026-12-17): the tools an agent
  uses to start and collect sub-agents do not show under Settings › Built-in tools or
  in the Built-in tools tiles of the agent's Tools tab, so they have no app-wide
  switch, no per-agent tick and no editable description there. The Sub-agents section
  is their only control.
- **Only a turn writes the chat.** A sub-agent never writes the chat's history. Its
  report reaches the agent only as part of a turn that holds the chat's lock, and its
  own work is kept beside the chat, not inside the history the model reads.
- **A sub-agent that needs a sign-in ends** with a plain reason; it does not pause, and
  it does not prompt in the parent chat.
- **Running sub-agents do not survive a restart.** Their work so far is kept; nothing
  resumes.
- **GleepGlorp gets no sub-agents.** The built-in assistant is unchanged.
- **Connector chats get no sub-agents in this mission**, and a routine run may only
  wait for its sub-agents: a routine run ends with its reply, so there is nothing to
  wake, and its time limit ends the sub-agents with it (operator decision, 2026-12-17).
- **A sub-agent's work is not searched** by the Chats search (operator decision,
  2026-12-17).
- **Loop changes need the operator's approval.** One is approved (operator decision,
  2026-12-17, Flight 1): a tool may declare its own time limit, so the agent's wait for
  its sub-agents is not cut off at the loop's 120 seconds. Any other touch of
  `agent/core.py` is named and approved before legs are locked.
- **No time limit on a sub-agent** (operator decision, 2026-12-17). Instead, the agent
  is told every 15 minutes which sub-agents are still running and what each last did,
  and it decides: wait on, stop one, or carry on. The agent can stop a sub-agent itself.
  A sub-agent keeps the parent's step limit.
- **Platform prompt text lands with an eval run.** The new tools' descriptions and
  schemas, and any sentence added to the platform prompt, are compared against the
  baselines with their token cost. Evals spend plan quota and need the operator's
  go-ahead.
- **The threat model is updated in the same flight** as the behavior it describes.
- **Size ceilings hold.** New code goes in new modules; a ceiling is raised only with a
  one-line reason.
- **The UI follows the project's conventions:** controls are `App.ui` factories with
  inventory rows and contract tests; the app guide (`the_one/gleepglorp/guide/`) is
  updated with the change.
- **Safety rules hold:** never test against the operator's instance (8484, 8485, or
  the default data directory). Provider keys and other secrets are set up by the
  operator, never by ATC.

## Environment Requirements

- Host-native dev: a scratch instance on port 8490 or higher with a scratch data
  directory under `$HOME`.
- Browser lanes through `scripts/run-tests.sh` with `THE_ONE_TEST_NETNS=1` (WSL2).
- Automated tests use the dev-mode `mock` provider for both parent and sub-agents, with
  scripted replies that start sub-agents and sub-agents that finish after a delay; no
  test makes a real model call.
- A hands-on check needs at least two real providers set up by the operator on the
  scratch instance (one may be a local model server).
- Prompt evals: Claude Haiku 4.5 on the eval plan token, local only.

## Open Questions

Resolved in [Flight 1's design](flights/01-the-engine/flight.md) (2026-12-17): how the
agent learns which models exist (a tool it calls; nothing in the prompt); the agent's
steps (list models, start, wait, stop); the identity and context a sub-agent runs under
(the parent's name, its own turn context; connections, the terminal-session cap and the
workspace are shared); a sub-agent's prompt (platform text, a fixed sub-agent text, the
operator's rules; no persona, no notes); trust (a report is untrusted, and a secret
placeholder cannot be passed in a task); a sub-agent's limits (the parent's step limit,
a check-in every 15 minutes, no time limit); where the work is kept (two tables deleted
with the chat); and a routine run's time limit (it ends the turn, which ends the
sub-agents).

Still open:

- How does a sub-agent's work reach the browser live, and after a reload? (Flight 2,
  on the read routes Flight 1 fixes)
- What does the dock show while a sub-agent has started but its model has produced
  nothing yet? A local model that has to load first is slow to its first word, and the
  operator sees no sign of why (operator, Flight 1 HAT, 2026-12-18). (Flight 2)
- Resolved in [Flight 3's design](flights/03-sub-agents-left-running/flight.md)
  (operator, 2026-12-20): each check-in wakes the agent, once per interval per chat while
  background sub-agents run; a wake turn has the ordinary rules and is untrusted from its first
  message; a return during a turn is taken by that turn after its answer ("finish, then
  continue", one turn); the switch turned off, a deleted chat (its turn too) and quitting the
  app stop background sub-agents; no leave warning; the board 3 notice under the reply is not
  built (the dock carries it). The three Flight 3 questions below are answered there.
- How does the 15-minute check-in reach an agent that left its sub-agents in the
  background: does each check-in wake it, and how often at most? (Flight 3)
- Is "working" in the Chats list read from what is running now (lost on restart, which
  is correct) or stored? (Flight 2)
- Which unattended-turn rules apply to a turn the agent starts on its own: which tools
  may receive secrets, and what may it write after reading a report? (Flight 3)
- How is the self-started turn ordered against an operator message waiting on the same
  chat, and recorded so unread and "viewing" stay right in every window? (Flight 3)
- What happens when the chat is deleted, the agent is deleted, or the setting is turned
  off while sub-agents run? Does leaving the chat or closing the window warn when only
  background sub-agents are running? (Flight 3)

## Known Issues

*(none yet)*

## Flights

> **Note:** These are tentative suggestions, not commitments. Flights are planned
> and created one at a time as work progresses. This list will evolve based on
> discoveries during implementation.

- [x] Flight 1: **The engine.** An agent with the setting on can start sub-agents with
  its own prompts on chosen models, wait for them and use their reports. They run side
  by side under the limit with the parent's reach and no more; their work is kept
  beside the chat; every ending state is reported to the agent; stopping the turn stops
  them; routine runs may wait for them. The setting and its limit on the agent's Tools
  tab, the threat-model update and the eval run land here. In the browser a sub-agent
  shows only as the tool calls in the turn's work. Room-making in the three modules at
  their ceilings is its first leg. This flight holds the design risk: identity and
  reach, the store, the tool shape and whether the loop is touched.
- [x] Flight 2: **Seeing and stopping them.** The dock above the composer while any
  sub-agent of the chat runs; opening one to read its work in the chat pane, live and
  later; stopping one or all; "working" in the Chats list; a window opened mid-run;
  both themes and the smallest window. Built from the approved mockup on the event
  shape Flight 1 fixes.
- [x] Flight 3: **Sub-agents left running.** The agent can finish its reply while
  sub-agents work on; a returning sub-agent wakes it; the self-started turn, its marker
  and unread; a result handed into a turn the operator started; stopping background
  sub-agents after the reply; what a restart, a deleted chat and a closed window do.
  Its own cluster of decisions: a turn that no message starts.
- [ ] Flight 4 *(optional)*: **Alignment.** A hands-on session with the operator across
  the three flights' surfaces, making adjustments that benefit from real-time judgment.
  *Not flown (operator, 2026-12-21): skipped, and its inputs dropped; see the
  [mission debrief](mission-debrief.md).*
