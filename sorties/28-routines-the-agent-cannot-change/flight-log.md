# Flight Log: Routines the agent can't change

**Flight**: [Routines the agent can't change](flight.md)

## Summary
Charter agreed 2026-12-13 (operator). Mockup Option A chosen. One Architect review cycle, approve with changes, all incorporated. Approved for execution by the operator through ATC (2026-12-13); status `in-flight`. Two autonomous legs, then an operator-run HAT; nothing merges before the HAT result.

### Flight Director Notes
- Qualification: one outcome (an operator lock per routine that the agent's routine tools respect), one design cluster (what a lock covers, what the agent sees, the default, pending proposals), one flight, no new subsystem (it extends the operator-owned routine switches in `routines/service.py::agent_change`). No overlap with open sorties 12 (planning) and 25 (ready); no active mission (39 and 40 completed).
- Operator rulings, 2026-12-13: a locked routine stays visible to the agent, marked locked; a lock forbids every agent change (rename, prompt, schedule, on/off, cancel); every routine starts unlocked; locking supersedes the routine's pending agent proposals; wording "Locked" / "Disallow agent self-configuration changes".
- Mockup (Design canvas, GleepGlorp AI design system): https://claude.ai/artifact/MAJg6p6d4CVYGdVZ8wSqrg, two placements. Operator chose Option A (checkbox in the routine form, "Locked" chip on the card) and at first no HAT (operator, 2026-12-13).
- Flight Director calls: the chip is text only (no lock icon in the app's set); GleepGlorp's routines view shows the lock; GleepGlorp proposing a lock is a follow-up candidate (its tool description is platform prompt text, eval run); the agent is not told separately that a lock dropped its pending change (the list shows the lock and the proposal is gone).
- Design review cycle 1 (Architect, Opus): approve with changes. One high: `MSG_LOCKED` named the stored routine name, breaking the trusted routine tools' "echo only the id and the agent's own text" rule (SECURITY-MODEL, `test_write_results_never_echo_stored_text`); now id only. Medium: GleepGlorp view provenance tables; `App.ui.field` throws for a checkbox (use `App.ui.checkbox`'s own hint); the race test contradicted DD4 (now isolated by a raw-SQL lock, seams named); guide word budget (565/600); a list of existing version and shape pins. Low: lock as a keyword-only argument, not a `data` key; SECURITY-MODEL names the credential gap; extra tool argument is refused (TypeError), not ignored; supersede unconditional; INSERT placeholder count; wording. Suggestions taken: chip built once and toggled; one log line per superseded proposal; inline SELECT in `insert_pending`; narrow-width check; create sends `locked` only when ticked; split into a backend and a UI leg. All incorporated. Flight Director spot-checked `ui/field.js:299`, `ui/choice.js` hint and `test_chat_search_index.py:104`. Second cycle skipped: precise, non-structural fixes.
- Gate re-check: still one design cluster; two autonomous legs (backend, UI) plus the HAT. Within the soft limit; stays a sortie.
- Execution start (2026-12-13): ATC relayed the operator's go-ahead ("New sortie, keep it going until that"), then the correction that "that" is the HAT: drive the legs, review, PR and debrief, stop at the HAT, ask the operator to run it, and merge nothing before the result. CLAUDE.md gives ATC the operator's authority for prompts and merges (secrets excepted). A `hat` leg is added (revising the earlier "no HAT").
- **Renumbered 27 → 28** at execution start: the planning ran on a local `main` one commit behind origin, and sortie 27 ("Start at sign-in", PR #435) had already merged. `main` fast-forwarded to `0ff49102`; the artifacts moved from `sorties/27-routines-the-agent-cannot-change/` (removed) to this directory. The new commit touches none of the cited code except `SECURITY-MODEL.md` line numbers (re-read at leg design). The mockup artifact's title still says "Sortie 27".
- Crew file `.flightops/agent-crews/leg-execution.md` loaded: Developer Sonnet; Reviewer Sonnet for a security-sensitive diff (this one is: it changes a self-configuration control surface and a trusted tool's results), Haiku otherwise; Accessibility Reviewer Sonnet (UI leg 2).
- Branch `sortie/28-routines-the-agent-cannot-change` from `0ff49102`, in the main checkout (git strategy `branch`; no other session's worktree uses this checkout's tree; the untracked `env.sh` and `ev*ls/` are not ours and are left alone).
- ATC is not reachable through `ListAgents` from this session, so status notes go to the operator in this conversation.
- Leg 1 `routine-lock-backend` risk tier: **high** (schema migration; security-sensitive surface: a self-configuration control and a trusted tool's results). Developer design review (Sonnet) before implementation.
- Leg 1 design review (Developer, Sonnet): approve with changes, all incorporated (leg "Citation Audit" note). Flight Director calls on its two questions: the lock-supersede log lines are emitted after the transaction commits (a rolled-back write logs nothing); `locked` sits next to `enabled` in the REST row. Second review skipped: precise fixes. Leg 1 `ready`; implementation spawned (Developer, Sonnet). Host load 1.4 at spawn, no test processes running.
- Leg 2 `routine-lock-ui` designed while leg 1 runs (status `planning` until leg 1 lands and its citations are re-checked). Risk tier: **low** (additive, single surface, within the form and tile patterns; no schema, no security surface, no Python); no per-leg design review. The flight-end Reviewer and the Accessibility Reviewer cover it.
- Leg 1 `[LAND:leg]` received. Flight Director spot-check: `git diff` of `routines/tools.py` is the two list-body lines only (no description or schema); `MSG_LOCKED` names the id only; no file under `static/` touched; leg status `landed`. Leg 2's cited files are untouched by leg 1 (only `the_one/agents.md` is shared, and leg 2 appends to leg 1's bullet), so its Citation Audit stands. Leg 2 `ready`; implementation spawned (Developer, Sonnet).
- Leg 2 `[LAND:leg]` received (gate rc=0, no FULL line). All autonomous legs landed. Flight review (Phase 2d): Reviewer on **Sonnet** (security-sensitive tier: the diff changes a self-configuration control surface and a trusted tool's results) and Accessibility Reviewer (Sonnet, UI change), spawned in parallel over the uncommitted diff against `0ff49102`.
- Accessibility Reviewer (Sonnet): `[HANDOFF:confirmed]`, no blocking or non-blocking issues (static review: native labelled checkbox with its hint in `aria-describedby`; tab order Repeat → checkbox → Save/Cancel; the chip is text, read after "Made by the agent", removed from the accessibility tree when `hidden`; no new colours). One advisory, not taken: the chip is not in a control's accessible description, the same as the existing "Made by the agent" chip; consistent with the established pattern.
- Reviewer (Sonnet): `[HANDOFF:confirmed]`, no blocking or non-blocking findings (security focus held: `tools.py` body-only, `MSG_LOCKED` id only, `locked` keyword-only from the operator routes, the refusal in-transaction on both paths, guarded migration, no crypto; 914 targeted tests and the static guards pass; no redundant tests; both gate queries name what the diffs touch). One review cycle; no fix pass.
- Legs 1 and 2 marked `completed`. Commit spawned (Developer, Sonnet): one commit, `sortie/28: ...`, code plus the sortie artifacts.
- Committed `28c08f78`; pushed; draft PR #436 (leg checklist, `hat` unchecked, "do not merge before the operator's result").
- Flight debrief run on the branch before the HAT, at the operator's instruction via ATC. Test metrics reused from the two standard gates (only sortie Markdown changed after the leg 2 gate). Developer and Architect interviews (Sonnet, per the crew file); human interview skipped (log comprehensive, HAT pending). Squawks 0505 (netns skip count) and 0506 (falsify the lock guard tests) logged, open, routine. The flight stays `in-flight`; it is marked `completed` only after the HAT passes. Maintenance check: Mission 40 completed after the last maintenance report, so no recommendation.
- Leg 3 `hat` designed (`ready`): an operator-run session on a scratch instance (port 8490, `~/the-one-s28-hat/data`), seeded with a scripted mock provider that calls `list_my_routines`, `change_routine` and `cancel_routine` on "Daily digest".

---

## Leg Progress

### Leg 1: routine-lock-backend
- **Status**: landed (not committed). **Started** 2026-12-13, **completed** 2026-12-13.
- **Changes Made**: schema v62 (`agent_routines.locked`, guarded ALTER; `CURRENT_VERSION` 62); `Routine.locked`; repository (`_COLS`, explicit `_INSERT_COLS`, 13 placeholders, `_UPDATABLE`, `_encode`, create default, update supersedes the routine's pending proposals on `locked=True` and logs after commit); `limits.py` gains `MSG_LOCKED` and the leaf `log_proposal` (`service._log_proposal` delegates); service (`validate_locked`, keyword-only `locked` on `create_routine`/`update_routine`, never from `data`; `routine_view.locked`; early refusal in `agent_change` right after `_resolve_routine`; `precheck=_refuse_locked` on the approval-off update/delete); `proposals.insert_pending` in-transaction lock check (missing row skips); REST POST/PUT validate `locked` inside the existing `try` (`"locked" in data`); `list_my_routines` lock line (body only); GleepGlorp routines view field plus `ALLOWED` and `OPERATOR_PATHS`; `SECURITY-MODEL.md` bullet; `the_one/agents.md` "Locked routines (sortie 28)" bullet and the log-lines bullet; ceilings raised (`db/schema.py` 3492, `routines/service.py` 824). No tool description, schema or prompt layer changed (`git diff` of `tools.py` is two body lines).
- **Pins updated**: `test_db_migration.py` (all `61` current-version pins to 62, `_ROUTINE_COLS` gains `locked`, v49 row comparison pops `locked`, the v45-to-46 test drops `locked` before replay so column order holds), `test_chat_search_index.py` (69, 104 to `>= 61`, 115), `test_gleepglorp_fill_store.py:58`, `test_routines_api.py` row set, `test_gleepglorp_views.py` key set.
- **Verification**: `make test-unit` 14144 passed, 12 skipped, after fixing two failures of my own making (a one-line-per-entry comment rule in `test_python_module_size.py`, and a foreign-key error in my gone-routine test); ruff check and format clean. Gate (`THE_ONE_TEST_NETNS=1`, Chromium, 3 capped lanes, all rc=0; its unit tier 14141 passed, 17 skipped):
  - Query: `Routines gain an operator lock: schema v62 agent_routines.locked, POST and PUT /api/agents/{name}/routines accept locked, agent change_routine and cancel_routine refuse a locked routine in-transaction, locking supersedes pending routine proposals, list_my_routines and the GleepGlorp routines view show the lock`
  - `standard gate: capped: 100 item(s) of at most 100 (floor 11, edited 0, change 59, in-file 0, query 30, score 0)`
  - `standard gate: left out: change 898 of 957, in-file 2,146 of 2,146, area floor 13 of 13 not reached`
  - No FULL-change line was printed (no harness or dependency edits); a per-test-store staleness warning only.
- **Falsification** (new tests): the in-transaction race tests (`test_race_update_refused_in_the_transaction_approval_off/on`, `test_race_delete_refused_in_the_transaction[False/True]`) and `test_insert_pending_refuses_a_locked_routine_and_rolls_back`: yes (precheck and `insert_pending` check removed by editing, all five failed, restored). AC6 tests (`test_agent_change_refuses_a_locked_routine[False]`, `test_a_locked_routine_refuses_change_and_cancel[False]`) and the AC8 case in `test_write_results_never_echo_stored_text`: yes (early check and precheck disabled, all three failed, restored). Not falsified: the REST tests, `TestSchemaV62`, supersede-on-lock, `test_change_routine_has_no_locked_argument`, the list-line test, the GleepGlorp view and apply tests, the keyword-only test.
- **Decisions**: `log_proposal` lives in `limits.py` (stdlib leaf, already imported by the repository). The early refusal alone would not be enough for approval-on races, which is why `insert_pending` re-checks.
- **Deviations / anomalies**: none to the design. `ruff format` reformatted a few of my new test and route lines.

### Leg 2: routine-lock-ui
- **Status**: landed (not committed). **Started** 2026-12-13, **completed** 2026-12-13.
- **Changes Made**: `routines-form-model.js` (`locked` in `defaultState` and `bodyToFormState`; create sends `locked: true` only when ticked; edit sends `locked` only when it differs from `initial`); `routines-form.js` (`App.ui.checkbox` `routine-form-locked` after Repeat, `onChange` sets `fs.locked` and calls `refreshSave`); `routines-tab.js` (`v.lockedEl` chip built once after `routine-origin`, `hidden` toggled in `paint`); guide bullets in `routines.md` and `self-configuration.md`; `docs/ui-testid-registry.md` rows; `the_one/agents.md` (Locked routines bullet, Fields list, Routines tab list). Test seeder `seed_agent_routine` gained `locked`. No new CSS, no Python change, no prompt text.
- **Tests added**: `test_flow_agent_routines.py` (chip shown and hidden, order after the origin chip, Done keeps it, menu unchanged; chip built once across a repaint; narrow 624 px no overflow) and `test_flow_agent_routines_form.py` (label, hint, `aria-describedby`, position, Space toggles; create body; edit Save gating and `{locked}` body, lock and unlock with the chip following; flagged lock-only Save sends `prompt` and `locked`). `initial` key-list pin updated to include `locked`.
- **Verification**: new browser tests 10 passed in the first run; static guards, inventory, ownership, size and guide tests 514 passed; ruff clean. Gate (`THE_ONE_TEST_NETNS=1`, Chromium) rc=0.
  - Query: `The routine form gains a "Disallow agent self-configuration changes" checkbox (routine-form-locked) that locks or unlocks a routine on Save, and the Routines tab card shows a Locked chip (routine-locked); Save gating in edit mode, the create body, the card title row at a narrow window`
  - `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 1, change 43, in-file 0, query 30, score 0)`
  - `standard gate: left out: change 915 of 958, in-file 3,303 of 3,303`
  - No FULL-change line printed; a per-test-store staleness warning only.
- **Falsification**: Save gating and edit body (removed the `body.locked` line: create, edit-gating and flagged tests failed; yes), chip (removed `v.lockedEl.hidden`: the shown-only-when-locked test failed; yes). Not falsified: the label/hint/position test, the build-once test (passes with or without the hidden toggle by design), the narrow-overflow test.
- **Deviations / anomalies**: the build-once test repaints through the enable switch, since the poll runs only while a run is going. A registry row was first inserted at the wrong line and moved by editing.

---

## Decisions

---

## Deviations

---

## Anomalies

---

## Session Notes
