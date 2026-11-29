# Squawk 0451: A staged Take over leaves the row's switch shown on but disabled

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
After Take over on another agent's peer or channel, the row shows its switch as on, but the switch stays disabled until Save. The only way back is the Undo button. A switch that reads "on" and cannot be clicked is a dead control. Seen in the sortie 23 fake-platforms behavior run, step 18. Expected: while the take is staged, the switch is enabled, and switching it off does the same as Undo. The AC3 wording, "the button becomes Undo", stays true.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/agent-connectors.js:319` — `r.toggle.setDisabled(other);`. This still holds when `eff.take` is set.
- `tests/behavior/connectors-per-agent-fake-platforms/runs/2026-11-29-08-52-37.md` — checkpoint for step 18 ("switch stays disabled while staged").
- Verify with one `connectors`-lane test: stage a take, switch the row off, and assert the take is undone and Save is disabled again.

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:
