# Squawk 0471: Raise the filelock and lxml-html-clean floors for new advisories

**Status**: completed
**Type**: servicing
**Severity**: grounding
**Reported**: 2026-12-06
**Completed**: 2026-12-06

## Report
The `pip-audit` check (release closure, fails on findings) went red on PR #415 from advisories
published after `main` last ran it (2026-11-30, green). No dependency changed in that PR. Every
PR fails the audit until the floors rise, so this blocks merging.

## Evidence
- GitHub Actions run 47653706266, job `pip-audit`: `filelock 4.2.1` with 30 advisories
  (CVE-2026-144333 to CVE-2026-144405 range; all fixed in 4.3.0, CVE-2026-144405 already in
  4.2.12) and `lxml-html-clean 0.4.5` with CVE-2026-141555 (fixed in 0.4.7).
- `pyproject.toml` security floors: `"filelock>=4.2.1"`, `"lxml-html-clean>=0.4.5"`; `uv.lock`
  resolves exactly those versions.
- PyPI upload dates: filelock 4.3.0 on 2026-11-22 (past the 14-day soak on 2026-12-06);
  lxml-html-clean 0.4.7 on 2026-11-26 (under the soak until 2026-12-10). The operator waived the
  soak for lxml-html-clean 0.4.7 on 2026-12-06 for this security fix (as in squawks 0250 and
  0352).

## Corrective Action
Raised the security floors in `pyproject.toml` to the minimum fixed versions: `filelock>=4.3.0`
(no waiver; 4.3.0 is past the soak) and `lxml-html-clean>=0.4.7` (soak waived by the operator
2026-12-06). Comment entries updated. `lxml>=6.1.1` unchanged: lxml-html-clean 0.4.7 still
requires only `lxml>=6.1.1` (note reworded to cover both versions). Re-locked with
`uv lock --upgrade-package filelock==4.3.0 --upgrade-package lxml-html-clean`: filelock pinned
to 4.3.0 explicitly because the newest (4.3.3, uploaded 2026-12-04) is under the soak; only
those two packages and their requirement metadata lines changed in `uv.lock`.

## Verification
`filelock>=4.3.0` and `lxml-html-clean>=0.4.7` in `pyproject.toml` with their comment entries
updated; `uv.lock` re-resolved to those versions only; pip-audit over the release closure
reports no findings; the unit tier passes.

Result (2026-12-06): `uv export --no-dev --no-emit-project --extra gui --extra all-llms` then
`pip-audit --disable-pip -r` reports "No known vulnerabilities found" (exit 0). `uv sync
--all-extras --frozen` installed filelock 4.3.0 and lxml-html-clean 0.4.7.
`THE_ONE_TEST_NETNS=1 make test-unit`: 12730 passed, 15 skipped, 0 failed. `ruff check` and
`ruff format --check` clean.

## Sign-Off
**Reviewer**: independent Reviewer agent (Sonnet), scoped to the diff
**Verdict**: confirmed. Only the two lock entries changed; their sha256 values match PyPI;
`uv lock --check` passes; the CI closure export plus pip-audit reports no known
vulnerabilities; the lxml floor note is accurate (lxml-html-clean 0.4.7 requires
`lxml>=6.1.1`).
**Commit**: `squawk/0471: raise filelock and lxml-html-clean floors for new advisories`
