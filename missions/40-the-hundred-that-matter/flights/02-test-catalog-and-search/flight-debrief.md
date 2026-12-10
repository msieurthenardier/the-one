# Flight Debrief: The test catalog and search

**Date**: 2026-12-09
**Flight**: [The test catalog and search](flight.md)
**Status**: landed
**Duration**: 2026-12-09. Planned (planning commit `43eebafd`, two Architect cycles), branched
from main `2383852d`, flown in five legs, committed as `157ec381` (PR #427).
**Legs Completed**: 5 of 5
**Plugin version**: mission-control 1.2.6

## Outcome Assessment

### Objectives Achieved
- **A catalog of every browser test function** (`scripts/test_history/catalog.py`, one gzip
  JSON file per worktree under the history dir), synced lazily by every reader. It parses only
  changed files and collects only when a skeleton or collection input changes. Real tree: 3,291
  records, 3,285 collected, 5,468 items in 253 files; the catalog's universe equals pytest's
  collect exactly (Leg 3).
  - Cold sync 7.6-8.0 s, no-change sync 0.05-0.08 s with no rewrite, body-only edit 0.24 s.
    The divert lines were 30 s, 5 s and 10 s.
- **Identity across renames and moves** (DD4): an identical body first, then estimated Jaccard
  ≥ 0.80 over 5-token shingles, with 14-day tombstones and a branch-switch rule. All six scratch
  proofs minted exactly the expected aliases.
  - Real-suite exposure: 2 functions (0.06%) share a `body_sha` (divert line 1%); 11 pairs
    (19 functions, 0.58%) would false-match, against the planning estimate of 7.
- **History follows a rename** (DD5): `report`, `cases`, durations and the recorder's pass
  resolution canonicalize through aliases ("identity wins; `ts` orders choices").
  - With no aliases, `report` and `cases` are byte-identical to Flight 1's (1,911,065 bytes
    against `2383852d`'s code).
  - The hook tests went from 7.82 s to 7.88 s.
- **Freshness of the per-test code record** (DD6), measured against the change's base.
  - Real tree: fresh 2,061, shared 63, stale 1 (the predicted
    `test_filter_keystroke_cost_webkit_reported`), missing 1,166, unknown 0, no warning.
  - It is cached in the catalog; a cache hit costs 0.26 s.
  - The rebuild rule (`make test-map-per-test`) is in `the_one/agents.md`.
- **Offline search** (DD7, DD8): descriptions built from the AST, a shared float16 vector
  cache (`vectors.npz`, 3.8 MB), and `search "<change>" [-k] [--files] [--json]`.
  - A warm search takes 1.56-1.61 s.
  - The first search on a fresh catalog takes 11.6 s (bootstrap, collect, every embedding).
  - It ran under `unshare -rn`.
- **`search-check`** (DD9, no bar), with these baselines:
  - **Backtest set** (N=9, titles written in hindsight): mean file recall 37% / 67% / 89% at
    10 / 25 / 100; median first rank 10; worst first rank 123.
  - **History set** (N=1, flagged too small to compare): first target file at rank 9;
    function recall@100 is 0% (the targets rank 166-632).

### Mission Criteria Advanced
- **"Every browser test has a record ..."**: met for the record, the description, duration,
  history and score, and for keeping in step with adds, edits, removals and renames.
- **"An agent can describe a change in plain words and get back the tests that check it,
  ranked, offline"**: met as a capability. Quality is reported, not barred. The file-level
  recall is useful; the function-level recall is not yet.
- **Supports Flight 3:** failures follow renames, and each test's code record is marked fresh,
  stale, missing, shared or unknown, so a stale record can count as unknown.
- **Not advanced:** the 100-test cap, the replay bar, and the under-5-minutes gate (Flight 3).

## What Went Well
- **The byte-identical real-store proof (Leg 3).** Running Flight 1's report and cases under the
  old and new code on a copy of the real store settled "aliases change nothing until a rename"
  in one cheap, decisive check. It is the pattern for any later change to Flight 1 or 2
  interfaces.
- **Design review caught every structural defect before code.** All five legs were tiered high
  and reviewed. The reviews found:
  - Leg 1: skeleton storage, and an error-file `collect_pending`;
  - Leg 2: cross-branch tombstones, unrunnable clone proofs, and duplicate and restored aliases;
  - Leg 3: a `ts`-monotone chain that stranded history, and double resolution;
  - Leg 4: `py_base` is a list, and `sync` dropped the freshness cache;
  - Leg 5: old catalogs would never gain descriptions, the lane inside the stored text, and the
    version check behind the no-change early return.

  The flight-end Reviewer found no blocking issue.
- **Falsification was demanded and reported for every new guard.** Leg 4's "missing freshness
  block means recompute" test was insensitive twice before it was made real; without the
  explicit demand that would have shipped as a test that cannot fail.
- **Prerequisite re-verification at each leg** caught small drifts early (253 files, not 252;
  `py_base` a list, not a dict; the cold `search` cost).
- **Store safety held throughout.** The FD checked the real history store after every leg. It
  never gained a catalog or `vectors.npz`; the per-worker `THE_ONE_TEST_HISTORY_DIR` default in
  `tests/conftest.py` keeps every test process off it.
- **Flight 1's landing-step gap did not recur** (squawk 0489, still open). The FD put "tick
  acceptance boxes with evidence and fill Deviations" into each Implement spawn prompt, and
  every leg landed with its boxes ticked.

## What Could Be Improved

### Process
- **Every leg's flight gate ran the full browser suite** (about 30 minutes, twice) for code no
  browser test imports. The cause: no standard-gate rule claims `scripts/test_history/**`
  ("unmapped path ...: no rule claims it" → FULL). This flight also touched `tests/conftest.py`
  (HARNESS), so FULL was right once. A later change confined to `scripts/test_history/` should
  not pay it. Squawk 0491.
- **Leg 5's two high findings in cycle 1 were flight-design gaps.** DD2 never said how an
  existing catalog gains a new field. DD7 put a volatile input (the lane, from `run-tests.sh`)
  into stored, hashed text. The same miss then appeared again in cycle 2: an early return that
  skips an upgrade. A cache leg's design should ask "what must the no-change fast path still
  notice?"
- **The catalog header grew leg by leg:** `inputs`, `skeletons`, `collect_pending`,
  `tombstones`, `minted`, the `freshness` block, `description_version` and `harness_changed`.
  A header inventory in DD2 would have made the three invalidation keys visible at planning.

### Technical
- **Three caches with three keys in one file.**
  - The sync inputs and skeletons decide re-parsing.
  - `freshness.cache_key` (with `FRESHNESS_VERSION`) decides re-annotation.
  - `DESCRIPTION_VERSION` decides re-describing.

  `sync` drops `code` and `freshness` on any write, so `annotate` treats a missing block as
  "recompute". This is correct and tested, but it is the likeliest home of a future stale-cache
  bug. agents.md should carry a table of what invalidates what (Flight 3 or a later catalog
  change).
- **The `vectors.npz` prune depends on callers.** `vectors_for` keeps only the other catalogs'
  hashes plus `keep`, so a new caller that forgets `keep` silently re-embeds (a cost, not a
  correctness issue). Six tests pin the existing caller.
- **`aliases.canonical` falls back to identity silently at `MAX_STEPS`** (200,000). Real alias
  graphs are tiny, but a fallback that changes which history a test inherits should be
  countable. Squawk 0492.
- **The recorder's alias minting depends on catalog state.** A rename followed at once by a
  `--lane` run mints its alias only if a catalog already exists. In a fresh worktree the first
  recorded run resolves without it; the next reader's sync mints it, and `report` canonicalizes
  at read time, so no history is lost. Stated, not fixed.
- **About 35% of functions are `missing`** (1,166 of 3,285 have no per-test code record).
  Freshness covers about 65% of tests, which is the per-test store's own coverage.
- **`report.collect_universe` has no production caller left.** `report` and `cases` get their
  universe from `catalog_universe` since Leg 3; only three tests still call the wrapper
  (`collect_items` is the live function). Remove it under `removing-dead-code` with the next
  change there.
- **Two test files sit near the 800-line rule:** `tests/test_test_history_catalog.py` (781)
  and `tests/test_test_history_aliases.py` (708). Split them before the next addition there.
- **An isolation test fails when a developer exports `THE_ONE_TEST_HISTORY_DIR`.** The docs ask
  for exactly that for manual syncs. `test_the_history_store_in_a_test_process_is_not_the_real_one`
  asserts the conftest-minted name. Squawk 0490.

### Documentation
- agents.md has the new "Test catalog and search (M40 F2)" section, the per-test store upkeep
  bullet, and the namespace skip count 16. CLAUDE.md has one clause and the count. No gap
  blocks Flight 3.
- **Missing:** the cache-invalidation table above, and a line on per-query search cost for a
  caller that embeds many queries. Model load is about 0.3 s once per process; `matrix` and
  `prepare` run per `run_search`.

## Test Metrics

**Source.** Reused the fix-pass standard gate per the crew file's rule. It was a `make gate`
that selected FULL ("unmapped path `scripts/test_history/__main__.py`"), a unit tier plus a
**Chromium-only** browser run, under `THE_ONE_TEST_NETNS=1`. It ran on the tree committed as
`157ec381`; the only later edits are Markdown under `missions/`. Other sessions were running
during both of the flight's gates, so **timings are reference only**.

**Unit tier** (fix-pass gate): **13,638 passed, 16 skipped, 0 failed**, 216.7 s (`-n 4`).
- **Pre-review flight gate:** the same counts in 172.6 s.
- **Count:** +249 against Flight 1's debrief run (13,389). That matches this flight's new
  test-history tests: the 348 `test_test_history_*` tests now include about 100 from Flight 1.
- **Skips:** 16 under the namespace, against the 15 documented since M39. The new skip is
  Leg 2's `test_an_unreadable_test_file_and_helper_keep_their_state` (`geteuid() == 0`: root in
  `unshare -rn`, like the existing permission skips). It runs outside the namespace, so plain
  Linux stays 12. CLAUDE.md and agents.md were updated in the fix pass.
- **Wall time:** the 44 s gap between the two gates on the same tests is host load. Against
  Flight 1's 168.7 s quiet reading, the pre-review 172.6 s is in line with about 26 s serial of
  added tests (about 7 s at four workers).
- **This flight's own tests:** 348 tests in 26.5 s serial (Developer debrief run). The slowest
  is 0.31 s (the git-backed freshness tests).

**Browser** (fix-pass gate, Chromium):
- `PARALLEL_RESULT rc=0 total=1912s lanes=26 engines=chromium failed=-`.
- The pre-review gate: 1,778 s, all lanes rc=0.
- Against Flight 1's debrief reading (1,633 s, Chromium, load 0.95 at start): +145 s and
  +279 s. This flight touches no browser-reachable code (`tests/conftest.py` gained only an
  environment default), so the difference is load.
- Longest lanes: agents 370 s, routing 366 s, agent-tabs 339 s, chats 318 s, layout 315 s.
- `connectors` took 221 s against its 210 s budget and passed; one loaded reading, not a
  re-budget signal (squawk 0259's quiet-host rule).
- **Lane budgets: not measured this flight** (no `make gate-release`).
- **Flakes:** none in either gate. The recorder logged 0 failures both times.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| DD5's `ts`-monotone chain became "identity wins, `ts` orders choices" with a step cap | `ts` is mint time per worktree, not rename order; the monotone rule stranded history | Yes: never order a graph walk by a wall clock written in different places |
| DD7's lane moved from the stored description to embed time; `description_sha` hashes the embedded text | The lane comes from `run-tests.sh` and changes independently; in stored text it forced re-parses | Yes: keep volatile inputs out of stored, hashed text |
| A separate `DESCRIPTION_VERSION` upgrade path, inside the no-change early return | Catalogs written by Legs 1-4 had no descriptions; the version guard would have dropped tombstones | Yes: any new derived field ships with a version and an upgrade |
| `renames.py` and `vectors.py`, not named in the spec | To keep `matching.py` pure and `catalog.py` under 800; to isolate the shared cache | No (within "module boundaries" in the acceptable variations) |
| `cases` adds `current` only when it differs from `node` | It keeps the no-alias output byte-identical | No |
| Cold first `search` 11.6 s against the leg's "about 1 s plus 3 s" | The estimate left out the bootstrap and collect | No; documented as not a hang |
| Labelled literal parts in descriptions (`routes ...`, `test ids ...`) | Readability; within "description field order" | No |

## Key Learnings
- **A cache leg must state what the no-change path still has to notice.** This flight's version
  guard, freshness block and description upgrade all needed an explicit hole in a fast path.
  Each was found in review, and one was found twice.
- **Byte-for-byte equality against the previous code** on a copy of real data is the cheapest
  strong proof that an interface extension is inert. Use it whenever Flight 1 or 2 interfaces
  change.
- **Description search is file-level useful and function-level weak today.** Backtest
  recall@100 is 89% for files. In the one real history case, function recall@100 is 0%.
  Flight 3 should select on files, or on a union with the code-match signal, never on
  description rank alone.
- **The per-test store covers about 65% of functions.** Flight 3 needs a rule for the `missing`
  35% (the strongest candidates for the text or file fallback).

## Methodology Observations

1. **Leg design reviews repeatedly found flight-level gaps in a cache-heavy flight.**
   - What happened: in agentic-workflow Phase 2a, Leg 5's cycle-1 review raised two high
     findings that were flight-spec gaps: DD2 had no upgrade path for an existing catalog, and
     DD7 put the lane in hashed text. Cycle 2 then found the same "fast path skips the upgrade"
     shape a second time. The leg used both allowed review cycles.
   - Expected: the flight skill's Phase 4 crew interview, or agentic-workflow Phase 2a's cache
     freshness check, asks for each cached or derived field how an artifact written before it
     gains it, and whether every early return still notices.
   - Cost: two review cycles on Leg 5 and one design reversal (the lane).
   - Plugin 1.2.6.
2. **A prompt-level workaround for Flight 1's landing gap held.**
   - What happened: in agentic-workflow Phase 2b, the FD added "tick acceptance boxes with
     evidence; deviations also under Deviations" to every Implement spawn prompt (Flight 1
     Observation 4, squawk 0489 not yet done). All five legs landed with evidence, and the
     Reviewer raised no artifact item.
   - Expected: the crew file carries it, so the FD need not remember.
   - Cost: none this flight; it is a recurrence risk until squawk 0489 lands.
   - Plugin 1.2.6.
3. **The fix pass's mandatory gate cost about 35 minutes for a two-line fix.**
   - What happened: in agentic-workflow Phase 2d, the "Fix Review Issues" prompt requires the
     standard gate before signalling. The selector chose FULL for an unmapped `scripts/` path,
     so a CLAUDE.md number and an `except` merge cost a full 26-lane run.
   - Expected: either the gate selects by what the fix touched (which needs a selector rule,
     squawk 0491), or the protocol lets the FD scope a docs-and-trivial fix pass to the unit
     tier with a stated reason.
   - Cost: about 35 minutes of host time.
   - Plugin 1.2.6.
4. **A debrief Developer reported stale facts.**
   - What happened: in flight-debrief Phase 2, the Developer read only the diff stat and the
     gate log. It reported that `report` still re-runs `--collect-only` (Leg 3 replaced that
     with `report.catalog_universe`, whose catalog sync collects only when inputs change). It also
     reported the skip-count change as unexplained, though the flight log explains it and the
     fix pass made it. The FD caught both against the code and the log.
   - Expected: the debrief prompt asks the Developer to read the flight log first.
   - Cost: a few minutes of FD verification; a risk of wrong debrief content.
   - Plugin 1.2.6.

## Recommendations
1. **Flight 3 selects on files, or on a union with the code match, and has a rule for the 35%
   `missing`.** Description rank alone misses function-level targets (history-set function
   recall@100 is 0%).
2. **Before Flight 3 builds on this flight, give the selection layer a non-CLI API.**
   - Freshness through `freshness.status`, not `catalog_cli.annotate`.
   - `search.rank` accepting a candidate set.
   - Status constants rather than strings.
   - One backend reused across many queries.

   Make these Flight 3 design decisions.
3. **Add a standard-gate rule for `scripts/test_history/**`** so a change there stops costing a
   full browser run (squawk 0491).
4. **Document the catalog's invalidation table** (sync inputs, the freshness key, the
   description version) in agents.md the next time the catalog changes. Consider one header
   version.
5. **Fix the isolation test's environment sensitivity** (squawk 0490) and make the
   `MAX_STEPS` fallback countable (squawk 0492).

## Action Items
- [ ] Flight 3 planning: file-level or union selection, the `missing` rule, and a non-CLI
      catalog, freshness and search API (Recommendations 1 and 2)
- [ ] Isolation test fails when `THE_ONE_TEST_HISTORY_DIR` is exported: squawk 0490
- [ ] Standard-gate rule for `scripts/test_history/**`: squawk 0491
- [ ] `aliases.canonical`'s `MAX_STEPS` identity fallback is silent: squawk 0492
- [ ] Catalog invalidation table in agents.md (with the next catalog change; Recommendation 4)
- [ ] Split `tests/test_test_history_catalog.py` (781 lines) before its next addition
