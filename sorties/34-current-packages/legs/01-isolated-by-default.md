# Leg: isolated-by-default

**Status**: completed
**Flight**: [Current packages](../flight.md)

## Objective
Cut test runs off from the network unless someone asks otherwise, on today's packages (DD3, DD4).

## Context
- In sortie 33 two test runs reached outside addresses because nobody set `THE_ONE_TEST_NETNS`.
- No package moves in this leg: `pyproject.toml` and `uv.lock` stay as they are.
- `scripts/run-tests.sh` compares the variable with `1` in two places, near "Launch pytest in its own session/process group".

## Acceptance Criteria

**`scripts/run-tests.sh`**
- [ ] AC1. Unset on Linux isolates exactly as `1` does; `1` is unchanged; `0` runs un-isolated. Unset on another system runs un-isolated and prints one line saying so — verify: tests with stubbed `unshare` and `uname`
- [ ] AC2. When isolation is wanted and unavailable, the script exits 2 before a doodlebug record or a history directory exists, and its message names `THE_ONE_TEST_NETNS=0` — verify: the two existing exit-2 tests, also run with the variable unset
- [ ] AC3. Any other value, the empty string included, exits 2 with the accepted values, for `--list` and `--plan` too; `--help` still works — verify: test
- [ ] AC4. `--parallel` decides once in the parent, prints the decision there, and exports `1` or `0` to its children, before it creates a lane directory, history file or doodlebug record; `--list`, `--help` and `--plan` need no namespace — verify: tests
- [ ] AC5. `make test-bwrap` runs through the script and passes inside the namespace: 42 passed and 2 skipped, against today's 41 and 3 (the outside-network test now runs). No test in that module contacts, or tries to contact, an outside address — verify: `make test-bwrap`, skips by name, and grep for `8.8.8.8`

**`tests/conftest.py` and its guard module**
- [ ] AC6. Inside the namespace, a run that selected a `live` item ends with exit code 4 before any test runs, serially and with `-n 2`. The message names `THE_ONE_TEST_NETNS=0`, `THE_ONE_TEST_URL` and a dev instance. A run whose marker expression merely contains `not live` is unaffected — verify: tests that run `pytest` on a scratch test file, never `tests/test_aiat.py`
- [ ] AC7. The four transports (`HTTPTransport` and `AsyncHTTPTransport` of `httpx` and `httpx2`) raise that library's `ConnectError` for a host that is not `localhost`, in `127.0.0.0/8` or `::1`, naming the host in a message only the guard produces — verify: tests for each transport, for `::1` in brackets, and for a look-alike such as `localhost.example`; each asserts the guard's own phrase, because the namespace alone also gives a `ConnectError`
- [ ] AC8. The guard is installed once in `pytest_configure`, stays in force between tests, holds in each xdist worker, and is lifted only while a `live` item runs — verify: test
- [ ] AC9. The 8484/8485 guard still raises `AssertionError` first — verify: `tests/test_operator_port_guard.py`

**Everything else**
- [ ] AC10. With the variable unset, a raw socket connection to an outside address fails at once with `errno.ENETUNREACH` in a script run; a timeout counts as a failure, because that is what an un-isolated run gives — verify: one run under `env -u THE_ONE_TEST_NETNS` with `192.0.2.1` (reserved for documentation, so nothing answers even if isolation fails)
- [ ] AC11. No test changes result: the unit tier's pass and skip counts equal `main`'s with the variable set to `1`, plus this leg's new tests — verify: the gate's counts, and skips by name if they differ
- [ ] AC12. `ci/tasks/browser.yml` sets `0` with a one-line reason. `scripts/ui_capture.py` stays opt-in and its docstring says so — verify: reading
- [ ] AC13. `CLAUDE.md`, `CONTRIBUTING.md`, `the_one/agents.md`, `.flightops/agent-crews/leg-execution.md` and `run-tests.sh --help` say that isolation is the default and what `0` is for. Commands drop the prefix where it is now redundant. The text says a bare `pytest` gets only the `conftest.py` guard, and lists what that misses: raw sockets, `websockets`, `urllib`, `requests` and server subprocesses — verify: grep for `THE_ONE_TEST_NETNS`

## Verification Steps
- The new tests, each shown to fail without its change (falsified by editing, inside the namespace).
- `make gate QUERY='...'` with `THE_ONE_TEST_NETNS` **unset**: this gate is itself the proof of AC1. Say so in the log.

## Implementation Guidance
0. **Baseline first.** Before any edit, record `make test-unit` with the variable at `1`: pass and skip counts, and skips by name (AC11).
1. **Tests that run the script** (`tests/test_run_tests*.py` and their rigs, `_clean_env` in `tests/_runner_helpers.py`) also run under bare `pytest` in CI, where namespaces may be refused. Give their environments an explicit `0` unless they test isolation, or CI breaks. Tests of the unset case delete the key.
2. **Bwrap tests.** Point both the allowed test and the refused test in `tests/test_mcp_sandbox_integration.py` at `loopback_server()`; the refused one passes inside a namespace today whatever the sandbox does. Delete `_has_outbound_network()`: it tries `8.8.8.8` whenever the module is imported.
3. **Where the script decides.** Validate the value beside `parse_engines`. Probe once, after the `--list`, `--plan` and empty-selection exits and before `lane_dir`, the history files and `dbug_prepare`, in both the parallel and the single path. `tests/test_run_tests_doodlebug.py` pins the probe's text before `dbug_begin`.
4. **Sentinel.** Export `THE_ONE_TEST_IN_NETNS=1` only inside the `unshare` branch. `THE_ONE_TEST_NETNS=1` is no proof, since a bare `pytest` can carry it.
5. **Guard module.** Put the guard and the `live` hooks in `tests/_net_guard.py`, registered by `conftest.py`, so a scratch run can load it with `-p`. Installing is idempotent, and `live` lifts it through a flag it reads, not by swapping methods.
6. **AC6 under xdist.** The controller does not collect, and raising in a worker gives an internal error. Use the design you probed: a `trylast` `modifyitems` hook (so `-m` has already deselected), a flag in `workeroutput`, and exit status 4 set by the controller.
7. **`tests/test_evals_harness.py`** captures `AsyncHTTPTransport.handle_async_request` at import and checks identity with it. The guard must already be in place then and must not be swapped between tests that are not `live`.
8. **Falsifying safely.** Never falsify the guard or the namespace with a real host. Use `192.0.2.1` or a `.invalid` name, with the namespace on; for AC10 only, that address is acceptable without it.

## Edge Cases
- **A caller that is already isolated**: a nested `unshare -rn` works on this host; keep it working rather than detecting it.
- **`make test-live`** calls `pytest` directly and is unchanged.

## Files Affected
- `scripts/run-tests.sh`, `Makefile`, `tests/conftest.py`, `tests/test_run_tests*.py`, `tests/test_mcp_sandbox_integration.py`, a guard test file, `ci/tasks/browser.yml`, `scripts/ui_capture.py`, and the four documents in AC13

---

## Post-Completion
Completion steps are Flight Control protocol, driven by the execution workflow.
