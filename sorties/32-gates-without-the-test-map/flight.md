# Sortie: Gates without the test map

**Status**: planning

## Charter

### Outcome
`make gate` chooses its browser tests without a test map, so there is nothing to rebuild after a mission.

### Why Now
Each map rebuild loads the host for about an hour, and there are two (`make test-map` and `make test-map-per-test`): the pair run after the v1.6.0 release on 2026-12-21 took close to two hours before the operator stopped the second. Since sortie 31, doodlebug already ranks the gate's picks. Operator decision, 2026-12-21: "lets stop using the test map", then the scope "Sortie: doodlebug picks" (the gate picks the floor, then the change's own edited tests, then doodlebug's ranking; the floor is kept).

### Success Criteria
- [ ] **The gate picks without the map.** `make gate` picks the floor, then the change's own edited tests, then doodlebug's ranking, up to 100. It reads no map and no per-test store. If doodlebug is missing, it still runs (floor and edited tests) and says which picker it used.
- [ ] **The map is retired.** `make test-map`, `make test-map-per-test` and the map's record and store code are gone. No code under `scripts/` or `tests/` reads `.git/the-one-test-map/`.
- [ ] **The fallback still works.** The floor-only fallback runs when selection fails, as it does today.
- [ ] **The docs match.** CLAUDE.md and `the_one/agents.md` no longer describe the map or its rebuild rule, and test history still records each run's failures.

### Constraints
- The 100-test cap stays.
- doodlebug itself is not changed.
- Nothing under `the_one/` changes, except documentation in `the_one/agents.md`.
- `make gate-release` is unchanged.
- The gate keeps its `capped:` and `left out:` lines and its doodlebug records.
- The map files already on disk (`.git/the-one-test-map/`) are left alone; after landing, deleting them is the operator's call.

---

## Pre-Flight

### Objective
*To be written at flight design.*

### Open Questions
*To be written at flight design.*

### Design Decisions
*To be written at flight design.*

### Prerequisites
*To be written at flight design.*

---

## Legs
*To be written at flight design.*
