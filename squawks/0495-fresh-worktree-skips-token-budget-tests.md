# Squawk 0495: A fresh worktree silently skips about 25 token-budget tests

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: —

## Report
`evals/.cache/tiktoken` is gitignored, so a new worktree does not have it. About 25 GleepGlorp prompt and tool-description token-budget tests then skip with "o200k_base is not cached". The unit tier shows 40-41 skips under netns, against the documented 16. Sortie 26's gate therefore never ran those guards. They passed later, with the cache copied in (348 passed across the six files), but a gate in a fresh worktree is not checking prompt budgets.

## Evidence
- `tests/test_gleepglorp_prompt.py` (and five other files) set `TIKTOKEN_CACHE_DIR` to `evals/.cache/tiktoken`; `.gitignore:64` lists `evals/.cache/`.
- Sortie 26 debrief, Test Metrics: unit 13,634 passed, 41 skipped on the merged tree; the extra 25 skips are tokenizer skips.
- `CLAUDE.md` "Testing": "Expected unit skip count is normally 12 on Linux (16 under `THE_ONE_TEST_NETNS=1`)". Nothing there mentions the cache.

## Corrective Action

## Verification
`CLAUDE.md` (and `the_one/agents.md` if it carries the skip count) says how to populate the cache in a new checkout and what skip count to expect without it. A fresh worktree that follows the step shows the documented count.

## Sign-Off
