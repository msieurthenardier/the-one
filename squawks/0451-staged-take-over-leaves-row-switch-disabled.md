# Squawk 0451: A staged Take over leaves the row's switch shown on but disabled

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
After Take over on another agent's peer or channel, the row shows its switch as on, but the switch stays disabled until Save. The only way back is the Undo button. A switch that reads "on" and cannot be clicked is a dead control. Seen in the sortie 23 fake-platforms behavior run, step 18. Expected: while the take is staged, the switch is enabled, and switching it off does the same as Undo. The AC3 wording, "the button becomes Undo", stays true.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/agent-connectors.js:319` — `r.toggle.setDisabled(other);`. This still holds when `eff.take` is set.
- `tests/behavior/connectors-per-agent-fake-platforms/runs/2026-11-29-08-52-37.md` — checkpoint for step 18 ("switch stays disabled while staged").
- Verify with one `connectors`-lane test: stage a take, switch the row off, and assert the take is undone and Save is disabled again.

## Corrective Action
In `agent-connectors.js`, the row switch is now disabled only for an other-owned row with no staged take (`setDisabled(other && !eff.take)`), and the switch's `onChange` calls `undoTake` when a take is staged (exactly what the Undo button does), instead of staging an off value on top of the take. The Undo button and the "becomes Undo" wording are unchanged. Applies to peers and channels (shared `buildRow`).

## Verification
- New `test_a_staged_take_over_leaves_the_switch_enabled_and_switching_it_off_undoes_it` (peer Marcus and channel ops: switch disabled, Take over, switch enabled and checked, flip it off, button back to Take over, switch disabled and unchecked, take note empty, Save disabled, no connector PUT sent).
- Same runs as 0449: 4 passed targeted, lane `connectors` 41 passed, guards 396 passed, `make test-unit` 12545 passed, 15 skipped.
- Falsified: yes (`setDisabled(other)` restored by editing, the test failed; fix put back).
- Review fix: switching off by keyboard (Space) moves focus to the row's Take over button instead of losing it on the now-disabled switch (WCAG 2.4.3); the test now flips by keyboard and asserts the button is focused.

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet) and Accessibility Reviewer agent (Sonnet), one batch review of the 2026-11-29 turnaround (0449-0458). Pass 1: both confirmed. The Accessibility Reviewer noted, non-blocking, that focus was lost when the switch undid a take by keyboard (WCAG 2.4.3); the fix pass moved focus to Take over and extended the test, falsified yes. Pass 2 (Reviewer) re-confirmed.
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
