# Squawk 0549: Update ruff

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-23

## Report
`ruff` is pinned at 0.15.15; 0.17.8 is the newest version that is at least 5 days old. Sortie 34 left it out because a new version can change lint and format results across the repository.

## Evidence
- The pin is in five places that must move together: `pyproject.toml`, `.github/workflows/lint.yml`, `.github/workflows/pr-lint.yml`, `.pre-commit-config.yaml` and `ci/README.md`.
- Reformatting can change files whose digest a test pins, for example `evals/judge.py` (`tests/test_evals_freeze.py`).

## Corrective Action
ruff 0.15.15 -> 0.17.8 (uploaded 2026-12-17, not yanked, the newest release at least 5 days old on 2026-12-24 UTC).

Pins and lock: `pyproject.toml`, `.github/workflows/lint.yml`, `.github/workflows/pr-lint.yml`, `.pre-commit-config.yaml`, `ci/README.md`, `uv.lock` (ruff only). `ci/tasks/lint.yml` installs from the lock and needed no change. The "Held packages" row in `the_one/agents.md` now names the version.

Reformatted (ruff 0.17 also formats Python blocks in Markdown; comment spacing and blank lines only): `tests/CONVENTIONS.md`, `the_one/agents.md` (two lines in the `StreamChunk` block), `the_one/mcp/README.md`. No `.py` file, digest-pinned file or platform prompt text changed.

## Verification
`ruff check` and `ruff format --check` on `the_one/ tests/ scripts/ evals/` pass with 0.17.8. The `v0.17.8` tag of `ruff-pre-commit` was checked on GitHub; the hook itself was not run. Unit tier in the closing `make gate`: 14,911 passed, 17 skipped.

## Sign-Off
**Reviewer**: independent Reviewer (Sonnet)
**Verdict**: confirmed
**Commit**: branch `squawk/turnaround-2026-12-23-b`
