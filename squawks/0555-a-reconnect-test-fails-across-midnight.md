# Squawk 0555: A reconnect browser test fails when it runs across midnight

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-24

## Report
`test_a_failed_reconnect_keeps_the_tools_and_survives_reopen` expects "last connected" with a time only. If the day changes between the connection and the check, the page correctly adds the date and the test fails. The app is right; the test is not.

## Evidence
Failed once in sortie 36 at midnight, passed when run again (the sortie's flight log, "Pass 2"). File: `tests/browser/test_flow_studio_mcp_editor_status.py:193`.

With it, a stale comment in `tests/browser/test_flow_studio_mcp_editor_reconnect.py:188`: "Reconnect is held while the sign-in is awaited". It no longer is.

## Corrective Action

## Verification

## Sign-off
