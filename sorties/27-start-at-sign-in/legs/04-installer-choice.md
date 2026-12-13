# Leg: installer-choice

**Status**: completed
**Flight**: [Start at sign-in](../flight.md)

## Objective
The Windows installer offers "Start {#AppName} when I sign in" on **every** install, fresh or upgrade, preselected from the person's current setting, and applies whatever the box says when setup finishes. Bump the release version to 1.4.0 in the same leg.

## Context
- Operator decision during the HAT (2026-12-12), superseding the upgrade rule in DD9 ("`Check: not IsUpgrade`, so an upgrade never changes the person's choice"). Without it, no one upgrading from 1.3.0 is ever offered the feature; the operator wants it offered right away, default checked, while a deliberate "off" stays off.
- Classified as a feature mid-HAT (fix-vs-feature gate): scoped design review before implementation.
- The worktree `.venv` is Python 3.12.3; do not re-sync it. Flight branch commit `c2710b90` holds legs 1-3 (draft PR #435). This leg is uncommitted work on top.
- Current code:
  - `packaging/windows/the-one.iss` `[Tasks]` line `Name: "autostart"; … Check: not IsUpgrade`;
  - `[Code]` `IsUpgrade` (uninstall key `…{CAEEFB46-2698-4048-AD9F-0120D0B7174A}}_is1`, HKLM64 or HKLM32);
  - `AutostartOnSetup` (`ExecAsOriginalUser(… 'autostart on' …)`);
  - `CurStepChanged(ssPostInstall)` runs it when `WizardIsTaskSelected('autostart')`.
- `the-one autostart status` (`the_one/platform/autostart.py::cli`) exits 0 and prints `on` or `off` (or `unsupported (<reason>)`); 1 on an error; 2 on bad usage. "On" already means "our entry exists and Windows would run it", so a value switched off in Windows Startup apps reads `off`. Do not change the CLI's exit-code contract (DD6) to suit the installer unless the design review shows no workable way to read stdout.

## The rule

| Situation | Box starts |
|---|---|
| Fresh install (no uninstall key) | checked |
| Upgrade from an installed version **before 1.4.0** (DisplayVersion of the uninstall key; the feature did not exist) | checked |
| Upgrade from 1.4.0 or later, current setting `on` | checked |
| Upgrade from 1.4.0 or later, current setting `off` (in the app or in Windows Startup apps) | unchecked |
| Upgrade from 1.4.0 or later, the setting cannot be read (exe missing, exit not 0, output not `on`/`off`) | unchecked (never turn on what we cannot confirm was wanted); logged |

At `ssPostInstall`:
- box checked: `autostart on`;
- box unchecked on an upgrade: `autostart off`;
- box unchecked on a fresh install: nothing.

Both calls go through `ExecAsOriginalUser`, as today. Explicit `/TASKS` or `/MERGETASKS` on the command line win over the preselection, as Inno defines. A silent upgrade without them gets the preselected state, so a silent upgrade of someone with it off stays off.

## Acceptance Criteria
- [x] AC1. `[Tasks]`: `autostart` no longer has `Check: not IsUpgrade`; it shows on every install. Comment updated.
- [x] AC2. The preselection follows the rule above, including the unreadable row.
  - Read the current setting as the person who ran setup, never the elevated account: `ExecAsOriginalUser` on the installed `the-one.exe autostart status`, before the files are replaced. The installed exe must be the one that is there before this install.
  - Capture it with no file (design review): `ExecAsOriginalUser(ExpandConstant('{sys}\cmd.exe'), '/C ""' + OldDir + 'the-one.exe" autostart status | findstr /x on >nul"', '', SW_HIDE, ewWaitUntilTerminated, RC)`. RC 0 means `on`. Anything else (`off`, `unsupported (...)`, an error, no output, a missing exe) means unchecked. Log RC and the outcome.
    - Do not use a temp file: `{tmp}` is in the elevated account's profile, and when a different admin approved elevation, the original user cannot write there.
    - `ImageRunning` already uses the `cmd /C … | find` pattern.
    - `ewWaitUntilTerminated` has no timeout. That is accepted, because `status` is a registry read. Say so in a comment.
  - `OldDir` comes from the uninstall key's `InstallLocation` (it has a trailing backslash; `lifecycle.ps1` already reads it), never `ExpandConstant('{app}')` at wizard time. The old exe is still in place then: nothing is copied before `PrepareToInstall`.
  - Compare the previous version by a hand parse of `DisplayVersion`, from `HKLM64` with an `HKLM32` fallback and the same key string as `IsUpgrade`:
    - cut at the first character that is not a digit or a dot;
    - split on dots, pad with 0;
    - compare `(major, minor, patch)` as integers against one constant `1.4.0`;
    - empty or unparseable input counts as "before 1.4.0".
    - Put the key string in one shared function so `IsUpgrade`'s no-`ExpandConstant` pin still holds.
  - **Hook: `InitializeWizard`, once**, which also runs in `/SILENT` and `/VERYSILENT` runs. Not `CurPageChanged(wpSelectTasks)`, which re-fires on Back and would overwrite the person's change.
    - Compute the state there and call `WizardSelectTasks('autostart')` or `WizardSelectTasks('!autostart')`. Always set it in both directions: Inno's `UsePreviousTasks` (default yes; keep it, as it also carries `desktopicon`) restores the last install's box, which is not the person's current setting.
    - Order: no uninstall key → checked; a version before 1.4.0 → checked, and the old exe is never run; otherwise the status probe.
  - **Command line wins:** if any `ParamStr(i)` starts with `/TASKS=` or `/MERGETASKS=` (case-insensitive), skip both the preselection and the status probe entirely. Do not depend on Inno's ordering of command-line tasks against `InitializeWizard`.
  - Capture `IsUpgradeRun` once at startup and use it at `ssPostInstall`. The uninstall key is rewritten during the install, so never re-read it there.
  - Fallback, only if CI shows `WizardSelectTasks` has no effect in silent mode: keep the decision in a global and apply it at `ssPostInstall` unless the command line supplied tasks.
- [x] AC3. `ssPostInstall` applies the box: on when checked; off when unchecked on an upgrade. Logged; a failure never fails the install.
- [x] AC4. `the_one/__init__.py` `__version__ = "1.4.0"` (the release version lives only there). Every test or doc that pins 1.3.0 as *the current* version moves with it. Leave historical mentions alone; `tests/test_about.py`'s `release_notes_url("1.3.0")` examples are fixed inputs, not the current version. Follow `the_one/agents.md` "Release workflow (M32 F4)" for anything else a bump touches.
  - Add `docs/releases/v1.4.0.md`, following `docs/releases/v1.3.0.md`'s format. `tests/test_release_notes.py` parametrizes over every `docs/releases/v*.md`.
  - The body names what is new for a person: start at sign-in (Settings → General → Startup, and the installer box), and that it starts quietly in the tray.
  - Check `git log` since the v1.3.0 tag for other user-visible changes already merged to `main`, and list them briefly in the same voice. The Flight Director shows the operator the wording before release.
  - The design-review grep found no other current-version pin. `tests/test_about.py` and `tests/test_test_map_backtest.py` hold fixed 1.3.0 inputs; leave them.
  - `docs/windows-install.md` also states that a silent upgrade from before 1.4.0 turns it on by default (the box starts checked).
- [x] AC5. Static pins: `tests/test_packaging_metadata.py` and `tests/test_windows_lifecycle_static.py`.
  - Pin that the autostart task has no `Check:`.
  - Pin that the status read uses `ExecAsOriginalUser` (setup only, never in uninstall code).
  - Pin the version threshold `1.4.0` in one place.
  - Pin the unchecked-upgrade `autostart off` call.
  - The existing pins that `ExecAsOriginalUser` stays out of uninstall and shared procedures still hold.
- [x] AC6. CI row L12 in `packaging/windows/lifecycle.ps1`, reworked and still after L9. Each step is a silent install with no `/TASKS` unless stated.
  The order is chosen so that each check follows an install that recorded the opposite box state (design review M1: `UsePreviousTasks` would otherwise let a step pass vacuously).
  1. Fresh install: the Run value names the installed exe, and the Desktop shortcut exists.
  2. `autostart off`; upgrade: the value is absent. Only the status read can explain this, because the previous record was checked.
  3. `autostart on`; upgrade: the value is present. The previous record was unchecked.
  4. `autostart off`; upgrade: the value is absent. This records unchecked again.
  5. Set `DisplayVersion` to `1.3.0` with PowerShell on `$script:UninstallKey` (the 64-bit view the installer writes; the runner is admin), still off; upgrade: the value is present. Only the version rule explains this. Each install rewrites `DisplayVersion`, so the fake version does not leak into later steps.
  6. `/TASKS=desktopicon` upgrade while on: the value is absent. The command line wins; it deselects the box, and setup applies off.
  7. Uninstall: the value is gone.
  - Update the row text, the header comment, `-SelfTest` expectations if they quote the row text, and `packaging/windows/README.md`.
  - `pwsh` is not on this host; the static tests and CI's `-SelfTest` are the checks.
- [x] AC7. Docs:
  - `docs/windows-install.md`: what the box shows on an upgrade, and that it applies its state.
  - `the_one/agents.md` "Start at sign-in".
  - `SECURITY-MODEL.md` "Start at sign-in (sortie 27)", if it states the upgrade rule.
  - The guide (`the_one/gleepglorp/guide/settings.md`), if it mentions the installer.
  - The flight's DD9 already carries the Flight Director's amendment note; do not rewrite DD9's body.
- [x] AC8. ruff, `make test-unit`, then `THE_ONE_TEST_NETNS=1 make gate QUERY='...'`, with the query and the `capped:` line recorded in the flight log under `## Leg 4: installer-choice`.

## Verification
- The static tests above pass, and the new pins are falsified: remove the behaviour by editing, see the test fail, then put it back by editing.
- The Windows CI lifecycle run (dispatched by the Flight Director after the commit) passes the reworked L12.
- The operator's HAT step: running the installer over their 1.3.0 shows the box, checked.

## Edge Cases
- Upgrade where the old exe predates the `autostart` CLI (any version before 1.4.0): never run it. The version rule decides first.
- Someone switched it off in Windows Startup apps: status reads `off`, and the box is unchecked. Leaving the box unchecked runs `autostart off`, which deletes our Run and StartupApproved values. That is harmless, because the state was already off.
- Elevation by a different admin account: `ExecAsOriginalUser` still targets the person who started setup, as `AutostartOnSetup` does today.
- A downgrade, or reinstalling the same version: the same rule applies by `DisplayVersion`.

## Design review
Developer (Sonnet), cycle 1: approve with changes, all incorporated above.
- High: `UsePreviousTasks` restores the last install's box on every upgrade, so the preselection must set both directions.
- Medium:
  - the L12 order would pass vacuously, so it is reordered;
  - `OldDir` comes from `InstallLocation`, not `{app}`;
  - the release-notes file was missing.
- Low:
  - Inno is not version-pinned in CI (latest 6.x, `build.ps1` needs 6.1 or newer), so there is a hand version parse and CI is the proof;
  - the pipe-and-`findstr` capture replaces a temp file;
  - the command-line scan;
  - the pins that change: `tests/test_packaging_metadata.py:463-469`, `tests/test_windows_lifecycle_static.py:65-92` and its L12 checks from line 189;
  - `-SelfTest` quotes RowIds only.
- Second review skipped: the changes are precise and the structure is unchanged.

### HAT fix 1 (installer preselection timing)

Windows CI run 49023529464, row L12 steps 2 and 4 failed: an upgrade over a setting that was off switched it on. The installer log showed the probe returned RC=1 ("unchecked"), yet `WizardIsTaskSelected('autostart')` was true at `ssPostInstall`: `WizardSelectTasks` from `InitializeWizard` does not take effect (Inno builds the task list and restores previous tasks afterwards, and a silent install never shows the Tasks page). The recorded fallback was taken, plus the interactive case: `InitializeWizard` only computes `AutostartWanted`; `CurPageChanged(wpSelectTasks)` applies it once to the visible box; `ssPostInstall` uses `AutostartWanted` when `WizardSilent` and no `/TASKS=`/`/MERGETASKS=` was given. The "Hook: InitializeWizard" ACs above describe the original design and are superseded by this note.

## Citation Audit
- `packaging/windows/the-one.iss`:
  - `[Tasks]` lines 85-89;
  - `IsUpgrade` at line 251;
  - `AutostartOnSetup` at line 263;
  - `CurStepChanged` at line 310.
- `the_one/platform/autostart.py::cli` at line 495.
- `packaging/windows/lifecycle.ps1`:
  - `Test-RowL12` at line 601;
  - `RowIds` at line 57.

All verified against the working tree at `c2710b90` on 2026-12-12.
