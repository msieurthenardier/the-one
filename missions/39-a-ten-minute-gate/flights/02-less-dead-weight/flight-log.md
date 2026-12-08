# Flight Log: Less Dead Weight

**Flight**: [Less Dead Weight](flight.md)

## Summary

*(written as the flight progresses)*

## Leg Progress

### per-test-usage

**Leg 2 split inputs (read first).** Candidates (startup-only + contained + union): **1,715 units
in 170 files**; with near: 2,041 units in 176 files. The trigger is over 60 units or over 25
files: **triggered**, by a wide margin. Divert criterion (under 5% of in-scope time): **not met**;
candidates hold 74.9% of in-scope baseline time (5,092 s of 6,802 s), 93.7% with near.
Caution for Leg 2: line and function coverage cannot discriminate here. Only 84 of 2,125 units
are `keep`; most tests drive the same pages and a union of up to three big tests holds their
lines. The shortlist is evidence for an assertion review, not a deletion list. Median distinctive
set is 820 ids, so the covers are real, but whether a candidate asserts something no cover does
is Leg 2's judgement.

- **Map and backtest (criterion 1).** `show` reports commit `3daba587`. Backtest on it: replay (a)
  has no miss and no "test gone" case (no tests deleted, so `backtest_cases.json` needs no
  pruning). Replay (b), 30 changes: at most 10 min 40% (12); median gate 39.4 min, p90 53.0;
  FULL 23% (7).
- **Baseline (criterion 2).** `baseline-f1.json` has 5,468 rows (5,468 unique ids). Per class:
  flow 2,109 tests / 5,797.8 s; `test_ui_*` 2,756 / 1,037.3 s; other 603 / 1,045.7 s (total
  7,880.7 s). Per lane (tests / s): agent-routines 86/267.2, agent-tabs 221/511.7, agents
  199/544.9, chats 177/383.0, chats-list 41/167.2, chats-transcript 152/401.5, chats-widgets
  32/160.9, connectors 49/158.3, contracts-chat 358/105.9, contracts-controls 1396/417.9,
  contracts-overlay 731/208.5, contracts-widget 158/212.9, contracts-widget-lifecycle 113/92.1,
  gleepglorp-chat 84/213.0, gleepglorp-fill 45/121.1, gleepglorp-kinds 102/314.1, knowledge
  65/296.9, layout 132/580.4, library 118/362.5, mcp 105/289.7, mcp-connection 102/293.6,
  providers 144/342.0, routing 193/543.6, settings 126/311.2, settings-tools 174/244.5, shared
  365/336.1.
- **`--durations-from` (criterion 8).** Backtest with the baseline junit: replay (b) median gate
  40.6 min (was 39.4 on the map's inflated durations), p90 53.0; flight/sortie/mission median
  46.6 min (was 45.7); at most 10 min 40% (12); FULL 23% (7). DD7's "before". The map file is
  unchanged (md5 identical before and after); the override is in memory.
- **WebKit pre-check (criterion 3).** Un-recorded `contracts-overlay` with
  `THE_ONE_REQUIRE_WEBKIT=1` and `THE_ONE_TEST_NETNS=1`: 730 passed, 1 skipped, rc 0, 3 min 2 s.
  Deviation: the conftest gained **no hooks**. The per-test hooks (fixture scope, item setup,
  logreport, logfinish) are a `PerTestPlugin` that `recording.configure(config)` registers only
  when `THE_ONE_TEST_MAP_GRAIN=test`; conftest's only change is passing `config` to `configure`.
  Inert without the env is proven through a real scratch pytest run (a unit test) and the lane
  above. conftest stays 782 lines.
- **Recording run (criterion 5).** `make test-map-per-test`, started 03:17 at load 0.66, wall
  2,704 s (45 min; lanes 138 to 652 s; load 6 to 8 during), rc 1 from one failure.
  - In scope 186 files; excluded 67 (60 `test_ui_*` contract files plus 7 others:
    `test_smoke`, `test_deep_violet_computed_styles`, `test_router_popstate_engines` and four
    flow files, reason "no test requests or calls a server spawner": they use `engine_page`,
    module `sm_page` or data URLs).
  - Recorded 2,532 tests; `--collect-only -m browser` collected 2,532; missing 0, extra 0.
  - Function-scoped 2,294, `shared-server` 238. Floor ids: 12,360 Python, 612 JS. Unattributed
    0, orphan keys 0.
  - Failed 1: `test_store_library.py::test_invalidate_mid_flight_then_get_issues_a_second_request[mcp-sources]`
    (`assert len(held) == 1`, a timing assertion under the recording's overhead and load). It
    passes in isolation (25 passed, whole file). Recorded and accepted; its unit is excluded.
    Incomplete 0.
- **Store (criterion 5 targets).** `per-test.json.gz` is 0.76 MB (target 30 MB). Raw dir 507 MB.
  Build time about 1 minute (inside the command); the shortlister took 63 s and peaked at
  106 MB RSS (target 4 GB), measured with `/usr/bin/time -v`.
- **Shortlist summary (criterion 7).** 2,125 units (2,532 tests) in 186 files; classes:
  contained 901 (2,460.9 s), union 811 (2,627.9 s), near 326 (1,280.3 s), startup-only 3
  (3.2 s), keep 84 (429.7 s). Browserless hints: 1 unit. Excluded units: 10 (34.4 s). Full
  report: scratchpad `leg1/shortlist.md` and `shortlist.json`; JSON also at
  `the-one-test-map/shortlist-f2.json`.
- **Spot check (criterion 5).** Distinctive server usage by handler:
  - `test_flow_admin_knowledge_settings.py::test_a_second_save_inside_three_seconds_keeps_its_error`
    runs `api.py::update_knowledge_settings` (22 lines) and `knowledge/settings.py::save_knowledge_settings`;
    neither appears in the next two.
  - `test_flow_admin_rotate_flash.py::test_rotate_confirm_lapse_is_visually_distinct` runs
    `api.py::encryption_status` and `db/encryption_corpora.py::gather_corpora` (43 lines); absent
    from the knowledge-settings and date-time tests.
  - `test_flow_settings_date_time.py::test_a_failed_use_keeps_the_button_and_its_focus` runs
    `api.py::get_time_zones` and `time_zones.py::zone_rows`; absent from the other two.
  - Also seen: `test_flow_provider_library.py::test_a_create_resolving_after_...` runs
    `llm/provider_service.py::create_provider` and `api.py::create_provider`; a stubbed-network
    test (`test_flow_admin_encryption_page` failed-status test, ollama pull) shows no
    distinctive server usage at all, which is correct.
- **Unit tests and falsification (criteria 4, 6).** `tests/test_test_map_per_test.py` (35),
  `tests/test_test_map_redundancy.py` (23), two in `test_test_map_backtest.py`; `test_test_map.py`
  unchanged. Falsified (fix removed by editing, test failed, fix restored): engine-variant
  exclusion yes; smoke rule yes; "non-empty distinctive" for `contained` yes. Others not
  falsified.
- **Bugs found by the new tests and fixed:** mark kinds were read from file names, which split
  `shared-server` into `shared`; the base id used `rpartition("::")`, wrong for a parameter
  holding `::`.
- **No regressions (criterion 9).** `THE_ONE_TEST_NETNS=1 make test-unit`: 13,211 passed, 15
  skipped, rc 0. `ruff check` and `ruff format --check` clean. New modules all under 800 lines.
- Notes: the pytest process's own `the_one` lines are stored per file (`files[].pytest_py`) but
  not compared (they are test scaffolding and cannot be split per test). A killed shared server
  is marked on the test being torn down. The store is JSON lines, not one JSON document.
- **Review fixes (Flight Review).** (1) `redundancy.classify` now checks `smoke` before the
  startup-only branch, so a smoke unit with no distinctive usage is `keep`; new test
  `test_a_smoke_unit_with_no_distinctive_usage_is_keep_not_startup_only`, falsified (fix
  reverted, test failed, restored). (2) Removed unused `per_test.NOT_RUN`. (3) `load_units`'s
  smoke assignment is not redundant (its `smoke` parameter is used by tests; production passes
  an empty set and `_with_smoke` overrides), so left as is. (4) `per_test._stats` parameters
  after `meta` are keyword-only; the call site passes keywords. Stored
  `.git/the-one-test-map/shortlist-f2.json`: 0 of its 20 smoke units are `startup-only`, so the
  stored report was not affected; no re-recording needed.

### merge-pilot

**Reverted (2026-12-08).** The merges below were reverted on the operator's decision ("Revert, keep ledger"); the three test files equal `HEAD`. What follows is the record of the pilot, not of the current tree.

**Headline.** Boot is about 62% of a test's time before the merges (50% after). A merge saves
**1.37 s per removed test** (wall, measured). The 41 pilot tests became 7 (34 boots removed), 94
tests became 60, and wall time fell **230.0 s to 183.3 s (-46.7 s, -20%)**. Projected to the 538
units: **about 190 to 270 s summed** at the pilot's yield (**about 65 to 90 s on a `--parallel 3`
run, 2 to 3% of a full run**); the ceiling, if every unit could merge in groups of six, is about
615 s summed (about 205 s wall, 6 to 8%). The ledger is `ledger.md` in this flight directory.

- **Measurement (criterion 4, 7).** Same three files, same command, run before the edits (HEAD
  versions) and after, host quiet (load 0.2 at the start of the before run, about 0.5 at the
  start of the after run): `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh
  <3 files> -m browser -x --timeout 120 --durations=0 --durations-min=0 --junitxml=...`.
  Per-phase sums from the `--durations` lines (seconds):

  | file | tests before / after | setup before / after | call before / after | teardown before / after | total before / after |
  |---|---|---|---|---|---|
  | `test_flow_gleepglorp_fill.py` | 42 / 37 | 55.3 / 48.5 | 43.2 / 44.5 | 8.9 / 8.1 | 107.5 / 101.2 |
  | `test_flow_chat_proposals.py` | 22 / 8 | 28.5 / 10.5 | 18.3 / 20.5 | 4.8 / 1.7 | 51.6 / 32.7 |
  | `test_flow_chat_transcript_library.py` | 30 / 15 | 39.5 / 19.6 | 24.8 / 26.3 | 6.3 / 3.1 | 70.5 / 49.0 |
  | **all three** | **94 / 60** | **123.3 / 78.7** | **86.4 / 91.4** | **20.0 / 12.9** | **229.6 / 182.9** |

  pytest's own wall: 94 passed in 229.98 s before; 60 passed, 41 subtests passed in 183.25 s
  after. The baseline-file figures for the same files are 114.4, 52.9 and 75.6 s (242.8 s), a
  little higher (the Flight 1 run was under load).
- **Boot share.** A standalone probe of the harness's own spawn (4 runs, scratchpad
  `leg2/probe_boot.py`): spawn to ready 1.22 to 1.36 s (mean 1.28), context close plus server
  teardown 0.17 to 0.22 s, a credentialed context plus page 0.03 s, a first `goto` 0.3 s. So the
  boot is about **1.46 s** a test: setup 1.28 s plus teardown 0.18 s per test in the table. Boot
  (setup plus teardown) is 143.3 of 229.6 s before (62%), and 91.5 of 182.9 s after (50%).
  The mean test is 2.44 s, so the boot is about 60% of it. The review's estimate (1.5 to 1.8 s)
  was right; the Flight Director's "3.2 s" was the mean time of all flow tests.
- **Saving per removed boot.** Per group (junit before minus the merged test's own setup, parent
  call and teardown), seconds saved per removed test: fill 1.65 (it includes the 1.4 s browser
  launch that moves to another test, so read it as about 1.4), proposal groups 1.39, 1.30, 1.41,
  transcript groups 1.39, 1.42, 1.37. Wall: 46.7 s over 34 removed tests = **1.37 s each**. The
  block's own cost (a fresh context, `_reset_world`, the call) is about 0.1 s over the original
  test. The 53 unmerged tests sum 137.6 s before and 139.1 s after, so the measurement noise is
  about 1%.
- **Projection to the 538 units (1,565 s, 103 files).**
  - Pilot yield: 34 of 94 tests removed (36%); 41 of 94 merged. The pilot files were chosen for
    one fixture signature, so the other files are likely to yield less.
  - At 36%: 194 boots, about 266 s summed. At a half of that yield: about 130 s. Call it **130
    to 270 s summed, 45 to 90 s wall on `--parallel 3`** (against about 40 to 53 min for a full
    run: 2 to 3%).
  - Ceiling (every unit merged in groups of six, 448 boots): about 615 s summed, about 205 s wall.
  - What kept 60 of 94 tests: `delay_ms` providers (all of fill Part B, every `_slow_turn`
    test), `page.route` and `route_web_socket`, `add_init_script`, parametrization, two-window
    tests, and the cap of six per group.
- **Continue, stop or redirect (the Flight Director's input).** The lever is real (1.37 s per
  removed boot, no assertion lost) but small: about 2 to 3% of a full run for the whole cut,
  paid for with three more legs and merged tests that are harder to read. The same boot is paid by
  every flow test: 2,109 flow tests at about 1.46 s is about 3,080 s summed (53% of the 5,798 s
  flow time). A **per-file server reuse** (one server per module, with a `_reset_world`-style
  reset between tests) would remove nearly all of it: about (2,109 - 186) x 1.46 = 2,800 s summed,
  about 15 min of a `--parallel 3` wall (30%+), at a reset cost this pilot measured at about 0.1 s
  a test. It is a harness change with a state-leak risk (tests that seed the database directly or
  set global state), so it needs its own flight and design review. The pilot's recommendation:
  **stop the same-file merges after this pilot (keep the three merged files) and move the effort
  to per-file server reuse**, or continue only with `consolidate-chats` if the operator wants the
  merges anyway.
- **Criterion 1 (ledger).** `ledger.md`: 94 rows, 41 `merge`, 53 `keep`, no `delete-*`. File
  summaries add up to 94 tests before, 60 after.
- **Criterion 2 (bodies).** `leg2/body_check.py` against `git show HEAD:<file>`: 41 helpers, 41
  match (`ast.dump` of the body and the arguments, no decorators), 0 problems, no original name
  still defined. Output in `leg2/body_check.out`.
- **Criterion 3 (rules).** No smoke, parametrized, routed, restart or two-window test was
  merged; no group is over six tests or 30 s (the largest is 14.6 s baseline); each block opens
  its own `credentialed_context` and closes it in a `finally`; every merge row has its isolation
  argument.
- **Criterion 5 (pass).** All three files pass through `run-tests.sh` with
  `THE_ONE_TEST_NETNS=1` (60 passed, 41 subtests passed). No flake. Reset recipe: fill and
  proposals call `_reset_world` (delete all agents, MCP sources, then providers with
  `force=true`) before each block, so `_world` re-seeds `mock` and `plain`; the library group
  needs no reset (every name is random or used by one check).
- **Criterion 6 (falsified).** Edited the assertion in a block with four blocks after it, ran,
  restored by editing:
  - `test_flow_chat_transcript_library.py::test_transcript_frames_and_counters_merged`, block 2
    (`test_an_empty_reply_has_no_copy_and_delivered_results_have_none`, final count `before + 2`):
    the console showed `SUBFAILED[test_an_empty_reply_has_no_copy_and_delivered_results_have_none]`
    and the later four blocks ran and passed. **Yes.**
  - `test_flow_chat_proposals.py::test_proposal_card_states_and_placement_merged`, block 2
    (`test_a_long_value_is_clamped_in_the_card`, `to_have_count(2)`):
    `SUBFAILED[test_a_long_value_is_clamped_in_the_card]`, the later four blocks ran and passed.
    **Yes.**
  - Together: "4 failed, 10 subtests passed" (two subtest failures plus their two parent tests).
- **Criterion 8 (guards).** `THE_ONE_TEST_NETNS=1 make test-unit`: 13,211 passed, 15 skipped, rc
  0 (153.8 s). `ruff check` and `ruff format --check` clean. `python -m scripts.test_map backtest`:
  every replay (a) case is a hit, no miss, no "test gone".
- **Pins.** Grepped `tests/`, `scripts/`, `tests/behavior/`, `the_one/agents.md`, `docs/`,
  `CLAUDE.md`, `SECURITY-MODEL.md`, `evals/` and `.flightops/` for all 41 removed names: none
  outside the three files. Helper names other files import (`_world`, `_card`, `_seed`, `_bworld`
  and the rest) are unchanged. `.git/the-one-test-map/` (the per-test store) is stale for these
  node ids, as the leg said; later legs keep using the Leg 1 shortlist.
- **Findings for the flight.**
  - **junit double-counts subtests.** With pytest 9 a merged test's junit `<testcase time>` is its
    own setup, parent call and teardown **plus the sum of its subtest durations** (the log shows
    each subtest as its own `call` line). The ledger's "after" seconds use the parent call only
    (matching pytest's wall). Anything that sums junit per-test time for these 7 tests (the gate
    estimate, `--durations-from`, the next baseline) overstates them by about 4.5 s each, unless
    the reader takes the largest `call` line.
  - The subtest's name is only in the console (`SUBFAILED[...]`), and a junit reader sees extra
    `<failure>` elements inside one testcase.
  - The first test in a module pays the 1.4 s browser launch (module-scoped `browser`); moving a
    merged test changes which test shows it.
  - Scratch files (all in the scratchpad `leg2/`): `before.xml/.log`, `after.xml/.log`,
    `after_lib.xml/.log`, `phases.py`, `groups.py`, `probe_boot.py`, `timing_plugin.py`,
    `body_check.py`, `falsify.log`, `unit.log`.

## Decisions

- **2026-12-08, the operator (ATC relayed the same answers):** per-test usage plus assertion
  review; a mid-flight checkpoint for the uncovered-deletion list; Python unit/API tier only
  for tier moves; time saved measured, with no fixed bar.
- **2026-12-08, the operator, after Leg 1: "Same-file merges".** Leg 2 reviews per file,
  limited to the same-file cut (538 units, 1,565 s, 103 files), in three lane-group legs.
  - It merges tests that share setup into fewer tests that keep every assertion.
  - It deletes only exact duplicates.
  - The uncovered-deletion list still goes to the operator's checkpoint.
- **2026-12-08, the operator, after the merge pilot.**
  - **"Land F2, go to F3."** The remaining merge legs (`consolidate-chats`, `-studio`,
    `-settings`) are cancelled.
    - The pilot measured 1.37 s saved per removed test, projected at about 45 to 90 s of
      wall time on a full run.
    - Per-file server reuse (about 15 min of wall time) is the mission's Flight 3 lever.
    - The `deletion-approval` checkpoint has nothing to approve, since the ledger has no
      `delete-uncovered` row, so it does not run.
    - Flight 2 closes with Leg 1's tooling and the pilot's measurements.
  - **"Revert, keep ledger."** The three pilot files go back to their original tests. The
    ledger and this log keep the measurements as evidence.

## Flight Director Notes

- **2026-12-08: planning.**
  - Branch `flight/02-less-dead-weight` from `main` at `45270558`, Flight 1's merge.
  - The selector's map rebuild (`make test-map`) was started in the background at load 0.12,
    as Flight 1 debrief Recommendation 1 requires before any measurement.
  - Flight 1's closing gate-full per-test junit is copied to the scratchpad as the baseline
    (`baseline-f1-gatefull/`, 26 files).
- **Survey of that junit:**
  - flow files: 2,109 tests, 5,798 s summed (74%);
  - `test_ui_*`: 2,756 tests, 1,037 s;
  - other: 603 tests, 1,046 s.
- **Design review (Architect, Opus), cycle 1: approve with changes.** All fixes applied:
  - High:
    - parametrized and engine variants would flood the shortlist: WebKit records no JS, and
      siblings contain each other. DD2 now treats a parametrized test as one unit, excludes
      engine variants, and covers an engine-parametrized test only by a same-engine test;
    - DD1 lacked a mechanism for module-scoped spawns. Added a `pytest_fixture_setup` scope
      hook, a `shared-server` mark, and per-test `fixturenames`. Citation row 5 was wrong
      (`conftest.py:380/394` are the Playwright fixtures) and is corrected.
  - Medium:
    - per-test JS is now taken at each test boundary, to split module-scoped pages;
    - DD6 re-pointing needs `now: null` plus `into`; added an intra-file removal check;
    - DD7 replay (b) uses junit-derived durations on both sides, and reports net savings;
    - DD4 notes the bare router and its limits;
    - the baseline per-test times are made durable in the git common dir;
    - every per-leg gate is FULL (harness edits), and this is budgeted.
  - Low:
    - a re-check of the map commit at Leg 1;
    - a flake-tolerant per-test build;
    - DD8 and DD9 wording.
  - Suggestions taken: per-line Python comparison, greedy set cover, a cross-lane union, a
    split trigger for Leg 2, and the new make target in CLAUDE.md.
  - No second cycle: the fixes refine mechanisms inside an unchanged flight shape. The flight
    is `ready`.
- **2026-12-08: ATC approved the plan (`3daba587`).** Draft PR #422 is open. The flight is
  `in-flight`.
- **Leg 1 (`per-test-usage`) risk tier: high.** It changes the browser harness (the recorder,
  and a new conftest fixture-scope hook), and the flight's evidence rests on it. It gets a
  Developer design review.
  - Test-detail decision (the Flight Director's call): the per-test recording run is the leg's
    browser check. It runs every in-scope file under the changed harness, so no separate
    `make gate` is required in Leg 1.
- **Leg 1 design review, cycle 1: approve with changes. The leg was rewritten.**
  - High:
    - the in-scope set was too narrow: `app_with_data_dir` is in 35 files, there are
      restart, seam and two-provider fixtures, and 7 files call `_spawn_app` directly. It is
      now derived by AST from the spawner fixtures;
    - node-id keys could pass 255 bytes and collide with per-file keys. They are now sha1
      keys in a `t-` namespace, with `index.json`;
    - store size: about 20k server lines × 2,500 tests. The store is now interned with sorted
      ranges, the 90% floor is applied at build, the shortlister uses big-int bitmasks, and
      there are size and memory targets;
    - empty-distinctive tests were vacuously contained. There is now a `startup-only` class,
      `contained` requires a non-empty set, and both kinds must be covered by one cover set.
  - Medium:
    - outcome comes from `logreport`;
    - page keys are resolved at take time, and there is no logstart take;
    - per-test and per-file marks are defined;
    - fixture scope is a stack;
    - the selection file is stated;
    - an un-recorded WebKit lane proves the hooks inert.
  - Low: conftest stays under 800 lines (782 today), the baseline node-id construction is
    specified, and `--durations-from` works in memory.
  - The reviewer suggested a split. The Flight Director kept one leg, because no human
    decision point sits between the parts. The work is ordered so the recording starts early
    and the shortlister is built while it runs.
  - The changes are substantive, so a second review cycle was spawned.
- **Leg 1 design review, cycle 2: approve with changes.** It confirmed the cycle-1 fixes.
  - New high: `PYTEST_CURRENT_TEST` is unset at `logstart` and `logfinish`, so a logfinish
    take would land in `UNATTRIBUTED`. Fixed: the hook's `nodeid` argument is passed
    explicitly to `_take` and `mark`, with a unit test that has the env var unset.
  - Medium:
    - the shared `index.json` would be raced by three lane processes; it is now one
      `node.json` per key;
    - the raw volume and build memory were unbudgeted; the build now streams in two passes,
      with recorded sizes and peaks;
    - the floor count now excludes `shared-server`, failed, skipped and incomplete tests;
    - skipped, xfailed and xpassed tests are excluded.
  - Low:
    - coverage jitter: subset checks stay exact, and a `near` class (at most 2% and 20 ids
      uncovered) goes to Leg 2's review;
    - the builder reads the per-file keys;
    - the grain refusal is `build`'s first step.
  - Suggestion taken: a smoke-check gap over 2% fails `record --per-test`.
  - No third cycle. The one high finding has a single, mechanical fix (use the hook's
    argument). The flight-end Reviewer covers the code. The leg is `ready`.
- **2026-12-08 03:01: the map rebuild (Flight 1 Recommendation 1) passed.**
  - Exit 0 after 54 min 9 s, with every lane green.
  - Totals: 252 test files, 287 of 298 Python files used, unattributed 0.
  - The stored map reports commit `3daba587`, not `45270558`. The recorder stamps HEAD at
    build, and the flight plan was committed mid-run. `45270558..3daba587` touches only two
    files under `missions/`, so the map is `main`'s. Leg 1 criterion 1 now names
    `3daba587`.
  - The load was about 6 to 8 during the run. That does not matter for the map, but its
    per-file durations come from the recording run (`inflated=True`).
- **Leg 1 landed (`[LAND:leg]`). Finding: coverage barely discriminates.**
  - 2,041 of 2,125 units are candidates (93.7% of in-scope time), and only 84 are `keep`.
    The divert criterion is not met, but the shortlist is far too wide to be the review list
    the flight assumed.
  - Narrower cuts, from the Flight Director's read of `shortlist.json`:

    | Cut | Units | Summed seconds | Files |
    |---|---|---|---|
    | `contained` | 901 | 2,461 | 158 |
    | `contained`, with the cover in the same file | 419 | 1,188 | 100 |
    | `contained` or `union`, all covers in the same file | 538 | 1,565 | 103 |
    | mutually contained pairs (same distinctive usage) | 24 pairs | 138 | — |

    - Mean 3.2 s per unit, and the median file holds 8 units.
  - Reading: UI tests differ mostly in their assertions and inputs, not in the code they
    reach. So coverage alone cannot call a test redundant.
  - Whether Leg 2 narrows to the same-file cut, or shifts its weight to merging same-file
    tests to save per-test boot, is a scope and design call. It goes to the operator before
    Leg 2 is designed.
  - The operator chose same-file merges (Decisions). Leg 2 is split into `consolidate-chats`,
    `consolidate-studio` and `consolidate-settings`.
- **Leg 2a design review: approve with changes. The leg was re-scoped to `merge-pilot`.**
  - High: the payoff is likely small.
    - Boot is about 1.5 to 1.8 s per test (`conftest.py:299-309`). Chromium is already
      shared per module (`:394`).
    - So the chats group's ceiling is about 100 to 150 s summed, roughly 2% of flow scope.
    - The Flight Director's "3.2 s" given to the operator was the mean test time, not the
      boot time. That is corrected in the pilot leg and in the report to the operator.
  - High: rule 1 does not fit most files (mixed fixtures, seeded worlds such as
    `mark_read._world()` at `:25-32`).
  - High: an assertion count is too weak, and inlining bodies collides local names. Now:
    byte-identical bodies as `_check_x` helpers, checked against `HEAD` with `ast.dump`.
  - Medium: a reset recipe (a fresh `credentialed_context` per block, then unique names or
    API cleanup, with empty-state blocks first) and a never-merge list.
  - Medium: the subtests mechanics are stated (the console `SUBFAILED` line, not junit).
  - Medium: the pin grep adds `the_one/agents.md` and `docs/`.
  - The leg is now a 3-file pilot with an operator checkpoint after it. The reviewer's
    three questions are answered in the leg: stop and escalate if the saving is low; a fresh
    context per block; one ledger row per original node id.
  - No second review: the new mechanism is the reviewer's own recipe, the scope is three
    files, and the operator sees the result before any bulk work.
- **Leg 2a (originally `consolidate-chats`, now `merge-pilot`) risk tier: high.** It sets the merge pattern for 2b and 2c,
  and departs from the original plan. It gets a Developer design review.
  - Test-detail decision: the leg closes on its seven lanes over the touched files plus
    `make test-unit`, not `make gate`. The dirty harness would make the gate FULL; the full
    gate runs at the flight's closing leg.
- **2026-12-08, the operator: "dont run the closing gate".** Flight 2 closes without
  `make gate` or `gate-full`. Its browser evidence is:
  - Leg 1's per-test recording run, which ran all 186 in-scope files under the changed
    harness: 2,532 tests and one failure, which passed when re-run alone;
  - the un-recorded `contracts-overlay` WebKit lane (730 passed);
  - the pilot's runs, and the post-revert run of the three pilot files.

  The unit tier, ruff and the backtest remain the checks for the flight's review fixes. The
  flight's Completion Checklist line "the closing `make gate-full`" is waived by the
  operator.
- **Pilot revert verified by the Flight Director.** `git diff HEAD` is empty for the three
  files, and the post-revert run gave 94 passed (232 s, rc 0).
- **Flight Review.** The Reviewer tier is Haiku: the diff is test tooling and harness, with
  no credential, gate, sandbox or self-configuration surface.
  - Cycle 1: no blocking issue.
    - The unit tier gave 13,211 passed and 15 skipped. ruff was clean, and the backtest
      matches.
    - With the grain env unset, the recorder is unchanged.
    - Non-blocking findings:
      - a smoke unit with empty usage was classified `startup-only` instead of `keep`;
      - `NOT_RUN` was unused;
      - the `_stats` signature.
  - A Developer fix pass made these changes:
    - the smoke check now runs first, with a new test, falsified;
    - `NOT_RUN` is removed;
    - `_stats` takes keyword-only parameters;
    - the `load_units` assignment is kept, because the tests use it.

    The stored shortlist was unaffected: none of its 20 smoke units was `startup-only`.
    After the pass, the unit tier gave 13,212 passed and 15 skipped.
  - Cycle 2, scoped re-review: `[HANDOFF:confirmed]`.
- **Flight landed, 2026-12-08.**
  - Legs `per-test-usage` and `merge-pilot` are `completed`. The merge pilot's file edits
    were reverted.
  - The cancelled legs are listed in `flight.md`.
  - The mission's Flight 2 entry is checked off with its outcome.
  - The closing gate was waived by the operator.
- **Debrief, 2026-12-08** (requested by ATC). It was written to `flight-debrief.md`.
  - Developer and Architect interviews, both Sonnet. The Architect's claims that modules need
    size ceilings and that no full measurement exists since Flight 1 were corrected against
    the record.
  - No full-suite run: the closing gate was waived, so the metrics are this flight's runs,
    marked reference-grade.
  - No squawks were logged.
  - The flight is marked `completed` (Flight Director bookkeeping).
