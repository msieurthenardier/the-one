# Leg: stop-reasons-and-limits

**Status**: completed
**Flight**: [Replies that run out of room](../flight.md)

## Objective
Every Anthropic, OpenAI and OpenRouter reply carries a normalized stop reason on its assistant `Message`. The reason is stored and logged, and a truncated trailing tool call is never kept. Requests send each model's own output limit, sized safely, in place of a fixed 16,384. A stored reply with no text and no tool calls is left out of later Anthropic requests, which closes squawk 0367.

## Context
- Flight design decisions this leg implements: DD1 (the field and its codec pair), DD2 (normalization, `message_from_sdk`, the drop rule), DD3 (the WARNING), DD4 (the empty-assistant rule, `unclosed_after_images`), DD7 (signatures, the lookup, the catalog `output` section), DD8 (the non-streaming clamp). Read those DDs in `../flight.md`; this leg does not repeat their rationale.
- Leg 2 (`the-cut-off-notice`) builds every user-facing surface on this leg's `Message.stop_reason` and `cut_off_reason`. This leg changes nothing a user sees except the raised limit and the log lines.
- `the_one/agent/core.py` is frozen and must not change. Each provider sets the field on the Message it builds for `final_chunk.message`; `core.py` appends and yields that Message as is.
- Flight Director calls made at leg design (recorded in the flight log):
  - **The per-request clamp also covers the direct OpenAI provider.** OpenAI's chat API also refuses a request whose prompt plus `max_tokens` is larger than the context window. The catalog's full limit (gpt-5 class: 128,000 of a 400,000 window) would then break long chats, as on OpenRouter. The clamp only lowers a limit to what fits.
  - **Clamp values.** `estimated prompt = ceil(text bytes / bytes_per_token × 1.15) + 2_000 per image`. Text bytes are the JSON bytes of the api messages plus the tool schemas, with every image payload (an `image_url` data URI or URL) removed first. Each image counts a flat 2,000 tokens instead, so a base64 image is never counted as text (leg design review). `sent = max(1_024, min(limit, context_window − estimated prompt − 1_024))`. The clamp applies only when `context_window_known` is true; otherwise the limit is sent unclamped.
  - **Anthropic is not clamped to the context window.** The Context windows doc says Claude 4.5 and newer accept a prompt plus `max_tokens` over the window. Older models are held at 16,384 or lower by the older-model rule. If a future 4.5-or-newer model turns out to reject it, that is a follow-up.
  - **An `OpenAIProvider` pointed at another `base_url`** (a proxy) uses the `openai` catalog by model id, as its context-window lookup already does. That is unchanged scope.
  - **OpenRouter listing bound.** The single combined fetch (context length plus output limit) is bounded at 10 s rather than 5 s. Today it has 30 s. The listing is large, and a too-short bound would also lose the context window, which this fetch already resolves.
  - **Docs ride with the leg.** `the_one/agents.md` gains this leg's contracts here, not in leg 2.

## Inputs
- Branch `sortie/30-replies-that-run-out-of-room` from `main` at `7455d6c2`; nothing implemented yet.
- Installed SDKs: `anthropic` 0.96.0 and the project's `openai` version (`.venv`).
- `the_one/llm/data/model_catalog.json` has `generated_at`, `providers` and `source`, and no `output` section. Its Anthropic models include `claude-fable-5` and `claude-fable-5-1`, but not `claude-fable-5-2`.

## Outputs
- `the_one/llm/base.py`: `Message.stop_reason`, `Message.assistant(..., stop_reason=None)`, and `max_tokens: int | None = None` in the abstract `complete` and `stream`.
- New `the_one/llm/_stop_reason.py`: normalization, `cut_off_reason`, the WARNING, the drop rule and `message_from_sdk`.
- New `the_one/llm/output_limits.py` (name per the flight's acceptable variations): the lookup, its caches, the older-model rule, the INFO line and the clamp helper.
- Provider changes in `anthropic_provider.py`, `anthropic_plan_provider.py`, `openai_provider.py`, `openrouter_provider.py`, `openrouter_api.py` and `mock.py`. `ollama_provider.py` is unchanged.
- `the_one/llm/_image_wire.py` and `anthropic_provider.py::_strip_thinking_blocks` share one "empty assistant" test.
- `the_one/db/codec.py`: the `stop_reason` pair.
- `the_one/llm/model_catalog.py` and `scripts/refresh_model_catalog.py`: the `output` section. The seed gains `output` only.
- Tests: new unit test files and updates to the pinned parity tests.
- `the_one/agents.md`: this leg's contracts.
- `squawks/0367-…md`: the corrective action and verification are written. Its status stays `open`; the Flight Director completes it at the flight commit.

## Acceptance Criteria
- [ ] **AC1, the field.** `Message.stop_reason: str | None = None` exists, and `Message.assistant` takes it as a keyword. `codec.message_to_dict` emits `"stop_reason"` only when it is non-None, and `message_from_dict` reads it back. Every existing legacy-row byte-identity test passes unchanged. A new test round-trips `"max_tokens"` and `"context_window"`.
- [ ] **AC2, normalization and the WARNING.**
  - Anthropic `"max_tokens"` becomes `"max_tokens"`, `"model_context_window_exceeded"` becomes `"context_window"`, and anything else (including a missing attribute) becomes `None`.
  - OpenAI and OpenRouter `finish_reason` `"length"` becomes `"max_tokens"`, and anything else becomes `None`. In streaming, the value is the last non-None `finish_reason` on a choices-bearing chunk.
  - Exactly one WARNING is logged per cut-off reply. It names the provider, the model, the raw reason and the output tokens. No WARNING is logged for any other reply.
  - `cut_off_reason(msg)` returns the reason only for an assistant message with no tool calls, and `None` otherwise.
- [ ] **AC3, one builder for Anthropic.** `AnthropicProvider.complete()` and `_stream_inner` both build their Message through `_stop_reason.message_from_sdk(...)`, and the two block loops are gone. `_stream_inner`'s final `StreamChunk` takes its `tool_calls` and `usage` from the returned Message, never from locals, so a dropped call cannot ride the chunk. The plan providers inherit this unchanged.
- [ ] **AC4, the drop rule.** On a cut-off, and only then:
  1. If the last content block is a tool call, it is removed.
  2. Everything after the last remaining tool call is then removed.
  3. If no tool call remains, everything is kept.

  The reason: a block the model did not finish (a partial tool call's arguments, or a thinking block's missing signature) must never be replayed or run. The worked outcomes, each a test:
  - `[text, tool_use-partial]` becomes `[text]`.
  - `[thinking, A, thinking-partial]` becomes `[thinking, A]`.
  - `[thinking, A, B-partial]` becomes `[thinking, A]`.
  - `[tool_use A, text]` becomes `[tool_use A]`.
  - `[thinking]` stays as is.
  - `[thinking, text-partial]` stays as is.

  Keep the rule as one pure function over a plain block list, so the tests need no SDK stubs. Tests cover four paths:
  - Anthropic non-streaming, through the cases above.
  - Anthropic streaming, through the same builder.
  - OpenAI streaming (the highest index is dropped).
  - OpenAI non-streaming: a truncated last call whose arguments are invalid JSON does not raise, because `finish_reason` is read and the call dropped before any `json.loads`. The test patches `json.loads` to fail on the dropped call's text.
  - Also tested: `message_from_sdk` on the tests' `_StubResponse`, which has no `stop_reason` attribute, returns `stop_reason=None` and the same Message as today.
- [ ] **AC5, the mock.** A mock response dict accepts `"stop_reason"` (`"max_tokens"` or `"context_window"`) and `"output_tokens"`. Both reach the Message in `complete()` and in the `stream_chunks` path of `stream()`. `output_tokens` overrides the word count, and the mock logs the same WARNING through `_stop_reason`, exactly once per reply. On the default path, `stream()` calls `complete()`, so a test shows it does not log twice.
- [ ] **AC6, the empty-assistant rule (closes 0367).** One predicate decides when an assistant API message is empty: its content is an empty string, an empty list, or a list holding only `thinking` and `redacted_thinking` blocks. A direct unit test covers all three shapes, and a negative case. Such a message is left out:
  - on the first attempt, by a post-pass in `_build_kwargs` that runs after `drop_earlier_thinking` on every request, whether or not `had_thinking` is set;
  - on the retry, by `_strip_thinking_blocks`;
  - on the image path, by `drop_earlier_thinking`.

  The tests cover four cases:
  - 0367's case, with thinking off and a stored thinking-only reply. No `{"role": "assistant", "content": ""}` is sent.
  - The same with thinking on. No thinking-only assistant entry is sent.
  - A normal history with nothing empty. The built `kwargs` are byte-identical to the build before this change (compare against a pinned expected dict, not against the same code path).
  - `unclosed_after_images` skips a trailing assistant message the predicate leaves out. The sequence is a tool result with images, a thinking-only cut-off reply, then the user's `continue`: thinking is off for that request, as sortie 29 DD6 requires.
- [ ] **AC7, signature defaults.**
  - Every `max_tokens: int = 16384` default in `base.py`, `anthropic_provider.py`, `anthropic_plan_provider.py`, `openai_provider.py` and `mock.py` becomes `max_tokens: int | None = None`, and the plan providers pass the caller's value through.
  - `ollama_provider.py` keeps 16,384.
  - `tests/test_anthropic_provider.py::test_plan_wrappers_keep_parent_signature` also compares each parameter's default.
  - An explicit caller value is always sent unchanged and causes no lookup.
- [ ] **AC8, the lookup.** With `max_tokens=None`, the provider resolves its limit inside `complete()` and `stream()`, after `_before_request()` and after `_resolve_max_context_tokens_if_needed()`, never in the swallow-all context-window hook. The sources are:
  - **Anthropic, API key and plan.** The older-model rule runs first, from the id alone, with no network call. Ids `_MODEL_VERSION_RE` parses below (4, 5), and legacy `claude-<digit>` ids, resolve to `min(16_384, catalog output limit)`, or 16,384 when the catalog has none. Every other id tries the live listing (`asyncio.wait_for(self.client.models.retrieve(self.model), 5)` on the provider's own client, never a `with_options` copy), then the catalog, then 16,384. An unparseable id that is not legacy trusts the listing.
  - **OpenAI.** The catalog, then 16,384, then the clamp (AC10).
  - **OpenRouter.** The listed `top_provider.max_completion_tokens`, else 16,384, then the clamp (AC10). `OpenRouterProvider` overrides the resolve step: it never reads the `openai` catalog, and a test shows that a catalog hit for the same id is ignored.
  - **The live value.** Read `getattr(info, "max_tokens", None)`, because older SDKs in the pinned range lack the field. A missing value is "unknown".
  - **Caches.**
    - Results, including failures, are cached per process.
    - A failure expires after a TTL (10 minutes), so there is no network call inside the TTL.
    - The cache key is `(provider type, base URL, credential fingerprint, model)` for API-key providers.
    - For the plan providers the key is `(provider type, provider_config_id, model)`. A plan-token provider without `provider_config_id` falls back to the token's fingerprint.
    - Fingerprints are hashes, never the secret. Read `getattr(self.client, "api_key", None)` and `str(getattr(self.client, "base_url", ""))`, so a fake client cannot raise while the key is built.
    - There is no single-flight: two concurrent first requests may both call the listing. This is accepted.
  - **Logging.** One INFO line per process per `(provider type, model, value, source)`, with source one of `live listing`, `catalog`, `default` or `older model`.
  - **Tests.**
    - Each source and its fallback.
    - The older-model rule, with no `retrieve` call for `claude-3-5-haiku-20241022` (8,192 from the catalog) or `claude-opus-4-1` (16,384).
    - A plan provider whose `_before_request` sets the token before `retrieve` is awaited.
    - A hanging `retrieve` that falls back within its bound. Patch the bound short; do not sleep 5 s.
    - A cached failure that makes no second call inside the TTL.
    - The INFO line once.
    - A `claude-fable-5-2` provider: 128,000 from the stubbed listing, and 128,000 from the catalog when the listing fails.
- [ ] **AC9, offline tests.** An autouse fixture in `tests/conftest.py` clears the lookup caches before and after each test. It also replaces the new Anthropic live-listing seam with a stub that reports "unknown", so this leg's lookup never reaches the network from a unit test. The OpenRouter `list_models` path is pre-existing and is not covered by this fixture. This leg adds no new unstubbed OpenRouter call: its tests stub `list_models` or the entry helper. Tests that exercise the live path patch the seam explicitly. Existing provider tests that build `AnthropicProvider(model="claude-test")` and call `complete()` with no `max_tokens` still pass, now sending 16,384 by default.
- [ ] **AC10, the OpenAI-format clamp.**
  - `OpenAIProvider` sends `max(1_024, min(limit, context_window − estimated prompt − 1_024))`. The estimated prompt is `ceil(text bytes / bytes_per_token × 1.15) + 2_000 per image`. Text bytes are the JSON bytes of the api messages plus the tool schemas, with image payloads removed (Context). The clamp applies only when `context_window_known` is true, and OpenRouter inherits it.
  - OpenRouter reads `top_provider.max_completion_tokens` from the same `list_models` entry, in the same pass that resolves `context_length` (`_resolve_max_context_tokens`). That is one fetch, bounded at 10 s by `asyncio.wait_for`.
  - Tests:
    - A model listing 450,000 of 500,000 with a 100,000-token prompt sends at most `500,000 − estimate − 1,024`.
    - The same model with a short prompt sends 450,000.
    - A model with no listed limit sends 16,384 under the clamp.
    - An unknown context window sends the limit unclamped.
    - A request carrying a 1 MB base64 image data URI on a 500,000-window model is estimated at its text plus 2,000. It is not clamped to the floor.
    - A hanging listing falls back within the bound. Patch the bound short.
- [ ] **AC11, the non-streaming clamp.**
  - `AnthropicProvider.complete()` with no caller `max_tokens` sends `min(resolved, 21_333, MODEL_NONSTREAMING_TOKENS.get(model, ∞))`. The SDK map is read as `try: from anthropic._constants import MODEL_NONSTREAMING_TOKENS` / `except ImportError: {}`.
  - An explicit caller value passes through unchanged, and `stream()` is unaffected.
  - The test runs the SDK's own check on a real `AsyncAnthropic` client with the default timeout and a stubbed HTTP transport. A 128,000 limit sends 21,333 with no `ValueError`. Negative control: 21,334 raises `ValueError` on the same client. `claude-opus-4-1-20250805` sends 8,192.
- [ ] **AC12, the catalog `output` section.**
  - `model_catalog.output_limit_for(provider, model)` checks for an exact match first, then the longest prefix, and returns `None` on a miss or a load failure.
  - `refresh_catalog_cache` writes `"output"` from models.dev `limit.output`. The seed floor works as it does for context: a seed output pair is kept only when upstream lacks that model, and a fetched value always wins, even when it is smaller. A test shows a lowered upstream value replacing a higher seed value. The zero-model guard checks `providers` only: a fetch with providers and no output still writes.
  - A cache without `output` reads the seed's `output` through a separately memoized seed load. `_reset_for_tests` can inject or blank the seed's output.
  - `scripts/refresh_model_catalog.py --output-only` rewrites only the `output` section.
  - The regenerated seed's `providers`, `generated_at` and `source` are byte-identical to `main`; `git diff` shows only the added `output` section.
  - `output_limit_for("anthropic", "claude-fable-5-2") == 128000`. Record in the flight log whether that came from an exact `claude-fable-5-2` entry or from the `claude-fable-5` prefix.
- [ ] **AC13, docs and squawk.**
  - `the_one/agents.md` documents `Message.stop_reason` and `cut_off_reason`, the empty-assistant rule, and the output-limit lookup: its sources, caches, the clamp and the non-streaming clamp.
  - Squawk 0367's Corrective Action and Verification are written.
- [ ] **AC14, the gate.**
  - `ruff check` and `ruff format --check` pass.
  - `tests/test_python_module_size.py` passes, with no ceiling raised. If one must be, state why.
  - `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes, and its query and the `capped:` / `left out:` lines are in the flight log.

## Verification Steps
- AC1-AC12: the named unit tests. Run them with `PYTHON=.venv/bin/python bash scripts/run-tests.sh <files> -x --timeout 30` while iterating, then `make test-unit` once.
- AC4 and AC11 negative controls: for each new drop-rule test and for the 21,334 control, report whether it was falsified. Falsify by removing the fix with an edit, running the test and seeing it fail, then putting the fix back with an edit.
- AC12 seed: `git diff main -- the_one/llm/data/model_catalog.json` shows an added `"output"` key and no other change.
- AC14: run the gate in the background and wait for its completion notification. Copy the query and the selector lines into the flight log.

## Implementation Guidance

1. **The field and the codec** (`base.py`, `codec.py`).
   - Add `stop_reason: str | None = None` to `Message`, with a short comment. Place it beside the other emit-when-non-none fields and follow that convention.
   - Add the keyword to `Message.assistant`.
   - Add the codec pair next to `visibility`.
   - `base.py` is at 742 lines; keep the additions small.

2. **`the_one/llm/_stop_reason.py`.**
   - `normalize_anthropic(raw) -> str | None` and `normalize_openai(raw) -> str | None`.
   - `cut_off_reason(msg) -> str | None`.
   - `log_cut_off(provider_name, model, raw, normalized, output_tokens)` logs the WARNING (DD3 wording).
   - `message_from_sdk(final, *, provider_name, model) -> Message`:
     - Read `getattr(final, "stop_reason", None)`. The tests' `_StubResponse` has no such attribute.
     - Walk `final.content` once, in order. When the reply is a cut-off, cut the block list after the last `tool_use` block that is not the final block, or at the start of a trailing `tool_use`. In short: drop a trailing tool call and everything after the last kept tool call. Then build the text, tool calls, thinking blocks and usage as today's loops do.
     - Log the WARNING when it is a cut-off, and return `Message.assistant(..., stop_reason=...)`.
     - Move `_usage_from_sdk` into `_stop_reason.py` and re-export it from `anthropic_provider.py`, so tests that import it from there keep working (`canonical-import + convenience-re-export`).
     - In `_stream_inner`, build the final `StreamChunk` from the returned Message's `tool_calls` and `usage` (AC3).
     - In the leg's flight-log entry, record whether a thinking block cut at `max_tokens` carries a signature. Read `anthropic/lib/streaming/_messages.py` around `signature_delta`. The rule holds either way.

3. **OpenAI paths** (`openai_provider.py`).
   - In `_complete_once`, read `choice.finish_reason` first.
   - On a cut-off with tool calls, drop the last call by its list position before parsing. Then parse the rest as today, build the Message with `stop_reason`, and log through `_stop_reason`.
   - In `_stream_once`, track the last non-None `chunk.choices[0].finish_reason`. On a cut-off, drop the last entry of `acc.finalize_tool_calls()`; it is sorted by index.

4. **Mock** (`mock.py`).
   - Read `response.get("stop_reason")` and `response.get("output_tokens")` at both construction sites.
   - Log through `_stop_reason` when the reason is set.
   - Update the class docstring.

5. **The empty-assistant rule.**
   - Put one predicate, for example `is_empty_assistant_api(api_msg) -> bool`, in `_image_wire.py` beside `_THINKING_TYPES`, or in `_stop_reason.py`. `_strip_thinking_blocks` and `drop_earlier_thinking` both call it.
   - In `_build_kwargs`, after the `if had_thinking:` block, run a post-pass that filters `api_messages` with it.
   - In `unclosed_after_images`, skip trailing non-system assistant messages before `cut` that would build empty. Use a `Message`-level twin of the predicate: no text, no tool calls (thinking either way). Then look at what precedes them.
   - Keep `_to_api_message` returning one dict per message, because `drop_earlier_thinking` zips them one for one.
   - `anthropic_provider.py` is at 764 of 800. `message_from_sdk` takes out about 50 lines, so the net change should leave it lower. Check with `wc -l`.

6. **The lookup** (`output_limits.py`).
   - Keep the module free of provider imports. Providers call it with plain values, for example:
     - `await anthropic_limit(provider_type, cache_key, model, fetch=<coroutine factory>)`
     - `openai_limit(model)`
     - `openrouter_limit(listed)`
   - The live-listing seam the autouse fixture replaces is one module-level function, for example `output_limits._fetch_live`. It takes the coroutine factory and the bound, and returns `int | None`.
   - Add a resolve step in `AnthropicProvider` and `OpenAIProvider`, for example `async def _resolve_output_limit(self) -> int`. Call it from `complete()` and `stream()` only when `max_tokens is None`.
   - Any per-instance state goes in `LLMProvider._init_provider_state`, which keeps `tests/test_openrouter_provider.py::TestInstanceAttributeParity` green.
   - The plan providers inherit the resolve step. Their `_before_request` already runs first.
   - The cache key needs a credential fingerprint for the API-key provider (`self.client.api_key`). Reuse the style of `openrouter_api._cache_key` (a sha256 prefix). Never log or store the key itself.

7. **OpenRouter** (`openrouter_api.py`, `openrouter_provider.py`).
   - Add a helper that returns the listing entry for the model, or both `context_length` and `top_provider.max_completion_tokens`, in one `list_models` pass.
   - Use it in `OpenRouterProvider._resolve_max_context_tokens` under `asyncio.wait_for(..., 10)`, and store the listed output limit on the instance. Declare that attribute in `_init_provider_state`.
   - Override the resolve step in `OpenRouterProvider`: return the stored listed limit, else 16,384. The clamp in step 8 then applies.
   - The scripted OpenRouter fixture pre-flips `_max_context_tokens_resolved` (`tests/fixtures/scripted_transport.py`). Its listed limit therefore stays `None` and its context window unknown, so it sends 16,384 unclamped. Keep those tests green.
   - `get_model_context_length` keeps its callers, or becomes a thin wrapper.

8. **The clamp** (`openai_provider.py`).
   - Add one method, for example `_fit_max_tokens(limit, api_messages, tools_payload) -> int`. Call it in `_complete_once` and `_stream_once` where the request body is built, only when the caller passed no `max_tokens`.
   - The value has to reach `_complete_once` and `_stream_once` through their `partial(...)` arguments. Pass the resolved limit plus a flag saying the caller passed none, so the clamp knows when to apply. The `_image_wire` wrappers re-invoke the callable with `{}` images on their retry, so the estimate is recomputed without the images; that is correct. Keep their signatures intact.
   - The estimator drops image payloads before measuring the text: `image_url` parts in user content, including the extra tool-image user message `_image_wire.image_user_message` builds. Each image adds 2,000 tokens.

9. **Signatures.**
   - Change every listed default.
   - In `anthropic_plan_provider.py`, keep passing `max_tokens` through.
   - Extend the parity test to compare `param.default`.
   - Fakes under `tests/` that declare `max_tokens: int = 16384` are test doubles. Leave them unless a test needs otherwise.

10. **Non-streaming clamp** (`AnthropicProvider.complete`).
    - After resolving, when the caller passed `None`, apply the `min(...)` with the guarded import.
    - For the test, build a real `anthropic.AsyncAnthropic(api_key="sk-test", http_client=httpx.AsyncClient(transport=httpx.MockTransport(...)))`. The transport returns a minimal valid Messages response, so the SDK's own `_calculate_nonstreaming_timeout` check runs.

11. **The catalog.**
    - Add `project_raw_output(raw)`, mirroring `project_raw`, and the `output` read path.
    - Change `_load_seed` to a memoized form, keeping `_load_catalog`'s contract.
    - Extend `refresh_catalog_cache` and `_reset_for_tests`.
    - Add `--output-only` to the script; it reads the existing seed and rewrites only `output`.
    - Run it once against models.dev (public, no credential).
    - Edit the seed only through the script, then confirm the diff.

12. **Docs.**
    - Add to `the_one/agents.md` next to the existing LLM-layer sections ("Anthropic prompt caching (sortie 14)" and the extended-thinking sections).
    - Write squawk 0367's Corrective Action and Verification.

## Edge Cases
- **`final.stop_reason` absent** (test stubs, older SDK objects): treat it as not a cut-off.
- **A cut-off reply with text and no tool calls**: keep the text. It is a partial answer, and leg 2's notice says it was cut.
- **A cut-off reply with only complete tool calls and nothing after them**: nothing is dropped. The loop runs them, and the WARNING still fires.
- **`max_tokens=0` or another explicit value from a caller**: passed through untouched. Only `None` triggers the lookup and the clamps.
- **`claude-opus-4-1` (alias)**: the older-model rule gives 16,384, below the non-streaming map's absent entry. The dated id `claude-opus-4-1-20250805` gets 8,192 from the map in `complete()`.
- **A plan provider whose `_before_request` raises `ReauthRequiredError`**: it propagates as today, before any lookup.
- **A browser-test or dev instance with an Anthropic provider pointed at a stub or unreachable URL**: the lookup fails within its bound, falls back, and is cached for the TTL. The turn is never blocked. Check that no browser test asserts a request's `max_tokens`. Grep `tests/browser` and `tests/behavior`.
- **The OpenRouter test seam `THE_ONE_OPENROUTER_TEST_MODELS_JSON`**: entries may lack `top_provider`. Read it with `getattr`/`.get` defensively (`extra="allow"` stores it as a dict).
- **A history whose first non-system message is a left-out assistant message**: the request still starts with a user message. Cover it in a test if the post-pass could produce an empty `messages` list. A request needs at least the current user message, so assert that is never removed.

## Files Affected
- `the_one/llm/base.py`: the field, `assistant` kwarg, abstract signature defaults, instance state in `_init_provider_state`
- `the_one/llm/_stop_reason.py` (new)
- `the_one/llm/output_limits.py` (new)
- `the_one/llm/anthropic_provider.py`: `message_from_sdk` use, the post-pass, the lookup and the non-streaming clamp, signatures, `_strip_thinking_blocks` predicate
- `the_one/llm/anthropic_plan_provider.py`: signatures
- `the_one/llm/openai_provider.py`: finish_reason, the drop rule, the lookup and the clamp, signatures
- `the_one/llm/openrouter_provider.py`, `the_one/llm/openrouter_api.py`: one-pass listing read, bound, listed limit
- `the_one/llm/mock.py`: stop_reason, output_tokens, signatures
- `the_one/llm/_image_wire.py`: shared predicate, `unclosed_after_images`
- `the_one/llm/model_catalog.py`, `scripts/refresh_model_catalog.py`, `the_one/llm/data/model_catalog.json` (`output` only)
- `the_one/db/codec.py`: the pair
- `tests/conftest.py`: the autouse fixture
- `tests/test_anthropic_provider.py`: the parity test, plus new tests where they fit. Prefer new focused files, for example `tests/test_stop_reason.py`, `tests/test_output_limits.py`, `tests/test_empty_assistant.py`, `tests/test_model_catalog_output.py`.
- `the_one/agents.md`, `squawks/0367-thinking-only-assistant-message-sent-empty.md`

## Citation Audit
Checked against the working tree at `7455d6c2` on 2026-12-17:
- `the_one/llm/base.py::Message` (191) and `Message.assistant` (360-381): no stop-reason field; `assistant` takes `visibility`, `thinking` and `created_at` as keywords. Verified.
- `the_one/llm/base.py::LLMProvider` (`_init_provider_state` 610-630, `_resolve_max_context_tokens_if_needed` 637-656, `complete` 658, `stream` 678): `max_tokens: int = 16384`; the default `stream` forwards to `complete`. Verified.
- `the_one/llm/anthropic_provider.py`: verified against the tree. Line numbers drift once step 5 lands.
  - `_MODEL_VERSION_RE` (166) and `_LEGACY_MODEL_RE` (167).
  - `supports_adaptive_thinking`: an unparseable id counts as capable.
  - `_strip_thinking_blocks` (196): drops an emptied assistant message, list content only.
  - `_build_kwargs` (318): `had_thinking`; `drop_earlier_thinking` only `if had_thinking`; `max_tokens` is placed in kwargs.
  - `complete` (438): `_before_request`, then `_resolve_max_context_tokens_if_needed`, then `_build_kwargs`, then the strip loop; block loop at 473-501.
  - `stream` (503) and `_stream_inner` (607): block loop at 623-651.
  - `_to_api_message` (705): falls through to `{"role": ..., "content": projected}` for a text-less assistant message when thinking is off.
- `the_one/llm/anthropic_plan_provider.py`: verified.
  - `_build_client`: re-nulls `api_key`.
  - `_before_request`: sets `client.auth_token`.
  - `complete` (159) and `stream` (178): default 16,384, passed to `super()`.
  - `AnthropicPlanTokenProvider._before_request`: raises when there is no token.
- `the_one/llm/openai_provider.py`: verified.
  - `complete` (139): `_resolve_max_context_tokens_if_needed`, then `complete_with_fallback(partial(self._complete_once, ...))`.
  - `_complete_once` (161): `json.loads` of the tool arguments at 185-193; `finish_reason` is unread.
  - `stream` (204) and `_stream_once` (229): read `delta` only, then `acc.finalize_tool_calls()`.
- `the_one/llm/_streaming.py::_StreamAccumulator.finalize_tool_calls` (103-125): sorted by index; bad JSON becomes `{}`. Verified.
- `the_one/llm/openrouter_provider.py`: verified.
  - `__init__` skips `super().__init__()` and calls `_init_provider_state()`.
  - `_resolve_max_context_tokens` (174) calls `openrouter_api.get_model_context_length`.
- `the_one/llm/openrouter_api.py`: verified.
  - `OpenRouterModelEntry` has `extra="allow"`.
  - `list_models` (83): 300 s cache, `httpx.AsyncClient(timeout=30)` at 131, test seam `THE_ONE_OPENROUTER_TEST_MODELS_JSON`.
  - `get_model_context_length` (165).
- `the_one/llm/mock.py::complete` (113) and `stream` (144): `output_tokens=len(content.split())` at two construction sites; `_selected_response` picks the dict. Verified.
- `the_one/llm/_image_wire.py`: verified.
  - `_THINKING_TYPES` (30).
  - `unclosed_after_images` (155-162): looks only at the message just before the last user message.
  - `drop_earlier_thinking` (165-191): zips one for one; returns early when there are no earlier images.
- `the_one/llm/model_catalog.py`: verified.
  - `_load_seed` (243), `_load_catalog` (258) and `_get_catalog` (289), memoized.
  - `_reset_for_tests` (316).
  - `refresh_catalog_cache` (379-486): zero-model guard, seed floor, payload `{fetched_at, source, providers}`.
  - `context_window_for` (509): exact match, then longest prefix.
- `scripts/refresh_model_catalog.py`: `fetch_and_project` (62), `write_catalog` (79), `merge_existing_seed` (94), `main` (115, argparse). Verified.
- `the_one/db/codec.py::message_to_dict` (176-246): emit-when-non-none fields such as `visibility`. Verified.
- `tests/test_anthropic_provider.py`: verified.
  - `_StubResponse` (61): no `stop_reason` attribute.
  - `_CreateRecorder` (69).
  - The sent `max_tokens` assertions at 632, 646, 660 and 839 pass explicit values.
  - `test_plan_wrappers_keep_parent_signature` (1774): compares names only.
- `tests/test_openrouter_provider.py::TestInstanceAttributeParity` (272). Verified.
- `anthropic/_constants.py::MODEL_NONSTREAMING_TOKENS` (SDK 0.96.0): 8,192 for `claude-opus-4-20250514`, `claude-opus-4-0`, `claude-opus-4-1-20250805` and their Bedrock and Vertex forms; no `claude-opus-4-1` alias. Verified by import.
- `the_one/agent/tool_exposure.py::estimate_tokens` (84): JSON bytes over density. This is the precedent for the clamp's estimate; the clamp computes its own. Verified.

---

## Post-Completion
Completion steps (status transitions, the flight-log update, checking off in the parent flight, and the commit) are Flight Control protocol, driven by the execution workflow. They are not repeated here.
