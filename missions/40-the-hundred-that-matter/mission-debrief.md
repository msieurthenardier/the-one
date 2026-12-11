# Mission Debrief: The hundred that matter

**Date**: 2026-12-11
**Mission**: [The hundred that matter](mission.md)
**Status**: completed
**Duration**:
- 2026-12-09 to 2026-12-11. Escalated from Sortie 25 on 2026-12-09.
- Flights 1-3 merged (#426, #427, #429). Flight 4 is landed and completed on
  `flight/04-room-for-the-query` (PR #432, awaiting merge).

**Flights Completed**: 4 of 4
**Plugin version**: mission-control 1.2.6

## Outcome Assessment

### Success Criteria Results
| Criterion | Status | Notes |
|-----------|--------|-------|
| Every browser test has a record (description, duration, history, score) that keeps in step with adds, edits, removals and renames | **Met** | Flight 2. Lazy-sync catalog; history follows moves and light edits. |
| Every local gate and lane run records its failures and fixes; a one-time transcript backfill | **Met** | Flight 1. The backfill ran and was deleted. The unit tier does not record, by design. |
| A score counts real catches (flakes and test fixes against it); a report lists tests with no real catch | **Met, thin data** | Flight 1. With few recorded full runs, about 3,275 of 3,285 tests are candidates. The list is not yet decision-grade. |
| An agent describes a change in plain words and gets back the tests that check it, ranked, offline | **Met** | Flight 2 as a capability. In Flight 4 the query decided real picks on 3 of 4 real changes (the operator's statement). |
| A local gate runs at most 100 browser tests in floor, code, query order, each with its reason, logged | **Met** | Flight 3. Flight 4 extended it: edited picks, 30 query slots, a `left out:` line. |
| Replayed over real catches, the capped selection includes the failing test in ≥ two thirds of cases | **Not met (accepted)** | 2 of 10 under the Flight 3 rule, and 2 of 10 under Flight 4's frozen rule, against a bar of 7. The operator accepted both. All 10 cases come from one commit pair. |
| The browser part of a local gate takes under 5 minutes on a quiet host | **Met** | Flight 3 took 84 s; Flight 4 took 64 s and 68 s. |
| The full and release gates still run the whole suite, unchanged, pinned by a test | **Met** | Flight 3 added the pin (`tests/test_standard_gate.py`). Flight 4's `gate-release` ran all 26 lanes in both engines. |

### Overall Outcome
- **The outcome landed.** The standard gate went from "nearly all 5,468 items" to at most 100,
  each with a reason, in about 1-1.5 minutes of browser time. It rests on a failure history, a
  searchable catalog and per-test code records. `gate-full` and `gate-release` remain the safety
  net, as the mission intended.
- **One criterion failed, and the reason is now understood.** It is a measurement-design limit
  as much as a rule limit:
  - the 10 replay cases come from a single fix;
  - step 2's pool (about 2,000 candidates on a broad change) dwarfs the cap.
- **The outcome shifted at the end.** The mission framed the query as plain words an agent
  writes, and designed for one sentence. Flight 4's alignment session showed that the query's
  caller is always an agent, which knows far more than one sentence carries.
  - A blind-agent probe moved the targets from rank 133-632 to rank 1-137, and named the right
    files for 6 of 10.
  - The operator routed an agent-shaped test-selection redesign to a follow-up, likely its own
    project that consumes this repo's stores.
- **The operator's retrospective:** "Nothing major" to change if starting over, and the level of
  autonomy and check-ins was "About right".

## Flight Summary
| Flight | Status | Key Outcome |
|--------|--------|-------------|
| 1. Failure history | completed (#426) | An append-only failure store written by gates and lanes; the transcript backfill (run, then deleted); flake labels, durations, scores and the report. Survived a WSL crash mid-fix-pass. |
| 2. The test catalog and search | completed (#427) | A record per test, kept in step with renames; AST descriptions; offline `search` over `potion-retrieval-32M`; freshness tags on code records. |
| 3. Picking and running the hundred | completed (#429) | The 100-item cap with reasons; the floor marker; the per-test code match; `make gate QUERY=`; a fallback that never runs the full suite; the replay at 2 of 10. |
| 4. Room for the query | completed (PR #432) | The `rank()` split (byte-identical); the specificity budget; edited picks; 30 query slots; the conditional floor; `left out:`; parameters frozen from a 43-range survey; the replay still 2 of 10; the alignment session and the agent-input finding. |

**The pattern across flights:**
- Flights 1 and 2 (building stores) went smoothly. Their risks were engineering ones, and
  design review caught them.
- Flights 3 and 4 (selection quality) struggled against the same wall twice: the cap against a
  flood of step-2 candidates, measured on a narrow case set.
  - Flight 3's debrief named the overflow.
  - Flight 4 budgeted for it.
  - Neither could reach targets ranked in the hundreds.

## What Went Well
- **Evidence discipline.** The mission's measurements are honest numbers, including the
  failures:
  - pin, freeze, then run once (store hashes, frozen snapshots, `REPLAY_RULES` printed);
  - parameters frozen from a survey before any replay;
  - "not blind" labels;
  - the held-back baselines.
- **Byte-identical proofs before behaviour changes** (Flights 2 and 4). Refactors landed with no
  doubt about regressions.
- **Durable, simple stores.** A single `O_APPEND` write per allow-listed record survived a host
  crash. The catalog's lazy sync (about 0.05 s when unchanged) removed a whole class of staleness
  bugs without a daemon.
- **Every pick carries a reason.** `capped:` and `left out:` lines, plus the run record's `query`,
  `items` and `candidates`, make the gate's choices auditable.
- **The alignment session used blind agents and real changes.** It turned a failed bar into a
  clear direction, at almost no cost.
- **Autonomy was well calibrated** (the operator: "About right"). ATC and the FD carried the
  routine; the operator decided scope, parameters and the criterion.

## What Could Be Improved
- **Confirm who the real caller is before designing an input.** The query was framed for a human
  writer and stayed one sentence through two flights. The real caller, an agent, surfaced only
  in Flight 4's HAT. A planning probe of real agent input would have redirected Flights 3 and 4.
- **Build the evaluation set before the bar.**
  - Flight 1's debrief already said all 10 cases came from one fix.
  - The bar stayed at 7 of 10 on them for two flights.
  - A bar on a single-commit set measures the set, not the rule.
- **Verify the premise behind a DD before locking it.**
  - Flight 3 assumed a step-2 order could fix overflow.
  - Flight 4 assumed the one-sentence input was fixed.
  - Cheap probes existed both times: the step-2 size, and a blind agent.
- **Fix passes and landings drop bookkeeping.** Fix passes ended without their gate or their log
  entry (Flights 1, 3, 4). Legs landed with criteria unticked (Flights 1, 4). Each needed an FD
  reconstruction.
- **The quiet-host rule was never satisfiable.**
  - The host runs at load 6-12 from other sessions.
  - Every timing criterion and budget reading waited for windows that rarely came.
  - The operator's decision (2026-12-11): **accept loaded readings**.

## Lessons Learned
- **Technical:**
  - The cap, not the ranking, is the binding constraint on broad changes: 24-44 change slots
    against about 2,000 candidates.
  - On narrow changes the code match already finds the right tests, and a query adds noise.
  - Naming files is a stronger agent signal than naming functions: right file for 6 of 10,
    exact function for 1 of 10.
- **Process:**
  - A HAT should put the action in the hands of its real production caller, with the human
    judging.
  - A replay needs a fidelity audit (are its pick sources filtered like the gate's?) before its
    one run.
- **Domain:**
  - "A test that never fails is not a good test" needs many full runs before the score means
    anything. With about 3 recorded full runs, nearly every test is a deletion candidate.
  - Deletion stays out of reach until the history grows, and CI's history (the GitHub Actions
    sortie) will help.

## Reusable Patterns
Candidates for `the_one/agents.md` "Project Conventions":
- **Pure rule, orchestrator, renderer.** The rule stays switched off (`params=None`) until the
  leg that turns it on, with a byte-identical proof at the split.
- **Pin, freeze, run once**, with frozen rules printed in the output and a "not blind" label
  when targets are known.
- **An append-only store with allow-listed fields and one checked write.**
- **Lazy-sync readers instead of daemons**, with freshness tags where stale means unknown, not
  wrong.

## Documentation Updates
- **The quiet-host rule** in `CLAUDE.md` ("Host policy ... Quiet-host rule (squawk 0259)"), in
  `the_one/agents.md` "Browser test lanes, budgets and run policy", in `scripts/run-tests.sh
  --help` and in the debrief crew file's "Test metrics" section. Rewrite it to accept loaded
  readings, recorded with their load (the operator's decision, 2026-12-11).
- **`the_one/agents.md` "Test history (M40 F1)":**
  - the scratch-history-store redirect (squawk 0503);
  - unit-tier runs do not record.
- **A store contract** (the Architect), before the follow-up project reads these stores. One
  section names the supported read surface:
  - the failure and run JSONL;
  - the catalog;
  - `vectors.npz`;
  - the per-test store;
  - the `# capped` / `--select` grammar;
  - their versions, and that `DESCRIPTION_VERSION` keys the embeddings.

## Methodology Feedback

### Local fixes (this project's own files)
- **The quiet-host dependency** (Flight 3 Observation 5, Flight 4 Observation 5). This rule is
  the project's, not the methodology's. The operator chose to accept loaded readings; the
  rewrite is an action item below.
- **The fix pass's mandatory gate cost** (Flight 2 Observation 3: about 35 minutes for a two-line
  fix). This is the project's crew-file gate mandate. Flight 3's `make gate` cap (about 1.5
  minutes) largely resolves it. No further change.

### Local lessons
- **`gh pr ready` refused by the harness** (Flight 3 Observation 4). It worked in Flight 4, so it
  is a harness or classifier behaviour, not the methodology.
- **Debrief metrics across an engine-default change** (Flight 1 Observation 5). A one-off of
  Mission 39's engine switch.

### Methodology observations (restated from the flight debriefs; count each occurrence once)
1. **Fix-pass agents end before their work is complete.**
   - Skill: agentic-workflow, Phase 2d (Fix Review Issues).
   - **Recurrence: 3 of 4 flights.**
     - Flight 1, Observation 2: it signalled before its gate ended.
     - Flight 3, Observation 3: it stopped with its gate still running, and there was no log
       entry.
     - Flight 4, Observation 3: its edits were made with no log entry.
   - Expected: a fix pass is done only when its gate has finished and its log entry exists, and
     the FD checks both before moving on.
   - Cost: FD reconstruction each time; about 70 idle minutes in Flight 3; a Reviewer re-spawn in
     Flight 4.
   - Plugin 1.2.6.
2. **Legs reach `landed` with acceptance criteria unticked.**
   - Skill: agentic-workflow, Phase 2 (the leg landing checklist).
   - **Recurrence: 2 of 4 flights** (Flight 1, Observation 4; Flight 4, Observation 2). Flight 2's
     Observation 2 records a prompt-level workaround that held; Flight 4 did not carry it.
   - Expected: the landing step ticks them, or the review fails a `landed` leg with an unticked
     criterion.
   - Cost: an unreliable status record, and FD repair passes (two in Flight 4).
   - Plugin 1.2.6.
3. **An empirical premise behind a design decision was not verified before it was locked.**
   - Skill: flight, Phase 4 and Phase 5b.
   - **Recurrence: 2 of 4 flights.**
     - Flight 3, Observation 1: an order assumed to fix overflow.
     - Flight 4, Observation 1: the one-sentence input carried in unexamined.
   - Expected: Phase 4's own rule ("verify an empirical premise before locking the DD") is
     applied to premises inherited from earlier flights, with a cheap probe.
   - Cost: the replay criterion unmet across two flights, and the real direction moved to a
     follow-up.
   - Plugin 1.2.6.
4. **A debrief Developer reports stale or mis-cited figures.**
   - Skill: flight-debrief, Phase 2.
   - **Recurrence: 2 of 4 flights.**
     - Flight 2, Observation 4.
     - This debrief's Developer cited Flight 3's browser total as 1,912-1,967 s, where Flight 3's
       debrief says 1,988 s. The FD corrected it in the Flight 4 debrief.
   - Expected: the Developer quotes prior figures from the prior debrief verbatim, with the
     section.
   - Cost: FD cross-checking; a wrong delta if it is missed.
   - Plugin 1.2.6.
5. **Single occurrences** (recorded for the sweep; see each flight's debrief):
   - a review brief added a requirement (Flight 1, Observation 1);
   - no resume-after-crash procedure (Flight 1, Observation 3);
   - leg design reviews found flight-level gaps (Flight 2, Observation 1);
   - the checkpoint came after the decision (Flight 3, Observation 2);
   - a HAT put the action in the wrong hands (Flight 4, Observation 4).

## Recommendations
1. **Start the agent-shaped test-selection project** (Critical).
   - Write this repo's store contract first: the read surface, versions, a read-only or export
     path, and the `--select` grammar.
   - Keep the guard rails here: the cap, the security floor and the full-suite pins stay enforced
     by `run-tests.sh` and the gate. The selector proposes; this repo clamps.
2. **Give that project an uncontaminated evaluation set before any bar** (Critical):
   - many fix events across commits;
   - blind agents;
   - the fixing commit's own test edits excluded;
   - the bar fixed first.

   The 10 replay cases are spent and serve only as a baseline (2 of 10).
3. **Rewrite the quiet-host rule to accept loaded readings** (Important; the operator's
   decision). Record the load with every timing, and re-derive lane budgets from loaded
   `gate-release` runs with a stated margin.
4. **Pay down `cap.py` before its next change** (Important):
   - `cap_types.py` (removing the lazy import);
   - complete test stubs instead of `getattr` shims;
   - retire `STEPS` and `params=None`.
5. **Let the history grow before deleting tests** (Minor, a standing note). Revisit the deletion
   candidates once CI adds full-run history.

## Action Items
- [ ] **Follow-up project:** agent-shaped test selection (Recommendations 1 and 2). The operator
      holds the problem-statement prompt from Flight 4's alignment session.
- [ ] **The store-contract section** in `the_one/agents.md`, before the project reads the stores
      (Recommendation 1).
- [ ] **The quiet-host rule rewrite** (Recommendation 3): `CLAUDE.md`, `the_one/agents.md`,
      `scripts/run-tests.sh --help` and the debrief crew file.
- [ ] **Squawk 0503** (the history-store redirect note): open, routine.
- [ ] **`cap.py` debt** (Recommendation 4): with the next change to the cap.
- [ ] **`make test-map` on `main`** after PR #432 merges (the CLAUDE.md upkeep rule after a
      mission lands).
- [ ] **Merge PR #432** (the operator).
- [ ] **`/mission-control:routine-maintenance`** at this mission boundary, when the operator
      chooses.
