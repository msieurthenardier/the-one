# Flight Log: Cheaper Startup

**Flight**: [Cheaper Startup](flight.md)

## Summary

The flight landed on 2026-12-08, with both legs completed.
- **The warm app pool** (depth 2) takes server startup off the critical path for
  `app_clean` and `app_with_data_dir`.
- **The full pool-on `--parallel 3` run** passed: 2,074 s against Flight 1's 2,879 s (-28%),
  reference-grade at load 0.79. Flow per-test sums fell 30%.
- **Squawk 0467** is completed with a bounded wait. Its suspected product-side cause is
  logged as squawk 0481.
- **The shortlister** is retired.
- **Squawk 0482** logs the Reviewer's non-blocking note: `take` leaks its claimed server if
  the refill raises.

## Leg Progress

### groundwork

- **Landed 2026-12-08.** No commit (the flight commits once).
- **Shortlister retired** (`git rm` of `scripts/test_map/redundancy.py` and
  `tests/test_test_map_redundancy.py`): `cmd_redundancy` and its parser removed from
  `scripts/test_map/__main__.py`; `SHORTLIST_NAME` and `shortlist_path` removed from
  `store.py`; CLAUDE.md:63 reworded. `the_one/agents.md`: "Per-test usage" re-titled, the
  shortlister bullet replaced and the store/baseline lines cleaned, and the new subsection
  "Measured startup and redundancy facts (M39 F2, F3)" added. The grep finds only that
  subsection's title.
- **Squawk 0467 completed.** `_view` polls every 0.1 s for up to 5 s, then raises naming the
  fill id, the session and the ids seen. Cause finding: the design review's reading is right,
  the test commits a sync insert before the read, so the race is not "read before the fill
  exists". Suspected product-side cause: a read on the server's shared aiosqlite connection
  inside another task's open implicit transaction sees an older WAL snapshot. Not
  reproduced. Logged as **squawk 0481** (routine, open); no product change.
- **Verification** (NETNS, one after the other): `gleepglorp-fill` 45 passed (114 s);
  `gleepglorp-kinds` 102 passed (292 s); `make test-unit` 13188 passed, 15 skipped; ruff
  check and format clean; `test_map show` and `backtest` run, with no replay (a) miss; the
  `test_map` CLI has no `redundancy` subcommand; `make -n test-map-per-test` shows the
  recorder command.

### warm-pool

- **Built.** `tests/browser/_app_spawn.py` (spawn path moved from conftest; `start_app` +
  `wait_app` + `_spawn_app`; re-exported from conftest), `tests/browser/_app_pool.py` (no
  threads; `Pool` class with injectable start/wait/spawn/clock; module `configure`, `take`,
  `release`, `finish`), the two fixtures with a pool branch and a literal pool-off branch,
  `tests/test_browser_app_pool.py` (28 tests), `tests/test_browser_env_writes.py` (guard),
  moved pins (`test_browser_app_ready_timeout.py`, `test_test_map.py`), HARNESS and
  `_harness_sizes` entries, docs (agents.md "Warm app pool (M39 F3)", CLAUDE.md line). conftest
  is 609 lines (was 782). Small deviation: `take(tmp_path)` and `release(proc, base_url)` take
  the test's `tmp_path` (so a direct spawn uses it as today) and the base URL (to unregister).
- **Falsifications (all failed as expected, then restored by editing):** 0438 order (moved
  `ready_timeout` after `Popen`: 1 failure); no-double-hand-out (peek instead of pop: 6
  failures); RAW-disables (removed the check: 1 failure); dead-spare fallback (disabled the
  `poll()` check: 1 failure). The env guard flags `monkeypatch.setenv` in a scratch source.
- **Lane runs:** `settings-tools` pool-off 174 passed (234 s); `chats-widgets` pool-on 32
  passed, `started=32 taken=32 direct=0`.
- **Full pool-on run** (`--parallel 3`, `THE_ONE_TEST_NETNS=1`): `PARALLEL_RESULT rc=0
  total=2074s lanes=26 failed=-`, 5,468 tests, no failures, no flakes. Load 0.79 at start
  (5-minute 1.59); at end 2.47 (5-minute 7.10: the run itself, three Chromium lanes), so
  reference-grade, not a quiet reading. Flight 1's closing gate was 2,879 s: **-805 s, -28%**.
- **Pool summary, summed over 23 lanes that use it:** started 2,155, taken 2,155, direct 3
  (all in `shared`, a dynamic `getfixturevalue` user), fallbacks 0, kills 0; every lane's peak
  was 2 spares (about 6 idle spares host-wide). RSS of spares not read. The 3 contracts lanes
  without a summary line use no pooled fixture.
- **Lane walls (s), now vs Flight 1:** contracts-controls 582 (451), layout 513 (621),
  routing 338 (584), agents 337 (583), agent-tabs 332 (549), chats 303 (413), library 259
  (389), knowledge 245 (319), contracts-widget 239 (232), contracts-overlay 236 (226),
  chats-transcript 232 (432), providers 221 (369), shared 215 (360), settings 206 (335),
  gleepglorp-kinds 201 (338), mcp-connection 196 (315), agent-routines 186 (287), mcp 182
  (312), chats-list 178 (184), connectors 169 (170), settings-tools 139 (266),
  gleepglorp-chat 137 (231), chats-widgets 135 (175), contracts-chat 126 (115),
  contracts-widget-lifecycle 96 (101), gleepglorp-fill 67 (132). The lanes that spawn no pooled
  server (contracts-*) are flat or a little slower under load; contracts-controls is now the
  longest lane, so it sets the parallel floor.
- **Junit sums vs `baseline-f1.json`:** all browser tests 5,994 s now vs 7,881 s (-24%); flow
  files 4,070 s vs 5,798 s (-30%). Secondary reading: per-test junit includes setup, and the
  first test of each lane pays a full spawn.
- **Unit tier:** `THE_ONE_TEST_NETNS=1 make test-unit` 13,219 passed, 15 skipped; ruff check
  and format clean.
- **Not run:** a pool-off full run (no failure appeared pool-on, so no pool-versus-off
  comparison was needed).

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
- **2026-12-08: execution started.** ATC, with the operator's authority, gave the go-ahead
  after the operator's "Proceed, depth 2". The flight is `in-flight`.
- **Leg 1 (`groundwork`) risk tier: low.** No design review, for these reasons:
  - the shortlister's removal is fully enumerated by the flight design review;
  - the 0467 change is a test-side wait;
  - the docs are additive;
  - no product code and no shared interface with live consumers are touched.

  The flight-end Reviewer covers the code. The gate decision is recorded in the leg: two
  lanes plus the unit tier, because Leg 2's full run gates both legs.
- **Leg 2 (`warm-pool`) risk tier: high.** It is a harness change that every browser test
  goes through, it changes a shared interface (`_spawn_app`, which moves and is re-exported
  for 23 importers), and it changes process lifecycle. It was designed while Leg 1 ran, and
  gets a Developer design review.
- **Leg 2 design review (Developer, Sonnet), cycle 1: approve with changes.** All applied.
  - High:
    - a second pin moves: `tests/test_test_map.py:67-70`, the `wrap_server` call;
    - the 0438 pins are spelled out for `start_app` and `wait_app`, with one falsification.
  - Medium:
    - no spares under `--collect-only`;
    - demand is an estimate. It overcounts the local `app_clean` override and runtime
      skips, and undercounts dynamic `getfixturevalue` users. A take with no spare does a
      direct spawn counted apart from fallbacks, and demand is clamped at 0;
    - the `tmp_path` assumption is checked and recorded;
    - `_harness_sizes` needs an explicit append.
  - Low:
    - the environment is frozen at spawn, and documented;
    - an off-path lane run after the fixture change, plus a source pin on the literal
      `_spawn_app(tmp_path)`.
  - Suggestions taken:
    - the session root comes from `config._tmp_path_factory`, created lazily;
    - `finish()` is a no-op when nothing was configured;
    - peak spares are recorded;
    - the free-port window is noted.
  - Answers:
    - `take()` checks `proc.poll()` before handing out a spare;
    - a server that will not exit is counted and killed, not failed, as today.
  - **No second cycle:** every fix is a stated rule or a pin within the reviewed design. No
    mechanism changed. The leg is `ready`.
- **Leg 1 signalled `[LAND:leg]`; this is 1 of 2 legs.**
  - The Developer's report matches the working tree:
    - the leg is `landed`;
    - squawk 0467 is `completed`, with its sign-off pending the flight's commit;
    - new squawk 0481, `routine` and open, records the suspected stale-snapshot read on the
      shared connection. It was logged, not fixed (DD7).
  - At ATC's request, a draft PR was opened at this point, on the plan commit. Leg 1's code
    stays uncommitted until the flight-end review.
  - Leg 2 implementation was spawned next.
- **Leg 2 signalled `[LAND:leg]`; this is 2 of 2 legs.**
  - The full pool-on `--parallel 3` run passed:
    - rc 0, 2,074 s total, against Flight 1's 2,879 s, which is -28%;
    - load 0.79 at start, so the reading is reference-grade;
    - pool counts: 2,155 taken, 3 direct, 0 fallbacks, 0 kills.
  - That run is the flight's gate. The selector picks FULL for harness paths, and this run is
    a FULL run of the same tree, so the standard gate is satisfied.
- **Flight review, Reviewer tier: Sonnet.** The diff moves the harness's credential write and
  registry wiring (`_write_credential`, register and unregister at take and release), so it
  counts as credential surface.
- **Flight review, cycle 1: `[HANDOFF:confirmed]`** (Sonnet). It checked ruff, 76 targeted
  unit tests, and a collect-only run of 5,468 tests. It left two non-blocking notes:
  1. `Pool.take` calls `fill()` after `_claim`, so a raising refill leaks the claimed server
     and credential until `finish()`. Logged as squawk 0482 (routine, open). It was not
     fixed here: a fix pass on a harness path means another FULL run for an unobserved path
     (0 fallbacks and 0 kills in 2,155 takes).
  2. Idle spares' pipes are unread, as with direct spawns today. That is harmless at depth
     2, and needs no action.

  Both legs are `completed`, squawk 0467's sign-off is filled in, and the flight is
  `landed`.
- **Debrief** (requested by ATC; `flight-debrief.md`).
  - Crew: Developer (Sonnet) and Architect (Sonnet), both read-only.
  - Test metrics reuse the flight's gate, with no fresh run, by ATC's instruction. They are
    reference-grade (load 0.79).
  - Main finding: the suite is throughput-bound, with lanes packed at about 98%, so Flight
    4 should cut summed lane time rather than rebalance.
  - One correction to the Architect's input: the spare data dir sitting outside `tmp_path`
    *was* called out. It is Leg 2's "checked assumption".
  - Flight Director bookkeeping (operator rule):
    - no new squawks: the follow-ups are Flight 4 scope, or already squawks 0481 and 0482;
    - the flight is marked `completed`.
- **Reconnaissance of Flight 2 debrief items:**

  | Item | Classification | Evidence | Action |
  |---|---|---|---|
  | Rec 1: server reuse | superseded | the operator chose a warm pool | DD1 |
  | Rec 1: fix squawk 0467 first | confirmed-live | `squawks/0467-…` status open; `test_flow_gleepglorp_fill.py:542` | DD3, Leg 1 |
  | Rec 2: independence evidence | partially satisfied by design | a fresh process per test | DD2 |
  | Rec 3: the shortlister | confirmed-live | `scripts/test_map/redundancy.py` present | DD4, retire |
  | Rec 4: agents.md facts | confirmed-live | not yet in `the_one/agents.md` | DD6, Leg 1 |
  | Rec 5: stale mission lines, split | confirmed-live | `mission.md` Flight 2 and 30-min lines | Flight Director edits `mission.md` at planning |
