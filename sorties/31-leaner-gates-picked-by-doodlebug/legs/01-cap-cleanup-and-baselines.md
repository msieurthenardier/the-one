# Leg: cap-cleanup-and-baselines

**Status**: completed
**Flight**: [Leaner gates, picked by doodlebug](../flight.md)

## Objective
Record the cap stage's "before" numbers on an untouched tree, then make the mechanical cleanup of `cap.py` (a `cap_types.py` for the shared types, complete test stubs in place of the `getattr` shims) and prove that the cap stage's output is byte-identical after it.

## Context
- This is the first half of the flight's leg 1 (the flight's "pass 1a"). The Flight Director split it at leg design: the cleanup and the baselines need no design choice and carry their own proof, and the ranking change (leg 2, `doodlebug-picks`) is large enough without them.
- Flight design decisions this leg implements: **DD10** (the mechanical part of `cap.py`'s debt, first, with a byte-identical proof), the "before" half of **DD3**'s measure (the survey, `replay`) and the "before" half of **DD12**'s recorded check. Read those DDs in `../flight.md`.
- **Nothing in this leg changes what the gate picks.** No ranking rule, no new input, no doodlebug call. If the cleanup cannot be done without changing behaviour, drop that part and report it (DD10, the flight's Adaptation Criteria); the baselines are still owed.
- The "before" numbers are taken **before any source edit**, so they are numbers for `main` at `8cec1e34`. Leg 2 reads them as its "before" and takes the "after".
- `replay` is recorded as a baseline only and is labelled NOT BLIND (DD3): its ten cases are spent. Its result may be read and written down; no bar applies.
- The Mission 40 pattern this follows: `missions/40-the-hundred-that-matter/flights/04-room-for-the-query/flight.md` DD2 ("The byte-identical proof") and the flight log's "The frozen history snapshot (DD1)". The differences here: the Developer runs both sides (nothing is held back), and both sides run from this one working tree (before the edits, then after).
- Flight Director calls made at leg design (recorded in the flight log):
  - **The range for DD12's check is `e060aa96..8cec1e34`**, Mission 41 Flight 1 as it merged into `main` (one squash commit). The flight branch's own commit `0e4dfa06` is not on `main` and its branch may be deleted.
  - **The history snapshot is taken once, now, and reused by leg 2.** Test runs during the sortie write to the real history directory, so both "before" and "after" must read copies of one snapshot.
  - **The survey keeps its default `--top` (`835178a6`)**: the same 43 ranges Mission 40 froze its parameters on.

## Inputs
- Branch `sortie/31-leaner-gates-picked-by-doodlebug`, cut from `main` at `8cec1e34`. The working tree has only the sortie's own artifacts (untracked).
- The per-test store `<git common dir>/the-one-test-map/per-test.json.gz`, sha256 `a38ac264bf4a15690f9938b1172f541e66fe87d0c7e40e67211f8f99565e03d6` (read by the Flight Director on 2026-12-18; the same pin as Mission 40 Flight 4). It is not rebuilt in this sortie.
- The history directory `<git common dir>/the-one-test-history/` (`backfill.jsonl`, `durations.json`, `failures.jsonl`, `replay-cases.json`, the `catalog/` and `vectors.npz` caches).
- The session scratchpad for this sortie: `/tmp/claude-1000/s/964849364971/scratchpad/s31/`. Every copy, log and output of this leg goes under it, never in the repo or `$HOME`.
- `python` is not on `PATH` on this host: use `.venv/bin/python`.

## Outputs
- `<scratch>/s31/snap/`: one copy of the history directory, with `<scratch>/s31/snap.SHA256SUMS`.
- `<scratch>/s31/before/` and `<scratch>/s31/after/`: the survey report (Markdown and JSON), the `replay --json` output and the select-only check's output, each side's files plus their normalized forms and sha256 sums.
- New `scripts/test_history/cap_types.py`; `scripts/test_history/cap.py` smaller; `scripts/test_history/cap_rule.py` and other importers changed only where an import moves.
- `tests/test_test_history_cap.py` (and any other test file with a partial stub) with complete stubs.
- The flight log entry with the numbers and the proof table.

## Acceptance Criteria
- [ ] **AC1, the snapshot.** Before any command that reads the history, the real history directory is copied once (`cp -a`) to `<scratch>/s31/snap/`, and the sha256 of each of its four data files is written to `<scratch>/s31/snap.SHA256SUMS` and to the flight log. The per-test store's sha256 is read and recorded; if it is not `a38ac264…` the leg stops and reports. Every later command of this leg reads a **fresh `cp -a` copy** of the snapshot (one copy per run), never the snapshot itself and never the real directory.
- [ ] **AC2, "before" numbers, taken with no source edit in the tree** (`git status --short` shows only `sorties/31-…/` and is recorded):
  - **The survey**, twice, each on its own fresh copy: `.venv/bin/python -m scripts.test_history survey --history-dir <copy> --expect-store a38ac264bf4a15690f9938b1172f541e66fe87d0c7e40e67211f8f99565e03d6 --json --output <scratch>/s31/before/survey-N.json`, and once more without `--json` for the Markdown report (`survey.md`). The two JSON outputs are identical after normalization (AC4's rule), which shows the baseline is stable. Recorded in the flight log: the number of ranges, how many are FULL, how many overflow, the runtime, and for the old rule and the gate's rule (`cap.PARAMS`) the per-range change and query pick counts as the report prints them (a short table or the report's own summary lines, not the whole report).
  - **The replay**: `THE_ONE_TEST_HISTORY_DIR=<copy> .venv/bin/python -m scripts.test_history replay --json > <scratch>/s31/before/replay.json`. Recorded: caught N of 10, labelled NOT BLIND.
  - **DD12's select-only check**: `THE_ONE_TEST_HISTORY_DIR=<copy> .venv/bin/python -m scripts.test_map select --cap 100 --range e060aa96..8cec1e34 --source-only --query='<Q>' --explain > <scratch>/s31/before/select-check.txt`, where `<Q>` is Mission 41 leg 3's gate query word for word (`missions/41-sub-agents/flights/01-the-engine/flight-log.md:252`, the text between the single quotes after "Gate query:"). Recorded: the step and reason of every pick whose id starts with `tests/browser/test_studio_mcps_tab.py`, or "none picked"; the counts line; any warning line.
- [ ] **AC3, `cap_types.py`.** The types the cap stage's modules share (`Params`, `Pick`, `Capped`, `Inputs`, `CapError`, and the constants those types' defaults or the two rules' step lists need) are defined in `scripts/test_history/cap_types.py`. `cap` re-exports every moved name, so `cap.Inputs`, `cap.Pick`, `cap.CAP` and the rest keep working and **no importer outside `cap.py` and `cap_rule.py` has to change**. The three tunables that tests patch on the `cap` module (`INFILE_PER_FILE`, `QUERY_PER_FILE`, `QUERY_MAX_ITEMS`), and `_read`, `edited_functions` and `inputs`, stay defined in `cap` and are still read from `cap` at call time. The lazy `from scripts.test_history import cap_rule` inside `cap.rank` and `cap.run` becomes a module-level import **if moving definitions alone achieves it**; if it needs more than moves, it stays and the flight log says why in one line.
- [ ] **AC4, the stubs.** The four `getattr` shims in `cap.py` (`_all_areas`: `getattr(hits, "unmeasured", [])`; `inputs`: `getattr(measured, "breadths", {})`, `getattr(measured, "reached", {})`, `getattr(hits, "units", [])`) are plain attribute reads, and the comment that explains them is gone. Every test stub that relied on them carries the full shape (the real dataclass where that is simpler than a complete `SimpleNamespace`). No assertion in any test changes.
- [ ] **AC5, the proof.** After AC3 and AC4, the same three commands as AC2 run again, each on a fresh copy, into `<scratch>/s31/after/`. Each output is normalized by dropping its clock fields only (the fields are named in the flight log: for the survey's JSON the per-range and total seconds; for the replay's JSON `seconds`, `load` and `capped_files` as in Mission 40; for the select check the stage's own time if it prints one). The sha256 of each normalized "after" file equals its "before" file's. The flight log has a table: file, before sha256, after sha256, identical yes or no. A difference that is not a clock field fails the leg: find the cause, do not widen the normalization.
- [ ] **AC6, no behaviour change in the tests.** `tests/test_test_history_cap.py`, `tests/test_test_history_cap_rule.py`, `tests/test_test_history_survey.py`, `tests/test_test_history_replay.py` and `tests/test_standard_gate.py` pass. The diff of the test files holds stub shapes and imports only.
- [ ] **AC7, sizes and lint.** `scripts/test_history/cap.py` is shorter than 746 lines; no module under `scripts/test_history/` passes 800. `ruff check` and `ruff format --check` are clean on the touched files.
- [ ] **AC8, the gate.** `THE_ONE_TEST_NETNS=1 DOODLEBUG_RUN_LABEL=agent:developer make gate QUERY='<one sentence>'` passes. The flight log has the query, the `standard gate:` lines the gate printed (`capped:`, `left out:`, `engines:`, its last line) and the unit tier's counts. If the gate's last line asks for `make gate-full`, it is recorded and **not** run (flight DD12).

## Verification Steps
- AC1: `sha256sum -c <scratch>/s31/snap.SHA256SUMS` passes against the snapshot; `git status --short` shows nothing new under the repo from the runs.
- AC2 and AC5: the Flight Director re-hashes the normalized files under `<scratch>/s31/before/` and `<scratch>/s31/after/` and compares them with the flight log's table.
- AC3: `grep -n "import cap_rule" scripts/test_history/cap.py` shows where the import sits; `git diff --stat` shows no change in `survey.py`, `replay.py`, `cap_render.py` beyond imports (ideally none).
- AC4: `grep -n getattr scripts/test_history/cap.py` prints nothing.
- AC6: `PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/test_test_history_cap.py tests/test_test_history_cap_rule.py tests/test_test_history_survey.py tests/test_test_history_replay.py tests/test_standard_gate.py -x --timeout 60`.
- AC7: `wc -l scripts/test_history/*.py`; `ruff check` and `ruff format --check` on the touched files.
- AC8: the gate's output in the scratchpad log, and the flight log entry.

## Implementation Guidance

1. **Snapshot and pins first (AC1).** Read the per-test store's hash. Copy the history directory. Record the hashes. Record `uptime` and that no other test process of yours is running.
2. **"Before" numbers (AC2), with the tree untouched.** One command at a time, never two at once. The survey takes about three minutes; run it in the background and wait for its completion notification. The survey refuses the real history directory and an `--output` inside the repo; both are intended.
3. **Find the clock fields.** Diff the two "before" survey JSON files: whatever differs is a clock field or an instability. An instability (a pick that differs between two runs on the same inputs) stops the leg and is reported: the proof needs a stable baseline.
4. **`cap_types.py` (AC3).** Move definitions; change no logic. Keep `cap`'s module docstring true. `cap_rule` may import the types from either module; whatever it reads "at call time" from `cap` today it still reads from `cap`.
5. **The stubs (AC4).** For each shim, find the stubs that lack the attribute (`tests/test_test_history_cap.py` builds `hits` and `measured` as `SimpleNamespace`s in its `stage` fixture and in several tests), complete them, then make the read plain. Grep the other test files that stub `cap.inputs`' collaborators (`tests/test_test_history_replay.py`, `tests/test_test_history_survey.py`, `tests/test_test_map_select*.py`).
6. **"After" numbers and the proof (AC5).**
7. **The unit files (AC6), lint (AC7), then the gate (AC8).** Write the gate's query as one plain sentence about this leg's change.
8. **Flight log entry**, under "Leg Progress", in the format `.flightops/ARTIFACTS.md` gives: changes made, the numbers, the proof table, the gate lines, and anything unexpected.

## Edge Cases
- **The survey's first range is run twice by design** (a cold start is not a gate's cost): this is not an instability.
- **The old search needs its model and `numpy`**: if the survey's or the select check's output carries `query ranking unavailable`, the "before" numbers are not usable as they are; report it instead of recording them.
- **A stale-store warning** (the per-test store is older than `main`) is expected: record it, do not rebuild the store (flight Prerequisites).
- **`.doodlebug/results/`**: the gate's run writes a record there; it stays untracked for the commit at the flight's end. Do not delete it.
- **A test patches a name through `cap`** that the move would take away (for example `monkeypatch.setattr(cap, "X", …)` where the code now reads `cap_types.X`): the name stays defined in `cap`. Grep `tests/` for `setattr(cap` and for `"scripts.test_history.cap.` before moving anything.
- **The catalog sync collects the browser tests** (a pytest collect-only run inside the copy's cache): it is not a test run, but it is the reason one command runs at a time.

## Files Affected
- `scripts/test_history/cap_types.py` - new: the shared types and their constants
- `scripts/test_history/cap.py` - the types leave, re-exports stay; the four `getattr` shims become plain reads
- `scripts/test_history/cap_rule.py` - imports only, if at all
- `tests/test_test_history_cap.py` (and any other file with a partial stub) - complete stubs
- `sorties/31-leaner-gates-picked-by-doodlebug/flight-log.md` - the leg's entry
- `sorties/31-leaner-gates-picked-by-doodlebug/legs/01-cap-cleanup-and-baselines.md` - status only

## Citation Audit
Checked by the Flight Director against the working tree at `8cec1e34`, 2026-12-18.

- `scripts/test_history/cap.py` - 746 lines; `Params` (l.62), `CapError` (l.100), `Pick` (l.106), `Capped` (l.113), `Inputs` (l.140, `similarity: dict[str, float]` at l.158); `_Filler` (l.211); `rank` (l.401) and `run` (l.693) each import `cap_rule` inside the function ("imported here: cap_rule imports this module", l.408 and l.734) - verified
- `scripts/test_history/cap.py` `getattr` shims - l.552 (`_all_areas`), l.667, l.669, l.671 (`inputs`), with the comment at l.666 - verified
- `scripts/test_history/cap_rule.py` - `from scripts.test_history import cap, classify` at module level (l.30); reads `cap.QUERY_MAX_ITEMS` and calls `cap._query_picks`, `cap._infile_picks`, `cap._score_picks`, `cap._Filler`, `cap._unpicked` - verified
- Tests that patch names on `cap` - `INFILE_PER_FILE`, `QUERY_PER_FILE`, `QUERY_MAX_ITEMS`, `_read`, `edited_functions`, `inputs` (grep of `monkeypatch.setattr(cap, "` over `tests/test_test_history_*.py`); none patches `CAP` - verified
- `tests/test_test_history_cap.py` `stage` fixture (l.455 to l.515) - `hits` and `measured` are `SimpleNamespace`s; `measured` there already carries `breadths` and `reached`; other tests build `measured` with `function_hits`, `file_hits`, `warnings` only (l.593, l.694) - verified
- `scripts/test_history/__main__.py` - `survey --history-dir DIR [--expect-store SHA256] [--output FILE] [--json]`, `--top` default `835178a6` (l.241 to l.253); `replay --json` (l.236) - verified
- `scripts/test_history/survey.py::run_command` - refuses a history directory that is the real one and an `--output` inside the repository; exits 2 when the per-test store's hash differs from `--expect-store` (l.516 to l.538) - verified
- `scripts/test_history/store.py` - `THE_ONE_TEST_HISTORY_DIR` redirects the history directory (l.21, l.120) - verified
- `scripts/test_map/__main__.py` - `--range` works with `--cap` and `--query`; `--source-only` and `--explain` exist (flight Citation Audit, Architect) - verified at flight design, not re-read
- `missions/41-sub-agents/flights/01-the-engine/flight-log.md:252` - "Gate query: 'a new Sub-agents section on the agent Tools tab with a switch and a limit field, saved by its own PUT when the agent editor Save runs; the agent editor Save, create, rename, Cancel and delete flows, the Connectors section save, the Tools tab layout and the app guide could break'" - verified
- Per-test store sha256 `a38ac264…e03d6`; history data files today: `backfill.jsonl` `18a4dff3…`, `durations.json` `3270c298…`, `failures.jsonl` `09cbe10a…`, `replay-cases.json` `e26c24d1…` (the last two differ from Mission 40's snapshot where runs have been recorded since; `replay-cases.json` is unchanged) - verified

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
