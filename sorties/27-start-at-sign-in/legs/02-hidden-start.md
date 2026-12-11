# Leg: hidden-start

**Status**: completed
**Flight**: [Start at sign-in](../flight.md)

## Objective
Make `the-one app --hidden` start the desktop app without showing its window whenever a tray icon is running or the macOS Dock can bring it back, and show the window as a normal launch otherwise. Make a second hidden launch leave a running instance alone. Make every packaged launch repair a start-at-sign-in entry whose target has gone. Then verify the hidden start and the entry on the operator's real Windows desktop, through an extended `scripts/windows_test_copy.py` that snapshots and restores the operator's registry values around the whole session.

## Context
- Flight design decisions DD4, DD5 and DD10 (the Windows real-desktop part and the macOS `launchctl bootstrap` part) in `../flight.md` are the spec. Leg 1 (`autostart-entry`) provides `the_one/platform/autostart.py`:
  - `status()`, `enable()`, `disable()`;
  - `launch_command()` and `registered_target()`;
  - the CLI `the-one autostart on|off|status`;
  - the routes;
  - `state.tray_running` in `session_state.py`, which defaults to `None`.

  Read leg 1's flight-log entry and its code before starting: it is uncommitted in this worktree, since the flight commits once.
- `the_one/interfaces/desktop/shell.py` is at its size ceiling (1162). No ceiling is raised (flight DD4): the tray wiring moves out, and the hidden-start logic lives in a new module.
- Branch `sortie/27-start-at-sign-in` in the worktree `/home/cprch/projects/the-one/.claude/worktrees/sortie-27-start-at-sign-in`, with its own `.venv`. Run every command from there. The main checkout belongs to another session: never `cd` there or use its `.venv`. The host is shared, so check `uptime` and `ps` before a browser run or gate.
- **The operator's real Windows desktop.** `scripts/windows_test_copy.py` already refuses the operator's ports and data directory and snapshots their installation (its docstring and DD10 refusals). This leg adds the registry snapshot.
  - The operator's installed GleepGlorp AI may own a `GleepGlorp AI` Run value and a StartupApproved value. A frozen test copy writing the same value name would replace them.
  - So the snapshot is taken before the first launch of the session and restored after the last, whatever happens in between.
  - Never sign out, restart, or change any other startup entry.

## Inputs
- Leg 1 landed (uncommitted) on top of main `835178a6` plus the sortie artifacts.

## Outputs
- New: a desktop module for the hidden start and the tray wiring (for example `the_one/interfaces/desktop/hidden_start.py`), and tests for it (for example `tests/test_desktop_hidden_start.py`).
- Modified:
  - `the_one/main.py`, `the_one/interfaces/app.py`;
  - `the_one/interfaces/desktop/shell.py`, `takeover.py`, `session_state.py` (if a field is needed);
  - `the_one/platform/autostart.py` (`refresh()`);
  - `packaging/windows/frozen_entry_gui.py`;
  - `scripts/windows_test_copy.py`;
  - `packaging/macos/lifecycle.sh` (the bootstrap part of the leg 1 row), `packaging/macos/README.md` if its cap sums change;
  - `the_one/agents.md` ("Desktop launcher");
  - tests: `tests/test_desktop_shell.py`, `tests/test_desktop_takeover.py`, `tests/test_frozen_entry.py` (or wherever `frozen_entry_gui` is tested), `tests/test_windows_test_copy.py`, `tests/test_autostart.py`.

## Acceptance Criteria
- [ ] AC1. **The flag reaches the session.**
  - `cli_entry` passes `--hidden` (only after `app`) through `the_one.interfaces.app.run(hidden=…)` and `run_desktop(start_hidden=…)` to `DesktopSession(start_hidden=…)`. Any other argument after `app` is ignored, as today.
  - `packaging/windows/frozen_entry_gui.py` gains a pure `gui_args(argv) -> list[str]`: `[argv[0], "app", "--hidden"]` when `"--hidden" in argv[1:]`, else `[argv[0], "app"]`. Its `__main__` block uses it. A unit test pins it.
  - `packaging/macos/frozen_entry_mac.launch_args(["app", "--hidden"])` already keeps the flag: a test pins that too.
- [ ] AC2. **The splash on a hidden start.**
  - The splash is created with `hidden=True` and never shown.
  - `_main_shown` is set at splash setup, before `webview.start()`, so the main window's `loaded` handler destroys the splash once the page has loaded. On macOS this ordering matters: the splash's own `loaded` handler calls `_show_splash`, which returns early only when `_main_shown` is set.
  - On a hidden start the splash's `loaded` subscription is skipped, `_splash_bound` is not started, and `splash.events.shown.wait(15)` is skipped.
  - The splash is still the first window created before `webview.start()`, because pywebview 5.4 needs a master window.
  - When a hidden start ends up showing the window (no tray), the show happens as usual and the `loaded` handler still destroys the splash.
  - A normal launch creates and shows the splash exactly as today.
- [ ] AC3. **The tray wiring is one callable outside `shell.py`.** Step 5 of `_boot` (the tray probe, `build_tray`, `run_detached`, the `tray_mode` recording and the failure handling) moves to a function in the new module, with `_NoTrayError`.
  - The function takes the session and assigns `session._icon` itself, before `run_detached`, as today: `_on_closing`, `_close_to_tray`, `quit_desktop` and the Step 6 quit path rely on `self._icon`, which is Windows' only close-to-tray signal.
  - It returns whether a tray icon is running and sets `state.tray_running` to that boolean: False in Dock mode, on no tray, and on a failure.
  - When `run_detached` raises after `build_tray`, it clears `session._icon` to `None`, so a window shown later does not close to a dead tray (a fix to a pre-existing quirk). A test pins it.
  - The new module calls `tray.build_tray`, `desktop_host.detect_tray` and `desktop_host.choose_pystray_backend` through their modules, never through `from … import`. The existing tests patch them by dotted path (`tests/test_desktop_shell.py:447, 552, 633, 736, 1137, 1720, 1826`) and must keep working unchanged.
  - Normal launch: called after the show, as today. Every existing `test_desktop_shell.py` assertion about tray order, `tray_mode` values (`none`, `failed`, the detected mode, `dock`) and the F4 fallback still passes, unchanged or with only the patch target moved.
  - Hidden start: called before the show step. When it returns True, or when `state.tray_mode == "dock"` (macOS), the window is never shown and `window_control._mark_hidden()` records it. Otherwise, a failed Windows tray included, the window is shown exactly as a normal launch does, and the callable is not run a second time.
  - On macOS a hidden start also skips `wait_for_page_before_show`'s wait, since there is no show to delay.
- [ ] AC4. **Linux tray race.** On the hidden path only, when `detect_tray` reports `none` or `unavailable`, it is retried every 2 s for up to 20 s before the no-tray decision. Both bounds are module constants, so tests can shorten them. A normal launch probes once. Tests cover:
  - a tray that appears on the third probe (hidden, `tray_running` True);
  - one that never appears (window shown, `tray_mode` `none`);
  - a quit requested during the retry, which stops at once.
- [ ] AC5. **Bringing it back.**
  - On a hidden start, the tray's Open (`_on_show`) shows the never-shown window, and so does a macOS Dock click (`macos_dock.on_reopen`).
  - `GET /api/window/state` reports `visible` false before and true after. A unit test with the fake webview pins the sequence.
  - Quitting from the tray before the window was ever shown leaves `window-state.json` unchanged. A never-shown window's geometry is not saved, on any backend.
    - This uses a new `state.window_never_shown` field in `session_state.py`. Its default is False, meaning "shown", so the existing tests that call `_save_current_geometry` directly keep working.
    - The hidden branch sets it to True only when it keeps the window hidden.
    - `window_control._mark_visible()` clears it. That covers `_show_window`, the native-show fallback and the GTK activate path in `focus_window`.
    - `macos_dock.activate` also clears it, because macOS visibility is native.
    - `_save_current_geometry` returns early while it is True. That one gate covers `_on_closing`, `_on_quit`, `_path_s_begin` and the macOS terminate worker.

    Tests pin: no save while never shown; a save after `_on_show`, after `focus_window` and after a Dock `activate`. `handle_reopen` logs one line when it ends a hidden start (an INFO the macOS CI row reads).
- [ ] AC6. **Quiet second launch.**
  - `takeover._takeover(host, port, *, quiet=False)`: with `quiet=True`, no branch calls `_post_focus`. That covers the newer-or-same version and the failure fallbacks at `takeover.py:181-226`. Each branch logs one line saying the running instance was left alone.
  - An older running version is still quit and replaced, and the new one starts hidden.
  - `DesktopSession.run` passes `quiet=self.start_hidden`.
  - Tests cover each branch with `quiet=True` and `quiet=False`.
- [ ] AC7. **Without pywebview.** On the browser-fallback path, `start_hidden` is ignored and the browser tab opens as today. A test pins it.
- [ ] AC8. **Refresh at launch (DD5).** `autostart.refresh()` rewrites the entry with `launch_command()` only when `status().enabled` is true and the path from `registered_target()` does not exist. An entry pointing at another existing copy is left alone. It never creates an entry, and never rewrites a Windows entry marked off under StartupApproved.
  - `DesktopSession.run` starts it on a daemon thread after publishing the window, only when `is_frozen()`. It logs and swallows every error.
  - Unit tests cover, per backend: a missing target (rewritten), an existing other target (untouched), no entry (nothing created), Windows marked off (untouched), and a raising backend (swallowed).
- [ ] AC9. **Size and structure.**
  - `shell.py` ends at or below 1162 lines, and `tests/test_python_module_size.py` passes with no ceiling raised.
  - The new module is under 800 lines.
  - `tests/test_desktop_split_guard.py` passes: patch names only where they are defined.
  - `BootPolicy` gains no field unless needed. If one is added, `tests/test_boot_policy.py`'s table gains the column.
- [ ] AC10. **The `scripts/windows_test_copy.py` extension**, with pure-half tests in `tests/test_windows_test_copy.py`:
  - **(a)** Launching a test copy can pass arguments, at least `--hidden`, to the GUI exe. Today the launch is `cmd = [exe]`, lines 1897-1900. The arguments are validated against an allowlist: only `--hidden`.
  - **(b)** A command runs the test copy's console exe with `autostart on|off|status` and returns its output and exit code. It runs bounded, with the copy's scratch environment.
  - **(c)** `autostart-snapshot` records the operator's `HKCU\…\Run` and `…\Explorer\StartupApproved\Run` values named `GleepGlorp AI`, with their type and data, or their absence. It writes the record to a file under the helper's scratch root, and refuses to overwrite an existing snapshot.
  - **(d)** `autostart-restore` puts both values back exactly, recreating or deleting them as recorded, then deletes the snapshot.
  - **(e)** A snapshot is a prerequisite of anything that could write the entry. Each of these is refused unless a snapshot exists:
    - a test-copy `autostart on` or `off`;
    - every frozen `launch`, hidden or not: a frozen copy runs the launch-time refresh, and its settings route could write.

    The refusal exits 2 and names the rule.
  - **(f)** `--hidden` is allowed for the source launch (`[vpyw, -m, the_one, app, --hidden]`) as well as the frozen one.

  The Windows half uses `winreg` lazily, as the file does today. No other registry path is read or written.
- [ ] AC11. **Real Windows desktop check**, done by the Developer through the helper and recorded in the flight log with the commands and results:
  1. `autostart-snapshot`.
  2. Freeze and launch a test copy with `--hidden`. Check:
     - the helper's `windows` command reports the main window with `visible: false`;
     - `GET /api/window/state` on the copy's port reports `visible: false`;
     - the tray icon is present, as far as the helper can see. The icon belongs to `explorer`, so if the helper cannot see it, `tray: true` from `GET /api/window/autostart` stands in.
  3. While the window is still hidden, launch the test copy with `--hidden` a second time. This launch needs:
     - a different `--tree-id`, the same `--data-dir` and the same port (both pass the refusals, since the data dir is under the scratch root);
     - a separate check of the second process's exit, from its returned `launcher_pid` through `tree`, because `op_launch`'s readiness wait is answered by the first instance.

     Check: `visible` stays false (a non-quiet launch would flip it through `focus_window`), and the second process has exited.
  4. Show the window with `POST /api/window/focus` on the copy's port, with its scratch credential, which is never printed. Check: `windows` and `/api/window/state` report it visible. The tray's own Open cannot be driven: `click` is gated to the gate tree's own windows, and `show-window` needs an already-visible window. `_on_show` is covered by the unit test and the HAT.
  5. `autostart on`. Check: the Run value names the test copy's `the-one-app.exe --hidden`.
  6. `autostart status` prints `on`.
  7. `autostart off`. Check: the value is gone.
  8. Stop the copy.
  9. `autostart-restore`. Check: the operator's values equal the snapshot.

  If any step fails, `autostart-restore` still runs before the report.
- [ ] AC12. **Linux GTK path, best effort.** If this host has a display (WSLg: `$DISPLAY` or `$WAYLAND_DISPLAY` set), run the source app with `the-one app --hidden` on a scratch port of 8490 or higher and a scratch data dir under `$HOME`, started from a scratch working directory. WSLg has no StatusNotifier host, so this exercises only "retry for 20 s, then show, `tray_mode` `none`"; hidden-with-tray is left to the VMs. Record what happened. With no display, say so: the Flight Director's VM run before the HAT covers Linux.
- [ ] AC13. **macOS CI row.** Leg 1's `L9c` (uncommitted in this tree; read it first) gains, between `autostart on` and `off`:
  1. Make sure the app is not running first: `open -a` onto a running app triggers a reopen and shows its window. Then `launchctl bootstrap gui/$(id -u) <plist>`. Use the existing `poll_state`, `sget` and `live` helpers.
  2. Wait (bounded, inside the row's cap; raise `CAP_L9C` and the README sums if needed, within the 1450 s bound) until the app answers `GET /api/window/state` with `visible: false` and the process runs.
  3. `launchctl bootout gui/$(id -u)/ai.gleepglorp.GleepGlorpAI.login`, then quit the app through `the-one quit --wait`.

  On a cap hit, the row also boots the job out. The row records as INFO whether the app became the active app (focus taken at sign-in, accepted per DD4).
- [ ] AC14. **Docs.** `the_one/agents.md` "Desktop launcher" describes:
  - `--hidden`: the hidden splash, the tray before the show, the Linux retry, the quiet second launch and the macOS reopen exception;
  - the tray callable;
  - refresh at launch.

  The leg 1 "Start at sign-in" section links to it.
- [ ] AC15. ruff check and format pass, `make test-unit` passes, and `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes. If the gate says FULL, the report says `make gate-full` is needed before merge.

## Verification Steps
- AC1-AC9: `.venv/bin/python -m pytest tests/test_desktop_hidden_start.py tests/test_desktop_shell.py tests/test_desktop_takeover.py tests/test_desktop_split_guard.py tests/test_boot_policy.py tests/test_window_state.py tests/test_window_routes.py tests/test_autostart.py tests/test_frozen_entry.py tests/test_packaging_macos_entry.py tests/test_python_module_size.py -x --timeout 60 -q`.
- AC10: `.venv/bin/python -m pytest tests/test_windows_test_copy.py -x --timeout 60 -q`.
- AC11: the helper commands, run from WSL. Record each command and its result in the flight log, and confirm the restore by a fresh `autostart-snapshot`-style read compared with the record before deleting it.
- AC12: as described, or "no display".
- AC13: `bash -n packaging/macos/lifecycle.sh`. The row runs in CI at the HAT; the Flight Director dispatches it.
- AC15: ruff, `make test-unit`, then the gate. Record the query and its `standard gate: capped: ...` line.

## Implementation Guidance
1. **Read first.** Read `shell.py` `run()` and `_boot` (lines 575-1151) in full, then `takeover.py`, `window_control.py` (`_show_window`, `_mark_hidden`, `_no_tray_hide`), `macos_dock.on_reopen`, `boot_policy.py`, and the existing tests in `tests/test_desktop_shell.py`. These show how they fake pywebview and pystray (`StubTool`-style fakes, no mock libraries).
2. **Move the tray wiring first**, with no behaviour change. Extract Step 5 into the new module, with `_NoTrayError` (no test patches it). The function takes the session (for `_on_show`, `_on_quit` and the `_icon` assignment), the policy and a quit check, and returns the running bool (AC3). Run the existing desktop tests until they pass. The move frees about 35 lines.
3. **Then the hidden branch, keeping `shell.py`'s share to a few lines.** The line budget is tight: the hidden branch costs roughly what the move frees, and the ceiling is exactly 1162.
   - Put the whole decision in one new-module function that returns "keep hidden": the tray-before-show call, the Linux retry, the Dock check, `_mark_hidden` and `window_never_shown`.
   - In `shell.py`: the `start_hidden` field, the splash `hidden=` expression, the skipped waits and subscriptions, the early `_main_shown.set()`, one call, and one `if`.
   - Keep the normal path's statements in their current order: the existing tests pin that order.
   - Do not move the macOS wait loop: `tests/test_macos_dock_shell.py:86-87` patches `shell.MAIN_LOADED_BOUND`.
   - The retry's quit check uses a short polling seam (like the macOS wait loop's 0.05 s), so a quit is seen at once and tests do not sleep 2 s.
4. **Never-shown geometry.** Use `state.window_never_shown` as AC5 describes. It is not tied to `_main_shown`, which a hidden start sets up front.
5. **Existing tests that change.**
   - `tests/test_desktop_takeover.py:185` patches `takeover._takeover` with `lambda h, p: ...`. `run()` now passes `quiet=`, so update the lambda to accept it.
   - Nothing tests `frozen_entry_gui.py` today: `tests/test_windows_build_recipe.py:74` only greps it. Load it with `importlib.util.spec_from_file_location` in a new test. Importing it runs `ensure_stdio_streams()` and imports `the_one.main`, which is harmless, but its `__main__` block must not run.
6. **Takeover.** Add the `quiet` keyword. Every `_post_focus(host, port)` call in `_takeover` becomes a call to a small helper that focuses unless quiet, and logs.
7. **Refresh.** `autostart.refresh()` belongs in the module from leg 1. The launch hook in `run()` is one line: start a daemon thread when frozen. If even that pushes `shell.py` over its ceiling, put the hook inside the new module's post-publish function.
8. **The helper extension.**
   - Read `scripts/windows_test_copy.py`'s CLI (`main`, the subparsers) and its Windows half before adding commands.
   - Follow its rules: refusals exit 2 and name the rule; the pure half is tested on Linux; the Windows half is stdlib only.
   - The snapshot file holds only the two values: name, type, and base64 data for the binary value.
9. **The real desktop check last.** Check `uptime` first: freezing is heavy, so do it when the host is not running another session's gate. Wrap the whole check in snapshot and restore, as AC11 says.

## Edge Cases
- A quit (tray Quit, `the-one quit`) arrives during the hidden path's tray retry. `_abort_if_quit` and `state.quit_was_requested()` are honoured inside the retry loop.
- The tray icon starts but its run thread dies later. This is out of scope: it behaves as it does today after close-to-tray.
- `--hidden` with a saved maximised window state. The window is created hidden with the restored geometry; showing it later restores it as close-to-tray does today.
- At a Windows sign-in, explorer's taskbar may not exist yet when pystray starts; `run_detached` can return normally while the icon fails to appear. That would leave an invisible app. Accepted for this flight: the HAT's real restart is the check, and a failure there becomes a fix.
- WebView2 may not fire `loaded` for a never-shown window. Then the hidden splash stays hidden until quit, which is harmless. The real-desktop check records whether `loaded` fired.
- A hidden start whose page never loads. The splash is destroyed by the `loaded` handler only. If `loaded` never fires, the hidden splash stays hidden until quit, which is harmless. On quit, the existing teardown destroys both windows.

## Citation Audit
Checked 2026-12-10 against the worktree at `304fc4cf` (before leg 1's changes):
- `shell.py:575` `run()`; `:601-610` `_select_port`, then `_takeover`, with an early return when `is_ours`; `:735-743` splash `create_window(..., hidden=policy.splash_hidden_until_loaded)`; `:884-892` `_splash_bound`, then `splash.events.shown.wait(15)`; `:917` `main_win = webview.create_window(...)`; `:930-933` the `loaded` handler waits `_main_shown`, then destroys the splash; `:951-979` the macOS `wait_for_page_before_show` loop; `:983` `window_control._show_window(main_win)`; `:993` `_main_shown.set()`; `:1003-1045` Step 5 tray wiring; `:1050` `state.publish_window`; `:1135` `webbrowser.open(url)` (the fallback). Verified.
- `shell.py:439` `_on_closing` saves geometry before any hide; `:535` `_on_quit`; `:523` `_on_show`. Verified.
- `takeover.py:174-226` `_takeover`: `_post_focus` at the not-older branch, the failed-quit branch, the 404/405 branch, the unexpected-answer branch, the invalid-pid branch and the did-not-exit branch. Verified.
- `window_control.py:46` `_mark_visible`, `:50` `_mark_hidden`, `:54` `_show_window`. Verified.
- `scripts/windows_test_copy.py` — module docstring (the refusals, stdlib-only Windows half, lazy `winreg`, exit codes); `:1897-1900` launch `cmd = [exe]` (from the flight's design review). Verified.
- `the_one/main.py:94-97` — `app` calls `the_one.interfaces.app.run()`. Verified.
