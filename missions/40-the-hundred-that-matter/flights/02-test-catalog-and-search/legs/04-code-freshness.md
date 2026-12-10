# Leg: code-freshness

**Status**: completed
**Flight**: [The test catalog and search](../flight.md)

## Objective
Mark each catalog function's record of the code it runs (Mission 39's per-test store) as
`fresh`, `stale`, `missing`, `shared` or `unknown` against the change's base, cache the result
in the catalog, warn when the store is too stale, and document the rebuild rule.

## Context
- Flight DD6 is the whole spec for this leg; DD2 (`code` is a record field), DD10 (the rule in
  the docs). Leg 5 prints the same warning from `search`; Flight 3's selection reads the status.
- Legs 1-3 landed (uncommitted): the catalog, matching and aliases (`aliases.build_index`,
  `canonical(function, universe, index)`, `predecessors(function, universe, index)`; see the
  Citation Audit). `report.catalog_universe(repo, directory)` is how Leg 3's readers sync and
  get items, the collect note and the aliases.
- **Facts re-verified at leg design (2026-12-09):**
  - The per-test store `.git/the-one-test-map/per-test.json.gz`: header `commit` `3daba587`,
    `recorded_at` 2026-12-08, `py_files` (298) and `py_base` (298), `js_ids` (5,063 entries
    `[script, first line, last line]`), `floor` (`py`, `js`), `files`, `in_scope`.
    2,532 records (2,531 `passed`, 1 `failed`; 238 `shared`), Chromium only (`eng`); fields
    `id`, `base`, `file`, `out`, `shared`, `py`, `js` (flat ranges `[a, b, a, b, ...]`, see
    `per_test.to_flat_ranges`/`from_flat_ranges`), `pyn`, `jsn`. Reading it takes 0.14 s.
  - `3daba587` is an ancestor of `main` (`2383852d`), 10 commits behind it.
  - Between them, app code (`the_one/`) changed only in `the_one/agents.md` (no `.py`, no
    `.js`), so no function is stale for code today. In `tests/browser/`, test bodies changed
    only in `test_flow_agents_scale.py::test_filter_keystroke_cost_webkit_reported` (+2 lines);
    `test_flow_gleepglorp_fill.py` changed a helper (`_view`) and an import, not a test body.
    Expected today: **1 stale** function (that one), no code staleness.
  - Floor ids are already stripped from every record's ranges (Sortie 25 DD12), so nothing
    further is needed to "leave them out"; a floor-only change cannot make a test stale.

## Inputs
- Legs 1-3 code; `scripts/test_map/per_test.py` (`read_header`, `iter_tests`, `base_id`,
  `from_flat_ranges`), `scripts/test_map/usage.py::py_spans`, `scripts/test_map/diff.py`
  (`parse_hunks`, `Hunk`, `main_ref`), `scripts/test_map/store.py::per_test_path` — all imported
  read-only.

## Outputs
- New `scripts/test_history/freshness.py`.
- `catalog.py`/`catalog_cli.py`: the `code` field and the header `freshness` block; `summary`
  and `show` print status counts and the warning.
- Docs: the rebuild rule (this leg adds it to `the_one/agents.md` "Test history (M40 F1)"'s map
  upkeep text or the Leg 5 section stub; Leg 5 writes the full section).
- New `tests/test_test_history_freshness.py`.

## Acceptance Criteria
- [x] **`freshness.status(repo, records, base=..., index=None, store_path=None)`** returns a
  result with a status per catalog function id, the counts per status, the store commit, the
  base, the number of commits the base is ahead of the store commit, the app files added since
  the store commit, and a warning line or `None`. Every git and store access takes `repo` (and
  `store_path`, default `per_test_path(common_dir(repo))`), never `store.REPO`.
- [x] **The base** (DD6): a parameter. Default: `git merge-base HEAD <diff.main_ref(repo)>`;
  `base=None` explicitly, no main ref, or no merge-base → every function `unknown`, with a note.
- [x] **`unknown` everywhere**, with one warning, when the store file is missing or unreadable,
  or its `commit` is missing from the repo or not an ancestor of the base (`git merge-base
  --is-ancestor`).
- [x] **Store records per function:** each store record's function is `per_test.base_id(id)`,
  mapped to a current function with `aliases.canonical` (Leg 3) against the catalog's record
  ids (collected or not), with an index built from the store's aliases plus the reader's
  in-memory `SyncResult.aliases`. Only `out == "passed"` records count. `py_base` is a list
  aligned with `py_files`: use `dict(zip(py_files, py_base))`. Stated assumption: both `tests/`
  and `the_one/` were clean when the store was recorded (its header carries no dirty flag), so
  its line numbers are the store commit's.
- [x] **Status per function**, decided in this order:
  1. `missing`: no passed store record maps to it;
  2. `stale` (test changed): the function's body at the base differs from a store record's own
     function at the store commit. Store side: each distinct store function id mapping to `F`,
     its `body_sha` in its file at the store commit. Base side: the first of `[F,
     *predecessors(F, universe, index)]` that exists in the base tree, its `body_sha` there.
     Stale if any store-side `body_sha` differs from the base side, or either side is absent,
     or either side's file fails to parse (`SyntaxError` and the like caught on both sides).
     Only test files (`catalog._is_test_file`) changed between the two commits (`git diff
     --name-only --no-renames <store> <base> -- tests/browser`, filtered) and files holding a
     renamed id are parsed (through `common.cat_files` and `catalog._parse`); any other id lies
     in an unchanged file and is unchanged. The same call's non-test paths (conftest, `_*.py`
     helpers) are recorded in the header as `harness_changed` (informational, for Flight 3: a
     harness change can alter what a test runs, which this check cannot see);
  3. `stale` (code changed between the store commit and the base): the changed files from
     `git diff --name-status --no-renames <store> <base> -- 'the_one/*.py' 'the_one/*.js'`
     (status `D` = deleted, `A` = added), then one `git diff -U0 --no-renames <store> <base>`
     over the modified ones, split on `diff --git` lines, each part's hunks read with
     `diff.parse_hunks`:
     - **Python** (a file in `py_files`): its function spans at the store commit
       (`usage.py_spans` over the store-commit source); a span changed if a hunk's old-side
       lines `[old_start, old_start + old_count - 1]` overlap it, or for a pure insertion
       (`old_count == 0`, after line `a`) the span contains `a` or `a + 1` (DD6's wording;
       deliberately conservative: it also marks the function ending at `a` and the one starting
       at `a + 1`; a boundary test pins it). A deleted file, or one whose store-commit source
       does not parse, changes all its spans. Changed id ranges are `base + span.start ..
       base + span.end` with `base = dict(zip(py_files, py_base))[file]`. A test is stale if any
       of its passed records' `py` ids fall in a changed range. Lines outside every function
       span (module level, class bodies) change nothing: stated limit, in the docs bullet.
     - **JS:** an entry `i` of `js_ids` `[script, first, last]` changed if a hunk of that
       script's diff overlaps `[first, last]` on the old side, or a pure insertion falls at
       `first <= a < last`; a deleted script changes all its entries. A test is stale if any of
       its `js` ids is a changed entry.
     - Range membership is tested on the flat ranges with `bisect` (no expansion of a test's
       ids into a set: records hold up to ~13,000 Python ids each). For a sorted flat list
       `[a0, b0, a1, b1, ...]` (inclusive pairs) and a changed range `[lo, hi]`:
       `i = bisect_left(flat, lo)`; overlap if `i` is odd, or if `i < len(flat)` and
       `flat[i] <= hi`. A table-driven test covers the edges (touching each end, between
       ranges, before the first, after the last, single-point ranges). JS uses the same helper
       on the changed entry indices;
  4. `shared`: every passed record of the function is a shared-server record (`shared` true,
     `py` empty) and it is not stale by step 2 or by its JS in step 3;
  5. `fresh`: otherwise.
- [x] **Added app files:** `.py` and `.js` files under `the_one/` with status `A` in the
  name-status call above, not in `py_files` nor among `js_ids` scripts, are counted in the
  result (no test is known to run them; they make nothing stale).
- [x] **Store newer than the base** (the store commit is a descendant of the base, common after a
  re-record on `main`): still every function `unknown`, but the warning says "the per-test store
  is newer than the base" rather than "not an ancestor".
- [x] **The warning** (DD6): one line when the stale functions exceed 10% of the functions with a
  store record (`fresh + stale + shared`), or the base is more than `select.STALE_COMMITS` (200)
  commits ahead of the store commit, or everything is `unknown` for a store reason. It names
  `make test-map-per-test`. `catalog summary` and `catalog show` print it on stderr; the
  function that formats it is public, for `search` (Leg 5) and Flight 3.
- [x] **Cache** (DD6 "Cost"): the result is stored in the catalog: each record's `code` field,
  and a header `freshness` block (`key`, `store_commit`, `base`, `behind`, `counts`, `added`,
  `harness_changed`, `warning`). The field names are constants in `freshness.py` (`CODE_FIELD`,
  `HEADER_FIELD`) so Leg 5 and Flight 3 read the same names. The key is a hash of
  `FRESHNESS_VERSION` (a constant bumped whenever a rule here changes), the store commit, the
  store file's size and mtime, the base, the sorted catalog record ids (collected or not) and
  the sorted alias ids (store plus in-memory). A reader whose key matches reuses it with no git
  diff and no parse.
  - **`sync` drops the cache** (Leg 1's `_record` rebuilds re-parsed records without `code`, and a
    writing sync writes a new header without `freshness`), so `annotate` treats a missing
    `freshness` block as "recompute" and always writes `code` on **every** record when it
    recomputes. A test: annotate, edit a test file, sync, annotate again → every record has a
    current `code`.
  - **Saving:** `annotate` re-loads the catalog file just before saving and patches only `code`
    and the `freshness` block onto it, in one atomic `catalog.save`; if the re-loaded catalog's
    record ids differ from the ones it computed for (a concurrent sync, e.g. the recorder, wrote
    in between), it does not save, and the next reader recomputes. The path is
    `catalog_path(directory, worktree_of(repo))`; with `THE_ONE_TEST_HISTORY=0` there is no path,
    nothing is saved and every read recomputes.
  - A collect-free sync (the recorder) never computes freshness.
  - On `main` the base is HEAD, so the key changes with every commit and the next read
    recomputes once (bounded by the changed files; a few seconds at most): expected, not a defect.
    On a flight branch the base is the merge-base and stays stable.
  - A no-change `catalog summary` on the real tree stays under 1 s after the first computation.
- [x] **On the real tree today** (scratch history dir): `catalog summary` reports the counts;
  expected 1 `stale` (`test_flow_agents_scale.py::test_filter_keystroke_cost_webkit_reported`),
  0 stale for code, about 2,124 `fresh` or `shared` (2,125 functions have a passed store
  record; the store covers 186 in-scope files), about 1,166 `missing` (never recorded, plus the
  6 uncollected), 10 commits behind, and no warning (the 10% denominator excludes `missing`). The counts are recorded in the flight log; a different stale set is explained
  there (not forced to match).
- [x] **Docs, the rebuild rule** (DD6): `the_one/agents.md` gains, directly after the existing
  "**Test map upkeep.**" bullet (around line 3712), one bullet "**Per-test store upkeep (M40
  F2).**": re-record the per-test store (`make test-map-per-test`) when `catalog` or
  `search` warns, and on `main` after a mission lands; with the limits that module-level and
  class-body edits mark nothing stale, harness changes are not seen, and a store newer than the
  base reads as unknown. CLAUDE.md is untouched in this leg.
- [x] Every module under 800 lines; ruff clean; `make test-unit` passes (13,594 passed, 12
  skipped; `freshness.py` 431 lines, `catalog_cli.py` 144, the new test file 63 tests).

## Verification Steps
- `.venv/bin/python -m pytest tests/test_test_history_freshness.py tests/test_test_history_catalog.py -x --timeout 120 -q`
- Real tree:
  `H=/tmp/claude-1000/s/846267916884/scratchpad/hist-l4; THE_ONE_TEST_HISTORY_DIR=$H .venv/bin/python -m scripts.test_history catalog summary`
  twice (the second under 1 s, no freshness recompute), and `catalog show
  tests/browser/test_flow_agents_scale.py::test_filter_keystroke_cost_webkit_reported` shows
  `stale`.
- `make test-unit`.

## Implementation Guidance
1. Use Leg 3's `aliases` API as cited (the index from the store's aliases plus any in-memory
   `SyncResult.aliases`, the catalog's record ids as the universe).
2. **`freshness.py`**: pure helpers (span-touched, flat-range membership, JS entry overlap) with
   unit tests on tiny inputs first; then `status()` on a scratch repo fixture
   (`tests/_history_fixtures.make_repo` plus a hand-written per-test store written with
   `gzip`/`json` in the store's format: a header line then record lines), covering each status.
3. The git diff over `the_one` between two commits: use `scripts.test_map.diff.parse_hunks` on a
   per-file split of one `git diff` (or one `git diff` per changed file from `--name-status`;
   the changed set is small). Store-commit sources through `common.cat_files`.
4. **Catalog wiring:** a `catalog_cli` helper `annotate(repo, cat, directory)` called by
   `summary` and `show` after `sync`; `freshness` stays independent of the CLI so Leg 5 and
   Flight 3 call it the same way.
5. Docs paragraph last.

## Edge Cases
- **A function whose store records are partly shared:** the non-shared passed records decide;
  `shared` only when every passed record is shared.
- **A store id that maps to no current function** (a retired test): ignored.
- **Several store records for one function** (parametrized items): their ranges are unioned.
- **A store id renamed and then moved between the store commit and the base:** the base side
  takes the first of `[F, *predecessors(F)]` present at the base; both files are parsed.
- **The store commit equals the base:** no code diff; only test-changed applies (none).
- **A JS script that no longer parses or a Python file that fails to parse at the store
  commit:** all its spans count as changed (conservative), with a note.
- **A function whose only store records failed or errored:** `missing` (plain status; no
  sub-reason this flight).
- **Dirty working tree:** never diffed (DD6); a flight's own edits do not make its tests stale.

## Files Affected
- `scripts/test_history/freshness.py` — new.
- `scripts/test_history/catalog.py`, `catalog_cli.py` — `code`, the header block, printing.
- `the_one/agents.md` — the rebuild rule paragraph.
- `tests/test_test_history_freshness.py` — new.

## Citation Audit
- `scripts/test_map/per_test.py::read_header(path)` (gzip, first line), `iter_tests(path)`,
  `base_id(nodeid)`, `from_flat_ranges(flat)`; header `commit`, `recorded_at`, `py_files`,
  `py_base`, `js_ids`, `floor`; records `id`, `base`, `file`, `out`, `shared`, `py`, `js` —
  verified (read at leg design: 2,532 records, 238 shared, 0.14 s).
- `scripts/test_map/usage.py::py_spans(src) -> list[Span] | None` (`start` = first decorator or
  def line, `end` = `end_lineno`, nested functions and methods included) — verified.
- `scripts/test_map/diff.py::parse_hunks(text) -> list[Hunk]` (`old_start`, `old_count` with 0
  meaning a pure insertion after `old_start`), `main_ref(repo)` — verified.
- `scripts/test_map/select.py::STALE_COMMITS = 200` — verified (flight audit).
- `git rev-list --count 3daba587..2383852d` = 10; `git diff --stat 3daba587 2383852d -- the_one`
  = `the_one/agents.md` only; test-body changes as listed in Context — verified at leg design.
- Leg 3 (landed): `aliases.build_index(aliases) -> Index` (deduped by `id`),
  `aliases.store_aliases(records)`, `canonical(function, universe, index)`,
  `predecessors(function, universe, index)` (excludes the input and every live id),
  `MAX_STEPS` cap; `catalog._parse(path, data) -> (functions, skeleton)`, `catalog._read_tree`
  (whole tree; this leg parses only changed files, through `common.cat_files` and `_parse`);
  `catalog.py` is 526 lines, so the wiring goes in `catalog_cli.py` — re-checked after Leg 3
  landed.
