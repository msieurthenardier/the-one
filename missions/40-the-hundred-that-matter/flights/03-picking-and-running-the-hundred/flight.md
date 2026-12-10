# Flight: Picking and running the hundred

**Status**: completed
**Mission**: [The hundred that matter](../../mission.md)

## Contributing to Criteria
- [x] A local gate runs at most 100 browser tests, each engine's run counted. In order, they are
      the area and security floors, the tests whose recorded code the change touches, then the
      agent's query results. Each pick carries its reason, and the query and the set are logged
      with the run.
- [ ] Replayed over the real catches in the failure history, the capped selection includes the
      failing test in at least two thirds of the cases (DD14: the bar, its frozen rules and the
      breadth flag). *Unmet: the replay caught 2 of 10 under `hits` (operator accepted,
      2026-12-10, `floor.md`).*
- [x] The browser part of a local gate takes under 5 minutes on a quiet host (DD15).
- [x] The full and release gates still run the whole suite, unchanged, and a test pins it
      (DD12).
- [x] *(supports)* "An agent can describe a change in plain words and get back the tests that
      check it": the query now reaches the gate (DD7, DD13).

---

## Pre-Flight

### Objective
Turn the standard gate's browser half from "the files the change touches, or everything" into
at most 100 collected items, picked in a fixed order with a reason each:
1. the area and security floors;
2. the tests whose recorded code the change touches (Mission 39's per-test store, read through
   Flight 2's freshness);
3. the other tests in the files the change touches, **ordered by the agent's query**, then the
   query's own picks from the rest of the suite;
4. by score, only when the selector has no file signal (FULL).

The runner takes the set as three balanced children. `make gate` wires it in with a fallback
that never runs the full suite. A FULL gate (a harness change, a fresh clone) is capped too and
says that `make gate-full` must pass before merge. The crew writes the query: the Developer per
leg and fix pass, checked by the Reviewer. A replay over the history's real catches measures the
selection against a bar fixed now, before any result. A quiet reading checks the 5-minute
target. `gate-full`, `gate-release` and (later) CI still run everything, pinned by a test.

Input: Sortie 25's DD1 and DD6-DD13 ([flight](../../../../sorties/25-a-hundred-browser-tests/flight.md),
four Architect cycles), carried here with Flights 1 and 2's outcomes, the operator's planning
answers and the first Architect review (2026-12-09).

### Open Questions
- [x] The replay set and its bar → DD14 (operator: the 10 real catches carry the 2/3 bar,
      reported with their breadth; the 9 backtest cases scored alongside, no bar)
- [x] Pick order, and a gate with no query → DD7 (operator: floors, code, query, then score on
      FULL only; with no query the query-ordered steps fall back to score and duration, with a
      warning)
- [x] How a query becomes picks → DD8 (operator: top files, then their best functions)
- [x] How the query shares slots with the broad code-match picks → DD7 (operator, after review:
      the tests in picked files with no per-test hit are ordered by the query)
- [x] Who writes the query and how it reaches the gate → DD13 (operator: the Developer, per leg
      and fix pass, through `make gate QUERY='...'`; the Reviewer checks it)
- [x] What a harness change gets → DD12 (operator: capped, plus a printed "run `make
      gate-full` before merge")
- [x] Keeping the replay's commit → DD14 (operator: a local ref and a snapshot of the cases)
- [x] The ranking among measured hits (mission open question; Sortie 25 DD13) → DD7 (operator,
      cycle 2: build a `hits` order and a `query` order, report each target's rank under both,
      pick at the checkpoint)
- [x] The floor list and the two flagged contracts → decided at the checkpoint
- [x] HAT → none (Flight 4 is the alignment flight)

### Design Decisions

**DD1. The cap counts collected items under the gate's engines (Sortie 25 DD1, with the
catalog's items).**
- `CAP = 100` items, counted as pytest collects them under the engines the gate runs. An
  engine-parametrized test costs 2 items under both engines and 1 under Chromium.
- **Counting from the catalog:** the catalog's sync already collects under both engines with an
  explicit environment (`report.collect_items`). The cap stage filters those items to the gate's
  engines (`common.engine_of`) instead of running a second collect. Leg 2 verifies the filtered
  set equals a real Chromium-only collect once and records it. If the catalog's collect failed,
  the cap stage exits non-zero and the gate falls back to the floor (DD12).
- **Picks are items, not functions.** A capped selection lists item ids with their brackets.
  - **A measured hit:** the items whose per-test record hit.
  - **A scored function:** the items that caught something, plus their other-engine twin when
    both engines run.
  - **Any other pick:** one representative item, the first case under each engine that runs.
  - **A floor entry** may name its cases (DD9).
  - A pick that does not fit in the remaining slots is skipped, and filling goes on.
- **Items with no engine** (2,030 of the 5,474 in `durations.json`) count once under any engine
  set.
- **A store item becomes a catalog item** through `aliases.canonical` plus its parametrize
  suffix; when that case no longer exists, the function's representative item stands in.
- **Gate engines:** `sel.engines` when the selector sets it, else `THE_ONE_TEST_ENGINES` (unset
  means both). `make gate` passes Chromium.
- **Excluded:** files in no canonical lane (the runner drops them) and `pixel` tests (already
  outside `-m browser`).
- Raising `CAP` is an operator decision; the constant's comment says so.

**DD2. The universe and identities come from Flight 2's catalog, through a non-CLI API.**
- Functions, files, lanes and items come from `catalog.sync`. Scores and durations go through the
  catalog's aliases (Flight 2 DD5), so a renamed test keeps its score and seconds.
- **A non-CLI API** (Flight 2 debrief, Recommendation 2). The cap stage never imports
  `catalog_cli` or render functions:
  - `freshness.status` is called directly, with an explicit `base` (DD4). The catalog's cached
    block is reused only for the default base; under any other base the result is computed in
    memory and never saved over the cache. `annotate` moves out of `catalog_cli` (which
    `search.py` imports at module level today);
  - `search` gains a reusable session (one backend and one matrix per process) and a ranking
    over a **candidate set**;
  - status names and pick reasons are module constants.
  - The refactor keeps `catalog`, `search` and `search-check` output byte-identical on the real
    tree (the Flight 2 proof pattern).
- **Placement:** the cap stage is `scripts/test_history/cap.py`, since it consumes the catalog,
  search and scores. `scripts/test_map/__main__.py` imports it **lazily**, inside the `--cap`
  branch only. No `scripts/test_map` module imports `scripts.test_history` at module level, so
  the dependency stays one-way at import time (`freshness` already imports `test_map.select`),
  and a broken history package cannot break `select` or the floor fallback (DD12). An AST guard
  test pins that no `scripts/test_map` module imports `scripts.test_history` at module level.
- **Seams for the replay:** `cap.py` takes the resolver's `new_rev`, the freshness base and a
  history-and-churn cutoff as parameters, so the replay drives the gate's own code path rather
  than a copy of it.

**DD3. Code match: a per-test resolver over the per-test store (Sortie 25 DD12).** New module
`scripts/test_map/per_test_resolve.py`.
- **Its own shift.** The per-test store has its own commit (`3daba587`; the map is `8203c985`).
  The resolver builds a `diff.Shift` from the store's commit to the change, reusing
  `scripts/test_map/diff.py`, and runs `usage.Resolver` over an adapter.
- **The adapter** builds a `usage.Usage` from the store (flat id ranges, `py_base` a list aligned
  with `py_files`, `js_ids`), with the store's commit as `map_commit`. It is unit-tested on a
  small synthetic store.
- **Floor ids give no signal.** Ids run by 90% of tests or more are stripped from every record. A
  change that hits only those ids gives no per-test hit, and every candidate becomes a weak pick
  (DD7). A floor hit never counts as "no test".
- **Added paths give no per-test hit.** The gate's rule: a file added by the change routes
  through the selector's `_new_file`, never through the store's usage, even if a later store
  happens to measure it.
- **Hits:** the number of distinct changed units (functions, or files when the resolver fell back
  to file level) a test's record touches. Function-level hits rank above file-level hits.
- **Failure:** any error makes every candidate a weak pick, with a warning; it never raises into
  the selector.

**DD4. Freshness decides which records count (precedence over the resolver).**
- `freshness.status` is called with `base = change.base` (the change's own base, which
  `GATE_SELECT_ARGS="--range A..B"` sets), never its default merge-base. **The replay is the one
  stated exception** (DD14: today's merge-base).
- A test whose record is **`stale`, `missing` or `unknown`** gives no measured hit, whatever the
  resolver says. A `shared` test (empty `py`) gives none either. Only a **`fresh`** record's
  hits are measured hits (step 2). Every test without a measured hit, fresh or not, is still a
  candidate in step 3a when its file is picked (DD7).
- Freshness wins because a hit computed from a stale record is a guess; the resolver's own
  file-level fallback for code changed after the store still applies to fresh records.
- **When every record is `unknown`** because the store is newer than the base (a `--range` that
  starts before the store's commit, or a branch forked before a re-record): precedence is
  switched off, the resolver's hits count as measured, and the gate warns "per-test store is
  newer than the base: freshness ignored".
- Precedence is applied in `cap.py`, not in `per_test_resolve.py`, which stays free of
  `scripts.test_history` (DD2).

**DD5. `Selection.floor_trigger` (Sortie 25 DD6, the one sanctioned change to `select()`).**
- **The field:** a new field that `_select` sets from `col.smoke`. The collector sets
  `col.smoke` in four places:
  - `_Collector.resolution` (line 79), for any measured-code resolution;
  - a `("smoke",)` rule action (line 233), for `the_one/` code or static assets;
  - a path the map never measured (line 314);
  - `_new_file` (line 382).
- **Why a new field:** `set_full` clears the smoke fields, and `smoke_reasons` can be empty while
  `col.smoke` is true, so the cap stage cannot read the trigger any other way.
- **What survives `smoke`'s retirement (DD9):** the `("smoke",)` rule action and `col.smoke`
  stay, renamed to `floor` if wanted, because `floor_trigger` reads them.

**DD6. Selector rules: `scripts/test_history/**` and `standard_gate.sh` (squawk 0491).**
- **`scripts/test_history/**`:** a rule in `scripts/test_map/rules.py` claims it with no browser
  action, so a change there runs the unit tier only. Leg 1 checks that the rule format can say
  "no browser action"; if it cannot, the leg adds the smallest action that can and records it.
- **`scripts/standard_gate.sh`:** added to HARNESS. An edit to it alone selects nothing today
  (it falls under `dev-scripts`).
- `scripts/test_map/**` and `scripts/run-tests.sh` stay in HARNESS.
- A selector test pins all three.
- This saves nothing inside this flight, whose legs also touch HARNESS paths. It is for later
  changes to the history package, which now feeds the selection. Squawk 0491 completes with this
  flight.

**DD7. The selection rule (operator: floors, code, query, score; weak picks ordered by query).**
In order, until the cap:
1. **Floors:**
   - the area floor: about 12-15 items, one happy path per main area, plus contract tests for
     one or two of the most-used `App.ui` factories;
   - the security floor: about 8-12 items covering the widget sandbox frame and its links, the
     OAuth cross-site callback, credential wiring and markdown sanitization.

   The chart-corpus check and the JS API error shapes are flagged for the operator at the
   checkpoint.
2. **Measured hits** (DD3, DD4): fresh records that hit the change, function-level before
   file-level. On a broad change this step alone holds hundreds of tests (about 680 fresh
   functions on the replay range), so its order decides what runs. **Two orders are built**
   (operator, cycle 2), selected by a constant, and the operator picks at the Leg 3 checkpoint:
   - **`hits`:** hits, then score, then churn, then shorter duration;
   - **`query`:** query similarity, with hits as the tie-break (falls back to `hits` with no
     query).
   Sortie 25's "score then hits" variant is dropped: scores are almost all 0 (DD14).
3. **The tests in picked files, ordered by the query:**
   - **3a. Weak picks:** every collected function in a file the selector picked that is not
     already picked. These are the tests with no usable per-test data, or with data but no hit.
     - The test functions a changed test file edits come first, so a commit that edits a test
       runs it.
     - The rest are ordered by the query: top files, then their best functions (DD8).
     - With no query, they are ordered by score, then duration, and the gate warns that no
       query was given.
   - **3b. Query picks:** the query's ranking over the remaining collected functions in any file
     (DD8), up to the query's slot limit. Skipped with no query.
4. **By score:** positive scores, highest first, **only when the selector returns FULL**.

**When each step runs:**
- Floors on `floor_trigger` or FULL.
- Steps 2 and 3a always: on a FULL, the resolver still runs over the change's measured
  `the_one/` files, though FULL picks no files, so 3a is empty.
- 3b whenever a query is given.
- Step 4 on FULL only.

A change that triggers nothing (docs only) runs nothing: **a query alone never makes a no-op gate
run browser tests**. 100 is a ceiling, not a target.

**DD8. Query ranking: top files, then their best functions (operator).**
- Candidates are ranked by similarity. Files are ordered by their best candidate's similarity
  (Flight 2's `--files` roll-up), and from each file the candidates are taken in similarity
  order.
- **3a:** at most 5 functions a file per pass, then the next file, so one large file (the
  largest hold 73, 65 and 64 functions) cannot take the remaining slots or unbalance a child.
- **3b:** at most 3 functions a file, and at most 40 items in all.

  Both constants are tuned at the checkpoint, and their comments say so.
- A pick's reason carries its rank and similarity (`query:<file rank>/<sim>`, or
  `in-file:<file rank>/<sim>` for 3a).
- **If search fails** (`SearchError`, a model load failure): the query steps degrade to the
  no-query order with a warning, never a crash.

**DD9. A `floor` marker replaces `smoke` (Sortie 25 DD7).**
- **The marker:** `@pytest.mark.floor(kind, name, cases=None)`. `kind` is `"area"` or
  `"security"`; `name` is from `tests/browser/_floor.py` (`AREAS`, `SECURITY`).
- **`cases`:** parametrize case ids without the engine prefix. The default is the first case
  under each engine.
- **The filter:** a conftest `pytest_collection_modifyitems` filter, active only with
  `THE_ONE_FLOOR_CASES=1`, keeps the marked cases (or the first per engine) and deselects the
  rest. The fallback and the guard use it.
- **The guard:** `tests/test_floor_set.py` checks:
  - every `AREAS` and `SECURITY` entry has a floor test (AST);
  - the floor is at most 40 items under both engines, counted by one collect subprocess with
    the filter on. That adds a few seconds to the unit tier, where `test_smoke_set.py` ran no
    collect: an accepted trade.
- **Retiring `smoke` (Leg 4):**
  - its `pyproject.toml` entry, `testfiles.smoke_ids` and `_smoke`;
  - `standard_gate.sh`'s `d["smoke"]`, `render.py`, `backtest.py` and `estimate()`;
  - `tests/test_test_map_select.py`'s smoke cases;
  - the smoke paragraph of `the_one/agents.md`.

  The runner's `selected-smoke` child stays: it runs the node ids of a non-capped selection
  file (the manual `--select` mode, unchanged), and its pins in `tests/test_run_tests_lanes.py`
  and `tests/test_test_history_record.py` stay. Renaming it is out of scope.

  `tests/test_smoke_set.py` becomes the floor guard by a rename, not a deletion. DD5's rule
  action and `col.smoke` stay.
- Leg 2 places markers on a **proposed** floor; Leg 4 adjusts them to the approved list.

**DD10. WebKit follows Mission 39's engine rule (Sortie 25 DD8).** No fixed WebKit slice. The
gate runs Chromium unless the selector says the change can break WebKit. Then
engine-parametrized picks cost 2 items. Full WebKit coverage stays in `gate-full`,
`gate-release` and CI.

**DD11. Running the selection: three balanced children (Sortie 25 DD9), and the run record.**
- **The query text is sanitized once,** in `cap.py`, before anything is written: CR, LF and
  tabs become spaces, and it is truncated to 500 characters. The CLI takes it as
  `--query=<text>`, so a query starting with `-` cannot read as an option.
- **The capped file:**
  - it starts with `# capped`, then `# engines: ...`, then a `# query: ...` line (the
    sanitized query, or empty);
  - its `# child 1`, `# child 2` and `# child 3` groups hold item ids;
  - the selector balances the groups longest-first on per-item seconds from `durations.json`
    (5,474 items, mean 1.16 s, median 0.45 s), giving a missing item the median;
  - each file's picks stay in one child.
- **`run-tests.sh`** runs the groups as 3 children. Each child sets `THE_ONE_REQUIRE_WEBKIT=1`
  when the gate runs WebKit. The full, lane and file-selection modes are unchanged.
- **The runner's pins**, in a **new** test file (not `tests/test_run_tests_lanes.py`, 1,207
  lines, squawk 0486):
  - the capped code sits outside the lane-definition block that `shell_lanes.py::regions`
    treats as lane-only edits;
  - a capped file never contains a `FULL` line;
  - the `# engines:` header matches the `THE_ONE_TEST_ENGINES` that `standard_gate.sh` exports;
  - children write junit into `$lane_dir`;
  - an item id containing a space (e.g. `[after-5 times-want1]`) survives the trip.
- **The run record:**
  - `hist_mode` becomes `capped` (it is `full` or `select` today; `record.ORIGIN_OF_MODE`
    already maps `capped`);
  - `store.RUN_FIELDS` gains `query` and `items` (the selection's item ids, about 100 per run,
    a few KB: accepted growth), and Flight 1's allow-list test is updated;
  - `run-tests.sh` passes the capped file's **path** to `history_py fingerprint`, which reads
    the query and the items from it, so no free text passes through shell argv.
- `tests/test_run_tests_lanes.py` keeps passing.

**DD12. Wiring, the fallback, harness changes, and the full-suite pin.**
- **`scripts/standard_gate.sh`:**
  - it calls `python -m scripts.test_map select --cap 100`, with the query from the `QUERY`
    environment variable passed as one `--query="$QUERY"` argument (never interpolated into a
    recipe or a command line);
  - `select()` still never raises;
  - it prints the item count, the counts per step, the engines and the query (or the no-query
    warning).
- **FULL is capped (operator).** A harness change, an unknown map or a fresh clone gets the
  capped set, and the gate prints: "FULL change (<reason>): this gate ran a capped set; run
  `make gate-full` before merge". CONTRIBUTING (lines 54 and 57) and the crew file say the same.
- **Failures:**
  - **Search fails:** degrades with a warning (DD8).
  - **The catalog sync or its collect fails, or the cap stage crashes:** non-zero exit, and the
    gate runs the fallback.
  - **`THE_ONE_TEST_HISTORY=0`:** the cap stage works in memory (a cold embed, about 12 s) and
    says so.
- **The crash fallback:** when the selector or the cap stage exits non-zero,
  `python -m scripts.test_map floor` writes a capped selection of the floor alone.
  - It writes function-level ids from the AST, with no map, store, catalog or collect.
  - Its three children are filled round-robin by file in path order, since there are no
    durations.
  - It runs with `THE_ONE_FLOOR_CASES=1` under both engines.
  - A test shows `floor` works with `scripts.test_history` unimportable.
  - If the fallback also fails, the gate fails. It never runs the full suite.
  - `tests/test_standard_gate.py::test_selector_crash_runs_the_full_browser_suite` and
    `test_a_crashing_selector_runs_both_engines` are inverted and renamed, not deleted.
- **`make gate QUERY='...'`:** the Makefile hands the query to `standard_gate.sh` through the
  environment **unexpanded** (`$(value QUERY)` in a simple assignment: a plain export turned
  `$PATH` into `ATH` in the cycle-2 probe). A test runs `make` itself (a stub runner) with a
  query holding an apostrophe, a double quote and a `$`, and checks it arrives intact. The
  crew file tells the crew to single-quote the query. The gate keeps its name and tiers; its
  help text changes.
- **A FULL gate's set:** floors, then 3b's query picks, then positive scores. It can be well
  under 100 items (about 75 today): 100 is a ceiling.
- **`--explain`** prints each pick's reason: `floor:area:<name>`, `floor:security:<name>`,
  `change:<score>/<hits>`, `in-file:<rank>/<sim>` (or `in-file:edited`, `in-file:score`),
  `query:<rank>/<sim>` or `score:<n>`.
- **The full-suite pin (mission criterion):** a new test pins that:
  - the `gate-full` and `gate-release` recipes run `test-browser` with no selection and no cap;
  - `run-tests.sh --parallel` without `--select` schedules every canonical lane.
- **Docs:** the CLAUDE.md "Gates (M39)" bullet, `the_one/agents.md` "Gate tiers (M39 F1)" and its
  smoke paragraph, CONTRIBUTING lines 54-57, and the Makefile help.

**DD13. The crew's query step (operator: the Developer writes it, the Reviewer checks it).**
- **Where:** `.flightops/agent-crews/leg-execution.md` (project configuration, not a plugin file).
  It keeps the structure the agentic-workflow skill validates.
- **The Implement and Fix Review Issues prompts:**
  - before `make gate`, the Developer writes one plain-language query describing what the leg
    (or fix) changed and what could break;
  - it runs `make gate QUERY='...'` (single quotes, so the shell expands nothing);
  - it copies the query and the gate's per-step counts into its flight log entry;
  - on a FULL gate it also says `make gate-full` is needed before merge.
- **The Reviewer prompt:** checks that each gate's query describes the change, and reports a
  query that names nothing the diff touches.
- **The Flight Director's flight gate** uses a query the FD writes from the legs' objectives.

**DD14. The replay: real catches carry the 2/3 bar; the backtest is reported (operator).**
- **The bar, fixed now, before any result:** the capped selection includes the failing test in
  **at least 7 of the 10** real-catch cases (two thirds, rounded up).
- **The set and its breadth.**
  - A case is a failing test, its commit and the commit that fixed it: the history's `catch`
    resolutions under Flight 1's classifier (its version recorded with the result).
  - Today there are 10, all from **one** fixing commit (`0163769d`, a 44-file flight commit) and
    one area (chats).
  - They are **2 fix events**: 1 case exercised `chat-pane.js`, and 9 exercised `instance.js`,
    which move together.
  - The report prints fixing commits, fix events and areas next to the result. A case whose
    failing run has no run record is not counted as a pass.
- **Keeping the set (operator).**
  - `0163769d` was squash-merged, and no branch contains it. A reflog entry that expires around
    2026-12-20 is all that keeps it.
  - Leg 1 creates a local ref `refs/the-one-test-history/catch-0163769d` (never pushed, not a
    branch).
  - Leg 1 also writes a snapshot of the 10 cases to `<history dir>/replay-cases.json`: the
    commit pair, node, fixing commit subject, failure timestamp and fix event.
  - The replay reads the snapshot. Each leg re-verifies that both exist.
- **The change for a case:** the fixing commit's new side, i.e. `git diff <failure
  commit>..<fixing commit>`. The failing run was dirty, and its edits landed in the fixing
  commit with the fix.
  - **The per-test resolver** translates lines from the **fixing commit** to the store's commit
    (`Shift.between(fixing, store)`): `Resolver(repo, adapter, store_commit, base=3aa9ea94,
    in_history=True, new_rev=0163769d, end_rev=0163769d)`, with no change to `select()`. It
    deliberately bypasses `select._descends`: the fixing commit is not an ancestor, but its
    content is in the store's history through the squash merge.
    - At planning, `chat-pane.js` and `session-flow.js` mapped every line (38 and 60).
    - The failure commit's old side mapped 0 of 10.
    - `socket.js` and `router.js` each have one unmapped line, so they go file-level: about 680
      fresh functions get a function-level hit and about 1,370 only a file-level one.
    - Each case prints its `fallback_lines`.
  - **`select()` runs unchanged** on the case range (old side, source-only) for the file picks
    (step 3a) and `floor_trigger`: 213 files at planning.
  - **Source-only**, as `backtest.replay_case` does. The non-source-only figure is a
    sensitivity row: a `_chats.py` helper edit alone picks all 5 target files through
    importers.
  - **Added files follow the gate's rule** (DD3: no per-test hit). The rule that would use the
    store's later recording of them is a sensitivity row, labelled as leaking: 9 of the 10 cases
    exercised the added `instance.js`.
  - **Freshness** is computed against today's merge-base: the code state is approximated by
    HEAD, the bias the mission accepts. Against the case's own base, every record would be
    `unknown`.
- **The query for a case:** the fixing commit's subject line, with a leading `flight/N:` or
  `Mission|Sortie|Flight ...: ` label stripped. This extends Flight 2's `strip_title` and is
  frozen here.
  - Not blind: Flight 2's `search-check` already ran this subject. The first target file ranked
    9th, and no target function was in the top 100.
- **No leak:** each case is scored only on history from before its failure. `report.build` gains
  an upper time cutoff (`cases.build` already has a `cutoff`), and **churn** gets the same
  cutoff (`report.churn_index`'s `git log` takes `--until=<failure ts>`), since churn is a
  step-2 tie-break and today's history includes the fix and everything after it. Durations
  carry no outcomes and no history (`durations.json` is overwritten per run), so they are used
  as they are today.
- **The floor can leak.** The floor is proposed while the 10 targets are known. The report flags
  any floor entry that is a case target, and gives the bar's result with and without the floor's
  contribution. A pass that depends only on such entries is reported to the operator as not
  earned.
- **Orderings:** the replay runs under both step-2 orders (DD7: `hits` and `query`). For each
  case it prints step 2's size and each target's rank in it under both orders (at planning the
  targets ranked 63, 64, 71, 126, 176, 223, 306, 341, 342 and 434 by hits, with about 75 slots
  left after the floors). As of the cases' dates the only scored records are 11 squawk flakes
  at -1, so score barely orders anything, which is why the `hits` order puts hits first.
- **Contributions:** for each case, the report says which step picked the failing test (floor,
  measured hit, 3a, 3b, score) or that none did.
- **The backtest:** Mission 39's 9 recorded and derived cases get a "hit under cap" column (any
  picked item from a failing file), with no bar, labelled as written in hindsight. It uses the
  replay's rules (new-side resolution where the fixing commit is known, today's base,
  source-only).
- **If the bar fails:** it goes to the operator at the checkpoint with the contribution table. It
  is not tuned silently.

**DD15. Measurement (Sortie 25 DD11).** At the first quiet window (load below about 1.0, nothing
else testing), run `make gate` on a broad, flight-sized range that **fills the cap** (at least
95 items): a non-FULL range whose step 2 or 3a overflows, such as a recent flight's range. A
FULL range runs only about 75 items (DD12), so it is not the reading.
- The browser wall time must be under 300 s.
- Also run one FULL range and one small range, and compare with Mission 39's last
  standard-gate numbers.
- **Plausibility:** the mean item is 1.16 s, so 100 items is about 40 s a child plus start-up.
  The cap stage on a warm catalog must add little: sync, freshness, one model load, ranking.
- **Over 300 s:** the longest picks go to the operator with their times. A duration-aware
  tie-break is an acceptable variation.

### Design Review
- **Cycle 1 (Architect, Opus): approve with changes**, 5 high, 9 medium, several low. It ran
  read-only probes: `select` on the replay range, `diff.Shift` both ways, and the stores.
  Incorporated:
  - **[high] The replay's change (DD14).** Old-side lines from the failure commit mapped 0 of 10
    to the store; new-side lines from the fixing commit mapped all lines in the two files tried
    (cycle 2 found one unmapped line each in two other files). So: new-side mode, `_descends`
    bypassed with the reason, `fallback_lines` printed.
  - **[high] Freshness against the case's base** would make every record `unknown`. It now runs
    against today's merge-base (DD14).
  - **[high] An added file leaked the store's later recording** into 9 of 10 cases. The gate's
    rule (no per-test hit) is frozen, and the leaky rule is a sensitivity row (DD3, DD14).
  - **[high] The replay's commit expires with its reflog** about 2026-12-20. Operator: a local
    ref and a snapshot, re-verified per leg (DD14).
  - **[high] FULL contradicted "the code match always".** The resolver now runs on FULL over the
    measured `the_one/` files (DD7).
  - **[medium] Broad file picks would crowd out the query.** Operator: weak picks are ordered by
    the query (DD7), which also merges Sortie 25's groups 2 and 3, so no structured file-reason
    field is needed.
  - **[medium] Freshness and the resolver both judged changed code with no precedence.**
    Freshness now decides which records count, and the base is passed explicitly (DD4).
  - **[medium] The floor can leak the answer.** Floor-target flags and a with/without row (DD14).
  - **[medium] The orderings cannot differ in the replay.** Stated; the ordering is proposed on a
    principle (DD14).
  - **[medium] The run record's new fields:** `RUN_FIELDS`, the `# query:` header, `hist_mode`,
    a length cap (DD11).
  - **[medium] The fallback must not import the cap stage.** It is imported lazily, with a test
    (DD2, DD12).
  - **[medium] Harness changes lose full-suite verification.** Operator: capped plus a printed
    `gate-full` instruction, and the docs say so (DD12).
  - **[medium] Leg 1 was too large.** It is split into two legs.
  - **[low] items:**
    - items filtered from the catalog instead of a second collect (DD1);
    - a hit item is the representative (DD1);
    - durations are not time-sliced (DD14);
    - the `flight/N:` strip is a new rule, and the query is not blind (DD14);
    - fix events, source-only and the classifier version (DD14);
    - `col.smoke` at line 79, and the rule action kept (DD5, DD9);
    - `QUERY` through the environment (DD12);
    - failure handling and `HISTORY=0` (DD12);
    - `standard_gate.sh` in HARNESS and DD5's honest rationale (DD6);
    - `cap.py`'s placement (DD2);
    - the runner pins in a new file (DD11);
    - a sample `--explain` and gate summary in `floor.md`.
- **Cycle 2 (Architect, Opus): approve with changes**, 1 high, 7 medium, 7 low, from read-only
  probes:
  - freshness today: 2,061 fresh, 1,166 missing, 63 shared, 1 stale; all 10 targets fresh;
  - the replay range: 213 files picked, and about 680 fresh functions with a function-level
    hit;
  - live gates: a single changed JS function is run by a median of 25 fresh tests.

  Incorporated:
  - **[high] Step 2 alone overflows the cap on a broad change**, so its order decides the bar
    and the query gets no slot. Operator: build both orders (`hits`, `query`), report each
    target's step-2 rank under both, and pick at the checkpoint (DD7, DD14).
  - **[medium] Churn leaked the future** into the deciding tie-break. It now gets the replay's
    cutoff (DD14).
  - **[medium] DD4's stale base text.** The replay is now the stated exception, and "every
    record unknown" switches precedence off with a warning (DD4).
  - **[medium] A FULL range cannot fill the cap.** The reading now uses a broad non-FULL range
    of at least 95 items (DD15), and a FULL set's size is stated (DD12).
  - **[medium] One file could swallow 3a.** At most 5 functions a file per pass (DD8).
  - **[medium] `make` expanded `$`.** `$(value QUERY)`, a test through `make`, and single quotes
    in the crew file (DD12, DD13).
  - **[medium] `selected-smoke`.** The runner child stays for manual non-capped selections
    (DD9).
  - **[medium] Free text in the file and on argv.** It is sanitized once, passed as `--query=`,
    and `fingerprint` reads the capped file itself (DD11).
  - **[low] items:**
    - precedence lives in `cap.py`, with an import guard (DD2, DD4);
    - freshness under a non-default base stays in memory, and `annotate` moves out of
      `catalog_cli` (DD2);
    - engine-less items, and store items reached through aliases (DD1);
    - DD5's line labels;
    - the "mapped every line" overstatement;
    - the DD4/DD7 wording;
    - the runner mode and run record moved to Leg 2;
    - the replay seams in `cap.py` (DD2);
    - the guard's collect cost (DD9);
    - the `items` growth (DD11);
    - an item id with a space (DD11);
    - the backtest uses the replay's rules (DD14).
  - **Not taken:** giving `scripts/test_history/**` the floor action instead of none (a
    suggestion). Every `make gate` runs `cap.py` anyway, so a change to it is exercised end to
    end by the next gate whatever the rule says.
  - This closes the design review (two cycles, the maximum).

### Citation Audit
Verified against main at `8d2555d2` (Architect spot-checked, cycle 1):

| Citation | Status |
|---|---|
| `scripts/standard_gate.sh` (74 lines): `select --output $sel --json`; a non-zero exit runs the full suite under both engines; otherwise `run-tests.sh --parallel 3 --select $sel`; prints `d["smoke"]` | verified |
| `scripts/run-tests.sh::parse_selection` (line 507): file paths, node ids, a `FULL` line; `#` ignored; files run in lane children (`intersect_selection`), node ids in one `selected-smoke` child; `hist_mode` is `full` or `select` (lines 634-635) | verified |
| `scripts/test_map/select.py::Selection` (line 26), `set_full` clears the smoke fields; `col.smoke` set at lines 79, 233, 314, 382; `set_full(f"unmapped path ...")` at line 345 | verified |
| `scripts/test_map/rules.py::HARNESS`: `scripts/run-tests.sh` and `scripts/test_map/**`, not `scripts/test_history/**` or `scripts/standard_gate.sh` | verified |
| `scripts/test_map/usage.py::Usage`, `Resolver`, `py_spans`; `diff.py::Shift`, `compute_change`, `file_hunks` | verified |
| `scripts/test_map/per_test.py::read_header`, `iter_tests`, `base_id`, `from_flat_ranges` | verified |
| `scripts/test_map/backtest.py::replay_case` (line 78), `source_only=True` | verified |
| `scripts/test_map/testfiles.py::smoke_ids` (line 245); `pyproject.toml` `smoke` marker (line 235); 26 `mark.smoke` uses | verified |
| `tests/test_standard_gate.py::test_selector_crash_runs_the_full_browser_suite` (line 80), `test_a_crashing_selector_runs_both_engines` (line 134) | verified |
| `Makefile` `gate`, `gate-full`, `gate-release` (lines 265-279); no test pins that gate-full and gate-release run the whole suite | verified |
| `scripts/test_history/record.py::ORIGIN_OF_MODE` includes `"capped"`; `store.RUN_FIELDS` (line 67) | verified |
| `scripts/test_history/search.py::prepare`, `matrix`, `embed_query`, `rank`, `rank_files`, `strip_title`; `freshness.status`, `STATUSES`; `report.build` (line 179) has `since_days`, no upper cutoff | verified |
| `durations.json`: 5,474 items, mean 1.16 s, median 0.45 s, max 35.7 s | verified |
| History: 10 `catch` resolutions in `backfill.jsonl`, all fixing commit `0163769d`, failure commit `3aa9ea94` (dirty), 10 nodes in 5 chats files; `3daba587` descends from `3aa9ea94` but **not** from `0163769d`, which only the reflog reaches | verified |
| `CONTRIBUTING.md:54` and `:57` describe `make gate` and harness changes | verified |

### Prerequisites
- [x] Flight 2 merged (`8d2555d2`): catalog, aliases, freshness, search.
- [x] Per-test store and map present (`per-test.json.gz` at `3daba587`, `map.json.gz` at
      `8203c985`).
- [x] `durations.json` present (5,474 items).
- [x] Operator approval for a local ref protecting `0163769d` and a case snapshot.
- [x] **Leg 1, first step:** `0163769d` still resolves (`git cat-file -e`), then the ref and the
      snapshot are created. Every later leg re-verifies both.
- [x] Re-verify at Leg 1: both stores' commits and the catalog sync on main.
- [x] Re-verify at Leg 4: a quiet window for DD15 (`uptime`, `ps`).

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete
- [x] Prerequisites verified (the Leg 1 and Leg 4 re-checks)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
**Leg 1, the API and the resolver.**
- The ref and the case snapshot, first (DD14).
- The non-CLI catalog, freshness and search API, with byte-identical output proofs (DD2).
- The per-test resolver and its adapter (DD3), with freshness precedence (DD4).
- `Selection.floor_trigger` (DD5).
- The selector rules (DD6).

**Leg 2, the cap stage and the floor.**
- `scripts/test_history/cap.py` with `--cap`, `--explain` and `--json`, wired lazily into
  `scripts/test_map/__main__.py`. It covers item expansion from the catalog, steps 1, 2, 3a
  (no-query order) and 4, the reasons, and the three child groups (DD1, DD7, DD11).
- The `floor` marker, `_floor.py`, the case filter and the guard, alongside `smoke`, with markers
  on a proposed floor (DD9).
- The `floor` fallback command (DD12).
- The `# capped` runner mode and its pins, and the run record's fields (DD11).

**Leg 3, the query and the replay.**
- The `query` order for step 2, query ordering for 3a, and 3b (DD7, DD8).
- The replay and the backtest column, under both step-2 orders, with each target's rank and the
  sensitivity rows (DD14).
- One capped run by hand through `run-tests.sh --parallel 3 --select`, for a real time.
- `floor.md` in this flight's directory, holding:
  - the proposed floor, with floor-target flags, and the two flagged contracts;
  - the replay and backtest tables;
  - the two step-2 orders side by side;
  - the query constants;
  - step 4's scope;
  - the capped run's time;
  - a sample `--explain` and gate summary.

The leg ends at the operator's approval.

**Leg 4, the capped gate.**
- The approved floor markers.
- `smoke` retired with its consumers (DD9).
- `standard_gate.sh` with `--cap`, `QUERY` and the FULL message.
- The fallback and the test inversions.
- The engines and full-suite pins, and `make gate QUERY` (DD12).
- The crew's query step (DD13).
- The docs.
- Gates: `make test-unit`, a capped `make gate` with a query, `make gate-full`.
- The DD15 quiet reading.
- Squawk 0491 completed.

### Checkpoints
- [x] **Leg 1:**
  - the ref and the snapshot exist;
  - `catalog`, `search` and `search-check` output is byte-identical after the refactor;
  - the resolver's per-test hits for the replay range are listed with their freshness.
- [x] **Leg 2:** `select --cap 100 --explain` on a FULL-class range:
  - lists at most 100 items with reasons and three balanced child groups;
  - the floor guard passes on the proposed floor;
  - the fallback works with the history package unimportable;
  - the runner pins pass, and a capped file runs through `run-tests.sh` in three children.
- [x] **Leg 3:**
  - the replay prints the real-catch result against the 7-of-10 bar with breadth, contributions,
    floor-target flags and sensitivity rows, plus the backtest column;
  - one capped run's time is recorded.
- [x] **Operator approves the floor list, the code-match ordering, the query constants and step
      4's scope** (`floor.md`).
- [x] **Leg 4:**
  - `make gate QUERY='...'` runs at most 100 items in three children and logs the query and
    the set;
  - `make test-unit` and `make gate-full` pass.
- [x] Quiet reading under 300 s (DD15): the broad range took 80 s of browser time for 100
  items; see the flight log.

### Adaptation Criteria

**Divert if**:
- The floors alone exceed 40 items under both engines.
- The per-test resolver needs changes to `select()` or the map format beyond the new module,
  its adapter and the sanctioned `floor_trigger` field.
- The real-catch replay misses the 7-of-10 bar under both orderings: bring it to the operator
  with the contribution table, do not tune silently.
- The cap stage on a warm catalog takes over 15 s, so it would dominate a 5-minute gate.
- `0163769d` no longer resolves at Leg 1: the replay set is lost, so go back to the operator.

**Acceptable variations**:
- Floor sizes and the query constants move with the operator's approval.
- Step 2's tie-breaks reorder, or add duration, to meet the time bar.
- Module boundaries in `scripts/test_map/` and `scripts/test_history/`, each under 800 lines.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `api-and-resolver` - the replay ref and snapshot, the non-CLI catalog, freshness and search
      API with output proofs, the per-test resolver and adapter with freshness precedence,
      `floor_trigger`, the selector rules (squawk 0491)
- [x] `cap-stage-and-floor` - the cap stage (items from the catalog, floors, measured hits in
      the `hits` order, weak picks, score, reasons, child groups), the `floor` marker, filter
      and guard alongside `smoke`, the floor fallback command, the `# capped` runner mode and
      pins, the run record's query and items
- [x] `query-and-replay` - the `query` order for step 2, query ordering for weak picks, query
      picks, the replay and backtest column under both orders, a capped run's time,
      `floor.md`; ends at the operator's approval
- [x] `capped-gate` - approved floor markers, `smoke` retired, gate wiring with `QUERY`, the FULL
      message and the fallback, test inversions, engines and full-suite pins, the crew's query
      step, docs, gates, the quiet reading

---

## Post-Flight

### Completion Checklist
- [x] All legs completed
- [ ] Code merged
- [x] Tests passing
- [x] Documentation updated

### Verification
- `python -m scripts.test_map select --cap 100 --explain --query "..."` on a FULL-class range
  lists at most 100 items, each with its reason.
- The replay prints the real-catch result against the bar, with breadth, contributions and the
  sensitivity rows, and the backtest column under both orderings.
- `make gate QUERY='...'` runs the capped set in three children and logs the query and the set
  in the run record; a FULL gate prints the `gate-full` instruction.
- A crashing selector runs the floor alone, under both engines, never the full suite.
- The full-suite pin passes; `make gate-full` runs every lane.
- `floor.md` carries the operator's approval.
- A quiet `make gate` reading with browser wall time under 300 s is in the flight log.
