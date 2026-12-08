# Leg: per-test-usage

**Status**: completed
**Flight**: [Less Dead Weight](../flight.md)

## Objective

Give the audit its evidence:
- confirm the selector's map is rebuilt on `main` and the backtest still has no miss;
- make the baseline durable;
- add a per-test recording mode (flight DD1) and a redundancy shortlister (DD2);
- record every test that can spawn a server, per test;
- write the shortlist report that Leg 2 works from.

No test is changed or removed in this leg.

## Context

- Flight DD1 (per-test recording), DD2 (shortlist rules and exclusions), DD6 (map and
  backtest), DD7 (baseline), DD8 (scope) and DD9 (guards; every per-leg gate is FULL). All as
  revised at the flight's design review; read them in `flight.md`.
- **This leg was revised at its own design review (cycle 1, 2026-12-08)**, see the flight log.
  The rules below supersede DD1 and DD2 where they are more specific: scope, keying, store
  representation, candidate classes.
- **The selector's map rebuild** (`make test-map`) was started by the Flight Director on
  2026-12-08 on `main` at `45270558`. The Flight Director reports its outcome in the spawn
  prompt.
  - A recording run that ends rc≠0 leaves the stored map at `73ee740a` and keeps its raw dir
    (`scripts/test_map/__main__.py::cmd_record`).
  - If its only failures were known flakes, the Flight Director may have built the map from
    the raw dir with `python -m scripts.test_map build <raw>`.
  - The per-test recording must not overlap any other test run.
- **The baseline:** Flight 1's closing `make gate-full` junit, 26 files, in
  `/tmp/claude-1000/s/959950925507/scratchpad/baseline-f1-gatefull/`. It is ephemeral.
- **Survey:** flow files 2,109 tests, 5,798 s summed; `test_ui_*` 2,756 tests, 1,037 s; other
  603 tests, 1,046 s.
- **The Leg 2 split trigger** (flight Technical Approach): over 60 non-`keep`-by-rule
  candidates, or over 25 files.

## Inputs

- The recorder, `tests/browser/_test_map_recording.py`:
  - `file_key` :74-83 (`quote(safe="")` of the test file);
  - `_sub`/`_write_json` :92-108 (one dir per key under `py/`, `js/`, `marks/`);
  - `mark` :110 (default key `file_key()`);
  - `wrap_server` :122;
  - `on_test_start` :168;
  - `_PageState` :203 (the key fixed at `:210`);
  - `_take` :218;
  - `_instrument` :242 (WebKit writes a mark only, :249-251);
  - the Playwright patches :275-367;
  - `configure` :369.
- `tests/browser/conftest.py` (782 lines; the 800-line cap applies):
  - `pytest_configure` :113;
  - `pytest_runtest_logstart` :126;
  - `pytest_sessionfinish` :130;
  - `_spawn_app` :298;
  - the kill branch :334;
  - the spawn fixtures: `app_clean` :340, `app_with_data_dir` :358, `app_with_provider` :548,
    `app_with_agent` :555, `app_restartable` (restart at :594-596), `app_with_stub_connector`,
    `app_with_connector_world`, `app_with_openrouter_models`, `app_with_two_providers`.
- Direct `_spawn_app(` callers in test files, e.g.:
  - `test_flow_context_overlay_thresholds.py:132`;
  - `test_flow_settings_date_time.py:80`;
  - `test_flow_oauth_callback_cross_site.py:49`;
  - the module-scoped fixtures in `test_flow_provider_models_patch.py:33-37` and
    `test_markdown.py:38-55`.
- `scripts/test_map/`:
  - `__main__.py::cmd_record` :48-85 (hardcoded `run-tests.sh` argv; env
    `THE_ONE_TEST_MAP_RAW`, `TEST_LANE_DIR`);
  - `build.py` (`_keys`, `_read_python`, `_read_js_records`, `_marks`, `junit_seconds`,
    `_classname_to_path` :109, `build_map(durations_dir=…)`);
  - `store.py`;
  - `backtest.py`, and `backtest_cases.json`.
- `scripts/run-tests.sh --select FILE` (:108, `parse_selection` :430-447): a selection file
  with one repo-relative path or node id per line, or `FULL`. A path in no canonical lane is
  warned about and ignored (:489).
- `Makefile` `test-map` :244.

## Outputs

- **The recorder's per-test mode**, behind `THE_ONE_TEST_MAP_GRAIN=test`. Without it, behavior
  is byte-identical to today.
  - **Keys.** A per-test key is a stable hash of the node id: the first 16 hex characters of
    its sha1, prefixed `t-`. It lives in its own namespace (`py/t-…`, `js/t-…`, `marks/t-…`)
    beside the per-file keys. Each per-test key dir holds a small `node.json` (node id and
    test file), written once by the lane process that owns the test. There is no shared
    index file: three lane processes write to the raw dir at once. The builder merges the
    `node.json` files.
  - **The current node id** is `PYTEST_CURRENT_TEST` with its phase suffix removed by
    `rsplit(" (", 1)`.
  - **Server.** `wrap_server` keys by the current test when the fixture under setup is
    function-scoped, or when no fixture is under setup (a restart or a direct `_spawn_app` in
    a test body). When the fixture under setup is module, class, package or session scoped,
    it keys by file, and writes a file-level `shared-server` mark naming the fixture.
  - **Fixture scope.** A `pytest_fixture_setup` hookwrapper pushes `fixturedef.scope` on a
    stack in the recorder and pops it after. The default with an empty stack is function.
    Conftest changes stay at about two short hook functions; all logic is in the recorder or
    a new module.
  - **JS.** `_PageState`'s key is resolved when coverage is **taken** (`_take`, the
    goto/reload/close patches), from the current node id, not when the page is instrumented.
    Every live page is also taken at `pytest_runtest_logfinish`, keyed to the test that just
    finished. There is no logstart take.
    - **`PYTEST_CURRENT_TEST` is unset at `logstart` and `logfinish`** (pytest sets it only
      inside setup, call and teardown; cycle 2 review). So the logfinish take uses the
      hook's own `nodeid` argument. `_take` and `mark` gain an explicit key/nodeid
      parameter; the env lookup is only the default inside a phase.
    - A unit test runs the logfinish take with the env var unset and shows the coverage
      lands on that node id, never on `UNATTRIBUTED`.
  - **Outcome.** A `pytest_runtest_logreport` hook writes each test's outcome per phase. A
    test that failed in setup, call or teardown is flagged.
  - **Marks.**
    - Per-test: `incomplete` (a killed function-scoped server), `popup`, `chromium` and
      `webkit`.
    - Per-file: `shared-server`, and `incomplete` for a killed shared server. A per-file mark
      applies to every test in the file.
  - **The pytest process** stays per file.
  - **Grain header.** The raw dir carries a header file naming its grain. The per-file `build`
    refuses a per-test raw dir as its very first step, and the reverse holds too. This is
    what keeps a `t-…` dir from being `unquote`d into a bogus test path (`build.py:190`).
- **In-scope files, derived by AST, not by a fixed name list.**
  - A conftest fixture is a **spawner** if its body calls `_spawn_app`, or it requests a
    spawner (closed transitively).
  - A test file is in scope if any of its tests request a spawner, directly or through a
    file-local fixture, or if the file calls `_spawn_app` directly.
  - Test files that only use the module-scoped fixtures are in scope, but their tests are
    `shared-server`.
  - The run's report lists the files excluded, with the reason for each.
- **`python -m scripts.test_map record --per-test`**, and `make test-map-per-test`:
  - it writes a selection file of the in-scope paths, one per line, and runs
    `run-tests.sh --parallel 3 --select <file>`, with `THE_ONE_TEST_MAP_GRAIN=test`,
    `THE_ONE_TEST_MAP_RAW` and `TEST_LANE_DIR` in the env;
  - it builds the store even when the run ends rc≠0, listing and flagging the failed tests;
  - it refuses a dirty `the_one/` as `record` does, and never touches `map.json.gz`;
  - **recorder smoke check:** the recorded tests plus the skipped tests are compared with
    `pytest --collect-only -q -m browser <in-scope files>` (the lanes run `-m browser`). A
    gap over 2% of the collected count fails the command, after the store is written.
- **The per-test store, `per-test.json.gz`, interned and compact:**
  - a global table of `(file, line)` ids for Python and `(script, function range)` ids for
    JS;
  - per test: sorted id ranges for each kind, its node id, base id, file, lane, engine,
    fixtures, outcome and marks;
  - the builder also reads the per-file keys in the same dirs (`shared-server`,
    `UNATTRIBUTED`) and attaches them to the file's tests;
  - **the 90% floor applied at build time:** ids that at least 90% of the tests with usage of
    that kind ran are stored once as the floor list and dropped from the per-test sets.
    - The floor count excludes `shared-server` tests (their server usage is
      module-cumulative), and failed, skipped and incomplete tests.
    - Classification is on post-floor sets: a test that lacks a floor id is not penalised.
  - **Streaming build:** the builder never holds per-test Python sets for every test at
    once. A first pass counts ids for the floor; a second pass writes each test's ranges.
    JS takes include zero-count functions, which are dropped while reading.
  - **targets:** the store is at most about 30 MB gzipped; the build and the shortlister each
    peak under about 4 GB of memory. The leg records the raw dir size, the build time, the
    store size and both peaks (`/usr/bin/time -v`).
- **`python -m scripts.test_map redundancy [--output FILE] [--json]`**, the shortlister.
  - **Representation:** per-test sets as Python big-int bitmasks. A subset test is
    `a & ~b == 0`.
  - **Units:** a parametrized test is one unit. Its base id is the node id with everything from
    the first `[` of the last `::` segment removed, and its usage is the union over its
    parameters. Siblings are never covers.
  - **Classes:**
    - **`startup-only`**: the distinctive set is empty after the floor for both kinds. When
      its JS is also empty, it is labelled **`browserless`**. It is never `contained`, and
      never a cover.
    - **`contained`**: the distinctive set is non-empty, and **both** kinds (Python and JS)
      are subsets of a single other test's.
    - **`union`**: the distinctive set is non-empty, and both kinds are covered by the same
      set of up to three other tests, from any lane. The set is found by greedy set cover
      that must cover every distinctive element.
    - **`browserless`** with non-empty distinctive server lines: JS usage is empty or
      floor-only. It is a hint only; the report says such a test is not thereby a duplicate.
    - **`near`**: not `contained` or `union`, but one test (or a greedy set of up to three)
      covers all but at most 2% of its distinctive ids, and no more than 20 of them.
      Coverage of background tasks and retries jitters, so exact subsets may be rare. `near`
      is listed with its uncovered ids for Leg 2's assertion review, and totalled separately.
      It counts toward the divert check only as a separate line.
    - Subset tests for `contained` and `union` are exact.
  - **Exclusions:**
    - engine variants are not candidates or covers on their own. A test parametrized over
      engines is covered only by a test that runs on the same engines; otherwise it is `keep`;
    - tests flagged `incomplete`, failed, skipped, xfailed or xpassed are neither candidates
      nor covers;
    - a `shared-server` test is a candidate by JS only, flagged "server usage unknown", and
      is never a cover for server usage;
    - smoke-marked tests are `keep` by rule. Markers come by AST scan, as
      `tests/test_smoke_set.py` does.
  - **Report:**
    - per candidate: class, node id or base id, lane, baseline seconds, covering tests and the
      shared distinctive usage, summarized as files, lines and functions;
    - per lane and in total: counts and baseline seconds by class;
    - the share of in-scope test time in candidates;
    - the Leg 2 split inputs: the non-`keep` candidate count and the files spanned, against
      the trigger.
- **The durable baseline:** `python -m scripts.test_map baseline <junit dir>` writes
  `baseline-f1.json` in the store: node id, file, lane and seconds.
  - The node id is built as `path::[Class::]name`, with the parametrize id kept in `name`.
  - The path comes from `build._classname_to_path`. A class segment is any classname part
    after the module.
- **The backtest `--durations-from <junit dir>` option:** it loads the map and overrides its
  per-file durations in memory from the junit dir. It never rebuilds the map.
- **Unit tests** in `tests/test_test_map_per_test.py` and `tests/test_test_map_redundancy.py`,
  with no browser. The new modules are under `scripts/test_map/`, where the 800-line guard's
  glob covers them.
- **`the_one/agents.md`**: the selector and map section gains:
  - the per-test mode, its keys and store, and the in-scope rule;
  - the shortlister and its classes;
  - the baseline file and `--durations-from`.

  **CLAUDE.md**'s Commands block gains one line for `make test-map-per-test`.
- **The flight log**, "### per-test-usage":
  - the Leg 2 split inputs at the top;
  - then the map check and the backtest re-run;
  - the baseline sums;
  - the WebKit pre-check lane;
  - the recording run's numbers;
  - the store size and peak memory;
  - the shortlist summary.
- **The full shortlist report** in the scratchpad (`shortlist.md`, `shortlist.json`), and its
  JSON in the store (`the-one-test-map/shortlist-f2.json`).

## Acceptance Criteria

1. **The map and the backtest (DD6).** `python -m scripts.test_map show` reports commit
   `3daba587`. The rebuild started on `45270558`, and the recorder stamps HEAD at build time.
   The flight plan was committed mid-run, and `45270558..3daba587` changes only two files
   under `missions/`. The Flight Director accepted this (flight log). `python -m scripts.test_map backtest` on it has no replay (a) miss. Record its
   replay (b) summary. If the map is at any other commit, stop and signal
   `[BLOCKED:map-not-rebuilt]`.
2. **The baseline is durable.** `baseline-f1.json` has 5,468 rows. A unit test pins the node-id
   construction for a class-based, a parametrized and a plain test. The flight log has
   per-lane sums and per-class sums, which match the survey (flow 2,109 tests, 5,798 s, give
   or take 1 s).
3. **Per-file mode is unchanged, and the hooks are inert without the env.**
   - With `THE_ONE_TEST_MAP_GRAIN` unset, every recorder entry point produces the same keys
     and files as before. Unit tests pin this, and the existing `tests/test_test_map.py`
     passes unchanged.
   - The new conftest hooks are proven no-ops through the real pytest plugin path. One
     un-recorded browser lane that includes WebKit (`contracts-overlay`, or `layout`, with
     `THE_ONE_REQUIRE_WEBKIT=1`) passes through `run-tests.sh` before the recording run.
4. **Per-test keying is right.** Unit tests, with no browser and with stubbed pages, env and
   `FixtureDef`s, cover:
   - the hash key and its `node.json`, including a 300-character parametrized node id;
   - the logfinish take with `PYTEST_CURRENT_TEST` unset, keyed by the hook's `nodeid`;
   - the suffix stripping;
   - the scope stack: function, module, nested `getfixturevalue`, and the empty-stack
     default;
   - a module-scoped spawn keyed by file with a file-level `shared-server` mark;
   - the key resolved at take time, with page coverage split at logfinish across two tests on
     one page;
   - the outcome via `logreport`;
   - per-test against per-file marks;
   - the grain header, and `build` refusing the other grain.
5. **The recording run.** `make test-map-per-test` builds `per-test.json.gz`. The flight log
   records:
   - in-scope and excluded file counts, with the reasons for exclusion;
   - tests recorded against the `--collect-only` count;
   - function-scoped against `shared-server` tests;
   - failed and incomplete tests;
   - wall time and load;
   - the store size and the shortlister's peak memory, against the targets.

   **Falsifiable spot check:** for three named flow tests from different files, name the route
   handler (file and function) the test's name implies, and show it is in that test's
   distinctive server usage and absent from at least one of the other two.
6. **The shortlister.**
   - Unit tests on a synthetic store cover:
     - each class (`startup-only` and `browserless` with an empty distinctive set; `contained`
       only with a non-empty set and both kinds covered; `union` covering every element);
     - `near` (within 2% and 20 ids) against a miss just outside it;
     - each exclusion (base-id grouping, engine variants, `incomplete`, failed, skipped,
       `shared-server` by JS only, smoke);
     - the floor, with `shared-server` and skipped tests left out of its count;
     - the cover size never above three, and never the candidate or its siblings.
   - Falsified: the engine-variant exclusion, the smoke rule, and the "non-empty distinctive"
     requirement of `contained`.
7. **The shortlist report** exists, as above.
   - If candidates of every class other than `keep` hold under 5% of in-scope test time, say
     so first. That is the flight's divert criterion.
   - The split inputs are stated against the trigger.
8. **`--durations-from`.**
   - A unit test shows the replay (b) estimate changing when a file's junit time changes.
   - Run it once with the baseline junit dir, and record the replay (b) summary (DD7's
     "before").
9. **No regressions.**
   - `THE_ONE_TEST_NETNS=1 make test-unit` passes. Known flake: the PTY round-trip timing
     test, re-run alone.
   - ruff is clean.
   - `tests/browser/conftest.py` stays under 800 lines.
   - The new modules stay under 800 lines.
   - The browser check is criterion 3's un-recorded WebKit lane plus the recording run.
     Failures in the recording run are triaged; a known squawk 0467 flake re-runs alone. The
     full gate runs at the flight's end (DD9).

## Verification Steps

- Criteria 1, 2, 5, 7 and 8: command output and the flight log.
- Criteria 3, 4 and 6: unit tests named per criterion, with falsification reported. Criterion
  3's lane run: its `PARALLEL_RESULT` or lane log line.
- Criterion 9: command output.

## Implementation Guidance

Order the work so that the long recording starts as early as possible.

1. **Check the map, and add `baseline`** (criteria 1 and 2).
2. **The recorder's per-test mode, the conftest hooks and `record --per-test`**, with their
   unit tests (criteria 3 and 4). Then run the un-recorded WebKit lane (criterion 3).
3. **Start the recording run** in the background, after `uptime` and `ps` show a 1-minute load
   below about 1.0. Run nothing else on the host meanwhile, except editing and the unit tests
   of pure-Python modules that need no browser. Expect 40 to 60 minutes or more for about
   200 files.
4. **While it runs:** write the per-test store builder, the shortlister and
   `--durations-from`, and test them against synthetic stores.
5. **When the recording ends**, read its result. Then build the store, run the shortlister,
   do the spot check, and write the report and the flight log. Run `make test-unit` last,
   never during the recording.

## Edge Cases

- **A test that spawns two servers** (a restart): both data files key to the same test hash and
  merge. Correct.
- **A spawn in a test body** (a direct `_spawn_app`, or a restart): there is no fixture on the
  stack, so it counts as function scope, keyed to the test.
- **A flow test with no page** (Playwright request context only): its JS is empty. If its
  distinctive server set is empty too, it is `startup-only`/`browserless`; otherwise it is a
  `browserless` hint.
- **A popup:** keyed to the current test when taken.
- **A file with both a module-scoped server and function-scoped tests:** each spawn is keyed by
  its own scope.
- **Browser lanes run one pytest process per lane** (no xdist). The logfinish take covers that
  process's pages.

## Citation Audit

Verified at Leg 1 design (2026-12-08) against `3daba587`, with the design review's
corrections:
- the recorder line numbers above;
- `conftest.py` :113, :126, :130, :298, :334, :340, :358, :548, :555, :594-596;
- `__main__.py` `cmd_record` :48-85;
- `build.py` :109;
- `run-tests.sh` :108, :430-447, :489;
- `Makefile` :244;
- the direct `_spawn_app` callers and the module-scoped fixtures listed under Inputs.
