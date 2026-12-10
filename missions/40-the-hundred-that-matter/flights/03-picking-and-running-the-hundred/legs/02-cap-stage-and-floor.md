# Leg: cap-stage-and-floor

**Status**: completed
**Flight**: [Picking and running the hundred](../flight.md)

## Objective
Build the cap stage and everything that runs its output, with no query ordering yet and
without wiring it into `make gate`:
- `python -m scripts.test_map select --cap N` writes a **capped selection**: at most N
  collected items, picked in DD7's order (floors, measured hits in the `hits` order, weak
  picks in the no-query order, positive scores on FULL), each with a reason, split into three
  balanced child groups;
- the `floor` marker, its case filter and its guard, alongside `smoke`, on a **proposed**
  floor;
- `python -m scripts.test_map floor`, the crash fallback;
- `run-tests.sh` runs a capped file as three children, and the run record carries the query
  and the items.

`make gate` still runs today's selection: Leg 4 wires the cap in.

## Context
- Flight DDs: DD1 (items and engines), DD2 (placement, lazy import, replay seams), DD4
  (precedence), DD7 (the order, minus the query parts), DD8 (3a's per-file limit), DD9 (the
  marker), DD11 (the capped file, the runner, the run record), DD12 (the fallback,
  `--explain` reasons, failures).
- **Leg 1 (landed, uncommitted) gives:**
  - `scripts/test_map/per_test_resolve.py::resolve(repo, change, *, store_path=None,
    new_rev=<auto>, files=None) -> Hits` (`function`, `file`: store item → distinct changed
    units; `units`, `fallback_paths`, `added`, `unmeasured`, `notes`, `error`; never raises);
  - `scripts/test_history/code_match.py::measured(hits, fresh, universe, index) -> Measured`
    (`function_hits`, `file_hits` per **catalog item**, `dropped`, `dropped_unmapped`,
    `warnings`; precedence applied, the store-newer exception included) and
    `universe_items(catalog) -> {function: [items]}`;
  - `freshness.annotate(repo, result, directory, *, base=...)` (non-default base computed in
    memory, never saved), `freshness.alias_index(directory, found)`, status constants;
  - `search.Session` (Leg 3 uses it; this leg does not rank by query);
  - `Selection.floor_trigger` (FULL: always False; floors run on FULL anyway);
  - the `test-history` rule and `scripts/standard_gate.sh` in `HARNESS`;
  - the snapshot `<history dir>/replay-cases.json` and the ref
    `refs/the-one-test-history/catch-0163769d` (re-verify both exist at leg start).
- **Leg 1's F1 figures** (replay range, for scale): 749 catalog items with function-level
  hits, 2,232 with only file-level hits.
- **The catalog** (`catalog/<worktree>.json.gz`): 3,291 function records with `test`, `file`,
  `class`, `name`, `collected`, `items` (item ids), `engines`, `lane`, `marks`. Durations:
  `record.read_durations(directory)` (5,474 items, mean 1.16 s, median 0.45 s);
  `catalog.durations_by_engine` resolves a renamed item through aliases.
- **Scores:** `report.build(repo, directory, universe=items, aliases=found)` gives per-function
  rows with `score` (`catches - flakes - test_fixes`) and `churn` (`churn_index`, a 90-day
  `git log`).
- **`smoke` today:** 26 browser files carry `@pytest.mark.smoke`; `testfiles.smoke_ids` reads
  them by AST; `tests/test_smoke_set.py` guards them (every canonical lane has one; at most
  `MAX_SMOKE = 60`) with no pytest collect. This leg leaves `smoke` working unchanged.
- **The runner** (`scripts/run-tests.sh`, 1,015 lines): `parse_selection` (line 507) reads
  file paths, node ids and `FULL`; selection mode schedules lane children restricted to the
  selected files plus one `selected-smoke` child (`-m browser <node ids>`, line 735);
  `launch_lane` (line 723) sets the child's environment; `hist_mode` is `full` or `select`
  (line 634) and goes to `history_py fingerprint --mode`. `record.ORIGIN_OF_MODE` already maps
  `capped`.

## Inputs
Leg 1's modules; `scripts/test_map/__main__.py::cmd_select` and its parser (line 212 on);
`scripts/test_map/select.py`, `testfiles.py` (`smoke_ids`, `_is_test`), `diff.py`,
`shell_lanes.py::regions`; `scripts/test_history/catalog.py`, `report.py` (`build`,
`churn_index`), `record.py` (`fingerprint`, `read_durations`, `ORIGIN_OF_MODE`), `store.py`
(`RUN_FIELDS`), `common.py::engine_of`, `__main__.py` (`fingerprint` parser);
`scripts/run-tests.sh`; `pyproject.toml` markers; `tests/browser/conftest.py`;
`tests/test_smoke_set.py`.

## Outputs
- New `scripts/test_history/cap.py` (the cap stage); new `tests/browser/_floor.py`
  (`AREAS`, `SECURITY`).
- `scripts/test_map/__main__.py`: `select --cap`, `--query=`, and the `floor` subcommand
  (new module `scripts/test_map/floor.py` if it helps the size).
- `scripts/test_map/testfiles.py`: an AST reader for `floor` marks.
- `scripts/test_history/report.py`: an upper cutoff for `build` and `churn_index` (the replay
  seam; the gate passes none).
- `pyproject.toml`: the `floor` marker; `tests/browser/conftest.py`: the case filter.
- `floor` marks on the proposed floor's browser tests.
- `scripts/run-tests.sh`: the capped mode. `scripts/test_history/__main__.py`, `record.py`,
  `store.py`: the run record's `query` and `items`.
- Tests: new `tests/test_test_history_cap.py`, new `tests/test_run_tests_capped.py`, new
  `tests/test_test_map_floor.py` (or folded into an existing test_map test file), floor
  checks added to `tests/test_smoke_set.py` (Leg 4 renames that file to the floor guard), the
  run-record allow-list test updated.

## Acceptance Criteria

### A. The `floor` marker (DD9)
- [x] **A1.** `pyproject.toml` registers `floor(kind, name, cases=None)`: one line saying what
  it is and that `tests/test_smoke_set.py` guards it. `tests/browser/_floor.py` holds `AREAS`
  and `SECURITY`, tuples of names, each with a one-line comment saying what the entry covers.
- [x] **A2. Reader.** `testfiles.floor_marks(path, src) -> list[FloorMark]`, AST only, like
  `smoke_ids` (module `pytestmark`, class and function decorators): each mark's function id
  (no brackets), `kind`, `name` and `cases` (a tuple of case ids without the engine prefix, or
  `None`). A mark it cannot read literally (a non-literal argument) is reported, not guessed.
  It lives in `scripts/test_map` so the fallback needs nothing from `scripts.test_history`.
- [x] **A3. Case filter.** In `tests/browser/conftest.py`, a `pytest_collection_modifyitems`
  hook (none exists in `tests/` today; `pytest_collection_finish` at browser/conftest.py:129
  runs after it), active only when `THE_ONE_FLOOR_CASES=1`: for each function carrying a
  `floor` mark, it keeps the items whose case id is in `cases`, or, with `cases=None`, the
  first item under each engine; it mutates `items[:]` and reports the rest through
  `config.hook.pytest_deselected(items=removed)`. Items of functions without the mark are
  untouched. Off by default: nothing changes for any other run. A unit test calls it with fake
  items (including a `Class::name` id) and pins that it is a no-op without the variable.
  - **One definition, shared by the hook and `cap.py`** (a small helper both import, e.g. in
    `tests/browser/_floor.py` or `scripts/test_map/testfiles.py`):
    - `case_of(item)`: the bracket contents with a leading `chromium-` or `webkit-` (or a bare
      `chromium`/`webkit`) removed; every engine-bearing id in the suite starts with the
      engine. A bare `[chromium]` gives the case `""`; engine-only parametrization is covered
      with `cases=None`.
    - **"First item under each engine"**: per engine (`common.engine_of`), the **sorted-first**
      item id (not collection order, which can differ from the catalog's sorted `items`). A
      function with no engine parameter (2,129 of 3,285 collected functions) has one "engine"
      (`None`): its sorted-first item.
  - The hook matters only for the fallback (C4: function-level ids plus `# floor-cases`);
    capped files from `cap.py` list explicit item ids and carry no `# floor-cases`.
- [x] **A4. The proposed floor.** `floor` marks on:
  - the **area** floor: about 12-15 functions, one happy path per main area (chats, agents,
    library, settings, knowledge, connectors, GleepGlorp, routing/shell, providers, MCP), plus
    contract tests for one or two of the most-used `App.ui` factories;
  - the **security** floor: about 8-12 functions covering the widget sandbox frame and its
    links, the OAuth cross-site callback, credential wiring and markdown sanitization.
  Choose short tests (seconds from `durations.json`) that already exist; add no test and change
  no test body. Each `name` is an `AREAS`/`SECURITY` entry. The chart-corpus check and the JS
  API error shapes are **not** marked: they are flagged for the operator in Leg 3. This is a
  proposal; the operator approves the list at Leg 3's checkpoint and Leg 4 adjusts it.
- [x] **A5. Guard** (added to `tests/test_smoke_set.py`, beside the smoke checks):
  - every `AREAS` and `SECURITY` entry has at least one floor mark, and every mark's `name` is
    an entry of its `kind` (AST);
  - every mark's `cases` names cases that exist (from the collect below);
  - the floor is **at most 40 items under both engines**: one `pytest --collect-only -q -m
    "browser and floor" -p no:cacheprovider tests/browser` subprocess, its environment built
    as `_lane_files` builds it (engine variables cleared) and then
    `THE_ONE_TEST_ENGINES=chromium,webkit`, `THE_ONE_FLOOR_CASES=1`, `PYTEST_ADDOPTS=""` (as
    `report.collect_items` does), a 120 s timeout; item lines parsed from the `-q` output,
    the trailing summary ignored. Expect about 3-4 s. Record its wall time in the flight log,
    and update the module docstring's "never runs pytest on the browser suite".

### B. The cap stage — `scripts/test_history/cap.py` (DD1, DD2, DD4, DD7, DD8, DD11)
- [x] **B1. Entry point.** `cap.run(repo, sel, change, *, cap=CAP, query="", engines=None,
  directory=None, base=<sel.base>, new_rev=<auto>, cutoff=None, files=None) -> Capped`.
  - `sel` is the `select()` result for the same change; `change` is the `diff.Change` it was
    computed from (the CLI computes both; the replay passes its own).
  - **Seams (DD2):** `base` is the freshness base (the gate passes `sel.base`; the replay
    passes today's merge-base); `new_rev` goes to `per_test_resolve.resolve`; `cutoff` (an ISO
    time or `None`) bounds the scores and the churn; `files` restricts the resolver's files
    (source-only).
  - Module constants, each with a comment: `CAP = 100` ("raising it is an operator decision"),
    `INFILE_PER_FILE = 5` (3a, tuned at the checkpoint), `STEP2_ORDER = "hits"` (the `query`
    order arrives in Leg 3), the reason prefixes (`floor:area:`, `floor:security:`,
    `change:`, `in-file:`, `query:`, `score:`) and the step names.
- [x] **B2. Items and engines (DD1).** One collecting `catalog.sync` and one
  `freshness.annotate(..., base=base)` (default base: cached; other base: in memory). Gate
  engines: `sel.engines` when set, else `THE_ONE_TEST_ENGINES` (unset means both). The
  candidate items are the catalog's collected items filtered to those engines with
  `common.engine_of` (an item with no engine counts once under any engine set), excluding
  files in no canonical lane (`lane` empty). (`pixel` tests are already outside the catalog's
  `-m browser` collect, and no collected record lacks a lane today: keep the lane guard, write
  no test that expects either exclusion to fire on the real tree.) **No second collect.** If
  the sync's collect failed (`SyncResult.collect_error`, or no collected record), `cap.run`
  raises `CapError` and the CLI exits non-zero (DD12).
- [x] **B2b. Scores and churn, lean (no `first_def_times`).** `report.build` with
  `use_git_history=True` also runs `first_def_times` (a whole-history `git log -p` over
  `tests/browser`) and `_full_runs`, which the cap does not need and which would dominate its
  time. Add a lean path (e.g. a `scores(repo, directory, *, universe, aliases, until=None)`
  helper in `report.py`, or flags on `build`) that returns per-function `score` and `churn`
  only, with `universe = catalog.universe_of(cat)` (the sync's items: no second collect) and
  the sync's aliases. Per-item ranking looks a score up by `classify.base_of(item)`. The
  report command's output is unchanged.
- [x] **B3. Steps, in order, until the cap** (a pick that does not fit is skipped and filling
  goes on; an item is picked at most once):
  1. **Floors** when `sel.floor_trigger` or `sel.full`: every floor mark's items (its `cases`,
     else the first item under each gate engine, per A3's shared definition), area then
     security, in `AREAS`/`SECURITY` order. Reason `floor:<kind>:<name>`.
  2. **Measured hits** (always, when the change has a base): `per_test_resolve.resolve` then
     `code_match.measured` (with `universe_items`, `freshness.alias_index`). On FULL the
     resolver still runs over the change's files (it reads only measured `the_one/` code).
     Order `hits`: function-level hit items first, then file-level-only items; within each,
     more hits first, then higher score, then higher churn, then shorter duration, then item
     id. Reason `change:<score>/<hits>` (with `f`/`F` marking function or file level, e.g.
     `change:0/12f`). A hit item is itself the pick (DD1: a measured hit's items are the items
     whose record hit).
  3. **3a, weak picks:** every collected function in a file `sel.files` picked that has no item
     picked yet, as one representative item per gate engine (the first case under each).
     - First, the test functions a changed browser test file edits, reason `in-file:edited`:
       for each changed `tests/browser/test_*.py`, `diff.file_hunks(repo, change, path)`'s
       new-side ranges (`new_start`, `new_count`; `new_count == 0` is a pure deletion, taken
       as the point `new_start`) mapped to the enclosing `def test_*` span (class methods too:
       ids `file::Class::name`) of the file at `change.new_rev`, or the working tree when it
       is `None`, read with `ast`.
     - Then the rest, no-query order: score descending, then duration ascending, then id;
       taken in passes of at most `INFILE_PER_FILE` functions a file, files in that order.
       Reason `in-file:score`. The gate warns "no query given: in-file picks ordered by score
       and duration" (Leg 3 adds the query order and leaves this as its fallback).
  4. **3b** is skipped in this leg (no query ordering yet; `--query` is only recorded).
  5. **By score** on FULL only: functions with a positive score, highest first, their items
     that caught something plus the other-engine twin when both engines run (DD1). Reason
     `score:<n>`.
  - **A no-op change** (not FULL, no files, no floor trigger, no measured hit) picks nothing:
    100 is a ceiling, not a target.
  - **On FULL**, `sel.files` is empty, so 3a is empty by construction: only floors, step 2 and
    scores pick (a 3a count of 0 there is not a bug). A `Change` with `full_reason` set (no
    base) has no files: step 2 is empty, with a warning.
- [x] **B4. Failures (DD3, DD12).** A resolver error (`Hits.error`) leaves step 2 empty with a
  warning, never a crash. `THE_ONE_TEST_HISTORY=0`: the stage works in memory and says so in a
  warning. Any other unexpected exception propagates to the CLI, which exits non-zero.
- [x] **B5. `Capped`:** the items in pick order with their reasons and step, the per-step
  counts, the engines, the sanitized query, the warnings (the selection's, the freshness
  warning, the code match's, the no-query warning), the three child groups, and the timing of
  the stage (seconds).
- [x] **B6. Child groups (DD11).** Items are grouped by file; file groups are placed
  longest-first (sum of per-item seconds from `durations.json`, a missing item taking the
  median) onto the currently lightest of three children; each file stays in one child. Ties
  break by path. Fewer than three non-empty children is fine.
- [x] **B7. The query is sanitized once** (DD11): CR, LF and tabs become spaces, the result is
  stripped and cut to 500 characters, before it is stored or written anywhere.
- [x] **B8. The replay seam in `report`:** `until` filters the store's records **of every
  kind by `ts`, right after `store.read_all` and before canonicalization and `episodes()`**, so
  a failure before the cutoff whose catch or flake resolution came after it cannot leak its
  class into a replay. It applies to `build` and to B2b's lean scores.
  `report.churn_index(repo, days=CHURN_DAYS, until=None)` passes `--until=<until>` to `git
  log`. Unset, everything behaves exactly as today (existing tests pass unchanged). A test
  pins a post-cutoff resolution being ignored. `cap.run`'s `cutoff` feeds both.

### C. The CLI (DD2, DD12)
- [x] **C1.** `select --cap N [--query=TEXT] [--range A..B] [--explain | --json] [--output
  F]`: `cmd_select` imports `scripts.test_history.cap` **inside** the `--cap` branch only (Leg
  1's AST guard keeps passing). It runs `select()` as today, then computes the `Change`
  itself (`diff.compute_change(repo, range)`; `select()` does not return it) and the
  resolver's `files` from it with **both** `--source-only` and `--only` applied as `_select`
  applies them, then calls `cap.run`. Put that pairing (change, files, `new_rev` default) in
  one helper in `cap.py` that the replay (Leg 3) calls too. Exit codes: 0 on success
  (including an empty selection); 1 when the cap stage raises, with the message on stderr; 2
  for `--cap` below 1 or `--query` without `--cap`. Without `--cap` nothing changes (the
  selector still always exits 0).
- [x] **C2. The capped file** (`--output`):
  ```
  # capped
  # engines: chromium            (comma list, the gate engines)
  # query: <sanitized query, or empty>
  # child 1
  <item id>
  ...
  # child 2
  ...
  # child 3
  ...
  ```
  It never contains a `FULL` line (a FULL selection is capped, and its reason is a `#` line,
  `# full: <reason>`). Item ids are written one per line, verbatim (brackets and spaces
  included).
- [x] **C3. `--explain`** prints, after the selection's own explain header: the engines, the
  query (or the no-query warning), the per-step counts, the stage's time, the warnings, and
  one line per pick `<step> <reason> <item id>`, grouped by child with each child's estimated
  seconds. **`--json`** prints the same data as one object.
- [x] **C4. The fallback, `python -m scripts.test_map floor [--output F]`** (DD12): it reads
  floor marks by AST (`testfiles.floor_marks`) from the browser test files of the canonical
  lanes, with no map, store, catalog or collect, and imports nothing from
  `scripts.test_history`. It writes a capped file with the header `# capped`, `# engines:
  chromium,webkit`, `# query:` (empty), `# floor-cases`, then function-level ids (no brackets)
  in three children filled round-robin by file in path order. A test runs it with
  `scripts.test_history` made unimportable (e.g. a `sys.modules` entry set to `None` in a
  subprocess) and checks the file.

### D. The runner's capped mode (DD11)
- [x] **D1.** In `--parallel` mode, a selection file whose first non-blank line is `# capped`
  is a capped file (any other file keeps today's parsing exactly). The runner reads `#
  engines:`, `# floor-cases` and the `# child N` groups, and schedules up to three children
  named `capped-1`, `capped-2`, `capped-3` (empty groups skipped), each `bash "$0" -m browser
  <its item ids> -p no:cacheprovider <pytest args> --junitxml="$lane_dir/capped-N.xml"`, with
  the same process-group, watchdog and log handling as the other children.
- [x] **D2. Environment:** each capped child gets `THE_ONE_TEST_ENGINES=<the header's
  engines>` set explicitly through `env` (so it overrides an exported value; the header is
  authoritative for what the ids were picked under), `THE_ONE_REQUIRE_WEBKIT=1` when WebKit is
  among them (unless the caller set it), `THE_ONE_FLOOR_CASES=1` with `# floor-cases`, and
  `-u RUN_TESTS_SELECT_FILE`.
  - `parse_engines` runs before the selection file is read (line 222). After parsing a capped
    file, the runner validates the header's engines with the same rules (exit 2 on a bad
    value, and on a capped file with no `# engines:` line), keeps the caller's original value
    for a warning when it differs, then overwrites `engines_list` and `engines_webkit` before
    the plan, the fingerprint and `PARALLEL_RESULT`.
  - The groups are read into bash arrays (never a space-joined string), so an id with an
    inner space stays one argument.
  - An empty capped file prints "no browser tests selected" and exits 0 before the plan, as
    the selection mode does.
- [x] **D3. Summary and `set -u`:** the runner runs under `set -euo pipefail`. Every read of
  `BUDGET[$l]` (the plan's printf, the summary loop) and every `sel_active` branch (`owner`,
  `sel_count`, `webkit_lane`, `hist_mode`) gets a capped branch, so a `capped-N` child never
  reaches an unbound `BUDGET` entry or an unpopulated map. Capped children print like partial
  lanes (no budget, no over-budget warning). `--plan` prints the capped children with their
  item counts.
- [x] **D4. Run record, through to the store:** `hist_mode=capped` for a capped file. The
  runner passes the capped file's **path** to `history_py fingerprint --capped <path>` (no
  free text on argv). The whole path:
  - the `fingerprint` parser (`__main__.py`) gains `--capped`, and `_fingerprint` passes it on;
  - `record.fingerprint(..., capped=None)` reads the `# query:` line (at most 500 characters)
    and the item ids from the file into `run.json` as `query` and `items`;
  - `record_parallel` passes `run.get("query")` and `run.get("items")` to `record()`, and
    `record()` adds them to the stored `kind: run` record only when present;
  - `store.RUN_FIELDS` gains `query` and `items`; the writer test
    (`tests/test_test_history_store.py::test_the_writer_rejects_unknown_fields_and_kinds`,
    which covers `failure` and `alias` today) gains a `run` case: a run with `query` and
    `items` is accepted, one with another unknown field is rejected.
  - A run without `--capped` writes neither field.
- [x] **D5. Pins, in the new `tests/test_run_tests_capped.py`** (not
  `tests/test_run_tests_lanes.py`, squawk 0486), driving `run-tests.sh` with a stub `PYTHON`
  or `--plan` as the existing runner tests do (`FAKE_PYTHON`, `_run_parallel`, `_clean_env`,
  and the history-hook tests' `_calls(out)` pattern in `tests/test_run_tests_lanes.py`; move
  the shared helpers into a new `_`-prefixed module both files import, rather than importing
  one test module from another or copying them):
  - capped-file parsing edge cases: a header-only file, no `# engines:` (exit 2), an unknown
    `# child 4` (rejected), trailing whitespace;
  - a capped file schedules its children with their items, and `--plan` lists them;
  - an item id containing a space (e.g. `tests/browser/test_x.py::test_y[after-5
    times-want1]`) reaches the child's argv as one argument;
  - the header's engines reach the child's `THE_ONE_TEST_ENGINES`, and WebKit sets
    `THE_ONE_REQUIRE_WEBKIT=1`; `# floor-cases` sets `THE_ONE_FLOOR_CASES=1`;
  - children write junit into `$lane_dir`;
  - the fingerprint is called with `--mode capped --capped <path>`;
  - the capped code lies outside every range `shell_lanes.regions` returns (an edit to it is
    not a lane-only edit);
  - a non-capped selection file still schedules lanes and `selected-smoke` as before
    (`tests/test_run_tests_lanes.py` passes unchanged).
- [x] **D6.** A record test: a capped run's stored `kind: run` record (read back with
  `store.read_all`, not only `run.json`) carries `mode: capped`, `query` and `items`, and
  `origin` is `gate`. Child lane names `capped-1..3` flow into failure records' `lane` and the
  run's `lanes`; confirm (grep) no consumer requires a lane to be in `CANON_LANES`.

### E. The leg checkpoint
- [x] **E1. On the real tree**, scratch history copy (`THE_ONE_TEST_HISTORY_DIR` → a fresh
  copy of the real history dir under the scratchpad), read-only on the stores:
  - `select --cap 100 --explain` on a FULL-class range (e.g. `--range 8d2555d2~1..8d2555d2`,
    Flight 2's merge, which touches HARNESS paths; or any range the selector calls FULL):
    at most 100 items, every pick with a reason, three child groups with their estimated
    seconds. Paste the summary and the first lines into the flight log.
  - `select --cap 100 --explain --range 3aa9ea94..0163769d --source-only`: the step counts
    (expect step 2 to fill the cap).
  - The cap stage's time, cold and warm (a second run). Warm over 15 s is an Adaptation
    Criterion: report it, do not tune it away silently.
- [x] **E2. DD1's check, once:** the cap stage's Chromium-filtered item set for the catalog
  equals a real Chromium-only collect (`THE_ONE_TEST_ENGINES=chromium .venv/bin/python -m
  pytest --collect-only -q -m browser -p no:cacheprovider tests/browser`, scratch output),
  restricted to files in canonical lanes. The catalog holds both engines, so the comparison
  filters it with `engine_of(item) in (None, "chromium")`. Record the counts and any
  difference with its reason.
- [x] **E3. A capped run by hand:** write the FULL-class capped file to the scratchpad and run
  `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --parallel 3 --select
  <file>` with `THE_ONE_TEST_HISTORY_DIR` at the scratch copy. Record the three children's
  walls, the total wall and the result. A failing item is re-run in isolation and triaged as
  the crew file says.
- [x] **E4.** The fallback's file from `python -m scripts.test_map floor` runs through the
  runner the same way (both engines, floor cases): record its item count and wall.
- [x] **E5.** Every module under 800 lines (`scripts/run-tests.sh` is shell, not counted, but
  keep the capped mode compact); `ruff check` and `ruff format --check` clean;
  `THE_ONE_TEST_NETNS=1 make gate` passes (expect FULL: this leg touches HARNESS paths); its
  selection line and result in the flight log.

## Verification Steps
- `.venv/bin/python -m pytest tests/test_test_history_cap.py tests/test_run_tests_capped.py tests/test_test_map_floor.py tests/test_smoke_set.py tests/test_test_history_record.py tests/test_test_history_report.py tests/test_run_tests_lanes.py -x --timeout 300 -q`
  (adjust to the files that exist).
- E1-E4 on the real tree with a scratch history copy; outputs in the flight log.
- `THE_ONE_TEST_NETNS=1 make gate`.

## Implementation Guidance
1. Re-verify the ref and the snapshot exist (`git for-each-ref refs/the-one-test-history/`;
   the snapshot loads with 10 cases).
2. A: marker, `_floor.py`, reader, filter. Pick the proposed floor from `durations.json`
   (short tests) and the files' docstrings; record the list with each test's seconds in the
   flight log.
3. B: `cap.py` with unit tests on synthetic inputs first (a fake catalog, a `Measured`, a
   `Selection`), one test per step and per order rule; the real-tree checks after. Keep the
   ranking pure (inputs in, ordered picks out) so Leg 3 adds the query order beside it and the
   replay calls the same function.
4. C: CLI, then the fallback.
5. D: runner mode, then the record fields.
6. E last, then the gate.
- Process hygiene for E3/E4: they are browser runs, at most 3 children, never concurrent with
  the unit tier or another browser run; run in the background and wait for the notification.

## Edge Cases
- An engine-parametrized measured hit under a Chromium gate: only its Chromium items count;
  its WebKit store item maps to nothing under the gate (skipped, not an error).
- An item appearing in both function- and file-level hits: function level wins.
- A floor item that is also a measured hit: picked once, as floor.
- A file picked by the selector that has no collected function under the gate engines: no
  3a picks, no error.
- `sel.files` naming a file in no canonical lane: excluded with the runner's rule.
- A query with CR/LF/tab or over 500 characters: sanitized (B7); a query starting with `-`
  passed as `--query=-x` parses.
- `THE_ONE_FLOOR_CASES=1` with a `cases` entry that matches no item: the guard (A5) fails; at
  run time the function is simply deselected.

## Files Affected
- New: `scripts/test_history/cap.py`, `tests/browser/_floor.py`,
  `tests/test_test_history_cap.py`, `tests/test_run_tests_capped.py`,
  `tests/test_test_map_floor.py` (optional; may be folded), possibly
  `scripts/test_map/floor.py`.
- Changed: `scripts/test_map/__main__.py`, `testfiles.py`; `scripts/test_history/report.py`,
  `record.py`, `store.py`, `__main__.py`; `scripts/run-tests.sh`; `pyproject.toml`;
  `tests/browser/conftest.py`; the proposed floor's browser test files (decorators only);
  `tests/test_smoke_set.py`; the run-record allow-list test; report tests if any pin
  `churn_index`'s command.
- No docs in this leg (Leg 4).

## Citation Audit
Verified at leg design against the working tree (Leg 1 landed, uncommitted):
- `code_match.measured`, `Measured`, `universe_items`; `per_test_resolve.resolve`, `Hits` —
  read.
- `freshness.annotate(repo, result, directory, *, base)` (line 454), `alias_index` (line 448).
- `scripts/test_map/__main__.py::cmd_select` (line 133) and the `select` parser (line 216 on):
  `--range`, `--map`, `--output`, `--explain`, `--json`, `--source-only`, `--only`.
- `run-tests.sh`: `parse_selection` (line 507), selection scheduling (line 545 on),
  `launch_lane` (line 723), `selected-smoke` child (line 735), `hist_mode` (line 634),
  fingerprint call (line 637), summary loop (line 793 on).
- `shell_lanes.regions` (line 39): the lane pattern/resolve block, `BUDGET`, `CANON_LANES`,
  `LANE_LIST`.
- `__main__.py` `fingerprint` parser (line 156): `--out`, `--run-out`, `--mode`, `--engines`,
  `--lanes`; `store.RUN_FIELDS` (line 67); `record.ORIGIN_OF_MODE` has `capped` (line 26).
- `report.build` (line 179): `since_days`, `universe`, `aliases`; rows carry `score` and
  `churn`; `churn_index(repo, days)` (line 114) runs `git log --since=<days>.days`.
- `catalog.durations_by_engine` (line 557); catalog records carry `items`, `engines`, `lane`,
  `marks`.
- `testfiles.smoke_ids` (line 245); `pyproject.toml` `smoke` marker (line 235);
  `tests/test_smoke_set.py` (`MAX_SMOKE = 60`, `_lane_files` clears the engine variables).
- Design review (Developer, Sonnet, 2026-12-10): approve with changes, 2 high (the run record
  stopped at `run.json`; `report.build`'s cost), 5 medium, several low; all incorporated
  above. Probes: `select --range 8d2555d2~1..8d2555d2 --json` is FULL ("harness or build file
  changed: tests/conftest.py"); `3aa9ea94..0163769d --source-only` picks 213 files with
  `floor_trigger` true; every engine-bearing item id starts with the engine; 2,129 of 3,285
  collected functions have no engine parameter; no `pytest_collection_modifyitems` exists in
  `tests/`; `record.fingerprint` writes run.json (record.py:92-102), `record()` builds the run
  record (388-406), `record_parallel` (486 on).
