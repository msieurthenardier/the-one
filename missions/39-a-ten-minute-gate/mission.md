# Mission: A Ten-Minute Gate

**Status**: completed

> **Completed 2026-12-08.** See [mission-debrief.md](mission-debrief.md).
> - Met: 5 of 8 criteria.
> - Partly met: the ten-minute standard gate, and the test-health squawks (0470 and the lane
>   budgets remain).
> - Not shown: the 35-min full suite. The operator chose to record it as unproven; there is
>   no quiet reading of the final code, and CI is down.

## Outcome

A change is checked in about ten minutes, not about an hour, and nothing that used to be
caught slips through.

- **The standard gate runs what the change touches.** The tests that run follow the changed
  files, chosen by the tooling rather than recalled by hand. A change to shared code runs the
  tests that use it plus a thin smoke set from every lane. Target: about 10 minutes for an ordinary change on this host. Because the host
  is rarely quiet, this is a goal to measure against, not a hard stop (operator, 2026-12-07).
- **The suite carries less dead weight.** Browser tests that repeat each other are merged.
  Checks that don't need a browser move to a cheaper tier. Low-value tests are deleted with
  the operator's approval.
- **Each test costs less to start.** A browser test no longer pays for a fresh server when it
  doesn't need one.
- **The full suite remains the safety net.** It runs on every push to `main` in CI and locally
  before a release and at a mission's end. It may take longer than the standard gate, but it is
  also faster than today.

## Context

The Mission 38 debrief (2026-12-07) recorded that the full gate takes about 53 minutes on a
quiet host. The operator cut Flight 3's closing gate short at about 19 minutes ("an hour for a
full test suite is too long"). Flights 1 and 2 each had gates disturbed by another project's
load; Flight 2 needed `TEST_TIMEOUT=5400`. The operator chose to plan a speed-up next. The
operator's priorities (2026-12-07): **not running tests the change doesn't touch, and reducing
redundancy**. All four of the debrief's candidates are in scope.

Facts that shape the design (survey at `73ee740a`; each flight re-verifies them):

- **Where the 53 minutes go.** About 50 minutes are browser lanes at `--parallel 3`, and about
  3 minutes are the unit tier (pytest-xdist). The 26 lane budgets sum to 11,370 s; the quiet
  `--parallel 3` wall time is about 2,972 s. Lanes are scheduled longest-first, so the longest
  lane (`routing`, 810 s budget) sets the tail. With the cap at 3, a 30-minute full gate needs
  roughly 40% less total lane time. Eight lanes carry about 46% of the budget: `routing`,
  `layout`, `agents`, `agent-tabs`, `library`, `chats-transcript`, `contracts-controls`,
  `chats`.
- **5,468 browser tests** in about 273 files (`tests/browser/`). The largest files are contract
  and markdown files with 60 to 212 tests each (`test_markdown.py` 212,
  `test_ui_key_value_table_contract.py` 174, `test_ui_chart_contract.py` 170, ...).
- **Startup outweighs testing in flow lanes.** A quiet solo run of the `connectors` lane
  (2026-12-07, load 0.35, 49 tests, 140 s) spent 74.6 s in setup, 55.5 s in calls and 9.8 s in
  teardown: setup is 54% of the time, about 1.5 s a test. Importing the app alone takes about
  1.1 s. This is one lane; Flight 3 measures the rest.
- **Most flow tests spawn their own server.** `tests/browser/conftest.py::_spawn_app` is the one
  spawn path. `app_clean`, `app_with_provider`, `app_with_agent` and the seam fixtures are
  function-scoped: a uvicorn subprocess, a template-seeded database and a fresh credential per
  test. The Playwright instance and Chromium browser are module-scoped; each test opens a new
  context and runs a credential handoff. About 155 files use the function-scoped app fixtures;
  about 16 (mostly widget, markdown and contract files) already share a module-scoped app;
  about 20 need restart, first-boot or seam environment setups (`app_restartable`, the stub and
  connector seams, the OpenRouter and two-provider apps). The savings from sharing a server
  are in the flow files.
- **Server-side state a shared server could leak.** Four `lru_cache`s (`time_zones.py`,
  `tools/resolver.py` twice, the `index.html` build in `interfaces/web/app.py`). Module globals,
  background tasks, WebSocket connections and MCP runtimes are not yet audited.
- **Recent changes mostly touch shared code.** Mission 38's Flight 1 touched both conftests,
  the schema and `run-tests.sh`. Flight 2 touched `db/schema.py`, `api.py`, `app.py`,
  `index.html`, `components.css` and four control-library files. Flight 3 touched
  `components.css` and `ui/list-pane.js`. Squawk 0479 (three `areas/studio` files) was cleanly
  confined. The Architect estimates about 1 in 4 recent changes are confined to one or two
  lanes, so a strict "shared means full" rule would save little on flight-sized work.
- **Lane selection is manual today.** `scripts/run-tests.sh` maps lanes to file globs or lists
  (`tests/test_run_tests_lanes.py` pins the partition; `shared` is the complement). Nothing maps
  a changed source file to a lane. The CLAUDE.md rule from squawk 0334 (grep for a shared list's
  old counts and labels and run every matching lane) is applied by hand, and the case behind it
  is sortie 10 leg 3 part A: 12 pins in `agents`, `providers` and `settings` that the owning
  lanes did not catch.
- **CI runs the whole browser suite one lane at a time.** Concourse's browser task runs
  `scripts/run-tests.sh --parallel 1` (every lane in sequence, Chromium and WebKit) on every
  push to `main` (`ci/README.md`). GitHub Actions workflows are `workflow_dispatch`-only
  fallbacks.
- **The host has 20 cores and 15 GB of RAM.** Three browser lanes at once is host policy
  (CLAUDE.md "Testing"); budgets are read only from quiet `--parallel 3` runs (squawk 0259).
- **Gate habits live in docs and crew files.** CLAUDE.md "Testing", `.flightops/agent-crews/`
  (which gate a leg or flight closes on) and squawk 0478 (HAT fixes close on owning lanes plus
  unit) all say which tests to run when.

## Success Criteria

- [x] **The standard gate picks its own tests.**
  - Given a change (a branch against `main`, or uncommitted work), the tooling chooses which
    tests run and prints why it chose each lane.
  - Nobody lists lanes by hand.
  - A change to shared code (the control library, shared CSS, shared Python modules, shared
    lists and registries) selects the tests that use what changed, plus a thin smoke set from
    every lane (operator decision, 2026-12-07). Tests that pin a shared list's counts and
    labels count as users of that list, so squawk 0334's manual grep is automated.
  - A change to the test harness itself (fixtures, `scripts/run-tests.sh`, the lane map)
    selects the full suite.
  - A file that no rule maps selects the full suite, so an unmapped file never selects too
    little.
- [x] **Selection is checked against history before it is trusted.**
  - Replayed against recorded cross-lane failures, the selection includes every lane that
    failed at those changes' full gates. The cases are sortie 10 leg 3 part A's 12 pins and
    the cross-lane failures in Mission 36 to 38 flight logs and squawks. The flight that builds
    the selector assembles and records the case list.
  - Replayed against the last 20 to 30 merged PRs, the report gives each PR's selected lanes
    and estimated gate time, the share that would finish in about 10 minutes, and every case
    the finer rule would have missed. The operator approves the rule from that report.
- [ ] **The standard gate finishes in about 10 minutes for ordinary changes.**
  - Measured on at least three squawk-sized or single-area changes and one flight-sized change
    from recent work, on this host as it is (load recorded).
  - Each reading is reported against the 10-minute target. Missing the target on a loaded host
    is reported, not a failure. A single-area miss on a quiet host needs an explanation in the
    debrief.
- [ ] **The full suite is faster.** The full local gate with both engines runs in at most
  **35 minutes** on a quiet host (today about 53), with the cap still at 3 lanes. Concourse's
  full browser run on `main` is measurably shorter than today's.
  - Restated by the operator at Flight 4 planning (2026-12-08), from a provisional 30. The
    quiet reading then was 34.8 min (2,090 s, pool on, both engines).
  - The Chromium-only local `gate-full` (Flight 4) is reported too, but it is not the bar.
  - The measured quantity is the browser half's `PARALLEL_RESULT total` in a quiet
    `make gate-release`, the quantity the 34.8-min reading measured. The unit tier runs before
    it and is reported beside it.
- [x] **No behavior loses its only check without the operator's say.**
  - Every browser test that is merged, moved to another tier or deleted is listed with the
    test that now covers its behavior, or marked as uncovered.
  - Every uncovered deletion is on a list the operator approved before it landed.
- [x] **Cheaper startup keeps tests independent.** Tests that share a server or browser still
  pass when run alone, in their lane and in the full suite. A test cannot see another test's
  data unless it is designed to share it.
- [x] **The gate tiers are written down where crews read them.** CLAUDE.md "Testing" and the
  crew files say which gate closes a leg, a flight, a HAT fix, a squawk, a mission and a
  release, and the automated selection replaces squawk 0334's manual grep rule.
- [ ] **The open test-health squawks are closed.** Squawk 0467 (the `gleepglorp-kinds` fill
  race) and squawk 0470 (the `chats-list` budget) are completed, and every lane budget is set
  from a quiet reading taken after this mission's changes.

## Stakeholders

- **The operator**: waits on gates, and cut one short. Wants about 10 minutes for the standard
  gate and fewer check-ins (Mission 38 debrief).
- **Flight crews (Developer, Reviewer, Flight Director)**: run gates at every leg, flight and
  squawk. Gate length sets how fast the loop turns and how often a loaded host causes false
  timeouts.
- **ATC**: merges PRs on the operator's behalf and relies on a gate result it can trust.
- **CI (Concourse)**: the full suite on `main` is the net that catches what selection misses.

## Constraints

- **The full suite stays the net.** Concourse runs the full browser suite on every push to
  `main`. Locally, the full gate runs before a release and at a mission's end. Selection only
  shortens the gates in between.
- **Selection fails safe where it is unsure.** An unmapped file, a harness change or a rule
  error selects the full suite. For shared code, the finer rule (users of the change plus a
  smoke set) is the operator's choice, with CI on `main` catching what it misses.
- **Test deletions need the operator.** Merging or moving a test that keeps its coverage needs
  no approval. Deleting a test whose behavior nothing else checks waits for an approved list.
- **Host policy holds.** At most 3 browser lanes at once (operator, 2026-12-07: the cap is not
  in scope); the unit tier never runs alongside browser lanes; a local gate never runs
  alongside a CI build; budgets come only from quiet `--parallel 3` runs (squawk 0259).
- **The safety rules stand.** Never ports 8484 or 8485 or the operator's default data directory;
  scratch instances on 8490 or higher with a data directory under `$HOME`; browser tests run
  only through `scripts/run-tests.sh` with `THE_ONE_TEST_NETNS=1` on this host; edits through
  Edit and Write only (the shell-write hook).
- **No snapshot baselines as the regression net** (user-global rule). The selector and
  redundancy work cannot depend on committed golden files.
- **Existing guards stay green or change on purpose.** `tests/test_run_tests_lanes.py` (lane
  partition), `tests/test_nav_helper.py`, `tests/test_ui_control_inventory.py`,
  `tests/test_python_module_size.py` and `tests/test_area_module_size.py` (the 800-line rule
  applies to new tooling too).
- **No product behavior changes.** This mission changes tests, test tooling, CI and docs only.
  It may change `the_one/` only for a test seam needed for cheaper startup (dev-mode-gated,
  like the existing `/api/_test/*` seams).

## Environment Requirements

- This WSL2 host: 20 cores, 15 GB RAM, `THE_ONE_TEST_NETNS=1` for every browser run, Chromium
  and WebKit (`THE_ONE_REQUIRE_WEBKIT=1` for the contracts and `layout` lanes).
- The repo venv (`.venv`, `uv sync --all-extras --frozen`), `scripts/run-tests.sh`, `make gate`.
- Concourse (`ci/the-one.pipeline.yml`, `ci/tasks/browser.yml`) for the CI-side change. The
  pipeline is set with `ci/set-pipeline.sh`.
- git history of `main` for selection backtests.

## Open Questions

- [ ] **What do changes look like?** How many changed files and areas a typical leg, flight and
  squawk touches over the last 20 to 30 PRs. This decides how much selection can save.
  (Flight 1)
- [ ] **Where do changed files map?** Source to lane for Python, JS areas, CSS, the guide, docs
  and test helpers. How fine the shared-code rule is (for example, `ui/<control>.js` to the
  files that use that control, `api.py` by route), and what the smoke set is. Static rules,
  import or usage scans, test coverage data, or a mix. (Flight 1)
- [ ] **What is redundant?** How much of the browser suite repeats itself or checks things that
  need no browser. Flow files come first, because each of their tests pays about 1.5 s of
  startup; the large contract files already share a server and come second. (Flight 2)
- [x] **What can safely share a server?** Superseded at Flight 3 planning: the operator chose
  a warm pool of fresh servers, so no fixture shares a server. Original question: Which
  fixtures can move to module or session scope
  with a per-test reset (database copy, store reset, a new credential and browser context),
  and which tests really need a fresh process (restart, first boot, migration, seam environment
  variables). It needs an audit of server-side state first: the `lru_cache`s, module globals,
  background tasks, WebSocket connections and MCP runtimes. (Flight 3)
- [x] **Which engines does the standard gate run?** Chromium only (operator, Flight 4
  planning, 2026-12-08). The standard gate and the local `gate-full` run Chromium; CI on
  `main`, the release gate and the mission-end gate run Chromium and WebKit. A WebKit-only
  regression now surfaces in CI or at release, not before merge.
- [x] **Should CI change shape?** Measure it, then run lanes in parallel if the worker has room
  (operator, Flight 4 planning). CI's workers share this host, so the host policy applies.
- [x] **Is 30 minutes the right full-gate bar?** No: 35 minutes for the both-engine full gate
  (operator, Flight 4 planning, after a quiet 34.8-min reading). It is set from today's numbers: setup is about
  half of flow-lane time, and Flight 2 shrinks the suite. Flight 3 confirms or revises it with
  the operator.
  - Update, 2026-12-08: Flight 2 did not shrink the suite; merging measured at 2 to 3%. Boot
    is about 62% of flow test time.
  - The operator decided the bar is settled after Flight 3 measures the warm pool's saving,
    at Flight 4's planning.

## Next Mission (operator decision, 2026-12-08)

The operator set a target during Flight 4: **a browser suite of at most 100 tests.** "100
tests should be plenty to make sure the app is working. Time is everything."
- **Sequencing:** finish Mission 39 first. As planned, that included Flight 4's quiet readings
  and its CI leg; the operator later aborted the readings and landed Flight 4 without the CI
  leg.
  A new mission then plans the 100-test suite from that baseline.
- **How:** the tests that leave the browser tier are **deleted from a list the operator
  approves**. They are not converted to a JS unit tier or the API tier, and not consolidated.
- **Goal:** wall time. The count of 100 serves it.
- **Scale at the decision:** 5,468 browser tests (about 3,987 in a Chromium-only run), so
  about 5,370 would go.
- Mission 39's debrief carries this forward as the next mission's input.

## Known Issues

*(none yet)*

## Flights

> **Note:** These are tentative suggestions, not commitments. Flights are planned and created one at a time as work progresses. This list will evolve based on discoveries during implementation.

- [x] Flight 1: **Run what the change touches.** A change-to-tests selector (a finer rule for
  shared code plus a smoke set, the full suite for harness changes and unmapped files, printed
  reasons), backtested against recorded cross-lane misses and the last 20 to 30 PRs. The
  operator approves the rule from the backtest. Gate tiers (standard, full, release) wired into `make` and `scripts/run-tests.sh`,
  and written into CLAUDE.md and the crew files, replacing squawk 0334's manual rule. This
  flight comes first because it is the operator's top priority and its decisions (the path map,
  the tier rules) are independent of how the tests run.
- [x] Flight 2: **Less dead weight.** A redundancy audit of the browser suite, flow files first:
  merge duplicates, move checks that need no browser to the unit or API tier, and bring a deletion
  list of low-value tests to the operator. The flight boundary is that approval: the operator
  sees the list before anything uncovered is removed. Before Flight 3, so it converts fewer
  tests.
  - *Landed 2026-12-08, re-scoped by the operator.*
    - Per-test coverage found that UI tests barely differ in the code they reach (94% of
      flow time came back as candidates).
    - A merge pilot measured 1.37 s saved per removed test, about 2 to 3% of a full run.
      It was reverted.
    - No test was found uncovered, so there was no deletion list.
    - It measured server boot at about 62% of flow test time (about 1.46 s a test), which
      makes Flight 3's per-file server reuse the lever, at about 15 min of wall time.
    - It ships per-test recording, the shortlister, a durable baseline and
      `--durations-from`. See the flight log.
- ~~Flight 3: **Cheaper startup and a rebalanced suite.** Shared servers and browsers with
  per-test isolation where it is safe, splitting or rebalancing the longest lanes, CI's
  browser job, the 0467 flake, and quiet re-budgets of every lane (0470 included). Its own
  flight because fixture scope changes carry isolation risk across the whole suite, and its
  closing quiet gate measures the full-suite criterion.~~ Split by the operator at Flight 3
  planning (2026-12-08):
- [x] Flight 3: **Cheaper startup.** A warm server pool: each lane starts the next test's server
  in the background, so startup leaves the critical path while every test keeps its own fresh
  process.
  - The operator chose this over shared servers with a reset, which needed a server-state
    audit, and over lazy imports, which change the product.
  - The flight also fixes squawk 0467 and retires Flight 2's shortlister.
  - **Landed 2026-12-08.** The full pool-on run took 2,074 s against Flight 1's 2,879 s
    (-28%), at load 0.79, so it is reference-grade. 2,155 servers were taken, with 0
    fallbacks. `contracts-controls` (582 s) is now the longest lane, an input to Flight 4.
- [x] ~~Flight 4: **A rebalanced suite.**~~ Re-framed at planning (2026-12-08) as **Leaner
  full runs** (`flights/04-leaner-full-runs/`). **Landed 2026-12-08 (operator):**
  - done: engine tiers (WebKit at CI and release; `gate-full` keeps both under DD10 while CI
    is down), the one-document harness, and squawk 0482;
  - not done: the closing readings (aborted by the operator) and the CI leg (Concourse is
    down). Both carry to the mission debrief, with lane budgets and squawk 0470.

  The plan as written at planning:
  - the rebalance is retired, because the lanes already pack at 98% (Flight 3 debrief, and a
    quiet reading at planning);
  - WebKit moves to CI, the release gate and the mission-end gate (operator);
  - the contract harness loads as one document;
  - CI's browser job is measured, then parallelized;
  - squawk 0482 is fixed;
  - quiet re-budgets of every lane (squawk 0470 included);
  - the closing quiet readings measure the full-suite criterion against the restated 35-min
    bar.
