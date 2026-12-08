# Leg: gate-tiers

**Status**: completed
**Flight**: [Run What the Change Touches](../flight.md)

## Objective

Make the selector the default gate (DD9). After this leg:
- `make gate` is the **standard gate**: the unit tier in full, then only the browser tests the
  change touches, plus smoke;
- `make gate-full` is the **full gate**;
- every doc and crew file says which tier closes which piece of work;
- real standard-gate timings are recorded.

## Context

- **The operator approved the tuned selector as the standard gate (2026-12-07, "Approve and
  switch").** Leg 5's result: replay (a) has no miss; 37% of the last 30 changes are at most
  10 min. Small changes have a median of 15.5 min. Flight-sized changes stay near the full
  time, at a median of 49.5.
- Flight DD9 sets the tiers:
  - standard `make gate`: unit in full, then the selected browser files; it escalates to FULL
    when the selector says so;
  - full `make gate-full`: at a mission's end, before a release, for harness changes and for
    budget readings (squawk 0259);
  - CI on `main` is unchanged;
  - squawk 0478's "owning lanes plus unit" rule becomes "the standard gate".
- DD2: on a clone with no map, or a map the selector cannot read, the standard gate runs the
  full suite and says why. DD6: harness and unmapped paths are FULL.
- Leg 3 added `make gate-changed` (preview) and the CLAUDE.md preview line. This leg replaces
  them; nothing outside this flight's uncommitted work uses `gate-changed`.

## Inputs

- `Makefile`: `test-unit` (:229), `test-browser` (:239), `test-map` (:244), `gate` (:249),
  `gate-changed` (:254). Today `gate-changed` chains `select … && run-tests.sh …`, so a
  selector crash fails the make run.
- `scripts/test_map/select.py`: `STALE_COMMITS = 200` (:20) and its warning. The `select`
  CLI's `--range`, `--output` and `--explain`.
- Consumers of "make gate" and the gate rules (grep at design, 2026-12-07):
  - `CLAUDE.md`:
    - Commands block (:60-61);
    - Testing "Canonical runs" (:128) and the unit-tier bullet (:130);
    - the "Choose gate lanes by what asserts on a shared list (squawk 0334)" bullet in
      Testing;
  - `README.md:227` and `CONTRIBUTING.md:49,54`;
  - `ci/README.md:66` ("A local gate (`make gate`, which runs three …");
  - `.github/pull_request_template.md:10`;
  - `.flightops/agent-crews/leg-execution.md`:
    - Batch mode (:84-90);
    - the Developer fix-pass rule "Before signalling, run `THE_ONE_TEST_NETNS=1 make
      test-unit` and the owning browser lane of every file you touched" (:343-346);
    - the gate wording in the Implement prompt (around :171-190);
  - `.flightops/agent-crews/flight-debrief.md` "Test metrics: reuse the flight's gate"
    (:49-75);
  - `the_one/agents.md`: the runner contract and the selector sections (M39 F1).
- `squawks/0478-hat-fixes-close-on-owning-lanes.md` (open) and
  `squawks/0334-gate-lane-selection-note.md` (completed; its CLAUDE.md rule is replaced, the
  squawk itself is not reopened).

## Outputs

- `Makefile`: `gate` (standard), `gate-full`, `gate-changed` removed.
- Docs and crew files as listed under Inputs.
- Squawk 0478: corrective action and verification written, status `in-progress`. The Flight
  Director completes it at the flight commit with the flight Reviewer's sign-off.
- Flight log "### gate-tiers": the timings.

## Acceptance Criteria

1. **`make gate` is the standard gate.**
   - It runs `test-unit`, then `python -m scripts.test_map select --output <tmp> --explain`,
     then `run-tests.sh --parallel 3 --select <tmp>`.
   - It passes `THE_ONE_TEST_NETNS`, `TEST_TIMEOUT` and `PYTHON` through, as `test-browser`
     does.
   - A variable `GATE_SELECT_ARGS` is passed to `select` (empty by default), so
     `make gate GATE_SELECT_ARGS="--range A..B"` gates a given range. It is documented in the
     `##` help line or `make help`.
2. **It fails safe on a crash** (corrected at design review).
   - Already handled, and not to be duplicated: `select` always exits 0 and turns trouble into
     a `FULL <reason>` selection (`scripts/test_map/__main__.py:103-118`). That covers no map,
     an unreadable map, a rule error, a bad range and harness paths. `run-tests.sh` prints
     the FULL reason (:473) and "no browser tests selected" (:506).
   - New: a non-zero exit from `select` means a hard crash: an import error (no `tree-sitter`),
     a traceback outside `select()`, or `_common_dir_or_exit` (`__main__.py:22-24`). The
     `--output` file is then empty, and `run-tests.sh --select <empty file>` would read it as
     "no browser tests selected" and exit 0. **The fallback keys off the exit code, never the
     file contents.** On a non-zero exit, the gate prints
     `standard gate: selector failed (exit <code>); running the full suite` and runs the full
     browser suite (`run-tests.sh --parallel 3` with no `--select`).
   - The missing-map FULL reason names `make test-map`. Check the selector's message and add
     the hint if it is missing.
   - A test runs the gate script with a stub python whose `select` exits 3 and a stub
     `run-tests.sh` that records its arguments. It asserts that the fallback ran with no
     `--select`. A second case asserts that an exit 0 passes `--select <file>`. The fallback
     test is falsified.
3. **The output says which tier ran.** Before the browser run starts, the gate prints one new
   summary line:
   - `standard gate: <n> files in <m> lanes + <k> smoke`;
   - `standard gate: FULL (<reason>)`;
   - `standard gate: no browser tests selected`;
   - or the crash line from criterion 2.

   The counts come from `select --json` (its `lanes` and entries), not from the selection
   file. The file starts with `#` header and warning lines (`render.py:20-28`) and has no lane
   counts. Either run `select` once with `--json` and write the selection file from it, or
   run it with both `--json` and `--output` if the CLI allows. The selection header's
   warnings (a stale map, ignored untracked files) are still shown to the user.
4. **`make gate-full`** runs `test-unit`, then `test-browser`, which is the old `make gate`.
   - Its help line names its uses: a mission's end, a release, budget readings.
   - `gate-changed` is removed. A grep for `gate-changed` outside `missions/` and `squawks/`
     finds nothing.
5. **Tier rules in CLAUDE.md**, short, in the Testing section, replacing the squawk 0334
   bullet. A table or list says which gate closes:
   - a leg (Developer before signalling): standard;
   - a fix pass (review fix, HAT fix, post-gate change): standard;
   - a flight (before its commit): standard. It runs full on its own when the flight touched
     the harness;
   - a squawk: standard;
   - a mission's last flight, and a release: `make gate-full`;
   - a lane budget reading: `make gate-full` on a quiet host (squawk 0259).

   The squawk 0334 grep is kept only as advice for a hand-picked `--lane` run, in one sentence
   citing the squawk. The Commands block lists `make gate` (standard), `make gate-full` (full)
   and `make test-map`.
6. **Map upkeep, documented in one CLAUDE.md bullet.**
   - The map is local, one per machine; build it with `make test-map` on a clean checkout of
     `main` (about an hour).
   - Rebuild it after a mission lands, or when the selector warns it is over 200 commits
     behind.
   - With no map, `make gate` runs the full suite.
7. **Crew files.**
   - `leg-execution.md`: the Developer's "before signalling" rule and the fix-pass rule say
     `THE_ONE_TEST_NETNS=1 make gate`, with `make test-unit` plus a hand-picked lane allowed
     only for quick iteration before it. Batch mode step 1 says the same, and step 4 points
     budget readings to `make gate-full`.
     - Squawk 0478's rule goes in the Interaction Protocol: a HAT leg's inline fixes close on
       the standard gate, and the flight log records the selection line from criterion 3.
     - The crew files' required structure (`## Crew`, `## Interaction Protocol`, `## Prompts`
       with fenced blocks) still holds.
   - `flight-debrief.md` "Test metrics":
     - the debrief reuses the flight's last gate (standard or full) for counts and says which
       tier it was;
     - lane budget comparisons use only a `make gate-full` reading;
     - when the flight had no full gate, budgets are reported as "not measured this flight".
     - The reuse conditions (the `git diff` rule) are otherwise unchanged.
8. **Other docs.**
   - `README.md` and `CONTRIBUTING.md` name both gates. Contributors run `make gate`; a fresh
     clone with no map gets the full suite, so nothing changes for them.
   - `ci/README.md`'s local-gate sentence is corrected: `make gate-full` runs three lanes at a
     time, and `make gate` runs fewer.
   - `.github/pull_request_template.md`: "`make gate` (standard; `make gate-full` for a
     release or harness change) run on Linux or WSL2. Result:".
   - `the_one/agents.md`:
     - the runner and selector sections name the tiers;
     - "Release workflow (M32 F4)" (around :3187) gains one line: a release closes on
       `make gate-full`;
     - the "a local gate and a CI build never together" policy (around :3108) is checked for
       wording.
   - `.flightops/agent-crews/leg-execution.md`: the release bullet under "Outward steps"
     (around :71) says `make gate-full`.
   - `CLAUDE.md:130` ("`make gate` inherits it") names both gates.
   - CLAUDE.md, in the tier list: a standard-gate pass relies on a fresh map. CI's full run
     on `main` is the net after merge, not a replacement for the gate.
   - Grep for every other "make gate" in `CLAUDE.md`, `README.md`, `CONTRIBUTING.md`, `docs/`,
     `ci/`, `.flightops/` and `.github/`, and fix any whose meaning changed. Historical
     `missions/`, `sorties/` and `squawks/` are left as written.
9. **Timings (mission criterion 3).** Three real standard-gate runs, on a host whose load is
   below about 1.0 before each (`uptime`, `ps`). Use
   `make gate GATE_SELECT_ARGS="--range X^1..X"` for three single-area changes from Leg 5's
   replay (b):
   - `06b86f61` (estimate 7.6 min);
   - one release commit (estimate 2.5 min);
   - `19fa99cb` (estimate 23.4 min).

   The tests run against the current tree, which is fine for timing. `--range` diffs only
   `A..B` (`diff.py:101-112`), so this branch's own harness edits do not leak in. For each run,
   record:
   - the wall time of the unit tier and of the browser part;
   - the load at start;
   - the selection line;
   - the number of selected files actually run. Count any `run-tests.sh` "is in no canonical
     lane; ignored" warnings (:489), since files renamed since the change can undercount;
   - the estimate it is compared with.

   If the release range selects nothing (no browser time), say so and pick a second small
   change from the replay (b) table that selects files.

   The flight-sized timing is this flight's own closing gate. It is FULL, because the flight
   changes the harness, and the Flight Director runs it at Phase 2d. It is not part of this
   leg.
10. **No regressions.** `THE_ONE_TEST_NETNS=1 make test-unit` passes (known flakes: squawk
    0480 and the PTY round-trip timing test, each re-run alone). `make help` lists `gate` and
    `gate-full`. `bash -n scripts/run-tests.sh` passes. ruff is clean. Any test that pins
    CLAUDE.md commands or Makefile targets still passes; grep `tests/` for `gate` first.

## Verification Steps

- Criteria 1 to 4: the fail-safe test (criterion 2); `make -n gate` and `make -n gate-full`;
  the three timing runs' output.
- Criteria 5 to 8: the diffs, and a grep for `gate-changed` and "make gate".
- Criterion 9: the flight log's timing table.
- Criterion 10: command output.

## Implementation Guidance

1. **The gate script first.** Write `scripts/standard_gate.sh`, created with the Write tool.
   The `make gate` recipe is then `$(MAKE) test-unit`, `_ensure-playwright`, and the script.
   The script:
   - takes `PYTHON` and `GATE_SELECT_ARGS` from the environment;
   - runs `select`, capturing its exit code without `set -e` aborting;
   - prints the summary line from criterion 3;
   - runs `run-tests.sh --parallel 3 --select <file>`, or the full suite on a crash.

   Let the path of `run-tests.sh` be overridable by env, so the test can stub it. If the unit
   tier fails, `make gate` stops before selecting; that is intended, and `gate-full` does the
   same.
2. **The fail-safe test** next. Put it in `tests/test_run_tests_lanes.py` or a new
   `tests/test_standard_gate.py`, with a stub python and a stub runner. Falsify it by editing
   the fallback out, then restore it. Add the new test file to nothing else; it is unit tier.
3. **Docs and crew files.** Keep CLAUDE.md compact (it is the always-loaded manual; squawk
   0397): replace text, don't add paragraphs beyond the tier list and the map bullet.
4. **Timings last.** Run each `make gate` in the background, one at a time, and wait for the
   completion notification. Never run two at once, and never alongside the unit tier.

## Edge Cases

- **On `main` with no change:** nothing is selected. The gate is the unit tier plus the
  printed line.
- **A branch that changes only Markdown:** nothing is selected, as above.
- **`GATE_SELECT_ARGS` with a bad range:** `select` turns the `GitError` into
  `FULL <reason>` and exits 0, so the full suite runs with that reason. This is loud and safe.
- **A contributor without the dev extra** (no `tree-sitter`): the selector's import fails, so
  `select` exits non-zero and the crash fallback runs the full suite. The message names the
  exit code; the traceback above it names the cause.
- **A selector crash after the `--output` file was created by `mktemp`:** the file is empty.
  The exit code decides (criterion 2), never the file.

## Citation Audit

Written 2026-12-07 against the working tree:
- `Makefile` :229, :239, :244, :249, :254;
- `select.py:20`;
- `CLAUDE.md` :60-61, :128, :130, and the Testing bullet text;
- `README.md:227`; `CONTRIBUTING.md:49,54`; `ci/README.md:66`;
- `.github/pull_request_template.md:10`;
- `leg-execution.md` :84-90, :343-346;
- `flight-debrief.md` :49-75.
