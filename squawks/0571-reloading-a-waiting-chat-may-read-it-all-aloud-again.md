# Squawk 0571: Reloading a chat that waits for a sign-in may make a screen reader read it all again

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-29

## Report
When a chat that waits for a sign-in is opened again, its log is drawn, wiped and drawn a second time to add the Sign in card. The log is a live region, so a screen reader may announce the whole conversation again. Read in the code, not tried with a screen reader.

## Evidence
- `the_one/interfaces/web/static/js/areas/chat/turn-work.js::ensureOpen` redraws the log when `auth_required` arrives after a join replayed with `trailing: 'closed'`. `aria-busy` is set and cleared in the same task.
- Sortie 40 accessibility review, finding 3 (WCAG 4.1.3, verbosity). The redraw is older; sortie 40 made it reachable, because the card now survives a reload.
- Sortie 39's debrief asks the same question about reopening any chat.

## Corrective Action

## Verification
First check with a real screen reader. If it is so, the join says that the chat waits and the log is drawn once; a browser test counts one draw.
