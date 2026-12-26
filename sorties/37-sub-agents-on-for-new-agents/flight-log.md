# Flight Log: Sub-agents on for new agents

**Flight**: [Sub-agents on for new agents](flight.md)

## Leg Progress

### Leg 1 `default-and-approval` - landed 2026-12-24

**What changed.**
- `create_agent` defaults the switch on, takes both fields, and refuses a bad value with a 422 on its `loc`.
- `save` inserts both columns on a new row and never updates them.
- `change_agent` accepts both; each named one is written by a targeted `UPDATE` inside the save's transaction, before the proposal mark, and stale-checked only when named.
- Both are GleepGlorp agent fields; a create proposal records the switch on when it names none.
- `_subagents_wiring.sync_mark` follows the stored switch after create, setter, rename (new name), delete and approve (`finally`).
- Size ceilings: `api.py` 4866 to 4868, `repositories.py` 4133 to 4137.

**Files.**
- Source: `the_one/agent/{config,service}.py`, `the_one/db/{_subagent_runs,repositories}.py`, `the_one/gleepglorp/kinds/agent.py`, `the_one/gleepglorp/proposals/shape.py`, `the_one/interfaces/web/{_subagents_wiring,api,gleepglorp_proposals_api,subagents_api}.py`
- Documents: `SECURITY-MODEL.md`, `the_one/agents.md`
- New tests: `tests/test_subagents_mark.py`, `tests/test_subagents_proposals.py`
- Changed tests: `tests/conftest.py`, `tests/test_{agent_service,db_migration,gleepglorp_kinds,gleepglorp_outside,gleepglorp_proposals_shape,python_module_size,subagent_runs_store,subagents_api,subagents_live_api}.py`, `tests/browser/test_flow_{chat_drawer,studio_tools_subagents}.py`
- Records: `.doodlebug/results/` (written by the test runs, to be committed with the work)

**Verification.**

| AC | How |
|---|---|
| 1 | `test_subagents_api.py` (POST default, legacy import), `test_subagent_runs_store.py` (direct save, model default) |
| 2 | `test_subagents_api.py` (PUT, rename), `test_subagent_runs_store.py` (save), `test_db_migration.py` (v64 upgrade and rerun) |
| 3 | `test_subagents_api.py` (good and bad values) |
| 4 | `test_agent_service.py`, `test_subagents_proposals.py` |
| 5 | same two files |
| 6 | `test_subagents_proposals.py` |
| 7 | `test_subagents_mark.py` (events and database round trips, no sleeps) |
| 8 | existing projection and tool-provider tests, unchanged, in the gate's unit tier |
| 9 | `git diff --stat -- evals tests/_platform_prompt_pins.py` is empty; unit tier |
| 10 | read |

**Falsified** (source broken on purpose, then restored).

| New test | Falsified | Break |
|---|---|---|
| rolled-back hook (service), rolled-back mark (proposals) | yes | commit inside the hook |
| setter wrote the other field meanwhile (service) | yes | hook writes both fields |
| moved named field is stale (service and proposals) | yes | stale view without the named fields |
| mark: helper waits out a rollback | yes | commit inside the hook; read outside `write_transaction` |
| mark: setter, crossing writes, create over a reused name, delete then re-create, approved switch, background runs stopped | yes | helper returns at once |
| mark: delete clears | yes | no sync after delete |
| mark: rename syncs the new name only | yes | old name synced too |
| mark: frame raises after approval | yes | sync not in a `finally` |
| mark: helper never raises | no | |
| POST default and bad values, legacy import, other proposal tests (single-field apply, unnamed moved field, create records the switch, fill adds nothing, refused values), service single-field writes | no | |

**Gate.** `make gate`, exit 0; unit 14994 passed, 17 skipped; browser lanes `rc=0`, `failed=-`.
- Query: `New agents now have sub-agents on by default; GleepGlorp proposals can set the sub-agents switch and limit; agent create, rename, delete, approval cards, the agent editor sub-agents section and the chat drawer could break`
- `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 1, ranked 72)`
- `standard gate: left out: ranked 215 file(s) not reached of 268`
- `standard gate: engines: chromium`
- `standard gate: query:` (as above)
- `standard gate: ranked: doodlebug 0.7.0 (fused), 268 files ranked, 0 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 27, edited 1, ranked 72); nothing more to run`
- Tree fingerprint before and after: `c162e8fc85c62db5f85cc1bca502938bc5a58e35e6985b4bb5f1852c5ccad385` (equal).
- The two changed browser files were also run whole beforehand: 40 passed.

**Deviations.**
- Three pins not in the leg's list changed on purpose: the agent skip set in `test_gleepglorp_outside.py`, the setter test in `test_subagents_live_api.py` (its agent was stored off while holding live runs; a limit-only PUT now re-reads and marks it), and the lock reset in `tests/conftest.py`.
- `test_flow_studio_tools_subagents.py` overrides `app_with_agent` to switch the seeded agent off, so its flows still start from off.

**For leg 2.**
- The create form still shows off and sends no field in the POST; an untouched create therefore stores on.
- `POST /api/agents` takes `subagents_enabled` (boolean) and `subagents_limit` (1 to 20); `null` is a 422.
- Proposals and fills now carry the stored keys `subagents_enabled` and `subagents_limit`; the browser fill allowlist does not have them yet.
- `SECURITY-MODEL.md` "The browser side (Leg 6)" still says twelve stored keys, and `agents.md` describes the fill allowlist and the section as before.
- `test_create_with_the_switch_on_and_rename_with_a_staged_change` still asserts the POST carries neither field.

### Leg 2 `editor-and-docs` - landed 2026-12-24

**What changed.**
- The New agent form shows the switch on, limit 5. Create sends both values in the POST and no sub-agents PUT; the created values become the section's stored ones only while the Save's mount is current.
- A refused create selects the Tools tab: the limit's message on its field with focus, the switch's in the editor header.
- The Sub-agents section has per-key methods, owns its note links and shows the mockup's "stored ... changed" line (at the top of the section body).
- GleepGlorp's fill writes the two keys (allowlist twelve to fourteen) with notes and kept values; a note survives a patch and a refused save while the value is staged.
- An approved change reaches the open editor, per key, with notes and the line.

**Files.**
- Source, under `the_one/interfaces/web/static/js/areas/studio/`: `subagents-section.js`, `agent-editor-{controller,extra-save,save-errors,fill,follow}.js` (controller 779 to 781 lines)
- Documents: `the_one/agents.md`, `SECURITY-MODEL.md`, `docs/ui-testid-registry.md`, `the_one/gleepglorp/guide/{agent-tools,agents}.md`
- Tests: `tests/browser/test_flow_studio_tools_subagents.py`, `test_flow_gleepglorp_fill.py`, `test_flow_agent_editor_follows_approval.py`
- This log and `legs/02-editor-and-docs.md` (status)

**Verification.**

| AC | How |
|---|---|
| 1 | `..._the_new_form_starts_on_and_one_create_carries_the_choice`, `..._a_stored_agent_without_the_key_reads_off` |
| 2 | the first of those (requests recorded), `..._a_create_that_lands_on_another_agent_leaves_its_section_alone`; connectors after create by the unchanged connectors test (`agents` lane) |
| 3 | `..._a_refused_create_shows_on_the_tools_tab_and_keeps_the_choices` |
| 4 | `..._a_subagents_fill_writes_both_controls_and_keeps_the_operators`, `..._a_create_fill_writes_the_subagents_choice_and_create_stores_it` |
| 5 | the first of those |
| 6 | `..._the_subagents_fill_note_survives_a_patch_and_a_refused_save` |
| 7 | `..._an_approved_subagents_change_reaches_clean_controls_with_notes`, `..._a_changed_subagents_control_is_kept_with_its_line_until_clean` |
| 8 | the fill and follow tests (describedby, no dangling ids, `role=status` on the line, 624px overflow) |
| 9 | `test_gleepglorp_guide.py` and the registry guards; grep for "off" wording (only the v1.6.0 release note, history, still says it) |

Static guards (`test_ui_guards`, `test_token_definitions`, `test_design_tokens_a11y`, size, ownership, inventory, store and client-helper pins, guide): 542 passed. `ruff check` and `ruff format --check` clean. The section was also screenshotted after a fill and matches the mockup (temporary test, deleted).

**Falsified** (source broken on purpose, then restored).

| New test | Falsified | Break |
|---|---|---|
| new form and one create (AC2) | yes | POST body without the section's values |
| create lands on another agent | yes | adopt without the mount check |
| fill writes both and keeps the operator's (AC5) | yes | no operator check for the two keys |
| fill note survives patch and refused save (AC6) | yes | `clear()` drops the whole record |
| changed control kept with its line (AC7) | yes | line never shown |
| refused create, agent without the key, create fill, approved change on clean controls | no | |

**Gate.** `make gate`, exit 0; unit 14994 passed, 17 skipped; browser `rc=0`, `failed=-`. **The ranked step added nothing: doodlebug timed out**, so 28 browser items ran.
- Query: `New agents have sub-agents on by default; the agent editor Tools tab Sub-agents switch and limit take part in create, save, cancel, GleepGlorp form fills and approved changes with notes; agent creation, rename, delete, the approval cards and the chat drawer could break`
- `standard gate: capped: 28 item(s) of at most 100 (floor 27, edited 1, ranked 0)`
- `standard gate: engines: chromium`
- `standard gate: query:` (as above)
- `standard gate: ranked: none (doodlebug failed: timed out after 60s)`
- `standard gate: ran 28 browser test item(s) (floor 27, edited 1, ranked 0); nothing more to run`
- Tree fingerprint before and after: `e0fea82fe122c8a632bc7533932e89423b2fef0a4d00750d04873c924ac67636` (equal).

**Lanes run after the gate, to cover what the ranked step missed** (one at a time, same fingerprint afterwards, host loaded by others): `agent-tabs` 232 passed, `agents` 199 passed, `gleepglorp-fill` 48 passed.

**Deviations.**
- Guide topics have a 600-word limit, so the `agent-tools.md` paragraph was rewritten shorter (it no longer says the limit can be changed only while the switch is on) and the `agents.md` bullet tightened. `overview.md` needed nothing.
- `docs/ui-control-inventory.md` unchanged: no factory changed.
- Known and left: after a refused save plus rename, the remounted section shows no fill note or stored-change line (DD6 accepts the lost note).

### Review fixes - 2026-12-24

Fixes (all eight applied):

1. `subagents-section.js::renderLine` leaves a pending fill alone; the timer is cleared only when the text empties.
2. Switching the switch off from code while the limit has focus moves focus to the switch.
3. The kept-value line is linked (`aria-describedby`) to each control it is about, and unlinked after.
4. The edit Save writes sections, `state.dirty` and the selection only while its editor is mounted on the saved agent; otherwise only the connectors cache takes the response (the rename path included).
5. A late create refusal no longer switches tab, sets the field error or moves focus on another agent's editor.
6. A legacy JSON import always arrives with sub-agents off and limit 5.
7. Duplicate proposal tests dropped (4 removed).
8. Browser test waits for the held request; the `&& true` wait is gone.

Files: `studio/subagents-section.js`, `studio/agent-editor-controller.js`, `studio/agent-editor-extra-save.js`, `studio/agent-editor-connectors-save.js`, `studio/agent-editor-save-errors.js`, `db/migration.py`, `the_one/agents.md`, `tests/test_subagents_api.py`, `tests/test_subagents_proposals.py`, `tests/browser/test_flow_studio_tools_subagents.py`, `tests/browser/test_flow_agent_editor_follows_approval.py`.

Falsified: fix 1 yes, fix 4 yes, fix 5 yes (each test failed with the fix removed). Fixes 2, 3 and 6 have tests that were not falsified.

Checks: unit subset 747 passed; five browser files 108 passed; 8 targeted browser tests passed after the restores; ruff check and format clean.

Gate query: `New agents have sub-agents on by default; the agent editor Tools tab Sub-agents switch and limit take part in create, save, cancel, GleepGlorp form fills and approved changes with notes, a stored-value-changed line and focus; saving an agent while opening another, agent creation, rename, delete, the approval cards and the chat drawer could break`

Gate (exit 0; unit 14991 passed, 17 skipped):

- `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 1, ranked 72)`
- `standard gate: left out: ranked 215 file(s) not reached of 268`
- `standard gate: engines: chromium`
- `standard gate: query:` (as above)
- `standard gate: ranked: doodlebug 0.7.0 (fused), 268 files ranked, 0 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 27, edited 1, ranked 72); nothing more to run`

Fingerprint before and after the gate: `36d88dc586d61f53f3681ab3dafc00416c2e37ea31fdb21f54882af7e6158de5`.

### Leg 3 `hat-and-alignment` - completed 2026-12-25

- The operator looked at a dev instance (port 8490, scratch data, scripted GleepGlorp) and answered: "its fine, dont worry abotu the tab jump. looks good to me". No code changed, so the last gate's fingerprint still stands.
- The operator gave one overall answer, not a result per step.
- Seen by the Flight Director while preparing it: the scripted fill of Researcher set the limit to 8, unsaved, with its note.
- **Accepted as it is:** a fill switches the editor to the General tab, even when it filled something on the Tools tab. Older than this sortie.
- **Not tried:** GleepGlorp with a real model. Whether a model picks these fields when asked is unproven.

### Release gate for v1.7.1 - 2026-12-25

`make gate-release`, run by a Developer with the version set to 1.7.1: exit 0, no failures.
- Unit: 14,992 passed, 17 skipped, 207 s.
- Browser: `PARALLEL_RESULT rc=0 total=2288s lanes=27 engines=chromium,webkit failed=-`. Every lane was under its budget (nearest: `connectors` 181 of 210 s).
- Load was 0.42 at the start, with no other test process of this project. Outside load during the run was only spot-checked, so nothing is re-budgeted from it.
- Fingerprint before, after and at commit: `b0dd9ba86152633f8852cdd148cb00821b8729a824852a0b8a6ef9abc81703a4`.
- This is the first gate to include the 12 browser tests that the standard gate leaves out (squawk 0561); before it they passed in lane and file runs. It is also this sortie's first WebKit run.

## Flight Director Notes
- 2026-12-24: Charter presented; the operator answered by adding that GleepGlorp should be able to adjust the setting like the other settings. Taken as agreement to the rest. "Like the other settings" is read as both proposals and form fills, for the switch and the limit.
- 2026-12-24: The presented charter said the agent create route could not set either field. Design changed that (DD2), because a separate request after the create could fail and leave sub-agents on against the operator's choice. Raised with the spec.
- 2026-12-24: Design review 1 (Architect): approve with changes. Two high findings, both confirmed in the code and fixed in the spec. The default moved from `AgentConfig` to `create_agent` (DD1): the eval harness and the legacy import save the model directly and would have turned sub-agents on. The live off mark now follows every route, rename and delete included (DD4). DD2, DD3, DD6 and the mockup states were made exact. A second review covers the replaced decisions only.
- 2026-12-24: Design review 2 (the last): approve with changes, no redesign. DD4 (lock, committed read, `finally`), DD6 (when a fill record ends) and DD7 (test-id registry) were made exact.
- 2026-12-24: Out of scope, to log as a squawk: after a rename, live background runs keep the agent's old name, so switching the renamed agent off does not stop them. Found by reading, not tested.
- 2026-12-24: Gate re-check: still one cluster of decisions, two legs plus an optional HAT. Status stays `planning` until the operator approves the mockup and the spec and answers on the HAT.
- 2026-12-24: The operator approved the spec and the mockup and asked for execution. No answer on the HAT: it stays optional and is asked again after leg 2. Status `ready`.
- 2026-12-24: Leg 1 is high-risk (security-sensitive setting, shared write services, in-memory state that must follow the database): the Developer reviewed the design first; eight findings, none high, all accepted. Reviewer tier for the flight: Sonnet, for the same reason.
- 2026-12-24: Leg 2 is high-risk (it changes the editor's create and save flow, and a fill record that outlives a patch): design review first. A new Developer, because the leg is all browser code.
- 2026-12-24: Reviews: the Reviewer (Sonnet) confirmed with no blocking finding; the Accessibility Reviewer (Sonnet) had one (the kept-value line could be silent when one approval meets two unsaved changes). One fix pass, then both confirmed on a re-check.
- 2026-12-24: Scope call: an edit save that ends on another agent's page is older than this sortie. Fixed here, because the create path needed the same guard; it grew past one line, so the re-check walked every outcome. What remains of that kind is squawk 0560, including one small new case: the same agent, opened again before the answer, shows the old value until the next refresh. The rename finding above is squawk 0559.
- 2026-12-24: The mockup gave the "stored ... changed" line's wording and not its place. It stands at the top of the section, linked to each control for screen readers. To confirm with the operator.
- 2026-12-24: The operator has not answered on the HAT. The two finished legs are committed and the PR is opened as a draft; the sortie stays `in-flight` until the HAT is done or declined.
- 2026-12-25: The operator accepted the result, the place of the "stored ... changed" line included (asked in the same message). The sortie is `landed`.
