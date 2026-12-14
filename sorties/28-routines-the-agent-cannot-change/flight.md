# Sortie: Routines the agent can't change

**Status**: completed

## Charter

### Outcome
On an agent's Routines tab, the operator can lock a routine. The agent can still see a locked routine but can't change, pause or cancel it, even with routine self-configuration on. The agent's other routines work as they do today.

### Why Now
Routine self-configuration is all or nothing per agent. The operator wants some routines (for example, ones they rely on) to be off-limits to the agent while it still manages the rest (operator request, 2026-12-13).

### Success Criteria
- [x] On the Routines tab, the operator can lock and unlock any routine, including one the agent made, through the control "Disallow agent self-configuration changes". The lock is saved, and the card shows a "Locked" chip.
- [x] With routine self-configuration on, whether approval is on or off, `change_routine` and `cancel_routine` refuse a locked routine with a plain sentence and create no proposal. `list_my_routines` still lists the routine, marked as locked by the operator.
- [x] Locking a routine supersedes the agent's pending proposals for it. The operator's own edits, Run now, on/off switch, delete and GleepGlorp-approved changes still work on a locked routine.
- [x] Only the operator can set or clear the lock. No agent tool or agent path can change it. *(Met for every agent routine tool path; an agent with execution tools that reads the local-API credential is the recorded gap in `SECURITY-MODEL.md`; see the debrief.)*

### Constraints
- The agent tool descriptions and schemas stay unchanged, because they count as platform prompt text and changing them would need an eval run. The refusal sentence and the locked marker are tool-result text, which needs no eval.
- Every routine starts unlocked, existing ones included, so nothing changes until the operator locks one.
- The app guide (`the_one/gleepglorp/guide/*.md`) is updated in the same flight.
- Wording (operator, 2026-12-13): the state is "Locked"; the control reads "Disallow agent self-configuration changes". Not "immutable": the operator can still edit a locked routine.
- Nothing merges before the operator's HAT result (operator via ATC, 2026-12-13).

### Approved mockup
https://claude.ai/artifact/MAJg6p6d4CVYGdVZ8wSqrg (private to the operator; its title still says "Sortie 27", the number this sortie had before renumbering). It draws two placements. **Option A chosen** (operator, 2026-12-13): a checkbox in the routine form (create and edit), saved with the form's Save, and a "Locked" chip on the card. Option B (an item in the card's ⋯ menu) was not chosen; the ⋯ menu stays Run now, Edit, Delete. The mockup is a layout and copy reference drawn in the design system's tokens; the build uses the existing `App.ui` factories (`checkbox`, `chip`). The lock icon drawn in the chip is dropped (DD7).

---

## Pre-Flight

### Objective
Add an operator-owned `locked` flag to each routine (schema v62, `agent_routines.locked`, default 0). The operator sets it through the existing routine REST routes and the routine form's "Disallow agent self-configuration changes" checkbox, and the card shows a "Locked" chip. Every agent routine write (`service.agent_change`, approval on or off) refuses a locked routine, checked inside the write transaction. `list_my_routines` marks a locked routine. Setting the lock supersedes the routine's pending agent proposals in the same transaction. Operator writes and GleepGlorp-approved writes are unaffected.

### Open Questions
- [x] Does the agent still see a locked routine? → yes, marked locked (operator, 2026-12-13; DD5)
- [x] What does a lock forbid? → every agent change: rename, prompt, schedule, on/off, cancel (operator, 2026-12-13; DD3)
- [x] Default? → unlocked for every routine, existing ones included (operator, 2026-12-13; DD1)
- [x] Pending proposals on lock? → superseded in the same write (operator, 2026-12-13; DD4)
- [x] Wording? → "Locked" / "Disallow agent self-configuration changes" (operator, 2026-12-13)
- [x] Where is the control? → the routine form only (mockup Option A; operator, 2026-12-13; DD6)
- [x] HAT? → yes, after the review, PR and debrief; the operator runs it and nothing merges before the result (operator via ATC, 2026-12-13, revising an earlier "no HAT")
- [x] Does GleepGlorp get a way to propose a lock? → no, out of scope: its routine kind's fields are in its tool description (platform prompt text, eval run). Follow-up candidate (Flight Director, 2026-12-13)

### Design Decisions

**DD1. Storage: `agent_routines.locked INTEGER NOT NULL DEFAULT 0`, schema v62.**
- A guarded `ALTER TABLE ... ADD COLUMN` (the `PRAGMA table_info` idiom of v59/v60), `CURRENT_VERSION` 61 → 62. Every existing row reads unlocked; nothing is backfilled.
- `Routine.locked: bool = False` (`routines/models.py`). `repository.py`: `locked` is read by `_routine`, added to `_UPDATABLE`, and encoded as 0/1 by `_encode` like `enabled`. `_COLS` gains `locked` at its end; `_INSERT_COLS` is today derived with `_COLS.removesuffix(", untrusted, untrusted_sources")`, so it must be rewritten explicitly (it must include `locked`, since a create may set it; DD2), and the INSERT's hardcoded VALUES string (12 placeholders, `repository.py` ~line 224) becomes 13.
- `routine_view` (REST row) gains `locked`.
- Trade-off: one more column on a hot table; the scheduler's queries are unchanged (`list_due` selects `_COLS`, which is fine).

**DD2. Only the operator routes set the lock.**
- `POST /api/agents/{name}/routines` and `PUT .../routines/{id}` accept an optional `locked` key, a strict boolean (`validate_locked`, beside `validate_enabled`; a non-boolean is a 422 on `loc ["locked"]`, the routes' existing list shape).
- **The lock is a keyword-only argument, not a `data` key** (design review): `create_routine(..., locked: bool = False)` and `update_routine(..., locked: bool | None = None)` (None leaves it), mirroring `created_by`, `agent_caps` and `flag`. Only the two REST routes pass it, from the validated body. Neither function reads `locked` out of `data`, so a caller's dict can never set it, whatever keys it carries. A PUT whose only key is `locked` is an ordinary partial update (no schedule re-validation, no `flag="clear"`: the untrusted flag is cleared only by a `prompt` edit, unchanged).
- The agent cannot reach it: `agent_change` passes no `locked`, builds its payload only from `name`, `prompt`, `schedule`, `enabled`, and the tool schemas are unchanged. `approve_proposal` and the GleepGlorp routine kind pass no `locked` either, so a proposal never sets or clears it.
- Tests pin it: `change_routine` called with an extra `locked=False` argument is refused before any write (`Agent._execute_tool` calls `tool.execute(**args)` unfiltered, `agent/core.py` ~646, and `ChangeRoutineTool.execute` has no `**kwargs`, so it is a `TypeError` error result; no write counted, nothing applied, the routine stays locked); `agent_change` and `update_routine` with `locked` in `data` do not write it.
- Trade-off: no dedicated lock route. A routine's other operator-owned fields already go through this PUT, and the form saves through it.

**DD3. The agent refusal: every `agent_change` on a locked routine, inside the write transaction.**
- `agent_change` refuses `update` and `delete` on a locked routine with `RoutineFieldError("routine", MSG_LOCKED)`, `MSG_LOCKED` = "Your operator has locked routine {id}, so you can't change or cancel it." (defined once in `limits.py`). The tools already map `RoutineFieldError` to `ValueError(message)`, so the agent sees the sentence as the tool error, and a refusal counts no write.
- **The refusal names the id, never the stored name** (design review, high): the four routine tools are in `TRUSTED_TOOL_NAMES`, and their write results echo only the routine id and text the agent passed, never stored text (SECURITY-MODEL.md "Routines", the `routines/tools.py` module docstring, `tests/test_routine_tools.py::test_write_results_never_echo_stored_text`). A planted name passes `check_name`, so echoing it would put planted text in a trusted result. The leg adds a planted-name case for the lock refusal to that test.
- The early check after `_resolve_routine` gives a fast refusal, but the binding check is inside the transaction, so a lock that lands between the read and the write still wins:
  - **Approval off**: `agent_change` passes a `precheck` to `update_routine` / `delete_routine` (both already take one; it runs inside `AgentRoutineRepository.update`/`delete`'s `write_transaction` against the re-read row) that raises `RoutineFieldError` when `row.locked`. `write_transaction` rolls back on any raise (`db/_write_lock.py`), so the write and its `insert_applied` proposal op are undone.
  - **Approval on**: `RoutineProposalRepository.insert_pending` runs an inline `SELECT locked FROM agent_routines WHERE agent_name = ? AND id = ?` for a row with a `routine_id`, inside its transaction and before the supersede UPDATE, and raises the same error. No proposal is inserted. (`proposals.py` already imports from `limits.py`.)
- `create` is unaffected (a new routine starts unlocked).
- Refusing is per routine: the agent's other routines, and its creates, are untouched.
- Trade-off: the refusal reveals that the routine exists and is locked; DD5 already shows that.

**DD4. Locking supersedes the routine's pending agent proposals, in the same transaction.**
- `AgentRoutineRepository.update`, whenever `fields.get("locked") is True`, runs `UPDATE agent_routine_proposals SET status = 'superseded', resolved_at = ? WHERE routine_id = ? AND status = 'pending'` inside its `write_transaction` (the `delete` path's statement, without the `id !=` exclusion, since an operator PUT resolves no proposal). It is unconditional and idempotent: a locked routine has no pending proposals, so a re-lock supersedes nothing. Unlocking does nothing to proposals.
- Each proposal the lock supersedes is logged with one INFO line through the existing proposal log vocabulary (`service._log_proposal(..., "superseded", ...)` or the repository's equivalent; `tests/test_routine_log_vocabulary.py` pins the vocabulary), as SECURITY-MODEL expects one line per agent-change decision.
- The agent is not told separately that its pending change was dropped: it disappears from `list_my_routines`'s "Waiting for approval" lines, and the routine shows the locked line (DD5). That is enough signal (Flight Director, design review).
- Approving a superseded proposal is already a 409 state error (`ProposalStateError`), so a stale queue card cannot apply a change to a locked routine. The approval queue's pending count drops at once.
- Trade-off: the agent's pending change is lost rather than kept for the operator to decide (operator ruling).

**DD5. What the agent sees: `list_my_routines` marks the lock.**
- After the routine's first line, a locked routine gets the line `  Locked by your operator: you can't change or cancel it.` The line order is otherwise unchanged. The pending-proposal lines are unchanged.
- This is tool-result text, not platform prompt text (CLAUDE.md "Prompt evals"), so no eval run. The four tool descriptions and schemas are byte-identical (`tests/_platform_prompt_pins.py` and the eval baselines stay untouched).
- GleepGlorp's `routines` read view (`gleepglorp/view_agents.py::routines_view`) gains `"locked": r.locked` per routine, so GleepGlorp can answer why an agent couldn't change one. This is tool-result data; its tool description is unchanged.
- **Provenance: operator.** Only the operator routes write `locked` (DD2), so the leg adds `locked` to `ALLOWED["routines"]["nested"]` (`gleepglorp/view_core.py` ~146-150) and `routines.detail.routines[].locked` to `OPERATOR_PATHS["routines"]` (`view_core.py` ~327-333). A path in neither table fails closed as outside, and `tests/test_gleepglorp_views.py` (`_check_nested`, `test_every_emitted_path_is_declared`, and the exact key set in `test_routines_detail` ~302-308) pins all three.

**DD6. The control: a checkbox in the routine form (mockup Option A).**
- `routines-form.js` adds `App.ui.checkbox({label: 'Disallow agent self-configuration changes', hint: 'The agent can still see this routine, but it can\'t change, pause or cancel it. You can still edit it.', testid: 'routine-form-locked', checked, onChange})`, placed after Repeat and before the Save/Cancel row, in both create and edit mode. The checkbox carries its own label and hint (a sibling `.field-hint` wired by `aria-describedby`, `ui/choice.js` build); it is NOT wrapped in `App.ui.field`, which throws for a checkbox (`ui/field.js` ~299). `onChange` sets `fs.locked` and calls `refreshSave()`.
- `routines-form-model.js`: `defaultState` has `locked: false`, `bodyToFormState(row)` reads `row.locked`, and `formToBody` sends `locked: true` on create only when ticked (an unticked create sends no key, so the existing `createBody` pin holds) and on edit only when it differs from the opening state, so the edit-mode Save gating (disabled until the diff is non-empty) covers the checkbox like any other field.
- The checkbox shows regardless of the agent's Routines self-configuration switch: the lock is stored either way and takes effect whenever the switch is on.
- The ⋯ menu is unchanged (Run now, Edit, Delete).
- Trade-off: locking an existing routine takes Edit, tick, Save (three clicks), not one (operator's choice).

**DD7. The card: a "Locked" chip.**
- `routines-tab.js` builds `App.ui.chip({label: 'Locked', size: 'sm', testid: 'routine-locked'})` once per row, on the title row after the "Made by the agent" chip, and `paint(v)` toggles its `hidden` from `row.locked`, as `v.originEl` is handled (`routines-tab.js` ~237, ~272); the 3 s poll patches it in place (no rebuild, no DOM churn). Text only, like the "Made by the agent" chip: the app has no lock icon in its icon set, and adding one is outside this sortie.
- A Done routine keeps the chip (the lock is independent of Done).
- Two small chips plus a long name must not overflow the title row at the narrowest supported width: the leg checks it in the browser flow at the narrow-window size (sortie 21's short and narrow windows).

**DD8. Where the lock does not reach.**
- Operator actions on a locked routine are unchanged: edit (form or PUT), the on/off switch, Run now, delete, approve and dismiss (of non-superseded proposals), Purge, and GleepGlorp-approved changes (`kinds/routine.py` calls the service with no lock check; the operator approved it).
- The scheduler and runner never read `locked`: a locked routine runs on schedule like any other.
- The retention sweep (`delete_done_older_than`) still deletes an old Done routine whether locked or not: the lock governs the agent, not retention.
- An agent rename (`ON UPDATE CASCADE`) carries the column with the row.

**DD9. Docs and guards.**
- **Guide, with a word budget** (`tests/test_gleepglorp_guide.py` caps a topic at 600 words): `routines.md` is at 565, so it gains one bullet of about 30 words in the form's field list (the checkbox, and that the card then shows **Locked**). The explanation (what a locked routine means for the agent, that pending changes to it are dropped, that you can still edit it) goes in `self-configuration.md` (471 words) where it describes the Routines item.
- `the_one/agents.md` "Routines (M33)" gains a "Locked routines (sortie 28)" bullet: the column, the keyword-only argument and the routes, the two in-transaction checks, the supersede on lock, `MSG_LOCKED` (id only), the list line, GleepGlorp's view and its operator provenance, the form and chip test ids.
- `SECURITY-MODEL.md` "Routines (Mission 33)" controls list gains one bullet: the per-routine lock, set only through the operator routes, checked inside the agent's write transaction. It names the known gap the same way the document already does for other operator routes: an agent with shell or file access to the data directory could read the API credential and call the operator route itself; the lock does not close that gap. The charter's criterion 4 ("no agent tool or agent path") means the agent's routine tools and `agent_change`, within that stated model.
- `docs/ui-testid-registry.md`: rows for `routine-form-locked` and `routine-locked`. No new control factory, so `docs/ui-control-inventory.md` is unchanged.
- `tests/test_python_module_size.py::ALLOWANCE`: `db/schema.py` (3479) and `routines/service.py` (805) are at their ceilings; the leg raises each by the lines it adds, with the reason on the entry.

### Citation Audit

Verified against the working tree at `8a9c979b`, re-checked at `0ff49102` (main after sortie 27 "Start at sign-in" merged: no change to the schema, the routines package, the GleepGlorp views or the module-size ceilings; `SECURITY-MODEL.md` changed, so its line numbers are re-read at leg design):

| Citation | Status |
|---|---|
| `the_one/db/schema.py::CURRENT_VERSION` — 61; the last block is `if version < 61` (v59/v60 use the guarded `PRAGMA table_info` + `ALTER TABLE ADD COLUMN` idiom) | verified |
| `the_one/routines/repository.py::_COLS` / `_INSERT_COLS` — `_INSERT_COLS = _COLS.removesuffix(", untrusted, untrusted_sources")`, so appending to `_COLS` breaks the derivation | verified |
| `the_one/routines/repository.py::_UPDATABLE` / `_encode` — a set of updatable columns; `update` raises `ValueError` for any other key; `_encode` maps `enabled` to 0/1 | verified |
| `AgentRoutineRepository.update(name, routine_id, fields, *, precheck, flag, proposal)` — re-reads the row and runs `precheck(cur_row)` inside `write_transaction`, before the UPDATE and the proposal op | verified |
| `AgentRoutineRepository.delete(..., precheck, proposal)` — `precheck(cur_row)` inside `write_transaction`; supersedes the routine's other pending proposals with one UPDATE | verified |
| `the_one/routines/service.py::update_routine` / `delete_routine` — both accept `precheck` and pass it to the repository | verified |
| `the_one/routines/service.py::agent_change` — resolves the routine with `_resolve_routine` for update/delete; payload built only from `name`, `prompt`, `schedule`, `enabled`; approval on → `props.insert_pending(row, caps_check=)`; approval off → `update_routine`/`delete_routine` with no `precheck` today | verified |
| `the_one/routines/proposals.py::RoutineProposalRepository.insert_pending(row, *, caps_check)` — one `write_transaction`: name checks, supersede UPDATE for `routine_id`, pending cap, `caps_check(list_for_agent(...))`, insert | verified |
| `the_one/routines/tools.py` `list_my_routines` body — per routine: first line "Routine '{name}' (id {id}), made by {made}, {state}.", then Schedule, Next run, Flagged, Prompt lines; maps `RoutineFieldError` to `ValueError(e.message)` | verified |
| `the_one/interfaces/web/routines_api.py::update_agent_routine` / `create_agent_routine` — hand-parsed JSON body passed to `routine_service.update_routine` / `create_routine`; `RoutineFieldError` → `_routine_422(field, message)` | verified |
| `the_one/gleepglorp/kinds/routine.py` apply — `data = {k: changes[k] for k in ("name", "prompt", "enabled") if k in changes}`, schedule as `schedule_pair`; no other key reaches the service | verified |
| `the_one/gleepglorp/view_agents.py::routines_view` — emits `name, schedule, next_run, prompt, enabled` per routine | verified |
| `the_one/interfaces/web/static/js/ui/feedback.js::App.ui.chip` — `label`, `size: 'sm'`, `testid`; display only | verified |
| `the_one/interfaces/web/static/js/areas/studio/routines-tab.js` — "Made by the agent" chip built with `App.ui.chip({label, size: 'sm', testid: 'routine-origin'})` | verified |
| `the_one/interfaces/web/static/js/areas/studio/routines-form.js` / `routines-form-model.js` — fields via `App.ui.field`; `formToBody(state, {mode, initial, flagged})` sends only changed keys in edit mode; Save disabled until the diff is non-empty | verified (form fields); `formToBody` diff rule from `the_one/agents.md` "Routine form (M33 F1 L9)", to be re-read at leg design |
| `tests/test_python_module_size.py::ALLOWANCE` — `db/schema.py` 3479, `routines/service.py` 805 (both at their current line count) | verified |
| `the_one/db/_write_lock.py::write_transaction` — rolls back on any raise inside the block (Architect) | verified |
| `the_one/agent/core.py` `_execute_tool` ~646 — `tool.execute(**args)` with no schema filtering; `ChangeRoutineTool.execute` has no `**kwargs` (Architect) | verified |
| `the_one/interfaces/web/static/js/ui/field.js` ~299 — `App.ui.field` throws for a checkbox/toggle; `ui/choice.js` `App.ui.checkbox` takes `hint` and wires `aria-describedby` (Architect; Flight Director spot-check) | verified |
| `the_one/gleepglorp/view_core.py` — `ALLOWED["routines"]["nested"]` ~146-150 and `OPERATOR_PATHS["routines"]` ~327-333; an undeclared path fails closed as outside (Architect) | verified |
| `tests/test_routine_tools.py::test_write_results_never_echo_stored_text` ~493 — pins that write results never echo stored names or prompts (Architect) | verified |
| `the_one/gleepglorp/guide/routines.md` 565 words, `self-configuration.md` 471; `tests/test_gleepglorp_guide.py` caps a topic at 600 (Architect) | verified |

### Prerequisites
- [x] Charter agreed (operator, 2026-12-13)
- [x] Mockup option chosen (Option A, operator, 2026-12-13)
- [x] Spec approved for execution (operator via ATC, 2026-12-13)
- [ ] Main is clean at leg start except the untracked `env.sh` and `ev*ls/` (not ours; left alone)
- [ ] Host quiet before browser runs and the gate (`ps`, `uptime`; host policy: at most 3 lanes, one gate at a time); re-checked at leg time

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete — every code-asserting design decision verified
- [ ] Prerequisites verified (leg time)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
Two autonomous legs (design review suggestion: the slice touches about 15 source and 12 test files, so a backend/UI boundary makes each review smaller), then the operator's HAT:

**Leg 1 `routine-lock-backend`**: migration v62 and the model and repository (DD1, DD4), the service and its keyword-only argument (DD2, DD3), the tools' list line and GleepGlorp's view with its provenance tables (DD5), the REST routes (DD2), `SECURITY-MODEL.md`, the backend half of the `agents.md` bullet, and the module-size ceilings (DD9). New tests go in the existing files:
- `tests/test_db_migration.py`: v62 on an old database (column added, rows read unlocked, idempotent).
- `tests/test_routines_repository.py`: encode/decode; the supersede on lock; nothing on unlock.
- `tests/test_routines_service.py` / `tests/test_routines_proposals.py`: the refusals with approval on and off; and **the race**, isolated from DD4 by setting `locked = 1` with raw SQL at the seam (so no supersede happens and only the in-transaction check can refuse). Seams: for an update with a schedule, the `zone` loader passed to `agent_change` (awaited between resolve and write, outside any transaction); for a delete (no await between resolve and write), monkeypatch `service._resolve_routine` to lock after resolving. Assert: refused with `MSG_LOCKED`, no new proposal row (approval on), no write and no `applied` proposal (approval off), and the earlier pending proposal (approval on) still `pending`, because the rolled-back transaction undid the supersede.
- `tests/test_routine_tools.py`: refusal sentence with the id only, plus a planted-name case in `test_write_results_never_echo_stored_text`; no write counted; the extra `locked=False` argument refused (DD2); the list line.
- `tests/test_routines_api.py`: POST/PUT `locked`, a 422 on a non-boolean, `locked` in the row; operator edit, delete, switch and Run now still work on a locked routine; a lock PUT drops the pending count.
- The GleepGlorp routine kind test: a GleepGlorp-approved update applies to a locked routine and leaves it locked.

**Existing pins leg 1 must update** (design review): `tests/test_db_migration.py` (28 literal `61` version pins; `_ROUTINE_COLS` ~5763 gains `locked`; the v49 test `test_target_columns_and_new_chat_are_dropped_and_the_rest_kept` ~6575 compares old and new rows key by key, so exclude `locked`); `tests/test_chat_search_index.py` ~69, 104, 115 (line 104 deletes only `version = 61`; with v62 present `MAX(version)` is 62 and v61 never re-runs, so it must delete `version >= 61`); `tests/test_gleepglorp_fill_store.py` ~58 (`CURRENT_VERSION == 61`); `tests/test_routines_api.py` ~91 (the exact `set(row)`); `tests/test_gleepglorp_views.py` (DD5). Search for any other `CURRENT_VERSION`/`61` pin before landing (`grep -rn "== 61\|version = 61\|(61" tests/`).

**Leg 2 `routine-lock-ui`**: the form checkbox (DD6), the card chip (DD7), the guide within its word budget, `docs/ui-testid-registry.md`, and the UI half of the `agents.md` bullet (DD9). Tests:
- `tests/browser/test_flow_agent_routines.py` (`agent-routines` lane): tick, Save, chip appears; untick, chip goes; create with the box ticked; Save gating on the checkbox alone; the title row at the narrow window with a long name and both chips.
- `tests/browser/test_flow_agent_routines_form.py` ~1262-1276: the `initial` state key list gains `locked`. The `createBody` pin holds, since an unticked create sends no key.
- `tests/test_gleepglorp_guide.py`.

Leg 2 depends on leg 1 (the REST field).

**Leg 3 `hat`** (operator-run): after the flight review, the commit, the draft PR and the flight debrief on the same branch, the Flight Director prepares a scratch dev instance (port 8490 or higher, scratch data directory under `$HOME`, dev mode, a mock provider, an agent with routine self-configuration on) and hands the operator a short script of state transitions: lock a routine in the form, see the chip; ask the agent to change and to cancel it (approval off, then on) and see the refusals; see a pending change superseded by a lock; unlock and see the agent's change apply; the operator's own edit, switch, Run now and delete on a locked routine. The operator reports the result. Fixes route through the fix-vs-feature gate; nothing merges before the operator's pass.

### Checkpoints
- [x] Leg 1: v62 column, supersede on lock, in-transaction refusals (approval on and off), list line, REST, GleepGlorp view; `make gate` green
- [x] Leg 2: form checkbox, card chip, guide, registry; `make gate` green
- [ ] Flight review (Reviewer + Accessibility Reviewer), commit, draft PR, debrief
- [ ] Leg 3: operator HAT passed; then merge

### Adaptation Criteria

**Divert if**:
- The in-transaction lock check for the approval-on path cannot be added to `insert_pending` without restructuring the proposals repository (a second design cluster).
- Any change to a routine tool's description or schema turns out to be needed (it would need an eval run; stop and ask).

**Acceptable variations**:
- The exact refusal and list-line wording, if the reviewer finds a plainer sentence, as long as both name the operator's lock.
- The approval-on check as an inline SELECT in `insert_pending` (preferred) or a precheck callback, whichever fits the module.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `routine-lock-backend` - v62 column, model and repository, the supersede on lock, the keyword-only argument and REST field, the in-transaction agent refusals (approval on and off), the tool list line, GleepGlorp's view and provenance, SECURITY-MODEL, ceilings, tests and pins
- [x] `routine-lock-ui` - The form checkbox, the "Locked" chip, the guide (word budget), the test-id registry, browser tests
- [x] `hat` - Operator-run human acceptance test on a scratch instance; no merge before it passes

---

## Post-Flight

### Completion Checklist
- [x] All legs completed
- [ ] Code merged (after the operator's HAT)
- [x] Tests passing
- [x] Documentation updated

### Verification
- `make test-unit` and `make gate QUERY='Routines gain an operator lock (agent_routines.locked, schema v62): agent routine tools refuse a locked routine in-transaction, locking supersedes its pending proposals, the routine form has a lock checkbox and the card a Locked chip'` green (`THE_ONE_TEST_NETNS=1`).
- The charter's criteria map to tests: criterion 1 → the browser flow and the API tests; criterion 2 → the tool and service tests (approval on and off) and the list-line test; criterion 3 → the repository supersede test, the operator-action API tests and the GleepGlorp kind test; criterion 4 → the `locked`-argument and `agent_change` data tests.
- The operator's HAT passes (leg 3).
- No eval run: `git diff` shows no change to tool descriptions, schemas or prompt layers, and `tests/_platform_prompt_pins.py` passes unchanged.
