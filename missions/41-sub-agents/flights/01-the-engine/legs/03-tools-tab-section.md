# Leg: tools-tab-section

**Status**: completed
**Flight**: [The engine](../flight.md)

## Objective

The operator turns sub-agents on and sets the limit in a Sub-agents section on the agent's Tools tab, saved with the editor's Save through the setter route; the app guide and the test-id registry describe it.

## Context

- Flight decision this leg implements: **DD15** (the Sub-agents section, mockup 4B), with the guide and registry parts of **DD16**.
- **Mockup 4B is the approved surface**: the section sits between Secrets and MCP servers; a switch "Let this agent start sub-agents" with a hint; a "Running at once" field with the hint "More than this wait their turn. 1 to 20."; with the switch off the limit field is disabled (it keeps its value). No app-wide setting, nothing under Built-in tools.
- Leg 2 landed the backend this leg calls: `PUT /api/agents/{name}/subagents` (body `{"enabled"?: bool, "limit"?: int}`, returns `{"enabled", "limit"}`, 422 with a `detail` list carrying `loc` and pydantic's `msg` for a bad value, a string `detail` for a body with neither key), and `subagents_enabled` and `subagents_limit` on every agent response (the agents list included). See the flight log's "Leg 2: setting-and-record" entry for the exact shapes.
- **The save pattern to copy is the Connectors section** (sortie 23): staged in the section, sent by its own PUT when the editor's Save runs (`agent-editor-connectors-save.js`). The sub-agents half is independent of the connectors half: each is sent when it is dirty, and one failing does not stop the other.
- This leg was split from leg 2 at its design review (2026-12-17). The review read the editor code and found the wiring points and verification facts recorded below; treat them as checked, and re-check line numbers.
- Sub-agent tools do not exist yet (leg 4), so turning the switch on changes nothing an agent does. That is expected at this leg.

## Inputs

- Legs 1 and 2 landed (uncommitted) in the working tree; leg 2's gate green.
- `static/js/areas/studio/agent-editor-controller.js` is 771 lines against the 800-line area limit (`tests/test_area_module_size.py`), with no allowance.
- `the_one/gleepglorp/guide/agent-tools.md` is 588 words against a 600-word limit.

## Outputs

- `static/js/areas/studio/subagents-section.js` (new): the section.
- One new save module, and the controller, form-data and studio wiring.
- `agent-editor.js`: the fifth section.
- `tests/browser/test_flow_studio_tools_subagents.py` (new, `agent-tabs` lane).
- The guide, `docs/ui-testid-registry.md`, the UI half of `agents.md` "Sub-agents (M41)".

## Acceptance Criteria

**The section**

- [ ] The agent's Tools tab has five sections in this order: Secrets, Sub-agents, MCP servers, Connectors, Built-in tools. The new one is an `App.ui.section` titled "Sub-agents" (`h2`), test id `agent-tools-subagents-section`, around a host `div` with test id `agent-tools-subagents-host`.
- [ ] It holds, built only from existing control factories (no new factory, no HTML-string sink):
  - an `App.ui.toggle` (test id `agent-subagents-toggle`) labelled "Let this agent start sub-agents", with the hint "A sub-agent is a short-lived worker the agent starts for one task, with a prompt it writes. It gets this agent's tools and nothing more, and it can run on any provider and model you have set up, which can cost more than this agent's own model.";
  - beside it (not inside it), an `App.ui.field` labelled "Running at once", hint "More than this wait their turn. 1 to 20.", around an `App.ui.textInput({type: 'number'})` with `min` 1, `max` 20, `step` 1 (test id `agent-subagents-limit`).
- [ ] The section opens showing the agent's stored values; a new agent (create mode, no agent yet) shows off and 5.
- [ ] With the switch off the limit input is disabled and shows its value; turning the switch on enables it. When the switch is turned off while the field holds text that is not a whole number from 1 to 20, the field goes back to its last valid value and its error clears.
- [ ] Neither control carries a `data-field` attribute, and the agent POST and PUT bodies never contain `subagents_enabled` or `subagents_limit`.

**Dirty state, Cancel and patches**

- [ ] Changing the switch or the limit enables Save; putting both back to the stored values disables it again (the editor's dirty check includes the section).
- [ ] Cancel drops the section's staged change: the controls show the stored values and Save is disabled.
- [ ] A patch of the open editor (the agents list refreshed, another section saved) leaves a staged change in place; a clean section takes the new stored values from the patch.
- [ ] Deleting the agent drops the staged change (as the Connectors section's revert does).

**Save**

- [ ] Save sends `PUT /api/agents/{name}/subagents` with only the keys that differ from the stored values, after the agent's own request (and after a rename, to the new name), and only when the section is dirty. When nothing but the section (or the section and the Connectors section) changed, the agent PUT is not sent. After a successful save the section shows the response's values, Save is disabled and "Agent saved" shows.
- [ ] Before any request, a bad limit while the switch is on (empty, not digits only, or outside 1 to 20) stops the Save: the field shows "Enter a whole number from 1 to 20." through `App.ui.field`'s error display, focus goes to the field, Save stays enabled, and no request is sent (not the agent's, not the Connectors').
- [ ] If the server answers the sub-agents PUT with a 422, the agent's other fields that saved stay saved; a `limit` error shows on the field and any other error as the editor's error; the editor says "Saved the agent; sub-agent settings were not saved: <message>" when something else was saved and "Sub-agent settings were not saved: <message>" when nothing else was; the staged change stays and Save stays enabled. The message is in plain words (through `App.api.fieldErrors` / `App.api.humanizeMessage`), never pydantic's raw text.
- [ ] The Connectors half and the sub-agents half are independent: with both dirty, both PUTs are sent, connectors first; if one fails the other's result still applies, and the editor names what was not saved (both, when both failed).
- [ ] Creating an agent with the switch turned on in the create form creates the agent, then sends the PUT to the new agent's name; the new agent's editor shows the switch on. If that PUT fails, the agent exists, the section shows the stored values (off, 5) and the editor says the sub-agent settings were not saved. A failed create sends no sub-agents PUT.
- [ ] A rename saved together with a staged change sends the PUT to the new name and the remounted section shows the saved values; if the PUT fails after a rename, the staged change is on the remounted section and Save is enabled.
- [ ] A reload shows the saved values.

**No regressions**

- [ ] Every existing Connectors browser test, agent editor Save, create, rename, Cancel and delete test passes with no change to its expectations.
- [ ] `agent-editor-controller.js` ends at or under 800 lines with no allowance added; no other area module crosses 800.
- [ ] The new scripts are in `static/index.html` in dependency order (`subagents-section.js` before `agent-editor.js`; the save module before `agent-editor-controller.js`).

**Accessibility**

- [ ] `tests/browser/_a11y_resolvers.py::assert_controls_labelled_and_described` passes on `[data-testid="agent-tools-subagents-section"]`, with the field's error shown and with it hidden.
- [ ] Keyboard only: Tab reaches the switch and then, when enabled, the field; Space toggles the switch; with the switch off, Tab skips the disabled field; the field's hint and, when shown, its error are in its `aria-describedby`, and the error is announced (`role="alert"`, as `App.ui.field` does).
- [ ] At a narrow viewport (the size `tests/browser/test_flow_agent_secrets.py` uses for its viewport check, or 624 by 700) the section has no horizontal overflow and both controls are visible.
- [ ] Colour contrast rests on the existing token guards: the section adds no colour, no new token and no new CSS rule that sets a colour. If a CSS rule is added at all it uses existing spacing tokens and `tests/test_token_definitions.py` and `tests/test_design_tokens_a11y.py` pass.

**Docs and guards**

- [ ] `the_one/gleepglorp/guide/agent-tools.md` says the Tools tab has five sections, names Sub-agents in its place, and says what the switch and the limit do, that the limit can be set only while the switch is on, and that both take effect with Save; it is at or under 600 words; no new guide topic; no route, field or file name in it; `tests/test_gleepglorp_guide.py` passes.
- [ ] `docs/ui-testid-registry.md` has rows for `agent-tools-subagents-section`, `agent-tools-subagents-host`, `agent-subagents-toggle` and `agent-subagents-limit`, in the style of the `agent-tools-secrets-*` and `agent-tools-connectors-*` rows. `docs/ui-control-inventory.md` is unchanged unless a guard test requires otherwise.
- [ ] `the_one/agents.md` "Sub-agents (M41)" gains the section and its save wiring (the handle's contract, the adapter, the independence of the two halves, the disabled-field rule).
- [ ] `tests/test_ui_guards.py`, `tests/test_token_definitions.py`, `tests/test_design_tokens_a11y.py`, `tests/test_ui_control_inventory.py`, `tests/test_ui_ownership.py`, `tests/test_area_module_size.py`, `tests/test_index_asset_cache_busting.py` and `tests/test_run_tests_lanes.py` pass.
- [ ] No Python file under `the_one/` changes (this leg is static files, the guide, docs and tests), and none of the pins leg 2 was told to leave alone changes.
- [ ] `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes; its query, `capped:` and `left out:` lines are in the flight log.

## Verification Steps

- Browser flow `tests/browser/test_flow_studio_tools_subagents.py` (the `agent-tabs` lane's `test_flow_studio_tools_*` glob; confirm with `bash scripts/run-tests.sh --lane agent-tabs --list`), navigating through `tests/browser/_nav.py` and the existing studio helpers. Write it as a few state-transition flows, not many small tests (the lane has a time budget, and CI time is a cost). Suggested flows:
  1. **[stored off] → [staged] → [saved] → [reloaded]**: section order; switch off, field disabled showing 5; switch on enables the field and Save; set 3; Save sends one PUT to the sub-agents route with `{"enabled": true, "limit": 3}` and no agent PUT (assert on captured requests); "Agent saved"; Save disabled; reload shows on and 3; then limit alone to 4 sends `{"limit": 4}`.
  2. **[staged] → [cancelled]**, **[bad limit]**, **[switch off with a bad limit]**: Cancel restores stored values; an out-of-range and an empty limit each stop the Save with the field message and no request; turning the switch off restores the last valid value and clears the error.
  3. **[server refuses]**: route-stub the sub-agents PUT to a 422 with a `limit` error together with a changed description: the agent PUT went out, the field shows a plain-words error, the editor error names what was not saved, Save stays enabled.
  4. **[create with the switch on]** and **[rename with a staged change]**.
  5. **Accessibility pass**: the labelled-and-described assertion with and without the error, the keyboard-only pass, the narrow viewport check.
  Run it with `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/browser/test_flow_studio_tools_subagents.py -m browser -x --timeout 120`.
- The Connectors flows untouched and green: `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane connectors` and the `agent-tabs` lane (one lane at a time, never beside the unit tier).
- The static guards and `tests/test_gleepglorp_guide.py`.
- `make test-unit`, then the standard gate.

## Implementation Guidance

1. **Read first.** `the_one/agents.md`: "Control library (`App.ui`)", "Agents list and detail", the Connectors section of the agent editor (sortie 23) and "Focus after an in-place action"; `docs/ui-control-inventory.md` rows for the toggle, the text input and the field. Then the code: `static/js/areas/studio/agent-connectors.js` (the section handle), `agent-editor-connectors-save.js`, `agent-editor.js`, `agent-editor-controller.js`, `agent-form-data.js`, `studio.js`.

2. **`subagents-section.js`**: `App.studio.renderSubagentsSection(host, agent, callbacks)` returning a handle:
   - `isDirty()`; `payload()` (only keys that differ from the base values; `null` when clean); `validate()` (false and the field error when the switch is on and the limit is bad; true otherwise);
   - `setAgent(agent, {revert})`: the Connectors rule — take the agent's values when the section is clean or `revert` is set; never overwrite a staged change on a plain patch;
   - `reconcile({enabled, limit})` (after a successful PUT: these become the base values and the controls show them); `revert()`; `setError(loc, message)` (on the field when `loc` ends in `limit`; otherwise report back so the caller shows the editor error); `focusError()`; `destroy()`;
   - a staged re-apply for the rename remount: `callbacks.stagedSubagents` is a payload to apply once and then clear, as the Connectors section does with `callbacks.stagedConnectors`.
   - Base values in create mode (`agent` null): off and 5.
   - `App.ui.toggle` returns `{el, control, setDisabled, setChecked}` and puts `testid` on the native input; `App.ui.textInput` takes `type`, `min`, `max`, `step`, `disabled`, `value`, `testid`, `onInput`, `width: 'short'`; `App.ui.field({label, control, hint, error})` has `setError(msg|null)` and wires `aria-describedby`; it throws for a control that owns its label, so the toggle is a sibling of the field, not its child.
   - Validate the field's `.value` with `/^[0-9]+$/` and the range before `Number()`: a number input reports `""` for unparseable text and accepts `1e1` and `5.5` as strings; treat `validity.badInput` as the same failure.
   - Call `callbacks.onChange` on every change so the editor re-checks dirty.

3. **`agent-editor.js`** (three places):
   - `case 'tools'`: a host and section between Secrets and MCP servers, the renderer call, `subagents: subagentsHandle` on the composite, destroyed with the others; update the comment that says "Two sections in one panel".
   - `rebuildPanels`: where it sets `h.connectors = built.connectors`, set `h.subagents = built.subagents`.
   - `h.patch`: where it calls `h.connectors.setAgent(a, {revert: ..., connectors: ..., connectorsLoaded: ...})`, call `h.subagents.setAgent(a, {revert: !!(opts && opts.revert)})`. The controller's Cancel calls `renderEditor(self._selectedAgent, {revert: true})`, which takes this path: without it Cancel does not drop the staged change.

4. **The dirty check** (`agent-form-data.js` `sectionDirty()` reads one section through `ctx.connectors()`; `studio.js` supplies `connectors: function () { return controller ? controller.connectorsSection() : null; }`; the controller exports `connectorsSection: connectorsSection_`). Make `sectionDirty()` true when either section is dirty: either a second getter on the same path, or the adapter exposing one combined `isDirty`. Keep the change small and keep the Connectors path's behaviour exact.

5. **The save wiring** (the controller is 771 of 800 lines; its `connSave_` sites are near lines 95, 379, 531, 540, 547, 609, 655, 667 and 709, and `pendingStaged_` near 102, 208-213, 671 and 734).
   - Preferred shape (DD15): one adapter module, for example `agent-editor-extra-save.js`, that owns both extra halves behind the method names the controller already calls, built on the existing `agentEditorConnectorsSave` (leave that module as it is; tests reach it) and a new sub-agents half that sends the PUT and maps a refusal with `App.api.fieldErrors(err, ['enabled', 'limit'])` (it also handles a string `detail`).
   - What each controller site must do after the change:
     | Site | Today | After |
     |---|---|---|
     | start of Save and of create | `connSave_.capture()` | `validate()` first (abort with the field error and focus); then capture both payloads before any request |
     | skip the agent PUT | `connectorOnly = !!connPayload && !formChanged` | "extras only": true when any extra payload exists and the form did not change |
     | after the agent request | `connSave_.send(name, connPayload)` | send connectors (if dirty), then sub-agents (if dirty), each resolving and never rejecting; keep both results |
     | success | `connSave_.adopt(connResult.connectors)` before `renderEditor` | adopt each half that succeeded, before `renderEditor` (its patch path ends in `checkDirty()`, and a section still holding its staged values would leave Save enabled) |
     | failure | `section.setError(connResult.loc, connResult.message)`, `checkDirty()`, `setEditorError_(connSave_.failureText(connResult, !connectorOnly))` | one adapter call that shows each failed half's error on its own section and returns the editor's message; move this block into the adapter so the controller shrinks |
     | `state.dirty` | `connFailed` | true when either half failed |
     | rename with a failed half | `pendingStaged_ = connPayload`, handed to the remount as `bag.stagedConnectors` | the failed payloads of both halves; the bag gains `stagedSubagents` beside `stagedConnectors` (about one line near line 212) and `agent-editor.js` passes `cb.stagedSubagents` to the renderer |
     | create (near 531-547) | settle the connectors result; the created flash and failure branch read `connResult` | settle both; the flash and the failure text cover either half failing |
     | delete (near 379) | `connSave_.revert()` | revert both |
     | final `then` | `pendingStaged_ = null` | unchanged in effect, for both |
   - If the adapter shape fights the code, a second small module beside the connectors one with matching call sites is acceptable, as long as the controller ends at or under 800 lines without an allowance and every Connectors browser test passes unchanged. Say which you chose and why in the flight log.

6. **`static/index.html`**: the two script tags in dependency order. Check `tests/test_index_asset_cache_busting.py` and `tests/test_ui_guards.py` for what they expect of a new tag.

7. **The guide**: it needs about 50 to 70 words for the new section and "five sections", so about 40 to 60 words must come out of the existing text. Tighten sentences (the Connectors and overrides paragraphs have slack); do not cut facts. The drift test checks: line 1 is `# Title`; a one-sentence summary paragraph; at most 600 words; no internal names (`the_one`, test ids, file names, `/api/`, `App.x`, `agents.md`, `CLAUDE`); every link is a route the router serves without a redirect. Use the labels ("Let this agent start sub-agents", "Running at once"), not field names.

8. **Registry and `agents.md`** as the criteria say.

9. **Gate.** Query suggestion: `'a new Sub-agents section on the agent Tools tab with a switch and a limit field, saved by its own PUT when the agent editor Save runs; the agent editor Save, create, rename, Cancel and delete flows, the Connectors section save, the Tools tab layout and the app guide could break'`.

## Edge Cases

- **Switch on, limit changed to 9, switch off, Save**: both keys are sent (`{"enabled": false, "limit": 9}` relative to the stored values), since the field keeps its value while disabled.
- **Switch already on, only the limit changed**: `{"limit": n}` alone.
- **Staged change, then the agents list refreshes** (the open editor follows it for notices): the staged change survives.
- **Two windows on one agent**: the second window's clean section takes the first window's saved values on its next patch; a Save from the second window with an unrelated change sends no sub-agents PUT.
- **Create mode with a bad limit and the switch on**: the create is stopped before any request.
- **A Save where the form is unchanged and only the section is dirty, and the PUT fails**: no "Agent saved" flash (the Connectors rule: `if (!(connectorOnly && connFailed)) showFlash('Agent saved')`).
- **The editor closed before the PUT resolves** (the save slot is no longer current): no error is written to a dead section (`ctx.section()` style call-time getters return null).
- **Focus**: after a successful Save focus returns where the existing Save puts it (`App.focusAfter`); after a client-side refusal it is on the field.

## Files Affected

- `the_one/interfaces/web/static/js/areas/studio/subagents-section.js` - new
- `the_one/interfaces/web/static/js/areas/studio/agent-editor-extra-save.js` (or the name chosen) - new
- `the_one/interfaces/web/static/js/areas/studio/agent-editor.js` - the fifth section, `rebuildPanels`, `h.patch`
- `the_one/interfaces/web/static/js/areas/studio/agent-editor-controller.js` - the adapter's call sites, the bag's second staged key
- `the_one/interfaces/web/static/js/areas/studio/agent-form-data.js`, `studio.js` - the dirty check's second section
- `the_one/interfaces/web/static/index.html` - script tags
- `the_one/gleepglorp/guide/agent-tools.md`, `docs/ui-testid-registry.md`, `the_one/agents.md`
- `tests/browser/test_flow_studio_tools_subagents.py` - new

## Citation Audit

Checked by the Flight Director at base `8150cea1` and by the leg 2 design review (Developer, 2026-12-17). None of these files is edited by legs 1 or 2, so the citations stand; the Developer re-checks line numbers.

- `static/js/areas/studio/agent-editor.js` `case 'tools'` (near line 93) - four `ui.section`s each around a host div, appended in the order Secrets, MCP servers, Connectors, Built-in tools; a composite handle with `builtin`, `mcps`, `secrets`, `connectors`, `setAgent`, `destroy` - verified
- `agent-editor.js` `rebuildPanels` - `h.connectors = built.connectors;` (near line 347); `h.patch` calls `h.connectors.setAgent(a, {revert: !!(opts && opts.revert), connectors: ..., connectorsLoaded: ...})` (near line 398) - verified (design review)
- `agent-editor-controller.js` - 771 lines; `connSave_` at lines 95, 379, 531, 540, 547, 609, 655, 667, 709; `pendingStaged_` at 102, 208-213, 671, 734; `bag.stagedConnectors = pendingStaged_` near 212; Cancel calls `renderEditor(self._selectedAgent, {revert: true})`; `connectorsSection: connectorsSection_` exported near 766 - verified
- `agent-editor-connectors-save.js` - `create({self, section})` returning `capture, send, adopt, settle, revert, failureText`; `send` resolves with `{ok, ...}`, reading a 422's `detail` list for `msg` and `loc` - verified
- `agent-form-data.js` `sectionDirty()` - `var section = ctx.connectors ? ctx.connectors() : null; return !!section && section.isDirty();`; `studio.js` (near line 231) supplies `connectors` from `controller.connectorsSection()` - verified (design review)
- `static/js/ui/choice.js` `App.ui.toggle` - options `label, checked, disabled, hint, info, dataset, onChange, testid` (on the native input); returns `{el, control, setDisabled, setChecked}` - verified (design review)
- `static/js/ui/field.js` `App.ui.textInput` and `App.ui.field` - number type with `min`/`max`/`step`, `disabled`, `testid`, `onInput`, `width: 'short'`; the field's `setError`, `role="alert"` error, `aria-invalid` and `aria-describedby` wiring; it throws for a `data-ui-own-label` control - verified (design review)
- `App.api.fieldErrors(err, names)` and `App.api.humanizeMessage` - turn pydantic's messages into plain words ("Must be 1 or more", "Must be a whole number") and handle a string `detail` - verified (design review)
- `static/index.html` - lists the area's scripts (`agent-connectors.js`, `agent-editor-connectors-save.js`); no other manifest - verified (design review)
- `scripts/run-tests.sh` `agent_tabs_pat` - includes `test_flow_studio_tools_*` (five such files today) - verified (design review)
- `tests/browser/_a11y_resolvers.py::assert_controls_labelled_and_described(page, root_selector)` - the labelled-and-described assertion; no Tools-tab flow runs an audit, a two-theme contrast check or a narrow viewport today; `tests/browser/test_flow_agent_secrets.py` (near line 286) sets a viewport in-flow - verified (design review)
- `the_one/gleepglorp/guide/agent-tools.md` - 588 words; `tests/test_gleepglorp_guide.py::MAX_WORDS = 600` and its `validate_topic` checks - verified
- `docs/ui-testid-registry.md` - rows for `agent-tools-secrets-*` and `agent-tools-connectors-*` (near lines 317-326) - verified (design review)
- Mockup 4B (the canvas board "4B: a Sub-agents section on the agent's Tools tab") - the label, both hints, the section's place and the caption's "with the switch off, the limit field is disabled" - verified against the board's source
- Leg 2's route, as landed (re-checked 2026-12-17 against its report and flight-log entry): `PUT /api/agents/{name}/subagents` returns exactly `{"enabled": bool, "limit": int}`; a bad value is a 422 whose `detail` is a list with `loc` `["enabled"]` or `["limit"]` and pydantic's `msg`; a body with neither key is the string 422 "Give enabled or limit."; a reserved name is the string 422 "That agent can't start sub-agents."; an unknown agent is a 404. Every agent response, the list included, carries `subagents_enabled` and `subagents_limit` - verified

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
