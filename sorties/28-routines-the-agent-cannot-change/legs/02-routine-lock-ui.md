# Leg: routine-lock-ui

**Status**: completed
**Flight**: [Routines the agent can't change](../flight.md)

## Objective
Let the operator lock and unlock a routine from the routine form ("Disallow agent self-configuration changes"), show a "Locked" chip on a locked routine's card, and document both in the app guide, the test-id registry and `the_one/agents.md`.

## Context
- Flight design decisions DD6, DD7 and the UI half of DD9 in `../flight.md` are the spec. The approved mockup is Option A of https://claude.ai/artifact/MAJg6p6d4CVYGdVZ8wSqrg (a checkbox with a hint, after Repeat and before Save/Cancel; a small "Locked" chip after "Made by the agent" on the card's title row). The lock icon drawn in the mockup's chip is dropped: the chip is text only.
- Leg 1 (`routine-lock-backend`) added `locked` to the REST row (next to `enabled`) and made `POST`/`PUT /api/agents/{name}/routines` accept `locked` (strict boolean). Read leg 1's flight-log entry before starting.
- No change to any agent tool description, schema or prompt layer, and no Python change is expected in this leg.

## Inputs
- Leg 1 landed (uncommitted in the same working tree): the REST row carries `locked`; the routes accept it.

## Outputs
- `routines-form-model.js`, `routines-form.js`, `routines-tab.js` changes; guide, registry and `agents.md` updates; browser tests.

## Acceptance Criteria
- [ ] AC1. The routine form, in create and in edit mode, shows an `App.ui.checkbox` (`data-testid="routine-form-locked"`) labelled "Disallow agent self-configuration changes" with the hint "The agent can still see this routine, but it can't change, pause or cancel it. You can still edit it." wired by `aria-describedby`, placed after the Repeat field and before the Save/Cancel row. It is not wrapped in `App.ui.field`.
- [ ] AC2. Create: an unticked box sends no `locked` key (the existing `createBody` pin is unchanged); a ticked box sends `locked: true`; the new routine is locked.
- [ ] AC3. Edit: the box opens checked for a locked routine and unchecked otherwise; Save stays disabled until something differs from the opening state, the box alone included; ticking then unticking disables Save again; Save with only the box changed sends exactly `{locked: <new value>}` (plus `prompt` for a flagged routine, the existing rule).
- [ ] AC4. The card shows `App.ui.chip({label: 'Locked', size: 'sm'})` (`data-testid="routine-locked"`) on the title row after the "Made by the agent" chip when the row is locked, and hides it when not; the chip is built once per row and toggled through `hidden` in `paint`, so the 3 s poll never rebuilds it; a Done routine keeps it.
- [ ] AC5. After a form Save that locks or unlocks, the list refetches and the chip appears or disappears without a reload.
- [ ] AC6. At the narrow-window size the `layout` lane uses (find it in `tests/browser/test_flow_narrow_*.py` or `tests/browser/_nav.py`), a routine with a long name, "Made by the agent" and "Locked" does not overflow its card's title row (no horizontal scroll on the list; the "⋯" button stays inside the card).
- [ ] AC7. The ⋯ menu is unchanged (Run now, Edit, Delete).
- [ ] AC8. `the_one/gleepglorp/guide/routines.md` gains one bullet (about 30 words) in the form's field list naming the checkbox and that the card then shows **Locked**; `the_one/gleepglorp/guide/self-configuration.md` explains, where it describes the Routines item, what a locked routine means for the agent (it can still see it, but can't change, pause or cancel it; its waiting changes to it are dropped; you can still edit it). Both stay within `tests/test_gleepglorp_guide.py`'s 600-word cap and its drift checks.
- [ ] AC9. `docs/ui-testid-registry.md` has rows for `routine-form-locked` and `routine-locked` (studio; sortie 28). `docs/ui-control-inventory.md` is unchanged (no new factory).
- [ ] AC10. `the_one/agents.md`'s "Locked routines (sortie 28)" bullet (added by leg 1) gains the UI half: the checkbox, its body rules (create sends `locked: true` only when ticked; edit sends it only when changed), the chip and both test ids; the "Routine form (M33 F1 L9)" Fields list and the "Routines tab" list item mention them.
- [ ] AC11. The static guards pass (`tests/test_ui_guards.py`, `tests/test_token_definitions.py`, `tests/test_design_tokens_a11y.py`), `tests/test_ui_control_inventory.py`, `tests/test_ui_ownership.py`, `tests/test_area_module_size.py`, and the standard gate passes (Verification).

## Verification Steps
- AC1-AC7: `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/browser/test_flow_agent_routines.py tests/browser/test_flow_agent_routines_form.py -m browser -x --timeout 120` (the `agent-routines` lane: `scripts/run-tests.sh --lane agent-routines`).
- AC8: `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_gleepglorp_guide.py -x --timeout 60`.
- AC9-AC11: `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_ui_guards.py tests/test_token_definitions.py tests/test_design_tokens_a11y.py tests/test_ui_control_inventory.py tests/test_ui_ownership.py tests/test_area_module_size.py -x --timeout 60`.
- Then `THE_ONE_TEST_NETNS=1 make gate QUERY='The routine form gains a "Disallow agent self-configuration changes" checkbox (routine-form-locked) that locks or unlocks a routine on Save, and the Routines tab card shows a Locked chip (routine-locked); Save gating in edit mode, the create body, the card title row at a narrow window'`.
- Report for each new test whether it was falsified (yes or no); falsify at least the Save-gating and the chip tests.

## Implementation Guidance

1. **Form model** (`static/js/areas/studio/routines-form-model.js`).
   - `defaultState(...)` adds `locked: false`.
   - `bodyToFormState(row)` adds `locked: !!row.locked`.
   - `formToBody(state, ctx)`: create returns `{name, prompt, schedule}` plus `locked: true` only when `state.locked` (unticked sends no key); edit adds `body.locked = !!state.locked` when `!!state.locked !== !!initial.locked`.
   - `precheck` needs no change (it validates name, prompt and schedule only); confirm it does not reject a body holding only `locked`.

2. **Form** (`static/js/areas/studio/routines-form.js`).
   - After the Repeat field is appended (`root.appendChild(repeatField.el)`, ~line 181) and before the actions row (~385), build `App.ui.checkbox({label: 'Disallow agent self-configuration changes', hint: 'The agent can still see this routine, but it can\'t change, pause or cancel it. You can still edit it.', testid: 'routine-form-locked', checked: !!fs.locked, onChange: ...})` (read `static/js/ui/choice.js` for the exact option names and what it returns; do not wrap it in `App.ui.field`, which throws). `onChange` sets `fs.locked` from the control's checked state and calls `refreshSave()`. Append its element to `root` in that position. Add any spacing through the form's existing classes or one new class in the form's CSS (design tokens only).

3. **Card chip** (`static/js/areas/studio/routines-tab.js`).
   - Where `v.originEl` is built (~line 237), build `v.lockedEl = App.ui.chip({label: 'Locked', size: 'sm', testid: 'routine-locked'})` and insert it after `v.originEl`.
   - In `paint` (~line 272, beside `v.originEl.hidden = r.created_by !== 'agent';`) set `v.lockedEl.hidden = !r.locked;`.

4. **Tests** (`tests/browser/test_flow_agent_routines.py`, `tests/browser/test_flow_agent_routines_form.py`). Navigate through `tests/browser/_nav.py` (never raw hashes). Seed locked routines through the API with the credential helper the files already use.
   - Form: the box in create and edit mode, its label and hint (`aria-describedby`); create ticked gives a locked routine and the chip; edit: Save disabled at open, enabled after ticking, disabled after unticking, Save with only the box sends `{locked: true}` (watch the request or check the stored row) and the chip appears; unlock likewise; a flagged routine's lock-only Save also sends `prompt` (existing rule).
   - Card: chip hidden for an unlocked routine; shown for a locked one, after "Made by the agent" for an agent-made locked routine; survives a 3 s poll without a rebuild (the existing tests show how to check identity across polls); a Done locked routine keeps it.
   - Narrow window (AC6).
   - Update the pin at `tests/browser/test_flow_agent_routines_form.py` ~1275: the `initial` key list becomes `currentLabel,ends,locked,mode,name,prompt,repeat,startDate,startMode,startTime`. The `createBody` pin (~1262) stays unchanged.

5. **Guide** (`the_one/gleepglorp/guide/routines.md`, `self-configuration.md`) within the word budget (AC8). Run `tests/test_gleepglorp_guide.py`.

6. **Registry and docs**: `docs/ui-testid-registry.md` rows next to `routine-origin` (~line 83) and `routine-form-repeat` (~775); `the_one/agents.md` (AC10).

## Edge Cases
- **Create mode for a new agent** (the "save first" notice): the form does not open, so nothing to do.
- **The `default` agent**: no Routines tab form; nothing to do.
- **A 422 from the server on Save**: shows through the form's existing error path (no new field error placement needed for `locked`, which only ever sends a boolean).
- **Keyboard**: the checkbox is reachable by Tab between Repeat and Save and toggles with Space (native input).

## Files Affected
- `the_one/interfaces/web/static/js/areas/studio/routines-form-model.js` - state, body
- `the_one/interfaces/web/static/js/areas/studio/routines-form.js` - checkbox
- `the_one/interfaces/web/static/js/areas/studio/routines-tab.js` - chip
- possibly the routines form CSS (design tokens only)
- `the_one/gleepglorp/guide/routines.md`, `self-configuration.md`
- `docs/ui-testid-registry.md`, `the_one/agents.md`
- `tests/browser/test_flow_agent_routines.py`, `tests/browser/test_flow_agent_routines_form.py`

## Citation Audit

Checked against the working tree at `0ff49102` (leg 1 does not touch these files; re-check after leg 1 lands):
- `routines-form-model.js::defaultState` (~196), `formToBody` (~220: create returns `{name, prompt, schedule}`; edit diffs against `ctx.initial`, prompt always sent when `ctx.flagged`), `bodyToFormState` (~238) - verified
- `routines-form.js` - `ctx = {mode, initial, flagged}` (~63); `root.appendChild(repeatField.el)` (~181); actions row (~385); `refreshSave()` (~400) disables Save when the diff is empty - verified
- `routines-tab.js` - `v.originEl = App.ui.chip({label: 'Made by the agent', size: 'sm', testid: 'routine-origin'})` inserted after `v.nameEl` (~237); `paint` sets `v.originEl.hidden` (~272) - verified
- `tests/browser/test_flow_agent_routines_form.py` - `createBody` pin (~1262) and `initial` key list (~1275, `currentLabel,ends,mode,name,prompt,repeat,startDate,startMode,startTime`) - verified
- `docs/ui-testid-registry.md` - `routine-origin` row (83), `routine-form-repeat` row (775) - verified
- `the_one/gleepglorp/guide/self-configuration.md` - Routines item described at lines 14-26 - verified
- `static/js/ui/choice.js` `App.ui.checkbox(opts)` -> `{el, control, setChecked, setIndeterminate}`; options `label` (required), `checked`, `hint` (sibling `.field-hint`, wired by `aria-describedby`), `testid` (on the native input), `onChange(checked)`; the input carries `data-ui-own-label`, so `App.ui.field` refuses it - verified. Append `cb.el`; `onChange` receives the boolean.

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
