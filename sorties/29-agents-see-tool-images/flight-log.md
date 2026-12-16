# Flight Log: Agents see tool images

**Flight**: [Agents see tool images](flight.md)

## Summary
Charter agreed 2026-12-15 (operator). Flight design in progress.

### Flight Director Notes
- Origin: a discussion of computer use (2026-12-15) narrowed to two building blocks, image tool results and voice; the operator chose image tool results in isolation. OpenAI's Skydive (announced 2026-12-14: live desktop video instead of a screenshot loop, no API) was read for ideas; it changes nothing here.
- Qualification: one outcome (agents see and can show the images their tools return), one design cluster (how an image result travels: type, provider shapes, storage, context, deletion, display), one flight, no new subsystem (a shared-interface change to `ToolResult`, allowed for a sortie with design review). No overlap with open sorties 12 (planning) and 25 (ready); no active mission.
- Operator rulings, 2026-12-15: accept the secret-in-a-screenshot risk and document it; store images downscaled with the chat; the agent can show an image in its reply, no thumbnail in the tool card; try-then-fall-back for models that can't see images; images go with every chat-deletion path, no orphans, secure delete.
- Flight Director recommendation carried into design: images live in SQLite in their own table tied to the chat by a foreign key (cascade plus `secure_delete` and the WAL checkpoint), not loose files; clearing messages and the retention sweep, which keep the chat row, delete images no stored message refers to.
- Architect risk to examine: replacing older images with placeholders edits the history sent to the model; check against prompt caching and preserved thinking on current Claude models (`the_one/llm/anthropic_provider.py` replays thinking blocks).
- Code interrogation (three read-only explorers, Sonnet, 2026-12-15): LLM layer and providers; chat persistence and every deletion path; transcript rendering and display. Corrections carried into the spec: the live `chat_sessions` table has no FK to `agents` (v5 dropped it), `/reset` is a seventh clear path, and `checkpoint_wal` runs only after agent delete. `app.py`, `repositories.py` and `mcp/client.py` sit exactly at their module-size ceilings.
- Operator rulings, 2026-12-15 (design): the model's image window is the current turn (DD5); the show instruction lives in the placeholder text, tool-result text with no eval run (DD12).
- Mockup (Design canvas, GleepGlorp AI design system): https://claude.ai/artifact/CNiRMq3nTKEDnhZbx6w13N. Operator chose Option B (compact 320 px preview card with a View button) and the in-app viewer, and asked for zoom and pan controls in it (2026-12-15). Charter criterion 4's last sentence reworded at the operator's agreement: the not-available state covers a wrong id or a failed load ("Image not available" with the id), since no deletion path leaves a reply showing a deleted image.
- Architect review, cycle 1 (Opus, 2026-12-15): approve with changes. High: DD6's in-memory trigger misses every reload (`_restore_session` rebuilds from the database), so it became a stateless rule in the Anthropic request build with the codec metadata in leg 1; the frozen `core.py` needed recorded approval, and the image window moved out of core into a request-build rule; image BLOB deletes could hold the write lock past the chunk budget, so batches and a cap. Medium: a broad fall-back trigger, more module ceilings (`schema.py`, `api.py`), two missed paths (the WebSocket delete, the PUT save), WAL in the repository, sortie 16's no-streaming-draw rule, per-request image budgets. All folded into the spec.
- Operator rulings, 2026-12-15 (after cycle 1): the one `_execute_tool` branch in `core.py` is approved; a cap of 50 stored images a chat; three legs plus a HAT (one past the soft limit, a single design cluster, so it stays a sortie); the tool card shows the placeholder line as is.
- Flight Director call: an agent with Rich visuals off still renders `image` blocks (the switch governs prompt text, and this feature adds none). Squawk candidate for the debrief: existing thinking-prefix drift (the date line rebuilt on every restore; `search_tools` changing the tools mid-turn), which the Architect flagged and this sortie does not fix.
- Architect review, cycle 2 (Opus, 2026-12-15, the last): approve with changes; the cycle-1 high issues resolved in substance. New high: the broad fall-back trigger could mark a vision model blind after a timeout (narrowed to 400/415/422 and Ollama 500, the turn's first image request only, never remembered for a vision-reporting or Anthropic model); memory freeing and the byte reload were in the wrong places (freeing at turn start; `load_turn_bytes` after decode; Anthropic sends stored images only). Medium: an unclosed tool loop under DD6 (probe, stateless fix if needed); image batches vs the sweep's revive re-check (cascade inside the chunk on chunked paths); the unreferenced delete moved out of the save transaction, with `update` deriving referenced ids itself. Low: one checkpoint per operation; governor truncation vs the image marker; leg items. All folded in. One operator question raised: DD6's cost.
- Operator accepted DD6's cost (2026-12-15): in a chat that has had a tool image, Claude no longer sees its earlier turns' reasoning, and each turn misses the cache for the previous turn's part.
- Gate re-check: one design cluster (an image's path from tool to model, storage and transcript); three legs plus a HAT, one past the soft limit, accepted by the operator rather than split. Status `ready` (2026-12-15).
- Execution start (2026-12-15, `/mission-control:agentic-workflow sortie 29`): `origin/main` re-checked (still `cf27f581`, sortie numbering unchanged, 28 is the latest); branch `sortie/29-agents-see-tool-images` created; status `in-flight`. Crew file `leg-execution.md` loaded and well-formed.
- Leg 1 `images-reach-the-model` designed. DD7 premises settled at leg design: OpenAI-format tool messages are text-only (`openai` 2.32.0 types), so the extra user message stands; OpenRouter's cached model list has no modalities, so it relies on try-then-fall-back. Risk tier **high** (a shared interface across every provider, replayed thinking, the frozen loop): design review by a Developer (Sonnet) before implementation.
- The DD6 live probe (`prefix_mismatch_behavior: "error"`, an unclosed tool loop, a mid-turn rejoin) needs a Claude credential, which only the operator handles; the Flight Director runs it at the HAT's start on the operator's scratch provider. Leg 1 implements the unclosed-loop guard (Architect cycle 2, M1) without waiting, as it is cheap and safe.
- Leg 1 design review (Developer, Sonnet): approve with changes; references and call-site claims held. Folded in:
  - **High:** OpenRouter reportedly answers image input to a text-only model with a 404. A 404 now triggers the fall-back for OpenRouter only when its message mentions image or modality input; the match makes it harmless if the report is wrong.
  - **Medium, three issues:**
    - After a successful Anthropic retry without images, the rest of the turn was undefined. Decision: the provider marks that request's images `withheld`, an in-memory flag that is never stored and is not a clearing of `data` (which leg 2's save still needs). Anthropic models are never remembered as unable to see images.
    - The unclosed-loop path could send an empty assistant message; it now runs the same post-filter.
    - The retry wrappers: an `_once(images_on)` shape with expected line counts, and final counts to be reported.
  - **Low:** MCP mechanism (a): rebuild from `raw` in `_tool.py`, with a sentinel that tool text cannot forge. A concrete 40 MP pixel limit, Pillow's bomb error, transparency composited onto white, mapping that skips system messages, and the import line.
  - No second design review: the changes clarify the spec and settle two decisions inside an unchanged structure.
- Leg 1 landed (Developer report checked: `core.py` diff is exactly the approved branch). Leg 2 `stored-and-deleted` designed from leg 1's ground truth. Two additions beyond the spec: an in-memory `ToolImage.persisted` flag so a save never resends bytes, and `load_turn_bytes` also on the connector inbound path. Risk tier **high** (schema migration, deletion guarantees across every path, write-lock behaviour): design review by a Developer (Sonnet).
- Leg 2 design review (Developer, Sonnet): approve with changes. Folded in:
  - no byte reload (see Decisions);
  - the `repositories.py` and `schema.py` ceilings raised by their actual deltas;
  - a lock-free pre-check so an image-free save opens no extra write transaction;
  - the base64 decoded before the lock, with an insert timing test. The single-transaction insert is kept, with batches before the `UPDATE` as the recorded fallback if 20 images exceed the bound.
  - one checkpoint per operation: `delete_chats_chunked(checkpoint=...)`, which agent delete turns off because its route already checkpoints;
  - erasure assertions also outside `@requires_chat_search`, with the scan matching writes only (not `CREATE`);
  - the version pins listed, the PUT race recorded, the same `ToolImage` objects, WAL-mode timing.
  
  No second review: the changes narrow the leg rather than restructure it.
- Leg 2 landed (Developer report: gate passed; insert 20 images in about 0.16 s, batched deletes about 0.03 s a transaction; deletion tests falsified). Leg 3 `shown-in-the-transcript` designed. Operator question during design (2026-12-15): would unloading images scrolled off screen help memory and chat loading? Flight Director answer and call: lazy loading helps opening a chat (`loading="lazy"`, `decoding="async"`, a reserved box so nothing jumps), manual unloading does not (the browser already drops off-screen decoded bitmaps; the route's `no-store` would force re-downloads and re-layout); lazy loading folded into leg 3. Risk tier **high** (a new byte-serving route is a security-sensitive surface; two new UI controls): design review by a Developer (Sonnet).
- Leg 3 design review (Developer, Sonnet): approve with changes; the `<img>` cookie path and the absence of an `img-src` CSP confirmed. Folded in:
  - **High:**
    - the flow test's seeded history must reference the image (an unreferenced image is deleted by the next save), and the live-landing half uses the frame-driving pattern, which has no server save;
    - `onLayout` keeps a pinned log at the bottom when an image loads late (WebKit has no scroll anchoring);
    - View is disabled until the image loads, and the viewer handles its own load failure.
  - **Medium:**
    - a container query at about 280 px instead of the widget's 420 px;
    - viewer details: no native image drag, `touch-action`, `overscroll-behavior`, Fit recomputed on resize, Fit equal to 100%, a `group` role;
    - modal placement (`chooser` layout, `initialFocus` on the viewport, the size in the toolbar row, height from CSS);
    - a test proving lazy loading by counting requests over 30 cards;
    - `plan_outbound`'s image-only early return and its pinning tests;
    - the differential test's two spy maps;
    - the inventory, emitted-class, CSS-layer and icon requirements.
  - **Low:** lanes (`chats_transcript_pat`, `contracts_chat_pat`), the wording regex, the route validating the image id only.
  
  Flight Director calls on the reviewer's questions:
  - the route goes in `chat_read_api.py`, so `api.py` stays at 5053;
  - an unterminated fence falls back to the code well;
  - when Fit equals 100%, both buttons are pressed;
  - the contract tests join `contracts-chat`.
  
  No second review: the changes are clarifications within the same structure.
- Leg 3 landed (Developer report): the gate passed, with both engines because the lane lists in `scripts/run-tests.sh` changed, and printed no FULL line. The key new tests were falsified, except the show-instruction wording and the code-well fallbacks.

  Flight review: one Reviewer and the Accessibility Reviewer, both Sonnet, in parallel. The Reviewer tier is Sonnet because the diff adds a byte-serving route behind the credential gate, changes `core.py`'s tool-result branch and decodes untrusted images: a security-sensitive surface.
- Flight review cycle 1:
  - **Accessibility Reviewer:** `[HANDOFF:confirmed]` with 6 non-blocking findings. Fixing:
    - focus lost when a zoom button disables itself;
    - the zoom output's label;
    - the duplicate alt text;
    - View `aria-disabled` before load;
    - the ellipsized caption.
  
    Accepted: the dashed border's 2.4:1 contrast in light (decorative; text and icon carry the meaning).
  - **Reviewer:** 1 blocking issue: an unbounded declared `mimeType` echoed in a refusal line appended after the governor (5 MB in, 5 MB out to the model). Also non-blocking:
    - release image bytes only once persisted (a failed save loses them);
    - connector inbound release;
    - a decode-memory note;
    - test redundancy;
    - `binary_placeholder`'s mime cap.

  Fix pass 1: one Developer (Sonnet) for all of these.
- **Flight review cycle 2 (Reviewer, Sonnet).** Verdict: `[HANDOFF:confirmed]`. Every cycle-1 fix was verified; 589 tests passed and ruff was clean.

  Two non-blocking findings, which ride into the commit spawn as fix pass 2. The commit spawn's own checks cover them, and the `make gate-full` that this FULL change needs runs on the commit.
  - the zoom-level `<output>` is rewritten on every pan step, which can re-announce;
  - Fit and 100% do not hand focus off when an image error disables them.

  The cycle-2 reviewer flagged the zoom-level arming for VoiceOver on WebKit as a judgment call. The HAT checks it.
- Committed `348e177d` (fix pass 2 plus the flight; legs 1-3 `completed`). Draft PR #437. `make gate-full` started on the commit (FULL change: the lane lists in `scripts/run-tests.sh`). HAT leg `04-hat.md` designed. HAT setup: the Flight Director pulls `qwen2.5vl:3b` as the local vision model, and `qwen3:4b-instruct` (present, no vision) is the text-only model. The scratch instance runs on port 8490 with data in `$HOME/the-one-s29-hat`.
- **HAT, steps 1-3 and 2 (2026-12-15).**
  - Setup: a Claude plan provider on `claude-sonnet-5-5` with thinking on, and goldfinch attached.
  - Steps 1-3 passed. Claude took a screenshot (`img_ee0f1bfa906e344e`, a 1241×926 PNG of example.com), described it correctly, and showed it. The image route returned 200 and the viewer opened.
  - The live DD6 check passed: two later turns completed with thinking on, with no thinking or 400 error in the log.
  - Finding: in a later turn Claude, having only the placeholder line and no earlier reasoning, called its accurate description "invented". The Flight Director checked the stored image: the description was right.
  - Operator asked why the app can't see a saved screenshot, then ruled for a "look again" tool (`view_image`) over resending recent images or rewording only.
  - Flight Director call: this is a FEATURE (a new built-in tool, whose description is platform prompt text, so it needs an eval run). It goes through the fix-vs-feature gate to a scoped design review as a new leg, `05-look-again.md`. The HAT continues with the steps it does not touch, and step 2 is re-run after it lands.
  - Side note for the debrief: goldfinch refused `enumerateWindows` and `captureWindow` as admin-only for the operator's key. The agent recovered with `openTab` and `captureScreenshot`.
- **HAT step 4 (reload): passed.** The server was restarted by its recorded PID, and the post-restart check was handed to the operator.
- **Leg 5 design review** (Developer, Sonnet): approve with changes. Folded in:
  - not a `_TOOL_CLASSES` built-in: a notes-style provider, gated on configured MCP sources, seeded, honouring `disabled_tools`;
  - a `StoredImage(RawImage)` pass-through;
  - `stored_count` counting distinct ids;
  - the miss text covering same-turn images;
  - eval as `measure-prompt` only, since no scenario has an MCP agent.

  Flight Director calls:
  - the off switch follows `disabled_tools`;
  - the `factory.py` ceiling is raised with a reason rather than folding the block into routine tools;
  - the `load_turn_bytes` absence is the recorded leg-2 decision, not a gap (the DD5 text is annotated).

  No second review: these are clarifications within the same structure.
- **`make gate-full` on `348e177d` stopped by the Flight Director** after 1615 s, because leg 5 will change the tree and needs its own full gate. At the stop:
  - the unit tier had passed (14350 passed, 17 skipped);
  - 7 lanes had finished with rc=0 in both engines: routing, agents, layout, library, agent-tabs, chats, chats-transcript;
  - the rest were aborted, not failed: the summary's `failed=` list names the unfinished lanes.

  The full gate re-runs after leg 5 and its review.
- **HAT steps 4 and 5 passed.**
  - Step 4: the card and View survive a reload and a server restart.
  - Step 5: a made-up id shows "Image not available" with the id; the agent said it had not created that image. The operator also confirmed that showing the same image again works.
- **Steps 6-7 (local vision and text-only models) skipped by the operator** (2026-12-15, a HAT keep-or-change call: "we know the functionality works, I can't make them smarter").
  - The local-provider shapes and the fall-back are covered by the unit tests (`tests/test_image_providers.py`, `tests/test_image_wire.py`).
  - Charter criterion 1's local-model clause is accepted without a live run.
  - Found during setup, for the debrief: `qwen2.5vl:3b` reports vision but no tools capability, so it cannot drive goldfinch. The `qwen3-vl:4b` pull was stopped.
- **HAT step 9 passed.** After the chat was deleted:
  - the image route returns 404;
  - the chat row is gone, `chat_images` is empty, and nothing is orphaned;
  - the id string appears nowhere in the database file or its WAL.
- **Leg 5 landed** (Developer report): standard gate passed; falsification yes on all five; `measure-prompt` unchanged for non-MCP agents. The schema costs 80 tokens.
  - Debrief item: `evals/baselines/notes-platform.json`'s prompt fingerprint `1d02c156…` predates the current pin `42dc8534…`.
- **Operator rulings on the look-again tool (2026-12-15, HAT):**
  - name `view_chat_image`;
  - description "Look again at an image a tool returned earlier in this chat by id.";
  - **always included for every agent**, like `search_tools`/`call_tool`: a generic tool, because later features (image generation) may put images in chats without MCP.

  Flight Director calls:
  - no per-agent switch and not in the built-in catalogue (it is a platform tool), seeded for every agent;
  - GleepGlorp is excluded: its tools are curated under its own eval baseline, and its chats never hold tool images. The operator can overrule;
  - parameter text "The image id, like img_0123456789abcdef.";
  - the look-again hint is on every stored image's line, which removes the disabled-tool wart.

  Operator overruled the GleepGlorp exclusion (2026-12-15): "we can give it to gleepglorp, no need to treat it differently". GleepGlorp gets `view_chat_image` too, so its eval against `m36f3-gleepglorp.json` is also required.

  Consequence: every agent's tool list and platform prompt change, so the eval run is a real `run` plus `compare` against `notes-platform.json`, using Haiku plan quota. The operator accepted the quota cost when choosing the tool. Fix pass 3 makes the change.
- **Eval plans for `view_chat_image`** (fix pass 3, `[BLOCKED:eval-plan-needs-approval]`):
  - Platform: the standard set, 240 Haiku runs plus 480 local.
  - GleepGlorp: the baseline is stale (23 scenarios against today's 45), so a compliant check needs a re-baseline plus a candidate run, about 1,800 Haiku runs plus local runs.
  - The operator found that too many. The Flight Director offered ways to cut it: Haiku only, the 23-scenario subset against the old baseline, or a 5-repeat screen.
  - **Operator ruling (2026-12-15): skip the evals altogether.** This is an operator-waived exception to the "Prompt evals" rule. The prompt pins move with a comment citing the waiver.
  - Debrief candidate (squawk): re-baseline both eval sets. Both baselines were already stale: `notes-platform.json`'s prompt fingerprint `1d02c156…` against the pin `42dc8534…`, and GleepGlorp's 23 against 45 scenarios. Re-check `view_chat_image` against the new baselines then.
- **HAT step 2 re-run with `view_chat_image`: passed** (operator, 2026-12-15, scratch instance on leg 5 plus fix pass 3). In a new chat the turn-1 image line ended with the look-again hint; in turn 2 the agent called `view_chat_image`, its line said "shown again", and it described the real screenshot without calling its earlier description invented. No errors. Fix pass 4 (docstrings, `fullmatch`, one test case) is Python-only and came after the instance started; its tests cover it.
- **HAT complete** (leg 04 `completed`): steps 0-5 and 9 passed, 6-7 skipped by the operator, the optional step 8 not run (lazy loading is covered by the request-counting browser test in leg 3). Leg 05 `completed`. The Flight Director commits leg 5 and fix passes 3-4, then runs `make gate-full` on that commit before marking the PR ready.
- **`make gate-full` on `b55a56e6` cancelled by the operator** (2026-12-15) partway through the browser tier. Before the stop: unit tier 14368 passed, 17 skipped; 7 lanes finished rc=0 in both engines (routing, agents, layout, library, agent-tabs, chats, chats-transcript); the other 19 lanes did not finish (aborted, not failed). No test processes were left behind. The earlier standard gates (leg 5, fix pass 3) passed with both engines.
  - **Operator ruling (2026-12-15): the full gate is waived**, an exception to the "gate-full before merge" rule for this branch. The flight lands, the debrief runs on the branch, and PR #437 is marked ready.
  - **Correction (Flight Director, 2026-12-15, at the debrief): the full gate was never required.** `CLAUDE.md` requires `make gate-full` only when the standard gate's last line says the change is FULL (`scripts/standard_gate.sh`). The selector exempts a pure lane-definition edit of `scripts/run-tests.sh` (`scripts/test_map/select.py::_lane_membership`, M39 F1 L5): it selects the files that moved lane and runs both engines, but does not go FULL. Neither the leg 5 nor the fix pass 3 standard gate printed the FULL line, and both passed in both engines. The Flight Director misread the lane-list edit as a harness edit. The waiver was therefore not needed; the two partial `gate-full` runs cost over an hour of host time.
- **Flight landed** (2026-12-15). `[COMPLETE:flight]`.
- **Debrief** (2026-12-15, on the branch): `flight-debrief.md`, with Developer and Architect interviews (Sonnet). No human interview: the log covered the gaps. Squawks 0507 (re-baseline evals, then check `view_chat_image`), 0508 (dedupe a repeated `view_chat_image` in one turn) and 0509 (document why connector turns don't release image bytes) were logged, all routine and open. The flight is marked `completed`. No maintenance prompt: missions 38-40 completed after the last maintenance report (2026-11-24).
- Planning on `main` at `cf27f581` (fast-forwarded to `origin/main` before numbering; sortie 28's renumbering lesson). The untracked `env.sh` and `ev*ls/` are not ours and are left alone.

---

## Leg Progress

### Leg 01 `images-reach-the-model` - landed (Developer, 2026-12-15; not committed)
**Changes.** New: `the_one/tool_images.py`, `the_one/llm/_image_wire.py`, `the_one/mcp/_blocks.py`; tests `tests/test_tool_images.py`, `test_image_wire.py`, `test_image_providers.py`, `test_tool_images_types.py`, helper `tests/_image_helpers.py`, one addition in `tests/test_mcp_client.py`. Changed: `llm/base.py` (`ToolImage`, `ToolResult.images`), `tools/base.py` (`RawImage`, `ToolOutput`, marker helpers), `mcp/_tool.py`, `mcp/client.py` (placeholder text via `_blocks.py`, net -4 lines), `agent/core.py` (the approved branch and its imports only; diff checked), `db/codec.py`, the three provider files, `agent/history_repair.py` (`repair_and_release_images`), `interfaces/web/app.py` (two call sites replaced one for one, plus the import), `SECURITY-MODEL.md` (Secrets note), `the_one/agents.md` ("Tool images (sortie 29)").
**MCP mechanism.** `_tool.py` rebuilds the text from `result.raw` only when it holds an image block (text verbatim with marker characters U+E000/U+E001 stripped, `IMG{i}` per image, audio/resource placeholders from `_blocks.py`, unknown types dropped); otherwise returns `result.text` unchanged. `client.py` only shares its placeholder strings.
**Line counts.** ollama_provider 797 (was 757), anthropic_provider 764 (740), openai_provider 361 (323), core.py 752 (746), app.py 4067 (4067, at ceiling), mcp/client.py 1167 (1171; ceiling left as is).
**Verification.** `make test-unit`: 14296 passed, 12 skipped. Ruff check and format clean. `tests/test_python_module_size.py` passes.
**Falsification** (fix removed by editing, test run, fix put back by editing):
- DD6 thinking drop (`drop_earlier_thinking` made a no-op): yes, 11 tests failed (wire and provider, including the unclosed-loop and thinking-only cases).
- Fall-back classifier (`is_image_rejection` returning True always): yes, 33 failed (every never-trigger status, timeouts, context-length, OpenRouter 404 cases).
- First-image-request rule (assistant check disabled): yes, 2 failed. The Anthropic API-message variant (`strip_image_blocks`) has its own tests (not separately falsified).
- Codec never stores bytes (`"data"` added to the encoded dict): yes, 1 failed.
- Cap at 50 (`stored = True`): yes, 3 failed.
- Not falsified: the window greedy-prefix tests, the processing bounds, the withheld rule (written test-first against the implementation; new, not mutation-checked).
**Gate.** Query: `MCP tool results that carry images; the agent loop tool dispatch; request building and retries in the Anthropic, plan, OpenAI, OpenRouter and Ollama providers; Claude thinking replay; the chat codec; the start of a chat turn`. Lines: `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`; `standard gate: left out: change 974 of 1,018, in-file 2,146 of 2,146`; engines chromium; also `warning: per-test store: 1028 of 2129 recorded functions are stale`. Result: unit 14291 passed, 17 skipped (all environmental: Windows PTY, unreadable-dir tests under `unshare -rn` root; one more than the expected 16), browser capped-1/2/3 all rc=0. Not a FULL change: no `make gate-full` line.
**Deviations / decisions.**
- Transparency stays in the PNG path (alpha kept); only the JPEG path flattens onto white.
- `withheld` on any image of the turn makes the whole turn's window empty (not only that image), so the rest of the turn is image-free as AC12 intends.
- `kind` for the fall-back wrappers is derived from the key's provider name (`"<name>|<base url>"`), not a parameter, to save lines in `ollama_provider.py`.
- Unclosed-loop and DD6 filter run only when thinking was requested for the request.
- The mid-turn `ToolImage.data` of the CLI is never released (as specified).
- DD6 live probe not run (needs a credential); left to the HAT.

### Leg 02 `stored-and-deleted` - landed (Developer, 2026-12-15; not committed)
**Changes.** New: `the_one/db/_chat_images.py` (v63 migration, insert, `referenced_ids`, batched deletes, `checkpoint_after`), `tests/test_chat_images.py` (35 tests). Changed: `db/schema.py` (v63 block, `CURRENT_VERSION = 63`), `db/repositories.py` (`update(session, images=None)`, `delete`, `purge_messages`, agent delete passes `checkpoint=False`), `db/_chat_chunks.py` (image bytes in the size column, a third column, one checkpoint, failure checkpoint for `Exception` only), `db/codec.py` (`encode_messages_with_images`), `llm/base.py` (`ToolImage.persisted`), `app.py` (one-for-one swap), `connectors/inbound.py`, `SECURITY-MODEL.md`, `the_one/agents.md` (storage, deletion, PUT race, FK note). Tests changed: version pins to 63 (`test_db_migration.py` incl. new `TestSchemaV63`, `test_gleepglorp_fill_store.py`, `test_chat_search_index.py`), `test_chat_search_erasure.py` (images in `World`, PUT path, scan patterns for writes to `chat_images`, `ALLOWED_RUNTIME`), `test_ws_start_session.py` (WebSocket delete, recorded there not in the erasure file: it needs that file's websocket fixtures), `test_schema_frozen_imports.py` (ALLOWED gains `_chat_images`, the v61 pattern), `test_python_module_size.py`.
**Saves at step end.** The save runs at the end of the exchange (after `agent.step` returns, ~3157), plus the cancel path (2899), resume (3306), `/reset` (3636) and the leave (4049), not per tool step. A turn's images live in memory until that save, so a crash mid-turn loses them with the turn's text (existing behaviour); `repair_and_release_images` runs at the next turn start, after the save.
**Insert timing.** 20 images of about 1 MB in one transaction on a WAL-mode file: about 0.16 s for the whole call (bound 1 s); 3 images 0.03 s. Fallback (batched inserts before the UPDATE) not needed. 50 images of 1 MB deleted in batches of 8: each transaction about 0.02-0.03 s (bound 1 s).
**Design notes.** Batch deletes re-check in SQL with `NOT IN (referenced ids)` plus `NOT EXISTS (live row `instr(messages, id)`)`, so an image a newer save references survives an older save's delete (beyond the leg text). `delete` and `purge_messages` checkpoint after the row work (once). Corrupt base64 in a pending image is skipped, never fails a save.
**Line counts / ceilings.** `repositories.py` 4098 -> 4116 (ceiling 4116), `schema.py` 3492 -> 3500 (3500), `app.py` 4067 (unchanged), `_chat_images.py` 157, `_chat_chunks.py` 171. Entries kept to one comment line (the module-size test requires it).
**Verification.** `make test-unit`: 14331 passed, 1 failed (the frozen-imports test, fixed after), 17 skipped; the gate's unit run: 14332 passed, 17 skipped. Ruff check and format clean.
**Falsification** (fix removed by editing, run, put back by editing):
- Cascade removed from the FK: yes (24 failed).
- Purge skips its image delete: yes (3 failed incl. the raw-bytes one).
- Checkpoint helper disabled: yes (8 failed incl. raw bytes for delete, purge, reset).
- Chunker checkpoint disabled: yes (6 failed: the three chunked paths, count and raw bytes).
- Insert skipped: yes (25 failed). `mark_persisted` skipped: yes (1 failed, the never-resend test).
- Image-free save, one write transaction: first run NOT falsified (the lock-free probe made the pre-check guard redundant); test extended to assert `referenced_ids` is not called, then yes for the guard removed and for a probe-less batch (the test failed each way).
- Orphan check: not isolated (every case that would orphan rows also trips the row-count assertion first).
**Gate.** Query: `saving a chat with tool images; restoring a chat; deleting a chat, an agent's chats and an agent; clearing, purging and resetting a chat; the daily retention sweep and its chunked deletes; the WAL checkpoint; the schema migration to version 63`. Lines: `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30, score 0)`; `standard gate: left out: change 975 of 1,019, in-file 2,146 of 2,146`; engines chromium; also the stale per-test store warning. Browser capped-1/2/3 rc=0. Not a FULL change (no gate-full line).
**Deviations.** None from the leg's spec beyond the notes above (extra SQL re-check; `_chat_images` allowed in the frozen-imports test).

### Leg 03 `shown-in-the-transcript` - landed (Developer, 2026-12-15; not committed)
**Changes.** New: `static/js/ui/tool-image.js` (111 lines), `static/js/ui/image-viewer.js` (235), CSS in `components.css` (+129), icons `zoom-in`, `zoom-out`, `image-off`, `maximize`, `docs/image-format.md`, `tests/test_chat_images_route.py`, `tests/browser/{_tool_image_page.py,test_ui_tool_image_contract.py,test_ui_image_viewer_contract.py,test_flow_chat_tool_image.py}`. Changed: `chat_read_api.py` (route, `IMAGE_HEADERS`, docstring; 108 lines), `db/_chat_images.py` (`read_image`), `tool_images.py` (`SHOW_INSTRUCTION`), `visuals/outbound.py` (`IMAGE_NOTE`, an `image` segment, `has_note`), `transcript.js` (`drawImage`), `turn-work.js` (phrase, prefix), `index.html`, `scripts/run-tests.sh` lanes, `docs/ui-control-inventory.md` (two rows), `docs/ui-testid-registry.md`, `the_one/connectors/README.md`, `SECURITY-MODEL.md` ("Tool images"), `the_one/agents.md`, the app guide (`guide/agents.md`: "chart, widget or tool image"). Tests updated: `test_tool_images.py` (wording), `test_outbound_plan.py`, `test_delivery_visuals.py`, `test_run_tests_lanes.py`, `test_flow_chat_turn_work_states.py` (spies, 11 corpus entries, held-back "ima"). `api.py` 5053 and `app.py` 4067 unchanged; no platform prompt or tool description change.
**Variations from the mockup.** Toolbar sits at the top of the body (modal header holds title and the "Close" ghost button, labelled, not icon-only); the size "W × H" is in the toolbar; zoom buttons use Lucide zoom-in/zoom-out icons; View is the default secondary button with a maximize icon; the viewer's testids are fixed literals set with `setAttribute('data-testid', ...)` after open, because the ui/ guard allows only forwarded `testid` option values (the viewer's not-available note has no testid); the viewer's `el` is not returned (the dialog exists only while open). Registry rows for `chat-image` and `image-viewer*` added; derived ids as a family.
**Verification.** `make test-unit` (inside the gate): 14355 passed, 17 skipped. Static guards (`test_ui_guards`, `test_token_definitions`, `test_design_tokens_a11y`, `test_css_layers`, inventory, ownership, emitted classes, guide, size, lanes): 598 passed. New contract files, both engines with `THE_ONE_REQUIRE_WEBKIT=1`: 46 passed. Lanes: `contracts-chat` (both engines) 404 passed, `chats-transcript` (Chromium) 163 passed. Ruff check and format clean.
**Falsification** (fix removed by editing, run, put back by editing):
- Route 404 for another chat's image (`session_id` scope dropped): yes (`test_another_chats_image_is_a_404_that_echoes_nothing` failed).
- Lazy loading (`loading` set to eager): yes (30 requests where at most 15 allowed; contract attribute test failed too).
- Not-available state (error handler disabled): yes (4 tests: two flow, two contract).
- Pinned log stays at the bottom (`onLayout` not passed): yes (`test_a_log_pinned_to_the_bottom...` failed).
- Outbound image line (`image` dropped from the tag filter): yes (5 tests).
- Preview hiding the image fence (phrase removed): yes (the differential oracle reported "opener" leaks for the image corpus; the live-landing flow test failed too).
- Not separately falsified: the show-instruction wording (a regex over the full line), the not-a-code-well fallbacks.
**Gate.** Query: `the chat transcript assistant replies with an image block; the image preview card and its View button; the image viewer dialog with zoom and pan; the turn-work streaming preview hiding image fences; the stored image route and its headers; the placeholder line the agent reads; replies sent to Discord and Telegram`. Lines: `standard gate: capped: 100 item(s) of at most 100 (floor 36, edited 19, change 15, in-file 0, query 30, score 0)`; `standard gate: left out: change 1,013 of 1,028, edited 36 of 55, in-file 4,437 of 4,437`; `standard gate: engines: chromium,webkit (engine harness changed: scripts/run-tests.sh)`; plus the stale per-test store warning. Unit 14355 passed; browser capped-1/2/3 rc=0 (26, 30, 44 passed, both engines). The gate printed no `make gate-full` line.
**Notes.** The lazy-loading flow test measured under 15 distinct image requests of 30 cards at 1440x900 (bound 15). A late-load race ("Image not available" before the save) was not seen. WebKit ran the two new contract files and `contracts-chat`; the flow file is Chromium-only like other flow files. The leg file's other bookkeeping (testids registry, lanes) is done.

### Fix pass 1 (flight review)

Fixed: refusal and MCP placeholder text cap the declared mime type (`short_text`, 40 chars, control and marker characters stripped); history release keeps bytes of stored-but-unwritten images (saves already insert every pending image of the whole history); decode-memory bound in SECURITY-MODEL; duplicate provider tests removed; a11y items 5-9 (focus handoff, Zoom level output, card alt="", View aria-disabled, wrapping caption). `inbound.py` left on plain `repair_unanswered_tool_calls`: the connector rebuilds the agent per message from the DB (no bytes held), so a swap would do nothing.
Gate. Query: `Tool-image review fixes: refusal and MCP placeholder text now cap and clean the server-declared mime type; history release keeps bytes of unsaved stored images; image card alt empty, View aria-disabled until load, caption wraps; viewer zoom focus handoff and Zoom level output label; removed duplicate image provider tests. Could break chat transcript image flows, viewer contract tests, MCP tool placeholder text, save and restore of chat images.`
standard gate: capped: 100 item(s) of at most 100 (floor 36, edited 19, change 15, in-file 0, query 30, score 0)
standard gate: left out: change 1,013 of 1,028, edited 34 of 53, in-file 4,437 of 4,437
Result: unit 14350 passed, 17 skipped; browser rc=0, failed none (chromium, webkit). Engine harness change (scripts/run-tests.sh, pre-existing) so `make gate-full` is needed before merge.

### Fix pass 2 (two non-blocking review findings)

Change: `image-viewer.js` `render()` writes the Zoom level output only when the text changes (replacing identical text re-announced the live region on every pan step); a focused Fit or 100% button that is about to disable (image failed) now hands focus to the viewport, like the zoom buttons.
Test: `test_the_level_output_is_not_rewritten_while_the_zoom_is_unchanged` in `tests/browser/test_ui_image_viewer_contract.py` (MutationObserver on the level output across five arrow-key pans at 100%, expects zero mutations, then `+` produces one). The focus handoff for Fit/100% has no new test (small extension of the existing handoff; the existing handoff test still passes).
Falsified: yes (fix removed by editing, test failed at the zero-mutation assertion on Chromium; restored).
Results: viewer contract file 36 passed (chromium and webkit); UI guard/token/a11y/inventory/emitted-classes tests 409 passed; ruff check and format --check clean. The Flight Director runs `make gate-full` on the commit, which covers this pass's gate.

### Leg 05 `look-again` - landed (Developer, 2026-12-15); completed after the HAT step 2 re-run
**Changes.** New: `the_one/tools/image_tools.py` (75 lines: `ViewImageTool`, `view_image_tools(config, agent_name)`), `tests/test_view_image.py` (184 lines, 16 tests). Changed: `tools/base.py` (`StoredImage(RawImage)`), `tool_images.py` (`LOOK_AGAIN`, `placeholder_line(image, again=False)`, `StoredImage` branch in `build_tool_result`, `stored_count` over distinct ids), `db/_chat_images.py` (`read_image_with_size`), `agent/factory.py` (register and seed, +11 lines, 846; ceiling raised in `tests/test_python_module_size.py` to 846 with the reason), `tests/test_tool_images.py` (line regex and the cap-excluded assertion), `SECURITY-MODEL.md`, `the_one/agents.md`, `docs/image-format.md`, and the flight spec's DD5 `load_turn_bytes` line (annotated superseded). `core.py`, `api.py` (5053) and `app.py` (4067) untouched; no JS or CSS.
**Eval (AC6).** `make eval ARGS="measure-prompt"` (no model calls): platform text 3176 tokens, prompt fingerprint `42dc8534...0860`, equal to the committed pin in `tests/test_evals_fingerprint.py` (that test passes). Note: `evals/baselines/notes-platform.json` records `fingerprints.prompt` `1d02c156...`, which differs from the pin; it already differed before this leg (no non-MCP prompt text changed here), so it is a baseline-staleness item for the debrief, not a drift this leg caused. The new schema costs 80 tokens (o200k_base over its JSON), paid only by MCP agents. No `run`, `compare` or `cache-probe`.
**Falsification.**
- Another chat's id never returns its image (session filter removed from the SQL): yes (`test_another_chats_image_is_never_returned`).
- Shown-again image adds no row (`persisted=True` removed): yes (two tests). No cap count (`stored_count` back to a list): yes.
- Non-MCP agent's tool list unchanged (gate forced open): yes (factory test and gate test). `disabled_tools` gate: yes (same run, the disabled cases failed).
**Notes.** Design differences: none from the review outcome. A second `view_image` of an id already in the current turn adds a second copy to that turn's window (documented). Per-provider wire shapes (Anthropic block, OpenAI extra user message, Ollama images) are asserted off the real loop's result in one test rather than one per provider, since the shown-again image is an ordinary current-turn `ToolImage`; the vision-refusing fall-back (AC5) is the existing one and has no second test. The standard gate's engines line says `chromium,webkit (engine harness changed: scripts/run-tests.sh)`, from the branch's diff against main, not from this leg.
**Gate.** Query: `a new view_image tool for agents with MCP servers that shows a stored chat image to the model again; the agent factory tool registration and seeding; the image placeholder line wording; the image cap count counting distinct ids`. Lines: `standard gate: capped: 100 item(s) of at most 100 (floor 36, edited 19, change 15, in-file 0, query 30, score 0)`; `standard gate: left out: change 1,013 of 1,028, edited 34 of 53, in-file 4,437 of 4,437`; `standard gate: engines: chromium,webkit (engine harness changed: scripts/run-tests.sh)`; the stale per-test store warning. Unit 14366 passed, 17 skipped; browser lanes rc=0 (`PARALLEL_RESULT rc=0 ... failed=-`). The gate printed no `make gate-full` line, but the tree is a FULL change on this branch (lane lists in `scripts/run-tests.sh`): run `make gate-full` before merge.

### Fix pass 3 (HAT rulings, operator 2026-12-15) - done: evals waived by the operator, standard gate passed (first blocked on the eval plan; see below)
**Rulings applied.** (1) `view_image` renamed `view_chat_image` everywhere (constant, class, tests, docs, `LOOK_AGAIN`). (2) Description "Look again at an image a tool returned earlier in this chat by id."; `image_id`: "The image id, like img_0123456789abcdef."; miss texts unchanged. (3) A platform tool for **every agent and, by the coordinator's later reversal, GleepGlorp too** (no special treatment): `view_image_tools(agent_name)` has no config gate; the MCP-source and `disabled_tools` gates are gone; no per-agent switch; still outside `_TOOL_CLASSES`, `/api/tools`, the `tool_config` kinds and the builtin count pins (unchanged and passing). It is registered and seeded in the factory's seed block like the notes and routine tools, so it is in `loaded_schemas` from the first call in every exposure mode; a tool-free fallback sends no tools, as for every tool. Connector inbound and routine runs build through the same factory and get it. GleepGlorp chats are ordinary `chat_sessions` rows (app.py sets `current_turn`/`current_chat_session_id` to the row id for every chat), so scoping by chat id holds both ways. (4) Warts about a disabled tool and a detached MCP source removed; leg 5 file has a "HAT revision" note; `SECURITY-MODEL.md` "Tool images", `the_one/agents.md` (Tool images, Tool exposure seeding, GleepGlorp tool set) and `docs/image-format.md` updated (the app guide lists no platform tools; `test_gleepglorp_guide` passes). `factory.py` stays 846 (ceiling unchanged).
**Tests changed** for the new seeded tool: `test_factory.py` (carve-out counts 3->4, 5->6), `test_search_tools.py` ("Found 4 tools"), `test_tool_exposure.py` (seeds), `test_prompt_layers.py`, `test_gleepglorp_build.py` (exact sets and counts). `tests/test_view_image.py` (18 tests): the non-MCP-unchanged test replaced by "every agent has it registered and seeded" (plain, `disabled_tools`, whitelist, MCP), the tool-text test, "not in the catalogue", and a GleepGlorp-chat/agent-chat cross-scope test. **Falsified: yes** for the every-agent test (gate `if config.mcp_source_ids` restored: failed) and for "GleepGlorp has it" (the `not gleepglorp` exclusion: 35 failures in `test_gleepglorp_build.py`); the cross-scope test not separately falsified (it is the existing session filter, falsified in leg 5).
**Measure (`measure-prompt`, no model calls).** Before (leg 5 record, HEAD prompt): platform total 3176 tokens, fingerprint `42dc8534...0860`. After: sections 739, tool schemas 2492 (all-on), total 3231 (+55), fingerprint `534eba715be0...e488b26`; bare and tool-free per the output in the run; the new schema `view_chat_image` costs 55 tokens (o200k_base), paid by every agent. GleepGlorp (`--measure-dir evals/gleepglorp/measure`, tools-web-on): sections 591 (unchanged), tools 1024 (was 969), total 1615 (was 1560), fingerprint `156124e9...4534eb`; `m36f3-gleepglorp.json` records `1fad3d60...` and a different scenario set (below).
**Eval plan (STOPPED before any quota; [BLOCKED:eval-plan-needs-approval]).**
- Platform set: `evals/scenarios` (12 files, 16 cells) has scenarios fingerprint `fc6050eb...` equal to `notes-platform.json`, so the standard run is comparable: `run` on haiku, qwen3-4b, lfm3 at n=20 = 720 runs, at least 720 model calls (one per user turn; tool loops add more), 0 judge calls; haiku 240 runs on plan quota, the local two slow but free. Then `compare --baseline evals/baselines/notes-platform.json <run>` (no `--same-prompt`; the baseline records prompt `1d02c156...`, the pin was `42dc8534...`, so staleness is already known). The models fingerprint can only be checked at compare time (Ollama digests).
- GleepGlorp set: NOT the standard run. `evals/gleepglorp/scenarios` now has fingerprint `c10a04a9...`, the baseline `m36f3-gleepglorp.json` has `e8d9886f...` (the set grew from 23 to 45 scenarios in Flights 4 and 5; the README records that no later baseline was set), so `compare` would refuse. Per "Gating a change that moves the prompt and the scenario set together" it needs a same-prompt re-baseline on the unchanged prompt (a scratch worktree of the base commit, `baseline <scratch> ...`, `derive-bars --size-ratio 1.0`) and then the candidate run: haiku and qwen3-4b at n=20 over 45 scenarios = 1800 runs, at least 1800 calls each time, so at least 3600 calls, about 1800 on haiku quota. Operator approval of both plans is needed.
**WAIVER (operator, 2026-12-15).** The operator waived the eval runs for both sets (an exception to CLAUDE.md "Prompt evals" for this change): no `run`, no `compare`, no quota spent. Numbers on record are the measure-prompt ones above (platform 3176 -> 3231 tokens, +55, fingerprint `42dc8534...` -> `534eba71...`; GleepGlorp tools-web-on 1560 -> 1615, fingerprint `156124e9...`). Both baselines were already stale: `notes-platform.json` records prompt fingerprint `1d02c156...` (the pin was `42dc8534...` before this change), and `m36f3-gleepglorp.json` is a 23-scenario baseline against a 45-scenario set. Pin changed: `tests/test_evals_fingerprint.py::DEFAULT_MEASURE_PROMPT_FINGERPRINT` to `534eba71...` with the waiver comment. No GleepGlorp fingerprint pin exists, and `tests/_platform_prompt_pins.py` needed no change (its pins carry no tool schemas).
**Gate (after the waiver).** Query: `A view_chat_image tool (renamed from view_image) is now seeded for every agent and GleepGlorp; the agent factory and GleepGlorp tool sets; the image placeholder look-again hint; tool exposure seeding; the prompt fingerprint pins. Could break tool-list pins, exposure tests, GleepGlorp build tests, chat image flows.` Lines: `standard gate: capped: 100 item(s) of at most 100 (floor 36, edited 19, change 15, in-file 0, query 30, score 0)`; `standard gate: left out: change 1,013 of 1,028, edited 34 of 53, in-file 4,437 of 4,437`; `standard gate: engines: chromium,webkit (engine harness changed: scripts/run-tests.sh)`; plus the stale per-test store warning. Unit 14368 passed, 17 skipped; `PARALLEL_RESULT rc=0 ... failed=-`. This is a FULL change: `make gate-full` is needed before merge.
**Left undone because of the stop (superseded by the waiver above).** Pins: `tests/test_evals_fingerprint.py::DEFAULT_MEASURE_PROMPT_FINGERPRINT` (to `534eba71...`) and, if any, `tests/_platform_prompt_pins.py` (its tests pass unchanged: the pins do not include tool schemas) change only with the eval run. `make test-unit`: 14367 passed, 1 failed (that fingerprint pin), 17 skipped. The standard gate was NOT run (its unit tier fails on that pin by design until the eval lands). Lint and format clean. This is a FULL change, `make gate-full` is needed before merge.

### Fix pass 4 (three small non-blocking review findings) - done (Developer, 2026-12-15; not committed)
**Changes.**
1. `the_one/tools/image_tools.py`: the module docstring and the `view_image_tools` docstring now say GleepGlorp gets the tool too (every agent and GleepGlorp).
2. `the_one/tools/image_tools.py`: `_ID_RE` is matched with `fullmatch` (the `^`/`$` anchors dropped), so a trailing newline no longer passes. `tests/test_view_image.py`: `ID_A + "\n"` added to the malformed-id parametrization.
3. `tests/test_view_image.py`: the `{"mcp_source_ids": ["gone"]}` case removed from `test_every_agent_has_it_registered_and_seeded` (it repeated `{}`); the GleepGlorp cross-scope test is kept.
**Falsification** (item 2): yes. With the new case added and the old `match` and `$` still in place, the `ID_A + "\n"` case failed; after the `fullmatch` fix it passes.
**Tests.** `tests/test_view_image.py tests/test_tool_images.py tests/test_factory.py tests/test_gleepglorp_build.py`: 141 passed. `ruff check` and `ruff format --check` on the_one/, tests/, scripts/, evals/: clean. No gate run (the Flight Director runs `make gate-full`).

---

## Decisions

### No byte reload after a restore (leg 2)
**Context**: DD5 and DD8 planned `load_turn_bytes` after `_restore_session` and `_resync_session_from_db` so a turn continuing on a rebuilt agent keeps its images (Architect cycle 2 called it load-bearing for DD6). The leg-2 design reviewer found the resync and connector reloads pointless (a new user message follows at once), and the Flight Director checked the restore: it keeps the cached session while a turn runs and otherwise rebuilds `existing.agent`, dropping an auth pause's in-memory deferred calls, so no turn ever continues on a rebuilt agent.
**Decision**: no byte reload; leg 2 drops AC10. The flight spec's DD5/DD8 reload text stands as the original framing.
**Impact**: less code and no extra reads per join; DD6's validity is unaffected (a rebuilt agent's next request always follows a new user message).

---

## Deviations

---

## Anomalies

---

## Session Notes
