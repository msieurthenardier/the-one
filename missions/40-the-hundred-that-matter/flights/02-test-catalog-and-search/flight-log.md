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

---

## Leg Progress

---

## Decisions

---

## Deviations

---

## Anomalies
