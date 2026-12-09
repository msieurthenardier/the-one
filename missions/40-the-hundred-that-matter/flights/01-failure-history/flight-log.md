# Flight Log: Failure history

**Flight**: [Failure history](flight.md)

## Summary
**Landed (2026-12-09).** Both legs completed and committed in `545f0a62`; three review cycles,
the last finding accepted as designed by the operator; standard gate FULL in both engines
passed, the first recorded full run. Debrief next, on this branch.

Planning (2026-12-09). Seeded from Sortie 25's approved DD2-DD5 as revised on 2026-12-09
(operator direction via ATC: a compact failure store, a one-time transcript backfill). The
operator approved the design outline: three record kinds, "full runs passed" counted from full
runs only, and two legs with the backfill first. No HAT (operator).

### Flight Director Notes
- New finding: the git reflog reaches back to 2026-08-28, so backfilled failures get real
  commits, and catches become replay cases for Flight 3 (DD4, DD9).
- Design review: two Architect cycles (Opus), both "approve with changes", all incorporated
  (see flight.md "Design Review"). The maximum of two cycles is reached, and the spec goes to
  the operator for approval.
- **Execution start (2026-12-09):** the operator approved the spec. Branch
  `flight/01-failure-history` from main `53b87875`; status `in-flight`. Crew file
  `.flightops/agent-crews/leg-execution.md` loaded: Developer Sonnet; Reviewer Haiku, or Sonnet
  for a security-sensitive diff. The Mission 40 artifacts and the Sortie 25 escalation record
  ride on this branch.
- **Leg 1 `store-and-backfill`, risk tier low.**
  - It is additive: a new package and new tests, with no shared interface, schema or lifecycle
    change, and no `run-tests.sh` edits (those are Leg 2's).
  - The design had two flight-level Architect cycles on exactly these DDs.
  - The one-time risk (expiring transcripts) is mitigated: `--replace-backfill` reruns while
    the sources last.
  - So there is no per-leg design review, and the flight-end Reviewer covers the code. The
    privacy rule (store only DD1 fields; never copy transcript text) is written into the leg
    and the spawn prompt.
- **Leg 1 landed (FD check).**
  - I read `backfill.jsonl` independently and confirmed the numbers:
    - 2,337 failures and 1,430 resolutions;
    - classes: 10 catch, 1,143 authoring, 274 unknown, 2 change, 1 infra;
    - field names are DD1's plus Leg 1's additions, with no free text.
  - **Finding:** catches are rare (10). Most past failures are tests being written, since a
    flight's work stays uncommitted until its end, and 571 episodes were voided by
    `ruff format` and similar commands.
  - So live recording is what grows the history.
  - The rules were not retuned; that would be a design change for the operator. It is raised
    at landing.
- **Leg 2 `record-and-report`, risk tier high:** it edits `scripts/run-tests.sh`, which every
  gate and CI run uses, so the change has consumers. A Developer design review (Sonnet) runs
  before implementation.
- **Leg 2 design review:** two Developer cycles (Sonnet), both "approve with changes", all
  incorporated (see the leg's "Design Review"); the leg is `ready`. My answers to the
  reviewer's questions:
  - a timed-out top-level lane is not recorded;
  - this leg writes no `capped` mode and no `ci` origin.
- **Leg 2 landed.** Flight review and gate:
  - **Reviewer tier Haiku:** the diff touches the test harness, not credentials, the
    credential gate, sandboxing or self-configuration identity.
  - **The standard gate started alongside the review** (2026-12-10, load average about 13-22
    from another project, so the numbers count for correctness only). The selector chose
    `FULL harness or build file changed: scripts/run-tests.sh`, in both engines, with
    `TEST_TIMEOUT=7200`.
  - The gate is also the first real recorded `--parallel` run. The Reviewer was told not to run
    suites while it runs.
- **Review cycle 1 (Haiku): not confirmed.**
  - **The blocking issue:** the single-lane recorder did not ignore signals, so TERM or INT
    during recording would have changed the exit code.
  - **Non-blocking:**
    - relative paths were resolved from the repo root;
    - dead code was left behind from the backfill;
    - the Deviations section was empty;
    - the no-transcript-reads pin was missing;
    - there was no comment on the durations race.
  - The first gate was still in the unit tier (65%), and any fix needs a new gate anyway, so I
    stopped it (TaskStop) before any browser lane started. No processes were left.
  - A fix Developer (Sonnet) was spawned with all six items, and it runs the standard gate once
    before signalling.
- **WSL crash during the fix pass (2026-12-09, host reboot at 06:56).** The fix Developer
  died before signalling; the gate had not started. Recovery check (FD):
  - done in the tree: the single-lane recorder ignores TERM/INT/USR1; relative `PYTHON` and
    junit paths are made absolute against the caller's cwd; the durations race comment; the
    no-transcript-reads pin (`test_no_history_module_reads_transcripts`);
  - not done: the Deviations section is still empty, and `tests/test_test_history_store.py`
    needs `ruff format`; the dead-code item is unverified;
  - the store survived: `backfill.jsonl` (3,767) and `failures.jsonl` (23) parse line by
    line, `durations.json` loads (5,468 ids);
  - the targeted set (lanes, store, classify, reflog, record, report, module size): 163 passed.
  - **Resumed (operator):** a new fix Developer (Sonnet) gets the same six items, told which
    are already in the tree, and runs the standard gate once before signalling (host quiet,
    load about 1). Review cycle 2 follows.
  - The fix Developer finished all six items (dead code: `reflog.head_at`, `head_entry_at`
    and their tests removed) but handed back before its gate ended. Its gate 1 stopped in the
    unit tier: `test_a_killed_lane_in_a_finished_summary_is_recorded_killed` hit the 120 s
    timeout in `_history_run` (`--parallel 3`, FAKE_RC=137) and passed 25 times in isolation.
    I left that unexplained (not a known flake). Note: `_history_env` sets `TEST_TIMEOUT=120`,
    equal to the subprocess timeout. `fingerprint` alone takes 0.08 s here.
  - Gate 2 (started 08:01 by the Developer, detached; log in the session scratchpad) runs on;
    the FD watches it. **Review cycle 2 (Haiku; harness, not a security surface)** started
    alongside, told not to run suites and to assess the hang by reading the code.
  - Gate 2 unit tier: 13,385 passed, 15 skipped (netns), 0 failed; the killed-lane test passed.
    Selection: `standard gate: FULL (harness or build file changed: scripts/run-tests.sh (rule
    full-suite-harness))`, both engines.
  - **Review cycle 2: no blocking issues.** The Reviewer found no hang or held pipe the flight
    introduced; it reads the timeout as load with zero margin (runner, subprocess and pytest
    limits all 120 s). Gate 1's traceback agrees (in `communicate`, no child stacks dumped).
    Non-blocking: unticked acceptance boxes in both legs, a stale `store.py` docstring,
    `lane_status` "ok" for an unknown rc, redundant source-text pins, and `env.sh`/`ev*ls/`
    must stay out of the commit.
  - **Fix pass (cycle 2)**, a Sonnet Developer: those items, plus staggered limits for the
    history hook tests (runner first, then subprocess, then pytest) and partial output on a
    timeout. **Gate call (FD):** this pass touches only tests, a docstring, one small status
    rule and artifacts, nothing a browser lane runs. It closes on `make test-unit` after gate 2
    ends, plus gate 2's browser result, not a third FULL gate. Review cycle 3 then checks the
    small diff.
  - **Gate 2 passed:** `PARALLEL_RESULT rc=0 total=1923s lanes=26 engines=chromium,webkit
    failed=-` (load about 10-11 during the browser lanes, so correctness only). It is the first
    real recorded full run: `test_history: recorded 0 failure(s), 0 resolution(s)` and one
    `run` record (`mode` full, `origin` gate, 5,468 collected, 5,461 passed, 26 lanes `ok`,
    both engines); `failures.jsonl` went from 23 to 24 lines.
  - Cycle-2 fix pass: `make test-unit` 13,389 passed, 12 skipped, 0 failed; ruff clean.
  - **Review cycle 3 (Haiku): not confirmed, one blocking finding.** `record()` adds every
    junit pass to `passed` whatever the lane's status, so a lane recorded `unknown` (rc None)
    or `killed` still closes earlier failures through `resolve_passes`. My cycle-3 brief said
    an `unknown` lane must never close a failure; the Reviewer held the code to that brief.
    Non-blocking: the module-wide `timeout(240)` also lifts the cap for the file's older tests.
  - **FD reading:** the spec has no such rule. DD6's "the lane was not killed" governs "full
    runs passed" only, and Leg 2's resolution rule is "only tests that passed in the junit are
    resolved". rc None comes only from an unparsable `--rc` argument, which the shell never
    sends, and a killed pytest writes no junit. So the code matches the spec; the overreach was
    my brief. This is the third review cycle (the crew's maximum), and the call is a design
    reading, so it **goes to the operator**.
  - **Operator: accept as designed.** A test that passed in its junit closes earlier failures
    whatever its lane's status, per Leg 2's rule. The Reviewer's finding is closed as accepted
    (see Decisions). The module-wide `timeout(240)` is narrowed to the history tests in the
    commit pass, which runs the changed test file before committing; no further review cycle
    for a marker move.
  - **Commit and landing:** a Sonnet Developer narrowed the marker (162 passed in the seven
    files, ruff clean) and committed the flight as `545f0a62` (32 files; `env.sh` and `ev*ls/`
    left untracked). Legs `completed`; flight `landed`; Flight 1 checked off in the mission.
    Docs check: CLAUDE.md has the test-history bullet and `the_one/agents.md` its section.
- Urgency: transcripts expire after 30 days (`cleanupPeriodDays` stays 30, operator), so Leg 1
  runs the backfill as soon as its tests pass.

---

## Leg Progress

### Leg 1 `store-and-backfill` (2026-12-09, Developer): landed

**Changes**
- New package `scripts/test_history/`:
  - `store.py` (three record kinds, field allow-list per kind, one checked `os.write` on an
    `O_APPEND` descriptor, `THE_ONE_TEST_HISTORY_DIR`, both files read, first resolution per
    failure id, `unresolved(node, worktree)` ordered by `started`, `write_backfill` that
    refuses a second write without `replace`);
  - `changes.py` (change maps, `changed_paths` between two (commit, map) states);
  - `classify.py` (DD3 table, per-test store reader with the floor left out and `js_ids`, map
    fallback, `unknown`, `authoring` through `git log -S`, `infra_lane`);
  - `reflog.py` (`head_at`, `head_entry_at`, `next_commit_on` with the `checkout: moving from`
    fallback, `commit*` entries);
  - the backfill, in three modules so Leg 2 can delete them together: `backfill.py` (readers,
    timeline events), `backfill_commands.py` (shell parsing, scope, tree-changing list),
    `backfill_output.py` (pytest output parsing), `backfill_episodes.py` (episodes, records);
  - `__main__.py` (`backfill-transcripts [--replace-backfill] [--projects DIR]`).
- Tests: `tests/test_test_history_store.py`, `_classify.py`, `_reflog.py`, `_backfill.py` (117
  tests in the four; the backfill ones use hand-written synthetic transcripts with invented
  content, each named for its case). `tests/test_python_module_size.py`: the harness list now
  includes `scripts/test_history/*.py`.
- Small schema additions to DD1, all on allow-listed fields: failure records may carry
  `started` (DD3 orders runs by it and a failure needs its run's start); resolution records
  carry `origin`, `worktree`, `branch` and the classification inputs `exercised_changed` and
  `tests_changed`.

**The real backfill** (`python -m scripts.test_history backfill-transcripts`, 1 min 16 s, run
before the lint pass; the later edits were formatting, import cleanup and a class rename, no
logic). Written to `<git common dir>/the-one-test-history/backfill.jsonl` (3,767 records);
a second run without `--replace-backfill` exits 2 and writes nothing.
- Transcripts read: 819 (main sessions and subagent files), 2026-11-08T21:19Z to
  2026-12-09T12:07Z.
- Test runs found (commands that start a test run) / with a parsed result:
  - foreground: 316 / 204;
  - piped: 2,308 / 2,042;
  - background: 520 / 352.
- Pytest runs parsed: 2,797. Failures: 2,337 (1,724 unit tier, 613 browser). Episodes: 2,068.
- Classes, per episode (failures in brackets):

  | class | episodes | failures |
  |---|---|---|
  | catch | 10 | 10 |
  | flake | 0 | 0 |
  | test-fix | 0 | 0 |
  | change | 2 | 3 |
  | authoring | 1,143 | 1,251 |
  | unknown | 274 | 313 |
  | infra | 1 | 2 |
  | open (no later covering pass) | 67 | 88 |
  | open (a tree-changing command in between) | 571 | 670 |

- Catches with both commits: 10 of 10.
- **`open` share: 30.9% of episodes (32.4% of failures)**, `open` plus the tree-changing void.
  Under the 70% divert line.
- Of the 1,143 authoring episodes, 915 are unit tier and 228 browser; the `authoring` rule
  reads a flight's uncommitted work as before-first-commit, since a flight's commits come at
  its end.
- **Leak check:** the real file's keys are exactly DD1's (plus the additions above); the
  store's writer rejects unknown fields (unit-tested), and a sentinel string in synthetic
  output never reaches a record (unit-tested).

**Notes for the Flight Director**
- Only 10 catches, no flake and no test-fix: most browser failures are a test being written
  (authoring) or a pair voided by `ruff format`, `git stash` and the like (571 episodes). The
  catches are what Flight 3 gets as replay cases from the backfill; live recording adds more.
  The two big buckets are rules the leg specified, not tuned.
- No heuristic was tuned past the leg's rules.

### Leg 2 `record-and-report` (2026-12-09, Developer): landed

**Changes**
- `scripts/run-tests.sh`: `history_on` / `history_py` helpers (after `webkit_lane`, outside the `shell_lanes` region); parallel path writes `fingerprint.json` and `run.json` before the first child, then (after `summary_done=1`, signals ignored, `timeout -k 5 60`) calls `record --dir` with the raw `lane_rc`s; single-lane path (top level only) fingerprints into a temp dir, honors a caller junit (four forms) or adds its own, records after pytest unless timed out, removes the temp dir. Help text and `ci/tasks/browser.yml` (`THE_ONE_TEST_HISTORY=0`) updated.
- New modules in `scripts/test_history/`: `record.py`, `common.py`, `episodes.py`, `report.py`, `cases.py`, `squawks.py`, `lanes.py`; `__main__.py` now has `fingerprint`, `record`, `report`, `cases`, `import-squawks`, `seed-durations` (`backfill-transcripts` removed). Deleted: `backfill.py`, `backfill_commands.py`, `backfill_output.py`, `backfill_episodes.py`, `tests/test_test_history_backfill.py`. `backfill.jsonl` is still read.
- Tests: `tests/test_test_history_record.py` (34), `tests/test_test_history_report.py` (18), `tests/_history_fixtures.py`, and 20 hook tests at the end of `tests/test_run_tests_lanes.py` (`_clean_env` sets `THE_ONE_TEST_HISTORY=0`).
- Docs: `the_one/agents.md` "Test history (M40 F1)", one CLAUDE.md bullet.
- Design notes: an infra lane's failures are closed at once with an `infra` resolution (no schema change); a recorded pass writes one resolution per closed failure and `episodes.py` counts the earliest only; `cases` is browser-only by default (`--all` adds the unit tier); `record`/`record_parallel` take optional `usage` and `store_directory` for tests.

**Real runs**
- `seed-durations`: 5,468 node ids seeded; a second run seeds nothing.
- `import-squawks`: 10 squawks, 11 tests imported; a second run imports 0 (11 already present).
- `report` (10 s): 3,285 tests; 20 with a nonzero score (10 catches, 10 squawk flakes); 3,275 deletion candidates; 0 recorded runs yet, so full runs passed is 0 everywhere.
- `cases`: 10 replay cases (all 10 backfill catches have both commits).
- Recorded lane run (`THE_ONE_TEST_NETNS=1`, Chromium only, `--lane contracts-widget-lifecycle`, 57 passed, rc 0): appended `{"kind":"run","mode":"lane","origin":"lane","lanes":{"contracts-widget-lifecycle":{"rc":0,"status":"ok"}},"collected":57,"passed":57,"failed":0,"errors":0,"branch":"flight/01-failure-history","dirty":true,"started":"2026-12-09T12:38:58Z",...}` (`failures.jsonl` 23 lines after; the earlier 22 were the squawk imports).

**Tests**
- Targeted set (lanes, store, classify, reflog, record, report, module size): 161 passed.
- `make test-unit`: 13,387 passed, 12 skipped, 1 failed: `test_search_p95_over_a_thousand_chats_is_under_300_ms` (squawk 0483, host load average about 19); passes in isolation. `failures.jsonl` line count unchanged by the run (23 before and after).
- ruff check and format clean; every module under 800 lines.
- Falsified (fix removed by editing, test failed, fix restored, file diffed against a saved copy): child guard, `THE_ONE_TEST_MAP_RAW` and `THE_ONE_TEST_HISTORY=0` opt-outs, `|| true` (recorder failure keeps rc), timed-out skip, four junit forms, `summary_done` order, killed status, infra, authoring, started-before and origin filters, worktree filter, passed-only resolution, episode owner grouping, cases both-commits and browser filters, deletion-candidate filter, full-run engine filter, squawk flak and idempotency checks. Not individually falsified: the fingerprint/durations/seed tests, the cases dirty-reflog test, `collect_universe` failure, and the remaining parametrized status cases.

### Leg 2 review fix (cycle 1) (2026-12-09, Developer)

- 1 already present, verified: `trap '' TERM INT USR1` before `history_py record --mode lane`,
  mirroring the parallel path; `test_the_single_lane_recorder_runs_with_the_signals_ignored`
  falsified (trap removed by editing: fails; restored).
- 2 already present, verified: `history_py` makes a relative `PYTHON` absolute, `lane_dir` and a
  caller junit path are made absolute against `$PWD`; pinned by
  `test_the_recorder_gets_absolute_paths_because_it_runs_from_the_repo_root` (text pins; not
  falsified).
- 3 done: removed `reflog.head_at`, `head_entry_at`, the `bisect` import and their two tests (only
  the deleted backfill used them). Every other top-level symbol in `scripts/test_history/` has a
  non-test caller.
- 4 done: Deviations section filled.
- 5 verified: `test_no_history_module_reads_transcripts` falsified (a `~/.claude/projects` string
  added to `common.py`: fails; removed). `tests/test_test_history_store.py` formatted.
- 6 already present: durations race comment in `record.update_durations`.

### Leg 2 review fix (cycle 2) (2026-12-09, Developer)

- 1 done: acceptance boxes ticked with evidence in both leg files. Left unticked: Leg 1 "Reflog
  helpers" (`head_at` was removed in cycle 1 as dead code; `next_commit_on` stays; a recorded
  deviation). Leg 1 "The backfill" is ticked as met at landing (the modules were deleted by
  Leg 2 by design). The final "clean checks" boxes are ticked after the unit run below.
- 2 done: `store.py` docstring now says `backfill.jsonl` is only read.
- 3 done: `record.lane_status` returns `unknown` for rc `None` with a junit file (report counts
  only `ok` and `failed` lanes, so it never counts as a pass); parametrized case
  `(None, "ok", "unknown")` added and falsified (rule removed by editing: fails; restored).
- 4 kept all source-text pins: the order pin, the outside-lane-region pin, the signals-ignored pins
  and the absolute-paths pin each guard script text no behavioural test reaches (the hook tests
  pass absolute paths, so only the pin guards the relative-path handling; the signals pins have
  no behavioural twin).
- 5 done: history hook tests nest their limits: runner `TEST_TIMEOUT` 60 s, subprocess timeout
  120 s, module `pytestmark` timeout 240 s. A `TimeoutExpired` fails with the partial stdout and
  stderr. `scripts/run-tests.sh` unchanged.
- Commit pass (2026-12-09): the module `pytestmark` was narrowed to a `_HISTORY_TIMEOUT` marker
  applied only to the history hook tests (the older tests keep the unit default of 120 s). Result:
  162 passed across the seven files, ruff check and format clean.

---

## Decisions

- **A junit pass closes failures whatever its lane's status (operator, 2026-12-09, review
  cycle 3).** `record()` resolves every test that passed in a lane's junit, including a lane
  recorded `killed` (rc 137/143) or `unknown` (rc None). This follows Leg 2's rule ("only
  tests that passed in the junit are resolved"); DD6's "the lane was not killed" applies to
  "full runs passed" only. Neither case arises in practice: a killed pytest writes no junit,
  and the shell never sends an unparsable rc.

---

## Deviations

- **Leg 1, schema additions to DD1 (allow-listed fields only).** Failure records may carry `started`
  (DD3 orders runs by it). Resolution records carry `origin`, `worktree`, `branch` and the
  classification inputs `exercised_changed` and `tests_changed`, so a classifier change can rescore
  without transcripts. The writer still rejects any other field.
- **Leg 1, backfill split.** The transcript backfill is four modules (`backfill.py`,
  `backfill_commands.py`, `backfill_output.py`, `backfill_episodes.py`), not one, so Leg 2 could
  delete them together. The real run was made before the lint pass; later edits were formatting,
  import cleanup and a class rename only.
- **Leg 2, infra lanes.** A failure in an `infra` lane is closed at once with an `infra`
  resolution, with no schema change.
- **Leg 2, resolutions.** A recorded pass writes one resolution per closed failure; `episodes.py`
  counts only the earliest per failure.
- **Leg 2, `cases`.** Browser-only by default; `--all` adds the unit tier.
- **Leg 2, test seams.** `record` and `record_parallel` take optional `usage` and
  `store_directory` arguments, used by tests only.
- **Leg 2, shared helpers.** The helpers the deleted backfill modules also served (`iso`, engine
  parsing, the repo-state and usage loaders) moved to `common.py`; `reflog.py` stays for the
  dirty-tree fill-in.
- **Review fix (cycle 1).** `reflog.head_at` and `head_entry_at` (used only by the deleted backfill)
  and their two tests were removed as dead code.

---

## Anomalies
