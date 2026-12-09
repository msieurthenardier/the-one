# Sortie: The hundred that matter

**Status**: ready

## Charter

### Outcome
Every standard gate runs at most the 100 browser tests most relevant to the change and most
likely to catch a defect. A recorded rule chooses them from failure history and from what the
change touches, and the full suite still runs in `gate-full`, `gate-release` and CI.

### Why Now
Mission 39 cut the full run from about 53 to about 35 minutes. But flight-sized changes reach
the shared start-up path, so the selector falls back to FULL and the standard gate runs nearly
everything: 5,468 collected browser tests, 3,285 functions. The operator, at the Mission 39
debrief: "100 tests should be plenty to make sure the app is working. Time is everything." At
sortie planning the operator chose a per-run selection of at most 100 over deleting tests.

### Success Criteria
- [ ] `make gate` runs at most 100 collected browser tests (each WebKit item counts), whatever
      the change, the selector's fail-safe included. A unit test pins the cap on the selector's
      output.
- [ ] Every browser test has a score from its failure history: real catches, flakes, test fixes
      and tests still being written are told apart. The history is a compact failure store,
      written by every gate and lane run from now on. It is seeded once from the past month's
      session transcripts and from squawks; after that, nothing reads transcripts. A report
      lists the tests with no real catch, as deletion candidates for a later decision.
- [ ] The 100 follow a rule the operator approved: the area-breadth floor, then the security
      floor, then tests that exercise the change ranked by score, then by score alone. The
      selection gives the reason for each pick.
- [ ] The browser part of a standard gate takes under 5 minutes on a quiet host.

### Constraints
- No browser test is deleted.
- `make gate-full`, `make gate-release` and CI (once it runs again) run the full suite,
  unchanged.
- The failure store stays local and is never committed. It holds only failure and resolution
  records (test ids, outcomes, lanes, commits, timestamps, fingerprints), nothing of a
  transcript's content.
- Transcripts are read once, for the backfill, and never again (operator direction via ATC,
  2026-12-09).
- Standing test rules apply:
  - browser runs go through `scripts/run-tests.sh` with `THE_ONE_TEST_NETNS=1`;
  - at most 3 at once, never alongside the unit tier;
  - timings count only from a quiet host (squawk 0259).

### Principle (operator, 2026-12-08)
**A test that never fails is not a good test.** Passing earns a test nothing. A test with no
real catch scores 0; it is picked only under a floor, or because it exercises the change.

### Planning history
- The first charter cut the suite to 100 by deleting tests from a list the operator approved.
- The operator revised it twice:
  1. Approve a rule, not each deletion, and score tests from their failure history.
  2. Select at most 100 per run and delete nothing (2026-12-08).
- The cycle-1 Architect review of the deletion design (see Design Review) still applies to the
  history and scoring decisions (DD2-DD4), which carried over.
- Operator rulings that stand:
  - WebKit items count toward the 100.
  - Security tests get a reserved floor.
  - Failure history is stored under `.git`, and the format accepts CI results.
  - Concourse is abandoned. Moving CI to GitHub Actions is the next sortie, flown after this
    one (operator's order). Until then only `gate-full` and `gate-release` run the full suite.
  - Tests with no catch are reported now, and deleting them is decided later.

---

## Pre-Flight

### Objective
Build a compact local failure store, and from it a score for every browser test. Then make the standard
gate pick at most 100 browser tests by an operator-approved rule: floors first, then tests that
exercise the change ranked by score, then score alone. Run the 100 in three balanced children,
and measure the result.

### Open Questions
- [x] How is 100 counted? → DD1 (collected items, under the engines the gate runs).
- [x] What makes a test worth running? → the Principle, DD2 and DD4.
- [x] Where does the full suite run? → `gate-full`, `gate-release`, CI (Constraints).
- [x] Deletion? → none now. The report names candidates (DD5); deleting them is a later decision.
- [x] What happens to the WebKit slice from the deletion design? → DD8.
- [x] What replaces Mission 39's smoke set in the capped gate? → DD7 (a new `floor` marker; `smoke` retires).

### Design Decisions

**DD1. The cap counts collected items under the gate's engines.**
- **What counts:** a selection holds at most `CAP = 100` items, counted the way pytest collects
  them under the engines the gate will run. An engine-parametrized test
  (`engine_page`/`engine_browser`, `params=ENGINES`, `tests/browser/_ui_engines.py`) costs 2
  items when the gate runs both engines and 1 under Chromium.
- **How it counts:** the selector expands candidates to items with one
  `pytest tests/browser -m browser --collect-only -q` subprocess per gate, about 4 s. The
  subprocess:
  - sets `THE_ONE_TEST_ENGINES` explicitly to the gate's engines;
  - clears `PYTEST_ADDOPTS`;
  - passes `-p no:cacheprovider`.
- **If collection fails:** the gate falls back to the floor (DD10), never to "0 selected".
- **Raising `CAP`** is an operator decision, and the constant's comment says so.
- **Selections name items, not functions.**
  - A capped selection lists **item ids with their parametrize brackets**
    (`path::name[case]`). `run-tests.sh` passes node ids as an argv array, so brackets are safe.
  - A function costs its item count. Some cost a lot under both engines:
    `test_ui_chart_contract.py::test_number_formatters_match_the_corpus` is 86 items, and
    `test_markdown.py::test_markdown_parse_ast` is 51 (Architect, cycle 3).
  - So a pick is a set of items:
    - for a scored function, the items that caught something, plus their other-engine twin when
      both engines run;
    - otherwise, one **representative** item: the first case under each engine that runs.
  - A floor entry may name its cases explicitly (DD7).
  - A pick that does not fit in the remaining slots is skipped, and filling continues with the
    next.
- **Gate engines:** `sel.engines` when the selector sets it, else
  `engines_from_env(os.environ)` (unset means both). The Makefile passes
  `THE_ONE_TEST_ENGINES=chromium` into `standard_gate.sh`.
- **Excluded:** files in no canonical lane, since `run-tests.sh` drops them with a warning, and
  `pixel`-marked tests.
- Rationale: the number a gate pays for (operator choice), and the collection also drops stale
  ids for renamed or removed tests.

**DD2. Passing earns nothing (the operator's Principle).** A test function's score is the sum
over its classified failures (DD4): catch +1, flake -1, test-fix -1; `change`, `authoring`
and `open` count 0. No failures means a score of 0.
- **Churn**, for ranking ties (DD6): the number of commits in the last 90 days that touch the
  source files the test exercises.
  - Exercised files come from the per-test usage store (`per-test.json.gz`, Mission 39 Flight 2,
    about 2,125 of 3,285 functions), falling back to the file-level map (all 252 files).
  - One `git log --name-only` over 90 days, joined per file.
- Scores are kept per function (parametrizations summed) and per item.

**DD3. The failure store (operator direction via ATC, 2026-12-09).** A compact,
append-only failure log, written by test runs. It never reads session transcripts, except for
the one-time backfill below.
- **Location:** `<git common dir>/the-one-test-history/failures.jsonl`, beside the test map
  and per-test store (`scripts/test_map/store.py::store_dir`). It is inside `.git`, so it is
  never tracked.
- **Format: JSON lines, not SQLite.** It matches the existing stores and is small: one
  record per failure, never one per pass.
- **Two record kinds:**
  - **failure:** `{kind: "failure", id, node, outcome (failed|error), commit, dirty, lane,
    mode (capped|select|full|lane), engine, ts, origin (gate|lane|ci|backfill|squawk),
    src_fp, test_fp, changed}`.
    - `commit` is HEAD.
    - `dirty` says whether the tree had changes.
    - `changed` lists the `the_one/` and `tests/` paths that differ from HEAD.
  - **resolution:** `{kind: "resolution", failure: <id>, node, fixing_commit, dirty, class,
    ts}`. It is written when a later run passes the failed test, with the class from DD4.
    `fixing_commit` is HEAD at that pass; `dirty: true` means the fix was not yet committed.
- **No pass records.** Passes only resolve open failures. So the store answers "what failed,
  where, and what fixed it", which is all scoring and the backtest need.
- **Durations** are not history. They live in a separate small file,
  `<git common dir>/the-one-test-history/durations.json` (node → latest seconds, from junit),
  overwritten per run. It is seeded once from `baseline-f1.json` (5,468 items, median 0.42 s).
  It feeds the duration tie-break and child balancing (DD6, DD9).
- **Checked before designing the writer (2026-12-09): no existing record is usable.**
  - The GitHub Actions `test.yml` last ran on 2026-06-17, and its logs have expired.
  - Concourse's build history is in its stopped database.
  - `run-tests.sh` writes junit and lane logs only to `mktemp` folders: 115 junit files from
    the last 3 days survive, with no commit recorded.
  - Squawks and flight logs name about 100 browser tests in prose.
  - So the writer reads the junit that `run-tests.sh` already produces.
- **`src_fp`:**
  - combines the `the_one/` tree id at HEAD, a hash of `git diff HEAD -- the_one/`, and a hash
    of the untracked files under `the_one/`;
  - also kept: the list of `the_one/` paths changed relative to HEAD;
  - taken **when the run starts** and written to `$lane_dir/fingerprint.json`.
- **`test_fp`:** at the same moment, per test file, a hash of that file plus
  `tests/conftest.py` and every non-`test_*` module under `tests/browser/`. A harness fix counts
  as a test change.
- **Package:** `scripts/test_history/`, with `record`, `backfill-transcripts`,
  `import-squawks` and `report`, run as `python -m scripts.test_history ...`.
- **Recording, from gate and lane runs:**
  - Both `run-tests.sh --parallel` (gates, full and capped runs) and `run-tests.sh --lane X`
    record.
  - The single-lane path gains `--junitxml` into a temp folder, so a lane run produces junit
    too.
  - The fingerprint is written before the first child, and `record` runs after the summary.
  - `record` appends a failure record per failed or errored item, and a resolution record for
    each open failure of a node that passed in this run.
  - A recorder failure prints a warning and never changes the exit code.
  - It skips quietly with no git common dir, or when `THE_ONE_TEST_HISTORY=0` is set.
  - Plain `pytest` runs are not recorded. A run the watchdog kills never reaches the summary
    and is not recorded (accepted).
- **Backfill from transcripts, one time only:**
  - `backfill-transcripts` runs **once**, early in Leg 1, writing failure and resolution records
    with `origin: backfill`.
  - `commit` and `fixing_commit` are null where a transcript cannot give them.
  - After the operator accepts the backfill at the checkpoint, Leg 3 **deletes the command and
    its tests**, so nothing reads transcripts from then on.
  - The transcripts must still exist when it runs: Claude Code removes them after 30 days, so
    each day of delay loses a day of history.
- **CI:** `origin: ci` is accepted from day one. The upload and `import-ci` command belong to
  the GitHub Actions sortie.
- **Loss:** re-cloning or wiping `.git` loses the store (accepted).

**DD4. Failure classification.** For a failure of test T, compare its run with the next run
that **covered** T and passed it:

| T's code changed? | Tests changed? | Class | Score |
|---|---|---|---|
| yes | no | `catch`: code T exercises was fixed, and the unchanged test passed | +1 |
| no | yes | `test-fix`: the test or its harness changed | -1 |
| no | no | `flake`: passed with nothing relevant changed | -1 |
| yes | yes | `change`: code and test changed together | 0 |

- **"T's code changed"** means the changed `the_one/` paths, `static/` included, **intersect
  the files T exercises** (DD2's source). A broad "any `the_one/` edit" turns nearly every flake
  into a catch (Architect, cycle 1).
- **"Tests changed"** means any change under `tests/`.
- **Before the table:**
  - a failure before T's function was first committed
    (`git log -S'def <name>' --reverse -- <file>`) is `authoring`;
  - a failure with no later covering pass is `open`;
  - both count 0.
- **Recorded runs:** the recorder classifies when it writes the resolution. It compares the
  failure record's fingerprints and `changed` list with the passing run's (DD3).
- **Backfill (one time):** reconstructed per transcript file (the main session and each subagent file
  on its own), with paths resolved against each record's `cwd`, because worktree transcripts
  have other absolute paths.
  - **Changes seen:** the Edit, Write and MultiEdit calls between the failing run and the
    covering pass.
  - **Unseen changes make the pair `open`:** a Bash command that can change the working tree
    between the two runs (a git command that changes files, `ruff format`, `git apply`,
    `patch`, `rm`, a script under `scripts/`), since the shell-write hook does not cover these.
  - **Covering pass:** a later run whose result shows T as PASSED, or whose pytest summary has
    0 failed and 0 errors. The run must name T's file, lane or node id, without `-k` or
    `--deselect`.
  - **Lane names** resolve through today's lane definitions (an accepted approximation).
  - **Lost signal (accepted):**
    - output piped through `tail`, `grep` or `head`;
    - `--parallel` failures that sit only in lane logs;
    - fixes made in another transcript.
- **Squawks:** a squawk that names a browser test as flaky adds one `flake`, once per squawk.
- **Backfill sources:** `~/.claude/projects/-home-cprch-projects-the-one*/**/*.jsonl`, from
  2026-11-08. Only failure and resolution records are written; nothing of a transcript's
  content is kept.
- **Scoring reads only the store.** Scores (DD2) and the backtest (DD13) are computed from
  `failures.jsonl`. A failure that is still open, or whose class is `authoring` or `change`,
  scores 0.
- **Expected yield (Architect estimate):** about 60% of failures `open`, and about 58 functions
  with a catch. Leg 1 records the class counts, and the checkpoint after Leg 2 shows them.
- **Ledger note:** `test-fix -1` also falls on a correct test updated for an intended change
  that touched no code the test exercises.

**DD5. The report.** `python -m scripts.test_history report [--since DAYS]` prints one row per
browser test function:
- score, catches, flakes, test-fixes, open and churn;
- items, and the last failure with its commit and fixing commit.

It also lists **deletion candidates**: tests with no catch in the window. Deleting them is a
later decision, once the GitHub full runs have built history. The report is used at the
checkpoint after Leg 2, at mission debriefs and at routine maintenance. The store holds no pass
records, so the report does not show when a test last ran.

**DD6. The selection rule (the operator approves it at the checkpoint after Leg 2).** In order,
until the cap:
1. **Area-breadth floor**, about 12-15 items: one happy path per main area. The areas are chats
   (send and reply through the mock provider), the chats list, agents, Library (providers,
   knowledge, MCP, connectors), Settings, GleepGlorp, navigation and the app shell, and widgets
   and charts in chat.
   - It includes contract tests for one or two of the most-used `App.ui` factories, such as the
     modal or the menu (operator).
   - The chart-corpus check (`test_ui_chart_contract.py`) and the JS API error shapes
     (`test_ui_api_errors.py`) are flagged for the operator: put each in the floor, or accept
     that capped gates skip it. Each is one side of a contract between two implementations.
2. **Security floor**, about 8-12 items:
   - the widget sandbox frame and its links;
   - the OAuth cross-site callback;
   - credential wiring;
   - markdown sanitization (`SECURITY-MODEL.md`).
3. **Change-relevant tests**, from a new **per-test resolver** (DD12):
   - **Measured hits:** tests whose recorded usage hits a changed line or function. These rank
     first: by score, then hits, then churn, then shorter duration. The operator picks the order
     of score and hits from the backtest at the checkpoint (DD13).
   - **Fallback picks:** tests in the selector's picked files that have no per-test data
     (shared-server tests, the 67 files outside the store, a test newer than the store). They
     rank after every measured hit, ordered by score, then duration.
   - **In a picked file:** tests that have per-test data but no hit, in files the selector
     picked for reasons other than usage. Those reasons include `self` (a changed test file),
     `importers`, `refs`, `lanes`, `js-users`, `py-users`, `_new_file` and `_always`. These rank
     last in step 3, but **the test functions a changed test file edits come first** in this
     group, so a commit that edits a test runs that test.
   - Zero-score tests may fill slots here, because relevance justifies them.
4. **By score:** tests with a **positive** score, highest first. **Only when the selector
   returns FULL**, so a small change stays small. Running step 4 on every gate is an operator
   call at the checkpoint.

**When each step runs:**
- **Floors (1-2):** when `Selection.floor_trigger or Selection.full`.
  - `floor_trigger` is a **new `Selection` field** that `_select` sets from today's
    `col.smoke`, which a `("smoke",)` rule action sets for a change to `the_one/` code or
    static assets.
  - `col.smoke` is internal today, `set_full` clears the smoke fields, and `smoke_reasons` can
    be empty while `col.smoke` is true, so the cap stage cannot read the trigger without the new
    field.
  - This is the one sanctioned change to `select()`: adding the field and setting it.
- **Step 3:** always.
- **Step 4:** on FULL only.
- **A change that triggers nothing** (docs only) runs nothing, as today.
- **A selector FULL** (the shared start-up path, an unknown map) no longer means "run
  everything". It means step 3 has no signal, so the gate runs steps 1, 2 and 4.

100 is a ceiling, not a target.
- Rationale: the floors keep "the app works" and the security boundaries; relevance and history
  decide the rest.
- Trade-off: a change can break a test outside its 100. `gate-full`, `gate-release` and, later,
  CI catch it after the gate, not before.

**DD7. A new `floor` marker replaces `smoke`.** Its form is
`@pytest.mark.floor(kind, name, cases=None)`:
- `kind` is `"area"` or `"security"`, and `name` is an entry from a canonical list in
  `tests/browser/_floor.py` (`AREAS`, `SECURITY`).
- `cases` optionally names the parametrize case ids to run (DD1), **without the engine
  prefix**: `cases=["info"]` keeps `[chromium-info]` and `[webkit-info]`. The default is the
  first case under each engine.
- **Filtering cases at collection:** item ids cannot be worked out from the AST. Engine ids come
  from a module-scoped fixture param and merge with parametrize ids (`test_tones[chromium-info]`).
  Ids built from variables (`AST_CASES`) are not in the source, and `engine_page` can be pulled
  in by another fixture.
  - So a **conftest `pytest_collection_modifyitems` filter**, active only when
    `THE_ONE_FLOOR_CASES=1`, keeps each `floor`-marked item whose case is in its marker's
    `cases`, or that is the first case under its engine, and deselects the rest.
  - The fallback (DD10) and the guard both use this filter.
- **Retiring `smoke` (Leg 3):** `smoke` is used by `standard_gate.sh` (`d["smoke"]`),
  `render.py`, `backtest.py`, `estimate()`, `run-tests.sh`'s `selected-smoke` child and
  `tests/test_test_map_select.py`.
  - Leg 2 adds `floor` alongside `smoke`.
  - Leg 3 retires `smoke`, together with the gate wiring: its `pyproject.toml` entry,
    `testfiles.py::smoke_ids`, `_smoke`, those consumers, and the smoke paragraph of
    `the_one/agents.md`.
- **The guard:** `tests/test_smoke_set.py` is renamed `tests/test_floor_set.py` in Leg 3, and
  `tests/test_floor_set.py` is added in Leg 2. It checks:
  - every `AREAS` and `SECURITY` entry has at least one floor test (AST);
  - the floor's items under both engines are at most 40. One `--collect-only -m floor`
    subprocess with `THE_ONE_FLOOR_CASES=1` counts them, set up as in DD1.
- **Placing markers:** Leg 2 places markers on the proposed floor, and Leg 3 adjusts them to
  the list the operator approved.
- Rationale: two explicit arguments need no parsing, and a separate name avoids mixing
  Mission 39's "one per lane" meaning with the floor's.

**DD8. WebKit follows Mission 39's engine rule.** No fixed WebKit slice:
- the gate runs Chromium unless the selector says the change can break WebKit (M39 F4 DD9);
- when both engines run, engine-parametrized picks cost 2 items (DD1);
- full WebKit coverage stays in `gate-full` (DD10, Mission 39), `gate-release` and CI.

The deletion design needed a slice only because the suite was shrinking.

**DD9. Running the selection: three balanced children.** Today `run-tests.sh --select` runs a
lane child for each lane holding a selected *file*, plus one `selected-smoke` child for all
*node ids*.
- **The selector does the assigning.** A capped selection file starts with `# capped` and holds
  `# child 1`, `# child 2` and `# child 3` groups of item ids. The selector balances the groups
  longest-first on per-item seconds from `durations.json` (DD3, seeded from
  `baseline-f1.json`; a missing item gets the median).
  - **Each file's picks stay in one child.** `engine_browser` and the shared module servers are
    module-scoped, so a split file would pay their start-up twice.
  - `run-tests.sh` only runs the groups, as 3 children. Bash never needs durations.
  - This avoids per-lane start-up: up to 26 lanes, each paying pytest, Playwright and pool
    start-up.
- **WebKit:** each child sets `THE_ONE_REQUIRE_WEBKIT=1` when the gate runs WebKit, as the
  contracts lanes do.
- **Unchanged:** the full, lane and file-selection modes.
- **Pins:**
  - The capped code sits **outside** the lane-definition block that
    `scripts/test_map/shell_lanes.py::regions` treats as lane-only edits, which runs from the
    first `*_pat=(` line to the end of `resolve_lane`. Otherwise a later edit to the capped code
    would read as a lane-only edit, and the selector would not go FULL, the silent direction.
  - A test pins that the capped code is outside that block.
  - Another pins that a capped file never contains a `FULL` line (which would run every lane).
  - A capped file records its engines in a header line (`# engines: ...`), and
    `standard_gate.sh` exports the same `THE_ONE_TEST_ENGINES`; a test pins that they match. A
    `[webkit]` id under a Chromium-only run would fail as "not found".
  - Capped children write junit into `$lane_dir` like lane children, and `record` gets
    `mode=capped` (DD3).
  - `tests/test_run_tests_lanes.py` keeps passing.

**DD10. Wiring and docs.**
- **`scripts/standard_gate.sh`:**
  - it calls `python -m scripts.test_map select --cap 100`. `select()` still never raises, and
    its only change is the `floor_trigger` field (DD6). The cap is a **separate stage** after
    it, in `scripts/test_map/cap.py`, called by the CLI;
  - it prints the item count, the reason counts per DD6 step, and the engines.
- **Crash fallback:** when the selector or the cap stage exits non-zero,
  `python -m scripts.test_map floor` writes a capped selection of the floor alone.
  - It writes **function-level** node ids (`path::name`, `path::Class::name`), which the AST
    gives reliably, and needs no map, no store and no collection.
  - The children then run with `THE_ONE_FLOOR_CASES=1`, so DD7's collection filter narrows each
    function to its `cases`, or its first case per engine.
  - **Engines: both**, as today's crash path.
  - If that also fails, the gate fails. It never runs the full suite.
  - `tests/test_standard_gate.py::test_selector_crash_runs_the_full_browser_suite` and
    `test_a_crashing_selector_runs_both_engines` are inverted and renamed, not deleted, so
    `git blame` shows the change of intent.
- **`make gate`** keeps its name and tiers; its help text in the Makefile changes.
- **Explaining picks:** `python -m scripts.test_map select --explain` gives each pick's reason:
  `floor:area:<name>`, `floor:security:<name>`, `change:<score>/<hits>`, or `score:<n>`.
- **Docs:**
  - the "Gates (M39)" bullet in CLAUDE.md;
  - `the_one/agents.md` "Gate tiers (M39 F1)" and its smoke-set paragraph;
  - CONTRIBUTING, where it describes `make gate`.
- The untracked `env.sh` and `ev*ls/` stay out of every commit.

**DD11. Measurement.** Run `make gate` on a flight-sized range (one that the current selector
calls FULL) at the first quiet window: load below about 1.0, nothing else testing.
- **Criterion 4** needs that run's browser wall time under 300 s.
- **Comparison:** also run one small range, and compare with Mission 39's last standard-gate
  numbers.
- **If the reading is over 300 s:** the longest picks go back to the operator with their
  times. A duration-aware ranking in step 3 is an acceptable variation.
- **Plausibility (Architect, from `baseline-f1.json`):** the mean item takes 1.44 s, so 100
  average items is about 50 s per child plus start-up. The bar is at risk only if step 3 fills
  with long flows (the slowest item is 29 s), which the duration tie-break guards against.

**DD12. The per-test resolver.** A new module, `scripts/test_map/per_test_resolve.py`, maps a
change to tests with measured hits.
- **The store has its own commit.** The per-test store is at `3daba587` and the map at
  `8203c985`. The resolver builds its own `diff.Shift` from the store's commit to the change,
  reusing `scripts/test_map/diff.py`, with the descendant (`new_rev`) logic the backtest uses.
- **An adapter is needed.** `usage.Resolver` takes a `Usage` built on the map's format:
  `python` test → file → ranges, and `js_scripts` entries with test lists. The per-test store
  keeps flat id ranges per test, with `py_base`, `js_ids` and the floor in its header.
  - An adapter builds a `Usage` from the store, with the store's commit as `map_commit` and the
    test node ids as tests.
  - The adapter is part of this module, and its unit tests run on a small synthetic store.
- **Python:** usage is stored as line ids, so hits map to functions through `py_spans` at the
  store's commit.
- **JS:** usage is stored as function ranges (`js_ids`).
- **Floor ids mean no signal.** Ids run by at least 90% of tests are stripped from every test.
  A change that hits only those ids gives **no** per-test signal, and every candidate becomes a
  fallback pick. A hit on one of them never counts as "no test".
  - Detection: stripped ids leave `users` empty. So a changed unit whose lines or functions
    intersect the header's `floor` (or `pytest_floor`) counts as a floor hit, never as "no
    users".
- **Missing data:** shared-server tests (empty `py`, 238 of them) and tests outside the store
  count as missing, never as "no hits".
- **Failure:** any error makes every candidate a fallback pick, with a warning. It never raises
  into the selector.

**DD13. The backtest measures the capped gate.** `backtest.replay_case` counts `sel.full` as a
hit, which is wrong once FULL no longer runs everything.
- A new **"hit under cap"** column over `backtest_cases.json`. The cases are file-level
  (`failing[].file`), so a hit means **any picked item from a failing file**. The column prints
  next to the case count (13 today).
- It is computed for two orderings of step 3: score then hits, and hits then score.
- **No leak from the case into its own score.** 11 of the 13 dated cases fall inside the
  transcript window, so a case's own failure and fix would likely import as a `catch` and favor
  the test under check. Each case is therefore scored **as of its commit date**: failures at or
  after it are left out.
- The existing columns stay.
- The operator sees both at the selection checkpoint and picks the ordering on evidence. With
  most scores at 0, score-first mostly demotes flaky tests and promotes the roughly 58 catchers.

### Design Review

- **Cycle 1 (Architect, Opus), on the deletion design: approve with changes.** The findings
  carried over into DD1-DD4:
  - narrow "code changed";
  - any `tests/` change counts;
  - unseen tree changes make a failure `open`;
  - a strict covering pass;
  - paths resolved per `cwd`;
  - the fingerprints take in untracked files and the helpers;
  - the collection subprocess details;
  - the WebKit cost per engine-parametrized test.

  Findings about deletion (the contract-test rule, empty lanes, lane pins, guard breakage) no
  longer apply.
- **Cycle 2 (on the deletion design):** stopped when the operator pivoted.
- **Cycle 3 (Architect, Opus), first review of the selection design: approve with changes.** All
  incorporated:
  - DD1: item-level selection with brackets, representative items, skip-if-it-doesn't-fit,
    engines from `sel.engines` or the environment, unlaned and `pixel` tests excluded.
  - DD6: a new per-test resolver (DD12) instead of "a ranking stage"; fallback picks rank after
    measured hits; when floors and step 4 run.
  - DD9: per-item seconds; the selector assigns children; a file stays in one child; the
    scanner-region pins.
  - DD10: the AST-only `floor` fallback and the `test_standard_gate.py` inversions.
  - DD13: the backtest's "hit under cap" column.
  - DD7: a new `floor(kind, name, cases)` marker; `smoke` retires.
  - DD3: `seconds` and `mode`.
  - Leg 2 split in two.
  - Stale cross-references fixed.
  - The time bar is plausible (mean item 1.44 s).
- **Cycle 4 (Architect, Opus), second pass on the selection design: approve with changes.** All
  incorporated:
  - DD6: a third step-3 group, "in a picked file", with edited test functions first; the
    `Selection.floor_trigger` field, sanctioned.
  - DD7 and DD10: a marker-driven fallback and guard through a collection filter
    (`THE_ONE_FLOOR_CASES=1`), `cases` without the engine prefix, and the fallback runs both
    engines.
  - DD13: each case scored as of its commit date (no leak); file-level hits; the case count
    printed.
  - DD12: the store-to-`Usage` adapter, and how a floor hit is detected.
  - DD7: `smoke` retires in Leg 3, beside the gate wiring.
  - DD9: the engines pin and `mode=capped` recording.
  - Legs: kept at three, with the `# capped` runner moved into Leg 2 so the checkpoint has a
    real time.

  This closes the review cycles for this design (the maximum is two per design).

### Citation Audit

Verified against the working tree at `53b87875` (main):

| Citation | Status |
|---|---|
| `scripts/standard_gate.sh` — runs `python -m scripts.test_map select --output $sel --json`; on a non-zero exit it runs the full suite both engines; otherwise `run-tests.sh --parallel 3 --select $sel`, with `THE_ONE_TEST_ENGINES` from the selection's `engines` | verified |
| `scripts/run-tests.sh::parse_selection` — selection lines are a file path, a node id (`::`) or `FULL`; `#` lines ignored. Files run in their lane children restricted by `intersect_selection`; all node ids run in one `selected-smoke` child | verified |
| `scripts/run-tests.sh` `--parallel`: each child gets `--junitxml="$lane_dir/$l.xml"`; summary, `PARALLEL_RESULT`, `exit "$final"` | verified |
| `scripts/test_map/select.py::Selection` (`full`, `files`, `smoke`, `engines`) and `select()` "never raises: any failure becomes FULL"; `makespan` longest-first over workers; `_smoke` adds smoke ids of files not otherwise selected | verified |
| `scripts/test_map/store.py::store_dir` — `common_dir / "the-one-test-map"` | verified |
| `scripts/test_map/per_test.py` docstring — per-test store format; `shared` tests have empty `py` | verified |
| `pyproject.toml` marker `smoke` (M39 F1 DD5), guarded by `tests/test_smoke_set.py`; 26 smoke marks under `tests/browser/` | verified |
| `tests/browser/_ui_engines.py` — engines are a module-scoped fixture param (`params=ENGINES`), not a parametrize list (Architect, cycle 1) | verified by Architect |
| No rerun plugin in `pyproject.toml`, `scripts/run-tests.sh`, `tests/browser/conftest.py` | verified |
| Collection: 5,468 items (12 deselected), 1,482 WebKit, 3,285 functions, 252 files | verified |
| Transcripts: 811 `.jsonl` under `~/.claude/projects/-home-cprch-projects-the-one*`, oldest 2026-11-08 | verified |

### Prerequisites
- [x] PR #425 merged; main at `53b87875`.
- [x] Per-test usage store and file-level map present (`<git common dir>/the-one-test-map/`).
- [x] Transcript retention: the operator keeps `cleanupPeriodDays` at 30 (2026-12-09). Claude
      Code removes transcripts after 30 days, about 20-40 files a day, and the loss is
      accepted. Leg 1 builds and tests the backfill first and runs it as early as it can.
- [ ] Re-verify at Leg 2: both stores exist (`map.json.gz`, `per-test.json.gz`); record their
      commits, which differ (`8203c985` and `3daba587` at planning).
- [ ] Re-verify at Leg 3: a quiet window for DD11 (`uptime`, `ps` at the time).

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete
- [x] Prerequisites verified (store and quiet-window checks re-verify at Legs 2 and 3)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
**Leg 1, failure store and scores.** It builds `scripts/test_history/`:
- the failure store (`failures.jsonl`, failure and resolution records) and `durations.json`;
- recording hooked into `run-tests.sh --parallel` and `--lane`, with resolution and
  classification at record time;
- the one-time transcript backfill, the squawk flake import and the duration seed;
- scoring and the report, reading only the store.

Unit tests cover synthetic junit files, synthetic transcripts and a scratch git repo. **The
backfill is built and tested first and run as early as possible**, because transcripts expire.
The leg then runs the report and records the class counts in the flight log; the FD checks the
70% divert line there.

**Leg 2, the capped selector and runner.** It adds:
- the per-test resolver and its adapter (DD12);
- `Selection.floor_trigger` (DD6);
- the cap stage (`scripts/test_map/cap.py`, `--cap`): item expansion, ranking, reasons,
  `--explain` and `--json`, and the `# child N` groups;
- the `# capped` mode in `run-tests.sh`, with its pins (DD9);
- the `floor` marker, `_floor.py`, the case filter and `tests/test_floor_set.py`, alongside
  `smoke` (DD7);
- the `floor` fallback command (DD10);
- the backtest's "hit under cap" column under both orderings, scored as of each case (DD13);
- the cap unit test.

The leg runs one capped selection by hand, through `run-tests.sh --parallel 3 --select`, so the
checkpoint has a real time.

Floor markers go onto a **proposed** floor. The leg drafts
`sorties/25-a-hundred-browser-tests/floor.md` with:
- the proposed floor;
- the class counts and score distribution;
- the backtest columns;
- the capped run's time;
- the two contracts flagged in DD6;
- the step-4 question.

The operator approves the rule, the ordering and the floor.

**Leg 3, the capped gate.** It wires the gate:
- the transcript backfill command and its tests are deleted, once the operator has accepted the
  backfill at the checkpoint;
- floor markers adjusted to the approved list;
- `smoke` retired, with its consumers (DD7);
- `standard_gate.sh` and its fallback, with the `test_standard_gate.py` inversions and the
  engines pin;
- the docs and the Makefile help text.

Then it runs `make test-unit`, a capped `make gate` and `make gate-full`, and takes the DD11
reading.

### Checkpoints
- [ ] History imported; report runs; class counts recorded (Leg 1)
- [ ] Capped selection explains its picks and runs in three children; backtest columns, a capped-run time and the floor proposal drafted (Leg 2)
- [ ] **Operator approves the selection rule, the step 3 ordering, step 4's scope and the floor list**
- [ ] `make gate` runs at most 100 in three children; gates pass (Leg 3)
- [ ] Quiet reading under 5 minutes (DD11)

### Adaptation Criteria

**Divert if**:
- More than about 70% of transcript failures stay `open`. Bring the numbers to the operator
  before proposing the floor.
- The floors alone exceed 40 items under both engines.
- The per-test resolver (DD12) needs changes to `select()` itself or to the map format, beyond
  a new module with its adapter that reuses `diff`, `usage.Resolver` and `py_spans`, and beyond
  the one sanctioned `Selection.floor_trigger` field (DD6). Raise that with the operator.
- On the backtest, "hit under cap" falls below about half the cases under both orderings. Bring
  it to the operator with the checkpoint rather than tune silently.

**Acceptable variations**:
- Floor sizes move with the operator's approval.
- Step 3's tie-breaks reorder, or add duration, to meet the time bar.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one
> at a time as the flight progresses.

- [ ] `failure-store-and-scores` - compact failure store (failure and resolution records) and durations file, recording from gate and lane runs with classification at record time, one-time transcript backfill (run first), squawk flakes, duration seed, scores and report from the store only
- [ ] `capped-selector` - per-test resolver and adapter, `floor_trigger`, cap stage with items, ranking, reasons and child groups, `# capped` runner mode and pins, floor marker, filter and guard (alongside smoke), floor fallback command, backtest column; floor proposal and a capped-run time; ends at the operator's approval
- [ ] `capped-gate` - delete the transcript backfill, approved floor markers, smoke retirement, standard gate wiring and fallback, engines pin, docs, gates, DD11 reading

---

## Post-Flight

### Completion Checklist
- [ ] All legs completed
- [ ] Code merged
- [ ] Tests passing
- [ ] Documentation updated

### Verification
- The cap unit test passes; `make gate` on a FULL-class range collects at most 100 items and
  explains each pick.
- The backtest prints "hit under cap" for both orderings.
- `python -m scripts.test_history report` runs and lists deletion candidates.
- A failing `run-tests.sh --parallel` or `--lane` run appends a failure record to
  `failures.jsonl`, and a later passing run appends its resolution, with the fixing commit and
  class.
- No code under `scripts/` reads transcripts after Leg 3.
- `floor.md` carries the operator's approval.
- A quiet `make gate` reading with browser wall time under 300 s is in the flight log.
- `make test-unit` and `make gate-full` pass.
