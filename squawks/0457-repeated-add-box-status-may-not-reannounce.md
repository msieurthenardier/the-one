# Squawk 0457: A repeated identical add-box status may not be re-announced

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
The connector add box (Library and agent page) announces each pick through a polite `role=status` region. When the same text is set twice in a row, for example "Added #general" after a delete and re-add, the region's content does not change, so assistive technology may stay silent. Expected: a repeated status is re-announced. One common fix is to clear the region, then set the text again. The sortie 23 accessibility reviewer flagged this and accepted it as non-blocking.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/connector-add-box.js:179` — `setStatus` → `status.set(state, text)`.
- `the_one/interfaces/web/static/js/ui/search-list.js:122-123` — the `role=status`, `aria-live=polite` region.
- `sorties/23-connectors-per-agent/flight-log.md` — flight review, "Accepted non-blocking".

## Corrective Action
The live region is the `App.ui.status` line inside the add box (not `ui/search-list.js`'s own region, which is left untouched). `connector-add-box.js` gained a local `say(state, text)`: when the new text equals the line's current text, it clears the line and sets the text again after 60 ms (the timer is cancelled by the next call and by `destroy`). Every status write in the box, and `setStatus`, go through it. `App.ui.status` and `App.ui.searchList` are unchanged, so no shared interface moved.

## Verification
- New test `test_a_repeated_add_box_status_is_cleared_then_set_again` (`tests/browser/test_flow_connectors_agent_section.py`) records the label's mutations: `["Already added", "", "Already added"]`. Passes with the fix; fails with the repeat branch disabled. Falsified: yes.
- `scripts/run-tests.sh -m browser <the three new tests>` with `THE_ONE_TEST_NETNS=1`: 3 passed. Lane and unit results are in the batch report.
- Review fix: the clear-then-set gap is 150 ms (was 60 ms), since VoiceOver can coalesce changes closer than about 100 ms.

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet) and Accessibility Reviewer agent (Sonnet), one batch review of the 2026-11-29 turnaround (0449-0458). Pass 1: both confirmed. The Accessibility Reviewer noted, non-blocking, that 60 ms can be coalesced by VoiceOver; the fix pass raised the delay to 150 ms. Pass 2 (Reviewer) re-confirmed that the timer is still cancelled on every call and on `destroy`.
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
