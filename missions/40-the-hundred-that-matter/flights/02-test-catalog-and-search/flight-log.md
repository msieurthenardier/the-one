# Flight Log: The test catalog and search

**Flight**: [The test catalog and search](flight.md)

## Summary
Planning (2026-12-09), on branch `flight/02-test-catalog-and-search` from main `2383852d`.

### Flight Director Notes
- **Reconnaissance (Explore agent, read-only, HEAD `2383852d`):**
  - **Per-test store:** `.git/the-one-test-map/per-test.json.gz` at `3daba587`, 10 commits
    behind, with no app code changed since. It covers 2,532 items and 2,125 of 3,285
    functions; 238 are shared-server tests.
  - **The map:** `map.json.gz` at `8203c985`. The selector reads only the map.
  - **Renames:** no rename detection exists anywhere (`--no-renames` throughout). An AST body
    hash finds 3 duplicate groups (6 functions).
  - **Collect:** both engines, 3.5 s, 5,468 items, 3,285 functions, 252 files.
  - **Embedding:** `LocalStaticBackend` loads in 0.31 s and embeds 4,000 strings in 0.09 s,
    with no app imports.
  - **Description signals per function:**
    - docstring 29%;
    - test ids 50%;
    - `_nav` routes 31%;
    - `/api/` paths 12%;
    - none of the four 953 of 3,291.
  - **Ranking-check material:** history `cases` is 10 targets under one fixing commit
    (`0163769d`); Mission 39's backtest has 9 recorded or derived file-level cases.
- **Operator input (planning):**
  - Search quality is not a concern now; it improves over time.
  - Renames: body match, then 80%.
  - Code record: mark staleness, plus a rebuild rule.
  - Sync: lazily, on every read.
  - No HAT.
- **FD calls:**
  - Placement inside `scripts/test_history/` (in the size harness, off the FULL list).
  - A per-worktree catalog, because the history store is shared across worktrees but the test
    code is not.
  - Shared vectors keyed by description hash.
  - Aliases as a durable history-store kind, applied only when the old id is gone.
- **Design review cycle 1 (Architect, Opus): approve with changes**, 2 high and 9 medium.
  - **The two high findings:**
    - freshness was measured against the working tree, so the change under test would mark its
      own tests stale;
    - matching ran within one sync only, so split moves and pre-catalog renames would lose
      history.
  - All findings were incorporated (see flight.md "Design Review"), and Leg 1 was split into
    `catalog` and `aliases`.
  - **Operator, after the measured threshold numbers:** keep 5-token shingles at 80%. Short
    tests then effectively need an identical body.
  - Alias scoping changed from "only when the old id is gone" to "records older than the
    alias, when its target reaches the current universe".
- **Design review cycle 2 (Architect, Opus): approve with changes**, 2 high and 5 medium.
  - **The two high findings:**
    - MinHash at 64 seeded hashes per shingle cost 17.2 s per suite pass, now 0.34 s with
      universal-hash permutations;
    - `canonical` could move a live test's history (move then restore, branch switching in
      this checkout, self-aliases); now identity wins and ids in the universe are never matched.
  - Every fix is incorporated (flight.md "Design Review"), and the legs are now five.
  - Two cycles is the maximum, so the spec goes to the operator for approval with no third
    review.
- **Operator approved the spec (2026-12-09).** Status set to `ready`; the planning artifacts
  are committed on `flight/02-test-catalog-and-search`. Execution waits for the operator.
- **Execution started (2026-12-09, operator: "fly!").** Flight set to `in-flight`. Crew file
  `.flightops/agent-crews/leg-execution.md` loaded and valid. Developer Sonnet; Reviewer Haiku
  (no security-sensitive surface: test tooling only).
- **Gate plan.** Every leg touches or follows `tests/conftest.py`, a harness file, so each
  standard gate selects FULL. Legs close on `make test-unit`, their own tests and (Leg 1) one
  browser lane to show the conftest change is harmless; the standard gate runs once on the whole
  flight before the review and commit, and on every fix pass, per the crew file.
- **Leg 1 `catalog` designed.** Re-verified at design: 3,291 AST functions, 3,285 collected,
  5,468 items, the 6 extra are the pixel functions; collect with an errored file still lists the
  rest and prints `ERROR <path>`. Leg-level refinement of DD3: collect is needed when a changed
  file's *skeleton* changes (test bodies blanked; decorators, signatures, constants and helpers
  kept), a superset of "names or decorator dumps" that also catches module-level parametrize
  data. Dead-worktree pruning runs on catalog writes, using a `<key>.worktree` sidecar so other
  catalogs need not be decompressed.
  - **Risk tier: high.** The catalog is a cache (freshness behaviour) and the leg edits
    `tests/conftest.py`, the harness every test imports. Design review by a Developer.
  - **Leg 1 design review cycle 1 (Developer, Sonnet): approve with changes**, 3 high, 3
    medium, 3 low. All incorporated:
    - [high] no stored previous skeleton → a `skeletons` header map;
    - [high] the version guard could leave dirty files unread → `inputs` and `skeletons` reset
      to the `head` blobs after re-fingerprinting;
    - [high] `lanes.file_lanes` raises without `run-tests.sh`, and new files need lanes →
      guarded (`lane: null` plus a note), refreshed when the file set changes;
    - [medium] parametrize data from app code is unhashed → stated limit, `tests/_*.py` hashed,
      `sync --collect` force;
    - [medium] edits during a collect → re-hash after collect;
    - [medium] pinned literals vary by Python minor → pinned on 3.12, skipped elsewhere;
    - [low] class-level marks stated as a limit; `show`'s universe named; collect and lanes
      seams named; items with no engine add nothing.
    The two high fixes change the header shape, so a second review pass follows.
  - **Leg 1 design review cycle 2 (Developer, Sonnet): approve with changes**, 1 medium, 3 low,
    all incorporated: a collect `ERROR` file keeps both its hash and skeleton unadvanced and sets
    `collect_pending`; a version-guard file absent at `head` drops its records; a budget skip
    keeps skeletons unadvanced too. Collect-free mode advances parsed files with
    `collect_pending` set, stated against DD3's wording (the pending flag carries DD3's
    guarantee; Leg 2's matching needs the new names). Small fixes only, so no third cycle; leg
    set to `ready`.
- **Leg 1 landed (`[LAND:leg]`).** FD check: working tree as reported, the real store holds
  only Flight 1's three files (no catalog written there), the `$HOME` clone is gone, new
  modules 259/434/66 lines. Checkpoint met (cold 8.0 s, no-change 0.08 s, body-only 0.24 s).
- **Leg 2 `matching` designed.** Matching sits between sync's parse loop and its collect, so it
  needs only the AST and works in collect-free mode. Leg-level calls: the matcher is a pure
  function; tie-breaks extended to "then the lower new id" for full determinism; `minted` header
  field for `summary`; a bootstrap base blob equal to the working tree reuses its parse.
  - **Risk tier: high.** It adds a record kind to the append-only history store, and wrong
    aliases are durable (nothing rewrites them). Design review by a Developer.
  - **Leg 2 design review cycle 1 (Developer, Sonnet): approve with changes**, 2 high, 5
    medium, 3 low. Incorporated:
    - [high] tombstones outlived a branch switch and could later pair, by similarity, with an
      unrelated new test → a switch sync drops every tombstone and creates none; a test covers
      the sync after the switch;
    - [high] the scratch proofs could not run (the clone has no uncommitted code; the CLI syncs
      `store.REPO`) → driven by a scratchpad script calling `catalog.sync(<clone>, $H)`;
    - [medium] bootstrap inputs only for parsed blobs, a shared tree-to-records helper, full
      header, lanes; duplicate pairs skipped against the store; tombstone expiry before matching,
      names from ids, the same-body assignment made exact; an unreadable-but-present file is not
      "removed"; split-by-parse-failure moves and the guard's previous set stated as limits;
    - [low] `gone` timing, `HISTORY=0` cost, proof 3's test choice, the false-match arithmetic.
    - **Not taken:** skipping a *reverse* pair. Undoing a rename (X→Y, then Y→X) needs the
      Y→X alias, or failures recorded under Y lose their way back to X; DD5's `ts` order and
      identity-wins resolve the chain. A minimum token count for same-body matches: DD4 chose
      body match, and the switch rule removes the cross-branch risk.
  - **Leg 2 design review cycle 2 (Developer, Sonnet, last cycle): approve with changes**, 2
    medium, 3 low; the driver confirmed runnable (`sync` and its collect use `repo` throughout).
    Incorporated: a restored tombstone id leaves *appeared* too (it could otherwise be the target
    of another candidate's alias); an unreadable non-test input keeps its previous hash
    (`KeyError` today); proof 5 lists its exact expected aliases; the short-body cross-branch
    case restated as an accepted limit (the cycle-1 reason above overstated the switch rule);
    the duplicate skip compares against the *latest* alias between two ids, so a redo after an
    undo is minted and the latest alias always points the current way (hand-off to Leg 3).
    Small fixes; leg set to `ready`.
- **Leg 2 landed (`[LAND:leg]`).** FD check: the real store still holds only Flight 1's three
  files; the clone is gone. All six scratch proofs minted exactly the expected aliases;
  real-suite false matches 11 pairs, 19 functions (0.58%, under 1%). The glue went into a new
  `renames.py` (accepted: keeps `catalog.py` at 502 lines and `matching.py` pure).
- **Leg 3 `history-follows` designed** (drafted while Leg 2 flew, citations re-checked after it
  landed). Leg-level calls: no universe means canonical is the identity (a missing catalog never
  moves history); `report` and `cases` take their universe from a catalog sync instead of a
  second collect; the real-store no-change proof compares this leg's `report.build` and
  `cases.build` against Flight 1's code exported from `2383852d`, on a copy of the real store.
  - **Risk tier: high** (flight-designated): Flight 1's interfaces and the recorder's path.
    Design review by a Developer.
  - **Leg 3 design review cycle 1 (Developer, Sonnet): approve with changes**, 7 medium, 4 low.
    All incorporated:
    - `resolve_passes` matches `canonical_node(O) == canonical_node(P)`, so a pass under the old
      id (a mid-run rename) still closes its own failure;
    - **FD call, a leg-level refinement of DD5:** `ts` orders the choice among aliases but no
      longer constrains hops. `ts` is a mint time in whichever worktree synced, not the rename
      order, so the monotone rule could strand a chain minted out of order across worktrees.
      Identity wins and latest-first still settle undo and redo; cycles end per path;
    - `predecessors` is breadth-first over branching; `is_authoring` takes each predecessor in
      its own file; aliases deduplicated by `id`; an index built once per read;
    - `cases` keeps the historical id through a read-only `orig_node` on copies;
    - `run_report` keeps today's no-universe behaviour when the sync's collect failed; the
      forced `universe_note` test edit named; a universe-equality check on the real repo;
    - the real-store proof runs each side as its own process with its own `PYTHONPATH`; the
      clone proof injects `usage` and uses a collecting sync before `report`;
    - the recorder appends failures and the run record before syncing, so a hung sync can cost
      only resolutions; `catalog` imported inside functions; `show` passes aliases; the
      episode-merge and reverse-view behaviours stated.
  - **Leg 3 design review cycle 2 (Developer, Sonnet, last cycle): approve with changes**, 2
    medium, 3 low; the append order pins nothing in Flight 1's tests. Incorporated: distinct
    pending failures so a run passing both ids resolves each once, with a deterministic
    `passed_as`; a cost bound on `canonical` (a reverse pass from the universe limits the walk
    to ids that can reach it); `predecessors` excludes the input and live ids; the item versus
    function universes named; `show`'s index named; the catalog import skipped when no catalog
    file exists (the hook tests pay nothing). Small fixes; leg set to `ready`.
- **Leg 3 landed (`[LAND:leg]`).** FD check: the real store unchanged, the clone gone. The
  real-store report and cases outputs are byte-identical to Flight 1's (the divert criterion
  holds); the catalog universe equals the collect exactly; hook tests 7.82 s → 7.88 s. Accepted
  deviations: `MAX_STEPS` cap on one `canonical` walk (falls back to identity), `current` only
  when it differs (keeps the equality), `common.catalog_file` so the recorder checks for a
  catalog without importing numpy.
- **Leg 4 `code-freshness` designed** (drafted while Leg 3 flew; citations re-checked after it
  landed). Re-verified: the per-test store is 10 commits behind main, app code unchanged since
  (only `the_one/agents.md`), one test body changed, so 1 stale expected. Leg-level calls:
  freshness computed by readers after sync (never by the recorder), cached in the catalog under
  a key of store commit, store file, base, record ids and alias ids; only changed test files
  parsed; flat-range membership by `bisect` (records hold ~13,000 ids). The rebuild rule goes
  beside agents.md's "Test map upkeep" bullet.
  - **Risk tier: high** (cache and freshness behaviour, by definition). Design review by a
    Developer.
  - **Leg 4 design review cycle 1 (Developer, Sonnet): approve with changes**, 2 high, 5
    medium, 6 low; it confirmed the expected real-tree result (1 stale, 0 for code, 2,125
    recorded functions) by parsing both commits. All incorporated: `py_base` is a list
    (`dict(zip(...))`); `sync` drops `code` and `freshness`, so a missing block means recompute
    and every record is rewritten; `annotate` re-loads before saving and skips the save if a
    concurrent sync changed the record set; `FRESHNESS_VERSION` and in-memory aliases in the
    key; recompute-per-commit on `main` stated; several store ids per function; test files only,
    parse errors caught both sides; the diff split and pathspec; added files `.py`/`.js` only;
    the `bisect` rule written out; expected counts (about 1,166 `missing`); the `the_one/`
    clean-at-record assumption; a "store newer than the base" message; `harness_changed` in the
    header. The Python insertion rule keeps DD6's conservative wording, pinned by a boundary
    test.
    - **No second cycle:** every change is a correction the reviewer specified or a statement
      of existing behaviour; no new design surface. Leg set to `ready`.
- **Leg 4 landed (`[LAND:leg]`).** FD check: the real store unchanged. Real tree: fresh 2,061,
  shared 63, stale 1 (the expected one), missing 1,166, unknown 0, no warning; no-change
  `catalog summary` 0.26 s. Checkpoint met.
- **Leg 5 `descriptions-and-search` designed** (drafted while Leg 4 flew; citations re-checked
  after it landed). Leg-level calls: search scores rows with `report.build(...,
  use_git_history=False)` (score needs no `git log`); vectors re-normalised after the float16
  round trip; descriptions rebuilt on a lane change by re-parsing (rare); docs written last, from
  the flight log's numbers.
  - **Risk tier: high** by the cache rule (`vectors.npz` is a shared cache across worktrees),
    though the rest is additive. Design review by a Developer.
  - **Leg 5 design review cycle 1 (Developer, Sonnet): approve with changes**, 2 high, 3
    medium, 3 low; it confirmed `unshare -rn` works here and the model loads offline (0.28 s).
    Incorporated:
    - [high] catalogs written by Legs 1-4 would never gain descriptions → a
      `DESCRIPTION_VERSION` in the header; a mismatch re-describes every record from one
      working-tree parse, without the version guard (which would drop tombstones);
    - [high] the lane inside the stored text forced re-parses on every lane refresh → **FD
      call:** the lane is appended at embed time as the last part (a field-order change, within
      the flight's acceptable variations), and `description_sha` hashes the embedded text, so a
      lane change only re-hashes and re-embeds;
    - [medium] extractors matched to the real idioms (`_nav.goto` attribute calls, f-string
      literal parts, `get_by_test_id` on any receiver, `data-testid` selector constants,
      `pytest.param` ids; the "ends in testid" rule dropped); `search-check` metrics defined
      (ties, sets, misses in the denominator, N and median rank per set, the title-prefix strip
      frozen); the vector cache in its own module with a pid temp file, prune including the
      in-memory catalog, a fingerprint from `model_id`, `weights_bytes` and `config.json`, and
      float16 round-tripping before scoring;
    - [low] a warm `search` under 3 s, recorded; the cold first search and caches-under-`.git`
      in the docs.
    The two high fixes change the design, so a second pass follows.
  - **Leg 5 design review cycle 2 (Developer, Sonnet): approve with changes**, 1 high, 3
    medium, 3 low; both FD-level fixes judged sound, and the extractor rules confirmed against
    real files (488 `_nav.goto`, 351 `goto_settled`, 147 `open_destination`). Incorporated:
    - [high] the version check now sits inside the no-change early return (`and not
      stale_desc`), or an old catalog with unchanged inputs would never upgrade; every written
      header stamps the version, and a second sync is pinned to take the fast path;
    - [medium] the upgrade patches records in place (never `_record`, which drops `code`), skips
      files the step just parsed or left unadvanced, and reuses the read data; one
      `embed_text` helper defines the sha for every record, including one with no description;
      the version is stamped even when some files could not be described (stated, deliberate);
    - [low] "parses nothing" wording; `vectors.py` tests in Outputs; no `catalog_cli` change;
      `_refresh_lanes` compares before assigning; docstring excluded from the literal scans.
    - **No third cycle** (the limit is two): every fix is a placement or definition the reviewer
      specified against the code, not new design. Leg set to `ready`.
- **Leg 5 landed (`[LAND:leg]`); all five legs landed.** FD check: the real store unchanged (no
  catalog, no `vectors.npz`); no test process left on the host. Accepted deviations: labelled
  literal parts in the description, `/api/` paths by regex, the real-model test in its own module
  (one line in `conftest.py::_EMBEDDING_REAL_LOAD_MODULES`), the cold first `search` 11.6 s
  (bootstrap and collect included; documented as not a hang). Search-check baseline recorded by
  the Developer under Leg 5 (history N=1, backtest N=9: mean file recall 37/67/89% at 10/25/100).
- **Flight gate:** `THE_ONE_TEST_NETNS=1 make gate` on the whole flight, before the Reviewer:
  **passed** (exit 0). Unit tier 13,638 passed, 16 skipped (172.6 s); the selector chose the
  full browser set (Chromium, 26 lanes, `--parallel 3`, total wall 1,778 s), every lane rc=0;
  the recorder logged 0 failures. Skip count 16 against CLAUDE.md's "15 under
  `THE_ONE_TEST_NETNS=1`": the new one is Leg 2's
  `test_an_unreadable_test_file_and_helper_keep_their_state`, skipped when `geteuid() == 0`
  (root in the `unshare -rn` namespace, like the existing permission skips). Not a regression;
  the CLAUDE.md count goes to the Reviewer to confirm and fix.
- **Flight-end Reviewer: Haiku** (no security-sensitive surface: test tooling under
  `scripts/test_history/`, tests and docs only).
  - **Review cycle 1: no blocking issues**, 4 non-blocking: the CLAUDE.md namespace skip count
    (15 → 16), a redundant `except` in `vectors.load`, per-query re-sorting in `search.check`
    (accepted: cheap at this size), and recording the count fix. It ran the 348 test-history
    tests, the module-size test and ruff, and matched the docs' constants and commands to the
    code. **FD call:** fix the two straightforward items in one Developer fix pass, which runs
    the standard gate per the crew rule; no second review unless the fix pass changes more than
    those two items.
  - **Fix pass done:** the count is 16 in CLAUDE.md and in agents.md's "Unit skip counts" (the
    same fact, kept consistent; not a new item), one `except` in `vectors.load`. Gate passed:
    FULL selection (`scripts/test_history/__main__.py` unmapped), unit 13,638 passed, 16
    skipped; 26 Chromium lanes rc=0 in 1,912 s (`connectors` 221 s against its 210 s budget,
    passed; one reading on a host with other sessions, not a re-budget signal). No second
    review: the fix changed nothing beyond the two items.
- **Flight landed.** All five legs `completed`; flight `landed`; Flight 2 ticked in the
  mission. Committed as one flight commit; draft PR opened. Next: the flight debrief, on this
  branch before merging.
- **Flight debrief** (requested by ATC, on this branch for PR #427): Developer and Architect
  interviews (Sonnet); test metrics reused from the fix-pass gate (Chromium, loaded: reference
  only); no human interview (the log is complete and ATC holds the operator's authority). Two
  Developer claims corrected against the code (`report` no longer collects; the skip count was
  already explained and fixed). Squawks 0490-0492 logged (FD call: debrief bookkeeping).
  Flight marked `completed`.

---

## Leg Progress

### Leg 1: catalog
**Status**: landed

#### Changes Made
- New `scripts/test_history/bodies.py` (fingerprints, extraction, skeletons; MinHash by numpy
  universal hashing, 64 literal permutations), `catalog.py` (catalog, sync) and `catalog_cli.py`
  (`catalog sync|summary|show`); `common.cat_files` and `common.blob_sha`;
  `report.collect_items` (`collect_universe` wraps it, unchanged behaviour); the `catalog`
  subcommand; the per-worker `THE_ONE_TEST_HISTORY_DIR` default in `tests/conftest.py`.
- New tests: `tests/test_test_history_bodies.py` (13) and `tests/test_test_history_catalog.py`
  (40). Falsified: the no-change early exit and the edit-during-collect re-hash (each fails its
  test with the fix removed); the other tests were not individually falsified.

#### Checkpoint timings (real tree, scratch history dir)
- Cold sync: 8.0 s (12.5 s once in a fresh `git clone --local`, cold file cache).
- No change: 0.08 s, 0 files parsed, file mtime unchanged.
- Body-only edit in a scratch clone: 0.24 s, 1 file parsed, collect skipped.
- Real catalog: 3,291 records, 3,285 collected, 5,468 items, 6 uncollected (the pixel
  functions), 253 test files (the leg said 252; the tree has 253).
- `body_sha` sharing: 2 functions in 1 group (0.06% of 3,291), the two `test_studio_navigation`
  `..._persists_on_refresh` tests. Under the 1% divert line.

#### Verification
- `make test-unit`: 13,442 passed, 12 skipped. Settings browser lane: 126 passed.
- `ruff check` and `ruff format --check` clean; `catalog.py` is 434 lines.
- The scratch clone under `$HOME` was removed; the real history store was not touched.

### Leg 2: matching
**Status**: landed

#### Changes Made
- `store.py`: the `alias` kind (`ALIAS_FIELDS`, `HOWS`, validation: `how`, `old != new`, no `[`).
- New `matching.py` (70 lines; the pure matcher) and `renames.py` (138 lines; disappeared and
  appeared sets, the tombstones, the switch rule, expiry, the duplicate check against the latest
  alias per pair, minting). `bodies.SIMILARITY_THRESHOLD = 0.80`.
- `catalog.py` (502 lines): `_read_tree` (shared by the version guard and the bootstrap),
  `_bootstrap`, matching between the parse loop and the collect, `tombstones` and `minted` in the
  header, `SyncResult.aliases`, and the unreadable-input fix (`present` vs `inputs`: an existing
  but unreadable input keeps its previous entry and records, tests and non-test inputs alike).
- `catalog_cli.py`: `summary` shows the last minting sync's aliases (up to 20) and the tombstone
  count.
- Tests: `tests/test_test_history_matching.py` (39) and 6 more in `test_test_history_store.py`.

#### Falsification (fix removed by editing, test run, fix put back by editing)
- Switch rule (tombstones kept and created on a switch): yes, 2 tests failed.
- Restored-tombstone exclusion from *appeared*: yes, 1 test failed.
- Latest-direction duplicate skip: yes (checked as "any prior alias skips": the undo/redo test
  failed; with no skip at all, the lost-catalog test failed).

#### Scratch proofs (`git clone --local` under `$HOME`, driver in the scratchpad, one scratch
history directory each; test `test_chats_helper_send_first`, 93 tokens, a string literal)
1. rename: one `same-body` alias, `1.0`.
2. move to another file: one `same-body` alias.
3. rename plus one changed literal ("hello" to "hello again" in one assertion): one `similar`
   alias, estimate 0.922.
4. split move (delete, sync; add to another file, sync): one `same-body` alias from the
   tombstone, `gone` 01:51:26 earlier than `ts` 01:51:32; the first sync held 1 tombstone.
5. branch switch and back: `X -> Y` same-body (fast-forward), `Y -> X` same-body (switch,
   the undo), `X -> Y` same-body again (switch); then an unrelated new test with estimate 0.906
   to the main-only `X` minted nothing; no `similar` alias, no tombstones after either switch
   sync, record sets 3,291 on each branch (3,292 with the new test).
6. bootstrap (fresh history dir, branch with a committed rename on main): the first sync minted
   the one rename alias with `gone` == `ts`; 254 files parsed (253 base plus 1 changed).
- The clone was removed.

#### Real suite
- False matches: 11 distinct-function pairs with estimate >= 0.80 over 3,291 records (1
  cross-file; the planning measure said 7), 19 functions in pairs (0.58%, under the 1% divert
  line). One pair is the identical-body group of 2 from Leg 1; the rest are dirty-confirm,
  provider-editor and openrouter-picker tests that share a setup.
- Real tree, scratch history dir: cold sync (bootstrap from `2383852d`, collect) 7.6 s; a
  no-change sync 0.05-0.06 s, 0 files parsed, the catalog file not rewritten, 0 aliases.
- The real history store still holds only `backfill.jsonl`, `durations.json`, `failures.jsonl`
  (no alias records, no catalog).

#### Verification
- `make test-unit`: 13,488 passed, 12 skipped (171 s). No browser lane run (not needed).
- `ruff check` and `ruff format --check` clean. Modules: `catalog.py` 502, `renames.py` 138,
  `matching.py` 70, `store.py` 231, `catalog_cli.py` 76; the new test file 563 lines.

### Leg 3: history-follows
**Status**: landed

#### Changes Made
- New `aliases.py` (186 lines; `Index`, `build_index`, `canonical`, `canonical_node`, `predecessors`,
  `canonicalize`, `store_aliases`; reverse-reach pruning cached per (index, universe); a
  200,000-step safety cap on one walk).
- `classify`: `earlier=` on `Usage.exercised`, `classify_changes`, `is_authoring`.
  `store.RESOLUTION_FIELDS` gains `passed_as`.
- `record.resolve_passes(universe=, index=)`; `record.record` appends failures, infra resolutions,
  the run and durations first, then `_aliases_for` (catalog file check without importing
  `catalog`, collect-free sync with a 10 s budget, one `try/except Exception`), then appends the
  pass resolutions.
- `report.build(aliases=)`, `report.catalog_universe` (used by `run_report` and `cases.run_cases`),
  `cases.build(universe=, aliases=)`, `catalog.durations_by_engine(index=, universe=)`,
  `catalog_cli.show`. Small additions outside the leg's list: `SyncResult.collect_error` (the
  reason a sync's collect failed, so the old `universe_note` text survives) and
  `common.worktree_key` / `common.catalog_file` (catalog.py delegates to them).
- New `tests/test_test_history_aliases.py` (43 tests, 708 lines).

#### Falsification (fix removed by editing, test run, fix put back by editing)
- Identity wins in `canonical`: yes (4 tests failed).
- The `canonical_node(O) == canonical_node(P)` match (a pass under the old id): yes (2 failed).
- Distinct-failure iteration (one resolution per failure when both ids pass): yes (2 failed).
- Recorder append-before-sync order: yes (3 failed).

#### Hook tests (`tests/test_run_tests_lanes.py`, the 18 tests that run `run-tests.sh` with the
recorder, selected by `-k`, same command before and after)
- Before (Legs 1-2 tree): 7.82 s. After: 7.88 s. (`-k history` matches only 2 tests, so the `-k`
  used was on the test names that call `_history_run`.)

#### Clone proofs (`git clone --local` under `$HOME`, driver in the scratchpad, scratch history
dir, `record.record` with injected `usage`; the clone and dirs removed)
- Rename (a function in `test_flow_admin_tool_config_fields.py`, body unchanged): the recorder's
  collect-free sync minted one `same-body` alias X to Y; one resolution with `node: X[chromium]`,
  `passed_as: Y[chromium]`, `exercised_changed: [the_one/naming.py]`, `class: change`,
  `tests_changed: true` (DD5's stated limit); a collecting sync then `report.build` showed the
  episode under Y (changes 1, last failure on Y's item) and X not retired; `cases.build` on a
  seeded catch showed `current` beside `node`.
- Move (the whole module copied to `test_zz_moved.py`, X deleted from the original): the same
  results with the alias X to the moved id. (`first_commit_ts` in X's old file is covered by a unit
  test, not observable in the proof because the failure time is after both commits.)

#### Equality checks
- Universe equality on the real repo: `catalog.universe_of` after a real sync equals
  `report.collect_universe`: 5,468 items, 3,285 functions, both sets equal, no difference.
- Real store equality: `failures.jsonl`, `backfill.jsonl`, `durations.json` copied to a scratch
  dir; Flight 1's code exported from `2383852d`; each side its own process (cwd outside the repo,
  `PYTHONPATH` its own tree, `__file__` printed); `report.build` (with and without a universe),
  `cases.build` (browser-only and `--all`) JSON minus `generated`: byte-identical, 1,911,065 bytes
  each (3,285 tests, 29 retired, 10 cases).
- The real store afterwards still holds only `backfill.jsonl` (1,882,883 bytes), `durations.json`
  (613,930) and `failures.jsonl` (11,886), unchanged, no catalog.

#### Flight 1 tests edited
- `tests/test_test_history_report.py`: the collect-failure test patches `catalog.COLLECT` (to
  return `(None, set(), "collect-only broke")`) instead of `report.collect_universe`, asserting the
  same note (forced: `run_report` now syncs the catalog); the cases test also patches
  `catalog.COLLECT` so `cases.run_cases` does not run a real collect in a scratch repo. Nothing
  else in Flight 1's tests changed.

#### Verification
- `make test-unit`: 13,531 passed, 12 skipped (168 s). `ruff check` and `ruff format --check`
  clean. Modules: `aliases.py` 186, `catalog.py` 526, `record.py` 517, `report.py` 377,
  `cases.py` 93, `classify.py` 226. A bug the new tests caught: `report.build`'s local `index`
  (the churn index) shadowed the alias index; renamed `alias_idx`.

### Leg 4: code-freshness
**Status**: landed

#### Changes Made
- New `freshness.py` (431 lines): pure helpers (`touches` by `bisect`, `span_touched`,
  `js_touched`, `split_diff`, `warning_line`), `default_base`, `cache_key`, `status` and `Result`
  (`block()` / `cached()`); constants `CODE_FIELD`, `HEADER_FIELD`, `FRESHNESS_VERSION`.
- `catalog_cli.py` (144 lines): `annotate` (reuse by key, else recompute, save a patch onto a
  re-loaded catalog only when its record ids match), `freshness_lines`; `summary` prints the
  counts, store line and up to 20 stale ids; `summary` and `show` print the warning on stderr
  (`show` shows `code:` through the record). `catalog.py` untouched.
- Docs: bullet "Per-test store upkeep (M40 F2)" after "Test map upkeep" in `the_one/agents.md`.
- New `tests/test_test_history_freshness.py` (63 tests; table tests for the range helper and the
  insertion boundaries, every status, rename and move through an alias, every `unknown` reason,
  the cache, the sync-drops-the-cache case, the concurrent-sync skip, `THE_ONE_TEST_HISTORY=0`).

#### Real tree (scratch history dir, store `3daba587`, 10 commits behind)
- Counts: fresh 2,061, shared 63, stale 1, missing 1,166, unknown 0 (fresh + shared = 2,124 as
  expected; stale is `test_flow_agents_scale.py::test_filter_keystroke_cost_webkit_reported`; 0
  stale for code; 0 added app files; 7 harness files changed; no warning).
- Timing: cold catalog plus freshness 8.5 s (sync 7.7 s); no-change `catalog summary` 0.26-0.27 s
  (cache hit, no git diff, no parse).

#### Falsification (fix removed by editing, test run, fix put back by editing)
- Flat-range `bisect` overlap helper (dropped the "next range starts inside" clause): yes, 13 failed.
- Pure-insertion rule (`a + 1` dropped): yes, 3 failed.
- Missing freshness block means recompute every record (reuse when the block is missing): yes, 1
  failed. A first attempt (fill only records lacking `code`) was not caught because the disk patch
  rewrites every record; and the first draft of the test (a second test file edited) was
  insensitive, since a re-parsed record already lacks `code`. The test now edits `tests/conftest.py`
  (a writing sync that parses no test file) after an app commit, so every record keeps an old `code`.

#### Verification
- `make test-unit`: 13,594 passed, 12 skipped (168 s). `ruff check` and `ruff format` clean.
- The real history store still holds only `backfill.jsonl`, `durations.json`, `failures.jsonl`.

### Leg 5: descriptions-and-search
**Status**: landed

#### Changes Made
- New `describe.py` (272 lines; `DESCRIPTION_VERSION = 1`, `describe_tree`, `embed_text`,
  `description_sha`), `vectors.py` (138; fingerprint, load, save, prune, `vectors_for`),
  `search.py` (398; `LOAD_BACKEND` seam, `prepare`, `matrix`, `rank`, `rank_files`,
  `function_rows`, `check`, `run_search`, `run_check`). `bodies.FunctionInfo.description` and
  `bodies.walk`. `catalog.py` (574): `_parse` describes, `_record` sets `description` and
  `description_sha`, `_upgrade_descriptions`, the `and not stale_desc` early-return clause,
  `description_version` in the bootstrap and final headers, `_refresh_lanes` re-hashes only the
  records whose lane changed. `__main__.py` (213): `search`, `search-check`, usage text.
  No `catalog_cli.py` change.
- Docs: `the_one/agents.md` "Test catalog and search (M40 F2)"; CLAUDE.md "Test history (M40)"
  bullet gained one clause (no new bullet).
- Tests: `test_test_history_describe.py` (13), `_vectors.py` (11), `_search.py` (18, including a
  docs-drift test that every usage-text command is in the agents.md section),
  `_search_model.py` (1, the real bundled model), plus 5 in `test_test_history_catalog.py`.
  `tests/conftest.py`: `tests.test_test_history_search_model` added to
  `_EMBEDDING_REAL_LOAD_MODULES` (the real-model test is its own module, since the conftest stubs
  `LocalStaticBackend.load` everywhere else).

#### Real tree (scratch history dir with a `cp` of the real `failures.jsonl`, `durations.json`,
`backfill.jsonl`)
- **`search-check` baseline** (3,285 collected functions; title-strip rule: remove a leading
  `Mission|Sortie|Flight ...: ` label up to the first `": "`, only when the title starts with one
  of those words):
  - History set: N 1 scored, 0 skipped (1 query: `flight/3: batch A ...`, 10 target functions in
    5 files). First target file rank 9; file recall 20% at 10, 40% at 25, 100% at 100; function
    recall at 100 is 0% (the targets rank 166, 170, 173, 225, 248, 249, 295, 355, 533, 632).
    Flagged too small to compare (under 5).
  - Backtest set (recorded 5 + derived 4 = 9; 9 scored, 0 skipped): mean file recall 37% / 67% /
    89% at 10 / 25 / 100; median first rank 10; 0 not found. Per case first ranks: 2, 11, 24, 2,
    1, 27, 4, 10, 123. The output says the set was written in hindsight and flatters search.
- **Timings:** first `search` on a fresh history dir (bootstrap, a collect, every description
  embedded) 11.6 s; with the catalog present and `vectors.npz` deleted 1.9 s; warm `search` 1.56
  to 1.61 s wall (`--files` 0.7 s; under the 3 s bar). `search-check` 0.84 s. The vectors file is
  3.8 MB, the catalog 2.1 MB.
- **Offline:** `unshare -rn .venv/bin/python -m scripts.test_history search "the chat composer
  sends a message" -k 3` returned 3 ranked rows, exit 0, 1.59 s.
- A sample query ("the chat composer sends a message") put the composer and drafts tests at ranks
  1-6 (similarities 0.63 to 0.60).

#### Falsification (fix removed by editing, test run, fix put back by editing)
- `and not stale_desc` in the no-change early return: yes (the old-catalog upgrade test failed).
- The lane re-hash in `_refresh_lanes` (`description_sha` assignment): yes (the lane-change test
  failed).
- The vector-cache prune keeping the in-memory catalog's hashes (`| set(keep)`): yes (6 tests
  failed). The call keeps only `keep` (not the embedded texts) so the clause is load-bearing.

#### Verification
- `make test-unit`: 13,642 passed, 12 skipped (172 s). `ruff check` and `ruff format --check`
  clean over `the_one/ tests/ scripts/ evals/`.
- Modules: `catalog.py` 574, `describe.py` 272, `vectors.py` 138, `search.py` 398,
  `__main__.py` 213 (all under 800).
- The real history store still holds only `backfill.jsonl`, `durations.json`, `failures.jsonl`
  (no catalog, no `vectors.npz`); the test-map store was only read.

### Flight review fix pass

1. Doc drift, fixed: the namespace skip count is 16, not 15 (the flight's root-only
   `test_an_unreadable_test_file_and_helper_keep_their_state` skips under `unshare -rn`). Changed
   in `CLAUDE.md` (Testing) and `the_one/agents.md` ("Unit skip counts"); no other doc or test
   states it. The plain-Linux 12 is unchanged.
2. Redundant code, fixed: `scripts/test_history/vectors.py` `load()` now has one
   `except Exception` (the corrupt-archive comment kept) in place of two branches returning `{}`.
3. `search.py` re-sorting per query and `fn_rank` rebuilt per case: accepted, no change (cost is
   fine at about 3,300 records).
4. This entry.

Gate: `tests/test_test_history_*.py` 348 passed. `THE_ONE_TEST_NETNS=1 make gate`: the selector
chose FULL (`scripts/test_history/__main__.py` unmapped); unit 13,638 passed, 16 skipped (217 s);
browser `rc=0 total=1912s lanes=26 engines=chromium failed=-` (`connectors` over budget at 221 s
against 210 s, a loaded-host reading, no failure).

---

## Decisions

---

## Deviations

- Leg 1: the leg said 252 test files; the tree has 253 (functions and items match exactly).
- Leg 2: the matcher's glue lives in a new `renames.py` rather than in `catalog.py` (not named in
  the leg's outputs), to keep `catalog.py` small and the matcher pure. A bootstrap counts its base
  parses in `res.parsed`; the leg's "reuse the working-tree parse" is met by parsing each
  unchanged file once (the bootstrap's parse is its records; the working-tree loop skips an
  unchanged blob). `summary` always prints the aliases and tombstones lines (zero counts too).
  An expired tombstone's id is still kept out of *appeared* when it comes back (it is a restored
  test with its own history).
- Leg 3: `cases.build` adds `current` only when it differs from `node` (an always-present key
  would change the JSON on the real store, against the equality criterion). A 200,000-step cap
  bounds one `canonical` walk (a dense graph with a single distant exit is exponential under the
  per-path rule; real alias graphs are sparse); at the cap the id maps to itself. `SyncResult`
  gained `collect_error`, and `common.worktree_key` / `catalog_file` hold the catalog path logic
  so the recorder can check for a catalog without importing numpy. The recorder's `durations.json`
  update now precedes the sync too. The pass-resolutions are appended after the run record (a
  line order change, pinned by nothing in Flight 1).
- Leg 1: a version-guard re-fingerprint also re-reads the head blobs through `catalog._parse`,
  so a guard sync's "files parsed" count (`res.parsed`) counts only working-tree parses.

- Leg 4: no deviation from the leg. Small choices: `freshness.status` takes the catalog records
  dict (collected or not) and builds the cache key itself (`cache_key`, also public); a failing
  `git diff` makes everything `unknown` with a warning; the code diff is limited to files named in
  the store header (other `the_one/` files only count as `added` when new).
- Leg 5: the stored `description` labels each literal part (`routes ...`, `test ids ...`, `api
  ...`, `asserts ...`, `cases ...`, comma-joined), which the leg did not specify; `/api/` paths are
  extracted by regex (`/api/[\w\-/.]*`) from the body's string constants rather than taking the
  whole constant; the docstring's trailing period is dropped before joining. The CLI rendering
  lives in `search.py` (no `search_cli.py`). `vectors_for` prunes to the other catalogs plus the
  `keep` set only (the embedded texts are not added separately), so callers must pass the
  in-memory catalog's hashes. The real-model test is its own module, with one line added to
  `tests/conftest.py::_EMBEDDING_REAL_LOAD_MODULES`. The cold first `search` measured 11.6 s
  (a fresh dir: bootstrap, collect and embedding), against the leg's "about 1 s plus 3 s".

---

## Anomalies
