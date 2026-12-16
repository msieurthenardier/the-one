# Sortie: Agents see tool images

**Status**: completed

## Charter

### Outcome
An agent sees the images its tools return (a goldfinch screenshot, for example) and can show one to the operator in its reply; models that can't see images keep working with the text placeholder.

### Why Now
First building block toward computer use (operator, 2026-12-15). Today an MCP image block reaches the model only as the text `[image: N bytes, mime=...]` (`the_one/mcp/client.py::MCPClient.call_tool`, the content-block flattening), and `MCPClientTool.execute` returns only that text, so an agent driving a browser through goldfinch can't check what is on the page. Computer use and voice were discussed and set aside; this sortie is image tool results in isolation.

### Success Criteria
- [x] **The model sees the image.** (Claude live in the HAT; the local-model clause rests on unit tests, the operator skipped its live steps.) A Claude agent asked "what's on this page?" takes a goldfinch screenshot and describes what the page shows; so does a vision model on one OpenAI-format provider (for example a local Ollama vision model). When a provider rejects an image for a model, the request is retried with the text placeholder, the turn completes, and the app remembers that model can't see images.
- [x] **Images are stored downscaled.** Tool images are saved with the chat at reduced size, up to 50 a chat (operator, 2026-12-15), and survive a server restart. Only the most recent images go to the model as images (the current turn's, DD5); older ones reach it as placeholders that carry the image's id.
- [x] **The agent can show an image.** Asked "show me that screenshot", the agent puts the image in its reply in the transcript, and it still shows after a reload. No thumbnail in the tool call's card.
- [x] **No orphaned images.** Deleting a chat, clearing a chat's messages (Purge and `/reset`), the retention sweep, deleting an agent's chats, deleting an agent, and GleepGlorp's chats each leave no image of those chats in the database, and deleted image bytes are not left readable on disk (`PRAGMA secure_delete=ON` plus the WAL checkpoint, sortie 20's standard). Tests cover each path plus an orphan check. An image block whose id isn't an image of this chat, or whose image fails to load, shows "Image not available" with the id (charter wording revised by the operator, 2026-12-15: no deletion path removes an image while a reply that shows it remains, so the realistic cause is a wrong id).

### Constraints
- No new dependency (Pillow is already a base dependency).
- Images are resized to fit each provider's limits rather than rejected.
- Telling the agent how to show an image is tool-result text (DD12), not platform prompt text: no platform prompt or tool description changes, so no eval run. If a leg finds it must change platform prompt text or a tool description, that change lands with an eval run compared against its baseline, token cost included (CLAUDE.md "Prompt evals").
- `SECURITY-MODEL.md` records the accepted risks (operator, 2026-12-15): a screenshot can show a secret, the secret masker reads text only, and stored images keep it until their chat is deleted. This replaces the current note that image blocks never reach a model or storage.
- `the_one/agent/core.py` is frozen; the operator approved one change (2026-12-15): a branch in `Agent._execute_tool` that accepts a text-plus-images tool result (DD4). Nothing else in `core.py` changes.
- Out of scope: Discord and Telegram delivery of the image (a reply there that shows an image gets a text line instead, DD11; sending it as a platform attachment, as charts do, is a follow-up candidate); built-in tools returning images (`read_file` on a PNG, for example; a follow-up candidate); a tool for the agent to look at an older image again (`view_image`; a follow-up candidate); showing the operator's own attachments in the transcript (they show as `[image]` today; a follow-up candidate that could reuse DD10 and DD11); computer use; voice.
- The app guide (`the_one/gleepglorp/guide/*.md`) is updated in the same flight if a page, label or route the guide cites changes.
- Module size (`tests/test_python_module_size.py`): at their ceilings today are `interfaces/web/app.py` (4067), `interfaces/web/api.py` (5053), `db/repositories.py` (4098), `db/schema.py` (3492) and `mcp/client.py` (1171); near the 800 default are `llm/ollama_provider.py` (757), `agent/core.py` (746) and `llm/anthropic_provider.py` (740). New code goes in new modules; an edit to a module at its ceiling is net-zero or raises the ceiling in the same change with a reason.

### User-facing surface
The image the agent shows in its reply (DD11) is a new transcript surface. Mockup (Design canvas, GleepGlorp AI design system): https://claude.ai/artifact/CNiRMq3nTKEDnhZbx6w13N (private to the operator).

- **Option B chosen** (operator, 2026-12-15): a compact preview card, 320 px wide, the image above a caption row ("Image from a tool · W × H" and a View button). Option A (the image at reply width, up to 640 px) was not chosen.
- **The viewer is in scope** (operator, 2026-12-15): View opens the image in an in-app dialog, with zoom and pan controls: zoom out, the zoom level, zoom in, Fit and 100% (the stored pixels), drag to pan when zoomed, and the keyboard (`+`, `-`, `0` for Fit, `1` for 100%, the arrow keys to pan, Esc to close). A browser tab is not an option: from the desktop app it opens the system browser, which has no session cookie.
- **Not-available state**: a dashed hairline box at the card's width with an image-off icon, "Image not available" and the id in monospace.
- **The tool call's card** shows the tool result's text as today, which now includes each image's placeholder line, instruction included (operator, 2026-12-15: the card shows what the agent saw).
- The mockup is a layout and copy reference drawn in the design system's tokens; the build uses `App.ui` factories (`App.ui.modal` for the viewer's dialog, the existing visual notice where it fits).

---

## Pre-Flight

### Objective
Let an image returned by a tool travel the whole way: from the MCP content block, through the agent loop as a downscaled `ToolImage` on the `ToolResult`, to the model in each provider's native shape (or as an id-carrying placeholder for a model that can't see images, for an image from an earlier turn, or past a request budget), into a `chat_images` table that every chat-deletion path empties, and back to the operator through a fenced `image` block in the agent's reply, drawn as a compact preview card with an in-app viewer.

### Open Questions
- [x] Secrets in screenshots? → accept the risk and document it (operator, 2026-12-15; DD13)
- [x] How long does an image live? → stored with the chat, downscaled (operator, 2026-12-15; DD8)
- [x] Does the operator see it? → the agent shows it in its reply; no thumbnail in the tool card (operator, 2026-12-15; DD11)
- [x] How does the app know a model can see images? → try, then fall back and remember (operator, 2026-12-15); a provider's own capability report is consulted first where it exists (DD7)
- [x] Deletion? → images go with every chat-deletion path, no orphans, secure delete (operator, 2026-12-15; DD9)
- [x] Which images does the model see? → the current turn's (operator, 2026-12-15; DD5), within a per-request budget (Architect review)
- [x] How does the agent learn to show an image? → in the placeholder text, tool-result text with no eval run (operator, 2026-12-15; DD12)
- [x] Mockup choice → Option B, the compact preview, with the in-app viewer and zoom and pan controls (operator, 2026-12-15)
- [x] What does "image not available" cover? → a wrong id (not an image of this chat) or a failed load (operator, 2026-12-15; charter criterion 4 reworded)
- [x] Touch the frozen `core.py`? → one branch in `_execute_tool`, approved (operator, 2026-12-15; DD4)
- [x] A storage cap? → 50 images a chat (operator, 2026-12-15; DD3, DD8)
- [x] Leg split? → three legs plus a HAT (operator, 2026-12-15)
- [x] The placeholder line in the tool card? → shown as is (operator, 2026-12-15)
- [x] DD6's cost: once a chat has had a tool image, Claude no longer sees its earlier turns' reasoning in that chat, and each turn misses the prompt cache from the previous turn onward → accepted (operator, 2026-12-15)
- [x] Does an agent with Rich visuals off still render `image` blocks? → yes: the switch governs the platform prompt's visuals section, and this feature adds no prompt text; outbound already ignores the switch (Flight Director, 2026-12-15)

### Design Decisions

**DD1. Types: `ToolImage` on `ToolResult`; `ToolResult.content` stays a string; the codec keeps the metadata.**
- New dataclass `ToolImage` in `the_one/llm/base.py`: `id: str` (`img_` + 16 lowercase hex from `secrets.token_hex(8)`), `media_type: str`, `width: int`, `height: int`, `stored: bool` (False when the chat's cap, DD3, kept it out of storage), `data: str | None` (base64 of the downscaled bytes; `None` when not in memory).
- `ToolResult` gains `images: list[ToolImage] = field(default_factory=list)`. `content` keeps its `str` normalisation (`ToolResult.__post_init__`), so every consumer that reads `content` today (codec projection, telemetry, CLI, chat search) is unchanged; each image's placeholder line (DD12) is part of `content`.
- `Message.__post_init__`'s USER-only rule for `list[ContentBlock]` is unchanged: images ride on `ToolResult`, never on a `Role.TOOL` message's `content`.
- **Leg 1** extends the codec (`the_one/db/codec.py`, `_tool_result_to_dict` and its decoder): each image is stored as `{"id","media_type","width","height","stored"}` under `tool_result.images`, never the bytes. Decoding gives `ToolImage`s with `data=None`. This metadata is what DD6's rule reads, so it must exist from leg 1 (Architect review, high 1).

**DD2. Tools can return images: `ToolOutput`.**
- New dataclass `ToolOutput(text: str, images: list[RawImage])` in `the_one/tools/base.py` (`RawImage`: `media_type`, `data` base64 as received). `Tool.execute` may return `str` or `ToolOutput`; every existing tool keeps returning `str`.
- `MCPClientTool.execute` (`the_one/mcp/_tool.py`, `execute` at ~143, `return result.text` at ~192) returns `ToolOutput` when the result carries image blocks, built from `MCPToolResult.raw` (each raw image block keeps `data` and `mimeType`), and plain `str` otherwise. Goldfinch's `captureScreenshot` returns PNG image content, which matches this premise.
- The model-facing text carries one app-authored placeholder line per image in the block's original position, replacing the client's `[image: N bytes, mime=...]` text. Mechanism is the leg's call: either `mcp/client.py`'s flattening emits a positional marker (a net-zero edit there) or `_tool.py` rebuilds the text from `raw`. Audio, resource and resource-link placeholders are unchanged.
- Only MCP tools produce images in this sortie.

**DD3. Image processing: a new module, raster only, bounded, off the event loop, capped per chat.**
- New module `the_one/tool_images.py`: `prepare(raw, *, already_in_chat: int) -> ToolImage | Refusal`.
- Accepts `image/png`, `image/jpeg`, `image/webp`, `image/gif` (first frame). Anything else (SVG included) is refused: the placeholder says the image could not be shown and why, in plain words.
- Bounds: decoded byte size at most 20 MB; after `Image.open` and before `.load()`, the module's own `width × height` check against a named pixel limit. `Image.MAX_IMAGE_PIXELS` is process-global and `warnings.catch_warnings` is not thread-safe, so neither is changed per call (Architect review).
- Downscale, keeping the aspect ratio, until the long edge is at most 1568 px **and** the image is at most about 1.15 megapixels (Claude's guidance; a 16:9 screenshot lands near 1430×805). Re-encode: PNG (optimised) by default; JPEG quality 85 when the PNG would exceed 1 MB, after converting RGBA and palette images to RGB. Re-encoding means only raster bytes the app produced are ever stored or served (DD10).
- Runs in `asyncio.to_thread`.
- **Storage cap: 50 images a chat** (operator, 2026-12-15). `already_in_chat` is the number of stored `ToolImage`s (`stored=True`) in the agent's history (all turns are decoded with metadata, DD1, so the count is local; Purge and `/reset` empty the history and reset it). Past the cap the image is still prepared and can reach the model this turn, but `stored=False`, and its placeholder line says the chat's image limit is reached and it won't be kept. Showing it later gives "Image not available".
- Constants are module-level and named, so a leg can tune them with a recorded reason.

**DD4. The agent loop: one approved branch in `_execute_tool`.**
- Operator approval (2026-12-15), scoped to this branch only: in `Agent._execute_tool` (`the_one/agent/core.py` ~644-657), when `tool.execute` returns a `ToolOutput`, mask the text (`prepared.safe_mask`), govern the text (`self._govern`), then call one helper in `the_one/tool_images.py` that prepares each image (DD3), builds the placeholder lines (DD12) and returns the `ToolResult(content=..., images=[...])`. A plain `str` takes today's path unchanged.
- The governor runs before the helper places the placeholder lines, so a truncation can cut an image's positional marker; the helper appends the line of any image whose marker is missing, so every image keeps its id line.
- The secret masker does not read images (accepted risk, DD13). The governor's byte budget applies to text; images are bounded by DD3 and DD5.
- The image window and memory freeing are not in `core.py` (DD5).

**DD5. The image window is a rule applied when the request is built (operator: the current turn).**
- A shared helper (`the_one/llm/_image_wire.py`) decides, per request, which `ToolImage`s go as images: only those with `data` on tool results **after the last `Role.USER` message**, within the provider's budget:
  - **Anthropic and plan**: the first 20 of the turn, in order, and a total under a named byte budget (well below the 32 MB request cap, user attachments counted). Within a turn the set only grows, so the history stays append-only and the turn's own thinking blocks stay valid.
  - **OpenAI, OpenRouter and Ollama** (no signed thinking): the latest 4 of the turn, and the same byte budget. Older images of the turn drop to their placeholders mid-turn, which these providers allow; it keeps small local models inside their context (Ollama truncates from the front, system prompt included, when `num_ctx` overflows).
  - Images left out reach the model as their placeholder line, already in `content`.
- `core.py` is not touched for the window. **Memory** (Architect cycle 2, H2): `decode_messages` is pure, so a decoded agent never holds bytes; they build up in the long-lived web `Session.agent`, which survives turn after turn without a restore. The web layer frees them at turn start, at the `repair_unanswered_tool_calls(session.agent.messages)` site (`app.py` ~2867), where every tool result already comes before the new user message; cap-excluded images included. Connector agents are rebuilt from the database for each inbound message and need nothing.
- **Reload** (SUPERSEDED by the leg-2 flight-log decision "No byte reload after a restore"; `load_turn_bytes` was never built, and leg 5's `view_image` is how an agent looks again) (leg 2): an async `_chat_images.load_turn_bytes(conn, session_id, messages)` runs after decode in `_restore_session` (~2077) and `_resync_session_from_db` (~2162) and fills `data` for the stored images of tool results after the last user message. This is load-bearing: without it, a rejoin mid-turn (an auth pause) shrinks the Anthropic image set, which breaks "only grows" and DD6's validity. A cap-excluded image of the current turn cannot be reloaded, so Anthropic requests carry only stored images (`stored=True`); past the cap, an image reaches a Claude model as its placeholder only, and the OpenAI-format and Ollama providers, which have no signed thinking, still get it that turn.
- Cost accepted (operator): after the turn, the agent can still show any stored image by id (DD11) but cannot look at it again.

**DD6. Thinking: a stateless rule, applied when the Anthropic request is built.**
- If any `Role.TOOL` message before the last `Role.USER` message has `tool_result.images` (the stored metadata, bytes or not), the request replays **no thinking block from any assistant message before that user message**. Removing blocks from the front of the history is allowed; the current turn's blocks were all produced with the earlier images already absent, so they stay valid.
- Stateless: it needs no flag, holds after a reload (`_restore_session` rebuilds the agent from the database on every join, so an in-memory "just dropped an image" event would miss), and keeps the stored thinking, which the transcript shows on reload (`codec.py` projects `thinking` events).
- It never emits an empty assistant message: it post-filters the built API messages the way `_strip_thinking_blocks` does (`anthropic_provider.py` ~195-215), dropping a thinking-only message, not by passing `thinking_active=False` into `_to_api_message`, whose fall-through would send `content: ""`.
- **Unclosed tool loop** (Architect cycle 2, M1): a turn that ended at the step limit (`core.py` ~409-411) or a cancel with no partial text leaves `assistant(thinking + tool_use), tool_result` directly before the next user message. With that thinking dropped, the API may reject the request ("a final assistant message must start with a thinking block"). The leg-1 probe checks it; if it applies, the stateless fix is: when DD6 fires and the message just before the last USER message is a TOOL message, every request of that turn goes without `thinking`.
- **Cost accepted** (operator, 2026-12-15): in a chat that has had a tool image, Claude no longer sees its earlier turns' reasoning, and each turn misses the prompt cache from the previous turn's first assistant message onward (earlier turns already match).
- It applies only to chats with earlier images. Existing prefix drift in thinking chats (the date line rebuilt on every restore, `search_tools` changing the tools mid-turn) is logged as a squawk candidate, not fixed here.
- `anthropic_provider.py` is 740 lines: the rule lives in the DD5 helper module and is called from `_build_kwargs`.
- Not chosen: `thinking.block_binding.prefix_mismatch_behavior` (beta `thinking-binding-controls-2026-08-01`). It depends on a beta, and `AnthropicPlanProvider` sets `default_headers={"anthropic-beta": OAUTH_BETA_HEADER}` (`anthropic_plan_provider.py` ~98), which a per-request beta header would replace unless merged. A possible later addition.

**DD7. Provider shapes, and try-then-fall-back.**
- Serialisation is per request and never stored; the DD5 helper builds the image parts.
- **Anthropic and `AnthropicPlanProvider`** (shared `_to_api_message`): the `tool_result` block's `content` becomes `[{"type":"text","text":content}, {"type":"image","source":{"type":"base64",...}}, ...]` when it has images in the window; a plain string otherwise (unchanged).
- **OpenAI, OpenRouter (subclass) and Ollama `/v1`**: tool messages stay text. After the run of `role:"tool"` messages for one assistant step, the request carries one extra `role:"user"` message: a short text naming the images and the calls they came from, then one `image_url` data-URI part per image. **Premise to verify at leg design** (current OpenAI and Ollama docs, or a probe): whether `role:"tool"` content parts accept images today; if one does, use it natively instead.
- **Ollama native `/api/chat`**: the same extra user message, with the images in its `images` array.
- `ollama_provider.py` is 757 lines: the OpenAI-format and Ollama shaping lives in the shared helper (`openai_provider.py`'s `_content_block_to_api` comment already asks for that sharing).
- **Which models get images**: a provider's own report is read first where it exists: Ollama's `capabilities` (contains `vision`; the `ollama_api.py` capability cache) and OpenRouter's model input modalities if its cached model list carries them (verify at leg design).
- **Fall-back trigger** (Architect cycles 1 and 2): a request that carried images and failed before any chunk was yielded is retried once without images when:
  - the failure is an HTTP status response of 400, 415 or 422, or 500 for the Ollama family (Ollama answers "missing data required for image input" with a 500; verify at leg design), whatever its wording: this covers the servers behind the Ollama provider (LM Studio, vLLM, llama.cpp) and templates that refuse a user message after a tool message;
  - and it is the turn's first request that carries images (stateless test: no assistant message follows the turn's first image-bearing tool result). Once a request with images has succeeded, a later failure is not about capability, and stripping images that come before the turn's own thinking blocks would invalidate them.
- Never a trigger: connection errors, timeouts, 401, 403, 404, 408, 409, 429, 503, 529, or a context-length message. A local vision model cold-loading in Ollama can time out, and the retry would then succeed and mark it blind.
- If the retry succeeds, `(provider id, model)` joins a process-level set (`_NO_IMAGE_MODELS`, the `_NO_THINKING_MODELS` pattern) and gets placeholders only; a restart re-probes once. Never remembered: a model whose provider reports vision (Ollama `capabilities`), and any Anthropic model (every current Claude model accepts images), for which only that one request goes without images.
- OpenAI `stream`/`complete` and Ollama `stream` have no retry loop today; the helper supplies one small wrapper. Anthropic gains the equivalent through its existing strip-and-retry loop (`_strip_for_bad_request`), so every provider falls back the same way.

**DD8. Storage: a `chat_images` table, written in the chat's save transaction (schema v63).**
- `CREATE TABLE chat_images (id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE, media_type TEXT NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL, data BLOB NOT NULL, created_at TEXT NOT NULL)` plus an index on `session_id`. `CURRENT_VERSION` 62 → 63 with the guarded `if version < 63:` idiom, delegating to a helper (`_chat_images.migrate_v63`, as `_chat_search.migrate_v61` does) because `schema.py` is at its ceiling. The existing `== 62` pins move to 63.
- New repository code lives in `the_one/db/_chat_images.py`; `repositories.py` gains only the calls.
- `ChatSessionRepository.update` inserts the bytes inside its existing `write_transaction`, and only when the `UPDATE` changed one row (a chat deleted between the check and the write must not raise a foreign-key error and fail the save): the chat's images with `data` and `stored=True` that are not yet stored (`INSERT OR IGNORE`). Pending images are an optional argument; the session tracks which ids are already stored, so a save does not resend their bytes.
- **Unreferenced images** (Architect cycle 2, M3) are deleted after the save commits, in DD9's bounded batches (`id NOT IN` the referenced set, re-checked per batch), never inside the save transaction (`/reset` would otherwise delete up to 50 images in one hold). `update` derives the referenced ids itself from the messages it already parses before the lock (`_chat_search.extract`, `repositories.py` ~3488), so a caller can never delete every image by passing no ids.
- Callers of `update`: `_save_session_to_db` (`app.py`), the connector inbound save (`connectors/inbound.py`) and `PUT /chat/sessions/{id}` (`api.py` ~3626, which passes stored JSON and no pending images: it keeps every image its messages still reference). A helper beside `encode_messages` returns the JSON and the pending images together, so the callers don't grow.
- The cascade relies on `PRAGMA foreign_keys=ON` (the single shared connection, `connection.py` ~57, and the test template set it). A test pins `PRAGMA foreign_keys` = 1 after `init_db` and `PRAGMA foreign_key_list(chat_images)`. `agents.md` records that a future `DROP TABLE chat_sessions` with foreign keys on cascades every image away, so a rebuild must keep them.
- The codec stays pure; the current turn's bytes are reloaded after decode by `_chat_images.load_turn_bytes` (DD5). (SUPERSEDED: no byte reload was built, see the flight-log decision "No byte reload after a restore"; `view_chat_image`, leg 5, is how an agent looks again.)

**DD9. Deletion: every path, no orphans, nothing readable, bounded lock holds.**
- Paths that delete chat rows lose their images by cascade: one chat (`ChatSessionRepository.delete`, reached by `DELETE /chat/sessions/{id}` and the WebSocket `delete_session`, `app.py` ~3970-3988), an agent's chats (`delete_all_for_agent` through `_chat_chunks.delete_chats_chunked`), the retention sweep (`delete_older_than`, GleepGlorp's window too) and agent delete (`SQLiteAgentStore.delete`).
- Paths that keep the row: Purge (`purge_messages`) deletes the chat's images explicitly; `/reset` and any other rewrite save through `update`, whose unreferenced-image delete (DD8) removes them.
- **Bounded lock holds** (Architect cycles 1 and 2): deleting image BLOBs under `secure_delete` costs time the chunker does not predict today (`_chat_chunks.py` estimates from `length(CAST(messages AS BLOB))`, `CHUNK_BUDGET_S = 0.2`). The 50-image cap (DD3) bounds the worst case.
  - **Chunked paths** (an agent's chats, the retention sweep): the images go by cascade inside the chat's own chunk transaction, so the sweep keeps its "no false deletion" re-check (`updated_at < cutoff` inside each chunk; a chat revived by a save is not touched, its images included). The estimate adds the chat's image bytes, so a heavy chat becomes a chunk of its own.
  - **One-chat paths** (one chat, Purge, and the unreferenced delete after a save, DD8): images are deleted in bounded batches, each its own transaction, before the chat row or the message rewrite; each batch's `DELETE` re-checks its condition in SQL. A crash between batches leaves a chat that still exists with fewer images: nothing is orphaned (cascade) and nothing deleted stays readable once the checkpoint runs.
- **WAL**: one checkpoint per operation, after its last batch or chunk, never per batch (`checkpoint_wal` holds the write lock while it folds the whole WAL, `connection.py` ~77-80); it runs inside the repository (the `_chat_images` helper), busy tolerated as in sortie 20, not route by route. This also closes the same WAL gap for chat text on those paths. The chunk-budget test times it too.
- **Guards**: `tests/test_chat_search_erasure.py` extends its victim and bystander assertions to `chat_images`, its source scan to SQL that deletes or writes `chat_images`, and its path list to the PUT and WebSocket delete paths. A raw-bytes test (the `test_deleted_chat_content_is_gone_from_the_db_and_wal_files` pattern, a neighbouring chat kept) proves a deleted image's marker bytes are gone from the database and WAL files. An orphan check asserts no `chat_images` row lacks its chat after every path.
- Known race, not new: Purge does not evict the in-memory session (squawk 0429), so an in-flight turn's later save can rewrite the chat; it can re-insert only images its own messages reference, the same exposure chat text has today.

**DD10. The image route.**
- `GET /api/chat/sessions/{session_id}/images/{image_id}` in `the_one/interfaces/web/chat_read_api.py` (76 lines; already attached as a router). Returns the stored bytes with the stored `media_type` (only DD3's four raster types can exist), `Cache-Control: no-store` (a deleted image must not survive in the browser cache), `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'` and `Cross-Origin-Resource-Policy: same-origin`. 404 when the image does not exist or belongs to another chat.
- Authentication is the existing gate (the `SameSite=Strict` session cookie for the transcript's `<img>`; bearer for tools).
- It is the app's first byte-serving route; `agents.md` records the headers as the convention for the next one.

**DD11. The agent shows an image with a fenced `image` block (mockup: Option B and the viewer).**
- In a reply the agent writes a fenced block whose info word is `image` and whose body is one image id. `transcript.js`'s `mdOpts().codeBlockRenderers` gains `image` beside `chart` and `widget`.
- **No streaming draw** (sortie 16, `agents.md` "No streaming draw"): the image draws when its text is rendered (a reply when its turn ends; on reload from the stored text). `turn-work.js`'s `previewFor` hides `image` fences in the streaming preview as it does `chart` and `widget`, and the differential test in `tests/browser/test_flow_chat_turn_work_states.py` gains the case.
- `App.ui.toolImage` (`static/js/ui/tool-image.js`) builds the compact preview card: the image at 320 px wide above a caption row, "Image from a tool · W × H" (the loaded image's natural size, monospace, tabular numbers) and a View button. A body that is not exactly one well-formed id falls back to the code well. When the image fails to load (an id that isn't an image of this chat, a cap-excluded image, or a load error; the browser does not say which), the card becomes the not-available state: "Image not available" with the id in monospace (the existing visual notice control if it can carry the id, otherwise the factory's own state).
- `App.ui.imageViewer` (`static/js/ui/image-viewer.js`) opens from View, built on `App.ui.modal` (its focus trap, Esc and focus return). Controls: zoom out, the zoom level (percent of the stored pixels), zoom in, Fit and 100%; drag to pan when the image is larger than the view; keys `+`, `-`, `0` (Fit), `1` (100%) and the arrows (pan). Zoom runs from Fit to 400% in steps of 1.25×; it opens at Fit. Every control has a label or `aria-label`; the zoom level is announced politely.
- Each new factory gets its `docs/ui-control-inventory.md` row, an owned class and a `tests/browser/test_ui_*.py` caller (the inventory guards). The Accessibility Reviewer covers both at the flight review.
- Rendered whatever the agent's Rich visuals switch says (the switch governs prompt text; this feature adds none).
- Outbound to Discord and Telegram: `the_one/visuals/outbound.py` replaces an `image` block with a text line ("Image: open this chat in the app to see it.", the widget pattern), so a platform never receives the bare id.
- The block format is documented beside the others (`docs/image-format.md`, alongside `chart-format.md` and `widget-format.md`).

**DD12. The placeholder line teaches the agent (operator, 2026-12-15).**
- Each image's line in the tool result's text carries its id, size and how to show it, for example `[image img_0123456789abcdef, 1280×720 PNG. To show it to the user, put a fenced block with the info word image and this id in your reply.]`. Exact wording is set at leg design with this must-mention list: the id; the size; how to show it (from leg 3, when display exists; leg 1's line omits it); for a refused image, that it can't be shown and why; for a cap-excluded image, that the chat's image limit is reached and it won't be kept.
- It is tool-result text: no platform prompt or tool description changes, no eval run. The tool card shows it as is (operator).
- The same line is what a model that can't see images, a later turn, or a request past its budget reads.

**DD13. `SECURITY-MODEL.md`.**
- **Leg 1** replaces the Secrets section's "images are not masked … an image carries no secret today … If image results are ever forwarded to a model, masking will not cover them, and that change must address secrets" note (~1322-1328), which becomes false in leg 1, with the accepted risks (operator, 2026-12-15): a tool image can show a secret; it goes to the agent's provider; the masker reads text only.
- **Leg 2** adds that stored images keep it until their chat is deleted, and the deletion guarantees (DD9).
- **Leg 3** adds a "Tool images" subsection: untrusted image decoding (raster allowlist, byte and pixel bounds, re-encode); the route's headers; images as planted content (an image can carry instructions, the same posture as planted text, sortie 11).

**DD14. Test apparatus.**
- A stub MCP tool returning image blocks: an image tool added to a fixture MCP server (`tests/fixtures/mcp/hello_server.py` or `rich_http_server.py`), driven by the mock provider's scripted `tool_calls` (`the_one/llm/mock.py`) in browser tests, and `FakeLLM` capturing each provider's request shape in unit tests.
- No live model in automated tests; live models only in the HAT.

### Citation Audit

Verified against the working tree at `cf27f581` (Flight Director spot-checks, three read-only explorers and the Architect's review, 2026-12-15):

| Citation | Status |
|---|---|
| `the_one/mcp/client.py::MCPClient.call_tool` ~1127-1170: every block goes to `raw_blocks` via `model_dump(mode="json", by_alias=True)`; an image block becomes `[image: N bytes, mime=...]` text; `MCPToolResult(text, raw, structured, is_error)` | verified |
| `the_one/mcp/_tool.py::MCPClientTool.execute` at ~143 returns `result.text` (~192); `raw` is dropped | verified (corrected by the Architect: the file has 192 lines) |
| `the_one/tools/base.py::Tool.execute` returns `str` (~136) | verified |
| `the_one/agent/core.py::Agent._execute_tool` ~644-657: `wait_for(tool.execute)`, then `prepared.safe_mask(output)`, then `self._govern(output, ...)`, then `ToolResult(content=output)`; `core.py` is frozen (`agents.md` ~1052) | verified |
| `the_one/llm/base.py::ToolResult.__post_init__` json-dumps non-str content; `Message.__post_init__` raises `AssertionError` for list content on non-USER roles | verified (`tests/test_llm_base.py:91-148` pin it) |
| `the_one/llm/anthropic_provider.py::_to_api_message` ~687-704: `tool_result` content is a plain string; thinking replayed verbatim when `thinking_active` (~705-714); `_strip_thinking_blocks` ~195-212; `_NO_THINKING_MODELS` (~163); `_strip_for_bad_request` ~543-566; adaptive thinking only (~401) | verified |
| `the_one/llm/anthropic_plan_provider.py::AnthropicPlanProvider` subclasses `AnthropicProvider`, no `_to_api_message` override; `default_headers={"anthropic-beta": OAUTH_BETA_HEADER}` (~98) | verified |
| `the_one/llm/openai_provider.py::_to_api_message` ~267-271 tool message `{"role":"tool","tool_call_id","content": str}`; no retry loop in `stream`/`complete` (~196-210); `OpenRouterProvider(OpenAIProvider)` has no override | verified |
| `the_one/llm/ollama_provider.py` `/v1` `_to_api_message` ~721 and native `_to_native_message` ~557-598 (tool text only; user `images` array); no retry loop in `stream` (~396-436); fronts LM Studio, vLLM and llama.cpp (~148-152) | verified |
| `the_one/db/repositories.py::ChatSessionRepository.update` ~3489-3498: one `UPDATE chat_sessions SET title, messages, updated_at` plus `index_chat` when `changed == 1`, inside `write_transaction` | verified |
| `ChatSessionRepository.delete` ~3500, `delete_all_for_agent` ~3517, `delete_older_than` ~3532, `purge_messages` ~3562 (keeps the row, `messages='[]'`); WebSocket `delete_session` (`app.py` ~3970-3988); `PUT /chat/sessions/{id}` (`api.py` ~3626) | verified |
| `the_one/db/_chat_chunks.py` estimates cost from `length(CAST(messages AS BLOB))` (~60-67, ~125-135); `CHUNK_BUDGET_S = 0.2` (~42) | verified (Architect) |
| Live `chat_sessions` has no FK to `agents` (v5 rebuild dropped it); chats are deleted by hand on every path | verified (`schema.py:318-350`) |
| `the_one/db/connection.py` sets `foreign_keys=ON` and `secure_delete=ON` (~57-60); `checkpoint_wal` (~65) is called only by agent delete (`api.py` ~1257); migration v57 runs its own inline checkpoint | verified (corrected by the Architect) |
| `the_one/interfaces/web/app.py::_save_session_to_db` ~2233-2252: `encode_messages(session.agent.messages)` then `repo.update`; `_restore_session` rebuilds the agent from the stored row on every join (~2077-2085, ~2171-2181) | verified |
| `CURRENT_VERSION = 62` (`schema.py:21`); v61 delegates to `_chat_search.migrate_v61` (~3470-3475) | verified |
| `tests/test_chat_search_erasure.py`: `PATHS` (137), `ALLOWED_RUNTIME` (350), `test_every_sql_that_removes_or_rewrites_chats_is_a_known_path` (387), `test_the_guard_scan_can_fail` (406) | verified |
| `transcript.js::mdOpts` ~124: `codeBlockRenderers: { chart, widget }`; `turn-work.js::previewFor` (~92); `agents.md` "No streaming draw (sortie 16)" | verified |
| `the_one/interfaces/web/chat_read_api.py` exists (76 lines) | verified |
| Module ceilings in `tests/test_python_module_size.py`: `app.py` 4067, `api.py` 5053, `repositories.py` 4098, `schema.py` 3492, `mcp/client.py` 1171, each equal to the current length | verified |
| No route in the app returns non-JSON bytes; the only CSP is the frame policy on `GET /`; the session cookie is `SameSite=Strict` (`middleware.py` ~273) | verified |

### Prerequisites
- [ ] `main` at or after `cf27f581`; branch `sortie/29-agents-see-tool-images` created at execution start (re-check `origin/main` first: sortie 28's renumbering lesson).
- [ ] Leg 1 design verifies DD7's premises (image parts in `role:"tool"` messages for OpenAI-format providers and Ollama; OpenRouter's input modalities in its cached model list) before choosing the extra-user-message shape.
- [ ] HAT only: a vision model in the host's Ollama (none installed today; `ollama list` shows text models only). The Flight Director pulls a small one at HAT time and records which.
- [ ] HAT only, operator: a Claude provider on the scratch instance, and goldfinch reachable from it as an MCP server. Both need credentials (a provider token, a goldfinch key), which only the operator handles; re-verified at HAT start, not now.

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete — every code-asserting design decision verified
- [ ] Prerequisites verified *(execution-time items above)*
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
Leg 1 makes images reach the model: the types and codec metadata (DD1), MCP passthrough (DD2), processing and the cap (DD3), the approved agent-loop branch (DD4), the window and budgets (DD5), the thinking rule (DD6), and every provider's shape with try-then-fall-back (DD7), plus the Secrets note in `SECURITY-MODEL.md`. At its end a saved chat holds image metadata but no bytes. Leg 2 stores and deletes them: schema v63 and the save transaction (DD8), every deletion path with bounded batches, the WAL step and the guards (DD9). Leg 3 shows them: the route (DD10), the fenced block, the preview card, the viewer with zoom and pan, the streaming preview and the outbound line (DD11), the placeholder's show instruction (DD12) and the documentation (DD13). The HAT runs live models against goldfinch. Nothing is committed per leg: one review and one commit for the flight.

### Checkpoints
- [ ] A stub MCP tool's image reaches a captured Anthropic request as an image block and an OpenAI-format request as an image part; budgets hold; a failed image request is retried without images and the model is remembered only when the retry succeeds
- [ ] A turn after an image turn sends no earlier image and replays no earlier thinking, also after a reload, and never sends an empty assistant message
- [ ] A saved chat holds image rows, not bytes in its JSON; the 51st image is not stored; every deletion path leaves none, the raw-bytes test passes, and a heavy chat's delete stays within the chunk budget
- [ ] A reply with an `image` block draws the preview card when the reply renders and after reload; View opens the viewer with zoom and pan; an id that isn't an image of this chat shows "Image not available" with the id

### Adaptation Criteria

**Divert if**:
- DD6's rule turns out not to keep every replayed thinking block valid (a probe with `prefix_mismatch_behavior` pinned to `"error"` rejects a request the rule built, an unclosed tool loop and a mid-turn rejoin included): stop and bring the window decision back to the operator.
- Writing image bytes inside `ChatSessionRepository.update` measurably holds the write lock past the search index's budget (M38 F2): redesign the write before continuing.
- A second, independent cluster of decisions appears (for example the platform-attachment delivery): it becomes its own sortie.

**Acceptable variations**:
- DD3's and DD5's constants (size, pixel limit, format threshold, per-request counts, byte budget) tuned with a recorded reason. The 50-image cap is the operator's and is not tuned.
- DD2's marker mechanism and DD7's per-provider shape chosen at leg design within the decision's limits.
- The placeholder's exact wording within DD12's must-mention list.

### Legs
> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses.

- [x] `images-reach-the-model` - DD1-DD7 and DD13's leg 1 part: types and codec metadata, MCP passthrough, processing and the cap, the approved `_execute_tool` branch, the window and budgets, the thinking rule, provider shapes with try-then-fall-back. Risk tier high (shared interface across all providers; replayed thinking; the frozen loop).
- [x] `stored-and-deleted` - DD8-DD9 and DD13's leg 2 part: schema v63 and the save transaction, the current turn's byte reload (`load_turn_bytes`; superseded, never built), every deletion path with chunk cascades, bounded batches and one WAL step, the erasure guards and the raw-bytes test, and the `agents.md` notes (the foreign-key cascade footgun, the byte-serving headers convention). Risk tier high (schema migration; deletion guarantees).
- [x] `shown-in-the-transcript` - DD10-DD12 and DD13's leg 3 part: the image route, the fenced `image` block, `App.ui.toolImage` and `App.ui.imageViewer` (zoom and pan), the streaming preview, the outbound text line, the placeholder's show instruction, `agents.md`, `docs/image-format.md`, the new test ids in `docs/ui-testid-registry.md` and the app guide check. Risk tier medium (a new byte-serving route; two new UI controls).
- [x] `hat` - operator-run human acceptance test: a Claude agent and a local vision model on goldfinch screenshots; show, view with zoom and pan, reload, a made-up id, delete. (Steps 0-5 and 9 passed; the local-model steps 6-7 skipped by the operator; optional step 8 not run.)
- [x] `look-again` - added during the HAT (fix-vs-feature gate, operator rulings 2026-12-15): `view_chat_image(image_id)`, a platform tool for every agent and GleepGlorp that shows a stored image from the same chat to the model again. Prompt evals waived by the operator.

---

## Post-Flight

### Completion Checklist
- [x] All legs completed
- [ ] Code merged
- [x] Tests passing (every standard gate passed, in both engines from leg 3 on; a pure lane-list edit is not a FULL change, so `make gate-full` was not required)
- [x] Documentation updated

### Verification
- **Automated**: unit tests with a stub MCP tool returning image blocks and `FakeLLM` capturing each provider's request shape (Anthropic, plan, OpenAI, OpenRouter, Ollama `/v1` and native), the window and budgets, the fall-back and its memory, the thinking rule across a reload; `the_one/tool_images.py` bounds (oversize, decompression bomb, SVG refused, RGBA to JPEG) and the cap; codec round trip without bytes; the v63 migration and the foreign-key pins; every deletion path plus the orphan check, the raw-bytes test and the chunk budget; the erasure guard; the route's headers and 404s; browser tests (`chats-transcript`, fixture MCP image tool and the mock provider) for the card when the reply renders, on reload and not available, the viewer's zoom, pan and keys, and the streaming preview hiding the fence. Gate: `make gate QUERY='...'` as the leg-execution crew file directs; `make gate-full` before merge if the selector reports a FULL change.
- **HAT** (operator, live): on a scratch dev instance (port 8486 or higher, scratch data directory under `$HOME`), a Claude agent with goldfinch describes a page from a screenshot and shows it; a local Ollama vision model does the same; a text-only model completes the turn with the placeholder; reload keeps the shown image; View opens the viewer, and zoom, pan, Fit, 100% and Esc work by mouse and keyboard; an agent asked to show a made-up id gets "Image not available" with the id; deleting the chat removes its images (route 404).
