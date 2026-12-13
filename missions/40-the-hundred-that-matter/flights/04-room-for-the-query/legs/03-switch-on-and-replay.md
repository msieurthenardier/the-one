# Leg: switch-on-and-replay

**Status**: completed
**Flight**: [Room for the query](../flight.md)

## Objective
Switch the capped gate to the new rule with the operator's approved values. Retire the `query`
step-2 order and its seam. Make the replay print `REPLAY_RULES`, the store pin and "not blind",
with each target's position and step. Add the survey's blind checks. The Flight Director then
runs the replay once and the blind checks, and records them.

## Context
- **Flight DDs:** DD3 (the rule, and retiring the `query` order), DD6 (the values become
  constants whose comment names the checkpoint), DD9 (the replay, `REPLAY_RULES`, "not blind",
  the blind checks), DD5 and DD8 (the `capped:` line gains the `edited` step).
- **The approved values** (operator, Leg 1b checkpoint, 2026-12-10, `survey.md`):
  - `EDITED_MAX = 20`;
  - `QUERY_RESERVE = 30`;
  - `BROAD_LINE = 50`;
  - `CHANGE_PER_FILE = 1`.
- **Leg 1b (landed):**
  - `cap_rule.py`: `Params`, `RULE_STEPS`, `step2_order` and `rank`, giving a `Ranked` with
    `picks`, `counts`, `candidates`, `reserve`, `free`, `areas_run`, `areas_total`, `picked` and
    `step2`.
  - `cap.rank(inp, warnings=None, params=None)`: `params=None` is the Flight 3 rule (the legacy
    path).
  - `cap.inputs` and `cap.run`; `cap_render.left_out_line`; and
    `survey.py`/`survey_render.py`.
  - The byte-identical proof has passed twice. The held-back baseline is recorded in the flight
    log: the old rule on the new store catches 2 of 10.
- **Where the legacy rule stays, and where it goes:**
  - It stays only as `cap.rank(inp)` with `params=None`: the survey's "old" columns and blind
    check 2 compare against it, and the `cap.rank(...)` tests in
    `tests/test_test_history_cap.py` pin it, unedited.
  - `cap.run` always uses the rule, with `params: Params = PARAMS`. It has no legacy branch,
    because no caller would use one (the project's `removing-dead-code` convention).
  - Retired: the `query` step-2 order (`STEP2_ORDER`, `Inputs.step2_order`, the `step2_order=`
    seam of `run` and `inputs`, `show_sim`, `step2_items`' query branch), the replay's `ORDERS`
    loop, its second column, and the per-order backtest state.
- **The replay is run by the FD, not the Developer.**
  - The Developer tests the replay's code with the existing fakes (`tests/test_test_history_
    replay.py` replaces `Replayer.capped` and `cap.run`). It never runs `python -m
    scripts.test_history replay` against the real snapshot, the real history dir or the real
    store.
  - So nothing in the code can be shaped by the 10 cases' result.
- **The gate class:** this leg edits `scripts/standard_gate.sh` (HARNESS), so its gate is FULL
  and asks for `make gate-full` before merge. The mission closes on `make gate-release`.
- **Off limits for the Developer:**
  - `/tmp/claude-1000/s/846267916884/scratchpad/f4proof/` and `f4snap/` (except a `cp -a` of
    `f4snap` for the AC-2 runs and a `--checks` smoke run);
  - `.claude/worktrees/f4-store`;
  - running `replay` on real data.
- **Module size:** `cap.py` is 722 lines. This leg nets about +20, and Leg 2b adds more there.
  Keep additions in `cap.py` lean.

## Inputs
- `scripts/test_history/cap.py`:
  - the docstring (19);
  - `STEP2_ORDER` (57-58);
  - `STEPS` (69);
  - `_Filler.__init__(cap, steps=STEPS)` (192);
  - `Inputs.step2_order` (138);
  - `step2_items` (237-260, the `by_query` branch at 244);
  - `_change_picks`' `show_sim` (305);
  - `step2_order=` at 579, 621, 685, 694-695 and 710;
  - `run`'s `out.step2 = step2_items(inp)`.
- `scripts/test_history/cap_rule.py`:
  - `Params`;
  - `RULE_STEPS = (cap.STEP_FLOOR, ...)` (34), built at import from `cap`'s names;
  - `step2_order` (86);
  - `rank`.
- `scripts/test_history/cap_render.py:60`: `summary` iterates `STEPS` with `.get`.
- `scripts/standard_gate.sh:51`: the `capped:` line hard-codes `("floor", "change", "in-file",
  "query", "score")`. Its pin is `tests/test_standard_gate.py:189-190`.
- `scripts/test_history/replay.py`:
  - `ORDERS` (26, 28);
  - `Replayer.capped(unit, order, variant)` (80-103, passing `step2_order=order` at 97);
  - the backtest's per-order state (213, 216);
  - `run_replay`'s `out["orders"]` (264-274);
  - `_write_capped`'s per-order loop (292-308, at 300).
- `scripts/test_history/replay_render.py`:
  - `RULES` (the "frozen rules (DD14)" line);
  - `replay.ORDERS` at 56, 73-75, 91-92, 104-105, 114-121, 131-133 and 141-146.
- `scripts/test_history/__main__.py`: the usage text (18) and the survey's argparse block
  (~241-250).
- `scripts/test_map/__main__.py:293`: the `--query` help.
- `scripts/test_history/survey.py`: `_sha256`, `_common_dir`, `edited_max_rule`, `run_command`.

## Outputs
1. **`cap.py` holds the parameters and the steps.** `cap_rule` uses `cap`'s names at import time,
   so `cap` cannot import `cap_rule` at the top, and a default argument needs `PARAMS` defined
   before `run`. So:
   - `Params` (the frozen dataclass) moves into `cap.py`, with `EDITED_MAX = 20`,
     `QUERY_RESERVE = 30`, `BROAD_LINE = 50`, `CHANGE_PER_FILE = 1` and `PARAMS = Params(...)`.
     Each constant carries the comment: "approved by the operator at the Leg 1b checkpoint,
     2026-12-10 (survey.md); changing it is an operator decision, like CAP".
   - `STEP_EDITED = "edited"`, with `STEPS = (floor, edited, change, in-file, query, score)` and
     `LEGACY_STEPS = (floor, change, in-file, query, score)`.
   - `_Filler.__init__`'s default becomes `steps=LEGACY_STEPS`, so the legacy driver is
     untouched.
   - In `cap_rule.py`: `Params = cap.Params`, `STEP_EDITED = cap.STEP_EDITED` and `RULE_STEPS =
     cap.STEPS` (canonical import plus a convenience re-export). Existing callers of
     `cap_rule.Params(...)` keep working. `cap.rank` keeps its lazy import of `cap_rule`.
2. **The gate uses the rule.**
   - `cap.inputs` takes no `params`, since it builds parameter-free `Inputs`.
   - `cap.run(..., params: Params = PARAMS)` calls `cap_rule.rank(inp, params, out.warnings)`
     directly and keeps the `Ranked` as `out.ranked` (a new `Capped` field). Leg 2b's
     `left out:` line and `# candidates:` header read it.
   - `out.picks` and `out.counts` come from the `Ranked`, and `out.step2 = [(s.item, s.level,
     s.hits) for s in ranked.step2]`.
   - `step2_functions` and `step2_files` follow.
   - `run` has no `params=None` branch.
3. **`capped:` lines name `edited`.**
   - `cap_render.summary` and `explain` iterate `STEPS` already.
   - `standard_gate.sh`'s `capped:` line uses the literal tuple `("floor", "edited", "change",
     "in-file", "query", "score")` with `counts.get(s, 0)`. That is all that changes in that file
     in this leg.
   - The pin at `tests/test_standard_gate.py:189-190` is updated **by rename**: the test's new
     name states the new line, which has `edited 0` in second place.
4. **The `query` order is retired** (code removed per the Inputs list).
   - In the replay:
     - `Replayer.capped(unit, variant)` has key `(unit, variant)` and passes
       `params=cap.PARAMS` explicitly;
     - `run_replay`'s `out["orders"]` becomes `out["result"] = {variant name: [rows]}`;
     - the backtest's per-order `state` becomes a single state;
     - `_write_capped` writes one file per unit (`<rev>-<stamp>.capped`);
     - `replay_render` prints one column, with the backtest totals once.
   - The tests are classified below (Implementation Guidance step 5). Every deletion and rename
     is listed in the flight log.
5. **The replay prints the frozen rules and the pin (DD9).**
   - **`REPLAY_RULES`** is a module constant in `replay.py`: a tuple of short strings naming
     Flight 3 DD14's rules, with the cutoff, today's base, the added-files rule, source-only,
     `strip_title`, "missing evidence is a miss", and the bar.
     - It **replaces** `replay_render.RULES`. Keep the substring "frozen rules (DD14)" in the
       printed heading, so the existing pin holds, or update that pin by rename.
   - **`run_replay` adds:**
     - `rules: list(REPLAY_RULES)`;
     - `params`: `dataclasses.asdict(cap.PARAMS)`;
     - `blind: False`;
     - `store: {"commit", "sha256", "passed"}`. `commit` is the per-test store **header's**
       commit, `sha256` the file's sha256, and `passed` is `len(store_usage(path)[0].tests)`,
       computed once.
   - **A missing or unreadable store** gives `store: {"commit": None, "sha256": None,
     "passed": None, "error": "<reason>"}`, and the replay still runs. The test fixtures' repos
     have no store, and a unit test covers this case.
   - **The sha256 and common-dir helpers** move from `survey.py` (`_sha256`, `_common_dir`) to
     `scripts/test_history/common.py` and are used by both. No duplicate.
   - **The text output:**
     - its **first line** is `NOT BLIND: Flight 3 published every target's rank`;
     - then the search-failure WARNING if any, then the rules, the store pin and the params;
     - per case: the position, the step that picked it, and the step-2 rank.
   - **`judge`** adds `position`: the 1-based index of the first picked item matching the target,
     or `None` (also `None` for an error run).
6. **The blind checks (DD9): `survey --checks`.**
   - A new argparse flag, with a branch in `survey.run_command`.
   - It works with `--history-dir` and `--expect-store` as the survey does.
   - It ranks each range only under the legacy rule (with and without the query) and under
     `cap.PARAMS`, with one `inputs` per range.
   - Each check prints PASS or FAIL with the numbers it used:
     1. **The reserve is honoured.** On every range with a query whose similarity was available
        and that overflows under the legacy rule:
        - `ranked.reserve == min(QUERY_RESERVE, ranked.free - edited items)`;
        - and `ranked.counts["query"] >= ranked.reserve`. The forward 3b pass is limited to
          `min(reserve, cap.QUERY_MAX_ITEMS)`; 40 is above 30, so the bound does not bite.

        A range below its reserve is a FAIL, printed with its numbers, and is never excused.
        With thousands of functions carrying a similarity, the query does not run out of
        candidates in practice. If it does, the FD reads it from the numbers.

        It prints the number of ranges checked, and how many had an effective reserve below
        30, with why.
     2. **Specificity improves.** Take the median, over the overflowing ranges with step-2 picks
        on both sides, of each range's median narrowest breadth of its picked step-2 items. The
        rule's median must be lower than the legacy rule's (with the query).
        - Items with no breadths (`inf`) are excluded from the medians.
        - It prints the range count and both medians.
     3. **`EDITED_MAX` admits what the survey predicted** (informational).
        - Compute directly, over the ranges with edits, how many have
          `edited items <= cap.PARAMS.edited_max`.
        - Compare that to `EDITED_PREDICTION = (8, 11)`, a labelled constant whose comment cites
          `survey.md` (the operator's recorded prediction).
        - It prints both.
        - FAIL here means only "the count differs from the prediction". It is information for
          the FD, never a reason to change a value.
   - **The guard** holds for this code too: it never reads the replay or backtest cases. The
     existing AST guard test covers `survey.py` and `survey_render.py`.
7. **Help and usage text:**
   - `scripts/test_map/__main__.py`'s `--query` help says the query orders the in-file picks and
     gets reserved query slots, with no step-2 order;
   - `scripts/test_history/__main__.py`'s replay usage drops "under both step-2 orders" and names
     `survey --checks`;
   - the usage-pin test in `the_one/agents.md` follows only if it needs to.

   `agents.md`'s prose (`STEP2_ORDER`, "both step-2 orders", about lines 3815-3818) is Leg 2b's
   docs (DD12).

## Acceptance Criteria
- [x] `cap.Params`, the four constants (with the checkpoint comment), `cap.PARAMS`,
      `STEP_EDITED`, `STEPS` (with `edited` second) and `LEGACY_STEPS` all exist.
      `cap_rule.Params is cap.Params`. `cap.run`'s default is `cap.PARAMS`, and `cap.rank(inp)`
      with no params is the legacy rule. A unit test pins both.
- [x] `select --cap 100 --explain` shows the rule on two real ranges, read-only, on a scratch
      history copy, and the flight log has the `capped:`-equivalent summary and the first 5
      edited, change and query picks of each:
      - `3b405ade^1..3b405ade` with its `strip_title` query shows `edited` picks right after the
        floors (`edited:<file>`) and at least 30 `query` picks under Chromium;
      - `d073132b^1..d073132b` shows 20 edited items and its query picks.
- [x] The `capped:` line from `cap_render` and from `standard_gate.sh` names `edited` second.
      The `cap.rank(...)` legacy tests in `tests/test_test_history_cap.py` pass **unedited,
      except the `query`-order tests that step 5 lists**.
- [x] **The existing `cap.run` stage tests run on the rule.**
      - The `stage` fixture's `measured` fake gains `reached`, `breadths` and the area list, so
        the floor and change assertions stay meaningful under the rule.
      - Reason assertions that pinned legacy reasons are rewritten to the rule's reasons.
      - Each changed test is listed in the flight log with one line on why.
- [x] `tests/test_test_history_cap_rule.py:59`, which pins `cap.STEPS` without `edited`, is
      renamed to state the new contract (for example
      `test_the_gate_steps_include_edited_and_the_legacy_steps_do_not`). Line 68 compares to
      `cap.LEGACY_STEPS`.
- [x] **The `query` order is gone.** `grep -rn "step2_order\|STEP2_ORDER\|ORDERS"
      scripts/test_history/cap.py scripts/test_history/replay.py
      scripts/test_history/replay_render.py` finds nothing. The flight log lists every test
      deleted, renamed and trimmed, or edited for it (step 5's classification).
- [x] `replay --json` has `rules`, `store` (with the error form), `params`, `blind: false` and
      `result` (no `orders`). Each row has `position`, and the backtest has a single state. The
      text's first line is the NOT BLIND header, followed by the rules, the store pin, the
      params, and the per-case position and step. Unit tests pin each, with fakes and no real
      replay run.
- [x] `survey --checks` prints the three checks as specified in Outputs 6. A unit test covers
      each check's computation on synthetic rows, including an effective reserve below 30.
- [x] Every touched module is under 800 lines; ruff passes; `make test-unit` passes.
- [x] The standard gate ran with the query below. The `capped:` line (now with `edited`) and the
      FULL line are in the flight log.
- [x] **FD, after landing:**
      - the store and snapshot hashes are re-checked;
      - `replay --json` is run once on a fresh snapshot copy, under the frozen values;
      - `survey --checks` is run on a fresh copy;
      - both are recorded in the flight log against the bar of 7 of 10, with the held-back
        baseline's 2 of 10 beside them.

## Verification Steps
- `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_test_history_cap.py
  tests/test_test_history_cap_rule.py tests/test_test_history_replay.py
  tests/test_standard_gate.py tests/test_test_history_survey.py -x --timeout 60`, then
  `make test-unit`.
- `git diff -- tests/test_test_history_cap.py` changes only the `stage` fixture, the `cap.run`
  tests and the `query`-order tests listed in the flight log (step 5). No other `cap.rank(...)`
  legacy test changes.
- The two read-only `select --explain` runs (AC 2): `THE_ONE_TEST_HISTORY_DIR=<copy>
  THE_ONE_TEST_ENGINES=chromium .venv/bin/python -m scripts.test_map select --range A..B
  --cap 100 --explain --query=...`. The summary comes from `cap_render.summary`'s lines.
- `THE_ONE_TEST_NETNS=1 make gate QUERY='the capped gate switched to the new rule: edited tests after the floors, step 2 by specificity, slots reserved for the query, a conditional area floor; the query step-2 order retired and the replay printing its rules; the capped picks, the capped line, or the replay output changing'`.

## Implementation Guidance

1. **Parameters and steps in `cap.py`** (Outputs 1).
   - Move `Params` into `cap.py`, and re-export it from `cap_rule`.
   - Add the constants and `PARAMS`, then `STEP_EDITED`, `STEPS` and `LEGACY_STEPS`, and set
     `_Filler`'s default to `LEGACY_STEPS`.
   - Run `tests/test_test_history_cap.py` (it should pass unedited) and
     `tests/test_test_history_cap_rule.py` (it fails at 59 and 68 only). Fix those two as the
     AC says.

2. **`run` on the rule** (Outputs 2).
   - Add `Capped.ranked`, annotated `Any` (with a comment naming `cap_rule.Ranked`) or as a
     string annotation under `TYPE_CHECKING`. `cap.py` cannot import `Ranked` at the top, since
     that is the cycle. `run` calls `cap_rule.rank` directly, through a function-local import as
     `cap.rank` does.
   - Run `tests/test_test_history_cap.py` and read each `cap.run`-test failure. Extend the
     `stage` fixture (about lines 445-495): its `measured` fake returns `reached`, so `a`'s
     floor function is reached at a breadth of 1, plus `breadths` and the area list.
   - Rewrite the reason assertions (about 612 and 643) to the rule's form,
     `change:{score}/{hits}{level}/{n|b}{narrowest}`.
   - Every `cap.run` call is now on the rule: 506, 519, 522, 529, 533, 541, 549, 557, 569, 579,
     581, 612, 634, 637, 643, 658, 670, 675, 687, 690 and 705.
   - A failure that is not explained by the rule's documented behaviour is a bug. Fix the code,
     not the test.

3. **`standard_gate.sh` and its pin** (Outputs 3).
   - `tests/test_standard_gate.py:22`'s `COUNTS` has no `edited` key, which pins the old-JSON
     form. Add a second fixture with `edited`, so both forms are pinned.
   - `replay_render` and `cap_render` iterate `cap.STEPS`, so `edited` appears as a column and
     in the summaries automatically. Do not hand-edit them for it.

4. **Retire the `query` order** (Outputs 4). Remove the code, then fix the tests as classified
   in step 5.
   - **Keep `cap_rule.step2_order`.** It is the rule's own function and shares only a name with
     the retired seam.

5. **The test classification** (the design review's, checked against the working tree):

   **`tests/test_test_history_cap.py`:**
   - `test_step2_query_order_ranks_by_similarity...` (~204): rename and trim to its live half,
     for example `test_step2_hits_order_ignores_similarity` (the first pick is `a`, and the
     reason has no `/0.20`).
   - `test_step2_query_order_keeps_function_level_before_file_level_hits` (~216): rename to
     the hits order, and drop `step2_order` and `similarity`. Its claim stays.
   - `test_step2_query_order_without_similarities_is_exactly_the_hits_order` (~229): delete.
   - `test_a_query_alone_picks_nothing...` (~313) and `test_a_zero_vector_query_ranks...`
     (~322): drop the incidental `step2_order="query"` keyword only.
   - `test_a_query_ranks_once_from_the_stage_s_own_prepared_state` (~617): keep the session
     assertions, and re-derive the reason and `got.step2` under the rule.
   - `test_a_failing_search_degrades_to_the_no_query_order` (~643): drop the keyword. The reason
     becomes the rule's.

   **`tests/test_test_history_replay.py`:**
   - `test_the_replay_passes_the_frozen_rules...` (~145): assert `params` is `cap.PARAMS`, not
     `step2_order in ORDERS`.
   - The `..._once_per_order_and_variant` test (~149): rename. The count is
     `2 * len(VARIANTS)`.
   - `test_the_result_counts_a_missing_target...` (~160): `data["orders"]["hits"]["main"]`
     becomes `data["result"]["main"]`.
   - `test_a_pass_that_holds_only_with_the_floor...` (~172): its text line follows the new
     header. Rename only if the line states a new contract.
   - `test_a_search_failure_is_said_at_the_top` (~185): the WARNING is now line 2, after NOT
     BLIND. Update the index, and keep the name.
   - `test_the_report_has_every_table...` (~196): `orders` becomes `result`. Keep "frozen rules
     (DD14)".
   - `test_write_capped_writes_each_distinct_replay_per_order` (~216): rename (one file per
     unit), with the new suffix and count.
   - The `_Replayer.capped(self, unit, order, variant)` fake and
     `test_the_backtest_column_marks_hit_miss_and_test_gone_per_order` (~257-261): rename, with
     the new signature and a single state.
   - The `judge` tests (~37-65) gain `position` assertions.

6. **The replay** (Outputs 5).
   - Move `_sha256` and `_common_dir` to `common.py`, and have the survey import them. Update
     `tests/test_test_history_survey.py:297`, which calls `survey._common_dir(repo)`, to call
     the `common` helper.
   - Add `REPLAY_RULES`, the store pin with its error form, `params`, `blind`, `position` and
     the NOT BLIND first line.

7. **`survey --checks`** (Outputs 6), with `EDITED_PREDICTION` labelled and cited.

8. **The AC-2 demonstration and a `--checks` smoke run.**
   - Run both on a fresh `cp -a` of `f4snap` under your scratch dir, after the unit tests pass.
   - Paste the AC-2 summaries into the flight log.
   - The `--checks` smoke run proves the command works. Its PASS/FAIL result is recorded by the
     FD's own run. If a check FAILs in your smoke run, report it as found, and do not change the
     check's definition to make it pass.

## Edge Cases
- **A FULL change:** no edited picks, all areas with `:full`, the reserve
  `min(30, free - 0)`, and score last.
- **The replay's no-floor variant:** `floors=False` with `PARAMS` gives `free = cap`.
- **A replay row for an error run** (a string `capped`): `position` and `rank` are `None`.
- **`standard_gate.sh` with an older JSON** that has no `edited` key: `counts.get` prints
  `edited 0`.
- **`survey --checks` with no overflowing range for a check:** print "no ranges", and count it
  as neither PASS nor FAIL.

## Files Affected
- `scripts/test_history/cap.py`, `cap_rule.py`, `cap_render.py`, `common.py`, `replay.py`,
  `replay_render.py`, `survey.py`, `survey_render.py`, `__main__.py`
- `scripts/test_map/__main__.py` (help), `scripts/standard_gate.sh` (the `capped:` line only)
- `tests/test_test_history_cap.py` (the `stage` fixture, `cap.run` tests and `query`-order tests
  only), `test_test_history_cap_rule.py`, `test_test_history_replay.py`,
  `test_standard_gate.py`, `test_test_history_survey.py`
- possibly `the_one/agents.md` (the usage pin only)
- `flight-log.md`, this leg's status

## Citation Audit
Checked against the working tree after Leg 1b (FD, 2026-12-10), with drift repaired by the
design review:
- `cap.py`: the docstring (19), `STEP2_ORDER` (57-58), `STEPS` (69), `Inputs.step2_order`
  (138), `_Filler.__init__` (192), `step2_items`' `by_query` (244), `show_sim` (305), and the
  `step2_order=` uses (579, 621, 685, 694-695, 710) - verified.
- `cap_rule.py`: `RULE_STEPS` is built from `cap.STEP_*` at import (34), so the import cycle
  forces `PARAMS` into `cap.py` - verified.
- `replay.py`: `ORDERS` (26, 28), `step2_order=order` (97), the backtest per-order state (213,
  216), `out["orders"]` (264-274), `_write_capped` (300) - verified.
- `replay_render.py`: `RULES` and every `ORDERS` use listed above - verified.
- `standard_gate.sh:51` and its pin `tests/test_standard_gate.py:189-190` - verified.
- `tests/test_test_history_cap.py`: the `stage` fixture (about 445-495) has no `reached`, so
  the rule's area floor would not run there without the fixture change - verified by the review.
- `tests/test_test_history_cap_rule.py:59` and `:68` pin the five legacy `STEPS` - verified.
