# Squawk 0546: On Linux, quitting while the page loads can leave the app running

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-23

## Report
On Linux, if the app is told to quit (tray, `the-one quit` or `POST /api/window/quit`) while its page is still loading, the window and the server go away but the process can stay. `the-one quit` then says the app is not running. A new launch works. Only ending the process by hand removes the old one.

Found in sortie 34's window check. It is not caused by that sortie's package move.

## Evidence
- `packaging/linux/checks/gtk-smoke.sh`, 8 alternating runs each: the published v1.6.0 `.deb` failed 3, the sortie 34 `.deb` failed 2, all at `step5-quit-exits`.
- The same thread dump on both: `pywebview` 5.4's non-daemon `generate_js_object` thread waits in `run_js` on a semaphore that only a callback on the GTK loop releases. The quit ends that loop first, and Python waits for the thread at exit.
- In all five failures the quit came before the page's first `/api/window/chrome` request. Not every early quit hangs.
- The app logs show the server finishing normally ("Finished server process").
- Windows and macOS were not tried.

## Corrective Action
[Sortie 35](../sorties/35-a-quit-that-finishes/flight.md) leg 1. Fixed on Linux. Not covered on Windows: the same `pywebview` thread exists there, so a hang is possible from the source, but none was seen. On Linux, once the desktop session has ended, `main.py` arms a timer (`the_one/interfaces/desktop/exit_timer.py`) and exits the normal way. If the process still exists 3 seconds later (60 if the server had not finished), the timer logs the leftover threads and ends it with the exit code it was ending with.

Suggested (original): once the server has drained and the logs are flushed, end the process without waiting for leftover `pywebview` threads, as the macOS path already does with its bounded wait and hard exit (`the_one/interfaces/desktop/shell.py`, path S). If that needs a design choice, this is a sortie, together with squawk 0545: both are about a quit that does not finish.

## Verification
- `gtk-smoke.sh` on a `.deb` with the fix: 12 of 12 passed. In 4 of them the timer ended the process, each time naming the `generate_js_object` thread. After the review fixes: 4 of 4, and the timer ended 1. With the timer on Linux only: 8 of 8, and the timer ended 1.
- `tests/test_desktop_exit_timer.py`: child processes with a leftover thread exit by themselves with the right code; they hang without the timer.

Suggested (original): `gtk-smoke.sh` passes 8 of 8.

## Sign-Off
**Reviewer**: independent Reviewer (Sonnet), twice
**Verdict**: confirmed
**Commit**: branch `sortie/35-a-quit-that-finishes`
