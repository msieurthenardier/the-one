# Leg: look-again

**Status**: completed
**Flight**: [Agents see tool images](../flight.md)

## Objective
An agent can look at a stored image of its chat again: a built-in `view_image` tool takes an image id and returns that image to the model for the current turn. A later turn can then check an earlier screenshot instead of trusting, or doubting, what it wrote about it.

## Context
- **HAT finding (2026-12-15, step 2).** Claude described a goldfinch screenshot accurately in the turn it was taken. In a later turn, by design (DD5: the current turn's images only; DD6: earlier reasoning dropped), it had only the placeholder line. It concluded it had never seen the image and called its accurate description "invented". The Flight Director checked the stored image: the description was right.
- **Operator ruling (2026-12-15):** a "look again" tool. The window stays the current turn's images (DD5), and history stays append-only (DD6 is unchanged). The cost is paid only when the agent asks.
- **Flight Director call: this is a FEATURE, not a fix** (a new built-in tool). Per the fix-vs-feature gate it gets a scoped design review before implementation. Its description and parameter schema are platform prompt text (CLAUDE.md "Prompt evals"), so it lands with an eval run compared against the baseline, token cost included. The operator accepted the plan-quota cost when choosing this option. **Superseded (operator, 2026-12-15): the eval runs were waived** once the tool became a platform tool and the runs came to roughly 2,000 Haiku runs. `measure-prompt` gives +55 tokens; the pins carry the waiver comment. See the flight log.
- The HAT continues meanwhile with the steps this leg does not touch; step 2 is re-run after this leg lands.

## Inputs
- Legs 1-3 (commit `348e177d`):
  - `ToolOutput`/`RawImage` (`the_one/tools/base.py`);
  - `build_tool_result`, `placeholder_line`, `stored_count` (`the_one/tool_images.py`);
  - the wire window (`the_one/llm/_image_wire.py`);
  - `chat_images` with `(id, session_id, media_type, width, height, data)` (`the_one/db/_chat_images.py`);
  - `ToolImage.persisted` (leg 2) and the pending-insert filter.
- Built-in tool registration (`the_one/tools/builtins.py`, `get_tools`), tool exposure for small models (sortie 11, `the_one/agents.md` "Tool exposure (sortie 11)"), and `search_tools`.

## Design (Flight Director draft; the design review checks it against the code)
- **The tool.** `view_image(image_id: str)`. The description is one or two plain sentences, for example: "Look again at an image from an earlier tool result in this chat. Pass the image's id (img_ followed by 16 characters) from its placeholder line."
- **Scope.** It only reaches images of the chat the agent is running in: a lookup by `(session_id, image_id)`. Any other id, a malformed id, an image not stored (over the cap) or an image deleted meanwhile gives a short text result: `No image img_… in this chat.` No error, and the id is echoed only after its shape is checked.
- **Result.** The stored image goes back to the model as an image of the current turn: the same id, `stored=True`, already persisted, so it is never inserted again and never counts again toward the 50-image cap (`stored_count` counts distinct ids). The line reads, for example, `[image img_…, W×H PNG, shown again. To show it to the user, …]`.
  - The bytes come from `chat_images`, read off the event loop, or from the in-memory history while they are still there. No re-decode or re-encode is needed: the stored bytes are already app-produced PNG or JPEG.
  - A model that can't see images gets the usual fall-back: the placeholder line only.
- **Session binding.** The agent loop does not know its chat id today (`core.py` has none, and it is frozen). The tool must get the session id from where the session is built (`app.py` session construction, the connector path, GleepGlorp if it has tools that return images). The design review chooses the seam: a per-session tool instance, or a context value the registry already carries. It must not touch `core.py`.
- **Who gets it.** The draft offers the tool only to agents with at least one MCP source: today those are the only agents whose tools can return images. Every other agent's tool list and prompt stay byte-identical, so no eval scenario without MCP changes. Small-model exposure follows sortie 11's rules: whether it is a core tool or found through `search_tools`, the design review decides.
- **Placeholder wording (tool-result text).** The image line for agents that have `view_image` adds the hint, for example: `[image img_…, 1241×926 PNG. To show it to the user, put a fenced code block with the info word image and this id in your reply. To look at it again in a later turn, call view_image with this id.]`.
- **DD6 and caching.** A `view_image` result is an ordinary tool result with an image in the current turn. History only grows, and DD6's rule applies as to any tool image.
- **Platforms and the transcript.** The tool card shows the line as for any tool image. Showing the image to the user still uses the `image` block.

## Design review outcome (Developer, Sonnet, 2026-12-15: approve with changes; folded in)
The draft's "built-in" wording is superseded. The final design follows the notes and routines tool pattern, not `_TOOL_CLASSES`.
- **Not a catalogue built-in.** `_TOOL_CLASSES` (`the_one/tools/builtins.py` ~73) feeds:
  - `/api/tools`, the Settings built-in tools page and GleepGlorp's `tool_config` kinds (`tests/test_gleepglorp_kind_tool_config.py` ~227 pins the sets equal);
  - the tool-count pins (`tests/test_builtins.py` ~73, ~125);
  - the `enabled_tools` whitelist.

  So a new provider, `the_one/tools/image_tools.py::view_image_tools(config, agent_name) -> list[Tool]`, returns `[ViewImageTool]` only when `config.mcp_source_ids` is non-empty (the configured sources, not the listed tools, so a failed MCP listing does not hide the tool) and `"view_image"` is not in `config.disabled_tools` (the operator's per-agent off switch; Flight Director call). The factory registers it outside the built-in filters and seeds it into the baseline `loaded_schemas`, as notes and routine tools are (`the_one/agent/factory.py` ~656-690), so MCP agents always see its schema (the placeholder hint names it). Non-MCP agents stay byte-identical. The catalogue, guide, count pins and whitelist do not change.
- **`factory.py` ceiling.** The module is at 835 of its 836 ceiling (`tests/test_python_module_size.py` ~49). Raise the ceiling with the reason "sortie 29 leg 5: view_image registration and seed" (Flight Director call: a clear block over a fold-in trick).
- **Session binding.** The tool is stateless. It reads `turn = current_turn.get(); sid = (turn.session_id if turn else None) or current_chat_session_id.get()` (`the_one/agent/_context.py` ~46, ~87), the pattern of `notes/tools.py` ~129 and `routines/tools.py` ~152. The web, resume, REST, routine and connector paths set these. With no session id (CLI, a new chat with no row) the result is the miss text. `core.py` is untouched.
- **Passing a stored image through.** In `the_one/tools/base.py`, add `@dataclass class StoredImage(RawImage)` with `id`, `width`, `height`. Only app code builds it; MCP builds plain `RawImage` (`mcp/_tool.py` ~94).
  - `view_image.execute` returns `ToolOutput(text=image_marker(0), images=[StoredImage(...)])`, with bytes from `_chat_images.read_image(conn, sid, image_id)` (`_chat_images.py` ~109) on the shared `get_connection()` (the `chat_read_api.py` pattern).
  - `build_tool_result` (`tool_images.py`) branches before `prepare` for a `StoredImage`. It builds `ToolImage(id=raw.id, …, stored=True, persisted=True, data=raw.data)` with no re-decode, no new id and no `held` increment, and uses the "shown again" line.
  - `persisted=True` makes the leg-2 pending filter skip it, and `repair_and_release_images` frees it next turn.
  - Codec metadata naming the same id twice is harmless, `referenced_ids` and `delete_unreferenced` keep it, and the window and DD6 treat it as any current-turn tool image.
- **`stored_count` counts distinct ids** (a set), so a shown-again image never counts twice toward the cap.
- **Miss text.** `No stored image img_… in this chat.` covers another chat's id, a deleted image, a cap-excluded image, and an image from this same turn: saves run at the end of the turn, so a same-turn image is not in the database yet, but it is already attached in this turn. The id is echoed only after it matches `^img_[0-9a-f]{16}$`; a malformed id gives `No stored image with that id in this chat.`
- **Placeholder hint.** Images only come from MCP tools, and the tool exists whenever the agent has an MCP source, unless the operator disabled it. So a stored image's line always ends with `LOOK_AGAIN = "To look at it again in a later turn, call view_image with this id."`. A cap-excluded image gets no hint. The rare agent with `view_image` disabled sees a hint for a tool it lacks; the call fails as an unknown tool and the turn goes on. That is recorded and accepted.
- **Evals.** No eval scenario has an MCP agent (`evals/scenarios/*.toml`; `measure-prompt` builds bare, all-on and tool-free agents without MCP). So:
  - run `make eval ARGS="measure-prompt"` (no model calls) and record that the platform fingerprint equals `evals/baselines/notes-platform.json`;
  - record the new schema's token cost offline (`o200k_base` over the JSON schema), which only MCP agents pay;
  - run no `compare` or `run`, since that would spend quota on cells that don't exercise the change;
  - leave the scenario set unchanged (the README forbids comparing across sets without a re-baseline).
- **Known wart.** An agent whose MCP source is detached keeps old lines naming a tool it no longer has. Recorded.
- `load_turn_bytes` does not exist. That is deliberate (flight log decision "No byte reload after a restore (leg 2)"); the flight spec's DD5 text is stale, and this leg corrects it to point at the decision.

### HAT revision (operator, 2026-12-15)
The design above stands as history; the HAT changed it:
- **Renamed** `view_image` to `view_chat_image` (constant, class, tests, docs, the `LOOK_AGAIN` hint).
- **Description**: "Look again at an image a tool returned earlier in this chat by id." Parameter `image_id`: "The image id, like img_0123456789abcdef." The miss texts are unchanged.
- **Every agent and GleepGlorp has it** as a platform tool like `search_tools`: no MCP-source gate, no `disabled_tools` gate, no per-agent switch; still outside `_TOOL_CLASSES`, `/api/tools`, the `tool_config` kinds and the count pins; seeded for everyone (the factory seed block). `view_image_tools(agent_name)` takes no config. (First ruling said GleepGlorp did not get it; the coordinator reversed that the same day.)
- **No longer applicable**: the accepted warts about a disabled tool and a detached MCP source (every agent has the tool), and "Who gets it", AC3's non-MCP byte-identical clause and AC6 (the prompt now changes for everyone, so an eval run is required, not a fingerprint check). Replaced by: every agent and GleepGlorp has it, the catalogue is unchanged (`tests/test_view_image.py`, `tests/test_gleepglorp_build.py`).

## Acceptance Criteria
- [ ] AC1: `view_image` returns the chat's stored image to the model in the current turn, in each provider's shape:
  - an Anthropic image block;
  - the OpenAI-format extra user message;
  - Ollama images.

  It keeps the same id, adds no `chat_images` row, and leaves the cap count unchanged. Two calls in one turn count one image. Test with `FakeLLM` per provider family.
- [ ] AC2: a request for another chat's id, a deleted image, a cap-excluded id, a same-turn unsaved image or a malformed id gets the miss text. It never returns another chat's image. Tested with two chats in a real database; the malformed id is checked before any database access.
- [ ] AC3: only agents with a configured MCP source get the tool, unless `view_image` is in `disabled_tools`. A non-MCP agent's tool list and prompt are byte-identical (`tests/_platform_prompt_pins.py` untouched). `/api/tools`, the GleepGlorp `tool_config` sets and `tests/test_builtins.py` counts are unchanged. GleepGlorp never gets it.
- [ ] AC4: a stored image's placeholder line ends with the show instruction and then the look-again hint. A cap-excluded line has neither. A shown-again line says so. The wording tests in `tests/test_tool_images.py` are updated.
- [ ] AC5: a vision-refusing model gets the placeholder through the existing fall-back, and the turn completes.
- [ ] AC6: `make eval ARGS="measure-prompt"` shows the platform fingerprint unchanged against `notes-platform.json`. The schema's token cost is recorded in the flight log. No quota-spending run.
- [ ] AC7: docs updated: `SECURITY-MODEL.md` "Tool images" (scoping, no re-insert, the miss text), `the_one/agents.md` "Tool images (sortie 29)" (the tool, gating, off switch, seeding, the wart), and `docs/image-format.md` (~15). The flight spec's DD5 `load_turn_bytes` line is annotated as superseded by the leg-2 decision.
- [ ] AC8: the `factory.py` ceiling is raised with its reason, `make test-unit` passes, and the standard gate passes. The flight log records the query and its lines. The leg-3 transcript does not dedupe a shown-again id (its card shows again if the agent shows it).

## Edge cases
- After a restart, decoded images have `persisted=False`. A shown-again image is built with `persisted=True` explicitly, so it is never queued for insert.
- An agent with `view_image` disabled: see "Known wart" and the placeholder note above.
