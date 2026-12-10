# Leg: descriptions-and-search

**Status**: completed
**Flight**: [The test catalog and search](../flight.md)

## Objective
Give every catalog record a description built from its code, cache their embeddings in a shared
vector file, add the offline `search` and `search-check` commands, record the first
`search-check` numbers as the baseline, and write the flight's docs.

## Context
- Flight DDs: DD7 (descriptions), DD8 (search), DD9 (search-check: reported, no bar), DD1
  (`vectors.npz` mechanics), DD2 (`description`, `description_sha` fields), DD10 (commands, docs,
  tests).
- Legs 1-4 landed (uncommitted): the catalog and its sync (`catalog.py`, `_record`, `_parse`,
  lanes refresh), aliases (`aliases.py`), freshness (`freshness.py`, `catalog_cli.annotate`, the
  warning formatter), `report.catalog_universe`, `cases.build(universe=, aliases=)` with
  `current`. Re-check the exact names of Leg 4's API when it lands.
- **Facts verified at leg design (2026-12-09):**
  - `the_one/embeddings/local.py::LocalStaticBackend.load()` (resolves the bundled
    `the_one/embeddings/data/potion-retrieval-32M/`, forcing Hugging Face offline through
    `resolve_model_dir`/`force_hf_offline`), `.embed(texts) -> EmbedResult` (`.vectors` float32
    `(n, 512)`, already unit-norm; `use_multiprocessing=False`), `.model_id` =
    `EMBEDDING_MODEL_DIRNAME`. The directory has `config.json`. Load 0.31-0.38 s; 4,000 embeds
    0.09 s (flight prerequisites).
  - `scripts/test_map/backtest_cases.json`: `{"_about", "cases"}`; 14 cases, kinds `recorded` 5,
    `derived` 4, `excluded` 3, `unreplayable` 2; each has `title` and `failing: [{file, now}]`
    (`now` null when the test is gone).
  - `get_by_test_id("...")` appears 648 times in browser tests; routes go through
    `tests/browser/_nav.py` (`goto(page, base, route)`, `goto_settled`, `goto_url`,
    `open_destination(page, name)`).
  - Docs anchors: `the_one/agents.md` "## Test history (M40 F1)" (line 3770) followed by
    "## Prompt evals (Mission 30)"; CLAUDE.md's "**Test history (M40)**" bullet (line 142).

## Inputs
- Legs 1-4 code; `the_one.embeddings.local` (read-only import); the backtest cases file.

## Outputs
- New `scripts/test_history/describe.py`, `vectors.py`, `search.py` (optionally
  `search_cli.py`).
- `catalog.py` (description fields, the upgrade, lane re-hash), `__main__.py` (`search`,
  `search-check`). No `catalog_cli.py` change (`show` already prints every field).
- `the_one/agents.md` (new section), `CLAUDE.md` (one clause).
- New `tests/test_test_history_describe.py`, `tests/test_test_history_vectors.py`,
  `tests/test_test_history_search.py`.

## Acceptance Criteria
- [x] **Descriptions** (DD7) (evidence: `tests/test_test_history_describe.py` 13 passed; version pin test): `describe.py` builds one deterministic string per function from
  the AST only (no LLM, no network), each part included only when present, joined with `". "`:
  1. the function name made readable (`test_` dropped, underscores to spaces), with its class
     the same way;
  2. the function docstring's first paragraph;
  3. the module docstring's first sentence;
  4. route literals from `_nav` helper calls: a call whose function is a bare name `goto`,
     `goto_settled` or `open_destination`, or an attribute of the name `_nav` with one of those
     names (never `page.goto`); the route argument (`goto`/`goto_settled`: third positional or
     `route=`; `open_destination`: second positional or `name=`). A plain string constant is
     taken whole; an f-string contributes its literal parts (`f"agents/{x}"` → `agents/`);
  5. test-id literals: the first argument of any call whose attribute or name is
     `get_by_test_id` (any receiver: `page`, `p`, `engine_page`, ...), and every
     `data-testid=["']?([\w-]+)` match inside any string constant in the function body or in a
     module-level `NAME = "<str>"` constant the body refers to by name;
  6. string constants containing `/api/`;
  7. assertion messages (the `msg` of `assert` statements, string constants only);
  8. parametrize ids (`ids=` string lists of `pytest.mark.parametrize` decorators, and
     `pytest.param(..., id="...")`).
  Literals are de-duplicated in first-seen order. The text is capped at 1,000 characters, cut
  on a word boundary. Records carry `description` (this text) and `description_sha` (DD2).
  - **The lane** (DD7 item 4) is not in the stored `description`; it is appended at embed time
    as a last part, `lane: <name>`, after the cap (a field-order change, within the flight's
    acceptable variations), and `description_sha` hashes that **embedded** text (see
    `embed_text` below). So a lane refresh only re-hashes (no re-parse), and only the records
    whose lane changed are re-embedded.
  - The `/api/` and `data-testid` scans skip the function's own docstring node (already part 2).
  - `describe.DESCRIPTION_VERSION = 1`, bumped whenever an extractor or the format changes (a
    test pins the version against a fixed source's output, like Leg 1's fingerprint pin).
- [x] **One embed-text helper** (`describe.embed_text`, used by `_record`, upgrade, `_refresh_lanes`, `search`): `describe.embed_text(rec)` = the record's `description`, or its
  readable name when `description` is null, plus `". lane: " + lane` when the lane is set.
  `description_sha` is always the blake2b-16 hex of `embed_text(rec)` (so a record with no
  description still has a sha); `_record`, the upgrade, `_refresh_lanes` and `search` all use
  this helper, and the vector cache is keyed by the same sha.
- [x] **Kept current by sync** (5 new catalog tests; falsified `and not stale_desc` and the lane re-hash: yes): every path that builds a record from a parse (working tree,
  version guard, bootstrap) sets `description` and `description_sha`. `_refresh_lanes` compares
  each record's old lane to the new one **before** assigning, and re-hashes only the records
  whose lane changed. Every header the sync writes (the final rebuilt header and the bootstrap
  header) sets `description_version = describe.DESCRIPTION_VERSION`.
  - **The upgrade.** After the version-guard block, `sync` computes `stale_desc = cat is not None
    and cat.header.get("description_version") != describe.DESCRIPTION_VERSION` (a newer or older
    version both count: each worktree has its own catalog), and **adds `and not stale_desc` to
    the no-change early-return condition**, so a Legs 1-4 catalog with unchanged inputs is
    upgraded rather than returned. The upgrade runs after the normal sync steps, over the
    working-tree test files already read (the `data` dict; no second read), skipping files the
    normal step just parsed and files left unadvanced (budget-skipped or parse-failed: a
    stale-body record must not get a description from newer source). It updates records **in
    place** (sets `description`, recomputes `description_sha` from the current lane; never
    through `_record`, which drops fields such as `code`); nothing else changes (no matching, no
    tombstone loss, no collect), and the catalog is written. Its parse does not count toward
    `SyncResult.parsed`. The version is stamped even when some files could not be described:
    those records keep the readable-name fallback until their file changes (deliberate; leaving
    the version stale would rewrite the file on every sync).
  - **Tests:** a catalog saved without descriptions and with unchanged inputs gains them on the
    next collect-free sync, its tombstones and aliases intact; a second sync then takes the fast
    path (`wrote` false, file mtime unchanged). A no-change sync on an up-to-date catalog parses
    nothing and writes nothing.
  - The version-guard and bootstrap paths already describe through `_parse`; bootstrap records
    are only ever the previous side for matching and are never embedded.
- [x] **The vector cache** (DD1, DD8) (11 tests; prune falsified: yes), in a new `scripts/test_history/vectors.py`:
  `<history dir>/vectors.npz` holding `model` (a str array: the model fingerprint, built in
  `vectors.py` from the backend's `model_id`, `weights_bytes` and a short hash of
  `<model_dir>/config.json`; the fake backend in tests exposes the same three attributes),
  `hashes` (description shas, a str array) and `vectors` (float16, `(n, 512)`). Only embed texts
  whose sha is missing are embedded; a different fingerprint re-embeds everything. Freshly
  embedded vectors go through float16 before scoring, so a first run and a cached run score
  identically; all vectors are cast to float32 and re-normalised for scoring. Written through an
  open file object into `.vectors.npz.<pid>.tmp` in the same folder, then `os.replace` (a bare
  `np.savez` path gains `.npz`); loaded with `allow_pickle=False`; an unreadable file is rebuilt.
  Only when it is rewritten, it is pruned to the hashes referenced by every other catalog file
  under `<history dir>/catalog/` **plus** the current in-memory catalog's hashes (so vectors
  just embedded survive even if this catalog could not be written). With
  `THE_ONE_TEST_HISTORY=0` vectors live in memory and nothing is written.
- [x] **`search "<text>" [-k 25] [--files] [--json]`** (DD8) (warm 1.56-1.61 s on the real tree): syncs (collecting, as other
  readers), annotates freshness (Leg 4), embeds the query, ranks **collected** functions by
  cosine (`V @ q`), and prints per row: rank, similarity (2 places), test id, lane, code status,
  seconds (summed over its items from `durations.json`, with Leg 3's predecessor fallback) and
  score (the `report.build` row's score with `use_git_history=False`, so no `git log` pass; a
  function with no row scores 0). `--files` rolls up to test files by their best function (rank,
  similarity, file, lane, number of functions). `--json` prints the same rows as JSON. An empty
  or whitespace query exits 2 with a message, before loading the model. The freshness warning
  (Leg 4's formatter) goes to stderr. The model is loaded once per process. Ties sort by
  similarity descending, then test id (or file path) ascending. A warm `search` (catalog,
  freshness and vectors cached) takes under 3 s wall time on the real tree; the measured time is
  in the flight log. (`catalog show` already prints every record field, so it shows the
  description with no change.)
- [x] **Offline** (`unshare -rn` run: 3 rows, exit 0, 1.59 s): `search` runs with networking disabled: `unshare -rn .venv/bin/python -m
  scripts.test_history search "<text>"` (scratch history dir) returns ranked rows, and nothing
  in `search.py` imports a network client.
- [x] **`search-check [--json]`** (DD9) (real tree: history N 1, backtest N 9), two sets printed separately:
  1. **History catches:** `cases.build` (with the catalog's universe and aliases), grouped by
     fixing commit; the query is that commit's subject line; the targets are the cases' current
     functions (`current` else `node`, reduced with `base_of`) and their files. Expected today: 1
     query, 10 target functions in 5 files.
  2. **Backtest cases:** kinds `recorded` and `derived` (9) from
     `scripts/test_map/backtest_cases.json` (`case.get("kind")`, `case.get("failing", [])`);
     the query is `title` with a leading `Mission|Sortie|Flight ...: ` label stripped (up to the
     first `": "`, only when the title starts with one of those words; the rule is frozen here
     and recorded with the baseline); the targets are the set of non-null `failing[].now` file
     paths (already files: no `base_of`). A case with no non-null target is listed as skipped.
     The output says this set was written in hindsight and flatters search.
  **Metrics per case:** targets are a set. Rank of the first target file in the `--files`
  ranking (1-based), or "not found". File-level recall@k (k = 10, 25, 100) = |target files in
  the top k| / |target files|; for the history set also function-level recall@100 over the
  target functions. A target file or function absent from the ranking (deleted, or with no
  collected function) is a miss and stays in the denominator. **Per set:** N (cases scored, and
  skipped), the mean recall at each k, the median rank of the first hit over the cases where it
  was found, and the count not found. The output says a set with N under 5 is too small to
  compare (today the history set is 1 query). No result fails the command (exit 0) (operator: no
  bar).
- [x] **Baseline** (in the flight log, Leg 5): the first `search-check` output on the real tree (scratch history dir) is
  recorded in the flight log as the baseline, with the case counts.
- [x] **Docs** (DD10) (agents.md section; CLAUDE.md clause; drift test in `test_test_history_search.py`):
  - `the_one/agents.md`: a new "## Test catalog and search (M40 F2)" section right after "## Test
    history (M40 F1)", covering: where the catalog and vectors live and that they are caches;
    the sync rule (when it parses, when it collects, collect-free mode, `collect_pending`); the
    identity rule with its measured limits (DD4's table, the 1-group `body_sha` count, the 11
    false-match pairs); the threshold and shingle constants; tombstones and the branch-switch
    rule; the alias record and `canonical` (identity wins, `ts` orders choices, no universe means
    identity, the step cap) and DD5's stated limits (name reuse, pre-catalog renames, full runs
    restart at a rename, a fix across a rename scores `change`); freshness (the basis, the
    statuses, a pointer to Leg 4's upkeep bullet); descriptions (DD7, no docstring convention
    yet); the commands (`catalog`, `catalog show`, `catalog sync --collect`, `search`,
    `search-check`) with the no-bar note; that the catalogs and `vectors.npz` are caches under
    `.git/`, never committed; and that the first `search` after a fresh catalog embeds every
    description (about 1 s, plus a 3 s collect), which is not a hang. Every command in
    `__main__.py`'s usage text appears in the section. Keep it in the existing section's
    bullet style.
  - `CLAUDE.md`: the existing "**Test history (M40)**" bullet gains one clause naming `catalog`,
    `search "<change>"` and `search-check` and the new agents.md section. No new bullet.
- [x] **Tests:** a fake embedding backend (a seam such as `search.LOAD_BACKEND`, replaced with
  `monkeypatch`) everywhere except one test that loads the bundled model and checks a query
  ranks an obviously matching synthetic description first. Covered: each description part and
  the order and cap, on a real-shaped synthetic source (an f-string route through `_nav.goto`,
  `route=`, a bare `goto`, a `page.goto` that must not match, a variable route that yields
  nothing, `f"chats/{_nav.seg(x)}"` yielding `chats/`, `p.get_by_test_id`, a `data-testid`
  selector constant, `ids=` and `pytest.param(id=)`); determinism; the description-version
  upgrade (above); a lane change re-hashing without a re-parse, including a record with no
  description; sync sets and refreshes descriptions; vectors: only missing
  ones embedded, model-id change re-embeds, pruning, unreadable file rebuilt, `allow_pickle=False`,
  `HISTORY=0` writes nothing; search ranking, `--files` roll-up, `--json`, empty query; the
  search-check metrics on a tiny synthetic case set (rank, recall, skipped cases).
- [x] Every module under 800 lines; ruff clean; `make test-unit` passes (13,642 passed, 12 skipped).

## Verification Steps
- `.venv/bin/python -m pytest tests/test_test_history_describe.py tests/test_test_history_search.py tests/test_test_history_catalog.py -x --timeout 120 -q`
- Real tree, scratch history dir `H`:
  `THE_ONE_TEST_HISTORY_DIR=$H .venv/bin/python -m scripts.test_history search "the chat composer sends a message" -k 10`,
  then `--files`, then the same under `unshare -rn`, then `search-check`.
- `make test-unit`.

## Implementation Guidance
1. Use Leg 4's landed names as cited (`catalog_cli.annotate`, `freshness.warning_line`,
   `freshness.CODE_FIELD`).
2. `describe.py`: `describe(fn_node, cls, module_doc, lane) -> str` plus small extractors; unit
   tests on synthetic sources first. Wire it into `catalog._record` (via `bodies.functions`
   carrying what it needs, or a second small pass over the parsed tree in `_parse`); keep
   `catalog.py` under 800 lines (it was 526 after Leg 3).
3. `vectors.py`: the cache (fingerprint, load, embed-missing, prune, save). `search.py`: the
   backend seam, `search()` returning rows, `check()` returning the per-case metrics; the CLI
   rendering may live in a small `search_cli.py`.
4. `__main__.py`: `search` and `search-check` parsers; usage text updated.
5. Docs last, from what actually landed in Legs 1-5 (the flight log is the source for numbers).

## Edge Cases
- **A record with an empty description** (no parts): its readable name is always there, so
  never empty.
- **The model fails to load:** `search` and `search-check` exit 1 with the error; `catalog`
  commands never load it.
- **A query longer than the model's cap:** embedded as given (the backend truncates and counts).
- **Two catalogs (worktrees) share `vectors.npz`:** pruning keeps any hash some catalog
  references; concurrent writers: last wins, both valid (DD3's concurrency rule).
- **A history case whose current function is not collected:** a miss for function recall, kept
  in the denominator; its file counts if another of its functions is ranked.

## Files Affected
- `scripts/test_history/describe.py`, `vectors.py`, `search.py` (and optionally
  `search_cli.py`) — new.
- `scripts/test_history/catalog.py`, `catalog_cli.py`, `__main__.py`.
- `the_one/agents.md`, `CLAUDE.md`.
- `tests/test_test_history_describe.py`, `tests/test_test_history_vectors.py`,
  `tests/test_test_history_search.py` — new;
  `tests/test_test_history_catalog.py` — extended.

## Citation Audit
- `the_one/embeddings/local.py::LocalStaticBackend.load`, `.embed`, `.model_id`,
  `EMBEDDING_MODEL_DIRNAME = "potion-retrieval-32M"`, `resolve_model_dir`, `force_hf_offline`;
  `the_one/embeddings/data/potion-retrieval-32M/config.json` exists — verified.
- `scripts/test_map/backtest_cases.json` shape and kind counts — verified.
- `tests/browser/_nav.py::goto(page, base, route, ...)`, `goto_settled(page, base, route, ...)`,
  `goto_url`, `open_destination(page, name)` — verified.
- `the_one/agents.md:3770` "## Test history (M40 F1)", next section "## Prompt evals (Mission
  30)" at 3781; `CLAUDE.md:142` the Test history bullet — verified.
- `scripts/test_history/cases.py::build(repo, directory, *, browser_only, universe, aliases)`
  with `current` only when it differs; `report.catalog_universe(repo, directory)` — verified
  (Leg 3 code).
- Leg 4 (landed): `freshness.status(repo, records, base=..., index=None, store_path=None) ->
  Result`, `freshness.warning_line`, `CODE_FIELD`, `HEADER_FIELD`; `catalog_cli.annotate(...)`
  (cache reuse by key, re-load-and-patch save), `catalog_cli.run`, `render_summary`,
  `render_show`; `catalog_cli.py` is 144 lines, `catalog.py` unchanged by Leg 4 (526) —
  re-checked after Leg 4 landed. Real tree: no-change `catalog summary` 0.26 s.
