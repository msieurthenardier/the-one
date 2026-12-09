# Mission Debrief: A Ten-Minute Gate

**Date**: 2026-12-08
**Mission**: [A Ten-Minute Gate](mission.md)
**Status**: completed
**Duration**: 2026-12-07 - 2026-12-08
**Flights Completed**: 4 of 4. Flight 4 landed with 2 of its 4 legs (Leg 3 aborted by the
operator; Leg 4 not flown).
**Plugin version**: mission-control 1.2.5

## Outcome Assessment

### Success Criteria Results

| Criterion | Status | Notes |
|---|---|---|
| The standard gate picks its own tests | **met** | Flight 1. `make gate` runs the unit tier, then the browser tests the change touches plus a 26-test smoke set. It prints its reasons per lane and falls back to FULL for harness changes, unmapped files, a missing map or a selector error. Squawk 0334's manual grep is automated. Flight 4 added an engine pass: both engines for a change to the engine harness or a dependency. |
| Selection is checked against history before it is trusted | **met** | Flight 1. No miss on the 9 replayable recorded cross-lane failures. A 30-PR backtest report was produced, and the operator approved the rule from it, after the `selector-tuning` leg. Flight 2 re-ran it on a rebuilt map: no miss, no "test gone". |
| The standard gate finishes in about 10 minutes for ordinary changes | **partly met** | Flight 1's real runs: 5.8, 2.7 and 21.7 min. The share of recent changes estimated at 10 min or less was 37% at Flight 1 (50% for small changes) and 40% at Flight 2. Flight-sized changes stay near full time, because about 186 server-starting files share one startup path. Since then, the pool (Flight 3, about 30% off flow tests) and Chromium-only (Flight 4, about 1,008 s of summed lane time off) have both cut the gate's floor, but no standard gate has been measured after them. |
| The full suite is faster (both engines, quiet, at most 35 min; CI shorter) | **not shown** (operator: record as unproven) | Local: from about 53 min at the start to 2,074 s (Flight 3, load 0.79) and 2,090 s (Flight 4 planning, load 0.09, before Flight 4's code), just under the 2,100 s bar. Flight 4's code ran only on a loaded host (2,345 s and 2,990 s), which does not count as a reading. CI: not measured; Concourse is down. |
| No behavior loses its only check without the operator's say | **met** | Nothing was deleted. Flight 2's merge pilot was reverted, with a 94-row ledger. WebKit still runs at `gate-release`, and at `gate-full` under DD10. The standard gate no longer runs WebKit, by operator decision. |
| Cheaper startup keeps tests independent | **met** | The warm pool hands each test a fresh process, data directory and credential. 28 pool unit tests, mutation-checked. A full run passed all 5,468 tests with no flakes. Not shown: pool-off equivalence on a full run. |
| The gate tiers are written down where crews read them | **met** | CLAUDE.md "Testing", `the_one/agents.md` "Gate tiers (M39 F1)", both crew files, README, CONTRIBUTING, `ci/README.md` and the PR template. Caveat: DD10 (`gate-full` keeps WebKit while CI is down) is a temporary rule written in about seven places, with nothing that pins it. |
| The open test-health squawks are closed | **partly met** | Completed: 0467 (Flight 3), 0478 and 0480 (Flight 1), and 0482 (Flight 4). Squawk 0470 and the reset of every lane budget from a quiet reading were not done (Flight 4 Leg 3 aborted), and `contracts-controls` is over its 540 s budget. New and open: 0481 (product: a stale WAL snapshot), 0483 (a unit timing test that fails under load) and 0484 (a doc note). |

### Overall Outcome

**Largely achieved, and judged worth it by the operator.**
- **The standard gate.** Most of a change's gate is now chosen by tooling, and small changes
  finish in minutes. Before the mission, every gate was the full run of about an hour.
- **The full suite** went from about 53 min to about 35 min, mostly through Flight 3's warm
  server pool. That figure comes from reference readings, not a quiet reading of the final
  code.
- **The ten-minute target** holds for small changes. Flight-sized changes still run near
  full time, because most server-starting test files share one startup path.

Asked whether the mission was right, the operator answered: **"Worth it as is"**. The selector
and pool paid off, and the next mission builds on them.

The goal stayed right, but the lever moved. Flight 2 found that redundancy and merging save
only 2 to 3%, and Flight 4 found that a shared host rarely gives a quiet hour to measure a
35-minute suite. The operator's next step is a browser suite of at most 100 tests, deleted
from an approved list, with time as the goal. That cuts the size the whole mission was
working around.

Two parts of the outcome are not delivered:
- **CI is not running.** Concourse's workers, docker proxy and Vault have been down since
  about 4 December, and reviving them needs the operator's credentials. The operator chose to
  **leave CI down for now**. So "the full suite on every push to `main`" is local-only today.
  WebKit is checked before merge only by `gate-full` (DD10) and `gate-release`.
- **No quiet reading of the final code exists.** The operator aborted Flight 4's readings for
  host time, and the 35-min criterion is recorded as unproven.

## Flight Summary

| Flight | Status | Key Outcome |
|---|---|---|
| 1. Run what the change touches | completed | The selector, the local usage map, `make gate` (standard), `gate-full` and the smoke set. Backtested; the operator approved the rule. Squawks 0478 and 0480. Added a `selector-tuning` leg after the first backtest. |
| 2. Less dead weight | completed (re-scoped by the operator) | Coverage cannot find redundant UI tests (93.7% came back as candidates). Merging saves 2-3%, so the pilot was reverted. Server boot is about 62% of flow-test time, which pointed Flight 3 at startup. Nothing was deleted. Ships per-test recording and `--durations-from`. |
| 3. Cheaper startup | completed | A warm pool of fresh servers (depth 2). The full run took 2,074 s against 2,879 s (-28%, reference-grade). Squawk 0467 completed; 0481 split off. The shortlister retired. |
| 4. Leaner full runs | completed (landed with Legs 1-2) | Engine tiers (Chromium-only standard gate; `gate-release` runs both engines), the one-document contract harness and squawk 0482. Leg 3 (readings) aborted for host time; Leg 4 (CI) not flown; DD10 applied. |

**Patterns:**
- **Flights 1 and 3 went smoothly.** Each probed its premise before building on it, had a
  clear lever, and kept a checkpoint where the operator could redirect.
- **Flight 2 struggled usefully.** Its premise, that coverage finds redundancy, failed, and
  the checkpoint turned that into a clean pivot rather than wasted legs.
- **Flight 4 struggled on outside conditions,** not on the work: a loaded shared host and a
  dead CI.
- **Common issue:** every flight lost gate time to another project's load on the shared WSL
  host (load 24-30). Flights 1 and 2 needed long timeouts, and Flight 4 could not take a
  reading at all.

## What Went Well

- **Probe the premise before building on it.** This became the mission's working method:
  Flight 2's pilot-then-revert, Flight 3's depth probe (which picked depth 2 over 1, hiding
  about 100% of boot instead of about 70%), and Flight 4's harness probe. Where the probe was
  thorough it prevented a wrong design. Where it was thin, a check of presence rather than
  behavior, a defect reached the gate (Flight 4).
- **Fail-safe defaults everywhere.** FULL when unsure, both engines when unsure, and the gate
  decides on the selector's exit code. In two days of use nothing under-selected; every
  error over-selected.
- **Operator checkpoints did their job.** Flight 1 added a tuning leg from the backtest
  report. Flight 2 pivoted from merging to measuring boot. Flight 3 was split off from the
  rebalance. Flight 4 took a checkpoint commit before its externally gated legs. Each time,
  the operator redirected with evidence in hand, and no work was lost.
- **Isolation by construction.** The operator chose a pool of fresh servers over shared
  servers with a reset. That removed the server-state audit the mission had planned, and it
  made "tests stay independent" true by design rather than by audit.
- **Design reviews caught real defects before code.** Examples: Flight 1's clean-tree
  collision; Flight 4's `</script` literal, global-export leak and early-return mark. ATC
  merged PRs in the operator's place without friction.

## What Could Be Improved

- **The measurement plan depended on quiet windows and live CI that never came.** Two
  criteria (the full suite at most 35 min with a shorter CI run, and budgets from a quiet
  reading) were left to Flight 4's closing legs. When those legs could not fly, the mission
  ended with no reading of its final code. A reading taken whenever the host happened to be
  quiet, as Flight 4's planning did, would have closed one of them.
- **The standard gate was never re-measured after the pool and the engine split.** Flight 1's
  readings predate both. One measured run each of a small change and a flight-sized change
  at Flight 4's landing would have shown how close "ten minutes" now is.
- **The machinery is large for what the suite is about to become.** About 3,400 lines in
  `scripts/test_map/`, about 900 lines of pool, spawn, harness and engine code, about 8
  guard-test files, and a map that takes about an hour to record. The operator judges it
  worth it. At about 100 browser tests, much of it needs a keep, simplify or retire decision
  (see Action Items).
- **Rule knowledge lives in three places:** the selector's rule table, `tuning.py`, and the
  `shell_lanes.py` scanner of `run-tests.sh`. A structural edit to `run-tests.sh` that misses
  the scanner silently selects FULL.
- **Temporary rules spread across many files.** DD10 is in about seven files, and nothing will
  prompt its removal.
- **Absolute wall-clock assertions in the unit tier** (squawk 0483) fail on this shared host.
  So did the earlier unit flake, squawk 0480. A unit flake makes the gate untrustworthy.

## Lessons Learned

**Technical**
- **Selection pays for small changes, not for flight-sized ones.** Most changes touch the
  shared startup path, which reaches about 186 server-starting files. To shorten every
  gate, shrink the suite or the per-test cost.
- **Coverage cannot tell UI tests apart.** They reach the same code with different inputs and
  assertions. Redundancy in a UI suite is a judgement about behavior, which is why the next
  mission uses an operator-approved list.
- **Boot was the dead weight.** It was about 62% of flow-test time, and a warm pool of fresh
  processes hides it without giving up isolation.
- **Moving a test document from `about:blank` to an http origin changes how its URLs
  resolve.** Only a both-engine run caught it (Flight 4).

**Process**
- **On a shared host, take a measurement whenever a quiet window appears.** Do not schedule
  one into a closing leg.
- **Plan legs that need outside conditions as a conditional tail.** That covers the
  operator's credentials, a quiet host or a live CI, with criteria that say what landing
  without them means.
- **A checkpoint commit before externally gated legs keeps the work safe** if they never
  fly.

**Domain**
- **For this operator, wall time is the measure.** "100 tests should be plenty to make sure
  the app is working. Time is everything." Coverage of each behavior matters less than a
  fast, trusted signal that the app works.

## Methodology Feedback

Each entry restates observations already in this mission's flight debriefs. A later sweep
should count each occurrence once.

1. **Testing an empirical premise before building on it: the guidance is thin.** Destination:
   **methodology observation.** Flight skill, Phase 4 (premise verification), and
   agentic-workflow Phase 2a; plugin 1.2.5. **Recurrence: 4 of 4 flights.**
   - Flight 1 (Obs. 2): a design review missed a false premise, so the first backtest ran
     with 100% fallback.
   - Flight 2 (Obs. 1): no step tests a premise before tooling is built; a recorder was
     built for a premise that then failed.
   - Flight 3 (Obs. 1): a probe's bars were not in the decision's own unit, which cost an
     operator round-trip.
   - Flight 4 (Obs. 4): a probe of a loader replacement checked presence, not behavior,
     which cost a failed full gate and a re-run.

   What was expected: guidance to probe a premise before tooling is built for it, with bars
   in the decision's unit and parity on the observables the tests assert. Flight 3 (Obs. 2)
   records the positive case.
2. **Legs whose work may not happen are planned as ordinary legs.** Destination:
   **methodology observation.** Flight skill, Leg Identification and Prerequisites; plugin
   1.2.5. **Recurrence: 2 of 4.**
   - Flight 2 (Obs. 3): a planned checkpoint leg had nothing to do.
   - Flight 4 (Obs. 1): legs gated on a quiet host and on an operator-only CI revival.

   Cost: an empty leg (Flight 2); one aborted and one unflown leg, with the headline
   criterion unmet (Flight 4). Expected: a conditional or optional leg, with criteria for
   landing without it.
3. **The single deferred commit conflicts with tools and runs that need a fixed tree.**
   Destination: **methodology observation.** Agentic-workflow, Git Workflow and Phase 2d;
   plugin 1.2.5. **Recurrence: 2 of 4.**
   - Flight 1 (Obs. 3): map recording needs `the_one/` to match `HEAD`, so DD2 was revised.
   - Flight 2 (Obs. 4): a commit during a recording run moved its stamp, which cost a
     criterion amendment.

   Flight 4 (Obs. 2) took a checkpoint commit by deviation. Expected: documented checkpoint
   commits for these cases.
4. **Mid-flight checkpoints and pivots work as written.** Destination: **local lesson**
   (positive). **Recurrence: 3 of 4.** Flight 1 (Obs. 5), Flight 2 (Obs. 6), Flight 4
   (Obs. 2). No cost.
5. **Long background waits are opaque.** Destination: **methodology observation.**
   Agentic-workflow Phase 2b and the harness's background notices; plugin 1.2.5.
   **Recurrence: 2 of 4.**
   - Flight 1 (Obs. 1, 4): a Developer reported before its runs finished, and a peer
     session asked whether a run was hung.
   - Flight 2 (Obs. 5): repeated "waiting on its own background work" notices carried no
     progress.

   Cost: Flight Director waits and an ATC query.
6. **Design reviews miss lifecycle edge cases.** Destination: **methodology observation.**
   Agentic-workflow Phase 2a (the leg design review prompt); plugin 1.2.5. **Recurrence: 2 of
   4.**
   - Flight 1 (Obs. 2).
   - Flight 3 (Obs. 3): partial failure after acquiring a resource, which became squawk
     0482.

   Cost: a squawk and a deferred FULL run. Expected: the prompt names "partial failure after
   a resource is acquired" for lifecycle legs.
7. **The shared host loads gates from outside.** Destination: **local lesson.**
   **Recurrence: 4 of 4.** This is environmental, not methodological. The project's quiet-host
   rule (squawk 0259) and the gate split (the Flight Director runs full gates) are the local
   responses. A shorter suite is the structural one.

## Action Items

- [ ] **Next mission: a browser suite of at most 100 tests** (operator decision, mission.md
  "Next Mission"). Inputs:
  - **The deletion ledger.** An operator-approved list naming what each deleted test checked
    and what, if anything, still covers it. Flight 2's `ledger.md` is the template.
  - **Measure early.** A before-and-after run of the cut suite, pool on and off. A short
    suite can be measured whenever the host is free.
  - **Machinery decisions.** Make each one explicitly, after the cut is measured, not
    before. The Architect's reading at about 100 tests:

    | Machinery | Architect's reading |
    |---|---|
    | Selector, test map, per-test store, `--durations-from`, backtest | retire candidates: a full run may beat selecting |
    | Smoke set | moot if everything runs |
    | `standard_gate.sh`, gate tiers | simplify to a normal gate and a release gate |
    | Engines | keep the switch; decide WebKit's scope with the operator |
    | Warm pool | measure pool-off first; keep `_app_spawn.py` |
    | Combined harness | keep only if the contract tests survive |
    | 26 lanes and budgets | collapse; squawk 0470 becomes moot |
    | `run-tests.sh` process-group and netns safety | keep |

    The operator judges the machinery worth it, so these are planning inputs, not
    decisions.
- [ ] **CI.** Left down by the operator for now. When it is revived (an operator credential
  step), drop DD10 (`grep -rn DD10`). At about 100 tests, Flight 4's Leg 4 parallelization is
  likely moot.
- [ ] **The 35-min criterion:** recorded as unproven. Superseded by the next mission's time
  target.
- [ ] **Squawks:**
  - fix 0483 before the next mission leans on the unit tier;
  - 0481 is a product item: the bounded wait in `_view` hides it;
  - 0470: complete or close as superseded when the lanes change;
  - 0484: doc note.
- [ ] **Test map.** After merge, the local test map is stale for Flight 4's changes; it
  over-selects safely. Re-record it with `make test-map` only if the selector is kept.
- [ ] **Routine maintenance** is due at this mission boundary (`/mission-control:routine-maintenance`).
