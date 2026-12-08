# Leg: backtest

**Status**: completed
**Flight**: [Run What the Change Touches](../flight.md)

## Objective

Check the selector against history before it is trusted (DD10). Replay it against:
- recorded cross-lane failures, where a change broke tests in lanes it did not own;
- the last 20 to 30 merged changes on `main`.

Tune the hand rules for any miss, and write a report the operator approves the rule from.
**This leg ends at the operator's approval checkpoint**, and Leg 5 (`gate-tiers`) starts only
after it.

## Context

- Flight DD10 (the backtest is the human checkpoint) and the mission criterion "Selection is
  checked against history before it is trusted".
- Leg 2's selector: `python -m scripts.test_map select --range A..B --json` (see the_one/agents.md
  "Change selector (M39 F1 L2)"). The map is at commit `73ee740a`. Its durations are inflated;
  the selector divides them by 1.13.
- **Older changes translate worse.** A change older than the map commit has its lines
  translated forward through `git diff <base> 73ee740a`. Lines in regions that changed since
  fall back to file level. Older cases therefore over-select, which makes the backtest
  pessimistic about time and safe about misses. Report the share of lines that fell back.
- **Leg 3 has landed.** 26 smoke tests are tagged, one per lane. A smoke-only run took 71 s
  (`selected-smoke`, load 0.45). Check where the selector reads smoke tags from in `--range`
  mode. Historical ranges should get today's smoke set, because that is what a gate would run
  now. If they get the range's own tags (none before this flight), fix that and note it. A real selected run of 15 files
  and 24 smoke nodes took 328 s wall at load 0.87. Use that to sanity-check the estimates.
- **The squashed-commit problem.** In the recorded failures, the breaking source change and
  the pin fixes are often squashed into one commit. A replay of the whole commit would select
  the failing test files trivially, because they changed. The fair question is whether the
  **source-only** part of the change selects the failing tests.
- **Unit-tier failures are out of scope.** The unit tier always runs in full (DD4), so a miss
  only matters for a browser test.

## Inputs

- The selector (Leg 2) and the selected-run mode (Leg 3); the stored map.
- `main`'s first-parent history: `git log --first-parent main` (`73ee740a` is the head).
- Recorded failures, from searching flight logs, debriefs, legs and squawks under
  `missions/3[5-8]-*/`, `sorties/1[0-9]-*` to `sorties/24-*` and `squawks/`. Candidates by grep
  (verify each):
  - `sorties/10-secrets/flight-log.md`: "Part A pins found at G2", 12 pins in `agents`,
    `providers` and `settings` (squawk 0334);
  - Mission 36 Flight 1, 3, 4 and 5 flight logs;
  - Mission 38 Flight 1 and 2 flight logs ("Consumer lists were recalled, not grepped", four
    cases, in the Mission 38 debrief);
  - Mission 35 Flight 2's flight log.
- `scripts/test_map/select.py` and `rules.py` (Leg 2).

## Outputs

- `scripts/test_map/`: a `--source-only` flag on `select`, which drops changed paths under
  `tests/` from the change set before selecting. It is used only for the failure replay, and
  has a unit test.
- `scripts/test_map/backtest.py` (or a `backtest` subcommand): reproducible replays. It reads a
  case list (a small committed data file under `scripts/test_map/`, e.g.
  `backtest_cases.json`) and the PR range list, and writes a markdown report.
- The case list: one entry per recorded cross-lane failure, with:
  - the source;
  - the breaking change's commit range;
  - the failing browser test files, named as they existed then and mapped to today's paths
    through git's rename tracking;
  - a note.
- Rule fixes in `rules.py` for any miss that a rule can fix, each with a unit test.
- The report: in the flight log under "### backtest", and as a standalone file in the session
  scratchpad, which the Flight Director may publish for the operator.
- `the_one/agents.md`: one paragraph in the selector section giving the backtest command and
  the result.

## Acceptance Criteria

1. **Case list (a).** At least the sortie 10 leg 3 part A case and every other recorded case of
   a browser test failing in a lane the change's owning lanes did not cover, from Missions 35
   to 38 and sorties 10 to 24.
   - Each case cites its source (file and section) and its commit range: the merge commit's
     `^1..` itself, or a leg commit if the log names one.
   - A case where the breaking change cannot be isolated from history is listed as
     "unreplayable", with the reason, and not dropped.
   - A case whose failures are unit-tier only is excluded with that reason.
2. **Replay (a).** For each replayable case, run `select --range … --source-only --json` and
   report:
   - the selected files;
   - whether every failing browser test file is selected;
   - the reason that selected each failing file.
   - Target: every failing file selected.
   - A miss is either fixed by a rule change, re-run and shown fixed, or reported with why no
     rule can catch it without selecting most of the suite. The second case triggers the
     flight's divert criterion; see criterion 6.
3. **Replay (b).** The last 25 first-parent merges on `main` (or all of them since
   `2026-11-25`, whichever is more, capped at 30). For each `X^1..X`, report:
   - the subject;
   - FULL or not, with the reason;
   - the selected files and lanes;
   - the smoke node count;
   - the estimated browser time;
   - the estimated standard gate (unit 150 s plus browser);
   - the share of changed measured lines that fell back to file level.
4. **Summary numbers:**
   - the share of (b) whose estimated standard gate is at most 10 minutes;
   - the median and p90 estimated standard gate;
   - the share that is FULL, grouped by reason;
   - the same three numbers split into squawk or release-sized changes and flight or
     sortie-sized changes (by the subject prefix).
   - Compare with today: about 53 minutes for every change.
5. **Rule tuning.** Every rule change made in this leg is listed with the case or PR that
   prompted it and its unit test. Both replays are re-run after the last change, and the report
   shows the final numbers. Do not tune a rule only to shrink a selection unless the backtest
   (a) still passes.
6. **Divert check.** If replay (a) has a miss that no rule can catch without selecting most of
   the suite, say so first in the report, as the flight's divert criterion. The operator then
   decides between the finer rule and "strict shared means full".
7. **Reproducible.** One command (`python -m scripts.test_map backtest`, or as named) produces
   the report from the case list and `main`'s history. It is documented in agents.md.
8. **No regressions.** `THE_ONE_TEST_NETNS=1 make test-unit` passes, and ruff is clean.

## Verification Steps

- Criteria 1 to 4: the report, with every case and PR row, and the summary.
- Criterion 5: unit tests per rule change; the before and after numbers.
- Criterion 7: run the command twice; the outputs match.
- Criterion 8: command outputs.

## Implementation Guidance

1. **Build the case list.** Read each source, not only the grep hits. For each case, find:
   - the failing browser test file names;
   - the commit that introduced the breaking source change.
   Use `git log --first-parent main -- <path>` and the flight's merge commit. If the log names
   a leg or part, look for a separate commit in the branch history
   (`git log <merge>^2 --not <merge>^1`). Squash-merged branches have no inner commits; use the
   merge commit with `--source-only`.
2. **Add `--source-only` and the backtest command.** Keep modules under 800 lines.
3. **Run (a), fix the rules, re-run.** Then run (b) and write the report.
4. **Read the numbers honestly.**
   - For FULL cases, show the triggering path. Harness changes (for example `Makefile`) are
     legitimately FULL, but say how often they occur.
   - Report where file-level fallback inflated a selection.

## Edge Cases

- **A case's failing test file was later deleted or merged.** Mark it "test gone", and treat it
  as passed only if the file it was merged into is selected.
- **A merge commit with no source changes** (docs, debriefs): it selects nothing. It counts as
  a 150 s standard gate.
- **Release commits** (version bump in `the_one/__init__.py`): a module-level change to that
  file. Report what it selects. If it is large, a rule for `__init__.py`'s version line may be
  proposed, but not added without the operator's approval.

## Citation Audit

Written 2026-12-07, while Leg 3 is in flight. The source list comes from a grep of
`missions/35-38`, `sorties/` and `squawks/` for cross-lane failure wording. The Developer
verifies each source. `sorties/10-secrets/flight-log.md` "Part A pins found at G2" is cited
by squawk 0334.
