# Flight Debrief: Failure history

**Date**: 2026-12-09
**Flight**: [Failure history](flight.md)
**Status**: landed
**Duration**: 2026-12-09. Planned and approved, branched from main `53b87875`, landed with
commits `545f0a62` (flight) and `ba7a8b1c` (landing); PR #426 open. A WSL crash (host
reboot at 06:56) interrupted the cycle-1 fix pass.
**Legs Completed**: 2 of 2
**Plugin version**: mission-control 1.2.6

## Outcome Assessment

### Objectives Achieved

The flight delivered both legs. Every top-level `--parallel` and `--lane` run now records into
a failure history, and the past month is backfilled.

- **The store (Leg 1).**
  - `scripts/test_history/` holds three record kinds (failure, resolution, run) as JSON lines
    in `<git common dir>/the-one-test-history/`.
  - The writer allows only listed fields per kind and does one checked `os.write` on an
    `O_APPEND` descriptor. `backfill.jsonl` is separate and only read.
  - Supporting modules: change maps, the DD3 classifier and reflog helpers.
- **The backfill (Leg 1).**
  - It ran once over 819 transcripts (2026-11-08 to 2026-12-09) and wrote 3,767 records:
    2,337 failures and 1,430 resolutions in 2,068 episodes.
  - Classes: 10 catch, 1,143 authoring, 274 unknown, 2 change, 1 infra, 0 flake, 0 test-fix,
    and 638 open (571 of them voided by a tree-changing command).
  - All 10 catches have both commits. The backfill code was then deleted (Leg 2), so nothing
    reads transcripts any more, and a test pins that.
- **Recording and reporting (Leg 2).**
  - `scripts/run-tests.sh` fingerprints and records every top-level run (child guard, two
    opt-outs, signals ignored while recording, `timeout -k 5 60`, output on stderr,
    `|| true`). CI opts out.
  - Commands: `report`, `cases`, `import-squawks` (11 squawk flakes imported) and
    `seed-durations` (5,468 ids).
- **Live evidence.** The flight gate was the first real recorded full run: 26 lanes `ok` in
  both engines, 5,468 collected. The debrief's Chromium run added a second.
  - `report` now reads "recorded runs: 3 (2 full)" and counts full runs passed from them.
  - 20 tests have a nonzero score: 10 catches and 10 squawk flakes.

### Mission Criteria Advanced

| Criterion | Status after Flight 1 |
|---|---|
| Every local gate and lane run records its failures and what later fixed them; the past month is backfilled once; then nothing reads transcripts | **Met.** Recording is live for top-level runs, and the backfill ran and was deleted. The unit tier (`make test-unit`) does not record, by design (it is not a lane run); `the_one/agents.md` should say so. |
| A test's score counts real catches minus flakes and test fixes, and a report lists the tests with no real catch, with full runs passed | **Met, with thin data.** The report works, but 3,275 of 3,285 tests are deletion candidates because only 2 full runs exist. It is a candidate list, not evidence yet. |
| Replay over the real catches (Flight 3's bar) | **Input ready, and weak.** `cases` exports 10 replay cases. **All 10 come from one fix:** commit pair `3aa9ea94d` to `0163769dd` on 2026-11-20, in the chat area. See Key Learnings. |
| Every browser test has a record (Flight 2) | Prepared: `durations.json` seeded, run records accumulating. |

## What Went Well

- **Crash recovery was cheap.**
  - After the WSL reboot, a state check took a few minutes: what the dead fix Developer had
    finished, whether the store survived (every JSONL line parsed), and a targeted test set.
  - The fix pass resumed with an exact list of what was done and what was missing.
  - The append-only store with one checked write per line is why nothing tore.
- **Backfill first, because of urgency.** Transcripts expire after 30 days, and Leg 1 ran the
  backfill as soon as its tests passed, before review.
- **Privacy held by construction.** The writer's field allow-list (unit-tested with a
  sentinel string) means no transcript text can reach the store, whatever the parser does.
- **High-risk tiering for Leg 2 paid off.** Its two Developer design-review cycles found real
  hook defects the flight-level Architect cycles missed: the `summary_done` order, only
  junit-passed tests resolving, and the single-lane temp dir.
- **The recorder was safe on its first real run.** Exit codes were unchanged, and recording
  cost a few seconds at most. `fingerprint` takes about 0.08 s.
- **Classification inputs are stored beside the class.** `exercised_changed` and
  `tests_changed` are kept on resolutions, so the rules can be re-run later without the
  transcripts.
- **Falsification discipline.** Most new rules were falsified by editing the fix out and
  watching the test fail; the flight log lists the ones that were not.

## What Could Be Improved

### Process

- **The FD's review brief overreached the spec (review cycle 3).**
  - My cycle-3 brief told the Reviewer that an `unknown` lane "must never close a failure".
    No spec says that: Leg 2's rule is "only tests that passed in the junit are resolved", and
    DD6's "lane not killed" governs only "full runs passed".
  - The Reviewer held the code to my brief and blocked. That used the third and last review
    cycle and needed an operator call to accept the code as designed.
  - Focus items in a review brief should quote the spec, not restate it.
- **Acceptance boxes and Deviations were left for the Reviewer to ask for.**
  - Both legs landed with every acceptance box unticked and an empty Deviations section.
  - Cycle 1 asked for the Deviations section and cycle 2 for the ticks: two fix-pass items
    that the landing step should have covered.
- **Fix Developers handed back before their gate finished.**
  - Twice a fix Developer signalled while its gate was still running, then could not report
    the result (the harness refused a second hand-back), so the FD watched the gate log itself.
  - It worked, but the "run the gate before signalling" step is fragile when the gate outlasts
    the agent's turn.
- **Four design reviews on one surface.** Leg 2's hook surface had two Architect cycles at
  flight level and two Developer cycles at leg level. The last cycle found only minor items,
  so one leg-level cycle would likely have been enough.

### Technical

- **The catch rules undercount.**
  - DD3's `authoring` rule ("the test had no commit yet") covers a whole flight, since flight
    work is committed only at its end. So `authoring` means "any failure in a flight that also
    wrote or edited the test", which can hide real catches. 228 of the 1,143 authoring episodes
    are browser-tier.
  - The tree-changing void also discards pairs across semantically neutral commands
    (`ruff format`, `git stash`).
  - **Operator decision (debrief): keep the 10 cases and state the limit** (see Key Learnings).
- **A timed-out top-level lane leaves no record.** This is by design (Leg 2), but Flight 3 must
  not read a missing record as a pass.
- **`run-tests.sh` grew 88 lines of hook code** (now over 1,000 lines of bash). The hooks are
  guarded and pinned, but several behaviours are pinned only by source-text tests with no
  behavioural twin (accepted in cycle 2).
- **`tests/test_run_tests_lanes.py` is 1,207 lines.** The 20 history hook tests belong in their
  own file.
- **`record.py` (462 lines)** combines fingerprint, junit parsing, recording, resolution and
  durations. It is the module Flight 3's `capped` mode will grow.
- **`report` re-runs `pytest --collect-only`** each time (about 5-10 s, capped at 300 s).
  Flight 2's catalog will need the same universe, so cache or share it then.
- **The test timeout equal to its runner's limit.** The killed-lane hook test used 120 s for
  the runner, the subprocess and pytest alike, and failed once under load. The limits are now
  staggered (60, 120 and 240 s, the last on the history tests only).

### Documentation

- `the_one/agents.md` "Test history (M40 F1)" does not state two rules:
  - the resolution rule: a junit pass closes failures whatever the lane's status, and lane
    status gates only "full runs passed" (flight-log Decisions);
  - `make test-unit` does not record.
- There is no project-level rule for nested timeouts in tests that spawn the runner (runner
  first, then subprocess, then pytest).
- The flight-debrief crew file's metrics rule predates M39 F4's Chromium-only default. Debrief
  timings from `make test-browser` are not comparable to earlier both-engine readings, and the
  file should say to name the engine for every number.

## Test Metrics

Fresh debrief run on `ba7a8b1c`. The flight gate was not reusable: it ran at load about 10-11,
and later commits touched `scripts/` and `tests/`.

- **Unit tier** (`make test-unit`, no netns, load about 1 at start, 3.4 at end): **13,389
  passed, 12 skipped, 0 failed**, 168.7 s.
  - Against M39 F4 (13,268-13,269 passed): **+120 tests**, which matches this flight's new
    history test files and the 20 hook tests.
  - Against M39 F1's 149 s on a quiet host: **+20 s**, in line with the added tests; the
    history tests themselves are cheap. The skip counts (12 without netns, 15 with) are
    unchanged.
- **Browser** (`THE_ONE_TEST_NETNS=1 make test-browser`, **Chromium only**, 26 lanes, 3 at a
  time, load 0.95 at start and then about 12-13 from the run's own concurrency):
  `PARALLEL_RESULT rc=0 total=1633s lanes=26 engines=chromium failed=-`.
  - 3,987 collected, 3,986 passed, 1 skipped, no flakes, no killed lanes.
  - Longest lanes: routing 331 s, agents 328 s, agent-tabs 301 s, chats 289 s, layout 284 s.
  - This is the first full per-lane reference for the Chromium-only default. Against the
    quiet both-engine readings (M39 F3 2,074 s, M39 F4 planning 2,090 s), dropping WebKit saves
    about 21% of the total wall, not half: the long Chromium lanes set the tail.
  - **Lane budgets: not measured this flight.** The budgets are both-engine figures, and this
    was not a quiet `make gate-release`.
- **The flight's own gate** (standard gate, FULL selection, both engines, loaded, correctness
  only): unit 13,385 passed and 15 skipped; `PARALLEL_RESULT rc=0 total=1923s lanes=26
  engines=chromium,webkit failed=-`.
- **Flakes during the flight:**
  - `test_a_killed_lane_in_a_finished_summary_is_recorded_killed` (fix-pass gate 1; the
    limits had no margin; now staggered);
  - `test_search_p95_over_a_thousand_chats_is_under_300_ms` (Leg 2's unit run at load about
    19; squawk 0483).
- **Recorder overhead:** not isolated from the logs; estimated a few seconds a run, under 0.3%
  of the total. The `test_history: recorded` line follows `PARALLEL_RESULT` at once.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|---|---|---|
| DD1 schema additions: `started` on failures; `origin`, `worktree`, `branch`, `exercised_changed`, `tests_changed` on resolutions | DD3 orders runs by `started` but DD1 did not list it; the classification inputs make re-scoring possible | Yes: store a classification's inputs beside it |
| An infra-lane failure is closed at once with an `infra` resolution | It is not a test failure and must never become a flake | Yes (write it into the spec next time) |
| `reflog.head_at` and `head_entry_at` removed as dead code (Leg 1 "Reflog helpers" box left unticked) | Only the deleted backfill used them; DD10 had over-promised them to Leg 2 | No |
| A junit pass closes failures whatever the lane's status (operator, review cycle 3) | It matches Leg 2's rule; killed and unknown lanes cannot produce passes in practice | Yes: state the resolution rule once, named, in `agents.md` |
| `lane_status` returns `unknown` for rc None (cycle 2) | An unparsable rc must not read as a clean lane | Yes |
| History hook test limits staggered: runner 60 s, subprocess 120 s, pytest 240 s | Equal limits gave no margin and no diagnostics | Yes: a project rule for tests that spawn the runner |

## Key Learnings

- **The replay set is one fix, not ten.**
  - Flight 3's bar is two thirds of the replay cases. All 10 backfill catches come from one
    commit pair (`3aa9ea94d` to `0163769dd`, 2026-11-20, the chat area).
  - So the replay measures, in effect, one change and one area, and a single miss moves the
    result by 10 points.
  - The operator chose (debrief) to keep the rules and state the limit. Flight 3's design
    should report the number of distinct fixes and areas behind the replay beside the bar,
    and record which classifier version produced the cases.
  - Live recording adds catches slowly: about one full gate a day.
- **Commit-based rules are approximate in this project.** Flight work is uncommitted until a
  flight ends and then squash-merged. Any rule phrased in commits (`authoring`, a dirty
  `fixing_commit`) needs that caveat, and `fix_paths` and the change map are the real signal.
- **A precise rule that was never run on real data gave false comfort.**
  - DD3's `authoring` rule and DD6's counting were specified exactly. `authoring` then produced
    55% of the backfill's episodes.
  - A 20-minute dry run of each class's share on the real data, before the rule went into the
    spec, would have surfaced it.
  - The divert line was "over 70% open". A better line for this mission would have been "catch
    share under X%", since the mission rests on catches.
- **The recorder pattern is reusable.** One guarded entry point (`history_py`): opt-outs checked
  in bash before Python runs, signals ignored only in its window, bounded by `timeout`, output
  on stderr, `|| true`, and pinned by a test that the exit code stands.
- **A host crash mid-flight is survivable when state is on disk.** The flight log, uncommitted
  tree and append-only store were enough to rebuild exactly where the crew stood. The
  operator reports the crash cause as unknown, a one-off; no host-policy change.

## Methodology Observations

1. **A review brief from the Flight Director can add a requirement the spec does not have.**
   - What happened: in agentic-workflow Phase 2d (review cycle 3), the FD's added focus items
     restated a rule more strictly than the leg ("an unknown lane must never close a failure").
     The Reviewer, correctly following its brief, blocked on code that matched the spec.
   - Expected: focus items quote or cite the spec's rule rather than paraphrase it.
   - Cost: the third (last allowed) review cycle and an operator escalation.
   - Plugin 1.2.6.
2. **The fix Developer signals before its gate ends.**
   - What happened: in agentic-workflow Phase 2d, the "Fix Review Issues" prompt requires the
     standard gate before signalling, and the gate here ran about an hour. Twice the Developer
     handed back with the gate still running. Its later report was refused as a second
     hand-back, so the FD tailed the log itself.
   - Expected: either the agent waits to the end, or the protocol says that the FD owns a gate
     that outlasts the fix pass.
   - Cost: confusion and a duplicated stale report; no wrong result.
   - Plugin 1.2.6.
3. **No resume-after-crash procedure.**
   - What happened: agentic-workflow Phase 1 "if resuming, verify state consistency" covers
     artifacts. After a host crash the FD also had to check which crew actions had finished in
     the uncommitted tree and whether on-disk stores were intact. This was improvised (a few
     minutes, and it worked).
   - Expected: a short resume checklist (tree against the last FD note, stores, leftover
     processes and PID files, the last spawn's task list).
   - Plugin 1.2.6.
4. **The landing step leaves acceptance boxes unticked.**
   - What happened: in agentic-workflow Phase 2b, Developers set `landed` and wrote the flight
     log, but ticked no acceptance boxes and wrote no Deviations, in either leg. The flight
     Reviewer raised both, over two cycles.
   - Expected: the Implement prompt's landing step ticks each criterion with its evidence and
     fills Deviations.
   - Cost: two fix-pass items.
   - Plugin 1.2.6.
5. **Debrief metrics across an engine-default change.**
   - What happened: the flight-debrief crew file's rule ("reuse the gate or run fresh")
     predates M39 F4's Chromium-only `make test-browser`. A fresh debrief run is now
     Chromium-only and not comparable to earlier both-engine numbers unless the engine is named.
   - Cost: none this time (named by hand); a risk of a false speed-up reading.
   - Plugin 1.2.6.

## Recommendations

1. **Flight 3's design states the replay set's real breadth:** the number of distinct fixes and
   areas behind the bar (today 1 and 1), the classifier version that produced the cases, and
   that a missing run record (a timed-out lane) is not a pass.
2. **Write the resolution rule into `the_one/agents.md`** ("a junit pass closes failures
   whatever the lane's status; lane status gates only 'full runs passed'"), and add that
   `make test-unit` does not record.
3. **Move the history hook tests out of `tests/test_run_tests_lanes.py`** into
   `tests/test_test_history_hooks.py`.
4. **Agentic-workflow crew prompts:** review-brief focus items cite the spec; the Implement
   landing step ticks acceptance boxes with evidence and fills Deviations.
5. **Before trusting the deletion-candidate list,** wait for enough recorded full runs; the
   report already prints the count, and a later flight or debrief should set the threshold.

## Action Items

- [ ] Flight 3 planning: replay breadth, classifier version and the timed-out-lane caveat in
      the design (Recommendation 1)
- [ ] Document the resolution rule and the unit tier's non-recording in `the_one/agents.md`,
      and the staggered-timeout rule for tests that spawn the runner: squawk 0485
- [ ] Move the history hook tests to their own file: squawk 0486
- [ ] Log the recorder step's wall time in `run-tests.sh` so its overhead is measurable:
      squawk 0487
- [ ] Flight-debrief crew file: name the engine for every timing; the Chromium-only default
      makes `make test-browser` readings incomparable to both-engine ones: squawk 0488
- [ ] Leg-execution crew file: the Implement landing step ticks acceptance boxes with evidence
      and fills Deviations; review focus items cite the spec: squawk 0489
