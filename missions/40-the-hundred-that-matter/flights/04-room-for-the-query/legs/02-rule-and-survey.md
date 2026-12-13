# Leg: rule-and-survey

**Status**: completed
**Flight**: [Room for the query](../flight.md)

## Objective
Build the new capped-gate rule as a pure, parameterized ranking (switched off at the gate), with
the data it needs from the resolver. Then build `python -m scripts.test_history survey`, run it
over the 43 survey ranges, and write `survey.md` for the operator's parameter checkpoint. What
any gate, `select`, `--explain`, `--json` or the replay prints is unchanged.

## Context
- **Flight DDs:** DD3 (breadth, tiers, the step-2 order, `Params`), DD4 (edited picks), DD5 (the
  budget), DD6 (the survey and its rules), DD7 (the conditional area floor). The new rule's
  `left out:` text from DD8 is built here as a pure formatter for the checkpoint's sample lines.
  Wiring it into `standard_gate.sh` is Leg 2b.
- **Leg 1a (landed):** `cap.rank()` is a driver over `_floor_picks`, `_change_picks`,
  `_infile_picks`, `_query_picks` and `_score_picks` (`cap.py`, 634 lines).
  - The byte-identical proof passed on 87 outputs. The FD re-runs it at the end of this leg: the
    old path (`params=None`) must still be byte-identical.
  - **The re-recorded store:** commit `835178a6`, sha256 `a38ac264…`, 2,492 passed records.
  - **The frozen history snapshot:** `/tmp/claude-1000/s/846267916884/scratchpad/f4snap/`. Its
    data pin is in the flight log.
  - **The FD's proof directories are off limits:**
    `/tmp/claude-1000/s/846267916884/scratchpad/f4proof/`. So is
    `.claude/worktrees/f4-store`.
- **Gate classes:**
  - `scripts/test_history/**` has a `("none",)` rule (Flight 3, squawk 0491), so a change there
    picks no browser tests and is not FULL.
  - This leg also edits `scripts/test_map/` (the resolver and the selector), which is HARNESS.
    So this leg's gate is FULL, and its last line asks for `make gate-full` before merge. The
    mission's close runs `make gate-release`.
- **Why "switched off":** the operator fixes the four parameter values from the survey (DD6)
  before the rule reaches any gate or the replay. Leg 2a wires the approved values in.
- **Planning figures to reproduce within reason, not to force** (old store, 45 ranges):
  - step 2 overflows in 16 of the 18 ranges with measured hits, with a median of 1,870 items;
  - the full floor is 26 items under Chromium and 36 under both engines;
  - edited functions appear on 11 ranges (2-98 each);
  - the broad units are `api.py` 2,239, `list-pane.js` 1,993, `provider_service.py` 1,481,
    `connectors_api.py` 1,470, `editor.js` 1,457 and `router.js` 1,146.

## Inputs
- `scripts/test_map/per_test_resolve.py`: `Hits` (81-97), `_resolve` (149-207). The loop at
  196-202 already has `len(users)` per resolution entry.
- `scripts/test_history/code_match.py`: `Measured` (28-37), `measured` (58-97). It maps
  `base → aliases.canonical(...)`, applies freshness, and sums counts per catalog item.
- `scripts/test_map/select.py`: `Selection` (26-54).
  - Floor triggers: `_apply_rule`'s `smoke` action (236-238); the unmeasured branch of
    `resolve` (314-319); `_new_file` (374-389).
  - `col.resolution` (82-86) also sets `smoke`, for any measured change. That is why
    `floor_trigger` is true on every measured change.
- `scripts/test_history/cap.py` after Leg 1a:
  - `Inputs` (118-146);
  - `_floors` (464-488), with one group per mark. Area names repeat: `api-errors` and
    `ui-contracts` each have two marks.
  - `run` (526-634).
- `scripts/test_map/testfiles.py`: `FloorMark` (221), `floor_items` (257), `floor_entries`
  (330), `floor_marks` (357).
- `tests/browser/_floor.py`: 13 `AREAS`, 5 `SECURITY`.
- `scripts/test_history/__main__.py`: subcommand registration (`replay` at 227 is the pattern).

## Outputs
1. **`per_test_resolve.Hits.breadths: dict[str, list[int]]`.** Keyed by store item: for every
   resolution entry `(reason, users)` at either level, each user gets `len(users)` appended.
   `scripts/test_map` knows no threshold. On `hits.error` it is emptied with `function` and
   `file`.
2. **`code_match.Measured` gains two fields:**
   - `breadths: dict[str, list[int]]`, keyed by catalog item: the store item's list,
     concatenated where several store items map to one catalog item. It covers exactly the hits
     that are kept, so it has the same keys as the union of `function_hits` and `file_hits`.
   - `reached: dict[str, int]`: canonical function id → the minimum breadth over all its store
     items' breadths. It is computed **before** the freshness filter: every status counts, and
     only functions in the universe.
3. **`select.Selection.unmeasured_trigger: bool`.** Set true by:
   - a rule's `("smoke",)` action;
   - the unmeasured-path branch (`not usage.measured`);
   - `_new_file`.

   It is never set by `col.resolution` (a measured change), and it is cleared by `set_full`. It
   is not added to `render.as_json`, `render.explain` or any output.
4. **`cap.py`:**
   - `run()` is split into `inputs(...) -> tuple[Capped, Inputs]` (everything up to the rank,
     with the same keyword arguments) and the rest. `run` calls `inputs` and then ranks, with
     unchanged behaviour.
   - `Inputs` gains:
     - `breadths`;
     - `reached`;
     - `area_functions: dict[str, set[str]]`: area name → the floor function ids marked for it,
       from `_floors`' marks;
     - `area_names: tuple[str, ...]`: `AREAS` from `floor_entries`, the fixed 13;
     - `all_areas: str`: `""`, or the DD7 why (`full`, `error`, `no-base` or `unmeasured`);
     - `units: list[tuple[str, str, int]]` and `hits_error: str | None`, both from the
       resolver's `Hits`, for the survey's diagnostics.
   - `rank(inp, warnings=None, params=None)`: with `params=None` it is exactly Leg 1a's driver.
     With a `Params` it delegates to the new rule and returns its `(picks, counts)`.
   - `_query_picks(inp, fill, limit=None)`: `None` means `QUERY_MAX_ITEMS`, read at call time.
     The old path passes nothing.
5. **`scripts/test_history/cap_rule.py` (new): the rule (DD3-DD5, DD7).**
   - `Params` is a frozen dataclass with `broad_line`, `change_per_file`, `edited_max` and
     `query_reserve`.
   - `STEP_EDITED = "edited"` and `RULE_STEPS = (floor, edited, change, in-file, query, score)`.
   - `step2_order(inp, params) -> list[Step2]`, where `Step2` is `(item, level, hits, tier,
     narrowest, narrow_hits)`. It is DD3's full key.
   - `rank(inp, params, warnings=None) -> Ranked`, where `Ranked` holds `picks`, `counts` (keyed
     by `RULE_STEPS`), `candidates`, `reserve`, `free`, `areas_run` and `areas_total`. `cap.rank`
     returns `(ranked.picks, ranked.counts)`.
   - It reads `cap.INFILE_PER_FILE`, `cap.QUERY_PER_FILE` and `cap.QUERY_MAX_ITEMS` at call
     time, and reuses `cap._infile_picks` and `cap._query_picks`.
6. **`scripts/test_history/cap_render.py`:** `left_out_line(ranked) -> str | None` (DD8 text).
   It is built here and used only by the survey; Leg 2b wires it into the gate.
7. **`scripts/test_history/survey.py` (new) and `__main__.py`:** `survey` (DD6), described under
   Implementation Guidance step 6.
8. **Tests (new files):**
   - `tests/test_test_history_cap_rule.py`: the rule;
   - `tests/test_test_history_survey.py`: the survey's pure parts, its rules and the guard.

   Plus added cases in `tests/test_test_map_per_test_resolve.py` (breadths),
   `tests/test_test_history_code_match.py` (breadths merge and `reached`) and `tests/test_test_map_select.py` (`unmeasured_trigger`). No existing assertion
   is edited.
9. **`missions/40-the-hundred-that-matter/flights/04-room-for-the-query/survey.md`** (new; see
   step 7).
10. The flight log: the Developer's entry.

## Acceptance Criteria
- [x] `Hits.breadths`, `Measured.breadths`, `Measured.reached` and `Selection.unmeasured_trigger`
      exist as specified, each with a unit test that fails without it (falsified: report yes or
      no per test).
- [x] `cap.inputs` and `cap.run` exist. `run` is `inputs` plus the rank and finish, and its output
      is unchanged.
- [x] `cap_rule.step2_order` implements DD3's key exactly:
      - the key is (tier, level, pass, narrowest, -narrow hits, -hits, -score, -churn, seconds,
        id);
      - narrow before broad;
      - `f` before `F` within a tier;
      - pass = `ceil(k / change_per_file)`, where k is the 1-based rank in the (tier, level, file)
        group under the tail key.

      Unit tests show each of the following deciding an order:
      - a narrow `F` item before a broad `f` item;
      - `change_per_file=1` spreading the first picks across files;
      - narrowest breaking ties inside a pass.
- [x] `cap_rule.rank` implements DD4, DD5 and DD7. A unit test pins each:
      - edited picks right after the floors, up to `edited_max` items (all-or-nothing per
        function), with reason `edited:<file>`, and none on FULL;
      - `reserve = min(query_reserve, free - edited items)`, clamped at 0. It is 0 with no
        similarity, and 0 when `inp.triggered` is false;
      - step 2 stops at `free - edited - reserve` in the forward pass;
      - 3b gets up to `reserve` in the forward pass;
      - the give-back runs in order: step 2 continuation, then 3a, then 3b up to
        `QUERY_MAX_ITEMS`;
      - score runs last, on FULL only;
      - the final picks are stably sorted by `RULE_STEPS`;
      - an area entry runs only when one of its floor functions has `reached ≤ broad_line`, or
        when `all_areas` is set. The reasons are `floor:area:<name>` and
        `floor:area:<name>:<why>`. The security entries always run;
      - areas are counted by **distinct name**, never by mark. `api-errors` and `ui-contracts`
        each have two marks. A test has a duplicated name where only one mark's function is
        reached: both of its groups run, and the run count goes up by one name;
      - with a query on an overflowing step 2 under Chromium (one item per function), 3b gets
        at least `reserve` items whenever there are enough query candidates. This is the
        guarantee. Under both engines it is at least `reserve - 1`: `_Filler.add` is
        all-or-nothing, so an odd reserve strands one slot, which the step-2 continuation takes.
        The unit test is Chromium-only.
- [x] `left_out_line` renders DD8's text. It names only the steps whose candidates exceeded their
      picks, with the query as `query N of reserve R`. A unit test pins it.
- [x] `python -m scripts.test_history survey` meets step 6, and its guard test proves it never
      imports or reads the replay or backtest cases.
- [x] `survey.md` is written from a real run (step 7), on a scratch copy of the frozen
      snapshot, with the store hash checked.
- [x] Every touched module is under 800 lines; ruff check and format pass; `make test-unit`
      passes.
- [x] The standard gate ran with the query below, and its `capped:` and FULL lines are in the
      flight log.
- [x] **The FD's re-run of the byte-identical proof** (new side, on a fresh snapshot copy)
      is still identical to the old side: the gate path did not change.

## Verification Steps
- The new and extended test files run under `PYTHON=.venv/bin/python bash scripts/run-tests.sh
  <files> -x --timeout 60`, followed by `make test-unit`.
- `wc -l` on every touched module; `.venv/bin/ruff check` and `.venv/bin/ruff format --check`
  on `scripts/` and `tests/`.
- `THE_ONE_TEST_NETNS=1 make gate QUERY='the per-test resolver and code match gain unit breadths and reached floors, the selector gains an unmeasured trigger, and a parameterized capped-gate rule and survey are added but switched off; the capped picks, floor reasons or selector output changing'`.
- The survey command from step 7, and the FD's proof re-run.

## Implementation Guidance

1. **Resolver: `Hits.breadths`.**
   - In `_resolve`'s loop (`for reason, users in res.items`), for each `user` append
     `len(users)` to an `index → list` dict. Convert it at the end the way `hits.function` is
     converted (`data.tests[i]`).
   - Add the field to `Hits` with a one-line comment. Clear it in `resolve`'s except branch
     beside `function`, `file` and `units`.

2. **Code match: `Measured.breadths` and `reached`.**
   - In `measured`'s loop over `(hits.function, hits.file)`, the same store item can occur in
     both. Its breadths list belongs to the store item, not the level, so take each store item's
     list once, keyed by store item.
   - **`reached`:** after `func` is resolved and `func in functions`, before the status check,
     set `reached[func] = min(reached.get(func, inf), min(hits.breadths.get(store_item, [inf])))`.
     Store only finite values.
   - **`breadths`:** for a kept hit, extend `out.breadths[item]` with the store item's list, at
     most once per (store item, catalog item) pair.
   - Hit counts stay summed as today.

3. **Selector: `Selection.unmeasured_trigger`.**
   - Add `_Collector.unmeasured_trigger = False`. Set it in the `smoke` action branch, in the
     `not usage.measured(...)` branch, and in `_new_file`. Copy it to `sel` beside
     `floor_trigger`, and clear it in `set_full`.
   - Do not add it to `render.py`.

4. **`cap.py`.**
   - **Split `run`.** Move everything up to `out.picks, out.counts = rank(...)` into
     `inputs(...)`, with the same keyword arguments and docstring. It returns `(out, inp)`.
     - `run(...)` sets `t0` first, then calls `out, inp = inputs(...)`, then does the rest.
     - `run`'s tail reads `inp.default_seconds`, since the local variable is gone.
     - `out.seconds` is still set by `run` alone.
     - No change to warnings order or content.
     - Initialize `hits = None` before the hits branch, so `all_areas`, `units` and
       `hits_error` can be computed after it.
   - **Fill the new `Inputs` fields.**
     - `breadths` and `reached` come from the `measured` result, filtered to `candidates` as
       `function_hits` is. `reached` is keyed by function id, so it needs no item filter.
     - `area_functions` comes from `_floors`. Return the mark ids alongside, or build them in a
       sibling pass over the same `floor_marks`.
       - **Do not change the `floors` 3-tuple.** Tests build `Inputs(floors=[("area", "chats",
         [a])])`.
       - Build `area_functions` whenever `inp.run_floors` is true.
     - `all_areas` is set in this order:
       1. `full` when `sel.full`;
       2. `no-base` when `change.full_reason or change.base is None`;
       3. `error` when `hits.error`;
       4. `unmeasured` when `sel.unmeasured_trigger or hits.unmeasured or hits.added`.

       The first that holds wins.
   - **`rank(inp, warnings=None, params=None)`.** Branch at the top. When `params` is not
     `None`, call `cap_rule.rank`, imported inside the function to avoid an import cycle, and
     return `(r.picks, r.counts)`.
   - **`_query_picks(inp, fill, limit=None)`.** Resolve `limit = QUERY_MAX_ITEMS if limit is None
     else limit` inside the body. Use it both in the `>= ...` break and in `fill.add(...,
     limit=...)`.

5. **`cap_rule.py`.**
   - **`step2_order`.**
     - Candidates are as in `cap.step2_items`. Every candidate has a `breadths` entry. A
       candidate without one (a defect upstream) is treated as broad with narrowest `inf`, and
       still listed.
     - Narrowest is `min(breadths)`. Narrow hits is `sum(b <= line)`. Tier 0 is narrowest ≤
       line; tier 1 is the rest. Level is `f` if the item is in `function_hits`, else `F`. Hits
       is the count at that level.
     - Tail key: `(narrowest, -narrow_hits, -hits, -score(base), -churn(base),
       seconds(item), item)`. Group by `(tier, level, classify.file_of(item))`, sort each group
       by the tail key, and give pass `ceil(k / change_per_file)`.
     - Final key: `(tier, level_rank, pass, *tail)`.
   - **`rank`.** Follow DD5 in order:
     1. **Floors.** Area entries go in `inp.floors` order, filtered by DD7; then security.
        Reasons are `floor:area:<name>`, or with `:<why>` when `all_areas` is set.
     2. **`free = cap - counts[floor]`.**
     3. **Edited.** Go through `inp.edited` in order. A function already picked is skipped.
        Each pick is `fill.add(STEP_EDITED, f"edited:{file}", floor_items(...),
        limit=edited_max)`. Skip on FULL (`inp.by_score`).
     4. **The reserve.** `reserve = max(0, min(query_reserve, free - counts[edited]))` if
        `inp.similarity and inp.triggered`, else 0.
     5. **Step 2, forward.** Each item is one pick, up to `free - counts[edited] - reserve`
        change items. Reasons are `change:{score}/{hits}{level}/{n|b}{narrowest}`, where
        `inf` prints as `-`. Keep a cursor for the give-back.
     6. **3b, forward.** `cap._query_picks(inp, fill, limit=reserve)`, only when the reserve
        is greater than 0.
     7. **Give-back.**
        - Step 2 continues from the cursor with no limit.
        - Then `cap._infile_picks(inp, fill)`. Its leading edited loop picks the remaining
          edited functions as `in-file:edited`, as today.
        - Then `cap._query_picks(inp, fill)`, which uses the `QUERY_MAX_ITEMS` default.
     8. **Score.** As `cap._score_picks`, on FULL only.
     9. **Order.** A stable sort by `RULE_STEPS.index(step)`.
   - **`_Filler`.** Give `cap._Filler(cap, steps=STEPS)` an optional `steps` argument. The rule
     builds `_Filler(inp.cap, RULE_STEPS)`. `_infile_picks` and `_query_picks` only touch
     `counts[STEP_INFILE]` and `counts[STEP_QUERY]`, so a filler keyed by `RULE_STEPS` works
     with them. `STEPS` itself must not change in this leg: `cap_render` and `replay_render`
     iterate it for the `capped:` line and the JSON `counts`. A test asserts `cap.STEPS` is
     unchanged.
   - **Reading `cap`'s constants.** `cap_rule` imports `cap` as a module at the top, and reads
     `cap.INFILE_PER_FILE` and the rest at call time. It never uses `from ...cap import X`;
     `cap` imports `cap_rule` only inside `rank`.
   - **Areas.**
     - Count by distinct name.
     - `areas_total = len(inp.area_names)` (13).
     - `areas_run` is the distinct area names with at least one group picked.
     - A name with no group under the gate engines counts as not run.
     - `candidates["area"] = areas_total - areas_run`.
   - **`candidates`.**
     - `change`: the length of `step2_order`;
     - `edited`: the items of every edited function in `inp.functions`;
     - `in-file`: the items of every function in a picked file, excluding those already
       counted as edited;
     - `area`: the number of distinct area names **not** run.
   - **No module-level mutable state.** Everything is derived from `inp` and `params`.

6. **The survey (`survey.py`, `python -m scripts.test_history survey`).**
   - **Arguments:**
     - `--history-dir DIR`, required. Refuse if it resolves to the real store dir
       (`store.store_dir(repo=repo)`).
     - `--engines`, default `chromium`, passed as `engines=` to `cap.inputs`.
     - `--expect-store SHA256`. Hash `scripts.test_map.store.per_test_path(<git common dir>)`
       (`.git/the-one-test-map/per-test.json.gz`), and refuse with exit 2 if it differs. The
       per-test store is **not** in the history dir, so `--history-dir` does not isolate it, and
       this hash check is its only protection.
     - **The passed-record count**, for the percentages: read once as
       `len(per_test_resolve.store_usage(path)[0].tests)`.
     - `--top REV`, default `835178a6`. It may be newer, but `a2546415` is the fixed bottom.
     - `--params E,R,L,C`, the display set for the samples.
     - `--json`.
     - `--output FILE`, which must be outside the repo.
   - **Ranges:**
     - the first-parent commits `git log --first-parent a2546415^..TOP`, minus `e6e57c49` and
       `af60ecfa`;
     - each is `c^1..c`;
     - assert the bottom is `a2546415`, and that `f1607fc4` is never in the set.
   - **Per range, built once:**
     - `select.select(repo, range)`;
     - `cap.change_and_files(repo, range)`, with no `source_only` and no `only`;
     - `cap.inputs(..., query=strip_title(subject), directory=history_dir, engines=...,
       files=files, cutoff=<the merge commit's committer date, ISO>)`.

     `base` and `new_rev` are left at their defaults:
     - the base is the selection's own, so the store is newer than every survey base and
       freshness is ignored (DD1's stated bias);
     - `new_rev` is auto, so the resolver translates from `change.new_rev`, an ancestor of the
       store commit.

     `cutoff` bounds scores and churn to the history a gate would have had at that commit,
     as the replay does. Engines are forced to `--engines` (Chromium) even where `sel.engines`
     asks for both. `survey.md` states these settings.
   - **Timing:** the warm seconds per range are timed around `inputs` plus the rank (`inputs`
     alone leaves `out.seconds` at 0).

     Then rank in memory under:
     - the old rule with no query, made by copying `inp` with `similarity={}`;
     - the old rule with the query;
     - every candidate `Params`: `EDITED_MAX` 10/15/20 × `QUERY_RESERVE` 25/30 ×
       `BROAD_LINE` 50/100/200/500 × `CHANGE_PER_FILE` 1/2, with the query.
   - **Report per range (DD6):**
     - commit, subject (short), FULL or not, and the warm cap-stage seconds;
     - step-2 candidates (f and F);
     - overflow under the old rule with no query: step-2 candidates exceed the change picks;
     - the narrow-tier size at each line;
     - edited functions and items, and which `EDITED_MAX` admits them all;
     - the change picks at each `QUERY_RESERVE` against the old rule;
     - the 3b picks at each reserve;
     - the areas run at each line;
     - the median narrowest breadth of the picked step-2 items, new against old;
     - the largest file's share and the number of distinct files among the step-2 picks, at
       `CHANGE_PER_FILE` 1 and 2;
     - the top 5 changed units by breadth (from `hits.units`).
   - **Summary (DD6's rules, computed and printed):**
     - the full floor size, in Chromium items (expected about 26): the sum of the items of
       `inp.floors`, taking the maximum over ranges with `run_floors` (`inp.floors` is empty
       where the floors do not trigger);
     - **`EDITED_MAX`:** the smallest of 10/15/20 that admits every edited function on at least
       80% of the ranges with edits, else 20;
     - **`BROAD_LINE`, for each `QUERY_RESERVE`:** the largest line whose median narrow-tier
       size over the old-rule overflowing ranges is at most `100 - full floor - EDITED_MAX -
       QUERY_RESERVE`, else 50;
     - **For the operator's choices:** what step 2 gives up at reserve 25 against 30, and the
       spread at `CHANGE_PER_FILE` 1 against 2;
     - each line as a percentage of the store's passed records.
   - **Samples:** three ranges, chosen by rule:
     - the overflowing range with the most edited functions;
     - the range with the largest step 2;
     - one FULL range.

     A rule that finds no range prints "none", and never crashes.

     Each sample prints, under `--params` (default: the rule-derived E and L, with R=30 and
     C=1):
     - the picks as `step reason item`;
     - the `left_out_line`;
     - the area reasons.
   - **Never** import `scripts.test_history.replay`, `scripts.test_history.cases` or
     `scripts.test_map.backtest` directly. Never name or open `replay-cases.json` or
     `backtest_cases.json`, and never touch `search.BACKTEST`.
     - The guard test is scoped to `survey.py` (and `survey_render.py`, if split). It checks,
       by AST:
       - the direct imports;
       - every string literal (none contains `replay-cases`, `backtest_cases` or `BACKTEST`);
       - every attribute access (no `.BACKTEST`, no `cases.`, no `replay.`).
     - `search` imports `cases` transitively for its own CLI. That is accepted, because the
       survey calls only `search.strip_title`.
   - **Divert signal:** print any range whose warm cap stage takes over 15 s.
   - **Size.** Split the rendering (markdown, JSON, samples) into `survey_render.py` from the
     start, so each module stays well under 800 lines.
     `tests/test_python_module_size.py` scans only `the_one/`, so this limit is the leg's own,
     and checked by `wc -l`.

7. **Run the survey and write `survey.md`.**
   - Copy the snapshot to a fresh scratch dir:
     `cp -a /tmp/claude-1000/s/846267916884/scratchpad/f4snap
     /tmp/claude-1000/s/846267916884/scratchpad/leg1b/hist`. This is the one place under
     `f4snap` you may read, and only to copy it.
   - Run `.venv/bin/python -m scripts.test_history survey --history-dir <that copy>
     --expect-store a38ac264bf4a15690f9938b1172f541e66fe87d0c7e40e67211f8f99565e03d6
     --output /tmp/claude-1000/s/846267916884/scratchpad/leg1b/survey.md`. Run it in the
     background and wait for its completion notification.
   - Write `survey.md` in the flight dir with the Write tool, from that output. Give it a header
     naming:
     - the store pin;
     - the snapshot data pin;
     - the command;
     - the bias statement from DD1.

     Leave a section `## Operator approval` with the four values blank and the line "Approved:
     (pending)".

## Edge Cases
- **A store item at both levels:** count its breadths once (step 2).
- **A catalog item merged from several store items** (aliases, parametrize): its breadths are
  the concatenation. Narrowest is still `min`.
- **An area with several floor functions:** it is reached if any one of them is.
- **An area whose floor function is not collected under the gate engines:** it is absent from
  `functions`, so `_floors` has no group for it. Its absence is not a run.
- **The reserve when the floors and edited picks fill nearly everything:** `free - edited` can
  be below `query_reserve`. Take the min, never a negative.
- **`similarity` non-empty but `triggered` false:** the reserve is 0, and a query alone never
  runs a docs-only gate.
- **No measured hits** (a docs or test-only change): step 2 is empty. The give-back hands its
  slots on to 3a and 3b.
- **`params` given with `run_floors=False`** (the replay's no-floor seam): no floor picks;
  `free = cap`.
- **An item with both a function-level and a file-level hit:** its level is `f`, its hits are
  the function count, and narrow hits count breadths over both levels. A unit test covers it.

## Files Affected
- `scripts/test_map/per_test_resolve.py`, `scripts/test_map/select.py`
- `scripts/test_history/code_match.py`, `cap.py`, `cap_render.py`, `__main__.py`; new
  `cap_rule.py`, `survey.py`, `survey_render.py`
- `tests/test_test_map_per_test_resolve.py`, `tests/test_test_map_select.py`,
  `tests/test_test_history_code_match.py`; new `tests/test_test_history_cap_rule.py`,
  `tests/test_test_history_survey.py`
- `missions/.../04-room-for-the-query/survey.md` (new), `flight-log.md`, this leg's status

## Citation Audit
Checked against the working tree after Leg 1a (FD, 2026-12-10):
- `per_test_resolve.py::Hits` (81-97): fields as listed; `resolve` (121-145) clears `function`,
  `file` and `units` on an exception; `_resolve` (196-202) iterates `for reason, users in
  res.items` and appends `len(users)` to `units` - verified.
- `code_match.py::measured` (58-97): `canon` via `aliases.canonical(base, functions, index)`; the
  status check before `_catalog_item`; counts summed - verified.
- `select.py::Selection` (26-54), `set_full` (51); `_Collector.resolution` sets `smoke`
  (82-86); the smoke action (236-238); the unmeasured branch (314-319); `_new_file` (374-389) -
  verified.
- `cap.py` after Leg 1a (repaired by the design review):
  - `Inputs` (118-146);
  - `_Filler` counts from `STEPS` (185);
  - `_floors` (464-488);
  - `run` (526-634, ending in `rank`, `step2_items`, `split_children`).

  All verified. `per_test_resolve.Hits` starts at 78.
- `render.py::as_json` (38-57) lists its fields explicitly; `cap_render.as_json` (66-91) lists
  its fields explicitly. So new dataclass fields reach no output - verified.
- `tests/test_test_history_cap.py` builds `Inputs(floors=[("area", "chats", [a])])` (102) -
  verified.
- `testfiles.floor_marks` gives one entry per mark per function; `FloorMark.id` has no
  brackets - verified.
- `tests/browser/_floor.py`: `AREAS` (13), `SECURITY` (5) - verified.
