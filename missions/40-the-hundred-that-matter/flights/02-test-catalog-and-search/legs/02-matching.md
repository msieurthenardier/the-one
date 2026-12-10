# Leg: matching

**Status**: completed
**Flight**: [The test catalog and search](../flight.md)

## Objective
Teach the catalog sync to recognise a test that was moved, renamed or lightly edited: match
the functions that disappeared (and the tombstones) against the ones that appeared, keep
unmatched disappearances as tombstones for 14 days, bootstrap a first catalog from the
merge-base, and mint durable function-level `alias` records into the history store.

## Context
- Flight DDs: DD4 (identity and matching), DD5's alias record and its write path (the
  consumers that *read* aliases are Leg 3), DD3's bootstrap, DD1's `HISTORY=0` in-memory rule.
- **Leg 1 landed** (flight log "Leg Progress"): `scripts/test_history/catalog.py::sync` (434
  lines), `bodies.py` (`body_sha`, `minhash_of`, `estimate`, `SCHEME_VERSION = 1`),
  `catalog_cli.py`. Its header already carries `tombstones: []` and `head`; the version guard
  already drops tombstones. Real tree: 3,291 records, 3,285 collected; one `body_sha` group of 2
  (`test_flow_studio_navigation.py::test_studio_knowledge_section_persists_on_refresh` and
  `::test_studio_mcp_sources_section_persists_on_refresh`).
- Where sync stands today: after the parse loop, `records` holds the new AST set (files that
  failed to parse or were skipped by the budget keep their old records); `cat.records` is the
  previous set. Matching slots in between the parse loop and the collect, so it needs only the
  AST and works the same in collect-free mode (the recorder's sync in Leg 3).
- Every existing reader of the store filters on `kind` (`episodes.py:47`, `report.py:200,249`,
  `record.py:234`, `squawks.py:65`, `store.first_resolutions`, `store.unresolved`), so a new
  kind is invisible to them.

## Inputs
- Leg 1's catalog, sync and fingerprints (uncommitted on the flight branch).
- `scripts/test_map/diff.py::main_ref(repo)`, `common.cat_files`, `store.append`.

## Outputs
- `scripts/test_history/store.py`: the `alias` kind.
- New `scripts/test_history/matching.py`: the matcher (`bodies.py` holds the threshold).
- `scripts/test_history/catalog.py`: tombstones, the branch-switch rule, the bootstrap, minting.
- `scripts/test_history/catalog_cli.py`: `summary` shows minted aliases and tombstones.
- Tests: `tests/test_test_history_bodies.py` (or `tests/test_test_history_matching.py`) and
  `tests/test_test_history_catalog.py` extended; `tests/test_test_history_store.py` for the kind.

## Acceptance Criteria
(Evidence for every box: the flight log's Leg 2 entry, `tests/test_test_history_matching.py`
(39 tests), the store tests, the six scratch proofs and the false-match count.)

- [x] **The `alias` kind** (DD5): `store.FIELDS["alias"]` = `{kind, id, ts, gone, old, new, how,
  similarity, worktree, branch, commit}`. `validate` refuses an alias whose `how` is not
  `same-body` or `similar`, or whose `old == new`. `old` and `new` are function ids (no `[`).
  Existing store tests stay green; any test that pins the set of kinds is updated.
- [x] **What is matched** (DD4): in a sync, *disappeared* = previous record ids absent from the
  new record set; *appeared* = new record ids absent from the previous set. Before matching,
  every id present in the new record set is removed from the disappeared set and from the
  tombstones (a reappearing id drops its tombstone), **and an id that was a tombstone is also
  removed from *appeared***: a restored test keeps its own history and is never the target of
  another candidate's alias (a test with two tombstones, one restored and one with a similar
  body, mints nothing). The candidates on the old side are the
  disappeared records plus the surviving tombstones; on the new side, the appeared records.
  A function whose id survives is never matched, whatever its body.
- [x] **Matching** (DD4), as a pure function in a new `scripts/test_history/matching.py` over
  `(old candidates, new candidates, similar: bool)` returning `[(old, new, how, similarity)]`.
  A candidate's name is the id's last `::` part (tombstones carry no `name` field).
  1. identical `body_sha`, one to one: form every (old, new) pair with equal `body_sha`, sort the
     pairs by (same file first, highest `difflib.SequenceMatcher(None, old_name,
     new_name).ratio()`, lower old id, lower new id), and assign greedily down that list, each id
     used at most once;
  2. if `similar`: the rest by `bodies.estimate(minhash, minhash) >= SIMILARITY_THRESHOLD`
     (`0.80`, a named constant beside `SHINGLE`), greedily from the highest estimate; ties go to
     the same file, then the lower old id, then the lower new id; each id used at most once;
  3. everything else is unmatched. `how` is `same-body` for step 1 and `similar` for step 2;
     `similarity` is `1.0` for step 1 and the estimate (rounded to 3 places) for step 2.
  The result is deterministic for a given input, whatever the dict order.
- [x] **Branch switch** (DD4): when the previous header's `head` is missing, unreadable, or not
  an ancestor of the current HEAD (`git merge-base --is-ancestor`), `similar` is false: only
  identical bodies match, and only between the disappeared and appeared records. On such a sync
  **every existing tombstone is dropped and no new tombstone is created**: a function that exists
  only on the other branch must never wait in the tombstones for a later, similarity-allowed
  sync to pair it with an unrelated new test. An equal HEAD or a fast-forward allows similarity.
  A note says which applied. A test covers the sync *after* the switch: a new test similar to a
  function that existed only on the old branch mints nothing.
- [x] **Tombstones** (DD4): each unmatched disappeared record becomes a tombstone in the header:
  `{test, file, body_sha, minhash, items, gone}` (`gone` = the sync time, ISO). A tombstone that
  is matched is removed. Tombstones older than `TOMBSTONE_DAYS = 14` are dropped **before
  matching** (so an expired one can never match) and are not carried into the new header. A
  version-guard sync still drops them all (Leg 1).
- [x] **No duplicate aliases:** when a sync has matches, it reads the existing alias records once
  (`store.read_all(directory)`, kind `alias`) and skips a pair only when the **latest** alias
  (by `ts`) between the same two ids, in either direction, already runs `old -> new`. So a
  deleted catalog, a re-run bootstrap or a failed catalog save does not re-mint; an undone
  rename (`new -> old` after `old -> new`) **is** minted, and so is a redo after an undo, so the
  latest alias between two ids always points the current way. History recorded under the later
  name needs that to find its way back; DD5's `ts` order and identity-wins rule resolve the
  chain (Leg 3).
- [x] **Minting** (DD5): each match appends one alias record through `store.append(...,
  directory=<history dir>)` with a fresh `store.new_id()`, `ts` = now, `gone` = the tombstone's
  `gone` or now, `worktree`, `branch` and `commit` from `common.repo_state`. Aliases are written
  in the same sync, before the catalog file. With `THE_ONE_TEST_HISTORY=0` nothing is appended:
  the matches are returned on `SyncResult.aliases` (a list of the same dicts) for the same read
  to use (Leg 3). `SyncResult.aliases` is filled in every mode. The header records the last
  minting sync's pairs as `minted` (`[{old, new, how, similarity}]`, replaced only by a sync
  that mints, so `summary` can show them).
- [x] **Bootstrap** (DD3): a collecting sync with no catalog first builds a previous catalog
  from the base `git merge-base HEAD <diff.main_ref(repo)>` (HEAD when there is no main ref or
  no merge-base): the `tests/browser/test_*.py` files at the base (listed and read the way
  `_version_guard` does, `git ls-tree` then one `common.cat_files` call; factor the shared
  tree-to-records code into one helper used by both), parsed for the AST only (no collect); a
  base blob equal to the working tree's blob reuses the working-tree parse instead of parsing
  twice. A path enters the bootstrap's `inputs` and `skeletons` **only if its base blob parsed**
  (else its working-tree file would look unchanged and never be parsed). That catalog is built
  after the version-guard step, with a full header (`schema`, `scheme`, `python`, `head` = the
  base, `inputs` and `skeletons` from the base blobs, `tombstones: []`), empty items and
  `collect_pending: true`; the sync then refreshes lanes (a test shows lanes are set after a
  bootstrap). The normal sync then runs against it, so renames committed on the
  branch since it forked, and renames in the working tree, are matched like any other. On
  `main` with a clean tree the bootstrap matches nothing. A collect-free sync still never
  bootstraps (Leg 1). A base that cannot be read falls back to Leg 1's plain first sync, with a
  note.
- [x] **`summary`** adds: the aliases minted in the last minting sync (count, then up to 20
  `old -> new  how  similarity` lines) and the tombstones held (count).
- [x] **Scratch proofs** (flight Technical Approach, Leg 2): in a `git clone --local` of this
  repo under `$HOME/the-one-f2-l2-clone` (which has `main`, so `main_ref` resolves; create a
  branch there for the edits). The CLI always syncs the repo that holds its code
  (`store.REPO`), and the clone holds only committed code (no Leg 1 or 2 modules), so the proofs
  are driven by a small script in the session scratchpad that imports this working tree's
  package and calls `catalog.sync(Path(<clone>), Path($H))` directly, then prints
  `SyncResult.aliases`, the notes and the alias records from `store.read_all(Path($H))`. `$H` is
  one fresh scratch history directory per proof, passed explicitly (never the real store).
  Each collecting sync costs about 3 s of collect in the clone. Each case mints exactly the
  expected aliases:
  1. a rename (same file, body unchanged) → one `same-body` alias;
  2. a move to another file → one `same-body` alias;
  3. a rename plus one changed literal in a mid-length test (60-200 tokens by
     `bodies.tokens_of`, holding a string literal; name it in the log) → one `similar` alias,
     with its estimate;
  4. a split move: delete a test, sync, add it to another file, sync → one alias from the
     tombstone, with `gone` earlier than `ts`;
  5. a branch switch and back: sync on `main`; on a new branch rename `X` to `Y` (body
     unchanged), commit, sync → `X -> Y` (`same-body`, fast-forward). `git checkout main`, sync
     (a switch) → `Y -> X` (`same-body`, the undo). Checkout the branch again, sync (a switch)
     → `X -> Y` again (the latest alias between them ran the other way). Then add an unrelated
     new test similar (≥ 0.80) to a function that exists only on `main`, and sync → nothing.
     Across the whole case: no `similar` alias, no tombstones held after either switch sync,
     and the record set equals each branch's own;
  6. the bootstrap: in a fresh history directory on a branch that commits a rename on top of
     the clone's `main`, the first sync mints that rename's alias, with `gone` and `ts` both the
     sync time.
  The clone is removed afterwards; the real store is never written. The flight log records each
  case's minted aliases.
- [x] **Real-suite false matches**: one count, over the real catalog's 3,291 records (built by a
  scratchpad script into a scratch history dir; the AST fields are all it needs), of
  distinct-function pairs with `estimate >= 0.80` (planning measured 7 pairs by MinHash, 1
  cross-file, so about 14 functions), recorded in the flight log. More than 1% of functions
  (about 33) in such pairs is a divert condition to report, not to fix here.
- [x] **Unreadable is not removed:** an input that exists but cannot be read this sync (an
  `OSError` in `_hash_inputs`, e.g. mid atomic replace) keeps its previous `inputs` entry, and a
  test file also keeps its records; only a file that no longer exists is treated as removed.
  This covers the non-test inputs too: today `for p in other: new_inputs[p] = inputs[p]` raises
  `KeyError` for an unreadable conftest, helper, `pyproject.toml` or `run-tests.sh`, breaking the
  never-raises contract (Leg 1 gaps this leg depends on). Tests cover both kinds.
- [x] Every module under 800 lines; `ruff check` and `ruff format --check` clean; `make
  test-unit` passes; a no-change sync on the real tree is still under 1 s and writes nothing.

## Verification Steps
- `.venv/bin/python -m pytest tests/test_test_history_store.py tests/test_test_history_bodies.py tests/test_test_history_catalog.py -x --timeout 120 -q` (plus `tests/test_test_history_matching.py` if created).
- The six scratch proofs above, scripted by hand in the clone (edits with the Edit tool on the
  clone's files are allowed; it is a scratch copy), each followed by
  `THE_ONE_TEST_HISTORY_DIR=$H .venv/bin/python -m scripts.test_history catalog summary`
  run from the clone, and a read of the alias records.
- The false-match count: a one-off script in the scratchpad over a real-tree catalog built into
  a scratch history dir.
- `make test-unit`, then a timed no-change sync on the real tree (scratch history dir).

## Implementation Guidance

1. **Store kind.** Add `ALIAS_FIELDS` and `"alias"` to `FIELDS`, `HOWS = frozenset({"same-body",
   "similar"})`, and the `validate` checks. Grep `tests/` for pins of `FIELDS`' keys.
2. **The matcher** in new `matching.py`, a pure function with no I/O, taking lightweight
   candidates (`id`, `file`, `body_sha`, `minhash`); the name for the ratio is the id's last
   `::` part. Keep `SIMILARITY_THRESHOLD` beside `SHINGLE` in `bodies.py` (DD4: named constants
   in one place).
3. **`catalog.sync`.** After the parse loop and before the collect:
   - compute disappeared / appeared from `cat.records` and `records`;
   - drop tombstones older than 14 days, then drop surviving ids from disappeared and from the
     tombstones;
   - decide `similar` with the ancestry check against `cat.header["head"]` (after a version
     guard that is still the old catalog's `head`); on a switch, drop all tombstones;
   - match; skip pairs already in the store; mint (append) or collect in memory; turn unmatched
     disappeared into tombstones unless this is a switch sync;
   - put `tombstones` and, when anything was minted, `minted` into the new header (today the
     header literal hard-codes `tombstones: []`).
   A matched new record keeps its own items and fields; nothing is copied from the old record
   except via the alias (Leg 3 reads history through aliases). Do not mint when the old and new
   ids are equal.
4. **The no-change fast path** (`inputs == prev_inputs ...`) returns before matching; that is
   correct (no ids changed). A HEAD change with identical inputs mints nothing.
5. **Bootstrap.** A helper `_bootstrap(repo, notes, tests, data) -> Catalog | None` called when
   `cat is None and collect`. Use `scripts.test_map.diff.main_ref` (read-only import) and
   `common.git(repo, "merge-base", "HEAD", ref)`.
6. **Append failures** (`OSError` from `store.append`): note it, keep going; the catalog is
   still written. The matches stay on `SyncResult.aliases`.
7. **Tests** (synthetic repos, fake collect): the kind's validation; each matcher rule and tie-
   break, including the two-functions-one-hash case and determinism under shuffled input; the
   universe filter (a restored id drops its tombstone and mints nothing; `old == new` never
   minted); branch-switch body-only (a non-ancestor previous head blocks a similar match but not
   a same-body one); the sync after a switch matches nothing against the other branch's
   functions; tombstone creation, match and 14-day expiry (an expired tombstone never matches;
   inject the clock or write an old `gone`); a split move across two syncs; a duplicate pair is
   not re-minted (delete the catalog and sync again); a reverse pair is minted, and a redo after
   an undo is minted again; a restored tombstone id is not an alias target; collect-free mode
   mints too; `HISTORY=0` appends nothing and returns the aliases; the bootstrap matches a
   committed rename on a branch, matches nothing on a clean main, skips a base blob that fails
   to parse (its working-tree file is still parsed) and sets lanes; a version-guard sync mints
   no wrong alias; an unreadable-but-present file keeps its records; an alias with
   `branch: null` (detached HEAD); `summary` shows minted aliases and tombstones.

## Edge Cases
- **Two tests swap names in one edit:** both ids survive, so nothing matches; each id keeps its
  own history (identity wins, DD5 limit).
- **One test split into two, or two merged into one:** one to one at most; the extra side is
  new or a tombstone.
- **A file that failed to parse or was skipped by the budget:** its old records are kept, so its
  tests are not "disappeared" this sync.
- **A whole file deleted and its tests spread over several files:** cross-file matching handles
  it; tie-breaks keep it deterministic.
- **Short tests** (under 60 tokens) mostly carry only with an identical body (DD4's measured
  table): expected, not a defect.
- **Detached HEAD** (`branch` is `None`): the alias records `branch: null`.
- **Concurrent syncs** of one worktree may mint the same pair twice (the store check is not a
  lock); aliases are read as a set (Leg 3), so that is harmless (DD3).
- **A move split by a parse failure or budget skip** (the source file keeps its old records this
  sync, the target is parsed): the new id appears with no counterpart, and when the source is
  parsed later its id becomes a tombstone that is only matched against ids appearing in that
  later sync. Stated limit: such a move is not followed. Test it so the behaviour is pinned.
- **The version guard's previous set** holds only ids present in both the old catalog and the
  `head` tree; anything else appears with no counterpart, so aliases can be missed, never wrongly
  minted.
- **`gone` of a bootstrap or late-found match** is the sync time, which can be later than the
  real rename. Documented for Leg 3, which must not bound history by `gone`.
- **`HISTORY=0`:** nothing persists, so a collecting sync bootstraps every time (one parse of
  the base plus the working tree, about 1-2 s); a collect-free sync with no catalog returns
  early with `aliases` empty.
- **Same-body for short tests** carries no minimum token count: DD4 chose body match, and the
  real tree has one shared-hash group. Accepted limit: on a switch sync, a short body shared by
  a function only on the old branch and an unrelated one only on the new branch still mints a
  same-body alias. Identity wins (DD5) keeps any live test's own history, so the cost is a
  spurious link for a retired id only.
- **Hand-off to Leg 3:** reverse pairs and redo-after-undo mean two ids can carry aliases in both
  directions; `canonical` must follow DD5's `ts` order with its cycle guard and identity-wins
  rule, so the latest alias between two ids decides.
- **A version-guard sync**'s disappeared set is limited to ids that were in the old catalog
  (the guard's previous set is built that way); its test asserts no alias outside that set.

## Files Affected
- `scripts/test_history/store.py` — the `alias` kind.
- New `scripts/test_history/matching.py` — the matcher; `bodies.py` — `SIMILARITY_THRESHOLD`.
- `scripts/test_history/catalog.py` — matching in sync, tombstones, bootstrap, minting.
- `scripts/test_history/catalog_cli.py` — `summary` additions.
- `tests/test_test_history_store.py`, `tests/test_test_history_catalog.py`,
  `tests/test_test_history_bodies.py` (or new `tests/test_test_history_matching.py`).

## Citation Audit
- `scripts/test_history/catalog.py::sync` — parse loop builds `records` from `cat.records`, the
  no-change fast path at `inputs == prev_inputs`, the header literal with `"tombstones": []`,
  `_version_guard` drops tombstones — verified (Leg 1 code, uncommitted).
- `scripts/test_history/bodies.py` — `SHINGLE`, `SCHEME_VERSION`, `estimate(a, b)`,
  `minhash_of`, `body_sha` — verified.
- `scripts/test_history/store.py::FIELDS`, `validate`, `append(record, *, directory, name)`,
  `new_id`, `read_all` — verified.
- Every store reader filters by `kind` (`episodes.py:47`, `report.py:200`, `report.py:249`,
  `record.py:234`, `squawks.py:65`, `store.first_resolutions`, `store.unresolved`) — verified.
- `scripts/test_map/diff.py::main_ref(repo) -> "main" | "origin/main" | None` — verified.
- `scripts/test_history/common.py::cat_files`, `repo_state`, `git` — verified (Leg 1).
- `tests/test_test_history_store.py:44` asserts record kinds in a written order and `:79` tests
  unknown-kind rejection — verified; neither pins the full set of kinds.
