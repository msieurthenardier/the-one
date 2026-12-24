# Squawk 0552: A Windows quit could hang on a leftover thread

**Status**: deferred
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23

## Report
The thread that kept the Linux app running after a quit (squawk 0546) also exists on Windows. If the window closes at the wrong moment while the page loads, the process could stay. This is read from the source and has never been seen. The exit timer that handles it on Linux is not used on Windows, because ordinary quits were slower with it.

## Evidence
- `pywebview` 5.4 `util.py` starts `generate_js_object` as a non-daemon thread. On Windows (`platforms/edgechromium.py`) it waits on a semaphore with no limit, and closing the window releases a different one.
- Lifecycle row L10 (quit during boot) passed in all four Windows runs of sorties 34 and 35. That is thin evidence, since the Linux hang showed in about 1 of 4 runs.

## Deferral
**Reason**: no hang has been seen on Windows, and a fix there needs a design choice.
**Revisit**: when `pywebview` moves (check whether the wait still has no limit), or when a Windows quit leaves the process running. A forced exit on Windows then needs its own sortie, starting with why quits slowed in run 51460140227.

## Corrective Action
*(written at completion)*

## Verification
*(written at completion)*
