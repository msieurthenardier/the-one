# Leg: routine-lock-backend

**Status**: completed
**Flight**: [Routines the agent can't change](../flight.md)

## Objective
Store an operator-owned `locked` flag per routine (schema v62), let only the operator REST routes set it, and make every agent routine write refuse a locked routine inside its write transaction, with locking superseding the routine's pending agent proposals; the agent's list and GleepGlorp's routines view show the lock.

## Context
- Flight design decisions DD1-DD5, DD8 and the backend half of DD9 in `../flight.md` are the spec. Read them in full first; this leg implements them. Leg 2 (`routine-lock-ui`) builds the form checkbox and the card chip on top of this leg's REST field, so this leg changes no file under `the_one/interfaces/web/static/`.
- Security-sensitive: the four agent routine tools are in `TRUSTED_TOOL_NAMES`, and their write results must never echo stored text (SECURITY-MODEL.md "Routines (Mission 33)", the `the_one/routines/tools.py` module docstring, `tests/test_routine_tools.py::test_write_results_never_echo_stored_text`). The refusal sentence names the routine **id** only.
- No tool description or schema changes (they are platform prompt text and would need an eval run). If you find you need one, stop and signal `[BLOCKED:tool-description-change]`.
- No prior legs. Branch `sortie/28-routines-the-agent-cannot-change` in the main checkout (`/home/cprch/projects/the-one`), base `0ff49102`. The untracked `env.sh` and `ev*ls/` are not ours: leave them alone.

## Inputs
- Main at `0ff49102` plus `sorties/28-routines-the-agent-cannot-change/`.
- `CURRENT_VERSION = 61` in `the_one/db/schema.py`.

## Outputs
- Schema v62 with `agent_routines.locked`; `Routine.locked`; the repository, service, proposals, tools, REST and GleepGlorp view changes below; tests; `SECURITY-MODEL.md` and `the_one/agents.md` updates; raised module-size ceilings where needed.

## Acceptance Criteria
- [ ] AC1. Migration v62 adds `agent_routines.locked INTEGER NOT NULL DEFAULT 0` with the guarded `PRAGMA table_info` idiom; `CURRENT_VERSION` is 62; on an upgraded database every existing routine reads `locked == False`; running the migration twice is a no-op.
- [ ] AC2. `Routine.locked` round-trips through the repository (create, get, list, update); `routine_view` (the REST row) carries `locked`.
- [ ] AC3. `POST /api/agents/{name}/routines` and `PUT .../routines/{id}` accept `locked` as a strict boolean; a non-boolean (`"yes"`, `1`, `null`) is a 422 on `loc ["locked"]` in the routes' existing list shape; omitting it leaves a create unlocked and an update unchanged. A PUT with only `locked` changes only `locked` and `updated_at` (no schedule re-validation, the untrusted flag untouched), asserted for an enabled, a disabled and a Done routine.
- [ ] AC4. `create_routine` / `update_routine` take `locked` only as a keyword-only argument (`locked: bool = False` / `locked: bool | None = None`); neither reads `locked` from `data`. A test calls each with `locked` in `data` and shows it is not written. Only the two REST routes pass the argument.
- [ ] AC5. Locking (`locked=True`) supersedes every pending proposal of that routine in the same transaction, and pending proposals for the agent's other routines stay `pending`; after the commit it logs one INFO line per superseded proposal in the existing proposal log vocabulary (logger `the_one.routines.service`, decision `superseded`), and a rolled-back lock write logs none; unlocking changes no proposal; the pending count drops at once; approving a proposal the lock superseded is the existing 409 "That change is superseded." state error.
- [ ] AC6. With routine self-configuration on, `change_routine` and `cancel_routine` on a locked routine (by id or by name) are refused with exactly "Your operator has locked routine {id}, so you can't change or cancel it." (`MSG_LOCKED` in `the_one/routines/limits.py`), with approval off and with approval on; no routine field changes, no proposal row is written, and no write is counted against the per-turn limit. `schedule_routine` and the agent's other, unlocked routines are unaffected.
- [ ] AC7. The refusal is enforced inside the write transaction: with a lock set by raw SQL between `agent_change`'s resolve and its write (seams: the `zone` loader for an update with a schedule; a patched `service._resolve_routine` for a delete), approval off writes nothing and records no `applied` proposal; approval on inserts no proposal and leaves an earlier pending proposal for that routine `pending` (the rolled-back transaction undid its supersede).
- [ ] AC8. `test_write_results_never_echo_stored_text` gains a case where the locked routine has a planted name, and the refusal contains the id and not the name.
- [ ] AC9. `change_routine` called with an extra `locked=False` argument returns an error result, counts no write, changes nothing, and the routine stays locked.
- [ ] AC10. `list_my_routines` adds the line `  Locked by your operator: you can't change or cancel it.` right after a locked routine's first line and before its `  Schedule:` line (the test asserts that exact order); nothing else in its output changes.
- [ ] AC11. GleepGlorp's `routines` view emits `locked` per routine, declared in `ALLOWED["routines"]["nested"]` and in `OPERATOR_PATHS["routines"]` (`routines.detail.routines[].locked`); `tests/test_gleepglorp_views.py` passes with its key-set pin updated.
- [ ] AC12. A GleepGlorp-approved routine update applies to a locked routine and leaves it locked; operator edit, on/off switch, Run now and delete work on a locked routine.
- [ ] AC13. No tool description, tool schema or prompt layer changed: `git diff` shows none and `tests/_platform_prompt_pins.py`-based tests pass unchanged.
- [ ] AC14. `SECURITY-MODEL.md` "Routines (Mission 33)" has a bullet for the per-routine lock (operator routes only, checked inside the agent's write transaction, and the stated credential gap); `the_one/agents.md` "Routines (M33)" has a "Locked routines (sortie 28)" bullet covering the backend (column, keyword-only argument, routes, both in-transaction checks, supersede on lock, `MSG_LOCKED` id only, list line, GleepGlorp view and provenance). Leg 2 adds the UI half.
- [ ] AC15. `make test-unit` passes; `ruff check` and `ruff format --check` pass on the touched paths; the standard gate passes (Verification).

## Verification Steps
- AC1-AC5, AC12: `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_db_migration.py tests/test_routines_repository.py tests/test_routines_api.py tests/test_routines_service.py tests/test_routines_proposals.py -x --timeout 60`.
- AC6-AC10: `... tests/test_routine_tools.py tests/test_routine_tools_taint.py tests/test_routine_log_vocabulary.py -x --timeout 60`.
- AC11-AC12: `... tests/test_gleepglorp_views.py tests/test_gleepglorp_kinds.py tests/test_gleepglorp_proposals_apply.py -x --timeout 60` (find the routine-kind apply test with `grep -ln "kinds.routine\|\"routine\"" tests/test_gleepglorp*.py`).
- AC13: `git diff 0ff49102 -- the_one/routines/tools.py` shows only body changes (no description or parameter schema text), plus the platform prompt pin tests.
- AC15: `make test-unit`; `ruff check the_one/ tests/`; `ruff format --check the_one/ tests/`; then `THE_ONE_TEST_NETNS=1 make gate QUERY='Routines gain an operator lock: schema v62 agent_routines.locked, POST and PUT /api/agents/{name}/routines accept locked, agent change_routine and cancel_routine refuse a locked routine in-transaction, locking supersedes pending routine proposals, list_my_routines and the GleepGlorp routines view show the lock'`.
- New tests: report for each whether it was falsified (yes or no). Falsify at least AC6/AC7 (remove the in-transaction check by editing, see the race test fail, put it back by editing) and AC8.

## Implementation Guidance

1. **Migration v62** (`the_one/db/schema.py`). After the `if version < 61` block, add `if version < 62:` with the v59/v60 idiom: `PRAGMA table_info(agent_routines)`; if the table exists and `locked` is missing, `ALTER TABLE agent_routines ADD COLUMN locked INTEGER NOT NULL DEFAULT 0`; record version 62; commit. Set `CURRENT_VERSION = 62`. Import nothing new (`tests/test_schema_frozen_imports.py`). Raise `db/schema.py`'s ceiling in `tests/test_python_module_size.py::ALLOWANCE` by the lines added, with "sortie 28: v62 routine lock" in the comment.

2. **Model and repository** (`the_one/routines/models.py`, `the_one/routines/repository.py`).
   - `Routine.locked: bool = False`.
   - Append `locked` to `_COLS`; replace `_INSERT_COLS = _COLS.removesuffix(...)` with an explicit column string that includes `locked`; grow the INSERT's VALUES placeholders from 12 to 13 and pass the value; `_routine` reads the new last column (index 14) as `bool`.
   - Add `locked` to `_UPDATABLE`; `_encode` maps it to 0/1 like `enabled`.
   - `create(name, fields, ...)` builds `values = {defaults, **fields}` and indexes `values[...]` explicitly (repository.py ~190-240): add `"locked": False` to the defaults dict and `_encode("locked", values["locked"])` to the INSERT tuple. `service.create_routine` builds that dict by hand (service.py ~262): add `"locked": locked` there; that is the only place the keyword reaches the repository (`data` is never spread). The caps `cand = Routine(...)` needs no change.
   - `update(...)`: inside the existing `write_transaction`, after the precheck, when `fields.get("locked") is True`, first `SELECT id, action, untrusted FROM agent_routine_proposals WHERE routine_id = ? AND status = 'pending'`, then run `UPDATE agent_routine_proposals SET status = 'superseded', resolved_at = ? WHERE routine_id = ? AND status = 'pending'`. Collect the rows; **emit the log lines only after `write_transaction` exits successfully** (a rolled-back write, e.g. a name clash after the supersede, logs nothing).
   - **Log line emitter** (the repository cannot import `service`; that would be circular): move the formatter into a leaf module both can import (`proposals.py` or `limits.py`) as `log_proposal(proposal_id, agent, action, decision, flagged, routine_id)` using `logging.getLogger("the_one.routines.service")` (the existing tests capture that logger name at INFO), and make `service._log_proposal` delegate to it with its signature and name unchanged. `tests/test_routine_log_vocabulary.py` calls `service._log_proposal` and greps `service.py` for `"superseded"`; keep both true.

3. **Service** (`the_one/routines/service.py`, `the_one/routines/limits.py`).
   - `limits.py`: `MSG_LOCKED = "Your operator has locked routine {id}, so you can't change or cancel it."` (a format string; callers `.format(id=...)`).
   - `validate_locked(value)` beside `validate_enabled` (strict bool; `RoutineFieldError("locked", ...)` otherwise, worded like the `enabled` refusal).
   - `create_routine(..., locked: bool = False)` stores it; `update_routine(..., locked: bool | None = None)` puts `fields["locked"] = locked` when not None. Neither reads `data["locked"]`.
   - `agent_change`: **immediately** after `_resolve_routine` for update/delete, before `_agent_schedule` or any other await, refuse when `current.locked` (`RoutineFieldError("routine", MSG_LOCKED.format(id=current.id))`). In the approval-off branch pass `precheck=` to `update_routine` / `delete_routine` (none is passed today): a function that raises the same error when the re-read row is locked. For the approval-on branch, step 4.
   - Do NOT add the lock precheck to `approve_proposal` (it passes `precheck=_stale_precheck`): an operator approval of a non-superseded proposal still applies (DD8).
   - Race-test seam (AC7): the early check runs before the first `zone()` await, so a test that sets the lock inside the `zone` loader passed to `agent_change` (update with a schedule) is past the early check and only the in-transaction check can refuse. `zone()` is awaited in `_agent_schedule` and again in `update_routine`; locking on the first call is fine.
   - Raise `routines/service.py`'s ceiling in `ALLOWANCE` by the lines added (reason "sortie 28: routine lock"), or keep it flat by placing the helper in `limits.py`.

4. **Proposals** (`the_one/routines/proposals.py::insert_pending`). Inside its `write_transaction`, when `row.get("routine_id")` is set, before the supersede UPDATE: `SELECT locked FROM agent_routines WHERE agent_name = ? AND id = ?`; if the row exists and `locked` is 1, raise `RoutineFieldError("routine", MSG_LOCKED.format(id=row["routine_id"]))`. A missing row (deleted between resolve and insert) skips the raise; the existing flow handles a gone routine. Import from `limits.py` (already imported there). The raise rolls the transaction back.

5. **REST** (`the_one/interfaces/web/routines_api.py`). In `create_agent_routine` and `update_agent_routine`: when `"locked" in data` (not `data.get`, so `null` is a 422), validate with `validate_locked` **inside** the existing `try` (or one of its own) so its `RoutineFieldError` maps through `_routine_422` (`[{"type": "value_error", "loc": ["locked"], "msg": ...}]`), and pass `locked=` to the service only when the key is present. Do not change `flag="clear" if "prompt" in data`. `routine_view` (service) adds `"locked": routine.locked`, placed next to `enabled`.

6. **Agent list line** (`the_one/routines/tools.py`, `list_my_routines` body only). After the `Routine '{name}' (id {id}), made by {made}, {state}.` line, when `r.locked`, append `"  Locked by your operator: you can't change or cancel it."`. Do not touch any tool's `description`, parameter schema or the module docstring's contract text (you may add one docstring sentence that the lock refusal echoes the id only).

7. **GleepGlorp view** (`the_one/gleepglorp/view_agents.py::routines_view`, `the_one/gleepglorp/view_core.py`). Add `"locked": r.locked` per routine; add `locked` to `ALLOWED["routines"]["nested"]`; add `routines.detail.routines[].locked` to `OPERATOR_PATHS["routines"]`; update `tests/test_gleepglorp_views.py::test_routines_detail`'s key set.

8. **Tests** (existing files; flight.md "Technical Approach" lists them). New cases: AC1 (`tests/test_db_migration.py`), AC2/AC5 (`tests/test_routines_repository.py`), AC3/AC12 (`tests/test_routines_api.py`), AC4/AC6/AC7 (`tests/test_routines_service.py`, `tests/test_routines_proposals.py`), AC6/AC8/AC9/AC10 (`tests/test_routine_tools.py`), AC11 (`tests/test_gleepglorp_views.py`), AC12 GleepGlorp apply (the routine-kind apply test file). Build databases through `tests/_schema_template.py` (never `ensure_schema(`/`init_db(` directly, except in the allowlisted migration-replay files); API tests use `tests/_api_app.py::shared_app()`; fakes are `FakeLLM`/`StubTool`, no mock libraries.

9. **Existing pins to update** (flight.md "Existing pins leg 1 must update"): `tests/test_db_migration.py` (the literal `61` version pins that mean "current version"; `_ROUTINE_COLS` at ~5763 gains `locked`; in `test_target_columns_and_new_chat_are_dropped_and_the_rest_kept` exclude `locked` from the old/new row comparison); `tests/test_chat_search_index.py` (line 69 `CURRENT_VERSION == 61` → 62; line 104 `DELETE ... WHERE version = 61` → `version >= 61` so v61 re-runs; line 115 reads the post-migration max version, so 62); `tests/test_gleepglorp_fill_store.py:58` → 62; `tests/test_routines_api.py` ~91 the exact `set(row)` gains `locked`. Then `grep -rn "CURRENT_VERSION\|== 61\|version = 61" tests/` and fix any other current-version pin (the hits in `test_evals_baseline.py`, `test_ws_start_session.py`, `test_pty_sandbox.py`, `test_handoff_store.py` and `test_chart_spec.py` are unrelated numbers).

10. **Docs.** `SECURITY-MODEL.md` "Routines (Mission 33)" (the bullets after "The threat is persistence of injected instructions."; find it by that heading text, the file changed at `0ff49102`): one bullet, **The per-routine lock (sortie 28).** Operator-set through the REST routes only; every agent change to a locked routine is refused inside the write transaction (approval on or off); locking supersedes the routine's pending agent changes; the refusal echoes only the id; an agent with shell or file access to the data directory could still read the API credential and call the operator route (the gap stated under "Authentication"), so the lock binds the routine tools, not that. `the_one/agents.md` "Routines (M33)": the backend half of "Locked routines (sortie 28)"; also add the lock supersede as a fourth emitter of the `superseded` decision in the "Routine log lines" bullet (agents.md ~3340), and note the moved `log_proposal` leaf helper.

## Edge Cases
- **Name resolution**: an agent refers to a locked routine by name (case-insensitive): still refused, and the sentence still names the id only.
- **Pending create with the same name**: unaffected (a create targets no routine).
- **Done routine, locked**: still refused for the agent; the operator can still edit its schedule to revive it.
- **Delete through approval of an older proposal**: proposals superseded by the lock are 409 on approve; dismiss of a superseded proposal keeps its existing behaviour.
- **Re-lock**: `locked=True` on an already locked routine supersedes nothing (none pending) and logs nothing.
- **Lock with a pending proposal, then the queue**: `approve` of the superseded proposal is 409 "That change is superseded."; `dismiss` of it keeps its existing behaviour (assert whichever it is today, once).
- **Routine gone between resolve and `insert_pending`**: the lock SELECT finds no row and skips the raise.
- **Rename of the agent**: `ON UPDATE CASCADE` carries the row; no code change.
- **Retention**: `delete_done_older_than` deletes locked Done routines like any other (DD8); no change.

## Files Affected
- `the_one/db/schema.py` - v62, `CURRENT_VERSION`
- `the_one/routines/models.py` - `Routine.locked`
- `the_one/routines/repository.py` - columns, insert, encode, supersede on lock
- `the_one/routines/limits.py` - `MSG_LOCKED`
- `the_one/routines/service.py` - `validate_locked`, keyword-only `locked`, refusals, `routine_view`
- `the_one/routines/proposals.py` - in-transaction lock check in `insert_pending`
- `the_one/routines/tools.py` - list line (body only)
- `the_one/interfaces/web/routines_api.py` - POST/PUT `locked`
- `the_one/gleepglorp/view_agents.py`, `the_one/gleepglorp/view_core.py` - view field, allowlist, provenance
- `SECURITY-MODEL.md`, `the_one/agents.md` - docs
- `tests/test_python_module_size.py` - ceilings
- Tests: `tests/test_db_migration.py`, `tests/test_chat_search_index.py`, `tests/test_gleepglorp_fill_store.py`, `tests/test_routines_repository.py`, `tests/test_routines_api.py`, `tests/test_routines_service.py`, `tests/test_routines_proposals.py`, `tests/test_routine_tools.py`, `tests/test_gleepglorp_views.py`, the GleepGlorp routine-kind apply test

## Citation Audit

Checked against the working tree at `0ff49102`:
- `the_one/db/schema.py::CURRENT_VERSION` - 61; last block `if version < 61` - verified
- `the_one/routines/repository.py::_COLS` / `_INSERT_COLS` - `_INSERT_COLS = _COLS.removesuffix(", untrusted, untrusted_sources")` - verified
- `the_one/routines/repository.py::_UPDATABLE`, `_encode`, `update`, `delete` - `precheck(cur_row)` inside `write_transaction`; `delete` supersedes other pending proposals - verified
- `the_one/routines/service.py::agent_change`, `update_routine`, `delete_routine`, `routine_view` - as flight.md's Citation Audit - verified
- `the_one/routines/proposals.py::insert_pending` - supersede UPDATE inside `write_transaction` before `caps_check` - verified
- `the_one/routines/tools.py` `list_my_routines` first line format - verified
- `tests/test_routine_tools.py::test_write_results_never_echo_stored_text` at line 493 - verified
- `tests/test_db_migration.py::_ROUTINE_COLS` at line 5763 - verified
- `tests/test_chat_search_index.py` lines 69, 104, 115; `tests/test_gleepglorp_fill_store.py:58` - verified
- `SECURITY-MODEL.md` "Routines (Mission 33)" threat bullets from ~line 896 (re-read after `0ff49102`) - verified
- `the_one/gleepglorp/view_core.py` `ALLOWED["routines"]["nested"]` 146-150 (frozenset on 149) and `OPERATOR_PATHS["routines"]` 327-333 (last member `routines.detail.routines[].enabled` on 332); line 417 is the agent-provenance table, not the target - verified (leg design review)
- `AgentRoutineRepository.create(name, fields, ...)` builds `values = {defaults, **fields}`; `service.create_routine` builds the fields dict by hand (~262) - verified (leg design review)
- `tests/test_routine_log_vocabulary.py` captures logger `the_one.routines.service` and greps `service.py` for `"superseded"` - verified (leg design review)
- `tests/test_db_migration.py` `61` pins all mean "current version"; the `>= 60` deletes at ~7858 and ~7900 are historical and unchanged - verified (leg design review)

Leg design review (Developer, Sonnet): approve with changes; incorporated (log-line emitter moved to a leaf and emitted after commit; explicit create path; REST validation inside the `try`, `in` not `get`; early check before any await and the race seam; missing-row tolerance in `insert_pending`; AC3/AC5/AC10 sharpened; queue edge case; agents.md log-lines bullet). Second review skipped: precise fixes.

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
