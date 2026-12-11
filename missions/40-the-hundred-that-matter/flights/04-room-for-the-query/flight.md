# Flight: Room for the query

**Status**: completed
**Mission**: [The hundred that matter](../../mission.md)

## Contributing to Criteria
- [ ] Replayed over the real catches in the failure history, the capped selection includes the
      failing test in at least two thirds of the cases. It is re-run under a new step-2 rule whose
      parameters are frozen before the replay. It is labelled **not blind**, since Flight 3
      published every target's rank. Whether a pass meets the criterion's "fixed before any
      result is seen" is the operator's call at the mission debrief (DD8).
      **Not met:** the replay caught 2 of 10, and the operator accepted the miss at Leg 3. The
      agent-shaped redesign is routed to a follow-up.
- [x] *(supports)* A local gate runs at most 100 browser tests in floor, code, query order, each
      with its reason (Flight 3, met). Now the query gets slots on ordinary changes, a change's
      own edited tests run, and every capped gate says what it left out (DD4-DD6).
- [x] *(supports)* The browser part of a local gate takes under 5 minutes on a quiet host (Flight
      3, met): re-read under the new rule (DD10). The quiet readings are 64 s and 68 s.
- [x] *(supports)* "An agent can describe a change in plain words and get back the tests that
      check it": the query decides real picks on app-code changes. The operator checks this on
      real changes in the alignment session (DD9). The operator stated it met (3 of 4 real
      changes; Leg 3, Step 6).

---

## Pre-Flight

### Objective
Make room for the query in the capped gate, then align the gate with the operator on real changes.

Flight 3 capped the gate's browser half at 100 items, with a reason for each pick. But its step 2
(the tests whose recorded code the change touches) takes every free slot on almost every
app-code change, so the query steps never run outside FULL changes. The replay caught 2 of 10
against a bar of 7. This flight:
1. Re-records the per-test store.
2. Splits `cap.rank()` into one function per step, with output byte-identical to today.
3. Surveys step 2 across past changes.
4. Has the operator fix the new rule's parameters from that survey, never from the replay's
   targets.
5. Builds the rule:
   - a change's own edited tests right after the floors;
   - step 2 ordered by **specificity** (a narrow and a broad tier by how many tests run the
     changed unit), spread across test files;
   - a **budget** that reserves slots for the query;
   - a conditional area floor;
   - a truncation line on every capped gate.
6. Re-runs the frozen replay and the backtest, and takes the quiet time reading.
7. Closes with one alignment session with the operator.
8. Closes the mission's last flight on `make gate-release`.

### Planning evidence (FD probe and Architect probes, 2026-12-10, read-only on scratch copies)
These are probes of the old store (`3daba587`) over the last 45 first-parent merges on main
(`835178a6` back to `a2546415`), Chromium, with no query. Detail is in the flight log.

**Step 2 floods.**
- 18 ranges have measured hits. Step 2 overflows the free slots in 16 of them, with a median of
  1,870 of the 3,987 Chromium items, spread over up to 184 test files.
- 35 of the 45 ranges predate the store, so freshness is ignored there and every mapped hit
  counts. The Architect's caveat: these numbers are for the "store newer than base" case.

**The flood is function-level, and a few broad units cause it.**
- Tests per changed unit (store items, of 2,531 passed records):
  - `api.py` module level: 2,239 (88.5%, just under the store's 90% strip);
  - `list-pane.js` lines 200-838: 1,993;
  - `provider_service.py` module level: 1,481;
  - `connectors_api.py` module level: 1,470;
  - `editor.js`: 1,457;
  - `router.js`: 1,146.
- In the same changes there are narrow units of 2-131 tests.
- Step 2 counts a hit through a broad unit the same as one through a narrow unit.

**Narrow pools (the Architect's probe).** These are items whose narrowest unit is at or below a
line, on 9 overflowing ranges:

| Line | Pool sizes | Median |
|---|---|---|
| 200 tests | 0, 5, 37, 64, 170, 184, 199, 242, 668 | 170 |
| 50 tests | 0, 5, 37, 64, 74, 89, 113, 129, 130 | 74 |

So the narrow tier often overflows too. The order inside it matters, and the budget is what
guarantees the query.

**Edited tests rarely run.** A change's own edited test functions are picked rarely: 1 of 8
(3b405ade), 2 of 3, and 13 of 98 (d073132b). They sit in 3a, behind step 2.

**Every floor test is stale or missing** against main on the old store, because Flight 3's
`floor` decorators postdate it. Totals on main: fresh 1,685, stale 379, missing 1,171, shared 61.
The re-record (DD1) fixes this for the flight.

### Open Questions
- [x] Scope → budget, then align (operator, 2026-12-10).
- [x] How the new rule is judged → parameters frozen from the survey before the replay. The same
      10 cases and the 7-of-10 bar, labelled not blind, with the backtest and the blind survey
      checks alongside (operator).
- [x] Alignment form → one session at the end (operator).
- [x] The per-test store → re-recorded at the start of Leg 1 (operator).
- [x] A change's edited tests → bounded slots right after the floors (operator).
- [x] Hit levels → tier first, then level (operator).
- [x] What reaches an area → narrow hits only (operator).
- [x] The parameter values → approved at the Leg 1b checkpoint (operator, 2026-12-10):
      `EDITED_MAX` 20, `QUERY_RESERVE` 30, `BROAD_LINE` 50, `CHANGE_PER_FILE` 1 (`survey.md`).

### Design Decisions

**DD1. Re-record the per-test store first, pin it, and freeze one history snapshot
(operator: re-record at Leg 1 start).**
- **The old store is backed up** to the session scratchpad first (`3daba587`), so Flight 3's 2/10
  stays reproducible.
- **The re-record is the first step of Leg 1a, and the FD runs it.**
  - It runs on a quiet host, from a **detached worktree at `origin/main`** (`835178a6` or later):
    `THE_ONE_TEST_NETNS=1 make test-map-per-test`. It takes about an hour, Chromium by the
    Makefile default, with nothing running alongside.
  - `record_per_test` stamps `HEAD`. A store stamped with a branch commit would make every
    other session's gate see "the store's commit is not an ancestor of the base", and step 2
    would come back empty. So before pinning, assert that `header.commit` is an ancestor of
    `origin/main`.
  - It writes only `per-test.json.gz` (atomically) and a `raw-pertest-*` dir. The map at
    `8203c985` is untouched, and the run is opted out of history recording.
- **The pin.** Recorded in the flight log and in `survey.md`:
  - the store's commit;
  - its sha256 (an identity check, since the header carries `recorded_at`);
  - its passed-record count.

  The FD checks the hash by hand before the replay and the DD10 reading, because another session
  could rebuild the shared store. A mismatch stops the run.
- **One frozen history snapshot.** Right after the re-record, the FD copies the real history dir
  once to the scratchpad and pins its hash.
  - Every gate rewrites `durations.json`, and durations break ties in step 2. So the proof, the
    survey, both replays and the blind checks run with `THE_ONE_TEST_HISTORY_DIR` on fresh copies
    of that snapshot, never on the live dir.
  - The proof's two sides each get their own copy, warmed once: `vectors.npz` and the freshness
    writes are shared within a dir.
- **Breadth** counts store items: the store's passed records, most of them with no engine.
  Every threshold below is stated in store items and as a percentage of the passed records, so
  it can be read across a later rebuild.
- **Bias, stated.** Every survey range predates the new store, so on the survey freshness is
  off and every mapped hit counts. A real gate on a fresh store has freshness on, with almost
  every record fresh. The survey usually overstates pools slightly. It can also understate them
  where the line translation drops a changed hunk.

**DD2. Split `rank()` before changing it (Flight 3 debrief, Recommendation 4).**
- `cap.rank()` becomes a short driver over one function per step, sharing `_Filler`:
  - `_floor_picks`;
  - `_change_picks`;
  - `_infile_picks`;
  - `_query_picks`;
  - `_score_picks`.

  A step module (`cap_steps.py`) is an acceptable variation. Every module ends under 800 lines.
- **The byte-identical proof.**
  - **Baseline:** captured from a worktree at `835178a6`, on its own copy of the frozen snapshot
    (DD1).
  - **Ranges:** the 43 survey ranges (13 of them FULL), each with no query and with a fixed
    query (`strip_title` of the merge subject), plus `replay --json`. The replay is the only
    caller of the `step2_order="query"` and `floors=False` seams.
  - **Compared:** the capped JSON (`picks`, `counts`, `children`, `step2`) and the replay JSON,
    normalized first by dropping the clock fields `seconds`, `load` and `capped_files`.
  - **Comparison by sha256 only.** The FD runs it and writes the outputs to an FD-only scratch
    path. The Developer gets "identical" or "different" per file, never the replay's content.
    The new side's replay output is DD9's baseline, so there is no second run.
- **Order within Leg 1a:**
  - the proof runs on the re-recorded store, and old and new code read the same snapshot;
  - the split lands with no rule change;
  - nothing new reaches any output (`step2`'s 3-tuple, the JSON, `replay.judge`) until the proof
    has passed.

**DD3. Specificity: tiers by breadth, then level (operator: tier first, then level).**
- **Breadth of a unit:** the number of store items whose record runs it. `per_test_resolve`
  already has this per unit (`len(users)`).
- **The data:** `Hits.breadths: dict[store item, list[int]]`, one entry per unit the item hits,
  at either level. `per_test_resolve._resolve` appends `len(users)` as it resolves, and
  `scripts/test_map` knows no threshold.
  - `code_match.measured` merges the lists by concatenation where several store items map to one
    catalog item. Hit counts are summed, as today.
  - `Inputs.breadths` carries the merged lists, and `cap` derives everything from them for any
    line.
- **Narrowest of a test item:** the minimum of its breadths.
- **Narrow hits:** the number of its breadths at or below `BROAD_LINE`, counted over both levels.
- **An item's level** is `f` whenever it has any function-level hit, else `F`. `hits` in the key
  is the count at the item's own level.
- **Tiers:**
  - the **narrow tier** holds items whose narrowest breadth is at or below `BROAD_LINE`;
  - the **broad tier** holds the rest.

  No hit is discarded. The store's 90% floor-id strip is unchanged.
- **Step 2's full sort key:**
  - (tier, level, pass, narrowest, -narrow hits, -hits, -score, -churn, seconds, id);
  - tier: narrow before broad;
  - level: function (`f`) before file (`F`) within a tier;
  - pass: first sort each (tier, level, file) group by the tail key (narrowest, -narrow hits,
    -hits, -score, -churn, seconds, id). An item's rank k in its group gives pass
    `ceil(k / CHANGE_PER_FILE)`.

  So a narrow file-level hit comes before a broad function-level one. Within a tier, every
  file gets its first picks before any file gets more, and inside a pass the narrowest unit
  wins.
- **The `query` step-2 order** (Flight 3 DD7, unused since the checkpoint) is retired, with its
  tests, the replay's second column and the `step2_order` seam. This is Leg 2a's, after the
  proof.
- **The rule is built as a pure, parameterized function.**
  - In Leg 1b: a `Params` object (`broad_line`, `change_per_file`, `edited_max`,
    `query_reserve`) passed to `rank`.
  - The survey builds `Inputs` once per range and re-ranks under each candidate set, which is
    cheap.
  - The gate keeps today's behaviour (`Params=None`, the old path) until Leg 2a wires in the
    approved constants. So DD3-DD5 and DD7's selection code is written and unit-tested in Leg
    1b, switched off at the gate.

**DD4. A change's own edited and new tests come right after the floors (operator).**
- The functions that a changed browser-test file adds or edits (`cap.edited_functions`) are
  picked right after the floors, in file order, up to `EDITED_MAX` items, with reason
  `edited:<file>`. The rest of them stay in 3a as today.
- A FULL change has no edited picks (FULL picks no files, as today).

**DD5. The budget: the query is guaranteed its slots.** Every count is in items. Under both
engines a 3a or 3b function costs 2 items. `_Filler.add` is all-or-nothing, so a slot can be
stranded; that is accepted. A step-2 pick is one item (`code_match` maps a store item to one
catalog item).
1. **Free slots:** `free = cap - floor items`.
2. **The reserve:**
   - `reserve = min(QUERY_RESERVE, free - edited items)`;
   - it is 0 with no query, with a failed query ranking ("query ranking unavailable"), or when
     3b is not triggered (`inp.triggered`; a query alone never makes a docs-only gate run).
3. **Forward fill, in step order:**
   - edited (DD4), up to `EDITED_MAX`;
   - step 2 (DD3's order), up to `free - edited - reserve`;
   - 3b (query picks), up to `reserve`, with `QUERY_PER_FILE` and `QUERY_MAX_ITEMS` as today.
4. **Give-back pass:** remaining slots go first to step 2's continuation, then to 3a (in-file,
   by query or by score as today), then to 3b, up to `QUERY_MAX_ITEMS`.
5. **Score** (step 4), on FULL only, last.
6. **Order:** a stable sort by step (floor, edited, change, in-file, query, score) before
   `split_children`, so the capped file and `--explain` keep the mission's order.

**DD6. Parameters come from the survey, by rules fixed now (operator: freeze before the
replay).**
- **The survey** (Leg 1b): `python -m scripts.test_history survey`. It re-ranks with the pure
  `rank(Params)` (DD3), building `Inputs` once per range.
  - **Ranges:** the first-parent merges on main from `835178a6` back to `a2546415`, and never
    older. `e6e57c49` and `af60ecfa` are excluded because they are backtest commits. The range
    set never reaches `f1607fc4` (it holds the replay's fixing commit).
  - **Explicit settings:** engines as an argument (Chromium), the history dir as an argument (a
    scratch copy), and the store pinned by its hash.
  - **Code path:** the gate's own cap stage under each candidate parameter set.
  - **It never reads** the replay cases or the backtest cases.
  - **Per range it reports:**
    - step-2 size;
    - unit breadths;
    - the narrow-tier size under each candidate `BROAD_LINE`;
    - edited functions against what `EDITED_MAX` admits;
    - what step 2 gives up at each `QUERY_RESERVE`;
    - the picks per step;
    - the median breadth of the picked step-2 items against today's order.
  - **The query** for the reserve columns is `strip_title` of the merge subject, as in DD2.
  - **Engines and units:** items under Chromium. The full floor is 26 items under Chromium and
    36 under both engines; the both-engine figures are reported for information.
- **Candidate values and the rule for each**, decided in this order:
  1. **`EDITED_MAX`**: 10, 15 or 20 items.
     - The rule: the smallest value that admits every edited function on at least 80% of the
       survey ranges with edits.
     - If none does, take the largest (20). On the old store each admits 8 of 11 ranges (73%);
       the 22-, 88- and 98-function changes always exceed it.
  2. **`QUERY_RESERVE`**: 25 or 30 (the operator's range). The survey shows what step 2 gives
     up under each, and the operator picks.
  3. **`BROAD_LINE`**: 50, 100, 200 or 500 store items, also shown as a percentage of passed
     records.
     - The rule: the **largest** candidate for which the median of the narrow-tier sizes over
       the overflowing ranges (overflowing under today's rule) fits the step-2 budget. That
       budget is `100 - 26 - EDITED_MAX - QUERY_RESERVE`, using the whole Chromium floor so the
       rule does not depend on DD7.
     - If none fits, take the smallest (50). The narrow tier then overflows, and DD3's order
       inside it decides. That is not a divert.
     - The table also shows, per line, how many areas each range reaches (DD7): the line
       decides how often area floors run.
  4. **`CHANGE_PER_FILE`**: 1 or 2 per pass. The survey shows the spread of picked items (the
     largest file's share, and the distinct files) under each, and the operator picks.
- **The checkpoint** (end of Leg 1b): the operator approves the values in `survey.md`, with
  sample picks and sample gate output lines (DD8's `left out:` line, the area reasons). This
  happens before the rule is switched on at the gate, and no replay result is shown with them.
- **After approval** the values are module constants whose comment names the checkpoint.
  Changing them later is an operator decision, like `CAP`.

**DD7. A conditional area floor (operator: narrow hits only).**
- **Security floor:** always, as today.
- **An `AREAS` entry runs when any of these holds:**
  - **Its floor test is reached.** The floor function (through `aliases.canonical`) has a store
    item whose minimum breadth is at or below `BROAD_LINE`. This is computed from the raw
    breadths before the freshness filter (`Measured.reached`), so a stale floor record still
    counts as evidence.
  - **The gate cannot tell:**
    - the change is FULL;
    - `hits.error` is set ("code match unavailable");
    - the change has no base;
    - or the change has an unmeasured trigger, **even when other measured hits exist**. That
      means:
      - an unmeasured or added path as the selector sees it, or a rule's `("smoke",)` action,
        from a new structured `Selection` field (`unmeasured_trigger`), not from parsing
        `smoke_reasons`;
      - or the resolver's store-relative `Hits.unmeasured` and `Hits.added`. The map
        (`8203c985`) is older than the store, so the selector alone would miss files added
        between them.
- **Not addressed:** a one-area CSS edit fires a `smoke` rule action, so it runs every area. No
  CSS rule is mapped to an area in this flight; that is a later decision.
- **The crash fallback** (`scripts.test_map floor`) still runs the whole floor.
- **`--explain` reasons:** `floor:area:<name>` (reached), `floor:area:<name>:<why>` (FULL,
  unmeasured, error, no-base).
- **Guards and the replay:** `tests/test_floor_set.py` is unchanged; it guards the set, not
  the selection. The replay's floor-leak flags are unchanged.

**DD8. The truncation line, and the run record (Flight 3 debrief, Recommendation 2).**
- **The capped file gains a `# candidates:` header line:** `change=M in-file=M edited=M
  area=N/13`. Counts are in items, except `area`, which counts entries. In `RUN_FIELDS` it is a
  dict of ints keyed by step.
  - `run-tests.sh` already treats other `#` lines as comments.
  - `record.read_capped` reads it.
  - `store.RUN_FIELDS` gains `candidates`.
  - This amends Flight 3 DD11. The pin
    `tests/test_run_tests_capped.py::test_read_capped_reads_the_query_and_the_items_only` is
    updated by a rename that states the new contract, not deleted.
- **`standard_gate.sh` prints a `left out:` line** after `capped:`, for each step whose
  candidates exceeded its picks. For example: `standard gate: left out: change 2,170 of 2,244,
  edited 78 of 98, area floor 6 of 13 not reached`.
  - The query has no "of M": similarity ranks every function. It is shown as `query N of
    reserve R`.
- The FULL line stays the last line.

**DD9. The replay: the same frozen set and bar, on the new store, run once after the freeze.**
- **Unchanged and re-verified per leg:**
  - the 10 cases;
  - the snapshot;
  - the ref `refs/the-one-test-history/catch-0163769d`;
  - Flight 3 DD14's rules (cutoff, today's base, added-files rule, source-only, `strip_title`,
    "missing evidence is a miss").
- **`REPLAY_RULES`:** a constant naming those rules, printed with every result along with the
  store's commit and hash (Flight 3 debrief: "the frozen rules exist only in prose").
- **The baseline:** the old rule on the new store. It is the new side of Leg 1a's proof (DD2),
  kept at the FD-only path. The FD records it in the flight log only **after** the checkpoint
  approves the values, so it cannot influence them.
- **Both replays** (the baseline and the result) run on copies of the frozen snapshot (DD1).
- **The result:**
  - Leg 2a runs the replay once, under the frozen values, against the bar of at least 7 of 10;
  - it prints **not blind**;
  - per case, it prints each target's position and the step that picked it;
  - the backtest column (9 cases, hindsight, no bar) is alongside.
- **Blind checks on the survey ranges** (Leg 2a, mechanical, reported):
  - with a query, 3b gets at least its reserve under Chromium on every overflowing range;
  - the median breadth of the picked step-2 items falls against the old order;
  - on ranges with edited tests, `EDITED_MAX` admits them as DD6 predicted.
- **If it misses the bar:** the result goes to the operator at the alignment session with the
  contribution table. Nothing is tuned against the 10 cases.

**DD10. Measurement and the mission's close.**
- **At the first quiet window after Leg 2a:**
  - the broad Flight 3 reading range, with a real query;
  - and one survey range with a real query;
  - both through `standard_gate.sh` with `THE_ONE_TEST_NETNS=1`, a scratch history copy,
    Chromium, the store hash re-checked.
  - The browser wall must be under 300 s.
- **Every leg's `make gate` will be FULL.** `scripts/test_map/**` and `standard_gate.sh` are in
  HARNESS, so each gate asks for `make gate-full`. The mission's close covers it.
- **The mission's last flight closes on `make gate-release`** (both engines, quiet host,
  `THE_ONE_TEST_NETNS=1`). It is also the lane-budget reading under squawk 0259's rule.
- **The local map** (`make test-map`) is rebuilt on main after the mission lands, as CLAUDE.md
  asks. That is the operator's step, after this flight.

**DD11. Alignment session (Leg 3, the operator present).**
- The operator picks 3-5 real recent changes (a range or a working-tree diff) and writes one
  query for each.
- We read `select --cap 100 --explain --query=...` together: what ran, why, and what was left
  out. Then one real `make gate QUERY='...'` on a change the operator chooses.
- **Inline tuning (FIXES):** the DD6 constants, the floor list and the reason text.
- **Structural changes (FEATURES):** a new step, a different order, or a CSS-to-area mapping go
  through the fix-vs-feature gate as a scoped design review, or to a later flight.
- Every outcome is recorded with its before and after picks.

**DD12. Docs.**
- `the_one/agents.md` "Capped gate (M40 F3)" gains:
  - the tiers and the order;
  - edited picks;
  - the budget;
  - the conditional floor;
  - the truncation line and `candidates`;
  - the sentence the Flight 3 debrief asked for.
- CLAUDE.md's Gates bullet and the crew file's query paragraph say the query has reserved slots.
- CONTRIBUTING, where it describes the picks.

### Citation Audit
Verified against main at `835178a6` (FD; spot-checked by the Architect, cycle 1):

| Citation | Status |
|---|---|
| `scripts/test_history/cap.py`, 602 lines: `CAP` (49), `INFILE_PER_FILE` (51), `QUERY_PER_FILE` (52), `QUERY_MAX_ITEMS` (53); `_Filler` (181); `step2_items` (227: `f` list then `F` list; key `-hits, -score, -churn, seconds, id`, or similarity first under `query`); `rank` (266: floors, step 2, 3a, 3b and score inline) | verified |
| `scripts/test_history/cap_render.py`: JSON keys `counts`, `step2` (`item`, `level`, `hits`), `step2_functions`, `step2_files`, `fallback_lines` | verified |
| `scripts/test_map/per_test_resolve.py::Hits` (81): `function` and `file` keyed by store item, `units` as `(label, level, n items)`; `resolve` (121: keywords `store_path`, `new_rev`, `files`, `leak_added`) | verified |
| `scripts/test_history/code_match.py::measured`: maps store items to catalog items, summing counts; keeps only `fresh` functions | verified (Architect) |
| `scripts/test_history/record.py::read_capped` reads only `# query:` and the item lines; pinned by `tests/test_run_tests_capped.py::test_read_capped_reads_the_query_and_the_items_only` | verified (Architect) |
| `scripts/test_map/rules.py`: the rule action is `("smoke",)` | verified (Architect) |
| `tests/browser/_floor.py`: 13 `AREAS`, 5 `SECURITY` | verified |
| The old per-test store header: commit `3daba587`, `floor_percent` 90, 2,531 passed records; against main: fresh 1,685, stale 379, missing 1,171, shared 61; every floor function stale or missing | verified (FD, Architect) |

### Prerequisites
- [x] Flight 3 merged (`8ec3df76`); squawks 0501 and 0502 merged (`835178a6`).
- [x] The replay ref and snapshot exist. Re-verified at each leg.
- [x] **Leg 1a, first step (FD):** back up the old store; find a quiet window; run `make
      test-map-per-test` from a detached worktree at `origin/main`; assert the store's commit
      is an ancestor of `origin/main`; record the pin; freeze and hash the history snapshot
      (DD1).
- [x] Leg 2a: the store and snapshot hashes are unchanged before the replay.
- [x] Leg 2b: a quiet window for DD10.
- [x] Mission close: `make gate-release`. The host was never quiet, so it ran under load at the
  operator's call.

### Pre-Flight Checklist
- [x] Open questions resolved (the parameter values are set at the Leg 1b checkpoint, by DD6's
      rules)
- [x] Design decisions documented
- [x] Citation Audit complete
- [x] Prerequisites verified (the per-leg re-checks are listed)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
**Leg 1a, the store and the split.**
- The FD re-records the store, records its pin and freezes the history snapshot (DD1).
- `rank()` is split per step (DD2).
- The byte-identical proof, run by the FD by sha256. Its new side is the held-back baseline
  replay (DD2, DD9).

**Leg 1b, the rule switched off, and the survey.**
- `Hits.breadths` through `Measured` and `Inputs`, and `Measured.reached` (DD3, DD7).
- The pure `rank(Params)`:
  - the tiers and the order (DD3);
  - edited picks (DD4);
  - the budget with give-back (DD5);
  - the conditional area floor, with `Selection.unmeasured_trigger` and the resolver's
    unmeasured and added paths (DD7).

  It is unit-tested, and the gate still runs the old path.
- `python -m scripts.test_history survey` and `survey.md`: the candidate table, the areas
  reached, the sample picks and the sample output lines (DD6).
- The leg ends at the operator's approval of the values.

**Leg 2a, switch on and replay.**
- The approved values become constants and the gate uses the new rule. The `query` order is
  retired (DD3).
- `REPLAY_RULES`, the replay and the backtest run once against the frozen values, on the
  snapshot, with the baseline recorded. The blind survey checks follow (DD9).

**Leg 2b, the gate's output, docs and the reading.**
- The `left out:` line, `# candidates:` and the run record (DD8).
- Docs (DD12).
- The quiet reading (DD10).

**Leg 3, alignment** (HAT, operator present): DD11.

**Close:** the flight review, then `make gate-release` on a quiet host (DD10).

### Checkpoints
- [x] Leg 1a: the store is re-recorded and pinned (its commit an ancestor of `origin/main`); the
  snapshot is frozen; the byte-identical proof passes.
- [x] Leg 1b: the survey table is written. **The operator approves `EDITED_MAX`,
  `QUERY_RESERVE`, `BROAD_LINE` and `CHANGE_PER_FILE`**, with the sample picks and output lines.
- [x] Leg 2a (the replay caught 2 of 10 against a bar of 7: FAIL, carried to Leg 3 per DD9;
  the blind checks pass):
  - the replay against 7 of 10 (not blind), with contributions and the old-rule baseline;
  - the blind survey checks.
- [x] Leg 2b: the `left out:` line on a real gate; the quiet reading under 300 s (64 s and
      68 s).
- [x] Leg 3: the operator's alignment session is recorded. The operator accepted the 2-of-10
  replay, kept all four readings and the wording, and stated the criterion met for this
  mission. The agent-shaped gate input is routed to a follow-up.
- [x] `make gate-release` passes (both engines). It ran under load, at the operator's call. Its
  one `settings-tools` flake (`ECONNREFUSED` on the handoff) passed on a lane re-run; see the
  flight log.

### Adaptation Criteria

**Divert if:**
- The split is not byte-identical and the difference is not a bug in today's code. A bug there
  is a squawk, fixed first, with the operator told.
- The re-recorded store differs from the old one in shape (header keys, `floor_percent`): the
  survey's premises change, so it goes to the operator.
- The cap stage takes over 15 s warm.
- The approved values leave step 2 a budget (`100 - 26 - EDITED_MAX - QUERY_RESERVE`, the same
  formula as DD6) under 20 items: the budget starves the code match. Bring it to the operator.
  Every candidate set leaves at least 24 (`100 - 26 - 20 - 30`), so this fires only if the
  operator chooses outside the candidates.
- The replay misses the bar. Do not tune against the cases; bring it to the operator at Leg 3.

**Acceptable variations:**
- Module boundaries in `scripts/test_history/`, each under 800 lines.
- Reason and output wording.
- The survey's candidate lists may gain values; its range set may gain merges newer than
  `835178a6`, never older ones.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `store-and-split`: the store re-recorded and pinned, the history snapshot, `rank()` split,
  and the byte-identical proof with the held-back baseline replay.
- [x] `rule-and-survey`:
  - `Hits.breadths` and `Measured.reached`;
  - the pure `rank(Params)` (tiers and order, edited picks, budget, conditional area floor),
    switched off at the gate;
  - the survey and `survey.md`.

  Ends at the operator's parameter approval.
- [x] `switch-on-and-replay`: the approved constants wired in, the `query` order retired,
  `REPLAY_RULES`, the replay and the blind checks.
- [x] `truncation-and-reading`: the `left out:` line and `# candidates:`, the run record, docs,
  and the quiet reading.
- [x] `alignment` *(HAT)*: the operator's real changes and queries, tuning inside DD11's limits.

---

## Post-Flight

### Completion Checklist
- [x] All legs completed
- [ ] Code merged
- [x] Tests passing (`make gate-release`)
- [x] Documentation updated

### Verification
- The store pin, the byte-identical proof and the held-back baseline replay are in the flight
  log.
- `survey.md` carries the operator's approved values.
- `python -m scripts.test_history replay` prints the result against 7 of 10, "not blind", the
  contributions, `REPLAY_RULES` and the store pin.
- A real `make gate QUERY='...'` on an app-code change shows edited and query picks and a
  `left out:` line.
- The quiet reading is under 300 s, and `make gate-release` passes on a quiet host.
