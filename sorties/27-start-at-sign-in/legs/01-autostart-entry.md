# Leg: autostart-entry

**Status**: completed
**Flight**: [Start at sign-in](../flight.md)

## Objective
Let the packaged app read, write and remove its own start-at-sign-in entry on Windows, Linux and macOS. The new `the_one/platform/autostart.py` holds the module and backends. It is reached through `the-one autostart on|off|status` and through `GET`/`PUT /api/window/autostart`, the Windows installer turns it on through a checked-by-default task, and uninstall removes it. The launch sequence is untouched in this leg (`--hidden` is leg 2), but the entry already carries `--hidden`.

## Context
- Flight design decisions DD1-DD3, DD6, DD7, DD9 and DD10 (the unit, installer-CI and macOS `on`/`off` parts) in `../flight.md` are the spec for this leg. DD4 and DD5 (hidden start, refresh) are leg 2; DD8 (the page) is leg 3.
- The entry's command names `--hidden` now. Until leg 2 lands, a sign-in launch from it would fail on `frozen_entry_gui.py`'s argv (Windows ignores the flag, harmless), and on `cli_entry`, which ignores arguments after `app` (harmless). Nothing ships between legs: the flight commits once.
- Branch `sortie/27-start-at-sign-in` in the worktree `/home/cprch/projects/the-one/.claude/worktrees/sortie-27-start-at-sign-in`, with its own `.venv` (built 2026-12-10, `uv sync --all-extras --frozen`, exit 0). Run every command from the worktree with the worktree's `.venv`. Another session works in the main checkout (`/home/cprch/projects/the-one`, branch `flight/04-room-for-the-query`): never `cd` there, never use its `.venv`.
- The host is shared and was loaded (load average about 13) at leg design. Before a browser run or `make gate`, check `uptime` and `ps` for another session's test runs; at most 3 browser lanes host-wide, a gate never concurrent with another gate. Wait (in the background, for a completion notification) rather than pile on.
- **Never touch the real OS entry in this leg.** Tests use fake roots only; nothing in this leg writes to the real `HKCU`, `~/.config/autostart` or `~/Library/LaunchAgents`. The real Windows desktop check is leg 2's, wrapped in a registry snapshot and restore.

## Inputs
- Main `835178a6` plus the sortie artifacts (plan commit `304fc4cf`).

## Outputs
- New: `the_one/platform/autostart.py` (or a package `the_one/platform/autostart/` if a single file would pass about 500 lines), `tests/test_autostart.py` (split per backend if large), `tests/test_autostart_api.py`, `tests/test_cli_autostart.py`.
- Modified: `the_one/main.py`, `the_one/interfaces/web/window_api.py`, `the_one/interfaces/desktop/session_state.py` (one state field), `packaging/windows/lib.ps1` only if a helper is missing, `packaging/macos/README.md`, `.github/workflows/windows-packages.yml` (comments), `packaging/windows/the-one.iss`, `packaging/windows/lifecycle.ps1`, `packaging/macos/lifecycle.sh`, `.github/workflows/macos-packages.yml` only if a row needs wiring, `tests/test_windows_lifecycle_static.py`, `tests/test_packaging_metadata.py`, the docs (step 7).

## Acceptance Criteria
- [ ] AC1. `autostart.status()` returns an `AutostartStatus(supported, enabled, reason)`.
  - When `is_frozen()` is false: `supported=False, reason="source"`, and `enable()`/`disable()` raise `AutostartUnsupported`.
  - On macOS, when the `.app` path is under `/Volumes/` or contains `/AppTranslocation/`: `supported=False, reason="not_installed"`.
  - On a frozen Linux run with `APPIMAGE` unset and `sys.executable` not under `/opt/gleepglorp-ai/`: `supported=False, reason="not_installed"`. Neither variant can be registered there.
- [ ] AC2. **Windows backend** (against an in-memory fake registry).
  - `enable()` writes the string value `GleepGlorp AI` under `Software\Microsoft\Windows\CurrentVersion\Run`, with data `"<dir of sys.executable>\the-one-app.exe" --hidden` (the exe path quoted). It also deletes the `GleepGlorp AI` value under `Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run` if present.
  - `disable()` deletes both values; a missing value is not an error.
  - `status().enabled` is true only when the Run value exists and the StartupApproved value is absent, empty or not binary, or has an even first byte. Windows writes 0x02 or 0x06 for on and 0x03 for off; an odd first byte is off. Tests pin 0x02, 0x06 and 0x03.
  - `winreg` is imported only inside the real-registry implementation, so the module imports on Linux.
- [ ] AC3. **Linux backend** (against a temporary config root).
  - The AppImage variant (`APPIMAGE` given) writes `<config>/autostart/gleepglorp-ai-appimage.desktop`. The .deb variant writes `<config>/autostart/gleepglorp-ai.desktop`.
  - Each file has `[Desktop Entry]`, `Type=Application`, `Name`, `Icon`, `Exec`, `TryExec` and `X-GNOME-Autostart-enabled=true`.
  - **AppImage**, by the same rules as `packaging/linux/AppRun.in`:
    - `Exec`: the AppImage path through AppRun's Exec quoting (lines 62-72: escape `"`, `` ` ``, `$` and `\` with a backslash, double every backslash for the string layer, `%` becomes `%%`, wrap in quotes), then ` app --hidden`.
    - `TryExec`: the path through the string layer only (backslashes doubled, lines 13-14 and 75).
    - `Icon`: the icon id `gleepglorp-ai-appimage`. It resolves once AppRun's `integrate()` has installed the hicolor icon, which every menu launch does. When no such icon exists the desktop shows a generic icon, which is harmless for an autostart entry.
    - A path containing a control character (newline, tab, any character below 0x20) raises `AutostartError` before anything is written, as `AppRun.in:30-32` refuses it. A test pins it: a newline would otherwise inject a `.desktop` key.
    - The awkward path (a space, `%`, `"`, `$`, a backslash) is cross-checked against `AppRun.in`'s own awk through the `tests/test_packaging_apprun.py` harness, not only against hand-written strings.
  - **.deb**: `Exec=/usr/bin/the-one app --hidden`, `TryExec=/usr/bin/the-one`, `Icon=gleepglorp-ai`.
  - `$XDG_CONFIG_HOME` is used when set and absolute, else `~/.config`.
  - Each variant reads and writes only its own file.
  - `disable()` deletes the file and never writes `Hidden=true`.
  - `enabled` is false when the file has `Hidden=true` or `X-GNOME-Autostart-enabled=false`. That reading exists only for a file a person or a desktop's startup-apps tool edited; tests pin both values.
  - The file is written to a temporary file in the same folder, then renamed.
- [ ] AC4. **macOS backend** (against a temporary home). `enable()` writes `~/Library/LaunchAgents/ai.gleepglorp.GleepGlorpAI.login.plist` through `plistlib`, with:
  - `Label` = `ai.gleepglorp.GleepGlorpAI.login`;
  - `ProgramArguments` = `["/usr/bin/open", "-g", "-a", <the .app path>, "--args", "app", "--hidden"]`;
  - `RunAtLoad` true;
  - `LimitLoadToSessionType` `Aqua`.

  The `.app` path is derived from an executable path `…/X.app/Contents/MacOS/the-one`. The file is written through a temporary file and rename. `disable()` removes the file. `enable()` never calls `launchctl`.
- [ ] AC5. Every environment input is a parameter with the real value as its default, and tests pass explicit values: `sys.platform`, `$APPIMAGE`, `$XDG_CONFIG_HOME`, the home folder, `sys.executable` and `is_frozen()`. No test reads the host's real values.
- [ ] AC6. The literals `GleepGlorp AI`, `gleepglorp-ai`, `gleepglorp-ai-appimage`, `ai.gleepglorp.GleepGlorpAI` and `the-one-app` are held once in the module with a comment naming `packaging/product.toml`. A unit test parses `packaging/product.toml` with `tomllib` and pins each one equal to it.
- [ ] AC7. `launch_command()` returns the argv the entry runs (Windows `[exe, "--hidden"]`; Linux `[path, "app", "--hidden"]`; macOS the `open` argv). `registered_target()` returns the program path the current entry points at, or `None`. Leg 2's refresh needs both; this leg only provides and tests them.
- [ ] AC8. **The CLI.**
  - `the-one autostart status` prints `on`, `off` or `unsupported (<reason>)` and exits 0.
  - `on` and `off` print the resulting status and exit 0. On `AutostartError` they print the message to stderr and exit 1. On `AutostartUnsupported` they print `unsupported (<reason>)` to stderr and exit 1.
  - A missing or unknown subcommand prints usage to stderr and exits 2.
  - `main.py`'s usage text lists the `autostart` command.
- [ ] AC9. **The routes.**
  - `GET /api/window/autostart` returns exactly the keys `supported, enabled, reason, platform, tray`:
    - `platform` is one of `windows`, `linux`, `macos`;
    - `tray` is `state.tray_running`, a new field on the session state in `the_one/interfaces/desktop/session_state.py` (beside `tray_mode`, `:46`), which defaults to `None` and is set by leg 2.
  - With no desktop session (`window_control._mode() == "serve"`), `supported` is false and `reason` is `"no_desktop"`, checked before the module's own reasons.
  - `PUT /api/window/autostart` with `{"enabled": true|false}`:
    - returns the same shape after the change;
    - returns 409 `{detail}` when unsupported, whatever the reason, so a packaged `serve` is refused;
    - returns 500 `{detail}` with the OS message on `AutostartError`;
    - returns 422 on a missing or non-boolean `enabled`, or on extra fields (`extra="forbid"`).
  - Both handlers are plain `def`.
  - Both routes return 401 without a credential (the gate added the way `tests/test_encryption_status.py` adds it), and a route test that builds its own app is in `tests/test_api_app_guard.py::ALLOWLIST`.
- [ ] AC10. **The installer.**
  - `the-one.iss` `[Tasks]` holds `desktopicon` ("Create a &Desktop shortcut") and `autostart` ("&Start {#AppName} when I sign in") under one `GroupDescription: "Additional tasks:"`. Both are checked by default (no `unchecked` flag), and `autostart` has `Check: not IsUpgrade`.
  - `IsUpgrade` is true when the uninstall key for this AppId has an `UninstallString`. It checks both registry views, `HKLM64` and `HKLM32`, under `Software\Microsoft\Windows\CurrentVersion\Uninstall\{CAEEFB46-2698-4048-AD9F-0120D0B7174A}_is1`. The AppId is the literal in `the-one.iss`'s `[Setup]`. In Pascal code write it as a plain string, not through `ExpandConstant`.
  - Both new procedures guard on `FileExists(ExpandConstant('{app}\the-one.exe'))` with a log line, as the quit procedures do.
  - In `CurStepChanged(ssPostInstall)`, when `WizardIsTaskSelected('autostart')`, it runs `ExecAsOriginalUser('{app}\the-one.exe', 'autostart on', '', SW_HIDE, ewWaitUntilTerminated, RC)`, with a `Log` line before and one with the RC after. A False return or a non-zero RC is logged and never fails the install.
  - The uninstall step (`CurUninstallStepChanged(usUninstall)`, after `QuitThenKillUninstall`) runs `Exec('{app}\the-one.exe', 'autostart off', …, ewWaitUntilTerminated, RC)` with the same logging. A comment states the different-account limitation, matching the quit call's comment.
  - `tests/test_windows_lifecycle_static.py` pins:
    - the new setup procedure (`ExecAsOriginalUser(… 'autostart on'`);
    - the uninstall procedure (plain `Exec`, no `ExecAsOriginalUser`);
    - the call order in both event functions.

    Its existing assertions still pass: `QuitThenKillSetup`'s single wait, no `ExecAsOriginalUser` in uninstall or shared procedures, no Sleep or loops.
  - `tests/test_packaging_metadata.py` pins the two `[Tasks]` lines.
- [ ] AC11. **The CI rows.**
  - `packaging/windows/lifecycle.ps1` gains row `L12`, run after `L9` (the uninstall). By then `{app}` and `unins000.exe` are gone. The row:
    1. `Stop-App`, then a silent fresh install of `$InstallerN` through the existing `Invoke-Installer` (`lib.ps1:610`), which passes no task flags, as wanted.
    2. Check: the HKCU Run value `GleepGlorp AI` exists and its data names `{app}\the-one-app.exe`. Check: the Desktop shortcut exists at the all-users Public Desktop, `C:\Users\Public\Desktop\GleepGlorp AI.lnk` (`{autodesktop}` under `PrivilegesRequired=admin`; `Get-ProductShortcuts` scans only the Start Menu).
    3. `the-one.exe autostart off` (every CLI call bounded through `Invoke-ProcessBounded`, `lifecycle.ps1:124`), then a silent re-install of N over it. Check: the value is still absent, since the task is hidden on an upgrade.
    4. `autostart on`, then a silent uninstall. `unins000.exe /VERYSILENT` respawns a temp copy and returns at once, so `Wait-Until` the uninstall key (`$script:UninstallKey`) is gone, as `L9` does (`:553-557`), before reading HKCU. Check: the value is gone.
    5. On any failure mid-row, a best-effort `autostart off` and uninstall run at the end, `finally`-style, so the runner's profile is left clean.
  - Everything in `lifecycle.ps1` that counts or orders the rows moves to 12:
    - `$script:RowIds`, with `L12` after `L9`;
    - `Get-RowPlan` (`:589-604`), gaining an `Id = 'L12'` entry and a `Test-RowL12` function;
    - `Invoke-SelfTest`'s order string (`:644`) and row count (`:654` `-eq 11`, `:691` "eleven rows");
    - the header comment (`:5`, "rows L1-L11");
    - the `windows-packages.yml` comments that name the rows (`:24`, `:229`).

    `windows-packages.yml:155-164` runs `-SelfTest` before any build, so a missed count fails CI at once. `tests/test_windows_lifecycle_static.py` is updated: the `RowIds` pin (`:142`) and `test_lifecycle_rows_and_done_marker`'s loop, which gains `L12`.
  - `packaging/macos/lifecycle.sh` gains row `L9c` after `L9b` and before `L10` (which deletes the app). It needs:
    - a `CAP_L9C` (about 40 s) beside `CAP_L9B` (`:64-65`);
    - an entry in the `for entry in L1:$CAP_L1 … L10:$CAP_L10` run loop (`:843`), which is what actually runs the rows;
    - its `case` arm (`:776-777`).

    The row:
    1. Run `the-one autostart on` from the installed bundle. Check: the plist exists and `plutil -lint` accepts it.
    2. `autostart status` prints `on`.
    3. `autostart off`. Check: the plist is gone.
    4. If the cap fires, the plist is removed as well, since `cap_hit` (`:766`) only calls `stop_all`. CI is the only place the real `~/Library/LaunchAgents` is touched, which is acceptable.

    `packaging/macos/README.md` (`:87` "eleven steps", the cap sums at `:107` and `:115`, kept under the 1450 s bound) and the `macos-packages.yml` comments (`:24`, `:249-251`, `:277`) are updated. The `launchctl bootstrap` part is leg 2's.
  - Both rows follow their harness's existing PASS/FAIL/INFO style.
- [ ] AC12. **The docs.**
  - `docs/windows-install.md` describes the task (checked by default, first install only) and the different-account uninstall limitation.
  - `docs/linux-install.md` describes `the-one autostart on|off`, the per-variant file and that `TryExec` makes a leftover file inert.
  - `docs/macos-install.md` describes the launch agent, the "background item added" notice, that switching it off in System Settings → Login Items is not seen by the app, and that a copy run from the disk image or not moved to Applications cannot be registered.
  - `SECURITY-MODEL.md` gains a short "Start at sign-in (sortie 27)" section: a credentialed local caller can switch the app's own entry on or off, nothing else; the command is fixed by the app; GleepGlorp has no tool or proposal for it.
  - `the_one/agents.md` gains a "Start at sign-in (sortie 27)" section (module, backends, routes, CLI, installer task) and a pointer from the Windows, Linux and macOS packaging sections.
  - CLAUDE.md's Commands block gains one line for `the-one autostart`.
- [ ] AC13. ruff check and format pass. `tests/test_python_module_size.py` passes with no ceiling raised. `make test-unit` passes. `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes.

## Verification Steps
- AC1-AC7: `.venv/bin/python -m pytest tests/test_autostart.py -x --timeout 30 -q`.
- AC8: `.venv/bin/python -m pytest tests/test_cli_autostart.py -x --timeout 30 -q`.
- AC9: `.venv/bin/python -m pytest tests/test_autostart_api.py tests/test_api_app_guard.py tests/test_window_routes.py -x --timeout 30 -q`.
- AC10-AC11: `.venv/bin/python -m pytest tests/test_windows_lifecycle_static.py tests/test_packaging_metadata.py -x --timeout 30 -q`; `bash -n packaging/macos/lifecycle.sh`. The rows themselves run in CI at the HAT (the Flight Director dispatches `windows-packages.yml` and `macos-packages.yml` in `lifecycle` mode); this leg does not dispatch.
- AC10-AC11 also: `pwsh -NoProfile -File packaging/windows/lifecycle.ps1 -SelfTest` if `pwsh` is on this host (if not, say so in the report; CI runs it first).
- AC12: read-through (no doc-pin test exists for CLAUDE.md).
- AC13: `.venv/bin/ruff check the_one/ tests/ scripts/ evals/`, `.venv/bin/ruff format --check the_one/ tests/ scripts/ evals/`, `make test-unit`, then the gate (record the query and its `standard gate: capped: ...` line in the flight log).

## Implementation Guidance

1. **Module shape** (`the_one/platform/autostart.py`).
   - `AutostartStatus` is a frozen dataclass. `AutostartError(Exception)` carries the OS message. `AutostartUnsupported(AutostartError)` carries `reason`.
   - Backends are classes behind one small protocol: `read() -> bool | None` (None: no entry), `write(command)`, `remove()`, `target() -> str | None`.
   - A `_backend(platform=sys.platform, …)` factory picks one by `sys.platform` (`win32`, `linux`, `darwin`).
   - Public functions take keyword-only overrides for every environment input (AC5) and pass them to the factory.
   - Keep `the_one/platform/` conventions: look at `env.py` for style and logging. Use `logging.getLogger(__name__)`.

2. **Windows registry seam.**
   - A `_Registry` protocol: `get(key, name) -> tuple[object, int] | None`, `set_string(key, name, value)`, `delete(key, name)`.
   - `_WinReg` implements it with `winreg.OpenKey(HKEY_CURRENT_USER, key, 0, KEY_READ|KEY_WRITE)` or `CreateKeyEx`, importing `winreg` inside its methods.
   - A `FakeRegistry` dict implementation lives in the test file (not in the module).
   - The StartupApproved value is `REG_BINARY`. Read its first byte; write nothing to it.

3. **Linux quoting.** Port AppRun.in's Exec quoting (lines 53-87) to a Python function with the same rules, and test it with the awkward path from AC3. Do not shell out.

4. **The CLI** (`main.py`).
   - Add an `elif args[0] == "autostart":` branch calling a small `_autostart_command(args[1:]) -> int` (in `main.py` if it stays short, else in the autostart module as `cli(argv) -> int`). Then `sys.exit(...)`.
   - Update the usage block.
   - `main.py` is 146 lines; keep the branch thin.

5. **The routes** (`window_api.py`).
   - Add a `WindowAutostartBody(BaseModel)` with `enabled: bool` and `model_config = ConfigDict(extra="forbid", strict=True)`, so `"true"` and `1` are 422.
   - Add `GET` and `PUT` plain-`def` handlers. Both lazily import `window_control` and the autostart module, like the neighbours.
   - The `no_desktop` check comes first and reads `window_control._mode() == "serve"`. If importing `window_control` fails, treat it as `no_desktop`, the same rule as `window_state_get`'s fallback.
   - Map `AutostartUnsupported` to 409 and `AutostartError` to 500 with `HTTPException(detail=str(e))`.
   - Add `self.tray_running: bool | None = None` to the session state class in `the_one/interfaces/desktop/session_state.py`, beside `self.tray_mode` (`:46`), with a comment that leg 2 (hidden start) sets it when the tray icon starts. `window_control` imports that `state`.
   - Platform name map: `win32` → `windows`, `darwin` → `macos`, anything else → `linux`.
   - Look at `tests/test_window_routes.py` for how window routes are tested today, and follow it. For the 401 test, follow `tests/test_api_window_chrome.py:83-88`, which uses the real `app`, so no allowlist entry is needed. Add an `ALLOWLIST` entry in `tests/test_api_app_guard.py` only if the new test builds its own `FastAPI()` plus `include_router`.
   - `tests/test_api_name_rule.py` classifies only seven entity prefixes, and `/api/window` is not one of them, so the new `PUT` needs no classification.

6. **The installer.**
   - Read the whole `[Code]` section and `tests/test_windows_lifecycle_static.py` before editing. The static test slices procedures by name, so give the new procedures clear names:
     - `AutostartOnSetup`: setup-only, with `ExecAsOriginalUser`, called from `CurStepChanged`.
     - `AutostartOffUninstall`: plain `Exec`, called from `CurUninstallStepChanged` after `QuitThenKillUninstall`.
   - There is no `CurStepChanged` today; add one.
   - Check what `product.iss.in` defines for the AppId (the `[Setup] AppId` line uses a literal GUID with `{{`). Build the uninstall-key path from the same GUID text: Inno's key is `{GUID}_is1`.
   - `IsUpgrade` is evaluated when the Tasks page is built. Use `RegValueExists` against both `HKLM64` and `HKLM32`, as the AppId's uninstall entry is written in 64-bit mode on x64 (`ArchitecturesInstallIn64BitMode=x64compatible`).

7. **CI rows.**
   - Read `packaging/windows/lifecycle.ps1` in full first. Its helpers (`Set-Row`, `Add-Info`, the install and uninstall wrappers, `RowIds`) and the order rule (`L9` uninstall runs last today) shape the new row.
   - The row needs the setup exe that `L1` used for N; reuse the variable.
   - Read the Run value with `Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'GleepGlorp AI' -ErrorAction SilentlyContinue`.
   - The runner's account is both the installer's original user and the elevated one, which is what makes the check meaningful.
   - For macOS, read `packaging/macos/lifecycle.sh`'s row functions and dispatch `case` (line 776). Add the new id to the run order and the case.

8. **Docs and pins.**
   - Grep `tests/` for pins on `main.py`'s usage text, the `[Tasks]` section and the `/api/window/` route list. One example: an `ALLOWLIST` or route classification that lists every route (`tests/test_api_name_rule.py` classifies POST/PUT routes, so check whether a PUT under `/api/window/` must be classified there).
   - Update every pin you find in this leg.

## Edge Cases
- Windows: the Run key does not exist yet on a fresh profile. `CreateKeyEx` creates it, and `disable()` on a missing key is a no-op.
- Linux: the `autostart` folder does not exist. Create it with `mkdir(parents=True, exist_ok=True)`.
- macOS: the `LaunchAgents` folder does not exist. Create it.
- Linux: a hand-edited file with the same name but a different `Exec` still counts as our entry; `target()` reports its `TryExec`, falling back to the first `Exec` word.
- The CLI under a non-frozen run (developer shell) reports `unsupported (source)` and never writes.
- A `PUT` racing another `PUT`: last writer wins. That is acceptable (single operator).

## Files Affected
`the_one/platform/autostart.py` (new), `the_one/main.py`, `the_one/interfaces/web/window_api.py`, `the_one/interfaces/desktop/window_control.py`, `packaging/windows/the-one.iss`, `packaging/windows/lifecycle.ps1`, `packaging/macos/lifecycle.sh`, `docs/windows-install.md`, `docs/linux-install.md`, `docs/macos-install.md`, `SECURITY-MODEL.md`, `the_one/agents.md`, `CLAUDE.md`, tests as listed.

## Citation Audit
Checked 2026-12-10 against the worktree at `304fc4cf`:
- `the_one/interfaces/web/window_api.py` — plain-`def` handlers, lazy desktop imports, `router` included by `app.py` (module docstring). Verified.
- `the_one/interfaces/desktop/window_control.py::_mode` — `"serve"` when `state.session is None`. `::window_state` reports `"tray": state.tray_mode`. `tray_mode` is defined at `session_state.py:46` (design review). Verified.
- Design review (Developer, Sonnet) re-checked against the code: `lifecycle.ps1` `Get-RowPlan` (`:589-604`), `Invoke-SelfTest` (`:644`, `:654`, `:691`), `Invoke-ProcessBounded` (`:124`), the L9 wait (`:553-557`), `lib.ps1:583` `Get-ProductShortcuts` and `:610` `Invoke-Installer`; `macos/lifecycle.sh` `CAP_L9B` (`:64-65`), `cap_hit` (`:766`), the run loop (`:843`); `AppRun.in:13-14, 30-32, 62-72, 75`; `appimage.desktop.in:7`; `tests/test_api_window_chrome.py:83-88`; `tests/test_api_name_rule.py:23`. Verified.
- `packaging/product.toml` — `display_name = "GleepGlorp AI"`, `app_id = "ai.gleepglorp.GleepGlorpAI"`, `[linux] desktop_id = "gleepglorp-ai"`, `appimage_desktop_id = "gleepglorp-ai-appimage"`, `executable = "the-one"`, `[windows] gui_executable = "the-one-app"`, `cli_executable = "the-one"`. Verified.
- `packaging/windows/the-one.iss` — `[Tasks]` holds only `desktopicon`. `QuitThenKillSetup` uses `ExecAsOriginalUser(Exe, 'quit --wait', …)`. `QuitThenKillUninstall` uses `Exec`. `CurUninstallStepChanged(usUninstall)` calls it. There is no `CurStepChanged`. Verified.
- `packaging/windows/lifecycle.ps1:53` — `$script:RowIds = @('L1', …, 'L10', 'L11', 'L9')`, pinned at `tests/test_windows_lifecycle_static.py:142`. Verified.
- `tests/test_windows_lifecycle_static.py:54-80` — the setup and uninstall procedure assertions, and `QuitThenKillSetup`'s single `ewWaitUntilTerminated`. Verified.
- `tests/test_packaging_metadata.py:460` — pins the Desktop `[Icons]` line with `Tasks: desktopicon`. Verified.
- `packaging/macos/lifecycle.sh:776-777` — the row dispatch `case` (L1-L10, L9b). Verified.
