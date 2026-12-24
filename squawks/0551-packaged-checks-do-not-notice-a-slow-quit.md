# Squawk 0551: The packaged checks do not notice a slow quit

**Status**: in-progress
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
Windows (`packaging/windows/lib.ps1`, `lifecycle.ps1`, `README.md`):
- Every quit is timed: `quit --wait` in `Invoke-QuitCli`, the installer's and uninstaller's quit call from their `/LOG` (`Get-QuitCallSeconds`).
- L7 and L9 fail above 9 s (6.9 before, 4.8 with the fix, 10.3 slow).
- L6, L8 and L10 fail above 10 s. From the logs: L6 8.3 before, 4.8 final, 10.9 slow; L10 about 8.1, 6.3, 11.1 (from the live line to the quit's end); L8 at most about 7.5, 5.8, 11.2 (the section also holds a ready wait). L11 and L12 record the time only.
- L6, L7, L8, L9, L10 and L11 fail on an `exit timer:` line that names no leftover thread.

macOS (`packaging/macos/lifecycle.sh`, `README.md`):
- Every wait for the app to exit after a quit allows 5 s instead of 70 (recorded: 0.0 to 0.3 s on the runner, 1.1 s in the Linux rehearsal).
- A new row, `LTIMER`, fails on an idle exit timer line in the app log, or when there is no app log.
- L9c's first quit is checked against the same bound.
- L7 records how long `quit --wait` took, with no bound: no past run recorded it, so a slow CLI quit is caught only through the exit waits after Cmd-Q and the Apple event.

The exit timer is armed only on Linux (`boot_policy.arms_exit_timer`), so the Windows and macOS timer-line checks cannot fail on today's code: they guard against the timer coming back there.

`tests/test_windows_lifecycle_static.py` (new test): every `Set-Row` call in `lifecycle.ps1` with literals passes a known row id and a valid status as separate arguments. Review found `'L8''PASS'` and `'L10''PASS'`, which would have failed every healthy L8 and L10.

Linux (`packaging/linux/checks/gtk-smoke-inner.sh`):
- "Finished server process" is required after the step 3, 4, 5 and takeover quits.
- A new `exit-timer` check fails on an idle exit timer line in any launch's log.

## Verification
- `lib.ps1 -SelfTest` and `lifecycle.ps1 -SelfTest` pass in the `mcr.microsoft.com/powershell` container. New checks use short extracts of the `/LOG` and app log of runs 51460140227 and 51465778833; falsified: with the time comparison loosened, four of them fail.
- Run on the full logs on disk: the run before (6.86 s, 6.88 s) passes, the slow run (10.283 s, 10.283 s) fails on time and timer, the final run (4.81 s, 4.78 s) passes.
- The Linux functions were run by hand on the slow and final log lines (slow fails, final passes). `bash -n` passes on both shell scripts.
- Not yet run: the Windows and macOS builds (the operator starts them), and the GTK smoke test itself. No GitHub workflow runs `gtk-smoke.sh`, so the Linux check takes effect at its next manual run.
