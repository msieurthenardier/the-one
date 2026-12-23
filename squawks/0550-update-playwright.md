# Squawk 0550: Update playwright

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-23

## Report
`playwright` is pinned at 1.64.0; 1.66.1 is the newest version that is at least 5 days old. Sortie 34 left it out because it brings new Chromium and WebKit builds, which can change browser test results on their own.

## Evidence
- `pyproject.toml` pins `playwright==1.64.0`. It also holds `pyee` below 15.
- It is a test tool only and ships in no installer.

## Corrective Action
*(written at completion)*
Suggested: move the pin, re-lock, install the new browser builds, and check for other places that name the old version or its browser builds (`ci/`, `scripts/`). Local pixel baselines must be regenerated; they are not committed.

## Verification
*(written at completion)*
Suggested: every browser lane once in both engines. The standard gate alone leaves most browser files unrun.
