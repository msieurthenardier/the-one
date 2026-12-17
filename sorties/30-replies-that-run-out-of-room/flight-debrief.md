# Flight Debrief: Replies that run out of room

**Date**: 2026-12-17
**Flight**: [Replies that run out of room](flight.md)
**Status**: completed (landed 2026-12-17; debriefed on the branch, PR #440)
**Duration**: 2026-12-16 (charter, design, two Architect cycles) – 2026-12-17 (two legs, flight review, `make gate-full`, debrief)
**Legs Completed**: 2 of 3. The two autonomous legs (`stop-reasons-and-limits`, `the-cut-off-notice`) are done; the optional `uat-and-alignment` HAT was skipped by the operator.
**Plugin version**: mission-control 1.2.6

## Outcome Assessment

### Objectives Achieved
A reply that hits its output limit no longer ends a chat silently, and requests now send each model's own output limit instead of a fixed 16,384.
- **Stop reason carried.** `Message.stop_reason` (`"max_tokens"` or `"context_window"`) is set by the Anthropic (API key and plan), OpenAI and OpenRouter providers, stored through the codec pair, and logged once as a WARNING (`the_one/llm/_stop_reason.py`). The frozen `the_one/agent/core.py` is untouched (DD1).
- **Every turn-ending surface reports it.** These are:
  - the transcript, with a framed `App.ui.notice` and Continue on the latest turn, live and after a reload;
  - the REST `cut_off` field;
  - a Discord/Telegram line;
  - a routine run's reason, "The reply ran out of room.";
  - a dimmed CLI line.
- **Per-model output limits.** The lookup order is the provider's live listing, then the models.dev catalog's new `output` section, then 16,384 (`the_one/llm/output_limits.py`). The exceptions:
  - Claude models older than 4.5 are held at `min(16384, catalog)` with no network call.
  - OpenAI-format requests (OpenAI and OpenRouter) are clamped per request to fit beside the prompt.
  - Non-streaming Anthropic calls stay under the SDK's 10-minute ceilings (DD8).
- **Squawk 0367 closed.** An assistant message with no text and no tool calls is left out of later Anthropic requests. This runs as a post-pass after `drop_earlier_thinking`, and it also handles sortie 29's `unclosed_after_images`.

### Charter Success Criteria
| Criterion | Result | Note |
|---|---|---|
| **A cut-off reply says so** (notice live and after reload, WARNING; Anthropic API key and plan, OpenAI, OpenRouter; Ollama only if a live test shows it reports the cap) | **Met** | Verified by unit tests on all three provider families and by 9 browser flows (`tests/browser/test_flow_chat_cut_off.py`) plus the notice contract in both engines. Ollama was out of scope: no live Ollama could run a model, so its `done_reason` stays untested. |
| **Each model gets its own limit** (listing, then catalog, then 16,384; proof: a `claude-fable-5-2` request carries 128,000; older Claude stays at 16,384; OpenRouter clamped per request, verified with one real long-prompt request in the HAT) | **Met in code, not verified against real providers** | The resolution order, the older-model rule and the clamp are pinned by unit tests against stubbed listings. `claude-fable-5-2` resolves to 128,000 from the seed's exact entry even if the live listing fails. **The charter's own verification step, a real long-prompt OpenRouter request in the HAT, did not happen** (operator skipped the HAT). Neither did the real Anthropic `models.retrieve` call with the API key or the plan token. |
| **Non-streaming calls keep working** | **Met** | `complete()` clamps an unrequested limit to `min(resolved, 21333, MODEL_NONSTREAMING_TOKENS)`. The test reproduces the SDK 0.96.0 check with a negative control, so it cannot pass vacuously. |

## What Went Well
- **Architect design review caught the expensive mistakes on paper.**
  - Cycle 1 corrected the DD4 merge premise and the live ordering and visibility of the cut-off event.
  - Cycle 2 caught the interaction with sortie 29's `unclosed_after_images`.
  - Every one would have been a fix pass or a broken transcript if found in code.
- **DD1 held completely.** No change to `core.py`. A single predicate (`cut_off_reason` / `turn_cut_off`) feeds the web layer, connectors, routines and the CLI without any database import.
- **Consolidation paid for the new code.** `message_from_sdk` replaced two near-duplicate Anthropic block loops, and `anthropic_provider.py` went from 764 to 744 lines. `_iter_model_entries` removed a repeated catalog walk.
- **Fail-open lookups, done consistently.** Each lookup:
  - is a bounded live call;
  - keeps a negative cache with a TTL;
  - logs one INFO line per process naming the source;
  - has cache keys that hold only a 12-character fingerprint, which the flight Reviewer confirmed.
- **Falsification discipline.** Leg 1 removed its fix and saw 12 tests fail before restoring it.
- **Parallel leg design.** Leg 2's design review ran while leg 1 was being implemented, then got a citation re-check against leg 1's result. It cost no rework.
- **Clean gates first time at the flight level.**
  - Flight review: `[HANDOFF:confirmed]`, no blocking issues.
  - Accessibility review: confirmed, with contrast about 6.5:1 (dark) and 5.9:1 (light).
  - `make gate-full`: all 26 lanes passed in both engines on the first run.

## What Could Be Improved

### Process
- **The external premises were never actually checked** (Important). The flight design applied the sortie 17 lesson ("an external premise gets one real request at design") by naming three operator-only requests as HAT prerequisites. Crew cannot use the operator's keys, so the requests moved into an optional leg, and that leg was skipped. The lesson produced a listed prerequisite, not a verification. A premise that a success criterion names as its proof should be checked at design with the operator driving, or should block `landed`.
- **A design change landed after the last Architect cycle** (Important). At leg 1 design the Flight Director extended the OpenRouter clamp to direct OpenAI, set the clamp constants (1,024 floor, 1,024 margin, factor 1.15), raised the OpenRouter bound from 5 s to 10 s, and added the 2,000-token image allowance. The leg 1 design review (a Developer) and the flight Reviewer saw these; no Architect did. Each was sound, but the clamp is now the safety on every long OpenAI-format chat (see Technical).
- **Static guards were found by implementation, not design** (Minor). The literal-testid guard forced `buildContinue(cutOff)` to take a boolean, the `toLocale*` guard forced a regex thousands separator, and the 4067 pin in `test_tool_images_types.py` failed the leg 2 Developer's first gate. All cheap, but all discoverable by reading the guards at design.

### Technical
- **The OpenAI-format clamp is a safety, not a fallback** (Important). The lookup side fails open: a failed listing degrades to the catalog, then 16,384. The clamp side does not.
  - It rests on a byte-based estimate, `ceil(bytes / bpt × 1.15) + 2000 per image`, never checked against a real tokenizer or a real request.
  - If the estimate undercounts, a long chat on a model whose output limit nears its context window gets a context-length 400. Before this flight, the same chat sent 16,384 and worked.
  - Mitigations: a real long-prompt check, a refit-and-retry on a context-length error, or at least logging the clamp's inputs once so the first failure can be diagnosed.
- **The older-model rule has no rows to work with** (Minor).
  - The seed's `output` section holds 16 Anthropic rows, all Claude 4.5 or newer. Every older id, from Claude 3 to Claude 4, resolves to `output_limit_for(...) = None` and so to 16,384. This was checked at debrief.
  - That is harmless for Claude 4 and 3.7, whose limits are higher. Claude 3 Haiku and Opus (4,096) and 3.5 (8,192) are sent more than they accept, which is also the behaviour before this flight.
  - The unit tests that inject rows overstate production behaviour. Squawk 0511.
- **`app.py` ceiling raised again** (Minor, recurring). It went from 4067 to 4078 for the settle-point send, which was planned. It is the latest of several consecutive flights to raise this ceiling. The turn-settle block in `_process_and_broadcast` keeps growing and is a candidate for extraction.
- **Pre-existing, noticed this flight:**
  - The OpenAI provider sends `max_tokens` (`the_one/llm/openai_provider.py:200`, `:283`, unchanged since `474b2e21`). The installed OpenAI SDK 2.32.0 documents that key as deprecated and "not compatible with o-series models". Squawk 0513.
  - Ollama and the `openai-compatible` type stay silent on a cut-off.
  - A `refusal` stop reason is another way a reply can end with no text.
  - Focus can fall to the page body when a focused Continue is removed or disabled. This is shared with the step-limit Continue.

### Documentation
- The docs were updated in the legs: `the_one/agents.md` "Stop reasons and output limits (sortie 30)", the event table row, the connectors README, the app guide, the UI control inventory and the test-id registry. That includes the resume path's missing `visibility` (`agents.md` line 2221).
- `CLAUDE.md` "16 under `THE_ONE_TEST_NETNS=1`" is out of date: it has been 17 since sortie 27. This is squawk 0505, open since the sortie 28 debrief.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|---|---|---|
| OpenAI direct joined the OpenRouter clamp at leg design | Same API shape; the catalog's gpt-5-class limit of 128,000 against a 400,000 context would break long chats | Yes. State "never send more than fits beside the prompt" as one provider-neutral rule, with Anthropic 4.5+ as the documented exception. |
| OpenRouter listing bound 10 s, not 5 s | One fetch also resolves the context window, and the listing is large | Yes. Measure a shared listing's latency at design. |
| 2,000-token allowance per image in the estimate | A base64 byte count would pin every image request to the floor and undo sortie 29 | Yes. Any token estimate must say how images and tool schemas count. |
| `buildContinue(cutOff)` takes a boolean | The test-id guard accepts only literal `testid:` values | No (local). Check static guards at design. |
| Regex thousands separator instead of `toLocaleString` | The `toLocale*` guard | No (local). |
| The resume settle's live event has no `visibility` | It is built from the not-yet-tagged message; the replayed event has it | No. Documented and pinned by a test; the notice draws the same. |
| `app.py` ceiling 4067 → 4078 | The settle-point send | No. Extract the turn-settle block instead (Recommendation 4). |
| The HAT skipped | Operator's call at landing | n/a. It leaves criterion 2's real-provider check open. |

## Key Learnings
- A prerequisite only the operator can perform is a design-time task for the operator, not a HAT precondition. Otherwise it becomes advisory.
- When a design adds a clamp, say whether it fails open. A lookup that degrades and a clamp that can cause a 400 are different risks, and the second needs real traffic or a retry.
- Reading the project's static guards (the test-id literal guard, the `toLocale*` guard, the module ceilings and pins) during leg design is cheap. It saves a gate run.
- Event-from-stored-message works well. The event is built once in the codec, sent at the settle point and replayed from history, so the live and replay paths cannot drift apart. It is worth reusing for any new transcript notice.

## Test Metrics
Sources are named for each number. The browser numbers reuse the flight's `make gate-full` on `e95d4b92`, since only sortie Markdown changed after it. That gate ran with a 1-minute load of about 4.6 from other sessions, so its lane times are reference only. The unit tier was also run fresh at debrief.

| Run | Numbers | Source |
|---|---|---|
| `make gate-full` on `e95d4b92`, unit tier (netns) | 14,512 passed, 17 skipped, 127 warnings, 177.09 s | gate log |
| Same run, browser | `PARALLEL_RESULT rc=0 total=2083s lanes=26 engines=chromium,webkit failed=-` | gate log |
| Same run, slowest lanes (wall s / budget) | layout 552/780, contracts-controls 408/540, routing 359/810, agents 358/780, agent-tabs 334/750, chats 325/540 | gate log, reference only |
| Same run, tightest margins | connectors 180/210, contracts-widget-lifecycle 97/150, contracts-widget 222/300 | gate log, reference only |
| Debrief `make test-unit` (no netns) | 14,517 passed, 12 skipped, 0 failed, 176.82 s; no flakes | debrief Developer, fresh run |
| Leg 1 standard gate | 14,487 passed, 17 skipped | flight log |
| Leg 2 standard gate | 14,512 passed, 17 skipped | flight log |

- **Comparison:**
  - Sortie 29 gate-full: 14,368 passed, 17 skipped, 182.09 s.
  - Sortie 28: 14,141 passed.
  - Sortie 27: 14,107 passed, 157.6 s.
  - This flight adds 144 unit tests (six new files and additions to existing ones). Unit wall time is flat (177 s against 182 s), so the new tests cost nothing visible.
- **Netns and plain runs are the same suite.** 14,512 + 17 = 14,529 = 14,517 + 12. The five extra skips under netns are root-only tests that skip at uid 0, not drift.
- **Browser:** this flight added one browser file with 9 tests in the `chats` lane, which stayed well under budget. The 2,083 s total is not comparable to sortie 27's 3,490 s (a far heavier load) or to sortie 29's cancelled run. Lane budgets: not measured this flight, since there was no quiet-host `make gate-release`.
- **Redundancy:** the flight Reviewer flagged possible duplicates from their names. The debrief Developer read the bodies and found none worth removing. The OpenAI clamp test is the only one that builds a real `OpenAIProvider`, and the streaming and mock tests each cover a distinct path. The only mergeable case is `listing_wins` into the parametrised 4.5-and-up test, which is trivial. No existing test was made obsolete; the 0367 pin in `test_anthropic_thinking_model.py` was inverted, not deleted.

## Methodology Observations
Plugin version 1.2.6 for all of these.

1. **sortie, Plan step 4 (flight design) and agentic-workflow Phase 2b (HAT legs): an external premise ended up only in an optional leg.**
   - What happened: the design named three operator-only requests as proof of the external premises: Anthropic `models.retrieve` with the API key and with the plan token, and an OpenRouter worst-ratio long prompt. Crew cannot use secrets, so they became preconditions of the optional HAT, and the operator skipped the HAT at landing.
   - Expected: guidance that a premise a success criterion names as its proof is verified at design with the operator, or blocks `landed` if it is still open.
   - Cost: charter criterion 2 is met in code but its named verification is open. No rework.
2. **agentic-workflow, Phase 2a (leg design): a design decision was extended after the last Architect cycle.**
   - What happened: leg design applied DD7's OpenRouter clamp to direct OpenAI and set its constants. The skill routes leg design review to a Developer, so no Architect saw the extension.
   - Expected: a prompt to route back to the Architect when leg design extends a design decision to a new provider or surface.
   - Cost: none observed. The extension was sound, and the flight Reviewer covered the code. The flight's main residual risk sits in it.
3. **sortie, qualification and Plan step 5: the work sat at the top of what a sortie carries.**
   - What happened: one outcome and one decision cluster (how the stop reason and output limit are sourced, carried and reported), but 53 files, about 4,400 inserted lines, a folded-in squawk, three provider families plus a catalog, and every turn-ending surface. Cycle 1 raised five High issues and cycle 2 one more; one operator ruling replaced an earlier one.
   - The step 5 re-check passed: two legs plus a HAT, and no second cluster.
   - Expected: a size signal at qualification, for example "a shared interface plus a new external lookup plus a new UI surface", that suggests a two-flight mission.
   - Cost: none in rework. Recorded as a data point.
4. **agentic-workflow, Phase 2a: leg 2's design review ran in parallel with leg 1's implementation.** It was followed by a citation re-check. It worked with no rework. A data point.
5. **flight-debrief, Phase 2 (test metrics): the crew file's reuse rule handled a loaded-host gate.** The counts were reused, the lane times recorded as reference only, and the unit tier run fresh. It worked as written. A data point.

## Recommendations
1. **Check the OpenAI-format clamp against real traffic before the next release** (Important). Either the operator runs one long-prompt request on a worst-ratio OpenRouter model on a dev instance, or a small follow-up adds a refit-and-retry on a context-length error. Either way, log the clamp's inputs, meaning the estimate, the window and the sent value, once per process, so the first real failure can be diagnosed. The retry is a design decision (when to refit, by how much, whether to tell the user), so it belongs to the next flight that touches the LLM layer.
2. **Run squawk 0505** (Minor, overdue). It changes `CLAUDE.md`'s netns skip count to 17, which it has been for four flights.
3. **Give the older-model rule a small legacy table** (Minor): 4,096 for Claude 3 Haiku and Opus, 8,192 for 3.5 Haiku and Sonnet. Without catalog rows they resolve to 16,384, which those models reject.
4. **Extract the turn-settle block from `_process_and_broadcast`** before the next flight that adds a settle-point event. Otherwise the `app.py` ceiling rises again (now 4078).
5. **In flight design**, state provider-neutral invariants once. Say how any token estimate counts images and tool schemas, and read the static guards and size pins the change will meet.

## Action Items
- [ ] Decide, before the next release, how to check the OpenAI-format clamp: an operator long-prompt request on a dev instance, or a refit-and-retry follow-up (Recommendation 1).
- [ ] Squawk 0505 (already open): `CLAUDE.md` netns skip count to 17.
- [ ] Squawk 0511: an explicit legacy output-limit table for Claude 3 and 3.5 (Recommendation 3).
- [ ] Squawk 0512: log the OpenAI-format clamp's inputs once per process.
- [ ] Squawk 0513: the OpenAI provider sends the deprecated `max_tokens`. The installed SDK 2.32.0 documents it as "not compatible with o-series models", so the official OpenAI endpoint should send `max_completion_tokens` (pre-existing, `openai_provider.py:200`, `:283`).
- [ ] Future flight or sortie: cut-off reporting for Ollama (needs a live Ollama run), and `refusal` as a no-text ending.
- [ ] Future flight: extract the turn-settle block from `app.py` (Recommendation 4).
