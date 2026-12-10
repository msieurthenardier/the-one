# Squawk 0498: The Jump to test hard-codes the empty-list slice

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-10
**Completed**: —

## Report
The empty Jump to list shows New chat plus the first Settings pages, up to a cap of 8. The browser test pins this with a literal `[:7]`, so every new Settings page means editing the slice by hand. Derive it from the cap instead.

## Evidence
- `tests/browser/test_flow_jump_to.py:750` — `capped = SETTINGS_PAGES[:7]`
- `the_one/interfaces/web/static/js/jump-to.js:60` — `var CAP = 8;` (exposed as `App.jumpTo.CAP`)

## Corrective Action

## Verification
The test reads the cap (from `App.jumpTo.CAP` in the page, or from a single shared constant) and passes; changing the cap moves the expectation with it.

## Sign-Off
