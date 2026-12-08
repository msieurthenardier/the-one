# Flight: Cheaper Startup

**Status**: completed
**Mission**: [A Ten-Minute Gate](../../mission.md)

## Contributing to Criteria

- [ ] **The full suite is faster.** This flight takes most of server startup off each flow
  test's critical path. Flight 4's closing quiet gate measures the criterion itself.
- [ ] **The standard gate finishes in about 10 minutes for ordinary changes.** Startup is also
  the floor of every selected run (Flight 1 debrief, Recommendation 2).
- [ ] **Cheaper startup keeps tests independent.** It holds by construction: every test still
  gets its own server process and data directory. The flight proves this with unit tests and
  a passing full run.

---

## Pre-Flight

### Objective

Hide most of each browser test's server startup (about 1.46 s, about 62% of a flow test's
time) behind the test before it:
- `app_clean` and `app_with_data_dir` take a warm, fresh server from a per-lane pool that
  starts spares ahead of time;
- they release finished servers without waiting for them to exit.

Tests keep their own process and data directory, so isolation is unchanged and no server-side
state needs auditing. The flight also fixes squawk 0467, retires Flight 2's shortlister, and
records Flight 2's measured facts.

### Context

- **Flight 2's findings** (`../02-less-dead-weight/flight-debrief.md`):
  - boot is about 1.46 s a test, 1.28 s to ready plus 0.18 s of teardown, about 62% of a
    flow test;
  - about 2,100 flow tests pay it;
  - the browser is already module-scoped (`tests/browser/conftest.py:394`).
- **Planning probe (2026-12-08, Flight Director).**
  - `python -c "import the_one.interfaces.web.app"` takes 1.25 to 1.43 s of wall time and
    2.0 to 2.6 s of user CPU. Startup is almost all Python import.
  - `-X importtime` puts `mcp` at about 0.48 s cumulative.
  - The host was loaded by the map recording at the time.
- **The operator's decisions (2026-12-08):**
  - a warm server pool, not shared servers with a reset, and not lazy imports;
  - split the mission's Flight 3: this flight is startup, and Flight 4 covers rebalancing,
    CI, quiet re-budgets and the closing measurement;
  - the 30-minute bar is decided after measuring;
  - retire the shortlister.
- **The design review (Architect, Opus, cycle 1) corrected the payoff model.**
  - A flow test is about 2.35 s, so its body without boot is about 0.9 s. One spare, started
    when the current test takes its own, has about 0.9 s to finish a boot of at least 1.28 s.
  - So depth 1 hides roughly 70% of boot. Depth 2 gives each spare two test bodies.
  - The probe measures both depths, and the depth is a setting.

### Open Questions

- [x] Shared server or fresh process? A fresh process, from a warm pool (operator).
- [x] Pool the module-scoped fixtures' default spawns? No.
  - Only `app_clean` and `app_with_data_dir` are pooled.
  - The module fixtures (`test_markdown.py:55`, `test_flow_provider_models_patch.py:37`,
    `test_flow_provider_ollama_pull.py:33`), `two_apps` (`test_flow_credential_wiring.py:48`)
    and `app_restartable` spawn once per module or need a fixed lifecycle, so pooling them
    saves little.
- [x] Default depth: **2** (probe, plus the operator's decision; see Prerequisites).
- [x] Does the pool hide boot under `--parallel 3`? Yes at depth 2: no wait at take, at a
  cost of about 65 ms of overlap per test (probe).

### Design Decisions

**DD1: Pool only `app_clean` and `app_with_data_dir`, without threads** (operator; revised at
design review)
- **Boundary.**
  - Only these two fixtures take from the pool. Every other spawn path is unchanged:
    - seam fixtures with `extra_env`;
    - `app_restartable`, including its first spawn;
    - the module-scoped fixtures;
    - `two_apps`;
    - direct `_spawn_app` calls.
  - Each pooled fixture keeps a literal `_spawn_app(tmp_path)` call on its pool-off branch.
    `scripts/test_map/spawners.py` finds spawners by that literal call (`:3`, `:16`, `:124`),
    and DD4 keeps it.
- **Module layout.**
  - The spawn code moves from `conftest.py` into a new `tests/browser/_app_spawn.py`. That
    covers `_spawn_app`, `_wait_for_ready`, `_teardown_proc`, `_free_port`, the credential
    write and the template seed.
  - `_spawn_app` is split into a start step (Popen) and a wait step (readiness). The squawk
    0438 order holds in both: `ready_timeout = app_ready_timeout()` comes before
    `subprocess.Popen(`.
  - `conftest.py` re-exports the moved names for its 7 importers (canonical import plus
    convenience re-export).
  - The text pins in `tests/test_browser_app_ready_timeout.py:46-60` move to the new module
    in the same leg.
  - `tests/browser/_app_pool.py` holds the pool, and imports `_app_spawn`, not `conftest`.
- **No threads.**
  - `_credential_registry.credential_for` iterates a plain dict, and an autouse fixture swaps
    `httpx.Client.send` per test (`tests/conftest.py:683-697`), while `_wait_for_ready` uses
    httpx.
  - So everything runs on the main thread:
    - at a take, the pool hands over the oldest spare. It waits for that spare's readiness if
      it is not ready yet, with the same timeout and diagnostics;
    - it registers the credential;
    - it then starts a new spare with `Popen`, which takes milliseconds, to refill to the
      depth.
  - If a spare is dead at take, the pool falls back to one direct `_spawn_app` and logs it,
    so a pool fault is not blamed on an unrelated test.
- **The spare's data directory and port are its own.**
  - The directory lives under a session temp root (`tmp_path_factory`), not the test's
    `tmp_path`.
  - The port is chosen when the spare is spawned. Each lane has its own network namespace
    (`run-tests.sh:813`), so ports cannot collide between lanes.
- **Release** (new, pooled fixtures only).
  - `release(proc)` sends SIGTERM and parks the process on a dying list.
  - At each take and each release, the list is polled. A process past 10 s is SIGKILLed,
    with `recording.note_killed()`.
  - The list is drained at session finish, which prints a kill count.
  - `_teardown_proc` stays synchronous for every other caller. `RestartableApp.restart`
    (`conftest.py:595-602`) rebinds the same port, and
    `test_flow_chats_list_search_timing.py:85` writes to SQLite after teardown.
- **When spares start.**
  - The first spare starts at collection finish, and only if some collected item requests a
    pooled fixture, directly or through a fixture built on it.
  - A spare is refilled only while later items still request one.
- **The environment.** A spare inherits `os.environ` at its spawn, during an earlier test.
  - The only environment write in `tests/browser/` is `conftest.py:122`, in
    `pytest_configure`, before any spawn.
  - A guard test (an AST check for `setenv` and `os.environ` writes in `tests/browser/`)
    keeps it that way.
- **Settings and off switches.**
  - `THE_ONE_TEST_APP_POOL=<depth>` sets the depth; `0` disables the pool. The default is
    **2** (probe and operator, 2026-12-08).
  - The pool is also off whenever `THE_ONE_TEST_MAP_RAW` is set. The recorder keys a
    server's data by the test or file current at spawn, so map recording, in both grains,
    keeps today's direct spawns.
- **Processes.** A spare is a child of the lane's pytest, so it stays in the lane's `setsid`
  group (`run-tests.sh:813-818`). The parallel cleanup's group kill reaps it on an interrupt.
  Avoid `preexec_fn`, which disables `Popen`'s fast vfork path.
- **Harness.** Add `_app_spawn.py` and `_app_pool.py` to `scripts/test_map/rules.py` HARNESS,
  and to the module-size guard's harness list.

**DD2: Independence holds by construction, and is proven** (mission criterion)
- Unit tests, with a fake `Popen` and no browser, pin these:
  - a server is never handed out twice;
  - a data directory is never reused;
  - only the two pooled fixtures take from the pool;
  - `=0` and the `RAW` rule turn it off;
  - the dead-spare fallback;
  - the dying list kills after 10 s;
  - `spawners.derive` still includes a file that uses only `app_clean`.
- The full `--parallel 3` browser run with the pool on must pass. That is the harness
  change's own gate, and the selector would pick FULL anyway.

**DD3: Squawk 0467 gets a bounded wait, with its cause recorded**
- The design review found that the squawk's "read before the fill exists" does not match the
  code.
  - The test seeds the fill with a committed sync `sqlite3` insert (`seeders.py:812-850`)
    before `_view` runs (`test_flow_gleepglorp_fill_provider.py:231-238`).
  - The read goes through the server's shared aiosqlite connection in WAL mode
    (`db/connection.py:57`). A stale snapshot inside an open transaction is a plausible
    cause, and that would be a product-side defect.
- **Leg 1:**
  - give `_view` a bounded poll (`test_flow_gleepglorp_fill.py:542`) with a clear failure
    message;
  - write the evidence for the cause into the squawk, from reading the code; a forced-delay
    reproduction is not required;
  - if the evidence points at the product connection, log a new squawk for it. This flight
    makes no product change (DD7).
- Squawk 0467 is completed with the wait as its corrective action.

**DD4: Retire the shortlister; keep the recorder and the baseline** (operator, 2026-12-08)
- These are removed:
  - `scripts/test_map/redundancy.py`;
  - `tests/test_test_map_redundancy.py`;
  - the `redundancy` subcommand (`__main__.py:74-90`, `:229-236`);
  - `store.py`'s `SHORTLIST_NAME` and `shortlist_path` (`:48`, `:59-60`);
  - CLAUDE.md:63's mention of the shortlist;
  - `the_one/agents.md` :3732 (the heading), :3739-3741 (the shortlister's lines).
- These are kept:
  - the per-test recorder and builder (`per_test.py`, `record_per_test.py`, `grain.py`,
    `spawners.py`);
  - `make test-map-per-test`;
  - `baseline.py`;
  - `--durations-from`.
- The local `shortlist-f2.json` in the git common dir is left alone. It is uncommitted.

**DD5: Measurement**
- **Before:** Flight 1's closing `gate-full`, 2,879 s at load 0.65, with its per-test
  baseline (`baseline-f1.json`).
- **After:** Leg 2's full pool-on `--parallel 3` run.
  - **Per-lane walls and the total are primary.** Spawn CPU now hides between tests, and the
    first test of each lane pays a full spawn, so per-test junit sums understate the true
    cost.
  - Per-test sums for flow files, against the baseline, are secondary. Junit times include
    every phase on both sides.
- These are reference-grade unless the load is below about 1.0. Flight 4's closing quiet gate
  is the criterion reading.
- The selector's map durations come from pool-off recording runs, so Flight 4's timing
  readings use `--durations-from` with the pool-on junit.

**DD6: Flight 2's facts go into `the_one/agents.md`** (Flight 2 debrief, Recommendation 4)
- boot 1.46 s, and a 62% boot share;
- startup is almost all import time;
- coverage does not discriminate UI tests;
- merging was measured and dropped at 2 to 3% of a full run;
- the per-block reset recipe and its 0.1 s cost;
- pytest 9 subtests double-count in junit;
- the probe's depth results.

**DD7: No product changes.** Lazy imports were not chosen, and `the_one/` is untouched. Note
for readers: a spare has already finished its startup tasks before its test begins. Those are
the sandbox warm-up (`app.py:314`) and the purge and catalog catch-ups (`:364-372`).

### Citation Audit

Corrected at design review (2026-12-08):

| Citation | Status |
|---|---|
| `tests/browser/conftest.py::_spawn_app` :229-326: fresh port and data dir, template seed, credential written before `Popen`, `os.environ.copy()`, readiness wait, registration unless reuse | verified |
| `conftest.py::_teardown_proc` :329-336: synchronous SIGTERM, 10 s wait, then kill with `note_killed` | verified |
| `conftest.py::app_clean` :340, `app_with_data_dir` :358, `RestartableApp.restart` :595-602, `app_restartable` :605-607 | verified |
| `conftest.py` 782 lines; `conftest.py:122`, the only `os.environ` write in `tests/browser/` | verified (review) |
| `tests/test_browser_app_ready_timeout.py:46-60` text pins on `_spawn_app` | verified (review) |
| `tests/conftest.py:683-697`, the autouse `httpx.Client.send` swap | verified (review) |
| `scripts/test_map/spawners.py:3,16,124`, spawners found by a literal `_spawn_app` call | verified (review) |
| `scripts/test_map/rules.py:92-103` HARNESS | verified (review) |
| `run-tests.sh:813-818`, a per-lane `unshare -rn` plus `setsid` group | verified (review) |
| No browser test passes `seed_db=False`. 3 test files pass `extra_env` and 7 call `_spawn_app` directly; the earlier counts included conftest | corrected |
| `test_flow_gleepglorp_fill.py:542` `_view`; `seeders.py:812-850`; `test_flow_gleepglorp_fill_provider.py:231-238` | verified (review) |

### Prerequisites

- [x] The selector's map rebuilt on `main` at `8203c985` (`make test-map`, exit 0, 54 min;
  `show` reports `8203c985`).
  Recording keeps the pool off, so the map stays valid after this flight.
- [x] **The pool premise probe: run 2026-12-08, operator decision "Proceed, depth 2".**
  Results:
  - 90 iterations; start load 0.91, end load 8.06; 20 cores;
  - spare time-to-ready: median 1.505 s, p90 1.547 s;
  - wait at take, depth 1: median 0.425 s at the median body (1.08 s), and 0.735 s at the
    p25 body (0.77 s);
  - wait at take, depth 2: median 0.000 s at both, p90 at most 0.007 s;
  - the stand-in's work slowed by 13.9%, from 0.466 s to 0.531 s, about 65 ms per test.
    That misses the 10% bar.
  - The operator accepted the overlap cost: about 1.4 s is saved per test, which is about
    95% of boot. **The default depth is 2.** Leg 2's full run measures the real lane walls.

  The probe as planned:
  - **Pinned before the result is trusted:**
    - `nproc` 20, and a 1-minute load below 1.0 at start, with no other test process;
    - `.venv/bin/python`, with `THE_ONE_TEST_MAP_RAW` unset;
    - warm `.pyc` files, with warm-up iterations discarded;
    - scratch data dirs under `$HOME`;
    - each simulated lane inside its own `unshare -rn`, as `THE_ONE_TEST_NETNS` does.
  - **Design:**
    - 3 lane processes, each running about 30 iterations;
    - each iteration has a ready server A, started with the harness's `server_command` and
      readiness wait;
    - a real stand-in test runs against A: headless Chromium does the handoff, loads
      `#chats`, and idles to a body of about 0.9 s (the post-pool body median from
      `baseline-f1.json`);
    - on alternate iterations, a spare B is started with `Popen` when the stand-in starts.
      Pairing on alternate iterations cancels load drift;
    - each lane is run once at depth 1 and once at depth 2.
  - **Recorded:**
    - B's time to ready;
    - the stand-in's duration with and without B;
    - the implied wait at take for depth 1 and depth 2.
  - **Pass:**
    - at the chosen depth, the median wait at take is under about 0.3 s;
    - the stand-in slows by under about 10%.

    The default depth is the smaller depth that passes. If neither passes, DD1 goes back to
    the operator.

### Pre-Flight Checklist
- [x] All open questions resolved, except the depth and the premise, which the probe settles
- [x] Design decisions documented
- [x] Citation Audit complete, and corrected at design review
- [x] Prerequisites verified (the map rebuild; the probe, with the operator's decision)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach

1. **Leg 1 (`groundwork`):**
   - squawk 0467's wait and cause (DD3);
   - retire the shortlister (DD4);
   - add Flight 2's facts to `the_one/agents.md` (DD6, with the probe's results).
   - **Gate:** deleting `scripts/test_map/redundancy.py` is a harness path, so `make gate`
     would pick FULL. The Flight Director's decision: Leg 1 closes on `make test-unit` plus
     the `gleepglorp-fill` and `gleepglorp-kinds` lanes, which are also the 0467 evidence.
     Leg 2's full run gates both legs, because the flight commits once.
2. **Leg 2 (`warm-pool`):**
   - the `_app_spawn.py` move with re-exports and moved pins;
   - the `_app_pool.py` pool and its release path;
   - the two fixture changes;
   - the environment guard and the unit tests (DD1, DD2);
   - the HARNESS and size-guard entries;
   - docs: `the_one/agents.md` gains a "Warm app pool" section, and CLAUDE.md's Testing
     section gains one line on `THE_ONE_TEST_APP_POOL`;
   - the full pool-on `--parallel 3` run, as gate and measurement (DD5).

### Checkpoints
- [x] The probe passes, and the depth is chosen, before Leg 2 is designed (depth 2, by the
  operator's decision)
- [x] The 0467 wait, the shortlister's removal and the agents.md facts land, with the unit
  tier green (Leg 1)
- [x] The pool's unit tests and the environment guard pass (Leg 2)
- [x] The full pool-on run passes, with lane walls and the total against Flight 1 in the
  flight log (Leg 2)

### Adaptation Criteria

**Divert if**:
- the probe fails at both depths. Go back to the operator: lazy imports or shared servers;
- the full pool-on run shows new failures that pass with `THE_ONE_TEST_APP_POOL=0`. That
  means a hidden dependency on spawn timing. Find and fix each, or report a class of them to
  the operator.

**Acceptable variations**:
- A depth of 3, if the probe shows depth 2 just misses and memory allows.
- Leaving `app_with_data_dir` out of the pool, if a user of it needs data-dir setup before
  spawn.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `groundwork` - Squawk 0467's wait and recorded cause, the shortlister retired, and
  Flight 2's measured facts in `the_one/agents.md`.
- [x] `warm-pool` - The spawn-module move, the warm app pool for `app_clean` and
  `app_with_data_dir` with a thread-free take and release, the environment guard, unit tests
  and docs, and the full pool-on run as gate and measurement.

---

## Post-Flight

### Completion Checklist
- [x] All legs completed
- [ ] Code merged
- [x] Tests passing: the unit tier and the full pool-on browser run
- [x] Documentation updated (`the_one/agents.md`, CLAUDE.md Testing)
- [x] Squawk 0467 completed (and product squawk 0481 logged for its suspected cause)

### Verification
- The pool's unit tests and the environment guard (DD2).
- The full pool-on run passes, with lane walls and the total against Flight 1 (DD5).
- The pool's off switches are pinned by unit tests, not by a lane run.
