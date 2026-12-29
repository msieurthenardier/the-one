# Sortie: Chats carry on after a sign-in

**Status**: in-flight

## Charter

### Outcome
When a chat stops to ask for a sign-in, it always picks up where it left off, and it behaves like any other running chat while it does.

### Why Now
Fixing squawk 0568 (v1.7.4) turned up more ways for a sign-in to go wrong. The worst is that reloading the chat before the sign-in is finished means it never carries on. Sortie 05 recorded that edge and left it.

### Success Criteria
- [ ] A chat waiting for a sign-in can be reloaded, switched away from or opened in a second window. The Sign in card is still there, and the chat carries on once the sign-in is done.
- [ ] While it carries on, the chat shows as working wherever it is open, and Stop works. The Sign in card does not come back unless another sign-in is needed.
- [ ] A message that arrives while it carries on, from the operator or from Discord or Telegram, waits its turn. Nothing is lost or put out of order.
- [ ] In Discord and Telegram chats, the first result after a sign-in is marked as seen only by the operator (squawk 0565).

### Constraints
- A message that reaches the server instead of a sign-in still abandons the wait. (Corrected after the design review: the window that started the turn holds a typed message until the turn ends, today and after this. A reloaded window sends it at once.)
- Chats without a sign-in behave as they do now.
- No prompt or tool text changes, so no eval run.

### Out of Scope
- A waiting sign-in after the **app** restarts. The wait lives in memory; keeping it means storing it.

The operator agreed this charter on 2026-12-29 and asked for it to be taken through to the v1.7.4 release, with squawk 0568.

---

## Pre-Flight

### Objective
Run the resume as an ordinary turn (same lock, same register, same settle order, same frames), and keep a paused chat's agent when the chat is opened again.

### Open Questions
- [x] Does this need the frozen `agent/core.py`? No.
- [x] Can the pause move to a rebuilt agent, so that settings edits apply at once? Not chosen (DD3).
- [x] Do resumed turns leave sub-agents running, as web turns do? No, unchanged (DD1).
- [x] A mockup? No. Every surface exists; one new sentence is in DD2.
- [x] A HAT leg? No. The operator asked for it to go straight to release.

### Design Decisions

**DD1. The resume is a turn.** `_schedule_resume` keeps its claim (check, claim and schedule with no await between) and registers the task with `_register_turn_task`, so it is in `_session_inflight`. The task runs a new wrapper, `run_resume(session)`, in a new module `interfaces/web/_resume.py`, which takes the chat's lock through `track_turn(session.id, record_reply=False)` and then calls `_resume_paused_session`.
- What this gives, with no other change: Stop finds the task; a web message, a routine, a sub-agent wake or a connector turn waits for the lock; a join keeps the cached session and reports `is_processing: true`; the Chats list shows it busy; deleting the chat cancels it.
- The idle reaper checks only the lock today. It checks `is_session_busy` from now on, and a resume that starts touches `last_activity`.
- The task also stays in `_inflight_resume_tasks`, because shutdown drains `_inflight_tasks` first and a sign-in can finish during that drain.
- `_turn_running` (squawk 0568) goes away: `is_session_busy` now covers the resume. Its three tests pass unchanged in leg 1.
- `_resuming` stays as the once-only claim. It becomes a dict from the session id to the deferred-calls list that was claimed. It must stay the same object, because the wake scheduler holds it. **The claim is compared by identity everywhere:** `_schedule_resume` refuses only when the claimed list is the agent's current one, so a second pause can be claimed while the first resume is still finishing; the done-callback removes only its own entry. The second, duplicate `wake_recheck` callback goes.
- `record_resume` keeps recording the reply inside `_resume_paused_session`, so `track_turn` is told not to. A resume that pauses again records nothing, as today.
- No sub-agent hold: a resumed turn still stops its sub-agents when it ends (Mission 41). Changing that means running continuations here too. Recorded, not fixed.
- `_resume_paused_session` stays in `app.py`, where the guards and many tests find it. New helpers go in `_resume.py`: `app.py` is 4114 of 4115 lines and its ceiling is not raised.

**DD2. What the wrapper does under the lock.**
1. If the agent's deferred list is not the claimed one, the wait was overtaken: go to "A wait that was overtaken".
2. Re-sync from the stored row. If another writer changed the chat's **messages** during the wait (a Discord or Telegram message), the wait was overtaken: take the stored history and drop the deferral. Running the call now would put its result after later messages, which providers refuse. A rename alone does not end the wait. A re-sync that cannot read the row is logged and the resume goes on, as a turn does.
3. Send a new frame, `{"type": "turn_resumed", "session_id": ...}`, then run the resume. The browser treats it like the `user` frame of a routine turn: `inFlightSessions` set (never `ownTurn`), Stop shown, sends held, work group `working`.
4. The wrapper guarantees that `done`, `cancelled` or `auth_required` follows, also when `/reset` or a REST message clears the deferral in the gap.
- `auth_resolved` cannot carry this, because it is sent before the claim and also when no resume follows.

**A wait that was overtaken** ends with one frame, `{"type": "done", "wait_ended": true}`. The browser ends the turn as for any `done` (a held message is sent) and draws this line, after the pending re-join if there is one, because a re-join redraws the log:
> The sign-in worked, but this chat moved on while it waited, so the paused step was not run. Send a message to continue.

- A plain `system` frame cannot do this: it discards held messages, and the re-join that follows wipes the line.
- `_schedule_resume` sends the same frame when there is nothing to resume and the chat is not busy: a reloaded window already re-joined after a Discord message, or a finished web message took over. While another turn runs it sends nothing, because that turn sends its own `done`.

**DD3. Opening a paused chat keeps its agent.** `_restore_session` gets an argument, `keep_wait` (default false), passed as true only by the WebSocket `join` and the `start_session` lookup. With it there is a second reason to keep the cached session, after the busy check: the agent waits for a sign-in, and the stored row's messages are the ones this session last saved (`db_fingerprint`, ignoring a rename; no fingerprint means rebuild). It then takes the row's title, agent name, platform and metadata, rebuilds `history` from the agent's messages without the sign-in placeholder, and touches `last_activity`. If the row's messages differ, the wait was overtaken and the join rebuilds as today.
- Routines, REST and proposals do not keep the wait: their message abandons it anyway, and a routine that pauses every night in one chat would otherwise never see its agent's edits.
- The check under `_sessions_lock` after the factory await: if the cached session waits on a deferred list that is not the one seen at the first check, a turn ran and paused during the await, so the cached session is kept.
- The placeholder is left out because the resume removes it and adds the real result. Keeping it would show two results for one call until the next join.
- Consequence: settings edits reach a paused chat on the first join after the wait ends. The resume, or a web message that ends the wait, still runs with the settings the turn began with. This is the existing rule for a running turn. A provider or agent that has become unusable shows when the resume fails, not on the join.
- Not chosen: moving the pause (deferred calls, remaining steps, loaded tools) onto a rebuilt agent. The new agent may lack the paused tool, and the chat's stored prompt record (sortie 38) could restart in the middle of an unanswered call.

**DD4. The Sign in card is replayed only for a pause nobody has claimed.** `_send_pause_snapshot_if_needed` skips when the agent's `_deferred_tool_calls` **is** the list claimed in `_resuming`. An Ollama model that is still loading no longer brings the card back. A second pause inside the same resume is a new list, so its card is shown.

**DD5. The resume settles in the order of an ordinary turn:** tag visibility, mark the step limit, save, usage, pending revision, `step_limit`, `cut_off`, `done`.
- Tagging starts at the assistant message that made the deferred calls, so the first real result is covered (squawk 0565) and a deferred `send_to_platform_channel` is still recognized. Re-tagging is idempotent. The cut-off check starts at the count without the placeholders the resume removes. Live frames of a resumed connector turn carry the same `visibility` that is stored, as an ordinary turn's do.
- `_broadcast_one` also sends the `thinking` frame, as an ordinary turn does.
- **Stop ends the wait.** A new `CancelledError` branch, like the ordinary turn's: clear the deferral if it is still the claimed list, answer calls left open, tag, save, send one `cancelled` through `_notify_cancelled_once`, re-raise. Everything up to and including `done` sits inside the region this branch covers, so a Stop during the save is answered too. A task cancelled before its first step never runs its body: `_cancel_session_tasks` already sends that `cancelled`, and the done-callback clears the deferral.
- **Stop on a chat that only waits** also ends the wait: no task exists, so the `cancel` action clears the deferral, saves under the chat's lock and sends `cancelled`. Today Stop is shown there and does nothing, and the window that started the turn holds every message, so an operator who does not want to sign in is stuck until a reload.
- **Failure:** the existing sentence, then `done`. Today no `done` follows, which would leave the browser busy now that `turn_resumed` marks it so.
- A resume that pauses again saves and sends no `done`, as today. The browser stays busy, as after any pause.

**DD6. A paused chat with no window open is kept for 24 hours,** instead of the reaper's 30 minutes, so closing the window during a long sign-in does not lose the wait. It is bounded because a routine can pause every night. One constant beside the reaper's limit.

**DD7. Known edges, recorded and not changed.**
- REST `POST /api/chat` and `/reset` take no lock, during a resume or any other turn.
- A turn started **by** a Discord or Telegram message that needs a sign-in never waits: its agent is not kept. Only turns typed in the app do.
- A resumed turn's text arrives whole, not streamed: `resume_after_auth` takes no chunk callback, and `core.py` is frozen.
- The ordinary turn has the same hole for a Stop during its save (no `cancelled` is sent). Not touched here; log it as a squawk.

### Contracts that change on purpose
- `the_one/agents.md`: "Turn-start re-sync" (its known edges: the resume without a lock, the second tab that drops a deferral), the `_restore_session` skip rule, "Who owns a chat sign-in's outcome", the hold's "Who stops them", the frame table (`turn_resumed`), the reaper
- Tests that assert the old behavior. Search by **setup** (`_resume_paused_session`, `_schedule_resume`, `_deferred_tool_calls`), not only by wording: sortie 39's lesson
- Stub agents in touched tests carry what the turn code reads (squawk 0569)
- The app guide only if it describes this. It does not today

### Citation Audit
Checked on `main` at `09c76f0c`.

| Citation | Status |
|---|---|
| `mcp_oauth_flow.py::_schedule_resume`: bare `create_task`, claim in `_resuming`, `wake_recheck` callback | verified |
| `app.py::_register_turn_task`: `_inflight_tasks`, `_session_inflight`, `_clear_session_inflight`, then `wake_recheck` | verified |
| `sessions/_locks.py::track_turn(record_reply=False)`: lock, list pushes, no turn-end record | verified |
| `app.py::_resume_paused_session`: no lock, no cancel branch, sends `done` before tagging and saving, no `done` on failure | verified |
| `agent/core.py::Agent.step` clears `_deferred_tool_calls`; `resume_after_auth` drops the placeholders by call id | verified |
| `app.py::_send_pause_snapshot_if_needed`: reads only `_deferred_tool_calls` | verified |
| `connectors/inbound.py::dispatch_inbound`: takes the lock, builds its own agent from the row, saves the row | verified |
| `static/js/areas/chat/turn-frames.js::handle`: the routine branch sets `inFlightSessions`, Stop and the work group; `sign-in.js::onAuthResolved` sets none of them | verified |
| `_subagents_wake.py::is_busy`: uses `in` on `_resuming`, so a dict works | verified |
| The codec replays the placeholder as a `tool_result` reading `<auth required>` | verified (Architect) |
| `turn-frames.js`, `sign-in.js`: an ordinary pause clears neither `inFlightSessions` nor `ownTurn` | verified (Architect) |

### Prerequisites
- [x] Branch `sortie/40-chats-carry-on-after-a-sign-in` from `main` at `09c76f0c`, clean tree
- [x] No external service, credential or plan quota is needed

---

## In-Flight

### Technical Approach
Leg 1 makes the resume a turn. Leg 2 makes the wait survive a join. Then v1.7.4 in the same pull request.

### Legs
- [ ] `01-the-resume-is-a-turn` - DD1, DD2, DD4, DD5: lock, register, Stop, settle order, `turn_resumed`, `wait_ended`, squawk 0565
- [ ] `02-the-wait-survives-a-join` - DD3, DD6: opening a paused chat keeps its place

### Release
On the same branch, after review: version `1.7.4`, `docs/releases/v1.7.4.md` (this sortie and squawk 0568), the debrief, the pull request, `make gate-release` on the final code, merge, then the tag `v1.7.4` and `release.yml` until the four packages and `SHA256SUMS` are published.

---

## Post-Flight

### Verification
- Unit, through the real `_schedule_resume`, lock, `Agent` and database: each success criterion; Stop before, during and after the first resumed message; a connector turn during the wait and during the resume; a web message during both; a second pause.
- Browser, against a real server and the stub sign-in service: reload and second window while waiting, then sign in; working state, Stop and a held message while it carries on.
- `make gate` closes each leg. `make gate-release` runs before the tag.
