# Squawk 0456: Taking over through the add box announces on two live regions with different messages

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
On an agent's Connectors section, picking a channel in the add box that another agent owns stages a Take over. A screen reader then hears two different polite announcements at once. One comes from the add box's status ("Take over of X staged; save to apply"). The other comes from the row's take-over note (`role=status`). Expected: one announcement per action. The sortie 23 accessibility reviewer flagged this and accepted it as non-blocking.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/agent-connectors.js:438` — the add-box message. Also `:255`, `className: 'agent-connector-take-note', role: 'status'`.
- `sorties/23-connectors-per-agent/flight-log.md` — flight review, "Accepted non-blocking".

## Corrective Action
The add box's status line stays the one announcement for a pick. The row's take note keeps its visible text, but `agent-connectors.js` `pickOption` sets a local `quietTake` flag around the staging, and the row's `sync` sets the note's `aria-live` to `off` for that one update (`polite` on every other update). The take note is not redundant on the row's own Take over button path (focus stays on the button, nothing else announces), so it remains live there.

## Verification
- New test `test_take_over_from_the_add_box_announces_once_and_the_button_path_still_does` (`tests/browser/test_flow_connectors_agent_section.py`): passes with the fix; fails with `quietTake = true` removed. Falsified: yes.
- `scripts/run-tests.sh -m browser <the three new tests>` with `THE_ONE_TEST_NETNS=1`: 3 passed. Lane and unit results are in the batch report.
- Review fix: `quietTake = true` now sits inside the `try`, so the `finally` always resets it.

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet) and Accessibility Reviewer agent (Sonnet), one batch review of the 2026-11-29 turnaround (0449-0458). Pass 1: both confirmed.
- The Reviewer noted, non-blocking, that `quietTake = true` sat outside the `try`. The fix pass moved it inside.
- The Accessibility Reviewer accepted toggling `aria-live` off and on on the `role=status` note. It noted that a single persistent region would be more robust across screen readers.

Pass 2 (Reviewer) re-confirmed.
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
