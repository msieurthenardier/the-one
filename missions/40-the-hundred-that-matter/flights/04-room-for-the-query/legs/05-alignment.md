# Leg: alignment

**Status**: completed
**Flight**: [Room for the query](../flight.md)
**Kind**: HAT, the operator present (DD11). The FD guides one step at a time and spawns no
autonomous Developer for it.

## Objective
Check, with the operator, that the capped gate picks the right tests on real changes. Tune
inside DD11's limits, and record every outcome with its before and after picks.

## Context
- **The rule is live** (Legs 1a-2b): floors (the conditional area floor), the change's own
  edited tests (`EDITED_MAX` 20), step 2 by specificity (`BROAD_LINE` 50, one function per file
  per pass), 30 slots reserved for the query, and score on FULL.
  - Every capped gate prints `capped:` and `left out:`.
  - The replay caught **2 of 10 against a bar of 7 (FAIL)**. It goes to the operator here, with
    its contribution table (DD9): 7 of the 8 misses sit at step-2 rank 146-535 in a pool of
    2,238, with 24 change slots.
  - The blind checks pass. The backtest is 11 of 19 (the old rule: 7; a pre-fix 16 counted
    hindsight edited picks). The quiet readings are 64 s and 68 s.
  - **The post-fix replay** (once, after the Leg 2b source-only fix) is unchanged at 2 of 10.
- **Two wordings to read together** (DD8 allows variation):
  - `in-file 2,106 of 2,106`: the cap filled before the in-file step got any slots;
  - `area floor 11 of 13 not reached`: an area's floor test runs only when the change reaches
    it.
- **Inline (FIX):** the DD6 constants, the floor list and the reason or left-out text.
  **Structural (FEATURE):** a new step, a different order or a CSS-to-area mapping. These go
  through the fix-vs-feature gate (a scoped design review) or to a later flight.
- **The apparatus:** `select --cap 100 --explain --query=...` is read-only and light. Run it on
  a fresh `cp -a` of `f4snap`, Chromium unless the selector asks for both, the store hash
  checked. The one real `make gate` runs on the working tree or a range the operator picks.

## Steps (state transitions)
1. **[the result] -> [the operator's read].** The FD presents:
   - the replay result and its contribution table, beside the 2-of-10 baseline;
   - the blind checks, the backtest and the quiet readings.

   The operator decides what the miss means for the mission's criterion. It is recorded
   verbatim.
2. **[candidate changes] -> [3-5 chosen].** The operator picks 3-5 real changes (ranges or a
   working-tree diff) and writes one query for each. Recent first-parent merges are offered as
   a menu; the operator may pick anything.
3. **For each change: [explain] -> [operator verdict].**
   - Run `select --cap 100 --explain --query=...` and present:
     - the `capped:` and `left out:` lines;
     - the edited picks;
     - the first change picks and their tiers;
     - the query picks;
     - and what the operator expected to see but was not picked.
   - **Assertions per state:** the picks are under the cap, every pick has a reason, the query
     picks are present (30 unless the query fell short), and there are no warnings beyond the
     two expected ones (the map commit is not an ancestor; the store is newer than the base, on
     a past range).
   - **Verdict:** keep, or change. A change is a FIX applied inline (its before and after picks
     recorded), or a FEATURE routed through the gate.
4. **[one real gate].** `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` on a change the operator
   chooses. Read its `capped:`, `left out:`, engines and outcome lines together.
   - The gate is never run concurrently with another test run. It is not FULL unless the
     change is a harness one.
5. **[wording].** The operator keeps or rewords the `left out:` parts above. A rewording is a
   FIX: a Developer applies it, with its tests, and the step is re-checked.
6. **[close].** The flight log records:
   - every change, its query and verdict, and every FIX with its before and after picks;
   - every FEATURE routed elsewhere;
   - and the operator's statement on the mission criterion "the query decides real picks on
     app-code changes".

## Acceptance Criteria
- [x] The operator read the replay result and its contributions, and their decision is
      recorded.
- [x] 3-5 real changes were read with `--explain`, each with a query, and the operator's
      verdict is recorded for each.
- [x] One real `make gate QUERY='...'` ran, and its lines are in the flight log. (The browser
      half ran as `standard_gate.sh`, after an apparatus error on the first attempt; see the
      flight log.)
- [x] Every FIX has its before and after picks, its tests, and a re-check. Every FEATURE is
      routed (a design review, a squawk or a later flight). (No FIX was made. One FEATURE, the
      agent-shaped gate input, is routed to a follow-up.)
- [x] The operator's statement on the criterion "the query decides real picks" is recorded.

## Edge Cases
- **A FULL change picked by the operator** has no edited or change picks. Say so before
  running it, and offer an app-code change beside it.
- **A constant changed here** changes the survey's numbers. Re-run `survey --checks` on a
  fresh copy after the change. The replay is **not** re-run for tuning (DD9): if the operator
  asks for it, it is run once, labelled "after alignment, not blind".
- **The working tree holds this flight's harness edits**, so a working-tree gate is FULL. Use
  ranges for app-code readings.
