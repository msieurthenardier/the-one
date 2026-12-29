# Sortie: Step-limit stops survive a reload

**Status**: completed

## Charter

### Outcome
A chat that stopped at its step limit still says so, and still offers Continue, whenever you come back to it.

### Why Now
On 2026-12-28 the operator's Sonos Agent chat used all 20 of its steps partway through a job. On return it ended after a tool call with no explanation, and read as a crash. Mission 31 Flight 6 (DD8) chose not to store the notice. Sortie 30 later made the "ran out of room" notice survive a reload, so the two now behave differently.

### Success Criteria
- [x] After a web chat stops at its step limit, reloading, switching away and back, or restarting the app still shows the notice with the number of steps used.
- [x] If that was the chat's latest turn, Continue is there and works. Once another message is sent, the older notice stays but its button does not.
- [x] A Discord or Telegram chat that hit the limit shows the same notice when opened in the web app.
- [x] A chat that was cancelled, failed or finished normally never shows it.

### Constraints
- The stop record never reaches the model, so prompts do not change and no eval run is needed.
- Existing chats load unchanged.
- The one-line message sent to Discord and Telegram stays as it is.

### Out of Scope
- Raising older agents from 20 steps: a separate behavior and cost choice, already editable per agent.
- Marking chats that stopped before this ships: they hold no reliable record.

The operator agreed this charter on 2026-12-28 and asked for it to be taken through to a patch release.

---

## Pre-Flight

### Objective
Store the number of steps used on the last message of a turn that ended at its step limit, project it as a `step_limit` event when the chat is replayed, and draw the existing notice from it. This supersedes the "broadcast-only, not stored" part of Mission 31 Flight 6 DD8. The rest of DD8 stands.

### Open Questions
- [x] Where is the stop recorded? On the turn's last message (DD1).
- [x] Do connector chats show it in the web app? Yes (charter).
- [x] Does this need the frozen `agent/core.py`? No (DD2).
- [x] Does it need a mockup? No. It is the approved notice (M31 F6 L10 HAT), drawn at one more moment. DD4 records the one shorter wording.
- [x] Is there a HAT leg? No. The operator asked for it to go straight to release, and every criterion is proven by automated tests.

### Design Decisions

**DD1. The record is an optional field on the turn's last message: `Message.step_limit: int | None`.** It holds the agent's `max_iterations` at the time of the stop. The codec writes it only when it is not `None`, and reads anything but a non-boolean `int` as `None`. `messages_to_ui_events` emits `{"type": "step_limit", "steps": N}`, plus `visibility` when the message has one, after that message's own events. One codec function, `step_limit_event(msg)`, builds it.
- Rationale: this is how `stop_reason` and `cut_off_event` work (sortie 30 DD5). It needs no schema migration, saves in the same write as the messages, and keeps an old notice in its place. The count is stored because the agent's setting can change later.
- The last message is normally a tool result, so the event is emitted for any role.
- Not chosen: `session_metadata`. It holds one value per chat, so older notices would vanish, and it is a separate write that can disagree with the messages.
- Not chosen: working it out from a history that ends on a tool result. A cancelled or interrupted turn looks the same.
- Trade-off: chats stored before this version gain nothing (charter).
- `GET /api/chat/sessions/{id}` shows the field, as it shows `stop_reason`. It is not private data, so `public_messages` is unchanged, and a client that writes the messages back keeps it.

**DD2. It is set where each turn settles, not in the agent loop.** One helper, `mark_step_limit(messages, steps)`, sits beside `turn_cut_off` in `the_one/llm/_stop_reason.py`. It sets the field on the last message, unless that is a system message. It takes no start index: the flag already proves that the turn just ended, and on a resume the index is wrong. `resume_after_auth` removes the sign-in placeholder before it adds the real result, so `messages[pre_resume_len:]` can be empty. Three callers:

| Path | Where | Condition |
|---|---|---|
| Web turn, `_process_and_broadcast` | After the `try`, once visibility is tagged and before `_save_session_to_db` | `hit_step_limit` |
| Resume after sign-in, `_resume_paused_session` | In `if not re_paused:`, before the `step_limit` frame | `stopped_at_step_limit` |
| Connector, `dispatch_inbound` | After `_auto_deliver_reply` and before `encode_messages_with_images` | `hit_step_limit` |

- Rationale: `agent/core.py` is frozen without the operator's approval, and it does not need to change. Sub-agents use the loop directly and report their own ending, so they stay unmarked. Routines and GleepGlorp go through the web path and are covered.
- Marking after the `try` means a cancelled turn, which re-raises, is never marked. A paused turn leaves the flag false.
- The CLI keeps its printed line. It stores no chat.
- Accepted: a cancel that lands during the final save can leave the record of a turn that did reach its limit. The record is still true.
- Accepted: the resume path saves after `done`, as today, so a join in that instant sees neither the new messages nor the record. The next join does.

**DD3. The live frame stays, built from the same function, and is also added to `Session.history`.** `step_limit` is still sent immediately before `done`. The two web settle points now also add it to the in-memory history. A join normally rebuilds that history from the messages, but while a turn runs `_restore_session` returns the cached one. Without this, clicking Continue and reloading during the new turn would lose the older notice until another join.
- The frame keeps its `type` and `steps`. In connector chats it gains `visibility`, except on the resume path, where the frame is sent before visibility is tagged (as `cut_off` today).
- A small sender beside `send_cut_off` in `interfaces/web/_cut_off.py` does both steps and keeps `app.py` within its ceiling of 4115 lines (it is at 4112).
- No doubled notice: a join while the stopped turn is still settling replays it as `working`, and a `working` turn draws no stored notice (as for `cut_off`), so the live frame draws the only one. A join with no turn running replaces the history completely.
- `cut_off` has the same gap. It is outside this charter: squawk 0566.
- Accepted: a join exactly between the `step_limit` and `done` frames shows no notice until the next join, as for `cut_off`.

**DD4. On replay, a marked turn looks as it did live.** In `turn-work.js::renderTurn`, a closed turn with a `step_limit` event:
- sets its work group to `step-limit` ("Paused at the step limit"), rather than `done`;
- keeps all its text in the group and adds no reply bubble, as `onStepLimit` does live. Today a reload lifts the last text out as if it were the reply. No text is lost, and it now matches the live view. **Exception:** in a chat with a platform (`state.currentSessionPlatform`), the last text keeps its bubble unless its `visibility` is `operator`, because `deliver_final_reply` may have sent that text to the person;
- draws the notice after the group (or alone, when there is no group), through `addStepLimitNotice(steps, agentName, opts)`.

The notice on replay:
- **Latest turn:** today's button wording, with Continue. It is built ungated, because the replay runs before the composer's state is known. `setContinueEnabled` then settles both the button and the sentence, so a blocked chat never says "Click Continue" beside a disabled button: it uses today's other sentence, "Send another message to continue, or raise …". `noContinue` is honoured.
- **An older turn:** "Stopped: this agent used its {n} steps for this message." with no button and no instruction, because the chat has moved on. This is the approved sentence cut short, with the same fallback for a count below 1.
- **The settings link** must also appear when the agents list has not loaded at replay time (`agentKind` returns `loading`): after a failed first read, or a join on an open socket while the read is in flight. The words are drawn as text at once. When `App.store.get('agents')` resolves, `agentKind` is asked again and the words become the link if it names a stored agent. A rejected read is handled and leaves the text. If the notice has left the page by then, nothing happens. A deleted agent stays plain text.
- **A reopened turn:** when a live frame reopens a replayed trailing turn, the log is drawn again with that turn as `working`, which draws no notice. This is the existing `cut_off` behavior.
- **Connector chats:** Continue starts a turn from the web app whose reply is not sent to the platform, as the `cut_off` notice's Continue does today.
- **Accepted:** a GleepGlorp proposal dismissed after the stop counts as a later turn on replay, so the notice loses its button after a reload. `cut_off` behaves the same.

**DD5. Contracts that change on purpose.** These say "not stored" today and are re-authored in the same leg:
- `tests/test_step_limit_web.py::test_step_limit_is_broadcast_only`
- `tests/browser/test_flow_chat_transcript_library.py::test_the_step_limit_notice_links_to_the_agent_and_is_not_stored`
- `tests/behavior/agent-step-limit-notice.md`: Intent, steps 4 and 5, and Out of Scope (step 4 also says the server stores no reason a turn ended). Step 5's check that no "step limit" or "Stopped:" *text* is stored stays true; the numeric field is new. The spec is re-authored and not re-run in this sortie, and its Last Run line says so.
- `docs/ui-testid-registry.md` (the `chat-step-limit` rows)
- `the_one/agents.md`: the frame row, "Step-limit flag", and "What replay does (DD8)", which says the server stores no reason a turn ended
- Comments in `turn-frames.js`, `transcript.js` (above `addStepLimitNotice`), `app.py` (both send sites) and `_cut_off.py`
- The app guide (`the_one/gleepglorp/guide/`), where it describes this notice or the cut-off one
- Left alone: the connector *line's* "not stored" statements (`connectors/README.md`, `delivery.py`, `tests/test_connectors_inbound.py`), which stay true

### Sibling surfaces
The nearest sibling is `stop_reason` with `cut_off`. Its surfaces are the message field and codec, replay, the live send, REST, connectors, the CLI, routines, sub-agents and the transcript. REST, the connector line, the CLI, routine outcomes and sub-agents already report the step limit and are unchanged. The rest are in DD1 to DD4.

### Citation Audit
Checked against the working tree at `81d9e295`.

| Citation | Status |
|---|---|
| `the_one/agent/core.py::Agent._run_iterations`: sets `stopped_at_step_limit = True` only when the `while` ends with no `return` | verified |
| `the_one/agent/core.py::Agent.resume_after_auth`: removes the sign-in placeholder before it adds the real result | verified (Architect) |
| `the_one/interfaces/web/app.py::_process_and_broadcast`: captures `hit_step_limit` after the loop; the `CancelledError` branch re-raises; saves before the `step_limit` frame | verified |
| `the_one/interfaces/web/app.py::_resume_paused_session`: sends the frame inside `if not re_paused:`; tags visibility and saves after `done` | verified |
| `the_one/connectors/inbound.py::dispatch_inbound`: captures `hit_step_limit`, then tags, delivers, encodes and saves | verified |
| `the_one/connectors/delivery.py::deliver_final_reply`: sends the last assistant text even when that message has tool calls | verified (Architect) |
| `the_one/interfaces/web/app.py::_restore_session`: rebuilds `history` from the codec on a join, except while a turn is in flight, when it returns the cached session | verified |
| `the_one/db/codec.py::message_to_dict`, `message_from_dict`, `messages_to_ui_events`: `stop_reason` is written when non-`None`, and `cut_off` is emitted after a message's own events | verified |
| `static/js/areas/chat/turn-work.js::renderTurn`: lifts the last assistant text into a reply for a closed turn, and draws `cut_off` only when closed | verified |
| `static/js/areas/chat/socket.js`: sets `state.currentAgentName` before `renderHistory`, and passes `trailing: 'working'` while processing | verified |
| `static/js/areas/chat/agent-kind.js::agentKind`: returns `loading` with no link until the agents store has loaded | verified |
| Provider converters build each payload from named fields, so an unknown `Message` field is not sent | unverified: the leg proves it with a test |

### Prerequisites
- [x] Branch from `main` at `81d9e295`, clean tree
- [x] Module sizes: `app.py` 4112 of 4115, `llm/base.py` 772 of 800, `transcript.js` 623 and `turn-work.js` 606 of 800
- [x] No external service, credential or plan quota is needed

---

## In-Flight

### Technical Approach
One slice from the stored field to the drawn notice, following sortie 30's pattern of building an event once from the stored message. Then a patch release, v1.7.3, in the same pull request (see Release).

### Legs
- [x] `01-the-stop-is-stored` - The field, the three marks, the replay event, the replayed notice, and the tests and documents that change with them

### Release
After the review is confirmed, on the same branch:
1. A Developer sets `__version__` to `1.7.3` in `the_one/__init__.py`, adds `docs/releases/v1.7.3.md` and runs the related unit files. The release gate in step 3 covers the rest.
2. The flight debrief joins the branch, and the pull request opens.
3. A Developer runs `make gate-release` on the final code.
4. Merge to `main`, check that the head is the intended commit, push the tag `v1.7.3`, and watch `release.yml` until the release is published with its four packages and `SHA256SUMS`.

---

## Post-Flight

### Verification
- Unit: the codec round trip, unchanged legacy rows, and a malformed value; the mark on the web, resume and connector paths; no mark on a cancelled, failed, paused or normal turn; no provider request changes because of the field; a freshly restored session's history holds the event, which stands for an app restart.
- Browser, against a real server: the notice, count and work-group state survive a reload; Continue works after it; an older turn keeps its notice without a button; reloading during the next turn keeps the older notice; a connector chat shows it and keeps its delivered text; the settings link appears after a late agents read; a reopened turn leaves no stale notice.
- `make gate` closes the leg. `make gate-release` runs before the tag.
