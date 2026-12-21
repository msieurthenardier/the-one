# Squawk 0535: The provider delete warning shows before Delete is clicked

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-21
**Completed**: 2026-12-21

## Report
Opening a provider that an agent or GleepGlorp uses first shows the plain "Delete provider" button, then, a moment later and with no click, replaces it with the in-use box (who uses it, the "Delete anyway and clear their model" checkbox, a disabled Delete).

Operator decision, 2026-12-21, reversing the Mission 36 Flight 1 HAT decision of 2026-11-18 ("no click first"):

- The page opens with the plain, enabled "Delete provider" button, and it stays that way until it is clicked.
- Clicking it when the provider is in use shows the existing box, with Delete disabled until the checkbox is ticked. The two-step confirm and `?force=true` then work as they do now.
- A provider used by nobody keeps the plain two-step confirm.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/provider-delete.js:create` — calls `refresh()` when the editor mounts; `show()` draws the box when `GET /api/providers/{id}/agents` returns, hence the visible switch.
- `tests/browser/test_flow_provider_editor.py::test_delete_blocked_when_provider_in_use` pins the box "on open, no Delete click first".
- Present since v1.0.0 (`b3ee1b91`); not a v1.6.0 change.

## Corrective Action
- `provider-delete.js`: the editor no longer reads the users on open. The first click reads them: in use, the box is drawn (no arm) and the checkbox takes focus unless focus has moved elsewhere; unused or a failed read, the plain confirm arms. Further clicks are ignored while the read is pending. No shared `ui/` control changed.
- Leaving the editor: switching destination only hides it (the DOM stays mounted), and any return mounts a new editor. A click's late read is therefore dropped when the clicked button has no client rects, which covers both hidden and detached. The re-read after a failed delete has no such guard: it can redraw the box in the hidden or detached editor, which is never shown again.
- Docs: the file header, `the_one/agents.md` (provider editor and GleepGlorp Routes), `docs/ui-testid-registry.md`. The app guide (`model-providers.md`) described a rule that no longer existed (move agents first) and now describes the click-first flow.
- Tests: `test_flow_provider_editor.py` updated and extended (no box on open; box, focus and no arm on click; second click; moved focus; read returning after leaving). Back-to-back Delete clicks in it and in `test_flow_provider_library.py` now wait for "Confirm delete?".
- Review fixes (three non-blocking items):
  - Focus also moves to the checkbox when the focused element holds the button (WebKit may focus a focusable ancestor such as `#main-content` on a mouse click; from knowledge of WebKit, not reproduced).
  - A click now supersedes a failed delete's still-pending re-read, which could otherwise move an armed button into the box and disable it. A superseded re-read no longer moves focus either.
  - The app guide says to click Delete and confirm after ticking the box.
- Accepted as is: no timeout on the read, no pending indicator, no announcement when the user has moved focus elsewhere.

## Verification
- Review-fix tests, both falsified: with the old focus test, the ancestor-focus test failed (checkbox not focused); without the supersede line, the late re-read test failed (the box appeared over the armed button).
- After the review fixes: `ruff check` and `ruff format --check` clean; the same unit guards, 619 passed; `test_flow_provider_editor.py` (Chromium), 52 passed.
- Gate after the review fixes (the one that closes the squawk), exit 0. Unit: 15237 passed, 17 skipped. Browser: 100 passed, 0 failed. These are all its `standard gate:` lines; on a change that is not FULL the `picker:` line is the last.
  - `standard gate: warning: ignoring 6 untracked file(s) outside the_one/, tests/, scripts/` (five `.doodlebug/results/` records and this squawk)
  - `standard gate: warning: per-test store: 2089 of 2129 recorded functions are stale; re-record it with make test-map-per-test`
  - `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 7, change 0, in-file 36, query 30, score 0)`
  - `standard gate: left out: in-file 2,167 of 2,203`
  - `standard gate: engines: chromium`
  - `standard gate: query: The provider editor Delete provider button now reads who uses the provider on the first click instead of on open; the in-use box takes focus even from a focused ancestor, and a click supersedes a failed delete re-read so it cannot disable an armed button; confirm, forced delete and late answers could break`
  - `standard gate: picker: doodlebug 0.5.0 (fused), 266 files ranked, 0 without vectors`
- Tree fingerprint before and after that gate: `3b55336592f52c4571398539aa37f9bb7af981e6cb50ef3fe8271683b134f820`.

Earlier, before review:
- Falsified, each failing with the named piece removed or inverted and passing with it restored:
  - `refresh()` put back at the end of `create`: the no-box-on-open test failed (box count 1).
  - Client-rects guard removed: both "stays away" late-read cases failed. The "comes back" cases pass without it, because the return mounts a new editor.
  - Pending-read guard removed, with the checkbox focus also off: both second-click cases and the in-use click test failed.
  - Checkbox focus forced on: the moved-focus test failed.
- `ruff check` and `ruff format --check` clean. UI, token, a11y, guide, store, module-size, ownership, inventory and nav-helper unit guards: 619 passed.
- Provider editor, library, items, focus-after and nav-guard browser files (Chromium): 115 passed.
- `THE_ONE_TEST_NETNS=1 make gate`, exit 0. Unit: 15237 passed, 17 skipped. Browser: 100 passed, 0 failed.
  - `standard gate: warning: ignoring 3 untracked file(s) outside the_one/, tests/, scripts/` (two `.doodlebug/results/` records and this squawk)
  - `standard gate: warning: per-test store: 2089 of 2129 recorded functions are stale; re-record it with make test-map-per-test`
  - `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 7, change 0, in-file 36, query 30, score 0)`
  - `standard gate: left out: in-file 2,167 of 2,203`
  - `standard gate: engines: chromium`
  - `standard gate: query: The provider editor Delete provider button now reads who uses the provider on the first click instead of on open, showing the in-use box with its checkbox focused; the two-step confirm, forced delete, Library provider delete focus and late answers after leaving could break`
  - `standard gate: picker: doodlebug 0.5.0 (fused), 266 files ranked, 0 without vectors`
- Tree fingerprint before and after the gate: `dfe2eb132eb27dcd5d8c102ca058d51e8abbdcc4e57258123a62ab19f6520207`.
- Not verified: WebKit; a hands-on look in a running app.

## Sign-Off
**Reviewer**: independent Reviewer (Haiku tier: no security-sensitive surface), re-reviewed after the fix pass; Accessibility Reviewer (Sonnet), before the fix pass
**Verdict**: confirmed
**Commit**: the commit that adds this file (`squawk/0535`)
