# Squawk 0458: The Library connector page's feedback alert appears pre-filled

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
On a connector's Library page, the Paired people and Channels feedback nodes are `role=alert` regions. The sortie 23 accessibility reviewer found that the alert appears pre-filled: it holds text before the action it reports, or keeps text after it, so an alert can fire for stale content. Expected: each alert is empty and hidden until a delete or add fails, and is cleared on the next success. A one-read pass of the show/clear path should confirm the exact trigger. The reviewer accepted it as non-blocking.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/connector-entries.js:110-115` — `ui.status({ led: false, role: 'alert', testid: 'connector-peers-error' })` and the channels twin, hidden at creation. Shown at `:186`.
- `sorties/23-connectors-per-agent/flight-log.md` — flight review, "Accepted non-blocking".

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:
