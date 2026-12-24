# Squawk 0545: On Windows, quit can hang for a minute after a connection reset

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-23

## Report
On Windows, if a browser connection was reset earlier in the session, the server can wait forever at "Shutting down". The desktop app gives up after 60 seconds (`_graceful_shutdown` in `the_one/interfaces/desktop/shell.py`) and exits without running the app's own shutdown steps. The user sees a quit or an upgrade that takes about a minute.

Found in sortie 34's Windows build. The cause was read from code, not reproduced on demand.

## Evidence
- Run 51430885963, lifecycle row L7: "no 'Finished server process [6100]' line"; quit called at 74.0 s, process gone at 139.0 s. The app log shows one `ConnectionResetError` (WinError 10054) from `_call_connection_lost`, then "Shutting down" and nothing more. It is the only reset in that run, and the five other quits finished cleanly.
- Python 3.12 `asyncio/proactor_events.py`, `_call_connection_lost`: `self._sock.shutdown(SHUT_RDWR)` can raise, and then `server._detach()` below it never runs. The server's connection count stays above zero, so `Server.wait_closed()` never returns.
- `uvicorn` awaits `wait_closed()` in `_wait_tasks_to_complete`, in 0.44.0 and 0.58.0 alike. The app sets no `timeout_graceful_shutdown`, which would bound that wait.

## Corrective Action
[Sortie 35](../sorties/35-a-quit-that-finishes/flight.md) leg 1. The server waits at most 5 seconds for open connections (`timeout_graceful_shutdown`, from `the_one/interfaces/server_limits.py`), in the desktop app and in `the-one serve`. After that it cancels the open requests and runs the app's shutdown steps.

Suggested (original): pass `timeout_graceful_shutdown` (for example 10 seconds) to `uvicorn.Config` in the desktop launcher. The wait then ends and the app's shutdown steps still run. Check first what it does to a reply that is still streaming when the user quits. If that needs a decision, this is not a squawk.

## Verification
`tests/test_server_limits.py`: a real desktop session and server with asyncio's connection count stuck above zero runs its lifespan shutdown and ends; it fails without the setting. Both call sites are checked. The Windows reset itself was not reproduced. The Windows lifecycle check passed 12 of 12 with this limit in the build (run 51460140227); ordinary quits were slower in that build, which also had the exit timer of squawk 0546 on Windows (cause not proven). Without that timer (run 51465778833): 12 of 12, and `quit --wait` took 4.8 s for the upgrade and for the uninstall. No connection reset happened in either run, so the limit has not been seen acting on Windows.

Later (run 51482727430 at `b74fc144`): the reset was seen on a hosted run with the fix in, and the quit finished in 10.8 s.

Suggested (original): a unit test with a server whose `wait_closed()` never returns: the lifespan shutdown still runs, within the bound.

## Sign-Off
**Reviewer**: independent Reviewer (Sonnet), twice
**Verdict**: confirmed
**Commit**: branch `sortie/35-a-quit-that-finishes`
