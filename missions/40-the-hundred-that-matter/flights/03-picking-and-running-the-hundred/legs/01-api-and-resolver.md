# Leg: api-and-resolver

**Status**: completed
**Flight**: [Picking and running the hundred](../flight.md)

## Objective
Lay the ground the cap stage (Leg 2) stands on:
- keep the replay's cases: a frozen snapshot and a local ref for each fixing commit;
- give the catalog, freshness and search a non-CLI API that a caller in another process path
  can use, with `catalog`, `search` and `search-check` output unchanged byte for byte;
- add a per-test resolver that says which recorded tests the change's code hits, and a
  code-match step that applies freshness precedence to those hits;
- add `Selection.floor_trigger`;
- add the selector rules for `scripts/test_history/**` and `scripts/standard_gate.sh`
  (squawk 0491).

Nothing in this leg changes what `make gate` runs.

## Context
- Flight DDs: DD2 (the API), DD3 (the resolver), DD4 (precedence), DD5 (`floor_trigger`), DD6
  (rules), DD14 ("Keeping the set", "The change for a case"). DD1's last two bullets (engine-less
  items; a store item becomes a catalog item) apply to the code-match step.
- **Done by the Flight Director at leg design (2026-12-10):** the ref
  `refs/the-one-test-history/catch-0163769d` → `0163769ddcf2a4afc9abc9dbff6af7582e0c5c38`
  exists (`git update-ref`). The commit was reachable only through a reflog entry that expires
  around 2026-12-20. This leg's code must treat an existing correct ref as done.
- **The 10 cases today** (read-only `cases.build(repo, store_dir)`): all failure commit
  `3aa9ea94`, fixing commit `0163769d`, subject `flight/3: batch A — chat instance factory,
  GleepGlorp drawer and its chat`, origin `backfill`. Fix paths: 1 case
  (`test_flow_chat.py::test_chat_message_log_has_live_region`) has `chat-pane.js`; the other 9
  have `instance.js`. So 2 fix events.
- **Stores:** the per-test store `<git common dir>/the-one-test-map/per-test.json.gz`, header
  commit `3daba587`; the map `map.json.gz` at `8203c985`. The real history dir
  `<git common dir>/the-one-test-history/` holds `backfill.jsonl`, `durations.json`,
  `failures.jsonl` only.
- **Freshness today** (cycle-2 probe, base `8d2555d2`): 2,061 fresh, 1,166 missing, 63 shared,
  1 stale, 0 unknown. All 10 targets fresh.
- **Replay-range probe** (cycle 2, `Resolver(repo, adapter, 3daba587, base=3aa9ea94,
  in_history=True, new_rev=0163769d, end_rev=0163769d)`): `chat-pane.js` 38/38 and
  `session-flow.js` 60/60 lines mapped; `socket.js` 61/62 and `router.js` 58/59 went file-level.
  About 680 fresh functions with a function-level hit, about 1,370 with only a file-level hit.
  Figures to reproduce within reason, not to force.

## Inputs
- `scripts/test_history/`: `cases.py` (`build`, `render`, `run_cases`), `catalog.py`
  (`sync`, `SyncResult`, `collected_records`, `catalog_path`, `worktree_of`, `history_on`,
  `load`, `save`), `catalog_cli.py` (`annotate`, line 47), `freshness.py` (`status`, line 329;
  `Result`; `_relation`, line 423; `default_base`), `search.py` (`prepare`, `load_backend`,
  `matrix`, `embed_query`, `rank`, `rank_files`, `function_rows`, `strip_title`,
  `run_search`), `aliases.py` (`build_index`, `store_aliases`, `canonical`), `classify.py`,
  `store.py`, `__main__.py`.
- `scripts/test_map/`: `usage.py` (`Usage`, `Resolver`, `Resolution`), `diff.py` (`Change`,
  `compute_change`, `file_hunks`, `Shift`, `commit_exists`), `per_test.py` (`read_header`,
  `iter_tests`, `base_id`, `from_flat_ranges`), `store.py::per_test_path`, `select.py`
  (`Selection`, `_Collector`, `_select`, `_descends`), `rules.py` (`RULES`, `HARNESS`, the
  `("none",)` action), `render.py::as_json`.

## Outputs
- `scripts/test_history/cases.py`: the snapshot and the refs; `__main__.py`: `cases
  --snapshot`; `classify.py`: a version constant.
- `scripts/test_history/freshness.py`: `annotate` moved in, with a `base` parameter; status
  constants; a "store newer" signal.
- `scripts/test_history/catalog_cli.py`: re-exports `annotate` (canonical import in
  `freshness`).
- `scripts/test_history/search.py`: no `catalog_cli` import; a reusable `Session` with ranking
  over a candidate set.
- New `scripts/test_map/per_test_resolve.py`: the store adapter and the per-test resolver.
- New `scripts/test_history/code_match.py`: freshness precedence over the resolver's hits.
- `scripts/test_map/select.py`, `render.py`: `floor_trigger`.
- `scripts/test_map/rules.py`: the `scripts/test_history/**` rule; `scripts/standard_gate.sh` in
  `HARNESS`.
- Tests (new and changed), listed under Files Affected.

## Acceptance Criteria

### A. The replay set (first; DD14)
- [x] **A1. Refs.** (evidence: `tests/test_test_history_cases.py` ref tests: created, exists, unresolved, conflict) `cases.ensure_refs(repo, cases)` makes sure that for every distinct
  `fixing_commit` in *cases* the ref `refs/the-one-test-history/catch-<first 8 hex>` points at
  the full commit: an existing correct ref is left alone; a missing ref is created with
  `git update-ref` when the commit still resolves (`git cat-file -e <sha>^{commit}`); a commit
  that no longer resolves is reported, not raised. The ref prefix is a module constant. Never
  pushed, never a branch.
- [x] **A2. Snapshot.** (evidence: snapshot test; real store 10 cases, 2 fix events, classifier_version 1) `cases.write_snapshot(repo, directory, cases)` writes
  `<history dir>/replay-cases.json` (name a module constant): `{"version": 1, "written_at",
  "classifier_version", "cases": [...]}`. Each case carries the fields `cases.build` gives
  (`node`, `current` when present, `failure`, `commit`, `fixing_commit`, `fix_paths`, `subject`,
  `body`, `failure_ts`, `fixed_ts`, `cutoff`, `origin`, `worktree`, `branch`: all of them) plus
  `fix_event`: a stable key for
  (fixing commit, sorted `fix_paths`), so that today's 10 cases give 2 fix events.
  `classify.VERSION = 1` is new, with a comment: bump when a classification rule changes.
- [x] **A3. Frozen.** (evidence: snapshot and command tests; a second real run reported frozen) An existing snapshot is never overwritten without `--force`; the command
  says it is frozen and prints its case count. `cases.load_snapshot(directory)` returns the
  cases or `None` (missing or unreadable).
- [x] **A4. CLI.** (evidence: command test; plain `cases` output untouched) `python -m scripts.test_history cases --snapshot [--force]` builds the cases
  as `run_cases` does, ensures the refs, writes the snapshot (unless frozen) and prints the
  count, fixing commits, fix events and areas (the area is the case file's lane through
  `lanes`, or its file stem when no lane claims it; `lanes.file_lanes` shells out once per
  canonical lane, about 25 subprocesses, which is acceptable for a one-off command). The plain
  `cases` output is unchanged. A ref whose name exists but points at another commit (including
  an 8-hex prefix collision) is reported and left alone.
- [x] **A5. Done on the real store** (evidence: flight log; ref `catch-0163769d` resolves) (the sanctioned writes to the real history dir in this
  leg): the snapshot exists with 10 cases, 1 fixing commit, 2 fix events; the ref resolves.
  `cases` syncs the catalog through `report.catalog_universe`, so this also creates the real
  dir's `catalog/<worktree>.json.gz`: the ordinary cache any `catalog` run writes, accepted.
  (`catalog.py` and `vectors.py` glob only `catalog/*.json.gz`, so `replay-cases.json` is not
  scanned.) The flight log records the command's output. Unit tests use scratch dirs and
  scratch repos only.

### B. The non-CLI API (DD2), output unchanged
- [x] **B1. Baselines first, warmed.** (evidence: all 7 commands, stdout, stderr and exit codes byte-identical except the cost line) Before any code edit, copy the real history dir to a
  scratch dir under the session scratchpad. With `THE_ONE_TEST_HISTORY_DIR` pointing at the
  copy, the commands are: `catalog summary`; `catalog show
  tests/browser/test_flow_agents_scale.py::test_filter_keystroke_cost_webkit_reported`;
  `search "chat instance factory"`; `search --files "chat instance factory"`; `search --json
  "chat instance factory"`; `search-check`; `search-check --json`.
  - **Warm, then capture:** run the whole list once (the first run does the collecting sync,
    the freshness computation and the vectors cache), then run it again and capture stdout and
    stderr: the baseline.
  - **After the edits:** run the list once more to warm (this leg bumps `FRESHNESS_VERSION`,
    so freshness recomputes once), then capture again.
  - **Compare** each pair after normalising only the catalog cost line (`cost_line()`:
    `catalog sync: <secs>s, <n> file(s) parsed, collect ran|skipped...`): every other byte is
    identical. Any other difference is a defect, not an allowance. The flight log records the
    comparison.
- [x] **B2. `annotate` moves to `freshness`.** (evidence: freshness tests, in-memory non-default base, re-export identity) `freshness.annotate(repo, result, directory, *,
  base=<default>)`:
  - default base: today's behavior exactly (cached block, saving the patch);
  - any other explicit base: computes `status(..., base=base)` in memory, returns it, and
    neither writes `code` onto the records nor touches the cached header block or the file.
  - `catalog_cli.annotate` stays importable as a re-export (`annotate = freshness.annotate`, the
    project's canonical-import + convenience-re-export pattern); `catalog_cli`'s own callers
    and the existing tests keep passing.
- [x] **B3. `search` no longer imports `catalog_cli`** (evidence: AST test; monkeypatch moved to `search.freshness`) (an AST test pins it). `prepare(repo,
  directory, *, result=None)` reuses a caller's `SyncResult` instead of syncing again. The
  hidden consumer `tests/test_test_history_search.py:162`
  (`monkeypatch.setattr(search.catalog_cli, "annotate", ...)`) patches `search.freshness.annotate`
  instead. The module-level `prepare`, `matrix`, `rank` and `rank_files` stay (the tests call
  them).
- [x] **B4. A reusable search session.** (evidence: three Session tests; B1 output unchanged) `search.Session(repo, directory, *, prepared=None)`:
  the backend loads once, lazily, through `load_backend`; the matrix is built once;
  `session.rank(query, candidates=None)` returns `(record, similarity)` best first (the same
  order and tie-break as `rank`) over all collected records, or only over the records whose
  `test` id is in *candidates*; `session.rank_files(...)` is `rank_files` over such a ranking.
  Errors are `SearchError`. `run_search` and `check` go through it, so their output is
  unchanged (B1). The error order is today's: a sync or empty-catalog error first, then a
  backend load error, each with today's message (the failing-`LOAD_BACKEND` tests at
  `test_test_history_search.py` lines 139 and 149 keep passing unchanged).
- [x] **B5. Constants.** (evidence: freshness tests; FRESHNESS_VERSION 2) `freshness.FRESH`, `STALE`, `SHARED`, `MISSING`, `UNKNOWN` (with
  `STATUSES` built from them) and `freshness.STORE_NEWER = "the per-test store is newer than
  the base"`, used by `_relation`. `Result` gains `store_newer: bool = False`, appended after
  `key` (it is built positionally), true only in that case, and carried through
  `block()`/`cached()`. `FRESHNESS_VERSION` goes to 2, so no cached block from before this leg
  is reused. `classify.VERSION` enters no cache key and no catalog header.

### C. The per-test resolver (DD3) — `scripts/test_map/per_test_resolve.py`
- [x] **C1. Adapter.** (evidence: three adapter tests in `tests/test_test_map_per_test_resolve.py`) `store_usage(path) -> tuple[usage.Usage, dict]` builds a `Usage` from the
  per-test store:
  - `tests` = the item ids of `out == "passed"` records (the same records freshness counts).
    Users in `Usage` are indexes into this list; `Hits` maps them back to item ids.
  - `python_files` = header `py_files`.
  - `python` = `{test index: {file index: [[first, last], ...]}}`: **a list of line pairs**
    (`Usage.py_range` iterates `for first, last in ranges`), converted from the record's flat
    global ids. File index is `bisect_right(py_base, id) - 1` and line is `id - py_base[i]`.
    No range crosses a file boundary (`_PyIds` leaves an unused id between files), so no
    splitting is needed.
  - `js_scripts` = header `js_ids` (`[path, first, last]`, a path repeated for nested spans)
    grouped by path as `[first, last, users]` entries in `js_ids` order. **Every span gets an
    entry, including spans with no users**: the store's floor strips a script's top-level span
    from every record, and dropping empty entries would make `js_top_index` and
    `_JsModel.module_unit` treat a real function as the top level.
  - The second value is the header (with `commit`).
  - A unit test on a small synthetic store (written with `gzip`/`json` in the store's format)
    checks `py_range`, `py_all`, `js_functions`, `js_everything` and `js_top_index` (with an
    empty-user top span) against hand-computed users.
- [x] **C2. `resolve(repo, change, *, store_path=None, new_rev=<auto>, files=None) -> Hits`.**
  - Store commit and `in_history = diff.commit_exists(repo, commit)`.
  - `new_rev` default: as `select._select` decides it (the change's `new_rev` when the store
    commit descends from it, else `None`); an explicit value (the replay's fixing commit)
    bypasses that check, and the docstring says why (DD14).
  - `usage.Resolver(repo, adapter_usage, store_commit, change.base, in_history, new_rev,
    change.new_rev)`, unchanged `usage.py`.
  - Per changed file (all of `change.files`, or *files* when given, so the caller can apply
    source-only): `A` → no hit, listed in `added` (the gate's rule, DD3); not measured by the
    store → listed in `unmeasured`; `D` → `resolver.deleted`; `M` →
    `resolver.modified(path, diff.file_hunks(...))`. Non-app paths (outside `the_one/`) are
    skipped. `resolve` models only measured Python and static JS; rule-claimed paths (CSS,
    other static assets, harness) are the selector's business, so `Hits` is not a stand-in for
    the whole selection.
  - **Level, per item of the `Resolution`:** each `Resolution.items` entry is one distinct unit
    (`modified` dedupes units per file). An entry produced by `Resolver.file_level` is
    file-level; every other entry is function-level, including a module-level or top-level
    unit. Decide it **per entry, not per path**: `_insertion` can append a file-level entry to
    a `Resolution` that already holds function-level units of the same file. Detect it without
    editing `usage.py` (e.g. a `Resolver` subclass in this module whose `file_level` records the
    labels it produced). A `file_level` call with no users lands in `smoke_reasons` and gives
    no hit.
  - **`Hits`:** `function: dict[item id, int]` and `file: dict[item id, int]`, the number of
    distinct changed units (function units, or files at file level) whose users include the
    item; `units`: a list of `(label, level, n_items)` for `--explain`; `store_commit`, `base`,
    `new_rev`, `measured_lines`, `fallback_lines`, `fallback_paths`, `added`, `unmeasured`,
    `notes` (the resolution's `smoke_reasons`, e.g. "0 tests", import-only), `error`.
  - **Floor ids** are already stripped from the store's records (Sortie 25 DD12): a change that
    hits only those gives empty `function`/`file`, never an error. A unit test pins it.
  - **Failure:** any exception (a missing or unreadable store, a git error) returns `Hits` with
    `error` set and no hits; it never raises. A unit test pins a missing store and a broken
    store file.
- [x] **C3. No `scripts/test_map` module imports `scripts.test_history` at module level**: an
  AST guard test walks `scripts/test_map/*.py` and fails on a top-level `import
  scripts.test_history...` or `from scripts.test_history ...` (function-level imports allowed).

### D. Freshness precedence (DD4) — `scripts/test_history/code_match.py`
- [x] **D1. `measured(hits, fresh, universe, index) -> Measured`.** For each item id in `hits`:
  its function `per_test.base_id(item)` is mapped with `aliases.canonical` to a current
  function in *universe* (the catalog's function ids), with the same index `annotate` builds
  (`build_index([*store_aliases(read_all(dir)), *result.aliases])`), exposed as one helper both
  use; its catalog item is the canonical
  function plus the item's parametrize suffix when that item exists in the catalog, else the
  function's representative item (the first collected item of that function; DD1). An item
  whose function maps to nothing current is dropped (counted).
- [x] **D2. Precedence.** Only a function whose `fresh.statuses` is `fresh` keeps measured hits.
  `stale`, `missing`, `unknown` and `shared` functions get none and are listed as such
  (counts per status). **Exception:** when `fresh.store_newer` is true (every record
  `unknown` because the store is newer than the base), precedence is off, every mapped hit
  counts, and `Measured.warnings` carries "per-test store is newer than the base: freshness
  ignored".
- [x] **D3. `Measured`:** per catalog item, `function_hits`, `file_hits` (summed over store
  items that map to it); per-status counts of dropped functions; `dropped_unmapped`;
  `warnings`; and the `Hits` diagnostics passed through. Ordering is Leg 2's job; this module
  only joins and filters.
- [x] **D4. Tests** (evidence: `tests/test_test_history_code_match.py`, 9 tests) on synthetic data: fresh keeps, each other status drops, the store-newer
  exception, an alias rename maps through, a parametrize suffix maps to its own catalog item,
  a vanished case falls back to the representative item.

### E. `floor_trigger` (DD5) and the rules (DD6)
- [x] **E1.** `Selection.floor_trigger: bool = False`, set once in `_select` after the file
  loop (beside `sel.smoke_reasons = col.smoke_reasons`) from `col.smoke`, which all four sites
  set (`_Collector.resolution`, the `("smoke",)` action, the unmeasured path, `_new_file`).
  **A FULL selection always has `floor_trigger` False** (every FULL return comes before that
  line); the docstring says so, and the cap stage runs floors on FULL anyway (DD7).
  `render.as_json` gains `"floor_trigger"` (the existing pins are key lookups only, so adding a
  key breaks none). Tests: a measured change and a static-asset rule change set it; a docs-only
  change does not; a FULL change has it False.
- [x] **E2.** A rule `Rule("test-history", ("scripts/test_history/**",), (("none",),))` placed
  before `dev-scripts`; `scripts/standard_gate.sh` added to `HARNESS`. Selector tests pin: a
  change only in `scripts/test_history/*.py` gives no browser files, no smoke and not FULL; the
  same plus `tests/conftest.py` gives FULL; a change to `scripts/standard_gate.sh` alone gives
  FULL; `scripts/test_map/**` and `scripts/run-tests.sh` still give FULL.
  `tests/test_test_map_select.py::RULE_PATHS` (line 473, the one test that enumerates rules)
  gains `"test-history": ["scripts/test_history/x.py"]`. Moving `standard_gate.sh` from
  `dev-scripts` to `HARNESS` is an intended behavior change.

### F. The leg checkpoint
- [x] **F1. Real replay range, listed.** (evidence: figures in the flight log) A scratch script (in the session scratchpad, not
  committed) runs, read-only against the real stores and a scratch copy of the history dir:
  `change = compute_change(repo, "3aa9ea94..0163769d")`, source-only files (not under
  `tests/`), `per_test_resolve.resolve(..., new_rev="0163769d...")`, then
  `code_match.measured` with freshness against today's merge-base. The flight log records:
  measured and fallback lines, fallback paths, added and unmeasured paths, the number of
  items and functions with function-level and file-level hits, the dropped counts per status,
  and for each of the 10 case targets its function's status and its hit counts. It notes the
  deliberate mismatch: hits from the historical range, freshness against today's merge-base
  (DD14). The store commit `3daba587` is neither an ancestor nor a descendant of `0163769d`,
  so the explicit `new_rev` is required here.
- [x] **F2.** (evidence: line counts and the gate result in the flight log) Every module under 800 lines; `ruff check` and `ruff format --check` clean on
  `scripts/` and `tests/`; `THE_ONE_TEST_NETNS=1 make gate` passes (its selection line in the
  flight log; this leg touches `scripts/test_map/**`, a HARNESS path, so expect FULL).

## Verification Steps
- `.venv/bin/python -m pytest tests/test_test_history_cases.py tests/test_test_history_freshness.py tests/test_test_history_search.py tests/test_test_history_catalog.py tests/test_test_history_matching.py tests/test_test_map_per_test_resolve.py tests/test_test_history_code_match.py tests/test_test_map_select.py tests/test_test_map.py -x --timeout 300 -q`
  (adjust the list to the files that exist).
- B1's before/after captures: `cmp` each pair; record the result.
- `git for-each-ref refs/the-one-test-history/`; `.venv/bin/python -c` load of the snapshot
  (10 cases, 2 fix events).
- F1's script output in the flight log.
- `THE_ONE_TEST_NETNS=1 make gate`.

## Implementation Guidance
1. **B1 baselines before anything else** (they need the unedited code). Copy the real history
   dir to `<scratchpad>/hist-f3l1/`; never point a command at the real dir except A5.
2. A (snapshot and refs), then run A5 on the real store.
3. B (freshness `annotate` move, constants, `store_newer`; search `Session`, `prepare(result=)`),
   then re-run B1's captures and compare.
4. C (adapter first, with its synthetic-store test; then `resolve`), D, E.
5. F1's script; the gate last.
- Keep `usage.py`, `diff.py` and `select()`'s behavior unchanged apart from `floor_trigger`
  (Adaptation Criteria: divert if the resolver needs more).
- Synthetic stores in tests: follow `tests/test_test_history_freshness.py`'s helpers (it writes
  a per-test store in the real format).

## Edge Cases
- A store record with both function- and file-level hits across files: counted in both
  dicts; Leg 2 ranks function-level first.
- An item hit through two changed functions: `function` count 2.
- A changed file that is measured but whose store-commit source does not parse: file-level.
- `change.full_reason` set (no base): `resolve` returns `Hits` with a note and no hits.
- `THE_ONE_TEST_HISTORY=0`: `annotate` with no directory saves nothing (today's behavior), and a
  non-default base never saves anyway.
- An existing ref pointing at a different commit: reported, not overwritten.

## Files Affected
- `scripts/test_history/cases.py`, `__main__.py`, `classify.py`, `freshness.py`,
  `catalog_cli.py`, `search.py`; new `scripts/test_history/code_match.py`.
- New `scripts/test_map/per_test_resolve.py`; `scripts/test_map/select.py`, `render.py`,
  `rules.py`.
- Tests: new `tests/test_test_map_per_test_resolve.py` (adapter, resolver, AST guard), new
  `tests/test_test_history_code_match.py`; changed `tests/test_test_history_cases.py` (or the
  file that tests `cases`), `tests/test_test_history_freshness.py`,
  `tests/test_test_history_search.py` (the `search.catalog_cli` monkeypatch at line 162),
  `tests/test_test_map_select.py` (`RULE_PATHS`, `floor_trigger`).
- No docs change in this leg (Leg 4 writes the docs); `the_one/agents.md`'s "Test catalog and
  search (M40 F2)" section is updated only if a name it cites moves (`annotate`).

## Citation Audit
Verified at leg design against `802ffda6` (= main `8d2555d2` plus the planning commit):
- `catalog_cli.annotate` (line 47) saves only for the default base today; `search.py` imports
  `catalog_cli` (line 20 block) and calls `catalog_cli.annotate` in `prepare` (line 62).
- `freshness.status(repo, records, *, base, index, store_path)` (line 329); `_relation` returns
  "the per-test store is newer than the base" (line 423 onward); `Result` fields (line 38).
- `usage.Resolver.__init__(repo, usage, map_commit, base, in_history, new_rev, end_rev)` (line
  218); `file_level` (line 243); `modified` (line 290) uses `Shift.between(anchor, map_commit)`
  with `anchor = new_rev` on the new side.
- `Usage` reads `tests`, `python_files`, `python` (`{tid: {fid: ranges}}`), `js_scripts`
  (`{path: [[first, last, users], ...]}`).
- `select._select` (line 265): `new_rev` only when `_descends` (line 207); `col.smoke` set at
  lines 79, 233, 314, 382; `set_full` (line 48) clears `files`, `smoke`, `smoke_reasons`.
- `rules.py`: the `("none",)` action exists; `HARNESS` (line 92) has `scripts/run-tests.sh`
  and `scripts/test_map/**`; `dev-scripts` (line 206) claims `scripts/*.py`, `scripts/*.sh`.
- `render.as_json` (line 39) lists its fields explicitly.
- `cases.build` (line 28) gives `node`, `current`, `failure`, `commit`, `fixing_commit`,
  `fix_paths`, `subject`, `body`, `failure_ts`, `fixed_ts`, `cutoff`, `origin`, `worktree`,
  `branch`; `classify.py` has no version constant today.
- No `scripts/test_map` module imports `scripts.test_history` today.
- Design review (Developer, Sonnet, 2026-12-10): approve with changes, 3 high (B1's byte
  comparison, C1's adapter shape, B3's hidden test consumer), 4 medium, 4 low; all
  incorporated above. Its checks confirmed: `_relation`'s wording, the `RULE_PATHS` test, the
  `as_json` pins (key lookups only), `scripts/test_history/**` claimed by no rule today,
  `commit_exists` true for `3aa9ea94`, `3daba587` and `0163769d`.
