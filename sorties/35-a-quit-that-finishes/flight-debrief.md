# Flight Debrief: A quit that finishes

**Date**: 2026-12-23
**Flight**: [A quit that finishes](flight.md)
**Status**: landed (debriefed on the branch, PR #462)
**Duration**: 2026-12-23 (one day, charter to landing)
**Legs Completed**: 1 of 1 (`bound-both-waits`)
**Plugin version**: mission-control 2.0.0

Sources: the flight log and spec; a Developer interview and an Architect design review (both Sonnet, read-only); the Flight Director's reading of the Windows logs. No operator interview: the log holds every ruling.

## Outcome
Both reported hangs are fixed. The outcome, "gone within seconds, on every system", is met for the cases we know, not for all.

| Charter criterion | Result | Note |
|---|---|---|
| A stuck connection does not hold the quit | Met | 5-second limit in the desktop app and `serve`. Shown in a forced state only; no connection reset happened in either Windows build. |
| A leftover thread does not keep the app alive | Met on Linux | The timer ended a real hang in 6 of 24 window checks, across three versions of it. Windows and macOS are not covered. |
| An ordinary quit is unchanged | Met, after a correction | The first version made Windows quits slower. Final: 4.8 s, against 5.3 to 6.9 before. |
| The packaged app passes | Met | Linux: 12 of 12, then 4 of 4 and 8 of 8 after changes. Windows: 12 of 12. |

Still possible: when the shutdown steps run past 60 seconds, a Linux quit can take about 120 (it had no limit before). Windows and macOS have no limit on that last wait, as before.

**Was a sortie the right vehicle?** Yes, with one leg. It needed a choice about what a quit may cut off, and the reviews found two serious problems (below). A squawk would have had neither review of the design.

## Findings

**What worked**
- **Forcing each hang in a small script before writing the plan.** It confirmed both causes and replaced the first idea for the timer, which would have cut ordinary quits short.
- **The design review** found that an existing test would have let the timer kill the test run and report success.
- **The code review** found that a late index save could be cut off. The timer now allows 60 seconds in that case.
- **Reading the logs of a build that had passed.** That is how the slower Windows quits were found.

**What did not**
- **The timer was put on every system for a fault seen on one.** On Windows it fired on all 6 ordinary quits, and `quit --wait` took 10.3 s. It cost one extra Windows build, one gate and one round of diagnosis.
- **"It takes no longer" had no number.** The spec named no baseline and no place to read it, so no check could fail. The Windows script passed 12 of 12.
- **A mark of "unverified" led to nothing.** The Citation Audit said of the timer on Windows: "if it cannot run, an exit there is as today". It never asked what happens if it runs and does harm.
- **The packaged checks cannot see a slow quit on any system.** Windows logs no duration, macOS allows 70 s, and Linux allows 15 s. The Linux check does not confirm that the server finished, either (squawk 0551).

**Not explained**
- Why Windows quits slowed with the timer. `pythonnet`'s exit step is slow, but nothing in its source waits for a sleeping thread. Closed for now; reopen before any forced exit on Windows is proposed.

**Technical debt**
- `desktop/exit_timer.py` borrows `flush_log_handlers` from `macos_dock.py`, though it runs only on Linux.
- A few overlapping tests in `tests/test_desktop_exit_timer.py`: two child processes that repeat others, and 9 cases where 5 would do.
- A knowledge base delete cancelled in mid-change can leave a stale index or a stopped worker until restart. Accepted; the index can be rebuilt.

**Test metrics** (reused from the last standard gate, on the tree committed as `c302bde6`; only `sorties/` and `squawks/` changed after it)
- Unit: 14,910 passed, 17 skipped, 294 s. Sortie 34's last gate: 14,874 and 17. This flight's earlier gates ran in 222 s and 198 s with nearly the same tests, so the 294 s is not explained by added tests. Watch it.
- Browser: 100 items in Chromium, `PARALLEL_RESULT rc=0 total=93s lanes=3 failed=-`. Lane budgets: not measured. No flakes.

## Methodology Observations
Plugin version 2.0.0 throughout.

1. **A success criterion can be written with no way to measure it.** (Skill: sortie step 2, and flight design.)
   - What happened: "An ordinary quit is unchanged. It takes no longer" went through the charter, the design review and the leg with no number, baseline or check.
   - Expected: a criterion that says "unchanged" or "no slower" names its baseline and where it is read, on each system it covers.
   - Cost: a regression that passed its check and was found by chance reading; one extra build, gate and review.
2. **"Unverified" in the Citation Audit has no consequence.** (Skill: flight, Citation Audit.)
   - What happened: the row with the real risk was marked unverified, with a harmless reading beside it, and the work went on.
   - Expected: an unverified row about something that can do harm says what happens if it is wrong, and is either tested first or left out of that system.
   - Cost: as above.

## Action Items
- [ ] Squawk 0551: the packaged checks do not notice a slow quit (servicing, routine). Do it before the next change to start-up or quit.
- [ ] Squawk 0552: a Windows quit could hang on the same leftover thread (defect, routine; deferred until `pywebview` moves or a hang is seen)
- [ ] With the next change to `tests/test_desktop_exit_timer.py`: drop the overlapping cases
- [ ] Next release: run the macOS lifecycle check, since the 5-second limit has not run on a Mac
- [ ] Next sortie, as planned in sortie 34's debrief: `mcp` 2.4
