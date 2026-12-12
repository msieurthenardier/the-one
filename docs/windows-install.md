# Installing GleepGlorp AI on Windows

This guide walks you through downloading and installing GleepGlorp AI on Windows,
getting past the unsigned-app warning, and using the app for the first time.

---

## 1. Download the installer

Download the latest `the-one-setup-<version>.exe` installer from the project's
releases page (or the link you were given). Save it anywhere — your Downloads folder
is fine.

---

## 2. Get past the SmartScreen warning

Because the installer is **not yet code-signed**, Windows Defender SmartScreen will
show a blue dialog the first time you double-click it:

> **"Windows protected your PC"**

This is expected — it is not a malware detection, just Windows flagging an app from
an unknown publisher. To proceed:

1. Click **More info** (the link near the bottom of the dialog).
2. Click **Run anyway**.

---

## 3. Install the app

The installer will launch the setup wizard.

- **UAC prompt**: because the app installs into `Program Files`, Windows will ask for
  administrator permission. Click **Yes** to allow it.
- **Install location**: the app installs to `C:\Program Files\GleepGlorp AI\`.
- **Desktop shortcut** (optional): the wizard offers a "Create a Desktop shortcut"
  checkbox. Tick it if you want a shortcut on your desktop in addition to the
  Start-menu entry. It is ticked by default.
- **Start when I sign in** (optional): the wizard also offers
  "Start GleepGlorp AI when I sign in" in the same **Additional tasks** group, on a first install
  and on every upgrade. Left ticked, GleepGlorp starts quietly in the system tray each time
  you sign in to Windows, for the account that ran the installer. The box starts ticked on a first
  install and when you upgrade from a version before 1.4.0 (which had no such setting). When you
  upgrade from 1.4.0 or later it starts from your current setting: ticked if the app is set to
  start at sign-in, unticked if you switched it off (in the app or in **Settings → Apps →
  Startup**) or if the setting cannot be read. Setup applies the box when it finishes: ticked
  turns it on, and unticked on an upgrade turns it off. A silent upgrade (`/SILENT`,
  `/VERYSILENT`) applies the same preselection, so a silent upgrade of an install that has it off
  keeps it off, and one from before 1.4.0 turns it on; `/TASKS=` or `/MERGETASKS=` on the command
  line decides instead. You can change it later in the app or in
  **Settings → Apps → Startup**, or run `the-one.exe autostart on` / `off` / `status` from the
  install folder.
- Click through the wizard and then **Finish**. You can optionally tick "Launch
  GleepGlorp AI" on the final screen to open the app immediately.

---

## 4. Launch the app

Open GleepGlorp AI from the **Start menu** (search for "GleepGlorp AI") or from the
desktop shortcut if you created one. This runs the windowed launcher
(`the-one-app.exe`) — it opens a native desktop window backed by Edge WebView2, which
ships with Windows 10 and later. No extra browser or download is needed.

A small **splash screen** appears while the app starts up. It disappears
automatically once the main window has loaded.

---

## 5. Close-to-tray behaviour

GleepGlorp AI is designed to run in the background. When you click the **X** button
to close the window:

- The window hides — the app **keeps running** in the system tray.
- The first time this happens you will see a notification:

  > **GleepGlorp AI is still running**
  > It's in the tray. Click its icon to show it or quit.

- To bring the window back, click the GleepGlorp AI icon in the system tray and
  choose **Show**.
- To fully exit the app, click the tray icon and choose **Quit**.

> **Tip:** If the notification does not appear (for example, Focus Assist or
> Windows notification settings are blocking it), the app is still running — look
> for the GleepGlorp AI icon in the system tray near the clock.

---

## Upgrading

Run the new installer over the old one. **You do not need to quit the app first.** If GleepGlorp AI
is running (even hidden in the tray), the installer closes it for you before replacing any file:

- From this version on, the installer asks the running app to quit through its own `quit` command,
  so it shuts down cleanly (its server finishes and stops), waits for it to
  finish (up to about a minute and a half), and only then ends whatever is left.
- A version older than this one (such as 0.11.8) has no `quit` command, so the installer closes it
  by force once. Nothing is lost, but the app does not get to shut down cleanly that one time.

The installer keeps the same install folder and the single "GleepGlorp AI" entry in Apps, and your
data is untouched (see "Where is my data stored?" below). Start the app again from the Start menu
when the installer finishes.

---

## Using the command-line interface (CLI)

The installer also ships a CLI tool: **`the-one.exe`** in
`C:\Program Files\GleepGlorp AI\`. There is no Start-menu shortcut for it — to use
it, open a Command Prompt or PowerShell, change to the install directory, and run it
from there (or add the directory to your `PATH`).

```powershell
cd "C:\Program Files\GleepGlorp AI"

.\the-one.exe chat       # interactive AI chat in the terminal
.\the-one.exe serve      # start the web UI at http://localhost:8484
.\the-one.exe version    # show the installed version
.\the-one.exe doctor     # run a self-diagnostic (see Troubleshooting below)
```

> **Note:** The Start-menu shortcut runs `the-one-app.exe` directly — that is the
> normal way to open the desktop window. `the-one.exe app` also opens the window but
> shows a console window alongside it; use the shortcut instead for everyday use.

---

## Troubleshooting / advanced

**Setup log.** Every install and upgrade writes `Setup Log <date> #<number>.txt` to your temporary folder (open `%TEMP%` in Explorer). If an installer step misbehaves, that file shows what it did, including how it closed the running app.

### Where is my data stored?

GleepGlorp AI stores its database, agent configuration, and settings in:

```
%LOCALAPPDATA%\the-one
```

On a default Windows installation that resolves to something like
`C:\Users\YourName\AppData\Local\the-one`.

**Migrating from an older install**: if you previously used a version that stored data
in `~\.the-one` (i.e. `%USERPROFILE%\.the-one`), the app will automatically migrate
that folder to the new location the first time it starts. Nothing is lost.

### Running the self-diagnostic

If something is not working — especially if AI tools that need external runtimes are
failing — run:

```powershell
cd "C:\Program Files\GleepGlorp AI"
.\the-one.exe doctor
```

`doctor` checks that the app can spawn child processes correctly, resolve a Python
interpreter, load the desktop shell, import every LLM provider, resolve the bundled
model catalog, load the bundled vector index (`usearch`), confirm FTS5 support, load the
bundled embedding model (offline, from inside the installed app — it never
downloads), confirm the file-watcher extension that powers automatic knowledge-base
change monitoring loads and answers a real native change-notification round-trip, and
find any external runtimes on your `PATH`. It prints `PASS` or `FAIL` for each check
and exits non-zero if anything is wrong.

### MCP tools needing `node` or `uv`

`node` (Node.js) and `uv` (Python package manager) are **not bundled** with the
installer — they are external runtimes that some MCP tool servers require. If an MCP
tool server fails to start, install the runtime it needs and then run
`the-one.exe doctor` to confirm the app can find it.

### Uninstalling

Go to **Settings → Apps** (or **Control Panel → Programs → Programs and Features**),
find **GleepGlorp AI** in the list, and click **Uninstall**. The uninstaller removes
the application files and shortcuts. Your data in `%LOCALAPPDATA%\the-one` is not
removed automatically — delete that folder manually if you want a clean slate.

**Uninstalling while the app is running** works the same way: the uninstaller asks the running app
to quit (cleanly, from this version on), waits for it to finish (up to about a minute and a half), ends whatever is left, and then
removes the files. You do not need to quit the app or the tray icon first. Your data folder is kept.
The clean quit reaches the app only when the account that approves the administrator prompt is the
same account that runs the app; if a different administrator account approves it, the app is
closed by force instead (the files are still removed and your data folder is kept).

The uninstaller also removes the start-at-sign-in entry, under the same condition: it does so for
the account that runs the uninstaller. If a different administrator account approves the prompt,
your own entry stays behind and points at a program that no longer exists; Windows skips it
silently at sign-in, and you can delete it in **Settings → Apps → Startup**.
