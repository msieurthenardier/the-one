# Squawk 0540: Tool images are opened with every Pillow format reader

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-21
**Completed**: 2026-12-22

## Report
An image returned by a tool is untrusted. `the_one/tool_images.py` accepts only PNG, JPEG, WebP and GIF, but it checks the format after `Image.open` has already identified the file. A file labelled `image/png` that is really a TIFF or BMP is therefore parsed by that format's reader before it is refused. The refusal itself works; the gap is that a bug in any of Pillow's other readers can be reached from a tool result.

Reproduce: pass `prepare()` BMP data with the media type `image/png`. It is refused with "only PNG, JPEG, WebP and GIF images are supported", which means the BMP reader ran.

Found while checking the `pillow 13.0.0` advisory (CVE-2026-137940). That advisory is in `ImageMath`, which the app does not use, and this squawk does not clear it from `pip-audit`.

## Evidence
- `the_one/tool_images.py:_open` — `img = Image.open(io.BytesIO(raw_bytes))` has no `formats=`; the `_ALLOWED_FORMATS` check comes after it.
- Pillow 13.0.0 in the project venv registers 43 readers after `Image.init()`. With `formats=("PNG", "JPEG", "WEBP", "GIF")`, BMP and TIFF data raise `UnidentifiedImageError`, and the four allowed formats still open.
- It is the only `Image.open` in the app on untrusted data; the other (`the_one/interfaces/desktop/tray.py`) loads the bundled icon.
- Suggested fix: pass `formats=` built from `_ALLOWED_FORMATS`. Disallowed formats then take the existing "it is not a PNG, JPEG, WebP or GIF image" refusal, so `tests/test_tool_images.py::test_a_mislabelled_unsupported_format_is_refused_by_what_it_is` (matches "only PNG") needs its wording updated.

## Corrective Action
`_open` now passes `formats=_ALLOWED_FORMATS` to `Image.open`, so only the PNG, JPEG, WebP and GIF readers try tool-image data. `_ALLOWED_FORMATS` became a tuple (`formats=` rejects a frozenset) and stays the one source of truth.

The later `img.format not in _ALLOWED_FORMATS` check is kept: it is still reachable. The JPEG reader returns format `MPO` for a multi-picture JPEG (confirmed on Pillow 13.0.0 with `formats=` set), which was refused before and is still refused with the same sentence.

Accepted formats are unchanged. A mislabelled unsupported file (BMP, TIFF and the like) is now refused with "it is not a PNG, JPEG, WebP or GIF image" instead of "only PNG, JPEG, WebP and GIF images are supported".

Files:
- `the_one/tool_images.py`: `_ALLOWED_FORMATS`, `_open`.
- `tests/test_tool_images.py`: the mislabelled-format test now records every other reader and asserts none runs (BMP and TIFF); new tests that each allowed format opens and that a multi-picture JPEG is refused.
- `SECURITY-MODEL.md` "Tool images": one sentence saying only those four readers are tried.

Review fix: that sentence claimed too much (the JPEG reader parses EXIF and multi-picture segments itself). It now reads "Only those four Pillow readers are tried (`Image.open(formats=...)`), so no other format's reader is tried on a tool's data; the JPEG reader still parses its own EXIF and multi-picture segments." A trace of `prepare` on EXIF-bearing files showed the TIFF directory code running for JPEG only, not for PNG, WebP or GIF, so no other reader is named.

## Verification
- `tests/test_tool_images.py`, `test_tool_images_types.py`, `test_image_providers.py`, `test_image_wire.py`: 149 passed (run before the last assertion reorder; `test_tool_images.py` re-run after it: 34 passed).
- `ruff check` and `ruff format --check`: clean.
- Falsification: with `formats=` removed, both mislabelled-format cases fail on the reader record (`['BMP'] == []`; `['IM', 'IMT', 'IPTC', 'TIFF'] == []`). Restored.
- After the review fix: the four unit files that name `SECURITY-MODEL.md`: 224 passed.
- Standard gate, first run after the review fix (exit 2, did not pass): unit 14739 passed, 1 failed, 17 skipped; no browser tier. The failure was `tests/test_chat_search_api.py::test_search_p95_over_a_thousand_chats_is_under_300_ms` (0.335 s against 0.3 s) with host load about 25, the known flake of squawk 0483. Alone it passed (1 passed).
- Standard gate, re-run on the same tree (exit 0): unit 14740 passed, 17 skipped; browser 100 passed, 0 failed (`PARALLEL_RESULT rc=0 total=151s lanes=3 engines=chromium failed=-`).
- Tree fingerprint before both runs and after each: `228f068f44b1262eb645549bfe63803a91f8bd521cec18fe60d390ad857992ed` (equal).
- Query: "Tool-result images are now opened by Pillow with only the PNG, JPEG, WebP and GIF readers, so what could break is an MCP tool screenshot or image in a chat transcript being refused, not stored, or not shown."

```
standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 0, ranked 73)
standard gate: left out: ranked 212 file(s) not reached of 266
standard gate: engines: chromium
standard gate: query: Tool-result images are now opened by Pillow with only the PNG, JPEG, WebP and GIF readers, so what could break is an MCP tool screenshot or image in a chat transcript being refused, not stored, or not shown.
standard gate: ranked: doodlebug 0.5.0 (fused), 266 files ranked, 0 without vectors
standard gate: ran 100 browser test item(s) (floor 27, edited 0, ranked 73); nothing more to run
```

## Sign-Off
**Reviewer**: independent Reviewer (Sonnet tier: the change handles untrusted input). One non-blocking finding, the `SECURITY-MODEL.md` wording, was fixed after the review along the lines the Reviewer suggested; the Flight Director checked that sentence, and it was not re-reviewed.
**Verdict**: confirmed
