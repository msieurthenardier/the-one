# Squawk 0512: The OpenAI-format output clamp leaves no trace of its inputs

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-17
**Completed**: —

## Report
Since sortie 30, OpenAI and OpenRouter requests clamp `max_tokens` to `max(1024, min(limit, context window − prompt estimate − 1024))`. The prompt estimate is byte-based and was never checked against real traffic, because the sortie 30 HAT was skipped.

If it undercounts, a long chat gets a context-length error from the provider. The log then shows only the provider's error: not the estimate, the window, or the value sent. So the first real failure cannot be diagnosed.

Log the clamp's inputs and result once per process, per provider and model, at INFO. This uses the same once-per-process pattern as `output_limits.log_source`. Found in the sortie 30 debrief (Architect).

## Evidence
- `the_one/llm/output_limits.py::fit_max_tokens` and `::estimate_prompt_tokens`. Neither logs.
- `the_one/llm/openai_provider.py::_fit_max_tokens` (line 165) calls them per request.
- `the_one/llm/output_limits.py::log_source` (line 62) is the existing once-per-process INFO line, for the limit's source only.

## Corrective Action
*(written at completion)*

## Verification
A unit test where one clamped request logs one INFO line with the estimate, the context window, the resolved limit and the sent value, and a second identical request logs nothing. The line carries no prompt text and no key.

## Sign-Off
*(written at completion)*
