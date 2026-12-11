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
