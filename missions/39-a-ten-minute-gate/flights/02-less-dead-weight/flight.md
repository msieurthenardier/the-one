# Flight: Less Dead Weight

**Status**: completed
**Mission**: [A Ten-Minute Gate](../../mission.md)

## Contributing to Criteria
- [ ] **No behavior loses its only check without the operator's say.** Every browser test that
  is merged, moved to another tier or deleted is listed with the test that now covers its
  behavior, or marked uncovered. Every uncovered deletion is on a list the operator approved
  before it landed.
- [ ] **The full suite is faster.** This flight shrinks the flow lanes; Flight 3 owns the
  30-minute bar and its quiet measurement.
- [ ] **The standard gate finishes in about 10 minutes for ordinary changes.** Fewer flow tests
  shorten every selection that includes them; this flight reports the effect on Flight 1's
  backtest.

---

## Pre-Flight

### Objective

Find and remove the dead weight in the browser suite's flow files, without losing any behavior
check. The suite has 159 flow files with 2,109 tests. In Flight 1's closing gate they took
5,798 s of 7,881 s of summed browser test time (74%), about 2.7 s per test.

The flight:
- records which server and JS code each flow **test** runs (Flight 1's map is per file);
- shortlists tests whose usage another test already covers;
- has a crew read the assertions to confirm each case;
- lands the merges, the tier moves and the covered deletions;
- brings the operator a list of uncovered low-value tests at a mid-flight checkpoint, and
  removes only what the operator approves.

It ends with a ledger of every test touched, a backtest that still has no miss, and the browser
time saved, by category, from a quiet full gate.

### Open Questions

- [x] How does the audit find duplicates? → DD1, DD2 (per-test usage plus assertion review;
  operator, 2026-12-08)
- [x] Where does the deletion approval sit? → DD5 (mid-flight checkpoint leg; operator,
  2026-12-08)
- [x] Where do browserless checks go? → DD4 (Python unit/API tier only; operator, 2026-12-08)
- [x] Is there a time target? → DD7 (measure, no fixed bar; operator, 2026-12-08)
- [ ] How much of the flow suite is truly redundant? The shortlist (Leg 1) answers it; this
  flight does not guess.

### Design Decisions

**DD1: Per-test usage recording, a separate mode of Flight 1's recorder** (operator,
2026-12-08)
- `python -m scripts.test_map record --per-test` (a `make test-map-per-test` target) records
  the flow lanes with each **test's** server and JS usage keyed by node id. It writes a separate
  store, `per-test.json.gz`, beside `map.json.gz` under the git common dir. It never replaces or
  edits the selector's map, and it is never committed (user-global rule).
- What is recorded per test:
  - **Server Python**, from servers spawned by a function-scoped fixture.
    - Today `wrap_server` keys the data file by `file_key()`. In per-test mode it keys by the
      `PYTEST_CURRENT_TEST` node id at spawn time, with the phase suffix removed
      (`"<nodeid> (setup)"`, split with `rsplit(" (", 1)`).
    - Restarts during `(call)` key the same way (`conftest.py:594-596`).
  - **Browser JS**, per test, not per page.
    - In per-test mode the recorder calls `_take` on every live page at each test boundary
      (logstart and logfinish), keyed to the test that just ran.
    - `takePreciseCoverage` resets the counters, and `build.py` keeps `count > 0` only, so a
      page that lives across tests is split exactly. An example is the module-scoped `sm_page`
      in `test_flow_chat_session_state.py:45`.
  - **The pytest process** stays per file. Test-side helpers are not the behavior under audit.
- **Detecting a module-scoped spawn.** `wrap_server` cannot see a fixture's scope (design
  review). So:
  - a `pytest_fixture_setup` hookwrapper in the browser conftest sets
    `recording.current_scope = fixturedef.scope` while a fixture is set up;
  - `wrap_server` keys by file and writes a `shared-server` mark when that scope is not
    `function`;
  - the recorder writes each test's `item.fixturenames` at logstart, so the shortlister knows
    which tests a shared server served.

  Those tests are compared by JS usage only, and the shortlist says so. A check found 153 of
  159 flow files on function-scoped app fixtures. The module-scoped ones live in test files:
  `test_flow_provider_models_patch.py:33`, `test_flow_provider_ollama_pull.py:29`,
  `test_markdown.py`.
- **WebKit pages record no JS** (`_instrument` writes a mark only, `_test_map_recording.py:249-251`).
  A WebKit variant's usage is its Chromium twin's server usage plus "no JS recorded". DD2
  excludes engine variants accordingly.
- **The raw dir and flakes.** The per-test raw dir has its own tree and a header, so the
  per-file `build` refuses it. A per-test run that ends rc≠0 (squawk 0467 sits in the flow
  lanes) keeps its raw dir: the store is built from it, and the failed tests are listed and
  excluded from candidates and covers.
- Scope: every file whose tests use the function-scoped app fixtures. That is the 159
  `test_flow_*` files, plus `shared`-lane files such as `test_studio_*`, `test_mcp_*` and
  `test_agents_*`. The contract files already share a server; they are out of scope for this
  flight's recording (see DD8).
- Rationale: flow tests each spawn their own server, so per-test server coverage comes almost
  free (one data file per spawn). The evidence then reads "test X's usage is inside test Y's",
  not "these two files overlap".
- Trade-off:
  - one recording run of the flow lanes, about 40 to 60 minutes;
  - a second store format to maintain;
  - coverage overlap is a shortlist, not proof. DD2's assertion review decides.

**DD2: Candidates come from usage; decisions come from reading the assertions**
- The shortlister (`python -m scripts.test_map redundancy`) works on **distinctive** usage.
  - Server Python is compared **per line**, which separates "same handler, different input"
    by branch. JS is compared per function.
  - It drops lines and functions that at least 90% of the recorded tests ran (the startup and
    request-path floor). The floor is computed separately for each kind, over the tests that
    have usage of that kind.
- Candidate kinds:
  - A **contained** candidate's distinctive usage is a subset of another single test's.
  - A **union** candidate's usage is covered by up to three other tests, from any lane.
    Coverage kept is coverage kept. The set is found by greedy set cover, not by trying every
    combination.
  - A **browserless** candidate's recorded JS usage is empty or startup-only. It is a hint that
    the test checks only server behavior through the browser.
  - Each candidate names its covering tests and the usage they share.
- **Units and exclusions** (design review):
  - A parametrized test is one unit: its usage is the union over its parameters, keyed by the
    base node id. Siblings are never each other's covers.
  - **Engine variants** (`[chromium]`/`[webkit]`, via `engine_page`/`engine_browser`) are never
    candidates on their own, and never covers. A test parametrized over engines can only be
    covered by a test that runs on the same engines. Otherwise it is `keep`, which protects the
    WebKit-only checks in `layout` and the contracts lanes.
  - Tests with an `incomplete` mark, tests that failed in the per-test run, and `shared-server`
    tests (for server usage) are excluded from candidates and covers.
- A crew reads each candidate's assertions against its covering tests and classifies it:

  | Class | Meaning | Approval |
  |---|---|---|
  | `keep` | It checks something the covering tests do not | none |
  | `merge` | Its unique assertions move into a covering test (or tests are parametrized), and the test is removed | none: coverage kept |
  | `move` | It becomes a unit-tier test (DD4), and the browser test is removed | none: coverage kept |
  | `delete-covered` | Every assertion is already made by a named covering test | none: coverage kept |
  | `delete-uncovered` | It checks something no other test checks, but the crew judges it low value | **operator** (DD5) |

- "Coverage kept" means the ledger (DD3) names the test, and the line or assertion, that now
  checks the behavior. A class that cannot name it is `keep` or `delete-uncovered`, never
  `delete-covered`.
- Rationale: the mission criterion is about behavior checks, not code coverage. Two tests can
  run the same code and assert different things.

**DD3: A committed ledger records every test touched**
- `missions/39-a-ten-minute-gate/flights/02-less-dead-weight/ledger.md`, one row per test
  removed or changed: node id, class, the covering test or new unit test (node id and the
  assertion), lane, and the test's time in the baseline (DD7).
- The ledger is the evidence for the mission criterion. The flight debrief and the mission
  debrief read it.
- It is reviewed: the flight Reviewer checks a sample of `delete-covered` and `merge` rows
  against the code. It checks every `move` row's new test exists and asserts the named
  behavior.

**DD4: Browserless checks move to the Python unit tier** (operator, 2026-12-08)
- A check that needs no browser becomes a unit-tier test using the existing API-client
  pattern. Examples: an HTTP response, a stored row, a server-side validation.
  - The pattern is `tests/_api_app.py::shared_app()` (:30), the bare router. It has no auth
    or origin middleware, no lifespan and no `index.html`.
  - The database comes from patching `get_connection` with
    `tests/_schema_template.py::connect_template_db`, as existing API tests do.
- A check that depends on the middleware (the credential gate, the origin allowlist), the
  lifespan, a WebSocket or a background task has two options:
  - use a full-app client of the kind `tests/test_api_app_guard.py` already allows;
  - or stay in the browser.
- Checks of browser JS logic stay in the browser. The project has no JS unit runner, and this
  flight does not add one.
- A moved test is green in the unit tier before its browser test is removed. It stays
  parallel-safe under xdist.

**DD5: The uncovered-deletion list is a mid-flight operator checkpoint** (operator,
2026-12-08)
- Leg 2 lands only coverage-kept changes (`merge`, `move`, `delete-covered`).
- Leg 3 is the checkpoint. The Flight Director presents the `delete-uncovered` list to the
  operator:
  - each test's node id and what it checks, in one line;
  - its baseline time;
  - why the crew judged it low value.

  The operator approves rows, rejects rows, or turns a row into `keep`. Nothing on the list is
  removed before that.
- Leg 4 removes only the approved rows.
- The approval itself is recorded in the flight log and in the ledger: who approved and when.
  ATC may relay the operator's decision.

**DD6: The map and the backtest stay true to the suite** (Flight 1 debrief, Recommendation 1)
- **Before measuring:** the selector's map is rebuilt on `main` after Flight 1's merge
  (`45270558`; the Flight Director started it 2026-12-08). Then
  `python -m scripts.test_map backtest` is re-run on it and must still have no miss. Leg 1
  records the result.
- **When a test file a backtest case names is merged or deleted:** the case's `failing[]`
  entry is re-pointed by setting `now: null` and `into: <absorbing file>`. That is the
  `_about` convention; `backtest.py:86` reads `now` first, so setting `into` alone does
  nothing. If no file absorbs it, the reason goes in the case's note.
  - The backtest reports a missing file as "test gone" and does not count it as a miss
    (`scripts/test_map/backtest.py:84-92`). So a silent drop would pass, and the flight checks
    every case by hand.
- **When tests are removed inside a surviving file that a case names:** the backtest is per
  file, so the case still hits while its original failing test may be gone. The ledger flags
  every removed test in such a file, and the crew confirms its behavior is still checked.
- **At the flight's end:** the backtest is re-run on the rebuilt map (a missing file is
  dropped from selections harmlessly). It must have no miss among cases that still have a
  target. The ledger lists every case re-pointed.
- The map is rebuilt again after this flight merges, per the map-upkeep rule. That is noted in
  the debrief, not done in the flight.

**DD7: Time saved is measured, with no fixed bar** (operator, 2026-12-08)
- **Baseline:** Flight 1's closing `make gate-full` per-test junit, run 2026-12-08 at load
  0.65 (`PARALLEL_RESULT rc=1 total=2879s`). It is saved in the session scratchpad
  (`baseline-f1-gatefull/`). The junit `time` is the default total, including setup.
  - Leg 1 makes it durable: a per-test table (node id, lane, seconds) goes into the
    git-common-dir store (`the-one-test-map/baseline-f1.json`), and per-lane and per-class
    sums go into the flight log.
  - Legs 2 and 4 read the per-test times for the ledger.
- **After:** the flight's closing `make gate-full` on a quiet host (1-minute load below
  about 1.0; squawk 0259). It is FULL anyway: the flight changes `tests/browser/` and possibly
  `scripts/run-tests.sh` lane globs.
- **Reported** (the per-test sums are primary):
  - the summed test time removed, by class (`merge`, `move`, `delete-covered`,
    `delete-uncovered`), from the baseline per-test times;
  - the **net** saving: the time removed, minus the growth of the covering tests that
    absorbed merges, minus the unit tier's added time;
  - lane walls and the `PARALLEL_RESULT` total, before and after, as reference only.
    Run-to-run spread is about 6% (2,879 to 3,059 s);
  - Flight 1's backtest replay (b) summary, before and after: the share at most 10 min, and
    the median.
    - Both sides are computed on a copy of the map whose per-file durations come from the
      matching gate's junit (baseline and closing).
    - The stored map's durations would not show tests removed inside a surviving file. So
      this needs a small `--durations-from <junit dir>` option on the backtest, or a script.
- Rationale: Flight 3 owns the 30-minute bar, and half of flow-test time is startup, which
  Flight 3 attacks.

**DD8: Scope is the flow files; the contract files only for clear cases**
- The audit covers the 159 `test_flow_*` files and the other files using the function-scoped
  app fixtures (DD1's scope).
- Out of scope, except a case the crew stumbles on that is plainly a browserless check:
  - the `test_ui_*` contract and widget files (2,756 tests, 1,037 s summed);
  - `test_markdown.py` (212 tests, counted in "other").

  They average about 0.4 s a test on a shared server; their weight is not startup.
- Smoke-marked tests are `keep` by rule. `tests/test_smoke_set.py` needs at least one per lane.

**DD9: Guards and lane partition stay green on purpose**
- A removed file leaves its lane through the glob. An explicit-list lane in
  `scripts/run-tests.sh` is edited, so the selector's lane-definition rule (Flight 1) selects
  the moved files rather than FULL.
- These are kept in step:
  - `tests/test_run_tests_lanes.py` (the partition);
  - `tests/test_nav_helper.py`;
  - `tests/test_ui_control_inventory.py`;
  - `docs/ui-testid-registry.md`, with its guard `tests/test_ui_guards.py`, which syncs the
    registry with the JS sources.

  A testid's last browser user may be removed; the registry still lists the testid, because
  the product still renders it.
- **Every per-leg standard gate is FULL.** Leg 1 edits `tests/browser/_test_map_recording.py`
  and the browser conftest, which are harness (`scripts/test_map/rules.py` HARNESS). The work
  stays uncommitted until the flight ends, so each leg's `make gate` is about 50 minutes.
  - Legs budget for that. During iteration a crew runs the owning lanes, and it runs
    `make gate` once at the leg's end.
- `make test-map-per-test` is a new command, so `make help` and CLAUDE.md's Commands list
  gain one line.
- The 800-line rule covers the new tooling, the recorder changes and the merged test files.
- A merged file that grows past a ceiling is split, or its ceiling is raised with a reason.

**DD10: No product changes**
- The flight changes tests, test tooling and docs only (mission constraint). A merge that
  would need a product seam stops and is reported.

### Citation Audit

Verified against the working tree at `45270558`:

| Citation | Status |
|---|---|
| `tests/browser/_test_map_recording.py::file_key` — keys by the test file of `PYTEST_CURRENT_TEST` (:74-83) | verified |
| `tests/browser/_test_map_recording.py::wrap_server` — writes `server-<unique>.cov` under `py/<file_key()>` at spawn time (:122-143) | verified |
| `tests/browser/_test_map_recording.py::on_test_start` — pytest-process coverage restarts per test file (:168-188) | verified |
| `tests/browser/_test_map_recording.py::_PageState` — carries a `key` per page (:203-212) | verified |
| `tests/browser/conftest.py::app_clean` (:340) is function-scoped; `app_with_provider` (:548) and `app_with_agent` (:555) build on it. `conftest.py:380`/`:394` are the module-scoped `playwright_instance` and `browser` (corrected at design review); module-scoped app fixtures live in test files (`test_flow_provider_models_patch.py:33`, `test_flow_provider_ollama_pull.py:29`, `test_markdown.py`) | verified |
| `tests/browser/_test_map_recording.py::_instrument` — WebKit pages get a mark only, no JS coverage (:249-251) | verified (design review) |
| `test_flow_chat_session_state.py:45` — a module-scoped page (`sm_page`) | verified (design review) |
| `scripts/test_map/backtest.py` — a failing file absent from the universe reports "test gone" and is not a miss; `target = now or into` (:84-92) | verified |
| `tests/_api_app.py::shared_app` (:30) — the bare router, with no middleware or lifespan | verified (design review) |
| `scripts/test_map/__main__.py` — a failed `record` leaves the stored map unchanged (:76-78) | verified (design review) |
| `scripts/test_map/backtest_cases.json` — a dict with `_about` and `cases` | verified |
| Map store at `$(git rev-parse --git-common-dir)/the-one-test-map/map.json.gz`, per test file (`tests` list of 252) | verified |
| Flight 1 closing gate per-test junit: 5,468 tests; flow 2,109 tests, 5,798 s; `test_ui_*` 2,756 tests, 1,037 s; other 603 tests, 1,046 s | verified (scratchpad copy) |

### Prerequisites

- [ ] The selector's map rebuilt on `main` at `45270558` (`make test-map`, started 2026-12-08
  by the Flight Director), and the backtest re-run on it with no miss.
  - Leg 1 re-checks this at implementation: `python -m scripts.test_map show` must report
    commit `45270558`. A failed run leaves the old map at `73ee740a`.
  - Leg 1 also confirms the scratchpad baseline is still present before copying it.
- [x] The Flight 1 closing gate's per-test junit saved as the baseline (scratchpad,
  `baseline-f1-gatefull/`, 26 files).
- [ ] A quiet host (1-minute load below about 1.0) for the per-test recording and the closing
  gate. If one never comes, record the load and treat timings as reference-grade.

### Pre-Flight Checklist
- [x] All open questions resolved (except the one the audit itself answers)
- [x] Design decisions documented
- [x] Citation Audit complete
- [ ] Prerequisites verified
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach

> **Pivot after Leg 1 (2026-12-08, operator decision; see the flight log Decisions).**
>
> - Leg 1 found that coverage barely discriminates: 2,041 of 2,125 units are candidates.
> - Leg 2 now works **per file**, limited to the same-file cut: `contained` or `union`
>   units whose covers are all in the same file. That is 538 units, 1,565 s summed, 103
>   files.
> - Its main lever is **merging** tests that share setup into fewer tests that keep every
>   assertion, so each file pays fewer server and browser boots. `delete-covered` is kept for
>   exact duplicates only.
> - Leg 2 runs as three lane-group legs (2a chats and GleepGlorp, 2b studio, 2c settings and
>   the rest). The deletion checkpoint and the closing leg follow them.
> - The text below is the original plan, kept as written. The leg list at the end is the
>   live one.

1. **Leg 1 (`per-test-usage`):**
   - confirm the rebuilt map and the backtest re-run;
   - write the baseline into the flight log;
   - add the per-test recording mode and the redundancy shortlister, with unit tests;
   - record the flow lanes per test;
   - write the shortlist report: candidates by class, covering tests and shared usage, and
     per-lane counts.
2. **Leg 2 (`consolidate`):** the crew works through the shortlist lane by lane. It reads each
   candidate and its covering tests and classifies it (DD2).
   - It lands `merge`, `move` and `delete-covered`, with the ledger, the lane and guard
     updates, and the backtest-case re-pointing.
   - It runs the standard gate on the change; it is FULL, per DD9.
   - It drafts the `delete-uncovered` list with one-line reasons.
   - **Split trigger.** If the shortlist has over 60 non-`keep`-by-rule candidates, or spans
     over 25 files, Leg 2 splits at its design into lane groups, each its own leg with its own
     Reviewer sample of the ledger:
     - (a) the chat lanes;
     - (b) studio, agents and library;
     - (c) settings, providers, MCP and the rest.
3. **Leg 3 (`deletion-approval`):** the checkpoint. The operator approves or rejects each row
   of the list. No crew.
4. **Leg 4 (`approved-deletions`):**
   - remove the approved tests, and update the ledger and the backtest cases;
   - re-run the backtest;
   - run the closing quiet `make gate-full`;
   - report the time saved (DD7);
   - update the docs: `the_one/agents.md` gains the per-test mode and the shortlister, and the
     ledger's location.

### Checkpoints
- [ ] The map is rebuilt on `main`, the backtest re-run has no miss, and the baseline is in
  the flight log (Leg 1)
- [ ] The per-test store is recorded, and the shortlist report exists (Leg 1)
- [ ] Coverage-kept changes land with the ledger, and the standard gate passes (Leg 2)
- [ ] The operator approves the `delete-uncovered` list (Leg 3)
- [ ] Approved deletions land, the backtest has no miss, and the quiet `gate-full` timings and
  time saved are in the flight log (Leg 4)

### Adaptation Criteria

**Divert if**:
- Per-test recording cannot attribute server usage per test for most flow files: for example,
  most turn out to share a server. Then fall back to file-level evidence plus review, and
  re-ask the operator.
- The shortlist finds under about 5% of flow test time in candidates of any class. Then report
  that the flow suite is not redundant and that Flight 3's startup work is the lever, and land
  only what was found.
- A merge or move cannot keep a behavior check without a product seam (DD10).

**Acceptable variations**:
- The 90% floor threshold and the union size of three, tuned on the shortlist's results.
- Splitting Leg 2 by lane groups.
- Recording all lanes per test, not only the flow lanes, if the cost is close.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `per-test-usage` - The map-rebuild and backtest check, the baseline in the log, the
  per-test recording mode, the redundancy shortlister and the shortlist report.
- ~~`consolidate`~~: split after Leg 1 (pivot above). After Leg 2a's design review, the
  merge lever is first proved on a pilot:
  - [x] `merge-pilot` - three uniform files. It measures the boot share and the saving per
    removed boot, and projects it to the whole cut. **Operator checkpoint after it:**
    continue, stop, or move the effort to per-file server reuse.
  - **Operator, after the pilot (2026-12-08): land Flight 2 and go to Flight 3. The legs
    below and `deletion-approval` are cancelled, and the pilot's merges are reverted (the
    ledger stays).** Kept as planned, for the record:
  - [ ] `consolidate-chats` - same-file merges in the chats and GleepGlorp lanes (105 units,
    313 s, 34 files).
  - [ ] `consolidate-studio` - agents, agent-tabs, agent-routines, library, connectors,
    knowledge, routing (212 units, 679 s, 36 files).
  - [ ] `consolidate-settings` - settings, settings-tools, providers, mcp, mcp-connection,
    layout, shared (221 units, 576 s, 33 files).
- [ ] `deletion-approval` - **Operator checkpoint.** The operator approves or rejects each
  `delete-uncovered` row.
- [ ] `approved-deletions` - Remove the approved tests, re-run the backtest, run the closing
  quiet `gate-full`, report the time saved, and update the docs.

---

## Post-Flight

### Completion Checklist
- [ ] All legs completed
- [ ] Code merged
- [ ] Tests passing: the standard gate per leg; the closing `make gate-full`
- [ ] The ledger is complete. Every removed or changed test has a row with its cover, or the
  operator's approval.
- [ ] Documentation updated (`the_one/agents.md`; CLAUDE.md only if a command is added)

### Verification
- The ledger, checked by the Reviewer: a sample of `merge` and `delete-covered` rows, and every
  `move` row.
- The backtest has no miss after the case re-pointing.
- The closing quiet `make gate-full` passes (known flake: squawk 0467). The time-saved report
  is in the flight log.
- `tests/test_run_tests_lanes.py`, `tests/test_smoke_set.py` and the module-size guards pass.
