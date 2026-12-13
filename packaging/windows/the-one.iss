; the-one.iss — Inno Setup script for the GleepGlorp AI Windows installer (DD6).
;
; Wraps the Leg-2 PyInstaller one-dir (dist/the-one/) in a double-click installer:
;   * installs the whole one-dir under Program Files\GleepGlorp AI\
;   * Start-menu + (optional) Desktop shortcut launching the windowed app
;     (the-one.exe app — DD3) with the branded icon
;   * a clean Inno default uninstaller
;
; Display-name / slug split (deliberate, NOT a mismatch):
;   * Display name           = "GleepGlorp AI"  (AppName, install dir, shortcut;
;                               matches `the-one.exe version` -> "GleepGlorp AI v0.2.0")
;   * Internal slug / exe     = "the-one"        (the-one.exe, the-one-setup-*.exe)
; So the installer lands the-one.exe under Program Files\GleepGlorp AI\ with a
; "GleepGlorp AI" shortcut — intentional.
;
; Build (Windows-only -- iscc is the Inno compiler; it cannot run on Linux/WSL2). Use the recipe,
; packaging\windows\build.ps1: it stages the source, renders product.iss (below), freezes, and runs
;   iscc /DDistDir=<dist-dir> /O<output-dir> packaging\windows\the-one.iss
; Output: <output-dir>\the-one-setup-<version>.exe  (the stem comes from product.toml).
;
; Mission 32 Flight 4: the names, the version and the exe names are NOT written here any more.
; product.iss is rendered from packaging/product.toml by packaging/render.py (template
; product.iss.in) and is the only version source: no command-line version define, no fallback, so a
; missing product.iss is an ISCC error, not a silent 0.2.0. ISPP looks for the include in this
; file's own directory first, which is where build.ps1 writes it.

#include "product.iss"

; The frozen one-dir to package (build.ps1 passes /DDistDir=<Out>\dist-<version>).
#ifndef DistDir
  #error DistDir is not defined: pass /DDistDir=<the PyInstaller distpath> (build.ps1 does)
#endif

[Setup]
; Stable AppId GUID — frozen, NEVER regenerate. This is the upgrade/uninstall
; identity Windows tracks across versions; changing it would orphan prior installs.
AppId={{CAEEFB46-2698-4048-AD9F-0120D0B7174A}}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
DefaultDirName={autopf}\{#AppDirName}
DefaultGroupName={#AppDirName}
; Branded Add/Remove-Programs entry. The windowed exe (the-one-app.exe) now embeds
; the brand icon via EXE(icon=) in the .spec (DD5 / Leg 5). UninstallDisplayIcon
; still uses the separately-installed {app}\the-one.ico for Add/Remove-Programs
; registration, which is correct — that entry points at the install-dir copy.
UninstallDisplayIcon={app}\the-one.ico
OutputBaseFilename={#SetupStem}-{#AppVersion}
; Resolves to packaging\windows\Output\ (relative to this .iss). Leg 4's CI globs
; this for the uploaded artifact.
OutputDir=Output
SetupIconFile=installer-assets\the-one.ico
Compression=lzma2
SolidCompression=yes
; x64compatible requires Inno Setup 6.3+ (pinned by Leg 4's CI). If a future runner
; can't guarantee 6.3+, the universal fallback is `x64` — but do NOT leave both
; tokens live; swap, don't duplicate.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Program Files is machine-wide, so elevation is required. Per-user alternative:
; PrivilegesRequired=lowest (then {autopf} resolves to the per-user app dir). We
; pick admin deliberately for a Program Files install; per-user is out of scope now.
PrivilegesRequired=admin
WizardStyle=modern
; F6 HAT fix: close-to-tray means WM_CLOSE only hides the running app, so the
; installer's normal graceful-close step leaves the process alive and files locked.
; CloseApplications=force tells the Restart Manager to gracefully close then forcibly
; terminate any process locking install-dir files. RestartApplications=no prevents
; the Restart Manager from relaunching the old binary after the upgrade completes
; (the post-install [Run] entry handles optional user-initiated launch instead).
CloseApplications=force
RestartApplications=no
; v0.12.1: every install writes "Setup Log YYYY-MM-DD #NNN.txt" to %TEMP% (field troubleshooting).
SetupLogging=yes

; --- Signing hook (inert — unsigned this round) ---------------------------
; The mission imposes no code-signing this round, so the build is unsigned and
; triggers SmartScreen (see README "Unsigned installer — first run"). To sign later
; WITHOUT reworking this .iss, register a sign tool with iscc and uncomment:
;   SignTool=mysigntool
;   SignedUninstaller=yes
; (Define the tool via `iscc /Smysigntool="signtool ... $f"` or the IDE settings.)
; Left commented so the current unsigned build is unaffected.

[Tasks]
; Both are checked by default (no unchecked flag). autostart shows on every install, fresh or
; upgrade: InitializeWizard (in [Code]) preselects it from the person's current setting, and
; ssPostInstall applies whatever the box says. Sortie 27 DD9 (amended, leg 4).
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional tasks:"
Name: "autostart"; Description: "&Start {#AppName} when I sign in"; GroupDescription: "Additional tasks:"

[Files]
; The entire one-dir (the-one.exe + _internal/ payload) from the PyInstaller distpath that
; build.ps1 passes as /DDistDir (outside the repo; there is no repo-root dist/ any more).
Source: "{#DistDir}\{#DistName}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
; Install the branded .ico into {app} so the shortcut has a durable icon target
; (copied from the_one/interfaces/web/static/brand/favicon.ico — the installer does
; not reach into the app's live static tree).
Source: "installer-assets\the-one.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; Start-menu shortcut -> the WINDOWED launcher the-one-app.exe (console=False, no
; stray console window — operator-HAT fix). It always runs the `app` path, so no
; Parameters needed. The console the-one.exe remains the CLI:
;   the-one.exe chat | serve | doctor | version   (run from {app}; no extra shortcut)
Name: "{group}\{#AppName}"; Filename: "{app}\{#GuiExe}"; IconFilename: "{app}\the-one.ico"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
; Desktop shortcut gated behind the desktopicon [Tasks] checkbox.
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#GuiExe}"; IconFilename: "{app}\the-one.ico"; Tasks: desktopicon

[Run]
; Optional post-install launch checkbox (skipped on silent installs).
Filename: "{app}\{#GuiExe}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent

; Uninstall: the Inno default removes the install tree ({app}) and both shortcuts.
; No custom [UninstallDelete] needed — everything lives under {app}.

[Code]
// F6 HAT fix: close-to-tray makes WM_CLOSE hide rather than quit the running app,
// so the Restart Manager may not flag the background process as a locker. This
// backstop force-terminates both the windowed launcher (the-one-app.exe) and the
// CLI entry-point (the-one.exe) before files are copied. taskkill /F is best-effort
// — RC is ignored so a "process not found" (exit 128) does not abort the install.
// The installer image is the-one-setup-<ver>.exe, so neither target matches it.
procedure KillRunning;
var
  RC: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM the-one-app.exe', '',
       SW_HIDE, ewWaitUntilTerminated, RC);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM the-one.exe', '',
       SW_HIDE, ewWaitUntilTerminated, RC);
end;

// --- Mission 32 Flight 4 (DD2): quit the running app gracefully, then force ---------------------
// KillRunning above is the force path and stays the last step of both sequences. Before it, the
// installer (and the uninstaller) asks the running app to quit through its own CLI
// (`the-one.exe quit --wait`, which makes the server drain: sessions closed, MCP children
// stopped) and only then force-kills what is left. CloseApplications=force /
// RestartApplications=no above remain as the backstop: the Restart Manager alone cannot close a
// tray app (probe W3, run 40246340174: installer exit 5). Every stage logs a line, so /LOG shows
// the order (the lifecycle rows L7 and L9 read it).
// v0.12.1: the quit call waits (ewWaitUntilTerminated), and there is NO sleep or poll loop. Inno
// pumps the message loop while it waits for an Exec, so the wizard stays responsive; the CLI's
// own bounds (5 s POST + 75 s wait) bound the call. The v0.12.0 version ran a 90 s loop of
// Exec(tasklist) + a kernel32 Sleep on the UI thread, which froze the wizard in the field (the
// Finish page took no input). After the call ONE check runs; whatever is left is force-killed.
// The quit call is made only when {app}\the-one.exe exists (an old install without the quit
// command is force-closed straight away).
//
// tasklist through cmd + find: find exits 0 when the image name is in the list.
function ImageRunning(const Image: String): Boolean;
var
  RC: Integer;
begin
  Result := False;
  if Exec(ExpandConstant('{sys}\cmd.exe'),
          '/C tasklist /FI "IMAGENAME eq ' + Image + '" /NH | find /I "' + Image + '"',
          '', SW_HIDE, ewWaitUntilTerminated, RC) then
    Result := (RC = 0);
end;

function AppsRunning: Boolean;
begin
  Result := ImageRunning('the-one-app.exe') or ImageRunning('the-one.exe');
end;

// The shared half, after the quit call returned: ONE check, log what is left, then KillRunning,
// always. Present says whether anything ran before the quit call. Callable from setup and from
// uninstall code (Log and Exec are available in both).
procedure CheckThenKill(const Tag: String; const Present: Boolean);
begin
  if Present then
    Log(Tag + ' quit-check: present')
  else
    Log(Tag + ' quit-check: absent (nothing was running)');
  if AppsRunning then
  begin
    Log(Tag + ' quit-check: processes still present after the quit call');
    Log(Tag + ' quit-check: something left before KillRunning');
  end
  else
  begin
    Log(Tag + ' quit-check: gone');
    Log(Tag + ' quit-check: nothing left before KillRunning');
  end;
  Log(Tag + ' quit-killrunning: calling KillRunning');
  KillRunning;
  Log(Tag + ' quit-killrunning: done');
end;

// Install: ExecAsOriginalUser runs the quit CLI as the user who started setup (not the elevated
// admin token), so `quit` resolves THAT user's data directory and credential. It needs Inno
// Setup 6.1 or newer (build.ps1 refuses an older parsed ISCC version). It is a setup-only
// function, so it lives only here and never in the uninstall path.
procedure QuitThenKillSetup;
var
  RC: Integer;
  Exe: String;
  Present: Boolean;
begin
  Present := AppsRunning;
  Exe := ExpandConstant('{app}\the-one.exe');
  if FileExists(Exe) then
  begin
    Log('setup quit-call: ExecAsOriginalUser ' + Exe + ' quit --wait');
    if not ExecAsOriginalUser(Exe, 'quit --wait', '', SW_HIDE, ewWaitUntilTerminated, RC) then
      Log('setup quit-call: ExecAsOriginalUser returned False, RC=' + IntToStr(RC))
    else
      Log('setup quit-call: returned, RC=' + IntToStr(RC));
  end
  else
    Log('setup quit-call: ' + Exe + ' does not exist, nothing to ask (an install without the quit command)');
  CheckThenKill('setup', Present);
end;

// Uninstall: ExecAsOriginalUser is not available to uninstall-time [Code] (it is a setup-only
// function in Inno Setup 6), so the uninstaller uses Exec, which runs the quit CLI with the
// uninstaller's own token: the user who ran the uninstall, elevated (PrivilegesRequired=admin).
// In the silent-elevation case (an administrator accepting or auto-approving the prompt) that is
// the same user who installed, so `quit` resolves the same data directory and credential. When
// the elevating account is a different one from the user running the app, the quit call cannot
// reach the app: the check then sees it still running and KillRunning ends it. That case is a
// field check, not something the hosted runner proves.
procedure QuitThenKillUninstall;
var
  RC: Integer;
  Exe: String;
  Present: Boolean;
begin
  Present := AppsRunning;
  Exe := ExpandConstant('{app}\the-one.exe');
  if FileExists(Exe) then
  begin
    Log('uninstall quit-call: Exec ' + Exe + ' quit --wait');
    if not Exec(Exe, 'quit --wait', '', SW_HIDE, ewWaitUntilTerminated, RC) then
      Log('uninstall quit-call: Exec returned False, RC=' + IntToStr(RC))
    else
      Log('uninstall quit-call: returned, RC=' + IntToStr(RC));
  end
  else
    Log('uninstall quit-call: ' + Exe + ' does not exist, nothing to ask');
  CheckThenKill('uninstall', Present);
end;

// --- Sortie 27 (DD9): start at sign-in ------------------------------------------------------
// True when this AppId already has an uninstall entry, in either registry view (the entry is
// written in the 64-bit view under ArchitecturesInstallIn64BitMode=x64compatible). The key is
// the AppId in [Setup] plus Inno's _is1 suffix, written as a plain string. The shipped AppId
// line has one escaped opening brace and two closing ones, so the effective key ends in }}_is1
// (the frozen identity; lifecycle.ps1 reads the same key).
// The key string lives in this one function (no ExpandConstant: the brace is literal).
function UninstallKeyName: String;
begin
  Result := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{CAEEFB46-2698-4048-AD9F-0120D0B7174A}}_is1';
end;

function IsUpgrade: Boolean;
var
  Key: String;
begin
  Key := UninstallKeyName;
  Result := RegValueExists(HKLM64, Key, 'UninstallString')
         or RegValueExists(HKLM32, Key, 'UninstallString');
end;

// A value of the existing uninstall entry (64-bit view first, then 32-bit); False when absent.
function ReadUninstallValue(const Name: String; var Value: String): Boolean;
var
  Key: String;
begin
  Key := UninstallKeyName;
  Result := RegQueryStringValue(HKLM64, Key, Name, Value)
         or RegQueryStringValue(HKLM32, Key, Name, Value);
end;

const
  // The first version that has the start-at-sign-in feature. An install older than this has no
  // `autostart` command (never run it) and was never offered the choice.
  AutostartSinceVersion = '1.4.0';

// "1.3.0" -> 1003000: cut at the first character that is not a digit or a dot, split on dots,
// pad with 0, each part capped at 999. Empty or unparseable input gives 0 (before everything).
function VersionKey(S: String): Integer;
var
  I, Part, N: Integer;
  Cur: String;
begin
  for I := 1 to Length(S) do
    if not (((S[I] >= '0') and (S[I] <= '9')) or (S[I] = '.')) then
    begin
      S := Copy(S, 1, I - 1);
      Break;
    end;
  S := S + '.';
  Result := 0;
  Part := 0;
  Cur := '';
  for I := 1 to Length(S) do
  begin
    if S[I] = '.' then
    begin
      if Part < 3 then
      begin
        N := StrToIntDef(Cur, 0);
        if N > 999 then N := 999;
        Result := Result * 1000 + N;
        Part := Part + 1;
      end;
      Cur := '';
    end
    else
      Cur := Cur + S[I];
  end;
  for I := Part + 1 to 3 do
    Result := Result * 1000;
end;

// True when /TASKS= or /MERGETASKS= is on the command line: those win over the preselection.
// Accepted edge: /LOADINF= can also supply tasks and is not scanned. Also accepted: a failed
// status read on a 1.4.0+ upgrade leaves the box unchecked, so it applies off (never turn on
// what we cannot confirm).
function CommandLineSetsTasks: Boolean;
var
  I: Integer;
  P: String;
begin
  Result := False;
  for I := 1 to ParamCount do
  begin
    P := Uppercase(ParamStr(I));
    if (Pos('/TASKS=', P) = 1) or (Pos('/MERGETASKS=', P) = 1)
       or (Pos('-TASKS=', P) = 1) or (Pos('-MERGETASKS=', P) = 1) then
      Result := True;
  end;
end;

// Captured once in InitializeWizard: the uninstall key is rewritten during the install, so
// ssPostInstall must not read it again.
var
  IsUpgradeRun: Boolean;

// Reads the current setting from the install that is still in place (nothing is copied before
// PrepareToInstall), as the person who ran setup: ExecAsOriginalUser, never the elevated account.
// The answer is the exit code of `findstr /x on`, so no file is needed ({tmp} belongs to the
// elevated account, which another original user could not write). True only for `on`; `off`,
// `unsupported (...)`, an error, no output and a missing exe all read as False. There is no
// timeout on the wait; that is accepted because `status` is a registry read.
function PreviousAutostartIsOn: Boolean;
var
  RC: Integer;
  ExecOk: Boolean;
  OldDir, Exe: String;
begin
  Result := False;
  if not ReadUninstallValue('InstallLocation', OldDir) then
  begin
    Log('setup autostart preselect: no InstallLocation in the uninstall entry, leaving it unchecked');
    Exit;
  end;
  Exe := AddBackslash(OldDir) + 'the-one.exe';
  if not FileExists(Exe) then
  begin
    Log('setup autostart preselect: ' + Exe + ' does not exist, leaving it unchecked');
    Exit;
  end;
  ExecOk := ExecAsOriginalUser(ExpandConstant('{sys}\cmd.exe'),
       '/C ""' + Exe + '" autostart status | findstr /x on >nul"', '',
       SW_HIDE, ewWaitUntilTerminated, RC);
  if not ExecOk then
    Log('setup autostart preselect: ExecAsOriginalUser returned False, RC=' + IntToStr(RC))
  else
    Log('setup autostart preselect: status probe returned, RC=' + IntToStr(RC));
  Result := ExecOk and (RC = 0);
end;

// Setup only: ExecAsOriginalUser makes `autostart on` write the HKCU Run value of the account
// that ran the installer, never the elevated one's. A failure is logged and never fails the
// install.
procedure AutostartOnSetup;
var
  RC: Integer;
  Exe: String;
begin
  Exe := ExpandConstant('{app}\the-one.exe');
  if not FileExists(Exe) then
  begin
    Log('setup autostart: ' + Exe + ' does not exist, nothing to run');
    Exit;
  end;
  Log('setup autostart: ExecAsOriginalUser ' + Exe + ' autostart on');
  if not ExecAsOriginalUser(Exe, 'autostart on', '', SW_HIDE, ewWaitUntilTerminated, RC) then
    Log('setup autostart: ExecAsOriginalUser returned False, RC=' + IntToStr(RC))
  else
    Log('setup autostart: returned, RC=' + IntToStr(RC));
end;

// Setup only: an unchecked box on an upgrade switches the setting off (the same account rule as
// AutostartOnSetup). A failure is logged and never fails the install.
procedure AutostartOffSetup;
var
  RC: Integer;
  Exe: String;
begin
  Exe := ExpandConstant('{app}\the-one.exe');
  if not FileExists(Exe) then
  begin
    Log('setup autostart off: ' + Exe + ' does not exist, nothing to run');
    Exit;
  end;
  Log('setup autostart off: ExecAsOriginalUser ' + Exe + ' autostart off');
  if not ExecAsOriginalUser(Exe, 'autostart off', '', SW_HIDE, ewWaitUntilTerminated, RC) then
    Log('setup autostart off: ExecAsOriginalUser returned False, RC=' + IntToStr(RC))
  else
    Log('setup autostart off: returned, RC=' + IntToStr(RC));
end;

// The decision, computed once in InitializeWizard (also in /SILENT and /VERYSILENT runs).
// WizardSelectTasks called from InitializeWizard does not take effect: the task list is built
// (and UsePreviousTasks restores the last install's boxes) after it, and a silent install never
// shows the Tasks page (CI run 49023529464, row L12). So the decision is applied in two places:
// interactive, to the visible box when the Tasks page is first shown (CurPageChanged); silent,
// straight from AutostartWanted at ssPostInstall.
var
  AutostartDecided: Boolean;   // False when /TASKS= or /MERGETASKS= is on the command line
  AutostartWanted: Boolean;
  PreselectApplied: Boolean;   // the Tasks page got the decision once; Back never re-applies it

// Once, before the wizard pages. Fresh install or a version before the feature: wanted, and the
// old exe is never run. Otherwise it follows the status probe. /TASKS= and /MERGETASKS= on the
// command line win: no probe at all, no decision.
procedure InitializeWizard;
var
  Want: Boolean;
  PrevVersion: String;
begin
  IsUpgradeRun := IsUpgrade;
  AutostartDecided := False;
  PreselectApplied := False;
  if CommandLineSetsTasks then
  begin
    Log('setup autostart preselect: /TASKS or /MERGETASKS on the command line, not preselecting');
    Exit;
  end;
  if not IsUpgradeRun then
  begin
    Want := True;
    Log('setup autostart preselect: fresh install, checked');
  end
  else
  begin
    if not ReadUninstallValue('DisplayVersion', PrevVersion) then
      PrevVersion := '';
    if VersionKey(PrevVersion) < VersionKey(AutostartSinceVersion) then
    begin
      Want := True;
      Log('setup autostart preselect: upgrade from "' + PrevVersion + '" (before the feature), checked');
    end
    else
    begin
      Want := PreviousAutostartIsOn;
      if Want then
        Log('setup autostart preselect: upgrade from "' + PrevVersion + '", current setting on, checked')
      else
        Log('setup autostart preselect: upgrade from "' + PrevVersion + '", current setting off or unreadable, unchecked');
    end;
  end;
  AutostartWanted := Want;
  AutostartDecided := True;
end;

// Interactive: the decision goes onto the visible box the first time the Tasks page is shown,
// after the task list exists and the previous tasks were restored. Once only: Back and forward
// again must keep the person's own change.
procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpSelectTasks) and AutostartDecided and (not PreselectApplied) then
  begin
    PreselectApplied := True;
    if AutostartWanted then
      WizardSelectTasks('autostart')
    else
      WizardSelectTasks('!autostart');
    Log('setup autostart preselect: applied to the Tasks page');
  end;
end;

// Uninstall: plain Exec (ExecAsOriginalUser is setup-only), so `autostart off` runs as the
// uninstaller's own user. Same limitation as the quit call above: when the elevating account is
// not the person who installed, their own entry stays behind and points at a missing exe, which
// Windows skips silently (docs/windows-install.md).
procedure AutostartOffUninstall;
var
  RC: Integer;
  Exe: String;
begin
  Exe := ExpandConstant('{app}\the-one.exe');
  if not FileExists(Exe) then
  begin
    Log('uninstall autostart: ' + Exe + ' does not exist, nothing to run');
    Exit;
  end;
  Log('uninstall autostart: Exec ' + Exe + ' autostart off');
  if not Exec(Exe, 'autostart off', '', SW_HIDE, ewWaitUntilTerminated, RC) then
    Log('uninstall autostart: Exec returned False, RC=' + IntToStr(RC))
  else
    Log('uninstall autostart: returned, RC=' + IntToStr(RC));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  QuitThenKillSetup;
  Result := '';
end;

// After the files are in place, so {app}\the-one.exe exists.
procedure CurStepChanged(CurStep: TSetupStep);
var
  Selected: Boolean;
begin
  if CurStep = ssPostInstall then
  begin
    // Silent: no Tasks page was shown and WizardIsTaskSelected still holds the restored previous
    // tasks, so the decision itself is the answer (unless /TASKS= or /MERGETASKS= was given).
    if WizardSilent and AutostartDecided then
    begin
      Selected := AutostartWanted;
      Log('setup autostart: silent, using the computed decision');
    end
    else
    begin
      Selected := WizardIsTaskSelected('autostart');
      Log('setup autostart: using the selected task');
    end;
    if Selected then
      AutostartOnSetup
    else if IsUpgradeRun then
      AutostartOffSetup;
  end;
end;

// Before the uninstaller removes any file ({app} still holds the exes here).
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    QuitThenKillUninstall;
    AutostartOffUninstall;
  end;
end;
