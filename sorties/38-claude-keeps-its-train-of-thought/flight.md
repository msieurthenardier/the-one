# Sortie: Claude keeps its train of thought

**Status**: completed

## Charter

### Outcome
Chats with Claude carry on without the "different conversation" error, and Claude keeps its earlier reasoning when it finds new tools or the user reopens the chat.

### Why Now
The operator hit this error in the installed app on 2026-12-26. The newest Claude models reject a chat if its tools, instructions or history changed after Claude's earlier thinking. The-one changes the first two during normal use.

### Success Criteria
- [x] **Tool search.** Claude can find and use new tools mid-chat with no error and no lost reasoning.
- [x] **Reopening.** A chat reopened after an app restart or on a later day continues with no error and no lost reasoning.
- [x] **Edits still apply.** Changes to an agent's instructions, rules, notes or tools reach existing chats when they are reopened, as they do today.
- [x] **Stuck chats recover.** A chat that already has this error works on the next message. It may lose some earlier reasoning.

### Constraints
- Turning off a tool or revoking a secret still takes effect in existing chats, even if that costs some reasoning.
- Other providers and older Claude models behave as they do now.
- Tests never touch the operator's running app or its data. Any run that uses plan quota needs the operator's approval first. Two are expected: a small live check through both an API key and a Claude plan, and an eval run if prompt or tool text changes.

---

## Pre-Flight

### Objective
For Claude models that can take changes in the middle of a chat, send each chat's original system prompt and tools unchanged on every request, add routine changes at the end, and send every reply back in its original order. When the start of a chat has to change, or already has, stop sending the old reasoning instead of failing.

### Findings
The API ties a thinking block to the system prompt, the tools and every message before it. Traced at `98e6c2a5`, the-one changes that content in these ways:

| # | What changes | Where |
|---|---|---|
| 1 | `search_tools` adds each match to the `tools` list | `agent/factory.py` `_on_search_match`, `agent/core.py` `_compute_visible_schemas` |
| 2 | Opening a chat rebuilds the agent with its starting tools only, so found tools disappear. A connector chat does this on every message. A changed MCP tool or knowledge base also changes the list | `interfaces/web/app.py` `_restore_session`, `connectors/inbound.py` `dispatch_inbound` |
| 3 | The same rebuild replaces the system prompt, which holds the date and the saved notes | the same two, and `prompt_layers.py` `build_system_prompts` |
| 4 | An agent's change to its own instructions replaces the system prompt in an open chat | `self_configuration/pending.py` `apply_pending_revision` |
| 5 | A reply that alternates thinking and text is stored as all thinking, then all text, then all tool calls | `llm/_stop_reason.py` `message_from_sdk`, `anthropic_provider.py` `_to_api_message` |
| 6 | A connector message gets its `[from name]:` prefix after the turn, so the next request differs from the first | `connectors/inbound.py` `_bind_peer_name` |
| 7 | Turning Extended thinking on later sends stored blocks that were produced without the ones before them | `anthropic_provider.py` `_build_kwargs` |

The operator's error names the `tools` list, so it was 1 or 2. Number 7 and edits made through `PUT /api/chat/sessions/{id}` are not prevented; recovery (DD5) handles them.

### Open Questions
- [x] May this sortie change the frozen `the_one/agent/core.py`? Yes, within DD9's limits (operator, 2026-12-26).
- [x] May a Developer run the first live check in DD10 on plan quota, before the design is locked? Yes (operator, 2026-12-26). The plan refused the model, so the operator supplied an API key and the check ran on that. The charter expected both routes; the plan route is tested offline only.
- [x] Should an app update's new built-in prompt text reach existing chats, at the cost of their earlier reasoning? No, new chats only (operator, 2026-12-26; DD4).
- [x] Should deleting a note start the chat's record fresh, so the note is really gone, at the cost of earlier reasoning? Yes (operator, 2026-12-26; DD4).
- [x] Does the operator want the HAT leg? Yes (operator, 2026-12-26).
- [x] Are edits to instructions added to the chat, or do they replace the old text? They replace it, as today (DD4).

### Design Decisions

**DD1. Which models: those that take system messages mid-chat.** A new provider property, `appends_changes`, is false by default. For Anthropic it is true for Opus 4.8 and later, Sonnet 5.5 and later (not Sonnet 5), Haiku 5.5 and later, and Fable and Mythos 5 and later. An id that cannot be parsed is false. DD2 to DD4 apply only where it is true.
- Rationale: this is the docs' list, and it includes every model that runs the check. Every other model and provider keeps today's request. Recovery (DD5) covers all Claude models, so an unknown id is still safe.
- If an endpoint refuses the tool messages or their beta header, the provider goes back to sending the full tool list for that provider and model until the app restarts, and logs it. The two beta headers are tracked separately, so losing one keeps the other. This check runs before the existing "thinking … not supported" rule in `_strip_for_bad_request`, which would otherwise mark the model as unable to think.
- Trade-off: a chat moved to an unsupported model and back starts a new record, so it loses its earlier reasoning once.

**DD2. The record lives on the chat's stored system message.** `messages[0]` is already stored with every chat but ignored on load. Its content becomes the exact system prompt to resend. A new optional field, `prefix`, is created at the first request and holds:
- `tools`: the tool list of that request, never changed afterwards;
- `sources`: a hash of the stored settings that shape the prompt: instructions, enabled rules, granted secrets, Rich visuals, notes on or off, whether a knowledge base is attached, whether execution tools are enabled, and for GleepGlorp its web access and memory switches;
- `notes` and `date`: the last notes and the last whole date line (time zone included) the model was given;
- `rejected`: the name and definition hash of any tool the API refused (DD3).

- Rationale: it saves in the same write as the messages, so the two cannot disagree. It needs no schema migration, and old chats decode unchanged.
- The hash covers stored values, not the finished prompt or the built tool list, because the platform text also changes with the tool count and the tools that loaded. An MCP server that is down at reopen could otherwise start a new record.
- A setting that could not be read counts as unknown and is not compared. A failed read must never look like an edit.
- `Agent.system_prompt` stays the freshly built prompt, so `reset` keeps working as today.
- Trade-off: up to about 32 KB more per chat for an agent whose tools are all sent up front. `GET /api/chat/sessions/{id}` leaves out `prefix` and `tool_changes`. A caller that writes the messages back with `PUT` starts a new record.

**DD3. Routine changes are added at the end.**
- **Tools:** before each request, the tools visible now are compared with those offered now. The difference goes in a `tool_changes` field on the message the request ends with. The converter sends it as a `role: "system"` message (beta `inline-tools-2026-09-15`): a new or changed tool as a `tool_addition` with its full definition, and one that is no longer available as a `tool_removal`.
  - *Available* means in `registry.tool_names`, or the virtual `continue` tool, which is offered but never registered.
  - *Offered now* means `prefix.tools` with every `tool_changes` applied in order, counting only definitions that were sent.
  - On adoption, every tool ever offered in this chat that is available is loaded into `_loaded_schemas` and `_loaded_tool_names`, in place, with the registry's current definition. Found tools therefore survive a reopen, and a tool returns when its MCP server does.
- **Placement:** the API accepts that message only after a user turn, and only before a reply or at the end. The converter holds changes until just before the next assistant message, or the end of the list. A change moves only while no reply follows it, so no thinking depends on where it was. These messages are inserted after `drop_earlier_thinking`, which pairs messages one to one, and after the empty-assistant filter.
- **Bad definitions:** each one goes through `sanitize_tool_schema`, dropped with a warning if it cannot be fixed. If the API still rejects one, the 400 is mapped to the tool's name, the definition is removed from the stored field, and the request is retried once. The name and definition hash go in `rejected`, and the tool is skipped until its definition changes. If the bad definition is in `prefix.tools`, a new record starts without it. Otherwise a stored bad definition would block the chat for good.
- **Date and notes:** a `context_update` field on the next user message, sent as its own text before the user's text, as the page line is today. Example: `[Update: Today is Sunday, December 27, 2026 (…).]`. Changed notes are sent as the whole notes block, with its markers, saying it replaces the earlier one. If the request ends with a tool result, the update waits for the next user message.
- Rationale for the user message: a system message right after a number-only question can make Sonnet 5.6 miscalculate, and notes can hold unverified text that should not gain system authority mid-chat. The docs go further and would put such text only in a tool result. This is a deliberate deviation: notes sit in the system prompt today, so a user message is already a step down.
- Neither field is shown in the transcript or indexed for chat search.

**DD4. A change to a setting that shapes the prompt starts a new record.** This happens when `sources` differs, when the chat has no record (every chat stored before this change), or when `apply_pending_revision` replaces the prompt. Deleting a note does too (operator), because people delete notes to make the agent forget them. Adding or changing a note does not. Starting a record:
1. takes the fresh system prompt, and the tools visible now plus the found ones still enabled;
2. clears `tool_changes` and `context_update` from every earlier message, so no old tool or note contradicts the fresh start;
3. on models that run the check (`checks_prefix`, DD5), sets a stored `thinking_withheld` mark on every earlier assistant message. Marked thinking is no longer sent. The transcript still shows it. Opus 4.8, Opus 5 and Fable 5 do not run the check, so they keep their thinking, as today.

- Rationale: an edit behaves exactly as it does today, with no old instruction left beside the new one. The docs allow leaving out the oldest thinking, and an explicit mark means any remaining mismatch is a real bug.
- Loading a chat on a model without `appends_changes` also clears the two fields and the record, so other providers get today's request.
- Trade-off: reasoning is lost once per edit. Tool changes, and notes added or changed, do not cost any.
- New platform text from an app update does not start a record (operator). Existing chats keep the text they started with, as the docs advise.

**DD5. Ask for the error, and recover once.** A second provider property, `checks_prefix`, is true for the models that run the check: Opus, Sonnet and Haiku 5.5 and later, and Fable and Mythos 5.1 and later. They get `block_binding: {prefix_mismatch_behavior: "error"}` when thinking is on (beta `thinking-binding-controls-2026-08-01`), so a mismatch is never silent. On any Claude model, a 400 containing "The block is bound to a different conversation" is caught: the provider marks all earlier thinking `thinking_withheld`, logs a warning with no content, and sends the request again once. The mark is saved with the chat, so the next request succeeds first time.
- The marks are set before the retry, so a retry that fails or is cancelled still leaves a chat that works next time. The retry is rebuilt from the marked messages by the converter that later requests use, so both send the same shape.
- Rationale: this is the docs' own pattern (catch it, recover that chat, log it), with one mechanism for new records and recovery. It works even if an endpoint refuses the beta header.
- Not chosen: always sending `"drop_block"`. The docs warn against it, and it would report the same dropped blocks on every later request, hiding real bugs.
- Trade-off: recovery gives up all earlier thinking, where `drop_block` would keep blocks that are still valid. The first live check confirmed that this works at an open tool call too, on Sonnet 5.6 and Opus 5.6, so no `drop_block` path is needed.

**DD6. Replies go back in their original order.** A new optional `block_order` on the assistant message records the order of its parts, with the length of each text part. It is stored when the order is not the usual thinking, text, tool calls, or when there is more than one text part. The converter uses it to rebuild the reply, and falls back to today's order if it does not match the content.
- Rationale: text before a thinking block in the same reply is part of what the API checks.

**DD7. On supported models, a connector message has its sender's name from the first request.** `Agent.step` takes an optional `peer_name`, beside `page`. `dispatch_inbound` passes it when `appends_changes` is true, and otherwise sets it after the turn as today, so other models' requests do not change.

**DD8. Beta requests go through one helper, and the plan's own header is kept.** Models that need a beta use `client.beta.messages`. The SDK lets a request's `anthropic-beta` header replace the client's default one (checked offline: only the request's value was sent), which would drop the Claude Plan sign-in header. So a `_betas()` method returns the list, and the plan provider adds `OAUTH_BETA_HEADER` to it.
- The offline test for the whole sortie is a wire check: a fake transport records each request, and a helper asserts that for each thinking block sent, the system prompt, tools, earlier messages and previous thinking block match the request that produced it. It is first shown to fail on today's code for findings 1 to 6.
- `llm/_sdk_probe.py` gains a supported model, so `the-one doctor` proves the beta calls work in the packaged app.

**DD9. Where the code goes.** A new `the_one/agent/chat_prefix.py` holds the record, the comparison and one `adopt_history(agent, stored)`. It replaces the three copies of `agent.messages[:1] + non_system` (`_restore_session`, `_resync_session_from_db`, `dispatch_inbound`), and `apply_pending_revision` calls it too. The request shape goes in a new `the_one/llm/_anthropic_append.py`. Edits to the frozen `agent/core.py` are limited to one call before each request and the `peer_name` argument.
- **A web chat changed by a connector:** `_resync_session_from_db` keeps an agent that may be days old, so comparing against it could add yesterday's date. When the stored messages have changed (not only the title) and a turn is about to start, it rebuilds the agent first, with a time limit, and closes the old one after the swap. It does not rebuild while a sign-in pause is waiting (`_deferred_tool_calls`) or for `append_marked_message`, which starts no turn. In those cases, or if the rebuild fails or runs out of time, it adopts the stored record without comparing.
- `SystemPrompts` gains the parts `sources`, `notes` and `date` from both builders: `build_system_prompts` and GleepGlorp's `build_prompts`.
- The notes page marks a note "pending" by reading the notes in `messages[0]` (`api.py` `_session_notes_map`). It must read the last notes given to the model instead, or a delivered note would stay "pending" forever.
- Sizes: `factory.py` (793), `llm/base.py` (755), `core.py` (752) and `anthropic_provider.py` (736) are near the 800-line limit, and `app.py` is at its ceiling of 4115. New code goes in the new modules, and the shared `adopt_history` shortens `app.py`.

**DD10. A live check before the design is locked, and again at the end.** Both use small prompts in a scratch data directory: about 15 requests a run on Sonnet 5.6, a short pass on Opus 5.6, and one request on Opus 5. Each checked request must first be shown to carry a thinking block, because a chat without one proves nothing.
- **First run,** a throwaway script. It settles what the docs cannot: that a Claude Plan sign-in accepts both beta headers and `mid-conversation-tool-changes-2026-07-01`; that a tool added mid-chat can be called with the earlier thinking still valid; that a tool from the first list and one added mid-chat can both be removed, and one added back; that a deliberately changed chat fails with this error; and that it then succeeds with its earlier thinking left out, including when it stopped at an open tool call.
- **Second run,** the finished code through the real provider class. A recovery warning in any scenario other than the stuck chat is a failure.
- **First run's result (2026-12-26, API key, 26 requests, about $0.11):** passed. Changing `tools` gave the operator's error on Sonnet 5.6 and Opus 5.6. Adding a tool mid-chat worked on both with earlier thinking still valid; removing, adding back and redefining tools worked on Sonnet 5.6. Recovery worked. Opus 5 accepted a tool addition. The evidence is in the flight log.
- **Not settled:** the Claude Plan refused Sonnet 5.6 itself with a bare 429, so nothing is known about the beta headers there. DD1's fallback and DD5's recovery cover a refusal, and the plan route is tested offline. Also not tested live: a changed system prompt, a rejected tool definition, and whether Claude avoids a removed tool without being told it may be gone. The second run covers these three.
- The second run needs the API key and the operator's approval of its cost.
- If an endpoint refuses `inline-tools` but accepts the older header (the first run showed it works with an API key): append each found tool to the end of `tools` with `defer_loading: true`, which the docs say is not a change, and offer it by name under the older header.

**DD11. No eval run for the existing prompt text, because it does not change.** The system prompt and tool descriptions of a new chat stay byte-identical, and the pins in `tests/_platform_prompt_pins.py` hold. The new `[Update: …]` wording is sent only to models outside the eval presets (they use Haiku 4.5 and local models), so the evals cannot measure it. The second live check does: after a date change Claude must give the new date, and after a notes change it must use the new note.

**Left out:** chats where a tool returned an image. An existing rule (sortie 29) already leaves out the thinking from before the latest user message in those chats, so they do not fail, but they do lose reasoning.

### Citation Audit
Verified against the working tree at `98e6c2a5`; the Architect re-checked the code rows.

| Citation | Status |
|---|---|
| `the_one/agent/factory.py::_on_search_match` appends to the shared `loaded_schemas` list | verified |
| `the_one/agent/core.py::Agent._compute_visible_schemas` returns `[SEARCH_TOOLS_SCHEMA, CONTINUE_SCHEMA] + self._loaded_schemas`, read on every loop iteration | verified |
| `the_one/agent/core.py::Agent.reset` rebuilds `messages` from `self.system_prompt` and restores the seed tools | verified |
| `the_one/interfaces/web/app.py::_restore_session` and `_resync_session_from_db` drop stored system messages and keep `agent.messages[:1]`; the second keeps the cached agent | verified |
| `the_one/connectors/inbound.py::dispatch_inbound` calls `factory.create` for each inbound message, does the same splice, and calls `_bind_peer_name` after `agent.step` | verified |
| `the_one/self_configuration/pending.py::apply_pending_revision` sets `agent.messages[0]`, the only place outside `core.py` that does | verified |
| `the_one/interfaces/web/app.py::_save_session_to_db` encodes `agent.messages` whole, system message included | verified |
| `the_one/llm/_stop_reason.py::message_from_sdk` joins text and collects thinking and tool calls in separate lists | verified |
| `the_one/llm/anthropic_provider.py::_build_kwargs` sends `thinking` only when `thinking_active`, and a system message sets the top-level prompt | verified |
| `the_one/llm/anthropic_provider.py::_strip_for_bad_request` marks a model as unable to think when a 400 contains "thinking" and "not supported" | verified |
| `the_one/llm/anthropic_provider.py::_to_api_message` sends each tool result as its own user message | verified |
| `the_one/llm/base.py::build_user_message_content` puts the `page` line before the user's text for every provider | verified |
| `the_one/interfaces/web/api.py::_session_notes_map` parses the notes from `messages[0]` | verified |
| `the_one/mcp/_tool_provider.py::get_tools_for_agent` can skip a server with no cached tools that is down | verified by the Architect |
| `the_one/llm/_sdk_probe.py` exercises only `claude-haiku-4-5` for Anthropic | verified |
| `anthropic` 2.23.0: a request-level `anthropic-beta` header replaces the client default | verified (offline request build) |
| `anthropic` 2.23.0: the beta types include `tool_addition` and `block_binding` | verified |
| Claude Plan sign-in accepts the beta headers | unverified: the plan refused the model (DD10) |
| A request with all earlier thinking left out is accepted at an open tool call | verified live with an API key |

### Prerequisites
- [x] `anthropic` 2.23.0 is installed with the beta types this needs
- [x] No open sortie or mission overlaps (12 and 25 are open; neither touches chat requests)
- [x] The operator approves the `core.py` edits (DD9)
- [x] An API key for the live checks, at `~/.config/the-one-evals/api-key` (the operator's; never printed, logged or committed). It must stay until the second run
- [x] The first live check passes (DD10), with the API key

---

## In-Flight

### Technical Approach
Build the wire check first and see it fail on today's code. Then make replies go back exactly and add recovery, which alone frees stuck chats. Then add the per-chat record and send changes at the end.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `replay-and-recover` - The wire check; beta requests, the plan header and the packaged-app probe (DD8); recovery and the `thinking_withheld` mark (DD5); the `checks_prefix` rule; reply order (DD6). It starts only after the first live check passes. The wire check marks the findings leg 2 fixes as expected failures. Existing tests that patch `client.messages` with 5.x model ids may need the beta client. It frees stuck chats on its own, but until leg 2, each found tool and most reopens would cost one failed request and the earlier reasoning. So both legs ship together unless the operator wants relief sooner; shipping it alone needs a short live recovery check.
- [x] `one-start-per-chat` - The `appends_changes` rule and its fallback (DD1); the record, `adopt_history`, tool changes, and new records after edits (DD2, DD3, DD4, DD9).
- [x] `updates-and-live-check` - Date and notes updates, a deleted note, the connector sender name, the notes "pending" mark, the resync rebuild (DD3, DD4, DD7, DD9), and the second live check (DD10). Split from the leg above at its design review: the same scope, with a gate in between.
- [ ] `hat-and-alignment` - **Skipped by the operator (2026-12-26).** Was: guided HAT in a scratch instance: search for a tool mid-chat, restart and reopen, edit an agent's instructions, turn a tool off, and reopen a stuck chat.

---

## Post-Flight

### Verification
| Criterion | How it is checked |
|---|---|
| Tool search | Wire check over a multi-step tool search; live check with no recovery warning |
| Reopening | Wire check across save, a new process, a later date, a changed note, and an MCP server that is down and comes back, for web and connector chats; live check with no recovery warning |
| Edits still apply | Unit tests: after each kind of edit, the next request has the new text or tool list and not the old one. They include a tool turned off after being found, a note deleted after an update, Rich visuals and notes switched off, GleepGlorp's web access switched off, and an agent changing its own instructions. The live check asks for the new date and note |
| Stuck chats recover | A stored chat with changed tools and no record gets a reply, offline and live, and its next ordinary request succeeds first time |
| Other providers and older models unchanged | Request bodies compared before and after for OpenAI, Ollama, OpenRouter, Sonnet 5 and Haiku 4.5, including a chat moved there from a supported model |

Each leg closes with `make gate`. No behavior test is planned: nothing changes on screen, and the property lives in the request, which the wire and live checks read directly.
