# Squawk 0560: A late save answer lands on another agent's page

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-24
**Completed**: —

## Report
The operator saves or creates an agent and opens another one before the answer arrives. Sortie 37 stopped the saved values from landing in the other agent's editor. These cases remain. Found by reading the code in its reviews, not reproduced.

1. **A refusal shows on the wrong agent.** Name, tool-setting, secret and general errors appear in the editor that is open now, and can switch its tab.
2. **A part that was not saved reads as saved.** The sub-agents or connectors part is refused, and the message is "Agent saved".
3. **Unsaved edits are lost.** The saved agent was deleted meanwhile, and the editor that is open now is closed.
4. **An old value shows for a moment.** The operator opens the same agent again before the sub-agents answer: the section shows the old value until the next refresh. Save cannot send it. New with sortie 37's fix.

## Evidence
All in `the_one/interfaces/web/static/js/areas/studio/`:
- `agent-editor-save-errors.js::onSaveError_` checks for the mounted editor only for the sub-agents fields.
- `agent-editor-controller.js::save`, edit branch: the "editor is gone" case flashes "Agent saved" without looking at the failed halves (the create branch does look), and the final `else` calls `discardOpen_()` wherever the operator is.

## Corrective Action

## Verification
Extend the browser test sortie 37 added for a save that lands on another agent (`tests/browser/test_flow_studio_tools_subagents.py`).
