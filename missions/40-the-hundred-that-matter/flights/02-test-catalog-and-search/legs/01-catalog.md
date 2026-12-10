# Leg: catalog

**Status**: completed
**Flight**: [The test catalog and search](../flight.md)

## Objective
Build the per-worktree test catalog: one record per browser test function with its fingerprints,
items, engines, lane and marks, kept in step with `tests/browser/` by an incremental sync, plus
the unit-test isolation default and the `catalog` commands.

## Context
- Flight DDs this leg implements: DD1 (placement, paths, isolation, `HISTORY=0`), DD2 (the
  record and header), DD3 (sync: hashing, partial re-parse, when to collect, `collect_pending`,
  parse and collect failures, concurrency, dead-worktree pruning), DD4's fingerprints and version
  guard (no matching: that is Leg 2), DD10's `catalog` commands.
- Later legs build on this one:
  - Leg 2 adds matching, tombstones, the merge-base bootstrap and `alias` records. Leg 1's
    header carries an empty `tombstones` list, and a first sync with no catalog builds from the
    working tree.
  - Leg 3 calls the collect-free sync from the recorder. Leg 1 provides it (`collect=False`,
    `budget=`) and tests it, but does not call it from `record.py`.
  - Leg 4 adds `code` and the freshness header fields; Leg 5 adds `description` and
    `description_sha`. Readers use `.get` for fields a later leg adds, so no schema bump is
    needed when they land.
- **Facts re-verified at leg design (2026-12-09, HEAD `43eebafd`, tree = main `2383852d`):**
  - collect: 5,468 items, 3,285 functions.
  - the AST set (`test_*` at module level in `tests/browser/test_*.py`): 3,291 functions. The 6
    extra are exactly the `test_visual_snapshots.py::test_snapshot_*` pixel functions. No test
    classes and no `async def` tests exist today; the code still handles both (a `Test*` class's
    `test_*` methods are `file::Class::name`).
  - A full AST parse of the 252 files takes 0.47 s; `lanes.file_lanes` takes 0.37 s.
  - `pytest --collect-only -q` with an import error in one file still lists every other file's
    items, prints `ERROR <path>` in the short summary and exits non-zero. `collect_universe`
    ignores the exit code and drops the error lines.
  - 170 files set a module `pytestmark`; decorator marks in use: `browser`, `parametrize`,
    `smoke`, `pixel`.

## Inputs
- Flight 1's package `scripts/test_history/` (merged), its store and `durations.json`.
- `tests/conftest.py`'s per-worker `THE_ONE_DATA_DIR` block (the pattern to mirror).

## Outputs
- New `scripts/test_history/catalog.py` and `scripts/test_history/bodies.py`.
- `scripts/test_history/report.py`: a shared collect helper that also reports errored files
  (`collect_universe` keeps its signature and behaviour).
- `scripts/test_history/common.py`: a `git cat-file --batch` reader.
- `scripts/test_history/__main__.py`: the `catalog` subcommand.
- `tests/conftest.py`: the per-worker `THE_ONE_TEST_HISTORY_DIR` default.
- New `tests/test_test_history_catalog.py` and `tests/test_test_history_bodies.py`.

## Acceptance Criteria
- [x] **Fingerprints** (`bodies.py`; `tests/test_test_history_bodies.py`, 13 tests; share: 2 of 3,291 = 0.06%, 1 group), per DD4:
  - `body_sha`: blake2b, 16-byte digest, hex, of `ast.dump(..., include_attributes=False)` over
    the function's decorator list and body, with a leading docstring statement removed. The
    function's name, arguments and line numbers are not in it: renaming a function, moving it to
    another line or file, or editing its docstring leaves `body_sha` unchanged; changing a
    decorator or a statement changes it.
  - `minhash`: 64 ints. Tokens come from `tokenize` over `ast.unparse` of the same decorators and
    body (docstring removed), dropping `NEWLINE`, `NL`, `INDENT`, `DEDENT`, `COMMENT`,
    `ENCODING` and `ENDMARKER`. Each 5-token shingle (joined with a separator that cannot occur
    in a token, e.g. `\x00`) is hashed once with blake2b, 8-byte digest, to an int `x`; value *i*
    is `min((a_i * x + b_i) mod (2**61 - 1))` over the shingles, with the 64 `(a_i, b_i)` pairs
    written as literals in the module (not generated at import from a seed, and never from
    Python's `hash()`). A body with fewer than 5 tokens is one shingle of all its tokens.
  - `estimate(a, b)`: the share of equal positions. Named constants: `SHINGLE = 5`,
    `PERMUTATIONS = 64`, `SCHEME_VERSION = 1`.
  - A unit test pins one `body_sha` and one `minhash` of a fixed source as literals, so a change
    to the scheme without a `SCHEME_VERSION` bump fails. `ast.dump` and `ast.unparse` differ
    across Python minors, so the pin is keyed by version: it asserts on 3.12 and skips with a
    reason on any other minor (a new minor adds its own literals when the project moves to it).
  - On the real suite: at most 1% of the 3,291 functions share a `body_sha` with another
    function (DD4 divert criterion; planning measured 1 group of 2), recorded in the flight log.
- [x] **The record set and record** (real tree: 3,291 records, 3,285 collected, 5,468 items, 6 uncollected; 253 test files, not 252) (DD2): one record per AST function, id
  `tests/browser/<file>::[Class::]name`, with `test`, `file`, `class` (or `null`), `name`,
  `collected`, `items` (sorted), `engines` (sorted, from `common.engine_of` over the items; an
  item with no engine in its id adds nothing), `lane` (from `lanes.file_lanes`, `null` if none),
  `marks` (sorted decorator mark names plus the module `pytestmark` names, the `pytest.mark.`
  prefix dropped; a bare name such as `requires_chat_search` kept as written), `body_sha`,
  `minhash`. No code text, no `first_seen`. Stated limit: class decorators and a class-level
  `pytestmark` are in neither `marks` nor `body_sha` (no test class exists today; the skeleton
  still covers them, so a change there triggers a collect).
  On the real tree: 3,291 records, of which `collected` is true for 3,285 with 5,468 items in
  all, exactly the collect's set; the 6 pixel functions have `collected: false` and no items.
- [x] **The catalog file** (`test_header_and_files`) (DD1, DD2): `<history dir>/catalog/<key>.json.gz`, `key` = the first
  12 hex digits of blake2b of the worktree's absolute path (`git rev-parse --show-toplevel`).
  `<history dir>` is the `directory` argument, else `store.store_dir()`. The header holds:
  `schema`, `scheme` (`bodies.SCHEME_VERSION`), `python` (`"3.12"` style), `worktree`, `key`,
  `head`, `dirty`, `inputs` (`{path: blob sha}`), `skeletons` (`{test file: skeleton sha}`, the
  previous skeleton each sync compares against, since a dirty previous version cannot be read
  back from git), `collect_pending`, `synced_at`,
  `tombstones` (`[]` in this leg), and the last sync's cost (`seconds`, `parsed`, `collected`).
  It is written atomically (temp file in the same folder, then `os.replace`). A sibling
  `<key>.worktree` text file holds the worktree path.
- [x] **Sync** (every bullet has a test in `tests/test_test_history_catalog.py`; 40 tests) (`catalog.sync(repo, directory=None, *, collect=True, budget=None)`), per DD3:
  - **Inputs hashed** with `git hash-object` semantics (sha1 of `blob <len>\0` + bytes, computed
    in process; equal to `git hash-object <file>` in a test): every `tests/browser/test_*.py`,
    plus `tests/conftest.py`, `tests/browser/conftest.py`, `tests/browser/_*.py`,
    `tests/_*.py` (shared helpers browser tests import), `pyproject.toml` and
    `scripts/run-tests.sh`. Dirty and untracked files count.
  - **Stated limit:** parametrize data or skip conditions computed from app code
    (`the_one/...`) are not hashed, so `items` can lag such a change until the next collecting
    sync; `catalog sync --collect` forces one.
  - **Nothing changed** (equal `inputs`, the same `scheme` and `python`, no `collect_pending`):
    no parse, no collect, and the file is not rewritten (its mtime is unchanged).
  - **A test file changed or was added:** only that file is parsed. A removed file drops its
    records.
  - **Collect runs only when needed:** a changed file's *skeleton* (blake2b of the module's AST
    dump with the body of every `test_*` function replaced by `pass`, so decorators, signatures,
    module constants, `pytestmark` and helper functions all count) differs from the header's
    `skeletons` entry, a file was added or removed, a collection input changed (any non-`test_*`
    input above), there is no catalog, the header says `collect_pending`, or the caller forces it
    (`force_collect=True`; `catalog sync --collect`). A body-only edit to a test needs no
    collect. When collect runs it sets `items`, `engines` and `collected` for every record and
    clears `collect_pending`.
  - **Edits during a collect:** after the collect, the inputs are hashed again; if any differs
    from the hash taken before it, that file's hash is not advanced and `collect_pending` stays
    set, so the next sync re-reads it.
  - **Lanes** are refreshed for every record (`lanes.file_lanes`, 0.37 s) when
    `scripts/run-tests.sh` changed or the set of test files changed (lane globs place a new file
    without a script edit). A repo with no `scripts/run-tests.sh` (or a `file_lanes` failure)
    gives `lane: null` and a note, never an exception.
  - **Collect-free mode** (`collect=False`): when a collect would be needed it is skipped and
    `collect_pending` is set; records whose function is new keep `collected: false` and no items
    until the next collecting sync. The parsed files' records, `inputs` and `skeletons` do
    advance (Leg 2's matching needs the new names before the recorder resolves), and
    `collect_pending` is what keeps DD3's guarantee: the next collecting sync collects the whole
    suite, so no file's items are left behind a skipped collect. A collect-free sync never builds
    a catalog when none exists: it returns an empty in-memory result and writes nothing. With
    `budget` (seconds), a sync that passes its budget stops parsing, keeps the remaining files'
    previous records with both their `inputs` and `skeletons` entries unadvanced, and sets
    `collect_pending` when it skipped anything.
  - **Parse failure:** a test file that fails to parse keeps its previous records, and its input
    hash is not advanced, so the next sync retries it.
  - **Collect failure:** a file listed on an `ERROR <path>` line keeps its previous records' items,
    keeps both its `inputs` and `skeletons` entries unadvanced, and sets `collect_pending`, so
    once the file is fixed the next sync re-parses it and collects. If the collect fails as a whole (no items, timeout or `OSError`), the
    sync keeps the last catalog's items, leaves `collect_pending` set and prints one stderr line
    saying why.
  - **Version guard:** a catalog whose `scheme` or `python` differs from the running ones has its
    previous records re-fingerprinted from the header's `head` tree (`common.cat_files`), and its
    tombstones are dropped, before the working tree is compared. The header's `inputs` and
    `skeletons` for the test files are then reset to the `head` blobs' values (a file absent at
    `head` is dropped from both and its previous records are dropped; it re-enters as an added
    file, which forces a collect), so a file that was dirty at the last sync compares as changed
    and is re-parsed from the working tree. If `head` cannot be read, the
    previous records are dropped and the sync proceeds as a first sync. A catalog whose `schema`
    differs, or that cannot be read, is treated as absent.
  - **`THE_ONE_TEST_HISTORY=0`:** the sync runs in memory: same result, nothing written (no
    catalog, no `.worktree` file, no directory created).
  - **Dead worktrees:** on each catalog write, every other `catalog/<key>.json.gz` whose
    `<key>.worktree` names a path that no longer exists is deleted with its `.worktree` file.
  - **Never raises** for a broken catalog, a parse error or a collect error; a reader gets the
    best catalog available and a list of notes (returned on the result object).
- [x] **Isolation** (`test_the_history_store_in_a_test_process_is_not_the_real_one`; settings lane green) (DD1): `tests/conftest.py` sets `THE_ONE_TEST_HISTORY_DIR` at import, before
  any `the_one` import, with the same pattern as `THE_ONE_DATA_DIR`: minted with `mkdtemp`
  (prefix `the-one-pytest-history-`) when unset, replaced per xdist worker when the controller
  minted it (its own marker variable), kept when set explicitly, and removed at exit only by the
  process that minted it. A unit test proves `store.store_dir()` in a test process is not under
  the repo's git common dir.
- [x] **Commands** (DD10): `python -m scripts.test_history catalog [sync|summary]` (`summary` is
  the default) and `catalog show <id>`.
  - `sync [--collect]` runs a sync (`--collect` forces a collect) and prints its cost line.
  - `summary` syncs, then prints: functions (collected and not), items, files, a count per lane,
    per-engine totals, the sync cost (seconds, files parsed, collected or not), and the notes.
  - `show <id>` syncs, then prints the record's fields plus the joined ones: seconds per engine
    (summed from `durations.json` over its items) and its `report.build` row (score, catches,
    flakes, full runs passed; `report.build` gets `universe` = the sorted union of the collected
    records' `items`, so no second collect). An unknown id exits 2 with a message.
  - Usage text in `__main__.py`'s module docstring lists the new commands.
- [x] **Checkpoint on the real tree** (cold 8.0 s; no-change 0.08 s, mtime unchanged; body-only 0.24 s, 1 file parsed, no collect) (with `THE_ONE_TEST_HISTORY_DIR` at a scratch directory):
  a cold sync under 15 s; a second sync with nothing changed under 1 s, leaving the file's mtime
  unchanged; a body-only edit in a scratch clone syncs with no collect. All three times are in
  the flight log. (Divert criteria: no-change over 5 s, cold over 30 s.)
- [x] Every new module is under 800 lines (catalog.py 434; ruff check and format clean; `make test-unit` 13,442 passed, 12 skipped) (`tests/test_python_module_size.py` passes);
  `ruff check` and `ruff format --check` pass on the touched files; `make test-unit` passes.

## Verification Steps
- `.venv/bin/python -m pytest tests/test_test_history_bodies.py tests/test_test_history_catalog.py -x --timeout 120 -q`
- The real-tree checkpoint (scratch history dir; never the real store):
  ```
  H=/tmp/claude-1000/s/846267916884/scratchpad/hist-l1; rm -rf $H
  time THE_ONE_TEST_HISTORY_DIR=$H .venv/bin/python -m scripts.test_history catalog sync
  stat -c %Y $H/catalog/*.json.gz
  time THE_ONE_TEST_HISTORY_DIR=$H .venv/bin/python -m scripts.test_history catalog sync
  stat -c %Y $H/catalog/*.json.gz     # unchanged
  THE_ONE_TEST_HISTORY_DIR=$H .venv/bin/python -m scripts.test_history catalog summary
  THE_ONE_TEST_HISTORY_DIR=$H .venv/bin/python -m scripts.test_history catalog show \
    tests/browser/test_flow_chat.py::test_chat_message_log_has_live_region
  ```
- The body-only edit: `git clone --local -q . $HOME/the-one-f2-l1-clone`, change one statement
  in one test body there with the Edit tool, run `catalog sync` from the clone (with
  `THE_ONE_TEST_HISTORY_DIR` at a second scratch dir, synced once before the edit) and show the
  cost line reports one file parsed and no collect. Remove the clone afterwards.
- The `body_sha` share: a one-off count over the real catalog, reported in the flight log.
- `make test-unit` (never concurrently with any browser lane), then
  `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane settings` once,
  to show the `tests/conftest.py` change leaves a browser lane green.

## Implementation Guidance

1. **`common.cat_files(repo, rev, paths) -> dict[str, bytes | None]`.** One
   `git cat-file --batch` process; write `f"{rev}:{path}\n"` per path, read each
   `<sha> <type> <size>` header and the body (or a `missing` line → `None`). Leg 2 (bootstrap)
   and Leg 4 (store-side fingerprints) reuse it. Also `common.blob_sha(data: bytes) -> str`.
2. **`report.py` collect helper.** Factor `collect_universe`'s subprocess into
   `collect_items(repo, timeout=300) -> tuple[list[str] | None, set[str], str | None]` returning
   ids, the errored files (from `^ERROR (tests/browser/\S+)` lines) and `why`.
   `collect_universe` becomes a wrapper returning `(ids, why)` exactly as now; its tests stay
   unchanged and green.
3. **`bodies.py`.** `functions(source: str, path: str) -> dict[str, FunctionInfo]` (raises
   `SyntaxError` for the caller to catch): module-level `test_*` functions and `Test*` class
   methods, each with `name`, `class`, `marks`, `body_sha`, `minhash`; plus
   `skeleton_sha(tree)` and `module_marks(tree)`. Docstring stripping: drop the first body
   statement when it is an `Expr` whose value is a `str` `Constant` (keep a body of `pass` if
   that empties it). Fingerprint the decorators and body as one `ast.Module(body=[...],
   type_ignores=[])` holding the decorator expressions wrapped as `Expr` statements followed by
   the body statements, so `ast.dump` and `ast.unparse` see one well-formed tree.
4. **`catalog.py`.** A `Catalog` (header dict + `{id: record}`) and a `SyncResult` (catalog,
   `changed_files`, `parsed`, `collected: bool`, `seconds`, `notes`, `wrote: bool`). Functions:
   `catalog_path(directory, worktree)`, `load(path)`, `save(path, catalog)`, `sync(...)`,
   `summary(...)`, `show(...)`. Read `THE_ONE_TEST_HISTORY` the way `run-tests.sh` does (`"0"`
   means off) to decide in-memory. Keep it under 800 lines; anything that grows (the commands'
   rendering) can go to a small `catalog_cli.py` if needed.
5. **`__main__.py`.** Add the `catalog` parser with a positional `action` (`sync`, `summary`,
   `show`, default `summary`), an optional `id` and `--collect`.
6. **`tests/conftest.py`.** Add the history-dir block directly after the `THE_ONE_DATA_DIR`
   block, in the same style, with a short comment naming M40 F2 DD1. Grep the tests for any
   that rely on `store.store_dir()`'s git-common-dir default (`store_dir`, `STORE_DIRNAME`,
   `the-one-test-history`); one that tests the default must `monkeypatch.delenv` the variable.
7. **Tests** on synthetic files in `tmp_path` repos (`tests/_history_fixtures.make_repo`, which
   has no `scripts/run-tests.sh`: lanes are `null` there unless a test writes a stub script),
   with the collect injected through one module-level seam, `catalog.COLLECT =
   report.collect_items`, replaced with `monkeypatch.setattr` (and likewise `catalog.FILE_LANES
   = lanes.file_lanes`), so no unit test runs a real pytest collect. Cover: each fingerprint property in the first criterion; the
   pinned literals; the record fields; no-change → no parse, no collect, no rewrite; body-only →
   one parse, no collect; skeleton change, add, remove, collection input → collect; collect-free
   with a needed collect → `collect_pending`, and the next collecting sync clears it; collect-free
   with no catalog writes nothing; budget overrun (the skipped file's `inputs` and `skeletons`
   both unadvanced); parse failure keeps records and hash; a collect `ERROR` file keeps items,
   and once fixed its items refresh on the next sync; whole-collect failure; a version-guard
   file absent at `head`; a file edited during the collect
   (the fake collect edits it) stays unadvanced with `collect_pending`; `force_collect`; a new
   file refreshes lanes; version guard (fake a different `scheme` in a saved header, with a file
   that was dirty at that sync, and show it is re-parsed from the working tree); `HISTORY=0`
   writes nothing; dead-worktree pruning; the `show` unknown id. One test may run the real `catalog sync` CLI against a scratch history dir only
   if it stays under 30 s; otherwise leave the real-tree run to the checkpoint.

## Edge Cases
- **Untracked test file:** hashed and parsed like any other (working tree content).
- **A file with no test functions:** no records; its hash is still tracked.
- **Two functions with the same name in one file:** Python keeps the last; record the last
  definition, as pytest collects it.
- **`tests/browser/` missing** (a scratch repo): an empty catalog, no error.
- **Collect output lines for non-browser paths, or parametrize ids containing `::`:** the
  function id is `classify.base_of(item)`; items whose function is not in the AST set are
  ignored with a note (count only).
- **Budget exceeded before any file is parsed:** nothing advances; `collect_pending` is set if
  anything changed.
- **Concurrent syncs:** each writes atomically; the last wins. No lock.

## Files Affected
- `scripts/test_history/bodies.py` — new: fingerprints, function extraction, skeletons.
- `scripts/test_history/catalog.py` — new: the catalog, sync, commands' logic.
- `scripts/test_history/common.py` — `cat_files`, `blob_sha`.
- `scripts/test_history/report.py` — `collect_items`; `collect_universe` wraps it.
- `scripts/test_history/__main__.py` — the `catalog` subcommand.
- `tests/conftest.py` — the `THE_ONE_TEST_HISTORY_DIR` default.
- `tests/test_test_history_bodies.py`, `tests/test_test_history_catalog.py` — new.

## Citation Audit
- `scripts/test_history/report.py::collect_universe(repo, timeout=300) -> (ids | None, why)` —
  runs `pytest tests/browser -m browser --collect-only -q -p no:cacheprovider` with both engines
  and `PYTEST_ADDOPTS=""`, keeps lines starting `tests/browser/` with `::`, ignores the exit code
  — verified.
- pytest `--collect-only -q` with one errored file lists the others' items and prints
  `ERROR <path>` — verified (scratch run, 2026-12-09).
- `scripts/test_history/classify.py::base_of` — the id cut at the first `[` — verified.
- `scripts/test_history/common.py::engine_of`, `git`, `common_dir`, `repo_state` (`commit`,
  `dirty`, `worktree`, `branch`) — verified.
- `scripts/test_history/lanes.py::file_lanes(repo) -> {file: lane}` — 252 files, 0.37 s;
  `canonical_lanes` raises `FileNotFoundError` when `scripts/run-tests.sh` is missing (so
  `catalog` guards it) — verified (design review).
- `tests/test_test_history_store.py::test_the_default_directory_is_beside_the_test_map_store`
  already `monkeypatch.delenv`s the variable; no other test depends on the git-common-dir
  default; the `run-tests.sh` hook tests set `THE_ONE_TEST_HISTORY=0` or an explicit dir —
  verified (design review).
- `scripts/test_history/store.py::store_dir` (env `THE_ONE_TEST_HISTORY_DIR`, else
  `<git common dir>/the-one-test-history`), `ENV_DIR` — verified.
- `scripts/test_history/record.py::read_durations(directory)` → `{item: seconds}`;
  `write_json_atomic` (temp + `os.replace`) — verified.
- `scripts/test_history/report.py::build(repo, directory, *, since_days, universe, note, usage,
  use_git_history)` — verified.
- `tests/conftest.py` lines 51-61 — the `THE_ONE_DATA_DIR` mint/marker/atexit block, before any
  `the_one` import — verified.
- `tests/test_python_module_size.py:93` — globs `scripts/test_history/*.py` — verified.
- `scripts/test_map/rules.py::HARNESS` includes `tests/conftest.py`, so the flight's standard
  gate selects FULL — verified (flight citation audit).
- Real-tree counts (3,291 AST / 3,285 collected / 5,468 items / 6 pixel) — verified at leg
  design.
