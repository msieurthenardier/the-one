# Squawk 0465: Self-configuration surface tests fail with "MCP pool is shutting down" in a full unit run

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
In one full `THE_ONE_TEST_NETNS=1 make test-unit` run during the 0463/0464 squawk turnaround, 5 tests in `tests/test_self_configuration_surface.py` failed on the same xdist worker (`gw1`). They were the two `TestAC3ClientPresentsCredential` tests, both `TestSurfaceToolsCannotBeWithheldPerAgent::test_stored_withhold_leaves_all_four_tools` cases and `TestSquawk0005ShutdownDrainUnderLoad::test_live_surface_connection_evicted_before_general_drain`. Each raised `RuntimeError: MCP pool is shutting down` from `the_one/mcp/_pool.py:acquire`.

The file passes on its own (13 passed), and so does `test_self_configuration_projection.py` followed by this file (23 passed). The two full unit runs earlier in the same turnaround had no failures. The host's load average was 11 to 15 at the time.

This is not squawk 0134 or 0157. Their symptom was a 30 s `initialize` timeout from the stale `sse_starlette` `AppStatus.should_exit` latch. Here the process-wide MCP pool is already in its shutting-down state when `acquire` is called. Some earlier test on the worker most likely shut down, or began shutting down, the shared pool and did not reset it. The batch's new tests may have changed which tests share a worker; they do not touch the MCP pool.

## Evidence
- `the_one/mcp/_pool.py:acquire` — `raise RuntimeError("MCP pool is shutting down")`.
- Failing path: `tests/test_self_configuration_surface.py:254` → `provider.get_tools_for_agent` → `the_one/mcp/_tool_provider.py:get_tools_for_agent` → `acquire`.
- Run summary: `5 failed, 12702 passed, 15 skipped`. All 5 failures were on `gw1`, at about 81% of the run, after `tests/test_self_configuration_projection.py`.

Verify: find the test that leaves the pool shutting down. Run `gw1`'s test order from a failing run with `-p xdist -n 0` and bisect. Then reset the pool in that test's teardown, or give the surface fixture a fresh pool. A full unit run that passes three times in a row confirms the fix.

## Corrective Action

## Verification

## Sign-Off
