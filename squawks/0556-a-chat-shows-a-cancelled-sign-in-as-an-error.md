# Squawk 0556: A chat shows a cancelled MCP sign-in as "OAuth failed: access_denied"

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-24
**Completed**: 2026-12-24

## Report
When the user cancels an MCP sign-in that a chat asked for, the chat says "OAuth failed: access_denied". Cancelling is not an error. Sortie 36 fixed the same thing on the MCP server page ("Sign-in was cancelled.").

## Evidence
Found in sortie 36's debrief by reading; not reproduced.
- `the_one/interfaces/web/static/js/areas/chat/sign-in.js` `onAuthFailed` — `'OAuth failed: ' + (data.description || data.error || 'unknown error')`
- The page's wording to match: `the_one/interfaces/web/static/js/mcp-error.js`

With it, a stale comment in `the_one/interfaces/web/static/js/areas/chat/proposal-cards.js:318`: it still says that a saved sign-in follows a changed address.

## Corrective Action
**Cause**: the chat printed every `auth_failed` as "OAuth failed: ...". The frame's `error` was always `start_failed`, so the chat could not tell a cancel from a failure; a service that sends its own reason with `access_denied` does not even leave the code in the text.

**Fix**:
- The server now sets the frame's `error` to `access_denied` for that answer (`_state.refuse` raises `SignInCancelled`, a subclass of the SDK's `OAuthFlowError`). No field was added; the description is unchanged. This goes one step beyond the chat file named in Evidence.
- The chat then says "Sign-in was cancelled.", as a plain system line, with a service's own reason under Technical details (as the server page does). Every other failure keeps its message.
- The wording moved to `App.SIGN_IN_CANCELLED_TEXT` in `mcp-error.js`, used by the page and the chat.
- After the line: it sits in the polite log (announced), has no error styling, and "Sign in to ..." is offered again.
- The stale comment in `proposal-cards.js` is fixed. The app guide does not describe this.

**Files**: `the_one/mcp/oauth/errors.py`, `_state.py`; `the_one/interfaces/web/mcp_oauth_flow.py`; `static/js/mcp-error.js`, `static/js/areas/chat/sign-in.js`, `static/js/areas/chat/proposal-cards.js`, `static/js/areas/studio/mcp-oauth-consent.js`, `static/css/chat.css`; `the_one/agents.md`; `tests/test_mcp_oauth_chat_sign_in_completion.py`, `tests/browser/test_oauth_modal_flow.py`.

## Verification
The new browser test (bare code and a service's own reason: wording, no error line, polite log, sign-in starts again) and the unit assertions on the frame's `error` failed with the two branches disabled, and pass with them. `test_oauth_modal_flow.py`: 22 passed. A real failure keeping "OAuth failed: ..." is covered by the existing `test_auth_failed_removes_the_block_and_offers_sign_in_again` and the new `server_error` unit test. Static JS/CSS guards pass.

Batch standard gate passed (unit 14952 passed, 17 skipped; 100 browser items), fingerprint `8807b94b0c1a04deab8d93bb06b21eff992bcf6d82ca213ffab0201711876476`.

## Sign-off
Code review and accessibility review (Sonnet, by reading): confirmed 2026-12-24. The Flight Director accepted the new value of the event's `error`: no field was added, and only the chat reads it. Branch `squawk/turnaround-2026-12-24`.
