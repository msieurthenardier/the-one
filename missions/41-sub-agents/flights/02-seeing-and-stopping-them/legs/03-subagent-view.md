# Leg: subagent-view

**Status**: completed
**Flight**: [Seeing and stopping them](../flight.md)

## Objective

Opening a sub-agent from a dock line replaces the chat pane's transcript, health banner, dock and composer with a read-only view of that sub-agent (its task, its work, its report or ending, its tokens) that follows a live run, rendered by its own transcript and turn-work pair so it can never touch the parent's live turn; Back to chat restores the chat with its scroll and focus; any navigation closes it.

## Context

- Flight decisions this leg implements: **DD8** (all of it except the tool-line entry, which is leg 4), the view's words from **DD6**, **DD10** (a new area module; seams only), **DD14**. Operator decisions (2026-12-19): the view hides the dock; the chat still counts as viewed for unread (`chat-viewing.js` unchanged); the view does not persist across navigation; the view's state line with Stop and the deleted-run text are approved by screenshot in both themes before leg 4's review (this leg produces those screenshots).
- Approved board: **2C** (takeover with Back): "Back to chat"; the name; "Sub-agent of {agent}"; `model · Provider`; the task bubble "Task from {agent} · time"; the work in the same transcript shapes, read-only; the report "Report to {agent} · time · duration · N in · N out"; in the composer's place "A sub-agent takes its task from {agent} and cannot be messaged."
- Leg 1 provides `GET /api/chat/sessions/{id}/subagents/{run_id}` (the whole row plus `events`, numbered by seq, and `last_seq`) and `?after=N` (only new steps' events), and the stop route. Leg 2 provides the dock with `onOpen(run)` wired to a placeholder, the area module `areas/chat/subagents.js` (frames, reads, the handle-to-run map), and the persistent status node. **Re-check both against their landed code before this leg is `ready`.**
- **The main risk (Architect cycle 2):** the chat's own `transcript` and `turnWork` instances must not render the view. `turnWork.create(ctx)` appends to `ctx.messagesEl`, and a live `renderTurn` sets the instance's open group, which would take over the parent's live turn (the parent is mid-turn while its sub-agent runs). `transcript.js::create(ctx)` reaches `ctx.chatState`, `ctx.turnWork`, `ctx.proposalCards`, `ctx.fillReceipts`, `ctx.composer`, `ctx.copyLiveEl`, `ctx.state`, `ctx.send`, `ctx.messagesEl` and `ctx.holdQueue`; `turn-work.js` reaches `ctx.transcript`, `ctx.state` and `ctx.messagesEl`. The view builds a **second pair over a view-only context**: its own log element and stubs (no proposal cards, no fill receipts, a composer/send/holdQueue that do nothing, a chatState that answers for the view only, its own status node). The cut-off notice's Continue (`renderTurn` → `addCutOffNotice(..., {withContinue: !!isLastTurn})`) must never show in the view.

## Inputs

- Legs 1 and 2 landed (uncommitted).
- `areas/chat/transcript.js` (551 lines): `create(ctx)`, `addMsg`, `addUserEvent`, `clearLog`, `renderHistory(history, agentName, {trailing})` → `ctx.turnWork.replay`; the pinned-scroll `ResizeObserver` (sortie 21 L1).
- `areas/chat/turn-work.js` (552): `create(ctx)`, `renderTurn(events, trailing, label, isLastTurn)`, `replay(history, agentLabel, opts)`.
- `areas/chat/instance.js`: the chrome children (header, new-state, `.messages`, health banner, dock, composer).

## Outputs

- `static/js/areas/chat/subagent-view.js` (new): the view, its view-only context and its transcript/turn-work pair, open/close, live follow.
- Seams: `areas/chat/instance.js` (create the view in the Chats profile; the takeover hooks; close on navigation and on the events below); `areas/chat/subagents.js` (dock `onOpen` → the view; frames for the open run → the view's re-read); `transcript.js` / `turn-work.js` only if a small option is needed (e.g. a replay option that forbids Continue), kept backward compatible.
- CSS from existing tokens.
- `docs/ui-testid-registry.md` rows; `docs/ui-control-inventory.md` rows for any new `App.ui` factory (reuse preferred); `the_one/agents.md` (the view under the chat area).
- Two screenshot pairs (dark and light) for the operator: the view's state line with Stop on a running sub-agent; "This sub-agent is no longer available."
- Tests (below).

## Acceptance Criteria

**Takeover and Back**
- [ ] Pressing a dock line's name opens the view: the chat pane's `.messages`, health banner, dock and composer are **not displayed**, by one class on `chromeEl` (e.g. `chat-chrome--subagent`) and a CSS rule that hides every chrome child except the header and the view, **not** by setting their `hidden` (the banner's `set()` and the dock's `update()` rewrite their own `hidden` on every call). The view's root is a child of `.chat-chrome`, placed after the dock and before the composer, with testid `subagent-view`; it does not carry the `chat-chrome` or `messages` class, and it is empty and `hidden` until opened. The chat header, the Chats list row and the URL are unchanged. `tests/browser/test_flow_chat_composer.py`'s chrome-children pin includes it.
- [ ] The view fetches the detail route before rendering anything (the dock hands over a row with 200-character previews only).
- [ ] Focus moves to the view's heading: an `h2` (the sub-agent's name) with `tabindex="-1"`; the page keeps exactly one visible `h1` (`tests/browser/test_flow_chat_pane.py`'s one-h1 test passes with the view open).
- [ ] **Back to chat** (a button at the view's top, named "Back to chat") drops the class and tears the view's content down (`transcript.clearLog()`, `transcript.destroy()` so its `ResizeObserver` is released, `turnWork.reset()`); the dock comes back on its own if a run is live. A reader who had scrolled up gets their `scrollTop` back (saved on open, with a pinned flag computed from `transcript.SCROLL_PIN_THRESHOLD`; restored only if not pinned); a pinned transcript re-pins through the existing `ResizeObserver`. Focus returns to the opener, looked up at Back time (`[data-run-id="…"] [data-testid="subagent-dock-name"]`, not under a hidden dock); else the composer's input; if that is disabled, the transcript log (leg 4 adds the tool-line fallback).
- [ ] The view closes without a Back focus step on: switching chats, New chat, `session_deleted`, `join_failed` and the idle reset (through leg 2's `ctx.subagents.clear()`, which already runs at `pickAgent`, `openConversation`, `resetToIdle` and `clearConversation`, and now also closes the view); leaving Chats (`App.router.onRouteChange`, destination not `chats`, released in `destroy()`); and `/reset`: on the `/reset` send in this window (`send.js`, the `isReset` path) and on the `system` frame "Context cleared." for another window's reset (`turn-frames.js` `handleSystem`). It does **not** close on a same-id re-join (a reconnect, a `session_updated` re-join after another window's message) or on the parent's turn ending (Flight Director, 2026-12-20: the view does not depend on the parent transcript). In the narrow layout, stepping back to the Chats list pane keeps it open. Escape is not bound. Returning shows the chat.
- [ ] **Server, one line:** `_subagents_wiring.reset_chat` calls `notify_changed(session_id)` after deleting the runs, so the dock re-reads an empty list after `/reset` (it went stale before; leg 1 omission).
- [ ] While the view is open the chat still counts as viewed (no change to `chat-viewing.js`); a parent reply that lands meanwhile is in the transcript on Back and the chat is not marked unread.
- [ ] Frames and replies for the parent chat keep updating the hidden transcript and composer as today (nothing is lost on Back); the dock's area module keeps its state while hidden and the dock re-shows on Back if a run is still live.

**Content (read-only)**
- [ ] Header: the name (`h2`), "Sub-agent of {agent}", `model · Provider`, and the state line with DD6's words (exported from `ui/subagent-dock.js`, not duplicated) and the elapsed time (its own 1 s tick patching text only while live; cleared on close or ending) or duration (omitted when `started_at` is null). **Stop** (named "Stop {name}") while the run is waiting or running, through a `stop(run)` that leg 2's `subagents.js` exposes (404/409 quiet, then a re-read); when the Stop button leaves while focused, focus moves to the view's heading. No `<header>` directly under `main` (the shell's banner count stays 0); every control is named.
- [ ] The task as an operator-style bubble: `transcript.addMsg('user', task, 'Task from ' + agent, {ts: created_at})` (not `addUserEvent`, which says "You" or puts a peer on the left).
- [ ] The work rendered from the detail route's `events` by the view's own transcript/turn-work pair, the same shapes as a chat turn; **no Continue**, through a backward-compatible `replay` option (e.g. `noContinue: true` → `renderTurn(..., isLastTurn && !opts.noContinue)`), not a context stub; Copy to clipboard is fine.
- [ ] **The report only when there is one:** a backward-compatible `replay` option (e.g. `reply: false`) keeps every text as narration; the view passes it unless the run's state is `done`, so a stopped or failed run's last narration is not promoted to a report. A live run replays with `trailing: 'working'`; a terminal run with the closed path.
- [ ] The report (a `done` run) as the agent's reply bubble labelled "Report to {agent} · {time}" (the `replay` label), plus " · {duration} · {N} in · {N} out" through a backward-compatible `suffix` option on `App.ui.message.attribution` passed via `addMsg` (not inside the time label, which the time-zone relabel rewrites); the inventory row for `App.ui.message` notes the option and `tests/browser/test_ui_message_contract.py` covers it. The token chunk is omitted when there are none.
- [ ] A run that ended without a report shows its ending words (DD6) and its `reason` whenever one exists (`error`, `needs_sign_in`, `step_limit`, `out_of_room`).
- [ ] In the composer's place: "A sub-agent takes its task from {agent} and cannot be messaged."
- [ ] A 404 from the detail route on open shows "This sub-agent is no longer available." with Back. A 404 on a later live read keeps the content shown and adds that line under the state line; live reads stop.

**The view-only context**
- [ ] The view builds, on open, its own transcript/turn-work pair over a context with: its own `state` object (`currentSessionPlatform: null`, `currentAgentName` = the run's name, and the other fields the modules touch); its own scroll container as `messagesEl` (a `div` with a non-`messages` class, `overflow:auto; flex:1; min-height:0`, inside a `<section aria-labelledby>` heading, **not** `role=log` and not a live region); a `chatState` stub whose `boundId()`/`activeId()` return the parent chat's id (image URLs; the leg confirms sub-agent images are stored under the parent chat, and records the widget-key sharing as accepted); the parent's `copyLiveEl`; no `proposalCards`, `fillReceipts`, `composer`, `send` or `holdQueue` (or plain no-ops). A time-zone change relabels the view too (its own `App.time.onChange`, released on close).

**Live**
- [ ] While the view is open and the run is live, each `subagents_changed` frame for this chat (wired through `subagents.js`'s existing `setOpen`/`onChanged`, not `turn-frames.js`) re-reads `?after=<last_seq>` with a generation counter, one request in flight plus one trailing, and a `chatState.boundId()` check when a response lands. New events are appended to an accumulated list and the work is **re-rendered by replay** (design review decision: the same rules as a reload; live handlers would diverge on thinking order and `onDone`), only when new events arrived. Each re-render keeps the group's `details.open`, the reader's scroll (restored if not pinned) and focus inside the log (by index). The state line is patched in place, never by replay. When the run ends, the report or ending appears without a reload. Charts and widgets in narration redraw on a re-render (accepted, rare).
- [ ] The parent's own live turn work is unaffected while the view renders live (a browser test asserts the parent's turn-work group's items and state are unchanged by the view's updates).

**Reload**
- [ ] A reload with the view open shows the chat (the URL never changed); the run can be reopened from the dock if still in the current set (and from its tool line after leg 4).

**Gates**
- [ ] Static guards (`tests/test_ui_guards.py`, `tests/test_token_definitions.py`, `tests/test_design_tokens_a11y.py`), `tests/test_ui_control_inventory.py`, `tests/test_ui_ownership.py`, `tests/test_area_module_size.py` (no area module past 800; `transcript.js` and `turn-work.js` stay near their sizes), `make test-unit`, and the leg's gate pass.

## Verification Steps

- New `tests/browser/test_flow_chats_subagent_view.py` (mock provider): open from the dock; heading focus; one `h1`; content for a done run (task, tool calls, report with tokens), an error run (reason), a stopped run; no Continue on an `out_of_room` run; live follow of a slow run to its report; Stop from the view; Back restoring a scrolled-up position and focus; Back's fallback when the dock line has gone; closed by switching chats and by `/reset`; a 404 text; the parent's live turn work unchanged while the view follows its sub-agent; a parent reply during the view does not mark the chat unread; reload returns to the chat; light and dark contrast; the smallest window with no sideways scroll; keyboard only.
- The enumerating tests: `tests/browser/test_flow_chat_composer.py`, `tests/browser/test_flow_chat_pane.py` (one `h1`, banner count, named controls), `tests/browser/test_flow_chat.py` (a strict page-wide `[role='log']`: the view adds none), `tests/browser/test_flow_narrow_layout.py`, `tests/browser/test_flow_new_chat.py` (strict `.chat-chrome`), `tests/browser/test_ui_turn_work_contract.py`, `tests/browser/test_ui_message_contract.py`, the `tests/browser/test_flow_chat_turn_work*.py` files, `tests/browser/test_flow_chat_gleepglorp.py` and `test_flow_gleepglorp_drawer_chat.py` (no view in the drawer), `tests/browser/test_flow_chats_list_unread.py`, `tests/test_area_module_size.py`.
- `tests/browser/_chats.py`'s `_NOT_DRAWER` suffix (used by `message_sel`, `messages`, `turn_groups`, `working_turns`, `replies`) also excludes the view: `:not(#gleepglorp-drawer *):not([data-testid="subagent-view"] *)`, so the page-wide helpers keep meaning the parent chat. Fixed testids inside the view (`message`, `turn-work`, …) are shared and scoped by ancestor, as the drawer does; the view's own ids are `subagent-view-*` in the registry.
- A browser test: the parent's turn ending and a parent reply landing while the view is open neither close the view nor mark the chat unread; `/reset` in another window closes it.
- Gate query suggestion: "a read-only sub-agent view that takes over the chat pane with Back, its own transcript and turn-work renderer, live follow and Stop; what could break: the chat transcript and turn work, scroll pinning, focus, unread and viewing, the chat chrome's children and the GleepGlorp drawer".

## Implementation Guidance

1. The design review (2026-12-20) settled the context, Continue, the report and live append; see the criteria. `transcript.js` and `turn-work.js` have no module-level state, so a second pair is safe.
2. Load `subagent-view.js` in `index.html` before `instance.js` (which creates it at construct time). Build the view module with its own context; render a done run from fixture events before wiring live. Scroll on open: the bottom (live or done), as a join does.
3. Then the takeover hooks in `instance.js` and the close-on-navigation events; then live follow; then Stop.
4. Screenshots last, with both themes.

## Edge Cases

- **The run ends while its view is open**: the state line, Stop and the report update in place; focus stays where it was unless it was on Stop (then the heading).
- **The parent turn ends while the view is open**: the hidden composer returns to idle; nothing in the view changes except the run's ending if it lands.
- **The view opened for a run of a previous turn** (dock no longer lists it): possible only from the tool line (leg 4); the view must not depend on the dock's set.
- **A run with no steps** (Waiting): task bubble and state line only.
- **A chat deleted from another window while the view is open**: `session_deleted` closes it.

## Files Affected

- `static/js/areas/chat/subagent-view.js` (new)
- `static/js/areas/chat/instance.js`, `subagents.js` (seams); possibly `transcript.js`, `turn-work.js` (a backward-compatible option)
- CSS; `static/index.html` / asset list
- `docs/ui-testid-registry.md`, `docs/ui-control-inventory.md` (if a new factory), `the_one/agents.md`
- Tests as above

## Citation Audit

Flight Director, 2026-12-20, against the working tree after leg 1: `transcript.js` `create(ctx)` and its context reads (`chatState`, `turnWork`, `proposalCards`, `fillReceipts`, `composer`, `copyLiveEl`, `state`, `send`, `messagesEl`, `holdQueue`), `renderHistory` → `ctx.turnWork.replay(history, agentLabel, {trailing, agentName})`; `turn-work.js` `renderTurn(events, trailing, label, isLastTurn)` with `addCutOffNotice(..., {withContinue: !!isLastTurn})`, `replay(history, agentLabel, opts)`, context reads (`transcript`, `state`, `messagesEl`). To re-check against leg 2's landed code before `ready`.
