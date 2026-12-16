# Squawk 0507: Re-baseline both eval sets, then check view_chat_image against them

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-15

## Report
Sortie 29 added `view_chat_image` for every agent and GleepGlorp. Its description and parameter schema are platform prompt text. The operator waived the eval run, because both baselines were stale and a compliant GleepGlorp check needed about 1,800 Haiku runs. Until both baselines are current, every platform-prompt change compares against a stale reference. The new tool's effect on behaviour is unmeasured, including how often agents call it unprompted. Found in the sortie 29 debrief.

## Evidence
- `evals/baselines/notes-platform.json` — `"prompt": "1d02c156…"`. This predates the pin both before sortie 29 (`42dc8534…`) and after it (`tests/test_evals_fingerprint.py::DEFAULT_MEASURE_PROMPT_FINGERPRINT`, now `534eba71…`, with the waiver comment).
- `evals/baselines/m36f3-gleepglorp.json` — a 23-scenario baseline; `evals/gleepglorp/scenarios` now has 45 (scenarios fingerprint `e8d9886f…` against `c10a04a9…`), so `compare` refuses.
- `sorties/29-agents-see-tool-images/flight-log.md` — "Fix pass 3": `measure-prompt` platform 3176 → 3231 tokens; GleepGlorp tools-web-on 1560 → 1615.

## Corrective Action
*(to fill. Steps: get the operator's approval for plan quota first. Re-baseline per `evals/README.md`: the platform set on the current prompt, and for GleepGlorp a same-prompt re-baseline of the 45-scenario set. Then `compare` the current prompt, `view_chat_image` included, against each, and record pass rates and token cost.)*

## Verification
*(to fill)*
