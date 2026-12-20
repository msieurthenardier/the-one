# Leg: dock

**Status**: completed
**Flight**: [Seeing and stopping them](../flight.md)

## Objective

While a chat's latest turn has a sub-agent waiting or running, a "Sub-agents" dock between the health banner and the composer shows each of that turn's runs live in every window of the chat, with each line's Stop and the dock's Stop all, built as a new `App.ui.subagentDock` factory driven by a new area module that reads leg 1's routes on each `subagents_changed` frame.

## Context

- Flight decisions this leg implements: **DD1** (the browser side: the `session_id` check, coalescing, quiet 404), **DD2** (join and reload), **DD4**/**DD5** (activity words, elapsed tick), **DD6** (line states and the dock header; **not** the work header, which is leg 4), **DD7** (the dock), **DD10** (new modules; seams only in existing ones), **DD14** (enumerating tests).
- Approved boards: **1C** (the dock), **3 · States** (line words), **3 · Light theme**, **3 · Smallest window** (a line wraps to three rows: name and Stop, the model, the status).
- Leg 1 (landed before this leg is `ready`) provides: the `subagents_changed` frame; `GET /api/chat/sessions/{id}/subagents?current=1` → `{"subagents": [...rows with activity, tool_calls...], "limit": N}`; `POST …/subagents/{run_id}/stop`; `POST …/subagents/stop`. **Re-check these shapes against leg 1's landed code and flight-log entry before setting this leg `ready`.**
- A dock line's name button calls an `onOpen(run)` callback. In this leg the callback is wired to a no-op placeholder that leg 3 replaces (no visible behavior; the button is still a real, focusable button). Leg 3 owns the view.
- The GleepGlorp drawer shares `areas/chat/instance.js` (`config.profile === 'drawer'`); it gets no dock.

## Inputs

- Leg 1 landed (uncommitted) in the working tree.
- `areas/chat/instance.js` (543 lines): chrome assembly appends `healthBanner.el` then `composer.el` to `chromeEl`; `copyLiveEl` (role=status) after the chrome; `isDrawer` from `config.profile`.
- `areas/chat/turn-frames.js` (262): `handle` dispatches by `data.type`; `fill_requested` checks `data.session_id === chatState.boundId()`.
- `areas/chat/socket.js` (478): `session_joined` handling reads `data.is_processing`.
- `App.api.fetchJson(url, opts)`; `App.store.get('agents')` rows carry `subagents_enabled`.

## Outputs

- `static/js/ui/subagent-dock.js` (new): `App.ui.subagentDock`.
- `static/js/areas/chat/subagents.js` (new): reads, coalescing, the tick, the per-chat handle-to-run map (leg 4 reuses it), Stop and Stop all, focus-after, announcements.
- Seams: `areas/chat/instance.js` (create the module and mount the dock in the Chats profile only; a persistent status node), `areas/chat/turn-frames.js` (one dispatch line), `areas/chat/socket.js` or `instance.js`'s session-change hook (a read on join per DD2).
- CSS for the dock in the existing component stylesheet structure, from existing tokens only.
- `static/index.html` (or the asset list) loads the two new scripts in the right order.
- `docs/ui-control-inventory.md` row; `docs/ui-testid-registry.md` rows.
- Tests (below).

## Acceptance Criteria

**The factory**
- [ ] `App.ui.subagentDock(opts)` returns a handle `{el, update(runs, meta), destroy()}` (names may differ; recorded in the inventory row). It renders, from plain run views, a `<section>` landmark named "Sub-agents" (`aria-labelledby` its header text), a header "Sub-agents · N running" with "· N waiting" and "· N done" as they apply and a **Stop all** button (named "Stop all sub-agents") while any run is waiting or running, and one line per run: the name as a `<button>` (calls `onOpen(run)`), `model · Provider`, the state words with detail and elapsed time (DD6), and **Stop** (named "Stop {name}", calls `onStop(run)`) on Waiting and Running lines only. It fetches nothing and owns no timers except what `update` drives.
- [ ] Line words per DD6/DD5: Waiting ("N of N running" from `meta.limit`), Running + tool name (and "+N more" when `activity.count` > 1, or the leg's equivalent) or "thinking", Waiting for the model, Done ("N tool calls · m:ss"), Stopped by you, Stopped by the agent, Stopped with the turn, Ended with an error, Needs a sign-in, Reached its step limit ("N steps · m:ss"), Ran out of room, Stopped when the app closed. Elapsed as `m:ss` (`h:mm:ss` past an hour).
- [ ] `update` changes existing nodes in place where a line persists (no focus loss on a tick); a line's Stop removed by a state change does not move focus unless focus was on it (the area module handles focus-after).
- [ ] The list has a max height (about a third of the chat pane; the leg picks a token-based value) and scrolls vertically; the header and Stop all stay visible.
- [ ] Both themes from existing tokens; no new colour tokens unless `tests/test_token_definitions.py` and `tests/test_design_tokens_a11y.py` cover them. At the smallest supported window a line wraps to three rows (name and Stop, model, status) with no sideways scroll.
- [ ] Inventory row in `docs/ui-control-inventory.md` and a contract test `tests/browser/test_ui_subagent_dock_contract.py` (structure, names, every line state's words, Stop only on live lines, update-in-place keeps focus, the height bound, the contrast check in both themes, the narrow wrap). `tests/test_ui_control_inventory.py` and `tests/test_ui_ownership.py` pass.

**The area module and mount**
- [ ] `areas/chat/subagents.js` is created by the Chats-profile instance only (`!isDrawer`); the drawer builds no dock and makes no sub-agent requests (`tests/browser/test_flow_chat_gleepglorp.py` passes; add an assertion if none covers it).
- [ ] The dock's element is a `.chat-chrome` child between the health banner and the composer, `hidden` when it has nothing to show. `tests/browser/test_flow_chat_composer.py`'s chrome-children pin is updated to include it; `tests/browser/test_ui_composer_contract.py`'s slot keys are unchanged.
- [ ] On a `subagents_changed` frame whose `session_id` equals the bound chat, the module reads `?current=1`; at most one request in flight per chat plus one trailing; a frame for another chat is ignored; a 404 is quiet (no error shown, dock hidden).
- [ ] On joining a chat (the session-change hook), it reads `?current=1` when the chat's agent has `subagents_enabled` in `App.store`'s agents or the join says the session is processing; otherwise it reads nothing until a frame arrives. Switching chats clears the dock at once (no stale lines from the previous chat).
- [ ] Shown while the current set has any waiting or running run; hidden when the set is empty or every run has ended. While shown, a one-second tick updates elapsed times only (no request).
- [ ] **Stop** posts `…/subagents/{run_id}/stop`; **Stop all** posts `…/subagents/stop`. A failed request shows the area's existing error affordance (no silent failure); the dock then re-reads. Neither ends the turn: the composer stays in its working state.
- [ ] **Focus after** (DD7): after a line's Stop, focus goes to the next line's Stop, else the previous line's, else Stop all, else the composer's input; after Stop all, or when the dock hides while focus is inside it, to the composer's input.
- [ ] **Announcements** go to one persistent polite status node in the chat area (created beside `copyLiveEl`, outside the dock), once per ending observed live ("{name}: Done", "{name}: Stopped by you", …); none for ticks, steps or the initial read on join.
- [ ] Two windows joined to the same chat show the same lines (within a tick).

**Registry and docs**
- [ ] Test ids for the dock, its header, Stop all, a line, a line's name, a line's Stop and the status node are in `docs/ui-testid-registry.md`; `tests/test_ui_guards.py` passes.
- [ ] `the_one/agents.md` names the dock under the chat area's sections (a short entry; the WS row is leg 1's).
- [ ] The static JS/CSS guards pass: `tests/test_ui_guards.py`, `tests/test_token_definitions.py`, `tests/test_design_tokens_a11y.py`; `tests/test_area_module_size.py` passes with no new allowance.

**Browser flows** (new `tests/browser/test_flow_chats_subagents_dock.py`, or additions to `test_flow_chats_subagents.py`; mock provider only)
- [ ] The dock appears with the first start and hides after the last of the turn's runs has ended, with that ending announced.
- [ ] A slow sub-agent (`stream_chunks` with `delay_ms`) reads "Waiting for the model" with a ticking time.
- [ ] At limit 1 with two starts, the second line reads Waiting with "1 of 1 running".
- [ ] Stop on one line: it reads "Stopped by you", focus moves per the rule, the other runs on, the composer is still working; the parent's next wait result in the turn's work reads the operator stop.
- [ ] Stop all: every line ends "Stopped by you", focus on the composer's input, the turn carries on to its reply.
- [ ] A second browser context joined mid-run shows the same dock; a reload mid-run shows it again.
- [ ] The Chats list reads working while only a sub-agent is running (DD12's pin).
- [ ] Keyboard only: Tab reaches each name, Stop and Stop all in order; no sideways scroll at the smallest window.

## Verification Steps

- `PYTHON=.venv/bin/python THE_ONE_TEST_NETNS=1 bash scripts/run-tests.sh tests/browser/test_ui_subagent_dock_contract.py tests/browser/test_flow_chats_subagents_dock.py -m browser -x --timeout 60` (and the flow file leg 1 already touches).
- The static guards and `make test-unit`.
- The enumerating tests: `tests/browser/test_flow_chat_composer.py`, `tests/browser/test_ui_composer_contract.py`, `tests/browser/test_flow_chat_gleepglorp.py`, `tests/browser/test_flow_chat_pane.py`, `tests/test_ui_guards.py`, `tests/test_ui_control_inventory.py`, `tests/test_ui_ownership.py`, `tests/test_area_module_size.py`.
- Gate query suggestion: "a sub-agents dock above the chat composer, its Stop and Stop all, a subagents_changed frame handler and a new App.ui.subagentDock factory; what could break: the chat chrome's children, the composer, the GleepGlorp drawer chat, chat focus and the Chats list's working state".

## Implementation Guidance

1. Re-read leg 1's landed routes and the flight log's leg 1 entry; confirm the response shapes.
2. Build the factory first with its contract test (fixture run views for every state), then the area module, then the seams.
3. Follow an existing small factory's structure (`ui/notice.js`, `ui/chip-list.js`) and `App.ui.button` for buttons. No HTML-string sinks (`tests/test_ui_ownership.py`).
4. The tick: one `setInterval` per mounted dock while shown, cleared on hide and on chat switch; never runs while hidden.
5. Use `tests/browser/_chats.py` helpers and `tests/browser/_nav.py`; never raw hashes (`tests/test_nav_helper.py`). The Flight 1 flow file's `_start` / `_wait` / `_parent` builders and slow-provider options are the starting point.

## Edge Cases

- **A frame arrives before the join completes**: `boundId()` does not match yet; ignored; the join's read covers it.
- **The agent's setting turned off mid-run**: frames still arrive and the dock still shows the running ones.
- **Up to 20 lines**: the height bound and inner scroll.
- **A run removed by a reset**: the next read omits it; the line goes without an announcement.
- **Window narrower than the line**: three-row wrap, no sideways scroll.

## Files Affected

- `static/js/ui/subagent-dock.js` (new), `static/js/areas/chat/subagents.js` (new)
- `static/js/areas/chat/instance.js`, `turn-frames.js`, possibly `socket.js` (seams)
- CSS (the component stylesheet holding chat chrome styles)
- `static/index.html` / asset list
- `docs/ui-control-inventory.md`, `docs/ui-testid-registry.md`, `the_one/agents.md`
- Tests as above

## Citation Audit

Flight Director, 2026-12-19, against `6bb6e16b`: `instance.js` (`chromeEl.appendChild(healthBanner.el)`, `chromeEl.appendChild(composer.el)`, `copyLiveEl` role=status, `isDrawer = config.profile === 'drawer'`), `turn-frames.js` (`fill_requested` with `data.session_id === chatState.boundId()`), `socket.js` (`data.is_processing` on `session_joined`), `App.api.fetchJson` (`proposal-cards.js`), `App.store.get('agents')` (`instance-render.js`, `session-flow.js`), `subagents_enabled` read in `agent-drawer-parts.js`. Re-checked after leg 1 landed (2026-12-20): `subagents_api.py` `_parse_current` (`current` must be `1`, fixed `MSG_BAD_CURRENT`), the current read returns `{"subagents": views, "limit": manager.limit_for(session_id)}`; the stop routes and the frame as leg 1's flight-log entry records.
