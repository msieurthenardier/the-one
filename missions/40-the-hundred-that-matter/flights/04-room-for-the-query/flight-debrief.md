# Flight Debrief: Room for the query

**Date**: 2026-12-11
**Flight**: [Room for the query](flight.md)
**Status**: landed (marked `completed` by this debrief)
**Duration**:
- Planned 2026-12-10 from main `835178a6` (planning commit `a2b390f9`).
- Flown 2026-12-10 to 2026-12-11 in five legs (1a, 1b, 2a, 2b and the Leg 3 alignment HAT).
- Landed in `a02e229b` (PR #432, ready for review).

**Legs Completed**: 5 of 5
**Plugin version**: mission-control 1.2.6

## Outcome Assessment

### Objectives Achieved
- **The capped gate gives the query real slots.** The new rule (`cap_rule.rank(Params)`) runs
  these steps in order:
  - the floors (the security floor always; an area's floor only when the change reaches the
    area);
  - the change's own edited tests (`EDITED_MAX` 20);
  - step 2 ordered by specificity (`BROAD_LINE` 50, `CHANGE_PER_FILE` 1);
  - 30 reserved query slots;
  - score, on FULL only.

  The operator approved the parameters at the Leg 1b checkpoint. They were frozen from a
  survey of 43 past ranges before any replay result was seen.
- **Every capped gate says what it left out:**
  - a `left out:` line after `capped:`;
  - a `# candidates:` header in the capped file;
  - `candidates` in the run record.
- **`rank()` was split per step first**, and proved byte-identical (87 of 87 `SHA256SUMS`),
  closing Flight 3's Recommendation 4.
- **The replay prints its frozen rules** (`REPLAY_RULES`), the store pin and "not blind",
  closing Flight 3's "rules only in prose" debt.
- **The blind survey checks pass:**
  - the reserve is honoured on 15 of 15 overflowing ranges;
  - the median breadth of step-2 picks fell from 88 to 21;
  - `EDITED_MAX` admits 8 of 11 ranges with edits, as predicted.
- **The quiet readings are 64 s and 68 s** of browser time (bar 300 s).
- **A Flight 3 fidelity defect is fixed:** the replay's edited picks ignored `--source-only`.

### Mission Criteria Advanced
| Criterion (mission) | This flight |
|---|---|
| Replay: the capped selection includes the failing test in ≥ two thirds of cases | **Not met, accepted.** 2 of 10, against a bar of 7. Not blind. The backtest is 11 of 19, against the old rule's 7. |
| A local gate runs at most 100 browser tests, each with its reason | Met, and extended: edited picks, query slots and a `left out:` line. |
| The browser part of a local gate is under 5 minutes on a quiet host | Met: 64 s and 68 s. |
| "An agent can describe a change in plain words and get back the tests that check it" | Met for this mission, by the operator's statement: the query decided real picks on 3 of 4 real changes. The agent-shaped redesign is routed to a follow-up. |

**The operator's statement (Leg 3, Step 6), accepted verbatim:** "Met for this mission: the query
now decides real picks on app-code changes (3 of 4 tonight). The replay bar isn't met and won't be
with a one-sentence query; the agent-shaped redesign goes to a follow-up, possibly its own
project."

## What Went Well
- **Pin, freeze, then run once (DD1, DD6).** The pins and the frozen snapshot made the replay and
  the blind checks reproducible, and nothing was tuned against the 10 cases. So the 2 of 10 is
  an honest number, and the follow-up starts from a clean baseline:
  - the per-test store hash `a38ac264…`;
  - the detached worktree at `origin/main`;
  - one frozen snapshot.
- **A byte-identical proof before any change in behaviour (DD2).** The split landed as pure
  refactoring, and the FD's re-run after Leg 1b confirmed that the gate path was untouched.
- **A pure rule module, an orchestrator and a renderer.** `cap_rule.rank(Params)` is pure, so
  its 37 tests are deterministic. It stayed switched off (`params=None`) until Leg 2a turned it
  on. The pattern kept every module under 800 lines.
- **The survey before the parameters.** The operator approved numbers that came from 43 real
  ranges, not intuition. The blind checks then confirmed the survey's predictions.
- **The alignment session changed the direction cheaply.** The operator's question ("the agent is
  going to make that query, right?") led to a 16-second blind-agent sanity test:
  - agent-written keyword queries moved the 10 targets from rank 133-632 to rank 1-137;
  - the agent's named tests hit the right files for 6 of 10.

  The follow-up now rests on evidence, not opinion.
- **Blind agents wrote the real-change queries.** The Step 3 readings used queries written from
  the diff alone. This mirrors production, where an agent writes the query, and kept the FD's
  knowledge of the picks out of them.
- **`gh pr ready` worked this time** (Flight 3's Methodology Observation 4 had it refused).

## What Could Be Improved

### Process
- **The input shape was never probed before the ranking was designed.**
  - Every DD in the flight assumes the query is one plain sentence, carried over from Flight 3
    unexamined: DD3-DD7 and the design review's two cycles (6 high findings).
  - The probe that overturned it took one agent about 16 s.
  - Run before DD3, it would have pointed the flight at the input rather than the rank rule.
- **The planning probe already showed the flood.**
  - It found step-2 pools of about 600-2,266 candidates against 24-44 change slots. Flight 3 had
    published the targets' ranks (146-535 here).
  - The flight did not state a prior on whether a rank rule could reach them. It could not, and
    the replay confirmed it.
- **The leg acceptance criteria were left unticked at landing** (Legs 02, 03 and 04).
  - The flight review caught Legs 03 and 04.
  - Leg 02 was found only at the flight's landing checklist, and ticked by the FD against the
    log.
- **The fix pass ran without a flight-log entry.** Its edits came at 22:09, after the log's last
  entry at 22:08. The FD inferred it from file times, verified it (unit tier, lint, a Reviewer
  re-check) and logged it the next session.
- **The replay was run before a fidelity audit.**
  - The edited picks ignoring `--source-only` was found after the one replay. It cost a re-run
    and a corrected backtest (16 to 11 of 19).
  - It did not change the conclusion: 2 of 10 either way.
- **The HAT leg assumed the operator writes the queries.** Leg 3 Step 2 said "the operator ...
  writes one query for each". In practice an agent always writes it, and the operator said so.
  The FD switched to blind-agent queries.
- **The quiet-host prerequisite was not attainable.**
  - DD10 planned quiet windows, and the close planned a quiet `gate-release`.
  - The host load stayed around 6-12 from other sessions. The operator: "youre never going to
    get low load".
  - The release gate ran under load, so its timings are reference only.

### Technical
- **`cap.py` is 746 lines**, about 54 under the ceiling. Split it before it takes the next
  feature (stage wiring, or the measured and hits assembly at about lines 550-740).
- **There is a lazy import cycle.** `cap.py` imports `cap_rule` inside two functions (about
  lines 408 and 734), because `cap_rule` imports `cap`'s shared types. Moving `Params`, `Inputs`
  and the shared dataclasses into a small `cap_types.py` removes it.
- **`getattr` shims in production code.**
  - At about lines 552 and 666-671, `cap.inputs` reads `breadths`, `units` and `unmeasured` with
    `getattr` defaults, so that stage tests can pass partial stubs. Leg 1b could not edit their
    assertions.
  - This hides drift in real shapes. Complete stub dataclasses in the tests would let the code
    read the attributes directly.
- **There are two step vocabularies:** `cap.STEPS` (the old path, `params=None`) and
  `cap_rule.RULE_STEPS`, which carries `edited`. They must stay in step until the old path is
  retired.
- **The replay's rules and the gate's rules can drift silently.** The source-only defect was
  this kind of drift. Nothing pins that the replay applies the same filtering to every pick
  source.
- **Accepted wording debt:** "change N of M" counts include items a floor already took, and "area
  floor N of M not reached" reads like a failure. The operator kept both.

### Documentation
- **The history-store redirect pitfall.** `THE_ONE_TEST_HISTORY_DIR` exported to a whole
  `make gate` fails the unit tier's isolation test
  (`test_the_history_store_in_a_test_process_is_not_the_real_one`), correctly. A scratch store
  goes on the browser half only (`scripts/standard_gate.sh`). This tripped the FD in Leg 3, and
  it is documented nowhere.
- **`agents.md` "Capped gate"** should name the replay's pick sources and say that each honours
  `--source-only`.

## Test Metrics

**Source.**
- The numbers come from the flight's `THE_ONE_TEST_NETNS=1 TEST_TIMEOUT=3600 make gate-release`
  (both engines), run 2026-12-10 23:22 to 2026-12-11 00:03 on the tree committed as `a02e229b`.
  Only `missions/` artifacts changed after it.
- **Not quiet:** the start load was 8.68 / 5.80 / 3.39, from other sessions on the host.
- Per the crew file's "operator-deferred timing" rule (the operator: "youre never going to get
  low load"), its counts are reused and **its timings are reference only, not budget readings**.

**Unit tier: 13,933 passed, 16 skipped, 0 failed, in 202.4 s.**
- **Count:** +124 against Flight 3's debrief run (13,809), and +295 against Flight 2's (13,638).
  The new tests come from `test_test_history_cap_rule.py` (37), `test_test_history_survey.py`
  (21, plus the fix pass's 1), and new cases in the resolver, code match, selector, cap, replay,
  gate and runner tests.
- **Skips:** 16 under the network namespace, the same as Flights 2 and 3. There is no new skip.
- **Time:** 202.4 s, against Flight 3's 181.5 s (quiet start) and Flight 2's 216.7 s (loaded).
  It is consistent with the load. The new tests are fast and pure.
- **The quiet unit reading in the fix-pass check** (load 0.4, earlier the same night):
  13,937 passed, 12 skipped (without netns), in 173.7 s.

**Browser: `PARALLEL_RESULT rc=1 total=2247s lanes=26 engines=chromium,webkit
failed=settings-tools`.**
- **The one failure:**
  - `tests/browser/test_flow_admin_tools_editor_library.py::test_a_field_422_goes_on_the_field_and_is_not_repeated`
    failed with `ECONNREFUSED` on the fixture's `POST /api/session/handoff`. The test server was
    not accepting connections, under load.
  - A whole-lane re-run in both engines (load 6.15) passed 174 of 174.
  - The history store has no earlier failure of this test, only this run's flake record.
  - Read as a load flake in the fixture's handoff mint, not in the test. It is worth a squawk
    only if it recurs.
- **Total:** 2,247 s, against Flight 3's debrief `gate-full` of 1,988 s (quiet start), which is
  +13%, consistent with the load. Mission 39 F4's `gate-release` took 2,990 s.
  - The flight changed no app or browser-harness code (`the_one/agents.md` only), so there is
    no regression to explain.
- **The longest lanes:** layout 592 s (budget 780 s), contracts-controls 454 s (540 s), agents
  387 s, routing 382 s, agent-tabs 370 s.
- **Closest to budget:** connectors 184 s of 210 s (88%), and contracts-controls (84%). No lane
  exceeded its budget.
- **Lane budgets:** not measured (no quiet `gate-release`).

**The capped gate (the comparison Flight 3 seeded):**

| Reading | Items | Load | Browser time |
|---|---|---|---|
| Flight 3, quiet | 100 | 0.90 | 80 s |
| This flight, quiet (Leg 2b) | 100 (change 44, query 30) | 0.81 | 64 s |
| This flight, quiet (Leg 2b) | 100 (edited 8) | 0.80 | 68 s |
| This flight, Leg 3 real gate on `862017b3` | 100 | 4.53 | 93 s |

The Leg 3 run is reference only: it was loaded.
- **The cap stage:** `select --cap 100` takes about 3 s warm.

**Redundant tests:** none plainly. The cap tests were rewritten in place (88 lines). Before the
next change there, check whether any replay test still asserts the retired `query` step-2 order.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| The replay was re-run once after the source-only fidelity fix | A Flight 3 defect, inert until edited picks existed, was found after the one run. It was labelled "after the fix, not blind"; the main result was unchanged and the backtest corrected | Yes: audit the replay's pick sources against the gate's rules **before** the one run |
| Blind agents wrote the Leg 3 queries, not the operator | The operator: the query is always agent-written | Yes: a HAT step mirrors who performs the action in production |
| A sanity test of the agent-written input ran inside the HAT | The operator asked, before deciding Step 1 | Yes, as a planning probe (see Recommendation 2) |
| `make gate-release` ran under load | The host never goes quiet (the operator) | Project decision: see the mission debrief |
| Leg 3's real gate ran as `standard_gate.sh` (the browser half) | The FD's first attempt exported the scratch history store to the unit tier, which correctly refused it | Yes: redirect the store for the browser half only (squawk candidate) |
| Leg numbering 1a-2b and 3, but leg files 01-05 | Design-review splits renamed the legs, not the files | No: keep leg names and file numbers equal |

## Key Learnings
- **The ranking was never the constraint; the input and the cap were.** With 24-44 change slots
  against about 2,000 candidates, no order reaches targets at rank 146-535. Only an input that
  carries the agent's knowledge can move them, and the sanity test shows it can.
- **A frozen bar on a single-commit case set measures the set, not the rule.** The old and new
  rules both scored 2 of 10, on different cases. The 10 targets are now fully published (ranks,
  positions, per-query ranks), so they cannot be a held-out set for any redesign.
- **The query helps most on broad changes, and is noise on narrow ones.** On `19fa99cb` (3 files)
  step 2 already had the right tests, and the query spent 30 slots on settings nav and charts. On
  `862017b3` and `e6e57c49` it found what step 2 spread too thinly to reach.
- **Naming files looks stronger than naming functions** for an agent: right file for 6 of 10,
  exact function for 1 of 10. The 5 target files hold only 33 tests, which is affordable within
  100.

## Methodology Observations

1. **An empirical premise about the input went unverified, a second time.**
   - What happened: in the flight skill, Phase 4 (design decisions) and Phase 5b (design
     review), every DD assumed the query is one plain sentence and that ranking was the lever.
     Two review cycles (6 high findings) examined the rank rule only. A 16-second probe in the
     Leg 3 HAT, at the operator's question, showed the input shape was the lever.
   - Expected: Phase 4's own rule ("a DD that rests on an empirical premise should have that
     premise verified before it's locked") applied to the input carried in from the previous
     flight, not only to new premises. Flight 3's Observation 1 was the same shape: an order was
     assumed able to fix overflow.
   - Cost: a flight's design work went into a rule that could not meet the bar, the mission
     criterion stays unmet, and the real direction moves to a follow-up.
   - Plugin 1.2.6.
2. **Leg acceptance criteria were left unticked while the legs were `landed`.**
   - What happened: in agentic-workflow Phase 2 (the leg landing checklist), Legs 02, 03 and 04
     reached `landed` with every criterion unticked. The flight review flagged 03 and 04. Leg 02
     was found only at the flight's Review and Commit step 2, and the FD ticked it against the
     log.
   - Expected: the leg landing step ticks the criteria (Developer or FD), or the review fails a
     `landed` leg with an unticked criterion.
   - Cost: an unreliable status record, and two FD passes to repair it.
   - Plugin 1.2.6.
3. **A fix pass left no flight-log entry.**
   - What happened: in agentic-workflow Phase 2d (fix review issues), the Developer's edits
     landed at 22:09, but the log ended at 22:08, with the findings "to a Developer fix pass".
     The next session's FD had to infer the pass from file times before verifying it. Flight 3's
     Observation 3 (a fix-pass agent stopping early) is the same phase.
   - Expected: a fix pass is not done until its log entry is written; the FD checks for one
     before moving on.
   - Cost: a session of reconstruction, and a Reviewer re-spawn to confirm the pass.
   - Plugin 1.2.6.
4. **The HAT step put the action in the wrong hands.**
   - What happened: in the flight skill, the leg design for a HAT, Leg 3 Step 2 had the operator
     write each query. In production an agent always writes it. The operator corrected this
     mid-session.
   - Expected: a HAT step that exercises an interface uses the caller that will use it in
     production (an agent here), and has the human judge the outcome.
   - Cost: small; a mid-session switch to blind-agent queries.
   - Plugin 1.2.6.
5. **A plan depended on host conditions the project could not supply** (project-side, recorded
   for the sweep).
   - What happened: the flight planned on quiet windows (DD10) and a quiet `gate-release` at the
     close, which is the project's quiet-host rule. The host stayed at load 6-12 from other
     sessions, and the close ran under load at the operator's call. Flight 3's Observation 5 was
     a leg step needing a quiet host.
   - Expected: planning checks that the host can meet the condition, and names a loaded
     fallback.
   - Cost: a wait job that could not succeed, and timings that cannot serve as budgets.
   - Plugin 1.2.6.

## Recommendations
1. **Start the agent-shaped test-selection work as its own project** (Critical).
   - The agent names test files (and optionally functions) with a reason, plus a few keyword
     queries.
   - The project consumes this repo's stores read-only and hands a `--select` file to
     `scripts/run-tests.sh`.
   - The operator has the problem-statement prompt from the alignment session.
   - Re-derive the 30-slot reserve and the file-level cost for the new input; do not carry
     them over.
2. **Build a new, uncontaminated evaluation set before tuning anything** (Critical).
   - Many commits and fix events, not one.
   - A bar fixed before any result.
   - Edited-test picks from the fixing commit excluded by construction.
   - Blind agents that never see the targets.
   - Mutation or fault injection if the history stays thin.
   - The 10 replay cases are spent.
3. **Probe the input before designing the ranking** (Important). In the follow-up's planning,
   run blind-agent probes (queries, named files) over several past ranges first, and design the
   slot allocation from what they show.
4. **Pay down `cap.py` before its next change** (Important):
   - extract `cap_types.py` (removing the lazy import);
   - replace the `getattr` shims with complete stubs;
   - retire `STEPS` and the `params=None` path once nothing needs the old rule.

   Do this in the first flight that touches the cap again. If the follow-up project replaces
   the cap, do it there.
5. **Document the history-store redirect** (Minor; squawk candidate). In `the_one/agents.md`
   "Test history (M40 F1)": a scratch `THE_ONE_TEST_HISTORY_DIR` goes on the browser half
   (`scripts/standard_gate.sh`) only. Exported to `make gate`, it fails the unit tier's
   isolation test, by design.

## Action Items
- [ ] The follow-up project: agent-shaped test selection (Recommendations 1-3). The operator
      holds the prompt.
- [ ] `cap.py` debt: `cap_types.py`, the `getattr` shims, retiring `STEPS` and `params=None`
      (Recommendation 4).
- [ ] The history-store redirect note in `the_one/agents.md` (Recommendation 5): squawk 0503,
      open (routine).
- [ ] The `settings-tools` handoff `ECONNREFUSED` under load: log a squawk on a second sighting
      (look at the warm pool's server-readiness wait).
- [ ] PR #432: review and merge (the operator).
