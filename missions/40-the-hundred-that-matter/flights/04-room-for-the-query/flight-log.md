# Flight Log: Room for the query

**Flight**: [Room for the query](flight.md)

## Summary
Planning (2026-12-10), on branch `flight/04-room-for-the-query` from main `835178a6`.

### Flight Director Notes
- **Planning started at ATC's prompt** after PR #431 (squawks 0501, 0502) merged.
- **Inputs:** the Flight 3 debrief's recommendations (a step-2 budget after measuring step 2's
  size; a truncation line; `rank()` split per step; a conditional floor; the replay's frozen
  rules as a constant) and the mission's optional Flight 4 (alignment).
- **Operator answers (2026-12-10):**
  - scope: budget, then align;
  - judging: parameters frozen from a survey before the replay; the same 10 cases and 7-of-10
    bar, labelled not blind; the backtest alongside;
  - alignment: one session at the end.
- **FD probe at planning** (read-only; `THE_ONE_TEST_HISTORY_DIR` on a scratch copy,
  `THE_ONE_TEST_ENGINES=chromium`, `select --cap 100 --json --range c^1..c`, no query), over the
  last 45 first-parent merges on main:

  | commit | app files | FULL | step 2 | function-level | file-level | test files |
  |---|---|---|---|---|---|---|
  | 3b405ade | 14 | | 2,244 | 2,244 | 0 | 182 |
  | 19fa99cb | 3 | | 611 | 611 | 0 | 67 |
  | 862017b3 | 4 | | 1,993 | 1,993 | 0 | 165 |
  | e6e57c49 | 24 | yes | 2,266 | 2,266 | 0 | 181 |
  | af60ecfa | 30 | yes | 2,275 | 2,275 | 0 | 183 |
  | 9989900a | 4 | | 49 | 49 | 0 | 11 |
  | ee7a7b58 | 24 | | 1,747 | 1,747 | 0 | 153 |
  | 06b86f61 | 2 | | 78 | 0 | 78 | 7 |
  | c25e7321 | 7 | | 687 | 687 | 0 | 74 |
  | e1742f5e | 41 | yes | 2,265 | 2,265 | 0 | 180 |
  | 1aeec56d | 12 | | 9 | 9 | 0 | 7 |
  | d073132b | 30 | | 2,199 | 2,199 | 0 | 179 |
  | 03fd2075 | 1 | yes | 1,431 | 1,431 | 0 | 136 |
  | be54bb4f | 13 | | 2,197 | 2,197 | 0 | 178 |
  | cbba1a73 | 14 | | 2,111 | 2,011 | 100 | 179 |
  | 7518aefa | 3 | yes | 112 | 0 | 112 | 31 |
  | c3df3d73 | 7 | | 2,271 | 369 | 1,902 | 184 |
  | cc8da538 | 3 | | 90 | 2 | 88 | 9 |

  - The other 27: 18 pick no browser test; 9 are FULL with step 2 empty (floor 36, score 0).
  - Step 2 overflows the free slots (64-74) in 16 of 18; median 1,870.
  - Selector median 1.6 s per range (warm).
- **Breadth of the changed units** (`per_test_resolve.resolve`, same store, 10 of the ranges):
  - broad units: `api.py` module level 2,239 tests (3b405ade, be54bb4f); `list-pane.js` lines
    200-838 1,993; `provider_service.py` module level and `create_provider` 1,481;
    `connectors_api.py` module level 1,470; `menu.js` (file level) 1,463; `editor.js` 1,457;
    `router.js` 1,146;
  - mid: `general-tab.js` and `agent-connectors.js` 611, `chats-list.js` 610,
    `connector_entries.py` 554, `admin.js` and `system-page.js` 391;
  - narrow, in the same changes: 2 (`ProposeChangeTool._propose`), 5, 39, 47, 52, 82, 88,
    125-131.
  - FD reading: step 2 floods because a few broad units (module level of large API modules,
    whole JS factories) are each run by about half the suite, and step 2 counts that hit the
    same as a narrow one. Specificity (DD2) is the lever; file-level demotion is not (the flood
    is function-level on ordinary changes).
- **Store:** the per-test store is at `3daba587`; 379 of 2,125 recorded functions are stale
  against main. It is not rebuilt for this flight, so the survey, the replay and the gate read
  the same store.
- **Leg plan (first draft):** three legs. The operator checkpoint sits at the end of Leg 1,
  before the rule is built. This follows the Flight 3 debrief's lesson that a checkpoint must
  come where the decision is still cheap.
- **Design review cycle 1 (Architect, Opus): approve with changes.** It raised 3 high issues, 7
  medium and 5 low, from read-only probes on a scratch copy. It did not run the replay.
  - **High:**
    - DD6 (now DD7): every floor function is stale or missing on the old store, so "reached"
      would never fire;
    - `BROAD_UNITS`'s rule pointed the wrong way, and on the probe data no line fits the
      budget (the narrow-pool medians were 74 at 50 tests and 170 at 200 tests);
    - the order was undefined: the spread across files undid specificity, and the merge of the
      two levels was unstated.
  - **Medium:**
    - `narrowest` needs a min-merge through `Measured`;
    - the budget's arithmetic and order;
    - `candidates` has no path into the run record (`read_capped`, Flight 3 DD11);
    - edited tests rarely run;
    - the survey runs with freshness off;
    - Leg 2 was too large;
    - the proof needed pinning.
  - **Operator answers on its questions (2026-12-10):**
    - re-record the store at Leg 1 start;
    - edited tests get bounded slots after the floors;
    - tier first, then level;
    - narrow hits alone reach an area.
  - **FD calls:**
    - `BROAD_LINE` takes the largest candidate that fits, falling back to the smallest with no
      divert;
    - give-back goes to step 2, then 3a, then 3b, followed by a stable sort by step;
    - `# candidates:` goes in the capped file and the run record;
    - the query shows "N of reserve R";
    - the survey excludes the two backtest commits and never reaches older than `a2546415`;
    - the baseline replay runs at Leg 1 but is held back until after the approval;
    - blind survey checks are added;
    - Leg 2 is split into 2a and 2b;
    - a one-area CSS edit still runs every area (not addressed);
    - the store is pinned by hash.
  - The changes are substantive, so cycle 2 follows.
- **Design review cycle 2 (Architect, Opus): approve with changes.** It confirmed every cycle-1
  issue resolved or resolved in form, and raised 3 new high issues, 8 medium and 10 low.
  - **Its probes:**
    - the full floor is 26 items in Chromium and 36 under both engines;
    - 11 of the 43 ranges have edited test functions (2-98 each);
    - 13 of the 43 ranges are FULL;
    - `0163769d` still resolves through `Shift.between` against a newer store;
    - `test-map-per-test` leaves the map alone.
  - **High issues:**
    - the survey needed a rule that Leg 1 never built;
    - `EDITED_MAX`'s 80% rule had no answer (each candidate admits 8 of 11 ranges);
    - a store stamped with a branch commit would empty step 2 for every other session's gate.
  - **FD calls, all within the operator's answers, with no new design choice:**
    - the rule is built in Leg 1b as a pure `rank(Params)`, switched off at the gate, and the
      survey re-ranks with it;
    - `EDITED_MAX` falls back to the largest candidate;
    - the store is recorded from a detached worktree at `origin/main`, with an ancestor
      assertion;
    - `Hits.breadths` lists carry narrowest, narrow hits and tier, and `Measured.reached` gives
      DD7's reach before freshness;
    - the proof drops the clock fields, and the FD compares by sha256 so the Developer never
      sees the baseline;
    - nothing new reaches any output before the proof passes;
    - one frozen history snapshot serves the proof, the survey and both replays, with separate
      copies for the two proof sides;
    - the floor and the divert use the Chromium figure (26) and one formula;
    - the survey shows the areas each range reaches under each `BROAD_LINE`;
    - Leg 1 is split into 1a and 1b;
    - the store's own unmeasured and added paths also run every area;
    - the old store is backed up;
    - the lows' wording, units and counts (43 ranges, 13 FULL).
  - **The review closes at two cycles, the maximum.** The spec goes to the operator for
    approval.
- **2026-12-10: the operator approved the spec** ("yes", to "Should I mark Flight 4 ready and
  start flying it?"). The status goes `planning` → `ready`, and the FD starts
  `/mission-control:agentic-workflow flight 04 mission 40`.
- **2026-12-10, flight start.**
  - **Phase file:** `.flightops/agent-crews/leg-execution.md` is loaded and its structure is
    valid. Developer Sonnet, Reviewer Haiku (no security surface: `scripts/` and the gate's
    output only).
  - **Status:** `ready` → `in-flight`. The branch is `flight/04-room-for-the-query`
    (`a2b390f9`), and there are 5 legs.
- **Leg 1a (`store-and-split`), FD steps (DD1):**
  - **The old store is backed up** to `scratchpad/f4store/per-test-3daba587.json.gz` (sha256
    `cbcf401ce706b31f3c8ae1da1880f9e2fb2aa883c1e53acc49939d14059d05c5`; header commit
    `3daba587`, `floor_percent` 90).
  - **The host was quiet:** load 0.24, with no pytest, uvicorn or playwright processes.
  - **A detached worktree** `.claude/worktrees/f4-store` (gitignored) sits at `origin/main`
    `835178a6`, with its own venv (`uv sync --all-extras --frozen` with
    `UV_PROJECT_ENVIRONMENT` set to the worktree's `.venv`). `the_one` resolves to the
    worktree's copy.
  - **The recording:** `THE_ONE_TEST_NETNS=1 THE_ONE_TEST_HISTORY=0 make test-map-per-test`
    from that worktree. The log is `scratchpad/f4store/record.log`.
- **Leg 1a design.** The leg is `legs/01-store-and-split.md`.
  - **Risk tier: low.** It is a behaviour-preserving split inside one module:
    - no signature changes;
    - no consumer changes;
    - the tests are left unedited;
    - and it is guarded mechanically by DD2's byte-identical proof, which the FD runs.

    So there is no Developer design review, and the flight-end Reviewer covers the code.
  - **The step functions stay in `cap.py`.** Tests patch `cap.INFILE_PER_FILE`, and a moved step
    would read the other module's constant. This is within DD2's acceptable variation.
  - **The proof driver** is `scratchpad/f4proof/proof.py` (FD-only). It produces 87
    normalized outputs per side, after one discarded warm-up run on each side's own snapshot
    copy. Its outputs go to `scratchpad/f4proof/{old,new}/`, which the Developer is never
    pointed to.
- **The store re-record finished: 19:07 to 19:54, exit 0.**
  - **Smoke check:** collected 2,493, recorded 2,493, missing 0, extra 0, unattributed 0.
  - **Not passed:** one record, `test_flow_agents_scale.py::test_filter_keystroke_cost_webkit_reported`,
    which skips under a Chromium-only run.
  - **The store pin (DD1):**
    - header commit `835178a66faf758532759b401658b20580d80268`;
      `git merge-base --is-ancestor` against `origin/main` passes;
    - sha256 `a38ac264bf4a15690f9938b1172f541e66fe87d0c7e40e67211f8f99565e03d6`;
    - **2,492 passed records** (the old store had 2,531), with 238 shared;
    - `recorded_at` `2026-12-11T01:54:21+00:00`.
  - **Shape unchanged:** the same 15 header keys, `floor_percent` 90, `schema` 1. The "store
    differs in shape" divert does not fire.
  - Raw dir kept: `raw-pertest-20261210-190733-w201mb54`.
- **The frozen history snapshot (DD1).**
  - `.git/the-one-test-history/` was copied once to `scratchpad/f4snap/`. The real dir was
    untouched since 13:27, because the recording ran with `THE_ONE_TEST_HISTORY=0`.
  - **Per-file hashes:** `scratchpad/f4snap.SHA256SUMS`.
    - **The data pin** is the sha256 of the manifest lines without the caches (`catalog/`,
      `vectors.npz`): `16474a795e624757cf0c297ea56f23685b068c8e997831ab5d839966ab8ea532`.
    - **The data files:**
      - `backfill.jsonl` `18a4dff3`;
      - `durations.json` `5ccc5321`;
      - `failures.jsonl` `2017a455`;
      - `replay-cases.json` `e26c24d1`.
  - **The proof copies:** `f4proof/hist-old` and `f4proof/hist-new`, one per side.
- **The proof's old side** runs from `.claude/worktrees/f4-store` (`835178a6`) on `hist-old`.

- **Leg 1a (store-and-split), Developer entry.**
  - **Implemented:** `scripts/test_history/cap.py::rank` is now a driver over `_floor_picks`,
    `_change_picks`, `_infile_picks`, `_query_picks` and `_score_picks`, sharing one `_Filler`,
    then extending `warnings` with `fill.skipped`. Shared helpers became module functions
    `_score`, `_seconds`, `_unpicked(inp, fill, fn)` and `_fkey(inp, fn)`. `by_query` is derived
    from `inp.similarity` inside each step. `INFILE_PER_FILE`, `QUERY_PER_FILE` and
    `QUERY_MAX_ITEMS` remain global reads at call time. The module docstring's step list names
    the functions. cap.py is 634 lines (was 602). No other source or test file changed
    (`git diff --stat -- tests/` empty).
  - **Checks:** `ruff check` and `ruff format --check` pass on cap.py. The three iterate files:
    182 passed. `make test-unit`: 13835 passed, 12 skipped. The gate's own unit tier (under
    `THE_ONE_TEST_NETNS=1`): 13831 passed, 16 skipped.
  - **Gate query:** `the capped gate's ranking split into one function per step (floors,
    measured hits, in-file picks, query picks, by score); the order, reasons or counts of the
    capped picks changing`
  - **Gate line:** `standard gate: capped: 0 item(s) of at most 100 (floor 0, change 0, in-file
    0, query 0, score 0)`, then `no browser tests selected`, exit 0. The log also shows a
    Playwright host-dependency error on browser install (WSL host libraries), unrelated to the
    change. The change touches harness (`scripts/test_history/**`), so it is FULL (the gate
    did not print the FULL line in my grep; the brief says it will be): **`make gate-full` is
    needed before merge.**
  - **Byte-identical proof:** left to the Flight Director.

- **Leg 1a, FD: the byte-identical proof passes (DD2).**
  - **Determinism first.** The old side was run twice, from `.claude/worktrees/f4-store`
    (`835178a6`), on two fresh copies of the snapshot (`hist-old`, `hist-old2`). The two sets of
    87 `SHA256SUMS` are equal, so a later difference cannot be noise.
  - **The new side** ran from the main checkout with the split, on `hist-new`. Each side's
    warm-up run was discarded.
  - **The result: IDENTICAL, 87 of 87.**
    - Every run exited 0 and parsed.
    - The outputs are 43 ranges × (no query, `strip_title` query) plus `replay --json`,
      normalized by dropping `seconds`, `load` and `capped_files`.
  - **DD9's held-back baseline** (the old rule on the new store) is `f4proof/new/replay.json`,
    sha256 `426e1874ca1dd80e…`. Its content is not read or recorded until the Leg 1b checkpoint
    approves the values.
- **FD correction to the Developer's entry, and to DD10's "every leg's gate will be FULL".**
  - Flight 3 (squawk 0491) gave `scripts/test_history/**` a `("none",)` rule
    (`scripts/test_map/rules.py`, `Rule("test-history", ...)`). It is not HARNESS. A change
    confined to the cap stage therefore selects no browser tests and is not FULL. Its unit tests
    are its check.
  - So Leg 1a's 0-item gate is correct, and no `make gate-full` is owed for it.
  - Legs that touch `scripts/test_map/**` or `scripts/standard_gate.sh` (Leg 1b's resolver and
    selector fields, Leg 2b's `left out:` line) will be FULL, as DD10 says. The flight still
    closes on `make gate-release`.
- **Leg 1a landed.** The Developer took about 9 minutes. The checkpoint is met: the store
  re-recorded and pinned (its commit an ancestor of `origin/main`), the snapshot frozen, and the
  proof passed.
- **Leg 1b (`rule-and-survey`) design.** The leg is `legs/02-rule-and-survey.md`.
  - **Risk tier: high.** It changes shared shapes with consumers:
    - `Hits` (the resolver);
    - `Measured` (the code match);
    - `Selection` (the selector);
    - `Inputs`, with `cap.run` split into `inputs` plus the rank.

    It also adds a CLI, and it touches HARNESS (`scripts/test_map/`). So a Developer design
    review runs before implementation.
  - **FD calls inside the DDs:**
    - the rule lives in a new `cap_rule.py`, so `cap.py` stays under 800 lines;
    - `cap.rank(..., params=None)` keeps the old path;
    - `STEPS` is unchanged in this leg (the gate's `capped:` line reads it), and `edited`
      exists only in `cap_rule.RULE_STEPS`;
    - the `floors` 3-tuple is unchanged (tests build it), and `Inputs.area_functions` carries
      the floor ids;
    - `left_out_line` is built here as a pure formatter for the checkpoint's samples, and Leg
      2b wires it into the gate;
    - the survey takes `--history-dir` (refusing the real store dir) and `--expect-store`;
    - the FD re-runs the byte-identical proof at the leg's end as the guard that the gate path
      is unchanged.
  - **Design review (Developer, Sonnet): approve with changes.** 2 high, 4 medium and 3 low
    issues, all incorporated.
    - **High:**
      - the survey needs `hits.units`, `hits.error` and the passed count, so `Inputs` gains
        `units` and `hits_error`; the passed count comes from `store_usage`; and
        `--expect-store` hashes `per_test_path`, which the history dir does not isolate;
      - areas are counted by distinct name (`api-errors` and `ui-contracts` each have two
        marks), with `Inputs.area_names` holding the fixed 13.
    - **Medium:**
      - the 3b guarantee is stated for Chromium, and as `reserve - 1` under both engines (an
        odd reserve strands one slot);
      - the survey's seams are named: `files=` from `change_and_files`, the cutoff at the
        merge's committer date, the base and `new_rev` at their defaults, and engines forced;
      - the timing and `default_seconds` after the `run`/`inputs` split;
      - the guard test is scoped to the direct imports, string literals and attributes of
        `survey.py`. `search` imports `cases` transitively, which is accepted.
    - **Low:**
      - citation drift repaired;
      - the 800-line limit is the leg's own (the size test scans only `the_one/`), so
        `survey_render.py` is split out from the start;
      - `_Filler(cap, steps=STEPS)` is named.
    - **Suggestions taken:** `hits = None` before the branch; how the full-floor figure is
      computed; "none" for a sample rule with no match; a test with both levels.
    - **No second review.** The changes fill in detail and make no structural change, so the
      leg is `ready`.

- **Leg 1b (rule-and-survey), Developer entry.**
  - **Implemented (all switched off at the gate; `params=None` is Leg 1a's driver):**
    - `Hits.breadths` (resolver), `Measured.breadths` and `Measured.reached` (code match),
      `Selection.unmeasured_trigger` (selector; in no output).
    - `cap.inputs(...) -> (Capped, Inputs)` with `cap.run` as inputs plus rank and finish;
      `Inputs` gains `breadths`, `reached`, `area_functions`, `area_names`, `all_areas`, `units`,
      `hits_error`; `_floors` returns `(groups, area_functions)` (the 3-tuple of `Inputs.floors`
      is unchanged); `rank(inp, warnings, params=None)`; `_query_picks(inp, fill, limit=None)`;
      `_Filler(cap, steps=STEPS)`. `STEPS` is unchanged.
    - New `cap_rule.py` (`Params`, `Step2`, `step2_order`, `rank` -> `Ranked`), `left_out_line`
      in `cap_render.py`, `survey.py` and `survey_render.py`, and the `survey` subcommand.
  - **Small choices inside the DDs:**
    - `Ranked` also carries `picked` (items per step, with a leftover edited function picked as
      `in-file:edited` counted as edited) so `left_out_line` compares like with like, and `step2`
      (the whole order).
    - The forward 3b limit is `min(reserve, cap.QUERY_MAX_ITEMS)`, so the query maximum still
      binds.
    - `cap.inputs` reads `measured.breadths`, `measured.reached` and `hits.units`/`unmeasured`
      with `getattr`, because the existing stage tests stub both with partial shapes and no
      existing assertion may be edited.
    - `the_one/agents.md` "Test catalog and search (M40 F2)" gained a `survey` bullet because
      `tests/test_test_history_search.py::test_every_command_in_the_usage_text_is_in_the_agents_md_section`
      requires every command of the usage text to be named there (the full docs are DD12, Leg 2a).
  - **Module lines:** `cap.py` 722, `cap_rule.py` 241, `survey.py` 491, `survey_render.py` 295,
    `cap_render.py` 109, `code_match.py` 110, `select.py` 462, `per_test_resolve.py` 212,
    `__main__.py` 264 (all under 800).
  - **Tests added (no existing assertion edited):** `tests/test_test_history_cap_rule.py` (37),
    `tests/test_test_history_survey.py` (21), plus 3 in `test_test_map_per_test_resolve.py`, 4 in
    `test_test_history_code_match.py`, 3 test functions (6 cases) in
    `test_test_map_select.py`.
  - **Falsified (the fix removed or mutated by editing, the test fails, restored):**
    - **yes:** breadths append (2 resolver tests); once-per-pair breadths, concatenation,
      reached before the freshness filter, reached minimum (code-match tests); each
      `unmeasured_trigger` source (smoke action, new file, unmeasured edited path) and the
      `set_full` clear (selector tests); the DD3 key (tier, level, pass, narrowest / narrow hits /
      hits), edited picks and `edited_max`, the reserve (less edited), no reserve untriggered,
      step-2 forward stop, forward 3b, step-2 continuation, give-back order (3a before 3b), the
      final stable sort, call-time reading of `cap` constants, area filter, inclusive line,
      distinct-name counting, `:<why>` reasons, score, the params delegation, `_all_areas`
      order, `_floors` area functions, the `inputs`/`run` split (`default_seconds`),
      `left_out_line`, `_query_picks` limit; the survey's ranges (excluded, never, bottom),
      `EDITED_SHARE`, largest-line choice, full floor max, sample tie order, the real-dir
      refusal and the store-hash refusal.
    - **no:** `test_breadths_are_emptied_with_the_hits_on_an_error` passes without the
      `hits.breadths = {}` clear. Nothing after the assignment of `hits.breadths` can raise, so
      the clear is purely defensive and no input reaches it. The test pins the contract only.
  - **Unit results:** `make test-unit` first run 13906 passed, 12 skipped, 1 failed (the
    agents.md usage-text pin above, fixed). The gate's own unit tier under
    `THE_ONE_TEST_NETNS=1` then ran 13903 passed, 16 skipped. Ruff check and format pass on
    `the_one/ tests/ scripts/ evals/`.
  - **Gate query:** `the per-test resolver and code match gain unit breadths and reached floors,
    the selector gains an unmeasured trigger, and a parameterized capped-gate rule and survey are
    added but switched off; the capped picks, floor reasons or selector output changing`
  - **Gate lines:** `standard gate: capped: 76 item(s) of at most 100 (floor 26, change 0,
    in-file 0, query 40, score 10)`, and `standard gate: FULL change (harness or build file
    changed: scripts/test_map/per_test_resolve.py (rule full-suite-harness)): this gate ran a
    capped set; run `make gate-full` before merge`. Browser part: `PARALLEL_RESULT rc=0
    total=51s lanes=3 engines=chromium failed=-`, exit 0. **`make gate-full` is owed before
    merge.**
  - **Survey:** `python -m scripts.test_history survey --history-dir <scratch>/leg1b/hist
    --expect-store a38ac264bf4a15690f9938b1172f541e66fe87d0c7e40e67211f8f99565e03d6 --output
    <scratch>/leg1b/survey.md` on a fresh `cp -a` of the frozen snapshot (an earlier one-range
    smoke ran on a separate, deleted copy). Runtime 2 min 38 s; no range over 15 s warm
    (slowest 3.7 s, median 1.9 s). Written to `survey.md` in this flight directory.
    - **Rule results:** full floor 26 items (Chromium); `EDITED_MAX` 20 (8 of 11 ranges with
      edits fit at 10, 15 and 20, short of 4/5); `BROAD_LINE` 50 at `QUERY_RESERVE` 25 (budget
      29) and at 30 (budget 24), because the median narrow tier over the 15 overflowing ranges is
      37 at line 50 (74 at 100, 90 at 200, 112 at 500), above both budgets, so the rule takes the
      smallest.
    - **For the operator:** median step-2 picks over overflowing ranges with a query: old rule
      74, reserve 25: 49, reserve 30: 44. `CHANGE_PER_FILE` 1 against 2: median 18 against 16
      distinct files, largest file's share 13.2% against 15.1%.
    - **Planning figures:** 15 of 43 ranges overflow (the plan's 16 of 18 with hits was on 45
      ranges and the old store); edited functions on 11 ranges (2-98), as planned.
    - Areas: every area runs on `full` and `unmeasured` ranges whatever the line (9 non-FULL
      ranges carry an unmeasured trigger); only 5 measured ranges are decided by the line.
  - **The FD's byte-identical re-run:** not mine to see. The old path is untouched in output:
    `cap.rank(inp)` with `params=None` runs the same fill functions, and `run` is `inputs` plus
    the unchanged rank and finish.

- **Leg 1b checkpoint: the operator approved the values** (2026-12-10, through the session's
  AskUserQuestion).
  - **Approved:**
    - `EDITED_MAX` 20 (rule-derived);
    - `QUERY_RESERVE` 30 (the operator's pick, recommended);
    - `BROAD_LINE` 50 (rule-derived);
    - `CHANGE_PER_FILE` 1 (the operator's pick, recommended).
  - **Shown:** the survey's tables and samples. **No replay result was shown.** The held-back
    baseline was neither read nor recorded before the approval.
  - The step-2 budget is `100 - 26 - 20 - 30 = 24`, at or above the divert floor of 20.
  - `survey.md` records the approval.
- **FD observations for Leg 2b**, from the survey samples. These are wording only, within DD8's
  acceptable variation:
  - `left_out_line` prints `query 40 of reserve 30` on a FULL range, where the query **exceeded**
    its reserve through the give-back. It reads as a shortfall, so print the query only when it
    got fewer than its reserve.
  - The other steps print what was left out of their candidates (`change 2,176 of 2,200`, as
    DD8's example does). `query N of reserve R` prints picks instead. The two should read
    distinctly, so that the query form is not mistaken for a count of tests left out.
- **Leg 1b, FD: the byte-identical proof re-run passes.**
  - The new side ran from the working tree after Leg 1b, on a fresh snapshot copy
    (`f4proof/hist-new2`). Its 87 of 87 `SHA256SUMS` are identical to the old side.
  - So the gate path (`params=None`, `STEPS`, every renderer, the replay) is unchanged in
    output.
- **Leg 1b landed.** The checkpoint is met: the survey is written and the values are approved.
- **DD9: the held-back baseline (the old rule on the new store), recorded after the approval.**
  - The source is `f4proof/new/replay.json` (sha256 `426e1874…`, the new side of Leg 1a's proof).
    It is equal to the old code on the same store.
  - **The `hits` order catches 2 of 10**, both at step `change`, against a bar of 7. That is
    Flight 3's 2/10, unchanged under the re-recorded store.
    - The targets' step-2 ranks are 131, 386, 409, 410, 319, 413, 544, 51, 125 and 70.
    - The change slots are 74, so ranks 51 and 70 are caught.
    - Step 2 has 2,246 candidates (752 function-level, 1,494 file-level).
    - `fallback_lines` is 121 (`socket.js`, `router.js`).
  - The variants (non-source-only, without the floor, added files leaking) are all 2 of 10.
    The `query` order catches 0 of 10.
  - So the re-recorded store alone does not move the replay. Any change in Leg 2a's result is
    the rule's.
- **Leg 2a (`switch-on-and-replay`) design.** The leg is `legs/03-switch-on-and-replay.md`.
  - **Risk tier: high.** It switches the gate's behaviour, changes the `capped:` line and the
    replay JSON, and retires a seam that tests pin. A Developer design review runs.
  - **FD calls:**
    - **The legacy path stays as a measurement baseline.** `cap.rank(params=None)` is the
      survey's "old" columns and blind check 2, and 38 tests pin it. The gate and the replay
      use `PARAMS`.
    - **`STEPS` gains `edited`**, with a `LEGACY_STEPS` filler, so legacy counts are
      unchanged.
    - **The FD runs the replay once after landing.** The Developer tests the replay's code
      with fakes and never runs it on real data, so nothing can be tuned toward the 10 cases.
    - **The blind checks are `survey --checks`.**
    - **The `capped:` line in `standard_gate.sh` gains `edited` in this leg** (the rest of
      that file is Leg 2b's). Without it the line would no longer sum to the item count.
  - **Design review cycle 1 (Developer, Sonnet): approve with changes.** 3 high, 5 medium and 3
    low issues, all incorporated. The leg was rewritten in place, so no stale text sits upstream.
    - **High:**
      - **The import cycle** forces `Params`, `PARAMS`, the four constants, `STEP_EDITED`,
        `STEPS` and `LEGACY_STEPS` into `cap.py`, with `cap_rule` re-exporting them.
      - **The existing `cap.run` stage tests change meaning under the rule.** The `stage`
        fixture gains `reached`, `breadths` and the area list, and the legacy reasons are
        rewritten. The "unedited" claim now covers only the `cap.rank(...)` legacy tests.
      - **`test_test_history_cap_rule.py:59` and `:68`** pin the legacy `STEPS`, and are renamed
        or adjusted.
    - **Medium:**
      - `_Filler` defaults to `LEGACY_STEPS`;
      - `inputs()` takes no `params`;
      - the backtest's per-order state, and `replay_render.RULES` replaced by `REPLAY_RULES`;
      - the blind checks use the effective reserve, and the 8/11 is a labelled prediction
        constant compared to a computed count;
      - the replay's store pin gets an error form, and the helpers are shared through
        `common.py`.
    - **Low:**
      - `_write_capped` naming;
      - `run` keeps `Ranked` as `Capped.ranked` and drops its legacy branch (dead code: the
        survey uses `cap.rank` directly);
      - `standard_gate.sh` uses a literal tuple.
    - **The full test classification** for retiring the `query` order is in the leg (step 5).
  - **Second review cycle** spawned, because the changes were substantive.
  - **Design review cycle 2 (Developer, Sonnet): approve with changes.** No new high issue.
    2 medium and 4 low, all incorporated.
    - **Medium:**
      - blind check 1 is defined on `counts["query"] >= reserve`, with no escape for an
        uncountable "query exhausted" (`Ranked.candidates` has no `query` key);
      - the AC's "legacy tests unedited" now excepts the `query`-order tests step 5 lists.
    - **Low:**
      - `tests/test_test_history_survey.py:297` follows `_common_dir` into `common`;
      - `Capped.ranked` is annotated without importing `Ranked`, because of the cycle;
      - check 3 is informational, computed directly, and FAIL only means the count differs from
        the old store's prediction;
      - keep `cap_rule.step2_order`.
    - **Suggestions taken:** a second `standard_gate` fixture with `edited`, and the renderers'
      automatic `edited` column.
    - **Two cycles, the maximum.** The leg is `ready`.

- **Leg 2a (`switch-on-and-replay`) implemented (Developer).** Not committed; the leg is `landed`.
  - **Done:** `cap.Params`, the four approved constants (checkpoint comment), `PARAMS`,
    `STEP_EDITED`, `STEPS` (edited second), `LEGACY_STEPS`; `cap_rule` re-exports them;
    `cap.run(..., params=PARAMS)` ranks with `cap_rule.rank` and keeps `Capped.ranked`; the
    `query` step-2 order retired (`STEP2_ORDER`, `Inputs.step2_order`, the seams, `show_sim`,
    the replay's `ORDERS`); `standard_gate.sh`'s `capped:` line names `edited`; the replay prints
    `NOT BLIND` first, `REPLAY_RULES`, the store pin (error form when no store), `params`, and
    per-case position and step (`judge` gains `position`); `result` replaces `orders`; one backtest
    state; `_write_capped` one file a unit; `survey --checks` (three blind checks); help and usage
    text. `sha256_file` moved to `common.py` (the survey now uses the existing
    `common.common_dir`, so no duplicate); the replay uses both. The grep for
    `step2_order|STEP2_ORDER|ORDERS` over `cap.py`, `replay.py`, `replay_render.py` is empty.
  - **Module lines:** `cap.py` 739, `cap_rule.py` 225, `replay.py` 344, `replay_render.py` 168,
    `survey.py` 591, `survey_render.py` 305, `common.py` 130; `tests/test_test_history_cap.py`
    800 (the module-size test passes).
  - **Tests added (falsified):**
    - `test_the_stage_ranks_with_the_rule_under_the_given_params_and_keeps_its_result` (cap): yes
      (ignored `params`; and `ranked=None`);
    - `test_the_parameters_live_in_cap_with_the_approved_values_and_the_rule_re_exports_them`
      (cap_rule): yes (BROAD_LINE 51);
    - `test_the_gate_steps_include_edited_and_the_legacy_steps_do_not` (renamed, see below): yes
      (STEPS without edited);
    - `test_the_per_step_line_carries_the_edited_count_of_the_new_json_form` and the renamed
      per-step test (standard_gate): yes (old tuple in the script);
    - replay: `test_the_position_is_the_one_based_index_among_all_the_picks`, the position
      asserts in the judge tests, `test_the_result_carries_the_rules_the_params_the_blind_flag_and_the_store_error`,
      `test_the_store_pin_is_the_headers_commit_the_files_hash_and_the_passed_count`,
      `test_the_text_leads_with_not_blind_then_the_rules_the_pin_the_params_and_each_position`:
      yes each (position dropped; rules emptied; wrong header key; NOT BLIND moved);
    - survey: `test_the_reserve_check_*` (pass, below-30 count, fail with numbers, no ranges),
      `test_the_specificity_check_*`, `test_the_edited_check_compares_...`,
      `test_the_light_analysis_...`, `test_the_checks_print_pass_or_fail_with_the_numbers`:
      yes for the reserve-fail (honoured-count term removed), the specificity-fail (`<` to `<=`)
      and the edited check (prediction changed); the others are shape tests, not falsified
      (no).
  - **Deleted:** `test_step2_query_order_without_similarities_is_exactly_the_hits_order` (cap):
    the query order is gone, so there is no second order to equal.
  - **Renamed and trimmed:**
    - `test_step2_query_order_ranks_by_similarity_...` to `test_step2_hits_order_ignores_similarity`
      (cap): keeps the live half;
    - `test_step2_query_order_keeps_function_level_...` to
      `test_step2_hits_order_keeps_function_level_...` (cap): drops `step2_order` and similarity;
    - `test_the_gates_steps_are_unchanged_...` to
      `test_the_gate_steps_include_edited_and_the_legacy_steps_do_not` (cap_rule): the new
      contract;
    - `test_the_per_step_line_the_engines_and_the_query_are_printed` to
      `..._names_edited_second_...` (standard_gate): the line has `edited 0` second;
    - replay: `..._once_per_order_and_variant` to `..._once_per_variant`;
      `test_write_capped_writes_each_distinct_replay_per_order` to
      `..._one_file_for_each_distinct_replay`; the backtest test lost `_per_order`: one state.
  - **Edited:**
    - cap `stage` fixture: `measured` gains `breadths` and `reached` (the area floor and the
      narrow tier need them);
    - `test_a_query_ranks_once...` and `test_a_failing_search_degrades...`: drop `step2_order`,
      reasons become the rule's (`change:0/2f/n1`);
    - `test_a_query_alone_picks_nothing...` and `test_a_zero_vector_query_ranks...`: drop
      `step2_order="query"` only;
    - replay: `..._passes_the_frozen_rules...` (asserts `params is cap.PARAMS`),
      `..._counts_a_missing_target...` (`result`), `..._not_earned` (text without "step 2
      order hits"), `..._search_failure_is_said_at_the_top` (NOT BLIND is line 0, the warning
      line 1), `..._every_table...` (`result`), the `_Replayer.capped` fake (no `order`), and
      three `judge` tests gain `position`;
    - survey test: `survey._common_dir` to `common.common_dir`.
  - **Unit:** `make test-unit` (`THE_ONE_TEST_NETNS=1`): 13918 passed, 16 skipped (the expected
    16 under netns). ruff check and format clean.
  - **Gate:** query as in the leg. Output (FULL, a harness change):
    - `standard gate: capped: 76 item(s) of at most 100 (floor 26, edited 0, change 0, in-file 0, query 40, score 10)`
    - `standard gate: FULL change (harness or build file changed: scripts/standard_gate.sh (rule full-suite-harness)): this gate ran a capped set; run `make gate-full` before merge`
    - the capped browser run passed (rc 0, 3 lanes, Chromium, 54 s). **`make gate-full` is owed
      before merge.**
  - **AC-2 (`select --cap 100 --explain`, Chromium, on a copy of `f4snap`):**
    - `3b405ade^1..3b405ade`, query "An About page in Settings":
      `cap: 100 item(s) of at most 100 (floor 26, edited 8, change 36, in-file 0, query 30,
      score 0)`. First 5 edited: three-plus tests of `test_flow_gleepglorp_drawer_chat.py`,
      `test_flow_jump_to.py` (2) and `test_flow_settings_about.py` (the about-page tests
      follow). First 5 change (`change:S/Hf/b306`, the broad tier): `test_flow_chat_live_updates`,
      `test_shell_rail`, `test_flow_chat`, `test_flow_chat_gleepglorp`,
      `test_flow_chat_thinking_disclosure`. First 5 query: `test_flow_narrow_criteria`
      (settings pages 624x321, padding step-down, clamped values), then `test_theme_picker_listener`
      (2).
    - `d073132b^1..d073132b`, query "usable at the smallest window": `cap: 100 ... (floor 36,
      edited 20, change 14, in-file 0, query 30, score 0)`, gate engines chromium,webkit (the
      selection asked for both, so counts are items). First 5 edited: `test_flow_narrow_criteria`
      (open chat, short-window composer x2 engines, tall window). First 5 change
      (`change:0/Nf/nW`, the narrow tier): `test_flow_narrow_layout`,
      `test_flow_chats_list_unread`, `test_flow_gleepglorp_drawer_shell`, `test_lists_helper`,
      `test_flow_gleepglorp_fill`. First 5 query: `test_flow_narrow_criteria`
      (list columns, modals, criterion 1 at wide widths). Full output files are in the
      Developer's scratch dir (`leg2a/sel-*.txt`).
  - **`survey --checks` smoke run** (copy of `f4snap`, 43 ranges, store sha256
    `a38ac264...e03d6`): check 1 PASS (15 ranges; 0 with an effective reserve below 30), check 2
    PASS (15 ranges; median narrowest breadth 88.0 old, 21 rule), check 3 PASS (8 of 11, as
    predicted). Reported as found; no check or value was touched.
  - **Notes for the FD:** (1) the replay is untested on real data by design. (2) Check 1 passes
    on the survey ranges, but a change with many hits in few files could fall short of the
    reserve (3b takes at most 3 a file); a unit test covers that FAIL.

- **Leg 2a landed** (Developer, about 18 minutes). Its entry is above.
- **Leg 2a, FD: the pins before the replay (DD9).**
  - The store sha256 is `a38ac264…e03d6`, unchanged.
  - The snapshot data pin is `16474a79…`, unchanged.
  - `refs/the-one-test-history/catch-0163769d` → `0163769d`, unchanged.
- **Leg 2a, FD: the replay, run once under the frozen values (DD9). It catches 2 of 10, against
  a bar of 7: FAIL.**
  - **The run:** on a fresh copy of the snapshot (`f4replay/hist`), Chromium, load 2.8 at the
    start, wall 45.4 s. The output is `f4replay/replay.json` (sha256 `1ed24b83…`) and its
    rendered text is `replay.txt`.
  - **The header:** `NOT BLIND`, followed by the rules, the store pin (`835178a66`, 2,492 passed)
    and the params (50/1/20/30).
  - **Caught:**
    - #7 `test_flow_chat_pane.py::test_empty_state_has_hello_the_prompt_and_new_chat`, by
      `query` at position 100 (step-2 rank 388);
    - #8 `test_flow_new_chat.py::test_delete_last_session_returns_to_welcome`, by `change` at
      position 60 (step-2 rank 16).
  - **Missed:** #1, #2, #3, #4, #5, #6, #9 and #10. Their step-2 ranks are 146, 246, 475, 509,
    371, 535, 382 and 200, against 24 change slots. Step 2 has 2,238 candidates.
  - **Contributions:** floor 0, edited 0, change 1, in-file 0, query 1, score 0, none 8.
  - **Per-step counts** (both groups): floor 26, edited 20, change 24, in-file 0, query 30.
  - **Sensitivity:** without the floor, non-source-only and added files leaking are each 2 of
    10, and no case changed.
  - **Against the held-back baseline** (the old rule on the new store, 2 of 10): the same count,
    but different cases.
    - Under the old rule, #8 (step-2 rank 51) and #10 (rank 70) were caught.
    - Under the rule, #8 rises to rank 16, #10 falls to rank 200, and #7 is caught by the query.
    - The baseline's query column was 0 of 10. Under the rule the query step catches 1.
  - **Backtest** (hindsight, no bar): **16 of 19** file hits, against the baseline's 7 of 19
    (the old rule's `hits` column). **Superseded: the post-fix re-run gives 11 of 19.** The
    pre-fix figure counted edited picks taken from the fixing commits' own test edits (see
    "Replay re-run after the Leg 2b fidelity fix" below).
  - **Per DD9 the miss goes to the operator at the alignment session** (Leg 3), with this
    contribution table. Nothing is tuned against the 10 cases.
- **Leg 2a, FD: the blind checks** (`survey --checks`, a fresh copy, store hash checked).
  **All three pass.**
  1. The reserve is honoured on 15 of 15 overflowing ranges, and none had an effective reserve
     below 30.
  2. Specificity improves: the median narrowest breadth of the picked step-2 items is 88 under
     the old rule and 21 under the rule.
  3. `EDITED_MAX` 20 admits 8 of 11 ranges with edits, as predicted.
- **FD finding: the replay's edited picks ignore source-only.** This is a fidelity defect from
  Flight 3, inert until now.
  - `cap.inputs` calls `edited_functions(repo, change, sel.files)` over `change.files`, the
    unfiltered change. The replay's source-only rule (DD14) drops `tests/` paths from the
    resolver's `files`, but not from the edited picks.
  - The replay range `3aa9ea94..0163769d` changes 9 browser test files, so the rule picked 20
    edited items from the fixing commit's own test edits. None of them is a target (edited
    contributions: 0). They took 20 slots that would have gone to step 2.
  - **It does not change the result.** With 44 change slots instead of 24, every miss's step-2
    rank (146 at the lowest) is still out of reach. So 2 of 10 stands either way.
  - The gate never passes `source_only`, so the gate is unaffected.
  - **The fix goes into Leg 2b** (`edited_functions` honours the `files` restriction when one is
    given), with a test, as a fidelity fix to the rules frozen in Flight 3. It is not a tune:
    the result is stated above before it, and it is outcome-neutral by the ranks.
- **Leg 2a checkpoint:** the replay is recorded against 7 of 10 (not blind), with contributions
  and the baseline; the blind checks pass.
- **Leg 2b design (FD).**
  - **Risk: high.** It changes a shared interface (the capped-file format read by
    `run-tests.sh` and the run-record fields) and the harness (`standard_gate.sh`).
  - **The wording call (DD8 allows variation):** the query part prints only on a shortfall,
    as `query short: N of reserve R`.
  - **Design review cycle 1 (Developer, Sonnet): approve with changes.** One high, three
    medium and four low, all incorporated.
    - **High:** `candidates` would have reached `run.json` but not the store. The store's run
      record is built from `record()` kwargs. The leg now adds `candidates` to `record()` and
      `record_parallel`, with a store-side test.
    - **Medium:**
      - the premise "the gate never passes `files`" was wrong. The default gate is unchanged;
        `--source-only` and `--only` now narrow the edited picks too, which is intended;
      - the docs scope gains the `Makefile` `gate:` help, `standard_gate.sh`'s header, the
        capped-file and Recording bullets in `agents.md`, and the crew's copy `left out:`
        instruction.
    - **Low:**
      - `area` comes from `ranked.areas_run`, never from `ranked.candidates["area"]` (which
        counts the areas not run);
      - `candidates` is a flat dict of ints, with `area` and `area_total`;
      - the header order is DD8's;
      - the shortfall test is `<`, never `!=`;
      - the `left_out` test renames are named.
  - **No second review cycle.** Every change applies a fix the reviewer prescribed, with file
    and line, and no design question is left open (I answered its two questions in the leg).
    The flight-end Reviewer covers the result. The leg is `ready`.

### Leg 4 (truncation-and-reading, "Leg 2b"): Developer entry

- **Implemented** (Outputs 1-8): `edited_functions(..., paths=None)` and `inputs` passing
  `{f.path for f in files}`; `left_out_line` with the shortfall-only `query short: N of reserve R`
  (`<`); `cap_render.candidate_counts`, `# candidates:` in `capped_text`, `left_out` /
  `candidates` / `reserve` in `as_json`, the `left out:` line in `--explain` after `cap:`;
  `record.read_capped` returns `candidates` (flat int dict, bad tokens skipped, no key when none
  survive); `store.RUN_FIELDS` gains `candidates`; `record()` / `record_parallel` carry it into
  the store's run record; `standard_gate.sh` prints `left out:` right after `capped:` (FULL
  stays last); docs per DD12 (`agents.md` Capped gate section rewritten for the rule, survey
  bullet moved there with `--checks`, replay bullet with `REPLAY_RULES`, NOT BLIND, 2 of 10 and
  backtest 16 of 19, the Flight 3 debrief sentence; gate-tiers paragraph; Recording paragraph;
  `CLAUDE.md` Gates bullet and `make gate` line; `leg-execution.md` x4; `CONTRIBUTING.md`;
  `Makefile` gate help; `standard_gate.sh` header). Parameters untouched.
- **Module line counts:** `cap.py` 746, `cap_render.py` 140, `record.py` 589, `store.py` 239 (all
  under 800). ruff check and format clean.
- **Tests added (falsified):**
  - `test_edited_functions_honour_the_paths_restriction` (cap): yes.
  - `test_the_stage_passes_the_gates_files_as_the_edited_paths` (cap): yes.
  - `test_the_capped_file_json_and_explain_carry_what_was_left_out` (cap_rule; also guards
    `area` = areas run): yes (both the query part and the `area` source).
  - `test_without_a_ranking_the_capped_file_and_json_have_no_candidates`: no (guards the
    absent case; not falsified separately).
  - `test_read_capped_skips_a_bad_candidates_token_and_omits_the_key_when_none_survive` (6 cases):
    yes (non-ASCII digit case fails when the ascii check is removed).
  - `test_a_capped_run_records_its_candidates_in_the_store`: yes (dropping the
    `record_parallel` pass-through fails it).
  - `test_a_candidates_line_does_not_disturb_the_runner`: no (a compatibility check; the
    runner already ignored unknown `#` lines).
  - `test_left_out_prints_right_after_capped_and_full_stays_last`: yes (disabling the print).
  - `test_no_left_out_line_when_the_json_has_none`: no (negative case).
- **Renamed:** `test_left_out_line_names_only_the_steps_that_left_something_out` ->
  `..._names_the_query_only_on_a_shortfall_and_the_steps_that_left_out` (new wording, plus a
  query-met case; falsified by `!=`: yes); `test_read_capped_reads_the_query_and_the_items_only`
  -> `..._the_query_the_items_and_the_candidates_only`; `test_fingerprint_writes_query_and_items_
  into_run_json_only_when_capped` -> `..._query_items_and_candidates_...`;
  `test_the_writer_accepts_a_capped_runs_query_and_items_only` -> `..._query_items_and_candidates_
  only`. Each carries the new key in its fixture and assertion.
- **Edited:** `_capped` helper in `test_run_tests_capped.py` gained an optional `candidates`
  line; `test_a_run_without_capped_stores_neither_query_nor_items` also asserts no
  `candidates`; the old `query 12 of reserve 30` expectation in the left-out test changed to
  `query short: ...`. None deleted.
- **Unit:** focused files 322 passed; `make test-unit` 13932 passed, 16 skipped (the NETNS
  count); the gate's own unit tier the same.
- **Standard gate** (query: "the capped gate prints what it left out and writes candidate
  counts into the capped file and the run record; the replay edited picks honour source-only;
  the gate output lines, the capped file parser, or the run record changing"), rc 0:
  - `capped: 86 item(s) of at most 100 (floor 36, edited 0, change 0, in-file 0, query 40, score 10)`
  - no `left out:` line (a FULL change has nothing left out)
  - `FULL change (harness or build file changed: Makefile (rule full-suite-harness)): this gate
    ran a capped set; run `make gate-full` before merge` (last line). **`make gate-full` is
    owed before merge.**
- **Real app-code gate** (range `c25e7321^1..c25e7321` on a copy of `f4snap`, query "agent
  connectors section: adding and listing connectors per agent"), rc 0, 0 failed:
  - `capped: 100 item(s) of at most 100 (floor 18, edited 6, change 46, in-file 0, query 30, score 0)`
  - `left out: change 640 of 686, in-file 2,106 of 2,106, area floor 11 of 13 not reached`
  - engines chromium,webkit (engine harness changed: scripts/run-tests.sh); not FULL.
- **Doc grep** (`STEP2_ORDER|both step-2 orders` over agents.md, CLAUDE.md, CONTRIBUTING.md,
  leg-execution.md): no matches.
- **Notes:** the `in-file 2,106 of 2,106` reads as odd (in-file got zero because the cap filled
  first); that is the rule's candidates, left as designed for the FD.

- **Leg 2b landed** (Developer, about 14 minutes). Its entry is above.
  - **The real app-code gate** (`c25e7321`) carried the left-out line:
    `left out: change 640 of 686, in-file 2,106 of 2,106, area floor 11 of 13 not reached`.
  - **Two readings for the alignment session (Leg 3)**, both working as designed:
    - `in-file 2,106 of 2,106`: the cap filled before the in-file step got any slots;
    - `area floor 11 of 13 not reached`: under the conditional floor (DD7), an area's floor
      test runs only when the change reaches it (a store item with breadth at most 50).
    - The wording is the operator's call in the HAT.
- **DD10, FD: the quiet reading. Both are under 300 s.**
  - **Setup:**
    - the store sha256 is `a38ac264…`, unchanged;
    - no other test process was running;
    - `bash scripts/standard_gate.sh` with `THE_ONE_TEST_NETNS=1` and
      `THE_ONE_TEST_ENGINES=chromium`, each on its own fresh copy of `f4snap`
      (`f4dd10/hist1`, `hist2`), run one after the other. Logs are in `f4dd10/`.
  - **Broad, Flight 3's range** (`3aa9ea94..0163769d --source-only`, query "batch A: chat
    instance factory, GleepGlorp drawer and its chat"):
    - started at a load of 0.81;
    - `capped: 100 item(s) of at most 100 (floor 26, edited 0, change 44, in-file 0, query 30,
      score 0)`;
    - `left out: change 2,221 of 2,265, in-file 2,897 of 2,897`;
    - the children took 58, 63 and 64 s, the browser wall was **64 s** (the script 67 s), rc 0.
    - Flight 3's reading of the same range was 84 s.
    - **No edited picks:** `--source-only` now narrows them too (the Leg 2b fix).
  - **A survey range** (`3b405ade^1..3b405ade`, query "An About page in Settings showing the
    version and links"):
    - started at a load of 0.80, after waiting for the host to settle;
    - `capped: 100 item(s) of at most 100 (floor 26, edited 8, change 36, in-file 0, query 30,
      score 0)`;
    - `left out: change 2,213 of 2,249, in-file 2,127 of 2,127`;
    - the children took 65, 63 and 67 s, the browser wall was **68 s** (the script 75 s), rc 0.
  - **The history records** went to the scratch copies only (0 failures).
  - **The expected warnings:** the store is newer than the base (freshness is ignored on these
    past ranges), and the map commit is not an ancestor.

- **The flight review is spawned** (Reviewer, Haiku: the diff touches nothing
  security-sensitive). It covers every uncommitted change of Legs 1a-2b.
- **Flight review (Reviewer, Haiku): [HANDOFF:confirmed]. No blocking issues.**
  - **The Reviewer's checks:**
    - `make test-unit`: 13,936 passed, 12 skipped, which is the Linux default without netns;
    - ruff is clean;
    - there is no new public-key cryptography;
    - no retired symbols remain;
    - the queries match their diffs.
  - **Non-blocking findings, handled:**
    1. **The replay figures predate the Leg 2b fix** (medium). The FD re-ran it once; see below.
    2. **`legs/01-store-and-split.md:90`:** its query held `gate's` inside single quotes.
       Corrected in the leg; this log keeps the query as it ran.
    3. **The artifacts:** Legs 03 and 04's criteria were unticked while `landed`. The FD ticked
       them against the Developers' entries and the Reviewer's verification, and filled
       Deviations below.
    4. **Code** (to a Developer fix pass):
       - `standard_gate.sh:51` is a 112-character line;
       - `survey.py:528` lets a missing per-test store raise a traceback;
       - and the `agents.md` backtest figure.
    5. **Noted only:**
       - `cap.py`'s lazy import of `cap_rule` is deliberate (the cycle);
       - "change N of M" counts include items a floor already took. That goes to the alignment
         session's wording step.
- **FD: replay re-run after the Leg 2b fidelity fix** (once; the store hash was unchanged, on a
  fresh copy `f4replay2/hist`; `replay.json` sha256 `4640e64c…`). It is labelled "after the
  source-only fidelity fix, not blind". It is not a tune: the parameters are unchanged.
  - **Main result: unchanged, 2 of 10.**
    - #7 is caught by the query at position 100.
    - #8 is caught by change at position 42 (60 before the fix: the 20 slots the edited picks
      had taken from the fixing commit's test edits went back to step 2).
    - Per-step: floor 26, edited 0, change 44, query 30.
    - Every miss's step-2 rank is unchanged (146-535).
  - **Backtest: 11 of 19, not 16.** Five rows flipped from hit to MISS:
    - `s10-library-groups`: `test_flow_agents_root_heading.py` and
      `test_flow_provider_library.py`;
    - `m38f2-list-pane-input` and `m36f1-default-agent`: `test_flow_chat_list.py`;
    - `m35f2-util-keys`: `test_ui_library_contract.py`.

    Those hits came from the fixing commits' own edits to the failing test files: the edited
    step picked them by hindsight. **The honest backtest is 11 of 19, against the old rule's 7
    of 19.** Every earlier mention of 16 of 19 is superseded.
- **Leg 3 designed (FD):** `legs/05-alignment.md`, a HAT with the operator present (DD11).
  - **Risk: low**, so there is no design review. The legs are verification steps; a FIX is
    applied by a spawned Developer, and a FEATURE goes through the fix-vs-feature gate.
  - The leg is `ready`.
- **The review's code findings were fixed** (the Developer fix pass); the FD verified them on
  2026-12-10.
  - **`standard_gate.sh`:** the 112-character line is split (`kinds = (...)`). Its two other
    long lines (:88 and :96, message strings) are already in `main`, so they are not this
    flight's.
  - **`survey.py`:** a missing or unreadable per-test store now exits 2 with `survey: cannot
    read the per-test store ...`, not a traceback. A new test covers it.
  - **`agents.md`:** the backtest figure now reads 11 of 19.
  - **The FD's checks:**
    - `make test-unit`: 13,937 passed, 12 skipped (the new test is the one more than the
      review's run);
    - `ruff check` and `ruff format --check` are clean, and `bash -n standard_gate.sh` passes.
- **Leg 3 (alignment) started:** `ready` → `in-flight`, with the operator present.
- **Leg 3, Step 1: the operator's question.** The gate query is written by an agent, never by a
  human, and one sentence fits search poorly. The operator asked for a quick sanity test, run by
  the FD before the Step 1 decision.
  - **The setup:**
    - the 10 replay targets, all from the one range `3aa9ea94..0163769d`;
    - `search` ranks over a copy of the store's catalog (every browser test, not the cap's
      pool);
    - queries are interleaved round-robin into the slots;
    - the script is `scratchpad/measure.py`.
  - **The blind agent:** a Sonnet agent read only the source diff and the tests at
    `3aa9ea94`, not the targets, missions or the store. It worked about 16 s with 3 tool
    calls, and wrote 6 keyword queries and 29 named functions.
  - **Results:**
    - **The replay's one-line query** (the commit subject): best ranks 133-632; 0 of 10 in 30
      slots, and 0 of 10 in 100.
    - **The agent's 6 queries:** best ranks 1-137, with 6 of 10 at rank 33 or better. In 30
      interleaved slots they catch 1 of 10 (5 slots a query); in 60 slots 1 of 10, and in 100
      slots 4 of 10.
    - **The agent's 29 named functions:** 1 of 10 exact, but they name the files of 6 of 10
      targets. The 5 target files together hold 33 tests.
  - **Reading:** the agent's input moves the targets a long way. The loss is in the format:
    one embedding a query, and single-function slots split across queries. Naming files looks
    stronger than naming functions.
  - **Caveats:** one change (the 10 cases share one commit), one quick agent, ranks over the
    whole current catalog. This is a sanity test, not a measurement.
- **Leg 3, Step 1: the operator's decision** (verbatim): "accept it and route the redesign to a
  follow-up. I think we might end up creating an entire project from this research."
  - **The 2-of-10 replay is accepted.** Step 3 reads real changes with today's one-sentence
    query.
  - **FEATURE routed:** an agent-shaped gate input (the agent names test files, plus a few
    keyword queries). It goes to a follow-up, not this flight, and the debrief carries it. The
    operator expects it may grow into a project of its own.
- **Leg 3, Step 2: the changes.** The operator said "just go", so the FD picked four:
  `19fa99cb`, `862017b3`, `ee7a7b58` and `e6e57c49`. Each is read as `<c>^1..<c>`.
  - **The queries:** written by a blind Sonnet agent from each diff alone. It never saw the picks
    (in line with the operator's point that an agent writes the query):
    - `19fa99cb`: "The agent system prompt box and routine form prompt box now open 20 rows tall,
      and a routine's read-only prompt caps at 20 lines; could break prompt textarea sizing,
      overflow and keyboard reachability in the routine details card."
    - `862017b3`: "The Chats list's clear-filter empty-state button now looks primary, and the
      agent delete dialog reports partial chat deletes after a failure; could break list-pane
      empty actions and the agent delete flow."
    - `ee7a7b58`: "Connectors can now admit other bots by id, with a five-in-a-row bot reply cap,
      Discord user lookup, and new peer is_bot database columns; could break inbound dispatch,
      Discord, Telegram and stub connectors, the connector editor and agent Connectors UI, and
      schema migration."
    - `e6e57c49`: "The Chats list gains search and a filter menu, and bulk chat deletes
      (retention sweep, purge, agent delete) now run in chunks; could break the chats list,
      menu and list-pane controls, chat search index, and chat deletion."
- **Leg 3, Step 3: the readings.**
  - **The apparatus:**
    - `select --range <c>^1..<c> --cap 100 --explain` (and `--json`), Chromium;
    - `THE_ONE_TEST_HISTORY_DIR` was a fresh copy (`scratchpad/hist2`);
    - the per-test store hash was `a38ac264…`, unchanged.
  - **The assertions:**
    - each change has 100 picks;
    - 0 picks are without a reason;
    - each change has 30 query picks;
    - the warnings are the expected ones (the map is not an ancestor, and the store is newer
      than the base: two lines say it).
  - **`19fa99cb` (prompt boxes, 3 studio JS files):**
    - `capped`: floor 11, edited 3, change 56, query 30;
    - `left out: change 554 of 610, in-file 930 of 930, area floor 13 of 13 not reached`;
    - the change picks are on target (routines form x30, routines x20);
    - the query picks are mostly off target (settings nav, chart, keyboard and connectors
      contracts).
  - **`862017b3` (chats-list empty action, agent delete dialog, 4 files):**
    - `capped`: floor 26, edited 3, change 41, query 30;
    - `left out: change 1,953 of 1,994, in-file 3,247 of 3,247`;
    - the change step spread one pick over each of 39 files, most of them chat tests that reach
      the broad `chats-list.js` functions;
    - the query picks are on target (the delete dialog, the chat list, the chats list search
      and filters).
  - **`ee7a7b58` (bots by id, 24 files, mostly back end):**
    - `capped`: floor 26, edited 6, change 38, query 30;
    - `left out: change 1,711 of 1,749, in-file 2,079 of 2,079`;
    - the change and query picks are mostly connector UI tests;
    - the query also picked router, nav-guard and reconnect tests.
  - **`e6e57c49` (Chats list search and filter):**
    - FULL (`tests/conftest.py` changed), so there are no edited picks;
    - `capped`: floor 36, change 34, query 30;
    - `left out: change 2,190 of 2,224`;
    - the query picks are on target (the chats list filters, search, unread and mark-read).
  - **The FD's read:** the query decides real picks on 3 of 4 (`862017b3`, `ee7a7b58` and
    `e6e57c49`). On 2 of them it adds tests the change step spread too thinly to reach. On the
    narrow change (`19fa99cb`) the change step already had the tests, and the query was mostly
    noise. Nothing is tuned (the redesign is routed).
  - **The operator's verdict:** "keep all four". No FIX, and no FEATURE beyond the routed
    redesign.
- **Leg 3, Step 4: one real gate.** It ran on `862017b3^1..862017b3` with the blind agent's
  query (the FD chose the change, as the operator said "just go").
  - **First attempt (an FD apparatus error):** `THE_ONE_TEST_HISTORY_DIR=<scratch> make gate`
    exported the scratch store to the unit tier. The unit tier failed
    `test_the_history_store_in_a_test_process_is_not_the_real_one`, correctly: it rejects any
    store a test process did not make itself. The result was 1 failed, 13,932 passed and 16
    skipped (the netns count), and the browser half did not run.
    - Lesson: redirect the history store for the browser half only.
    - The unit tier had passed in full earlier the same night (13,937 passed, fix-pass check).
  - **The browser half** (`scripts/standard_gate.sh`, `THE_ONE_TEST_NETNS=1`, the history store
    on a fresh scratch copy):
    - three expected warnings: the map is not an ancestor, and the store is newer than the base
      (two lines);
    - `capped: 100 item(s) of at most 100 (floor 26, edited 3, change 41, in-file 0, query 30,
      score 0)`;
    - `left out: change 1,953 of 1,994, in-file 3,247 of 3,247`;
    - `engines: chromium`, and the query line echoed;
    - the children took 88, 90 and 90 s, the script 93 s;
    - `PARALLEL_RESULT rc=0`, and the run was not FULL.
    - It started at a load of 4.53, just after the failed unit tier, so it is not a quiet
      reading. The quiet readings stay 64 s and 68 s.
- **Leg 3, Step 5: the wording.** The FD explained the `left out:` parts and the review's note:
  the change counts include items a floor already took, and "area floor N of M not reached"
  reads like a failure. The operator's verdict: "keep as is". No FIX.
- **Leg 3, Step 6: the operator's statement on the criterion "the query decides real picks on
  app-code changes".** The FD drafted it and the operator answered "accepted":
  > "Met for this mission: the query now decides real picks on app-code changes (3 of 4
  > tonight). The replay bar isn't met and won't be with a one-sentence query; the agent-shaped
  > redesign goes to a follow-up, possibly its own project."
- **Leg 3 landed:** `in-flight` → `landed`, with every acceptance criterion ticked.
- **Fix-pass review (Reviewer, Haiku): [HANDOFF:confirmed].** All three findings are resolved
  (`standard_gate.sh:51-52`, `survey.py:528-532` with its new test, and `agents.md:3818`), and
  there are no new problems. Its checks:
  - `test_test_history_survey.py` and `test_standard_gate.py`: 51 passed;
  - `ruff check` is clean.
- **Flight close: `make gate-release`** (both engines; DD10).
  - **The host is not quiet:** load 8.9, from other sessions on the host, with no test process
    running.
  - The FD began waiting for a load below 1.0. The operator: "youre never going to get low
    load".
  - So it ran at once, under load, with `TEST_TIMEOUT=3600`.
  - **Its result is a pass or fail only, not a lane budget reading** (squawk 0259).
  - **The result:**
    - it started at a load of 8.68 and took 41 min;
    - unit: 13,933 passed, 16 skipped (the netns count);
    - browser: 26 lanes in both engines, 2,247 s; 25 lanes rc 0.
  - **The one failure:** `settings-tools` rc 1, with 1 failed and 173 passed.
    - The failed test was
      `test_flow_admin_tools_editor_library.py::test_a_field_422_goes_on_the_field_and_is_not_repeated`.
    - It failed with `ECONNREFUSED` on `POST /api/session/handoff`: the test's server was not
      accepting connections, under load. The test has one earlier recorded failure in the
      history store.
    - The flight touches no browser harness or app code (`the_one/agents.md` only).
  - **The re-run:** `run-tests.sh --lane settings-tools`, both engines, at a load of 6.15:
    174 passed, rc 0. The FD reads the failure as a load flake, not a regression.
- **Flight landed (2026-12-11).**
  - Every leg is `completed`, and the flight is `landed`.
  - Flight 4 is checked off in `mission.md`.
  - **Artifact fix:** Leg 02's acceptance criteria had been left unticked while it was
    `landed` (the review flagged the same in Legs 03 and 04). The FD ticked them against Leg
    1b's Developer entry and the FD's checks above.
  - **The flight's criteria:**
    - **Not met (accepted):** the replay, 2 of 10.
    - **Met:**
      - the capped gate with the query's slots, edited picks and `left out:`;
      - the quiet readings, 64 s and 68 s;
      - "the query decides real picks", per the operator's statement.
  - **The changes are FULL** (harness edits). The `make gate-release` above covers what
    `make gate-full` would.
  - **The commit and draft PR follow**, on the operator's go-ahead. The flight debrief comes
    next, then the mission debrief: Flight 4 is Mission 40's last planned flight.

## Decisions
- **The replay miss (2 of 10, bar 7) is accepted** by the operator at Leg 3, Step 1. The
  agent-shaped gate input is routed to a follow-up, possibly a project of its own; the sanity
  test behind it is in the Leg 3 entries above.

## Deviations
- **The replay's edited picks ignored source-only** (a Flight 3 fidelity defect, inert until
  edited picks existed). It was found after the one replay, and fixed in Leg 2b
  (`edited_functions(paths=...)`).
  - The replay was re-run once after the fix. The main result is unchanged (2 of 10).
  - The backtest is corrected from 16 to 11 of 19.
- **Leg numbering:** the flight names the legs 1a, 1b, 2a, 2b and 3. The leg files are numbered
  01-05 (`01-store-and-split` = 1a, `02-rule-and-survey` = 1b, `03-switch-on-and-replay` =
  2a, `04-truncation-and-reading` = 2b, `05-alignment` = 3).
- **The real app-code gate in Leg 2b** (`c25e7321`, connectors) exercised the new output on a
  past range. It is not a gate of this flight's diff.

## Anomalies
- **A `settings-tools` lane flake under load** at `make gate-release`: `ECONNREFUSED` on the
  handoff mint; a whole-lane re-run passed. It goes to the debrief: is it a squawk, or the
  load?
