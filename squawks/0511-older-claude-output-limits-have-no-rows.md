# Squawk 0511: Claude 3 and 3.5 are sent 16,384 output tokens, over their limits

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-17
**Completed**: —

## Report
Sortie 30's older-model rule sends a Claude model older than 4.5 `min(16384, catalog output limit)`. The bundled catalog's `output` section has no row for any Anthropic model older than 4.5, so every older id resolves to 16,384.
- **Claude 3 Haiku and Claude 3 Opus** (limit 4,096) and **Claude 3.5 Haiku and Sonnet** (limit 8,192) are therefore sent more than they accept.
- This is not a regression: they were sent 16,384 before sortie 30 too.
- Found in the sortie 30 debrief.

## Evidence
- `the_one/llm/output_limits.py` module docstring, lines 5-6: an older model takes `min(16_384, catalog)` from its id alone.
- `the_one/llm/model_catalog.py::output_limit_for` returns `None` for `claude-3-haiku-20240307`, `claude-3-opus-20240229`, `claude-3-5-haiku-20241022`, `claude-3-7-sonnet-20250219` and `claude-sonnet-4-20250514`. Checked on branch `sortie/30-replies-that-run-out-of-room`, 2026-12-17.
- `the_one/llm/data/model_catalog.json` `output.anthropic` has 16 ids, all 4.5 or newer.
- The models.dev refresh is the seed's source, and it carries no output limit for these ids.
- The fix: a small explicit table in `output_limits.py`, consulted only for older ids that miss the catalog: Claude 3 Haiku, Opus and Sonnet 4,096; Claude 3.5 Haiku and Sonnet 8,192. Confirm the values against Anthropic's models documentation when completing. Claude 3.7 and Claude 4 need no row, since 16,384 is under their limits.

## Corrective Action
*(written at completion)*

## Verification
A unit test that resolves each listed id, with no catalog rows injected, to its table value. Another shows a Claude 4 id still resolves to 16,384.

## Sign-Off
*(written at completion)*
