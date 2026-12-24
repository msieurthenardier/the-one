# Squawk 0554: The MCP sign-in block retries with a used address and repeats its text

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23

## Report
Two faults in the sign-in block of the MCP server page, both older than sortie 36:
1. After a failed or expired sign-in, the block's own "Sign in" button opens the same sign-in address again, which is spent. Reconnect gets a fresh one and works.
2. While it waits after the window has closed, the block writes "Waiting for sign-in…" again every 500 ms. Some screen readers may repeat it (WCAG 4.1.3).

## Evidence
Found in sortie 36 by reading; not reproduced.
- `the_one/interfaces/web/static/js/areas/studio/mcp-oauth-consent.js`: the retry button relaunches with the same `args.consentUrl`; the text is set inside the `setInterval` poll (`WAITING_TEXT`).

## Corrective Action

## Verification

## Sign-off
