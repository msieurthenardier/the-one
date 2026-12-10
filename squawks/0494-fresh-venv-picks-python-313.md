# Squawk 0494: A fresh venv builds on Python 3.13, not the project's 3.12

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: —

## Report
In a fresh worktree, `uv sync --all-extras --frozen` built `.venv` on Python 3.13.12; the project runs 3.12.3 (the main checkout's venv). This caused a false unit failure (squawk 0493). Because `make gate` stops on the first failure, the unit tier never ran in full until the venv was rebuilt with `--python 3.12` (sortie 26). Worktrees are used more often now that sessions share the host, so the next one will hit this too.

## Evidence
- The repository has no `.python-version`, and `pyproject.toml` says only `requires-python = ">=3.12"`.
- Sortie 26 flight log, Flight Director Notes: the rebuild with `uv sync --all-extras --frozen --python 3.12`.
- `CLAUDE.md` "Testing" already warns against rebuilding the project venv on another Python, but says nothing about which Python a new venv should use.

## Corrective Action

## Verification
In a fresh worktree, a bare `uv sync --all-extras --frozen` gives `.venv/bin/python --version` 3.12.x.

## Sign-Off
