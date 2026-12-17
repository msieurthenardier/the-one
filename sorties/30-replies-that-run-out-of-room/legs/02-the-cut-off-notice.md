# Leg: the-cut-off-notice

**Status**: completed
**Flight**: [Replies that run out of room](../flight.md)

## Objective
Every place a turn ends reports a reply cut off at its output limit:
- the web transcript (option B, with Continue), live and after a reload;
- the REST response;
- Discord and Telegram;
- routine runs;
- the CLI.

## Context
- Flight design decisions this leg implements: DD5 (the event, the settle-point send, replay, the REST field, the browser order, Continue, the framed `App.ui.notice`, docs) and DD6 (connectors, routines, the CLI). Read them, and the "User-facing surface" section, in `../flight.md`.
- **Leg 1 provides** `Message.stop_reason` (`"max_tokens"` or `"context_window"`, set only on a cut-off), its codec pair, and `the_one/llm/_stop_reason.py::cut_off_reason(msg)`. `cut_off_reason` returns the reason only for an assistant message with no tool calls. Leg 1 also provides the mock provider's scripted `"stop_reason"` and `"output_tokens"`. Read leg 1's flight-log entry for what actually landed, and use its names.
- The copy is fixed by the operator (flight "User-facing surface"):
  - Output limit: "The reply ran out of room before it finished: it used all {N} output tokens it was allowed." N is `output_tokens` with thousands separators (`toLocaleString('en-US')`, so `16,384`). With no usage: "The reply ran out of room before it finished: it used all the output tokens it was allowed."
  - Context window: "The reply ran out of room before it finished: the conversation filled the model's context window."
  - Connector line: `(Stopped: the reply ran out of room before it finished.)`. Routine reason: "The reply ran out of room." CLI: "Stopped: the reply ran out of room before it finished."
  - None of these is sent to the model, so this is no platform prompt text.
- Option B layout (mockup https://claude.ai/artifact/SZb5VbV9BPbsaEPRTcj3JG, "Inline"):
  - a hairline-bordered row directly under the turn's reply, or under its work group when the reply has no text;
  - aligned to the reply's left edge;
  - the `info` icon, then the muted line, then **Continue** on the right.
  - The mockup's copy ("…this model allows") is superseded by the copy above.
- Flight Director calls at leg design (recorded in the flight log):
  - **The settle helper returns the message, not just the reason.** `turn_cut_off(messages, start) -> Message | None` returns the last assistant message in `messages[start:]` when `cut_off_reason` is set for it. The live event needs the message's `visibility` and `usage`, and the flight allows the helper split to vary.
  - **Capture point.** In `_process_and_broadcast`, the message is captured inside the `try`, right after `hit_step_limit` (`app.py:3097`), so an errored or cancelled turn never captures one. The event is built at the settle point, after visibility tagging (`app.py:3150`), so it carries the final `visibility`.
  - **`app.py` is at its ceiling (4067).** The leg adds the code through a small new module, for example `the_one/interfaces/web/_cut_off.py` with `async def send_cut_off(session, msg)`, so each call site in `app.py` is one line. These lines are unavoidable:
    - the initialiser;
    - the capture;
    - the two sends;
    - `turn_info["cut_off"]`;
    - the resume capture;
    - the REST field;
    - the import.

    That is about 10 lines. **Expect to raise** `app.py`'s `ALLOWANCE` ceiling in `tests/test_python_module_size.py` by the exact count, with the reason "sortie 30: cut-off settle send (DD5)".
  - **The resume path's live event carries no `visibility`** (leg design review). On the resume path, `done` is sent inside the `try` (`app.py:3274-3280`), before `tag_post_step_visibility(..., pre_resume_len)` runs after it. The reply is therefore not yet tagged when the event is built. Moving the tag would reorder unrelated code. So the resume event is built from the untagged message, and replay or a re-join shows the stored, tagged payload. The notice draws the same either way: it ignores visibility styling.
  - **`output_tokens`** in the event is `msg.usage.output_tokens`, or `None` when the message has no usage.

## Inputs
- Leg 1 landed (uncommitted, same branch): the field, `cut_off_reason`, the mock's `stop_reason` and `output_tokens`.
- The step-limit precedent in every surface:
  - `app.py` settle sends at 3189-3195 and 3273-3280, and REST at 3644-3647;
  - `turn-frames.js` `step_limit` branch (154-162) and the `done` branch (163-205);
  - `transcript.js` `liveContinue`, `buildContinue` and `addStepLimitNotice` (424-488);
  - `connectors/delivery.py::STEP_LIMIT_LINE`/`send_step_limit_line` and `inbound.py::_send_step_limit_line`;
  - `routines/runner.py::classify`;
  - `cli.py::_print_step_limit_notice`.

## Outputs
- `the_one/llm/_stop_reason.py` (or the leg 1 module that holds `cut_off_reason`): `turn_cut_off(messages, start)`.
- `the_one/db/codec.py`: `cut_off_event(msg) -> dict`; `messages_to_ui_events` emits it after the cut-off reply's own events.
- `the_one/interfaces/web/app.py` (+ a small helper module): the capture, the live send at both settle points, `turn_info["cut_off"]`, and the REST `"cut_off"` field.
- `static/js/ui/notice.js` plus `css/components.css`: `framed` and `action`.
- `static/js/areas/chat/transcript.js`: `buildContinue(testid, className)` and `addCutOffNotice(reason, outputTokens, opts)`.
- `turn-frames.js`: hold the live frame and draw it at `done`.
- `turn-work.js`: draw on replay after the reply.
- `the_one/connectors/delivery.py` and `inbound.py`: the line.
- `the_one/routines/runner.py`: the reason.
- `the_one/interfaces/cli.py`: the line.
- Docs: `docs/ui-control-inventory.md`, `docs/ui-testid-registry.md`, `the_one/agents.md`, the app guide.
- Tests: unit and browser.

## Acceptance Criteria
- [ ] **AC1, the event.**
  - `codec.cut_off_event(msg)` returns `{"type": "cut_off", "reason": <"max_tokens"|"context_window">, "output_tokens": <msg.usage.output_tokens, or None without usage>, **vis}`, where `vis` is `{"visibility": ...}` only when the message has one.
  - The session's `message_count` (`app.py:899`, `len(self.history)`) grows by one for a cut-off history. Grep for tests that pin that count; none should break on a history without a cut-off.
  - `messages_to_ui_events` emits it immediately after the events of an assistant message whose `cut_off_reason` is set, and for no other message.
  - A legacy history (no `stop_reason`) produces byte-identical events to `main`; an existing replay test, or a new one with a pinned expected list, shows it.
- [ ] **AC2, live send.**
  - In a web turn whose final reply is cut off, the session receives `cut_off` immediately before `done`, at the non-paused settle point and at the resume settle point.
  - At the non-paused settle point, the live payload equals `cut_off_event` of the stored message, including `visibility` in a connector session. At the resume settle point it is built from the not-yet-tagged message, so it omits `visibility` (Context). A test pins each path's behaviour.
  - It is broadcast-only: never `add_event`, never stored as an event. A unit test shows it is not in `Session.history` after the turn.
  - A turn that errored, was cancelled, or ended at the step limit sends none.
  - A turn whose cut-off reply still had tool calls (they ran and the loop continued) sends none, unless its final reply is also cut off.
  - A failure before the user message is appended never re-reports the previous turn's cut-off.
- [ ] **AC3, REST and routines.**
  - `POST /api/chat`'s response has `"cut_off": "<reason>"` when the turn ended on a cut-off, and no key otherwise.
  - `turn_info["cut_off"]` is set at the same point, and `routines/runner.py::classify` returns `("ok", "The reply ran out of room.")` for it.
  - The ordering of `classify`'s other branches is unchanged: an error, a pause or a cancel still wins.
- [ ] **AC4, the control.**
  - `App.ui.notice` accepts `framed: true` and `action: Node`.
  - **The framed DOM.** The root gains `ui-notice--framed` and holds, in order, with no whitespace text nodes between them:
    - an icon span, `ui-notice-icon`, `aria-hidden="true"`, holding `App.ui.icon('info', ...)` (`js/ui/core.js:256-273`; the `info` icon is at `js/icons.js:38`);
    - a body span, `ui-notice-body`;
    - an action span, `ui-notice-action`, present only with `action`.
  - `set(body)` replaces only the body span when framed, and the root's contents otherwise, as today.
  - **The framed CSS** uses tokens only, with no hardcoded colours or sizes:
    - `align-self: flex-start`, overriding `.ui-notice`'s `center`;
    - `display: flex`, `align-items: center` and a gap;
    - `max-width: min(100%, 46rem)`, matching the reply bubble at `components.css:3144`;
    - a hairline border `var(--border)`, ground `var(--surface-translucent)` and `var(--radius-sm)`;
    - `.ui-notice-action { margin-left: auto; }`.

    `.ui-notice`'s `white-space: pre-wrap` stays, which is why no stray text nodes are allowed.
  - Without `framed` and `action`, a notice's DOM is byte-identical to today. Existing consumers are untouched: the agent error, "Stopped.", "Queued message discarded.", the step-limit line, and `App.ui.visualNotice` with its chart and widget notices.
  - `tests/browser/test_ui_notice_contract.py` (lane `contracts-chat`, both engines) covers:
    - the unframed DOM, unchanged;
    - the framed classes, the icon present and `aria-hidden`, and the action placement;
    - the framed computed `align-self` is not `center`;
    - `set()` on a framed notice keeps the icon and the action;
    - no role and no `aria-live`.
  - The inventory row (`docs/ui-control-inventory.md:84`) changes in its options column (`framed`, `action`), its owned-classes column (`ui-notice--framed`, `ui-notice-icon`, `ui-notice-body`, `ui-notice-action`) and its consumers column ("the cut-off notice").
- [ ] **AC5, the transcript, live.**
  - A mock-provider turn scripted with `stop_reason: "max_tokens"` and `output_tokens: 16384` shows `[data-testid="chat-cut-off"]` directly after the reply bubble, with text "…it used all 16,384 output tokens it was allowed."
  - With no reply text (a thinking-only reply), it shows directly after the turn's work group.
  - Held proposal cards and fill receipts land after it.
  - A `context_window` reason shows its own copy.
- [ ] **AC6, after a reload.** Re-opening the chat (a fresh page load and a re-join) shows the same notice in the same place: after the reply, or after the work group when there is no reply text.
- [ ] **AC7, Continue.**
  - `[data-testid="chat-cut-off-continue"]` appears only on the chat's latest turn, live and after a reload, while a message can be sent.
  - An older turn's notice has no Continue.
  - Clicking it sends `continue` (the user bubble shows "continue" and a new turn runs), and the button goes away.
  - A new typed message removes it, as for the step-limit Continue (`dropContinue`), and a blocked composer disables it through `setContinueEnabled`.
  - The step-limit Continue still works, keeps its testid `chat-step-limit-continue` and its class `chat-step-limit-actions`, and passes its existing tests.
  - **Reopen case.** A cut-off last turn is replayed closed, then live frames for a new turn arrive. `ensureOpen` re-renders the last turn as live (`turn-work.js:256`, through `clearLog`, which calls `dropContinue`). The old notice's Continue is gone, and nothing throws. A browser test covers it.
  - **Two turns.** Replaying a history whose older turn was cut off and whose latest turn was not gives the older notice no Continue. A browser test covers it.
- [ ] **AC8, connectors.**
  - `delivery.py` gains `CUT_OFF_LINE = "(Stopped: the reply ran out of room before it finished.)"` and `send_cut_off_line`, beside the step-limit pair: it never raises and is not stored.
  - `inbound.py` sends it after the persist, in the `else:` branch beside the step-limit line, when `turn_cut_off(agent.messages, pre_step_len)` is set.
  - The reply itself is delivered (or not, when empty) exactly as today.
  - Unit tests cover the line sent, a send failure swallowed, and no line on a normal or errored turn.
- [ ] **AC9, the CLI.** After a turn whose final reply is cut off, `cli.py` prints `[dim]Stopped: the reply ran out of room before it finished.[/dim]`, using the last message the turn yielded. A unit test covers it.
- [ ] **AC10, docs.**
  - `docs/ui-testid-registry.md` gains rows for `chat-cut-off` and `chat-cut-off-continue`.
  - `docs/ui-control-inventory.md` updates the notice row (AC4).
  - `the_one/agents.md` documents the `cut_off` event, its live, replay and REST paths, and the connector, routine and CLI lines.
  - The app guide (`the_one/gleepglorp/guide/agents.md`, or the topic that covers chats) gains one sentence on the notice and Continue, and `tests/test_gleepglorp_guide.py` passes.
- [ ] **AC11, the gate.**
  - `ruff check` and `ruff format --check` pass.
  - The static JS/CSS guards pass: `tests/test_ui_guards.py`, `tests/test_token_definitions.py`, `tests/test_design_tokens_a11y.py`, `tests/test_ui_control_inventory.py` and `tests/test_ui_ownership.py`.
  - The module-size tests pass: Python, and JS areas.
  - `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes, and its query and selector lines are in the flight log.
  - The new browser tests run in their lanes:
    - The notice contract is in `contracts-chat` (`run-tests.sh:378`), which needs `THE_ONE_REQUIRE_WEBKIT=1` for a bare `--lane` run.
    - The flow tests join the existing step-limit Continue tests' file, `tests/browser/test_flow_chat_transcript_library.py`, or a new `test_flow_chat_cut_off.py`. Read `scripts/run-tests.sh` for the lane that owns it.
    - A new file gets a lane glob if it would otherwise land in `shared`.

## Verification Steps
- AC1-AC3, AC8 and AC9: unit tests (`PYTHON=.venv/bin/python bash scripts/run-tests.sh <files> -x --timeout 30`).
- AC4-AC7: browser tests with the mock provider (`THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/browser/<file> -m browser -x --timeout 60`). The notice contract also runs in WebKit (`THE_ONE_REQUIRE_WEBKIT=1` for a contracts lane run).
- Falsification: report yes or no for each new test. At least the live-order test (AC5), the replay test (AC6) and the latest-turn-only test (AC7) must be falsified.
- AC11: the gate, run in the background; wait for its notification.

## Implementation Guidance

1. **`turn_cut_off`.** Put it next to `cut_off_reason`. It walks `messages[start:]` backwards to the last `Role.ASSISTANT` message and returns it when `cut_off_reason(msg)` is set, else `None`. Unit-test it with a turn whose earlier assistant message was a cut-off with tool calls, and whose final reply was not.

2. **Codec.** Add `cut_off_event(msg)` beside `messages_to_ui_events`. In the assistant branch, after all of that message's events (content, thinking, tool_calls), append the event when `cut_off_reason(msg)` is set. Importing `cut_off_reason` from `the_one.llm._stop_reason` into the codec is the allowed direction (the DB layer already imports `the_one.llm.base`).

3. **The web settle point** (`app.py` plus a helper module).
   - Initialise `cut_off_msg = None` before the `try` in `_process_and_broadcast`.
   - Right after `hit_step_limit = ...` (`app.py:3097`), add `cut_off_msg = turn_cut_off(session.agent.messages, pre_step_len)`.
   - In the `if not paused:` block, beside the step-limit send, send `cut_off_event(cut_off_msg)` when it is set.
   - Next to `turn_info["step_limit"]`, set `turn_info["cut_off"] = cut_off_reason(cut_off_msg) if cut_off_msg else None`.
   - On the resume path, capture it after the `async for` loop when not re-paused, from `pre_resume_len`, and send it before that branch's `done`.
   - In `chat()` (REST), add `if turn_info.get("cut_off"): response["cut_off"] = turn_info["cut_off"]`.
   - Keep `app.py`'s added lines minimal (Context).
   - Check whether GleepGlorp chats share `_process_and_broadcast`. They should get the same notice, since its provider can be cut off too.

4. **`App.ui.notice`** (`js/ui/notice.js`, `css/components.css`).
   - Build the framed DOM and CSS exactly as AC4 states. `fill` targets the body span when framed, and the root otherwise.
   - The CSS uses tokens only (`tests/test_token_definitions.py`). Check both themes' contrast with `tests/test_design_tokens_a11y.py`.
   - Read `tests/test_ui_control_inventory.py` and `tests/test_ui_ownership.py` for what they require of a factory's owned classes, and update the inventory row accordingly.
   - Give `chat-cut-off-actions` no CSS rule, or a minimal one. It sits in a flex slot. Do not reuse `.chat-step-limit-actions` (`chat.css:434`, `display: block; text-align: center`).

5. **Transcript** (`transcript.js`).
   - Give `buildContinue` parameters `(testid, className)`, and pass `('chat-step-limit-continue', 'chat-step-limit-actions')` from `addStepLimitNotice`.
   - Add `addCutOffNotice(reason, outputTokens, opts)`. It always appends to the log: live, it runs after `onDone` has drawn the reply; on replay, it runs after `renderTurn`'s reply `addMsg`. `opts.withContinue` decides whether to offer Continue.
   - It calls `dropContinue()` first, builds the copy, then builds Continue with `('chat-cut-off-continue', 'chat-cut-off-actions')` when `opts.withContinue`. On the live path that is also gated by the same `canContinue` test as the step limit; on replay it is built unconditionally, then gated by `setContinueEnabled` once the composer settles.
   - It mounts `App.ui.notice({tone: 'muted', framed: true, body, action, testid: 'chat-cut-off'})`.
   - Export it.

6. **Live order** (`turn-frames.js`).
   - On a `cut_off` frame, store it (for example `state.pendingCutOff = data`) and draw nothing.
   - In the `done` branch, right after `ctx.turnWork.onDone()` and before `proposalCards.turnEnded()`, draw it with `addCutOffNotice(..., {withContinue: true})` and clear it.
   - Clear it without drawing on `cancelled`, and in `transcript.clearLog` beside `state.pendingPageBubble = null` (`transcript.js:259-260`). `clearLog` covers a reset, a rebind and a session switch.
   - No clear is needed on the `system` agent-error frame. An errored turn still sends `done`, but it never captured a cut-off, so nothing is held.
   - Check `state` is the per-instance state object, so the drawer and the Chats pane do not share it.
   - Why Continue on replay is safe to build before the composer settles: `renderHistory` runs on join (`socket.js:303`), then `setSessionHealth` calls `applyComposerState` (`instance-render.js:284`, then `:221`), which calls `setContinueEnabled`. Nothing calls `dropContinue` after `renderHistory` on join.

7. **Replay** (`turn-work.js::renderTurn` / `replay`).
   - In `renderTurn`, record a `cut_off` event when seen.
   - After the loop, when `!live`, and after the reply's `addMsg` (or after the group when there is no reply text), call `transcript().addCutOffNotice(ev.reason, ev.output_tokens, {withContinue: isLastTurn})`.
   - `replay` passes `isLastTurn` (`t === turns.length - 1`) into `renderTurn`.
   - `card-order.js::place` treats only user messages, `turn-work`, `chat-approval-line` and cards as boundaries, so it walks past the notice and cards land after it. Add one assertion of this in the proposal-card flow test, since no existing test covers it.

8. **Connectors, routines and the CLI.**
   - Mirror the step-limit code. In `inbound.py`, capture `cut_off = turn_cut_off(agent.messages, pre_step_len)` right after `hit_step_limit` inside the `try`, and send in the `else:` branch.
   - Routines need only `classify`. Add the branch after `step_limit` and before the final `return "ok", None`.
   - CLI: track the last yielded **assistant** message in the `async for msg in agent.step(...)` loop (`cli.py:110`); the last yielded message may be a tool result. Print after `_print_step_limit_notice(agent)` when `cut_off_reason(last_assistant)` is set.
   - Connectors: import `CUT_OFF_LINE` and `send_cut_off_line` through `inbound.py`'s existing `from the_one.connectors.delivery import (...)` re-export (`inbound.py:45-48`). Add the line to the existing step-limit paragraphs in `the_one/connectors/README.md` and `the_one/agents.md`, rather than writing new ones.
   - A routine run whose final reply is cut off is `ok` with a reason, per DD6: it produced a partial result, as a step-limit run does.

9. **Docs**: as AC10.

10. **Browser tests.**
    - Build on the existing mock-provider chat fixtures. Find a test that scripts `responses`, `thinking` or `stream_chunks` through provider config, for example the thinking-disclosure or step-limit flows, and reuse its setup.
    - Script one turn with `{"content": "Partial answer", "stop_reason": "max_tokens", "output_tokens": 16384}`, one thinking-only turn with `{"content": "", "thinking": [{"type": "thinking", "thinking": "..."}], "stop_reason": "max_tokens", "output_tokens": 16384}`, and a normal turn.
    - Assert position with DOM order: the notice's `previousElementSibling`, or `compareDocumentPosition` against the reply bubble or work group. Never use a screenshot.
    - Navigate through `tests/browser/_nav.py`, `_chats.py` and `_lists.py`, never raw hashes.

## Edge Cases
- **A turn that both hits the step limit and ends cut-off**: impossible, because a final reply with no tool calls returns before the budget runs out (DD6). Do not add handling. If both flags are ever set, send both frames, step limit first. Do not assert it.
- **A paused turn (auth required)**: no `done`, so no `cut_off`. The resume path's settle sends it if the resumed final reply is cut off.
- **A connector session viewed in the web UI**: the event carries `visibility: "operator"` when the stored reply has it. The transcript draws operator-only items as it does today (`flagVis`). The notice may ignore visibility styling, but the payloads must match (AC2).
- **A held queued message at `done`**: the notice is drawn before `sendHeld`. Since `addUserEvent` calls `dropContinue()`, the queued message's bubble removes Continue. That is correct: the queued message continues the chat.
- **Re-join mid-turn** (trailing `live` turn): no `cut_off` event exists yet for an unfinished turn, so nothing is drawn until the live frame.
- **GleepGlorp drawer**: the same transcript code, so the notice and Continue appear there too. Continue sends `continue` to GleepGlorp, as the step-limit Continue does.

## Files Affected
- `the_one/llm/_stop_reason.py`: `turn_cut_off`
- `the_one/db/codec.py`: `cut_off_event`, replay emit
- `the_one/interfaces/web/app.py` and a new helper module; possibly `tests/test_python_module_size.py` (ceiling with reason)
- `the_one/interfaces/web/static/js/ui/notice.js`, `static/css/components.css`
- `the_one/interfaces/web/static/js/areas/chat/transcript.js`, `turn-frames.js`, `turn-work.js`
- `the_one/connectors/delivery.py`, `the_one/connectors/inbound.py`
- `the_one/routines/runner.py`
- `the_one/interfaces/cli.py`
- `docs/ui-control-inventory.md`, `docs/ui-testid-registry.md`, `the_one/agents.md`, `the_one/gleepglorp/guide/*.md`
- Tests: unit (codec, settle, REST, connectors, routines, CLI) and browser (transcript flow, notice contract); `scripts/run-tests.sh` lane globs if needed

## Citation Audit
Checked against the working tree on 2026-12-17, while leg 1 was being implemented. Citations in `codec.py` and `llm/` files that leg 1 edits must be re-checked after leg 1 lands; the re-check is recorded below.
- `the_one/interfaces/web/app.py`: verified.
  - `_process_and_broadcast` (2698).
  - `hit_step_limit` capture inside the `try` (3097).
  - The `except Exception` path sets `turn_info["error"]` and sends `system` (3130-3141).
  - `tag_post_step_visibility` after the `try` (3149-3150).
  - The settle `if not paused:` block, with the step-limit send then `done` (3161-3196).
  - `turn_info["step_limit"]` (3197).
  - The resume `pre_resume_len` (3229), its loop (3249-3263) and its step-limit send and `done` (3270-3279).
  - REST `chat()` `turn_info` and `step_limit` (3642-3647).
  - The file is 4067 lines, equal to its ceiling (`tests/test_python_module_size.py:33`).
- `static/js/areas/chat/turn-frames.js`: the `step_limit` branch (154-162); the `done` branch: `onDone` then `proposalCards.turnEnded`, `fillReceipts.turnEnded`, then `sendHeld` or the idle reset (163-205); `cancelled` (206-240). Verified.
- `static/js/areas/chat/transcript.js`: verified.
  - `clearLog` calls `dropContinue` (259-261).
  - `renderHistory` calls `turnWork.replay` (282-299).
  - `liveContinue`, `dropContinue`, `setContinueEnabled` and `buildContinue`, which hardcodes `chat-step-limit-continue` and `chat-step-limit-actions` (424-456).
  - `addStepLimitNotice` (459-488).
- `static/js/areas/chat/turn-work.js::renderTurn` (423-485): the reply drawn after the loop by `addMsg` when `!live`. `replay` (487) iterates the turns with `last`. Verified.
- `static/js/areas/chat/instance-render.js::applyComposerState` (214-222): calls `transcript.setContinueEnabled(!computeBlocked())`. Verified.
- `static/js/ui/notice.js`: options `{tone, body, testid}`; `fill` writes into the root. CSS `.ui-notice` (`css/components.css:3080-3089`). Verified.
- `the_one/connectors/inbound.py`: the turn `try` with `hit_step_limit`, `tag_post_step_visibility` and `_auto_deliver_reply(agent.messages, pre_step_len, ...)`, then the persist, then the `else:` step-limit line (495-516); `_send_step_limit_line` (247). Verified.
- `the_one/connectors/delivery.py`: `STEP_LIMIT_LINE` (33) and `send_step_limit_line` (171-194). Verified.
- `the_one/routines/runner.py::classify` (146-172). Verified.
- `the_one/interfaces/cli.py`: `_print_step_limit_notice` (38-41), the `agent.step` loop (110) and the notice call (128). Verified.
- `the_one/db/codec.py::messages_to_ui_events` (372): the assistant branch appends `assistant`, then `thinking`, then `tool_call` events, with `vis` from `msg.visibility`. Verified; **re-check after leg 1** (leg 1 edits `codec.py`).
- **Re-check after leg 1 landed** (2026-12-17):
  - `codec.py::messages_to_ui_events` is still at 372, and the assistant branch is unchanged. `message_to_dict` (177) emits `stop_reason` at 207-209, and `message_from_dict` (251) reads it at 307.
  - `the_one/llm/_stop_reason.py::cut_off_reason` (38) returns `msg.stop_reason` for an assistant message with no tool calls.
  - `mock.py` puts the scripted `output_tokens` into `usage.output_tokens` and sets `stop_reason` in `complete()` (140-149).

  Verified.
- `docs/ui-control-inventory.md` notice row (84) and `docs/ui-testid-registry.md` step-limit rows (210, 211, 251). Verified.

---

## Post-Completion
Completion steps (status transitions, the flight-log update, checking off in the parent flight, and the commit) are Flight Control protocol, driven by the execution workflow. They are not repeated here.
