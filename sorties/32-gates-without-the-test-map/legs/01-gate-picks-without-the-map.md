# Leg: gate-picks-without-the-map

**Status**: completed
**Flight**: [Gates without the test map](../flight.md)

## Objective
`make gate` selects its browser tests through a new package, `scripts/gate/`, with the rule floor, then edited, then ranked (sortie 32 DD1 to DD6, DD9, DD12), reading no test map and no per-test store; the old selector and cap stage stay in place, unused by the gate and still green.

## Context
- **The rule (DD1).** floor (every area and security entry, when the floor trigger fires) → edited (the functions a changed `tests/browser/test_*.py` edits, up to 20 items, as today) → ranked (doodlebug's files in order: a quota pass with today's per-file quota in functions, then a fill pass, until 100 or the end of doodlebug's list; AC2). No change, in-file or score step; no FULL.
- **Design review (Developer, cycle 1, 2026-12-21) settled:** the quota counts functions as today's `cap_quota.Ledger._spend` does (each function costs its items; the both-engines sequence is halved because a function then costs two items); the edited limit is `EDITED_MAX` = 20 **items** as today (`_Filler.add(limit=...)`), and a function's items are `testfiles.floor_items(items, None)` (the first item per gate engine), as today; the leg's output wording below supersedes the sketches in the spec's DD5 and DD12 (the spec is updated to match).
- **Triggers (DD2, DD3).** `floor_trigger(path)`: `the_one/**` except `the_one/agents.md` and `the_one/**/README.md`; the harness; the engine harness; `pyproject.toml`, `uv.lock`. `browser_relevant(path)`: `floor_trigger`, or `tests/browser/**`, `tests/_*.py`, `tests/conftest.py`, `tests/fixtures/**`. Ranked runs only when a changed path is browser-relevant and the query is not empty. When no changed path is browser-relevant (and the change was computed), the selection is empty and stops before `catalog.sync`.
- **Change not computable (DD2):** floor, both engines, ranked if a query is given (at the working tree), no edited step; the reason is printed.
- **No ranking (DD5):** floor and edited only; the `ranked:` line names why.
- **Engines (DD6):** Chromium by default; both engines when an engine harness path changed or the change was not computable.
- **Output (DD12, DD5).** Python prints the selection lines; the shell prints them and reads only `count`, `engines` and, on failure, `error`.
- **Leg 1 is additive (Technical Approach).** New code in `scripts/gate/`. It may import from `scripts.test_map` the helpers `diff`, `testfiles`, `floor` and `rules` (only `glob_match`, `HARNESS`, `OFFLINE_TOOLS`, `ENGINE_HARNESS`, `engine_harness_match`), and from `scripts.test_history` `picker`, `cap_types` (for `CAP` only, if wanted), `catalog`, `common` (`engine_of`), `classify` (`file_of`) and `record.read_durations`. It imports none of `scripts.test_history.cap`, `cap_rule`, `cap_quota`, `cap_render` (importing them loads 17 map modules, design review cycle 2) and none of `scripts.test_map.store`, `.per_test`, `.usage`, `.select`, `.per_test_resolve`, `.build`. `catalog` and `record` still load map modules transitively in this leg; leg 2 ends that.
- **Not in this leg:** moving helpers, deleting anything, `report`, test history, docs (CLAUDE.md, agents.md, README, Makefile help, run-tests.sh help, crew file), dev dependencies. Leg 2 does them. Where a unit test pins doc text that this leg's behavior contradicts, say so in the flight log and leave the doc for leg 2 unless the pin fails; if a pin fails, update the minimum text to pass and list it.

## Inputs
- Branch `sortie/32-gates-without-the-test-map` in the worktree `/home/cprch/projects/the-one-sortie-32`, at `2994ed1e` or later (spec commits only).
- doodlebug 0.5.0 with an index that serves the worktree (`dbug status --repo . --config doodlebug.toml`: 267 tests, vectors complete, 2026-12-21).
- **No `.venv` in the worktree.** Create one first (step 1).

## Outputs
- `scripts/gate/` (new): the entry point, the rule, the triggers and engines, the I/O stage, the renderer. Module names are the Developer's; suggested: `__init__.py`, `__main__.py`, `paths.py` (triggers, interim harness, engines), `rule.py` (pure), `stage.py` (I/O), `render.py`.
- `scripts/standard_gate.sh` calls `python -m scripts.gate select` and, on failure, `python -m scripts.gate floor`; its FULL branches go.
- `scripts/test_history/record.py`: `_CANDIDATE_KEYS = ("floor", "edited", "ranked")`.
- `tests/test_python_module_size.py::_harness_sizes` adds `scripts/gate/*.py`.
- New tests (suggested file `tests/test_gate_select.py`, plus `tests/test_gate_isolation.py` if it reads better), updated `tests/test_standard_gate.py`, an updated candidates test for `record._candidates`.

## Acceptance Criteria
*Ticked by the Flight Director at the flight review, 2026-12-22, from the flight log's pass A, B and C entries. AC9, AC10 (a), AC11 and AC16 held at leg 1's landing; leg 2 then replaced them (B7, B8) when it deleted the map, as noted on each.*

- [x] AC1. `python -m scripts.gate select --cap 100 --output F --json [--query=Q] [--range A..B] [--explain]` writes a capped file at `F` (the `# capped` format `run-tests.sh --select` reads today: `# engines:`, `# cap:`, `# query:`, `# candidates: floor=N edited=N ranked=N`, then `# child 1..3` with item ids) and prints JSON with at least `picks` (each `{item, step, reason}`, `reason` one of `floor:<kind>:<name>`, `edited:<file>`, `ranked:<rank>`), `counts` (`floor`, `edited`, `ranked`), `count`, `engines`, `picker` (today's `picker_info` keys), `lines` (the selection lines, a list of strings; `--explain` adds one line per pick, `<step> <reason> <item>`, only under `--explain`) and `error` (`null` on success). The `# candidates:` values are **candidate counts** in items, what each step could have taken, as today (M40 F4 DD8): `floor` the items of every floor group when the floor runs (else 0), `edited` the items of every edited function before the 20 limit, `ranked` the items of every collected function in the ranked files. The line is written whenever the file has a `# child` section; `area=` is not written. Items are ordered within the file as picked, then split into three children with `split_children` (copied: file groups longest-first onto the lightest child by recorded seconds).
- [x] AC2. **The rule.** Nothing is picked twice; the cap is never exceeded; a function whose items do not all fit is skipped (said in a `warning:` line, as `_Filler.skipped` does today) and the next tried. Unranked files are never visited.
  - **floor**: groups in `AREAS` then `SECURITY` order, as `cap._floors` orders and fills them (each mark's `cases`, else the first item under each gate engine).
  - **edited**: functions in diff order, each adding `testfiles.floor_items(items, None)`, while the step's items stay at or under 20 (`EDITED_MAX`, items, as today). Left out: the edited functions not picked because of the limit.
  - **ranked, quota pass**: files in doodlebug's order. A file takes a position (and its allowance from the sequence 8, 6, 4, 3, 2, 2, then 1; under both engines 4, 3, 2, 2, 1, 1, then 1) at its first visit, only if it has an unpicked collected function. The allowance counts **functions**; a function that does not fit costs nothing. Inside a file, functions in order: the passage function first, then by the sum of their items' recorded seconds (shortest first), then id. **Carry**: a file that runs out of functions before its allowance passes the rest to the next file that takes a position.
  - **ranked, fill pass**: if the cap is not full after the quota pass, the ranked files are walked again in rank order and their remaining functions taken in the same in-file order, without quota, until the cap is full or the functions run out.
  - Unit tests cover: the order of the three steps; the edited limit in items; position only for a file with an unpicked function; a skipped function costs no quota; the carry; the fill pass; both-engines halving; the passage function first; never visiting an unranked file; the cap.
- [x] AC3. **Floor trigger.** The floor runs iff some changed path satisfies `floor_trigger`, or the change is not computable. Unit tests cover: a `the_one/**/*.py`, a static `.js`, a static `.css`, `the_one/gleepglorp/guide/x.md` (fires); `the_one/agents.md`, a `the_one/**/README.md`, `CLAUDE.md`, `missions/**`, `evals/**`, `tests/test_x.py`, `tests/browser/test_x.py` (does not fire); `tests/browser/conftest.py`, `tests/browser/_floor.py`, `scripts/run-tests.sh`, `scripts/gate/rule.py`, `scripts/test_history/record.py`, `doodlebug.toml`, `pyproject.toml` (fire); `scripts/test_history/catalog_cli.py` (does not fire: `OFFLINE_TOOLS` exclude).
- [x] AC4. **Ranked trigger.** Ranked runs iff a changed path is browser-relevant (or the change is not computable) and the query is not empty after sanitizing. Unit tests: `tests/browser/_nav.py`, `tests/_credential_helpers.py`, `tests/conftest.py`, `tests/fixtures/charts/x.json` rank; `tests/test_x.py`, `docs/x.md`, `squawks/x.md`, `.doodlebug/results/x.json` do not.
- [x] AC5. **Empty selection.** A change with no browser-relevant path gives `count` 0, `picks` `[]`, a `ranked: none (no browser-relevant change)` line, and does not call `catalog.sync` (a test proves it: `catalog.sync` replaced by a function that raises).
- [x] AC6. **The `ranked:` line** (when no changed path is browser-relevant, that reason wins over `no query`) is exactly one of: `ranked: doodlebug <version> (<mode>), <K> files ranked, <W> without vectors` (it ran); `ranked: none (no query)`; `ranked: none (no browser-relevant change)`; `ranked: none (doodlebug not installed)` (the picker's reason `dbug not found`); `ranked: none (doodlebug failed: <reason>)` (any other picker reason, e.g. `exit 2`, `timed out after 60s`). A unit test covers each, with the picker stubbed.
- [x] AC7. **Engines.** Chromium alone by default; both, with the reason in the `engines:` line, when a changed path matches `engine_harness_match` or the change is not computable. `THE_ONE_TEST_ENGINES` handling is unchanged from today's gate (the Makefile passes `chromium`; a both-engines selection wins, as `cap.gate_engines` does today).
- [x] AC8. **Change not computable** (`diff.compute_change` gives `full_reason`): floor, both engines, ranked (at the working tree) if a query is given, no edited step, and a line `standard gate: warning: change not computable (<reason>): floor and both engines`.
- [x] AC8b. **Errors and warnings.** A malformed `--range` (`diff.GitError`) or any other exception in `select` gives JSON with `error` set and a non-zero exit, so the gate takes the floor fallback (a test covers the bad range). The collected-count warning is kept (copy `cap.collected_count_warning`, it reads `catalog.sync`'s result); the freshness warning goes (it reads the per-test store); the history-off warning is kept. The query is cleaned with a copy of `cap.sanitize_query` (CR, LF and tab to a space, stripped, cut to `record.QUERY_MAX`), and "empty" in AC4 means empty after that.
- [x] AC9. *(Held at leg 1; replaced in leg 2 by B8's `sys.modules` guard, since the map no longer exists.)* **No map read.** A unit test runs a selection (floor, edited and ranked all non-empty, picker stubbed) with `scripts.test_map.store.map_path` and `per_test_path` (and `scripts.test_map.per_test_resolve.resolve`) replaced by functions that raise, and passes.
- [x] AC10. *(Held at leg 1; (a) replaced in leg 2 by B8, (b) widened by B7.)* **Import guards.** (a) An AST test: no `scripts/gate/*.py` imports `scripts.test_map.store`, `.per_test`, `.usage`, `.select`, `.per_test_resolve`, `.build`, or `scripts.test_history.cap`, `.cap_rule`, `.cap_quota`, `.cap_render` (fully qualified names, `import` and `from` forms). (b) An AST test: `scripts/gate/__init__.py`, the module top level of `scripts/gate/__main__.py` and the triggers module import nothing from `scripts.test_history` or the rule and stage modules (`select` imports the stage inside its function).
- [x] AC11. *(Held at leg 1; leg 2 deleted the old command, and B7's independent floor checks replaced this test.)* `python -m scripts.gate floor --output F` writes the same file `python -m scripts.test_map floor --output F` writes today (a test compares them), with `scripts.test_history` unimportable (the existing floor-fallback test's technique, `tests/test_test_map_floor.py:205`).
- [x] AC12. **The shell.** `scripts/standard_gate.sh` prints every entry of `lines` prefixed `standard gate: `, reads `count` and `engines`, runs the runner with `THE_ONE_GATE_KIND=standard`, and ends on `standard gate: ran N browser test item(s) (floor F, edited E, ranked R); nothing more to run` after the runner, exiting with the runner's code. With `count` 0 it prints `standard gate: no browser tests selected (<why>)` and exits 0. The selector-failure path (non-zero exit, unreadable JSON, or `error` set) is today's: floor alone, both engines, non-zero exit, now through `python -m scripts.gate floor`. No `full`, `full_kind` or FULL wording remains in the script.
- [x] AC13. `tests/test_standard_gate.py` passes with its stubs speaking the new JSON; its cases cover the three paths (ran, nothing selected, selector failed) and the `lines` printing.
- [x] AC14. `record._CANDIDATE_KEYS` is `("floor", "edited", "ranked")` and a new test parses a new `# candidates:` line into those keys. The test is additive: the existing fixtures with old keys (`tests/test_run_tests_capped.py:37, :251-255`, `tests/test_test_history_cap_rule.py:505`) keep passing (old keys become unknown tokens and are skipped; adjust only an assertion that pins the old keys' presence, and list it). Old stored run records are not rewritten.
- [x] AC15. `tests/test_python_module_size.py` holds `scripts/gate/*.py` to 800 lines (no allowance entry); every new module is under 800 lines.
- [x] AC16. *(Held at leg 1: 15313 passed. Leg 2 then deleted that old code.)* The old code is untouched and green: `make test-unit` passes in full, the old `select`, `cap*`, survey and replay tests included.
- [x] AC17. The leg closes on `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` from the worktree root (the Makefile's `PY` picks `.venv/bin/python` once it exists; no override) run on this leg's change, which goes through the new selector; the flight log records the query, every `standard gate:` line, the gate's wall time and the tree fingerprint before and after.

## Verification Steps
- AC1 to AC11, AC14, AC15: the new and changed unit tests (`.venv/bin/python -m pytest tests/test_gate_select.py tests/test_standard_gate.py tests/test_python_module_size.py tests/test_test_history_record.py -x --timeout 60 -q`, plus the isolation test file).
- AC12, AC13: `tests/test_standard_gate.py`, and reading the gate's real output in AC17.
- AC16: `make test-unit` from the worktree root.
- AC17: the gate run; its lines in the flight log.
- A manual check, recorded in the log: `python -m scripts.gate select --cap 100 --output /tmp/... --json --query='docs only'` with `--range` over a docs-only commit range (for example the two sortie-32 spec commits, `318d4825..2994ed1e`) prints `count` 0 and `ranked: none (no browser-relevant change)`. Write the output file to the session scratchpad, not `/tmp`.

## Implementation Guidance

**Three passes**, each a fresh Developer, each ending on its own tests passing (design review, cycle 1): **(A)** steps 1 to 3 with the AC2, AC3, AC4 and AC10(b) tests; **(B)** steps 4 to 6 and 8 with the AC1, AC5 to AC9, AC10(a), AC11 and AC14 tests; **(C)** steps 7 and 9: the shell, `tests/test_standard_gate.py`, `_harness_sizes`, then `make test-unit` and the gate (AC17).

1. **Environment.** In the worktree: `uv sync --all-extras --frozen` (creates `.venv`). Use `.venv/bin/python` for everything. Never touch `/home/cprch/projects/the-one` or its venv: another session is working there. Check `dbug --version` and `dbug status --repo . --config doodlebug.toml`; if vectors are missing, report and do not run `dbug index`.
2. **Triggers and engines** (`paths.py` or similar). An interim `HARNESS` = `scripts.test_map.rules.HARNESS` plus `scripts/gate/**` and `tests/browser/_floor.py`; exclude `rules.OFFLINE_TOOLS`. `floor_trigger`, `browser_relevant`, and an engines function returning `(engines, why)` from the changed paths (`rules.engine_harness_match`) or the not-computable case. Use `rules.glob_match`. This module imports nothing from `scripts.test_history`.
3. **The rule** (`rule.py`, pure): inputs are the function → items map under the gate engines, the floor groups, the edited functions, the ranked file order with each file's passage function, item seconds and the default, the engines and the cap. It returns the picks, the per-step counts and the left-out data (edited functions over 20; ranked files listed but not reached). Copy only what is needed from `cap._Filler` (all-or-nothing add, skip when it does not fit) and the quota sequence from `cap.QUERY_QUOTA`, `QUERY_QUOTA_BOTH`, `QUERY_QUOTA_TAIL`.
4. **The stage** (`stage.py`, I/O): compute the change (`scripts.test_map.diff.compute_change(repo, range_spec)`), its paths; decide the triggers; return early when nothing is browser-relevant; `catalog.sync(repo)` (a collect error or no records raises, so `select` exits non-zero and the gate falls back, as today with `CapError`); the functions under the gate engines (laned records only, as `cap.inputs` does); durations from `record.read_durations()` with today's median default; floors (copy `cap._floors` and `_read`); edited (copy `cap._test_spans` and `edited_functions`, fed the changed `tests/browser/test_*.py` paths straight from the diff, restricted to collected functions); ranked (`picker.rank_files(repo, query, change.new_rev, set(files of collected functions))` and the passage function, copying `cap._passage_functions`); `split_children` (copied) for the three children. History off (`catalog.history_on()` false): keep today's warning text.
5. **Render** (`render.py`): the capped file (AC1; copy `cap_render.capped_text`'s shape without the `# full:` line) and the `lines`: `capped: N item(s) of at most 100 (floor F, edited E, ranked R)`; `left out: edited X function(s) over the 20 limit, ranked R2 file(s) not reached of K` (only the non-zero parts; no line when both are 0); `engines: <list>` or `engines: <list> (<why>)`; `query: <q>` when a query is given; the `ranked:` line (AC6); `warning: <w>` for each warning. Keep `--explain` simple: one line per pick (`<step> <reason> <item>`).
6. **Entry point** (`__main__.py`): `select` (flags `--cap`, `--output`, `--json`, `--explain`, `--query`, `--range`) and `floor` (`--output`; call `scripts.test_map.floor.capped_text` directly for now, never `scripts.test_map.__main__`, which imports `build`, `grain`, `store` and `tree_check` at its top). `select` imports the stage lazily. On any exception inside `select`, print JSON with `error` set and exit non-zero, so the gate takes the fallback.
7. **The shell** (`scripts/standard_gate.sh`): one Python block reads the JSON, prints `lines` and writes `count`, `engines` and `error` to the work dir (never eval). Then today's fallback, count-0 and runner paths, without FULL. Keep the header comment accurate. `GATE_SELECT_ARGS` still passes through.
8. **`record._CANDIDATE_KEYS`** and its test.
9. **Tests** as listed in the ACs; then `make test-unit`; then the gate (AC17) with a query that names what this leg changed and what could break.

## Edge Cases
- **A deleted browser test file**: no edited picks from it.
- **A new browser test file**: every function in it is edited (up to 20 functions).
- **An edited function not collected** (a syntax error, a skip at collection): not picked.
- **A ranked file not in the catalog**: dropped (the picker's `files` filter).
- **Passage outside every test function**: no passage function; the file's functions go by duration.
- **`--range A..B`**: rank at `B` (`change.new_rev`); edited from the range's diff.
- **Engines both**: every item count doubles where WebKit is parametrized; the quota halves (the `_BOTH` sequence).
- **Empty `QUERY` with only edited tests**: floor (if triggered) and edited; `ranked: none (no query)`.
- **A query of `-`**: the picker already guards stdin (`stdin=DEVNULL`); nothing to add.
- **Nothing to run** (no floor trigger, no edited test, no ranking): the capped file has its header and three empty `# child` sections, `count` 0; the shell takes the count-0 path and never calls the runner.
- **Untracked files**: `diff.compute_change` counts untracked files under `the_one`, `tests` and `scripts`, so this leg's new `scripts/gate/*.py` are changes in its own gate.
- **The shared history store**: `catalog.sync` writes the worktree's catalog to the store in the git common dir (keyed per worktree; no clash with the main checkout) and the gate reads `durations.json` from it. Expected.
- **The selector itself is in this change** (this leg): `scripts/gate/**` is harness, so this leg's own gate runs the floor; that is expected.

## Files Affected
- `scripts/gate/__init__.py`, `__main__.py` and the rule, stage, triggers and render modules (new)
- `scripts/standard_gate.sh`
- `scripts/test_history/record.py` (`_CANDIDATE_KEYS` only)
- `tests/test_gate_select.py` (new), possibly `tests/test_gate_isolation.py` (new)
- `tests/test_standard_gate.py`
- `tests/test_python_module_size.py`
- the record test file that covers `_candidates`

## Citation Audit
Checked by the Flight Director against the worktree at `2994ed1e`, 2026-12-21:
- `scripts/standard_gate.sh:43` - `"$PYTHON" -m scripts.test_map select "${select_args[@]}" ${GATE_SELECT_ARGS:-} >"$json"` - verified
- `scripts/standard_gate.sh` - one `-c` block reads the JSON and writes `count`, `engines`, `full`, `full_reason`, `full_kind`; the fallback runs `-m scripts.test_map floor --output "$sel"` with `THE_ONE_FLOOR_CASES=1`, both engines, and exits non-zero - verified
- `scripts/test_history/cap.py::_Filler.add` - all-or-nothing, skips a group that does not fit and records it in `skipped` - verified
- `scripts/test_history/cap.py:80-82` - `QUERY_QUOTA = (8, 6, 4, 3, 2, 2)`, `QUERY_QUOTA_BOTH = (4, 3, 2, 2, 1, 1)`, `QUERY_QUOTA_TAIL = 1` - verified
- `scripts/test_history/cap.py::EDITED_MAX` - 20 - verified
- `scripts/test_history/cap.py::split_children` - file groups longest-first onto the lightest of 3 children - verified
- `scripts/test_history/cap.py::_test_spans`, `edited_functions` - AST spans with decorators; new file gives every function; hunks' new-side ranges - verified
- `scripts/test_history/cap.py::_floors` - groups ordered by kind then entry order then id; items via `testfiles.floor_items(functions[mark.id], mark.cases)` - verified
- `scripts/test_history/cap.py::inputs` - functions under gate engines from laned catalog records; durations median default; `catalog.sync` errors raise `CapError` - verified
- `scripts/test_history/cap.py::_passage_functions` - the test function whose span holds the passage, read at the ranked revision - verified
- `scripts/test_history/picker.py::rank_files(repo, query, rev, files)` - never raises; `Ranking.reason`, `.version`, `.mode`, `.paths`, `.spans`, `.without_vectors`, `.info()` - verified
- `scripts/test_history/record.py:134` - `_CANDIDATE_KEYS = ("change", "in-file", "edited")` - verified
- `scripts/test_map/select.py::_engines` - both engines on an engine harness match or a not-computable change - verified
- `scripts/test_map/rules.py` - `HARNESS` (:92), `OFFLINE_TOOLS` (:115), `ENGINE_HARNESS` (:132), `engine_harness_match` (:146), `glob_match` (:66) - verified
- `tests/test_standard_gate.py:43` - `_stubs` writes a stub python that branches on `select`, `floor` and `-c` - verified
- `tests/test_test_map_floor.py:205` - the floor fallback runs with history unimportable - verified (survey)
