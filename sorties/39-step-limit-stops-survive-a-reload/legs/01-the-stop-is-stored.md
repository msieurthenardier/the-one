# Leg: the-stop-is-stored

**Status**: completed
**Flight**: [Step-limit stops survive a reload](../flight.md)

## Objective
A turn that ends at its step limit records that on its last stored message, and the chat draws the same notice from that record whenever it is opened again.

## Context
Flight DD1 to DD5 are the design. Sortie 30's `cut_off` is the pattern to follow at each layer: `stop_reason`, `cut_off_event`, `send_cut_off`, `addCutOffNotice`.

## Acceptance Criteria
- [x] AC1. `Message.step_limit` round-trips through the codec. A message without it encodes exactly as before, and a stored value that is not an `int` (a boolean included) decodes to `None` - verify: unit test
- [x] AC2. A web turn, a resumed turn and a connector turn that end at the step limit each store the count on the turn's last message. The resume case includes no steps left and one deferred call - verify: unit test per path, reading the saved row or the encoded messages
- [x] AC3. A cancelled, failed, paused or normal turn stores nothing, and never marks an earlier turn's message - verify: unit test per case
- [x] AC4. The replayed `step_limit` event equals the live frame of the same web turn, and follows the marked message's own events. The live frame is still sent immediately before `done`, and `Session.history` gains exactly one such event - verify: unit test
- [x] AC5. The requests built by the Anthropic, OpenAI-format and Ollama converters are identical with and without the field - verify: unit test
- [x] AC6. A session restored from the database into an empty session cache (an app restart) has the event in its history - verify: unit test
- [x] AC7. After a reload, and after switching to another chat and back, the notice shows the same count, the work group reads "Paused at the step limit", and a web chat has no reply bubble the live view did not have - verify: browser test against a real stopped turn
- [x] AC8. After a reload, Continue on the latest turn sends exactly one `continue`. An older stopped turn keeps its notice with no button and no instruction, also when the reload happens while the next turn runs. A blocked chat has no usable button and does not say "Click Continue" - verify: browser test
- [x] AC9. A connector chat that hit the limit shows the notice when opened in the web app. Text delivered to the platform keeps its bubble, and operator-only text stays in the group - verify: browser test
- [x] AC10. After a reload, "max iterations" links to the agent's settings, also when the agents list loads only after the replay. For a deleted agent it is plain text - verify: browser test. Holding back `/api/agents` also holds back the join, so fail the first read and let a later one succeed
- [x] AC11. A cancelled turn shows no step-limit notice after a reload, and a live frame that reopens a replayed stopped turn leaves no stale notice - verify: browser test
- [x] AC12. No test, comment or document still says the notice is not stored: the list in DD5, plus a search for `never stored`, `not stored`, `stores no reason` and `broadcast-only` near `step_limit` or `step-limit` - verify: that search

## Implementation Guidance
- `app.py` may not grow past 4115 lines (it is at 4112). Put the sender in `interfaces/web/_cut_off.py` and update that module's docstring. Do not raise the ceiling.
- Do not edit `the_one/agent/core.py`. It is frozen.
- `mark_step_limit` must run before the save on the web and connector paths, and after visibility is tagged on the web path.
- In `renderTurn`, find the `step_limit` event before the main loop: the reply index is chosen before that event is reached.
- Test ids must stay literal strings in the JS (a static guard). `buildContinue(false)` already carries the step-limit id.
- `test_flow_chat_transcript_library.py` counts step-limit notices in several tests. A re-join now redraws old ones, so check every such count for a changed meaning.
- Show each new test failing once: break the code by edit, see the failure, and restore by edit.
- `cut_off`'s same mid-turn gap (squawk 0566) and the resume visibility tag (squawk 0565) are out of scope.
- No version bump and no release notes in this leg.

## Citation Audit
The flight's audit applies. No earlier leg edits these files.

---

## Post-Completion
Completion steps are Flight Control protocol, driven by the execution workflow. Not repeated here.
