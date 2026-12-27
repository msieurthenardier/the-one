# Leg: updates-and-live-check

**Status**: completed
**Sortie**: [Claude keeps its train of thought](../flight.md)

## Objective
A continued chat learns the new date and notes without losing Claude's reasoning, connector chats keep it too, and the finished code is proven against the real API.

## Context
- Design decisions: DD3 (date and notes), DD4 (a deleted note), DD7, DD9 (resync, notes "pending"), DD10 (second run), DD11.
- Operator's rulings: deleting a note starts the chat's record fresh. One live run with the saved API key is approved (2026-12-26): at most 35 requests and $2.
- From leg 2 (landed): `the_one/agent/chat_prefix.py` holds the record (`messages[0].prefix`), `read_sources`, `adopt_history`, `replace_prompt` and `before_request`, the one call in `core.py`. `the_one/llm/_anthropic_tools.py` holds the tool messages. `_resync_session_from_db` adopts with `compare=False`; this leg adds the rebuild and then compares.

## Acceptance Criteria

**Date and notes**
- [ ] After a reopen on a later date, in a new time zone, or with a note added or changed, the next user message carries the update as its own text before the user's text, with the date line and notes block worded as in the prompt. No mismatch, no recovery, nothing withheld, for web and connector chats.
- [ ] The update is worked out on adoption and recorded as given only when it is attached, so reopening many times without a turn sends it once. If the request ends with a tool result, it waits for the next user message.
- [ ] A deleted note starts a new record. Its text is then in neither the system prompt nor any `context_update`. (A note the agent saved in that same chat stays in that chat's tool calls, as today.)
- [ ] A failed read of the date or notes sends no update and starts no record.
- [ ] A layer the prompt was built without because its read failed (secrets, for one) is not recorded as included, even when `read_sources` could read it, so the next adoption adds it.
- [ ] A message added by `append_marked_message` after adoption is saved with the chat's record intact, and the next turn has no mismatch.
- [ ] The notes page's "pending" mark clears once a note was delivered as an update, for agents and GleepGlorp.

**Connector chats**
- [ ] The test for finding 6 passes with its `xfail` mark removed: on `appends_changes` models the sender's name is on the message from the first request. On other models the request is as before.
- [ ] A web chat whose stored messages changed rebuilds its agent before the turn, within a time limit, and closes the old one. It does not rebuild for a title change, for `append_marked_message`, during a sign-in pause, or while a sign-in resume is running. Then, or if the rebuild fails or is slow, it adopts the stored record without comparing, and still loads found tools; with no stored record it keeps the agent's own prompt and starts one.

**Around it**
- [ ] `GET /api/chat/sessions/{id}` leaves out `prefix`, `tool_changes` and `context_update`. None of them shows in the transcript or is indexed for search.
- [ ] The literal request bodies captured in leg 2 for other providers and older models still match, with a chat that holds a `context_update`.
- [ ] `the_one/agents.md` matches. No module passes its size limit. No `xfail` from this sortie is left.
- [ ] `make gate` passes.

**Live** (DD10, second run), through the real provider class and agent, in a scratch data directory:
- [ ] Tool search; save and reopen with a later date and a new note; a tool turned off without telling Claude; a changed persona; a rejected definition; a stuck chat. A recovery warning anywhere but the stuck chat fails it.
- [ ] Claude gives the new date, uses the new note and does not call the tool that was turned off. Each request meant to prove kept reasoning is shown to carry thinking.
- [ ] The real wording of a rejected definition is recognised, both in the first list and added mid-chat, and a request that ends with a tool change message is accepted with prompt caching on.
- [ ] One request naming a beta version that does not exist shows the real wording of a refusal. If the code would not recognise it, the match is fixed.

## Implementation Guidance
- **Notes in the record:** the rendered block, and a map from note number to rendered line in `parse_notes_block`'s shape, for the "pending" mark and to tell a deletion from a change. GleepGlorp has its own heading.
- **Date:** compare the whole date line, not only the date.
- **Resync:** `_fingerprint` covers messages and title together. Keep a hash of the messages alone on `Session`, set wherever `db_fingerprint` is set.
- **Sign-in resume:** `_resume_paused_session` takes no session lock, and `resume_after_auth` clears `_deferred_tool_calls` before it runs the call, so that field alone does not show a running resume. Mark the session while the task runs. Test it.
- **Stored keys:** the codec's `_prefix` keeps only `tools`, `sources` and `rejected`. Add each new key there, or it is lost on save without a sound.
- **`core.py`:** the only edit left is the `peer_name` argument of `step`. Context updates go through `before_request`.
- **Sizes:** `factory.py` is at 798 of 800. `app.py` and `api.py` are at their ceilings. Put helpers in `chat_prefix.py` and keep all three net zero.
- **Order:** finish the code and pass the gate, then do the live run. If the live run leads to a fix, run the gate again.
- **Live run:** the key is at `~/.config/the-one-evals/api-key`. Read it inside the script only. Never print, log, copy or save it, or any request headers. Scratch data directory under `$HOME`, never `/tmp`, never the operator's.

## Citation Audit
Re-checked after leg 2 landed.
- `the_one/interfaces/web/app.py::_resync_session_from_db` - two callers, both under the session lock; fingerprint covers messages and title; now adopts with `compare=False` - verified
- `the_one/connectors/inbound.py::dispatch_inbound` - `_bind_peer_name` runs after `step`; saves only on success - verified
- `the_one/agent/prompt_layers.py::build_system_prompts` - a failed date gives `None` - verified
- `the_one/interfaces/web/api.py::_session_notes_map` - reads the notes from `messages[0]` - verified

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
