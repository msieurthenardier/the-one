# Sortie: Start at sign-in

**Status**: completed

## Charter

### Outcome
You can choose to have GleepGlorp start when you sign in to your computer, from Settings or the Windows installer, and it starts quietly in the background.

### Why Now
After a restart GleepGlorp does not come back until the operator opens it by hand, so routines and chats wait (operator, 2026-12-10: "its NOT launching after restart and I want it to (optionally)"). Nothing registers the app to start at sign-in today: the Windows installer (`packaging/windows/the-one.iss`) offers only a Desktop shortcut and a post-install launch, and Linux, macOS and Settings have nothing.

### Success Criteria
- [x] With **Start GleepGlorp when I sign in** on in Settings → General, signing in to the computer starts GleepGlorp on Windows, Linux and macOS; with it off, it does not.
- [x] The Windows installer offers the same choice as a checkbox beside **Create a Desktop shortcut**, both checked by default, on a first install; left checked, start at sign-in is on for the user who ran the installer.
- [x] A sign-in launch does not open the window: the app starts hidden in the tray (in the Dock on macOS), and opens its window instead only where no tray exists.
- [x] Uninstalling on Windows removes the start-at-sign-in registration.

### Constraints
- Off by default in the app (operator, 2026-12-10: "optionally"). The installer's checkbox is checked by default (operator, 2026-12-10, at mockup review), and an upgrade never changes the choice.
- Turning it on or off never needs elevation.
- The elevated Windows installer never writes the user's per-user registration itself (it could land in the wrong account).
- The toggle appears only in the desktop app, not in a browser on `the-one serve`.
- All three operating systems in this sortie (operator, 2026-12-10).

### Approved mockup
Canvas: https://claude.ai/artifact/LTUfa9Dj2DeoucQk2ThpP6 (private to the operator), drawn in the GleepGlorp AI design system's dark tokens.
- **Option A chosen** (operator, 2026-12-10): a new **Startup** page in the General group, right after Appearance. Option B (a section on Appearance) is not built.
- The states board (off, macOS and no-tray wording, in a browser, from source, could not change it) and the copy are the reference.
- Installer board, as revised at review (operator, 2026-12-10: "can the 2 check boxes be in one section? (both checked by default)"): one **Additional tasks:** group holding **Create a Desktop shortcut** and **Start GleepGlorp AI when I sign in**, both checked by default; the start-at-sign-in box shows on a first install only.
- It is a layout and copy reference; the build uses the existing `App.ui` factories (`toggle`, `renderPage`) and Inno Setup's standard Tasks page.

---

## Pre-Flight

### Objective
Make GleepGlorp able to register itself to start at sign-in on Windows, Linux and macOS, and start quietly when it does. A new module `the_one/platform/autostart.py` reads and writes the operating system's own start-at-sign-in entry for the installed app. `the-one app --hidden` starts the app without showing its window when a tray (or the macOS Dock) can bring it back. A CLI (`the-one autostart on|off|status`) and two routes (`GET`/`PUT /api/window/autostart`) drive the module. A new Settings → General → **Startup** page holds the switch, and the Windows installer gains a checked-by-default task that turns it on for the installing user.

### Open Questions
- [x] Default? → off in the app; checked in the installer (operator, 2026-12-10)
- [x] How does a sign-in launch appear? → hidden in the tray, Dock on macOS, window only where no tray exists (operator, 2026-12-10)
- [x] Which operating systems? → all three (operator, 2026-12-10)
- [x] Where in Settings? → a new General page, Startup, after Appearance (operator, 2026-12-10; mockup Option A)
- [x] Installer layout? → one group with the Desktop shortcut, both checked (operator, 2026-12-10)
- [x] HAT? → yes, on the operator's Windows PC; Linux is checked by the crew in the VM, macOS through the CI lifecycle job (operator, 2026-12-10: Windows is the only machine they will sign in on)
- [x] Where is the setting stored? → nowhere of ours: the OS entry is the truth (Flight Director; DD1)

### Design Decisions

**DD1. The operating system's own entry is the source of truth; no database row, no marker file.**
- On is "our entry exists and the OS would run it"; off is anything else. The Settings page, the CLI and the installer all read and write that entry.
- Reason: a person can turn start-up apps off outside GleepGlorp (Windows Settings → Apps → Startup or Task Manager; a Linux desktop's startup-apps tool). A stored flag would then lie; the entry cannot.
- Trade-off: on macOS 13 and later, switching a launch agent off in System Settings → Login Items is recorded in a system database the app cannot read, so the page can still say on. Accepted and written into `docs/macos-install.md` (the guide is at its word cap; DD8).

**DD2. One module, `the_one/platform/autostart.py`, with a backend per OS.**
- Public surface: `status() -> AutostartStatus` (`supported: bool`, `enabled: bool`, `reason: str | None`), `enable() -> AutostartStatus`, `disable() -> AutostartStatus`, `refresh() -> None` (DD5) and `launch_command() -> list[str]`.
- Supported only in a packaged build (`the_one.platform.env.is_frozen()`); from source, `reason = "source"` and `enable()` raises `AutostartUnsupported`. A source checkout must never register a venv path to run at sign-in.
- On macOS, a copy running from a mounted disk image (`/Volumes/…`) or translocated by Gatekeeper (`/AppTranslocation/`) is unsupported with `reason = "not_installed"`: the path it would register goes away. The page says "Move GleepGlorp to Applications to start it at sign-in." (copy beyond the approved states board, sent to the operator with the spec).
- Each backend takes its root as a parameter so tests run without touching the real OS: Windows a small registry interface with a `winreg` implementation and an in-memory fake; Linux the XDG config folder; macOS the user's `Library` folder. Every input that comes from the environment is a parameter with the real value as default, so tests pin it rather than inherit the host's: the backend choice (`sys.platform`), `$APPIMAGE`, `$XDG_CONFIG_HOME`, `sys.executable` and `is_frozen()`. `winreg` is imported lazily inside the Windows backend, so the module imports on Linux and macOS. Tests use plain fakes (`FakeLLM`/`StubTool` style), no mock libraries.
- Errors writing the entry raise `AutostartError` with the OS message; nothing is half-written (write to a temporary file, then rename, on Linux and macOS).

**DD3. The entry and the command, per OS.**
- **Windows:** the value `GleepGlorp AI` (the product's display name, from `packaging/product.toml`) under `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, data `"<install dir>\the-one-app.exe" --hidden` (the exe found as `Path(sys.executable).with_name(...)`, the GUI name from the product file's rendered constants).
  - `frozen_entry_gui.py` forces `sys.argv = [sys.argv[0], "app"]` today and would drop `--hidden`. A pure `gui_args(argv) -> list[str]` (like `frozen_entry_mac.launch_args`) returns `[argv0, "app", "--hidden"]` when `--hidden` is among the arguments and `[argv0, "app"]` otherwise; no other argument passes through. It is unit-tested on its own, since the module does work at import time.
  - Windows records a person's Startup-apps or Task Manager switch under `HKCU\...\Explorer\StartupApproved\Run` (first byte even = on, odd = off). `status()` reads it: a Run value marked off there is reported as off. `enable()` writes the Run value and deletes our StartupApproved value, so turning it on in GleepGlorp wins. `disable()` deletes both.
- **Linux:** `$XDG_CONFIG_HOME/autostart/<desktop id>.desktop` (default `~/.config/autostart`), with each variant's own desktop id: `gleepglorp-ai` for the .deb, `gleepglorp-ai-appimage` for the AppImage. Each variant reads and writes only its own file; with both installed and both on, the second launch at sign-in exits quietly (DD4). `Type=Application`, `Name`, `Icon`, `Exec`, `TryExec`, `X-GNOME-Autostart-enabled=true`.
  - AppImage (`$APPIMAGE` set): `Exec` is the AppImage path, quoted and %-escaped as `packaging/linux/AppRun.in` does for the menu entry, then `app --hidden`; `TryExec` is the AppImage path. Never `sys.executable`, which points into the temporary `/tmp/.mount_*`.
  - .deb (no `$APPIMAGE`): `Exec=/usr/bin/the-one app --hidden`, `TryExec=/usr/bin/the-one`.
  - `TryExec` makes a left-behind file harmless after the AppImage is deleted or the package removed (the .deb has no `prerm`, and this sortie adds none).
  - On is the file existing with neither `Hidden=true` nor `X-GNOME-Autostart-enabled=false`.
- **macOS:** `~/Library/LaunchAgents/ai.gleepglorp.GleepGlorpAI.login.plist`: `Label` the same id, `ProgramArguments` `["/usr/bin/open", "-g", "-a", "<path of the .app>", "--args", "app", "--hidden"]`, `RunAtLoad` true, `LimitLoadToSessionType` `Aqua`. The `.app` path is derived from `sys.executable` (`…/X.app/Contents/MacOS/the-one`).
  - A launch agent, not `SMAppService`: the build is ad-hoc signed only (`packaging/macos/build.sh`), and `SMAppService` login items need a properly signed app.
  - `open -g` goes through Launch Services (one Dock icon, no second instance from a raw exec). `frozen_entry_mac.launch_args` already turns `["app", "--hidden"]` through unchanged.
  - `enable()` only writes the file; it does not `launchctl load` it, which would start a second copy now. `disable()` removes the file; a job already loaded this session keeps running until logout, which is harmless. macOS shows its own "background item added" notice the first time; `docs/macos-install.md` says so.
- **Source of the names:** nothing in the running app reads `packaging/product.toml`. The module holds the display name, both desktop ids and the bundle id as literals with a comment naming `product.toml`, and a unit test pins them equal to it (the `the_one/about.py` `REPO_URL` pattern).

**DD4. `the-one app --hidden` starts without showing the window when something can bring it back.**
- `cli_entry` passes `--hidden` to `run_desktop(start_hidden=True)` → `DesktopSession(start_hidden=True)`. No other `app` flag exists or is added.
- **The splash is still created, hidden, and never shown.** pywebview 5.4's `webview.start()` raises with no window, and the first window is the backend's master (WinForms runs `app.Run()` on it; GTK creates it in `activate`), so "no splash" is impossible. A hidden start creates the splash with `hidden=True` (the macOS `splash_hidden_until_loaded` path already does), skips `_splash_bound` and the 15 s `shown.wait`, and sets `_main_shown` so the main window's `loaded` handler still destroys the splash. A unit test pins this.
- The main window is created hidden as today. **Tray wiring (Step 5 of `_boot`, about 40 lines) becomes one callable**, moved out of `shell.py`. A normal launch calls it after the show, as today; a hidden start calls it before the show step. That move is also where `shell.py` gets its room back.
- **The decision is "a tray icon is running, or Dock mode"**, not the platform: Windows records no tray mode today (`_PLAIN_TRAY` has `records_tray_mode=False`), so the callable reports whether the icon actually started. Tray icon running, or macOS Dock mode: the window stays hidden and the state is marked hidden through the existing helpers (`_mark_hidden`; the tray's Open or the Dock click brings it back, as after close-to-tray). Anything else, a failed tray on Windows included, shows the window exactly as a normal launch.
- **Linux tray race at sign-in:** the StatusNotifierWatcher may register after the app starts, so on the hidden path only, `detect_tray` is retried for a bounded time (about 20 s, polling every 2 s) before deciding there is no tray. A normal launch probes once, as today.
- A normal launch keeps today's order and behaviour; the change must not move a normal launch's show or tray steps (pinned by the existing `test_desktop_shell.py` tests plus new ones).
- A second launch with `--hidden` while the same version runs exits quietly: the flag suppresses `_post_focus` on every branch of `takeover._takeover` that calls it (`takeover.py:181-226`, including the failure fallbacks). An older version running is replaced as today, and the new one starts hidden. On macOS, `open -a` on a running app sends a reopen and `handle_reopen` shows the window (`packaging/macos/lifecycle.sh:268` relies on this), so the quiet second launch does not hold there; documented, accepted.
- macOS: Cocoa's `first_show` calls `activateIgnoringOtherApps_` even for a hidden master, so the app may take focus at sign-in despite `open -g`. Accepted for this sortie; the CI row notes it, and a fix is a follow-up candidate.
- Without pywebview (the browser-fallback path), `--hidden` is ignored and the launch opens the browser tab as today: nothing else could bring the app back.
- Checks the leg makes: quitting from the tray before the first show writes no bad `window-state.json` (`_on_quit` saves geometry on non-GTK backends); nothing depends on the working directory, which differs at sign-in (Windows Run: `System32`; `open`/launchd: `/`).
- **Size:** `shell.py` is at its ceiling (1162 in `tests/test_python_module_size.py::ALLOWANCE`, and the M32 debrief asks for it to shrink). The hidden-start logic and the tray callable live in a new module (for example `desktop/hidden_start.py`), and `shell.py` ends at or below its ceiling. If that cannot be done without reshaping teardown, the leg stops and reports (Adaptation Criteria) rather than raising the ceiling.
- `BootPolicy` gains no field unless the tray-before-show order needs one; if it does, `tests/test_boot_policy.py`'s table gains the column (the M32 F4 debrief warns the flag count is high).
- Risk: pywebview creating and loading a window hidden on WebView2 (Windows) and GTK (Linux), whose comment at `shell.py:862-864` says a window created inside the running loop is already mapped. The hidden-start leg verifies both on real hosts (DD10) before it lands.

**DD5. A launch repairs an entry whose target is gone; nothing else creates or repoints one.**
- When the packaged app starts (any `app` launch) and `status().enabled`, `refresh()` rewrites the entry with `launch_command()` **only when the registered target no longer exists** (the exe, the AppImage or the `.app` is missing): an AppImage moved, an app bundle moved, a reinstall to another folder.
- An entry pointing at another copy that still exists is left alone, so a second copy (a test copy frozen by `scripts/windows_test_copy.py`, a second AppImage) never takes over the installed app's entry.
- It runs off the UI thread, after the window or tray is up, and logs and ignores errors. It never creates an entry and never re-enables a Windows entry marked off under StartupApproved.

**DD6. A CLI: `the-one autostart on|off|status`.**
- Prints `on`, `off` or `unsupported (<reason>)`; exit 0 on success, 1 on `AutostartError` (message on stderr), 2 on bad usage. Added to `main.py`'s usage text.
- The Windows installer calls it (DD9), and it is how Linux and macOS crew and CI check the feature without a window.

**DD7. Two routes in `window_api.py`: `GET` and `PUT /api/window/autostart`.**
- `GET` returns `{supported, enabled, reason, platform, tray}`:
  - `platform`: `windows`, `linux` or `macos`.
  - `tray`: whether this session has a tray icon running (from the DD4 tray callable's result), `null` when unknown. The page's copy keys on `platform` first; only Linux uses `tray` ("opens its window" when false).
  - `reason`, checked in this order: `no_desktop` first (no desktop session, that is `the-one serve`, packaged or not; the same state `GET /api/window/state` reports as `mode == "serve"`), then the module's own reasons (`source`, then `not_installed`). The browser-test server is both from source and serve mode, so it reports `no_desktop`.
- `PUT {enabled: bool}` returns the same shape after the change; 409 `{detail}` whenever `supported` is false (a packaged `the-one serve` included); 500 `{detail}` carrying the OS message on `AutostartError`; 422 on a bad body. The handlers are plain `def`, like the rest of `window_api.py`, so FastAPI runs them in its threadpool.
- Behind the credential gate like every route except `/api/live`, and under the origin allowlist. The command is fixed by the app: no request field reaches the path or the arguments.
- `window_api.py`'s router is already included (`app.py:92`), so `api.py` and `app.py` are not touched. A route test that builds its own app adds its entry to `tests/test_api_app_guard.py::ALLOWLIST`.
- `SECURITY-MODEL.md` gains a short "Start at sign-in" note: a credentialed local caller can switch the app's own entry on or off, nothing else; GleepGlorp has no tool or proposal kind for it.

**DD8. The Startup page (mockup Option A).**
- A sixth General page, **Startup**, at `#settings/startup`, between Appearance and Date and time. New renderer file `static/js/areas/admin/startup-page.js`, through `App.admin.renderPage` and `App.ui.toggle`.
- Saves on choice (`PUT`), with the latest-request guard `date-time-page.js` uses; while saving the switch is disabled; on failure the switch returns to its previous state and an error line ("Couldn't turn on start at sign-in. The switch is back to off.", "Couldn't turn off …" likewise) shows the OS message under a collapsed "Technical details".
- Copy per platform, keyed on `platform` (Windows: "in the system tray"; macOS: "with its icon in the Dock"; Linux: "in the system tray", or "opens its window" when `tray` is false). `supported: false` shows the sentence for its `reason` (`no_desktop`, `source`, `not_installed`) and no switch.
- Registrations, as sortie 26 did for About: `settings-pages.js` `PAGES`, `areas/admin.js` (`GENERAL_SUBS` and `GENERAL_RENDERERS`), `router.js` `SECTIONS` and its header comment, the `static/index.html` script tag, the `system-page.js:8` comment, `the_one/gleepglorp/page.py::SETTINGS_LABELS`, `evals/checks.py`'s route list, `scripts/ui_capture.py`'s route list, `docs/ui-testid-registry.md`, `the_one/agents.md` "Settings nav and pages" and its "About page" section (lines 2718 "fifth and last General page" and 2723 "eight Settings pages").
- Pins that list the Settings pages are updated: `tests/test_settings_pages_static.py` (eight → nine), `tests/test_nav_helper.py:55-59`, `tests/test_gleepglorp_page.py`, and in `tests/browser/`: `_nav.py`, `_lists.py:248-252`, `test_flow_admin_settings_nav.py`, `test_router_core.py`, `test_flow_keyboard.py`, `test_flow_jump_to.py:52-56`, `test_flow_narrow_criteria.py:212-216`, `test_flow_gleepglorp_drawer_chat.py:804-808`. Before landing, the Developer greps for every other list of Settings pages (`appearance` beside `date-and-time`) and updates it. Jump to's empty list (cap 8) shows a different set once Startup sits mid-list; accepted, as in sortie 26, and its test updated.
- The app guide is at its word cap (`guide/settings.md` 599 words, `overview.md` 600, cap 600; `tests/test_gleepglorp_guide.py`). `settings.md`'s General list gains one short Startup line and §Saving names it with the save-on-choice pages, paid for by trims in the same file; `overview.md` only if it lists the pages, likewise trimmed. The OS caveats (macOS Login Items, the background-item notice, the Windows uninstall limitation) go in the install docs, not the guide.
- GleepGlorp gets no tool, fill or proposal for it: no platform prompt text changes, so no eval run.

**DD9. The Windows installer task and uninstall cleanup.**
> **Amended during the HAT (operator, 2026-12-12; leg `installer-choice`).** The upgrade rule below (`Check: not IsUpgrade`) is superseded. The box now shows on every install, preselected from the person's current setting (checked on a fresh install and on an upgrade from before 1.4.0), and setup applies it (on when checked, off when unchecked on an upgrade). The release version moves to 1.4.0. The original text is kept below as the record.
- `[Tasks]`: one group, **Additional tasks:**, holding `desktopicon` ("Create a &Desktop shortcut") and a new `autostart` ("&Start {#AppName} when I sign in"), both checked by default. `autostart` has `Check: not IsUpgrade`, so it shows on a first install only and an upgrade never changes the person's choice. `IsUpgrade` reads the existing uninstall key for this `AppId`.
- After files are installed (`CurStepChanged(ssPostInstall)`): when `WizardIsTaskSelected('autostart')`, `ExecAsOriginalUser('{app}\the-one.exe', 'autostart on', …, ewWaitUntilTerminated, RC)`, so the entry lands in the account that ran the installer, not the elevated one. A log line records the result; a failure never fails the install.
- Uninstall (`CurUninstallStepChanged(usUninstall)`, after the quit sequence, before files go): `Exec('{app}\the-one.exe', 'autostart off', …)`. It runs as the uninstaller's user, the same limitation the quit call already has (`the-one.iss` comment at `QuitThenKillUninstall`): when elevation used a different admin account, the person's own entry stays behind pointing at a missing exe, which Windows skips silently. Recorded in `docs/windows-install.md`.
- Static pins move with it: `tests/test_packaging_metadata.py` (tasks), `tests/test_windows_lifecycle_static.py` (`ExecAsOriginalUser` stays out of uninstall and shared procedures; the new procedure's waits are counted where the test counts them).
- Silent installs: `/TASKS` and `/MERGETASKS` work as Inno defines (`/TASKS` replaces the default selection, so `/TASKS=autostart` drops the Desktop shortcut; `/MERGETASKS` adds to it); a silent first install with defaults turns it on, consistent with the checked default.
- Naming: the installer says "GleepGlorp AI" (`{#AppName}`, as its shortcut and title do) and the app's page says "GleepGlorp", as the app's own copy does. Intended; both are on the approved boards.

**DD10. Verification apparatus.**
- **Unit:** each backend against its fake root (write, read, off-by-OS states, refresh, the AppImage quoting, the plist contents), the CLI, the routes (credential gate as `tests/test_encryption_status.py` adds it), `frozen_entry_gui` argv, the hidden-start decision table (tray up / none / failed / dock × hidden or not), and the quiet second launch.
- **Browser (settings lane):** the Startup page with `page.route` stubbing `GET`/`PUT /api/window/autostart` for supported-on, supported-off, a failed `PUT`, each platform's copy and the unsupported reasons (precedent: `tests/browser/test_flow_provider_models_patch.py`); one unstubbed test asserts the real `no_desktop` state on the test server.
- **Windows, real (hidden-start leg):** `scripts/windows_test_copy.py` cannot do this yet: it launches with `cmd = [exe]` (lines 1897-1900), with no arguments, no CLI operation and no registry snapshot. The leg extends it (pass arguments such as `--hidden`; run the console exe's `autostart on|off|status`; snapshot and restore the `GleepGlorp AI` Run and StartupApproved values) with tests in `tests/test_windows_test_copy.py`. The snapshot is taken before the first launch of the session and restored after the last, wrapping the whole real-desktop session, not only the CLI checks, so the operator's installed app keeps its entry and a test copy is never left to start at sign-in. Then the Developer checks `--hidden` (tray only, window opens from the tray), a second `--hidden` launch stays quiet, and `autostart on/off/status` against the real registry.
- **Installer (CI):** `windows-packages.yml` lifecycle (`lifecycle.ps1`) gains a row placed **after L9** (the uninstall), since every install after L1 is an upgrade and hides the task: a fresh install with no task flags (both default checked) → the Run value exists for the runner's account and points at the installed exe, and the Desktop shortcut exists; an upgrade install leaves the value alone; uninstall → the value is gone. `test_lifecycle_rows_and_done_marker`'s exact `RowIds` list is updated.
- **Linux (crew, before the HAT):** the QEMU GNOME VM (`packaging/linux/vm/`, autologin). Ubuntu (AppIndicator on) for the tray case, Debian GNOME (no AppIndicator) for the no-tray case. Install the .deb and, separately, the AppImage; `the-one autostart on`; reboot through QMP; the app process runs after login, the window hidden on Ubuntu and shown on Debian; `off` and reboot: not running.
- **macOS (CI):** `macos-packages.yml` lifecycle gains a row: `the-one autostart on` writes a plist that `plutil -lint` accepts; `launchctl bootstrap gui/$(id -u) <plist>` starts the app with no window shown; `launchctl bootout`, then `off` removes it. Real sign-in on a Mac is not checked (the operator has no Mac); recorded as residual risk in the debrief.
- **HAT (operator, Windows):** see Legs.
- No behavior-test spec: the observable is a real sign-in, which neither apparatus can drive; the HAT and the VM run cover it.

### Citation Audit

Verified against `origin/main` `835178a6` (the worktree), from the code survey and spot checks.

| Citation | Status |
|---|---|
| `the_one/main.py:94-97` — `app` calls `the_one.interfaces.app.run`; no `app` flags exist; `quit --wait/--no-wait` is the only flag handling | verified |
| `packaging/windows/frozen_entry_gui.py` — `sys.argv = [sys.argv[0], "app"]` before `cli_entry()` | verified |
| `the_one/interfaces/desktop/shell.py:834` `_boot`, `:983` `window_control._show_window(main_win)`, `:1010-1045` tray decided after the show, `:325` `_NoTrayError` | verified |
| `shell.py:892` — `_boot` waits up to 15 s for the splash's `shown` event; `:862-864` GTK maps a window created in the loop | verified (survey) |
| `the_one/interfaces/desktop/takeover.py:155` `_post_focus`, `:174` `_takeover` calls it on every "ours" path | verified |
| `the_one/interfaces/desktop/boot_policy.py` — Windows `_PLAIN_TRAY`, Linux `_DETECT_TRAY`, macOS `_NO_TRAY` with `initial_tray_mode="dock"`; `tests/test_boot_policy.py` pins every field | verified (survey) |
| `the_one/interfaces/web/window_api.py` — `router` with `/api/window/focus`, `/state`, `/quit`, `/chrome`; 100 lines | verified |
| `tests/test_python_module_size.py::ALLOWANCE` — `shell.py` 1162, `api.py` 5053, `app.py` 4067, each at its length | verified (survey) |
| `packaging/windows/the-one.iss` — `[Tasks]` only `desktopicon`; `PrivilegesRequired=admin`; `QuitThenKillSetup` uses `ExecAsOriginalUser`; uninstall uses plain `Exec` | verified |
| `packaging/linux/AppRun.in:53-87` — quoted, %-escaped `Exec` for the AppImage menu entry; `$APPIMAGE` set | verified (survey) |
| `packaging/linux/deb.desktop.in` — `Exec=the-one app`, `TryExec=the-one`; the .deb has no `postinst`/`prerm` | verified (survey) |
| `packaging/macos/build.sh:131-133` — ad-hoc signing only; bundle id `ai.gleepglorp.GleepGlorpAI` (`product.toml:14`); `frozen_entry_mac.launch_args` keeps `app` args | verified (survey) |
| `the_one/platform/env.py::is_frozen` | verified |
| `static/js/settings-pages.js` `PAGES`; `areas/admin.js` `GENERAL_SUBS`; `router.js` Settings rows (`:16-22` comment) | verified |
| `the_one/gleepglorp/page.py:44` `SETTINGS_LABELS` | verified |
| `static/js/areas/admin/date-time-page.js` — saves on choice through `PUT /api/time-settings` with a latest-request guard | verified (survey) |
| `tests/browser/test_flow_provider_models_patch.py` — `page.route` stubbing precedent | verified |
| `scripts/windows_test_copy.py`; `packaging/linux/vm/`; `.github/workflows/windows-packages.yml` and `macos-packages.yml` lifecycle modes | verified (survey) |

| `pywebview` 5.4 `webview/__init__.py:173-174` — `start()` raises with no window; the first window is the backend master (`platforms/winforms.py:652-669`, `gtk.py:629-635`); `cocoa.py:654-661` activates the app on first show | verified (Architect) |
| `the_one/interfaces/desktop/boot_policy.py:67,74` — `_PLAIN_TRAY` `records_tray_mode=False`, so Windows records no tray mode | verified (Architect) |
| `the_one/interfaces/desktop/host.py:261-287` — `detect_tray` probes once | verified (Architect) |
| `the_one/interfaces/web/app.py:92` — `window_api`'s router is already included; its handlers are plain `def` | verified (Architect) |
| `scripts/windows_test_copy.py:1897-1900` — launches with `cmd = [exe]`, no arguments | verified (Architect) |
| `guide/settings.md` 599 words, `overview.md` 600, cap 600 | verified (Architect) |
| `packaging/macos/lifecycle.sh:268` — `open -a` on a running app reopens its window | verified (Architect) |

### Prerequisites
- [x] Branch `sortie/27-start-at-sign-in` in its own worktree from main `835178a6`, apart from the Mission 40 flight 4 work in the main checkout.
- [x] Mockup approved, Option A, installer board as revised (operator, 2026-12-10).
- [x] The worktree's own `.venv` (`uv sync --all-extras --frozen`) at execution start; the main checkout's venv imports the other session's code.
- [x] Re-verified per leg at implementation time: Windows Python for `scripts/windows_test_copy.py` (`C:\Python312`), the Linux VM images (`packaging/linux/vm`), and `gh` access to dispatch `windows-packages.yml` and `macos-packages.yml`.

### Design Review
Cycle 1 (Architect, Opus, 2026-12-10): **approve with changes**, all incorporated:
- high: pywebview cannot start without a window, so the splash is created hidden and never shown (DD4)
- high: refresh could repoint the installed app's entry at a test copy; it now repairs only a missing target, and the registry snapshot wraps the whole real-desktop session (DD5, DD10)
- medium: hidden start decides on "tray icon running, or Dock", since Windows records no tray mode; tray wiring becomes one callable (DD4, DD7)
- medium: a bounded `detect_tray` retry for the Linux sign-in race; Ubuntu and Debian VMs for the two cases (DD4, DD10)
- medium: `no_desktop` is checked before `source`; `PUT` is 409 on a packaged `serve` (DD7)
- medium: the full Settings-page pin list, and the guide's word cap (DD8)
- medium: `windows_test_copy.py` needs extending; `/TASKS` replaces defaults; the CI row goes after L9 (DD10, DD9)
- medium: leg 1 too large; split into `autostart-entry` and `hidden-start` (Legs)
- low: takeover's every `_post_focus` branch; macOS reopen and focus taken at sign-in accepted; literals pinned to `product.toml`; per-variant Linux desktop ids; plain `def` handlers; injected environment inputs; `gui_args`; the app-guard allowlist (DD2-DD7)
- Answers to its questions: macOS from a disk image or translocated is unsupported (`not_installed`, new copy); the installer's "GleepGlorp AI" against the page's "GleepGlorp" is intended; `--hidden` is ignored on the browser-fallback path.

A second cycle was skipped: the fixes are precise and keep the structure (one module, one route pair, one new desktop module, one page), apart from the leg split, which is a sequencing change.

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete
- [x] Prerequisites verified (the venv and the per-leg apparatus are re-checked at execution)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
Three feature slices and a HAT (design review cycle 1 split the original leg 1, which held the whole backend, into two).
- Leg 1 `autostart-entry`: the autostart module and its three backends, the CLI, the routes, the installer task and uninstall cleanup, the CI lifecycle rows (Windows; the macOS row's `on`/`plutil`/`off` part), and the docs: `the_one/agents.md` packaging sections, `SECURITY-MODEL.md`, `docs/windows-install.md`, `docs/linux-install.md`, `docs/macos-install.md`. No change to the launch sequence.
- Leg 2 `hidden-start`: `app --hidden`, `gui_args`, the hidden splash, the tray callable moved out of `shell.py` and run before the show, the Linux tray retry, the quiet second launch, refresh at launch, the macOS row's `launchctl bootstrap` part, `the_one/agents.md` "Desktop launcher", the `windows_test_copy.py` extension, and the real-Windows-desktop check.
- Leg 3 `startup-page`: the page, its registrations and pins, the guide and the browser tests.

Gate per leg: `make gate`; leg 2 touches desktop-harness-adjacent code, so `make gate-full` before merge if the standard gate says FULL.

### Checkpoints
- [x] `the-one autostart on|off|status` works against each backend's fake root and the real Windows registry
- [x] `the-one app --hidden` stays in the tray on Windows and opens the window on a Linux desktop with no tray
- [x] `GET`/`PUT /api/window/autostart` with a credential only
- [x] The installer task turns it on for the installing user; uninstall removes it (CI lifecycle row)
- [x] `#settings/startup` renders each state from the mockup
- [x] `make gate` green

### Adaptation Criteria

**Divert if**:
- Hidden start needs `shell.py` above its ceiling or a reshaped teardown (stop, report; a teardown split is its own work).
- pywebview cannot create and load a hidden window on WebView2 or GTK without showing it.
- A second, independent design question appears (for example, GleepGlorp proposing the setting): escalate rather than widen.

**Acceptable variations**:
- The new module's name and split inside `the_one/platform/` and `desktop/`.
- Copy wording adjusted in the HAT.
- The CI lifecycle rows' exact numbering.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses.

- [x] `autostart-entry` - the autostart module and backends, `the-one autostart`, the `GET`/`PUT /api/window/autostart` routes, the installer task and uninstall cleanup, the CI lifecycle rows, docs and unit tests
- [x] `hidden-start` - `app --hidden` (hidden splash, tray before show, Linux tray retry), the quiet second launch, refresh at launch, the `windows_test_copy.py` extension; verified on the real Windows desktop with the registry snapshot and restore
- [x] `startup-page` - the Settings → General → Startup page, its registrations and every Settings-page pin, the guide, browser tests
- [x] `installer-choice` - added during the HAT (operator, 2026-12-12): the installer offers start at sign-in on every install, preselected from the current setting, applies it, and the version moves to 1.4.0
- [x] `hat` *(optional, operator opted in; step 1, the upgrade install, passed on 2026-12-12, and the operator skipped the rest to release: see the flight log)* - before it, the crew runs the Linux VM check and dispatches the Windows and macOS package builds. Then, on the operator's Windows PC with the CI-built installer: install with both boxes checked, restart, the app is in the tray with no window; Settings → Startup shows on; turn it off, restart, it does not start; turn it on, switch it off in Windows Settings → Apps → Startup, the page shows off; upgrade-install over it, the choice is kept; uninstall, the Run value is gone

---

## Post-Flight

### Completion Checklist
- [x] All legs completed
- [ ] Code merged (PR #435, squash-merged at the v1.4.0 release)
- [x] Tests passing
- [x] Documentation updated (`the_one/agents.md`, `SECURITY-MODEL.md`, the install docs, the app guide, `docs/ui-testid-registry.md`)

### Verification
`make gate` green on the branch (and `make gate-full` if it asks). Windows: the `hidden-start` leg's real-desktop check and the CI lifecycle row, then the operator's HAT. Linux: the VM reboot run (tray and no-tray). macOS: the CI lifecycle row with `launchctl bootstrap`; real sign-in on a Mac stays unverified and is named in the debrief.
