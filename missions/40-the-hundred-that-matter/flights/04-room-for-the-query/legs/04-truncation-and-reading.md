# Leg: truncation-and-reading

**Status**: completed
**Flight**: [Room for the query](../flight.md)

## Objective
Make every capped gate say what it left out:
- a `left out:` line after `capped:`;
- a `# candidates:` header in the capped file;
- `candidates` in the run record.

Also fix the replay's edited picks to honour source-only, and bring the docs up to the new rule
(DD12). The Flight Director then takes the quiet reading (DD10).

## Context
- **Flight DDs:** DD8 (the truncation line and the run record, amending Flight 3 DD11), DD12
  (docs), DD10 (the quiet reading, an FD step after this leg, per Flight 3's debrief lesson).
- **Leg 2a (landed):**
  - the gate runs the rule with the approved `cap.PARAMS` (20/30/50/1);
  - `Capped.ranked` holds the `cap_rule.Ranked`: `picks`, `counts`, `candidates` (`change`,
    `edited`, `in-file`, `area`), `reserve`, `free`, `areas_run`, `areas_total`, `picked` and
    `step2`;
  - `cap_render.left_out_line(ranked)` exists, used only by the survey so far;
  - `STEPS` has `edited` second, and `standard_gate.sh`'s `capped:` line names it.
- **The replay result** (FD, Leg 2a; flight log): 2 of 10 against a bar of 7, a FAIL carried to
  the alignment session. The blind checks all pass, and the backtest is 16 of 19.
- **FD finding to fix here: the replay's edited picks ignore source-only.**
  - `cap.inputs` sets `inp.edited = edited_functions(repo, change, list(sel.files))`, and
    `edited_functions` iterates `change.files`, the unfiltered change.
  - The replay passes source-only `files` (no `tests/` paths), but the edited picks still came
    from the fixing commit's own test edits (20 items).
  - The fix is outcome-neutral by the recorded ranks.
  - **The gate does pass `files`** (`scripts/test_map/__main__.py:169-172`, from
    `change_and_files(..., source_only=, only=)`).
    - On a default gate `files == change.files`, so the filter is a no-op and the gate is
      unchanged.
    - A gate run with `--source-only` or `--only` now narrows its edited picks too. That is
      intended: the edited picks follow the same restriction as the rest of the change.
- **FD wording calls, from the survey samples** (DD8 allows wording variation):
  - `change`, `edited` and `in-file` print what was left out of their candidates:
    `change 2,176 of 2,200`, as DD8's example does;
  - the query prints **only on a shortfall**, as `query short: 12 of reserve 30`. Today
    `query 30 of reserve 30` and `query 40 of reserve 30` print as if something were left out;
  - the area floor stays `area floor 6 of 13 not reached`.
- **The gate class:** this leg edits `scripts/standard_gate.sh` (HARNESS), so its gate is FULL
  and asks for `make gate-full` before merge. The mission closes on `make gate-release`.
- **`cap.py` is 739 lines.** Keep the additions there to the edited fix. The rendering goes in
  `cap_render.py`.
- **Off limits:**
  - `/tmp/claude-1000/s/846267916884/scratchpad/f4proof/` and `f4replay/`;
  - `.claude/worktrees/f4-store`;
  - running `replay` on real data;
  - the real history dir. Use copies of `f4snap` for any real `select` run.

## Inputs
- `scripts/test_history/cap.py`: `edited_functions(repo, change, picked)` (472), the call in
  `inputs` (670), and `Capped.ranked`.
- `scripts/test_history/cap_render.py`: `capped_text` (26-37), `left_out_line` (40-55),
  `summary` (58-71), `as_json`.
- `scripts/standard_gate.sh`: the JSON-reading Python block (about 41-60) that prints
  `capped:`, `engines:` and `query:`. The FULL line is printed last.
- `scripts/run-tests.sh`: `parse_capped` (549-585) ignores unknown `#` lines, so a
  `# candidates:` line is safe there. Verify it.
- `scripts/test_history/record.py`: `read_capped` (110-125); `run.update(read_capped(capped))`
  (102).
- `scripts/test_history/store.py`: `RUN_FIELDS` (67).
- **Pins:**
  - `tests/test_run_tests_capped.py::test_read_capped_reads_the_query_and_the_items_only`
    (199-212);
  - `tests/test_standard_gate.py` (the `capped:` line tests);
  - the store-field tests (grep `RUN_FIELDS`);
  - the survey's `left_out_line` tests.
- **Docs:**
  - `the_one/agents.md`: "Capped gate (M40 F3)" (3811-3818), the gate-tiers paragraph (3083),
    the `select` line (3727) and the `survey` bullet (3807);
  - `CLAUDE.md`: the Gates bullet under Testing, and the `make gate` line under Commands;
  - `.flightops/agent-crews/leg-execution.md` (75-81, 250-256, 374-379);
  - `CONTRIBUTING.md` (54-57).

## Outputs
1. **The edited fix.** `edited_functions(repo, change, picked, paths=None)`: when `paths` is
   given, only changed files whose path is in it count. `inputs` passes `{f.path for f in
   files}` when `files` is not `None`.

   The unit test builds a `change` with a changed browser test file that is also in `picked`,
   then shows:
   - `paths` excluding that file gives no edited functions from it;
   - `paths` equal to every path in `change.files` (the default gate) gives the same result as
     `paths=None`.
2. **`left_out_line`** prints the wording above. The query part prints only when
   `counts["query"] < reserve`. Use `<`, never `!=`: the give-back can raise the query above
   its reserve.

   The tests at `tests/test_test_history_cap_rule.py:478-499` hold the old `query 12 of reserve
   30` wording. Rename them so each new name states the new contract (a shortfall-only query
   part). The survey test (`test_test_history_survey.py:226`) checks only the prefix.
3. **The JSON** (`cap_render.as_json`) gains, from `Capped.ranked`:
   - `left_out`: the line, or `null`;
   - `candidates`: `{"change": M, "in-file": M, "edited": M, "area": N, "area_total": T}`.
     `change`, `in-file` and `edited` come from `ranked.candidates` and count items.
     - **`area` is `ranked.areas_run`** (the distinct area names run), and `area_total` is
       `ranked.areas_total`.
     - **Never use `ranked.candidates["area"]`.** It is the entries *not* run, so it means
       something else under the same key name.
   - `reserve`.

   With no `ranked` (the stage did not rank), all three are `null` or `{}`.
4. **The capped file** (`capped_text`) gains `# candidates: change=M in-file=M edited=M
   area=N/T` after `# query:`, only when `ranked` is set. The order is DD8's, so the flight and
   the leg agree.
5. **`record.read_capped`** also returns `candidates`, parsed from that line.
   - **The shape:** a flat dict of non-negative ints. The keys are `change`, `in-file`,
     `edited`, and `area` and `area_total` from the `area=N/T` token.
   - **Bad input:** a token that is unknown, missing its `=`, non-integer, negative, or (for
     `area`) not `N/T` is skipped.
   - **No key:** a file without the line, or one where every token was skipped, gives no
     `candidates` key.
   - `store.RUN_FIELDS` gains `candidates`.
   - The pin `test_read_capped_reads_the_query_and_the_items_only` is **renamed** to state the
     new contract (for example `test_read_capped_reads_the_query_the_items_and_the_candidates_
     only`), with a `# candidates:` line in its fixture and the new key in its expected dict.
     It stays the guard that nothing else reaches a run record (DD11 amended).
   - **The store record** (review cycle 1, high). `read_capped` only feeds `run.json`.
     - The store's run record is built in `record.record()` (`record.py:367-433`) from named
       kwargs. Add `candidates: dict[str, int] | None = None` there, and set
       `run_record["candidates"]` when it is not `None`, as `query` and `items` are.
     - `record_parallel` (`record.py:507-535`) passes `candidates=run.get("candidates")`.
     - **Tests:**
       - beside `test_a_capped_run_is_recorded_with_its_query_and_items`
         (`tests/test_run_tests_capped.py:229`), a test that reads `candidates` from the
         **store**, not `run.json`;
       - `test_fingerprint_writes_query_and_items_into_run_json_only_when_capped` also asserts
         `candidates`, and its absence for a non-capped run;
       - `tests/test_test_history_store.py:133`
         (`test_the_writer_accepts_a_capped_runs_query_and_items_only`) also accepts
         `candidates`. Rename it to the new contract.
6. **`standard_gate.sh`** prints `standard gate: left out: ...` straight after the `capped:`
   line, when the JSON's `left_out` is non-null. The FULL line stays the last line. A
   `tests/test_standard_gate.py` test pins the order: `capped:`, then `left out:`, ..., then
   FULL last.
7. **`--explain`** (`cap_render.summary`) also prints the `left out:` line after the `cap:`
   line.
8. **Docs (DD12):**
   - **`the_one/agents.md` "Capped gate (M40 F3)":**
     - rewrite the cap-stage bullet for the rule: floors (the conditional area floor and its
       reasons), edited picks, step 2 by specificity (tiers at `BROAD_LINE`, `f` before `F`,
       per-file passes), the budget (the 30-slot reserve and the give-back), score on FULL,
       and the four constants, which are operator decisions (`survey.md`);
     - the `left out:` line and `candidates`;
     - the replay bullet: `REPLAY_RULES`, NOT BLIND, the Flight 4 result (2 of 10, carried to
       the alignment session) and the backtest 16 of 19;
     - move the `survey` bullet into this section, with `--checks`;
     - drop every mention of `STEP2_ORDER` and "both step-2 orders".
     - **The sentence the Flight 3 debrief asked for**, updated to the new truth: "Before Flight
       4, step 2 filled the cap on almost every app-code change and the query steps ran only
       on FULL; the query now has 30 reserved slots."
   - **`the_one/agents.md` gate tiers (3083):** the `capped:` line with `edited`, and the
     `left out:` line.
   - **`CLAUDE.md`:**
     - the Gates bullet: "the floor, the change's own edited tests, the code the change
       touches, and 30 slots reserved for the query";
     - the gate prints `capped:` and `left out:` lines;
     - the `make gate` line under Commands, to match.

     Keep CLAUDE.md's wording short: it is the operational manual (squawk 0397).
   - **`.flightops/agent-crews/leg-execution.md`:**
     - the query paragraphs say the query has reserved slots, so a specific query decides real
       picks;
     - the gate-copy instructions (75-81, 250-256, 374-379) say to copy the `left out:` line
       too.
   - **`CONTRIBUTING.md`:** line 54's description of the picks.
   - **`Makefile:269`** (the `gate:` help text) and **`scripts/standard_gate.sh:1-4`** (the
     header comment): the same description of the picks.
     `test_gate_help_text_describes_the_capped_gate` pins only "at most 100 browser tests",
     "QUERY=" and "gate-full", so this is safe. Editing the Makefile and the gate script keeps
     this leg's gate FULL.
   - **`the_one/agents.md`:**
     - the capped-file format bullet (about 3816) gains the `# candidates:` line;
     - the Recording paragraph (about 3787) and the run-record fields name `candidates`.

## Acceptance Criteria
- [x] `edited_functions` honours `paths`, and `inputs` passes it from `files`. A test shows a
      source-only list giving no edited functions, and the gate's call unchanged (falsified:
      yes or no).
- [x] `left_out_line` prints the query only on a shortfall, in the new wording. Its tests are
      renamed to the new contract.
- [x] `--json` has `left_out`, `candidates` and `reserve`. The capped file has the
      `# candidates:` line. `run-tests.sh` still parses the file: a `tests/test_run_tests_capped.py`
      case runs a capped file that has the line.
- [x] `read_capped` returns `candidates` from the line; `RUN_FIELDS` has `candidates`; the pin
      is renamed with the new key. A malformed or missing line yields no key (tested).
- [x] A capped run's **store** record carries `candidates` (`record()` plus `record_parallel`).
      A test reads it from the store, and a non-capped run has none.
- [x] `standard_gate.sh` prints `left out:` right after `capped:` when present, and the FULL
      line stays last (tested).
- [x] The docs in Outputs 8 are updated. `grep -n "STEP2_ORDER\|both step-2 orders"
      the_one/agents.md CLAUDE.md CONTRIBUTING.md .flightops/agent-crews/leg-execution.md`
      finds nothing.
- [x] Every touched module is under 800 lines; ruff passes; `make test-unit` passes.
- [x] The standard gate ran with the query below. Its `capped:`, `left out:` (if any) and FULL
      lines are in the flight log.
- [x] **One real app-code gate, read-only** (Verification Steps). `GATE_SELECT_ARGS="--range
      c25e7321^1..c25e7321"` with a real query, through `standard_gate.sh` on a scratch history
      copy, shows edited and query picks and a `left out:` line. Copy its lines into the flight
      log. This is the flight's Verification bullet 4.

## Verification Steps
- `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_test_history_cap.py
  tests/test_test_history_cap_rule.py tests/test_run_tests_capped.py tests/test_standard_gate.py
  tests/test_test_history_survey.py <the store-fields test file> -x --timeout 60`, then
  `make test-unit`.
- `THE_ONE_TEST_NETNS=1 make gate QUERY='the capped gate prints what it left out and writes candidate counts into the capped file and the run record; the replay edited picks honour source-only; the gate output lines, the capped file parser, or the run record changing'`.
- **The real app-code gate:**
  - Copy `f4snap` to your scratch dir.
  - Run `PYTHON=.venv/bin/python THE_ONE_TEST_ENGINES=chromium THE_ONE_TEST_NETNS=1
    THE_ONE_TEST_HISTORY_DIR=<copy> GATE_SELECT_ARGS="--range c25e7321^1..c25e7321"
    QUERY='agent connectors section: adding and listing connectors per agent' bash
    scripts/standard_gate.sh`. This is the Makefile `gate` target's own line, minus the unit
    tier.
  - It runs at most 100 browser tests. Run it in the background, never concurrently with
    anything else.
- The doc grep above.

## Implementation Guidance
1. **The edited fix** (`cap.py`), with its test.
2. **`left_out_line`'s wording**, with its tests renamed.
3. **`as_json` and `capped_text`** (`cap_render.py`). Read `capped.ranked` defensively (it may
   be `None`).
4. **`read_capped` and `RUN_FIELDS`**, with the pin renamed and the malformed-line test. Check
   that the store's validation accepts a dict value for `candidates`; read how `RUN_FIELDS` is
   enforced before relying on it.
5. **`standard_gate.sh`**: one more `print` in the JSON block, after the `capped:` line. Its
   test goes in `tests/test_standard_gate.py`, following the file's existing fake-JSON pattern.
6. **`--explain`**: `summary` adds the line.
7. **Docs** (Outputs 8). Keep each file's own style, and keep CLAUDE.md terse.
8. **Gates:** the unit tier, then the standard gate, then the real app-code gate, one after
   another and never concurrently.

## Edge Cases
- **A FULL gate:** there are no change or edited candidates, so there is no left-out part for
  them. The query is printed only if it fell short. All areas run, so there is no area part.
  The line may be absent.
- **A gate that ranks nothing** (`triggered` false): `ranked` exists with zero candidates, so
  `left_out` is `null`.
- **The floor fallback** (`scripts.test_map floor`): its capped file has no `# candidates:`
  line, so the run record has no `candidates` key.
- **An old capped file** in a re-read run: no `candidates` key.

## Files Affected
- `scripts/test_history/cap.py` (the edited fix only), `cap_render.py`, `record.py`
  (`read_capped`, `record()`, `record_parallel`), `store.py`
- `scripts/standard_gate.sh`, `Makefile` (the `gate:` help text only)
- `tests/test_test_history_store.py`
- `tests/test_test_history_cap.py` (or `test_test_history_cap_rule.py`),
  `tests/test_run_tests_capped.py`, `tests/test_standard_gate.py`,
  `tests/test_test_history_survey.py` (the `left_out_line` tests), and the store-fields test
- `the_one/agents.md`, `CLAUDE.md`, `.flightops/agent-crews/leg-execution.md`,
  `CONTRIBUTING.md`
- `flight-log.md`, this leg's status

## Citation Audit
Checked against the working tree after Leg 2a (FD, 2026-12-10):
- `cap.py:472` `edited_functions(repo, change, picked)` iterates `change.files`; `cap.py:670`
  calls it with `sel.files` and no path filter - verified.
- `cap_render.py`: `capped_text` (26-37), `left_out_line` (40-55; it prints the query part
  whenever `reserve > 0`), `summary` (58-71) - verified.
- `record.py:110-125` `read_capped` returns only `query` and `items`, called at 102 -
  verified.
- `store.py:67` `RUN_FIELDS` - verified.
- `run-tests.sh:549-585` `parse_capped` skips unknown `#` lines (`case` with no default) -
  verified.
- `tests/test_run_tests_capped.py:199-212`, the pin with the exact-dict assertion - verified.
- `the_one/agents.md`: 3083, 3727, 3807 and 3811-3818 (`STEP2_ORDER` and "both step-2 orders"
  in the cap-stage and replay bullets) - verified.
- `CONTRIBUTING.md:54-57` and `.flightops/agent-crews/leg-execution.md:75-81, 250-256, 374-379`
  - verified.
