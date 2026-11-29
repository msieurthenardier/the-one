# Squawk 0457: A repeated identical add-box status may not be re-announced

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
The connector add box (Library and agent page) announces each pick through a polite `role=status` region. When the same text is set twice in a row, for example "Added #general" after a delete and re-add, the region's content does not change, so assistive technology may stay silent. Expected: a repeated status is re-announced. One common fix is to clear the region, then set the text again. The sortie 23 accessibility reviewer flagged this and accepted it as non-blocking.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/connector-add-box.js:179` — `setStatus` → `status.set(state, text)`.
- `the_one/interfaces/web/static/js/ui/search-list.js:122-123` — the `role=status`, `aria-live=polite` region.
- `sorties/23-connectors-per-agent/flight-log.md` — flight review, "Accepted non-blocking".

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:
