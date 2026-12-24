# Squawk 0556: A chat shows a cancelled MCP sign-in as "OAuth failed: access_denied"

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-24

## Report
When the user cancels an MCP sign-in that a chat asked for, the chat says "OAuth failed: access_denied". Cancelling is not an error. Sortie 36 fixed the same thing on the MCP server page ("Sign-in was cancelled.").

## Evidence
Found in sortie 36's debrief by reading; not reproduced.
- `the_one/interfaces/web/static/js/areas/chat/sign-in.js` `onAuthFailed` — `'OAuth failed: ' + (data.description || data.error || 'unknown error')`
- The page's wording to match: `the_one/interfaces/web/static/js/mcp-error.js`

With it, a stale comment in `the_one/interfaces/web/static/js/areas/chat/proposal-cards.js:318`: it still says that a saved sign-in follows a changed address.

## Corrective Action

## Verification

## Sign-off
