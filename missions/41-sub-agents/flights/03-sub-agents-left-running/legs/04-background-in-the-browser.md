# Leg: background-in-the-browser

**Status**: completed
**Flight**: [Sub-agents left running](../flight.md)

## Objective

Make the browser show what legs 1 to 3 built:
- **The transcript:** a "Sub-agent returned" or "Check-in" line takes the place of a wake message's bubble.
- **The composer:** it stays busy through a hold's continuations, and a held message stays held until the hold's last `done`.
- **A self-started turn:** it reads as a turn in flight, the way a routine's turn does.
- **The dock:** it gains a Background badge, a "running in the background" header and the cap line.
- **The Chats list:** a chat's text says how many sub-agents run. Unread wins over working when no turn is running.
- **The app guide:** it says the agent may leave sub-agents running and continues when they return.

The pieces with no board are reviewed in the HAT (operator, 2026-12-20): the check-in line, the header wording, the badge in the smallest window and the cap line.

## Context

- **Flight decisions this leg implements:**
  - **DD5**: the client side of `continues`, and every `done` consumer.
  - **DD10**: the transcript lines, the dock and the Chats list.
  - **DD13**: the app guide, and the Flight 2 debrief's two client patterns in `agents.md` Project Conventions (deferred to this leg by leg 2).
  - **DD14**: the client sibling surfaces.
  Read them in the flight spec.
- **What the server sends after legs 1 to 3:**
  - `done` carries `continues: true` on every call of a hold but the last.
  - A wake or continuation call sends a `user` frame with `source: "subagent"`, `session_id` and `subagent_wake: {kind, handles, names}`. Its `content` is the model-facing text, which is never shown.
  - The history replay emits the same `subagent_wake` on the restored user event, with `source: "restored"`.
  - The `?current=1` read gives each row `background: true|false` and gives the read a top-level `wakes_paused`.
  - The list payloads (`sessions_list`, `session_joined`, `GET` summaries) carry `subagents_running`.
  - The live count is pushed through `sessions_changed` on every change.
- **The client today** (read the current code; line numbers drift):
  - `areas/chat/turn-frames.js::handle`: the `done` branch frees the composer or sends a held message, lands held proposal cards and fill receipts, draws a pending cut-off notice, refreshes the list, and runs a waiting re-join. The `user` branch marks a routine's turn, or the turn after an approved proposal, as a turn in flight when `session_id` is the bound chat.
  - `areas/chat/transcript.js::addUserEvent`: the approval line is a muted `App.ui.notice`, checked before the routine marker. It is the precedent for a line that replaces a bubble.
  - `areas/chat/subagents.js` mounts `App.ui.subagentDock` and reads `?current=1`. Its `openHandle(handle, name)` opens the sub-agent view by handle.
  - `areas/chat/instance-render.js::toSessionSummary` narrows rows to known keys (`busy`, `unread`, `reply_seq`, ...) and computes each row's activity: working while `busy`, otherwise new when unread.
  - `areas/chat/chats-list.js::sessionItem`: the row's `meta` is the agent name.
- **Three small server follow-ups belong to this leg.** The leg 4 design review found them after leg 3 had started, and leg 3 is immutable while it is in flight. They are listed under "Server follow-ups" below.
- **Not in this leg:** the rest of the server (legs 1 to 3); the tool descriptions and evals (leg 5).

## Inputs

- Legs 1 to 3 landed (uncommitted on the branch).
- `docs/ui-testid-registry.md` and `docs/ui-control-inventory.md`, which hold the dock's rows (Flight 2).

## Outputs

- `static/js/areas/chat/turn-frames.js`, `transcript.js`, `subagents.js`, `instance-render.js`, `chats-list.js`.
- `static/js/ui/subagent-dock.js`, with CSS in `css/components.css`. If a new control is needed (see below), add a factory under `static/js/ui/`.
- `docs/ui-testid-registry.md`, `docs/ui-control-inventory.md`.
- `the_one/gleepglorp/guide/overview.md` and `agents.md`.
- `the_one/agents.md`: Project Conventions and "Sub-agents (M41)".
- Server follow-ups: `the_one/subagents/manager.py` (`leave_running`'s notice) and `the_one/interfaces/web/_subagents_wake.py` (the cap's notice, `wakes_paused`'s rule, `run_hold`'s closing `done`).
- Tests (below).

## Acceptance Criteria

**Server follow-ups (found at this leg's design review)**

- [ ] **`leave_running` sends the frame.** It calls the manager's existing `notify_changed(session_id)` for each chat in which it set `background` on a run or stopped a queued one. This follows Flight 2's rule that every path which changes runs sends the frame. Without it the dock never re-reads after the reply, and the badge would never appear.
- [ ] **The cap's changes send the frame.** The scheduler sends the same `subagents_changed` notice when the chat's `wakes_paused` value flips: at the 20th self-started hold, and at the reset on an operator hold. A unit test covers each flip.
- [ ] **`wakes_paused`'s rule.** The read's `wakes_paused` is true when the count is at the cap **and** the chat has background runs or `returned − announced` ids. So the line shows exactly while something is waiting on the operator.
- [ ] **A `continues: true` is always followed by a terminal frame.**
  - After a `done` with `continues: true`, the server sends one of two things: a continuation (its marked `user` frame, the call's frames, then a `done`), or a terminal frame.
  - If `run_hold` does not run the continuation it announced, it sends one plain `{"type": "done"}` frame to the chat itself (through the call it already has, `app.py`'s send callable). For example, the rows for `hold.next` are gone after a reset, or the build failed.
  - A cancel sends `cancelled` (leg 3).
  - Server unit tests: the build fails after a `continues` done, and the closing plain `done` follows.

**Dock visibility and the header (Flight Director calls at this leg's design review; reviewed in the HAT)**

- [ ] **The cap line keeps the dock shown.** The dock is shown while any run of the chat is waiting or running, **or** while `wakes_paused` is true. With wakes paused and every run ended, the dock shows its ended lines and the cap line, so the operator sees that returns are waiting for their next message.
- [ ] **The header rule.** When every live line (running and waiting) has `background === true`, the header's "· N running" part reads "· N running in the background". The "· N waiting · N done" parts follow as today.
  - The existing exact-header asserts stay green, because `background` is absent or false in them: `test_ui_subagent_dock_contract.py` (about lines 151 and 168–172) and `test_flow_chats_subagents_dock.py` (about lines 143 and 179).
  - A new contract case covers a mixed set: one background line and one live non-background line give the plain header.

**`continues` and every `done` consumer (DD5)**

- [ ] On a `done` with `continues: true`, `turn-frames.js` draws the reply and then treats the turn as still running:
  - It still runs `dropModelLoading`, `turnWork.onDone()` and the `pendingPageBubble` reset.
  - The chat's `inFlightSessions` and `ownTurn` entries stay as they were.
  - A held message stays held: no `sendHeld`.
  - The Stop control and the composer state do not change: Stop stays shown and Send stays off.
  - `pendingCutOff` stays held. A continuing call is clean, so it is never cut off; keep the guard anyway.
  - `proposalCards.turnEnded()`, `fillReceipts.turnEnded()`, `refreshSessionList()` and the `refreshAfterTurn` / `rejoinForUpdate` re-join all wait for the hold's last `done`.
- [ ] A `done` without `continues` behaves exactly as today.
- [ ] Each consumer's choice is written in one comment block at the `done` branch.
- [ ] The `cancelled` and `system` (error) branches are unchanged: they end the whole hold.
- [ ] **A self-started turn is a turn in flight.** A `user` frame with `subagent_wake` and a `session_id` equal to the bound chat is treated like a routine's turn:
  - `inFlightSessions[sid] = true` (and never `ownTurn`);
  - the Stop control and the composer state are updated;
  - `turnWork.begin()` runs after the line.
- [ ] For a continuation inside the operator's own hold, `inFlightSessions` and `ownTurn` are already set and are left as they are.
- [ ] `transcript.js`'s source prefix never shows "[subagent]": the frame is drawn as a line, never a bubble.

**The returned and check-in lines (DD10)**

- [ ] `addUserEvent` checks `ev.subagent_wake` before the approval line and the routine marker. A message with the mark is drawn as a quiet notice, never a bubble. The model-facing `content` is never put in the DOM.
  - **`returned`:** a chip "Sub-agent returned", then "{name} finished · {time}" for one run, or "{N} sub-agents returned · {time}" for more.
  - **`checkin`:** "Check-in · {N} sub-agents still running · {time}".
  - `{time}` is the event's time, in the transcript's existing time words.
  - In the one-run case the name is a button that calls `subagents.openHandle(handle, name)` (Flight 2's view). Its accessible name is "Open {name}".
  - In the N case, the line names no runs. The dock and the view list them.
  - Testid: `chat-subagent-wake-line`, with `data-kind="returned|checkin"`.
- [ ] Use `App.ui.notice` if its options (body nodes, `action`) can carry the chip and the button. Otherwise add the smallest factory under `static/js/ui/`, with its row in `docs/ui-control-inventory.md` and its contract tests (`tests/test_ui_control_inventory.py` and `tests/test_ui_ownership.py` enforce this). No HTML-string sinks.
- [ ] A reload draws the same line from the replay. The client keys on the mark, not the source, so `source: "restored"` events are drawn the same way.

**The dock (DD10)**

- [ ] **Lines.** A line whose row has `background: true` shows a "Background" badge after the name. The badge is text, not color alone.
  - Class: `ui-subagent-dock-badge`.
  - Testid: `subagent-dock-badge`.
  - Run states are unchanged.
- [ ] **Header.** As in "Dock visibility and the header" above: when every live line is background, "· N running" reads "· N running in the background".
- [ ] **Cap line.** When the read's `wakes_paused` is true, a muted line sits under the header: "{agent} stopped continuing on its own. Sub-agents that return are handed over with your next message." `{agent}` is the chat's agent name. The HAT settles the wording.
  - Testid: `subagent-dock-cap`.
  - `update(runs, meta)` gains `meta.wakesPaused` and `meta.agentName`.
  - `subagents.js` passes them from the read.
- [ ] **Visibility.** As in "Dock visibility and the header" above. The dock is shown while any run of the chat is waiting or running, which after the reply includes background runs, so the dock stays up with the composer free. It is also shown while `wakes_paused` is true.
- [ ] **Stop and Stop all.** Both work on background lines and start no turn (Flight 2's routes; leg 1's count).
- [ ] **Docs.** The registry's `subagent-dock` row reads "hidden while no run of the chat is waiting or running and wakes are not paused". The run views in the inventory row gain `background`. It gains rows for `subagent-dock-badge`, `subagent-dock-cap` and `chat-subagent-wake-line`. The control inventory's dock row gains the badge, the header variant, the cap line and the new `meta` keys.

**The Chats list (DD10)**

- [ ] `toSessionSummary` carries `subagents_running` (a number, 0 by default).
- [ ] A row's activity is unchanged: working while `busy`, else unread when unread. So a chat with background runs and no turn reads unread after a wake's reply, or nothing.
- [ ] While the count is above zero, the row's meta text reads "{agent} · 1 sub-agent running" or "{agent} · {N} sub-agents running", whatever the activity.
- [ ] **Updates.** The count follows the `sessions_changed` pushes, with no reload.

**Re-reads and announcements**

- [ ] **Re-reads.** The dock re-reads `?current=1` on the `subagents_changed` frames that the server follow-ups send. There is no client polling.
- [ ] **The live frame's time.** A `user` frame carries no `ts`, so the line takes the current time through the transcript's `fmtTs` helper. A reload shows the stored time, which can differ by seconds.
- [ ] **The line's controls.**
  - The chip is an `App.ui.chip`, and the name an `App.ui.button`. `tests/test_ui_ownership.py` bans a raw `createElement('button')` outside `ui/`.
  - `data-kind` is set with `setAttribute` on the notice root.
  - The line calls `dropContinue()` first, as the approval line does.
  - `card-order.js::isBoundary` gains `chat-subagent-wake-line` beside `chat-approval-line`.
- [ ] **Accessibility.**
  - The name button's accessible name, "Open {name}", contains its visible text.
  - The Background badge is text in the line's `li`, outside the name button, so "Open {name}" and "Stop {name}" do not change.
  - The cap line is announced once through the dock's persistent status node (`subagent-dock-status`) when it first appears. It is not re-announced on later reads.
  - An ending is announced by the dock's existing "{name}: Done" announcement. The wake line adds no announcement of its own, beyond what the transcript's log role already gives. The Accessibility Reviewer judges whether this is announced twice.

**Guide and conventions (DD13)**

- [ ] `the_one/gleepglorp/guide/overview.md`: the dock sentence says the agent may reply while sub-agents still run. They show in the dock as Background, the agent continues when they return, and **Stop** or **Stop all** ends them.
- [ ] `the_one/gleepglorp/guide/agents.md`: one clause on the Sub-agents section saying sub-agents may run on after a reply.
- [ ] **Word budget.** Both guide pages are at exactly 600 words, which is the limit (`tests/test_gleepglorp_guide.py`, `words() > MAX_WORDS`). So every added word comes with a cut on the same page, for example the Search and filter sentence in `overview.md`'s Chats section.
  - The guide text must not match the test's `_INTERNAL` patterns: no file names, `App.` names or test ids.
  - `tests/test_gleepglorp_guide.py` stays green.
- [ ] `the_one/agents.md` Project Conventions gains the Flight 2 debrief's two client patterns:
  - "a content-free frame, then a re-read; every path that changes runs sends it";
  - "hide by a class on a container whose children rewrite their own `hidden`".
- [ ] "Sub-agents (M41)" gains the client's `continues` rule and the wake line.

**Tests**

- [ ] **Browser flows** on the mock provider (`tests/browser/`, through `_nav`, `_chats` and `_lists`; a new file needs a lane glob or pattern in `scripts/run-tests.sh` checked by `tests/test_run_tests_lanes.py`). Each a state-transition sequence with negative assertions (no error messages):
  1. *[idle] → [reply, background running] → [returned] → [wake reply]*:
     - The agent starts a slow sub-agent and replies without waiting. The composer is free.
     - The dock shows the line with the Background badge and the "running in the background" header.
     - The Chats row's meta says "1 sub-agent running" and the row does not read working.
     - When the sub-agent ends, a returned line is drawn and a work group runs. The wake reply lands, and the dock hides.
     - After a reload the returned line is still there, and no wake text bubble is shown.
  2. *[operator turn] → [return during the turn] → [continuation] → [held message sent]*:
     - A sub-agent ends while the turn runs, and the operator sends a message meanwhile, which is held.
     - After the first reply, Stop stays shown, Send stays off and the held message stays held.
     - The returned line and the continuation's reply follow, then the held message goes out.
  3. *Unread wins.* This needs a second window: a second context, with one handoff mint each.
     - The second window must **not** be viewing the chat. Put it on Settings or on another chat. A visible Chats pane on the chat counts as viewing, and the server marks a viewed chat read.
     - After the wake's reply, the chat with background runs reads unread in the second window. Its meta text still counts the runs.
     - The first window, which is viewing the chat, shows no unread dot.
     - The row never reads working after the reply. `busy` false and the count come in one push.
  4. *Stop all after the reply*: the background runs stop as "Stopped by you". No turn starts, and the composer stays free.
- [ ] **Contract tests**, extending `tests/browser/test_ui_subagent_dock_contract.py` and the turn-frames contract, or a stubbed-route page:
  - the badge;
  - the header variant;
  - the cap line from a stubbed `?current=1` with `wakes_paused: true`;
  - a `done` with `continues` that keeps a held message held;
  - a check-in line drawn from a synthetic `user` frame;
  - a restored event with the mark drawn as a line;
  - a `done` with `continues` and then a plain `done`, which frees the composer and sends a held message;
  - a re-join in the gap between two calls, after which no empty "Working" group is left once the continuation's `user` frame arrives;
  - the dock staying shown with the cap line after every run has ended.
- [ ] **The check-in flow.** If the test server can take `THE_ONE_SUBAGENT_CHECKIN_SECONDS` (its floor is 5), add a flow test that sees a check-in line. If not, the contract test covers it. Say which in the report.
- [ ] **Flight 2 tests.** Flight 2's dock test `test_the_dock_shows_the_wait_ticks_reads_working_then_hides_with_the_ending_announced` reads "working" while its turn waits. That still holds, because the turn is running. Confirm it is unchanged (DD14 called it "changed on purpose"; it is not, because its turn waits).

## Verification Steps

1. Run the tests named above, plus the static guards: `tests/test_ui_guards.py`, `tests/test_token_definitions.py`, `tests/test_design_tokens_a11y.py`, `tests/test_ui_control_inventory.py`, `tests/test_ui_ownership.py` and `tests/test_area_module_size.py`.
2. Check the enumerating tests:
   - `tests/browser/test_ui_subagent_dock_contract.py`;
   - the turn-frames and turn-work contract tests (`tests/browser/test_ui_turn_work_contract.py`, and any test that feeds `done`; grep `type: 'done'` and `"type": "done"` in `tests/browser/`);
   - `tests/test_gleepglorp_guide.py`;
   - `tests/test_run_tests_lanes.py`;
   - the registry and inventory guards;
   - any browser test that asserts a Chats row's exact meta text (grep `meta` and `agent_name` in `tests/browser/test_flow_chats_list_*.py` and `_lists.py`). The design review found `test_flow_chat_list.py`'s rows unaffected: they are seeded chats with no sub-agents.
   - The session-summary shape pins that `subagents_running` changes:
     - `tests/test_store_static.py` (about line 122): `helper.count(": s.") == 7` becomes 8, plus a regex for the new key;
     - `tests/browser/test_store.py` (about line 337): the exact `keys` set;
     - `tests/browser/test_seeders.py` (about line 80): the REST row's exact dict after its pops (`subagents_running` is 0). Leg 2 added the REST key, so this test may already fail; run it first.
   - `tests/test_ui_guards.py`: new testids are registered.
   - Lanes: a new `tests/browser/test_flow_chats_subagents_*.py` file lands in the `chats` lane through its `test_flow_chat*` glob. Confirm with `scripts/run-tests.sh --lane chats --list`; `tests/test_run_tests_lanes.py` needs no edit.
   - Jump to (`Chat · agent`) and the agent drawer's chat count do not show the count, on purpose.
3. **Both engines for the contract lanes:** the contracts lanes run with `THE_ONE_REQUIRE_WEBKIT=1`. Run the contract file in WebKit too.
4. **Falsify each new test:** remove the fix by editing, see the test fail, then put the fix back by editing. Report yes or no for each test.
5. **The gate:** `make test-unit`, then the standard gate with a query that names this leg's behaviour, for example: `'chat client: done with continues true keeping the composer busy and a held message held (turn-frames.js), the Sub-agent returned and Check-in lines in the transcript (transcript.js addUserEvent subagent_wake), a self-started subagent turn read as a turn in flight, the sub-agent dock Background badge, running in the background header and wakes_paused cap line (subagent-dock.js, subagents.js), the Chats list sub-agents running meta text with unread winning over working (instance-render.js toSessionSummary, chats-list.js); the chat composer, held messages, proposal cards, fill receipts, the cut-off notice, the Chats list and the sub-agent dock could break'`. Record in the flight log: the query, every `standard gate:` line, and the tree fingerprint before and after.
6. **Screenshots:** none before review (operator, 2026-12-20). The HAT covers both themes and the smallest window.

## Implementation Guidance

1. `turn-frames.js`: the `done` branch's `continues` split, then the in-flight rule for a `user` frame with the mark.
2. `transcript.js`: the wake line. First check `App.ui.notice`'s options.
3. The dock: the badge, the header, the cap line and the new `meta` keys; then `subagents.js`.
4. The Chats list: `toSessionSummary` and `sessionItem`'s meta.
5. The guide, the registry and the inventory, and `agents.md`.
6. Tests: contract tests first, then the flows. The flows need mock scripts:
   - a slow sub-agent model that ends after the parent's reply;
   - a parent script whose next reply serves the wake turn.
   The existing `_world`, `_start` and `_wait` helpers in the sub-agent flow tests are the pattern.
7. The gate.

## Edge Cases

- **A `done` with `continues` while this window is not the chat's own sender** (a second window watching). The same rule applies: busy stays and there is no `ownTurn` change.
- **Losing the socket between calls of a hold.** The re-join's `session_joined` carries `busy`. The composer follows it as today.
- **A wake line for a run whose view cannot load** (the run was deleted by a reset). `openHandle` already handles a missing run; check that it does.
- **A check-in line with zero background runs.** The server never sends one, so no guard is needed.
- **The dock in the smallest window.** The badge wraps with the name row. Check the layout at the `layout` lane's smallest width, and leave the visual call to the HAT.
- **GleepGlorp's drawer:** it builds no dock and has no sub-agents. The wake line code must not throw there: `subagents` is absent from the drawer's context, so guard `ctx.subagents`.

## Files Affected

- `the_one/interfaces/web/static/js/areas/chat/turn-frames.js`, `transcript.js`, `subagents.js`, `instance-render.js`, `chats-list.js`
- `the_one/interfaces/web/static/js/ui/subagent-dock.js` (and a new `ui/` factory only if needed); `css/components.css`
- `docs/ui-testid-registry.md`, `docs/ui-control-inventory.md`
- `the_one/gleepglorp/guide/overview.md`, `agents.md`; `the_one/agents.md`
- Tests: new browser flow file(s), `tests/browser/test_ui_subagent_dock_contract.py`, the turn-frames contract, `scripts/run-tests.sh` if a new file needs a glob, `tests/test_run_tests_lanes.py`

## Citation Audit

Checked on 2026-12-20 against the tree with legs 1 and 2 landed and leg 3 in progress. Re-check after leg 3 lands, for the exact frame keys and the read's `wakes_paused`.

- `areas/chat/turn-frames.js::handle`:
  - the `done` branch (about line 172): `dropModelLoading`, `turnWork.onDone`, `pendingCutOff`, `proposalCards` / `fillReceipts.turnEnded`, `sendHeld` or the idle reset, `refreshSessionList`, and the `refreshAfterTurn` re-join;
  - the `user` branch: the routine and approved-proposal in-flight rule.
  - Verified.
- `areas/chat/transcript.js::addUserEvent` (about line 226): the approval line, an `App.ui.notice` with tone `muted` and testid `chat-approval-line`, checked before the routine marker; then the source prefix. Verified.
- `ui/notice.js`: options `tone`, `framed`, `testid`, a body, and an `action` node. Verified.
- `areas/chat/subagents.js`: `openHandle(handle, name)` (about line 191); `apply(res.subagents, res.limit, ...)` from `?current=1` (about line 211); `dock.update(runs, {limit})`. Verified.
- `ui/subagent-dock.js`: `App.ui.subagentDock(opts)` with `update(runs, meta)`; the header testid `subagent-dock-header`. Verified.
- `areas/chat/instance-render.js::toSessionSummary` (about line 112): `busy`, `unread` and `reply_seq`; activity working when busy, else new when unread (about line 156). Verified.
- `areas/chat/chats-list.js::sessionItem`: `meta: row.agent_name || 'Unknown agent'`. Verified.
- `docs/ui-testid-registry.md`: the dock rows (about lines 258–265). `docs/ui-control-inventory.md`: the dock row (about line 85). Verified.
- `the_one/gleepglorp/guide/overview.md`: the dock sentence (line 11). `agents.md`: the Sub-agents section clause (line 30). Verified.
- `tests/browser/test_flow_chats_subagents_dock.py::test_the_dock_shows_the_wait_ticks_reads_working_then_hides_with_the_ending_announced`: the turn waits, so "working" is the turn's own. Verified.
