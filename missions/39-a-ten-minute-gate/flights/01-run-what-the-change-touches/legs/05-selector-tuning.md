# Leg: selector-tuning

**Status**: completed
**Flight**: [Run What the Change Touches](../flight.md)

## Objective

Close the new-file gap, and add three precision rules the backtest pointed to: the version
line, import lines narrowed by binding comparison, and `run-tests.sh` lane definitions. A
`Makefile` rule was dropped at design review. Re-run the backtest
with zero allowed misses and bring the operator before-and-after numbers to approve the rule
from.

## Context

- **The operator's decision (2026-12-07, after Leg 4's report): "Tune, re-run, then decide."**
  Leg 6 (`gate-tiers`, formerly Leg 5) waits for approval of this leg's numbers.
- **Leg 4's result** (flight log "### backtest"; the report is reproducible with
  `python -m scripts.test_map backtest`):
  - replay (a): no miss in 9 cases;
  - replay (b): 20% of 30 changes are at most 10 min, median 46.0 min, p90 53.0, FULL 33%.
- **What drives large selections** (Flight Director's reading of the reason column):
  - (1) version-line edits in `the_one/__init__.py` (6 of 30) select the 186 server-starting
    test files;
  - (2) module-level Python lines, mainly imports;
  - (3) JS top-level lines and added files;
  - (4) harness FULL in 10 of 30: 5 are `run-tests.sh` lane-glob edits, 2 are `Makefile`.
- **The gap.** In live mode, where the map is older than the change, a new static JS file
  selects smoke only (Leg 2, criterion 2). Case `m35f2-util-keys` shows a new
  `static/js/ui/` file whose top-level side effect broke `test_ui_library_contract.py`. The
  backtest hit it only because its new-side translation reads the added file as already
  measured, so it is graded differently from live use. This leg makes the two modes agree.
- Selector modules (Legs 2 and 4): `scripts/test_map/select.py`, `rules.py`, `usage.py`,
  `diff.py`, `backtest.py`, `backtest_cases.json`; tests `tests/test_test_map_select.py`,
  `tests/test_test_map_backtest.py`.

## Inputs

- The selector and backtest as landed in Leg 4, and the stored map (commit `73ee740a`).
- `the_one/__init__.py`: the release version is a module-level `__version__ = "…"` line (the
  only file the release workflow bumps, per CLAUDE.md).
- `scripts/run-tests.sh`: lane pattern arrays (`*_pat=(…)`), the `BUDGET` table, `CANON_LANES`
  and `LANE_LIST`. `--lane <lane> --list` prints a lane's files.
- `Makefile` target structure: test targets are `test*`, `gate*`, `_ensure-playwright`.

## Outputs

- Rule and resolution changes in `scripts/test_map/`, each with unit tests. Modules stay under
  800 lines.
- `backtest_cases.json`, unchanged unless a case was wrong; if so, the change is reported.
- The re-run report: the flight log under "### selector-tuning", and
  `/tmp/claude-1000/s/959950925507/scratchpad/backtest-report-tuned.md`.
- `the_one/agents.md`: the selector section updated for each new rule and the new-file
  handling.

## Acceptance Criteria

1. **New files (the gap) behave the same in both modes.** A path added by the change is
   handled by the new-file rule whether or not the map has it (live and backtest alike). Rule:
   - a new `static/js/ui/*.js` selects smoke, every file of the contracts lanes, and `layout`
     (the `components.css` set);
   - a new `static/js/areas/<area>/**` file selects smoke plus the `js-users` of non-top-level
     functions over `areas/<area>/**` and `areas/<area>.js` (the area CSS set);
   - a new `static/js/gleepglorp-drawer/**` file selects the drawer's function users;
   - any other new static `*.js`, including one directly under `static/js/`, selects every
     test that ran the top level of any static script in the same directory;
   - a new `the_one/**/*.py` selects smoke. The wiring that imports or registers it lives in
     the diff and resolves on its own; see criterion 3 for imports.
   Unit tests cover each branch in live mode, plus one test pinning that live mode and backtest
   mode select the same files for a new `the_one/*.py` and a new static JS file. Replay (a)'s
   `m35f2-util-keys` still hits.
2. **Version line.** A hunk in `the_one/__init__.py` whose changed lines are only the
   `__version__ = …` assignment (and blank lines) selects nothing. The check is on the changed
   lines' text, on both sides. Any other change there, such as a docstring, resolves normally.
   Unit test.
3. **Python import lines, narrowed by binding comparison** (design review). Compare the
   file's module-level import bindings on the two sides of the change. A binding is the key
   `(module, name, asname, level)` of each `import` or `from … import …` at module level,
   including inside a module-level `if TYPE_CHECKING:`. Imports inside `try:` blocks are
   **not** included: an `ImportError` fallback changes behavior.
   - Every changed, inserted or deleted line that belongs to such an import statement selects
     **smoke only** when both of these hold:
     - its binding key exists on one side only, and the name it binds is not bound by a
       different import on the other side. That covers a pure add, a pure remove, and a
       reorder or reformat where the keys are unchanged;
     - none of the exclusions below applies.
   - These exclusions resolve at **module level**, as today:
     - (a) a name bound on both sides from a different source (a swap such as
       `from a import x` becoming `from b import x`);
     - (b) a removed binding whose old line carries `noqa: F401`, which is a re-export whose
       consumers are in other files (e.g. `interfaces/web/api.py:22` `import httpx2  # noqa: F401`);
     - (c) any import change in an `__init__.py`, where the package attributes are the API.
   - Imports inside functions resolve to the function, as before.
   - Unit tests: add, remove, a reorder, a multi-line parenthesized import, `TYPE_CHECKING`,
     and one test for each of exclusions (a), (b), (c), plus a `try:` import that stays at
     module level.
4. **`run-tests.sh` lane definitions.** A change to `scripts/run-tests.sh` whose every changed
   line lies inside one of these regions, on both revisions:
   - the lane-definition block, from the first `*_pat=(` line through the end of
     `resolve_lane`'s `case` (pattern arrays, the `*_files` helper functions, the case arms
     and the `shared` complement);
   - the `BUDGET` table;
   - the `CANON_LANES` and `LANE_LIST` definitions;
   - comment lines.

   Such a change selects:
   - every browser test file whose lane membership differs between the change's two
     revisions (from `--lane <lane> --list` run on each revision's copy of the script,
     against the current `tests/browser/`);
   - and nothing else (the changed test files are selected by their own rule).
   Any other changed line is still FULL. The membership diff is the safety check for the
   lane-definition lines.
   - The old revision's copy runs from the repo root, which is safe: it reads `tests/browser`
     relative to cwd, and `$0` is used only for `--parallel`.
   - Under `set -euo pipefail`, a non-zero exit for a lane that did not exist on that revision
     counts as an empty set. Any other non-zero exit is FULL.
   - Results are cached per revision.
   Unit tests cover a glob addition (selects the moved file), a budget-only change (selects
   nothing), a case-arm change and a logic change outside the regions (FULL).
5. **(Dropped at design review.)** A `Makefile` non-test-target rule would have moved nothing:
   both historical `Makefile` FULLs edit `test-unit` and a top-level variable. Deciding target
   ownership from a diff is also unreliable. `Makefile` stays FULL.
6. **Measure, do not guess, the remaining causes.** After criteria 1 to 4, list for replay (b)
   the top resolution reasons of every change still above 10 min, by class:
   - **the startup and request-path floor:** a function run by at least 180 of the 186
     server-starting test files, such as `ConnectorPlugin.connect` or `get_connection`. Name it
     explicitly; the design review expects it to be the dominant class, which only call-level
     data could lower;
   - Python class-body lines;
   - JS top-level lines;
   - harness. For each class, say how many
   changes it keeps above 10 min. Do not add a rule for class bodies or JS top level in this
   leg. Report them as open options for the operator.
7. **Re-run the backtest.**
   - Replay (a) must have **no miss**. A rule that causes a miss is reverted and reported.
   - Report replay (b) with the same summary as Leg 4 (share at most 10 min, median, p90,
     FULL by reason, the squawk and flight split), plus a before/after column per change.
   - Report each rule's effect two ways, because the rules interact (criterion 1 changes what
     import lines resolve to):
     - alone, on top of Leg 4;
     - cumulatively, in the order 1, 2, 3, 4.
8. **No regressions.** `THE_ONE_TEST_NETNS=1 make test-unit` passes (known flakes: squawk 0480,
   the PTY round-trip timing test; each re-run alone). ruff is clean.

## Verification Steps

- Criteria 1 to 4: unit tests named per rule. For each new test, report whether it was
  falsified.
- Criteria 6 and 7: the tuned report, in the flight log and the scratchpad.
- Criterion 8: command output.

## Implementation Guidance

1. **The gap first** (criterion 1), since it is a correctness fix. Then rules 2 to 4, each
   followed by its unit tests and a backtest run to see its effect alone. Record the per-rule
   effect for criterion 7.
2. **Import detection.**
   - Today `diff.Hunk` (`diff.py:36-41`) carries only `added` text, and `_model` reads only
     `map_commit:path`.
   - For the binding comparison, the resolver reads the file at the change's two revisions:
     the base and the end, or the working tree.
   - It collects module-level `Import`/`ImportFrom` nodes from both, walking only module-level
     `If TYPE_CHECKING` bodies, not `Try`.
   - It classifies each changed line by `node.lineno..end_lineno` on its own side: removed
     lines on the base side, added lines on the end side. Multi-line parenthesized imports
     span several lines.
   - A pure deletion in new-side mode (`_insertion(..., deletion=True)`) uses the base-side
     classification.
3. **`run-tests.sh` boundaries:** find the line ranges of the pattern arrays and tables on each
   revision with a small line scanner (a `^name_pat=(` start through the closing `)`). Do not
   source the script. For membership, write each revision's script to the scratchpad and run
   it with `bash <copy> --lane <lane> --list` from the repo root. It reads `tests/browser`
   relative to cwd.
4. Keep `backtest` reproducible (same output twice).

## Edge Cases

- **A release commit that also touches other files:** only the version-line hunk is ignored.
- **`from __future__ import annotations` changes:** module level, so smoke only. Acceptable.
- **An import whose module has import-time side effects** (route registration on import):
  accepted. Smoke runs every lane's main surface, and the registering call site is usually
  in the diff.
- **A new lane added to `run-tests.sh`:** `CANON_LANES` and `LANE_LIST` change, so membership
  is compared. Files that move into the new lane are selected.

## Citation Audit

Written 2026-12-07 from Leg 4's report and flight-log entry. `the_one/__init__.py` holds the
version (CLAUDE.md "The release version lives only in `the_one/__init__.py`"). The
`run-tests.sh` structures are as cited in Leg 3.
