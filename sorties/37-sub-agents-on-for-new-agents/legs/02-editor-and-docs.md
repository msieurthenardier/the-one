# Leg: editor-and-docs

**Status**: completed
**Flight**: [Sub-agents on for new agents](../flight.md)

## Objective
The agent editor shows sub-agents on for a new agent and sends its choice with the create, and the Sub-agents section takes part in GleepGlorp fills and approved changes (DD2 form side, DD6, DD7).

## Context
Read DD2, DD6, DD7, the mockup and its state table in the flight. The mockup is approved: do not change its wording or layout. The server side is done in leg 1; read its flight-log entry first.

## Acceptance Criteria
- [x] **AC1 New form.** The New agent form opens with the switch on, limit 5 and enabled, nothing staged: leaving it untouched asks nothing. An existing agent whose record lacks the key reads off. — verify: browser test
- [x] **AC2 One create.** Create sends both values in the `POST /api/agents` body, always, and no `PUT .../subagents` follows. Switched off, the stored agent is off. Connectors still go out after the create. After it, the section is clean and leaving asks nothing. — verify: browser test that records the requests
- [x] **AC3 Create refused.** A 422 on `subagents_limit` selects the Tools tab and shows on the limit's field, with focus. One on `subagents_enabled` selects the Tools tab and shows in the editor's header. Nothing is created and the staged choices stay. — verify: browser test with a stubbed answer
- [x] **AC4 Fill.** A fill of either or both fields, on create and edit, writes them unsaved with "Filled by GleepGlorp" under each written control, enables Save, and stores nothing until Save. A fill that switches off disables the limit, which keeps its value and note. — verify: browser test
- [x] **AC5 Kept values.** A control the operator changed keeps its value and is reported as kept, while the other one is still written. Limit text that is not a valid number counts as the operator's, with its error left in place. A later fill may replace a value an earlier fill wrote. — verify: browser test
- [x] **AC6 The fill's record.** The note survives a patch and a Save whose sub-agents half was refused. It goes after a successful Save, after Cancel, and on another agent. After Cancel, the operator typing the same value is the operator's. — verify: browser test
- [x] **AC7 Follow.** An approved change to either field reaches the open editor: a clean control takes the value with the approved-change note, and the note is there on a later open too. A changed control keeps the operator's value and shows the line from the mockup table; the line stays through a patch and goes when that control is clean again (Save, Cancel, or put back to the stored value). An approved value equal to the operator's unsaved one leaves the control clean, so no line. An untouched other control still follows. — verify: browser test
- [x] **AC8 Accessibility.** Each note is in its control's `aria-describedby` beside the hint and any error, and is removed from it when it goes. The kept-value line is announced when it appears, as the General tab's is. No horizontal overflow at the narrow width. — verify: browser test
- [x] **AC9 Documents.** The app guide (`agent-tools.md`, `agents.md`, and `overview.md` if it needs it) says new agents start with it on and that GleepGlorp can propose or fill it; `docs/ui-testid-registry.md`, `docs/ui-control-inventory.md` if a factory changes, `the_one/agents.md` (Tools-tab section, save wiring, the fill's allowlist count, follow) and `SECURITY-MODEL.md` ("The browser side (Leg 6)" still says twelve stored keys) match. No sentence says the setting is off for a new agent or out of GleepGlorp's reach. — verify: `tests/test_gleepglorp_guide.py`; grep

## Implementation Guidance
- **Section handle** (`subagents-section.js`): per-key methods for current, stored, set, re-base, dirty and place-note. A plain patch (`setAgent` without `revert`) becomes per key too: today one dirty control keeps both. A re-base updates what the control is measured against and never touches a changed control.
- **Stored baseline versus the DOM.** These fields are never in `getFormSnapshot`. Fill's "operator's" test is: current differs from stored, and from what the last fill wrote. Do not add them to `GROUPS`, `GENERAL_KEYS`, `TAB_GROUPS` or the form snapshot, and give neither control a `data-field`.
- **Create** (`agent-editor-extra-save.js`): two calls, one that builds the POST body from the form data and the section, one that adopts the created agent's values. The captured extras for a create must not hold the sub-agents half. Never merge into `collectFormData`: it feeds the baseline and the PUT.
- Adopt the created values only while the mount the Save started from is current (`slot.isCurrent(saveSlotTok)`): the operator may have opened another agent during the POST, and `adopt` uses whatever section is mounted.
- Create refusal: split both locs out in `agent-editor-save-errors.js`, as it does for `secret_ids`, with a section getter.
- **Setting the switch from code** fires no `onChange`: the section's set method disables or enables the limit itself, and does not put the last valid number over the operator's invalid text. So "off with invalid text" can happen: the create body then sends the last valid limit, never `null`.
- The controller is at 779 of 800 lines. Only the create branch should touch it, plus a line of wiring for the refusal.
- **Record lifetime** is spelled out in DD6. Order matters: `patchEditor_` and the save path call `fill_.clear()` before the section is patched, Cancel before it is reverted, and `extra_.adopt` reconciles a saved half before `clear()`.
  Cancel must delete the keys from the record, not only skip drawing them. `clear()` may run with no section mounted (a teardown): drop the whole record then. Keep the time per sub-agents key, so a later unrelated fill does not restamp a kept note.
- **Notes**: the section owns the links between its controls and their notes, with `App.gleepglorpFill.link` and `unlink`, and unlinks an old note before placing a new one and on revert and reconcile. Follow only inserts and deletes nodes, and `describe_` in the fill module finds a switch by position, which fails when an approved and a filled note stand together.
- A fill on the General tab selects General today (`selectGeneral`). Keep what tab fills (tools, MCP servers) already do.
- **Tests that enumerate** the Tools tab or pin off for a new agent: `test_flow_studio_tools_subagents.py`, `test_flow_chat_drawer.py`, `test_flow_agent_editor_follows_approval.py`, `test_flow_gleepglorp_fill.py`, and any test of the "Agent created; sub-agent settings were not saved" flash, which can no longer happen for a create. Grep for the testids and that text.
- After leg 1: `test_flow_studio_tools_subagents.py` overrides `app_with_agent` to switch the seeded agent off, and `test_create_with_the_switch_on_and_rename_with_a_staged_change` still asserts that the create POST carries neither field. The second flips here.
- New browser tests join existing files by lane glob (`agent-tabs`, `gleepglorp-fill`), a few flows with several states each, not one test per bullet. The gate runs at most 20 edited items.
- Run the static guards: `tests/test_ui_guards.py`, `tests/test_token_definitions.py`, `tests/test_design_tokens_a11y.py`.

## Citation Audit
Checked at `14cb937f`; leg 1 changes no JavaScript.

- `agent-editor-controller.js::save` - create: `extra_.capture()`, POST `collectFormData()`, `extra_.send`, then `extra_.settle`; edit: `extra_.adopt`, then `fill_.clear()`, then `renderEditor` - verified
- `agent-editor.js` - `h.subagents` is the section's handle; a patch calls `h.subagents.setAgent(a, {revert})` - verified
- `agent-editor-follow.js::applyAgent_` - acts on `GROUPS` and `TAB_GROUPS` only; notes are drawn by `drawNotes_` from `App.approvals.forAgent(name)`, keyed by stored field name - verified
- `agent-editor-fill.js::write_` - `operatorKey` compares form snapshots - verified
- `agent-form-data.js` - the dirty check already reads the `subagents` section - verified

---

## Post-Completion
Completion steps are Flight Control protocol, driven by the execution workflow.
