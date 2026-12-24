# Squawk 0551: The packaged checks do not notice a slow quit

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-23

## Report
The Windows lifecycle check passed 12 of 12 while ordinary quits had gone from 5.3 to 6.9 seconds to 10.3. The Linux and macOS checks have the same gap.

## Evidence
- Windows run 51460140227 (sortie 35): all rows passed; the app log has `exit timer: ... leftover threads: none` on 6 of 6 quits. The times could be read only from the installer logs (`quit-call` to `quit-call: returned`).
- `packaging/windows/lib.ps1` `Invoke-QuitCli` logs no duration (rows L6, L8, L10).
- `packaging/macos/lifecycle.sh` records the seconds but allows 70.
- `packaging/linux/checks/gtk-smoke-inner.sh` allows 15 s, and never checks that the server finished ("Finished server process").

## Corrective Action
*(written at completion)*
Suggested:
- on every system, fail on an `exit timer:` line that names no leftover thread;
- Windows: log the duration of every quit, and fail L7 and L9 above 9 seconds;
- macOS: a tighter limit, taken from the times past runs recorded;
- Linux: check for "Finished server process" after the quit.

The Windows baseline is a few quits on one kind of runner, so confirm the 9 seconds against one more run.

## Verification
*(written at completion)*
Suggested: the new checks fail on the logs of run 51460140227 and pass on those of run 51465778833. Those logs expire on GitHub, so copy the few lines needed into a test.
