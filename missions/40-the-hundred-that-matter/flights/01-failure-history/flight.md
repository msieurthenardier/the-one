# Flight: Failure history

**Status**: completed
**Mission**: [The hundred that matter](../../mission.md)

## Contributing to Criteria
- [ ] Every local gate and lane run records its failures and what later fixed them, with the
      fixing commit and whether it was a real catch, a flake, a test fix or an intended change.
      The past month is backfilled once from session transcripts; after that, nothing reads
      transcripts.
- [ ] A test's score counts real catches; flakes and test fixes count against it; a test that
      never fails scores zero. A report lists the tests with no real catch, with how many full
      runs each has passed, as candidates for a later deletion decision.
- [ ] *(supports)* The replay over real catches (Flight 3): this flight exports the cases.
- [ ] *(supports)* Every browser test has a record (Flight 2): this flight provides the
      durations and the failure and run records that the catalog joins.

---

## Pre-Flight

### Objective
Build a compact, local failure history for the browser suite:
- a store of failures, their resolutions and run summaries, written by every gate and lane run
  from now on;
- a one-time backfill from the past month of session transcripts, built and run first because
  they expire daily, then deleted;
- scores and a report from the store alone;
- an export of real catches as replay cases for Flight 3.

### Open Questions
- [x] Store format? → DD1 (JSON lines, three record kinds; operator direction via ATC).
- [x] How is "never failed" told apart from "never ran"? → DD1 run summaries and DD6 (full runs only).
- [x] Where do backfilled commits come from? → DD4 (the git reflog).
- [x] Operator checkpoint? → none planned. The FD checks the class counts after Leg 1 and raises only if over the divert line (fewer check-ins rule, CLAUDE.md). No HAT (operator, 2026-12-09).

### Design Decisions

**DD1. The store: three record kinds in JSON lines.**
- **Location:** `<git common dir>/the-one-test-history/failures.jsonl`, append-only, beside
  Mission 39's stores (`scripts/test_map/store.py::store_dir` gives the pattern; this is its
  own directory). It lives inside `.git`, so it is never tracked.
- **JSON lines, not SQLite:** it matches the existing stores, and the volume is small (one line
  per failure and one per run, never one per pass).
- **`failure`:** `{kind, id, node, outcome (failed|error), commit, dirty, lane, mode, engine,
  ts, origin (gate|lane|ci|backfill|squawk), test_fp, changed}`.
  - `commit` is HEAD, and `dirty` says whether the tree had changes.
  - **`changed` is a map** `{path: blob-sha | null}` of every `the_one/` and `tests/` path that
    differs from HEAD, untracked included (`git hash-object`; null means deleted).
    - A path list alone cannot tell a flake from a catch, because a flight's work stays
      uncommitted (Architect, cycle 1).
    - The change between two runs is `git diff --name-only c1 c2`, corrected by the two dirty
      maps. Any hash works; this is not a cryptographic use.
- **Episodes:** consecutive failures of a node, up to its covering pass, form one **episode**,
  which is resolved once. Classification uses the episode's **first** failure, so one bug
  scores at most one catch.
- **`resolution`:** `{kind, failure: <first failure id of the episode>, node, fixing_commit,
  dirty, class, fix_paths, ts}`. It is written when a later run that covers the node passes it
  (DD3).
  - `fixing_commit` is HEAD at that pass. When the tree was dirty, the fix was uncommitted then,
    and the surviving reflog helpers (DD10) fill it later.
  - `fix_paths` lists the paths that changed between the failure and the pass, so a replay case
    knows the actual fix and not just a flight-sized commit.
- **Readers keep the first resolution per failure id.**
- **Worktree and branch:** every `failure`, `run` and `resolution` carries `worktree` (the
  toplevel path) and `branch`.
  - Worktrees share one store through the common dir, so a covering pass must come from the
    same worktree as the failure.
- **`fixing_commit` for a dirty fix is computed when it is read**, not written later. `report`
  and `cases` call DD10's `next_commit_on(branch, after_ts)` using the stored branch and
  timestamp. Nothing is ever appended after the resolution, so "first resolution wins" holds.
- **Backfill resolutions** also store their classification inputs:
  - the changed paths that T exercises;
  - a tests-changed flag.

  So a classifier change in Leg 2 can rescore them without the transcripts.
- **`run`:** `{kind, id, started, ts, mode (full|select|capped|lane), origin, commit, dirty,
  worktree, branch, engines, lanes: {lane: {rc, status (ok|failed|killed|no-junit)}},
  collected, passed, failed, errors, skipped_nodes}`. One line per run.
  - `started` is when the fingerprint was taken.
  - `skipped_nodes` lists skipped ids, so a skip is not counted as a pass.
- **Not stored:** per-test passes, and anything of a transcript's content.
- **Writes:** appends go through one function that does a single checked `os.write` of a whole
  line on an `O_APPEND` descriptor. A `run` line with `skipped_nodes` can reach tens of KB.
  Concurrent runs from separate worktrees then append whole lines.
- **Backfill records** go to a separate file, `backfill.jsonl`, in the same directory, so
  rewriting the backfill never races live appends. Readers read both files.
- **Location override:** `THE_ONE_TEST_HISTORY_DIR` replaces the default directory, for tests
  and scratch use.
- **Loss** (re-cloning or wiping `.git`) is accepted.

**DD2. Fingerprints, taken when a run starts.**
- **`test_fp`:** per test file, a hash of that file, `tests/conftest.py`, and every
  non-`test_*` module under `tests/browser/`, so a harness change counts as a test change.
- **`changed`:** the path-to-blob map (DD1).
- **Where they live:** written to `$lane_dir/fingerprint.json` before the first child (from
  Sortie 25, Architect cycles 1-2), so edits during a run do not mislabel it.

**DD3. Classification at resolution.** For a failure of test T and the next run that covers T
and passes it:

| T's code changed? | Tests changed? | Class | Score |
|---|---|---|---|
| yes | no | `catch` | +1 |
| no | yes | `test-fix` | -1 |
| no | no | `flake` | -1 |
| yes | yes | `change` | 0 |

- **"T's code changed"** means the paths that changed between the two runs (DD1's delta)
  intersect **the files T exercises**. Those come from Mission 39's per-test usage store
  (`per-test.json.gz`, read through `scripts/test_map/per_test.py::iter_tests`), with the
  file-level map (`map.json.gz`) as the fallback. A narrower rule than "any `the_one/` edit"
  keeps flakes from reading as catches (Sortie 25, Architect cycle 1).
  - **The per-test floor is left out.** Ids that 90% of tests run sit in the store's header
    and are not part of T's own files, so a shared-code fix does not make every failure a
    catch. The cost: a real bug in shared start-up code scores as `unknown`, not `catch`
    (accepted).
  - **JS** joins through the store's `js_ids` (script paths).
- **Stale usage:** if T's usage entry is missing or `shared`, the file-level entry is used; if
  both are missing, the class is `unknown` (0).
- **"Tests changed"** means T's own `test_fp` changed: its file or the browser harness. A fix
  that happens to touch some other unit test does not turn a catch into a `change`.
- **`authoring`:** a failure before T's function was first committed
  (`git log -S'def <name>' --reverse -- <file>`) is `authoring` (0).
- **`open`:** a failure with no later covering pass stays open (0).
- **Covering pass (recorded runs):** a run whose junit shows T passed, in the same worktree.
- **The episode rule for recorded runs:**
  - Runs are ordered by `started`, not by when they were appended.
  - A pass resolves only failures from runs that **started before it**. Otherwise a `--lane`
    run started before a failing `--parallel` run would close it as a flake.
  - One resolution closes **every** unresolved failure of that (node, worktree) that predates
    it, classified on the earliest.
  - `record` resolves only failures with `origin` `gate` or `lane`. Backfill failures left
    `open` stay open, since they have no change map and the delta would span weeks.
- **`infra`:** when every item of a lane in a run errors, or a lane has no junit, that lane's
  failures are classed `infra` (0). An environment blow-up must not mark hundreds of tests as
  flakes.

**DD4. The one-time transcript backfill.**
- **What it reads:** `~/.claude/projects/-home-cprch-projects-the-one*/**/*.jsonl` (main
  sessions and subagent files), from 2026-11-08.
- **One timeline per worktree.** Every transcript record is keyed by its **worktree root**,
  not its raw `cwd`, because `cwd` changes within a file (24 files have 2 to 18 values, such as
  `the_one/`, `missions/` and `evals/`). Main sessions and subagents alike merge into one
  timeline per root, ordered by timestamp, since they edit the same tree. The workflow splits the Developer, who edits, from the Reviewer, who runs gates; pairing
  within one file would leave most fixes `open` (Architect, cycle 1: 780 subagent files).
- **Finding results.** Each Bash `tool_use` is paired with its `tool_result`, and `FAILED` and
  `ERROR` node ids and the pytest summary line are found. Paths resolve against each record's
  `cwd`.
  - **Piped output is parsed too.** `tail` and `grep` normally keep pytest's `FAILED <node>`
    lines and its summary line, so they count. Only `head`, and a `grep` whose pattern cannot
    match the summary, are lossy. Of about 4,800 test runs, only 436 were foreground and
    unpiped, so this matters.
  - **Background runs** (`run_in_background`, about 600) are followed through the three ways
    their output is read later in the same timeline:
    - a Bash command on the output file;
    - the Read tool on it;
    - Monitor events (about 1,100 calls), which carry output.

    A completion `task-notification` carries only status, task id and output path, never the
    output. An exit-0 notification counts as a pass for a command whose scope is known.
  - **What a run covers:**
    - A `--parallel` run with no `--select` (`make test-browser`, `make gate-full`) prints
      each lane's rc, and a lane with rc 0 covers every test in that lane.
    - `make gate` deletes its selection file, so it covers nothing.
    - Otherwise, the named file, lane or node id.
- **Changes between a failure and its covering pass:** the Edit, Write and MultiEdit paths in
  the timeline.
  - A pair becomes `open` only for Bash commands **known to change the tree**: `ruff format`,
    `make format`, `git checkout`, `git switch`, `git stash`, `git pull`, `git merge`,
    `git rebase`, `git reset`, `git apply`, `git restore`, `patch`, `rm` and `mv`.
  - Test runners and other read-only scripts (`scripts/run-tests.sh`, `make gate`,
    `python -m scripts.test_map ...`) are exempt. Every script under `scripts/` would
    otherwise void nearly every pair.
  - Then DD3's table, with "changed" taken from those edits, and "tests changed" from edits to
    T's file or the browser harness.
- **Covering pass:** a later run that shows T as PASSED, or whose summary has 0 failed and 0
  errors. The run must name T's file, lane or node id, without `-k` or `--deselect`. Lanes
  resolve through today's definitions.
- **Episodes** as in DD1. `fix_paths` holds the edited paths.
- **Commits come from the reflog helpers (DD10):**
  - `commit` is HEAD at the failure's timestamp;
  - `fixing_commit` is HEAD at the pass, or, if the tree was dirty then, the next commit on the
    transcript's branch (`gitBranch`) after the pass.
  - A worktree with no reflog left (for example, the removed `sortie-20` worktree) gives null
    commits. That case is still counted, but it cannot become a replay case.
- **Accepted losses:**
  - output cut by `head`;
  - failures that sit only in `--parallel` lane logs no transcript read;
  - background runs whose output was never read.
- **Output:** `failure` and `resolution` records with `origin: backfill` go to
  `backfill.jsonl`. A second run refuses unless given `--replace-backfill`, which rewrites only
  that file.
- **Lifetime:** built and tested on synthetic transcripts first, then run on the real ones as
  early in Leg 1 as possible. Leg 2 deletes the command and its tests, so nothing reads
  transcripts after this flight.

**DD5. Recording from gate and lane runs.**
- **Parallel runs:** `run-tests.sh --parallel` writes the fingerprint before the first child,
  and calls `python -m scripts.test_history record --dir "$lane_dir" --mode <mode>` after the
  summary. The mode is:
  - `full` with no `--select`, **or with a selection that is FULL** (`sel_full=1`), since that
    runs every lane (most flight gates today);
  - `select` with a partial selection;
  - `capped` is reserved for Flight 3.
- **The parent writes `$lane_dir/run.json`:** the mode, `sel_full`, the engines, the
  scheduled lanes with each lane's rc, and `started`.
  - `record` reads **only the lanes listed there**. A reused `TEST_LANE_DIR` can hold old XML
    from lanes this run did not schedule.
- **Watchdog kills:**
  - The abort path (`summary_done=0`) is not recorded.
  - A lane with rc 137 or 143 inside a finished summary is recorded with status `killed`, and
    the run keeps its mode. DD6 leaves killed lanes out of "full runs passed".
- **Lane runs:** the single-lane path (`--lane X`) records **only when it is the top-level
  call**: `RUN_TESTS_PARENT_PID` is unset.
  - Every `--parallel` child also takes this path (`bash "$0" --lane $l ...
    --junitxml="$lane_dir/$l.xml"`). There, the hook must neither add a second `--junitxml`,
    which pytest would let override the parent's, nor record a duplicate run.
  - The fingerprint is written **before pytest starts** (DD2), into a temp folder.
  - If the caller passed `--junitxml` or `--junit-xml`, the hook records from that path.
    Otherwise it adds its own into the temp folder.
  - Afterwards it runs `record --mode lane --junit <path> --fingerprint <path> --lane <name>`.
  - Tests pin both: a parallel child neither records nor adds junit, and a top-level lane run
    records.
- **Not recorded:**
  - plain `pytest` runs;
  - **test-map recording runs**: the hook also skips when `THE_ONE_TEST_MAP_RAW` is set, which
    covers `python -m scripts.test_map record` and `scripts/test_map/record_per_test.py`.
    Their seconds are inflated by coverage, and they would count as `full` runs.
- **The opt-outs are checked in bash, before `$PYTHON` is called.** The recorder runs from the
  repo root (`cd` into a subshell), since `run-tests.sh` never changes into it.
- **Tests never touch the real store:**
  - `tests/test_run_tests_lanes.py` sets `THE_ONE_TEST_HISTORY=0` in `_clean_env`, so every
    run, `_run_parallel` included, uses it. Otherwise the fake `PYTHON` would run as the
    recorder, and its `env.$$` file would break `_children`.
  - So does every other test that drives `run-tests.sh`.
  - A unit test pins that the hook honors each opt-out.
- **CI:** `ci/tasks/browser.yml` sets `THE_ONE_TEST_HISTORY=0`. It is still in the tree until
  the GitHub sortie replaces it.
- **Time limit:** the recorder runs under `timeout 60`.
- **What `record` does:**
  - appends a `failure` per failed or errored item;
  - appends a `resolution` for every open failure whose node passed in this run;
  - appends one `run` line;
  - updates `durations.json` (DD7).
- **Never blocks the run:**
  - a recorder failure prints a warning and never changes the run's exit code;
  - it skips quietly with no git common dir, or when `THE_ONE_TEST_HISTORY=0` is set (for
    CI's `--parallel 1`, until the GitHub sortie);
  - a run whose watchdog aborts the whole run before its summary is not recorded (killed lanes
    inside a finished run are, as above).
- **Lane-scanner safety:** the hook code sits **outside** the lane-definition region that
  `scripts/test_map/shell_lanes.py::regions` scans. That region runs from the first `*_pat=(`
  line to the end of `resolve_lane`, and the selector treats edits inside it as lane-only
  edits. A test pins that the hook is outside it.

**DD6. Scores and the report.**
- **Score per test function:** catches minus flakes minus test-fixes, summed over its items.
  `change`, `authoring`, `unknown` and `open` count 0, and no failures means 0.
- **Full runs passed:** the number of `run` records with `mode: full` that meet all of these:
  - the run's engines include the item's engine;
  - the test's lane produced junit, and the lane was not killed;
  - the run is on or after the commit that first added the test's `def` (`git log -S`;
    history before a file rename is missed, which is accepted);
  - the test neither failed nor was skipped in it.
- **Churn:** commits in the last 90 days touching the files the test exercises. One
  `git log --name-only` call, joined per file.
- **The report:** `python -m scripts.test_history report [--since DAYS] [--json]` prints, per
  browser test function:
  - score, catches, flakes, test-fixes, open, churn, and full runs passed;
  - the last failure, with its commit and fixing commit.

  It ends with **deletion candidates**: no catch in the window, sorted by full runs passed.
  Deleting them is a later decision.
- **Test universe:** the report reads `pytest tests/browser -m browser --collect-only -q` with
  `THE_ONE_TEST_ENGINES` set explicitly, `PYTEST_ADDOPTS` cleared and
  `-p no:cacheprovider`. Retired tests with history are listed apart.

**DD7. Durations.**
- `<git common dir>/the-one-test-history/durations.json` maps each node id to its latest
  seconds, from every recorded run's junit.
- It is seeded once from Mission 39's `baseline-f1.json` (5,468 items, per-item seconds).
- It is not history: it is overwritten in place, through a temp file and a rename.

**DD8. Squawk flake labels.** `import-squawks` scans `squawks/*.md` for browser node ids or test
names in a squawk that calls them flaky ("flak" in its title or report).
- Each squawk adds one `flake` per named test, as a failure with `origin: squawk` and a matching
  resolution.
- It is idempotent: the squawk id is the record key.

**DD9. Replay cases for Flight 3.**
- **Command:** `python -m scripts.test_history cases [--json]` exports every `catch` that has
  both commits.
- **Each case:**
  - the failing node;
  - `commit` (the failure's) and `fixing_commit`;
  - `fix_paths`: the actual fix, because the commits are usually **flight-sized** (one commit
    per flight, then squash merges);
  - the fixing commit's subject and body, **copied into the case at export**, since squash-merged
    commits become unreachable once their reflog entries expire and gc runs;
  - the timestamps;
  - the origin.
- Flight 3 is told that the commits are flight-granular, and that the query source may be a
  flight summary.
- **Cutoff:** the case's own timestamp, so Flight 3 can score only on earlier history.
- The count is reported at landing. The mission's two-thirds bar needs enough cases, and
  Flight 3 checks that.

**DD10. Reflog helpers that outlive the backfill.** `scripts/test_history/reflog.py` holds:
- `head_at(worktree, ts)`;
- `next_commit_on(branch, after_ts)`, which uses the branch's own reflog. A deleted branch has
  none, so it falls back to the HEAD reflog's `checkout: moving from` entries.

Every entry whose message starts with `commit` counts as a commit: `commit`, `commit (amend)`,
`commit (merge)`, and `commit (initial)`. Leg 2's dirty-tree fill-in for recorded runs uses the
same module.

**DD11. Conventions.**
- **Node ids from junit:** reuse `scripts/test_map/baseline.py::node_id` to turn a junit
  testcase into a node id.
- **Module size:** add `scripts/test_history/*.py` to the harness list in
  `tests/test_python_module_size.py`, under the 800-line rule.
- **Untracked files:** `env.sh` and `ev*ls/` stay out of every commit.

### Design Review
- **Cycle 1 (Architect, Opus): approve with changes; all incorporated.**
  - DD5:
    - parallel children do not record or add junit;
    - tests and map recordings use the opt-out;
    - the store-dir override;
    - FULL selections recorded as `full`;
    - partial watchdog kills still recorded;
    - the CI opt-out.
  - DD4:
    - piped and background runs are parsed;
    - only commands known to change the tree void a pair;
    - one timeline per worktree.
  - DD1, DD2 and DD3:
    - `changed` as a path-to-blob map;
    - episodes;
    - `fix_paths`;
    - "tests changed" means T's own `test_fp`;
    - the per-test floor is left out;
    - JS joins through `js_ids`.
  - DD6: a definable "full runs passed".
  - DD9: flight-granular commits, with the message copied at export.
  - DD10: reflog helpers that survive the backfill.
  - DD11: conventions.
  - Low items: a separate `backfill.jsonl`, single checked writes, first resolution wins, and a
    recorder time limit.
- **Cycle 2 (Architect, Opus): approve with changes; all incorporated.** This is the last
  review pass for this flight.
  - The store:
    - live runs never resolve backfill failures;
    - `worktree` and `branch` on every record, with a same-worktree covering pass;
    - a dirty `fixing_commit` is computed when read;
    - backfill resolutions keep their classification inputs.
  - The episode rule:
    - runs ordered by `started`;
    - a pass resolves only earlier-started failures;
    - one resolution closes every earlier unresolved failure;
    - the `infra` class.
  - The recorder:
    - the parent's `run.json` lists the lanes and their rc;
    - the kill paths are reconciled;
    - the `THE_ONE_TEST_MAP_RAW` opt-out, `_clean_env`, bash-side checks, and running from the
      repo root;
    - the single-lane fingerprint before pytest, with explicit record arguments.
  - The backfill:
    - the timeline is keyed by worktree root;
    - three ways of reading background output;
    - lane rc 0 covers its lane;
    - `make gate` covers nothing.

### Citation Audit

Verified against `53b87875` (main):

| Citation | Status |
|---|---|
| `scripts/run-tests.sh` `--parallel`: per-child `--junitxml="$lane_dir/$l.xml"`, summary, `PARALLEL_RESULT`, `exit "$final"`; `lane_dir` from `TEST_LANE_DIR` or `mktemp -d` | verified |
| `scripts/run-tests.sh` single-lane path: `lane '$lane' matched no test files` → `exit 2`; no junit today | verified |
| `scripts/test_map/store.py::store_dir` → `common_dir / "the-one-test-map"`; `per_test_path` | verified |
| `scripts/test_map/per_test.py` docstring: per-test store format; `shared` → empty `py` | verified |
| `scripts/test_map/shell_lanes.py::regions` — the lane-only edit region from the first `*_pat=(` to the end of `resolve_lane` (Sortie 25, Architect cycle 3) | verified by Architect |
| `baseline-f1.json` in the test-map store: per-item seconds for 5,468 items (Sortie 25, Architect cycle 3) | verified by Architect |
| `git reflog --date=iso`: 850 entries back to 2026-08-28, 376 `commit` entries; one worktree (main) today | verified |
| Transcripts: 811 `.jsonl` under `~/.claude/projects/-home-cprch-projects-the-one*`, oldest 2026-11-08 (30-day cleanup) | verified 2026-12-08 |
| No rerun plugin, so failures reach junit and output | verified |

### Prerequisites
- [x] Mission 40 active; main at `53b87875`.
- [x] Per-test usage store and file-level map present.
- [x] Reflog covers the transcript window.
- [ ] Re-verify at Leg 1 start: the oldest transcript date (the window shrinks daily).

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete
- [x] Prerequisites verified (re-verify noted)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
A new package, `scripts/test_history/` (`__main__`, `store`, `fingerprint`, `classify`,
`backfill`, `record`, `squawks`, `report`, `cases`), with unit tests in `tests/test_test_history_*.py`
over synthetic junit, synthetic transcripts and a scratch git repo. There are two small hooks
in `scripts/run-tests.sh`, and docs in `the_one/agents.md` (a "Failure history (M40 F1)"
section), plus one line under CLAUDE.md Testing.

### Checkpoints
- [ ] Backfill run on the real transcripts; class counts in the flight log (Leg 1)
- [ ] FD check: `open` share at or under about 70%, or raise to the operator
- [ ] Gate and lane runs record; report and cases run; backfill code deleted (Leg 2)

### Adaptation Criteria

**Divert if**:
- More than about 70% of backfilled failures stay `open`: bring the counts to the operator
  before Leg 2.
- Recording needs changes inside `run-tests.sh`'s lane-definition region.

**Acceptable variations**:
- Covering-pass heuristics are tuned on the real transcripts in Leg 1, with the tuning recorded.
- Squawk parsing misses some flake mentions (a minor signal).

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses.

- [ ] `store-and-backfill` - store module (three record kinds, single-write append, dir override), change maps and episodes, classification (per-test store reader), reflog helpers (DD10), the transcript backfill (timeline per worktree, piped and background runs, explicit tree-changing commands; built and tested on synthetic transcripts, then run on the real ones into `backfill.jsonl`), class counts logged
- [ ] `record-and-report` - recording from `--parallel` and top-level `--lane` runs (child guard, opt-outs, FULL-as-full, partial kills, timeout, CI opt-out), durations seed, squawk flakes, scores and full runs passed, report, cases export, delete the backfill code, module-size harness entry, docs

---

## Post-Flight

### Completion Checklist
- [ ] All legs completed
- [ ] Code merged
- [ ] Tests passing
- [ ] Documentation updated

### Verification
- A failing `run-tests.sh --lane` or `--parallel` run appends `failure` and `run` records; a
  later passing run appends the `resolution` with class and fixing commit.
- `python -m scripts.test_history report` lists scores, full runs passed and deletion
  candidates.
- `python -m scripts.test_history cases --json` exports catches with both commits.
- No module under `scripts/` reads transcripts after Leg 2 (a grep pin).
- `make test-unit` passes; a `make gate` run records.
