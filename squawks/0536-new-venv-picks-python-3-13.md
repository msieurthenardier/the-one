# Squawk 0536: A new venv picks Python 3.13, where a seam test fails

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-22
**Completed**: —

## Report
`uv sync --all-extras --frozen` in a fresh checkout or worktree builds the venv on the newest Python it finds, 3.13 on this host. The repo pins no interpreter (`pyproject.toml:5` `requires-python = ">=3.12"`, no `.python-version`). On 3.13, `tests/test_fake_platforms_seam.py::test_refuses[http://[::ffff:127.0.0.1]:8490]` fails every time, and a fresh worktree's first gate stops at the unit tier. Sortie 32's leg 1 gate failed that way until the venv was rebuilt with `--python 3.12` (`sorties/32-gates-without-the-test-map/flight-log.md`, leg 1 pass C).

## Evidence
- `pyproject.toml:5`: `requires-python = ">=3.12"`; `ls .python-version` gives no such file.
- The main checkout's venv and the rebuilt worktree venv are both `/usr/bin/python3.12` (3.12.3).
- The failing case passes on 3.12. On 3.13 `ipaddress` treats the IPv4-mapped loopback differently.

## Corrective Action
*(written at completion)*
Suggested: add a `.python-version` with `3.12` so uv picks the supported interpreter. Whether the app should support 3.13, and so whether the seam's check should change, is a separate call for the operator; record it here rather than decide it.

## Verification
A fresh `uv sync --all-extras --frozen` in a scratch worktree builds on 3.12 (`.venv/bin/python --version`), and `make test-unit` has 0 failures there.

## Sign-Off
*(written at completion)*
