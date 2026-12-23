# Squawk 0546: On Linux, quitting while the page loads can leave the app running

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23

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
*(written at completion)*
Suggested: once the server has drained and the logs are flushed, end the process without waiting for leftover `pywebview` threads, as the macOS path already does with its bounded wait and hard exit (`the_one/interfaces/desktop/shell.py`, path S). If that needs a design choice, this is a sortie, together with squawk 0545: both are about a quit that does not finish.

## Verification
*(written at completion)*
Suggested: `gtk-smoke.sh` passes 8 of 8.
