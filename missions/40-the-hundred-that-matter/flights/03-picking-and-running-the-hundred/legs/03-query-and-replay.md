# Leg: query-and-replay

**Status**: completed
**Flight**: [Picking and running the hundred](../flight.md)

## Objective
Let the agent's query order the cap, then measure the whole selection against the bar:
- the `query` order for step 2, query ordering for 3a's weak picks, and 3b's query picks;
- `python -m scripts.test_history replay`: the 10 real catches replayed through the gate's own
  code path under both step-2 orders, scored against the 7-of-10 bar fixed in DD14, with
  breadth, contributions, step-2 ranks, floor flags and sensitivity rows, plus the backtest's
  "hit under cap" column;
- one capped run by hand for a real time;
- `floor.md`, the operator's checkpoint document.

The leg **ends at the operator's approval** of `floor.md` (the Flight Director brings it to the
operator; the Developer stops at `landed` with `floor.md` written).

## Context
- Flight DDs: DD7 (the order, the two step-2 orders), DD8 (query ranking and constants), DD12
  (`--explain` reasons, search failure), DD14 (the replay, every rule), DD15 (the time
  plausibility).
- **Leg 1 gives** `search.Session(repo, directory, *, prepared=None)` with `rank(query,
  candidates=None) -> [(record, similarity)]` (best first) and `rank_files`; `cases.load_snapshot`;
  the ref `refs/the-one-test-history/catch-0163769d`; `per_test_resolve.resolve(new_rev=...)`.
- **Leg 2 gives** `scripts/test_history/cap.py`: `Inputs`, the pure `rank(inp)`, `run(repo,
  sel, change, *, cap, query, engines, directory, base, new_rev, cutoff, files)`,
  `change_and_files`, `split_children`, `edited_functions`; constants `CAP`,
  `INFILE_PER_FILE`, `STEP2_ORDER = "hits"`, the reason prefixes, `NO_QUERY_WARNING`;
  `cap_render.py`; `report.scores(..., until=)`; `report.churn_index(..., until=)` (the 90-day
  window ends at the cutoff); the floor (22 functions, 30 items under both engines) and its
  guard; the runner's capped mode.
- **Leg 2's figures:** the replay range `3aa9ea94..0163769d --source-only` with no query picks
  100 items (floor 30, change 70), children of about 81 s each (estimated); a FULL-class
  range picks 40 (floor 30, score 10). Warm cap stage 2.6 s.
- **The cases** (`<history dir>/replay-cases.json`): 10, all failure commit `3aa9ea94`, fixing
  commit `0163769d` (subject `flight/3: batch A — chat instance factory, GleepGlorp drawer and
  its chat`), origin `backfill`, 2 fix events, area chats; failure timestamps 09:40:48Z (1
  case) and 09:47:22Z (9 cases) on 2026-11-20.
- **The "no run record" rule, read at leg design.** DD14 says "a case whose failing run has no
  run record is not counted as a pass". It comes from Flight 1's debrief recommendation 1:
  "a missing run record (a timed-out lane) is not a pass". All 10 cases are `backfill`
  failures with no `run` record (the store has 9 run records, none from backfill), so a
  literal reading would void the whole set. **FD reading, recorded in the flight log and put to
  the operator at the checkpoint:** missing evidence is never scored as caught: a case whose
  target cannot be found in the catalog, whose change cannot be computed, or whose replay
  errors counts as a **miss**, never a pass and never dropped.
- `scripts/test_map/backtest_cases.json`: 14 cases (`recorded` 5, `derived` 4, others not
  replayable or excluded); each has `commit`, `title`, `breaking_paths`, `failing[]` (`file`,
  `now`/`into`). `backtest.replay_case` replays `<commit>^1..<commit>`, source-only, `only` =
  `breaking_paths`.
- `search.strip_title` strips a leading `Mission|Sortie|Flight ...: ` label; it does **not**
  strip `flight/3:` (the first word is `flight/3:`).

## Inputs
Leg 1 and Leg 2's modules; `scripts/test_history/search.py`, `cases.py`, `classify.py`
(`base_of`, `file_of`, `VERSION`), `lanes.py`, `__main__.py`; `scripts/test_map/select.py`,
`backtest.py`, `diff.py`; `replay-cases.json`; `backtest_cases.json`.

## Outputs
- `scripts/test_history/cap.py` (and `cap_render.py`): the query orders, 3b, the constants.
- New `scripts/test_history/replay.py` (and a render module if size needs it), and the
  `replay` subcommand in `__main__.py`.
- `scripts/test_history/search.py`: `strip_title` extended for `flight/N:` (frozen rule).
- New `tests/test_test_history_replay.py`; `tests/test_test_history_cap.py` and
  `tests/test_test_history_search.py` extended.
- `missions/40-the-hundred-that-matter/flights/03-picking-and-running-the-hundred/floor.md`.

## Acceptance Criteria

### A. The query in the cap (DD7, DD8)
- [x] **A0. One trigger.** `rank` and `run` share one definition: the change is *triggered*
  when floors run, or there is a measured hit, or the selector picked files, or it is FULL.
  An untriggered change picks nothing, and `run` opens no search session and loads no model
  for it (A6).
- [x] **A1. Similarities, once.** When the sanitized query is non-empty and the change is
  triggered, `cap.run` ranks **all** collected records once through a `search.Session`:
  `Inputs.similarity: dict[function id, float]` (`record["test"]` → similarity).
  - **No second sync or annotate:** do not call `search.prepare(result=)` (it re-annotates with
    the default base and can recompute and write). Build `search.Prepared(result, fresh,
    resolved_dir, records)` from what `run` already holds and pass it as `Session(...,
    prepared=)`.
  - **The vectors cache:** `resolved_dir` is `directory`, else `store.store_dir(repo=repo)` when
    `catalog.history_on()`, else `None`. Passing `None` while history is on would skip the
    on-disk vectors cache and embed cold on every gate.
  - **Lazy import:** `search` (numpy) is imported inside the guarded block.
  - Any failure (an import error, `SearchError`, a model load error, anything the session
    raises) → no similarities, the no-query order everywhere, and a warning `query ranking
    unavailable: <reason>; using the no-query order`. Never a crash, never a `CapError` (DD8).
  - Sort keys use `-round(sim, 6)` as `search` does, so ties are stable.
- [x] **A2. Step 2's two orders.** `Inputs.step2_order` (`"hits"` or `"query"`, default
  `cap.STEP2_ORDER`), and a `run(..., step2_order=None)` seam. In both orders function-level
  hit items come before file-level-only ones.
  - `hits` (Leg 2, unchanged): hits, score, churn, shorter duration, id.
  - `query`: similarity of the item's function (descending), then hits, score, churn, shorter
    duration, id. With no similarities it is exactly `hits`.
  - The reason gains the similarity under `query`: `change:<score>/<hits><f|F>/<sim>`
    (similarity to 2 decimals).
  - The step-2 ordering is one helper that `rank` uses and that fills the diagnostics (A9).
- [x] **A3. 3a by query.** After the edited functions, the rest of 3a is ordered by the query:
  the picked files ordered by their best remaining candidate's similarity (ties: path),
  **fixed once before the first pass** (so the file rank in a reason is stable), and in each
  file its functions by similarity (ties: id), taken in passes of at most `INFILE_PER_FILE`
  (5) functions a file. Reason `in-file:<file rank>/<sim>` (file rank 1-based, in that
  ordering). With no similarities: Leg 2's no-query order and its warning,
  unchanged.
- [x] **A4. 3b, query picks.** After 3a, when there are similarities and the change is
  triggered (A0): the remaining collected
  functions in any file (not yet picked), files ordered by their best remaining function's
  similarity, at most `QUERY_PER_FILE = 3` functions a file and at most `QUERY_MAX_ITEMS = 40`
  items in all (the step's items, under the gate engines), each function's representative
  items as 3a takes them. Reason `query:<file rank>/<sim>`. Skipped with no query. Runs on
  FULL too (DD7).
- [x] **A5. Constants** `QUERY_PER_FILE` and `QUERY_MAX_ITEMS` sit beside `INFILE_PER_FILE`,
  each with a comment: tuned at the checkpoint (operator).
- [x] **A6. A no-op change stays a no-op:** a query alone never picks anything when the change
  triggers nothing (not FULL, no files, no floor trigger, no measured hit) (DD7). A test pins
  it.
- [x] **A7. Time:** the cap stage with a query, warm (catalog synced **and vectors cached**),
  stays under 15 s on the real tree; record cold and warm in the flight log (Adaptation
  Criterion: report a breach, do not tune it away). A cold vectors cache costs about 12 s on
  its own; that is a one-off after a description change, not the gate's warm cost.
- [x] **A8. Tests** (synthetic inputs to the pure `rank`): each order rule above, the
  per-file and total limits of 3a and 3b, the no-query fallbacks, a raising session degrading
  with the warning (via `search.LOAD_BACKEND`), a zero-vector query, and the no-op pin.
- [x] **A9. Diagnostics on `Capped`** (the replay reads them; no copied logic): the full
  step-2 order (every measured-hit item in order, with its level and hit count, not only the
  picked ones), the function-level and file-level counts, and the resolver's
  `fallback_lines`, `fallback_paths` and `added`. `--json` includes them; `--explain` prints
  the counts.
- [x] **A10. Seams on `cap.run`** for the replay: `step2_order=None` (A2), `floors=True`
  (`run_floors = bool(sel.floor_trigger or sel.full) and floors`), and `leak_added=False`,
  passed to `per_test_resolve.resolve(..., leak_added=False)`: in its `A` branch, when
  `leak_added` and the store measures the path, it resolves the file with
  `resolver.file_level(path, "added file (leaks)")` and accumulates it (file level), instead
  of listing it in `added`. Off by default; the gate never sets it.
- [x] **A11. Stale text:** `cap.py`'s `STEP2_ORDER` comment and module docstring (which say the
  query order arrives in Leg 3) and `select --query`'s help in `scripts/test_map/__main__.py`
  are updated.

### B. The replay (DD14) — `python -m scripts.test_history replay [--json]`
- [x] **B1. The cases** come from `cases.load_snapshot(directory)` only (never rebuilt from the
  store). No snapshot, or a fixing commit that no longer resolves (`git cat-file -e`): exit 1
  with the reason. The report prints the classifier version from the snapshot.
- [x] **B2. One replay per case, through the gate's own code path** (`cap.change_and_files`,
  `select.select`, `cap.run`; no copy of their logic):
  - **range** `<commit>..<fixing_commit>`, **source-only** (`select(..., source_only=True)`
    and the resolver's `files` without `tests/` paths);
  - **base** for freshness: today's merge-base (`freshness.default_base(repo)`), DD14's stated
    exception to DD4;
  - **`new_rev`** = the fixing commit (the resolver's explicit bypass, DD14);
  - **cutoff** = the case's `cutoff` field (equal to `failure_ts` in the snapshot): scores and
    churn see only earlier history;
  - **query** = the fixing commit's subject with its label stripped (B3);
  - **engines**: `sel.engines` when the selector sets them, else `["chromium"]` passed
    explicitly to `cap.run` (what `make gate` runs; never the environment's value);
  - **cap** 100;
  - `select` runs with its default test universe (the change's end revision); the candidates
    are today's catalog, as at the gate.
  Cases that share every input (commit, fixing commit, cutoff, query) reuse one `cap.run`
  result per order and variant. Each `cap.run` opens its own session (about 0.5 s warm): no
  shared-session seam is needed. The selection warning "map commit … is not an ancestor of the
  base" appears on every replay; the report shows it once, labelled as expected.
- [x] **B3. The query rule, frozen.** `search.strip_title` also strips a leading `flight/<N>:`
  label (e.g. `flight/3: batch A — …` → `batch A — …`), alongside `Mission|Sortie|Flight ...:
  `. The replay uses it. Use a pattern such as `^flight/\d+(\s+leg \d+)?: `; extend the pin at
  `tests/test_test_history_search.py:310`. **`search-check` stays as it is**: its history
  rows use the subject raw (`history_queries`) and no backtest title starts with `flight/`, so
  Flight 2's frozen check result does not move. The flight log says so.
- [x] **B4. Caught.** A case is caught when the capped selection picks its failing test: its
  `current` id (else `node`) when that id is a picked item; when the id carries no brackets,
  any picked item of that function under the gate engines (`classify.base_of(item) == id`).
  Today all 10 nodes are function ids with no brackets and no `current`; all are in the
  catalog. A target picked as a floor item is credited to the floor (the first step to pick an
  item keeps it); only the `floors=False` row (B7) shows whether it was needed. A target missing from the catalog,
  a change that cannot be computed, or a replay that raises counts as a **miss** (never
  dropped, never a pass; see Context), with the reason printed.
- [x] **B5. Per case, under each order** (`hits`, `query`): caught or not; the step that picked
  it (floor, change, in-file, query, score) or "none"; step 2's size (items with a measured
  hit under the gate engines, function-level and file-level counts) and the target's rank in
  step 2's order (or "no hit"), all read from `Capped`'s diagnostics (A9); the resolver's
  `fallback_lines` and `fallback_paths`; the per-step counts.
- [x] **B6. The result against the bar**, per order: `caught N of 10 (bar 7)`, PASS or FAIL,
  with the breadth beside it: fixing commits (1), fix events (2), areas (1, from
  `cases.case_areas`), classifier version.
- [x] **B7. The floor leak.** Each case says whether its target is a floor item (a floor-target
  flag). The bar is also computed **without the floor**: `cap.run(..., floors=False)` (a new
  seam: step 1 skipped, so its slots go to the other steps), per order. A pass that holds only
  with floor-caught cases is printed as "not earned".
- [x] **B8. Sensitivity rows** (per order, labelled, not the bar):
  - **non-source-only**: the same replay with `tests/` paths kept (the selector's and the
    resolver's);
  - **added files leaking**: `cap.run(..., leak_added=True)` (A10), labelled "leaks: the
    store recorded these files after the failure".
  Each row gives caught-of-10 and the changed cases.
- [x] **B9. Contributions table:** per case and order, which step picked the target; plus a
  count per step across the 10.
- [x] **B10. The backtest column** (no bar, labelled "written in hindsight"): Mission 39's
  `recorded` and `derived` cases from `scripts/test_map/backtest_cases.json`, each replayed
  through `cap.run` with the replay's rules: range `<commit>^1..<commit>`, source-only,
  `only` = `breaking_paths` (as `backtest.replay_case`), `new_rev` = the case's commit, today's
  merge-base for freshness, cutoff = the commit's committer date, query =
  `search.strip_title(title)`, Chromium; `select` with its default test universe, candidates
  from today's catalog. Column "hit under cap": any picked item from a failing file (`now`,
  else `into`), under each order. A failing file absent from today's catalog is "test gone"
  and counts in no total. Three commits appear twice with different `only` globs: they are
  separate cases.
- [x] **B11. Output:** a plain report (the tables above) and `--json` (the same data). The
  report states the frozen rules in one block (bar, cutoff, base, `new_rev`, source-only,
  added-file rule, query rule, engines, cap). `replay --write-capped DIR` also writes each
  distinct replay's capped file (`cap_render.capped_text`, per order) into *DIR*, so C1 runs
  exactly what the replay selected.
- [x] **B12. Tests** on a scratch repo and synthetic store/snapshot (`tests/_history_fixtures`
  helpers): a caught case, a missed case, a missing target counted as a miss, the floor-only
  pass flagged "not earned", the cutoff hiding a later resolution, a shared-input pair
  replayed once. No test reads the real history dir.
- [x] **B13. The real run**, on a fresh scratch copy of the real history dir: the full report
  (both orders), pasted into `floor.md` and summarised in the flight log. **If the bar fails
  under both orders**, that is an Adaptation Criterion: the Developer reports it with the
  contribution table and does not tune anything to pass it.

### C. A capped run by hand (DD15 plausibility)
- [x] **C1.** On a scratch history copy, take the capped file `replay --write-capped` wrote for
  the 9-case replay under the `query` order (the CLI's `select --cap --range` is not the
  replay's selection: it has no `new_rev`, base, cutoff or engine seams) and run it: `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --parallel 3
  --select <file>` with `THE_ONE_TEST_HISTORY_DIR` at the copy. Record item count, the three
  children's walls, the total wall, the result and the host load (`uptime`) in the flight log
  (not the quiet reading: that is Leg 4's DD15). Failures are triaged as the crew file says.

### D. `floor.md` (the checkpoint)
- [x] **D1.** `missions/40-the-hundred-that-matter/flights/03-picking-and-running-the-hundred/floor.md`
  holds, in this order:
  1. **Decisions asked of the operator**, each with a recommendation and its reason:
     - the floor list (as proposed, or changed);
     - the two flagged contracts (the chart-corpus check and the JS API error shapes): add to
       the floor or not, with their items and seconds;
     - the markdown-sanitization `cases=` choice (Leg 2: the sorted-first payload only, or more
       at 5 + 4 items);
     - the step-2 order (`hits` or `query`);
     - the query constants (`INFILE_PER_FILE`, `QUERY_PER_FILE`, `QUERY_MAX_ITEMS`);
     - step 4's scope (positive scores on FULL only, as now, or otherwise);
     - the reading of "no run record" (Context).
  2. The proposed floor: kind, name, test, items under each engine, seconds, and a floor-target
     flag where an entry is a replay target.
  3. The replay result and tables (B5-B10), both orders side by side.
  4. The capped run's time (C1) and Leg 2's E3/E4 times.
  5. A sample `--explain` of the replay's own `Capped` (the 9-case replay, `query` order) and a
     sample gate summary (the counts per step, the engines, the query or the no-query
     warning).
  6. **What the replay can and cannot tell**, stated plainly: at leg design a no-query probe
     filled the cap from step 2 (floor 23, change 77, in-file 0, query 0) and caught 3 of 10
     under `hits`. On this range the bar is decided by step 2's order and the floor, and the
     replay gives no evidence for 3a's and 3b's constants. Say what evidence the constants rest
     on instead.
- [x] **D2.** The leg ends `landed` with `floor.md` written and the flight log's Leg 3 entry
  saying the checkpoint is pending. The Developer makes no floor or constant change on its own
  beyond what this leg specifies.

### E. Close
- [x] **E1.** Every module under 800 lines; `ruff check` and `ruff format --check` clean;
  the ref and the snapshot re-verified; `THE_ONE_TEST_NETNS=1 make gate` passes, its selection
  line recorded. Legs 1-2's uncommitted HARNESS edits are still in the working tree, so expect
  FULL even though this leg's own paths would select the unit tier only.

## Verification Steps
- `.venv/bin/python -m pytest tests/test_test_history_cap.py tests/test_test_history_replay.py tests/test_test_history_search.py -x --timeout 300 -q`
- `THE_ONE_TEST_HISTORY_DIR=<scratch copy> .venv/bin/python -m scripts.test_history replay`
  (and `--json`).
- C1's runner output; `floor.md` present with D1's sections.
- `THE_ONE_TEST_NETNS=1 make gate`.

## Implementation Guidance
1. Re-verify the ref and the snapshot.
2. A (pure `rank` first, with tests; then `run`'s session wiring; then time it).
3. B3 (`strip_title`) before B, since the replay's query depends on it.
4. B: the replay module calls `cap.change_and_files`, `select.select` and `cap.run` with the
   seams; add `floors=` and `step2_order=` seams to `cap.run` rather than copying logic. Keep
   the report rendering in its own module if `replay.py` nears 400 lines.
5. B13 on the real tree (scratch copy), then C1, then `floor.md`, then the gate. The replay
   is about 16 `cap.run` calls at about 6 s each; record its wall time and the host load.

## Edge Cases
- A case whose target is parametrized under both engines while the replay runs Chromium:
  only the Chromium item counts.
- The 9 cases sharing a cutoff share one replay per order; the 10th (09:40) has its own.
- A query that embeds to a zero vector: similarities all 0, order falls to the tie-breaks
  (no crash).
- The search session failing in the replay: every case runs the no-query order, and the report
  says so at the top (the bar is then measured without the query, which the operator must see).
- A backtest case whose failing file no longer exists: "test gone", not a miss of the cap.

## Files Affected
- `scripts/test_history/cap.py`, `cap_render.py`, `search.py`, `__main__.py`; new
  `scripts/test_history/replay.py` (and maybe `replay_render.py`).
- `scripts/test_map/per_test_resolve.py` (the `leak_added` seam), `scripts/test_map/__main__.py`
  (the `--query` help text).
- `tests/test_test_history_cap.py`, `tests/test_test_history_search.py`; new
  `tests/test_test_history_replay.py`.
- New `missions/.../03-picking-and-running-the-hundred/floor.md`.
- No docs (Leg 4).

## Citation Audit
Verified at leg design against the working tree (Legs 1-2 landed, uncommitted):
- `cap.Inputs` (line 95) fields; `cap.rank(inp)` (line 184): floors, step 2 `hits` order,
  edited, 3a passes of `INFILE_PER_FILE`, step 5 by score; `cap.run` (line 373) signature and
  flow; `STEP2_ORDER = "hits"` (line 39); `NO_QUERY_WARNING` (line 55).
- `search.Session` (Leg 1); `search.strip_title` (TITLE_LABELS `Mission`, `Sortie`, `Flight`).
- The store: 2,349 failure, 1,442 resolution, 9 run records; the 10 cases' failure records have
  `origin: backfill` and no `run` field; no run record has `origin: backfill` (read at leg
  design).
- `backtest_cases.json`: kinds `recorded` ×5, `derived` ×4, `unreplayable` ×2, `excluded` ×3;
  `backtest.replay_case` (line 78) uses `<commit>^1..<commit>`, `source_only=True`, `only =
  breaking_paths`.
- Design review (Developer, Sonnet, 2026-12-10): approve with changes, 4 high, 4 medium, 6
  low; all incorporated above.
  - High: the diagnostics the replay needs were not on `Capped`; there was no seam for
    leaking added files; the search session's wiring would re-annotate or embed cold; the CLI
    sample would not reproduce the replay's selection.
  - Its probes, on a scratch copy:
    - the warm stage takes 5.7 s with no query, plus about 0.5 s of session and 8 ms of
      ranking;
    - all 10 case nodes are in the catalog;
    - all 9 backtest commits resolve;
    - a no-query replay picks floor 23 and change 77 and catches 3 of 10 under `hits`.
