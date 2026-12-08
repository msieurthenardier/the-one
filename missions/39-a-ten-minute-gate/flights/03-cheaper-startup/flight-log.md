# Flight Log: Cheaper Startup

**Flight**: [Cheaper Startup](flight.md)

## Summary

*(written as the flight progresses)*

## Leg Progress

*(one entry per leg)*

## Decisions

- **2026-12-08, the operator, at planning:**
  - a warm server pool, rather than a shared server with a reset, or lazy imports;
  - split the mission's Flight 3: this flight is startup, and Flight 4 is rebalancing, CI,
    quiet re-budgets and the closing measurement;
  - the 30-minute bar is decided after measuring;
  - retire the shortlister.
- **2026-12-08, the operator, after the probe: "Proceed, depth 2".**
  - At depth 2 the wait at take was zero.
  - A background spawn slowed the running test's work by 13.9% (about 65 ms), against a
    planned 10% bar. The operator accepted that cost, because the net saving is about 1.4 s
    per test.

## Flight Director Notes

- **2026-12-08: planning.**
  - Branch `flight/03-cheaper-startup` from `main` at `8203c985` (Flight 2's merge).
  - The selector's map rebuild (`make test-map`) started 07:22 on `main`. Nothing is
    committed until it finishes, because the recorder stamps HEAD at build.
- **Planning probe** (the Flight 2 debrief's Methodology Observation 1: probe the premise
  first).
  - `import the_one.interfaces.web.app` takes 1.25 to 1.43 s of wall time, which is about
    the whole 1.46 s boot. `mcp` is about 0.48 s cumulative.
  - The probe ran during the map recording, so its numbers are loaded-host.
  - The pool premise probe, background-spawn overlap under three lanes, is a prerequisite.
    It runs after the rebuild.
- **Design review (Architect, Opus), cycle 1: approve with changes.** All findings applied:
  - High:
    - the payoff model: a flow test body is about 0.9 s, so depth 1 hides about 70% of
      boot. The probe now measures depths 1 and 2 against post-pool body times, and the
      depth is a setting;
    - the pool boundary: pool only `app_clean` and `app_with_data_dir`, keeping their
      literal `_spawn_app` calls for `spawners.py`. A new background `release()` is for
      those two only, and `_teardown_proc` stays synchronous (restart and
      SQLite-after-teardown depend on it).
  - Medium:
    - the spawn code moves to `_app_spawn.py` with re-exports, and the 0438 text pins move
      with it;
    - the design has no threads (the registry is a plain dict, and there is an autouse httpx
      swap);
    - squawk 0467's diagnosis does not match the code (a committed sync insert before the
      read). It gets a bounded wait, with the suspected product-side cause recorded;
    - Leg 1's gate is a recorded override;
    - the probe's environment and design are pinned.
  - Low:
    - the full DD4 removal list;
    - the HARNESS and size-guard entries;
    - the off switches proven by unit tests;
    - citation corrections;
    - the environment audit is now a guard test.
  - Suggestions taken:
    - spares start only when a pooled fixture is collected;
    - a dead spare falls back to a direct spawn;
    - a kill count is printed;
    - no `preexec_fn`.
  - Answers: depth from the probe; module-scoped fixtures left direct; 0467's cause is
    recorded, with a product squawk if it is product-side.
  - No second cycle: the fixes refine the mechanism within the operator's chosen approach,
    and the probe gates Leg 2's design.
- **The map rebuild on `main` passed** (Flight 2 merge, 08:16): exit 0 after 54 min 13 s.
  `show` reports commit `8203c985`, which satisfies the first prerequisite.
- **The pool premise probe** (scratchpad `probe/probe_pool.py`, `probe/summarize.py`,
  `probe/run.log`).
  - Setup: 3 lanes, each in `unshare -rn`, with 30 iterations plus 2 discarded warm-up
    iterations each. Each iteration ran a real Chromium stand-in (handoff and `#chats`)
    padded to the median body of 1.08 s, with a spare on alternate iterations.
  - Started at load 0.91 (it waited for a quiet host).
  - Results:
    - a spare is ready in a median 1.505 s (p90 1.547 s);
    - at depth 1 the wait at take is a median 0.425 s;
    - at depth 2 it is 0.000 s;
    - the stand-in slowed by +13.9% (0.466 s to 0.531 s).
  - The wait criterion passed at depth 2, and the slowdown criterion missed (10% bar). This
    went to the operator, who chose depth 2.
  - The probe measured a single concurrent spare. At depth 2, two spares can boot at once,
    so Leg 2's full run is the real reading.
- **Reconnaissance of Flight 2 debrief items:**

  | Item | Classification | Evidence | Action |
  |---|---|---|---|
  | Rec 1: server reuse | superseded | the operator chose a warm pool | DD1 |
  | Rec 1: fix squawk 0467 first | confirmed-live | `squawks/0467-…` status open; `test_flow_gleepglorp_fill.py:542` | DD3, Leg 1 |
  | Rec 2: independence evidence | partially satisfied by design | a fresh process per test | DD2 |
  | Rec 3: the shortlister | confirmed-live | `scripts/test_map/redundancy.py` present | DD4, retire |
  | Rec 4: agents.md facts | confirmed-live | not yet in `the_one/agents.md` | DD6, Leg 1 |
  | Rec 5: stale mission lines, split | confirmed-live | `mission.md` Flight 2 and 30-min lines | Flight Director edits `mission.md` at planning |
