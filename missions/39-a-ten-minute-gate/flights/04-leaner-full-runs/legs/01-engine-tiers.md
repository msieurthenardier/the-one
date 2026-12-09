# Leg: engine-tiers

**Status**: completed
**Flight**: [Leaner Full Runs](../flight.md)

## Objective

Let one environment variable choose the browser engines, make the local gates Chromium-only,
add `make gate-release` for both engines, and have the selector run both engines for changes
that can break WebKit. Fix squawk 0482 and give the test map a durable, pool-on duration
source in the same leg.

## Context

- Flight DDs: DD1 (engine variable and wiring), DD2 (budgets stay both-engine readings), DD4
  (squawk 0482), DD7 (selector durations; map records Chromium only), DD9 (engine-harness
  changes run both engines), DD10 (the WebKit fallback if CI stays down; **not** applied in this
  leg, only documented as the closing leg's call), and the flight's docs list.
- Operator decisions: WebKit in CI, at release and at mission end; dependency bumps run both
  engines; the full-suite bar is the browser `PARALLEL_RESULT total` of a quiet
  `gate-release`.
- **No browser behavior changes for a caller that does not opt in.** Unset
  `THE_ONE_TEST_ENGINES` means both engines everywhere (bare `run-tests.sh`, CI, pytest).
- Leg 2 (`combined-harness`) follows and its full both-engine run gates this leg's browser
  behavior (see Verification). This leg's own gate is a deliberate exception to "a leg closes
  on `make gate`" (`the_one/agents.md:3709`): under DD9 that gate would itself be a full
  both-engine run, which Leg 2 runs anyway (Flight 3 precedent).

## Inputs

- `main` at `1e6f00c7` plus the Flight 4 design commit `fd6f0b16`, on branch
  `flight/04-leaner-full-runs`.
- The quiet planning reading's logs (scratchpad `f4base/pool-on/`, ephemeral).

## Outputs

- `tests/browser/_ui_engines.py`: `engines_from_env(env)` and `ENGINES` built from it.
- `tests/browser/test_flow_agents_scale.py`: the direct WebKit test skips when WebKit is not
  among the engines.
- `scripts/run-tests.sh`: reads and validates the variable; `THE_ONE_REQUIRE_WEBKIT` and the
  `webkit=required` plan marks only when WebKit is among the engines; engines shown in `--plan`
  and in the `PARALLEL_RESULT` line; `--help` text.
- `Makefile`: `THE_ONE_TEST_ENGINES ?= chromium` (not exported), per-recipe wiring,
  `gate-release`, `TEST_MAP_DURATIONS`, help text.
- `ci/tasks/browser.yml`: `THE_ONE_TEST_ENGINES=chromium,webkit` explicitly.
- `scripts/test_map/rules.py`, `select.py`, `render.py`: the `ENGINE_HARNESS` set, the
  path-only engines pass, `engines` and `engines_reason` in JSON, a comment line in the
  selection file, a line in `explain`.
- `scripts/standard_gate.sh`: runs the engines the selection asks for; its crash fallback runs
  both engines.
- `tests/browser/_app_pool.py`: squawk 0482's fix.
- Tests: `tests/test_ui_engines_policy.py`, `tests/test_run_tests_lanes.py`,
  `tests/test_standard_gate.py`, `tests/test_test_map*.py` (whichever file holds selector
  tests), `tests/test_browser_app_pool.py`.
- Docs: CLAUDE.md (Commands, Testing), `the_one/agents.md` ("Gate tiers (M39 F1)", the lanes
  and budgets section, "Warm app pool (M39 F3)", "Release workflow (M32 F4)" at about line
  3189, "Which gate closes what" at about 3709), `CONTRIBUTING.md`, `README.md`,
  `.github/pull_request_template.md`, `.flightops/agent-crews/leg-execution.md`,
  `.flightops/agent-crews/flight-debrief.md`.
- `squawks/0482-app-pool-take-leaks-claimed-server-if-refill-raises.md` (today `open`, with a
  suggested "fill before `_claim`" approach): the Developer sets status `in-progress` and writes
  the corrective action (try/except and release, **not** fill-before-claim, which leaks the
  popped spare and reorders the fallback and direct branches) and the verification. The Flight
  Director completes it at the flight commit.

## Acceptance Criteria

1. [ ] **`engines_from_env(env)`** in `tests/browser/_ui_engines.py` returns `["chromium",
   "webkit"]` when `THE_ONE_TEST_ENGINES` is absent (`name not in env`, not truthiness); parses
   a comma list (whitespace around names trimmed, order normalised to `chromium` before
   `webkit`, duplicates removed); raises `ValueError` naming the variable for a set-but-empty
   value, an empty element (`chromium,,webkit`), a name that is not exactly lowercase
   `chromium` or `webkit` (so `Chromium` and `firefox` are rejected). `ENGINES =
   engines_from_env(os.environ)` at import. Unit tests cover every case.
2. [ ] **A Chromium-only run collects no WebKit params and launches no WebKit.** With
   `THE_ONE_TEST_ENGINES=chromium`, `--collect-only` of `contracts-controls` and `layout`
   shows no `[webkit` id, and the default collects both. `test_flow_agents_scale.py::
   test_filter_keystroke_cost_webkit_reported` skips with a reason naming the variable when
   WebKit is not among the engines.
3. [ ] **`run-tests.sh`** validates the variable with the same rules as criterion 1 (unset is
   both, set-but-empty is an error via `${VAR+x}`, unknown names are an error, exit 2 with a
   message). `--help` exits before validation; every other mode (`--list`, `--lane`,
   `--parallel`, `--plan`, plain) validates first. `THE_ONE_REQUIRE_WEBKIT=1` is given to a
   child, and `webkit=required` printed in `--plan`, only when WebKit is among the engines.
   `--plan` and the `--parallel` run header print an `engines: <list>` line (not the single
   `--lane` banner). Both `PARALLEL_RESULT` lines gain `engines=<list>` **before** `failed=`
   (so `ci/tasks/browser.yml:80`'s `s/^PARALLEL_RESULT .* failed=//p` still extracts the failed
   lanes). One test pins that the bash and Python parsers agree on a table of about 8 inputs
   (unset, `chromium`, `webkit,chromium`, `chromium,webkit,chromium`, empty, `chromium,,webkit`,
   `Chromium`, `firefox`), using `--lane <lane> --list` per row for speed. The `--help` text,
   the comments at `run-tests.sh:124-126`, `:330` and `:638`, and the plan header are updated.
4. [ ] **Make**: `THE_ONE_TEST_ENGINES ?= chromium` is a plain Make variable with no `export`
   (a Make-level default is then not exported; a value from the caller's shell or command line
   is, by GNU make's rules, which is harmless and is what criterion 5 tests). The
   `test-browser`, `test-map` and `test-map-per-test` recipe lines and the `gate` recipe's
   `standard_gate.sh` line pass `THE_ONE_TEST_ENGINES=$(THE_ONE_TEST_ENGINES)`. A new
   `gate-release` target runs `test-unit`, then `$(MAKE) test-browser
   THE_ONE_TEST_ENGINES=chromium,webkit` (command-line override). `make help` describes
   `gate-full` as Chromium-only and `gate-release` as both engines. `make -n gate-release |
   grep -c 'THE_ONE_TEST_ENGINES=chromium,webkit'` is at least 1, and `make -n gate-full`
   shows `THE_ONE_TEST_ENGINES=chromium` on the browser line.
5. [ ] **`make test-unit` passes with `THE_ONE_TEST_ENGINES` set in the calling shell**
   (`THE_ONE_TEST_ENGINES=chromium make test-unit`). Today only `_run_parallel`
   (`tests/test_run_tests_lanes.py:427-430`) strips anything: `_list` (`:54`, used by `_plan`)
   passes no `env=`, `_plan_timeout` (`:369`) strips only `TEST_TIMEOUT`, and the `--lane` run
   at `:675-687` passes `**os.environ`. Add one shared `_clean_env()` that drops
   `THE_ONE_TEST_ENGINES` and `THE_ONE_REQUIRE_WEBKIT`, and use it in all four (and in
   `tests/test_smoke_set.py:30`'s `run-tests.sh --lane X --list` call). Extend `FAKE_PYTHON`
   (`:398-404`) to record `THE_ONE_TEST_ENGINES` too. New engine-aware variants pass the value
   explicitly and pin: a Chromium-only `--plan` has no `webkit=required` rows and an
   `engines: chromium` line; a Chromium-only `--parallel` child has no `THE_ONE_REQUIRE_WEBKIT`
   and inherits `THE_ONE_TEST_ENGINES=chromium` unchanged; with the variable stripped, today's
   rows are unchanged.
6. [ ] **CI**: `ci/tasks/browser.yml` exports `THE_ONE_TEST_ENGINES=chromium,webkit` beside
   `THE_ONE_REQUIRE_WEBKIT=1`, still runs `--parallel 1` (Leg 4 changes that), and the CI pin in
   `tests/test_run_tests_lanes.py` (`test_ci_browser_task_runs_every_lane_through_parallel_1`)
   also asserts the engine variable.
7. [ ] **Selector engines (DD9).** `rules.py` defines `ENGINE_HARNESS`: `tests/browser/_ui_engines.py`,
   `tests/browser/conftest.py`, `scripts/setup-webkit-userland.sh`, `scripts/run-tests.sh`,
   `Makefile`, `pyproject.toml`, `uv.lock` (and Leg 2's document builder module, if it adds
   one; Leg 2 adds it to this tuple). Most of these are already in `HARNESS` (FULL);
   `scripts/setup-webkit-userland.sh` is not, so it gives both engines over an ordinary
   selection. After `_select`, `select()` runs a path-only pass over the **unfiltered** change,
   taken before `source_only` and `only` filter `change.files`. The change is computed once:
   `_select` keeps its unfiltered file list on `sel` (a private field, not in the JSON), and the
   pass calls `diff.compute_change` itself only when `_select` returned before computing it (no
   map), so the backtest (`backtest.py:47`, one `select()` per case) pays no extra git calls.
   If any changed path matches,
   `sel.engines = ["chromium", "webkit"]` and `sel.engines_reason` names the first matching
   path(s); if the change cannot be computed, both engines with that reason; otherwise
   `sel.engines is None` (the caller's default). This holds even when `_select` returned early
   or raised (FULL by `select()`'s fail-safe)
   (FULL rule, no map, unmapped path). `as_json` adds `engines` and `engines_reason`; the
   selection file adds only a `# engines: chromium,webkit (<reason>)` comment line, emitted in
   `_header` (before any `FULL` line, which a pin at `test_test_map_select.py:518` reads as the
   last line); `explain` prints the engines. `render.py`'s format docstring stays true. Pins
   (in a new test file if `test_test_map_select.py`, 947 lines, would grow much): `Makefile`
   plus `_ui_engines.py` gives both engines (ordering); a no-map selection touching
   `_ui_engines.py` gives both; `uv.lock` alone gives both; `scripts/setup-webkit-userland.sh`
   alone gives both over a non-FULL selection; an ordinary change (for example one
   `static/js/areas/...` file) gives `None`; every non-glob `ENGINE_HARNESS` entry exists on
   disk (Leg 2's future module excepted by name).
8. [ ] **`standard_gate.sh`** reads `engines` from the JSON it already parses (`.get`, so old
   payloads still work), prints `standard gate: both engines (<reason>)` when set, and runs the
   runner with `THE_ONE_TEST_ENGINES=<joined>`; otherwise it passes the inherited value. Its
   crash fallback (`standard_gate.sh:27-31`) runs with `THE_ONE_TEST_ENGINES=chromium,webkit`.
   `tests/test_standard_gate.py`'s stub runner records its env, and new tests pin: engines
   set gives the env; engines absent leaves the env as inherited; a crashing selector runs
   both engines.
9. [ ] **Squawk 0482.** `Pool.take` (`tests/browser/_app_pool.py`) wraps its `self.fill()`
   in `try/except BaseException`: on an exception it calls `self.release(proc, base_url)` on the
   result it produced (claimed, fallback or direct), then re-raises. Unit tests in
   `tests/test_browser_app_pool.py` pin the claimed, fallback (`h.bad`) and direct-spawn paths:
   after the raise, the produced server's base URL is in `h.unregistered` and its process is on
   `pool.dying` with SIGTERM sent. (`Harness.spawn` does not call `register`, so the direct
   path asserts the release, not a registration.) Use a `start` that raises on its Nth call to
   make the refill fail. Each new test falsified (removing the `except` makes it fail).
10. [ ] **Map durations (DD7).** `make test-map` passes `--durations-from
    $(TEST_MAP_DURATIONS)` when `TEST_MAP_DURATIONS` is non-empty (and nothing otherwise).
    `make test-map` and `make test-map-per-test` run Chromium only through criterion 4.
11. [ ] **Docs** say, consistently:
    - Every `gate-full` mention found by `grep -n "gate-full"` in CLAUDE.md, `the_one/agents.md`
      (including `:3073`, `:3108`, `:3189`, `:3709`), `CONTRIBUTING.md` (`:49` Bash 4 list gains
      `gate-release`, `:55`), `README.md`, the PR template and `.flightops/agent-crews/` is
      checked and changed where it means "release, mission end or budget reading". In
      particular:
    - CLAUDE.md "Commands": `make gate-full` is Chromium-only; `make gate-release` (unit, then
      every lane in both engines) is for a release, a mission's last flight and lane budget
      readings; `THE_ONE_TEST_ENGINES`. "Testing": the standard gate runs Chromium only unless
      the selector names both engines (engine harness, dependency changes); WebKit runs in CI on
      `main` and at `gate-release`; the Gates (M39) and quiet-host lines name `gate-release`.
    - `the_one/agents.md`: "Gate tiers (M39 F1)" (engines, DD9's set, map durations from a
      pool-on Chromium-only junit, `TEST_MAP_DURATIONS`, the durable copy in
      `the-one-test-map/f4-closing-chromium/`); the lanes and budgets section (budgets are
      both-engine readings from `gate-release`); "Warm app pool (M39 F3)" (the contracts lanes
      gain nothing because they use the module-scoped `engine_browser` harness, not the pooled
      fixtures); "Release workflow (M32 F4)" (a release closes on `gate-release`); "Which gate
      closes what" (mission's last flight and release: `gate-release`).
    - `CONTRIBUTING.md:55`, `README.md:228`, `.github/pull_request_template.md:10`: a harness
      change needs `make gate` (the tooling picks FULL and the engines); a release needs
      `make gate-release`.
    - `.flightops/agent-crews/leg-execution.md:78,83,100` and `flight-debrief.md:55,75`:
      `gate-release` for a mission's last flight, a release and budget readings.
    - `run-tests.sh --help`: the variable, and that budgets are both-engine readings.
    - One line (CLAUDE.md or agents.md): a caller's exported `THE_ONE_TEST_ENGINES=chromium`
      does not override the selector's both-engines ask in `make gate`.
12. [ ] **Guards stay green**: `make test-unit` passes (expected skip count 15 under
    `THE_ONE_TEST_NETNS=1`); `ruff check` and `ruff format --check` clean;
    `tests/test_python_module_size.py` passes (no module over its ceiling).

## Verification Steps

- Criterion 1, 5, 7, 8, 9: `make test-unit` (run once more with `THE_ONE_TEST_ENGINES=chromium`
  exported); the named new tests by file with `-x --timeout 60`.
- Criterion 2: `THE_ONE_TEST_NETNS=1 THE_ONE_TEST_ENGINES=chromium PYTHON=.venv/bin/python bash
  scripts/run-tests.sh --lane contracts-controls --collect-only -q | grep -c '\[webkit'`
  gives 0; the same without the variable gives a positive count; the same for `layout`.
  No browser is launched by `--collect-only`.
- Criterion 3: `bash scripts/run-tests.sh --parallel 3 --plan` with the variable unset,
  `chromium`, `chromium,webkit`, empty and `firefox`.
- Criterion 4, 10: `make -n gate-full`, `make -n gate-release`, `make -n test-map
  TEST_MAP_DURATIONS=/x`, `make -n test-map`.
- Criterion 7, 8: `python -m scripts.test_map select --explain` on the working tree (it touches
  the Makefile and `_ui_engines.py`, so FULL with both engines).
- **No browser lane run is required in this leg, and do not run `make gate`** (with this diff
  it would be a FULL both-engine run, which Leg 2 runs anyway). Leg 2's `make gate-release`
  and Chromium-only contracts/layout runs gate both legs' browser behavior; the leg records
  that deferral in the flight log.

## Implementation Guidance

1. **`_ui_engines.py`.** Add `ENGINES_ENV = "THE_ONE_TEST_ENGINES"`, `ALL_ENGINES =
   ("chromium", "webkit")` and the pure `engines_from_env(env: Mapping[str, str]) ->
   list[str]` next to `webkit_policy`; keep `ENGINES` a module-level list (the module-scoped
   `engine_browser` params read it at import). Update the module docstring's env list.
2. **`test_flow_agents_scale.py`.** At the top of `test_filter_keystroke_cost_webkit_reported`,
   `pytest.skip(...)` when `"webkit" not in _ui_engines.ENGINES`, before any launch.
3. **`run-tests.sh`.** One `parse_engines` function near the other helpers, called once at
   startup in every mode (lane, parallel, plain), that sets `engines_list` and `engines_webkit`
   (0/1) or exits 2. Gate `want_webkit` (`:640-656`), `smoke_webkit` (`:469-500`) and the plan's
   `wk` marks (`:523`, `:526`) on `engines_webkit`. The variable is inherited by the children
   unchanged (they are `run-tests.sh --lane` runs that pytest imports `_ui_engines` under).
   Insert `engines=$engines_list` before `failed=` in both `PARALLEL_RESULT` echoes (`:594`,
   `:729`).
4. **Parser parity test.** A table of inputs run through `engines_from_env` and through
   `run-tests.sh --parallel 3 --plan` (reading the `engines:` line or the exit code).
5. **Makefile.** Variable near the other `?=` settings with a comment pointing to CLAUDE.md;
   per-recipe passing; `gate-release` beside `gate-full`; `TEST_MAP_DURATIONS ?=` and
   `$(if $(TEST_MAP_DURATIONS),--durations-from $(TEST_MAP_DURATIONS))` on the `test-map` line.
6. **Selector.** `ENGINE_HARNESS` tuple in `rules.py` beside `HARNESS`. In `select.py`,
   `Selection` gains `engines: list[str] | None = None` and `engines_reason: str = ""`; a helper
   `_engines(repo, range_spec, sel)` runs after `_select` inside `select()`'s `try`, with its own
   `try/except` so an error in it sets both engines (fail safe) without discarding the
   selection. `set_full` must not reset `engines`. Check the backtest (`backtest.py`) callers of
   `select()` still work (they ignore the new fields).
7. **`render.py` and `standard_gate.sh`** as in criteria 7 and 8. In `standard_gate.sh`, have
   the inline Python print the engines (a second output line or a separate small `-c`) so bash
   can set `THE_ONE_TEST_ENGINES` for the runner call only.
8. **Squawk 0482** as in criterion 9. Read the squawk file first; record the corrective action
   and verification there, status `in-progress`.
9. **Docs** last, per criterion 11. Keep CLAUDE.md additions to a line or two each (squawk
   0397: CLAUDE.md is not for per-feature paragraphs).

## Edge Cases

- **`THE_ONE_TEST_ENGINES=webkit`** (WebKit only) is valid: it runs only the engine-param tests'
  WebKit half; non-engine tests still use Chromium through `page`. Allowed, not used by any
  target; documented as a debugging aid.
- **`THE_ONE_REQUIRE_WEBKIT` set by a caller** while engines are Chromium-only: harmless (no
  WebKit params); `run-tests.sh` does not add it, and does not strip a caller's own.
- **The map recorder** (`scripts/test_map/__main__.py:94-107`) inherits the Make value through
  the `test-map` recipe; a direct `python -m scripts.test_map record` run inherits the shell's
  (unset means both). Documented, not forced.
- **Selection with `--range`** (`GATE_SELECT_ARGS`): the engines pass uses the same
  `range_spec`.
- **`select --json` consumers**: `backtest.py` and `tests/test_test_map*.py` check keys with
  `>=` or read their own keys; verify, do not assume.
- **Make variable set to empty on the command line** (`make gate THE_ONE_TEST_ENGINES=`): the
  runner errors (set but empty). Acceptable and loud.

## Files Affected

- `tests/browser/_ui_engines.py`, `tests/browser/test_flow_agents_scale.py`,
  `tests/browser/_app_pool.py`
- `scripts/run-tests.sh`, `scripts/standard_gate.sh`, `scripts/test_map/rules.py`,
  `scripts/test_map/select.py`, `scripts/test_map/render.py`
- `Makefile`, `ci/tasks/browser.yml`
- `tests/test_ui_engines_policy.py`, `tests/test_run_tests_lanes.py`,
  `tests/test_standard_gate.py`, the selector test file(s), `tests/test_browser_app_pool.py`
- CLAUDE.md, `the_one/agents.md`, `CONTRIBUTING.md`, `README.md`,
  `.github/pull_request_template.md`, `.flightops/agent-crews/leg-execution.md`,
  `.flightops/agent-crews/flight-debrief.md`
- `squawks/0482-app-pool-take-leaks-claimed-server-if-refill-raises.md`

## Citation Audit

Checked against the working tree at `fd6f0b16`:

- `tests/browser/_ui_engines.py:52` — `ENGINES = ["chromium", "webkit"]`; `:136`
  `engine_browser` is `scope="module", params=ENGINES` — verified
- `tests/browser/test_flow_agents_scale.py:118` — `test_filter_keystroke_cost_webkit_reported`
  launches WebKit via `_ui_engines._launch` at `:127` — verified
- `scripts/run-tests.sh:420` `webkit_lane()`; `:469`/`:500` `smoke_webkit`; `:523`/`:526`
  plan `wk` marks; `:640-656` `want_webkit` and `THE_ONE_REQUIRE_WEBKIT=1`; `:594` and `:729`
  the two `PARALLEL_RESULT` echoes (`... lanes=... failed=...`) — verified
- `ci/tasks/browser.yml:70` exports `THE_ONE_REQUIRE_WEBKIT=1`; `:80` parses `failed=` with
  `s/^PARALLEL_RESULT .* failed=//p` — verified
- `Makefile:239` `test-browser`, `:244-246` `test-map`, `:249-251` `test-map-per-test`,
  `:255-258` `gate`, `:261-263` `gate-full` — verified
- `scripts/standard_gate.sh:27-31` crash fallback; the inline Python reads `files`, `lanes`,
  `smoke`, `reason`, `full`, `warnings` — verified
- `scripts/test_map/rules.py:92-105` `HARNESS`; `:108` `full-suite-harness` rule — verified
- `scripts/test_map/select.py:25` `Selection`; `:41` `set_full` resets files and smoke only;
  `:78` `select()` wraps `_select` in `try/except` and fails to FULL; `:240-246` early returns
  (no map, `change.full_reason`) — verified
- `scripts/test_map/render.py:1-8` format docstring (comment lines allowed); `:36` `as_json`;
  `:56` `explain` — verified
- `tests/test_run_tests_lanes.py:352` `_plan`, `:368` `_plan_timeout` (strips only
  `TEST_TIMEOUT`), `:416-430` `_run_parallel` (strips `THE_ONE_REQUIRE_WEBKIT`,
  `RUN_TESTS_SELECT_FILE`), `:707` the CI-task pin — verified
- `tests/browser/_app_pool.py:123-140` `take()`: the three branches, then an unguarded
  `self.fill()`; `:167` `release(proc, base_url)` — verified
- Doc lines: CLAUDE.md:61, :132, :141; `.flightops/agent-crews/leg-execution.md:78,83,100`;
  `flight-debrief.md:55,75`; `CONTRIBUTING.md:55`; `README.md:228`;
  `.github/pull_request_template.md:10` — verified
