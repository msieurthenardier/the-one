# Squawk 0537: A worktree's unit run skips 25 more tests than CLAUDE.md says

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-22
**Completed**: —

## Report
In a git worktree, `make test-unit` under `THE_ONE_TEST_NETNS=1` skips 42 tests, while CLAUDE.md gives 17. The 25 extra need tiktoken's `o200k_base` encoding from `evals/.cache/tiktoken`, which is gitignored and so exists only in the checkout where it was first downloaded. Sortie 32 carried the unexplained count for a whole leg before `-rs` traced it (flight log, leg 2 pass A).

## Evidence
- `.gitignore:64` ignores the cache; `evals/README.md` describes it.
- Sortie 32, leg 2 pass A, `-rs` groups: 25 `o200k_base is not cached`, 10 Windows-only PTY, 1 Windows-only dispatch, 1 locale, 5 root-only.

## Corrective Action
*(written at completion)*
Suggested: say in CLAUDE.md's skip-count line (and `the_one/agents.md` "Unit skip counts") that a worktree without `evals/.cache/tiktoken` skips 25 more, and how to fill it (copy or symlink the cache from the main checkout). The alternative, a worktree setup step, is a larger change.

## Verification
The doc line is present, and a worktree with the cache copied in shows 17 skips under `THE_ONE_TEST_NETNS=1`.

## Sign-Off
*(written at completion)*
