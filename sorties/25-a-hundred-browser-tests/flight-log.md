# Flight Log: The hundred that matter

**Flight**: [The hundred that matter](flight.md)

## Summary
Charter agreed 2026-12-08 (operator), with one revision and one added principle. The first
draft had the operator approve every deletion. The operator asked instead for a way to tell which
tests matter, now and later, and added a principle: "a test that never fails is not a good test."
The operator then pivoted from deleting to a per-run selection of at most 100 ("The hundred
that matter"). ATC relayed the failure-store direction on 2026-12-09.

Flight design ran four Architect cycles, two on the deletion design (the second stopped) and two
on the selection design, all incorporated. The flight has three legs. **The operator approved
the spec on 2026-12-09 (`ready`)** and keeps `cleanupPeriodDays` at 30, accepting the loss of
older transcripts.

### Flight Director Notes
- Qualification (2026-12-08): one outcome (a 100-test browser suite chosen by a rule), one
  cluster of decisions (counting, the scoring rule, the keep rule), one flight, nothing new
  built beyond a local dev tool. No active mission covers it. Retiring Mission 39's tooling is
  a second cluster, so it goes to a follow-up sortie, after this one is measured (Mission 39
  debrief order).
- Operator answers: 100 counts collected items with WebKit included; a WebKit slice of
  about 10-15 within the 100; a reserved security floor; cut only, tooling later.
- Charter revision (operator): approve the rule, not each deletion; score tests from failure
  history; record outcomes from now on. Principle added: a test that never fails is not a good test.
- Planning findings:
  - The contract-test guard needs 60 factories x a browser test (DD8).
  - An empty lane fails a parallel run (DD9).
  - Transcripts reach back only to 2026-11-08 (30-day cleanup), so Leg 1 imports first.
  - 468 of 3,285 browser test functions appear as FAILED in that month.
- Operator ruling on DD8 (2026-12-08): "retire the rule, only test one or two of the vanguard
  ones". DD8 updated.
- Failure sources (operator question): transcripts are the only per-test record of the past
  month (CI down, junit in temp dirs). Squawks that name flaky tests are added as a secondary
  flake source for Leg 1. The gate history recorded from now on is the lasting source.
- **Concourse abandoned (operator, 2026-12-08).** CI moves to GitHub Actions on PRs and pushes
  to `main` (the repo is public, so standard runners are free). That is a separate sortie,
  flown **after** this one, so the browser job runs the suite of at most 100. It also settles
  Mission 39's DD10: `gate-full` returns to Chromium only once GitHub runs the browser job.
  No change to this sortie's scope.
- **Pivot (operator, 2026-12-08): select, don't delete.** The operator asked for a mechanism
  that picks at most 100 of the most relevant tests per run, instead of deleting. Follow-up
  rulings:
  - the full suite runs in CI on every push to `main`, and until then in `gate-full` and
    `gate-release`;
  - tests with no catch are reported now, and deleting them is decided later;
  - the revised charter, "The hundred that matter", is agreed;
  - this sortie flies **before** the GitHub Actions sortie (operator's order, against the FD's
    recommendation to do CI first).
- Flight re-designed in place, since nothing has flown.
  - Kept: history and scoring (DD2-DD5), with cycle-1 fixes.
  - Dropped: deletion, the ledger, contract-rule retirement, empty-lane handling.
  - Added: capped ranked selection, the floor as the re-scoped smoke marker, three balanced
    children, and a floor-only fallback.
  - The FD made two calls: WebKit follows Mission 39's engine rule (no fixed slice), and the
    folder keeps its slug (the shell-write hook blocks `mv` under `sorties/`).
  - The cycle-2 Architect review of the deletion design was stopped; a fresh review of the
    selection design follows.
- **Cycle 3 Architect review (selection design): approve with changes, all incorporated** (see
  flight.md "Design Review").
  - The Architect's split of Leg 2 makes **three legs**, one over the sortie's soft limit of two
    plus an optional HAT.
  - Still one cluster of decisions (how the 100 are chosen), so the FD recommends three legs
    over escalation. Raised with the operator.
- FD calls in this pass:
  - step 4 (by score) runs only when the selector returns FULL, and running it on every gate is
    put to the operator at the checkpoint;
  - the floors run when today's smoke trigger fires;
  - the crash fallback runs the floor, never the full suite;
  - a second review pass of the selection design (cycle 4) runs, since the changes were
    substantive.
- **Cycle 4 Architect review: approve with changes, all incorporated.** This is the second and
  last pass allowed for this design.
  - Three high findings were fixed: a third step-3 group, a marker-driven fallback, and no
    score leak into the backtest.
  - Three legs kept, with the `# capped` runner moved into Leg 2.
  - The spec waits for the operator's approval (three legs) and the retention answer before
    `ready`.
- **Operator direction via ATC (2026-12-09): no failure history from transcripts.** It asked
  for a compact store, written by gate and lane runs, with a one-time transcript backfill and
  then no transcript reads. Scoring and the backtest read the store, keeping the leakage fix.
  - Applied:
    - DD3 is now a failure store (`failures.jsonl`) of failure and resolution records, with no
      pass records, plus a separate `durations.json`.
    - Recording covers `--parallel` and `--lane` runs, and classification happens at record
      time.
    - `backfill-transcripts` runs once in Leg 1 and is deleted in Leg 3.
    - DD4, DD5, criterion 2, the Constraints and the legs are updated to match.
  - FD calls:
    - JSON lines over SQLite, to match the existing stores.
    - The report drops "last picked", since there are no pass records.
  - Existing records checked first; none is usable:
    - GitHub `test.yml` last ran on 2026-06-17, and its logs have expired.
    - Concourse's history is in its stopped database.
    - `run-tests.sh` junit lives only in `mktemp` folders (115 files, 3 days, no commit).
    - Squawks and flight logs name about 100 tests in prose.
  - **Not done: setting `cleanupPeriodDays` to 365.** ATC also asked for this, but it changes
    the operator's Claude Code settings, so it waits for the operator's own answer. A peer
    session's message cannot authorize a settings change.

---

### Escalation (operator, 2026-12-09)
- **Criterion failed: 2 (one cluster of design decisions).** After approval, the operator asked
  for a store with a row for every test, not only failures, "almost like a semantic search".
  - A per-test catalog (schema, descriptions, embeddings with the bundled static model, how
    similarity is weighed against coverage, a query tool) is a second, independent cluster.
  - The sortie also surfaced two gaps: the per-test usage store goes stale, and failures alone
    cannot tell "never failed" from "never ran".
- **Decision:** escalate to a mission while the sortie is `ready`, with no code written. Mission
  planning (`/mission-control:mission`) is seeded with this charter. The approved design becomes
  the mission's flights: catalog and history, the capped gate, semantic search.
- This sortie does not fly. Its artifacts stay as the record of the escalation, and the mission
  links back here.
- The mission is [Mission 40: The hundred that matter](../../missions/40-the-hundred-that-matter/mission.md).
  - This sortie's DD2-DD5 seed its Flight 1 (failure history).
  - Its DD1 and DD6-DD13 seed Flight 3 (picking and running the hundred).

## Leg Progress

---

## Decisions

---

## Deviations

---

## Anomalies
