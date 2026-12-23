# Flight Log: A quit that finishes

**Flight**: [A quit that finishes](flight.md)

## Leg Progress

### bound-both-waits
**Status**: landed (2026-12-23)
**Design check**: the leg agrees with the code; no high or medium finding.
**Changed**: the server waits at most 5 seconds for open connections, in the desktop app and in `the-one serve` (DD1). A timer ends the desktop process if it still exists 3 seconds after the session ended (DD2).

**Files**:
- Changed: `the_one/main.py`, `the_one/interfaces/desktop/shell.py`, `the_one/agents.md`, `tests/conftest.py`
- New: `the_one/interfaces/server_limits.py` (the constant), `the_one/interfaces/desktop/exit_timer.py`, `tests/test_desktop_exit_timer.py`, `tests/test_server_limits.py`
- Records: three files under `.doodlebug/results/` (`...223135z-8a800881`, `...224010z-461ce511`, `...224155z-708f951a`)
- Artifacts: this log, the leg file, squawks 0545 and 0546

**Gate** (`make gate`, `THE_ONE_TEST_NETNS` unset, exit 0): unit 14899 passed, 17 skipped in 222 s (14874 plus 25 new). Browser `PARALLEL_RESULT rc=0 total=89s lanes=3 engines=chromium failed=-`, 100 passed.
- `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 0, ranked 73)`
- `standard gate: left out: ranked 212 file(s) not reached of 266`
- `standard gate: engines: chromium`
- `standard gate: query: quitting the app or stopping the server with a request, a chat reply or a WebSocket still open; server start-up and shutdown in the desktop shell and serve`
- `standard gate: ranked: doodlebug 0.7.0 (fused), 266 files ranked, 0 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 27, edited 0, ranked 73); nothing more to run`
- Fingerprint before and after: `d94de010ca2236a0afe5b89d06ec1f0c3c7bdba9a631cbed64c98d7bb98aa176`. Only artifacts under `sorties/` and `squawks/` changed later.

**Verified**:
- AC1: `test_serve_passes_the_limit`, `test_the_desktop_app_passes_the_limit`, `test_the_limit_is_five_seconds`.
- AC2: `test_a_connection_that_never_closes_does_not_hold_the_shutdown`: the real `run_desktop` (browser branch) and a real server on a free port, limit patched to 1 s; 1.2 s in all.
- AC3, AC5: six child processes with a leftover thread (clean, exception, `SystemExit` with none, 3 and text, `KeyboardInterrupt`): codes 0, 1, 0, 3, 1, 130, the thread named, Python's own message still printed.
- AC4: four child processes (no thread, idle pool, exception, `SystemExit(3)`) with a 60 s grace and a 20 s time limit: `atexit` ran, no timer line.
- AC6: `test_no_in_process_test_can_arm_the_real_timer`, `test_the_app_branch_arms_after_the_session`.
- AC7: no change to `macos_dock.py`, `_path_s_begin` or `_path_s_exit`; `run()` changed only where it builds the server. Path S and path T end the process before `main.py` could arm. Checked by reading and by the macOS unit tests in the gate, not on a Mac.
- AC8: `.deb` built from this tree; `gtk-smoke.sh ubuntu-26.04` unchanged, 12 runs in turn: **12 of 12 passed. The timer's line appeared in 4** (runs 5, 7, 8, 9), each time in step 5, naming `Thread-6 (generate_js_object)`, the thread squawk 0546 found. In the run 5 log the server had finished its shutdown first. No run hit the 5-second connection limit.
- AC9: `the_one/agents.md` "Thread model", "Exit timer" and `_graceful_shutdown`; both squawks.

**Falsified** (by editing, then put back by editing):
- Setting removed from both call sites: both call-site tests failed, and the stuck-connection test failed with no lifespan shutdown.
- Arming removed from `main.py`: all six leftover-thread tests timed out at 20 s; the three `app`-branch tests failed.
- Timer thread made non-daemon: the ordinary-exit tests failed (idle pool and `SystemExit(3)` run; the other two not).
- Stub removed from `conftest.py`: the in-process test failed.
- Not falsified: `test_the_limit_is_five_seconds`, `test_exit_code_for`, `test_other_commands_do_not_arm`.

### Review fixes (2026-12-23)
All five findings taken. The counts and test names in the leg entry above are from before these fixes.
1. If the server thread is still alive after its 60 s drain, the exit timer waits 60 s instead of 3. `state.server_unfinished` carries it: set when the server thread starts, updated after the drain, reset at the start of a session. An interrupted drain counts as unfinished; a window-only client gets 3 s. The timer's line now names executor workers too.
2. Logging and flushing run on a helper thread with a 1 s limit.
3. The leftover-thread tests use a 2 s grace.
4. Two leftover-thread children stay (clean, exception); the other exit codes are in `test_exit_code_for`. `test_the_limit_is_five_seconds` is gone.
5. `exit_code_for` says that 130 is the shell's convention.

**Files**: also `the_one/interfaces/desktop/session_state.py` and `tests/test_desktop_session_state.py`; the rest were in the leg already. Two more `.doodlebug/results/` records (`...230042z-f6ce1c7d`, `...230224z-2f05b444`).

**Falsified**, by editing, then put back:
- Long grace removed: the child's worker was cut off before it saved, and `test_the_grace_follows_the_servers_end` failed.
- Helper thread removed: the held-log-lock child hung until its 20 s limit.
- Executor workers left out of the names: the line said "none".
- Either `server_unfinished` line removed from `run()`: the matching cases failed (finished; timed out and interrupted).
- Not falsified: the window-only test and the reset assertions.

**Gate** (`make gate`, same query, exit 0): unit 14903 passed, 17 skipped in 198 s; browser `PARALLEL_RESULT rc=0 total=95s lanes=3 engines=chromium failed=-`, 100 passed. The `capped:`, `left out:`, `engines:`, `query:`, `ranked:` and last lines are the same as in the leg's gate.
- Fingerprint before and after: `d33a4931ff4d705de07239f3eb33a4950ca5f7dfb1915a6dafc75b8fd779dd16`.

**Package check**: `.deb` rebuilt after the gate; `gtk-smoke.sh ubuntu-26.04` passed 4 of 4, one at a time. The timer fired in 1 (run 2), naming `Thread-6 (generate_js_object)`. The 12 runs in the leg entry used the timer as it was before these fixes.

## Deviations
- The `.deb` was built while the gate ran (the hand-off allows independent work side by side). The smoke runs started after the gate.
- The 12 smoke runs went one at a time, so `gtk-smoke.sh` did not need a change.

## Notes from leg 1
- After a crash the windowed Windows app shows an error dialog. From the PyInstaller bootloader's source, it holds Python's lock while the dialog is open, so the timer should not close it early. If the dialog stays open more than 3 seconds, the timer can end the process as soon as it is closed, before the exit hooks run. Not tried on Windows.

---

## Flight Director Notes
- 2026-12-23: The operator merged PR #461 and said to go ahead and fix both bugs. I take that as agreement to the charter, which holds nothing beyond the two squawks. Merging stays the operator's.
- 2026-12-23: Qualification: one outcome (a quit that finishes) and one cluster of decisions (where to put a limit). A sortie and not squawks, because each fix needs a design choice about what may be cut off at quit.
- 2026-12-23: Architect review: approve with changes (1 high, 4 medium, 1 low), all taken. The high one: an existing test runs the `app` branch in-process, so the timer would have ended the test worker. No second round; the changes follow the Architect's own fixes.
- 2026-12-23: Gate re-check: still one cluster of decisions, one leg.
- Leg 1 risk tier: **high** (process lifecycle). The Architect has just checked the same single leg against the code, so the Developer's design check runs in the same hand-off and stops the leg only for a high or medium finding.
