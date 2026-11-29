# Squawk 0450: The agent page's add-channel status line stays after Save or Cancel

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
On an agent's Connectors section, picking a channel in the add box sets the status "Switched on X for this agent; save to apply" (or "Take over of X staged; save to apply"). After a successful Save, or a Cancel, the line stays. It then describes a change that has already been applied or discarded. Seen in the sortie 23 fake-platforms behavior run. Expected: the reconcile after Save or Cancel clears the box's status.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/connector-add-box.js:179` — `setStatus: function (state, text) { status.set(state, text); }`. Its only callers are on the Library page (`connector-entries.js:256-258`). Nothing in `agent-connectors.js` or `agent-editor-connectors-save.js` clears it.
- `agent-connectors.js:438` — the "Take over of … staged; save to apply" message.
- `tests/behavior/connectors-per-agent-fake-platforms/runs/2026-11-29-08-52-37.md` — Orchestrator Notes.

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:
