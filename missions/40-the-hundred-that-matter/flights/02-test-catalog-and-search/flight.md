# Flight: The test catalog and search

**Status**: completed
**Mission**: [The hundred that matter](../../mission.md)

## Contributing to Criteria
- [x] Every browser test has a record: what it is, a plain-language description of what it
      checks, how long it takes, its run and failure record, and its score. The records stay in
      step with the suite on their own when tests are added, changed, removed or renamed. A test
      that is moved, renamed or lightly edited keeps its history: its body is unchanged, or it
      passes a similarity threshold stated in the design (DD4: estimated Jaccard ≥ 0.80 over
      5-token shingles). Anything else counts as a new test.
- [x] An agent can describe a change in plain words and get back the tests that check it,
      ranked by relevance, working offline.
- [x] *(supports)* Every local gate and lane run records its failures and what later fixed
      them (Flight 1): a renamed test's failures follow it into its new id (DD5).
- [x] *(supports)* Flight 3's per-test code match: each test's code record is marked fresh,
      stale, missing, shared or unknown against the change's base (DD6), so a stale record
      counts as unknown, not a miss.

---

## Pre-Flight

### Objective
Give every collected browser test function a catalog record, built from the code alone and
kept in step with the suite by an incremental sync on every read. A record holds:
- the test's identity and items;
- a description written from its code, and its embedding;
- the freshness of Mission 39's record of the code it runs.

It joins Flight 1's durations, scores and run history at read time. History follows a test
across moves, renames and light edits through durable function-level alias records in the
history store. An offline `search` command ranks tests against a plain-language change
description with the bundled embedding model. A `search-check` command reports how the ranking
does on the recorded cases. The numbers are a baseline, not a bar: the operator put search
quality second to having the catalog in place, to be improved over time (planning,
2026-12-09).

### Open Questions
- [x] Where the catalog lives and what it stores → DD1, DD2
- [x] When the catalog syncs → DD3 (operator: lazily, on every read)
- [x] The similarity threshold for a lightly edited rename → DD4 (operator: body match, then
      80%; after the measured numbers, 5-token shingles)
- [x] How history follows a renamed test → DD5
- [x] Freshness of the record of what code each test runs → DD6 (operator: mark staleness and
      a rebuild rule; no partial re-record)
- [x] Description quality and a docstring convention (mission open question) → DD7: built from
      code only; no convention or lint this flight (operator: quality later)
- [x] How the ranking is checked against the recorded catches → DD9: reported, no bar
- [x] HAT → none (operator: Flight 4 is the alignment flight)

### Design Decisions

**DD1. Placement: modules in `scripts/test_history/`, a per-worktree catalog, shared vectors.**
- **New modules beside Flight 1's:**
  - `catalog.py`: records, sync and commands;
  - `bodies.py`: the AST fingerprints and matching;
  - `aliases.py`: alias records and canonical ids;
  - `freshness.py`: code-record status;
  - `describe.py`: descriptions;
  - `search.py`: embedding, search and the check.
- The package is already in the module-size harness (`tests/test_python_module_size.py` globs
  `scripts/test_history/*.py`, with no allowances). It is not on the selector's FULL list, so a
  change to it does not force the full suite.
- **The catalog is per worktree:** `<history dir>/catalog/<key>.json.gz`, where the key is a
  short hash of the worktree's absolute path. Every worktree shares the history store, but its
  test code can differ, so a shared catalog would read another worktree's tests as removals.
- **The vectors are shared,** keyed by description hash: `<history dir>/vectors.npz`.
  - It holds the model id, the hashes and a float16 matrix.
  - It is written through an open file object into a temp file, then renamed: `np.savez` adds
    `.npz` to a bare path. It is loaded with `allow_pickle=False`.
  - On each write it is pruned to the hashes referenced by a catalog file. An unreadable file is
    rebuilt.
- **Every path derives from the `directory` argument,** as Flight 1's store does: the catalog,
  `vectors.npz` and alias appends. `store.store_dir()` applies only when no directory is passed.
- **Unit tests are isolated:** `tests/conftest.py` sets a default `THE_ONE_TEST_HISTORY_DIR`
  to a per-worker temp directory once at import, the way it sets `THE_ONE_DATA_DIR`, so no test
  can reach the real store.
  - No existing test relies on the real store (Architect, cycle 2).
  - `tests/conftest.py` is a harness file (`rules.HARNESS`), so the flight's standard gate
    selects FULL.
- **`THE_ONE_TEST_HISTORY=0`:** sync runs in memory and writes nothing (no catalog, vectors or
  aliases).
- **Rebuildable versus durable:** the catalog and vectors files are caches. Deleting them loses
  nothing except the tombstones younger than their window (DD4), so a move split across that
  deletion is not followed. Aliases are history and go into the append-only history store.
- **Nothing outside `scripts/test_history/`, `tests/` and the docs changes:**
  - `the_one.embeddings.local.LocalStaticBackend` is imported read-only (mission constraint);
  - `scripts/test_map/` is imported read-only;
  - `scripts/run-tests.sh` is untouched.

**DD2. A record per collected test function.**
- **The unit is the function,** `file::[Class::]name`, as `classify.base_of` and
  `report._function_of` group items.
  - Readers count only collected functions: 5,468 items, 3,285 functions, 252 files (both
    engines). The 6 pixel functions in `test_visual_snapshots.py` are not collected by
    `-m browser` (see `collected` below).
- **Stored fields:** `test`, `file`, `class`, `name`, `collected`, `items`, `engines`, `lane`,
  `marks`, `body_sha`, `minhash`, `description`, `description_sha`, `code` (DD6). All fall under
  the mission's constraint: ids, fingerprints, descriptions, timestamps, commits.
  - `engines` come from the item suffixes (`common.engine_of`), and `marks` from the AST
    decorators plus the module's `pytestmark`.
  - **The record set is the AST function set** (`test_*` functions in `tests/browser/test_*.py`).
    `collected` is a per-record flag, so the set is stable across collect-free and collected syncs
    (DD3). The 6 uncollected pixel functions have records with `collected: false`, and readers
    show only collected records.
  - There is no `first_seen`: a cache must not hold history.
- **No code text is stored.** `body_sha` and `minhash` are fingerprints; the description is
  derived text (DD7).
- **Joined at read time, never stored:**
  - seconds per item from `durations.json`, summed per function per engine;
  - the score row and full runs passed from `report.build`.
- **The header** holds:
  - the schema version and the fingerprint-scheme version;
  - the Python minor version;
  - the worktree path and key;
  - HEAD and the dirty flag at sync;
  - the input hashes (DD3);
  - the per-test store's commit and the freshness base (DD6);
  - the sync time;
  - the tombstones (DD4).

**DD3. Sync: incremental, on every read (operator).**
- **Readers:** `catalog.sync(repo, directory)` runs first in every one of them:
  - `catalog`, `search`, `search-check`, `report` and `cases`;
  - Flight 3's selection;
  - the recorder, as a collect-free sync (DD5). It never bootstraps: with no catalog it skips
    matching. It has a 10 s budget, catches everything, and never blocks the run's appends.
- **Inputs hashed** (working-tree content, `git hash-object` semantics, so dirty and untracked
  files count):
  - every `tests/browser/test_*.py`;
  - the collection inputs: `tests/conftest.py`, `tests/browser/conftest.py`,
    `tests/browser/_*.py`, `pyproject.toml` and `scripts/run-tests.sh` (lanes).
- **Cost by what changed:**
  - **Nothing changed:** one hash pass, no parse, no collect, and **the catalog is not
    rewritten**.
  - **A test file changed:** re-parse only that file.
  - **Collect** (`report.collect_universe`, about 3-3.5 s) runs only when it is needed:
    - a changed file's set of test names or decorator dumps changed;
    - a file was added or removed;
    - a collection input changed;
    - there is no catalog.
  - A body-only edit (most flight edits) needs no collect.
  - `scripts/run-tests.sh` changing refreshes lanes (`lanes.file_lanes`).
  - **Collect pending:** a collect-free sync (the recorder's) that sees a change needing a
    collect sets a `collect_pending` header flag. The next collecting reader honours it, so a
    file's hash is never advanced past a collect it skipped.
- **A first sync with no catalog bootstraps from the merge-base** (`diff.main_ref` plus
  `git merge-base`, falling back to HEAD) before reading the working tree.
  - It reads the test files there with `git cat-file --batch`, AST only and no collect, about
    1-2 s once.
  - Fingerprints are reused for files whose blob matches the working tree.
  - Renames committed on the branch since it forked, and renames in the working tree, are then
    matched like any others.
- **Readers drop catalog files whose worktree path no longer exists,** so dead worktrees do not
  pin vectors.
- **Failure:**
  - A file that fails to parse, or that collect reports as an error, keeps its previous
    records, and its hash is not advanced.
  - If the whole collect fails, the sync keeps the last catalog and says why on stderr.
  - Readers go on with what they have and say the catalog may be stale; they never raise for it.
- **Concurrency:** two syncs of one worktree may race. Each writes the whole file atomically, the
  last wins, and either result is valid. Duplicate alias records from a race are harmless,
  because aliases are read as a set (DD5).

**DD4. Identity across moves, renames and light edits (operator: body match, then 80%, 5-token
shingles).**
- **Same id:** a function whose id survives is the same test, whatever its body. That is an
  edit in place, and its history stays.
- **Fingerprints, pinned against the environment:**
  - **`body_sha`:** blake2b-128 of `ast.dump(..., include_attributes=False)` of the function's
    decorators and body, with a leading docstring removed. The function's own name and line
    numbers are not in it.
  - **`minhash`:** 64 values over the body's 5-token shingles. The tokens come from `tokenize`
    over `ast.unparse` of the same decorators and body.
    - Each shingle is hashed once with blake2b-64.
    - The 64 values are the minima of 64 fixed universal-hash permutations, `(a·x + b) mod
      (2^61 − 1)`, with the constants written in the module.
    - The Jaccard estimator is the same as with 64 separate hashes. It measured 0.34 s for the
      whole suite, against 17.2 s for 64 seeded hashes per shingle (Architect, cycle 2).
    - Python's salted `hash()` is never used.
  - **Version guard:** the header's fingerprint-scheme version and Python minor version guard
    them, since `ast.dump` changes in 3.13. On a mismatch, the previous state is re-fingerprinted
    from the header's HEAD tree (`git cat-file`), old-scheme tombstones are dropped, and then
    matching runs.
  - **Stated limits:**
    - `body_sha` excludes the signature, so tests with the same body but different fixtures
      share a hash.
    - A helper function in the test file can change a test's behaviour without changing its
      `body_sha`.
- **Measured on the real suite** (Architect, planning; exact Jaccard on simulated edits):
  - **False matches:** 3 same-file distinct pairs at ≥ 0.80 out of 37,030, and 7 pairs suite
    wide by MinHash (1 cross-file).
  - **Body sharing:** with decorators included, 1 group (2 functions) shares a `body_sha`.
  - **What carries:**

    | Test length | Share of suite | One changed literal | One added statement | Two literals and a statement |
    |---|---|---|---|---|
    | Long | — | 100% | 100% | 100% |
    | Mid (60-200 tokens, most tests) | most | 100% | 73% | 27% |
    | Short (under 60 tokens) | 17% | 35% | 0% | 0% |

  - **So a short test effectively needs an identical body.** The operator chose this
    strictness over 3-token shingles, which would carry more but give 20 same-file false pairs.
- **What is matched:** the ids that disappeared since the last sync, **plus the tombstones**,
  against the ids that appeared, in any file.
  - **First, any id present in the current AST function set is removed from the disappeared
    set and the tombstones.** A reappearing id (a restore, or switching back to a branch) drops
    its tombstone, and an alias is never minted with `old == new`.
  - **After a branch switch or reset** (the catalog's HEAD is not an ancestor of the current
    HEAD), only identical bodies match. Switching branches in place (this checkout has 303 such
    reflog entries) makes many tests appear and disappear at once, and similarity matching there
    would pair unrelated tests.
- **Matching:**
  1. **Identical `body_sha`, one to one.** When several share a hash, the same file wins first,
     then the highest `difflib.SequenceMatcher` ratio of the names, then the lower id.
  2. **The rest, by estimated similarity ≥ `SIMILARITY_THRESHOLD = 0.80`**, greedily from the
     highest. Ties go to the same file, then the lower id.
  3. Anything left over is new. A disappeared id that is not matched becomes a tombstone.
- **Tombstones:** the `body_sha`, `minhash`, items and disappearance time of a function that
  disappeared. They are kept in the catalog header for 14 days, then dropped. So a move split
  across syncs (delete now, add later) still matches, and so does a test that vanished while its
  file failed to parse.
- **Matching produces alias records** (DD5) in the same leg, so the matching has an output that
  can be checked on the real tree.
- **The threshold and shingle length are constants,** named in the module and the docs.
  Changing either is a design change.

**DD5. History follows through durable function-level alias records.**
- **A new record kind, `alias`,** in Flight 1's history store, with its own field allow-list in
  `store.FIELDS`:
  `{kind, id, ts, gone, old, new, how (same-body|similar), similarity, worktree, branch,
  commit}`.
  - `old` and `new` are **function** ids. An item `old[suffix]` maps to `new[suffix]` at read
    time, so history under a parametrize id that no longer exists still counts toward the
    function.
  - `ts` is the mint time. `gone` is when `old` disappeared (from the tombstone when matched
    from one).
  - It is written once, through `store.append`, at the sync that matched it.
- **Canonical ids** (`aliases.canonical(records, universe)`):
  - **Identity wins.** A record whose function is in the current universe stays with it,
    whatever aliases exist. So a restored test, or one alive on two merged branches, keeps its
    own history.
  - **Otherwise,** a record maps through an alias whose `old` is its function, when the
    alias's `new` reaches a function in the current universe.
    - Following a chain takes only hops whose `ts` is at least the previous hop's, with a cycle
      guard.
    - An alias minted on an abandoned branch leads nowhere and is ignored.
  - **Branching:** when one `old` has several aliases (two worktrees), the one whose target is in
    the universe wins, then the latest `ts`.
  - **Reverse lookup** (`aliases.predecessors(function)`): the earliest predecessor along the
    chain. It is used where Mission 39's or Flight 1's stores are keyed by old ids (below).
  - With no aliases, canonicalization is the identity. A test pins that `report` output is
    unchanged.
  - **Stated limit, name reuse:** a new, unrelated test that reuses a retired name inherits that
    name's history, because identity wins.
  - **Stated limit, pre-catalog renames:** renames in git history before the first catalog are
    not followed. Today 29 retired functions have history: 24 open episodes, no catches, and none
    affecting a score.
- **Consumers:**
  - **`report.build`:** maps every failure, resolution and run node through `canonical`
    before it groups by function, so a renamed test keeps its score, catches and last failure.
    **Full runs passed restart at a rename:** `report._full_runs` counts from the commit that
    first added the new name's `def`. Stated as a limit.
  - **`record.resolve_passes`:** a passing node closes unresolved failures under its own id
    and under every id that maps to it.
    - **The classification uses the failure's own node**, not the passing one: `is_authoring`,
      the usage lookup and `tests_changed` all take the old id.
    - The resolution records the passing node in a new optional field `passed_as`.
    - A rename between a failure and its fix is a change to T's test file, so such a fix scores
      `change` (0), not `catch`, under Flight 1's rules. Stated as a limit.
  - **Stores keyed by old ids go through `predecessors`:**
    - **`classify.is_authoring`:** a failure under a renamed, uncommitted new id uses the
      earliest predecessor's first-commit time. Otherwise every failure under a renamed test
      would score `authoring` during a flight.
    - **`classify.Usage.exercised`:** falls back to the predecessor's per-test entry.
    - **The `durations.json` join:** falls back to the predecessor's seconds, which Flight 3's
      batching needs.
  - **The recorder's universe:** the recorder runs inside `run-tests.sh`'s hook (60 s cap).
    - It calls a **collect-free sync** before resolving: hash and parse only, with the DD3
      budget and `collect_pending`.
    - The function-level matching needs only the AST, so a rename followed straight by a `--lane`
      run still mints its alias before the pass is recorded.
    - **The 17 `_history_run` hook tests** in `tests/test_run_tests_lanes.py` run the real
      recorder with a fresh store and no catalog. The no-bootstrap rule keeps them fast, and the
      leg checks their time.
  - **`cases.build`:** reports the current id beside the historical one.
  - **`THE_ONE_TEST_HISTORY=0`:** the in-memory sync's matches feed that same read's
    `canonical`.
- **The store stays append-only:** no failure or resolution record is rewritten.

**DD6. Freshness of the code record, measured against the change's base (operator: mark it,
plus a rebuild rule).**
- **The basis is the change's base, not the working tree,** as the selector counts
  `STALE_COMMITS` against the base (`select.py`).
  - **The base is a parameter:** `freshness.status(repo, base)`. Flight 3's range mode
    (`GATE_SELECT_ARGS="--range A..B"`) passes A.
  - **The default** is `git merge-base HEAD <diff.main_ref(repo)>`. That is HEAD itself on main,
    and works the same detached. A `None` base (no main ref) means every function is `unknown`.
  - Code a flight is changing does not make its own tests stale: that is the change Flight 3
    matches against.
  - Code that changed between the store's commit and the base does make them stale.
- Mission 39's per-test store is read read-only, through `scripts/test_map/per_test.py`
  (`read_header`, `iter_tests`, `base_id`), with ids mapped through `aliases.canonical`. Its
  format is not extended.
- **Status per function:**
  - **`unknown`:** every function, with one warning, when the store's commit is missing or is not
    an ancestor of the base.
  - **`missing`:** no store record for any of its items, or none of its records passed, so a
    failed, skipped or incomplete record counts as missing.
  - **`shared`:** its records are shared-server tests (`py` empty).
    - Their JS usage is still recorded (237 of 238 carry `js`), so a shared function whose JS
      changed is `stale`. Otherwise it stays `shared`, meaning the Python side is unknown.
  - **`stale`:** either of these:
    - **The test changed:** matched at function level (`per_test.base_id`, since store ids mix
      suffixed and unsuffixed forms).
      - **The store side:** the store record's own function id, fingerprinted at the store's
        commit (`git cat-file`, then AST).
      - **The base side:** the latest id in that function's alias chain that exists at the base.
        Records with no `ts` are scoped by the header's `recorded_at`.
      - The test is stale when the two `body_sha` values differ, or when the function is absent
        on either side.
      - The per-test header records no harness-dirty flag, so this assumes `tests/` was clean at
        recording.
    - **The code it ran changed** between the store's commit and the base, compared at function
      granularity, as Sortie 25's DD12 resolver will:
      - **Python:** a function span (`scripts/test_map/usage.py::py_spans` at the store's
        commit) changed if a hunk of `git diff -U0 --no-renames <store commit> <base>` touches
        it. A pure insertion (`old_count == 0`, after line *a*) touches the span containing
        *a* or *a + 1*. The test ran it if any of its non-floor ids (`py_base[file] + line`)
        fall in the span.
      - **JS:** a `js_ids` range `[script, first, last]` changed if a hunk's old-side lines
        overlap it, or a pure insertion falls at `first <= a < last`.
      - A deleted file changes all its spans.
      - **Floor ids are left out.** They are stripped from every test's ranges and give no
        per-test signal (Sortie 25, DD12), so a floor-only change makes nothing stale.
      - The file-level `files[path].pytest_py` usage is per test file, not per test, so it is
        not used.
  - **`fresh`:** otherwise.
- **App files added between the store's commit and the base** are not in `py_files`, so no test
  is known to run them. The summary counts them, and they make nothing stale.
- **The warning:** `catalog`, `search` and Flight 3's selection print one stderr line when the
  stale functions exceed 10% of the recorded ones, or when the base is more than 200 commits
  ahead of the store's commit (the map's `STALE_COMMITS`). The line names
  `make test-map-per-test`.
- **The rebuild rule (docs):** re-record the per-test store when warned, and on `main` after a
  mission lands, beside the existing map rebuild rule.
- **Cost:** when (store commit, base) changes, one `git diff --no-renames -U0 <store commit>
  <base>` over app code, and `py_spans` only for the files it touches. The result is cached in
  the catalog header under that key. The working tree is never diffed, so `compute_change` is
  not used.

**DD7. Descriptions from code only (operator: quality later).**
- `describe.py` builds one deterministic string per function, capped at 1,000 characters (under
  the model's 512-token cap), in this order:
  1. the function name made readable (`test_` and underscores dropped), with its class;
  2. the function docstring's first paragraph;
  3. the module docstring's first sentence;
  4. the lane;
  5. route literals passed to `_nav` helpers;
  6. test-id literals (`get_by_test_id` and the test-id helpers);
  7. `/api/` path literals;
  8. assertion messages;
  9. parametrize ids.
- No LLM and no network (mission constraint). Only 29% of functions have a docstring, so most
  descriptions lean on name, module, lane, routes and test ids.
- **No docstring convention or lint this flight.** Recorded as an input for Flight 4,
  alignment.

**DD8. Search.**
- `python -m scripts.test_history search "<change description>" [-k 25] [--files] [--json]`.
  - It syncs (DD3), embeds the query with `LocalStaticBackend`, and ranks functions by cosine (a
    numpy `V @ q`; vectors are unit-norm).
  - An empty or whitespace query is refused, since it embeds to a zero vector.
- **Each row prints:** rank, similarity, test id, lane, code status (DD6), seconds and score
  (joined). `--files` rolls the ranking up to test files by their best function.
- **Sample output** (shape, not real values):
  ```
   1  0.62  tests/browser/test_flow_chat.py::test_chat_message_log_has_live_region  chats  fresh  4.1s  score 1
   2  0.58  tests/browser/test_flow_new_chat.py::test_delete_last_session_returns_to_welcome  chats  fresh  6.0s  score 1
  ```
- **Vector cache:** only descriptions missing from `vectors.npz` are embedded. A change of model
  id (the model directory's name plus a hash of its `config.json`) re-embeds everything.
- **Offline:** `resolve_model_dir` forces Hugging Face offline, and the command makes no network
  call.

**DD9. The ranking check: reported, no bar (operator).**
- `python -m scripts.test_history search-check [--json]` runs two case sets and prints them
  separately.
- **1. History catches** (`cases.build`), grouped by fixing commit.
  - The query is the fixing commit's subject line.
  - The targets are the failing tests' current functions and files (DD5).
  - Today that is 1 query with 10 targets in 5 files.
- **2. Mission 39's `backtest_cases.json`,** kinds `recorded` and `derived` (9 cases).
  - The query is `title`, and the targets are the non-null files in `failing[].now` (`null`
    means the test is gone).
  - These titles were written in hindsight and often name what broke, so the report says this
    set flatters search.
- **Metrics per case:**
  - the rank of the first target file;
  - file-level recall at 10, 25 and 100;
  - for the history set, function-level recall at 100, since Flight 3 caps at 100 tests.
- **The query rule is frozen here** (subject line; title). Flight 3's replay freezes its own.
- The flight log records the first numbers as the baseline. No result fails the flight.

**DD10. Commands, docs and tests.**
- **Commands:**
  - `catalog [sync|summary]` (`summary` is the default): totals by status and by lane, the
    aliases minted in the last sync, the tombstones held, the freshness warning and the sync
    cost.
  - `catalog show <id>`: one record with its joined fields.
  - `search` and `search-check`.
- **Docs:**
  - `the_one/agents.md` gets a "Test catalog and search (M40 F2)" section with:
    - the identity rule and its measured limits;
    - the alias rule;
    - the limits from DD5;
    - the freshness basis and the rebuild rule.
  - The existing CLAUDE.md test-history bullet gains a clause; no new bullet. How the crew
    writes queries is Flight 3's.
- **Tests:**
  - Unit tests on synthetic test files and scratch git repos (`tests/_history_fixtures.py`).
  - A fake embedding backend everywhere except one test that loads the bundled model.
  - Files: `tests/test_test_history_catalog.py`, `_bodies.py`, `_aliases.py`, `_freshness.py`,
    `_describe.py` and `_search.py`.

### Design Review
- **Cycle 1 (Architect, Opus, 2026-12-09): approve with changes.** Everything was incorporated:
  - **[high] Freshness basis:** freshness is measured against the merge-base, not the working
    tree; otherwise the change under test makes its own tests stale. → DD6.
  - **[high] One-sync matching window:** moves split across syncs and renames made before a
    worktree's first sync would lose history. → Tombstones, the bootstrap from HEAD, and
    parse-failure handling (DD3, DD4).
  - **[medium] Classification through an alias:** classify on the failure's own node; the
    rename-means-`change` limit is stated. → DD5.
  - **[medium] The recorder has no universe:** a collect-free sync and function-level aliases.
    → DD5.
  - **[medium] Insertions and granularity:** function-span granularity shared with DD12, and
    pure-insertion overlap. → DD6.
  - **[medium] Collection inputs** added to the hash. → DD3.
  - **[medium] Threshold numbers on real data:** recorded, and 5-token shingles chosen by the
    operator. → DD4.
  - **[medium] Environment-pinned fingerprints:** seeded blake2b, scheme and Python versions.
    → DD4.
  - **[medium] Write isolation:** paths from `directory`, an autouse guard, and `HISTORY=0`
    meaning in-memory. → DD1.
  - **[low-medium] Alias branching and name reuse:** the ts-scoped rule. → DD5.
  - **[low-medium] DD6 follows aliases.** → DD6.
  - **[low] Smaller gaps:**
    - shared JS freshness, non-passed records, `pytest_py`, a missing or non-ancestor store
      commit → DD6;
    - the corrected body-sharing count and collected items only → DD2, DD4;
    - null targets, the hindsight caveat and function-level recall → DD9;
    - `npz` mechanics, pruning, the empty-query refusal and no rewrite when nothing changed
      → DD1, DD3, DD8.
- **Cycle 2 (Architect, Opus, 2026-12-09): approve with changes.** It was the last cycle
  allowed, so its fixes were incorporated and the spec goes to the operator:
  - **[high] MinHash cost:** the specified scheme cost 17.2 s per suite pass, which the
    recorder's 60 s cap could not absorb. → Universal-hash permutations (0.34 s), fingerprints
    reused in the bootstrap, a recorder sync that never bootstraps and has a 10 s budget, and a
    cold-sync checkpoint (DD3, DD4).
  - **[high] Canonical could move a live test's history** (move then restore, branch switching,
    self-aliases). → Identity wins, ids in the universe leave the matching sets, no
    `old == new`, body-only matching after a branch switch, the chain `ts` order, and name reuse
    stated as a limit (DD4, DD5).
  - **[medium] Collect-free syncs could freeze items.** → `collect_pending`, the AST record set
    and the `collected` flag (DD2, DD3).
  - **[medium] DD6's ids for renamed tests.** → Store-side and base-side ids defined,
    function-level matching, `recorded_at` scoping, and the Leg 4 expectation corrected to 1
    stale record (DD6).
  - **[medium] DD6's base was hard-wired** and diffed the working tree. → A parameter, the
    merge-base default, `None` meaning unknown, and spans only for touched files (DD6).
  - **[medium] Missed consumers:** `is_authoring`, `Usage` and durations. → `predecessors`
    (DD5).
  - **[medium] Lopsided legs.** → Five legs.
  - **[low]**
    - the bootstrap from the merge-base, AST only;
    - pre-catalog renames stated as a limit;
    - the version guard reads the header's HEAD;
    - `first_seen` dropped;
    - the alias `gone` time.
  - **Suggestions taken:**
    - the isolation default set at import;
    - the FULL selection noted;
    - dead worktrees' catalogs pruned;
    - helper and signature limits stated;
    - in-memory aliases fed to `canonical`;
    - `git clone --local` for the scratch proofs.
- **Cycle 1 suggestions taken:**
    - Leg 1 split into two legs (now five legs, after cycle 2);
    - collect skipped on body-only edits;
    - tie-breaks named;
    - the full-runs restart stated;
    - Leg 1's scratch proof without a browser;
    - leg-time re-verify of premises;
    - the sample search output.

### Citation Audit

Verified against the working tree at `2383852d` (main after Flight 1):

| Citation | Status |
|---|---|
| `scripts/test_history/classify.py::base_of` — the function id is the node id cut at the first `[` | verified |
| `scripts/test_history/report.py::_function_of`, `build(..., universe=, usage=)` — groups items into functions; takes a universe so a caller need not collect again | verified |
| `scripts/test_history/report.py::collect_universe` — `pytest tests/browser -m browser --collect-only -q` with both engines pinned and `PYTEST_ADDOPTS` cleared; returns `(ids or None, why)`; about 3-3.5 s, 5,468 items | verified |
| `scripts/test_history/report.py::_full_runs`, `first_def_times` — full runs counted from the commit that first added the `def`, keyed by name | verified (Architect) |
| `scripts/test_history/store.py::FIELDS` (failure, resolution, run), `validate`, `append`, `read_all`, `unresolved(node, worktree, ...)` — per-kind allow-list; a new kind needs a `FIELDS` entry | verified |
| `scripts/test_history/record.py::resolve_passes` — builds `pending` keyed by failure `node`, then classifies with `is_authoring` and the usage lookup on that node | verified |
| `scripts/test_history/record.py::read_durations` — `{item node id: seconds}`, 5,468 keys | verified |
| `scripts/test_history/lanes.py::file_lanes` — lanes per file from `run-tests.sh --lane X --list` | verified (recon) |
| `scripts/test_map/per_test.py::read_header`, `iter_tests`, `base_id`; header `commit=3daba587`, `floor`, `py_base`, `js_ids`; records `shared`, `py`, `js`, `out` | verified |
| `scripts/test_map/diff.py::compute_change(repo, range_spec) -> Change` with `.base`; `Hunk`; `Shift.between` (`--no-renames`, `-U0`) | verified |
| `scripts/test_map/usage.py::py_spans(src)` — function spans of a Python source | verified |
| `scripts/test_map/select.py::STALE_COMMITS = 200` — counted between the map's commit and the change's base | verified |
| `the_one/embeddings/local.py::LocalStaticBackend.load`, `embed(texts) -> EmbedResult` with unit-norm float32 `(n, 512)` vectors; import pulls no app modules | verified |
| `tests/test_python_module_size.py` — the harness list globs `scripts/test_history/*.py` (M40 F1) | verified |

### Prerequisites
- [x] Flight 1's history store, `durations.json` and `cases` (merged in `2383852d`).
- [x] Mission 39's per-test store at `.git/the-one-test-map/per-test.json.gz` (commit
      `3daba587`, an ancestor of HEAD, with no app code changed since). **Re-verify at each leg**:
      the store or main may move.
- [x] The bundled model `the_one/embeddings/data/potion-retrieval-32M/` loads offline
      (0.31-0.38 s; 4,000 embeds in 0.09 s).
- [x] Collect works with both engines (3-3.5 s, 5,468 items, 3,285 functions). **Re-verify at
      each leg.**

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete — every code-asserting design decision verified
- [x] Prerequisites verified
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
- **Leg 1, `catalog`:** catalog records and incremental sync, the AST record set with the
  `collected` flag, `collect_pending`, parse failures, the fingerprints and their version guard,
  the unit-test isolation default, and the `catalog` commands. It only adds code.
- **Leg 2, `matching`:** matching (the universe filter, body-only after a branch switch,
  similarity, tombstones), the bootstrap from the merge-base, and minting `alias` records.
  That includes the additive `alias` entry in `store.FIELDS`, so matching has an output on the
  real tree.
- **Leg 3, `history-follows`:** `aliases.canonical` and `predecessors`, and the consumers:
  - `report.build`;
  - `record.resolve_passes`, with the collect-free sync and `passed_as`;
  - `classify.is_authoring` and `Usage`;
  - the durations join;
  - `cases.build`.

  It is the leg that changes Flight 1's interfaces and the recorder's path, so it is high risk.
- **Leg 4, `code-freshness`:** the code-record status against the base, the warning and the
  rebuild rule.
- **Leg 5, `descriptions-and-search`:** descriptions, the vector cache, `search` and
  `search-check` with the baseline, and the docs.
- **Verification on the real tree as well as by unit tests:**
  - **Leg 1:** builds the real catalog (functions and items equal to the collect). Times a cold
    sync, a no-change sync and a body-only edit sync.
  - **Legs 2 and 3:** in a scratch `git clone --local` under `$HOME`, not `git worktree add`
    (which registers in the real `.git/worktrees`), and never under `/tmp`. Each run points
    `THE_ONE_TEST_HISTORY_DIR` at a scratch directory. They prove:
    - a rename, a move and a light edit;
    - a move split across two syncs;
    - a branch switch and back, with no alias minted and history unmoved;
    - a rename followed straight by `record` on a crafted junit.

    Failures are seeded with `store.append`, and passes come from crafted junit, so no browser
    runs. The real history store is never written.
  - **Leg 3:** also times the 17 `_history_run` hook tests before and after.
  - **Leg 4:** reports today's status counts.
  - **Leg 5:** records the first `search-check` numbers.

### Checkpoints
- [x] Leg 1: the real catalog matches the collect. A cold sync is under 15 s; a no-change sync
      is under 1 s and does not rewrite the file; a body-only edit sync needs no collect.
- [x] Leg 2: the scratch rename, move, light edit and split move each mint the right alias; a
      branch switch and back mints none.
- [x] Leg 3: every scratch case carries history; `report` is unchanged with no aliases; the hook
      tests are no slower than a few seconds in all.
- [x] Leg 4: today's freshness counts reported. Expected: 1 stale record
      (`test_flow_agents_scale.py::test_filter_keystroke_cost_webkit_reported` gained 2 lines
      after `3daba587`) and no app-code staleness; re-verified at the leg.
- [x] Leg 5: `search` answers offline; the `search-check` baseline is in the flight log.

### Adaptation Criteria

**Divert if**:
- More than 1% of functions share a `body_sha`. The identity rule would then be unsound.
- A sync with nothing changed takes over 5 s, a cold sync over 30 s on a quiet host, or a
  collect-free sync over 10 s (it runs inside the recorder's 60 s cap).
- Alias canonicalization changes any test's score or full-runs count when no alias exists.

**Acceptable variations**:
- The MinHash size, if the threshold's meaning (estimated Jaccard ≥ 0.80 over 5-token shingles)
  holds and the flight log records it.
- The tombstone window (14 days), within a week either way.
- The description field order and cap.
- Module boundaries within `scripts/test_history/`, if each stays under 800 lines.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `catalog` - catalog records and incremental sync, fingerprints and their version
      guard, the test isolation default, `catalog` commands
- [x] `matching` - matching, tombstones, the bootstrap from the merge-base, minting `alias`
      records
- [x] `history-follows` - canonical ids and predecessors in `report`, `resolve_passes` (with
      the collect-free sync), `is_authoring`, `Usage`, durations and `cases` (high risk: Flight
      1 interfaces and the recorder path)
- [x] `code-freshness` - per-function code-record status against the change's base, the
      warning and the rebuild rule
- [x] `descriptions-and-search` - descriptions, the shared vector cache, `search`,
      `search-check` with the baseline, docs

---

## Post-Flight

### Completion Checklist
- [x] All legs completed
- [ ] Code merged
- [x] Tests passing
- [x] Documentation updated

### Verification
- The unit tier passes (`make test-unit`).
- The standard gate runs on the flight's change. It selects FULL, because the isolation default
  touches `tests/conftest.py`, a harness file. The flight log records the selection line.
- `python -m scripts.test_history catalog` on the real tree reports 3,285 functions and 5,468
  items (or the leg-time counts), the status counts, and no freshness warning.
- The scratch-worktree cases each carry history: `report` shows the failure under the new id,
  and a pass under the new id closes it.
- `python -m scripts.test_history search "<text>"` runs with networking disabled (`unshare -rn`)
  and returns ranked tests.
- `search-check` prints both case sets; the numbers are in the flight log.
