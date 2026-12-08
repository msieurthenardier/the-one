# Squawk 0480: Self-configuration surface tests inherit a latched MCP pool shutdown

**Status**: completed
**Type**: defect
**Severity**: grounding (raised 2026-12-08: it stopped the new standard `make gate` at the
unit tier in 2 of 3 Mission 39 Flight 1 Leg 6 timing runs)
**Reported**: 2026-12-07
**Completed**: 2026-12-08

## Report
In Mission 39 Flight 1 Leg 3's first unit run (`THE_ONE_TEST_NETNS=1 make test-unit`, xdist
`-n 4 --dist load`), 5 tests in `tests/test_self_configuration_surface.py` failed on worker
`gw1`, all with `RuntimeError: MCP pool is shutting down`. The file passed 13/13 alone, and a
second full unit run was clean.

The failing tests were:
- `TestAC3ClientPresentsCredential::test_agent_build_reaches_surface_through_the_pool`;
- `TestAC3ClientPresentsCredential::test_gate_stamps_caller_from_self_configuration_source`;
- `TestSurfaceToolsCannotBeWithheldPerAgent::test_stored_withhold_leaves_all_four_tools`
  (`[override0]` and `[override1]`);
- `TestSquawk0005ShutdownDrainUnderLoad::test_live_surface_connection_evicted_before_general_drain`.

This is a test-ordering leak, not load. An earlier module on the same worker ran the app's
real lifespan to shutdown without `reset_lifespan_singletons`, which leaves
`the_one.mcp._pool._shutting_down = True`. That is the M17 F1 L4 class of flake, which the
fixture's docstring describes. The flight's added unit tests shifted the xdist distribution
and exposed it; no file the flight touched runs the lifespan.

## Evidence
- `the_one/mcp/_pool.py:586-588` — `if _shutting_down: raise RuntimeError("MCP pool is shutting down")`.
  The latch is set by `shutdown_drain` (:498-499) and cleared only by `_clear_for_test` (:659-685).
- `tests/conftest.py::reset_lifespan_singletons` (:411) — the reset a module must opt into
  (`pytestmark = pytest.mark.usefixtures("reset_lifespan_singletons")`).
- `tests/test_self_configuration_surface.py:749-760` resets the pool only in its own drain
  test's `finally`. It does not guard against a latch inherited from another module.
- Traceback (run log, 2026-12-07):
  `tests/test_self_configuration_surface.py:223` `factory.create("a-pool")` →
  `the_one/agent/factory.py:544` → `the_one/mcp/_tool_provider.py:419` `acquire(` →
  `the_one/mcp/_pool.py:588` `RuntimeError: MCP pool is shutting down`.
- Related: squawk 0134 (completed; the same file flaky under load), squawks 0005 and 0157.

## Corrective Action
Cause: modules that drive the real lifespan to shutdown without `reset_lifespan_singletons`
left `_pool._shutting_down = True`. A latch probe (an autouse fixture printing the first test
that ends with the latch set) over every unit module touching `lifespan`, `LifespanManager`,
`TestClient` or the lifespan-driving helpers found two leak sources:
- `tests/test_fake_platforms_seam.py` (`_run_lifespan`, `async with lifespan(app)`): no fixture.
- `tests/_routine_app.py::routine_app` (a shared helper that runs the real lifespan): its
  teardown did not clear the latches. Modules using it without the fixture leaked:
  `tests/test_turn_host.py`, `tests/test_gleepglorp_fill_tool.py`,
  `tests/test_gleepglorp_proposals_continuation.py`.

Fix (test isolation only; nothing under `the_one/` changed):
- `tests/test_fake_platforms_seam.py`: `pytestmark = pytest.mark.usefixtures("reset_lifespan_singletons")`.
- `tests/_routine_app.py`: the fixture's `finally` now awaits `_clear_for_test()` on the
  session registry and the MCP pool after the lifespan exits. This fixes every user of the
  helper at once; adding the fixture per module would leave the next user to forget it. No
  conftest autouse guard was added.

## Verification
- Reproduction before the fix (one serial process, `-p no:randomly -x`):
  `tests/test_fake_platforms_seam.py` then `tests/test_self_configuration_surface.py` failed
  (`test_agent_build_reaches_surface_through_the_pool`, "MCP pool is shutting down"), and so
  did `tests/test_turn_host.py` then the same file. With the fix both pass.
- Falsification: removing the `pytestmark` line, and separately the two `_clear_for_test`
  awaits in `routine_app`, made the respective pair fail again; both restored.
- After the fix, the latch probe over all 1256 lifespan-related tests reported no module
  ending with the latch set.
- `THE_ONE_TEST_NETNS=1 make test-unit`, twice after the fix: 13146 passed, 15 skipped,
  0 failed both times.

Original verification plan:
- Find the module(s) that drive the real lifespan to shutdown without
  `reset_lifespan_singletons`: grep `tests/` for `TestClient(app)`, `LifespanManager` and
  `lifespan(` uses lacking the fixture. Add the fixture to them.
- Optionally, give `tests/conftest.py` an autouse guard that clears or asserts the latch per
  module.
- A reproduction: run the offending module, then `tests/test_self_configuration_surface.py`,
  in one process (`-p no:randomly`, no xdist). It fails before the fix and passes after. Then
  run `make test-unit` clean.

## Sign-Off
**Reviewer**: the Mission 39 Flight 1 Reviewer (Haiku), flight review cycles 1 and 2,
covering the test-isolation fix in `tests/test_fake_platforms_seam.py` and
`tests/_routine_app.py`. `[HANDOFF:confirmed]`. The closing `make gate-full` unit tier was
clean: 13151 passed, 15 skipped.
**Verdict**: confirmed
**Commit**: the `flight/1: Run what the change touches (Mission 39)` commit on
`flight/01-run-what-the-change-touches`.
