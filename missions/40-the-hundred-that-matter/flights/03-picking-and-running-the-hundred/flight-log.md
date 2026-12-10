# Flight Log: Picking and running the hundred

**Flight**: [Picking and running the hundred](flight.md)

## Summary
Planning (2026-12-09), on branch `flight/03-picking-and-running-the-hundred` from main
`8d2555d2`.

### Flight Director Notes
- **Planning started at ATC's prompt** after PR #427 (Flight 2) merged. Main already had Flight
  2 ticked in the mission and squawks 0490-0492 logged.
- **Inputs:**
  - Sortie 25's DD1 and DD6-DD13;
  - Flight 1's debrief (replay breadth, classifier version, a missing run record is not a
    pass);
  - Flight 2's debrief:
    - select on files or a union;
    - a rule for the about 35% of tests with no per-test record;
    - a non-CLI API;
    - squawk 0491.
- **Measured at planning:**
  - **Real catches:** 10 `catch` resolutions, all from one fixing commit (`0163769d`, 44 files)
    and one failure commit (`3aa9ea94`, dirty), in 5 chats files.
  - **Other resolutions:** 1,143 authoring, 274 unknown, 2 change, 1 infra (backfill); the live
    store adds 12 flakes.
  - **Durations:** 5,474 items, mean 1.16 s, median 0.45 s.
  - **No full-suite pin:** no test pins that `gate-full` or `gate-release` run the whole suite.
- **Operator answers (planning, 2026-12-09):**
  - the 10 real catches carry the 2/3 bar, with their breadth printed; the backtest is
    reported alongside;
  - pick order: floors, code, query, then score on FULL only; no query skips the query step
    with a warning;
  - a query picks top files, then their best functions;
  - the Developer writes the query per leg and fix pass through `make gate QUERY`, and the
    Reviewer checks it.
- **FD calls (planning):**
  - squawk 0491 (the selector rule) is bundled into Leg 1, as a shared surface every leg
    changes; squawks 0490 and 0492 stay open (different surfaces);
  - three legs, as in Sortie 25, with the runner and the replay in Leg 2 so the checkpoint has a
    real time and a real replay;
  - a query alone never makes a docs-only gate run browser tests.
- **Design review cycle 1 (Architect, Opus): approve with changes**, 5 high, 9 medium. All
  incorporated; the list is in flight.md's Design Review. Three answers came from the operator:
  - weak code-match picks are ordered by the query;
  - harness changes are capped, with a printed `gate-full` instruction;
  - a local ref and a case snapshot keep the replay's commit (its reflog entry expires about
    2026-12-20).
  - **FD calls:**
    - the resolver runs on FULL over measured files;
    - freshness takes precedence, with an explicit base;
    - added files give no per-test hit (the leaky rule is a sensitivity row);
    - the replay is source-only;
    - the cap stage lives in `scripts/test_history/cap.py`, imported lazily;
    - `standard_gate.sh` goes in HARNESS;
    - Leg 1 is split, so there are four legs.
  - The changes are substantive, so cycle 2 follows.
- **Design review cycle 2 (Architect, Opus): approve with changes**, 1 high, 7 medium. Its
  probes found that on a broad change the measured hits alone overflow the cap (about 680
  fresh functions on the replay range; the targets rank 63-434 by hits).
  - **Operator:** build both step-2 orders (`hits` and `query`) and choose at the checkpoint
    from each target's rank.
  - Everything else was incorporated, as flight.md's Design Review lists. The runner mode and
    the run record moved to Leg 2, which leaves Leg 3 as the query and the replay.
  - The review closes at two cycles. The spec goes to the operator for approval.
- **Approved** (ATC, for the operator, 2026-12-10): the spec is `ready` and cleared to fly.

## Leg Progress

## Decisions

## Deviations

## Anomalies
