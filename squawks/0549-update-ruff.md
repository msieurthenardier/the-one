# Squawk 0549: Update ruff

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-23

## Report
`ruff` is pinned at 0.15.15; 0.17.8 is the newest version that is at least 5 days old. Sortie 34 left it out because a new version can change lint and format results across the repository.

## Evidence
- The pin is in five places that must move together: `pyproject.toml`, `.github/workflows/lint.yml`, `.github/workflows/pr-lint.yml`, `.pre-commit-config.yaml` and `ci/README.md`.
- Reformatting can change files whose digest a test pins, for example `evals/judge.py` (`tests/test_evals_freeze.py`).

## Corrective Action
*(written at completion)*
Suggested: move all five pins, run the formatter, and keep any reformatting separate in the diff. If a pinned file changes, stop: that needs a decision.

## Verification
*(written at completion)*
Suggested: `ruff check` and `ruff format --check` pass, and so does the standard gate.
