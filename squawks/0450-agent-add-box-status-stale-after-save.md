# Squawk 0450: The agent page's add-channel status line stays after Save or Cancel

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
On an agent's Connectors section, picking a channel in the add box sets the status "Switched on X for this agent; save to apply" (or "Take over of X staged; save to apply"). After a successful Save, or a Cancel, the line stays. It then describes a change that has already been applied or discarded. Seen in the sortie 23 fake-platforms behavior run. Expected: the reconcile after Save or Cancel clears the box's status.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/connector-add-box.js:179` — `setStatus: function (state, text) { status.set(state, text); }`. Its only callers are on the Library page (`connector-entries.js:256-258`). Nothing in `agent-connectors.js` or `agent-editor-connectors-save.js` clears it.
- `agent-connectors.js:438` — the "Take over of … staged; save to apply" message.
- `tests/behavior/connectors-per-agent-fake-platforms/runs/2026-11-29-08-52-37.md` — Orchestrator Notes.

## Corrective Action
`agent-connectors.js` gained `clearBoxStatus()` (each tile's `box.setStatus('idle', '')`), called wherever the stage is dropped: `reconcile` (after a successful Save), `revert` (a refused or failed connector save), and `setAgent` when it resets the stage (Cancel reaches the section through `renderEditor(..., {revert: true})` -> `setAgent`, not `revert`). The add box itself is unchanged.

## Verification
- New `test_the_add_box_status_line_clears_after_save_or_cancel[save|cancel]` (pick `announcements`, assert the "save to apply" line, Save or Cancel, assert the line is empty). The first run caught that Cancel goes through `setAgent`, which is why that path is cleared too.
- Same runs as 0449: 4 passed targeted, lane `connectors` 41 passed, guards 396 passed, `make test-unit` 12545 passed, 15 skipped.
- Falsified: yes (`clearBoxStatus` body neutralised by editing, both parametrised cases failed; restored).

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet) and Accessibility Reviewer agent (Sonnet), one batch review of the 2026-11-29 turnaround (0449-0458). Both confirmed on pass 1. Pass 2 (Reviewer) confirmed that 0457's re-set timer cannot undo this squawk's clearing: the timer is cancelled on every `say()` and in `destroy`.
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
