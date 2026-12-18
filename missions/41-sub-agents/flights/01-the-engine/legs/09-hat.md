# Leg: hat

**Status**: completed
**Flight**: [The engine](../flight.md)

## Objective
The operator confirms, on a live scratch instance with two real providers, that an agent with the setting on starts sub-agents, waits for them, uses their reports and stops them, and that nothing changes for an agent with it off. The Flight Director guides one step at a time; a failure is diagnosed and fixed by a Developer (fix-vs-feature gate), then that step is re-run. Nothing merges before this leg passes.

## Setup (Flight Director; test and setup details are the Flight Director's call)
- Scratch instance from the flight commit `0e4dfa06`: port 8490, data directory `$HOME/the-one-m41f1-hat/data`, working directory `$HOME/the-one-m41f1-hat/cwd`, `THE_ONE_DEV_MODE=true`, started with `exec` and its PID recorded in `$HOME/the-one-m41f1-hat/cwd/serve.pid` (CLAUDE.md "Behavior-test credential convention"). Never port 8484 or 8485, never the default data directory.
- The API credential is created with `the-one rotate-api-credential` against the scratch data directory only, and is never printed. The operator opens the app through a one-time handoff URL the Flight Director mints when the operator is ready (it lasts a few minutes; one mint per new window).
- **Operator-only steps** (secrets; ATC and the Flight Director cannot do these): adding the two providers in the scratch app. One is a real hosted provider with the operator's key or sign-in. The other may be the local model server on this host (Ollama, which has `qwen3:4b-instruct-2507-q4_K_M` and `lfm3:1.7b-q4_K_M`); it needs no key, but it is still set up by the operator in the app.
- The check-in interval is the default (15 minutes) for steps 1 to 5 and 7. For step 6 the Flight Director restarts the instance with `THE_ONE_SUBAGENT_CHECKIN_SECONDS=60`; that restart is also step 8's.
- A Developer makes any fix. The Flight Director starts no gate (operator rule, 2026-12-17).

## Steps (state transitions; each step lists what must be seen, and what must not)
1. **[off]**: create an agent on the hosted provider. Its Tools tab shows a Sub-agents section between Secrets and MCP servers, the switch off, the limit 5 and greyed. In a chat, asked "use sub-agents to do this in parallel", the agent has no such tools and says so or does the work itself. No error messages.
   - Look (accessibility review, non-blocking): does the greyed limit field read as unavailable in both themes, and is it clear that it needs the switch?
2. **[off] -> [on]**: turn the switch on, Save. Reload: it is on, the limit is 5. The Built-in tools section and Settings › Built-in tools list no sub-agent tools. No error messages.
   - Wording call (accessibility review, non-blocking): the limit's hint reads "More than this wait their turn. 1 to 20." Keep or change.
   - Try a limit of 0 or 21 and Save: the field shows the refusal and focus lands on the field.
3. **[on] -> [running]**: ask the agent to split a job across three sub-agents, one of them on the second provider (name it). The turn's work shows three starts and a wait; the reply uses the three reports. No sub-agent appears in the Agents list or the chat list.
4. **[another window]**: during step 3 (or a repeat of it), the same chat open in a second window shows the same turn's work.
5. **[running] -> [limit]**: set the limit to 2, Save, new chat, ask for four sub-agents: two run at a time (the Flight Director reads the record through the API), all four finish.
6. **[running] -> [stopped]**: start a long job on sub-agents and press Stop during the wait. The turn ends at once. Ask the agent what became of its sub-agents: it checks on them by their handles and says they were stopped. The record shows them stopped, none running.
7. **[failure]**: ask for a sub-agent on a model that does not exist: it ends with a plain reason and the turn carries on.
8. **[check-in] and [restart]** (Flight Director restarts the instance with a one-minute check-in while a sub-agent from a long job is running): after the restart the record shows that sub-agent as interrupted, and the chat opens without error. Then, on the restarted instance, a slow sub-agent makes the wait hand the agent a check-in after about a minute, and the agent decides whether to keep waiting or stop it.
9. **[routine]** (optional, if the operator wants): a routine on the agent that asks for two sub-agents runs, waits and finishes.
   - Step 8, corrected during the HAT (2026-12-18): a clean stop of the server ends the turn, and the turn's ending stops its sub-agents, so the record reads `stopped_with_turn`; `interrupted` is what the startup sweep writes after an unclean stop. The step is run both ways: a clean restart (seen: `stopped_with_turn`, sweep 0) and a hard kill (expected: `interrupted`).
11. **[drawer line]** (added in the HAT, change 1 below; run before the teardown): after a hard reload, the agent drawer in Chats shows a Sub-agents group last in "What it can use": `Off` for an agent with the setting off, `On · up to 5 at once` for one with it on, and the new value after a Save with no reload. No error messages.
12. **[prompts page]** (added in the HAT, change 2 below; after a server restart by the Flight Director): Settings › Prompts shows a Sub-agents layer last, with the sub-agent prompt's text and a line saying when it applies. The other layers are unchanged. No error messages.
10. **[teardown]**: the Flight Director stops the scratch instance by its recorded PID. The scratch data directory is kept until the debrief, then deleted.

## HAT changes

### HAT change 1: a Sub-agents line in the agent drawer (operator ruling, 2026-12-18)
**Finding (step 1):** the Chats agent drawer's "What it can use" block lists every other per-agent switch (Rich visuals, Self-configuration) and nothing for Sub-agents. **Ruling:** add it in this flight, with the wording and place below. **Class:** a small feature (fix-vs-feature gate, Flight Director's call), so a scoped Developer design review comes before the implementing Developer.

**What the operator sees.** A group labelled **Sub-agents**, the last group in "What it can use" (right after Self-configuration). Its one line reads `Off` when the agent's setting is off and `On · up to {limit} at once` when it is on (for the default limit: `On · up to 5 at once`).

**Design.**
- A stateless builder `subagentsGroup(agent)` in `the_one/interfaces/web/static/js/areas/chat/agent-drawer-parts.js` (`App.chat.drawerParts`), modelled on `richVisualsGroup(agent)` in the same file: `div.chat-drawer-group[data-group="subagents"]`, an `h4.chat-drawer-group-label` "Sub-agents" and a `p.chat-drawer-value`. Text goes through the `text` option only (no HTML sink).
- On only when `agent.subagents_enabled === true`. The limit is `agent.subagents_limit` when it is an integer, else 5 (the same fallback as `areas/studio/subagents-section.js` — "`Number.isInteger(agent.subagents_limit) ? agent.subagents_limit : DEFAULT_LIMIT`").
- `areas/chat/agent-drawer.js` appends it after the Self-configuration box in the "What it can use" builder ("`box.appendChild(selfBox);`"), and its header comment's group list gains the line. No new fetch, no new state, no new test id (the group is reached by `data-group`, as its siblings are). `agent-drawer.js` is at 736 lines of 800: the builder lives in the parts module so the controller grows by one call.
- Only the named-agent view has the block, so the default, deleted and GleepGlorp views get nothing new.
- The builder is added to the parts module's export list (beside `richVisualsGroup`), and its comment says a row without the two fields reads as Off with limit 5.
- Any stored agent gets the line (the drawer's `describe()` gives `kind: 'agent'` only for a stored agent); that is the intent.
- **Freshness (confirmed by the design review; no save-path change is needed):** the Tools tab's Save sends the sub-agent change (`agent-editor-extra-save.js::sendSub`, `PUT /api/agents/{name}/subagents`), and only after it completes the controller runs `App.store.invalidate('agents')` and `agentData.loadAll()`, which refetches `GET /api/agents` (`list_agents` serialises both fields through `model_dump()`); an extras-only save takes the same path. The drawer is closed while the Agents page is up, renders from the refreshed row on the return to Chats, and its `agents` store subscription re-renders an open drawer if the refetch lands late. The test below only confirms this.

**Tests (no redundant tests; extend what exists).**
- `tests/browser/test_flow_chat_drawer.py`: the pinned `h4` label list ("Rules" … "Self-configuration") gains "Sub-agents" last (the only existing pin the change breaks), and the existing bare-agent case reads `Off` in the `subagents` group. Nothing else is added to this file. (Its `_agent(base, body)` helper posts to `/api/agents`, which drops the setting, so an "on" case here would need its own `PUT`; it is covered below instead.)
- `tests/browser/test_flow_studio_tools_subagents.py`: `test_stage_save_reload_and_the_limit_alone` already switches the setting on, saves and changes the limit. After a Save, and with no page reload, it goes to the agent's chat through `_nav` / `_chats` and reads the drawer's group: `On · up to {n} at once` for the value just saved. One flow covers on at 5 and a changed limit; no separate test is added.
- Each new assertion is falsified once: shown to fail with the builder's call removed.

**Docs in the same change.** `the_one/agents.md` "Agent drawer", the Body bullet: add Sub-agents, and correct the group list while there (it says "four" groups and omits Rules, Notes, Routines and Rich visuals; drop the count); "Sub-agents (M41)": one sentence. `docs/ui-testid-registry.md`, the `chat-drawer-uses` row: add `subagents` and complete its `data-group` list (it omits `notes`, `routines` and `rich-visuals`). The app guide needs no edit: no guide page lists the drawer's groups (design review). Not platform prompt text: no eval run.

**Checks (run by the Developer, never the Flight Director).** `tests/browser/test_flow_chat_drawer.py`, `test_flow_chat_drawer_notices.py` and `test_flow_studio_tools_subagents.py` in full through `scripts/run-tests.sh` (the standard gate's cap can miss a file that asserts on a shared page: leg 3's lesson), then `make gate QUERY='…'`. The operator's HAT instance on port 8490 is not touched or restarted; static JS is served from disk, so the operator sees the change after a hard reload.

**Acceptance.** The operator sees the line in the drawer: `Off` on an agent with the setting off, `On · up to 5 at once` after switching it on (HAT step 11, added).

### HAT change 2: the sub-agent prompt on Settings › Prompts (operator ruling, 2026-12-18)
**Finding:** Settings › Prompts shows every other piece of text the app adds to an agent's instructions and nothing for the fixed text a sub-agent runs on; no artifact of this mission planned it. **Ruling:** add it in this flight. **Class:** a small feature (Flight Director's call), on more than one surface (the info route, the page, the guide), so a Developer design review comes first.

**What the operator sees (wording settled by the design review against the prompt assembly).** On Settings › Prompts, one more read-only layer, **Sub-agents**, the last on the page (after Date), holding the text of `the_one/subagents/prompt.py::SUBAGENT_PROMPT` exactly.
- Its help line: "Applies when: an agent starts a sub-agent. It takes the place of the agent's own system prompt. The platform prompt (without the Rich visuals part), the agent's rules and secrets, and the date line are added as for the agent itself; a sub-agent keeps no notes."
- The page's opening paragraph gains one sentence: "A sub-agent's prompt is shown last: it takes the place of the agent's own system prompt, so in a sub-agent's instructions it comes right after the platform prompt."
- The facts behind them (design review, cited): the factory builds a sub-agent's prompt with `build_system_prompts(config.name, config.system_prompt, …, visuals=caps.visuals, include_notes=not subagent)`; `subagent_config` sets `system_prompt: SUBAGENT_PROMPT`, `rich_visuals: False`, `notes_enabled: False` and keeps the parent's name, so the rules and the secrets layer are read as the parent's; the platform prompt's other conditional parts follow the sub-agent's own tools as for any agent; the date line is last.
- The layer sits last on the page, not second where it is assembled: the page's main sequence stays the one every agent gets (Flight Director's choice; the operator may move it at step 12).

**Design.**
- `GET /api/info` (`the_one/interfaces/web/app.py`, beside `"gleepglorp_prompt"`) gains one string field, `subagent_prompt`, the constant as it is (no composition, no placeholder). No test pins the whole info response as an exact dict (design review).
- **`app.py` is at its module-size ceiling** (4,039 lines, `tests/test_python_module_size.py` `ALLOWANCE`). The field and its import add one or two lines: raise that file's ceiling by exactly the lines added, with a reason in the table's comment ("M41 F1 HAT: `subagent_prompt` on `/api/info`"). Add nothing else to `app.py`.
- `the_one/interfaces/web/static/js/areas/admin/system-page.js::renderPromptsPage`: one more `promptBlock('Sub-agent prompt')` with test id `subagent-prompt-content`, one more `promptLayer('Sub-agents', <help>, [...])` after the Date layer, filled by the existing `fill(...)` from `data.subagent_prompt` and added to the `blocks` list that reads "(unavailable)" on a failed load. Text through the existing builders only. The file is 440 lines.
- The sub-agent tool descriptions are not shown: the page shows no tool's description today.

**Tests (no redundant tests; extend what exists; no new test function).**
- `tests/test_prompt_layers.py::test_info_gleepglorp_prompt_is_the_composed_prompt`: one more assert, the info response's `subagent_prompt` equals `SUBAGENT_PROMPT`. Falsified by renaming the key.
- `tests/browser/test_flow_admin_settings_nav.py`, the Prompts page test that pins the exact layer-title list (GleepGlorp, Platform prompt, Rules, Notes, Secrets, Date): the list gains "Sub-agents" last (the one existing pin this change breaks), and beside its `gleepglorp-prompt-content` check, `subagent-prompt-content` shows the prompt's text. Falsified by dropping the layer.
- `tests/browser/test_flow_admin_encryption_page.py`, the existing failed-load test (a 500 from the info route): one assertion that the new block reads "(unavailable)". That test reads no block today, so this is the only cover of the fallback; add only this line.

**Docs in the same change.** `the_one/agents.md`: "Sub-agents (M41)" (one sentence: the field and the page layer), the Prompts page's layer list (near "the Prompts layers") and the `/api/info` Prompts bullet; `docs/ui-testid-registry.md` (a row for `subagent-prompt-content`, which the registry guard requires). `the_one/gleepglorp/guide/settings.md`: **only the Prompts bullet (line 16)**, which gains the sub-agent prompt and no longer says every block applies to every agent; `guide/agent-tools.md` "Sub-agents" may point to the page in one clause inside its body. **Never touch a guide topic's title or its first summary paragraph**: those go into the `get_app_guide` tool's description, which is platform prompt text and would need an eval run; the bodies are tool-result text and need none (design review, `the_one/gleepglorp/guide_tool.py`). `SUBAGENT_PROMPT` itself is not changed, so no eval run.

**Checks (run by the Developer).** The static guards and `tests/test_python_module_size.py`; `tests/test_prompt_layers.py` and `tests/test_gleepglorp_guide.py`; `tests/browser/test_flow_admin_settings_nav.py` and `test_flow_admin_encryption_page.py` in full through `scripts/run-tests.sh`; then `make gate QUERY='…'`. A Python change under `the_one/` needs a server restart to be seen: the Flight Director restarts the HAT instance (by its recorded PID) when the change is in, not the Developer.

**Acceptance.** The operator reads the sub-agent prompt on Settings › Prompts (HAT step 12, added).

## Acceptance
Every step passes, or the operator accepts a failure as a known issue (recorded in the flight log with the disposition). Keep-or-change calls during the HAT are the operator's. After the HAT's fixes a Developer runs the gate the rules then require before merge.
