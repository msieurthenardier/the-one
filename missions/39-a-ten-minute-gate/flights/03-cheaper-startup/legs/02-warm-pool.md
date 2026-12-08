# Leg: warm-pool

**Status**: completed
**Flight**: [Cheaper Startup](../flight.md)

## Objective

Take server startup off the critical path of every test that uses `app_clean` or
`app_with_data_dir`:
- a per-lane pool keeps two fresh servers booting ahead of need, without threads;
- the two fixtures take from it, and release finished servers without waiting;
- every test still gets its own process and data directory.

Prove it with unit tests and one full pool-on `--parallel 3` run, which is the gate and the
measurement.

## Context

- Flight DD1 (the boundary, the module layout, no threads, data dir and port, release,
  when spares start, the environment, settings, processes, harness), DD2 (independence),
  DD5 (measurement) and DD7. Read them in `flight.md`.
- **The probe** (flight Prerequisites): a spare is ready in a median 1.505 s under 3 lanes.
  At depth 2 the wait at take is 0; a background spawn adds about 65 ms to a running test.
  The operator chose **depth 2** as the default.
- **Leg 1** (`groundwork`) retires the shortlister and fixes 0467's `_view`. It touches no
  file this leg touches, apart from `the_one/agents.md` and CLAUDE.md, in different
  sections.

## Inputs

- `tests/browser/conftest.py`:
  - imports :49-91;
  - `_free_port` :137;
  - `_wait_for_ready` :148;
  - `_write_credential` :186;
  - `_spawn_app` :229-326;
  - `_teardown_proc` :329-336;
  - `app_clean` :340, `app_with_data_dir` :358;
  - `pytest_configure` :113 (the only `os.environ` write in `tests/browser/` is :122);
  - `pytest_sessionfinish` :130;
  - `RestartableApp.restart` :595-602, `app_restartable` :605;
  - 782 lines, under the 800-line rule.
- **Importers of `browser.conftest`:** 23 browser test files. They import `_spawn_app`,
  `_teardown_proc`, `credentialed_context`, `RestartableApp`, `_seed_ollama_provider` and
  others. Every moved name stays importable from `browser.conftest`.
- `tests/test_browser_app_ready_timeout.py:40-62`: text pins sliced from
  `def _spawn_app(` in conftest's source. They cover the helper at both sites, and
  `ready_timeout = app_ready_timeout()` before `subprocess.Popen(` (squawk 0438).
- `tests/browser/_credential_registry.py`: `register`, `unregister`, `credential_for` (a
  plain dict).
- `tests/conftest.py:683-697`: the autouse `httpx.Client.send` swap.
- `scripts/test_map/spawners.py` (:3, :16, :124) finds spawners by a literal `_spawn_app`
  call.
- `scripts/test_map/rules.py:92-103` HARNESS.
- `tests/test_python_module_size.py::_harness_sizes` (:90-97).
- `scripts/run-tests.sh:813-818`: the per-lane `unshare -rn` plus `setsid` group.

## Outputs

- **`tests/browser/_app_spawn.py`** (new). It holds `_free_port`, `_wait_for_ready`,
  `_write_credential` and `_teardown_proc`, unchanged, and `_spawn_app`, now built from:
  - `start_app(tmp_path_or_root, extra_env=None, *, seed_db=True, data_dir=None, port=None, credential=None)`,
    which returns a handle (base_url, proc, credential, data_dir, ready_timeout). It does the
    mkdir, the seed, the credential and the env, and calls `ready_timeout = app_ready_timeout()`
    before `subprocess.Popen(`;
  - `wait_app(handle)`, which runs the readiness wait with the existing diagnostics on
    failure;
  - `_spawn_app(...)` = `start_app` + `wait_app` + registration unless reuse. It behaves
    exactly as today, with the same signature and return value.
- **`tests/browser/conftest.py`** imports these from `_app_spawn` and re-exports them, so
  every `from browser.conftest import _spawn_app, _teardown_proc, ...` keeps working
  (canonical import plus convenience re-export).
- **`tests/browser/_app_pool.py`** (new), with no threads:
  - `configure(session)`, called from a `pytest_collection_finish` hook.
    - It does nothing under `--collect-only` (`config.option.collectonly`).
    - It counts the collected items whose `item.fixturenames` include `app_clean` or
      `app_with_data_dir`. The closure is transitive, so it includes fixtures built on them
      and indirect parametrization. It runs after deselection, so `-k`, `-m` and node-id
      selection are already reflected.
    - If any items count, and the pool is enabled, it starts spares up to
      `min(depth, demand)`.
    - The session root comes from `config._tmp_path_factory` (or
      `TempPathFactory.from_config`), created lazily when the first spare is needed.
  - **Demand is an estimate, not a contract** (design review).
    - Overcounts:
      - runtime skips and xfails;
      - file-local overrides of `app_clean`. `test_flow_oauth_callback_cross_site.py:47`
        defines its own `app_clean` with `extra_env`, so it is counted but never takes.
    - Undercounts: dynamic `request.getfixturevalue(...)` users (`test_flow_chat_list.py:46`,
      `test_flow_cross_area_dirty_gate.py:104,137`).
    - Rules:
      - remaining demand is clamped at 0;
      - a `take()` with no spare available, whether from zero demand or an empty pool,
        does one direct `_spawn_app`, counted as `direct` and not as a fallback;
      - an overcount costs one idle boot, which `finish()` terminates.
  - `take()`:
    - pops the oldest spare, checks `proc.poll()`, and calls `wait_app` on it;
    - registers the credential. Spares are registered only at take, never at spawn;
    - decrements the remaining demand;
    - refills with `start_app` up to `min(depth, remaining demand)`;
    - reaps the dying list.

    If the spare has exited, or is not ready (`wait_app` raises), it logs a line, terminates
    that spare, and falls back to one direct `_spawn_app`, counted as a `fallback`. It
    returns `(base_url, proc, credential, data_dir)`.
  - `release(proc)`: unregisters the credential (the caller passes the base_url), sends
    SIGTERM, and appends to the dying list. At each take and release, the list is polled. A
    process alive for over 10 s since its SIGTERM is SIGKILLed, with
    `recording.note_killed()`, and counted.
  - `finish()`, from `pytest_sessionfinish`, terminates the spares, drains the dying list
    (waiting up to 10 s each, then killing), and prints one line: spares started, taken,
    direct, fallbacks, kills, and the peak number of live spares.
    - It is a no-op when nothing was configured.
    - A server that will not exit is counted and SIGKILLed, not failed, as `_teardown_proc`
      does today (Flight Director's answer to the review).
  - **Settings:**
    - `THE_ONE_TEST_APP_POOL` is the depth: unset means 2, `0` disables, and any other
      value is an int of at least 0. A bad value fails at configure with a clear message.
    - The pool is disabled whenever `THE_ONE_TEST_MAP_RAW` is set.
  - **Spare data dirs** live under one session root, `app-pool` under the session's basetemp,
    so a failing test's debris is kept as pytest keeps it today. Each spare gets its own
    `spare-<n>/the-one-data`, never reused.
    - **Checked assumption** (design review): no test reads `tmp_path / "the-one-data"`.
      The only mention is a docstring in `test_app_spawn_credential_wiring.py:41`, which
      uses a direct `_spawn_app`.
    - A pooled test's `data_dir` is the one the fixture returns, as today.
  - **Environment:** a spare's environment is the one in place when it is spawned. The
    autouse fixtures in `tests/conftest.py` monkeypatch Python objects, not `os.environ`, and
    the guard below keeps it that way. The docs say so.
- **`app_clean` and `app_with_data_dir`:**
  - When the pool is enabled: `take`, yield, then `release`.
  - When it is disabled: the literal `_spawn_app(tmp_path)` path with `_teardown_proc`,
    as today, so `spawners.py` still finds them.
- **Guard:** `tests/test_browser_env_writes.py`, or a test beside the other browser-harness
  guards. An AST scan of `tests/browser/**/*.py` finds no `os.environ[...] =`,
  `os.environ.update`, `os.putenv` or `monkeypatch.setenv`/`delenv` except the allowlisted
  `conftest.py` `pytest_configure` write.
- **Unit tests** in `tests/test_browser_app_pool.py`, with no browser and a fake
  `start_app`/`wait_app`/`Popen`:
  - no server handed out twice;
  - no data dir reused;
  - the refill is capped at the demand, and no spare is started when nothing requests a
    pooled fixture, or under `--collect-only`;
  - a take with zero demand or an empty pool does a direct spawn, counted as `direct`, not
    `fallback`, and demand never goes below 0;
  - a spare whose `proc.poll()` is not None at take is not handed out;
  - depth parsing (unset is 2, `0` is off, bad values fail);
  - the pool is off when `THE_ONE_TEST_MAP_RAW` is set;
  - a dead spare falls back to a direct spawn;
  - the dying list kills after 10 s, with an injected clock;
  - `finish` drains everything;
  - `spawners.derive` (or its public entry) still includes a file that uses only
    `app_clean`, from a fixture repo.
- **Moved pins** (design review):
  - `tests/test_browser_app_ready_timeout.py`: `_conftest_src()` becomes a reader of
    `_app_spawn.py`.
    - `test_conftest_uses_the_helper_at_both_sites` keeps `timeout: float | None = None`
      and `timeout=15.0 not in src` against `_app_spawn.py`, because `_wait_for_ready` moves
      there.
    - The regex `^\s*ready_timeout = app_ready_timeout\(\)$` is sliced from
      `def start_app(`.
    - The wait-call pin is rewritten for `wait_app`, so it matches the call
      `_wait_for_ready(..., timeout=<handle>.ready_timeout)`.
    - `test_spawn_resolves_the_timeout_before_popen` slices from `def start_app(`, and keeps
      `ready_timeout = app_ready_timeout()` before `subprocess.Popen(`.
    - Rename the tests only where their names would mislead, and keep the 0438 docstrings.
  - `tests/test_test_map.py:67-70` (`test_conftest_wiring_is_behind_the_recording_module`)
    asserts `recording.wrap_server(recording.server_command(port), env)` in conftest. That
    call moves to `start_app`, so the test reads `_app_spawn.py` for it. Its
    `"import coverage" not in src` check runs on both conftest and `_app_spawn.py`.
- **Off-path pin:** a unit test asserts that `app_clean` and `app_with_data_dir` source each
  contains the literal `_spawn_app(tmp_path)` and `_teardown_proc(`, so `spawners.py` keeps
  finding them.
- **Harness:**
  - `scripts/test_map/rules.py` HARNESS gains `tests/browser/_app_spawn.py` and
    `tests/browser/_app_pool.py`;
  - `_harness_sizes` gains both, as an explicit append; the list is a glob plus explicit
    paths, so this is a code edit;
  - no test pins the HARNESS tuple's contents (design review grep), so nothing else changes.
- **Docs:**
  - `the_one/agents.md` gets a "Warm app pool (M39 F3)" section: what is pooled and what is
    not, the depth and the off switches, the dying list, "a spare has already run its
    startup tasks", and the probe numbers;
  - CLAUDE.md's Testing section gains one line: the pool is on by default at depth 2;
    `THE_ONE_TEST_APP_POOL=0` turns it off; recording turns it off.
- **The flight log**, "### warm-pool".

## Acceptance Criteria

1. **Same behavior, pool off.**
   - With `THE_ONE_TEST_APP_POOL=0`, `app_clean` and `app_with_data_dir` run the literal
     `_spawn_app(tmp_path)` and `_teardown_proc`.
   - `_spawn_app`'s signature and return are unchanged.
   - Every `from browser.conftest import ...` in the 23 files still resolves: a unit test
     imports each name they use.
2. **The moved pins hold** against the new module.
   - `tests/test_browser_app_ready_timeout.py` and `tests/test_test_map.py` pass.
   - Falsify the 0438 order once: move `ready_timeout = app_ready_timeout()` after
     `subprocess.Popen(` by editing, run the test, see it fail, and restore by editing.
3. **The pool's unit tests pass.** Falsify three: the no-double-hand-out test, the
   `RAW`-disables test, and the dead-spare fallback (remove the logic by editing, run, see
   it fail, restore by editing). Report yes or no for each.
4. **The guard passes**, and is falsified by temporarily adding a `monkeypatch.setenv` in a
   scratch copy of its input. It is not added to a real test file.
5. **Harness and size:**
   - HARNESS lists the two modules, and the selector's tests pass;
   - `tests/test_python_module_size.py` passes;
   - conftest is under 800 lines, and smaller than before.
6. **The full pool-on run passes.**
   - Check the host is quiet (`uptime` load below about 1.0, and `ps` shows no other test
     process). Then run
     `THE_ONE_TEST_NETNS=1 TEST_TIMEOUT=3600 PYTHON=.venv/bin/python bash scripts/run-tests.sh --parallel 3 --tb=short`
     with `TEST_LANE_DIR` set to a scratch dir, in the background.
   - Known flakes are re-run alone and recorded.
   - Any failure that passes with `THE_ONE_TEST_APP_POOL=0` but fails with the pool is a
     pool defect. It is fixed in this leg, or reported as the flight's divert criterion.
   - Record from the pool's summary lines: spares started, taken, direct, fallbacks, kills,
     and peak live spares.
   - Record the peak RSS of spares if it is cheap to read. Expect about 6 idle spares
     across 3 lanes.
7. **Measured (DD5).**
   - Record the `PARALLEL_RESULT` total and the load at start and end.
   - Record the per-lane walls against Flight 1's closing gate (2,879 s; the lane walls
     are in `../01-run-what-the-change-touches/flight-debrief.md`, Test Metrics).
   - Record the flow-file per-test sums against `baseline-f1.json`.
   - State that the reading is reference-grade unless the load stayed below about 1.0.
8. **No regressions.**
   - `THE_ONE_TEST_NETNS=1 make test-unit` passes, run after the browser run and never at
     the same time.
   - ruff check and format are clean.
9. **Docs** as in Outputs.

## Verification Steps

- Criteria 1 to 5 and 8: unit tests and command output, with falsification reported.
- Criteria 6 and 7: the run's `PARALLEL_RESULT` line, the lane logs, the junit, and the
  flight log.
- Criterion 9: the files.

## Implementation Guidance

1. Move the spawn code to `_app_spawn.py`, split `start_app`/`wait_app`, re-export, move the
   pins. Run `tests/test_browser_app_ready_timeout.py` and one browser lane, for example
   `--lane settings-tools` (a short one), pool-off, to prove the move changed nothing.
2. Write `_app_pool.py` and its unit tests, the guard, and the fixture change.
   - Run one lane pool-on (`--lane chats-widgets`, small) and read the pool's summary line.
   - Then run `THE_ONE_TEST_APP_POOL=0` on `--lane settings-tools`, to prove the off path
     end to end after the fixture change.
   - Re-exported names that conftest does not use get `# noqa: F401`.
3. Add HARNESS, size and docs.
4. Run the full pool-on run (criteria 6 and 7) in the background, and wait for its
   notification. Then run the unit tier.

## Edge Cases

- **`-x` or Ctrl-C:** `pytest_sessionfinish` runs `finish()`. A SIGTERM from the parallel
  cleanup skips it, and the group kill reaps the spares.
- **Demand errors** are described under `_app_pool.py`'s demand rules: overcounts cost an
  idle boot; undercounts cost a direct spawn.
- **Free-port window:** a spare holds its port longer than today's spawn does. The
  loopback-only netns makes a collision unlikely, and a spare that dies on bind takes the
  fallback path.
- **A test that requests both** `app_clean` and a second spawn fixture: it takes one spare
  for `app_clean` only.
- **The spare's ready timeout:** `wait_app` uses the timeout resolved at `start_app`, the
  same env as today.
- **Popen without `preexec_fn`**, so the fast vfork path is kept. Spares inherit the lane's
  process group.

## Citation Audit

Checked at design (2026-12-08) against `38ae93a3`:
- conftest :49-91, :113, :122, :130, :137, :148, :186, :229-326, :329-336, :340, :358,
  :595-605;
- 23 browser files import from `browser.conftest`;
- `test_browser_app_ready_timeout.py:40-62`;
- `rules.py:92-103`;
- `test_python_module_size.py:90-97`.

The rest come from the flight design review's verified rows.

Added at leg design review (2026-12-08):
- `tests/test_test_map.py:67-70`;
- `test_flow_oauth_callback_cross_site.py:47`, a local `app_clean`;
- `test_flow_chat_list.py:46` and `test_flow_cross_area_dirty_gate.py:104,137`, dynamic
  `getfixturevalue`;
- `test_app_spawn_credential_wiring.py:41`, a docstring only;
- `tests/conftest.py:489-560`, monkeypatch only, and `:62`, set at import.
