# Leg: record-and-report

**Status**: completed
**Flight**: [Failure history](../flight.md)

## Objective
Record every top-level `run-tests.sh --parallel` and `--lane` run into the failure store,
resolving and classifying episodes as they close. Add durations, squawk flake labels, scores,
the report and the replay-case export. Then delete the transcript backfill code and document
the tool.

## Context
- **The spec:** flight DD5, DD6, DD7, DD8 and DD9, plus DD1 and DD3 for records and the episode
  rule (`../flight.md`). Read them in full.
- **Leg 1 outcome** (flight log, "Leg Progress"):
  - the package `scripts/test_history/`, with `store.py`, `changes.py`, `classify.py`,
    `reflog.py`, the four `backfill*.py` modules and `__main__.py`;
  - the real backfill wrote 3,767 records (2,337 failures and 1,430 resolutions);
  - the classes are 10 catches, 1,143 authoring, 274 unknown, 2 change and 1 infra, with 638
    episodes still open.
- **What the backfill showed:** catches are rare, so live recording is how the history
  grows. Leg 1 added a few fields to DD1: `started` on failures, and on resolutions `origin`,
  `worktree`, `branch`, `exercised_changed` and `tests_changed`. These are now part of the
  schema.
- **Risk:** this leg edits `scripts/run-tests.sh`, which every gate runs, so a bug blocks all
  test runs. The recorder must never change the runner's exit code, and must never fail it.

## Inputs
- Leg 1's package and `backfill.jsonl` (in the common dir, not git).
- `scripts/run-tests.sh` at `53b87875`, unchanged by Leg 1.
- `<git common dir>/the-one-test-map/baseline-f1.json`, the seed for DD7.

## Outputs
- `scripts/run-tests.sh`: the fingerprint and `run.json` before the run, and the recorder
  after, on the parallel parent path and the top-level single-lane path.
- `scripts/test_history/record.py` (new): reads the junit, appends failure and run records,
  resolves episodes, and updates `durations.json`.
- `scripts/test_history/report.py`, or modules split under 800 lines: scores, the report,
  `cases`, `import-squawks`, `seed-durations`.
- `scripts/test_history/__main__.py`: the subcommands `fingerprint`, `record`, `report`,
  `cases`, `import-squawks` and `seed-durations`. `backfill-transcripts` is removed.
- **Deleted:** `scripts/test_history/backfill.py`, `backfill_commands.py`, `backfill_output.py`
  and `backfill_episodes.py`, and `tests/test_test_history_backfill.py`. Any shared helper they
  hold that `record.py` needs moves into a module that stays.
- `scripts/test_map/__main__.py` and `record_per_test.py`: no change is needed if the hook
  skips on `THE_ONE_TEST_MAP_RAW`; confirm that.
- `tests/test_run_tests_lanes.py`: `_clean_env` sets `THE_ONE_TEST_HISTORY=0`, plus new hook
  tests.
- No other test needs the opt-out:
  - only `tests/test_run_tests_lanes.py` runs the script for real;
  - `test_smoke_set.py` and `testfiles.py` use only `--list`, which never records;
  - `test_standard_gate.py` uses a fake runner;
  - `test_test_map.py` is covered by the `MAP_RAW` opt-out.

  `standard_gate.sh` runs do record, as intended.
- The `report` test universe (`--collect-only`) runs under a timeout, and a failure there is
  reported rather than crashing the report.
- `ci/tasks/browser.yml`: `THE_ONE_TEST_HISTORY=0`.
- New tests:
  - `tests/test_test_history_record.py`;
  - `tests/test_test_history_report.py`.
- **Docs:**
  - `the_one/agents.md`: a "Test history (M40 F1)" section covering the store location,
    record kinds, opt-outs, commands and the report.
  - `CLAUDE.md` Testing: one bullet for the opt-out and the report command, kept short.
  - The `run-tests.sh --help` text.
- Flight log: the leg entry.

## Acceptance Criteria
- [x] **The parallel parent** *(evidence: `test_a_parallel_run_records_one_run_with_the_raw_lane_rcs`, `test_a_lane_with_rc_zero_and_no_junit_is_recorded_no_junit_with_its_raw_rc`, `test_summary_done_is_set_before_the_recorder_and_the_signals_are_ignored_for_it`, `test_the_recorder_failing_never_changes_the_exit_code`)*:
  - Before the first child, it writes `$lane_dir/fingerprint.json` (DD2) and
    `$lane_dir/run.json`, which holds `started`, the mode (`full` with no `--select` or with
    `sel_full=1`, `select` otherwise), the engines, and the scheduled lanes.
  - After the summary, it adds each lane's **raw** `lane_rc` to `run.json`, not the summary
    loop's rewritten local `rc`. `record` derives the `no-junit` status itself from a missing
    or empty xml, so rc 0 with no junit gives `no-junit`, which is `infra`; a test pins this.
  - It then sets **`summary_done=1` before calling the recorder**, so a signal or USR1 that
    arrives during the recorder cannot print a false "aborted" `PARALLEL_RESULT`. A test pins
    the order.
  - The recorder runs with `trap '' TERM INT USR1` around it, and `exit "$final"` follows. A
    signal during recording cannot change the exit code; the 60 s timeout bounds the delay.
  - "Raw" means `lane_rc[$l]`, not the summary loop's local `rc`, which it rewrites from 0 to
    1 when the xml is missing (about lines 753-761).
  - The recorder runs as `( cd "$repo_root" && timeout 60 ... ) >&2 || true`, where
    `repo_root` is `$(cd "$(dirname "$0")/.." && pwd)`. `scripts/` has no `__init__.py`, so
    `-m scripts.test_history` works only from the root. The recorder writes nothing to stdout.
  - The runner's exit code is the same with or without the recorder: a test makes the recorder
    fail and checks that rc is unchanged.
- [x] **The abort path** *(evidence: `test_an_aborted_parallel_run_records_nothing`, `test_a_killed_lane_in_a_finished_summary_is_recorded_killed`)* (`summary_done=0`) records nothing. A lane with rc 137 or 143 in a
  finished summary is recorded with status `killed`.
- [x] **The single-lane path** *(evidence: `test_a_top_level_lane_run_records_a_run_and_its_failures`, `test_a_callers_junit_path_is_honored_in_every_form`, `test_plain_pytest_list_and_unknown_lane_never_record`, `test_a_timed_out_lane_run_is_not_recorded`, `test_a_lane_run_with_an_exported_selection_records_as_mode_lane`)* records only when `RUN_TESTS_PARENT_PID` is unset and a lane is
  given. Plain `pytest` mode never records.
  - The hook sits after the `--list`, unknown-lane and empty-lane exits (after about line 826),
    so `--list`, which `scripts/test_map/testfiles.py` calls, never writes a fingerprint.
  - It writes the fingerprint into a temp dir before pytest starts.
  - It uses the caller's junit path when one was given, detected in `pytest_args` in all four
    forms: `--junitxml=P`, `--junitxml P`, `--junit-xml=P`, `--junit-xml P`. Otherwise it adds
    its own.
  - Afterwards it runs `record --mode lane --junit ... --fingerprint ... --lane ...`.
  - **A timed-out top-level lane** (`timed_out=1`) is not recorded, matching the abort rule.
  - The temp dir is removed after the record call (`rm -rf "$tmp" || true`). It is not added to
    the EXIT trap, so the group-kill cleanup stays untouched.
  - A top-level `--lane` run with an exported `RUN_TESTS_SELECT_FILE` still records as mode
    `lane`.
- [x] **No `capped` mode and no `ci` origin are written in this leg** *(evidence: run-tests.sh passes only full, select and lane; `capped` and `ci` appear only as accepted values in `record.ORIGIN_OF_MODE` and `store.ORIGINS`, never written)*. They belong to Flight 3
  and the GitHub sortie.
- [x] **Tests pin the single-lane path** *(evidence: `test_a_parallel_child_neither_records_nor_adds_a_junit_flag`, `test_a_top_level_lane_run_records_a_run_and_its_failures`, `test_a_callers_junit_path_is_honored_in_every_form`)* (fake `PYTHON`, as in `tests/test_run_tests_lanes.py`):
  - a parallel child neither records nor adds a second `--junitxml`;
  - a top-level lane run records;
  - a caller `--junitxml` is honored.
- [x] **The opt-outs** *(evidence: `test_the_opt_outs_skip_the_recorder_before_python_is_called` parametrized; `failures.jsonl` stays at 23 lines across the unit runs, checked again below)*, checked in bash before `$PYTHON` is called:
  - `THE_ONE_TEST_HISTORY=0`;
  - `THE_ONE_TEST_MAP_RAW` set;
  - `THE_ONE_TEST_HISTORY_DIR` redirects the store.

  A test pins each. The unit tier and the existing `run-tests.sh` tests never write to the real
  store: after `make test-unit`, the line counts of `failures.jsonl` are unchanged.
- [x] **`record`** *(evidence: `tests/test_test_history_record.py`, 34 tests with synthetic junit; flight-log Leg 2 falsification list)*:
  - it reads only the lanes listed in `run.json`, turning junit into node ids through
    `scripts/test_map/baseline.py::node_id`;
  - it appends one `run` line and one `failure` per failed or errored item, with `origin` set
    to `gate` for `--parallel` and `lane` for `--lane`;
  - `fingerprint.json` stores the change map and `test_fp`. Each failure record carries
    `changed` from it.
  - **The change between runs** is `changes.changed_paths(c1, map1, c2, map2)`, from the
    earliest unresolved failure's commit and `changed` to this run's commit and fingerprint map.
  - `durations.json` is replaced only after the junit has parsed, so a killed recorder leaves
    the old file.
  - it resolves episodes under DD3's rule for recorded runs, as unit tests on synthetic junit
    show. `store.unresolved(node, worktree)` already filters by worktree and orders by `started`;
    `record` further keeps `origin in (gate, lane)` and `started <` this run's `started`, and
    classifies on the earliest. Only tests that **appear as passed in this run's junit** are
    resolved, so a `select` run or a partial lane never resolves a test it did not run:
    - same worktree;
    - only failures from runs that started earlier;
    - one resolution closes every earlier unresolved failure;
    - backfill failures are never resolved;
    - `infra` for lanes where every item errors or no junit was produced;
  - it classifies through `classify.py`;
  - it updates `durations.json` atomically.
- [x] **`seed-durations`** *(evidence: flight-log Leg 2 real runs, 5,468 ids seeded, second run seeds nothing)* seeds `durations.json` from `baseline-f1.json` once (DD7), then has
  been run for real.
- [x] **`import-squawks`** *(evidence: `test_import_squawks_labels_named_tests_and_is_idempotent`; flight-log: 10 squawks, 11 tests)* (DD8) is idempotent, keyed by squawk id, and has been run for real.
  The flight log records how many squawks and how many tests it imported.
- [x] **`report`** *(evidence: `tests/test_test_history_report.py`; flight-log totals 3,285 tests, 20 nonzero, 3,275 candidates)* (DD6) prints, per browser test function:
  - the score, catches, flakes, test-fixes, open, churn and full runs passed;
  - the last failure.

  Deletion candidates come at the end, and `--json` is available. The test universe comes from
  `--collect-only` as DD6 says, and retired tests with history are listed apart. It has been
  run for real, and the flight log records the totals:
  - the number of tests;
  - how many have a nonzero score;
  - the deletion-candidate count.
- [x] **`cases`** *(evidence: `test_cases_export_catches_with_both_commits_and_copy_the_message`; flight-log: 10 cases)* (DD9) exports each catch that has both commits. A case carries `fix_paths`,
  the commit subject and body copied in, and its cutoff. It has been run for real, and the
  count is logged.
- [x] **A dirty `fixing_commit` is resolved when read** *(evidence: `test_a_dirty_pass_reads_its_fixing_commit_from_the_reflog_in_report_and_cases`)* (DD1), through
  `reflog.next_commit_on`, in both `report` and `cases`.
- [x] **The backfill code is deleted** *(evidence: `grep -rn backfill scripts/test_history/` shows only reads of `backfill.jsonl`, docstrings and origin names)*. No module under `scripts/test_history/` imports it,
  `backfill-transcripts` is gone from the CLI, and `backfill.jsonl` is still read.
- [x] **A real recorded run** *(evidence: flight-log Leg 2 real runs shows the appended line)*: one top-level `--lane` run of a small lane, made under the
  `THE_ONE_TEST_NETNS=1` convention, appends a `run` record with `origin: lane` to the real
  store. The flight log shows the line.
- [x] **Clean checks** *(evidence: ruff check and format clean; `make test-unit` 13,389 passed, 12 skipped; `failures.jsonl` 24 lines before and after the unit run)*:
  - `ruff check` and `ruff format --check` are clean;
  - every module is under 800 lines (the module-size harness includes them);
  - `make test-unit` passes.

## Verification Steps
- `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_run_tests_lanes.py tests/test_test_history_store.py tests/test_test_history_classify.py tests/test_test_history_reflog.py tests/test_test_history_record.py tests/test_test_history_report.py tests/test_python_module_size.py -x --timeout 120`
- `wc -l <common>/the-one-test-history/failures.jsonl` before and after `make test-unit`; the
  count must not change.
- `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane <small lane> -x --timeout 120`,
  then the last `run` line in `failures.jsonl`.
- `.venv/bin/python -m scripts.test_history seed-durations`, then `import-squawks`, `report`
  and `cases`.
- `grep -rn backfill scripts/test_history/`: only the reading of `backfill.jsonl` remains.

## Implementation Guidance

1. **`record.py` and its tests first** (pure Python, synthetic junit and run.json in
   `tmp_path`, `THE_ONE_TEST_HISTORY_DIR` pointed at `tmp_path`).
   - Reuse `store.append`, `store.unresolved`, `classify.*` and `changes.*`.
   - The `fingerprint` subcommand writes DD2's file: the change map from `changes.py` and
     `test_fp` per test file.
2. **The hooks in `run-tests.sh`**, kept small: a bash function `history_on` that returns
   false on any opt-out, plus one fingerprint call and one record call per path.
   - **The script runs under `set -euo pipefail` (line 19).** So:
     - call `history_on` only inside an `if`, never as a bare `history_on && ...`;
     - guard every hook command and command substitution with `|| true`;
     - send all output to stderr.
   - The test-run order on the parallel path is: write the lane rcs, then `summary_done=1`,
     then the recorder, then `exit "$final"`.
   - **Parallel path:** after the `lane_dir` setup (about line 593), call fingerprint and write
     `run.json`. Write the lane rcs just before `summary_done=1` (about line 782), then call
     record. `exit "$final"` is untouched.
   - **Single-lane path:** in the lane branch (about lines 800-835), before `set -- -m browser
     ...`, decide whether to record. If it records and no caller junit is given, append
     `--junitxml=$tmp/lane.xml`. After `wait "$pgid"` (about line 905), call record. `exit
     "$rc"` is untouched.
   - Keep the hooks **outside** the `shell_lanes.py::regions` region (from the first `*_pat=(`
     to the end of `resolve_lane`, about line 410), so the test-map selector does not see a
     lane edit. Confirm with `python -m scripts.test_map select --range HEAD` (or the
     region test).
3. **Opt-out tests:** `_clean_env` in `tests/test_run_tests_lanes.py` sets
   `THE_ONE_TEST_HISTORY=0`. The new hook tests set it explicitly to `1`, with
   `THE_ONE_TEST_HISTORY_DIR=tmp_path`.
4. **Then:** `seed-durations`, `import-squawks`, `report`, `cases`, and their tests.
5. **Delete the backfill** modules and their test last. Move these into modules that stay
   first:
   - `backfill_episodes.engine_of` and `_ENGINE`;
   - the resolution-building shape from `_resolve`: `exercised_changed` and `tests_changed`
     from `classify_changes`, the infra, authoring and class ordering, and `fix_paths`
     filtered by `KEEP_PREFIXES`/`DIRTY_PREFIXES`;
   - `backfill.iso()`;
   - `__main__._usage(repo)`, into `classify` or `record`.
6. **Docs.**
7. **Real runs:**
   - `seed-durations`, `import-squawks`, `report`, `cases`;
   - one real lane run;
   - `make test-unit` in the background, with the store line count checked before and after.

## Edge Cases
- **No git or a detached HEAD:** `branch` is null, and recording still works.
- **A junit file is missing for a scheduled lane:** the lane's status is `no-junit`, and any
  of its failures are `infra`.
- **Engine-parametrized ids:** keep the full id. The engine comes from the id's
  `[chromium]` or `[webkit...]` suffix, or else from `THE_ONE_TEST_ENGINES`.
- **`selected-smoke` child:** it is in `run.json`'s lanes like any other. Its junit is
  `$lane_dir/selected-smoke.xml`.
- **The store dir does not exist yet:** `append` creates it.
- **The recorder is slow or hangs:** `timeout 60` kills it, the run's rc stands, and the run is
  simply not recorded.
- **A reused `TEST_LANE_DIR`:** `run.json` and the fingerprint are overwritten at the start,
  and old XML for unscheduled lanes is ignored.

## Files Affected
- `scripts/run-tests.sh`, `ci/tasks/browser.yml`
- `scripts/test_history/` (new modules; backfill modules deleted)
- `tests/test_run_tests_lanes.py`, the new `tests/test_test_history_record.py` and
  `_report.py`, and the deleted `tests/test_test_history_backfill.py`
- `the_one/agents.md`, `CLAUDE.md`
- The flight log

## Design Review
- **Cycle 1 (Developer, Sonnet): approve with changes; all incorporated.**
  - `summary_done=1` comes before the recorder.
  - `set -euo pipefail` safety, and the repo root from `dirname "$0"`.
  - Raw `lane_rc`, with `no-junit` derived from the xml.
  - The four junit flag forms.
  - A timed-out lane is not recorded, and the hook sits after the `--list` exit.
  - The helpers to move before the deletion are named.
  - The delta and the episode filter are stated.
  - The opt-out scope is narrowed to `_clean_env` plus CI.
  - Durations are written after the parse, and the report universe has a timeout.
  - No `capped` mode and no `ci` origin.
- **Cycle 2 (Developer, Sonnet): approve with changes (minor), incorporated.** This was the last
  cycle.
  - Signals are ignored during the recorder, so the exit code is kept.
  - The single-lane temp dir is cleaned up.
  - Only tests that passed in the junit are resolved.
  - The rewritten `rc` lines are named.

## Citation Audit
Checked against the working tree on 2026-12-09, after Leg 1 landed. Leg 1 did not touch
`run-tests.sh`.

**`scripts/run-tests.sh`:**
- line 593 — `lane_dir="${TEST_LANE_DIR:-}"`, the parallel lane dir setup (verified);
- line 606 — `summary_done=0`; line 637 — the cleanup's `summary_done -eq 0` branch, the abort
  path (verified);
- line 691 — the child env `RUN_TESTS_PARENT_PID="$$"`; line 710 — `--junitxml="$lane_dir/$l.xml"`
  per child (verified);
- lines 780-784 — the `PARALLEL_RESULT` line, `summary_done=1`, `exit "$final"` (verified);
- lines 800-835 — the single-lane branch (`resolve_lane`, `RUN_TESTS_SELECT_FILE`,
  `set -- -m browser ...`) (verified);
- lines 903-906 — `wait "$pgid" || rc=$?`, and `exit "$rc"` at the end (verified);
- line 410 — `resolve_lane()`, the end of the `shell_lanes` region (verified).

**Tests and the test map:**
- `tests/test_run_tests_lanes.py::_clean_env` (line 54) and `_run_parallel` (line 430), which
  builds on `_clean_env` (verified);
- `scripts/test_map/__main__.py:96` and `record_per_test.py:62` set `THE_ONE_TEST_MAP_RAW`
  (verified);
- `scripts/test_map/baseline.py::node_id(classname, name, repo)` (verified).

**Other:**
- `ci/tasks/browser.yml` runs `scripts/run-tests.sh --parallel 1` at lines 71-77 (verified);
- `scripts/test_history/store.py`: `append`, `read_all`, `first_resolutions`, `unresolved`,
  `store_dir` (Leg 1, verified);
- `scripts/test_history/classify.py`: `classify_changes`, `infra_lane`, `is_authoring`,
  `Usage.load` (Leg 1, verified);
- `<common>/the-one-test-map/baseline-f1.json` exists (verified).
