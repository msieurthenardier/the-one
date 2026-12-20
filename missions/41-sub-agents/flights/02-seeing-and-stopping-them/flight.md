# Flight: Seeing and stopping them

**Status**: completed
**Mission**: [Sub-agents](../../mission.md)

## Contributing to Criteria

- [ ] **The operator can see every sub-agent while it runs.** (whole criterion: the dock shows name, model, state, what it is doing and how long it has run; "working" in the Chats list; a window opened or reloaded mid-run)
- [ ] **The operator can read a sub-agent's whole work, then and later.** (the view: task, steps, report and tokens, read-only, with Back; live while running; after reload and restart, from the turn's work)
- [ ] **The operator can stop one sub-agent or all of them.** (each line's own Stop and the dock's Stop all, the agent told and carrying on; "Background sub-agents can be stopped after the reply" is Flight 3's)
- [ ] **A sub-agent can run on any provider and model set up in the app.** (only "the operator can see which model each sub-agent ran on")
- [ ] **Every ending is told plainly, and work done is kept.** (to the operator: every ending's words in the dock and the view; "a server restart ends running sub-agents; afterwards the chat says so and shows none as running")
- [ ] **Every new surface passes the project's existing gates.** (the dock, the view, the tool line's new control and the work header's counts)

Not in this flight: sub-agents left running after the reply, the wake turn, the check-in for background sub-agents, the "Background" badge and the deleted-chat and leave-warning questions (Flight 3). An error kind beside the free-text reason (DD9).

### Approved mockup

<https://claude.ai/artifact/4vqJzduDarhhpmZD61643r> (operator, 2026-12-17). The boards this flight builds:

- **1C · Dock above the composer (chosen).** A "Sub-agents" dock between the transcript and the composer for as long as any sub-agent of the chat is running; header "Sub-agents · 2 running · 1 done" with **Stop all**; one line each: name, `model · Provider`, the state word with what it is doing and the elapsed time, and **Stop** while it can be stopped.
- **2C · Takes over the chat pane (chosen).** "Back to chat"; the name, "Sub-agent of {agent}", `model · Provider`; the task as a bubble "Task from {agent} · time"; the work as the same transcript shapes, read-only; the report "Report to {agent} · time · duration · N in · N out"; in place of the composer, "A sub-agent takes its task from {agent} and cannot be messaged." The chat's list row and URL do not change; Back returns to where you were.
- **3 · States.** The words for every line state and the work header (DD6).
- **3 · Light theme** and **3 · Smallest window** (a line wraps to three rows: name and Stop, the model, the status; nothing scrolls sideways).

Not built here: the "Background" badge (Flight 3).

**Pieces with no board** (operator, 2026-12-19: approved by screenshot, in both themes, before leg 4's review): the sub-agent's name as a button on its `start_subagent` result line in the turn's work (the line that reads `Started s2 "…" on …`; board 1A's name-as-button is the starting point, but 1A was drawn for a different line); the view's state line with Stop; "This sub-agent is no longer available." Leg 3 produces the view's two pieces in the same screenshot round. The mockup is a reference for layout and wording, not a pixel contract: the control library decides spacing.

---

## Pre-Flight

### Objective

While a turn's sub-agents run, a dock above the composer shows each one live in every window of that chat, with its own Stop and a Stop all that end sub-agents without ending the turn. Opening a sub-agent, from the dock or later from its line in the turn's work, replaces the chat pane's transcript, dock and composer with a read-only view of its task, work and report that follows it live, with Back to the chat. The server tells each window of the chat when its sub-agents change; the windows re-read the routes Flight 1 built, which now carry what a line needs: what the sub-agent is doing, its tokens so far, the current turn's runs and new steps only. The work header counts the turn's sub-agents. GleepGlorp's agent view and the guide catch up on the setting.

### Open Questions

- [x] How does a sub-agent's work reach the browser live, and after a reload? → a content-free `subagents_changed` frame to the chat's windows, then a re-read of the current turn's runs (and of the open view's new steps); a reload reads the routes (operator, 2026-12-19; DD1, DD2)
- [x] What does the dock show while a sub-agent has started and its model has said nothing? → "Waiting for the model" with the elapsed time ticking (operator, 2026-12-19; DD5)
- [x] Is "working" in the Chats list read live or stored? → live, as today (operator, 2026-12-19; DD12)
- [x] What does Stop all do? → stops the chat's sub-agents only; the agent is told and carries on. The composer's Stop still ends the turn (operator, 2026-12-19; DD3)
- [x] How is a finished sub-agent opened once the dock has gone? → from its `start_subagent` line in the turn's work (operator, 2026-12-19; DD8)
- [x] Tokens while running? An error kind? → running tokens yes; no error kind, no schema change (operator, 2026-12-19; DD4, DD9)
- [x] The work header's sub-agent counts? → in scope (operator, 2026-12-19; DD6)
- [x] HAT and behavior test? → yes to both (operator, 2026-12-19)
- [x] Does the dock show while the view is open? → no: the view replaces transcript, dock and composer (operator, 2026-12-19; DD8)
- [x] Does a reply that arrives while the view is open leave the chat unread? → no: the chat is still being viewed, as today (operator, 2026-12-19; DD8)
- [x] Leaving Chats or switching chats with the view open, then returning? → the chat shows; the view does not persist (operator, 2026-12-19; DD8)
- [x] How are the pieces with no board approved? → screenshot, both themes, before leg 4's review (operator, 2026-12-19)
- [x] Which runs does the dock show? → the chat's latest turn's runs, from a small per-chat record the manager keeps until the chat's next turn starts a sub-agent (Flight Director after the Architect reviews; DD7)
- [x] How is a tool line matched to its run? → by the run handle in its tool result; the button sits on the result line (Flight Director after the Architect reviews; DD8)
- [x] Does a sign-in resume turn's sub-agents join the paused turn's set? → no: a new turn context replaces the chat's set, like any new turn (Flight Director; DD7)
- [x] Is a make-room leg needed? → no (Reconnaissance R2; DD10)
- [x] Does any of this change platform prompt text? → no (DD11)

### Design Decisions

**DD1. Live updates: a content-free frame, then a re-read.**
- A new `the_one/subagents/notify.py` holds one synchronous `notify_changed(session_id)` (the manager, driver and tools import it; it imports none of them) that spawns a held task (kept in a module set until done) which awaits `broadcast_to_session(session_id, {"type": "subagents_changed", "session_id": session_id})`. It imports `the_one.sessions._broadcast` at call time, the patch seam the precedent uses (`gleepglorp/status_rows.py`). Nothing awaits a socket on the sub-agent's own path.
- Call sites: `tools.py` after a run is submitted; the driver after `mark_running` and after each stored step; `manager._finish` **after** `_release` (the slot release and future resolve), so a slow socket never holds a slot or stalls `_stop_tail`; `_stop_tail`'s orphan ends; `_undo` when it ends a row. Orphans today carry no chat id (`end_turn_nowait` passes `(None, run_id)`; `_stop_tail` ends them without one): the wiring passes `turn.session_id` into `end_turn_nowait`, so every orphan ending knows its chat. Never inside a `write_transaction` (the Flight 1 rule). The startup sweep sends none (no window is joined yet).
- The frame carries no run content; only sockets joined to that chat receive it. A window learns nothing it could not read from the routes with its own credential.
- Browser: the handler checks `data.session_id === chatState.boundId()` (as `fill_requested` does in `areas/chat/turn-frames.js`), and coalesces: at most one list request in flight per chat, plus one trailing request if a frame arrives meanwhile; the same for the open view's detail request. A 404 (the chat was deleted) is quiet.
- An unknown frame type is ignored by today's clients (it passes the `joined` gate in `session-state.js::accepts` and matches no branch in `turnFrames.handle`), so the frame is safe to ship before the dock reads it.
- The frame gets a row in the WS protocol table (`the_one/agents.md`).
- Rejected: polling while the dock shows (misses a second window's start); step content in frames (a second rendering path, content on a broadcast).

**DD2. Window opened or reloaded mid-run.**
- On joining a chat, the browser reads the current turn's runs (DD7) when the chat's agent has the setting on in the client store, or the session is processing. Any later frame triggers a read regardless.
- A reload while the view is open returns to the chat (the URL never changed).
- No change to `session_joined` or the router.

**DD3. Stop one, and Stop all, without ending the turn.**
- Two routes in `interfaces/web/subagents_api.py` (no line in `api.py`):
  - `POST /api/chat/sessions/{id}/subagents/{run_id}/stop`: reads the row first (404, the fixed "Sub-agent not found.", for an unknown run or another chat's run; 409 with a plain sentence when it has already ended), calls `manager.stop_run(session_id, run_id, state="stopped_by_operator")` (returns a bool, waits up to `stop_wait_seconds`), then re-reads and returns the row view. The returned state may be another ending if that ending won the race (first ending wins); the route says so by returning the row as it is.
  - `POST /api/chat/sessions/{id}/subagents/stop`: `manager.stop_chat(session_id, state="stopped_by_operator")` (it already takes a state). 200 with `{"stopped": N}`, 0 when none run.
- **Race fix:** a stop that lands between the driver's `finish_task` and `_finish` must not relabel a finished run (`_finish` computes `final = run.stop_state or state`). `_begin_stop` skips a run whose `finishing` is set. Unit-tested.
- `stopped_by_operator` is written for the first time. The agent learns it at its next wait, in `results.py`'s words ("your operator stopped it"); the turn carries on.
- Behind the credential gate and origin allowlist like every route; outside `test_api_name_rule.py`'s prefixes. `SECURITY-MODEL.md` gains a sentence: the operator can stop a sub-agent; nothing else new is reachable.
- The composer's Stop is unchanged: it ends the turn, which ends its sub-agents as `stopped_with_turn`.

**DD4. What a line needs from the server.**
- **`activity`**, derived at read time for a run in state `running` only (a `waiting` run has none): from the last assistant step and the tool results stored after it (`recent_steps`): no steps yet → `waiting_for_model`; an assistant step whose tool calls do not all have results yet → `tool` with the first unanswered tool's name; otherwise → `thinking`. Ended runs carry no `activity`.
- **Tokens so far:** `append_step` gains `input_tokens` / `output_tokens` arguments, which the driver passes from the stored assistant message's `usage` (the store never imports the codec), added to the row in the same write. A message the driver appends again as a replacement (`driver._store_new`) passes no tokens, so nothing is counted twice. The ending's `summarize` stays authoritative and overwrites them.
- **New steps only:** `?after=N` decodes the steps after N plus the last step at or before N that holds tool calls, and passes `index_offset` so each event's `parent_message_id` matches a full read. Today the route decodes and renders everything (`subagents_api.py::get_chat_subagent`).
- **Query parsing:** `current` and `after` are parsed by hand with fixed sentences, as `subagents_api.py`'s docstring requires (no typed `Query`).
- **"N tool calls"** for a line is computed at read time (no schema change) for the current-turn read only (DD7), with a SQL aggregate over that run's steps, never over the chat's whole history.
- **The limit** for the Waiting line ("N of N running") comes with the current-turn read, from the limit the manager is using for that chat, not the client store.
- **Elapsed time** is computed in the browser: from `started_at` (or `created_at` while waiting) to now, ticking once a second while the dock is visible; for ended runs, `ended_at - started_at`. Ticks are not announced.

**DD5. "Started, nothing said yet."**
- A line whose `activity` is `waiting_for_model` reads **"Waiting for the model"** with the elapsed time. It covers a local model loading and a slow first reply alike; the line's model row says which model.
- Steps are stored per whole message, so a model streaming a long first reply reads this way until the reply lands. Accepted; recorded so the HAT does not mistake it for a fault.

**DD6. The words (board 3 · States).**
- Line states: **Waiting** ("N of N running"), **Running** (+ the tool name or "thinking", elapsed), **Waiting for the model** (DD5), **Done** ("N tool calls · duration"), **Stopped by you**, **Stopped by the agent**, **Stopped with the turn**, **Ended with an error**, **Needs a sign-in**, **Reached its step limit** ("N steps · duration"), **Ran out of room**, and **Stopped when the app closed** for `interrupted` (an unclean stop; a clean stop reads "Stopped with the turn", DD12). The error's reason text is shown in the view, not on the line.
- Stop shows on Waiting and Running lines only.
- The dock header: "Sub-agents · N running", with "· N waiting" and "· N done" (ended, any ending) as they apply, and **Stop all** while any can be stopped.
- The work header (`App.ui.turnWork`, `static/js/ui/turn-work.js`): a new node after the tool count, "· N sub-agents" (the turn's tool lines that map to a run, DD8); while the group is working, "N running · N waiting" beside it (not in the existing trailing slot, which shows the parent's current tool and is cleared on leaving `working`, as `test_ui_turn_work_contract.py` pins); once the turn has ended, a notice only when it applies: "N ended with an error", "N stopped" (stopped by you, by the agent, with the turn, or when the app closed), both joined with " · " when both apply, error first. The summary's `aria-label` carries the counts; only existing nodes change (the log is `aria-relevant=additions`). The `start_subagent` calls still count among the tool calls.

**DD7. The dock.**
- **Its set of runs: the chat's latest turn's runs.** The manager forgets a run at `_release` and keeps only live ones (`live_ids`); the turn's run ids live on `TurnContext.subagent_runs`, which a request cannot reach. So the manager gains a small per-chat record, `_turn_runs: {session_id: (turn_key, [run_id, ...])}` (ids only, at most 20):
  - `submit` adds the run under a turn key that `tools.py` passes (the turn context's identity); a different key replaces the chat's record. A sign-in resume turn is a new turn context, so it replaces the set too.
  - `stop_chat`, chat reset and delete, agent delete and `reset_for_test` clear it. **`end_turn` does not**: the endings land up to `stop_wait_seconds` after the turn's end, and the dock must show and announce them.
  - Public accessors `turn_runs(session_id)` and `limit_for(session_id)` (reading `_limits`).
  - It is in memory, so after a restart it is empty and no dock shows.
- The list route takes `?current=1` and returns only the rows in that record, with the limit (DD4) and each row's `activity` and tool-call count; an empty list when there is none. Every frame-triggered dock read uses it, so a read costs at most 20 rows, not the chat's history. Ended runs stay in the set, which gives "· N done", until the chat's next turn starts a sub-agent.
- A new `App.ui.subagentDock` factory (`static/js/ui/subagent-dock.js`): a labelled region "Sub-agents" (`landmark-elements-over-aria-roles`), a header with the counts and Stop all, and a list of lines. It takes plain run views and callbacks (`onOpen`, `onStop`, `onStopAll`) and fetches nothing. Inventory row, testid rows, and a contract test (`tests/browser/test_ui_subagent_dock_contract.py`) that also runs the existing contrast check in both themes (the sweep lanes never see a dock that shows only mid-run).
- **Height:** the dock's list has a max height (about a third of the pane) and scrolls vertically inside itself; the header and Stop all stay visible. Up to 20 lines are possible.
- Mounted by a new area module (`areas/chat/subagents.js`: reading, coalescing, the tick, the per-chat handle-to-run map DD8 also uses) as a sibling between the health banner and the composer, **in the Chats profile only** (the GleepGlorp drawer shares `instance.js` and gets no sub-agents). Not a composer slot.
- Shown while the current-turn set holds any run that is waiting or running; gone when the set is empty or all ended (endings can land up to `stop_wait_seconds` after the turn's end, DD12).
- Each line's name is a button that opens the view (DD8). Each Stop is named "Stop {name}"; Stop all is named "Stop all sub-agents".
- **Focus after** (project "Focus after an in-place action"): after a line's Stop, the next line's Stop, else the previous one's, else Stop all, else the composer's input; after Stop all, or when the dock goes while focus is inside it, the composer's input.
- **Announcements** come from a persistent polite status node in the chat area that outlives the dock (precedent: `copyLiveEl` in `instance.js`): one per ending ("{name}: Done", "{name}: Stopped by you"), never for ticks or steps.
- Both themes from the existing tokens; at the smallest window a line wraps to three rows with no sideways scroll.

**DD8. The view, and how to reach it.**
- **Takeover:** opening a sub-agent hides the chat pane's transcript, health banner, dock and composer (with the existing `[hidden]` rule) and shows the view in their place, as a new `.chat-chrome` child (so `test_flow_chat_composer.py`'s children pin covers it); the chat's header, list row and URL stay. The chat still counts as viewed for unread (operator, 2026-12-19): a parent reply that lands meanwhile does not mark it unread, and `chat-viewing.js` is unchanged.
- **Back to chat** restores what it hid. A pinned transcript is already re-pinned when its box reappears (the `ResizeObserver` in `transcript.js`, sortie 21 leg 1), and its scroll listener ignores a zero-height box; leg 3 only saves `scrollTop` on open and restores it on Back for a reader who had scrolled up (Chromium drops `scrollTop` across `display:none`). Focus returns to the control that opened the view; if that control has gone (a dock line that ended and left), to the run's tool line button, else to the composer's input.
- **What closes the view** (no Back focus step): switching chats, New chat, leaving Chats (operator: the view does not persist), `session_deleted` for this chat and `/reset` (this window's or another's). Not on a same-id re-join (a reconnect, another window's message) or the parent's turn ending: the view does not depend on the parent transcript (Flight Director, leg 3 design review, 2026-12-20). Coming back shows the chat.
- **Focus on open:** the view's heading, an `h2` with `tabindex="-1"` (the chat header's `h1` stays the page's only visible `h1`; `test_flow_chat_pane.py`'s one-h1 test).
- **A separate renderer, never the chat's own.** The view builds its own transcript and turn-work pair over a view-only context: its own log element and stubs for what `transcript.js` reaches through its context (`composer`, `send`, `holdQueue`, `proposalCards`, `fillReceipts`, `chatState`, `copyLiveEl`). The chat's instances must not be reused: `turnWork.create(ctx)` appends to `ctx.messagesEl`, and a live `renderTurn` sets the instance's open group, which would take over the parent's live turn (the parent is mid-turn while its sub-agent runs). Continue stays off by never passing `isLastTurn` (`renderTurn` → `addCutOffNotice(..., {withContinue})`), so the view can never post into the parent chat. Leg 3's design review leads with this; it is the leg's main risk.
- **Content, read-only:** the heading (the name), "Sub-agent of {agent}", `model · Provider`, the state line (DD6) with Stop while it can be stopped; the task as an operator-style bubble "Task from {agent} · time"; the work rendered from the detail route's `events` by that separate renderer; the report as the agent's reply bubble with "Report to {agent} · time · duration · N in · N out"; a run with no report shows its ending words and, for an error, the reason text. The composer's place holds "A sub-agent takes its task from {agent} and cannot be messaged."
- **Live:** while the view is open and the run is live, each frame re-reads the detail with `?after=<last_seq>` (DD4's new-steps rule) and appends the new events; the leg's design review picks between appending through live-style handlers and re-rendering the work group, and records why.
- **A deleted run or chat:** the route's 404 shows "This sub-agent is no longer available." with Back.
- **Entry points:** a dock line's name; and, for any run, the sub-agent's name as a button on its `start_subagent` **result** line in the turn's work (the call and the result are separate `tool` items, tagged only by `data-tool-call-id`; the handle is in the result). **The match is by the handle in the result text** (`tools.py` returns `Started s{seq} "{name}" on {provider} / {model}: …`; `handle` is `s{seq}`, unique within any history on screen because `/reset` clears history and runs together), never by `tool_call_id`, which repeats (Ollama's `f"{name}_{i}"` in `ollama_provider.py`; scripted mock ids), even within one turn. The button renders straight from the result text (name and handle); a click looks the handle up in the per-chat map and reads the list route if the map lacks it (the result frame arrives before the read that brings the new run). A refused start is an error result with no handle and gets no button. A unit test pins the result's leading `Started s{seq} "{name}"`, and a browser test repeats a tool-call id within one turn and across two turns and opens the right run from each.
- **The tool line** is built by `areas/chat/transcript.js::buildToolMsg` through `App.ui.message({role: 'tool', text})`. A name button there changes `App.ui.message`'s contract: its inventory row and `tests/browser/test_ui_message_contract.py`.
- The view lives in a new area module (`areas/chat/subagent-view.js`). A new `App.ui` factory for its header or footer gets its inventory row and contract test; reusing existing factories is preferred.

**DD9. No error kind in this flight.** `reason` stays free text. The line says "Ended with an error"; the view shows the reason. Telling a wrong model name from an outage at a glance is left for a later flight. The operator chose not to bump the schema for it now.

**DD10. Size ceilings and where code goes.**
- No line in `interfaces/web/app.py` or `api.py`: the routes go in `subagents_api.py`, the frame in `the_one/subagents/`. A leg that finds it must touch either stops and asks; a make-room move then comes first.
- New browser code goes in new modules (`ui/subagent-dock.js`, `areas/chat/subagents.js`, `areas/chat/subagent-view.js`). Existing modules take only seams: `areas/chat/instance.js` (543) the mount and the takeover hooks; `areas/chat/turn-frames.js` (262) the frame's dispatch; `areas/chat/transcript.js` (551) the tool line's button and the scroll save/restore; `areas/chat/turn-work.js` (552) the work header's counts; `ui/turn-work.js` (211) its new header node; `ui/message.js` the tool message's optional action. An area module that would pass 800 moves the addition to a helper module.
- `agent-drawer.js` is not touched.

**DD11. No platform prompt text changes; no eval run.** The routes reuse the agent-facing words in `subagents/results.py`; tool descriptions, schemas, `SUBAGENT_PROMPT` and the platform prompt are unchanged. GleepGlorp's `view_agents` result gains fields (tool-result text), not description text; no new guide topic (a topic changes `guide_tool`'s description). A leg that finds it must change platform prompt text stops and asks.

**DD12. "Working" in the Chats list stays live.**
- `busy` (`sessions/_locks.py::is_session_busy`) covers sub-agent time because `end_turn` runs in the turn's `finally`. No change; a browser test pins "the chat reads working while only a sub-agent is running" so Flight 3 sees the assumption break.
- **Premise to verify in leg 1:** a clean SIGTERM with open WebSockets runs `_subagents_wiring.shutdown_drain` before the process exits, so live runs end `stopped_with_turn`. If it does not, they read `interrupted` after the restart, and the behavior test's step 11 and this DD's wording change; leg 1 reports which.
- `end_turn` does not wait: endings land up to `stop_wait_seconds` (5 s) after `busy` clears, so the dock can show a line as Running for a moment while the Chats list no longer says working. Accepted and recorded.
- After a restart: a clean stop's runs read "Stopped with the turn"; a crash's read "Stopped when the app closed". Neither shows as running, and the dock does not show.

**DD13. Sibling surfaces (squawk 0518).** The nearest siblings are the per-agent operator switches `routines_enabled` and `rich_visuals`.

| Surface | Today | This flight |
|---|---|---|
| Agent editor, Tools tab | Sub-agents section (Flight 1) | unchanged |
| Agent drawer | `subagentsGroup` "On · up to N at once" / "Off" | unchanged |
| `GET /api/agents`, `/api/agents/{name}` | both fields | unchanged |
| GleepGlorp `view_agents` detail | `rich_visuals`, `self_configuration`; no sub-agents | **adds** `subagents_enabled`, `subagents_limit` (result fields only, DD11); `view_core.py` gains both paths in `ALLOWED` and `OPERATOR_PATHS`; `tests/test_gleepglorp_views_provenance.py` pins them |
| GleepGlorp proposals and fills | operator-only (`OPERATOR_ONLY`, `REFUSED_CHANGE_KEYS`) | unchanged |
| Guide `agents.md` (600 of 600 words) | Tools tab line omits Sub-agents | **adds** Sub-agents to the Tools tab line, paid for by tightening that page's own sentences |
| Guide `overview.md` (593 of 600) | no dock | **adds** the dock, the view and Stop, paid for by tightening that page's own sentences |
| Guide `agent-tools.md` | `## Sub-agents` | unchanged (at its limit) |
| Settings › Prompts | the sub-agent prompt | unchanged |
| Agents list | shows no per-agent switch | left out: it lists none of the siblings |
| Settings, Built-in tools | excluded by mission constraint | left out |

The new chat surfaces' siblings: the dock's sibling is the health banner (both sit between the transcript and the composer); the view's sibling is the GleepGlorp drawer's transcript (a second transcript host), which gets no dock.

**DD14. Tests that enumerate the pages this flight adds to (squawk 0518).** Each leg names the ones it touches in its verification and puts them in its gate query:
- `tests/browser/test_flow_chat_composer.py` (the `.chat-chrome` children and the composer wrapper's children): the dock is a new sibling.
- `tests/browser/test_ui_turn_work_contract.py` (header parts; item kinds stay `narration`, `thinking`, `tool`) and the `tests/browser/test_flow_chat_turn_work*.py` files, which pin exact `_chats.turn_line` strings; helpers `_chats.turn_items`, `turn_line`, `turn_texts`.
- `tests/browser/test_ui_message_contract.py`: the tool message's optional action.
- `tests/browser/test_ui_composer_contract.py` (slot keys): must stay unchanged.
- `tests/browser/test_flow_chat_pane.py` (one visible `h1`, landmarks, named controls in every state): the view.
- `tests/browser/test_flow_chat_gleepglorp.py`: the drawer gets no dock.
- `tests/test_ui_guards.py` (testid registry, both directions), `tests/test_ui_control_inventory.py`, `tests/test_ui_ownership.py`.
- `tests/test_subagents_api.py`, `tests/browser/test_flow_chats_subagents.py`: the list view's fields, `?current=1`, the stop routes.
- `tests/test_gleepglorp_guide.py` (600-word limit) and `tests/test_gleepglorp_views_provenance.py`.
- `tests/test_python_module_size.py`, `tests/test_area_module_size.py`.

**DD15. Contract fixed for external readers.** The behavior test and the browser tests read: the frame `subagents_changed`; the routes in DD3 and `?current=1`; the `activity` values; the tool result's leading `Started s{seq}`; the test ids registered by legs 2 to 4 (recorded in the behavior spec as those legs land). A HAT change to any of these is a spec re-author, made deliberately.

### Citation Audit

Code survey at `6bb6e16b` (Explore crew); spot-checked by the Architect (2026-12-19), corrections applied.

| Claim | Citation |
|---|---|
| No sub-agent WS frame today; the parent's tool frames only | `interfaces/web/app.py::_broadcast_one`, `_process_and_broadcast` |
| `broadcast_to_session` is async; call-time import seam | `the_one/sessions/_broadcast.py`; `gleepglorp/status_rows.py` |
| Unknown frame types are ignored | `areas/chat/session-state.js::accepts`; `areas/chat/turn-frames.js` (`handle`; `fill_requested` checks `session_id`) |
| Router for the sub-agents routes, mounted at the end of `api.py` | `interfaces/web/subagents_api.py`; `api.py` `router.include_router(_subagents_router)` |
| `app.py` 4041 and `api.py` 4856 at ceiling | `tests/test_python_module_size.py` ALLOWANCE |
| `stop_run(session_id, run_id, state)` returns a bool; `stop_chat` takes a state; `stopped_by_operator` never written | `subagents/manager.py`; `subagents/results.py` `_ENDINGS` |
| The manager forgets a run at `_release`; the turn's run ids live on the turn context | `subagents/manager.py::_release`, `live_ids`; `agent/_context.py` `TurnContext.subagent_runs` |
| Orphan endings carry no chat id | `subagents/manager.py::end_turn_nowait` (`(None, run_id)`), `_stop_tail` |
| The stop race window | `manager.py::finish_task` sets `LiveRun.finishing` (`driver.py`); `_begin_stop`; `_finish` reads `run.stop_state` first |
| A pinned transcript re-pins when its box reappears | `areas/chat/transcript.js` `ResizeObserver` (sortie 21 leg 1) |
| `turnWork.create(ctx)` appends to `ctx.messagesEl`; a live `renderTurn` sets the open group | `areas/chat/turn-work.js` |
| `_finish` relabels with `run.stop_state` | `subagents/manager.py::_finish` (`final = run.stop_state or state ...`) |
| Clean stop → `stopped_with_turn`; crash → `interrupted` | `_subagents_wiring.shutdown_drain`; `manager.sweep_startup` → `_subagent_runs.interrupt_live` |
| Tokens written only at the ending | `manager._finish` → `driver.summarize` → `_subagent_runs.end_run` |
| `append_step` takes an encoded string | `db/_subagent_runs.py::append_step`; `driver._store_new` |
| `?after=` renders every step; a result inherits its call's parent id | `subagents_api.py::get_chat_subagent`; `codec.messages_to_ui_events` |
| Tool-call ids repeat | `llm/ollama_provider.py` (`f"{name}_{i}"`) |
| `start_subagent` result carries the handle | `subagents/tools.py` (`Started s{seq} ...`) |
| `busy` covers sub-agent time | `sessions/_locks.py::is_session_busy`; `end_turn` in the turn's `finally` |
| Chat chrome assembly; health banner then composer | `areas/chat/instance.js` |
| Tool line built as raw text | `areas/chat/transcript.js::buildToolMsg` → `App.ui.message` |
| Work header control and its trailing slot | `ui/turn-work.js` (`KINDS`, `LABELS`, `setActivity`); `areas/chat/turn-work.js::renderTurn` (`addCutOffNotice` `withContinue`) |
| Guide word limit | `tests/test_gleepglorp_guide.py` `MAX_WORDS = 600` |
| GleepGlorp view paths | `gleepglorp/view_agents.py`; `gleepglorp/view_core.py` (`ALLOWED`, `OPERATOR_PATHS`) |

### Prerequisites

- [x] Flight 1 (PR #443) merged.
- [ ] Squawk 0518 (PR #450): its checks were given to the Architect in the spawn prompt; merging it is the operator's call.
- [x] For the HAT and the behavior test, **re-checked at the start of leg 5 and again before the behavior run**: a scratch instance on port 8491 with data directory `$HOME/the-one-m41f2-hat`, started from a scratch working directory, running; two real providers on it, one of which may be a local model server that is up, **set up by the operator** (provider keys are secrets).
- [x] Browser lanes on this host need `THE_ONE_TEST_NETNS=1`.

### Pre-Flight Checklist

- [x] All open questions resolved
- [x] Design decisions documented
- [x] Architect review passed (cycle 1 and cycle 2: approve with changes, both applied; no third cycle)
- [x] Operator approved the spec (2026-12-19)
- [x] Behavior test drafted (`tests/behavior/subagents-watch-and-stop.md`)
- [x] Legs defined

---

## In-Flight

### Technical Approach

1. **Server** (leg 1): the frame from every change and ending path, `?current=1` with `activity`, tool-call counts and the limit, running tokens, `?after=` reading new steps only, the two stop routes and the finishing-run race fix, the threat-model sentence, the WS row, GleepGlorp's view fields. Unit tests with `tests/_subagent_env.py` (`ScriptLLM` with delay and hold).
2. **The dock** (leg 2): the factory and contract test; `areas/chat/subagents.js` (reads, coalescing, tick, the handle-to-run map); the mount in the Chats profile; Stop and Stop all with focus-after and the status node. Browser flows with the mock provider (`stream_chunks` + `delay_ms` for "Waiting for the model"); a second window joined mid-run; both themes; the smallest window.
3. **The view** (leg 3): the takeover and its lifecycle (open, Back, scroll, focus, what closes it), the content and live follow, opened from the dock; the deleted-run text; reload. Screenshots of its state line and the deleted text for the operator.
4. **Tool line and header** (leg 4): the name button on the `start_subagent` line via `App.ui.message`, matched by handle; the work header's counts; the guide's `agents.md` and `overview.md`. Screenshots of the tool line for the operator before review.
5. **HAT** (leg 5): the operator on the scratch instance with two real providers; the Flight Director runs the behavior test at landing.

### Checkpoints

- [x] Leg 1 landed: frames, routes and race fix pinned by unit tests; no line in `app.py` or `api.py`.
- [x] Leg 2 landed: the dock live in two windows; Stop and Stop all with the agent carrying on.
- [x] Leg 3 landed: the view from the dock, live and after reload, with Back restoring scroll and focus.
- [x] Operator approved the no-board pieces by screenshot (both themes) (2026-12-20).
- [x] Leg 4 landed: the view from the tool line, matched by handle across repeated tool-call ids; the work header's counts.
- [x] HAT passed; behavior test run (`tests/behavior/subagents-watch-and-stop/runs/2026-12-20-13-14-07.md`: pass, 12 / 12).

### Adaptation Criteria

**Divert if**:
- A leg needs a line in `app.py` or `api.py` (DD10): stop, add a make-room leg.
- Any platform prompt text must change (DD11): stop, ask for the eval quota.
- The frame volume is a problem in practice: coalescing stays client-side; a server-side throttle is a new decision.
- The guide pages cannot take the words by tightening (DD13): stop and ask.

**Acceptable variations**:
- Module names and the split between the area modules.
- How the view appends live events (leg 3's design review decides and records it).
- A helper module beside any area module that nears 800 lines.

### Legs

> **Note:** Tentative; refined as each leg is designed.

- [x] `01-live-record` - The frame from every change and ending path (orphans given their chat), the manager's per-chat turn record and `?current=1` (activity, tool-call counts, limit), the SIGTERM drain premise (DD12), running tokens, new-steps-only detail reads, the two stop routes and the finishing-run race fix, the threat-model sentence, the WS row, GleepGlorp's view fields. Risk: medium-high (lifecycle edges on every ending path; a state-changing route into the stop path). Developer design review, ending paths first.
- [x] `02-dock` - `App.ui.subagentDock`, `areas/chat/subagents.js` and the mount, Stop and Stop all, focus-after and announcements, height bound, both themes and the smallest window.
- [x] `03-subagent-view` - The takeover view and its lifecycle, its separate renderer, content and live follow, opened from the dock; the deleted-run text. Risk: high (it hides and restores the live chat, and must not touch the parent's live turn). Developer design review, renderer first.
- [x] `04-tool-line-and-header` - The name button on the tool line (matched by handle), the work header's counts, the guide's `agents.md` and `overview.md`. Operator screenshot approval before review.
- [x] `05-hat` - *(optional, operator opted in)* Hands-on on the scratch instance with two real providers.

---

## Post-Flight

### Completion Checklist

- [x] All legs completed
- [x] Standard gate passed per leg and on the flight's final tree (`THE_ONE_TEST_NETNS=1 make gate QUERY='...'`)
- [x] `SECURITY-MODEL.md`, `the_one/agents.md` (WS row; the Flight 1 debrief's five patterns and the "no manager call inside a `write_transaction`" rule under Project Conventions) and the guide updated
- [x] Flight log updated

### Verification

- **Unit**: a frame on every change and ending path (orphans included), never inside a write transaction, and never awaited on the sub-agent's path; the turn record survives `end_turn`, is replaced by the next turn's first start and cleared by stop-all, reset and delete; `?current=1` returns only the latest turn's runs with `activity` for each last-step shape (several calls in one message included), tool-call counts and the limit; running tokens; `?after=` returns only new events and decodes at most one earlier step; stop routes (200, 404 for another chat's run, 409 for an ended run, the stop-all count); the finishing-run race keeps `done`; the agent's next wait reads "your operator stopped it"; the start result's leading `Started s{seq}`; GleepGlorp's view fields and provenance.
- **Browser** (mock provider, no real model call): the dock appears with the first start and goes when the last of the turn's runs has ended, after the turn's own end, with that ending announced; the view never alters the parent's live turn work; "Waiting for the model" on a slow first reply; Stop ends one with focus moving on, the others run on, the turn carries on; Stop all ends all with focus on the composer; the drawer has no dock; a second window joined mid-run shows the same dock; the chat reads working while only a sub-agent runs; the view from the dock and from the tool line (with a tool-call id repeated across two turns), live, after reload, Back restoring scroll and focus, closed by switching chats; no Continue in the view; one `h1`; light and dark contrast; the smallest window with no sideways scroll; keyboard only.
- **Behavior test**: [`subagents-watch-and-stop`](../../../../tests/behavior/subagents-watch-and-stop.md), run by the Flight Director at landing on the scratch instance with two real providers.
- **HAT**: the operator walks the dock, the view and stopping on real models, including a local model's slow start.
