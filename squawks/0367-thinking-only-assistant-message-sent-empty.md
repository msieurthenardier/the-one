# Squawk 0367: A thinking-only assistant message may be sent empty when thinking is off

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-15
**Completed**: 2026-12-17

## Report
When a Claude request is built with thinking inactive, a stored assistant message that has thinking blocks but no text and no tool calls is projected to `{"role": "assistant", "content": ""}`. The API is expected to reject an empty assistant message that is not the last one (a 400), which would end the turn with an agent error.

The shape predates sortie 17, but sortie 17 makes it easier to reach: a chat that holds such a message, whose agent then runs on a model that cannot think, now takes the thinking-off build on the first attempt, with no retry. Sortie 17's retry strip already drops an assistant message whose content became empty; the first-attempt build does not.

Not reproduced. The API's rejection is the sortie 17 debrief Developer's recollection of the API rule, not a verified fact; the first step is to confirm it.

Reproduce (expected): seed a chat whose history has an assistant message with thinking only (no text, no tool calls), run its agent on a model that cannot think (for example Haiku 4.5) or with the provider's Extended thinking switch off, and send a message. Inspect the built request for an assistant message with empty content.

Expected: such a message is left out of the request, the same way the strip leaves it out.

## Evidence
- `the_one/llm/anthropic_provider.py::AnthropicProvider._to_api_message` — the content-list branch needs `msg.tool_calls or (thinking_active and msg.thinking)`; otherwise the message falls through to `{"role": msg.role.value, "content": projected}`, an empty string for a text-less message.
- `the_one/llm/anthropic_provider.py::_strip_thinking_blocks` — drops an emptied assistant message, for list content only (the retry path).
- `tests/test_anthropic_thinking_model.py::test_thinking_only_assistant_message_is_dropped` — pins the strip's behaviour; there is no test of the first-attempt build.
- `sorties/17-thinking-follows-the-model/flight-debrief.md`, "Technical" and recommendation 3.

## Corrective Action
Sortie 30 leg 1 (`stop-reasons-and-limits`) adds one "empty assistant" rule and applies it in the three places that build an Anthropic request:
- `_image_wire.is_empty_assistant_api(api_message)`: an assistant API message whose content is `""`, `[]` or only `thinking` / `redacted_thinking` blocks.
- First attempt: a post-pass in `AnthropicProvider._build_kwargs`, after `_image_wire.drop_earlier_thinking` (which zips the source and API messages one for one) and on every request, whether or not thinking is on, leaves such a message out. It is not merged into its neighbour.
- Retry: `_strip_thinking_blocks` uses the same test (it now also drops a message that was already empty, not only one the strip emptied).
- Image path: `drop_earlier_thinking` uses the same test, and `unclosed_after_images` skips trailing messages that build empty (a `Message`-level twin), so a left-out cut-off reply between a tool image and `continue` keeps thinking off as sortie 29 DD6 requires.
The OpenAI-format `{"role": "assistant", "content": ""}` is unchanged (not verified to be rejected; follow-up candidate).

## Verification
`tests/test_empty_assistant.py`: the predicate for all three empty shapes and its negatives; the squawk's own case (thinking off, a stored thinking-only reply, no `{"role": "assistant", "content": ""}` sent); the same with thinking on; a normal history builds a request equal to a pinned expected dict; the current user message is never removed; the retry strip; `drop_earlier_thinking`; `unclosed_after_images` and the thinking-off request for the sequence tool image, thinking-only cut-off reply, `continue`. The API's rejection of an empty assistant message was not verified live (no credential); the fix leaves the message out whether or not the API would have rejected it.

## Sign-Off
**Reviewer**: the sortie 30 flight Reviewer (Sonnet), an independent review of the whole flight diff, including the empty-assistant rule's post-pass, the retry strip, `drop_earlier_thinking` and `unclosed_after_images`
**Verdict**: confirmed (no blocking issues)
**Commit**: the `sortie/30` commit on branch `sortie/30-replies-that-run-out-of-room` (closed by sortie 30, "Replies that run out of room", DD4)
