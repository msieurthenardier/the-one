# Flight Debrief: Start at sign-in

**Date**: 2026-12-12
**Flight**: [Start at sign-in](flight.md)
**Status**: landed (flight marked `completed` at this debrief)
**Duration**: 2026-12-10 - 2026-12-12
**Legs Completed**: 5 of 5 (`autostart-entry`, `hidden-start`, `startup-page`, `installer-choice` (added during the HAT), `hat`, of which the operator ran step 1)
**Plugin version**: mission-control 1.2.6

## Outcome Assessment

### Objectives Achieved
GleepGlorp can register itself to start when the person signs in, on Windows, Linux and macOS, and a sign-in launch starts quietly.
- **The OS entry is the only record.** It is the Windows Run value (with its StartupApproved switch read back), the XDG autostart `.desktop` file, or the macOS LaunchAgent, all in `the_one/platform/autostart.py`.
- **The entry runs `the-one app --hidden`.** It starts in the tray, or in the macOS Dock, and opens the window only where there is no tray (`the_one/interfaces/desktop/hidden_start.py`).
- **Three surfaces drive it:** a CLI (`the-one autostart on|off|status`), two routes (`GET`/`PUT /api/window/autostart`), and a new Settings → General → Startup page.
- **The Windows installer** has "Start GleepGlorp AI when I sign in" beside the Desktop shortcut on every install. It is preselected from the current setting (ticked on a first install and on an upgrade from before 1.4.0), and setup applies it. Uninstall removes the entry.
- **The release is 1.4.0** with `docs/releases/v1.4.0.md`.

Delivered on PR #435:
- `c2710b90` (legs 1-3);
- `7776ea8b` (leg 4 and its review fixes);
- `a964b4cf` (HAT fix 1);
- `48532569` (main merged in);
- the debrief commit.

### Charter Criteria (sortie)

| Criterion | Result | Note |
|---|---|---|
| With the Settings switch on, signing in starts GleepGlorp on Windows, Linux and macOS; off, it does not | **Met, with residual risk** | Linux: the crew VM rebooted Ubuntu (tray) and Debian (no tray), each with the .deb and the AppImage; on starts the app, off does not. macOS: CI row L9c, `launchctl bootstrap` of the written plist starts the app with no window. Windows: the leg 2 real-desktop check (hidden launch, real registry on/off/status) and CI L12. **A real Windows sign-in after a restart was not run**: the operator skipped HAT steps 2-6 to release. A real macOS sign-in is unverified (no Mac). |
| The Windows installer offers the choice beside the Desktop shortcut, both checked on a first install; left checked, it is on for the installing user | **Met, and widened** | CI L12 step 1 (fresh install writes the Run value). HAT step 1: an upgrade over 1.3.0 showed both boxes in one "Additional tasks:" group, sign-in ticked; Startup showed on after the install. The operator widened the rule mid-HAT (the box shows on every install; leg 4). |
| A sign-in launch does not open the window: hidden in the tray (Dock on macOS), the window only where no tray exists | **Met** | The leg 2 real-Windows hidden launch (tray only, window from the tray). WSLg no-tray, where the window shows after about 20 s. The VM: hidden on Ubuntu, shown on Debian. macOS L9c: no window. |
| Uninstalling on Windows removes the registration | **Met** | CI L12 step 7 (run 49024988409). HAT step 6 skipped. |

Constraints:
- **Held:**
  - off by default in the app;
  - no elevation to switch it;
  - the elevated installer never writes HKCU itself: it runs the CLI through `ExecAsOriginalUser`;
  - the switch shows only in the desktop app (`no_desktop` under `serve`);
  - all three OSes.
- **Amended by the operator:** "an upgrade never changes the choice" became "the box shows on every upgrade, preselected from the current setting" (the DD9 amendment). The spirit still holds: a deliberate off stays off unless the person ticks the box.

### Was a sortie the right vehicle?
Yes, at the upper edge.
- **One outcome and one cluster of decisions:** where the truth lives, how a sign-in launch behaves, where the switch sits, and what the installer does.
- **Size:** three slices plus the HAT, and 70 files, +5,266 lines, about 4,100 of them in code, tests and packaging.
- **Leg 4 came from the HAT,** but it was not a second cluster. It revised one decision in the existing cluster (DD9) and was recorded as an amendment that keeps the original text.

## What Went Well
- **DD1, the OS entry as the only record, paid off everywhere.**
  - The CLI, the page and the installer read one truth.
  - A switch-off in Windows Startup apps is what the app reports.
  - Leg 4's preselection could read the current state from the previous install's CLI, with no stored choice to keep in sync.
- **The CLI as the installer's seam (DD6)** kept Inno's `[Code]` free of registry writes. It also gave Linux and macOS CI a windowless way to test the feature (L9c, and the VM runs).
- **The environment-injected backends (DD2)** were unit-tested against fake roots, covering the registry, XDG and `Library`, and never read the host.
- **`shell.py` got smaller.** It went from 1162 to 1137 lines against a ceiling of 1162, because the tray wiring moved to `hidden_start.py` as planned (DD4).
- **Snapshot and restore around the real-OS check.** `scripts/windows_test_copy.py` now snapshots the operator's Run and StartupApproved values for the whole real-desktop session and restores them. The real registry was exercised and the operator's installed app was left untouched.
- **The Linux VM reboot check** (`packaging/linux/vm/`, QEMU in Docker) ran all four combinations unattended. It is the only real sign-in evidence in this flight.
- **CI caught the installer bug before the operator did.** Lifecycle row L12 was reordered in leg 4's design review so that each upgrade follows an install with the opposite box state, and that made steps 2 and 4 fail loudly on the broken first version. A vacuous order would have passed.
- **Reviews found real issues, and all were fixed:**
  - accessibility: focus lost after save, and the help line not tied to the switch;
  - code: a post-write status read outside the try, and `ExecOk` ignored;
  - inaccuracies in the release notes.

## What Could Be Improved

### Process
- **DD9 hid the feature from almost everyone.** `Check: not IsUpgrade` meant every existing user, who all reach 1.4.0 as an upgrade, would never see the box. The design reviews accepted it, and the HAT setup note even called hiding it "by design". The operator spotted it on the first HAT step.
  - The question that would have caught it: **"What does a person who already has the previous release see when they install this one, and how do they learn the feature exists?"**
  - Cost: a new leg with a design review, a version bump, and a second CI round.
- **Leg 4 built on an unproven installer API timing.** `WizardSelectTasks` from `InitializeWizard` has no effect: Inno builds the task list and restores the previous tasks after it, and a silent install never shows the page.
  - The leg recorded a fallback but made the unproven path primary. pwsh and Inno are not on this host, so CI was the first proof.
  - Cost: one failed Windows run (49023529464), a fix, and a second run.
- **The host load blocked the gate for hours.** Another project's work held load at 35-45.
  - Two leg-4 gates stopped in their unit phase on load-sensitive chat-search tests (squawk 0483), so the browser phase never ran.
  - The leg's AC8 stayed open until a quiet window on release day.
- **The branch fell three commits behind main,** including Mission 40 Flight 4's gate harness, before release.
  - The Flight Director merged main in and gated the merged tree, so the tag gets a tested combination.
  - Doing this at landing, before the HAT build, would have tested the HAT installer on the same tree that ships.
- **The worktree venv was again built on Python 3.13** (squawk 0494, its second occurrence) and produced the same false failure (squawk 0493). The fix is known and still not applied.
- **The shell-write hook did not guard this worktree** (squawk 0445, amended). A worktree under `.claude/worktrees/` sits under the project root, but its first component, `.claude`, is not protected. Crew `sed -i` and heredoc writes went through.
- **The Flight Director's own wait loop used `pgrep -f`,** the exact pattern squawk 0501 warns about. It matched its own shell and would never have ended. It was caught and replaced with a `kill -0` on a recorded PID. A second wait used `setsid ... & wait $!`, but `setsid` forked, so the wait returned at once and the PID had to be re-recorded. **Record the PID of the process that does the work.**

### Technical
- **Inno `[Code]` grew from 253 to 550 lines** of stateful logic:
  - the previous-version probe (`PreviousAutostartIsOn`), a hand `VersionKey` parse, and `CommandLineSetsTasks`;
  - the decide-then-apply globals `AutostartWanted`, `AutostartDecided` and `PreselectApplied`, with two application points.
  - Only the Windows CI lifecycle run exercises it. `tests/test_windows_lifecycle_static.py` holds 18 text pins: they block known-bad shapes but prove no behaviour, and some shape the code (the version-pad loop is a `for` only because the pins ban `while`).
- **`AutostartSinceVersion = '1.4.0'`** is a one-time version gate in installer logic. It is correct now, but any future rule of the form "what did the previous install record?" adds another literal.
- **The macOS 13+ Login Items blind spot.** An off made in System Settings is invisible to the app. This was accepted and documented in DD1; revisit it if SMAppService is ever adopted.
- **Not exercised on hardware:**
  - WebView2 never showing a hidden window across a cold sign-in;
  - a pystray icon that fails early in a sign-in;
  - the 20 s Linux tray retry on slow desktops.
- **The layout lane flake.** In gate-full, `test_flow_narrow_chats_filter.py::test_panel_never_wraps_overlaps_or_overflows[webkit-900x700]` failed once while the lane ran 979 s against its 780 s budget under load. It passed alone. No defect is proven, so it is recorded here rather than as a squawk: file one only on a quiet-host repro.

### Documentation
- `the_one/agents.md` "Start at sign-in (sortie 27)" now holds the Inno lesson: preselect in `CurPageChanged(wpSelectTasks)`, and handle silent installs separately at `ssPostInstall`.
- `SECURITY-MODEL.md`, the three install docs, the app guide and the test-id registry were updated in the flight.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| DD9 amended mid-HAT: the box on every install, preselected from the current setting, applied at the end of setup; version 1.4.0 | Operator: upgraders would never see the feature | Yes: installer designs answer "what does an upgrader see?" for fresh, upgrade-from-last, upgrade-from-before-the-feature, silent and uninstall |
| `WizardSelectTasks` moved from `InitializeWizard` to `CurPageChanged(wpSelectTasks)`, with the decision used directly in silent installs | CI proved the first placement has no effect | Yes: decide in one hook, apply where the state exists, once |
| The `/TASKS=` and `/MERGETASKS=` command line skips the preselection | Explicit administrator intent wins | Yes |
| The version-pad loop is a `for` | A text pin bans `while ` in `[Code]` | No; it shows the pins shaping the code |
| Worktree venv rebuilt on 3.12 | uv picked 3.13 (second time) | Fix squawk 0494 |
| Main merged into the branch before the tag | The branch was three commits behind | Yes: merge main and gate before the HAT build, not after |
| HAT steps 2-6 skipped | Operator's call, to release | No; carry a real sign-in check into the next Windows HAT |

## Key Learnings
- For installer and packaging work, the existing population is a first-class case. A rule that is right for a first install can hide a feature from every current user, and only someone walking through the upgrade will notice.
- When a design depends on a third-party lifecycle's ordering (Inno's init, page and step events) and the dev host cannot run it, make the documented, version-independent mechanism the primary path, or plan a cheap CI probe before the leg. A "fallback" that is only theoretical is still an untested design.
- A real-OS check is safe only inside a snapshot and restore that spans the whole session. This flight's `windows_test_copy.py` extension and the VM reboot apparatus are reusable patterns for any future OS-integration feature: protocol handlers, file associations, notifications.
- A lifecycle row must be ordered so that each step's expected state differs from the state before it. Otherwise it passes vacuously; the L12 reorder is what caught the bug.

## Test Metrics
Sources are named for each number. None is a lane-budget reading: none is a quiet-host `make gate-release` (squawk 0259), so lane budgets were not measured this flight.
- **`make gate-full` (Chromium and WebKit) on `c2710b90`** (legs 1-3, a loaded host):
  - unit: 14,001 passed, 17 skipped;
  - `PARALLEL_RESULT rc=1 total=3490s failed=layout`;
  - 25 of 26 lanes passed;
  - the layout failure is the WebKit flake above, with the lane at 979 s against a budget of 780 s.
- **Leg 4 standalone `make test-unit`** (pre-merge): 14,010 passed, 12 skipped.
- **Two leg-4 `make gate` runs** stopped in the unit phase at load 35-45 (squawk 0483: the p95 test and the backfill test); no browser phase ran.
- **Closing gate on the merged tree `48532569`** (quiet host, load 0.07 at the start):
  - unit: **14,107 passed, 17 skipped, 0 failed** in 157.6 s;
  - `standard gate: capped: 100 item(s) of at most 100 (floor 26, edited 15, change 29, in-file 0, query 30, score 0)`;
  - `PARALLEL_RESULT rc=0 total=71s lanes=3 engines=chromium failed=-`;
  - not a FULL change.
  - The unit count is up 97 on the pre-merge 14,010, from Mission 40 Flight 4 and squawk 0504, which came in with main. The 17 skips are the documented netns count.
- **Comparison with sortie 26:**
  - **Unit count:** from 13,634 to 14,010, about +376. That is this sortie's new test files plus Mission 40's additions, which landed in between.
  - **Skips:** 41 to 12. The tiktoken cache was present in this worktree (squawk 0495), so the about 25 token-budget tests ran this time.
  - **Browser total:** 3,490 s against 2,237 s. The two are not comparable: this run used both engines (DD10) on a loaded host, and sortie 26's run was Chromium only.
- **Flakes:**
  - the layout WebKit chats-filter test, 1 failure in 1 gate-full;
  - the chat-search p95 and backfill tests under load, twice (squawk 0483).
- **Redundancy:**
  - the review removed redundant pins: the `AutostartSinceVersion` literal assertion, and a `Check:` clause duplicated in `tests/test_packaging_metadata.py`;
  - the flight made no existing test redundant;
  - the Startup page added another restatement of the Settings page list in about 8 test files (see sortie 26, squawk 0499).

## Methodology Observations
Plugin version 1.2.6 for all of these.

1. **agentic-workflow, Phase 2b (HAT legs): the fix-vs-feature gate worked as designed.**
   - What happened: the operator's mid-HAT request ("this installer should offer it right away") was classified as a feature and got a scoped design review. That review caught `UsePreviousTasks` and the vacuous L12 order.
   - What it cost: a leg added after the flight's leg list was fixed. The skill does not say where such a leg goes or how it is numbered; the Flight Director inserted it before `hat` and amended the DD in place, keeping the original.
   - Expected: one line in Phase 2b on placing a mid-HAT feature leg.
2. **flight (design review), and sortie step 4: no prompt for the existing-install population.**
   - What happened: neither the Architect design review nor the leg design review asked what an upgrading user sees. The flaw (DD9) survived two reviews and reached the HAT.
   - Cost: a leg, a version bump, two CI rounds.
   - Expected: for packaging and installer flights, the design-review prompt asks about upgrade paths and the existing population.
3. **agentic-workflow, Phase 2a risk checks: no check for unverifiable third-party behaviour.**
   - What happened: the reachability check asks whether a lower layer forecloses a state. It does not ask whether the mechanism can be proven before the leg lands. Leg 4 relied on Inno timing that nothing local could run.
   - Cost: one failed CI round.
   - Expected: a risk check along the lines of "if the leg depends on a third party's ordering or timing that the dev host cannot run, plan the proof (a CI probe) or make the documented mechanism primary".
4. **agentic-workflow, Phase 3: no step to bring the branch current before the HAT or the release.**
   - What happened: the branch was three commits behind main, one of them a gate-harness flight, when the operator said "push and release".
   - Cost: a gate run stopped at 42% and re-run on the merged tree.
   - Expected: before the HAT build (and again before landing), merge main and re-gate when main has moved.
5. **flight-debrief, Phase 2 (crew): the crew reports conflicted on a simple fact.**
   - What happened: the Developer reported that `shell.py` grew about 95 lines; the Architect said it shrank. `git show` settled it: 1162 to 1137.
   - Cost: a few minutes. A crew number should come with the command that produced it.

## Recommendations
1. **A real Windows sign-in check in the next Windows HAT, first step.**
   - The steps: restart, the tray with no window, the window from the tray, then off, restart, and not started.
   - It closes the residual risk the operator accepted for 1.4.0. If an issue is filed before then, start there.
2. **Fix squawks 0494 and 0445 before the next worktree flight.**
   - Each has now cost two flights.
   - A `.python-version` (or `--python 3.12` in the worktree setup) and a hook that resolves the target's git toplevel are each a small change.
3. **Fix squawk 0483 before the next gate under load.** Move the chat-search timing assertion out of the unit tier, and look at the backfill test's wait. Under a shared host, a load-sensitive unit test blocks the whole gate.
4. **Installer design checklist** (packaging flights):
   - the existing-population question (fresh, upgrade-from-last, upgrade-from-before-the-feature, silent, `/TASKS=`, uninstall);
   - a lifecycle row ordered against vacuity;
   - the documented Inno mechanism as the primary path.

   Write it into `packaging/windows/README.md` the next time a flight touches the installer.
5. **Keep the Inno `[Code]` from growing unproven.**
   - The next change there should consider a small Windows-runner job that runs only the lifecycle rows it touches, for a faster proof than the full matrix.
   - Behaviour-named pins over text pins.

## Action Items
- [x] Squawk 0494 amended (second occurrence).
- [x] Squawk 0445 amended (the nested `.claude/worktrees/` worktree shape, reproduced).
- [x] Squawk 0483 amended (two recurrences; the backfill lifespan test added).
- [ ] Near-term: a real Windows sign-in check in the next Windows HAT (Recommendation 1).
- [ ] Near-term: the installer design checklist in `packaging/windows/README.md` (Recommendation 4), with the next installer flight.
