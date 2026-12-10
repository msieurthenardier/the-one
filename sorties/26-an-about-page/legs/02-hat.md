# Leg: hat

**Status**: completed
**Flight**: [An About page](../flight.md)

## Objective
A guided human acceptance session with the operator over the About page. It covers the page as it loads, the facts against the running build, the three links, Copy details, both themes, a narrow window, Jump to, the keyboard path, and the error state. Issues are fixed inline until the operator is satisfied.

## Context
- Leg 1 is committed (`e99660dd`, draft PR #428). The standard gate is green. Code review and accessibility review both confirmed, after one fix pass.
- Items left for a human to judge:
  - Focus kept on a link when the time zone changes has no automated test.
  - The release-notes link for 1.3.0 points at `/releases/tag/v1.3.0`. It 404s until that release is published, which DD4 accepts.
  - The guide's `settings.md` was reworded to fit the 600-word cap.
- **Fix-vs-feature gate:** a look-and-feel fix rides inline. Anything that adds behaviour is promoted to a scoped design review first. A change spanning more than one surface gets a lightweight Developer design review before the implementing spawn.
- **Apparatus:**
  - A scratch dev instance on port 8490, with a scratch data directory under `$HOME` (`~/the-one-s26-hat/data`) and `THE_ONE_DEV_MODE=true`. It runs from a scratch working directory and the worktree's `.venv`.
  - The Flight Director starts it, records its PID and stops it by that PID.
  - Ports 8484 and 8485 and the operator's default data directory are never used.
  - The operator opens the instance in their own browser through a one-time handoff link, which is written to a scratchpad file and not printed in chat. A fresh tab or browser needs a new link.

## Acceptance Criteria (verification steps; run one at a time with the operator)
- [x] H1. **[signed in] -> [About]** Settings → General → About.
  - About is the fifth General link, after Encryption, and is marked current.
  - The page shows an "About" heading and the sections Version, Runtime, Data and Project.
  - The version reads 1.3.0, matching `the-one --version`, and the build reads source.
  - Every fact is filled, with no "…" left.
  - The data folder is the scratch directory, the address is 127.0.0.1:8490, and dev mode is on.
  - There is no error line, and Copy details is enabled.
- [x] H2. **[links]** Each link opens the right page in a new tab: "What's new in 1.3.0" goes to the v1.3.0 release (a 404 until published is expected), the repository goes to GitHub, and MIT goes to the LICENSE file. The operator judges the wording.
- [x] H3. **[Copy details] -> [Copied]**
  - The button confirms with "Copied".
  - Pasted into a text editor, the text is one `Label: value` line per fact, including the data folder, with no links.
- [x] H4. **[themes]** In the other theme, the page is readable, with clear link styling and a visible focus ring.
- [x] H5. **[narrow window]**
  - At a narrow width, the facts wrap with no horizontal scroll.
  - The Settings nav behaves as it does on the other pages.
- [x] H6. **[Jump to and keyboard]**
  - Jump to, typing "About", lists the page and opens it.
  - Tab goes from the nav to Copy details, then to the links, with a visible focus ring each time.
- [x] H7. **[time zone]** After the display time zone is changed, the Started time shows in the new zone.
- [x] H8. *(Skipped by the operator, 2026-12-10, and accepted on the automated coverage: `test_a_failed_request_keeps_the_version_and_hides_the_rest` asserts the version, the alert-region error line and the hidden sections and Copy.)* **[error state] -> [recovered]**
  - With `/api/about` blocked (DevTools → Network → block request URL), a reload keeps the version visible and shows "The app details are unavailable."
  - The other sections and Copy details are hidden.
  - Unblocking and reloading restores the full page.
- [x] H9. *(Operator: "all good", 2026-12-10. No inline fixes were needed.)* The operator is satisfied, and every inline fix is committed with the standard gate green.

## Implementation Guidance
1. Start the apparatus. Write the handoff link to a scratchpad file, and give the operator that file's path.
2. Present one step at a time, wait for the operator's report, and fix issues inline per the gate above.
3. After each fix: `THE_ONE_TEST_NETNS=1 make gate` (standard), then re-verify the step.
4. At the end: stop the instance by its recorded PID, remove the scratch directory, and commit the leg's fixes and artifacts.

## Citation Audit
- `the_one/__init__.py` — `__version__ = "1.3.0"`: verified.
- `sorties/26-an-about-page/flight.md` "Verification" (HAT steps): verified. This leg expands them.
- `CLAUDE.md` "Behavior-test credential convention": followed for the apparatus.
