# Squawk 0508: Repeated view_chat_image of one id in a turn adds duplicate copies

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-15

## Report
If an agent calls `view_chat_image` with the same image id twice in one turn, each call adds another copy of the image to that turn's model window. The copies count against the window caps (Anthropic 20 stored images; OpenAI-format and Ollama the latest 4) and the 16 MB byte budget. They can push a different image out of the window, and they cost tokens. Nothing is wrong beyond the waste: no extra row is stored, and the cap counts distinct ids. Found in leg 5 (documented, not prevented) and carried by the sortie 29 debrief.

## Evidence
- `the_one/tool_images.py::build_tool_result` — the `isinstance(raw, StoredImage)` branch builds a fresh `ToolImage` (same id, `persisted=True`) on every call.
- `the_one/llm/_image_wire.py` — the window takes "the turn's first 20" stored images (Anthropic) or "the latest 4" (open-format), within `WINDOW_BYTE_BUDGET = 16 * 1024 * 1024`; duplicates count separately.
- `sorties/29-agents-see-tool-images/flight-log.md` — leg 5 notes: "A second `view_image` of an id already in the current turn adds a second copy to that turn's window (documented)".

## Corrective Action
*(to fill. Likely fix: when the id is already in the current turn's tool results (after the last USER message), return the placeholder line without bytes, or say "already shown this turn". Keep it inside `tool_images.py` and `tools/image_tools.py`. Add a test in `tests/test_view_image.py` that views one id twice in a turn and checks the window holds one copy. Falsify it.)*

## Verification
*(to fill)*
