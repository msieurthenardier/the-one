# Flight Debrief: Less Dead Weight

**Date**: 2026-12-08
**Flight**: [Less Dead Weight](flight.md)
**Status**: completed
**Duration**: 2026-12-08 (a single day)
**Legs Completed**: 2 of 2 run (`per-test-usage`, `merge-pilot`). The 5 other planned legs
were cancelled by the operator after the pilot:
- three `consolidate-*` legs;
- `deletion-approval`;
- `approved-deletions`.

**Plugin version**: 1.2.5

## Outcome Assessment

### Objectives Achieved

The flight's objective was to remove dead weight from the browser suite's flow files without
losing a behavior check. It answered the question, and the answer is "not this way".
- **Coverage cannot find redundant UI tests.** Per-test recording of 2,532 tests in 186
  files put 2,041 of 2,125 test units (93.7% of in-scope time) into a candidate class. Only
  84 were `keep`. UI tests differ in their inputs and assertions, not in the code they reach.
- **Merging same-file tests saves little.**
  - A three-file pilot merged 41 tests into 7. Every check was kept byte-for-byte, as subtest
    blocks.
  - It saved 1.37 s per removed test: 229.6 s became 183.25 s, and 94 tests became 60.
  - Projected to the whole same-file cut (538 units, 1,565 s), that is about 130 to 270 s
    summed, about 45 to 90 s of `--parallel 3` wall, or 2 to 3% of a full run.
  - On the operator's decision, the merges were reverted, and the ledger keeps the record.
- **Server boot is the dead weight.**
  - Boot is about 1.46 s per test (1.28 s to ready, plus 0.18 s of teardown), about 62% of a
    flow test's time.
  - About 2,100 flow tests pay it.
  - One server per file, with a reset of about 0.1 s per test, is projected to remove about
    2,800 s summed, or about 15 min of wall time. This is Flight 3's lever.
- **Nothing was deleted.** No test was judged uncovered, so the operator's deletion checkpoint
  had no list to approve.

Delivered and kept:
- per-test recording (`make test-map-per-test`), which is inert unless
  `THE_ONE_TEST_MAP_GRAIN=test`;
- the redundancy shortlister (`python -m scripts.test_map redundancy`);
- the durable per-test baseline (`baseline-f1.json`);
- the backtest's in-memory `--durations-from` option;
- the docs in CLAUDE.md and `the_one/agents.md`.

Flight 1 Recommendation 1 was carried out. The map was rebuilt on `main` (exit 0). The
backtest has no replay (a) miss and no "test gone" case. Because nothing was deleted, no
backtest case needed pruning.

### Mission Criteria Advanced

- **"No behavior loses its only check without the operator's say":** held. Nothing was
  merged into the committed tree, moved or deleted. The ledger
  (`ledger.md`) records the pilot's 94 rows: 41 `merge` (reverted) and 53 `keep`.
- **"The full suite is faster" (at most 30 min):** not advanced directly. The flight measured
  what will advance it: boot is about 62% of flow test time.
  - Per-file server reuse projects to about 15 min off Flight 1's 50 min 40 s gate, which
    lands near 35 min.
  - The 30-minute bar likely also needs Flight 3's lane rebalance. It stays provisional, as
    the mission says.
- **"The standard gate finishes in about 10 minutes":** not advanced. Startup cost is also
  the floor of the selected runs (Flight 1 Recommendation 2), so Flight 3's reuse is the lever
  for this criterion too.
- **"Cheaper startup keeps tests independent":** not in scope. The pilot's reset recipe and
  its 0.1 s cost are inputs for Flight 3.

## What Went Well

- **The operator checkpoints did their job.**
  - The flight stopped twice for a decision on real data: after the shortlist, and after the
    pilot.
  - Each time, the operator could change course cheaply.
  - The pilot was the right shape for an uncertain payoff: three files, measured before and
    after, with a projection, before any bulk work.
- **The design reviews caught real defects before code.**
  - The flight review: engine variants flooding the shortlist, and no module-scope detection.
  - Leg 1, cycle 1: four high findings:
    - an in-scope set that was too narrow (`app_with_data_dir` in 35 files);
    - node-id keys over 255 bytes;
    - store blow-up;
    - vacuous containment.
  - Leg 1, cycle 2: `PYTEST_CURRENT_TEST` is unset at `logfinish`.
  - The Leg 2a review: the payoff was about 2%, which re-scoped the leg to a pilot.
- **The per-test tooling is careful work.**
  - It is inert by default, proven by a real pytest run and by an un-recorded WebKit lane
    (730 passed).
  - The conftest change is one line, and the hooks live in a `PerTestPlugin`.
  - The store is 0.76 MB against a 30 MB target, and the shortlister peaked at 106 MB of
    memory against a 4 GB target.
  - The recorder smoke check matched 2,532 recorded tests to 2,532 collected.
  - New tests caught two bugs:
    - mark kinds were read from file names;
    - `rpartition("::")` broke on a parameter containing `::`.
- **The pilot's merge mechanism kept checks exact.**
  - Original bodies became `_check_x` helpers, and an `ast.dump` check matched 41 of 41 against
    `HEAD`.
  - Falsification showed that a failing block did not stop the later blocks, in two files.
- **Flight 1's selector map rebuilt cleanly** on `main` (54 min, every lane green), which shows
  the recording is repeatable.

## What Could Be Improved

### Process

- **The flight's core premise was not tested before tooling was built for it.** Two cheap
  probes would have changed the plan at design time:
  - per-test recording of one file (about 10 min) would have shown that coverage cannot
    discriminate;
  - a standalone boot probe (minutes) would have sized the merge payoff.

  Instead, about 1,400 lines of tooling, about 960 lines of tests and a 45-minute recording
  were built first. The mission text already said that each flow test pays about 1.5 s of
  startup and that setup is about half of flow-lane time. Read with the boot share, that
  favored reuse over merging. See Methodology Observation 1.
- **The Flight Director quoted a wrong figure at an operator decision.**
  - The question for the "Same-file merges" choice said that per-test server and browser boot
    was "about 3.2 s per test". That was the mean test time.
  - The Leg 2a design review caught it, not the Flight Director. The operator was told the
    correction, and the pilot replaced the estimate with a measurement.
  - The decision was not harmed in the end, but the operator chose on an inflated number.
- **The flight's boundary gate never fired.** DD5's deletion checkpoint assumed the audit
  would find uncovered tests. Nothing was judged uncovered, so a leg planned as the flight's
  boundary had nothing to do.

### Technical

- **The shortlister has no consumer.**
  - `redundancy.py` (451 lines) and its 23 tests answered one question, and the answer was
    negative.
  - It costs upkeep whenever the recorder changes, and a one-hour recording makes drift
    expensive to find.
  - `per_test.py`, its builder and the baseline are reusable by Flight 3: phase timing for
    setup share, and server-line usage per test to detect state leaks between tests that share
    a server.
  - Whether to keep or retire the shortlister is a scope call (Recommendation 3).
- **Untested corners of the shortlister:**
  - the `near` thresholds (2% and 20 ids);
  - the choice of greedy cover;
  - the killed-shared-server mark;
  - the over-2% smoke-gap failure.

  Only four rules were falsified.
- **pytest 9 subtests double-count in junit.**
  - A merged test's `<testcase time>` is its own phases plus the sum of its subtest durations,
    about 4.5 s too high in the pilot.
  - Subtest names appear only in the console (`SUBFAILED[...]`).
  - The pilot was reverted, so no subtest test is in the tree today. But
    `--durations-from`, the gate estimate and any future baseline would overstate a test that
    uses subtests.
- **The shortlist JSON in the store** (`.git/the-one-test-map/shortlist-f2.json`) is a
  snapshot. It goes stale as tests change.

### Documentation

- `the_one/agents.md` has the per-test mode. It lacks the measured facts Flight 3 will need:
  - 1.46 s of boot;
  - a 62% boot share;
  - "coverage cannot discriminate UI tests";
  - the subtests junit double-count.
- `mission.md` still says Flight 2 "converts fewer tests" for Flight 3, and that "Flight 2
  shrinks the suite" (the open question about the 30-minute bar). Its Flight 2 entry is now
  annotated, but those two lines are stale. The mission debrief or Flight 3's planning
  revises them.

## Deviations and Lessons Learned

| Deviation | Why | Lesson |
|---|---|---|
| The map reports `3daba587`, not `45270558` | The recorder stamps HEAD at build, and the plan was committed mid-run (missions only) | Don't commit during a recording; or accept a docs-only delta with a check, as done here |
| Leg 1 had conftest hooks rewritten as a `PerTestPlugin` | To keep conftest at 782 lines and inert by default | A plugin registered from `configure()` is the better seam for opt-in harness modes |
| Leg 2 went from bulk `consolidate` to a 3-file `merge-pilot` | The design review sized the payoff at about 2% | Measure the lever before scheduling bulk work |
| The pilot's merges were reverted | Flight 3's server reuse would make them redundant, and they add complexity | A kept ledger preserves the evidence without the code |
| Five legs were cancelled, and the closing gate was waived | Operator decisions after the pilot | The flight log and `flight.md` recorded both; the plan's text was kept as written |

## Key Learnings

1. **Line and function coverage cannot find redundant browser tests.** Redundancy in UI tests
   lives in assertions and inputs. A future audit needs assertion-level evidence (for example
   mutation testing), not code reach.
2. **Boot is the browser suite's dead weight.** About 1.46 s, about 62% of a flow test, paid by
   about 2,100 tests. The browser is already shared per module, and context plus handoff is
   about 0.1 to 0.3 s.
3. **A per-block reset is cheap.** A fresh `credentialed_context`, plus deleting agents, MCP
   sources and providers through the API, costs about 0.1 s.
4. **Merging is safe but small.** A byte-identical `_check_x` helper plus `ast.dump` check is a
   sound way to merge tests if it is ever needed.
5. **A measured pilot is the right vehicle** when a lever's payoff is uncertain.

## Test Metrics

Source: this flight's own runs, from the flight log. **These are reference-grade, not a
fresh gate.** The operator waived the closing gate, and ATC directed that no full-suite run
be made for the debrief. The tree is commit `fba43fb6`.

- **Unit tier:**
  - 13,211 passed and 15 skipped, at Leg 1 and at the Flight Review;
  - 13,212 passed and 15 skipped after the review fix.
  - Against Flight 1's debrief run (13,151 passed, 15 skipped), that is +61, all from this
    flight's new tests:
    - 35 in `test_test_map_per_test.py`;
    - 24 in `test_test_map_redundancy.py`;
    - 2 in `test_test_map_backtest.py`.
  - The skip count is unchanged at the expected 15 under netns.
- **ruff:** check and format are clean.
- **Browser, recorded run** (`make test-map-per-test`, at load 0.66):
  - 186 files, 2,532 tests;
  - wall time 2,704 s;
  - 1 failure: `test_store_library.py::test_invalidate_mid_flight_then_get_issues_a_second_request[mcp-sources]`
    (`assert len(held) == 1`). It passed alone, 25 of 25.

  This is a recording run, with coverage instrumentation, so its timings are not comparable
  with a gate.
- **Browser, un-recorded:** `contracts-overlay` with WebKit required: 730 passed and
  1 skipped.
- **Browser, the pilot files:**
  - before: 94 passed, 229.6 s summed, at load 0.2;
  - merged: 60 passed (41 subtests), 183.25 s;
  - after the revert: 94 passed, 232 s.
- **The selector's map rebuild** on `main`: exit 0 after 54 min 9 s, every lane green, 252
  test files, at load 6 to 8. It is a recording, not a gate.
- **Backtest replay (b)** (30 changes):
  - at most 10 min for 40%, median 39.4 min, p90 53.0 min, FULL 23%;
  - with `--durations-from` the Flight 1 baseline junit: median 40.6 min.
  - Against Flight 1's final numbers (37% at most 10 min, median 46.0): the rebuilt map's
    durations are recording-inflated and differ by run. Read this as variation, not a change.
- **No full browser gate ran in this flight.** Flight 1's closing `gate-full` (2,879 s, load
  0.65, 50 min 40 s for the whole gate) is still the latest full measurement.
- **Flakes:**
  - squawk 0467 did not recur, but no parallel gate ran, so this is not evidence of a fix;
  - the `test_store_library` failure is new. It is a timing assertion on a mid-flight
    request, seen once under recording. Watch for it in an un-recorded gate, and log it if it
    recurs there.

## Methodology Observations

Plugin version 1.2.5 for all of these.

1. **The flight skill has no step to test an empirical premise before tooling is built for
   it** (flight skill, Phase 4 "Design decisions"; agentic-workflow Phase 2a).
   - What happened:
     - DD2 rested on "coverage subsets identify redundant browser tests";
     - the payoff rested on "merges save meaningful time".
   - Neither was probed before Leg 1 built the tooling. The skill says a DD on an empirical
     premise "should have that premise verified before it's locked". The flight checked the
     apparatus (whether recording can attribute per test), not the conclusion the apparatus
     was meant to support.
   - Expected: a cheap probe at planning. A one-file recording plus a boot timing would have
     taken under 30 minutes.
   - Cost:
     - one leg of tooling with no remaining consumer;
     - two review cycles;
     - a 45-minute recording;
     - a leg re-scope;
     - five cancelled legs;
     - two extra operator decisions.
   - The premise check should cover the payoff as well as feasibility.
2. **An operator decision was put to the operator on a misread number** (agentic-workflow,
   mid-execution scope change; the Flight Director's own question).
   - What happened: the Flight Director quoted mean test time as boot time in an
     AskUserQuestion.
   - Expected: figures in an operator question come from a named measurement, or are marked
     as estimates.
   - Cost: the operator's first pivot choice rested on an inflated saving. A design review
     caught it one step later.
3. **A planned checkpoint leg that may have nothing to do** (flight skill, leg
   identification; DD5).
   - What happened: the `deletion-approval` leg depended on the audit finding uncovered tests,
     and it found none.
   - It cost nothing here. But a flight whose boundary is a conditional checkpoint should say
     what happens if the condition never arises.
4. **A recording run's commit stamp moved when the Flight Director committed during it**
   (flight skill and agentic-workflow; Flight Director practice).
   - What happened: the plan commit during `make test-map` stamped the map with `3daba587`.
   - Cost: a criterion amendment and a diff check.
   - Note: no commit on a branch while a HEAD-stamping tool runs on it.
5. **Repeated "waiting on its own background work" notices** (agentic-workflow, Phase 2b).
   This is the same as Flight 1's observation 4, and it recurred. Five notices across two
   crews carried no progress or log path.
6. **The checkpoint-driven pivot worked as written** (agentic-workflow, mid-execution scope).
   This is a positive observation.
   - Two operator decisions each re-shaped the flight.
   - `flight.md` was annotated with the original text kept, and the cancelled legs were
     listed rather than deleted.
   - The flight log recorded each decision with its data.

## Recommendations

1. **Flight 3 takes per-file server reuse as its first lever.** (Critical)
   - Use one server per test file, with a fresh `credentialed_context` and a world reset per
     test. Opt out for:
     - restart and first-boot tests;
     - seam-env tests;
     - `delay_ms` providers;
     - routed or init-script tests;
     - two-window tests;
     - tests that seed the database directly.
   - Measure the boot share again before and after, using `baseline-f1.json` and
     `--durations-from`.
   - Fix squawk 0467 first, because shared servers will interact with its race.
2. **Flight 3 proves independence with evidence, not by assumption.** (Important)
   - Show that each shared-server test passes alone, in its lane, in the full suite, and in a
     reversed or random order within its file.
   - The per-test recorder can compare a test's server-line usage when it shares a server and
     when it runs on its own server, to flag leaks.
3. **Decide whether the shortlister stays.** (Minor, an operator scope call)
   - Keep `per_test.py`, the builder, `baseline.py` and `--durations-from`, which Flight 3
     reuses.
   - Retire `redundancy.py` and its tests, or mark them parked in `the_one/agents.md`.
4. **Record the measured facts in `the_one/agents.md`** with Flight 3's first leg, so they are
   not re-derived (Important):
   - boot 1.46 s and a 62% boot share;
   - coverage does not discriminate UI tests;
   - the reset recipe and its 0.1 s cost;
   - the pytest 9 subtests junit double-count;
   - merging was measured and dropped at 2 to 3% of a full run, so it is not re-proposed.
5. **Revise the mission's stale Flight 2 lines** at Flight 3 planning or the mission debrief.
   Restate the 30-minute bar against the reuse projection: about 50 min minus about 15 min
   gives about 35 min, before rebalancing. Consider splitting Flight 3 into reuse with
   isolation checks, then rebalance, CI and quiet re-budgets. (Important)

## Action Items

- [ ] Flight 3 plan: per-file server reuse with opt-outs, the squawk 0467 fix, independence
  evidence, and the agents.md facts (Recommendations 1, 2 and 4).
- [ ] Flight 3 plan or mission debrief: revise mission.md's stale Flight 2 lines and the
  30-minute bar; consider splitting Flight 3 (Recommendation 5).
- [ ] Operator: keep or retire the shortlister (Recommendation 3).
- [ ] Watch `test_store_library.py::...mid_flight...[mcp-sources]` in the next un-recorded
  gate; log a squawk if it fails there.

No squawks were logged. Each follow-up is a design step for Flight 3, an operator call, or a
watch item with no confirmed defect yet. That is the Flight Director's bookkeeping call,
under the operator's "fewer check-ins" rule.
