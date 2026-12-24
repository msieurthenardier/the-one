# Squawk 0551: The packaged checks do not notice a slow quit

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-23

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

Correction after the first hosted runs (at `b74fc144`): Windows run 51482727430 failed L8 only, at 10.8 s against 10. That quit's app log has a reset connection (`ConnectionResetError`, WinError 10054, squawk 0545's cause), then `timeout graceful shutdown exceeded`, then a normal finish, and no exit timer line: the app was right and the bound did not allow for sortie 35's connection wait. The other quits passed (L6 6.4, L7 5.854, L9 7.329, L10 7.7 s). macOS run 51482731153 passed all 16 rows (quits 0.0 to 0.3 s, `quit --wait` 1.2 s) and is unchanged; the reset is Windows-only.
- `Get-QuitFailures` raises the bound by 5 s (`CONNECTION_WAIT_SECONDS`; a static test keeps the two equal) when that quit's own log text holds the line, and records an INFO line on the row. An unmeasured quit and an idle exit timer line still fail.
- Accepted blind spot: the allowance covers anything that outlasts the connection wait, not only a reset. If every quit began to run the wait out, the rows would still pass (up to 15 s, or 14 s for L7 and L9) with only the INFO line to show it.
- L9 and L10 now read the log from the quit on, not from the app's start, as the other rows do.
- Self-test extracts of run 51482727430: 10.8 s with the line passes, without it fails, 15.5 s with it fails. Falsified both ways (condition removed as never and as always). Re-checked on that run's full logs: L6 to L10 all pass, only L8 uses the allowance.

## Verification
- `lib.ps1 -SelfTest` and `lifecycle.ps1 -SelfTest` pass in the `mcr.microsoft.com/powershell` container. New checks use short extracts of the `/LOG` and app log of runs 51460140227 and 51465778833; falsified: with the time comparison loosened, four of them fail.
- Run on the full logs on disk: the run before (6.86 s, 6.88 s) passes, the slow run (10.283 s, 10.283 s) fails on time and timer, the final run (4.81 s, 4.78 s) passes.
- The Linux functions were run by hand on the slow and final log lines (slow fails, final passes). `bash -n` passes on both shell scripts.
- Hosted runs at `b74fc144`: macOS passed; Windows failed L8 (see the correction above). Windows run 51486112403 at `c97d9d36`, with the corrected check: 12 of 12 (L6 6.8, L7 4.769, L8 4.8, L9 5.273, L10 6.5 s). No connection was reset in that run, so the 5 s allowance has been exercised only on the saved logs of run 51482727430.
- Not run: the GTK smoke test itself. No GitHub workflow runs `gtk-smoke.sh`, so the Linux check takes effect at its next manual run.

## Sign-Off
**Reviewer**: independent Reviewer (Sonnet), two rounds: the first found the `Set-Row` typo, the second confirmed the allowance
**Verdict**: confirmed
**Commit**: branch `squawk/turnaround-2026-12-23-b`
