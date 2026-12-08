# Flight Debrief: Cheaper Startup

**Date**: 2026-12-08
**Flight**: [Cheaper Startup](flight.md)
**Status**: landed
**Duration**: 2026-12-08 (planning from 07:22, landed with commit `f2fd59e9` the same day)
**Legs Completed**: 2 of 2
**Plugin version**: mission-control 1.2.5

## Outcome Assessment

### Objectives Achieved

The flight did what it set out to do: most of each browser test's server startup is off the
critical path.
- **The pool.** `app_clean` and `app_with_data_dir` take a fresh, already-booting server
  from a per-lane warm pool of depth 2 (`tests/browser/_app_pool.py`).
  - Finished servers are released to a dying list. They get SIGTERM, then SIGKILL after
    10 s.
  - Every test keeps its own process, data directory and credential.
  - The pool is off when `THE_ONE_TEST_APP_POOL=0` is set, and during map recording
    (`THE_ONE_TEST_MAP_RAW`).
- **The spawn code** moved to `tests/browser/_app_spawn.py`, re-exported from conftest, so
  all 23 importers are unchanged. conftest went from 782 to 609 lines.
- **The pins moved with the code:** the 0438 timeout-before-`Popen` pin and the
  `wrap_server` pin.
- **An AST guard** (`tests/test_browser_env_writes.py`) enforces the frozen-environment
  invariant that the pool depends on.
- **Squawk 0467** is completed with a bounded wait in `_view`. Its suspected product-side
  cause, a stale WAL snapshot on the shared aiosqlite connection, is logged as **squawk
  0481** and not fixed (DD7).
- **The Flight 2 redundancy shortlister** is retired. The per-test recorder and the baseline
  are kept.
- **Flight 2's measured facts and this flight's probe** are recorded in `the_one/agents.md`.

**Checkpoints.** All four were met:
- the probe ran and the depth was chosen before Leg 2's design;
- Leg 1 landed green;
- the pool's unit tests and the guard pass;
- the full pool-on run passed and was measured.

### Mission Criteria Advanced

- **The full suite is faster: advanced, not yet closed.**
  - The full pool-on `--parallel 3` run took **2,074 s**, against Flight 1's closing
    `gate-full` at 2,879 s: **-805 s, -28%**.
  - That is reference-grade, at load 0.79 at start (5-minute 1.59), rising to 2.47 at the
    end. It is not the criterion reading; Flight 4's closing quiet gate is.
  - The -28% is the pool's effect plus ambient variation. There is no pool-off full run on
    the same host state to isolate it (see Test Metrics).
- **The standard gate is about 10 minutes for ordinary changes: advanced.** Startup is part
  of every selected run's floor, and flow tests now cost about 30% less in junit time.
  - The selector's map durations still come from pool-off recording runs. They now overstate
    flow time (Recommendation 3).
- **Cheaper startup keeps tests independent: met by construction, evidenced by a full pass.**
  - Each test gets a fresh process and data directory.
  - 28 pool unit tests pin no double hand-out and no data-dir reuse. Mutation was checked:
    replacing the pop with a peek fails 6 tests.
  - The full run passed 5,468 tests with no failures and no flakes.
  - Not shown: pool-off equivalence on a full run.

## What Went Well

- **The premise probe changed the design before any code existed.**
  - The flight design review (Opus) found the payoff model wrong: a test's body without
    boot is about 0.9 to 1.1 s, so one spare can't finish a 1.28 s boot.
  - The probe then measured it: depth 1 waits a median 0.425 s at take, and depth 2 waits
    0.
  - Without it, the flight would have shipped depth 1 and hidden only about 70% of boot.
  - It took one scratch script and about 10 minutes of quiet host. This applied Flight 2's
    Methodology Observation 1 ("probe the premise first"), and it paid off.
- **The two design reviews each caught real defects cheaply.**
  - The Opus flight review set the pool boundary at two fixtures: literal pool-off
    `_spawn_app(tmp_path)` branches keep `spawners.py` working, and `_teardown_proc` stays
    synchronous for restart and SQLite-after-teardown users.
  - It also required the thread-free design, because the credential registry is a plain dict
    and an autouse `httpx.Client.send` swap runs per test.
  - The Sonnet Leg 2 review found a second moved pin (`tests/test_test_map.py:67-70`), the
    `--collect-only` case, and that demand is an estimate (a local `app_clean` override; the
    dynamic `getfixturevalue` users).
  - All of these would otherwise have surfaced as failures in a 35-minute run.
- **The injectable `Pool`** (start, wait, spawn, clock, register and log injected) made 28
  browser-free unit tests possible. Four falsifications were run, and each failed as
  expected: the 0438 order, double hand-out, RAW-disables, and the dead-spare fallback.
- **The one-line `[app-pool]` summary per lane** made the reliability claim checkable from
  logs: 2,155 taken, 3 direct, 0 fallbacks, 0 kills. The 3 direct takes are exactly the
  dynamic-fixture undercount the Leg 2 review predicted.
- **One full run gated both legs and the flight.**
  - Leg 1's harness-path deletion would have forced FULL on its own.
  - The Flight Director closed Leg 1 on its two lanes plus the unit tier, and let Leg 2's
    full run gate both. That saved one 35 to 50 minute full run.
- **No product change** (DD7). The 0467 investigation logged its product-side suspicion as
  a squawk instead of fixing it speculatively.

## What Could Be Improved

### Process

- **The probe's pass bars were mismatched.** "Wait at take under 0.3 s" was absolute.
  "Running test slows under 10%" was relative, measured on a 0.466 s work segment, so a
  65 ms absolute cost read as 13.9%.
  - The bar failed, and the decision went to the operator, who accepted it on the net saving
    (about 1.4 s saved per test against 65 ms).
  - A probe's bars should be stated in the unit the decision turns on: net seconds per test,
    or an absolute overlap cost.
- **The probe measured one concurrent spare; depth 2 can boot two.** The flight log said so,
  and the full run was the real reading. A depth-2 probe would have spawned two spares per
  iteration.
- **The design reviews missed the order in `take()`.** `_claim` (which registers the
  credential) runs before `fill()`, so a raising refill leaks the claimed server until
  `finish()`.
  - The flight-end Reviewer caught it as non-blocking, and it is logged as **squawk 0482**.
  - The question is an easy one for a design review of any acquire-then-refill method: what
    happens if the refill raises?

### Technical

- **The pool adds a second process lifecycle** (the dying list and its kill policy) beside
  the synchronous `_teardown_proc`. This is intended, documented in agents.md "Warm app pool
  (M39 F3)", and unit-tested. Its cost is a second path to reason about.
- **Demand is an estimate.** It overcounts file-local `app_clean` overrides
  (`test_flow_oauth_callback_cross_site.py:47`) and runtime skips, and undercounts
  `getfixturevalue` users. Overcount costs an idle boot; undercount costs one direct spawn.
  Both are bounded and visible in the summary line.
- **Spare memory was never measured.** About 6 idle spares run host-wide (2 per lane).
  That's fine on this 20-core host, but it matters for a CI browser job.
- **Open squawks from this flight:**
  - **0481** (routine): the fills list may serve a stale WAL snapshot from the shared
    connection. Product-side, unconfirmed.
  - **0482** (routine): `Pool.take` leaks its claimed server if the refill raises. It was
    never observed in 2,155 takes. Fixing it needs a FULL run, so pair it with the next
    harness change.

### Documentation

- `the_one/agents.md` "Warm app pool (M39 F3)" should say why the `contracts-*` lanes gain
  nothing: they use the module-scoped `browser` and `_ui_engines` harness, not the pooled
  fixtures. Flight 4 should add this when it re-budgets.
- `baseline-f1.json` is local-only, in the git common dir and uncommitted, as the snapshot
  rule requires. Flight 4's comparison depends on it surviving or being regenerated. Note
  that in Flight 4's prerequisites.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| Depth 2 accepted with the probe's 10% slowdown bar missed (13.9%) | The operator weighed the net saving of about 1.4 s per test against 65 ms of overlap | Yes: state probe bars as net or absolute cost (Methodology Observation 1) |
| `take(tmp_path)` and `release(proc, base_url)` gained arguments the leg did not name | A direct spawn must use the test's own `tmp_path` as today, and release must unregister by base URL | No: a spec gap, sound as built |
| Leg 1 gated on two lanes plus the unit tier, with Leg 2's full run gating both | A harness-path deletion forces FULL; one flight commit, one full run | Yes, when a flight's later leg already needs FULL |
| Reviewer note 0482 logged rather than fixed | A fix pass on a harness path means another FULL run for an unobserved path | Yes: pair harness squawks with the next harness change |
| No pool-off full run | No failure appeared pool-on, so no A/B was needed for correctness | No: Flight 4's closing measurement should consider one, for attribution |

## Key Learnings

- **The browser suite is now throughput-bound, not long-pole-bound.**
  - The 26 lane walls sum to about 6,070 s: over 3 slots that is about 2,023 s, against a
    2,074 s total, so the lanes pack at about 98% efficiency.
  - Flight 1 was similar: about 8,489 s summed, about 2,830 s over 3, against 2,879 s.
  - **A lane rebalance alone can gain only a few percent.** The levers left are to reduce
    the summed lane time (contracts and layout), raise parallelism (blocked by host policy),
    or add CI parallelism. This reframes Flight 4.
- **`contracts-controls` is the new longest lane, and it got slower.** It went from 451 s
  (Flight 1) to 582 s, over its 540 s budget (`run-tests.sh:91`, set at a quiet 425 s).
  - The other contracts lanes moved +3 to +10%.
  - They use no pooled fixture, so the likely cause is CPU contention from the other lanes'
    background spawns plus the load. That is an inference, not measured. Flight 4's quiet
    run decides whether the pool's overlap cost lands on unpooled lanes.
- **Lanes with the most `app_clean` users gained the most:**
  - gleepglorp-fill -49%;
  - settings-tools -48%;
  - chats-transcript -46%;
  - routing and agents -42%;
  - agent-tabs -40%.

  That matches Flight 2's facts: boot is 1.46 s a test, a 62% boot share.
- **The selector's durations need a source change, not a rebuild.**
  - The map is recorded pool-off (by design, since the recorder keys usage by the test
    current at spawn), so its per-file durations overstate flow tests by about 30% now.
  - The map stays correct for selection. Timing estimates should come from pool-on junit
    through `--durations-from`.
- **The 30-minute bar** is not met by the reference reading: 2,074 s is 34.6 min. Given the
  98% packing, closing the gap means making the suite smaller in time, not rescheduling it.
  The bar is the operator's call at Flight 4 planning, with a quiet reading in hand.

## Test Metrics

**Source.** The flight's own gate was reused, with no fresh run, by ATC's instruction:
- the full pool-on `--parallel 3` run on the pre-commit tree, whose code is identical to
  `f2fd59e9` (only Markdown artifacts changed afterwards);
- `THE_ONE_TEST_NETNS=1`;
- load 0.79 at start, rising, so **all timings are reference-grade**.

Lane budgets are **not re-measured this flight**: there is no quiet `gate-full`.

| Measure | Flight 3 | Prior | Source |
|---|---|---|---|
| Browser full run | `PARALLEL_RESULT rc=0 total=2074s lanes=26 failed=-`; 5,468 tests, 0 failed, 0 flakes | 2,879 s, 1 flake (Flight 1 closing `gate-full`, load 0.65) | Leg 2 run; Flight 1 debrief |
| Unit tier | 13,219 passed, 15 skipped | 13,212 passed, 15 skipped (Flight 2) | Leg 2; Flight 2 debrief |
| Unit delta | +7, which is +31 new (28 pool and 3 guard tests, collected) minus 24 retired shortlister tests | | collect-only count |
| Leg 1 lanes | gleepglorp-fill 45 passed, gleepglorp-kinds 102 passed | | Leg 1 |
| Pool-off lane | settings-tools 174 passed, 234 s (loaded) | | Leg 2 |
| Junit sums against `baseline-f1.json` | all browser tests 5,994 s against 7,881 s (-24%); flow files 4,070 s against 5,798 s (-30%) | | Leg 2 |
| Pool | started 2,155, taken 2,155, direct 3, fallbacks 0, kills 0; peak 2 spares per lane | | `[app-pool]` lines, 23 lanes |

**Lane walls in seconds, now (Flight 1):**
- contracts-controls 582 (451)
- layout 513 (621)
- routing 338 (584)
- agents 337 (583)
- agent-tabs 332 (549)
- chats 303 (413)
- library 259 (389)
- knowledge 245 (319)
- contracts-widget 239 (232)
- contracts-overlay 236 (226)
- chats-transcript 232 (432)
- providers 221 (369)
- shared 215 (360)
- settings 206 (335)
- gleepglorp-kinds 201 (338)
- mcp-connection 196 (315)
- agent-routines 186 (287)
- mcp 182 (312)
- chats-list 178 (184)
- connectors 169 (170)
- settings-tools 139 (266)
- gleepglorp-chat 137 (231)
- chats-widgets 135 (175)
- contracts-chat 126 (115)
- contracts-widget-lifecycle 96 (101)
- gleepglorp-fill 67 (132)

**Attribution limits.** The junit per-test sums pair 1:1 with the Flight 1 baseline. They
cannot isolate the pool:
- load, scheduling and neighbours differ between the two runs;
- spawn CPU moved into the previous test's call time;
- the first test of each lane still pays a full spawn;
- pytest 9 subtests double-count in junit.

Flows -30% and contracts flat-to-up is consistent with the pool, but it is not a controlled
A/B.

## Methodology Observations

1. **A premise probe needs its bars in the decision's own unit.** Flight skill, Phase 4
   (Crew Interview, "A DD that rests on an empirical premise should have that premise
   verified before it's locked"); plugin 1.2.5.
   - What happened: the Flight Director wrote probe pass bars of a median wait at take under
     0.3 s (absolute) and a running-test slowdown under 10% (relative).
   - The relative bar was measured on a short 0.466 s work segment, so a 65 ms cost read as
     13.9% and failed. That forced an operator decision on a bar that did not express the
     real trade-off, a net saving of about 1.4 s per test.
   - Expected: the skill's premise-verification guidance could prompt for bars in the unit
     the decision turns on (net or absolute cost) and for testing the configuration that
     ships. The probe measured one spare while depth 2 boots two at once.
   - Cost: one extra operator round-trip. No rework.
2. **Probing the premise first paid off.** This was Flight 2's Methodology Observation 1,
   carried forward. Agentic-workflow and flight skill, Prerequisites; plugin 1.2.5.
   - The flight design review (Opus) found the payoff model wrong before the probe ran, and
     the probe then picked depth 2 over depth 1.
   - Without it, Leg 2 would have shipped depth 1 and hidden about 70% of boot, not about
     100%.
   - Recorded as a positive data point for the service-report sweep: the same lesson,
     applied one flight later, prevented a wrong design.
3. **The design review missed an acquire-then-refill order.** Agentic-workflow skill,
   Phase 2a step 3 (Developer design review of a high-risk leg); plugin 1.2.5.
   - The Leg 2 design review checked lifecycle edges (`-x`, collect-only, demand errors). It
     did not ask what happens if the refill in `take()` raises after the claim. The
     flight-end Reviewer found it (squawk 0482).
   - Expected: the design-review prompt's edge-case question could name "partial failure
     after a resource is acquired" for lifecycle legs.
   - Cost: one routine squawk, and a FULL run deferred to the next harness change.
4. **Running the leg-design review alongside the previous leg's implementation worked.**
   Agentic-workflow skill, Phase 2a/2b; plugin 1.2.5.
   - The Flight Director designed Leg 2 and ran its read-only design review while Leg 1's
     Developer ran lanes. The reviewer was told to run no tests, so nothing collided.
   - Expected and found: no conflict, and about 20 minutes saved.
   - The skill's sequential 2a then 2b loop doesn't mention this. Recorded as a pattern, not
     a defect.

## Recommendations

1. **Re-plan Flight 4 around summed lane time, not scheduling.**
   - At about 98% packing a rebalance gains a few percent.
   - Target the largest summed costs: contracts-controls (582 s, now over budget), layout
     (513 s), and the contracts family, whose tests use module-scoped browsers and gained
     nothing from the pool.
   - Measure first whether the pool's background spawns slow unpooled lanes on a quiet host.
     contracts-controls went from 451 s to 582 s, cause inferred.
2. **Take Flight 4's closing reading on a quiet host, with an optional pool-off A/B.** Run
   `THE_ONE_TEST_APP_POOL=0` on the same quiet host state, to attribute the pool's share and
   settle Recommendation 1's contention question in one measurement. Re-budget
   `run-tests.sh` lanes only from that quiet reading (squawk 0259), including squawk 0470
   and contracts-controls' broken 540 s budget.
3. **Feed the selector pool-on durations.** Use `--durations-from` with a pool-on junit for
   standard-gate timing estimates. Keep the pool-off map for selection, and document the two
   sources (map for selection, junit for time) in agents.md "Gate tiers (M39 F1)".
4. **Before a CI browser job, measure spare RSS** and confirm the depth suits the CI runner's
   CPU and memory. `THE_ONE_TEST_APP_POOL` already allows a lower depth.
5. **Fix squawk 0482 with the next harness change**, so one FULL run covers both.

## Action Items

- [ ] Flight 4 planning: frame the work as cutting summed lane time (contracts-controls,
  layout, the contracts family), with the 30-minute bar decided against a quiet reading
  (Recommendations 1 and 2).
- [ ] Flight 4 prerequisite: keep or regenerate `baseline-f1.json` (local, in the git common
  dir).
- [ ] Flight 4: a quiet closing gate with an optional pool-off A/B, and lane re-budgets
  including squawk 0470 and contracts-controls (Recommendation 2).
- [ ] Flight 4: pool-on junit as the selector's duration source, documented (Recommendation
  3).
- [ ] Squawk 0481 (open, routine, product): confirm the stale-snapshot cause, then fix.
- [ ] Squawk 0482 (open, routine, harness): fix with the next harness change.
- [ ] Before a CI browser job: measure spare RSS (Recommendation 4).
