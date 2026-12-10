# Leg: capped-gate

**Status**: completed
**Flight**: [Picking and running the hundred](../flight.md)

## Objective
Make `make gate`'s browser half the capped selection:
- `scripts/standard_gate.sh` runs `select --cap 100 --query="$QUERY"`, prints what it picked,
  prints the FULL message on a FULL change, and falls back to the floor alone on a crash (never
  the full suite);
- `make gate QUERY='...'` hands the query through intact;
- the approved floor is in place and `smoke` is retired with its consumers;
- the full and release gates are pinned to run everything;
- the crew's query step is in `.flightops/agent-crews/leg-execution.md`;
- the docs are updated, squawk 0491 is closed, and the gates and the DD15 reading are run.

## Context
- **Flight DDs:**
  - DD9 (the floor marker and `smoke` retirement);
  - DD10 (engines);
  - DD11 (the capped file and the runner);
  - DD12 (wiring, the FULL message, the fallback, `make gate QUERY`, the full-suite pin, docs);
  - DD13 (the crew's query step);
  - DD15 (the quiet reading).
- **The operator's checkpoint** (2026-12-10, `../floor.md`, "Operator decisions"):
  - the failed replay bar is accepted: the cap is a ceiling, and `make gate-full` before merge
    stays the safety net;
  - the floor is kept as proposed, plus both flagged contracts;
  - markdown keeps the sorted-first payload;
  - `hits` is the step-2 default (`cap.STEP2_ORDER = "hits"`, already the value);
  - the query constants and step 4's scope are kept.
- **Already built (Legs 1-3, uncommitted in the tree):**
  - `select --cap N [--query=TEXT]` (`scripts/test_map/__main__.py::_select_capped`) exits 1
    when the cap stage fails, and prints `cap_render.as_json` with `--json`. That JSON holds
    `selection`, `engines`, `query`, `full`, `full_reason`, `counts`, `warnings`, `picks` and
    `children`.
  - `python -m scripts.test_map floor [--output F]` writes the floor-alone capped file.
  - `run-tests.sh --parallel 3 --select <capped file>` runs `capped-1..3`. The file's
    `# engines:` line wins over `THE_ONE_TEST_ENGINES`, with a warning when they differ.
  - The floor guard lives in `tests/test_smoke_set.py` beside the smoke checks.
  - The `floor` marker is registered in `pyproject.toml` beside `smoke`.
- **Today's gate** (`scripts/standard_gate.sh`, 74 lines):
  - it runs `select --output --json` and keys off the exit code;
  - a crash runs the **full** suite under both engines;
  - it prints `d["smoke"]` counts;
  - it runs `--select "$sel"` under the selection's engines.
- **`tests/test_standard_gate.py`** (145 lines, stub runner). Two tests pin the old crash
  behaviour: `test_selector_crash_runs_the_full_browser_suite` and
  `test_a_crashing_selector_runs_both_engines`.
- **The Makefile `gate` recipe:** `PYTHON=$(PY) THE_ONE_TEST_ENGINES=$(THE_ONE_TEST_ENGINES)
  GATE_SELECT_ARGS="$(GATE_SELECT_ARGS)" bash scripts/standard_gate.sh`.
- **`smoke` today:**
  - 26 browser files carry `@pytest.mark.smoke`;
  - the selector's consumers: `Selection.smoke`, `_smoke`, `smoke_empty_note`, `estimate()`'s
    smoke argument, `testfiles.smoke_ids` and its AST helpers;
  - output: `render.py`'s smoke lines and JSON keys, the `smoke` column of `backtest.py`'s
    table, and `standard_gate.sh`;
  - tests: `tests/test_smoke_set.py`'s smoke checks and `tests/test_test_map_select.py`'s
    smoke cases.
- **What stays (DD9):**
  - the rule action `("smoke",)` in `rules.py`;
  - `_Collector.smoke` and `Selection.smoke_reasons`, which now feed `floor_trigger`;
  - the runner's `selected-smoke` child and its pins;
  - `record_per_test.smoke_check` (unrelated: a recording sanity check).

## Inputs
- Legs 1-3 landed in the tree; `../floor.md` with the operator's decisions.

## Outputs
- The capped standard gate, the floor guard renamed, `smoke` retired, the pins, the crew query
  step, the docs, squawk 0491 closed, the gate and DD15 readings in the flight log.

## Acceptance Criteria

### A. The approved floor
- [x] **A1. The two flagged contracts join the floor** as new `AREAS` entries in
  `tests/browser/_floor.py`, each with a one-line comment:
  - `chart-corpus` on `test_ui_chart_contract.py::test_parse_accepts_every_valid_corpus_file_and_refuses_with_the_exact_sentence`;
  - `api-errors` on `test_ui_api_errors.py::test_field_errors_tools_shape` and on
    `test_fetch_json_error_properties` (default `cases`: sorted-first per engine).
- [x] **A2.** (36 items both engines, 26 Chromium; collect 3.1 s) The floor guard passes: every entry has a mark, and the floor is at most 40 items
  under both engines. Record the new count (expected 36; 18 under Chromium alone) and its
  seconds (run the guard with `-s`: it prints its collect time only then).
- [x] **A3.** The markdown marks keep the sorted-first payload (no change). No other floor mark
  moves.

### B. `smoke` retired (DD9)
- [x] **B1. Removed:**
  - every `@pytest.mark.smoke` in `tests/browser/` (26 files);
  - the `smoke` marker in `pyproject.toml`;
  - `testfiles.smoke_ids` and the AST helpers only it uses;
  - in `select.py`: `Selection.smoke`, `smoke_empty_note`, `_smoke`, and `estimate()`'s smoke
    argument;
  - `render.py`'s smoke node-id lines and the `smoke` JSON key. **`Selection.smoke_reasons`
    stays as an attribute** (DD9; it feeds `floor_trigger`, and `per_test_resolve.py` and
    `usage.py` use `Resolution.smoke_reasons`). Only its output is renamed: the JSON key
    `smoke_reasons` → `floor_reasons`, and the explain heading `smoke reasons:` → `floor
    reasons:`. Update their pins;
  - `backtest.py`'s smoke column;
  - `standard_gate.sh`'s `d["smoke"]`.
  - Reword the comments and docstrings that describe the smoke set: `select.py`'s
    `floor_trigger` comment (lines 47-48), `rules.py`'s docstring (line 11), and `testfiles.py`
    (line 1) and `backtest.py` (line 14).
- [x] **B2. Kept:**
  - the `rules.py` action `("smoke",)`, `_Collector.smoke`, `smoke_reasons` (as attributes);
  - `selected-smoke` and its pins;
  - `record_per_test.smoke_check`;
  - unrelated smoke tests and targets: `tests/test_windows_smoke.py`,
    `tests/browser/test_smoke.py`, `tests/test_evals_run_smoke.py`, `_ui_engines.py::_smoke`,
    `scripts/smoke_runtime_caches.sh` and `make smoke-runtimes`, and MCP and provider "smoke"
    tests;
  - sample source strings using `@pytest.mark.smoke` as arbitrary mark text in
    `tests/test_test_history_bodies.py` and `tests/test_test_history_catalog.py`.

  After the change, `grep -rnE 'mark\.smoke|smoke_ids|smoke_empty_note|_smoke\(|sel\.smoke\b|"smoke"|smoke set|plus smoke' scripts/ tests/ pyproject.toml Makefile CLAUDE.md CONTRIBUTING.md the_one/agents.md .flightops`
  finds only the kept items above. The flight log records the result.
- [x] **B3. The guard is renamed, not deleted:** `tests/test_smoke_set.py` becomes
  `tests/test_floor_set.py` by `git mv`. Its smoke checks are deleted, and the floor checks stay.
  Its docstring and `_floor.py`'s docstring name the new file.
- [x] **B4. The select and tuning tests:**
  - `tests/test_test_map_select.py`'s smoke cases are inverted to assert `floor_trigger` (and
    the reason text), and renamed, not deleted. For example,
    `test_a_function_no_test_ran_selects_smoke_only` becomes `..._triggers_the_floor_only`.
  - Its reads of `sel.smoke` (lines 518 and 621) and the JSON-key pin (about line 943) are
    updated.
  - Its `SMOKE_SRC`/`smoke_ids` cases (about lines 831-909) are deleted along with the function
    they test.
  - `tests/test_test_map_tuning.py`'s `sel.smoke == []` assertions (lines 132, 298 and 303) are
    updated. Its `smoke_reasons` uses (the `smoke_only()` helper) stay, since the attribute
    stays. The helper may be renamed `floor_only()`.

### C. The gate (DD12)
- [x] **C1. `standard_gate.sh`:**
  - It calls `"$PYTHON" -m scripts.test_map select --cap 100 --output "$sel" --json
    ${GATE_SELECT_ARGS:-}`. When `QUERY` is set and non-empty, the call also gets one argument,
    `--query="$QUERY"`. The query is never interpolated into anything else.
  - It reads the JSON with one small `"$PYTHON" -c` block that takes the JSON's path as
    `argv`, as today.
  - **Values for the shell:** the block writes the item count, the engines and the FULL flag to
    separate files under `$work`. The shell reads them with `read` or `$(<file)`, and never
    `eval`s output (the reason text is arbitrary).
  - The block prints:
    - each top-level warning, as `standard gate: warning: ...`. `capped.warnings` already
      includes the selection's, so `selection.warnings` is not printed;
    - `standard gate: capped: N item(s) of at most 100 (floor a, change b, in-file c, query d,
      score e)`;
    - `standard gate: engines: chromium` (or both, with the selection's `engines_reason`);
    - `standard gate: query: <text>` when the query is non-empty. With no query, the cap
      stage's no-query warning is already among the warnings: do not print it twice.
  - On a FULL change it prints `standard gate: FULL change (<reason>): this gate ran a capped
    set; run \`make gate-full\` before merge`, as the **last** line of the gate's output, after
    the runner, whatever the runner's exit code. It also prints it before the run.
  - **Zero picks, not FULL** (a no-op change): it prints `standard gate: no browser tests
    selected` and exits 0 without calling the runner.
  - **Zero picks on a FULL change** means the floor is missing. It prints the FULL line, then
    `standard gate: a FULL change selected no browser tests (the floor is missing)`, and exits 1
    without calling the runner.
  - It exports `THE_ONE_TEST_ENGINES` equal to the capped file's engines (the JSON's `engines`),
    so the file's header and the environment agree.
- [x] **C2. The fallback:**
  - When `select --cap` exits non-zero, or its JSON cannot be read, the gate prints `standard
    gate: the selector failed (exit N); running the floor alone`, writes the floor with
    `"$PYTHON" -m scripts.test_map floor --output "$sel"`, and runs it with
    `THE_ONE_FLOOR_CASES=1 THE_ONE_TEST_ENGINES=chromium,webkit`.
  - If `floor` also fails, the gate exits non-zero with `standard gate: the floor fallback
    failed (exit N)`.
  - It never runs the full suite. The gate's exit code is the runner's exit code (or the
    failure's).
  - The floor file already carries `# engines: chromium,webkit` and `# floor-cases`, and the
    file wins. The environment variables are kept anyway, matching the file, as a second
    statement of intent.
- [x] **C3. The test inversions:** `test_selector_crash_runs_the_full_browser_suite` →
  `test_selector_crash_runs_the_floor_alone`, and `test_a_crashing_selector_runs_both_engines` →
  `test_a_crashing_selector_runs_the_floor_under_both_engines`. Both are renamed in place, not
  deleted.
- [x] **C4. New gate tests** in `tests/test_standard_gate.py`, on the stub runner and a stub
  selector:
  - the floor fallback failing fails the gate and calls no runner;
  - the FULL message is the last line, also when the runner fails;
  - zero picks calls no runner and exits 0; zero picks on FULL exits 1;
  - the query reaches the selector as one argument, intact (an apostrophe, a double quote, a
    `$`, a leading `-`);
  - the exported engines equal the JSON's;
  - the per-step line is printed.
  - **The stub:** extend `fakepython` to branch on the subcommand (`select`, `floor` or
    `-c`). It logs the select call's argv NUL-separated, so a leading `-` or a multi-line query
    can be checked.
  - **Not in this file:** run the full browser suite. Keep the file under 800 lines.
- [x] **C5. `make gate QUERY='...'` (DD12).**
  - **The mechanism** (verified byte-safe at design review): the Makefile has `GATE_QUERY :=
    $(value QUERY)` and `export GATE_QUERY`, and the recipe hands it over inline as
    `QUERY="$$GATE_QUERY"`.
    - The inline form overrides make's own export of a command-line `QUERY`, which is
      expanded (`$PATH` → `ATH`).
    - `make -n` cannot show the bytes, so the test runs real `make`.
  - **The test:**
    - it writes a scratch dir under `tmp_path` holding the real Makefile's text plus two
      appended override rules, `test-unit: ; @true` and `_ensure-playwright: ; @true` ("overriding
      recipe" warnings are fine);
    - it symlinks `scripts` to the repo's;
    - it runs `make -C <dir> gate PY=<fakepython> QUERY='it'"'"'s "a" $PATH -x'` with
      `RUN_TESTS=<stub runner>`;
    - it checks that the stub selector's NUL-separated argv holds the query byte for byte;
    - it strips `MAKEFLAGS`, `MFLAGS`, `MAKELEVEL` and `THE_ONE_TEST_ENGINES` from the
      environment first.
  - Also test an empty `QUERY` (no `--query` argument). Verify that `standard_gate.sh` runs
    correctly from the symlinked dir.
- [x] **C6. The help text:** the `gate:` line's `##` help and `make help` say "unit tests in
  full, then at most 100 browser tests (floors, the code the change touches, then the query);
  QUERY='...' describes the change; a FULL change says to run gate-full before merge".

### D. The full-suite pin (mission criterion)
- [x] **D1. A new test** (in `tests/test_standard_gate.py`, or a small new file) runs `make -n
  gate-full` and `make -n gate-release`. `-n` runs the recursive `$(MAKE)` lines as dry runs, so
  nothing executes. The environment is cleared of `MAKEFLAGS`/`MAKELEVEL` first. The test
  checks:
  - the output's `scripts/run-tests.sh` browser line has `--parallel 3`, no `--select`, no
    `--cap`, and no `standard_gate`;
  - `GATE_SELECT_ARGS` appears nowhere.

  Pin on that line only: the unit recipe's `default-deselect` comment contains "select". The
  `--parallel 3 --plan` half is already pinned by
  `tests/test_run_tests_lanes.py::test_plan_lists_every_canonical_lane_once_with_a_numeric_budget`.
  The new test's docstring cites it, and nothing is duplicated.

### E. The crew's query step (DD13)
- [x] **E1. `.flightops/agent-crews/leg-execution.md`:**
  - **The Implement and Fix Review Issues prompts:**
    - before the gate, the Developer writes one plain-language query that says what the leg or
      fix changed and what could break;
    - it runs `THE_ONE_TEST_NETNS=1 make gate QUERY='...'`, in single quotes;
    - it copies the query and the gate's `capped:` line into its flight log entry;
    - on a FULL change it states that `make gate-full` is needed before merge.
  - **The Reviewer prompt:** checks each recorded query against the diff, and reports a query
    that names nothing the diff touches.
  - **The Flight Director's flight gate** (the review-fix commit) uses a query the FD writes
    from the legs' objectives.
  - The file keeps `## Crew`, `## Interaction Protocol` and `## Prompts`, each prompt in a
    fenced block.
  - **Where the edits go:**
    - The Interaction Protocol's standard-gate lines (73-74, including "plus smoke", and 96) are
      updated, not duplicated.
    - The Fix Review Issues prompt's gate line (356) is updated.
    - The Implement prompt has no gate line today, so it gains a short gate-and-query paragraph.

### F. Docs
- [x] **F1. Updated:**
  - CLAUDE.md's Commands line for `make gate` and its "Gates (M39)" bullet. Keep each short:
    CLAUDE.md points to agents.md.
  - `the_one/agents.md`:
    - "Gate tiers (M39 F1)": the selection-mode line (about 3071) and the smoke paragraph
      (about 3073), which becomes a floor paragraph;
    - the selector section (about lines 3717-3733): the usage line, the new-file rule, the
      Smoke paragraph, Estimate and blind spots;
    - the M40 test-history sections: the cap stage, `replay`, `floor` and the step-2 orders.
  - CONTRIBUTING lines 54-57. Line 57 ("a harness change needs only `make gate`: the tooling
    picks the full suite") becomes: a harness change gets a capped set, and `make gate-full` is
    needed before merge.
  - The `run-tests.sh` `--help` text wherever it names smoke (the `selected-smoke` child keeps
    its name).
  - Grep the docs for `smoke` and `plus smoke`; none remains outside the kept items and
    history.
- [x] **F2. The unmet mission criterion:** the flight artifact's "Contributing to Criteria"
  replay line gets an inline note: "unmet: the replay caught 2 of 10 under `hits` (operator
  accepted, 2026-12-10, `floor.md`)". Its box stays unchecked. The mission artifact is not
  edited (the debrief does that).

### G. Squawk 0491
- [x] **G1.** `squawks/0491-standard-gate-has-no-rule-for-test-history.md` records:
  - the corrective action: Leg 1's `test-history` rule and `standard_gate.sh` in HARNESS
    (`rules.py`);
  - its verification: the select tests covering both rules.
  - Its Verification text says "smoke only"; the note says the rule's action survives as the
    floor trigger while the smoke set is retired.

  Its status becomes `completed`, with the completion date. The sign-off and commit reference
  are left for the Flight Director to fill at the flight commit. Do any transition handling
  `.flightops/ARTIFACTS.md` defines.

### H. Gates and readings
- [x] **H1.** `make test-unit` passes (16 skipped under NETNS): 13807 passed, 16 skipped.
- [x] **H2.** (86 items, 51 s both engines; see the flight log) `THE_ONE_TEST_NETNS=1 make gate QUERY='<this leg's query>'` runs the capped gate.
  - Expect FULL under both engines: this leg's own edits touch `pyproject.toml`,
    `run-tests.sh` and `tests/browser/conftest.py`. It runs at most 100 items in 3 children
    (100 is the total over both engines, DD1, not 100 per engine) and prints the FULL message
    last. Its wall time is a both-engines time, not a Chromium reading.
  - Record its `capped:` line, its engines, the run's wall time, and the run record's `query`
    and `items` (read the store's newest run entry).
- [x] **H3.** (passed, total 1967 s) `THE_ONE_TEST_NETNS=1 make gate-full` passes (both engines, every lane).
- [x] **H4. DD15, the quiet reading:** the crew could not run it (the host was not quiet: a
  1-minute load of 3.22 after H3). The FD ran it at 12:00 on 2026-12-10, with the 1-minute load
  at 0.90 at the start and no other test process. All three readings are under 300 s; see the
  flight log.
  - Broad: 100 items, Chromium, browser 80 s.
  - Small: 100 items, browser 88 s.
  - FULL: 86 items under both engines, browser 49 s.
  - Check `uptime` and `ps` once, before H2.
  - **Quiet (1-minute load below 1.0, no other test process):** run the DD15 set on a scratch
    history copy.
    - Call `bash scripts/standard_gate.sh` directly, with `PYTHON`, `THE_ONE_TEST_NETNS=1`,
      `THE_ONE_TEST_ENGINES=chromium` and `THE_ONE_TEST_HISTORY_DIR=<scratch>`, so the unit
      tier is not re-run for each reading.
    - The broad reading uses `GATE_SELECT_ARGS="--range 3aa9ea94..0163769d --source-only"` and a
      query. That range fills the cap: 100 items, floor 23 and change 77.
    - Also run one small range, and the FULL reading unless H2 already counts as it.
  - **Not quiet:** do not wait or loop. Record the load and the loaded times as "not the quiet
    reading". The Flight Director schedules DD15 at the next quiet window.
  - The bar is a browser wall time under 300 s. Compare with Mission 39's last standard-gate
    numbers (the M39 flight logs).

## Verification Steps
1. `.venv/bin/python -m pytest tests/test_standard_gate.py tests/test_floor_set.py
   tests/test_test_map_select.py tests/test_test_map_*.py tests/test_test_history_*.py
   tests/test_run_tests_*.py -x --timeout 300 -q`.
2. The B2 grep lists only the kept items.
3. H1 → H2 → H3 → H4 in that order. Never run two at once.

## Implementation Guidance
- **Order:** A (the floor), then B (the retirement, with the select tests inverted), then C and
  D (the gate and pins), then E and F (the crew file and docs), then G, then H.
- **The gate's message test:** "the last line" means after the runner's own output.
  `standard_gate.sh` therefore records the runner's exit code, prints the FULL line, then
  exits with that code.
- **Keep `standard_gate.sh` readable:** one Python block for the JSON, not several. A JSON it
  cannot read follows the fallback (C2), so the gate never treats an unreadable selection as
  "nothing to run".
- **`GATE_SELECT_ARGS` keeps working,** for ranges.
- **The stub selector in `tests/test_standard_gate.py`:** extend the existing helper. It may
  need to write a capped `--output` file and print the cap JSON.
- **Every test or the gate that builds a capped selection** runs the cap stage, which writes the
  catalog and the vectors cache in the real history dir. That is the gate's legitimate write.
  **Unit tests** must not reach the real store: use stubs or `THE_ONE_TEST_HISTORY_DIR` on a
  scratch dir.

## Edge Cases
- **An empty `QUERY`:** no `--query` argument; the cap stage prints its no-query warning.
- **`QUERY` alone, with `GATE_SELECT_ARGS` naming a range:** both pass through.
- **A FULL change with zero items:** impossible while the guard holds. If it happens, the gate
  prints the FULL line and exits 1 (C1).
- **`THE_ONE_TEST_HISTORY=0`:** the cap stage works in memory and says so (it is printed as a
  warning).
- **A selection with engines both:** the exported engines are `chromium,webkit`, and the FULL
  message (if any) still prints.

## Files Affected
- `scripts/standard_gate.sh`, `Makefile`, `tests/test_standard_gate.py` (and maybe a small new
  pin file).
- `tests/browser/_floor.py`, `tests/browser/test_ui_chart_contract.py`,
  `tests/browser/test_ui_api_errors.py`, the 26 `smoke`-marked browser files, `pyproject.toml`.
- `tests/test_smoke_set.py` → `tests/test_floor_set.py` (`git mv`).
- `scripts/test_map/select.py`, `testfiles.py`, `render.py`, `backtest.py`, `rules.py`
  (docstring); `tests/test_test_map_select.py`, `tests/test_test_map_tuning.py` and any pin of
  the renamed JSON keys (grep `"smoke"` in `tests/`).
- `.flightops/agent-crews/leg-execution.md`, `CLAUDE.md`, `the_one/agents.md`, `CONTRIBUTING.md`,
  `scripts/run-tests.sh` (help text only).
- `squawks/0491-standard-gate-has-no-rule-for-test-history.md`, `../flight.md` (F2 note),
  `../flight-log.md`.

## Citation Audit
- Checked 2026-12-10 against the tree with Legs 1-3:
  - `standard_gate.sh` is 74 lines; its crash branch is at line 33.
  - `test_standard_gate.py`: the crash tests are at lines 80 and 134.
  - The Makefile `gate:` recipe is at line 263.
  - `__main__.py::_select_capped` is at line 159; `floor` is at line 293.
  - `run-tests.sh`: capped parsing is at line 549; the engines override at line 624.
  - `leg-execution.md`: the standard-gate lines are 73, 96 and 356.
  - CONTRIBUTING: lines 54-57.
  - `cap.STEP2_ORDER = "hits"` is at line 57.
  - Squawk 0491 is `open`.
  - 26 browser files carry `mark.smoke`.
- Design review (Developer, Sonnet, 2026-12-10): approve with changes, 2 high and 5 medium; all
  incorporated.
  - The high issues:
    - the smoke grep would also hit unrelated smoke tests and sample strings;
    - `test_test_map_tuning.py` and further `test_test_map_select.py` pins were missing.
  - The review corrected the `leg-execution.md` citations: lines 73-74 and 96 are in the
    Interaction Protocol, line 356 is in Fix Review Issues, and Implement has no gate line.
  - Its probes confirmed:
    - the C5 make mechanism is byte-safe;
    - `select --cap --json` writes only the JSON to stdout;
    - the floor will be 36 items under both engines;
    - the H4 range fills 100 items.
