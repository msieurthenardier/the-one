# Flight Debrief: Run What the Change Touches

**Date**: 2026-12-08
**Flight**: [Run What the Change Touches](flight.md)
**Status**: landed
**Duration**: 2026-12-07 - 2026-12-08
**Legs Completed**: 6 of 6 (planned 5; `selector-tuning` added after the backtest checkpoint)
**Plugin version**: 1.2.5

## Outcome Assessment

### Objectives Achieved

`make gate` is now the standard gate: the unit tier in full, then only the browser tests the
change touches, plus a 26-test smoke set. It falls back to the full suite for:
- harness changes;
- unmapped paths;
- a missing or unreadable map;
- a selector crash. The gate decides on the selector's exit code, never on the file.

`make gate-full` is the old gate, for a mission's end, a release and lane budget readings.

The machinery:
- a local usage map (`make test-map`, under the git common dir, never committed), recorded
  with coverage.py and V8 precise coverage, with tree-sitter ranges;
- a selector with hand rules, line-to-function resolution and fail-safes;
- `run-tests.sh --select`;
- a reproducible backtest.

The gate tiers are documented in CLAUDE.md, `the_one/agents.md` ("Gate tiers (M39 F1)"), both
crew files, the README, CONTRIBUTING, `ci/README.md` and the PR template.

Squawks 0478 (HAT fixes close on the standard gate) and 0480 (a test-isolation leak of the MCP
pool shutdown latch, raised to grounding in-flight) were completed in the flight commit.

### Mission Criteria Advanced

| Criterion | Status after this flight |
|---|---|
| The standard gate picks its own tests | Met |
| Selection is checked against history before it is trusted | Met |
| The standard gate finishes in about 10 minutes for ordinary changes | Partly; see below |
| The gate tiers are written down where crews read them | Met |
| The open test-health squawks are closed | 0480 and 0478 closed; 0467 still open (Flight 3) |

Selection was checked against history twice: Leg 4's backtest, then Leg 5's re-run, which the
operator approved. Replay (a) found no miss on the 9 replayable recorded cross-lane failures,
in every rule configuration.

The ten-minute criterion is the honest gap. On the last 30 changes:
- 37% have an estimated gate of at most 10 min. That share is 50% for small changes (squawk,
  release, docs), whose median is 15.5 min.
- The overall median is still 46 min and the p90 is 53 min.
- Flight-sized changes stay near full time: median 49.5 min.

Real standard-gate runs took 5.8, 2.7 and 21.7 min, against estimates of 7.6, 2.5 and 23.4.
So the estimates are slightly conservative, and the limit is the distribution of changes, not
the tooling.

## What Went Well

- **The backtest as the operator's checkpoint (DD10) worked.** The first numbers (20% at
  most 10 min) went to the operator before anything became the default. The operator chose
  "tune, re-run, then decide", and the extra leg was evidence-driven.
- **Ablation switches** (`backtest --rules`) measured each rule alone and cumulatively. That
  showed the version-line rule was the whole gain, and the import rule moved nothing
  historical, though it is correct and unit-tested.
- **Fail-safe by default.** Every unknown becomes FULL. The flight review confirmed the
  crash path keys off the exit code, with a falsified stub test.
- **Falsification discipline.** Every new rule and fail-safe was shown to fail without its
  fix: the import exclusions, the new-file live mode, the conftest reach, the gate fallback
  and squawk 0480's two fixes.
- **Design reviews caught real defects before code**, in Legs 2, 5 and 6:
  - Leg 2: the `--select`/`--lane` contradiction and the pure-insertion rule;
  - Leg 5: the swapped-import and removed-re-export holes in the import rule;
  - Leg 6: an empty `--output` file after a crash would have read as "nothing selected".
- **The flight review caught a class the backtest cannot see.** Helpers reached only through
  `conftest.py` were under-selected: a change to `tests/_schema_template.py` selected 24 of 253
  files. It now selects all 253.
- **Squawk 0480 was found and fixed** with a latch probe over all 1,256 lifespan-related
  tests. Two leak sources were found; the fix touched tests only.

## What Could Be Improved

### Process

- **The timing prerequisite could not be met.** The quiet-host rule (load below 1.0 before
  each run) never held during Leg 6. The three runs went back to back at load 2 to 4, so the
  timings are reference-grade only.
  - DD9 asked for three or more squawk-sized changes, but only one small change in replay (b)
    selects any browser file at all.
  - Future timing legs should name substitute changes, or build synthetic ranges, up front.
- **A recurring flake masked gate timings.** Squawk 0480 stopped `make gate` at the unit tier
  in 2 of 3 timing runs. The Developer had to time the browser part separately.
  - Once the unit tier is most of the standard gate, a unit flake is a gate defect. It was
    raised to grounding and fixed in-flight, which was the right call.
- **A crew's background work was opaque.** The Leg 6 Developer's repeated "waiting on its own
  background work" notices led ATC to ask whether a timing run was hung. The Flight Director
  checked the lane logs; the run was progressing normally.

### Technical

- **The 186-file server floor.** Under DD1's line coverage, any change to a startup or
  request-path function, or to a module-level line, selects every server-starting test file.
  - 13 of 30 changes sit there: 6 are module-level, and 7 are startup-path functions such as
    `ConnectorPlugin.connect`.
  - The flight named this cost but never estimated how often it hits. Only cheaper startup
    (Flight 3) or call-level data can lower it.
- **The map drifts.** It is per machine, rebuilt by hand in about an hour. The selector warns
  in three cases:
  - the map is over 200 commits behind;
  - the map's commit is not an ancestor;
  - an edited file is missing from the map.

  Nothing enforces a refresh, and a stale map silently over-selects. It never under-selects,
  except for a renamed file.
- **The rule knowledge has three homes:** the DD1 rule table, `tuning.py`, and the
  `run-tests.sh` region scanner in `shell_lanes.py`. A structural edit to `run-tests.sh` must
  keep `shell_lanes.py` in step; it falls to FULL if not.
- **The durations are corrected by hand.** The map's per-file times are recording times,
  divided by 1.13 to correct for the measured recording overhead. A plain `--parallel` run's
  junit files can replace them (DD2).
- **Two broad selections were accepted:**
  - `tests/_api_app.py` selects all 253 files, because `tests/conftest.py` imports it;
  - a new `ui/` script selects 245 files by the directory rule. The narrower contracts-only
    rule missed a recorded case.
- **Import side effects** are documented as an accepted limit, not handled by a rule.

### Documentation

- The map-rebuild procedure is documented ("Gate tiers (M39 F1)" in `the_one/agents.md`), but
  not as a step in Flights 2 and 3, which will change tests. See the Recommendations.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|---|---|---|
| DD2's clean-tree refusal narrowed to `the_one/` sources (Leg 1) | The flight's single end-of-flight commit would have blocked its own recording runs | Yes: check a tool's clean-tree needs against the commit cadence at planning |
| JS function ranges come from a tree-sitter static parse | V8 omits inner functions that never ran | Yes, already the design's fallback |
| One coverage data file per test file | `sysmon` does not support dynamic contexts | Yes, already the design's fallback |
| New-side translation added to `usage.Resolver` (Leg 4) | The leg's premise that a historical change translates forward was false: the change lies inside `base..map`, so every line fell back | Yes: test any stale-map tool both ways, with a live-versus-backtest agreement test |
| Leg 5 added (`selector-tuning`) | The backtest showed 20% at most 10 min; the operator chose "tune, re-run, then decide" | Yes: the checkpoint did its job |
| `ui/` new-file rule widened to the directory rule | The narrower rule missed `m35f2-chart-notice-selectors` | No, a case-specific choice |
| `Makefile` rule dropped at Leg 5 design review | Both historical `Makefile` FULLs edit `test-unit`, so the rule would move nothing | No |
| Squawk 0480 raised to grounding and fixed inside the flight | Under the standard gate, it stopped the gate in 2 of 3 runs | Yes: a unit-tier flake is a gate defect now |
| The flight-sized timing reused the closing `make gate-full` | The flight changes the harness, so its own gate is FULL; this avoided an extra hour-long run | Yes, for harness flights |

## Key Learnings

- **Line coverage is the right first signal, but it has a floor.** It is safe (no recorded
  miss) and precise for leaf changes: a route handler selects 15 to 26 files. But it cannot
  separate "imported" from "used" for module-level code and startup paths. The 186-file floor
  sets the median.
- **The backtest's evidence is thin.** It rests on 9 replayable cases, 4 of them derived from
  "pin edited" entries. A clean replay shows the selector is safe on those cases, not in
  general.
  - Grow `backtest_cases.json` whenever a cross-lane miss happens.
  - Remember the classes replay cannot see, such as conftest-implied imports. That one was
    found by review, not by the backtest.
- **Removing the full gate's habit was cheap.** Most of the leg-level work had always closed
  on owning lanes plus unit. The new standard gate makes that choice mechanical and replaces
  the hand grep of squawk 0334.
- **Unit tier time is a fixed floor of about 2.5 min.** By DD4 it always runs in full, so a
  ten-minute standard gate leaves about 7 minutes for browser tests.

## Test Metrics

Source: the closing `THE_ONE_TEST_NETNS=1 TEST_TIMEOUT=3600 make gate-full`, run 2026-12-08 on
the tree that became commit `f451132b`. The code is identical; only Markdown under `missions/`
and `squawks/` changed afterwards. Load was 0.65 at start, with no other test process. The run
is reused per `flight-debrief.md` "Test metrics: reuse the flight's gate".

- **Unit tier:** 13151 passed, 15 skipped, 0 failed, 149 s.
  - Against M38 F1's debrief run (12805 passed, 15 skipped): +346 tests, mostly this flight's
    selector and gate tests.
  - The skip count is unchanged at the expected 15 under netns.
- **Browser tier:** `PARALLEL_RESULT rc=1 total=2879s lanes=26 failed=gleepglorp-kinds`. That
  is 5,468 tests, 1 failed, 7 skipped (4 in contracts-controls, 2 in contracts-widget, 1 in
  contracts-overlay). The whole gate's wall time was 50 min 40 s.
  - Against priors: M38 F1 `rc=1 total=3059s` (the same flake), M38 F2 `rc=0 total=2972s`.
    2879 s is the fastest of the three. No change in this flight targeted lane time, so this
    is most likely run variation.
- **Lane walls (s):**
  - layout 621, routing 584, agents 583, agent-tabs 549;
  - contracts-controls 451, chats-transcript 432, chats 413, library 389, providers 369;
  - shared 360, gleepglorp-kinds 338, settings 335, knowledge 319, mcp-connection 315,
    mcp 312;
  - agent-routines 287, settings-tools 266, contracts-widget 232, gleepglorp-chat 231,
    contracts-overlay 226, chats-list 184, chats-widgets 175, connectors 170;
  - gleepglorp-fill 132, contracts-chat 115, contracts-widget-lifecycle 101.

  No lane went over its budget. The four slowest lanes set the parallel floor.
- **The flake:**
  `test_flow_gleepglorp_fill_provider.py::test_a_key_the_operator_typed_is_never_cleared_and_the_note_says_to_check_it`
  failed with `KeyError: 1`, squawk 0467's `_view` race. Re-run alone, the file passed 14 of
  14 in 41.9 s.
  - This is its second recorded failure in a full run, after M38 F1, in a different test of
    the same file. It is a race under three-lane load, not one bad test.
  - Flight 3 fixes it as planned.
- **Standard-gate timings** (Leg 6, load 2 to 4, reference-grade):

  | change | real | estimate |
  |---|---|---|
  | `06b86f61` | 5.8 min | 7.6 min |
  | `aefe859a` (release; unit only) | 2.7 min | 2.5 min |
  | `19fa99cb` | 21.7 min | 23.4 min |

- **Unit flakes this flight:**
  - squawk 0480, fixed in-flight. After the fix the unit tier was clean in four consecutive
    runs.
  - the PTY round-trip timing test under heavy load, which passed 30 of 30 alone. It did not
    recur on a quiet host.

## Methodology Observations

Plugin version 1.2.5 for all of these.

1. **A Developer reported before its own runs finished** (agentic-workflow, Phase 2b, Leg 2).
   - What happened: the Developer reported before its background unit run had finished.
   - Expected: no report until every run it started has ended and been read.
   - Cost: the Flight Director waited on the PID before treating the leg as landed.
   - Response: every later spawn prompt carried "Do NOT report until every run you started
     has finished"; there was no recurrence.
   - The crew file's Implement prompt has a waiting rule, but it does not explicitly forbid
     reporting early.
2. **A design review missed a false premise** (agentic-workflow, Phase 2a; Leg 4 was
   low-risk, so it had no design review).
   - What happened: the backtest leg said historical changes translate forward to the map's
     commit. That is false for a change inside `base..map`.
   - Cost: a first backtest run with 100% fallback, and a mid-leg resolver change.
   - The risk checks in 2a (reachability, cache freshness, schema, interfaces) do not ask
     whether a leg's premise holds for its own inputs' geometry. Tiering the leg low skipped
     the review that might have caught it.
3. **The deferred single commit collided with a clean-tree tool** (agentic-workflow, the
   commit once per flight; flight skill, Phase 4).
   - What happened: recording needs `the_one/` to match `HEAD`, but every leg's work stays
     uncommitted until the flight ends.
   - Cost: DD2 was revised at Leg 1's design review.
   - The flight skill's prerequisites check does not prompt "does any tool this flight builds
     need committed state?"
4. **A crew's progress was opaque during a long background wait** (agentic-workflow, Phase
   2b).
   - What happened: repeated "waiting on its own background work" notices carried no
     progress.
   - Cost: a peer session (ATC) asked whether a timing run was hung, and the Flight Director
     read lane logs to answer.
   - Expected: a crew that waits on a long run reports where its log is, so progress can be
     read without asking.
5. **A mid-flight checkpoint added a leg cleanly** (agentic-workflow, mid-execution scope).
   This is a positive observation. The operator's "tune, re-run, then decide" became a new
   leg with its own design review. The flight log recorded the pivot, and the flight spec's
   leg list was annotated rather than rewritten. It worked as written.

## Recommendations

1. **Flights 2 and 3 rebuild the map and re-run the backtest as a planned step.** Each flight
   changes or removes tests.
   - After the change: `make test-map` on `main` after the merge, then
     `python -m scripts.test_map backtest`.
   - Prune or re-point `backtest_cases.json` entries whose failing test files were deleted
     (the backtest reports them as "test gone").
   - Check that code covered only by a deleted test still selects something sensible: an
     empty id list means no test ran it, which selects smoke.
2. **Flight 3 (cheaper startup) should re-validate recording and re-measure the 186-file
   floor.** Shared servers change DD1's assumption that a file's coverage is its own server's.
   - Budget a re-record, and check `_spawn_app`, `recording.wrap_server` and the per-file data
     files.
   - A smaller startup footprint shrinks the floor's cost without a selector change. This is
     the most likely route to the ten-minute goal.
3. **A lane rebalance should be a lane-definition-only edit** in Flight 3, so the
   `run-tests.sh` lane rule (`shell_lanes.py`) selects the moved files instead of going FULL.
   Keep the scanner's regions in step if the script's structure changes.
4. **Decide on call-level data after Flight 3, not before.** It is the only lever on the
   module-level and startup-path floor, which holds 13 of 30 changes. But it is heavier to
   record, and Flight 3's shared servers change attribution.
   - Cheaper options first: rules for class bodies and JS top level (Leg 5's open options).
5. **Restate the ten-minute criterion against the real floor** at the mission debrief. The
   unit tier is about 2.5 min, and the startup floor sets the median today.

## Action Items

- [ ] Flight 2 plan: the map rebuild, a backtest re-run, and `backtest_cases.json` pruning as
  a step (Recommendation 1).
- [ ] Flight 3 plan: recording re-validation, the floor re-measure, lane rebalancing as a
  definition-only edit, and the squawk 0467 fix (Recommendations 2 and 3).
- [ ] Mission debrief: restate the ten-minute criterion and decide on call-level data
  (Recommendations 4 and 5).
- [x] Squawk 0480 completed in this flight; squawk 0478 completed in this flight.

No new squawks were logged. Each follow-up above is a design step for a planned flight, not a
standalone defect.
