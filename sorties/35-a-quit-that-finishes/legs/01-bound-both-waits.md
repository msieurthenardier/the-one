# Leg: bound-both-waits

**Status**: completed
**Flight**: [A quit that finishes](../flight.md)

## Objective
Limit the server's wait for open connections to 5 seconds, and end the desktop process when a leftover thread keeps it alive (DD1, DD2, DD3).

## Acceptance Criteria
- [x] AC1. `timeout_graceful_shutdown` is 5 seconds at both call sites (`desktop/shell.py`, `main.py` `serve`), from one constant, and a test asserts both.
- [x] AC2. A test with a server whose connection count never reaches zero: the lifespan shutdown runs and the server thread ends within the limit. It fails without the setting.
- [x] AC3. A child process that goes through `main.py`'s `app` branch and leaves a non-daemon thread waiting forever exits by itself, with code 0 after a clean session and 1 after an exception whose traceback is printed. It logs the leftover thread's name. It fails (times out) without the timer.
- [x] AC4. A child process with no leftover thread, and one with an idle `ThreadPoolExecutor`, exits before the timer fires, runs its `atexit` hooks and logs no timer line.
- [x] AC5. Exit codes follow DD2 for `SystemExit` (none, number, text) and `KeyboardInterrupt`.
- [x] AC6. No in-process test can arm the real timer: `conftest.py` stubs it, and a test shows the `app` branch arms it.
- [x] AC7. macOS path S and path T are unchanged.
- [x] AC8. A `.deb` built from this tree passes `packaging/linux/checks/gtk-smoke.sh ubuntu-26.04` 12 of 12. The log says in how many runs the timer's line appeared.
- [x] AC9. `the_one/agents.md` describes both limits where it documents `_graceful_shutdown` and the thread model. Squawks 0545 and 0546 record the corrective action and verification.

## Guidance
- Working probes for all of this: `s35/probe.py` and `s35/watchdog.py` in the session scratchpad.
- Keep the tests' waits short: the limit and the grace period must be overridable by a parameter or a patch, not by a new environment variable.
- The timer is a daemon thread and must be armed after the session has ended, whatever way it ended.
- AC8: run at most 3 smoke containers at once; `gtk-smoke.sh` names its container by distro, so parallel runs need distinct names or run in turn. If a change to the script is needed for that, keep it small and say so. Do not run them while the gate runs.
- If any smoke run fails, stop and report its thread dump or log. Do not repeat until it passes.

## Verification
Falsify AC2, AC3 and AC6 by editing the fix out and back. Then `make gate`, then AC8.
