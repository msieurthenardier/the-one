# Squawk 0513: The OpenAI provider sends the deprecated `max_tokens` key

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-17
**Completed**: —

## Report
The OpenAI provider sends `max_tokens` on every chat completion. The OpenAI SDK documents that key as deprecated in favour of `max_completion_tokens` and "not compatible with o-series models". So a request to an o-series model through the official OpenAI endpoint may be refused. This is pre-existing: the key dates from flight 04, `474b2e21`.

Sortie 30 now sends a larger, per-model value through the same key, which makes the path more visible. Found in the sortie 30 debrief.

## Evidence
- `the_one/llm/openai_provider.py:200` and `:283`: `"max_tokens": max_tokens,`. These are in the complete and stream request builders.
- The installed `openai` SDK 2.32.0, `openai/types/chat/completion_create_params.py`, `max_tokens` docstring: "This value is now deprecated in favor of `max_completion_tokens`, and is not compatible with o-series models."
- OpenRouter shares these request builders: `the_one/llm/openrouter_provider.py:61` `class OpenRouterProvider(OpenAIProvider)`. OpenRouter documents `max_tokens`, so the change belongs to the official OpenAI provider only. The `openai-compatible` type runs on the Ollama provider class (`the_one/llm/ollama_provider.py:188`) and is unaffected.
- **Scope gate:** if the fix needs a per-endpoint key choice beyond "official OpenAI uses `max_completion_tokens`", it exceeds a squawk and escalates.

## Corrective Action
*(written at completion)*

## Verification
- A unit test where the official OpenAI provider's request carries `max_completion_tokens` and no `max_tokens`.
- A unit test where OpenRouter's request still carries `max_tokens`.
- One real o-series request on a dev instance, if the operator provides a key.

## Sign-Off
*(written at completion)*
