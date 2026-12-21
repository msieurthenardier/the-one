# Flight Log: Gates without the test map

**Flight**: [Gates without the test map](flight.md)

## Summary
Charter agreed 2026-12-21 (operator: "yes, create sortie 32"). Status `planning`; flight design next.

### Flight Director Notes
- **Origin, 2026-12-21.** After the v1.6.0 tag the operator approved the map rebuilds, then said "lets stop using the test map" while they ran. `make test-map` had already finished (exit 0, 26 lanes, Chromium only, map written at `318d4825`); `make test-map-per-test` was stopped after about 52 minutes by its Developer's own task id, and its store was not rewritten. It left `.git/the-one-test-map/raw-pertest-20261221-162235-o13dcbzu`, which is left on disk (charter constraint).
- **Scope chosen by the operator:** "Sortie: doodlebug picks", over "stop rebuilding only" and "remove it entirely".
- **Qualified as a sortie:** one outcome (the gate picks without a map, nothing to rebuild); one cluster of decisions (how the gate picks, what is kept and what goes); one flight (about two legs); no new subsystem (mostly removal). No active mission covers it.
- **Overlap check:** sortie 25 ("The hundred that matter") still reads `ready`, but its work was carried into Mission 40; its stale status is bookkeeping, not a dependency of this sortie. Sortie 12 (`planning`) is unrelated.
- **Worktree.** Planned in its own worktree, `/home/cprch/projects/the-one-sortie-32`, on branch `sortie/32-gates-without-the-test-map` from `main` at `318d4825`, because another session is working squawk 0535 in the main checkout.
- **What the first read showed** (Flight Director, before design): `scripts/test_map` (about 4,580 lines) mixes the map (record, build, store, per-test, usage, most of select) with helpers the gate still needs (`testfiles` and `floor`, `shell_lanes`, `diff`, `rules`, `spawners`, `baseline.node_id`). `scripts/test_history` modules that read the map: `freshness`, `code_match`, `survey`, `replay`, `classify`, `common`, `record`. The floor runs only the area entries a change "reaches" (a breadth from per-test data); without the map it runs every area entry, and its size against the 100 is measured at design.

## Leg Progress

---

## Decisions

---

## Deviations

---

## Anomalies
