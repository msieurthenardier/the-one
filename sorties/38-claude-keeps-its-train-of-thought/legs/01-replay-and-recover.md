# Leg: replay-and-recover

**Status**: completed
**Sortie**: [Claude keeps its train of thought](../flight.md)

## Objective
A Claude chat that hits "The block is bound to a different conversation" recovers by itself on the same request, replies go back in the order Claude wrote them, and a test helper that enforces the API's rule exists for both legs.

## Context
- Design decisions: DD5 (recovery), DD6 (reply order), DD8 (beta requests, plan header, doctor), the `checks_prefix` half of DD1/DD5. The per-chat record, tool changes and `appends_changes` belong to leg 2; build nothing for them here.
- Both legs ship together. Until leg 2, a found tool or a reopen still causes a mismatch, which this leg turns into one failed request, a warning and lost reasoning.
- Facts from the first live check (flight log): the error text below; recovery works at an open tool call and after a finished turn; an earlier reply sent as a plain string or as a one-item text list is the same to the API.
- From the docs: `cache_control` markers, key order and other parameters are not compared. The check applies only to blocks written by a model that runs it. A block needs the same previous block as when it was written, so leaving out all earlier thinking is valid and leaving out one in the middle is not. Sending `block_binding` with thinking off is a 400.

Error text:
```
messages.1.content.0: Invalid `signature` in `thinking` block. The block is bound to a different conversation. Remove the block, or set `thinking.block_binding.prefix_mismatch_behavior` to "drop_block". The `tools` list differs from the one this block was created with.
```

## Acceptance Criteria
- [ ] **The rule, as a test double.** A helper under `tests/` acts as the API at the transport: it signs each thinking block it returns and remembers what it was made with. A request that breaks the rule gets a 400 carrying the error text above. The rule has two parts:
  - *Content:* the system prompt, tools, earlier messages and earlier content of the same reply are the same, compared with all thinking blocks removed and any message that leaves empty dropped. `cache_control` is ignored, and a string equals a one-item text list.
  - *Thinking:* the blocks sent are one unbroken run. Each one except the first follows the block it was made after. The first may have had older blocks left out, and newer ones may be left out too.

  It scripts replies of thinking, text and tool calls, streamed or not, answers `/v1/models/{id}`, and has its own tests, one per way to break the rule and one per allowed omission.
- [ ] **Findings shown.** Using the helper with recovery's warning counted as a failure, there is one test for each of findings 1 to 6, driven through the real code path named in the finding. Each was run and seen to fail before its fix. Finding 5 passes at the end of this leg; 1, 2, 3, 4 and 6 are `xfail(strict=True, raises=AssertionError)` with a reason naming leg 2, and assert on the mismatch itself (the helper's record), so a setup error cannot pass as the expected failure. This leg authorizes those marks and no others.
- [ ] **Recovery.** On any Claude model, for `stream` and `complete`, that 400 marks every earlier assistant message with thinking `thinking_withheld`, logs one WARNING with the provider, model and number of messages marked (no content, no error body), and sends the request again once. Tested at an open tool call and after a finished turn.
- [ ] The recovered chat, saved and loaded through the codec, sends its next ordinary request with no 400, and thinking written after the recovery is sent back.
- [ ] A retry that fails or is cancelled leaves the marks on the `Message` objects, which the web paths then save. (A failed connector turn is not saved at all, as today, so its next message recovers again.) A second such 400 on the retry is raised, not looped. Nothing is retried once a chunk was yielded.
- [ ] Other strips already applied to the request (thinking unsupported, cache markers, images, an unknown argument) survive the rebuild, and still work after a recovery.
- [ ] The transcript and session events still show withheld thinking.
- [ ] **Models that run the check** (`checks_prefix`: Opus, Sonnet, Haiku ≥ 5.5; Fable, Mythos ≥ 5.1; unparsable ids false) send `block_binding: {"prefix_mismatch_behavior": "error"}` and the beta `thinking-binding-controls-2026-08-01` when `thinking` is sent, through `client.beta.messages`. Without `thinking` they send neither.
- [ ] If the endpoint refuses the beta or the field, the provider drops both, remembers it for that provider and model until the process ends, logs it, and retries. Recovery still works afterwards. The model is not marked unable to think.
- [ ] **Plan sign-in** (both plan providers): the request's `anthropic-beta` header holds `oauth-2025-04-20` and the binding beta. Checked on the wire, after a token refresh too.
- [ ] **Reply order.** A reply such as thinking, text, thinking, tool call is stored with `block_order` and sent back exactly in that order by a `checks_prefix` model, after a save and load. A `block_order` that does not match the content falls back to today's order.
- [ ] **Others unchanged.** Request bodies and headers for Opus 5, Sonnet 5, Haiku 4.5, OpenAI, Ollama and OpenRouter are the same as before this leg for the same history, including one that holds `block_order`. OpenAI, Ollama and OpenRouter also ignore `thinking_withheld`. Every Claude model honours it, since recovery applies to all of them; it is only ever set after the 400. Messages without the new fields encode to the same JSON as before.
- [ ] `the-one doctor` also exercises a `checks_prefix` model with thinking on, for `complete` and `stream`, with a signed thinking block in the reply.
- [ ] `the_one/agents.md` describes recovery, the mark, `block_order`, `checks_prefix` and the beta helper. CLAUDE.md is not grown.
- [ ] `make gate` passes.

## Implementation Guidance
- **Order of the 400 checks.** The mismatch text itself contains `thinking.block_binding.prefix_mismatch_behavior`, so test for "bound to a different conversation" first, then the beta or field refusal (`thinking-binding-controls` or `block_binding` in the text), then the existing "thinking … not supported" rule. That last strip must also drop the binding beta. Choose `client.beta.messages` or `client.messages` from the betas on each attempt.
- **Strips across a rebuild.** Thinking and cache strips are remembered already. The image strip and the unknown-argument strip change only the built request, so the attempt loop must record and reapply them. Keep `had_images` from the first build, so images are still marked withheld on success.
- **Findings tests.** Use a model that both legs cover, such as `claude-sonnet-5-6`. For finding 1 set `THE_ONE_TOOL_EXPOSURE_FRACTION=0`, or every tool is sent up front. For finding 6, `dispatch_inbound` swallows exceptions, so assert on the helper's record and the warning.
- **Set the marks before the retry,** on the `Message` objects the provider was given (they are the agent's own). Then rebuild the messages with the same converter a later request uses. Do not patch the built request: a stripped list and a rebuilt string would differ between the retry and the next request.
- **Which messages.** All assistant messages in the request that have thinking, including those of the turn in progress. If none is unmarked, there is nothing to recover: raise.
- **A withheld message** is converted as if it had no thinking. `_image_wire.drop_earlier_thinking` pairs messages with API messages one to one, so keep that pairing.
- **`block_order`:** set it in `message_from_sdk`, after unfinished blocks are dropped, only when the reply has thinking and either a non-thinking part comes before a thinking part or there is more than one text part. Content before a thinking block in the same reply is what the API checks. Use it only when that message's thinking is being sent on a `checks_prefix` model; every other case keeps today's order, which is what "older models behave as now" needs. Skip an empty text part: the API rejects empty text blocks.
- **Fields:** `thinking_withheld` and `block_order` on `Message`, emitted only when set, decoded defensively (a wrong type counts as absent).
- **SDK:** a request-level `anthropic-beta` header replaces the client default, so the plan provider must add its own value to the list. Requests that need no beta stay on `client.messages`.
- **Module sizes:** `anthropic_provider.py` is at 736 of 800 lines and `base.py` at 755. Put the model rule and request-shape helpers in `the_one/llm/_anthropic_append.py`.
- No existing test should need moving to the beta client (checked in the design review). If one does, change it only for that reason and list it in the flight log.
- No live calls in this leg. The API key and the plan token are not used.

## Citation Audit
Checked against `98e6c2a5`:
- `the_one/llm/anthropic_provider.py::_build_kwargs` - one converter for both paths; the thinking key is set in one place - verified
- `the_one/llm/anthropic_provider.py::complete`, `stream` - loop on `_strip_for_bad_request`; `stream` stops retrying once `yielded_any` - verified
- `the_one/llm/anthropic_provider.py::_to_api_message` - list content only with tool calls or active thinking, else a string - verified
- `the_one/llm/_stop_reason.py::message_from_sdk` - the one builder of a reply for both paths; reads `.type`, `.text`, `.thinking`, `.signature`, `.data`, so beta reply objects fit - verified offline with a mock transport, streamed too
- `the_one/llm/anthropic_plan_provider.py::_build_client` - sets the OAuth beta as a client default header; both plan providers inherit it - verified
- `the_one/db/codec.py::message_to_dict`, `message_from_dict` - whitelist of keys, optional ones emitted only when set - verified
- `the_one/agent/_governor.py` - shortens a tool result before it is stored, never history - verified
- `the_one/llm/_sdk_probe.py::_exercise_all` - Anthropic only with `claude-haiku-4-5` - verified
- `tests/_sdk_wire.py::capture_sdk_requests` - patches the transport under the real SDK client; a base for the helper - verified

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
