# Squawk 0554: The MCP sign-in block retries with a used address and repeats its text

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-24

## Report
Two faults in the sign-in block of the MCP server page, both older than sortie 36:
1. After a failed or expired sign-in, the block's own "Sign in" button opens the same sign-in address again, which is spent. Reconnect gets a fresh one and works.
2. While it waits after the window has closed, the block writes "Waiting for sign-in…" again every 500 ms. Some screen readers may repeat it (WCAG 4.1.3).

## Evidence
Found in sortie 36 by reading; not reproduced.
- `the_one/interfaces/web/static/js/areas/studio/mcp-oauth-consent.js`: the retry button relaunches with the same `args.consentUrl`; the text is set inside the `setInterval` poll (`WAITING_TEXT`).

## Corrective Action
Fixed inside sortie 36, in its hands-on check: the operator asked for the block's button to go.
1. The "Sign in" button and its retry code are removed. Reconnect starts every sign-in on the page, with a fresh address.
2. The waiting text is written once.

## Verification
`tests/browser/test_ui_mcp_connection_line.py` and the MCP editor files, in the sortie's flight log ("HAT").

## Sign-off
Code review and accessibility review of sortie 36: confirmed 2026-12-24. Branch `sortie/36-one-click-mcp-reconnect`.
