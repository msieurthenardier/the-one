# Flight Log: Replies that run out of room

**Flight**: [Replies that run out of room](flight.md)

## Summary
Charter agreed 2026-12-16 (operator). Flight designed and reviewed (two Architect cycles); status `ready` 2026-12-17.

### Flight Director Notes
- Origin: the operator's Security Agent chat in the installed v1.5.0 app stopped with no reply (2026-12-16, about 19:28 CST). Diagnosis read a scratch copy of the app database, never the live file: the last assistant message had empty content, no tool calls, one summarized thinking block (the model was drafting a PowerShell scan script in its thinking) and `usage.output_tokens` 16384, the hardcoded `max_tokens`. The app log showed no error for that turn. The scratch copy was deleted after reading.
- The operator first asked for a squawk; it failed the squawk gate (a shared-interface change to the message type, and design calls on the notice), so it became this sortie together with sourcing each model's output limit, which shares the design cluster.
- Provider facts were verified live on 2026-12-16 (Anthropic API reference and SDK 0.96.0; OpenAI API reference; OpenRouter docs plus its live `/api/v1/models`; models.dev `api.json` downloaded; Ollama `api.md` and `modelfile.mdx`). An earlier answer to the operator had stated the OpenRouter field and an Ollama `done_reason` of `length` from memory; the first is now confirmed, the second is undocumented and needs a live test.
- Qualification: one outcome (agents stop going silent when they run out of output room), one design cluster (how the output limit is sourced and how a cut-off reply is reported), one flight, no new subsystem. No overlap with open sortie 12 (planning, claimed actions), sortie 25 (ready, browser tests) or active mission 41 (voice in chat).
- Related open squawk: 0367 (a thinking-only assistant message may be sent as an empty assistant message when thinking is off). A cut-off reply stores exactly that shape, so the flight must define its replay on the next turn.
- Prior debriefs carried in: sortie 17 (a reasoning-only turn needs a defined replay rule; external prerequisites need one real request at design, not a yes), sortie 16 (verify by tests that can see the fault).
- Code interrogation (two read-only explorers, Sonnet, 2026-12-16), headline facts:
  - `core.py` needs no edit. Every provider sets `final_chunk.message`, and `core.py` appends and yields that Message as is, so a stop-reason field set by the provider reaches every consumer. `core.py` passes no `max_tokens`, so the provider default always applies.
  - `Message` (`llm/base.py`) and `StreamChunk` have no stop-reason field. Persistence needs the codec's emit-when-non-none pair (`db/codec.py::message_to_dict`, `message_from_dict`); no schema change (JSON column).
  - Stop reasons available and ignored: Anthropic `final.stop_reason` (`_stream_inner`, `complete`); OpenAI/OpenRouter `choices[0].finish_reason` (stream and complete); Ollama v1 `finish_reason` and native `done_reason`.
  - Production makes only streaming calls (`core.py` `_stream_response`). The only non-streaming `complete()` outside tests is `evals/judge.py` with `max_tokens=300`. The SDK rule: a non-streaming call raises when `3600 * max_tokens / 128000 > 600`, that is above 21,333, with the default client timeout.
  - Limits: Anthropic `ModelInfo.max_tokens` (SDK 0.96.0) is read nowhere; `list_provider_models` builds fresh each call and stores nothing. OpenRouter's cached `list_models` keeps `top_provider` as an untyped extra. The catalog's on-disk shape is `{provider: {model: int}}` (context only), read by providers, `api.py`, `diagnostics.py`, the refresh script and three test files.
  - Display: an empty reply with thinking shows a collapsed "Work · thinking" group and no reply bubble, live and on reload. The step-limit notice (`transcript.addStepLimitNotice`, `App.ui.notice` plus a Continue button) is the closest analogue but is broadcast-only and not replayed. A persisted notice needs a replay event from `codec.messages_to_ui_events` plus live and replay branches in `turn-frames.js` and `turn-work.js`; the proposal approval line is the precedent for a notice drawn from a stored message mark.
  - Other consumers: connectors send nothing for an empty final reply (`delivery.py::deliver_final_reply`); routines classify it `ok` with no reason (`routines/runner.py::classify`); the CLI prints nothing. Each has a step-limit precedent (`STEP_LIMIT_LINE`, `turn_info["step_limit"]`, `_print_step_limit_notice`).
  - Module ceilings: `interfaces/web/app.py` 4067 and `api.py` 5053 are at their ceilings; `llm/ollama_provider.py` is 3 lines under 800, `anthropic_provider.py` 36. JS areas files are all under 800.
- Operator rulings, 2026-12-16 (design interview):
  - The cut-off notice offers Continue, like the step-limit notice, and shows live and after a reload.
  - Requests ask for the model's full output limit (no ceiling, no per-provider override setting).
  - Discord/Telegram, routines and the CLI also report a cut-off reply, mirroring their step-limit handling.
  - Squawk 0367 folds into this flight: the flight defines how a stored thinking-only reply is replayed and closes 0367.
- Anthropic's stop reasons (API docs, read 2026-12-16): `end_turn`, `max_tokens`, `stop_sequence`, `tool_use`, `pause_turn`, `refusal`, `model_context_window_exceeded`. The docs say to treat `model_context_window_exceeded` as truncated too, so the flight treats both as a cut-off. `refusal` can also end a turn with no text; it is not in this charter (candidate follow-up).
- Ollama live test (2026-12-16) not possible: the host's local Ollama (0.40.23, `lfm3:1.7b`) answers every generation with "llama-server binary not found". Ollama's cut-off reporting stays unverified; the charter already makes Ollama conditional on a live test.
- Mockup (Design canvas, GleepGlorp AI design system): https://claude.ai/artifact/SZb5VbV9BPbsaEPRTcj3JG. Option A, a centered muted line with Continue below (the step-limit pattern); option B, a hairline box under the work group at the reply's edge with an info icon and Continue on the right. Operator chose option B (2026-12-16).
- Flight Director calls (design): Ollama is out of this flight's code (no live evidence); the notice extends `App.ui.notice` (a frame and an action) rather than adding a factory; dropping an empty assistant message merges the adjacent user messages rather than relying on the API to accept them (no documentation found either way); `complete()` clamps an unrequested limit to 21,333.
- Prerequisites asked of the operator 2026-12-16: one real `GET /v1/models/claude-fable-5-2` (the operator holds the key) and signing the "Claude MAX" plan provider in again. Neither blocks the design review.
- Architect review, cycle 1 (Opus, 2026-12-16): approve with changes. Flight Director spot-checked the load-bearing claims against the tree and the SDK (plan providers pass 16,384 explicitly; `MODEL_NONSTREAMING_TOKENS`; the SDK's "consecutive turns are combined" line; `drop_earlier_thinking`'s one-for-one zip).
  - **High, five issues:**
    - The limit lookup in the swallow-all hook runs at agent build, before the plan token, with no time bound and real network in unit tests. Moved into `complete()`/`stream()` after `_before_request()`, own sentinel, 5 s timeout and no retries, negative cache, offline test fixture, INFO once per process.
    - The full limit breaks long chats on Claude models older than 4.5, and possibly on OpenRouter. Put to the operator.
    - The plan providers pass 16,384 explicitly and would stay pinned. Every default site is now listed, and the parity test compares defaults.
    - The live notice would land above the reply and with mismatched visibility. It is now sent at the settle point before `done` (the step-limit precedent) and drawn after the reply on replay.
    - The merge rule rested on a wrong premise and would misalign `drop_earlier_thinking`'s zip. The merge is dropped and the leave-out is a post-pass after it, sharing one "empty" test.
  - **Medium, folded in:** the per-model non-streaming cap for Opus 4/4.1, with a negative-control test; DD2 rewritten from the measured SDK behaviour, including OpenAI non-streaming's parse order; `message_from_sdk` to keep `anthropic_provider.py` under 800; `cut_off_reason` moved out of the codec into `llm/_stop_reason.py`; the catalog `output` section's edge rules; external sessions re-checked at use.
  - **Low, folded in:** the REST `cut_off` field; `buildContinue` takes a testid, and replay builds Continue and lets `setContinueEnabled` gate it; Citation Audit corrections; `openai-compatible` excluded explicitly; implementation branches from `main`.
  - **Suggestions:** the mock's scripted `output_tokens` was taken. The three-leg split was put to the operator and declined. Eval provenance of `max_tokens` was not taken (no eval run in this flight).
- Operator rulings, 2026-12-16 (after cycle 1):
  - The notice copy reads "…it used all {N} output tokens it was allowed."
  - Claude models older than 4.5 keep 16,384.
  - OpenRouter uses its listed limit, verified with one real long-prompt request in the HAT, falling back to 16,384 if that fails.
  - Two legs plus the HAT, not three.
- Flight Director call: the seed gains the `output` section only; `providers` are not refreshed in this flight (test churn).
- Note: the earlier Flight Director call above that "dropping an empty assistant message merges the adjacent user messages" is superseded by cycle 1 (no merge; DD4).
- Architect review, cycle 2 (Opus, 2026-12-17, the last cycle): approve with changes. Cycle-1 issues are resolved in substance, with residue folded in.
  - **High, one issue:**
    - OpenRouter's listing is risky as a raw limit: 175 of 472 models list at least half their context, so the HAT's one Claude 5.x request could not see the failure. Put to the operator.
  - **Medium, three issues:**
    - Leaving out an empty reply could hide sortie 29's unclosed-after-images shape. `unclosed_after_images` now skips such messages, with a test.
    - A `with_options` copy of the plan client re-reads `ANTHROPIC_API_KEY` (SDK `copy`), so the design now uses `wait_for` on the provider's own client.
    - OpenRouter's lookup could wait 30 s twice. It is now one fetch in the context-length pass, bounded at 5 s.
  - **Low, all folded in:**
    - The settle point's "final reply" is now a bounded helper, skipped on error.
    - The live draw order sits inside `done`, with the held frame cleared on cancel and reset.
    - The older-model rule is now `min(16,384, known limit)` with legacy `claude-<digit>` ids treated as older; other unparseable ids trust the listing.
    - The older-model check runs before any network call.
    - The seed's `output` section comes from a new `--output-only` script mode; the fable-5-2 premise is confirmed at leg design.
    - The prerequisite re-check is the operator's, not crew's.
    - Citation lines corrected.
    - Plan cache keys use `provider_config_id`.
  - **Suggestions taken:** a byte-identical request test for the post-pass; the `ImportError` guard on the SDK map; leg 1 marked high risk.
  - **Answered:** a cut-off reply's trailing content after the last kept tool call (for example a partial thinking block) is dropped too.
- Operator ruling, 2026-12-17 (after cycle 2): OpenRouter's limit is clamped per request to `min(listed, context − estimated prompt − margin)`; the HAT tests a worst-ratio model with a long prompt. This replaces the 2026-12-16 "use the listing, fall back to 16,384" ruling.
- Flight Director call: the older-model refinement (`min(16,384, known limit)`) lowers only models that reject 16,384 today and raises none, so it stays inside the operator's "keep 16,384" ruling.
- Gate re-check (2026-12-17): one design cluster (how a reply's stop reason and output limit are sourced, carried and reported); two legs plus the optional HAT, within the soft limit. No second independent cluster surfaced. Status `ready`. The operator's prerequisites (two real model-list requests, the plan sign-in) are re-checked at the HAT's start.
- Execution started 2026-12-17 (`/mission-control:agentic-workflow sortie 30`): branch `sortie/30-replies-that-run-out-of-room` created from `main` at `7455d6c2`; status `in-flight`. Phase file `.flightops/agent-crews/leg-execution.md` loaded (Developer Sonnet; Reviewer Haiku, or Sonnet on a security-sensitive diff; Accessibility Reviewer Sonnet, required because leg 2 changes the transcript).
- Leg 1 `stop-reasons-and-limits` designed. **Risk tier: high**: a shared interface (`Message`, every provider's signature) with existing consumers, a cache with freshness rules, a lookup awaited before the first token, and a request post-pass on every Anthropic call. A Developer design review runs before implementation.
- Flight Director calls at leg 1 design:
  - **The per-request clamp also covers the direct OpenAI provider**, not only OpenRouter. OpenAI's chat API refuses a prompt plus `max_tokens` over the context window, and the catalog's full limit (gpt-5 class: 128,000 of 400,000) would break long chats there too. The clamp only lowers a limit to what fits. It extends the operator's OpenRouter ruling to the same API shape and raises nothing.
  - **Clamp values:**
    - The estimated prompt is `ceil(json bytes of api messages + tool schemas / bytes_per_token × 1.15)`.
    - The value sent is `max(1,024, min(limit, context − estimate − 1,024))`.
    - The clamp applies only when the context window is known.
  - **OpenRouter's combined listing fetch is bounded at 10 s, not 5 s.** That one fetch also resolves the context window, and the listing is large. 10 s keeps the bound well under today's 30 s without risking the context lookup.
  - **`the_one/agents.md` gets leg 1's contracts in leg 1**, so docs ride with the leg that changes the code.
  - Squawk 0367's corrective action is written in leg 1, and its status is set `completed` at the flight commit.
- Leg 1 design review (Developer, Sonnet, 2026-12-17): approve with changes. There were no high issues and five medium ones, all folded in:
  - **The clamp's estimate would count base64 images as text.** It would pin any image-bearing request to the floor. Images are now removed from the byte count and charged a flat 2,000 tokens each (Flight Director call).
  - **AC4's drop rule contradicted its own example.** It is restated as one rule with six worked outcomes.
  - **Anthropic streaming's final chunk must take the post-drop tool calls from the Message**, not from locals.
  - **The catalog `output` floor wording read as no-shrink.** It is clarified to the existing context behaviour: a seed pair is kept only when upstream lacks the model, and a fetched value always wins, even when smaller.
  - **OpenRouter must override the resolve step** and never read the `openai` catalog.

  The low issues were folded in too:
  - an empty content list counts as empty;
  - `getattr` on the client in the cache key, with no single-flight (accepted);
  - `_usage_from_sdk` moves into `_stop_reason.py` with a re-export;
  - `getattr(info, "max_tokens", None)` for older SDKs;
  - AC9 is reworded, because the OpenRouter listing path is pre-existing and not covered by the new fixture.

  The reviewer's questions were answered in the leg: no window clamp for Anthropic, since 4.5 and newer accept overflow and older models are held low; a proxy `base_url` on `OpenAIProvider` keeps today's catalog behaviour. The reviewer confirmed AC11's SDK check by running it on SDK 0.96.0 (21,333 passes and 21,334 raises; for `claude-opus-4-1-20250805`, 8,192 passes and 8,193 raises). It also confirmed the seed byte-identity and the image-wire consumers are index-free.
- No second leg 1 design review. The changes are the reviewer's own proposals, written into the leg as stated, with no new mechanism beyond the image allowance. The flight-end Reviewer covers the result.
- Leg 2 `the-cut-off-notice` was designed while leg 1 was being implemented. **Risk tier: high.**
  - It changes a shared control (`App.ui.notice`) that has existing consumers.
  - It adds a new live protocol frame, with a persisted replay path.
  - It changes the turn-end settle point, at both sites.

  Its design review ran in parallel with leg 1's implementation. The review is read-only, and its citations in `codec.py` and `llm/` are re-checked after leg 1 lands.
- Flight Director calls at leg 2 design:
  - `turn_cut_off` returns the message, not the reason, because the live event needs its `visibility` and `usage`.
  - The capture point is right after `hit_step_limit`, inside the `try`.
  - New code goes through a small helper module, so `app.py` (at its 4067-line ceiling) grows as little as possible. If it still grows, its ceiling is raised by the exact count, with a reason.
- No second leg 1 design review.
- Leg 2 design review (Developer, Sonnet, 2026-12-17): approve with changes. There were no high issues. Folded in:
  - The resume settle point sends `done` before its visibility tagging. Its live event is therefore built untagged and omits `visibility`, documented and pinned by a test. Replay shows the tagged payload, and the notice draws the same either way.
  - `app.py` will grow by about 10 lines. The leg now expects the ceiling raise, with one-line call sites through `send_cut_off`.
  - The framed notice's DOM and CSS are spelled out: left-aligned flex row, reply-bubble width, no stray text nodes under `pre-wrap`, the real `App.ui.icon` API, and `set()` scoped to the body.
  - `output_tokens` is read from `msg.usage.output_tokens`.
  - The held frame is cleared in `clearLog` and on `cancelled`, and not on the agent-error frame.
  - Tests added: the reopen (`ensureOpen`) case and the two-turn replay case.
  - The lane is `contracts-chat`.
  - The CLI tracks the last assistant message.
  - The dead `anchor` option is dropped.
- No second leg 2 design review. The changes are precise specifications of the reviewer's own findings, with no new mechanism. The flight-end Reviewer covers the result.
- Leg 1 landed (Developer, Sonnet, 2026-12-17). The Flight Director spot-checked it:
  - `core.py` is untouched.
  - The seed diff is the `output` key only (62 insertions).
  - Module sizes are under 800, with no ceiling raised.
  - Leg 1's seven test files pass (303 tests, no skips).
  - The mock puts `output_tokens` in the message's usage.
- Flight Director call, the Claude 3 / 3.5 output gap. models.dev no longer lists those models, so the seed has no output row for them, and the older-model rule gives them 16,384, not their 4,096 or 8,192. No hand-edit of the seed, because:
  - It is not a regression: today they also get 16,384.
  - Anthropic has retired these models.
  - The seed is produced only by the script.

  Recorded as a follow-up candidate: an explicit legacy table, if a retired-model id is ever still served.
- The unit tier showed 17 skips against the expected 16 under NETNS. The extra skip is not in leg 1's test files. The flight-end Reviewer is asked to name it.
- Leg 2's codec and `llm/` citations were re-checked against leg 1's landed code (recorded in the leg's Citation Audit), and leg 2 was set `ready`.
- Leg 2 landed (Developer, Sonnet, 2026-12-17). Flight Director spot-check:
  - `core.py`, `platform_prompt.py` and the GleepGlorp prompt are untouched.
  - `app.py` is 4078 lines, with its ceiling raised from 4067 to 4078 and the reason recorded; the 4067 pin in `tests/test_tool_images_types.py` was updated with it.
  - Its two deviations are accepted as within the leg's intent, since each satisfies an existing guard:
    - `buildContinue(cutOff)` takes a boolean, because the testid guard accepts only literal `testid:` values.
    - A regex thousands separator replaces `toLocaleString`, because of the `toLocale*` guard.
- Flight review (Phase 2d): the Reviewer runs on **Sonnet**, because the diff touches credential-adjacent code: API-key and OAuth-token fingerprints in the output-limit cache keys, and a lookup on the plan provider's bearer client. The Accessibility Reviewer (Sonnet) runs in parallel, because leg 2 changes the transcript.
- Accessibility review (Sonnet, 2026-12-17): `[HANDOFF:confirmed]`, no blocking issues.
  - Text contrast is about 6.5:1 in the dark theme and about 5.9:1 in the light theme.
  - The frame is decorative.
  - The notice is announced through the message log (`role="log"`, `aria-live="polite"`), and the icon is `aria-hidden`.
  - After a click, Continue hands focus to the composer.
  - The row reflows at 320 px and at 200% text.
  - Non-blocking, and pre-existing in the step-limit Continue: focus can fall to body if a focused Continue is removed by a log wipe, or disabled while focused. Not taken in this flight.
- Flight code review (Reviewer, Sonnet, 2026-12-17): `[HANDOFF:confirmed]`, no blocking issues. The Reviewer ran:
  - the full unit tier under the loopback netns: 14,512 passed, 17 skipped, 0 failed;
  - the full unit tier without it: 14,517 passed, 12 skipped;
  - the static guards;
  - the flight's new test files.

  Its findings:
  - **Security:** cache keys hold only a 12-character sha256 fingerprint, or `provider_config_id`. No secret is logged or stored. The lookup uses the provider's own client, after `_before_request`.
  - **The extra skip (17 against 16) is not this flight's.** The netns run maps to uid 0, so five root-only skips fire: `test_autostart.py:509`, `test_kb_walk.py:192`, `test_kb_watcher.py:428`, `test_packaging_apprun.py:186` and `test_test_history_matching.py:517`. Sortie 27's autostart test is the likely newcomer, so CLAUDE.md's "16 under NETNS" is probably one out of date. Recorded as a follow-up candidate, not edited here.
  - **Non-blocking, possibly redundant tests.** These are judged from names only:
    - `test_output_limits.py`: the listing-path pair, and the OpenAI clamp case that repeats the long-prompt and streaming cases;
    - `test_stop_reason.py`: the four mock scripting tests, and the three Anthropic cases that overlap the `message_from_sdk` tests.

    **Flight Director call: not taken.** They are millisecond unit tests, the overlap is unconfirmed, and a fix pass would cost another full gate. Recorded for the debrief.
- Commit prepared (Flight Director, 2026-12-17):
  - Both legs set `completed`, and both checked off in the spec.
  - Squawk 0367 set `completed`, with its Sign-Off naming this flight's Reviewer.
  - The flight stays `in-flight`: the optional HAT and `make gate-full` remain.
- Committed `e95d4b92` ("sortie/30: Replies that run out of room": 53 files, pre-commit hook passed). The Flight Director checked that no secret or local file was in it. Pushed, with the pushed head equal to `e95d4b92`. Draft PR #440 opened, with both autonomous legs checked off.
- `make gate-full` started in the background on 2026-12-17 (`THE_ONE_TEST_NETNS=1`, `TEST_TIMEOUT=3600`). No other test process was running; the load was about 4.6, from other sessions. **Result: passed** (exit 0).
  - Unit tier: 14,512 passed and 17 skipped (the root-only skips explained above).
  - Browser: 26 lanes in Chromium and WebKit, all rc=0, every lane under its budget, total wall 2,083 s (`PARALLEL_RESULT rc=0 ... failed=-`).
  - Merge is no longer waiting on the full gate.
- Operator ruling, 2026-12-17: **the optional HAT is skipped**; go to the debrief. Consequences:
  - The real Anthropic `models.retrieve` lookup (API key and plan), the plan token's permission to list models, and the OpenRouter per-request clamp on a real worst-ratio model are verified only against stubs.
  - The external prerequisites (the two real model-list requests and the "Claude MAX" re-sign-in) stay unverified.
  - The lookup fails open to the catalog and then 16,384, so a wrong premise costs the raise, never the request.
- Flight landed (2026-12-17):
  - Both autonomous legs `completed`, and the HAT skipped.
  - The docs were updated within the legs: `the_one/agents.md`, the connectors README, the app guide, the UI inventory and the test-id registry. No new command, endpoint or configuration needs a `CLAUDE.md` or README change.
  - Status `landed`. Next: `/mission-control:flight-debrief sortie 30`.
- Debrief (Flight Director, 2026-12-17):
  - The Developer interview included a fresh `make test-unit`: 14,517 passed, 12 skipped, no flakes. The Architect also ran a debrief design review. The operator interview was skipped: the log is complete, and the one open call (the HAT) was the operator's.
  - Charter criteria 1 and 3 are met. Criterion 2 is met in code; its named real-provider verification is open because the HAT was skipped.
  - Squawks logged under the "fewer check-ins" rule: 0511 (older Claude output limits), 0512 (log the clamp's inputs) and 0513 (OpenAI's deprecated `max_tokens` key). Squawk 0505 is already open.
  - The refit-and-retry on a context-length error needs design, so it stays a debrief recommendation.
  - Flight set `completed`. Debrief: [flight-debrief.md](flight-debrief.md).
- Gate note: leg 1's standard gate reported a FULL change (`tests/conftest.py`). `make gate-full` runs before merge, once the flight's code is complete.
- Follow-up candidates noted: Ollama cut-off reporting (once a local Ollama can run a model); `refusal` as another way a reply can end with no text; OpenAI's `max_tokens` wire key on newer models (unverified, predates this flight).

---

## Leg Progress

### stop-reasons-and-limits

**Status**: landed (not committed)

**Changes Made**
- `Message.stop_reason` + `Message.assistant(stop_reason=)`, codec pair (emit-when-non-None); new `llm/_stop_reason.py` (normalizers, `cut_off_reason`, `log_cut_off`, `drop_unfinished_blocks`, `message_from_sdk`, `_usage_from_sdk` moved and re-exported from `anthropic_provider`); both Anthropic block loops replaced by `message_from_sdk`, the stream chunk takes `tool_calls`/`usage` from the built Message.
- OpenAI/OpenRouter: `finish_reason` read first, last call dropped before `json.loads` (non-streaming) / highest index dropped (streaming), WARNING through `_stop_reason`. Mock accepts `stop_reason` and `output_tokens` in both construction sites.
- Empty-assistant rule: `_image_wire.is_empty_assistant_api` + `builds_empty_assistant`; post-pass in `_build_kwargs`, `_strip_thinking_blocks`, `drop_earlier_thinking`, `unclosed_after_images`. Squawk 0367 Corrective Action and Verification written (status left `open`).
- New `llm/output_limits.py` (lookup, caches, TTL, INFO line, `_fetch_live` seam, estimate and `fit_max_tokens`); `anthropic_provider` (`_resolve_output_limit`, `_is_older_model`, non-streaming clamp with guarded `MODEL_NONSTREAMING_TOKENS` import), plan provider `_output_cache_key`, OpenAI `_resolve_output_limit`/`_fit_max_tokens` (`clamp` keyword through the `partial`), OpenRouter one-pass `get_model_limits` (bounded 10 s) + `_listed_output_limit` in `_init_provider_state`. All `max_tokens` defaults `int | None = None` (Ollama unchanged).
- Catalog: `output_limit_for`, `project_raw_output`, `_iter_model_entries` (shared walk; `project_raw` now uses it), `_get_seed`, `_reset_for_tests(catalog, seed=)`, `refresh_catalog_cache` writes `output` with the per-pair seed floor; `scripts/refresh_model_catalog.py --output-only`; seed regenerated with it (git diff: 62 insertions, 0 deletions, only the `output` key).
- `tests/conftest.py::_output_limits_isolation` (autouse); new `tests/test_stop_reason.py`, `test_empty_assistant.py`, `test_output_limits.py`, `test_model_catalog_output.py`; parity test compares defaults; `test_anthropic_thinking_model.py::test_thinking_only_assistant_message_is_dropped` updated (the first attempt now also leaves the message out: it pinned the 0367 behaviour). `the_one/agents.md` section "Stop reasons and output limits (sortie 30)".

**Notes**
- Gate query: "LLM provider request building and reply parsing: Anthropic, OpenAI and OpenRouter now send a per-model max_tokens and record a stop reason on every assistant message; chat messages are stored with a new stop_reason field; empty assistant messages are left out of Anthropic requests; a chat turn failing to start, a reply missing from the transcript, or a provider model list or context window failing to load"
- `standard gate: capped: 82 item(s) of at most 100 (floor 26, edited 0, change 7, in-file 0, query 40, score 9)`; no `left out:` line printed. Unit tier 14487 passed, 17 skipped (expected 16 under NETNS: one more than expected, not investigated); capped browser set passed (3 lanes, rc=0). Last line: `FULL change (harness or build file changed: tests/conftest.py (rule full-suite-harness))`: **run `make gate-full` before merge.**
- Falsified (fix removed by edit, test failed, fix restored by edit): drop rule (pure function, Anthropic complete and stream, OpenAI non-streaming and streaming: 12 tests failed); empty-assistant post-pass (3 tests failed); non-streaming clamp (3 tests failed, incl. `test_complete_clamps_a_128000_limit...` raising the SDK's ValueError). The 21,334 control is itself a negative control on the SDK: it raises on the same client the clamp test passes on (passing, nothing to remove). Not falsified: the lookup/cache/INFO/TTL tests, the OpenAI clamp tests, the catalog tests, the codec tests, the plan-provider token-order test (no fix removed).
- Thinking block cut at `max_tokens`: no real signature. Read from `anthropic/lib/streaming/_messages.py:492-494`: `signature` is set only by `signature_delta`, which arrives at the end of the block, so a block cut mid-thinking keeps the empty signature it was created with (from source, not observed live). The drop rule holds either way.
- `claude-fable-5-2` 128,000 comes from an **exact** `claude-fable-5-2` entry in the seed's `output` section (models.dev), not the `claude-fable-5` prefix.
- The regenerated seed has no output row for Claude 3 / 3.5 models (models.dev no longer lists them), so `claude-3-5-haiku-20241022` resolves 16,384 in production, not the 8,192 the operator ruling assumed; the older-model tests inject a catalog row. Flag for the Flight Director.
- Final line counts: `anthropic_provider.py` 744 (was 764), `base.py` 750 (was 742), `openai_provider.py` 413 (was 361), `model_catalog.py` 618 (was 544). No ceiling raised (`test_python_module_size.py` passes).
- OpenRouter test seam `THE_ONE_OPENROUTER_TEST_MODELS_JSON` entries without `top_provider` are read defensively (`getattr` + `isinstance(dict)`). `tests/browser` asserts no request `max_tokens`.

### the-cut-off-notice

**Status**: landed (not committed)

**Changes Made**
- `_stop_reason.turn_cut_off(messages, start) -> Message | None`; `codec.cut_off_event(msg)` and the replay emit after the cut-off reply's events; `interfaces/web/_cut_off.py::send_cut_off(send, session, msg)`; `app.py`: initialiser, capture after `hit_step_limit`, send at both settle points (resume one built from the untagged message, so no `visibility`), `turn_info["cut_off"]`, REST `"cut_off"`.
- `App.ui.notice` `framed` and `action` (+ CSS tokens only); `transcript.js` `addCutOffNotice` and a shared `buildContinue(cutOff)`; `turn-frames.js` holds the frame (`state.pendingCutOff`, in `instance.js`) and draws at `done`; `turn-work.js` draws on replay with `withContinue: isLastTurn`.
- Connectors `CUT_OFF_LINE`/`send_cut_off_line` (shared `_send_stop_line`), inbound send after the persist; routines `classify`; CLI `_print_cut_off_notice`. Docs: inventory row, testid registry, `agents.md`, connectors README, app guide (`agents.md` guide topic, trimmed two phrases to stay under 600 words).

**Notes**
- Gate query: "The chat transcript now draws a framed 'reply ran out of room' notice with a Continue button after a cut-off reply, live and after a reload; App.ui.notice gained a framed option and an action; the step-limit Continue button was refactored to share one builder; the web turn end sends a new cut_off frame before done; connector, routine and CLI turn endings report a cut-off. Could break: the step-limit notice and its Continue, the chat reply order, proposal cards and receipts placement, session replay events, the REST chat response, connector delivery"
- `standard gate: capped: 83 item(s) of at most 100 (floor 26, edited 0, change 7, in-file 0, query 40, score 10)`; no `left out:` line. Unit 14512 passed, 17 skipped; capped browser set rc=0. First gate run failed two unit tests (a `toLocaleString` date-getter guard, and `test_tool_images_types.py`'s 4067 pin on `app.py`), both fixed; second run green. Last line: `FULL change (... tests/conftest.py (rule full-suite-harness))`: **run `make gate-full` before merge.**
- Deviations: (1) `buildContinue(cutOff)` takes a boolean, not `(testid, className)`: the testid guard needs literal `testid:` values. (2) The count uses a regex thousands separator, not `toLocaleString('en-US')`: `test_time_getters_static` flags `toLocale*` (same output, `16,384`).
- `app.py` is 4078 lines; ceiling raised 4067 to 4078 in `test_python_module_size.py` ("S30: cut-off settle send"), and the 4067 pin in `tests/test_tool_images_types.py` to match.
- Falsification (fix removed by edit, restored by edit): live order (draw at the frame instead of `done`): yes, 1 failed; replay draw (disabled): yes, 7 failed; settle send and codec emit: yes, 3 failed; latest-turn-only: partly. `isLastTurn` alone is not falsifiable because `addCutOffNotice` and the replayed user bubble both call `dropContinue()`; with the user-bubble drop removed too, the older-turn test fails when `withContinue` is always true, and passes with `isLastTurn` restored (so it is the guard then). Not falsified: notice-contract tests, connector/CLI/classify tests, the proposal-order test, REST tests, `turn_cut_off` test, the other flow tests (context window, blocked, reopen, frame-from-elsewhere, normal reply).
- Browser lanes: `test_ui_notice_contract.py` in `contracts-chat` (both engines, passed with `THE_ONE_REQUIRE_WEBKIT=1`); `test_flow_chat_cut_off.py` (new, no lane edit: falls in `chats`) and the added test in `test_flow_chat_proposals.py` (`gleepglorp-chat`).

---

## Decisions

---

## Deviations

---

## Anomalies

---

## Session Notes
