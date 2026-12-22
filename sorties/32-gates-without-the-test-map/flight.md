# Sortie: Gates without the test map

**Status**: completed

## Charter

### Outcome
`make gate` chooses its browser tests without a test map, so there is nothing to rebuild after a mission.

### Why Now
Each map rebuild loads the host for about an hour, and there are two (`make test-map` and `make test-map-per-test`): the pair run after the v1.6.0 release on 2026-12-21 took close to two hours before the operator stopped the second. Since sortie 31, doodlebug already ranks the gate's picks. Operator decision, 2026-12-21: "lets stop using the test map", then the scope "Sortie: doodlebug picks" (the gate picks the floor, then the change's own edited tests, then doodlebug's ranking; the floor is kept).

### Success Criteria
- [x] **The gate picks without the map.** `make gate` picks the floor, then the change's own edited tests, then doodlebug's ranking, up to 100. It reads no map and no per-test store. If doodlebug is missing, it still runs (floor and edited tests) and says which picker it used.
- [x] **The map is retired.** `make test-map`, `make test-map-per-test` and the map's record and store code are gone. No code under `scripts/` or `tests/` reads `.git/the-one-test-map/`.
- [x] **The fallback still works.** The floor-only fallback runs when selection fails, as it does today.
- [x] **The docs match.** *(One small gap found at the debrief: squawk 0538.)* CLAUDE.md and `the_one/agents.md` no longer describe the map or its rebuild rule, and test history still records each run's failures.

### Constraints
- The 100-test cap stays.
- doodlebug itself is not changed.
- Nothing under `the_one/` changes, except documentation in `the_one/agents.md`.
- `make gate-release` is unchanged.
- The gate keeps its `capped:` and `left out:` lines and its doodlebug records.
- The map files already on disk (`.git/the-one-test-map/`) are left alone; after landing, deleting them is the operator's call.

---

## Pre-Flight

### Objective
Give the standard gate a selection that needs no test map: for a browser-relevant change, the floor when the change touches the app or the harness, then the change's own edited browser tests, then doodlebug's ranking for the query, up to 100 items, and nothing else. The gate's selection moves into a new package, `scripts/gate/`. Then retire the map: its recorder, store, selector, per-test store, the tuning tools that measured the map-based rule, the catch/flake classifier and scores, the two `make` targets (left as stubs) and their docs. Failure recording keeps working, and tests prove it.

### Open Questions
- [x] When does the floor run? → only when the change touches the app or the harness (operator, 2026-12-21; DD2)
- [x] When does the ranked step run? → only for a browser-relevant change with a query (operator, 2026-12-21, after design review: "Browser-relevant only"; DD3)
- [x] What fills the slots when there is no query or no doodlebug? → nothing; floor plus edited only, and the gate says so (operator, 2026-12-21; DD5)
- [x] What does test history keep? → recording only: failures, fixes, `report` without scores (operator, 2026-12-21; DD7)
- [x] The tuning tools (`survey`, `replay`, `backtest`, `tuning`, `causes`, `cases`) → removed with the map; they measure only the map-based rule (operator did not object, 2026-12-21; DD8)
- [x] Do the map-free path picks survive (CSS to the contracts and layout lanes, `index.html` to routing, the importer and reference picks)? → no; the operator's rule is floor, edited, ranked, and doodlebug's ranking stands in for them (Flight Director, design review; DD4)
- [x] What does a harness change do, now that nothing is FULL? → the same as any change: it fires the floor (DD2) and, for engine harness paths, both engines (DD6) (Flight Director)
- [x] Where does the gate's code live? → all of it in `scripts/gate/`, including the cap stage and the picker (Flight Director, design review; DD10)
- [x] Does a recorder-only change (`scripts/test_history/**`) select browser tests? → yes: it stays harness, because the gate imports `catalog` and the recorder runs on every browser run (Flight Director, design review cycle 2; DD10)
- [x] Which full browser run closes the sortie? → `make test-browser` (every lane, Chromium), not `make gate-release`, which stays a pre-release gate (Flight Director, design review; DD11)

### Design Decisions

**DD1. One selection rule, in this order: floor, edited, ranked. No change step, no in-file step, no score step, no FULL.**
- **floor**: every area entry and every security entry (`tests/browser/_floor.py` `AREAS`, `SECURITY`) when DD2's trigger fires. 27 items under Chromium, 38 under both engines (`floor.floor_ids`, 27 functions in 22 files; `tests/test_floor_set.py` guards at most 40).
- **edited**: the functions a changed `tests/browser/test_*.py` edits (today's `cap.edited_functions`: AST spans against the diff's new-side hunks; a new file gives every function), up to `EDITED_MAX` (20). The changed paths come straight from the diff. Today's two gates on this step go: `if sel.files` (`cap.py:577`) and the FULL skip in `cap_rule._edited_picks`.
- **ranked**: when DD3's trigger fires and doodlebug answers, files in doodlebug's order under the per-file quota sequence of today's `cap_quota` (8, 6, 4, 3, 2, 2, then 1; halved under both engines), reimplemented in `scripts/gate/` (DD10), until the cap of 100 is full **or doodlebug's list ends**; files doodlebug did not rank are not visited. No reserve and no 40-item ceiling: the step fills what the floor and edited steps leave. Inside a file: doodlebug's passage function first, then the others by recorded duration (`cap._fkey` without its score term: the seconds of the function's items, then id; `durations.json` survives, DD7; with no file every test is 1.0 s and the order is by id).
- **Removed from the rule**: the `change` step (per-test hits, breadths, `step2_order`), the `in-file` step, the `score` step, `reached`, `all_areas`, `Inputs.triggered`, and the legacy rule kept for the survey.
- Rationale: the operator's rule; every removed step reads the map or the scores.
- Trade-off: a triggered gate with a query now runs about 100 items every time, so 100 is the usual size, not only a ceiling (Mission 41's gates already filled it). Leg 1's log records its gate's wall time against a recent Mission 41 gate.

**DD2. The floor trigger is a path predicate over the diff: `floor_trigger(path)`.** True when the path matches:
- `the_one/**`, except `the_one/agents.md` and `the_one/**/README.md`. Static CSS, HTML, fonts, brand assets, `embeddings/data`, `model_catalog.json` and the app guide (`the_one/gleepglorp/guide/*.md`, data the app serves) all count as app.
- the harness (DD10's final `HARNESS`), which includes `tests/browser/conftest.py`, `tests/browser/_floor.py`, `scripts/run-tests.sh`, `Makefile` and `doodlebug.toml`;
- the engine harness (`ENGINE_HARNESS`);
- `pyproject.toml` and `uv.lock`.
- `evals/**`, tests, docs, missions, squawks, sorties and `.doodlebug/` records do not fire it.
- **When the change cannot be computed** (no `main` or `origin/main`, a bad range; today's FULL kind `change`): fail safe: floor, both engines, and the ranked step if a query is given. The gate's last line names the reason.
- `rules.RULES`, `rules.match` and the action table (`smoke`, `lanes`, `importers`, `refs`, `self`, `js-users`, `py-users`, `usage`) go; what is kept is the glob matcher, `HARNESS`, `ENGINE_HARNESS`, `engine_harness_match` and the new predicates.

**DD3. The ranked trigger: a browser-relevant change with a query.** `browser_relevant(path)` is true when `floor_trigger(path)` is, or the path matches `tests/browser/**`, `tests/_*.py`, `tests/conftest.py` or `tests/fixtures/**`. The ranked step runs when any changed path is browser-relevant and `QUERY` is not empty. A change of only docs, missions, squawks, `.doodlebug/`, `evals/` or unit tests (`tests/test_*.py`) selects no browser test, as today. (Operator, 2026-12-21.) When no changed path is browser-relevant and the change could be computed, the selection stops before `catalog.sync` (a pytest collect): it is empty anyway, and a docs-only gate stays fast.

**DD4. Map-free path picks are not kept (recorded trade-off).** Today's rule table also picks by path without the map: the CSS rules give the `contracts-*` and `layout` lanes, `index.html` gives `routing` and `layout`, embeddings data gives `knowledge`, the model catalog gives `providers`, `widget-frame.js` gives the widget lanes, and `importers`, `refs`, `fixture-refs` and `script-refs` give the files that import or name a changed helper. These go: the operator's rule is floor, edited, ranked, and a query that names the change lets doodlebug find those files. `shell_lanes` stays only as the guard the `run-tests.sh` tests use (DD10). CLAUDE.md's "a lane-definition-only edit of `scripts/run-tests.sh` is not a FULL change" goes with FULL. Also lost: `script-refs` (browser tests that name a `scripts/*.py`, such as `scripts/webkitgtk_probe.py`); a change to such a script alone is neither floor-triggering nor browser-relevant, so the ranked step does not run for it and the release gate is its browser check.

**DD5. No query, or no doodlebug: floor and edited only.** When `QUERY` is empty, `dbug` is not installed, or doodlebug errors or times out, the ranked step adds nothing; the gate still runs and passes on what it ran. Today's `picker:` line becomes a `ranked:` line, one of exactly (wording settled at leg 1's design review; leg 1 AC6 is authoritative):
- `ranked: doodlebug <version> (<mode>), <K> files ranked, <W> without vectors` (it ran; `<mode>` is doodlebug's `query.mode`, e.g. `fused`)
- `ranked: none (no query)`
- `ranked: none (no browser-relevant change)`
- `ranked: none (doodlebug not installed)` (the picker's `dbug not found`)
- `ranked: none (doodlebug failed: <reason>)` (the picker's `exit N` or `timed out after Ns`)

A selection with no items runs the unit tier only and prints `standard gate: no browser tests selected (<why>)`, as it does today.

**DD6. Engines stay a path rule.** The path-only engines pass (`select._engines`, `BOTH_ENGINES`) moves to `scripts/gate/`: Chromium by default; both engines when an engine harness path or a dependency file changes, or when the change cannot be computed (DD2).

**DD7. Test history records; it no longer scores.**
- **Resolutions**: `record.resolve_passes` keeps writing a resolution when a pass closes a failure. Its `class` is `"authoring"` when the git-only `classify.is_authoring` says so, otherwise `"unknown"`; `tests_changed` (git-only) stays; `exercised_changed` is written as an empty list. The store schema keeps both fields, so old records read unchanged (`episodes.Episode.cls` reads `resolution["class"]`).
- **`classify.py` is cut**, not deleted: it keeps the id helpers (`base_of`, `file_of`, `function_name`, used by aliases, catalog, report and the cap stage), `is_authoring` and `tests_changed`. `Usage` and the catch/flake/test-fix rules go, with `common.usage_for`.
- **`report`** keeps: runs (as today, a total only), open, fullruns (`_full_runs` with the git-only `first_def_times`), failures per test (a new column: the count of the function's episodes, open ones included; not `changes`, which counts only class `"change"` and would read 0 for new records), and the last failure (time, commit, fix). It keeps `collect_items`, `collect_universe` and `catalog_universe` (`catalog.COLLECT = report.collect_items`). It drops: score, catch, flake, fix, churn, the deletion-candidates section and the "nonzero score / with a catch / deletion candidates" totals. (Without new catches every test would drift into the deletion list, which would mislead.)
- **Removed**: `freshness.py` (its `alias_index` moves to `catalog_cli.py`, its only remaining user; `default_base` is not needed by the new gate), `code_match.py`, `squawks.py` and the `import-squawks` command (they fed flake scores only), the `seed-durations` command and `record.seed_durations`. `catalog_cli.py` drops its freshness lines and its `report.build` call in `catalog show`, or calls the cut `report`.
- **`durations.json` stays**: `record.update_durations` refreshes it on every recorded run.
- `record.py`'s `node_id` (from `scripts.test_map.baseline`) and `classname_parts` (from `build`) move into `scripts/test_history/` (DD10).
- **Recording tests** (`history_py` swallows errors, `run-tests.sh:508-513`, so a broken import would stop recording silently): (1) a subprocess test that imports every kept `scripts.test_history` module; (2) a subprocess test in the `--parallel` call shape (`fingerprint --run-out`, then `record --dir --rc lane=rc`) that records a failure, then a passing run that writes a resolution (asserting its `class` is `"unknown"`), with a catalog file present. Its setup: the subprocess unsets the `THE_ONE_TEST_HISTORY=0` that `_clean_env` sets and points `THE_ONE_TEST_HISTORY_DIR` at a temp store; its temp repo commits the test function before the failing run (`is_authoring` is true for a function never committed, which would make the class `"authoring"`).

**DD8. The tuning tools go with the map.** `scripts/test_map/backtest.py`, `backtest_cases.json`, `causes.py`, `tuning.py`, `imports.py`; `scripts/test_history/survey.py`, `survey_render.py`, `survey_displace.py`, `replay.py`, `replay_render.py`, `cases.py`; the `survey`, `replay` and `cases` commands and their tests. The pin in `tests/test_test_history_catalog.py:605` (`{"catalog", "report", "replay", "survey"}` named in agents.md) becomes `{"catalog", "report"}`. The dev dependencies only the map uses (`coverage`, `tree-sitter`, `tree-sitter-javascript`; `pyproject.toml:186`) are removed and `uv.lock` updated, after a grep shows nothing else imports them; the PR says other venvs keep them until `uv sync --all-extras --frozen`.

**DD9. The floor fallback is unchanged in behavior, and isolated as today.** `python -m scripts.gate floor` writes the floor alone, both engines, one case each, needing no history and no catalog (M40 F3 DD12). Both of today's guards move to the floor's test file (`tests/test_test_map_per_test_resolve.py:353`, the package top level; `:369-370`, `floor` and `testfiles`), widened to the new package: `scripts/gate/__init__.py`, the top level of `scripts/gate/__main__.py`, `floor`, `testfiles`, `diff` and `rules` import neither `scripts.test_history` nor the gate's rule module. `__main__`'s `select` imports the rule lazily (as `_select_capped` does today). This also keeps the browser conftest (`_floor.py` imports `testfiles`) from loading the rule in every browser session.

**DD10. Everything the gate runs lives in `scripts/gate/`; `scripts/test_map/` is deleted.**
- `scripts/gate/` holds: the entry point (`__main__`: `select` and `floor`), the new rule as **new modules written in leg 1** (copying from today's cap stage only what DD1 keeps: `edited_functions` and `_test_spans`, `split_children`, the quota sequence, `Pick` and `Capped`, `capped_text`; today's `cap`, `cap_rule`, `cap_quota` and `cap_render` cannot be imported without loading 17 `scripts.test_map` modules, and `Ledger` is tied to the scored order and visits unranked files), `picker.py` (moved in leg 2; leg 1 imports it where it is, it imports only `cap_types`), and the helpers `testfiles.py`, `floor.py`, `diff.py` (without `Shift`), `rules.py` (cut, DD2), the engines pass (DD6) and `shell_lanes.py` (three `run-tests.sh` tests import it), all moved in leg 2. Leg 2 deletes every `scripts/test_history/cap*.py`.
- `scripts/test_history/` keeps everything DD7 and DD8 do not remove (the recorder, `store`, `catalog`, `catalog_cli`, `__main__`, `aliases`, `renames`, `bodies`, `describe`, `episodes`, `changes`, `reflog`, `lanes`, `common`, `matching`, the cut `classify` and `report`). The gate imports `catalog` and the durations reader from it.
- **Final `HARNESS`** (after leg 2): today's list minus `scripts/test_map/**`, `tests/browser/_test_map_recording.py` and `_test_map_coverage.rc`; plus `scripts/gate/**` and `tests/browser/_floor.py`. `scripts/test_history/**` **stays**: the gate imports `catalog` and the durations reader, and `run-tests.sh` runs the recorder on every browser run (today's `test_a_change_to_a_module_the_gate_imports_is_harness` keeps holding). `OFFLINE_TOOLS` stays as that entry's exclude, cut to `catalog_cli.py` and `__main__.py`. So a recorder-only change fires the floor and, with a query, the ranked step. **In leg 1** the old `rules.HARNESS` still serves the old selector; the new predicates read an interim list in `scripts/gate/` (today's plus `scripts/gate/**` and `tests/browser/_floor.py`), and leg 2 makes it the only one.
- `tests/browser/_test_map_recording.py`: `server_command` and its unit-test pin (`tests/test_test_map.py:34`) move to `_app_spawn.py` and its tests. Everything else goes: `configure`, `on_test_start`, `finish` (conftest :126, :146, :150), `wrap_server` (`_app_spawn.py:188`), `note_killed` (`_app_spawn.py:276`, `_app_pool.py:194`, and the monkeypatch of it in the dying-list test at `tests/test_browser_app_pool.py:352`), `RAW_ENV` (`_app_pool.py:66`, the pool-off test at `tests/test_browser_app_pool.py:408` and the imports at :22 and :24). `_test_map_coverage.rc` goes; `THE_ONE_TEST_MAP_RAW` goes from `run-tests.sh` (:135, :140, `history_on`, `dbug_on`) and from the tests that set it (`test_run_tests_lanes.py:875`, `test_run_tests_doodlebug.py:86, :307`).
- `spawners.py` goes (its only consumer is the per-test recorder; `tests/test_browser_app_pool.py:474-498` go with it).
- `tests/browser/_floor.py` and `tests/test_floor_set.py` import `testfiles` from `scripts.gate`.
- `tests/test_python_module_size.py::_harness_sizes` adds `scripts/gate/` **in leg 1** (so the new modules are held to 800 lines from the start); in leg 2 it drops `scripts/test_map/` and `_test_map_recording.py`, and its assertion names a `scripts/gate/` file and the new minimum count.
- `run-tests.sh`'s non-capped `--select` path (the FULL-line selection format, `parse_selection`, `selected-smoke`, `RUN_TESTS_SELECT_FILE` if only it uses it) is produced only by the old `select` and goes.
- `make test-map` and `make test-map-per-test` stay as stubs that print `test-map is retired (sortie 32)` and exit 2, as `gate-full` did in sortie 31: crew habits still call them. (Charter 2's "gone" is met: they record nothing.)
- The entry point keeps `--range A..B` (`GATE_SELECT_ARGS`), `--query`, `--cap`, `--output`, `--json`, `--explain`; the replay seams `--source-only` and `--only` go.
- Rationale: a package named `test_map` with no map, or a gate living in `test_history`, misleads every later reader; the cap stage is mostly rewritten anyway, so the move costs little history.

**DD11. Verification.** Each leg ends on `make gate` with a `QUERY`, run by a Developer. At the end of leg 2 a Developer runs `THE_ONE_TEST_NETNS=1 TEST_TIMEOUT=3600 make test-browser PYTHON=.venv/bin/python` (every lane, Chromium; it writes a doodlebug record to the worktree's `.doodlebug/results/`, committed with the leg, and a history run record to the shared store in the git common dir), because leg 2 edits the browser conftest, `_app_spawn.py` and `_app_pool.py`, which every browser test goes through; the conftest is an engine-harness path, so leg 2's standard gate already runs its floor in both engines. `make gate-release` stays a pre-release gate (squawk 0259). No HAT: no user-facing surface; the gate's new lines are given verbatim in DD5 and DD12 and appear in the PR.

**DD12. The gate's output.** (Exact wording settled at leg 1's design review; leg 1 AC1, AC6, AC12 and step 5 are authoritative where they differ from the sketches below.)
- `capped:` keeps its shape with per-step counts: `capped: N item(s) of at most 100 (floor F, edited E, ranked R)`; the `engines:` and `query:` lines stay separate, as today.
- `left out:` now means what the steps could have taken and did not: edited functions over `EDITED_MAX`, and ranked files doodlebug listed that the cap did not reach.
- The step name is `ranked` (today `query`, reason prefix `query:`); each pick's reason reads `floor:<kind>:<name>`, `edited:<file>` or `ranked:<rank>`.
- The capped file's `# candidates:` line carries `floor=`, `edited=`, `ranked=`. `record._candidates` keeps only `_CANDIDATE_KEYS` (`record.py:134`, today `("change", "in-file", "edited")`), so leg 1 changes that tuple to `("floor", "edited", "ranked")` (old records keep their old keys) and adds a test.
- **Python prints the gate's selection lines** (`capped:`, `left out:`, `ranked:`, `engines:` and any warnings), as one text block in the JSON (`lines`). `standard_gate.sh` prints that block and reads only `count`, `engines` and, on the failure path, `error`. Every other key it reads today (`full`, `full_kind`, `step2*`, `fallback_*`, `added`, `reserve`, `left_out`, `warnings`, `cap`, `query`, `selection.engines_reason`, `picker`) goes from the shell, and `standard_gate.sh` drops its FULL branches. The JSON may keep structured fields for tests, but the shell does not parse them.
- The last line: `standard gate: ran N browser test item(s) (floor F, edited E, ranked R); nothing more to run`. The selector-failure path is unchanged: floor alone, both engines, non-zero exit.
- The doodlebug record still carries `THE_ONE_GATE_KIND=standard`, the cap and the query.

### Citation Audit

Verified against the working tree at `b1ade43c` (2026-12-21) by the Flight Director; rows marked (A) were re-read by the Architect at design review.

| Citation | Status |
|---|---|
| `scripts/test_history/cap.py:577` — `if sel.files:` gates the edited step | verified (A) |
| `scripts/test_history/cap_rule.py:145` — `_edited_picks` returns early `if inp.by_score` | verified (A) |
| `scripts/test_history/record.py:21` — module-level `from scripts.test_map.baseline import node_id` | verified (A) |
| `scripts/test_history/classify.py:27-28` — module-level imports of `per_test` and `store.read_map` | verified (A) |
| `tests/browser/_app_spawn.py:188` — `recording.wrap_server(recording.server_command(port), env)` | verified (A) |
| `tests/browser/_floor.py:20` — `from scripts.test_map import testfiles` | verified (A) |
| `tests/browser/_app_pool.py:66` — `if env.get(recording.RAW_ENV):` | verified (A) |
| `tests/test_python_module_size.py:103` — asserts `scripts/test_map/select.py` in the harness sizes and `len >= 8` | verified (A) |
| `scripts/test_map/rules.py` — `("smoke",)` is the floor-trigger action (:11); `HARNESS` lists `scripts/test_map/**` and `scripts/test_history/**` (:103, :106) | verified (A) |
| `scripts/run-tests.sh:508-513` — `history_py` runs the recorder with `>&2 || true` | verified (A) |
| `scripts/standard_gate.sh:43, :98` — the gate calls `scripts.test_map select`; the fallback `scripts.test_map floor` | verified (A) |
| `scripts/test_map/select.py::_load_map` — runs before the rules, so a missing map reads every change as FULL `map` | verified (A) |
| `scripts/test_map/floor.py::floor_ids` — 27 functions in 22 files | verified (A) |
| `pyproject.toml:186` — `coverage`, `tree-sitter`, `tree-sitter-javascript` in `dev` | verified (A) |
| `scripts/test_history/cap.py::_fkey` — `(-score, seconds of floor_items one per engine, id)` | verified (A) |
| `scripts/test_history/record.py::update_durations` — refreshes `durations.json` on every recorded run | verified (A) |
| `scripts/test_history/episodes.py::Episode.cls` — reads `resolution["class"]` | verified (A) |
| `scripts/test_history/cap_quota.py::Ledger` — the per-file quota 8, 6, 4, 3, 2, 2, then 1, halved under both engines; unranked files visited last in path order | verified (survey, A) |
| `tests/test_test_history_catalog.py:605` — pins `{"catalog","report","replay","survey"}` as commands named in agents.md | verified (A) |
| `tests/test_test_map_per_test_resolve.py:370` — the guard that the floor modules never import `scripts.test_history` | verified (A) |

### Prerequisites
- [x] doodlebug installed with an index that serves the worktree: `dbug status --repo /home/cprch/projects/the-one-sortie-32 --config doodlebug.toml` reads doodlebug 0.5.0, 267 tests in scope, all with keyword entries and vectors, model usable (Flight Director, 2026-12-21). **Each leg's Developer re-checks `dbug --version` and `dbug status` before its gate**: both legs' gates rank. If vectors are missing, the Developer reports it and does not run `dbug index` (it loads half the cores); the Flight Director asks the operator.
- [ ] **The worktree has no `.venv`.** Leg 1's Developer creates one with `uv sync --all-extras --frozen` in the worktree before any test, and every command passes `PYTHON=.venv/bin/python` (or uses `.venv/bin/python`) from the worktree. The main checkout's venv is in use by another session and is never synced from here; after DD8's lock change, only the worktree's venv is resynced.
- [x] No active mission or open sortie depends on the map (sortie 25's `ready` status is stale; its work was carried into Mission 40).
- [ ] Each leg's Developer reads `uptime` and `ps` before its gate and before `make test-browser`: no other test run on the host (the main checkout is shared with another session).

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete — every code-asserting design decision verified
- [ ] Prerequisites verified (per leg, at implementation)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
**Leg 1 is additive.** It builds `scripts/gate/` as new modules: the entry point, the new rule (new code, copying from today's cap stage only the pieces DD10 names; it imports none of `cap`, `cap_rule`, `cap_quota` or `cap_render`), the predicates (DD2, DD3), the engines pass (DD6) and the output (DD12). The new modules import `testfiles`, `floor`, `diff` and `rules` from `scripts.test_map` where they are, and `picker`, `catalog` and the durations reader from `scripts.test_history`. `standard_gate.sh` switches to `python -m scripts.gate`. The old `select`, `cap*`, survey and replay stay untouched and green, so leg 1's unit tier passes without deleting anything.

**Leg 2 moves and deletes**, with no shims: `picker` and the helpers move into `scripts/gate/`, every `scripts/test_history/cap*.py` is deleted (and imports are fixed, monkeypatches included: a star-import shim is a separate module object, so a patch on it never reaches the moved module); then the map, the old rule, the tools, the classifier and scores, and the recorder hooks are deleted, and the docs rewritten. Leg 2 runs as two Developer passes: (A) code moves, deletions and tests, ending on `make test-unit`; (B) docs and the `rg` check. The gate and `make test-browser` close it.

### Checkpoints
- [ ] Leg 1: a unit test runs the new selection with the map store's paths replaced by a function that raises, and gets floor, edited and ranked picks; an AST guard shows `scripts/gate/*` imports none of `scripts.test_map.store`, `.per_test`, `.usage`, `.select`, `.per_test_resolve` or `.build` directly (fully qualified names: a bare `store` would collide with `scripts.test_history.store`; `catalog` and `record` still load the map stack transitively in leg 1, which leg 2 ends); `make gate QUERY=...` on leg 1's change prints the three steps' counts.
- [ ] Leg 1: unit tests for each `ranked: none` case, the no-browser-relevant case, the fail-safe when the change cannot be computed, and the floor trigger on app, harness and non-app paths.
- [ ] Leg 2: `scripts/test_map/` gone; `rg -n 'test_map|test-map|per-test.json|map.json|TEST_MAP_RAW' scripts tests Makefile CLAUDE.md README.md pyproject.toml the_one/agents.md .flightops` returns only the stubs and historical notes the leg lists.
- [ ] Leg 2: leg 1's raising-store test and AST guard are replaced by a subprocess `sys.modules` check: importing the gate's rule module, `scripts.test_history.catalog` and `scripts.test_history.record` loads no `scripts.test_map*` module (none exists by then; the check guards against a revival).
- [ ] Leg 2: the two recording tests pass; `make gate` and `make test-browser` (DD11's settings) pass.

### Adaptation Criteria
- If leg 2 pass A is too large for one Developer context, split it into more passes inside the leg, not into more legs.
- If a `report` column DD7 keeps cannot be computed without the map, drop it and name it in the log; if `report` would lose more than DD7 lists, stop and ask the operator.
- If doodlebug's ranked step routinely spends most of the 100 on one area's files, record it in the log; tuning the quota is later work, not this sortie.

### Legs
- [ ] `01-gate-picks-without-the-map` — DD1 to DD6, DD9 and DD12, additive: the worktree venv; `scripts/gate/` with the new rule, predicates, interim `HARNESS`, engines pass, output and `floor` command; `standard_gate.sh` and its tests switch to it; `record._CANDIDATE_KEYS`; `_harness_sizes` covers `scripts/gate/`; the no-map, import and isolation guards; ends on `make gate`.
- [ ] `02-retire-the-map` — DD7, DD8 and DD10 and the docs, in two passes: (A) move `picker` and the helpers into `scripts/gate/`, delete `scripts/test_map/`, every `scripts/test_history/cap*.py`, the tools, the classifier and scores, the recorder hooks, the dead `run-tests.sh` path; cut test history and `report`; move `server_command`, `node_id`, `classname_parts`; the recording tests; the `Makefile` stubs; dev dependencies. (B) CLAUDE.md (the gate line, the two targets, "Warm app pool", "Test history", "Gates", "doodlebug in the gate"), README.md (:227), `the_one/agents.md` ("Test usage map (M39 F1)" deleted; "Gate tiers", "Capped gate", "Test history", "Test catalog" and "Warm app pool" rewritten), `run-tests.sh` help, the `Makefile` `gate` help, `.flightops/agent-crews/leg-execution.md` ("Gate tiers" items 1, 2 and 4, and the FULL-change wording in the prompt templates near :286 and :413). Ends on `make gate` and `make test-browser`.

---

## Post-Flight

### Completion Checklist
- [ ] Both legs completed
- [ ] Flight review passed
- [ ] `make test-browser` passed
- [ ] Charter criteria checked

### Verification
- Charter 1 (gate picks without the map): leg 1's unit tests (no map read; the floor and ranked triggers; edited picks with no selector; the ranked fill; the `ranked: none` cases) and the real gates of both legs.
- Charter 2 (map retired): leg 2's `rg` check, the deleted package and the stub targets.
- Charter 3 (fallback): the floor fallback's tests, moved, still pass; `standard_gate.sh`'s stub-selector test of the failure path.
- Charter 4 (docs, recording): the docs diff, the two recording tests, and a run record written by `make test-browser`.
- PR body: the map and `make test-map` retired with nothing to rebuild; how the gate picks, and the `ranked: none` cases; the `report` columns dropped; the dev dependencies removed; `.git/the-one-test-map/` left on disk for the operator to delete.
