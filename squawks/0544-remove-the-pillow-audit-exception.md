# Squawk 0544: Remove the pillow audit exception when a fix ships

**Status**: deferred
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-23

## Report
Sortie 34 makes the PR and release audits skip `CVE-2026-137940` in `pillow` (operator decision, 2026-12-23), because no fixed release exists and the check blocked every PR and any release. The exception must not outlive the fix.

## Evidence
- `.github/workflows/pr-lint.yml` and `.github/workflows/release.yml` - `--ignore-vuln CVE-2026-137940` at the end of the `pip-audit` command.
- `pillow` 13.0.0 is the newest release. The advisory (GHSA-rr9w-vmjp-9cg9, published 2026-12-22) is in `ImageMath`, which nothing in `the_one/`, `packaging/` or `scripts/` uses.

## Corrective Action
*(written at completion)*
Suggested: raise the `pillow` floor to the fixed version, re-lock, and remove the flag, its comment and its test pin. The 5-day soak applies unless the operator waives it.

## Verification
*(written at completion)*
Suggested: `pip-audit` on the release closure passes without the flag.

**Deferred**: 2026-12-23, until a `pillow` release fixes `CVE-2026-137940`.
