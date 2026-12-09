# Leg: store-and-backfill

**Status**: completed
**Flight**: [Failure history](../flight.md)

## Objective
Build the failure store, change maps, episodes, classification and reflog helpers in a new
package, `scripts/test_history/`, then build and test the one-time transcript backfill and run
it on the real transcripts, writing `backfill.jsonl`. Log the class counts.

## Context
- Flight DD1, DD2, DD3, DD4 and DD10 are the spec; read them in full in `../flight.md`. DD11
  holds the conventions. Both Architect cycles are incorporated there.
- **Urgency:** Claude Code deletes transcripts older than 30 days (`cleanupPeriodDays` stays
  30, operator ruling). The oldest is from 2026-11-08, so each day loses about a day of
  history. Build and test the backfill first, then run it on the real transcripts in this leg.
  Do not wait for the flight's end.
- **Out of scope here (Leg 2):**
  - `run-tests.sh` hooks and recording from live runs;
  - `durations.json`, squawk import, the report, `cases`;
  - deleting the backfill.

  The store API built here must support Leg 2's recorder: append failure, resolution and run
  records, and find a (node, worktree)'s unresolved failures.
- **Privacy:** the backfill reads session transcripts. It must store only DD1 record fields
  (node ids, outcomes, commits, timestamps, worktree, branch, paths, classes), never command
  text, output text or message content.
  - Log and print only counts and node ids.
  - Never copy a transcript, or any part of one, into the repo, a fixture or the scratchpad.
  - Synthetic test transcripts are hand-written fixtures with invented content.

## Inputs
- Main at `53b87875`, on branch `flight/01-failure-history`.
- Mission 39's stores under `$(git rev-parse --git-common-dir)/the-one-test-map/`:
  `per-test.json.gz` and `map.json.gz`.
- Transcripts under `~/.claude/projects/-home-cprch-projects-the-one*/` (main and subagent
  `.jsonl` files).
- The git reflog (`git reflog --date=iso`, back to 2026-08-28).

## Outputs
- A new package `scripts/test_history/`, for example `__init__.py`, `__main__.py`, `store.py`,
  `changes.py`, `classify.py`, `reflog.py`, `backfill.py` (Leg 2 deletes `backfill.py`), each
  under 800 lines.
- Unit tests `tests/test_test_history_store.py`, `_classify.py`, `_reflog.py` and
  `_backfill.py`. `_backfill.py` is deleted in Leg 2 with the module.
- `tests/test_python_module_size.py`: `scripts/test_history/*.py` added to the harness list.
- **On disk, not in git:** `<git common dir>/the-one-test-history/backfill.jsonl`, written by
  the real run.
- Flight log: the leg entry with the class counts.

## Acceptance Criteria
- [x] **The store** (`store.py`) *(evidence: `tests/test_test_history_store.py`, e.g. `test_each_kind_appends_a_whole_json_line`, `test_append_does_one_checked_write_on_an_append_descriptor`, `test_the_first_resolution_per_failure_id_wins`, `test_the_directory_override_wins`, `test_unresolved_lists_a_node_and_worktrees_failures_ordered_by_started`)*:
  - it appends `failure`, `resolution` and `run` records exactly as DD1 specifies, each line
    with a single checked `os.write` on an `O_APPEND` descriptor;
  - it reads `failures.jsonl` and `backfill.jsonl` together, keeping the first resolution per
    failure id;
  - `THE_ONE_TEST_HISTORY_DIR` overrides the directory;
  - it lists the unresolved failures of a (node, worktree), ordered by `started`.

  Unit tests cover each.
- [x] **Change maps** (`changes.py`) *(evidence: the `repo` fixture tests in `tests/test_test_history_store.py`, scratch git repos, e.g. `test_the_change_map_holds_modified_untracked_and_deleted_paths_with_blob_shas`)* build DD1's `{path: blob-sha | null}` map for `the_one/`
  and `tests/`, untracked included, and compute the changed paths between two (commit, map)
  states. Tested on a scratch git repo created under `tmp_path`, never the real repo.
- [x] **Classification** (`classify.py`) implements DD3 *(evidence: `tests/test_test_history_classify.py`; flight-log Leg 1 class counts)*:
  - the table, using "T's code changed" against T's exercised files from the per-test store
    (per-test floor excluded, JS through `js_ids`), with the file-map fallback and `unknown`;
  - "tests changed" through T's own `test_fp`;
  - `authoring` through `git log -S`;
  - `open`, `infra`, episodes, and the first-failure rule.

  Each class has a unit test on synthetic inputs.
- [ ] **NOT MET AS WRITTEN (deliberate, see flight-log Deviations "Review fix (cycle 1)"):** `head_at` was removed as dead code once Leg 2 deleted the backfill, the only caller; `next_commit_on` and its reflog tests remain. **Reflog helpers** (`reflog.py`, DD10): `head_at(worktree, ts)` and
  `next_commit_on(branch, after_ts)`, with the `checkout: moving from` fallback for deleted
  branches, counting every `commit*` entry. Tested on a scratch repo with a real reflog.
- [x] **The backfill** (`backfill.py`, DD4) *(met at landing: 117 tests across four files per flight-log Leg 1; the modules and `tests/test_test_history_backfill.py` were deleted by Leg 2 by design)*:
  - a timeline per worktree root;
  - Bash `tool_use` and `tool_result` pairing;
  - piped output (`tail` and `grep` parsed; `head` treated as lossy);
  - background runs followed through a Bash read of the output file, the Read tool, and Monitor
    events;
  - covering scope (named file, lane or node; a `--parallel` lane at rc 0 covers its lane;
    `make gate` covers nothing; no `-k` or `--deselect`);
  - the explicit list of tree-changing commands;
  - Edit, Write and MultiEdit paths as the changes;
  - commits from `reflog.py`;
  - output to `backfill.jsonl`, with `--replace-backfill` required for a second run.

  Unit tests drive it with **hand-written synthetic transcripts** covering every case above,
  with each test named for its case.
- [x] **Resolutions store their classification inputs** *(evidence: `exercised_changed` and `tests_changed` are allow-listed resolution fields in `store.py`; flight-log Leg 1 schema additions)* (DD1: exercised changed paths and the
  tests-changed flag), so Leg 2 can rescore them without transcripts.
- [x] **The real backfill has run** *(evidence: flight-log Leg 1 "The real backfill"; `backfill.jsonl` has 3,767 lines in the git common dir)*: `python -m scripts.test_history backfill-transcripts`
  completed on the real transcripts, and the flight log records:
  - the transcript count and date range read;
  - test runs found, split into foreground, piped and background;
  - failures found;
  - episodes;
  - counts per class (`catch`, `flake`, `test-fix`, `change`, `authoring`, `unknown`, `infra`,
    `open`);
  - how many catches have both commits;
  - the `open` share.
- [x] **Leak check** *(evidence: `test_the_writer_rejects_unknown_fields_and_kinds`, `test_no_history_module_reads_transcripts` (falsified), flight-log Leg 1 leak check)*: no transcript text appears in `backfill.jsonl`. A unit test checks the
  record writer rejects unknown fields, and a scan of the real file shows only DD1 field names.
- [x] *(evidence: ruff clean, `make test-unit` 13,389 passed, 12 skipped)* `ruff check` and `ruff format --check` are clean on `scripts/` and `tests/`, and
  `make test-unit` passes, the module-size harness included.

## Verification Steps
- `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_test_history_store.py tests/test_test_history_classify.py tests/test_test_history_reflog.py tests/test_test_history_backfill.py tests/test_python_module_size.py -x --timeout 60`
- `.venv/bin/python -m scripts.test_history backfill-transcripts`, then a second run without
  `--replace-backfill` refuses.
- `.venv/bin/python -c` a read of `backfill.jsonl` that prints the set of keys and the counts
  per class. The keys are DD1's only.
- `make test-unit` (in the background; wait for its completion notification).
- `.venv/bin/ruff check scripts/ tests/` and `.venv/bin/ruff format --check scripts/ tests/`

## Implementation Guidance

1. **Store first** (`store.py`): the record dataclasses or dicts with an allow-list of fields
   per kind; `append(kind, record)`; `read_all()`; `unresolved(node, worktree)`; the paths
   (`store_dir()` through `git rev-parse --git-common-dir`, or `THE_ONE_TEST_HISTORY_DIR`).
2. **`changes.py` and `reflog.py`**, on scratch-repo tests.
3. **`classify.py`:** load T's exercised files once per process from the per-test store
   (`scripts/test_map/per_test.py::iter_tests`, with the header `floor` and `js_ids`) and the
   file map (`scripts/test_map/store.py::read_map`). Map node ids to store entries. Test it on
   a small synthetic store written in the test.
4. **`backfill.py`:**
   - First, learn the transcript structure by inspecting **field names and record types
     only**: `type`, `message.content[]` items such as `tool_use` and `tool_result`, `cwd`,
     `timestamp`, `gitBranch`, and subagent files. Do not print content.
   - Write synthetic fixtures modelled on that structure.
   - Build the timeline and pairing, then classification through `classify.py`.
   - Keep pure parsing functions separate from file IO, so the tests stay small.
5. **Run it for real**, as soon as its unit tests pass. Record the counts in the flight log.
   - If the `open` share is above about 70%, **stop and report it** (the flight's divert
     criterion). Do not tune heuristics past what the leg specifies.
   - A minor heuristic adjustment within DD4 (for example, a pytest summary regex variant) is
     fine; record it in the log.
6. `python -m scripts.test_history` dispatches subcommands with argparse. This leg needs only
   `backfill-transcripts`.

## Edge Cases
- **Engine-parametrized node ids** (`[chromium]`, `[webkit-info]`): keep the full id; T's
  function is the id without its brackets.
- **Unit-tier failures** (not under `tests/browser/`): record them too, since the store is
  general. Only reporting (Leg 2) filters to browser tests.
- **A failure and pass in the same command's output** (a rerun inside one command): each
  pytest summary is its own run, in order.
- **Timestamps:** compare in UTC, since transcripts use ISO Z and the reflog uses local offsets.
- **Worktrees** with no reflog (`sortie-20`): commits are null, and the case is still counted.
- **Huge transcripts:** stream line by line; never load all transcripts into memory at once.

## Files Affected
- `scripts/test_history/` (new package)
- `tests/test_test_history_store.py`, `_classify.py`, `_reflog.py`, `_backfill.py` (new)
- `tests/test_python_module_size.py`: harness list
- `missions/40-the-hundred-that-matter/flights/01-failure-history/flight-log.md`: the leg entry

## Citation Audit
Checked against the working tree at `53b87875`:
- `scripts/test_map/per_test.py::iter_tests(path)` at line 419 — iterates the per-test store
  - verified
- `scripts/test_map/store.py::read_map`, `store_dir(common_dir)`, `per_test_path(common_dir)`
  - verified
- `scripts/test_map/baseline.py::node_id(classname, name, repo)` returns `(node, file) | None`
  (Leg 2 uses it for junit) - verified
- `tests/test_python_module_size.py`: harness list built from
  `(REPO / "scripts" / "test_map").glob("*.py")`, about line 92 - verified
- The transcript window is still open: the oldest `.jsonl` is from 2026-11-08 (checked
  2026-12-09) - verified
- The reflog reaches back to 2026-08-28, 376 `commit` entries - verified 2026-12-08
