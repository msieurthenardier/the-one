# Leg: history-follows

**Status**: completed
**Flight**: [The test catalog and search](../flight.md)

## Objective
Make Flight 1's history follow a test through its aliases: `aliases.canonical` and
`predecessors`, used by `report.build`, `record.resolve_passes` (behind a collect-free catalog
sync in the recorder), `classify.is_authoring`, `classify.Usage`, the durations join and
`cases.build`, with no change to any result when no alias exists.

## Context
- Flight DD5 (consumers, limits), DD3 (the recorder is a collect-free reader with a 10 s budget
  that never bootstraps and never blocks the run's appends), DD1 (`HISTORY=0`: in-memory aliases
  feed the same read).
- **Legs 1 and 2 landed** (uncommitted): the catalog and its sync; `alias` records in the store
  (`{kind, id, ts, gone, old, new, how, similarity, worktree, branch, commit}`, function ids);
  `SyncResult.aliases` holds the matches of a sync in every mode. Hand-off from Leg 2: two ids can
  carry aliases in both directions (an undo, a redo after an undo), and the latest alias between
  two ids points the current way; `gone` can be later than the real rename, so nothing here may
  bound history by `gone`.
- **This leg changes Flight 1's interfaces and the recorder's path** (high risk): `resolve_passes`,
  `is_authoring`, `classify_changes`/`Usage.exercised` signatures, `report.run_report`'s universe
  source, the `resolution` kind's fields, and a catalog sync inside `run-tests.sh`'s 60 s hook.
- The real store holds no aliases today, so on the real store every output must be unchanged
  (the flight's divert criterion).

## Inputs
- Legs 1-2 code; Flight 1's `report.py`, `record.py`, `classify.py`, `cases.py`, `episodes.py`,
  `store.py`.

## Outputs
- New `scripts/test_history/aliases.py`.
- `store.py` (`passed_as` on resolutions), `record.py`, `classify.py`, `report.py`, `cases.py`,
  `catalog.py` (durations fallback), `catalog_cli.py` if it joins differently.
- New `tests/test_test_history_aliases.py`; Flight 1's test files extended where their functions
  change.

## Acceptance Criteria
- [x] (evidence: 43 tests in `tests/test_test_history_aliases.py`; 4 falsifications) **`aliases.py`** (DD5), pure functions over alias dicts (the store's `alias` records plus
  any in-memory ones, **deduplicated by `id`**: the store copy and the `SyncResult` copy of one
  mint share an id). An `Index` built once from the aliases (forward `old -> [aliases]`, reverse
  `new -> [aliases]`, each list ordered by `ts` then file order) is what the functions take, so
  `canonicalize` never rebuilds it per record. `universe` is a **set of function ids** (callers
  holding items reduce them with `classify.base_of`).
  - `canonical(function, universe, index) -> str`:
    - **identity wins:** a function in `universe` maps to itself, whatever aliases exist;
    - otherwise a depth-first walk over aliases whose `old` is the current id, with a
      **per-path** visited set (a cycle ends that path, never the whole search, and nothing is
      memoized per node). It returns the first universe function reached, trying a node's
      outgoing aliases in order of latest `ts` first (equal `ts`: later in file order first);
    - **`ts` orders choices; it does not constrain hops.** (Leg-level refinement of DD5's "hops
      whose `ts` is at least the previous hop's": `ts` is the mint time in whichever worktree
      synced, not the rename order, so worktree B minting X→Y at t5 after worktree A minted Y→Z
      at t3 would otherwise strand X's history. Undo and redo are still settled: identity wins,
      and the latest alias between two ids is tried first.)
    - no path reaches the universe → the input unchanged (an alias minted on an abandoned branch
      leads nowhere and is ignored);
    - **cost bound:** per `(index, universe)`, one reverse breadth-first pass from the universe
      gives the set of ids that can reach it; the walk expands only those ids, so an id outside
      that set returns at once and the walk never enumerates dead paths. A test with a 12-node
      complete alias graph and no live node finishes in well under a second;
    - two live targets reachable by different paths: the latest-`ts`-first order picks one
      (stated limit, pinned by a test);
    - `ts` values compare as strings (the store's ISO UTC stamps, `common.now_iso`), ties by
      file order;
    - **no universe** (`None` or empty: no catalog) → the identity for every id.
  - `canonical_node(node, universe, index) -> str`: the function part (`classify.base_of`)
    mapped, the parametrize suffix kept (`old[x]` → `new[x]`). Stated limit: if the new
    function's parametrize ids differ, the mapped item matches nothing live.
  - `predecessors(function, index) -> list[str]`: every function that reaches `function`
    backwards through aliases (`new == current`), breadth first (nearest first; within a level,
    latest `ts` first), each id once, cycle-guarded. Branching (two olds into one new) yields both.
    It takes the universe too and **excludes the input itself and every live id** (after an undo
    `predecessors(Y)` would otherwise reach Y; a live copy must not lend its first-commit time or
    usage).
  - `canonicalize(records, universe, index) -> list[dict]`: shallow copies of only the records
    that change, with `failure.node`, `resolution.node` and every `run.skipped_nodes` entry
    mapped, and a read-only `orig_node` on each copy whose `node` changed (never written: these
    copies never reach `store.append`). With no aliases it returns the input list itself. The
    input list and its dicts are never mutated.
  - Tests cover each rule, including: identity wins for a restored id; a chain X→Y→Z; the
    cross-worktree order (X→Y minted after Y→Z, Z live → X maps to Z); an alias whose target is
    not in the universe (ignored); two aliases from one `old` (one into the universe wins; else
    the latest); X→Y, Y→X, X→Y with the current id Y (X maps to Y) and with the current id X (Y
    maps to X); X→Y→X→Y with both ids absent (unchanged); equal `ts` (file order); a cycle; empty
    universe and `None`; duplicate aliases in the store and in memory; branching predecessors.
- [x] (evidence: Flight 1 tests pass; one forced edit, see flight log) **No change without aliases:** with an empty alias set, `canonicalize` returns records
  equal to its input, and `report.build`'s output (minus `generated`) on Flight 1's existing
  report fixtures is unchanged; every Flight 1 test passes unedited, except where a signature
  this leg changes forces an edit (each such edit listed in the flight log).
- [x] (evidence: report tests in the aliases file) **`report.build`** canonicalizes the records (aliases from the same `store.read_all` plus
  an `aliases=` argument for in-memory ones) against the universe's functions before episodes,
  runs and `failed_in` are built, so a renamed test's failures, catches, open count and last
  failure land on its current id, and the old id no longer appears under "retired".
  `last_failure.node` shows the canonical id (intended). An old-id and a new-id failure of one
  worktree now merge into one episode (fewer open episodes when an alias exists: intended,
  tested). Full runs passed restart at a rename (`first_def_times` is keyed by the current
  name): stated limit, pinned by a test. The `churn` usage lookup uses the predecessor fallback
  (below). Stated limit: aliases point old to new only, so a branch whose tree still has X sees
  Y's history as retired.
- [x] (evidence: `report.catalog_universe`; forced test edit made) **`report.run_report`** takes its universe from a catalog sync
  (`catalog.sync(repo, directory)`; `report.build` keeps taking the item list `universe_of`
  returns, and the function set for `canonicalize` is `{base_of(i) for i in items}`, i.e. the
  collected functions; the recorder's universe is instead every catalog record id, collected or
  not, which differs by the 6 pixel functions, harmlessly), not a
  second collect, and passes `SyncResult.aliases` in. When the sync's collect failed (its notes
  say so, or the catalog has no collected record), it keeps today's behaviour exactly: no
  universe (`None`), the failure reason as `note`, history only; no second collect is attempted.
  The catalog's notes go to stderr. Same for `cases.run_cases`. The forced test edit:
  `tests/test_test_history_report.py` around lines 289-292 monkeypatches
  `report.collect_universe` and asserts `universe_note`; it now patches `catalog.COLLECT` to fail
  instead, asserting the same note. `report` and `cases` import `catalog` inside the function
  (`catalog` imports `report`, which imports `record`: no module-level cycle).
- [x] (evidence: 5,468 items and 3,285 functions, both sets equal) **Universe equality on the real repo:** the function set of `universe_of` after a real
  sync (scratch history dir) equals the function set of `report.collect_universe(repo)`, and
  their item sets are equal; recorded in the flight log (Leg 1 counted 0 collected functions
  outside the AST set; a difference is reported, not papered over).
- [x] (evidence: classify tests in the aliases file) **`classify`:**
  - `is_authoring(repo, node, failure_ts, earlier=())`: the first-commit time is the earliest
    non-`None` `first_commit_ts(repo, file_of(f), function_name(f))` over the node's function and
    each `earlier` function, **each in its own file** (a move changes the file; `git log -S --
    <deleted path>` works for a path that no longer exists); authoring when there is none or the
    failure is before it.
  - `Usage.exercised(node, earlier=())`: the node's own per-test entry, else the first predecessor
    (in `earlier` order) with a per-test entry, else the file-level map of the node's file, else
    of a predecessor's file; `None` when nothing knows it.
  - `classify_changes(usage, node, changed, earlier=())` passes `earlier` to `exercised`;
    `tests_changed` still uses the failure node's own file (a fix across a rename scores
    `change`: DD5 stated limit, pinned by a test).
  - Defaults keep today's behaviour exactly for every existing caller.
- [x] (evidence: 7 resolve_passes tests) **`record.resolve_passes`** takes `universe` and `index` (default: none → today's
  behaviour). A passing node `P` closes the unresolved gate/lane failures of every node `O` with
  `canonical_node(O) == canonical_node(P)`, which includes `O == P` (so a pass reported under
  the old id, e.g. a run that started before a mid-run rename, still closes its own failure),
  under Flight 1's existing rules (same worktree, started before this run, the earliest open
  failure classifies the episode). It iterates over the **distinct** pending `O` whose canonical
  node is in `{canonical_node(P) for P in passed}`, so a run that passes both `X[c]` and `Y[c]`
  resolves each failure once; `passed_as` is omitted when `O` itself passed, else it is the
  sorted-first passing `P` with that canonical node (a test). A written `passed_as` is history:
  a later alias never changes it. Classification
  uses `O`: `changes.changed_paths` from `O`'s failure, `classify_changes(usage, O, delta,
  earlier=predecessors(base_of(O)))`, `is_authoring(repo, O, ts, earlier=...)`. Each resolution
  keeps `node: O` and, when `O != P`, adds `passed_as: P` (a new optional field in
  `store.RESOLUTION_FIELDS`). Tests prove: a rename then a pass under the new id closes the old
  id's failure with the old id's classification; a pass under the old id after the recorder's
  own sync minted the alias still closes it; a copy (both ids live) does not close the other.
- [x] (evidence: 4 recorder tests) **The recorder's sync** (DD3, DD5): `record.record` (and so `record_parallel`) appends the
  run's failures (and infra resolutions) and the `run` record **first**, then runs
  `catalog.sync(repo, folder, collect=False, budget=10)`, then resolves and appends the
  resolutions. So a slow or hung sync that the shell's 60 s cap kills loses only that run's
  resolutions, never its failures or run record (`first_resolutions` and `episodes` are
  order-independent). The sync and the alias read sit inside one `try/except Exception` (any
  exception from `sync`, `renames.mint` or `aliases`) that prints one stderr line and continues
  with no universe. The universe is the synced catalog's record ids (the AST set, collected or
  not); the aliases are the store's (from the `records` already read) plus `SyncResult.aliases`,
  deduplicated by `id`. It never bootstraps (a missing catalog → no universe → identity). Tests:
  `catalog.sync` raising still writes failures, resolutions and run; a `sync` stub that sleeps is
  not needed (the ordering is the guarantee), but a test asserts the failures and run are
  appended before `sync` is called.
- [x] (evidence: rename and move clone proofs, PROOF OK both) **A rename followed straight by a lane run** keeps history (flight Technical Approach,
  Leg 3), proven in a `git clone --local` under `$HOME/the-one-f2-l3-clone` with a scratch
  history dir and crafted junit, driven by a scratchpad script that calls this tree's
  `record.record(Path(<clone>), ..., directory=Path($H), usage=...)` (the CLI always records
  into `store.REPO`). The clone has no Mission 39 usage stores, so the driver passes
  `usage=classify.Usage(per_test={<X's function id>: {<a real app file>}})`, making the verdict
  observable:
  1. sync the catalog (collecting); seed a `failure` for `X[chromium]` with `store.append`
     (origin `lane`, commit = the clone's HEAD, a change map from `changes.change_map`, `started`
     before the run);
  2. rename `X` to `Y` in the clone (body unchanged), uncommitted, and edit the app file named in
     the usage (so the delta touches what X exercised);
  3. record a crafted junit where `Y[chromium]` passes → the collect-free sync mints `X -> Y`,
     and a resolution closes the `X` failure with `node: X[chromium]`, `passed_as:
     Y[chromium]`, `exercised_changed` naming the app file, and the `class` and `tests_changed`
     that `X` gives (a renamed test's file changed, so `change`: DD5's stated limit);
  4. a collecting sync (as `run_report` does; it honours `collect_pending`), then `report.build`
     with its universe shows the episode under `Y`, and `X` is not listed as retired;
  5. `cases.build` (or its rows, if the episode is not a catch) shows the current id beside the
     historical one.
  The same with a move to another file (`first_commit_ts` for `X` taken in X's old file). The
  clone is removed afterwards; the real store is never written.
- [x] (evidence: 7.82 s before, 7.88 s after, 18 tests) **Hook-test time:** the 17 `_history_run` tests in `tests/test_run_tests_lanes.py` (they run
  the real recorder with a fresh store and no catalog, so the sync returns early) are timed before
  and after this leg with the same command; the totals are in the flight log and the "after" is
  no more than a few seconds above the "before".
- [x] (evidence: durations test) **Durations join:** `catalog.durations_by_engine` takes `index` (default none): an item
  with no `durations.json` entry falls back to the same suffix under the nearest predecessor that
  has one (a new `index=None` parameter). `catalog_cli.show` passes the raw aliases (store plus
  `SyncResult.aliases`) to `report.build(aliases=...)`, which builds its own `Index`, and builds
  one `Index` from the same aliases for `durations_by_engine`. Every function in `aliases.py`
  takes an `Index`; only `report.build` takes raw alias dicts. A copy (an alias into a function
  that is live under the other id too) leaves both histories separate in `report.build` (a
  test).
- [x] (evidence: cases test; `current` only when it differs) **`cases.build`** adds `current` (the canonical node) beside `node`; `node` stays the
  historical id (from the copy's `orig_node`, else its `node`); `render` shows `current` when it
  differs.
- [x] (evidence: byte-equal JSON, 1,911,065 bytes each side) **Real store unchanged:** on a copy of the real store (`failures.jsonl`, `backfill.jsonl`,
  `durations.json` copied into one scratch dir both sides read), `report.build` and
  `cases.build` from this leg's code equal those from Flight 1's code at `2383852d`, for the same
  universe: every score, catch, flake, open count and full-runs count equal; the JSON is equal
  minus `generated`. Method: `git archive 2383852d scripts/test_history scripts/test_map` into a
  scratchpad folder; each side runs as its own process with `cwd` outside the repo and
  `PYTHONPATH` set to its own tree first (the export, or the repo root), prints
  `scripts.test_history.__file__` to prove which tree loaded, and passes `repo` and `directory`
  explicitly; the two run back to back (`churn_index` is time-windowed). Recorded in the flight
  log.
- [x] (evidence: ruff clean, max 526 lines, 13,531 passed 12 skipped) Every module under 800 lines; ruff clean; `make test-unit` passes.

## Verification Steps
- `.venv/bin/python -m pytest tests/test_test_history_aliases.py tests/test_test_history_classify.py tests/test_test_history_record.py tests/test_test_history_report.py tests/test_test_history_store.py tests/test_test_history_catalog.py -x --timeout 120 -q`
- The hook tests, timed before (first thing, on Legs 1-2's tree) and after:
  `.venv/bin/python -m pytest tests/test_run_tests_lanes.py -k history -x --timeout 300 -q --durations=0`
  (record the summed durations of the `_history_run` tests).
- The clone proof and the real-store comparison, each by a scratchpad driver script.
- `make test-unit`.

## Implementation Guidance

1. **Time the hook tests first**, before any edit, and note the number.
2. **`aliases.py`** with its tests. Keep it pure; read aliases with
   `[r for r in records if r.get("kind") == "alias"]` at the call sites, add the in-memory ones,
   and build the `Index` once per read.
3. **`classify`** signature additions with defaults; Flight 1's classify tests stay as they are,
   plus new cases for `earlier`.
4. **`store.RESOLUTION_FIELDS`** gains `passed_as`.
5. **`record`**: `resolve_passes(..., universe=None, index=None)`; build
   `by_canonical: {canonical_node(O): [O, ...]}` from the pending failure nodes; for each passed
   `P`, loop over `by_canonical.get(canonical_node(P), [])` with the existing per-node logic (the
   `open_failures`, delta cache, `usage`, classification) using `O`, in sorted order. Then
   `record()` reorders its appends (failures and run first), runs the catalog sync, and passes
   `universe` and `index`. Import `catalog` inside `record()` only after a cheap check that this
   worktree's catalog file exists (no catalog → no sync, no import: `catalog` pulls numpy
   through `bodies`), so the hook tests, which have no catalog, pay nothing; the hook-test
   timing (step 1 vs the end) shows it.
6. **`report`**: `build(..., aliases=())`; canonicalize right after `store.read_all`; the
   universe's function set is the `functions` dict it already builds. `run_report` syncs the
   catalog (imported inside the function).
7. **`cases`**: sync (or accept a universe and aliases), add `current`.
8. **`catalog.durations_by_engine`** fallback.
9. **Docs** are Leg 5's (`the_one/agents.md` section); add nothing to docs here.

## Edge Cases
- **A failure under an id that is neither live nor aliased** (a retired test): unchanged, still
  "retired".
- **Name reuse** (DD5 stated limit): a new, unrelated test that reuses a retired name inherits
  that name's history, because identity wins. Pinned by a test.
- **A pass under `P` where `O` and `P` are both live** (a copy, not a rename): `canonical(O) ==
  O`, so `P` does not close `O`'s failures.
- **`HISTORY=0`**: the recorder does not run at all (run-tests.sh); `report` and `cases` use the
  in-memory sync's aliases.
- **Predecessor lookups** for a function with no aliases return `[]`, so every `earlier=` call is
  today's behaviour.
- **The recorder's budget** (10 s) and a huge first-time-after-merge change set: a budget skip
  leaves `collect_pending` and only loses aliases for the unparsed files this run. The budget
  bounds parsing only; hashing, matching and git calls are not bounded, which is why the run's
  failures and run record are appended before the sync.
- **The recorder's universe is the tree at record time**, not the tree the run used: a rename
  made during a run is handled by matching on `canonical_node` of both sides.

## Files Affected
- `scripts/test_history/aliases.py` — new.
- `scripts/test_history/store.py` — `passed_as`.
- `scripts/test_history/classify.py` — `earlier=` on `is_authoring`, `Usage.exercised`,
  `classify_changes`.
- `scripts/test_history/record.py` — `resolve_passes` through aliases; the recorder's sync.
- `scripts/test_history/report.py` — canonicalized records; universe from the catalog.
- `scripts/test_history/cases.py` — `current`; catalog sync.
- `scripts/test_history/catalog.py` — the durations fallback.
- `tests/test_test_history_aliases.py` — new; `tests/test_test_history_{classify,record,report,
  store,catalog}.py` — extended.

## Citation Audit
- `scripts/test_history/record.py::resolve_passes(repo, *, records, passed, run, fp, usage,
  origin, ts)` — `pending` is a set of failure `node`s; per node `store.unresolved(node,
  fp["worktree"], records=)` filtered to gate/lane and `started < run["started"]`; classifies with
  `classify.classify_changes(usage, node, delta)` and `classify.is_authoring(repo, node,
  failed_at)`; writes `node` — verified.
- `scripts/test_history/record.py::record(repo, *, fingerprint_path, lanes, mode, engines, origin,
  directory, usage)` reads `store.read_all(folder)` once, then appends failures, resolutions and
  the run — verified; `record_parallel` delegates to it — verified.
- `scripts/test_history/classify.py::is_authoring(repo, node, failure_ts)`,
  `first_commit_ts(repo, test_file, name)` (cached `git log -S`), `Usage.exercised(node)`
  (per-test by `base_of`, else `by_file[file_of(node)]`), `classify_changes(usage, node, changed)`
  — verified.
- `scripts/test_history/report.py::build` — episodes from `store.read_all`, `functions` from the
  universe, `failed_in` from failure nodes, `_full_runs(..., first_def_times(repo))`, churn via
  `usage.exercised(func)`; `run_report` calls `collect_universe` — verified.
- `scripts/test_history/episodes.py::episodes(records)` groups by `rec["node"]` — verified.
- `scripts/test_history/cases.py::build(repo, directory, *, browser_only)` — verified.
- `tests/test_run_tests_lanes.py::_history_run` (17 call sites) runs `scripts/run-tests.sh` with
  `cwd=REPO`, `THE_ONE_TEST_HISTORY=1` and a fresh `THE_ONE_TEST_HISTORY_DIR` — so the recorder
  syncs the real repo into an empty store dir (no catalog → early return) — verified.
- `scripts/run-tests.sh::history_py` runs the recorder with a 60 s cap — verified (flight).
- Leg 2 (landed): `store.ALIAS_FIELDS` and `FIELDS["alias"]`; `catalog.SyncResult.aliases`
  (`list[dict]`, the minted or in-memory alias records, filled by `renames.mint`);
  `renames.TOMBSTONE_DAYS`; `matching.match` — re-checked after Leg 2 landed.
  `catalog.py` is now 502 lines, so the durations fallback must stay small.
