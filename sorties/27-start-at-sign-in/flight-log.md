# Flight Log: Start at sign-in

**Flight**: [Start at sign-in](flight.md)

## Summary
Charter agreed 2026-12-10 (operator). Planning in its own worktree, apart from the Mission 40 flight 4 work in the main checkout. Mockup approved (Option A, installer board revised). One Architect review cycle, approve with changes, all incorporated. Operator approved the spec with three legs plus the HAT; status `ready`.

### Flight Director Notes
- Qualification: one outcome (optional start at sign-in), one design cluster (how the app registers itself per OS, how a sign-in launch starts quietly, how the installer hands the choice to the app), one flight, no new subsystem. No overlap with Mission 40 (test tooling).
- Operator rulings, 2026-12-10: charter agreed; off by default; a sign-in launch starts hidden in the tray (Dock on macOS), opening the window only where no tray exists; all three operating systems in this sortie.
- Worktree: `.claude/worktrees/sortie-27-start-at-sign-in`, branch `sortie/27-start-at-sign-in` from main `835178a6` (another session is working in the main checkout on `flight/04-room-for-the-query`).
- Code survey (Explore agent): no autostart code anywhere. Key findings: `frozen_entry_gui.py` drops any argument; `_boot` shows the window before the tray is decided; a second launch raises the window (`takeover._post_focus`); macOS builds are ad-hoc signed, so a launch agent instead of `SMAppService`; `shell.py`, `api.py` and `app.py` sit at their size ceilings.
- Mockup: https://claude.ai/artifact/LTUfa9Dj2DeoucQk2ThpP6, two placements (A a Startup page, B a section on Appearance), the states board and the installer board, in the GleepGlorp AI design system's tokens.
- Operator rulings at mockup review, 2026-12-10: Option A; the installer's start-at-sign-in box sits in one group with the Desktop shortcut, **both checked by default** (charter criterion 2 and the default constraint revised to match; the app's own setting stays off by default); the HAT runs on the operator's Windows PC only.
- Flight Director calls: the OS entry is the source of truth (no stored flag); packaged builds only (a source checkout never registers a venv path); the installer task shows on a first install only so an upgrade keeps the choice; Linux is verified by the crew in the QEMU VM and macOS through a CI lifecycle row with `launchctl bootstrap`; real sign-in on a Mac stays unverified (named residual risk).
- Design review cycle 1 (Architect, Opus): approve with changes, two high (pywebview needs a window, so the splash is created hidden; refresh could repoint the installed app's entry at a test copy), eight medium, several low; all incorporated (flight.md "Design Review"). Second cycle skipped: precise fixes.
- Gate re-check: still one design cluster (how the app registers itself and starts quietly). The legs grew to three plus the HAT, past the soft limit of two, from implementation volume, not a second decision cluster; put to the operator (consolidate or keep three).
- Operator, 2026-12-10 ("go baby"): keep it a sortie with three legs plus the HAT; the macOS `not_installed` sentence approved; the accepted macOS gaps (focus at sign-in, reopen on a second launch, no real-Mac sign-in check) stand. Status `ready`.
- Execution start (2026-12-10): `/mission-control:agentic-workflow sortie 27`; status `in-flight`. Crew file `.flightops/agent-crews/leg-execution.md` loaded (Developer Sonnet; Reviewer Sonnet for security-adjacent diffs, Haiku otherwise; Accessibility Reviewer Sonnet for UI). Three autonomous legs (`autostart-entry`, `hidden-start`, `startup-page`), then `hat`.
- Environment: the worktree's own `.venv` (`uv sync --all-extras --frozen`, exit 0; imports the worktree's `the_one`). The host was loaded (load average about 13) by the other session; crew check `uptime`/`ps` before browser runs and gates.
- Leg 1 `autostart-entry` risk tier: **high**. It writes an OS persistence entry, adds a credentialed `PUT` route (a security-sensitive surface) and changes the installer's `[Code]`, which static tests pin. Developer design review runs before implementation.
- Leg 1 design review (Developer, Sonnet): approve with changes, all incorporated. High: `lifecycle.ps1`'s `Invoke-SelfTest` counts and orders rows (`-eq 11`, the order string) and `Get-RowPlan` needs the new row, or `-SelfTest` fails CI before any build. Medium: `tray_running` belongs in `session_state.py`; the macOS row needs its cap, run-loop entry, README sums and cap cleanup; AppRun's `TryExec`/`Icon` escaping and its control-character refusal; the Windows row's Public Desktop path, the uninstall respawn wait, `Stop-App` first, bounded CLI calls, cleanup on failure. Flight Director answers: Linux `disable()` deletes the file (the `Hidden=true` reading is for files edited outside the app); a frozen Linux run that is neither the AppImage nor under `/opt/gleepglorp-ai/` is `unsupported (not_installed)`. Second review skipped: precise fixes, structure unchanged. Leg 1 `ready`; implementation spawned (Developer, Sonnet).
- Leg 2 `hidden-start` designed while leg 1 implements. Risk tier: **high**. It changes the launch sequence's state machine (show and tray order, the splash), the single-instance takeover, and touches the operator's real Windows registry through the test-copy helper. Developer design review runs read-only alongside leg 1's implementation; leg 2 implementation waits for leg 1 to land.
- Leg 2 design review (Developer, Sonnet): approve with changes, all incorporated.
  - High:
    - the "never shown" flag is a separate `state.window_never_shown`, cleared by `_mark_visible` and `macos_dock.activate`, gating `_save_current_geometry` (not `_main_shown`, which a hidden start sets up front);
    - the tray Open cannot be driven by the helper, so the real-desktop check shows the window with `POST /api/window/focus` and leaves `_on_show` to the unit test and the HAT;
    - the second `--hidden` launch runs while the window is still hidden (a different `--tree-id`, the exit checked through `tree`).
  - Medium:
    - every frozen test-copy launch needs a registry snapshot, since the launch refresh could write;
    - `shell.py`'s budget is tight, so one new-module decision function;
    - tests that change (the takeover lambda, the dotted-path tray patches, a loader for `frozen_entry_gui`);
    - the tray callable assigns `session._icon` itself and clears it when `run_detached` raises.
  - Low: macOS `_main_shown` ordering; WSLg exercises only the no-tray path; the macOS row makes sure the app is not running before the bootstrap.
  - Flight Director answers: the no-tray fallback shows the window, and the `loaded` handler still destroys the splash; a pystray icon that silently fails at an early Windows sign-in is accepted for this flight, with the HAT restart as the check; `handle_reopen` logs when it ends a hidden start.
  - Second review skipped: the fixes are precise and the structure is unchanged. Leg 2 `ready`.
- Leg 3 `startup-page` designed. Risk tier: **low**: additive, one surface (a new General page), the established pattern sortie 26's About page set, with no shared-interface change (it consumes leg 1's routes). No design review; the flight-end Reviewer and the Accessibility Reviewer cover it. Status `ready`; it runs after leg 2 (the legs share the tree and the gate).

## Leg 1: autostart-entry

**Status**: landed (Developer, Sonnet; not committed).

- Built: `the_one/platform/autostart.py` (module, Windows/Linux/macOS backends, `exec_quote`, `cli`), `the-one autostart on|off|status` in `main.py`, `GET`/`PUT /api/window/autostart` in `window_api.py`, `tray_running` in `session_state.py`, the installer task (`autostart` beside `desktopicon`, `IsUpgrade`, `AutostartOnSetup`, `AutostartOffUninstall`, a new `CurStepChanged`), Windows lifecycle row L12 (after L9; counts, selftest and README moved to 12), macOS row L9c (cap 40, run loop, case arm, cap-hit cleanup, README sums 1340 s), the workflow comments and the Windows step renamed "Installer lifecycle (L1-L12)", and the docs (Windows, Linux, macOS install, SECURITY-MODEL, agents.md, CLAUDE.md).
- Finding: the uninstall key is `{GUID}}_is1` (two closing braces, the frozen identity), not `{GUID}_is1` as the leg text wrote; `IsUpgrade` and its test use the real key.
- New tests: `tests/test_autostart.py` (41), `test_cli_autostart.py`, `test_autostart_api.py`; additions to `test_windows_lifecycle_static.py` and `test_packaging_metadata.py`; `test_windows_packages_workflow.py` step-name pin. The AppImage quoting is cross-checked against the real rendered `AppRun` awk.
- Falsified (fix removed by editing, test run, fix put back): StartupApproved first-byte rule yes (2 cases failed); AppImage control-character refusal yes (2 failed); `no_desktop` before the module's reasons yes (1 failed); 409 on unsupported PUT yes (3 failed). The other tests were not falsified.
- Deviation: one `sed -i` slipped through on `tests/test_windows_packages_workflow.py` (a literal step-name rename; the hook did not block it). Result is identical to an Edit.
- `pwsh` is not on this host: `lifecycle.ps1 -SelfTest` and the new row were not run (CI runs `-SelfTest` first); the static tests pin the counts. `bash -n` on `lifecycle.sh` passes.
- Verification: ruff check and format clean; module-size test passes with no ceiling raised. `make test-unit`: 13904 passed, 1 failed: `tests/test_fake_platforms_seam.py::test_refuses[http://[::ffff:127.0.0.1]:8490]`, a URL guard in files this leg does not touch (not verified on the base; likely Python 3.13.12 behaviour).
- Gate query: "the new start-at-sign-in module, its autostart CLI command and the GET/PUT /api/window/autostart routes; a window route, the CLI usage text or the desktop session state breaking, or the Windows installer and lifecycle tests drifting". The gate stopped at its unit tier on the same failure, so no `standard gate: capped:` line was printed and no browser test ran; the leg changes nothing under `static/`. Re-run `THE_ONE_TEST_NETNS=1 make gate` once that test is fixed or accepted. No FULL-change line was printed (the gate did not get that far); the edited `.iss`/lifecycle/workflow files are packaging, so run `make gate-full` before merge if asked.

Flight Director, after leg 1:
- The seam-test failure is environmental. The worktree's `.venv` had been built on Python 3.13.12; the main checkout's runs 3.12.3. Python 3.13 changed `ipaddress` loopback handling for IPv4-mapped IPv6 addresses (`::ffff:127.0.0.1`), and that is exactly the case `test_refuses` covers. Fix: the worktree's `.venv` was rebuilt with `uv sync --all-extras --frozen --python 3.12` (exit 0, Python 3.12.3). On it, `tests/test_fake_platforms_seam.py` and the three new autostart test files pass (108 passed).
- Squawk candidates, to be logged at the debrief:
  - (a) the fake-platforms URL guard accepts `::ffff:127.0.0.1` under Python 3.13 (a latent defect once the project moves to 3.13);
  - (b) the shell-write hook let a `sed -i` into `tests/` and a heredoc append into `sorties/` through (both reported by the leg 1 Developer). The results are identical to Edit-tool writes; the hook gap is the defect.
- Leg 1's gate did not reach its browser tier. Leg 2's Developer runs the standard gate over legs 1 and 2 together on the rebuilt venv, with a query naming both. Leg 1 stays `landed`.
- Leg 2 implementation spawned (Developer, Sonnet).

## Leg 2: hidden-start

**Status**: landed (Developer, Sonnet; not committed).

- Built:
  - New `the_one/interfaces/desktop/hidden_start.py` (`wire_tray`, `keep_hidden`, `start_refresh`, `_NoTrayError`, the Linux retry constants). `shell.py` ends at 1135 lines (ceiling 1162, not raised).
  - Edited: `shell.py` (`start_hidden`, hidden splash, early `_main_shown`, skipped waits, tray call moved out), `takeover.py` (`quiet`), `session_state.py` (`window_never_shown`), `window_control._mark_visible`, `macos_dock.activate` and `handle_reopen`, `main.py`, `autostart.refresh()`, `frozen_entry_gui.gui_args`, `scripts/windows_test_copy.py`, macOS `lifecycle.sh` L9c (bootstrap, hidden check, bootout; cap 40 -> 140, README and workflow sums 1440 s), `the_one/agents.md` (Desktop launcher "Hidden start").
  - `app.run` needed no edit: it aliases `run_desktop`.
- Helper extension: `launch --hidden` (allowlist `--hidden` only, also for `--script` refusal), `launch --second-instance` (needs `--frozen` and its own `--tree-id`; lifts the busy-port refusal for that one port only when a live recorded frozen tree of ours owns the same port and data dir), `autostart on|off|status`, `autostart-snapshot`, `autostart-restore`. A snapshot is required for every frozen launch and for `autostart on|off`. The registry writes sit in one marked region; `test_windows_test_copy.py` now excludes that region from the old "never writes the registry" source scan and pins that the region touches only the two keys and the one value.
- Falsified (fix removed by editing, tests run, fix put back): hidden keeps window hidden when tray runs yes (7 failed); failed tray shows window yes (3 failed); quiet takeover never focuses yes (7 failed); never-shown geometry not saved yes (2 failed); refresh leaves another existing target alone yes (3 failed); helper snapshot prerequisite refusal yes (4 failed). Other new tests were not falsified.
- AC12 (Linux GTK, WSLg, `the-one app --hidden`, port 8491, scratch data under `$HOME`, since removed): `mode: booting` for about 20 s, then `visible: true`, `tray: none`; log "No system tray ... tray not started" then "hidden start: no way to bring the window back; showing it". Stopped by `POST /api/window/quit`.
- AC11 (real Windows desktop, scratch root `the-one-f5-s27`; the default root had lost its sentinel, so a fresh root was set up and frozen; commands run from WSL through the helper):
  1. `autostart-snapshot`: both operator values absent (`run` and `approved` not present).
  2. `freeze` (160 s). The first `launch` waited out the 60 s hands-off window (operator input), so `hands-off --timeout 240` ran first. `launch --frozen --hidden --port 8492 --data-dir data-s27 --tree-id main`: live 200. `windows`: the `GleepGlorp AI` window `visible: false`; a `...SystemTrayIcon` window present. `GET /api/window/state` `visible: false`; `GET /api/window/autostart` `tray: true`. `loaded` firing was not checked.
  3. `launch --frozen --hidden --second-instance --tree-id second` on the same port and data dir: the process (pid 3804) was gone from every recorded tree within 5 s; state stayed `visible: false`.
  4. `POST /api/window/focus`: `{"focused":true}`; state `visible: true`; `windows` shows the main window visible.
  5-7. `autostart on`: Run value `"...\the-one-f5-s27\src\dist\the-one\the-one-app.exe" --hidden`, StartupApproved absent; `status`: `on`; `off`: both values absent.
  8. `stop`: both trees `complete: true`; no listener on 8492.
  9. `autostart-restore`: `equal: {run: true, approved: true}`, values absent as snapshotted; the snapshot file was deleted.
  The credential was read only to authenticate and never printed. No sign-out, restart, other startup entry, operator data dir or operator port was touched.
- Verification: `ruff check` and `ruff format --check` clean; `make test-unit`: 14002 passed, 12 skipped. `bash -n packaging/macos/lifecycle.sh` passes; L9c itself runs only in CI (not run). `pwsh` is absent here, as in leg 1.
- Gate query: "start-at-sign-in changes across two legs: the new autostart module, the autostart CLI command and the /api/window/autostart routes; the hidden start (--hidden flag, hidden splash, tray wiring moved out of the desktop shell, tray before show, Linux tray retry), the quiet takeover on a second hidden launch, the launch-time autostart refresh and the windows_test_copy helper extension; what could break is desktop launch and close-to-tray, single-instance focus, the window routes and window state, and the installer and lifecycle pins". Result `THE_ONE_TEST_NETNS=1 make gate` rc 0: unit 13997 passed, 17 skipped; `standard gate: capped: 100 item(s) of at most 100 (floor 26, change 0, in-file 74, query 0, score 0)`; engines chromium; 3 capped lanes all rc 0. Leg 1's gate is closed by this run. No FULL line was printed; this tree edits packaging, workflow and helper files, so run `make gate-full` before merge to be safe.
- Notes: the shell-write hook blocked a read-only `python3 -c` JSON print once (false positive; used grep instead). A stray `sed -i` on `/dev/null` and an empty heredoc append to `tests/test_autostart.py` ran and changed nothing. The scratch root `the-one-f5-s27` (about a GB) remains under `%LOCALAPPDATA%\Temp`.

Flight Director, after leg 2:
- The combined standard gate (legs 1 and 2) passed on the 3.12 venv, which closes leg 1's gate as well. No FULL line was printed, but the tree edits packaging, workflow and helper files, so `make gate-full` runs before merge (the flight gate).
- The real Windows desktop check passed with the registry snapshot and restore (the operator had no `GleepGlorp AI` values; both restored as absent). Not checked: whether WebView2 fires `loaded` for a never-shown window; the HAT will see whether a hidden splash lingers.
- Squawk candidate (b) gains evidence: a stray `sed -i` on `/dev/null` and an empty heredoc append to `tests/test_autostart.py` also ran (no change), and the hook blocked a read-only `python3 -c` once (a false positive).
- The Windows scratch root `the-one-f5-s27` is left in place until after the HAT; it is removed then.
- Leg 3 implementation spawned (Developer, Sonnet).

## Leg 3: startup-page

- Added `areas/admin/startup-page.js` (`App.admin.renderStartupPage`, returns `{destroy}`): `App.ui.toggle` `startup-toggle`, disabled until the GET answers and while a PUT is pending; help and foot lines keyed on platform, `tray` and `reason`; failure puts the switch back and fills the `startup-error` role=alert region with the sentence and the detail under a collapsed `App.ui.disclosure` "Technical details" (`startup-error-details`); a module-level `latest()` guards load and save; `destroy()` invalidates it.
- Registered Startup second in General: `settings-pages.js`, `admin.js` (`GENERAL_SUBS`, `GENERAL_RENDERERS`), `router.js` (`SECTIONS` and header table), `index.html`, `system-page.js` comment, `page.py::SETTINGS_LABELS`, `evals/checks.py::_SETTINGS_SECTIONS`, `scripts/ui_capture.py` (`settings-startup`). Pins updated: `test_settings_pages_static` (nine), `test_nav_helper`, `test_gleepglorp_guide` and `test_evals_gleepglorp_checks` (sample routes), `_nav.py`, `_lists.py`, `test_flow_admin_settings_nav`, `test_router_core`, `test_flow_keyboard`, `test_flow_jump_to` (the empty palette's first seven still end at About; the "settings" query now hits the 8-match cap, so it expects the first eight), `test_flow_narrow_criteria`, `test_flow_gleepglorp_drawer_chat`.
- Deviation: `admin-startup-heading` is the h1's `id` (as `admin-about-heading` is), not a `data-testid`, because `pageHeader` sets only an id and `test_registered_testids_exist_in_source` rejects a registry row for it. Tests use `#admin-startup-heading`; not in the registry. Other testids registered (`startup-page`, `-toggle`, `-help`, `-foot`, `-error`, `-error-details`, `-unavailable`) and the `settings-nav-` row.
- `tests/test_evals_freeze.py`: the frozen `checks.py` digest was updated (one allow-list entry, same as sortie 26; the gate caught it).
- Guide: `settings.md` gains a Startup line and Saving names it, paid for by trims in the Date and time and Built-in tools lines; `overview.md` lists Startup, trimmed by one sentence (the cap test failed at 601 words first). `agents.md` About section updated (fifth General page after Startup, nine pages, Jump to cap).
- `tests/browser/test_flow_settings_startup.py`: 15 tests (Windows off, disabled-until-GET, toggle on sends PUT, save failure reverts, off-direction failure, help refresh from the response, macOS, Linux tray and no tray, four unsupported reasons, GET failure, unstubbed no_desktop). The input is visually hidden, so tests click the track.
- Falsified (fix removed by editing, run, put back): save failure reverts the switch and shows the error yes (2 failed); unsupported reasons render no switch yes (4 failed); unstubbed no_desktop yes (1 failed).
- Verification: static guards (ui_guards, token_definitions, design_tokens_a11y, ui_ownership, ui_control_inventory, area_module_size, run_tests_lanes, guide) pass; ruff check and format clean; the gate's unit tier 14000 passed, 17 skipped; browser: 100 items, chromium, `failed=-`.
- Gate query: "a new Startup page in Settings General with a save-on-choice switch for start at sign-in, and the Settings page lists (nav, router, jump to, page labels) gaining a ninth page; a Settings nav, Jump to or page label showing the wrong pages or order, or the new switch not saving or reverting"
- Gate line: `standard gate: capped: 100 item(s) of at most 100 (floor 26, change 74, in-file 0, query 0, score 0)`. No FULL line printed (the first gate run failed only on the evals freeze digest, then passed). The tree edits packaging and workflow files from earlier legs, so `make gate-full` runs before merge.

## Review fix pass 1

- Focus (a11y 1): `startup-page.js` `onChange` records whether the switch had focus before `setDisabled(true)` and refocuses `toggle.control` after the repaint, on both the success and failure paths.
- describedby (a11y 2): help and foot paragraphs get `App.ui.util.uid` ids and `paintSupported` sets `aria-describedby="<help> <foot>"` on the switch on every paint (help/foot are also rebuilt if detached).
- `window_autostart_put`: the final `_autostart_state()` is inside a try; `AutostartError` gives a 500 with the OS message. New unit test `test_put_status_read_error_after_a_write_is_500_with_the_message` (falsified: yes, failed with the try removed).
- `packaging/macos/lifecycle.sh`: the L9c header line wrapped.
- New browser tests in `tests/browser/test_flow_settings_startup.py`: `test_switch_keeps_focus_after_a_successful_and_a_failed_save` (falsified: yes, failed with the failure-path refocus removed) and `test_the_switch_is_described_by_the_help_and_foot_lines` (falsified: yes, failed with the aria-describedby line removed). Fixes restored by editing.
- Verification: startup lane file 17 passed; static guards (429) pass; ruff check and format clean; unit tier 14001 passed, 17 skipped; 3 capped browser lanes rc=0 (Chromium).
- Gate query: "The Startup settings page now keeps keyboard focus on the switch after a save succeeds or fails, ties the help and foot lines to the switch with aria-describedby, and PUT /api/window/autostart returns a 500 with the OS message when the status read after the write fails; a wrong focus or describedby change could break other Settings pages or the autostart API"
- Gate line: `standard gate: capped: 100 item(s) of at most 100 (floor 26, change 74, in-file 0, query 0, score 0)`. No FULL line; the flight as a whole still needs `make gate-full` before merge.

## Flight review

Flight Director notes:
- Flight-end Reviewer (Sonnet; the flight is security-adjacent: a credentialed `PUT` route and OS persistence entries): `[HANDOFF:confirmed]`, nothing blocking. It added no new cryptography, found no redundant tests, and all three gate queries name what their diffs touch. Two non-blocking findings: the post-write status read sat outside the `try` in `window_autostart_put`; the `lifecycle.sh` L9c header comment was one long line.
- Accessibility Reviewer (Sonnet): nothing blocking. Two non-blocking findings: focus was lost after a save (WCAG 2.4.3, 3.2.2); the help line was not tied to the switch (1.3.1, 3.3.2).
- All four were sent to one fix pass (Developer, Sonnet; "Review fix pass 1" above): three new tests, each falsified; standard gate passed.
- Re-review of the fix pass (Sonnet, read only, no tests so the host stayed free for the full gate): `[HANDOFF:confirmed]`, no issues.
- `make gate-full` (both engines, `THE_ONE_TEST_NETNS=1`, `TEST_TIMEOUT=3600`) started on a quiet host (no other test process; load falling from about 16 to 7).
- `make gate-full` result:
  - Unit tier: 14001 passed, 17 skipped.
  - Browser: 25 of 26 lanes passed in both engines (`PARALLEL_RESULT rc=1 total=3490s lanes=26 engines=chromium,webkit failed=layout`).
  - The `layout` failure was a single test: `tests/browser/test_flow_narrow_chats_filter.py::test_panel_never_wraps_overlaps_or_overflows[webkit-900x700]`. The agent filter's count badge was not visible within 5 s.
  - Why it is not this flight's: the lane ran 979 s against a 780 s budget, under load. The flight touches no chats-list or filter code; its only `layout`-lane edit is `test_flow_narrow_criteria.py`'s Settings page pin. Re-run alone in WebKit, the file passed (2 passed).
  - Accepted as a timing flake and logged as a squawk candidate (c) for the debrief.
- Legs 1-3 marked `completed`; the flight commits once.

## Commit, PR and pre-HAT checks

- Commit `c2710b90` "sortie/27: Start at sign-in" (66 files), pushed; the remote head was verified as `c2710b90` before each dispatch. Draft PR #435. `pr-lint`: success.
- CI dispatches on `c2710b90`:
  - `windows-packages.yml` mode=lifecycle: run 48745746435 (L1-L12, including L12 start at sign-in).
  - `macos-packages.yml` mode=lifecycle: run 48745754851 (including L9c).
  - `linux-packages.yml`: run 48745834615 (the .deb and AppImage for the VM check).
- Linux VM check: the `packaging/linux/vm/` base images had never been provisioned on this host (no `$HOME/the-one-m32-vm`, no `m32/qemu` image). Flight Director call (a test-setup detail): provision them now (Docker 29.9.3, `/dev/kvm`, 752 GB free) and run the planned check, delegated to one crew agent.

## Linux VM check

Run 48745834615 (linux-packages on `c2710b90`): success; `gleepglorp-ai_1.3.0_amd64.deb` and `GleepGlorp_AI-1.3.0-x86_64.AppImage` downloaded. Provisioning: `m32/qemu` built; Debian base 512 s, Ubuntu base about 30 min (ISO download plus unattended install); no apparatus failures. Total wall time about 64 min. Guests: Ubuntu 26.04.1 (tray) and Debian 13 trixie (no tray). AppImage lived at `~/Applications/GleepGlorp_AI-1.3.0-x86_64.AppImage`. Each reboot was `sudo reboot` over ssh; checks were made about 75-90 s after the guest came back (about 85 s of uptime at check).

| guest | package | on + status + file | reboot: running, window | off + reboot: not running, file gone | uninstall |
|---|---|---|---|---|---|
| Ubuntu | .deb | pass: `off`, `on`, `on`; `gleepglorp-ai.desktop`, `Exec=/usr/bin/the-one app --hidden`, `TryExec=/usr/bin/the-one` | pass: pid 1978 `/usr/bin/the-one app --hidden`; `/api/window/state` visible=false, mapped=false, tray=indicator; autostart enabled, tray=true | pass: `off`, directory empty, no process | pass (`apt remove`) |
| Ubuntu | AppImage | pass: `gleepglorp-ai-appimage.desktop`, `Exec="<path>" app --hidden`, `TryExec=<path>` | pass: pid 1944 (mount) + 2050 (AppImage) `app --hidden`; visible=false, mapped=false, tray=indicator | pass | pass (file removed) |
| Debian | .deb | pass: same file as Ubuntu | pass: pid 1099; visible=true, mapped=true, tray=none; window shown on screen; autostart enabled, tray=false | pass | pass |
| Debian | AppImage | pass | pass: pid 1099 (mount) + 1161; visible=true, mapped=true, tray=none | pass | pass |

`/api/live` returned ok in all four boots. Before each "off" the app was quit with `quit --wait` (the reboot would have otherwise been the only thing stopping it); after the reboot no `the-one` or AppImage process was present and `~/.config/autostart` was empty. Screendumps (scratchpad `/tmp/claude-1000/s/614947475010/scratchpad/linuxvm/`): `ubuntu-deb-boot1.png` (desktop, tray icon top right, no window), `ubuntu-appimage-boot1.png`, `ubuntu-deb-off.png`, `ubuntu-appimage-off.png`, `debian-deb-boot1.png` (app window open, dock icon), `debian-appimage-boot1.png`, `debian-deb-off.png`, `debian-appimage-off.png`.

Deviations: none from the flight's expectation. Notes: the guest had no `curl`, so the window state was queried with a small Python script (credential read in-guest, never printed); the first boot's check at about 85 s left no timing to separate the 20 s tray retry from the first show, only the end state (window visible on Debian). Data dirs (`~/.local/share/the-one`) are left behind by uninstall, as designed. Both guests stopped with `vm.sh down`; base images left in place.

## CI lifecycle results and HAT start

- `windows-packages` 48745746435: success. Row L12 passed:
  - a fresh install wrote the Run value `"C:\Program Files\GleepGlorp AI\the-one-app.exe" --hidden`, and the Desktop shortcut exists;
  - `off` survived an upgrade install;
  - uninstall removed the value.
- `macos-packages` 48745754851: success. Row L9c passed: `autostart on` writes a valid launch agent, and `off` removes it.
- `linux-packages` 48745834615: success.
- HAT setup:
  - The operator's PC has GleepGlorp AI 1.3.0 installed and running, and the CI build is also 1.3.0. A run over it would be an upgrade and hide the start-at-sign-in task, by design.
  - HAT step 1 therefore starts with an uninstall, which keeps `%LOCALAPPDATA%\the-one` (docs/windows-install.md "Uninstalling").
  - The CI installer was copied to `C:\Users\cprch\Downloads\gleepglorp-sortie27\the-one-setup-1.3.0.exe` (sha256 prefix b5a325669ce450bb).

## Leg 4: installer-choice

Implemented (uncommitted): `the-one.iss` (autostart task has no `Check:`; `UninstallKeyName`, `ReadUninstallValue`, `VersionKey`, `CommandLineSetsTasks`, `PreviousAutostartIsOn`, `InitializeWizard`, `AutostartOffSetup`, `IsUpgradeRun`), `lib.ps1` (`Invoke-Installer` gains `-ExtraArgs`), `lifecycle.ps1` (L12 reworked to 7 steps), version 1.4.0, `docs/releases/v1.4.0.md`, docs.
- Deviation: the version-pad loop is a `for`, not a `while`, because `tests/test_windows_lifecycle_static.py` bans `while ` in `[Code]`.
- Falsified pins: the autostart `Check: not IsUpgrade` pin (both tests failed with it back) and the `else if IsUpgradeRun then AutostartOffSetup` pin (failed with it removed). The other new pins are text pins and were not individually falsified.
- Unit tier: `make test-unit` 14010 passed, 12 skipped (standalone run). ruff check and format clean.
- Gate: `THE_ONE_TEST_NETNS=1 make gate QUERY='The Windows installer autostart task is now offered on every install with a preselection, the release version moved to 1.4.0, and release notes and lifecycle row L12 were reworked; could break packaging static pins, the About page release link, release notes parsing and version-dependent tests'`.
  - It stopped in its unit phase: 1 failed, 14004 passed. The failure is `tests/test_chat_search_api.py::test_search_p95_over_a_thousand_chats_is_under_300_ms` (a latency bound, 0.85 s against 0.3 s). It also failed in isolation, and the host load average was 45 (another session's work), so it is load-induced; it passed in the earlier standalone unit run. No `capped:` line was produced because the gate never reached selection. The browser phase has NOT run. Needs a re-run of `make gate` on a quiet host.
  - This is not a FULL change by the harness rules (no dependency or harness edit beyond the PowerShell `lib.ps1` helper), so `make gate-full` is not strictly required, but the Windows CI lifecycle run is the proof for the installer rows.

## Review fix pass (leg 4)

- `PreviousAutostartIsOn` now returns `ExecOk and (RC = 0)`; the pin in `tests/test_windows_lifecycle_static.py` follows. Falsified: with the weak `Result := (RC = 0);` back, `test_status_probe_runs_as_the_original_user_with_no_temp_file` failed; restored.
- Comment added by `CommandLineSetsTasks` (`/LOADINF=` not scanned; failed status read on a 1.4.0+ upgrade applies off).
- Redundant pins removed: the `AutostartSinceVersion = '1.4.0';` assertion (the `ISS.count("'1.4.0'") == 1` pin stays) and the `"Check:" not in` clause in `tests/test_packaging_metadata.py` (the static test keeps it).
- `docs/releases/v1.4.0.md` reworded per the rule table (box ticked to match the current setting; Notes bullet; macOS Dock). Leg 04 AC1-AC7 ticked; AC8 left open.
- Gate: `THE_ONE_TEST_NETNS=1 make gate QUERY='The Windows installer start-at-sign-in box is now offered and preselected on every install, the release version moved to 1.4.0 with new release notes; could break packaging static pins, release notes parsing and the About page version'`.
  - Stopped in the unit phase (host load average about 40, no other test process of mine): 2 failed, 14003 passed, 17 skipped. No `capped:` line, since selection was never reached; the browser phase did NOT run.
  - Failures: `test_search_p95_over_a_thousand_chats_is_under_300_ms` (failed again in isolation, 0.48 s against 0.3 s at load 36: load-induced, untouched) and `tests/test_chat_search_backfill.py::test_lifespan_backfills_and_stops_the_task` (passed in isolation: load flake). The 112 tests in the three directly touched files passed before the gate.
  - AC8 stays open: needs a `make gate` on a quiet host.

## Flight Director: leg 4 commits and CI

- `7776ea8b` (leg 4 and its review fixes) → Windows run 49023529464: L12 steps 2 and 4 failed (an upgrade over off switched it on; the probe read off correctly, `WizardSelectTasks` from `InitializeWizard` had no effect in a silent install).
- `a964b4cf` (HAT fix 1 below) → Windows run 49024988409: success, all 12 rows passed, including L12 with every step.
- The 1.4.0 installer was copied for the HAT to `C:\Users\cprch\Downloads\gleepglorp-sortie27\the-one-setup-1.4.0.exe` (sha256 prefix e5face4a3fbc10d0). The 1.3.0 copy was removed.
- Local `make gate` for leg 4 is still pending: another project loaded the host (load 35-45), and two chat-search latency tests failed in the unit phase. It runs before merge.

## HAT fix 1 (installer preselection timing)

- Evidence: Windows CI run 49023529464, lifecycle row L12 steps 2 and 4 failed ("an upgrade over a setting that was off switched it on"). `inno-L12-upgrade-off.log`: the probe returned RC=1 ("current setting off or unreadable, unchecked"), yet at `ssPostInstall` `WizardIsTaskSelected('autostart')` was true and setup ran `autostart on`. Steps 3, 5, 6 passed.
- Cause: `WizardSelectTasks` called from `InitializeWizard` has no effect; the task list is built and previous tasks restored after it, and a silent install never shows the Tasks page.
- Fix (the leg's recorded fallback plus the interactive case) in `packaging/windows/the-one.iss`: `InitializeWizard` computes `AutostartWanted` / `AutostartDecided` only; new `CurPageChanged(wpSelectTasks)` applies it once (`PreselectApplied`) via `WizardSelectTasks`; `CurStepChanged(ssPostInstall)` uses `AutostartWanted` when `WizardSilent and AutostartDecided`, else `WizardIsTaskSelected`, and logs the source. `lifecycle.ps1` untouched (its L12 expectations are correct).
- Pins: `tests/test_windows_lifecycle_static.py` (no `WizardSelectTasks` in `InitializeWizard`; once-only `wpSelectTasks` application; the `WizardSilent` branch). Docs: `the_one/agents.md` "Start at sign-in (sortie 27)", leg 04 "HAT fix 1".
- Proof still pending: the Windows CI lifecycle run (pwsh and Inno are not on this host); the interactive Tasks-page application needs a HAT look.
- Proof: Windows run 49024988409 on `a964b4cf` passed all 12 rows, including every L12 step; the HAT below covered the interactive Tasks page.

## HAT (operator, Windows, 2026-12-12)

- Step 1 passed. The operator ran the 1.4.0 CI installer (`a964b4cf`, run 49024988409) over the installed 1.3.0, using the interactive wizard. "Additional tasks:" held both boxes, and the sign-in box was ticked (an upgrade from before 1.4.0). The app launched; Settings → General → Startup showed on, and About showed 1.4.0. Operator: "works".
- Steps 2-6 were not run (restart in the tray, off then restart, a switch-off in Windows Startup apps, a second upgrade, uninstall). Operator decision: "lets skip the restart, push and release. If there is an issue I'll file one." Coverage for what was skipped:
  - The leg 2 real-Windows check (hidden launch, quiet second launch, real-registry on/off/status).
  - The Linux VM reboot runs (on and off, tray and no tray).
  - CI L12: an upgrade keeps on and off, a recorded 1.3.0 is switched on, `/TASKS=` wins, and uninstall removes the entry.
  - Unit tests for the StartupApproved reading.
  - A real Windows sign-in (the tray with no window after a restart) is residual risk for the debrief.
- The operator approved the release: push, merge and release v1.4.0. The release notes `docs/releases/v1.4.0.md` were shown before the HAT.

## Flight Director: closing gate and landing

- The branch was three commits behind `origin/main`: Mission 40 Flight 4 (#432), #433 and squawk 0504 (#434). A gate started on the pre-merge tree was stopped at 42% of its unit phase; its recorded process groups were stopped. `origin/main` was then merged in (`48532569`, clean, with no dependency change), so the release tags a tested combination.
- Leg 4 AC8 gate, merged tree, quiet host (load 0.07): `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python make gate QUERY='The Windows installer start-at-sign-in box is now offered and preselected from the current setting on every install and applied when setup finishes, the release version moved to 1.4.0 with new release notes, and main was merged in; could break packaging static pins, release notes parsing, the About page version and the Settings Startup page'`.
  - Unit: 14107 passed, 17 skipped.
  - `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 15, change 29, in-file 0, query 30, score 0)`.
  - `PARALLEL_RESULT rc=0 total=71s lanes=3 engines=chromium failed=-`. Not a FULL change.
- Leg 4 marked completed and the flight landed. The debrief (`flight-debrief.md`) marked the flight completed and amended squawks 0445, 0483 and 0494.
