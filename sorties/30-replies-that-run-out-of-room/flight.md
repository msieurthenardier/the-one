# Sortie: Replies that run out of room

**Status**: completed

## Charter

### Outcome
When an agent's reply hits its output limit, the chat says so instead of going silent, and agents get as much output room as their model allows.

### Why Now
On 2026-12-16 the operator's Security Agent (installed v1.5.0, `claude-fable-5-2` on the API-key Anthropic provider) spent its whole reply on thinking: `usage.output_tokens` was exactly 16,384, the hardcoded `max_tokens` default, and the saved assistant message had empty content, no tool calls and one summarized thinking block. The chat stopped with no notice. The model's own output limit is 128,000.
- No code under `the_one/` reads `stop_reason` or `finish_reason`; `the_one/agent/core.py` ends the turn on any reply without tool calls (`if not response.tool_calls: return`), so a cut-off reply looks finished.
- The same silent-truncation symptom produced commit `ae01b7f0` (April 2026), which raised the default from 4,096 to 16,384 and added no detection. Mission 16 flight 10's adaptive-thinking pivot then removed the only `max_tokens` raise, on the premise that adaptive thinking has no budget; thinking and the answer share `max_tokens`.
- Verified 2026-12-16: Anthropic `GET /v1/models` reports `max_tokens` and `max_input_tokens` per model (SDK 0.96.0 `ModelInfo` has both); OpenRouter `/api/v1/models` reports `top_provider.max_completion_tokens`; models.dev `api.json` reports `limit.output` per model; OpenAI `/v1/models` reports no limits; Ollama has no output cap (`num_predict` defaults to -1), and its `done_reason` on hitting `num_predict` is undocumented.

### Success Criteria
- [ ] **A cut-off reply says so.** A turn that ends on the output limit shows a visible notice in the transcript, live and after a reload, and logs a WARNING. Covers Anthropic (API key and plan), OpenAI and OpenRouter; Ollama only if a live test shows it reports the cap.
- [ ] **Each model gets its own limit.** Requests send the model's output limit: from the provider's own listing where it has one (Anthropic, OpenRouter), else the models.dev catalog (OpenAI); 16,384 only when neither knows. Proof: a `claude-fable-5-2` request carries 128,000. *(Operator, 2026-12-16, after the design review: Claude models older than 4.5 stay at 16,384 or their own lower limit, because they reject a prompt plus `max_tokens` over the context window; OpenRouter sends its listed limit clamped per request to what fits in the model's context beside the prompt, verified with one real long-prompt request on a worst-ratio model in the HAT.)*
- [ ] **Non-streaming calls keep working.** No non-streaming call is refused by the Anthropic SDK's 10-minute rule after the raise.

### Constraints
- No change to the frozen `the_one/agent/core.py` without the operator's approval. (The design needs none: DD1.)
- A failed or missing limit lookup never blocks a request; it falls back to 16,384.
- No platform prompt text change (that would need an eval run, `CLAUDE.md` "Prompt evals"). The notice, the connector line, the routine reason and the CLI line are UI text, never sent to the model.
- Tests and probes never use the installed app's port or data directory (`CLAUDE.md` safety rules).
- Module size (`tests/test_python_module_size.py`): `interfaces/web/app.py` (4067) and `interfaces/web/api.py` (5053) are at their ceilings; `llm/ollama_provider.py` is at 797 of 800 and `llm/anthropic_provider.py` at 764. New logic goes in new modules; an edit to a module at its ceiling is net-zero or raises the ceiling in the same change with a reason.
- The app guide (`the_one/gleepglorp/guide/*.md`) gains the notice in the same flight (`CLAUDE.md` Conventions).

### User-facing surface
The cut-off notice is a new transcript surface. Mockup (Design canvas, GleepGlorp AI design system): https://claude.ai/artifact/SZb5VbV9BPbsaEPRTcj3JG (private to the operator).

- **Option B chosen** (operator, 2026-12-16): a hairline-bordered row directly under the turn's reply (or under its work group, when the cut-off reply has no text), aligned to the reply's left edge, with an info icon, the muted line and a **Continue** button on the right. Option A (a centered muted line with Continue below, the step-limit pattern) was not chosen.
- Copy, output limit (operator, 2026-12-16, after the design review): "The reply ran out of room before it finished: it used all {N} output tokens it was allowed." N is the reply's `usage.output_tokens` with thousands separators; without usage: "The reply ran out of room before it finished: it used all the output tokens it was allowed." (The mockup's "…this model allows" is superseded: it is false when the 16,384 fallback applied.)
- Copy, context window (`model_context_window_exceeded`): "The reply ran out of room before it finished: the conversation filled the model's context window."
- **Continue** appears only on the chat's latest turn while a message can be sent; an older turn shows the line without it. Continue sends `continue`, as the step-limit Continue does.

---

## Pre-Flight

### Objective
Carry each reply's stop reason from the provider to every place a turn ends, so a reply cut off at the output limit is reported (a stored transcript notice with Continue, a WARNING, a connector line, a routine reason, a CLI line, the REST response), and send each model's own output limit instead of a fixed 16,384, sourced from the provider's listing, then the models.dev catalog, then 16,384. Close squawk 0367 by leaving a stored reply with no text and no tool calls out of later requests.

### Open Questions
- [x] What the notice says and does → option B with Continue, live and after a reload (operator, 2026-12-16; User-facing surface, DD5)
- [x] Full limit or a ceiling? → the model's full limit, no ceiling, no override setting (operator, 2026-12-16; DD7)
- [x] Other paths? → Discord/Telegram, routines and the CLI report it too (operator, 2026-12-16; DD6)
- [x] Squawk 0367? → folded in (operator, 2026-12-16; DD4)
- [x] Touch the frozen `core.py`? → not needed (DD1)
- [x] Non-streaming cap → `complete()` clamps an unrequested limit to the SDK's non-streaming ceilings (DD8)
- [x] Ollama and the `openai-compatible` type → out of this flight's code (DD2)
- [x] Which Anthropic stop reasons count as a cut-off? → `max_tokens` and `model_context_window_exceeded` (API docs; DD2)
- [x] Notice copy when the fallback applied → "…it was allowed" (operator, 2026-12-16, design review question 1)
- [x] Claude models older than 4.5 → keep 16,384 (operator, 2026-12-16, design review issue 2; refined by the next line)
- [x] OpenRouter's listed limit → clamped per request to the context left beside the estimated prompt, verified in the HAT on a worst-ratio model (operator, 2026-12-17, after design review cycle 2, replacing the 2026-12-16 "use the listing, fall back to 16,384" ruling; DD7)
- [x] Older Claude models whose limit is below 16,384 (Claude 3 Haiku and Opus at 4,096, 3.5 Haiku at 8,192) → `min(16,384, known limit)` (Flight Director, cycle 2 N7; refines the operator's "keep 16,384" without raising any older model)
- [x] A cut-off reply that ends in a partial thinking block after a kept tool call → trailing content after the last kept tool call is dropped too (Flight Director, cycle 2 question; DD2)
- [x] Leg split → two legs plus the HAT, as planned (operator, 2026-12-16; the Architect's three-leg suggestion not taken)
- [x] Seed regeneration → add the `output` section only; no refresh of `providers` (Flight Director, test churn; DD7)

### Design Decisions

**DD1. The stop reason rides on the assistant `Message`; `core.py` is untouched.** A new optional field `Message.stop_reason: str | None`, normalized to `"max_tokens"` or `"context_window"`, set only on a cut-off; every other reply keeps `None`. Each provider sets it on the Message it builds for `final_chunk.message`, which `core.py` appends and yields as is (`core.py:332-344`).
- **Persistence**: `db/codec.py` `message_to_dict` emits `stop_reason` only when non-None and `message_from_dict` reads it (the `message-additive-back-compat-via-emit-when-non-none` convention, `the_one/agents.md`). No schema change: `chat_sessions.messages` is a JSON column. Legacy rows stay byte-identical. `Message.assistant(...)` gains a keyword `stop_reason=None`.
- **One predicate**: `cut_off_reason(msg) -> str | None` (the message's `stop_reason` when it is an assistant message with no tool calls, else `None`) lives in `the_one/llm/_stop_reason.py`. The codec's event builder (DD5), the web layer, connectors, routines and the CLI (DD6) all use it; no consumer imports the DB layer for it.
- `core.py`'s rebuild branch (no `final_chunk.message`) would drop the field; no production provider takes it. Accepted, recorded.

**DD2. Which providers report it, and how.** `the_one/llm/_stop_reason.py` holds the normalization, the WARNING (DD3), the truncated-tool-call rule and a shared `message_from_sdk(final)` that builds the Anthropic Message from a final SDK message. `AnthropicProvider.complete()` and `_stream_inner` both call it, replacing their near-duplicate block loops (`anthropic_provider.py:473-501`, `623-651`). This keeps `anthropic_provider.py` under 800 and puts the stop reason and the drop rule in one place.
- **Anthropic** (API key and plan; the plan classes pass Messages through): `final.stop_reason` / `response.stop_reason`. `"max_tokens"` → `"max_tokens"`; `"model_context_window_exceeded"` → `"context_window"`; anything else → `None`.
- **OpenAI and OpenRouter** (OpenRouter inherits `complete` and `stream`): `choices[0].finish_reason` in `_complete_once`; in `_stream_once`, the last non-None `finish_reason` on a choices-bearing chunk. `"length"` → `"max_tokens"`; anything else → `None`.
- **Out of this flight's code**: Ollama (its docs list no `done_reason` for a `num_predict` stop; the host's Ollama could not run a model on 2026-12-16) and the `openai-compatible` type, which runs on `OllamaProvider` (`llm/registry.py:22`, so vLLM and LM Studio as well). Both keep today's behaviour. Follow-up candidate: the `openai-compatible` `/v1` path's `finish_reason: "length"` is the standard OpenAI contract and could be added once `ollama_provider.py` has room.
- **Mock** (`llm/mock.py`): a response dict accepts `"stop_reason"` (`"max_tokens"` or `"context_window"`) and `"output_tokens"` (overriding today's word count), passed through both construction sites, so a browser test can script a realistic cut-off.
- **A cut-off inside a tool call** (verified against the installed SDKs, design review 2026-12-16). When a cut-off reply's last content block is a tool call, that call is dropped before the Message is built; earlier complete calls stay. Dropping is required for safety:
  - Anthropic streaming: `accumulate_event` re-parses partial JSON with `jiter` in partial mode and never raises, producing a plausible partial dict (`{"paths": ["a","b"` becomes `{"paths": ["a","b"]}`). "Last" is `final.content[-1].type == "tool_use"`.
  - Anthropic non-streaming: `block.input` is whatever the server sent; same rule.
  - OpenAI streaming: `_StreamAccumulator.finalize_tool_calls` (`llm/_streaming.py:107-127`) turns bad JSON into `{}`; the last call is the highest index.
  - OpenAI non-streaming: `_complete_once` runs `json.loads(tc.function.arguments)` (`openai_provider.py:185-193`), which would raise on truncated JSON. The order is: read `finish_reason`, drop the last tool call on a cut-off, then parse the rest.
  - **Trailing content after the last kept tool call** (for example a partial thinking block in an interleaved-thinking reply, `[thinking1, tool_use A, thinking2-partial]`) is dropped as well on a cut-off, so the next request never replays a block the model did not finish. The leg records whether a thinking block cut at `max_tokens` carries a signature (`signature_delta`, `anthropic/lib/streaming/_messages.py:492-494`); the rule holds either way.
  - If no calls remain, the turn ends with the notice. If some remain, the loop runs them and continues; the field stays on that mid-turn Message and the WARNING fires, but `cut_off_reason` is `None` for it (it has tool calls), so no notice is drawn for it.

**DD3. One WARNING per cut-off, logged where the reply is built.** `_stop_reason.py` logs `"<provider>: reply from model %r stopped at the output limit (raw %r, %d output tokens)"` (or "filled the context window"), once per cut-off reply. Every consumer gets it without its own log line.

**DD4. Leaving out a reply with no text and no tool calls (closes squawk 0367).** One "empty assistant" rule, shared by three places: an assistant API message whose content would be an empty string, or a list holding only thinking or redacted-thinking blocks, is not sent.
- **Where**: a post-pass in `AnthropicProvider._build_kwargs` that runs after `_image_wire.drop_earlier_thinking` (`anthropic_provider.py:349-350`), never before it, because `drop_earlier_thinking` zips the source messages and the API messages one for one (`_image_wire.py:165-188`). `_to_api_message` keeps returning one dict per message. `drop_earlier_thinking` and the retry strip `_strip_thinking_blocks` use the same "empty" test, so the first attempt, the retry and the image path follow one rule.
- **No merge**: the SDK documents that consecutive same-role turns are combined into one (`anthropic/resources/messages/messages.py:158-159`), the request build already sends adjacent user messages (one per tool result), and sortie 29's `drop_earlier_thinking` already drops such messages without merging.
- This covers 0367's case (thinking off: today `{"role": "assistant", "content": ""}`) and the cut-off reply's case (thinking on: a list of thinking blocks only).
- The post-pass runs on every Anthropic request, whether or not `had_thinking` is set (`anthropic_provider.py:349`). A unit test pins that a normal history with nothing empty produces a byte-identical request.
- **The image path's unclosed-loop check** (cycle 2 N2): `_image_wire.unclosed_after_images` (`_image_wire.py:155-162`) looks at the source messages, so a left-out cut-off reply between a tool result with images and `continue` hides the unclosed loop and keeps thinking on for a request sortie 29 DD6 turns it off for. `unclosed_after_images` skips trailing assistant messages that the shared "empty" test leaves out. A unit test covers the sequence (tool result with images, thinking-only cut-off reply, `continue`).
- **OpenAI format**: no change. `OpenAIProvider._to_api_message` (`openai_provider.py:304-342`) sends `{"role": "assistant", "content": ""}` for such a message today; whether the API rejects it is unverified and predates this flight. Recorded as a follow-up candidate.
- Trade-off: after a cut-off, the model does not see the reasoning it lost; **Continue** restarts the work from the conversation so far.

**DD5. The notice: drawn from the stored message, live and on reload.**
- **Event**: `{"type": "cut_off", "reason": "max_tokens" | "context_window", "output_tokens": N | null, **vis}`, built by one function in the codec (`cut_off_event(msg)`, using `cut_off_reason`) so live and replay payloads are identical.
- **Replay**: `codec.messages_to_ui_events` emits it after the final cut-off reply's own events.
- **Live**: sent at the settle point, immediately before `done`, as `step_limit` is (`app.py:3189-3195`; the resume path `app.py:3273-3280`), not from the assistant branch inside the step loop. By then `msg.visibility` is tagged (`app.py:3168-3169`), so the live and replay payloads match in connector sessions too. Broadcast-only, like `thinking` and `step_limit` (history is rebuilt from the codec on every join).
- **The turn's final reply** (cycle 2 N5): one helper, `turn_cut_off(messages, start) -> str | None`, applies `cut_off_reason` to the last assistant message in `messages[start:]`. The web settle point passes `pre_step_len` (the resume path `pre_resume_len`, `app.py:3236`) and captures the result beside `hit_step_limit`, right after the step loop (`app.py:3097`). It is skipped when the turn errored, so a failure before the user message is appended never re-reports the previous turn's cut-off. Connectors use the same helper with their existing `pre_step_len` (`inbound.py:501`); the CLI uses the last message it was yielded.
- **REST**: `POST /api/chat`'s response gains `"cut_off": "<reason>"` beside `step_limit` (`app.py:3644-3647`) when the turn ended on a cut-off.
- **Browser order**: the reply bubble is drawn at `done` (`turn-work.js::onDone`, 317-343), so the live `cut_off` frame is held and drawn at `done`, right after `turnWork.onDone()` and before `proposalCards.turnEnded()`, `fillReceipts.turnEnded()` and `sendHeld` (`turn-frames.js:162-182`), which is the order replay produces (`card-order.js::place` walks past non-boundary nodes). The held frame is cleared on `cancelled`, a turn-ending system frame, `reset` and a rebind; on replay, `renderTurn` draws it after the reply (after its event loop, where `replyOpts` adds the bubble). Either way the notice sits under the reply, or under the work group when there is no reply text.
- **Continue**: `transcript.addCutOffNotice(reason, outputTokens, agentName, opts)` shares the step-limit notice's single live Continue handle; `buildContinue` takes the testid as a parameter (today it hardcodes `chat-step-limit-continue` and `chat-step-limit-actions`, `transcript.js:434-456`). On replay, the latest turn's notice builds Continue and `setContinueEnabled` gates it once the composer settles (`instance-render.js:221`), rather than the step-limit's build-time `canContinue`. Testids: `chat-cut-off`, `chat-cut-off-continue`.
- **The control**: `App.ui.notice` gains optional `framed: true` (hairline border, `--surface-translucent` ground, `--radius-sm`, the existing `info` icon) and `action: Node` (placed on the right). Its inventory row (`docs/ui-control-inventory.md`) gains the owned classes and "the cut-off notice" in Built today; `tests/browser/test_ui_notice_contract.py` covers the new options in both engines.
- **Docs**: `docs/ui-testid-registry.md` (two rows), `the_one/agents.md` (the event, the field, the empty-assistant rule, the limit lookup), and the app guide (a sentence on the notice and Continue).

**DD6. The other ways a turn ends.** Each mirrors its step-limit handling and fires when `cut_off_reason` of the turn's final reply is set:
- **Discord/Telegram** (`connectors/inbound.py`, `connectors/delivery.py`): after the reply is delivered (or not, when it is empty), one plain line to the peer, `CUT_OFF_LINE = "(Stopped: the reply ran out of room before it finished.)"`, through `send_cut_off_line` beside `send_step_limit_line` (never raises, not stored).
- **Routines** (`routines/runner.py::classify`): `turn_info["cut_off"]`, set at the same settle point as `turn_info["step_limit"]`, gives outcome `ok` with reason "The reply ran out of room." (A cut-off and the step limit cannot both happen: a final reply with no tool calls returns before the step budget runs out.)
- **CLI** (`interfaces/cli.py`): a dimmed line, "Stopped: the reply ran out of room before it finished.", beside `_print_step_limit_notice`.

**DD7. Each model's own output limit.**
- **Signatures**: every `max_tokens: int = 16384` default becomes `max_tokens: int | None = None`, at each site: `base.py` (663, 683), `anthropic_provider.py` (443, 508), `anthropic_plan_provider.py` (164, 183, which today pass 16,384 explicitly to `super()` and would otherwise pin the plan providers), `openai_provider.py` (144, 209), `mock.py` (118, 149). `None` means "the resolved limit"; an explicit caller value (the eval judge's 300, tests) always wins. Ollama keeps 16,384 on purpose (`ollama_provider.py:320, 421`). The signature parity test (`tests/test_anthropic_provider.py:1779-1782`) is extended to compare defaults as well as names.
- **When it resolves**: inside `complete()` and `stream()`, after `_before_request()` (so the plan providers have their token), with its own sentinel created in `_init_provider_state` (keeping the OpenRouter and Mock instance-attribute parity, `tests/test_openrouter_provider.py:272`). Never in the swallow-all context-window hook, which runs at agent build without a token (`factory.py::_lookup_context_window`, `api.py:1119`) and must not eat a `ReauthRequiredError` or refresh a token from a GET route.
- **Bounded and cached**: the live Anthropic call is `asyncio.wait_for(self.client.models.retrieve(self.model), 5)` on the provider's own client, never a `with_options` copy. In SDK 0.96.0 `AsyncAnthropic.copy` passes `api_key=api_key or self.api_key` (`anthropic/_client.py:478`), which re-reads `ANTHROPIC_API_KEY` for a plan client and would undo the plan provider's deliberate re-null (`anthropic_plan_provider.py:89-102`). Results, including failures, are cached per process; failures with a TTL (for example 10 minutes), so a hanging or refused listing costs one short wait at most. The cache key is (provider type, base URL, credential fingerprint, model) for API-key providers and (provider type, `provider_config_id`, model) for the plan providers, whose OAuth token rotates. An autouse test fixture stubs the live listing so no unit test reaches the network; it is in place before any provider test runs.
- **Sources**, in order:
  - Anthropic (API key and plan): `models.retrieve(self.model).max_tokens`; then the catalog; then 16,384.
  - **Claude models older than 4.5** (operator, 2026-12-16; refined at cycle 2): `min(16,384, the catalog's limit)`, so Claude 3 Haiku and Opus get 4,096 and 3.5 Haiku 8,192, which they accept, and none is raised. The check runs first, from the id alone, so no live call is made for such a model. "Older" means `_MODEL_VERSION_RE` (`anthropic_provider.py:166`) parses it below 4.5, or a legacy `claude-<digit>` id (every `claude-3-*` id, which the regex does not parse). Any other id the regex cannot parse (a future suffixed id) trusts the listing, the same default as `supports_adaptive_thinking`.
  - OpenRouter (operator, 2026-12-17, after cycle 2): the listed `top_provider.max_completion_tokens`, read from the same `list_models` entry, in the same pass, that resolves the context length (`openrouter_provider.py:174-186`). That makes one fetch, bounded at 5 s by `wait_for` (today `httpx.AsyncClient(timeout=30)`, `openrouter_api.py:131`). It is **clamped per request** to `min(listed, context_length − estimated prompt − margin)`, using the provider's existing byte-based token estimate (`bytes_per_token`), with a floor (for example 1,024). Without a listed value, 16,384 under the same clamp. This covers OpenRouter's older Claude ids (`anthropic/claude-opus-4.1`, dotted, which `_MODEL_VERSION_RE` does not parse) and models listing a limit close to their context (`x-ai/grok-4.7`, 450,000 of 500,000). The margin and floor are set at leg design and recorded.
  - OpenAI: the catalog; then 16,384.
- **The catalog's `output` section**: a parallel top-level `"output": {provider: {model: int}}` from models.dev `limit.output`, beside `"providers"`, whose readers are unchanged. `output_limit_for(provider, model)` mirrors `context_window_for` (exact, then longest prefix). Edge rules:
  - `refresh_catalog_cache` writes `output` too; the seed floor (squawk 0260) applies per pair (a seed value is kept when models.dev drops it); the zero-model guard checks `providers` only, so a models.dev change in `limit.output` never blocks the context refresh.
  - A cache written before this change has no `output`; the lookup then reads the seed's, through a separately memoized `_load_seed()` (`_load_catalog` returns the cache or the seed, never both). `_reset_for_tests(catalog)` gains a way to inject or blank the seed's output, so a test cannot pick it up unnoticed.
  - `scripts/refresh_model_catalog.py` (`write_catalog`, `merge_existing_seed`) carries the section.
  - The bundled seed gains the `output` section only (Anthropic and OpenAI pairs from models.dev); its `providers` are not refreshed in this flight, to avoid test churn. As written, `scripts/refresh_model_catalog.py` refreshes `providers` too (fetched values win in `main` and `merge_existing_seed`, lines 94-152), so the script gains an `--output-only` mode that rewrites only the `output` section. The leg runs it once (network: models.dev) and commits the result.
  - The seed has no `claude-fable-5-2` entry today, so the catalog's 128,000 for it comes from the models.dev entry when the `output` section is written, or from the longest-prefix match `claude-fable-5`. The leg confirms which, and that the value is 128,000.
  - `diagnostics.py::_probe_model_catalog` reads only `context_window_for`; unaffected.
- **Logging**: one INFO line per process per (provider type, model, value, source), naming the source (`live listing`, `catalog`, `default`, `older model`). This is the HAT's observable for criterion 2.
- Trade-off: no ceiling and no override (operator ruling). A runaway reply on the API-key provider can now bill up to the model's limit; the notice and the WARNING make a cut-off visible.

**DD8. Non-streaming calls stay under the SDK's ceilings.** The Anthropic SDK raises `ValueError` for a non-streaming call, with the default client timeout, when `3600 * max_tokens / 128000 > 600` (above 21,333) or when `max_tokens` exceeds the model's entry in `MODEL_NONSTREAMING_TOKENS` (8,192 for Opus 4 and 4.1 ids; `anthropic/_constants.py:20-29`, `_base_client.py:730-739`). `AnthropicProvider.complete()` with no caller `max_tokens` sends `min(resolved limit, 21_333, MODEL_NONSTREAMING_TOKENS.get(model, ∞))`, reading the SDK's map defensively: `try: from anthropic._constants import MODEL_NONSTREAMING_TOKENS` / `except ImportError: {}`. The pinned floor `anthropic>=0.40` predates the map, and those older SDKs also lack the per-model check, so no cap there matches the SDK's own behaviour. The map holds dated ids plus `claude-opus-4-0`; the alias `claude-opus-4-1` is not in it but resolves to 16,384 under the older-model rule (DD7), which the SDK accepts. An explicit caller value passes through. `stream()` is unaffected. Today's 16,384 already fails for Opus 4/4.1 non-streaming; this fixes that too.

**DD9. Verification approach.** Unit tests carry the logic: normalization per provider; the dropped tool call (including OpenAI non-streaming's parse order); the codec round trip with byte-identical legacy rows; the replay event and its order; the empty-assistant rule in all three places; the limit lookup order, cache, timeout and fallbacks, older-model rule and the plan provider's token order; the signature defaults; the non-streaming clamp with a negative control (21,334 does raise on the same client, so a custom timeout cannot make the test pass vacuously); the connector line, routine reason, CLI line and REST field. Browser tests with the mock provider scripted to `stop_reason: "max_tokens"` and `output_tokens` cover the notice live and after a reload, its position under the reply, Continue on the latest turn only and sending `continue`, and the framed notice's contract in both engines. The HAT walks the real thing once.

### Citation Audit

Verified against the working tree at `7455d6c2` (2026-12-16; re-checked by the Architect, corrections folded in):

| Citation | Status |
|---|---|
| `the_one/agent/core.py::Agent._run_iterations` (332-344) — appends and yields `final_chunk.message` when set; returns when there are no tool calls | verified |
| `the_one/agent/core.py::_stream_response` — `self.llm.stream(messages=..., tools=...)`, no `max_tokens` | verified |
| `the_one/llm/base.py::Message` (191), `Message.assistant` (360), `StreamChunk` (569) — no stop-reason field; `max_tokens: int = 16384` at 663 and 683 | verified |
| `the_one/llm/base.py::LLMProvider._resolve_max_context_tokens_if_needed` (635) — lazy, once, swallows failures, sentinel set in `finally` | verified |
| `the_one/agent/factory.py::_lookup_context_window` (63, called at 742) — 2 s `wait_for` around a shielded task | verified |
| `the_one/interfaces/web/api.py` (1119) — the context-window route awaits `_resolve_max_context_tokens_if_needed()` with no timeout | verified |
| `the_one/llm/anthropic_plan_provider.py` — `complete` (159) and `stream` (178) default `max_tokens=16384` and pass it to `super()`; the token is set in `_before_request` | verified |
| `the_one/db/codec.py::message_to_dict` (176), `message_from_dict` (247), `messages_to_ui_events` (368) | verified |
| `the_one/llm/anthropic_provider.py::_stream_inner` (607) and `complete` (438) — build the Message from content blocks; `stop_reason` unread; near-duplicate loops | verified |
| `the_one/llm/anthropic_provider.py::_build_kwargs` (318, `drop_earlier_thinking` at 349-350), `_to_api_message` (705), `_strip_thinking_blocks` (196), `_MODEL_VERSION_RE` (166) | verified |
| `the_one/llm/_image_wire.py::drop_earlier_thinking` (165) — zips messages and API messages one for one; drops an emptied assistant message without merging | verified |
| `anthropic/resources/messages/messages.py:158-159` (SDK 0.96.0) — "Consecutive `user` or `assistant` turns in your request will be combined into a single turn." | verified |
| `anthropic/_constants.py::MODEL_NONSTREAMING_TOKENS` (20-29) — 8,192 for Opus 4 and 4.1 ids; `_base_client.py::_calculate_nonstreaming_timeout` (730) — both branches | verified |
| `anthropic.types.ModelInfo.max_tokens` (SDK 0.96.0) | verified |
| `the_one/llm/openai_provider.py::_complete_once` (161; `json.loads` of tool arguments at 185-193), `_stream_once` (229; reads `delta` only), `_to_api_message` (304-342); `max_tokens` defaults at 144 and 209 | verified (lines corrected at cycle 2) |
| `the_one/llm/_image_wire.py::unclosed_after_images` (155-162) — checks the source messages for an unclosed loop after images | verified (Architect, cycle 2) |
| `anthropic/_client.py::AsyncAnthropic.copy` (478) — `api_key=api_key or self.api_key`; the constructor re-reads `ANTHROPIC_API_KEY` when it is `None` (332-334) | verified (Architect, cycle 2) |
| `the_one/llm/openrouter_api.py` (131) — `httpx.AsyncClient(timeout=30)`, caches successes only; `openrouter_provider.py` (174-186) — context length resolved from the same listing | verified (Architect, cycle 2) |
| `the_one/llm/_streaming.py::_StreamAccumulator.finalize_tool_calls` (107-127) — bad JSON becomes `{}` | verified (Architect) |
| `the_one/llm/openrouter_api.py::OpenRouterModelEntry` (33, `extra="allow"`), `list_models` (83, 300 s cache) | verified |
| `the_one/llm/model_catalog.py::_load_catalog` (258, cache or seed), `refresh_catalog_cache` (379, writes `fetched_at`, `source`, `providers`), `context_window_for` (509) | verified |
| `the_one/interfaces/web/app.py` — step-limit settle point (3189-3197), resume (3273-3280), visibility tagged after the loop (3168-3169), REST `step_limit` (3644-3647) | verified |
| `the_one/routines/runner.py::classify` (146; step-limit reason at 172) | verified |
| `the_one/connectors/delivery.py::STEP_LIMIT_LINE` (33), `send_step_limit_line` (171), `deliver_final_reply` (197); `connectors/inbound.py::_send_step_limit_line` (defined 247, called 514) | verified |
| `the_one/interfaces/cli.py::_print_step_limit_notice` (38) | verified |
| `static/js/areas/chat/transcript.js::buildContinue` (434-456, hardcoded testid and class), `addStepLimitNotice`; `turn-work.js::onDone` (317-343), `renderTurn` | verified |
| `static/js/ui/notice.js::App.ui.notice` — `{tone, body, testid}`; `tests/browser/test_ui_notice_contract.py` exists | verified |
| `the_one/llm/registry.py:22` — `openai-compatible` runs on `OllamaProvider` | verified (Architect) |

### Prerequisites
- [ ] **One real Anthropic models request, API key** (sortie 17 debrief: an external premise gets one real request at design): `GET /v1/models/claude-fable-5-2` returns `max_tokens` 128000. Asked of the operator 2026-12-16; the operator holds the key.
- [ ] **One real Anthropic models request, plan (OAuth) token**: whether an OAuth plan token may call `GET /v1/models/{id}` at all. If refused, the plan providers fall back to the catalog (fail-open), which still gives 128,000 for `claude-fable-5-2` once the seed has the `output` section. Operator only.
- [ ] **The "Claude MAX" plan provider is signed in again** (it failed renewal on 2026-12-16). Operator only.
- [ ] **Re-verify at use**: the three items above are external sessions. Crew cannot use the operator's key (`CLAUDE.md` secrets rule), so leg 1 relies on the stubbed listing, and the operator re-checks each item at the start of the HAT.
- [x] **Implementation branches from `main`**: the sortie branch `sortie/30-replies-that-run-out-of-room` was created from `main` at `7455d6c2` on 2026-12-17, carrying only this sortie's untracked artifacts.
- [x] A dev instance for browser tests runs with `THE_ONE_DEV_MODE=true` (the mock provider); the suite starts its own.

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete — every code-asserting design decision verified
- [ ] Prerequisites verified (the real requests and the plan sign-in are the operator's)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
Two legs, then the HAT (operator, 2026-12-16). Leg 1 is the provider layer and storage: the stop reason and the limit exist and travel, with no user-visible change except the raised limit and the WARNING. Leg 2 is every surface that reports a cut-off. The split puts the shared-interface change (`Message`, the codec, every provider) behind its own checkpoint before any UI depends on it. Leg 1 is large; its leg design should mark its risk tier accordingly (a shared interface across every provider, replayed thinking, the plan provider's token order).

### Checkpoints
- [ ] A scripted cut-off reply round-trips through the codec with its `stop_reason`; legacy rows are byte-identical
- [ ] Anthropic, OpenAI and OpenRouter replies carry `stop_reason` on a cut-off and `None` otherwise; a truncated last tool call is dropped (OpenAI non-streaming before parsing)
- [ ] A `claude-fable-5-2` provider resolves 128,000 from the live listing (stubbed), the catalog when the listing fails, 16,384 when both miss; an older Claude model resolves `min(16,384, its limit)` with no live call; the plan providers resolve after their token; an OpenRouter request is clamped to the context left beside its prompt
- [ ] `complete()` with no `max_tokens` sends at most 21,333 (8,192 for Opus 4/4.1), and 21,334 raises on the same client
- [ ] An empty or thinking-only assistant message is left out of the Anthropic request on the first attempt, the retry and the image path
- [ ] The notice shows live and after a reload, under the reply, with Continue only on the latest turn
- [ ] Connector line, routine reason, CLI line and REST field fire on a cut-off final reply

### Adaptation Criteria

**Divert if**:
- Carrying `stop_reason` needs a change in `core.py`: stop and ask the operator (the frozen-loop rule).
- `App.ui.notice` cannot take option B's frame and action without breaking its existing callers or contract: re-plan DD5's control (a new factory) with the operator, since it adds an inventory row and a contract file.
- The limit lookup cannot be made bounded and offline in tests without touching the swallow-all hook's contract: re-plan DD7's placement.

**Acceptable variations**:
- Module names and the exact helper split (`_stop_reason.py`, `output_limits.py`, where `cut_off_event` lives), as long as `app.py` and `api.py` stay at or under their ceilings or raise them with a reason, and no consumer imports the DB layer for the predicate.
- The negative-cache TTL value.
- Where the app guide sentence lands (the agents topic or the chats topic).
- The OpenRouter clamp's margin and floor values, set at leg design and recorded.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `stop-reasons-and-limits` - `Message.stop_reason`, its codec pair and `cut_off_reason`; `_stop_reason.py` (normalization, WARNING, the dropped tool call, `message_from_sdk`); Anthropic, OpenAI and OpenRouter capture it; the mock scripts it and `output_tokens`; the empty-assistant rule in all three places and `unclosed_after_images` (closes 0367); the output-limit lookup in `complete()`/`stream()` (live listing, the catalog's `output` section via the script's `--output-only` mode, the older-model `min` rule, OpenRouter's per-request clamp, 16,384) with its cache, timeout, INFO line and offline test fixture; every signature default; the non-streaming clamp. Unit tests. Risk tier high (a shared interface across every provider, both Anthropic block loops replaced at once, a lookup awaited before the first token, a post-pass on every request).
- [x] `the-cut-off-notice` - the `cut_off` event (codec builder, settle-point live send at both sites, replay after the reply), the REST field, `App.ui.notice`'s frame and action, `transcript.addCutOffNotice` with the shared Continue, the connector line, the routine reason, the CLI line; inventory, test-id registry, `the_one/agents.md` and the app guide. Unit and browser tests (mock provider), both engines for the notice contract.
- [ ] `uat-and-alignment` *(optional; **skipped** by the operator on 2026-12-17. The real Anthropic listing, the plan provider's lookup and the OpenRouter clamp are verified only against stubs)* - HAT on a dedicated dev instance with a scratch data directory: re-check the external prerequisites; the scripted cut-off (mock provider) live, after a reload, under the reply, Continue on the latest turn only, an older turn without it, in both themes; one real Anthropic turn on the operator's scratch provider showing the INFO line with 128,000 from the live listing; the plan provider's line if it is signed in; one real OpenRouter request on a worst-ratio model (a listed limit close to its context, for example `x-ai/grok-4.7`) with a prompt larger than context minus the listed limit, which succeeds because of the per-request clamp; a routine run's reason and a CLI turn with the mock.

---

## Post-Flight

### Completion Checklist
- [ ] All legs completed
- [ ] Code merged
- [ ] Tests passing
- [ ] Documentation updated
- [ ] Squawk 0367 marked completed with this sortie's commit

### Verification
- Criterion 1: browser tests (mock provider, `stop_reason: "max_tokens"`) show the `chat-cut-off` notice live and after a reload; unit tests show the WARNING for Anthropic, OpenAI and OpenRouter cut-offs; the HAT sees it in the real app.
- Criterion 2: unit tests of the lookup order, the older-model rule and the plan providers' defaults; the HAT reads the INFO line for `claude-fable-5-2` with 128,000 from the live listing, and OpenRouter's real long-prompt request.
- Criterion 3: a unit test calls `AnthropicProvider.complete()` with no `max_tokens` against a provider whose resolved limit is 128,000 and gets no `ValueError` (the SDK's check runs on the real client object with a stubbed transport), sending 21,333; the same client raises for 21,334 (negative control); an Opus 4.1 id sends 8,192.
