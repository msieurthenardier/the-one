# Leg: startup-page

**Status**: completed
**Flight**: [Start at sign-in](../flight.md)

## Objective
Add the Settings → General → **Startup** page (`#settings/startup`, between Appearance and Date and time) holding the **Start GleepGlorp when I sign in** switch. It reads and writes `GET`/`PUT /api/window/autostart` (leg 1), saves on choice, shows each state of the approved mockup, and is registered everywhere the Settings pages are named.

## Context
- The worktree's `.venv` is Python 3.12.3 (rebuilt after leg 1; flight log). Do not re-sync it to another Python.
- Flight DD8 is the spec. The approved mockup is https://claude.ai/artifact/LTUfa9Dj2DeoucQk2ThpP6: Option A, plus the states board. Its copy:
  - Page title "Startup", intro "Choose whether GleepGlorp starts on its own when you sign in to this computer."
  - Switch label "Start GleepGlorp when I sign in".
  - Help line, by platform:
    - Windows and Linux with a tray: "It starts in the background, in the system tray, so routines run and chats are ready. Open it from the tray icon."
    - macOS: "It starts in the background with its icon in the Dock, so routines run and chats are ready."
    - Linux with `tray === false`: "It opens its window when you sign in, because this desktop has no system tray."
  - Foot line, Windows only: "Saves as soon as you choose. You can also turn it off in Windows Settings, Apps, Startup." On Linux and macOS: "Saves as soon as you choose."
  - Unsupported sentences, with no switch shown:
    - `no_desktop`: "Start at sign-in is set in the GleepGlorp desktop app."
    - `source`: "Start at sign-in is available in the installed app, not when GleepGlorp runs from source."
    - `not_installed`: "Move GleepGlorp to Applications to start it at sign-in." That is the macOS wording. For a Linux `not_installed`, use "Start at sign-in needs GleepGlorp installed from its .deb package or AppImage."
  - Failure: "Couldn't turn on start at sign-in. The switch is back to off." (or "Couldn't turn off start at sign-in. The switch is back to on."), with the server's `detail` under a collapsed "Technical details".
- Leg 1 provides the routes. `GET` returns `{supported, enabled, reason, platform, tray}`. `PUT {enabled}` returns the same shape, or 409/500 `{detail}`. Legs 1 and 2 are uncommitted in this worktree, since the flight commits once.
- Precedent: sortie 26's About page (`sorties/26-an-about-page/legs/01-about-page.md`, step 5 and DD9) registered a General page everywhere. Follow its list, plus the extra pins the flight's design review found (flight DD8).
- Branch `sortie/27-start-at-sign-in` in the worktree `/home/cprch/projects/the-one/.claude/worktrees/sortie-27-start-at-sign-in`, with its own `.venv`. Run every command from there, never from the main checkout. Check `uptime` and `ps` before browser runs and the gate, because the host is shared.

## Inputs
- Legs 1 and 2 landed (uncommitted).

## Outputs
- New: `the_one/interfaces/web/static/js/areas/admin/startup-page.js`, `tests/browser/test_flow_settings_startup.py`.
- Modified:
  - Static and routing: `static/js/settings-pages.js`, `static/js/areas/admin.js`, `static/js/router.js`, `static/index.html`, the `static/js/areas/admin/system-page.js:8` comment.
  - Server side: `the_one/gleepglorp/page.py`, `evals/checks.py`, `scripts/ui_capture.py`.
  - Guide: `the_one/gleepglorp/guide/settings.md`, and `overview.md` if it lists the pages.
  - Docs: `docs/ui-testid-registry.md`, `docs/ui-control-inventory.md` if a row needs it, `the_one/agents.md`.
  - The Settings-page pins listed in AC7.

## Acceptance Criteria
- [ ] AC1. Startup is the second link of the General group in the Settings nav, between Appearance and Date and time.
  - Jump to lists it as "Settings · General" when queried.
  - The router's announced label and document title are "Startup".
  - GleepGlorp's page line reads `Settings › Startup`.
  - `#settings/startup` renders it.
- [ ] AC2. **Supported** (`supported: true`): one `h1` "Startup" (testid `admin-startup-heading`) and the intro. An `App.ui.toggle` (`startup-toggle`) labelled "Start GleepGlorp when I sign in", checked when `enabled`. The platform help line (`startup-help`) and the foot line (`startup-foot`). The switch is disabled until the `GET` has answered.
- [ ] AC3. **Save on choice.** Changing the switch sends `PUT /api/window/autostart {enabled}` and disables the switch while it is pending.
  - On 200: the switch shows the response's `enabled`, and the help line refreshes from the response.
  - On any error: the switch returns to its previous state, and an error line (`startup-error`, `role="alert"` or a polite live region, matching how the app announces save errors elsewhere) shows the mockup's sentence for the direction tried, with the `detail` under a collapsed "Technical details" (the app's existing pattern for this; see `static/js/mcp-error.js` or `areas/admin/tools-editor.js`). The next successful save clears the error.
  - Only the latest request's answer is applied, through `App.ui.util.latest()` as `date-time-page.js` uses it, and a response arriving after the page is left does not repaint.
- [ ] AC4. **Unsupported** (`supported: false`): the heading, the intro and the sentence for `reason` (`startup-unavailable`). No switch, help or foot line is rendered.
- [ ] AC5. **GET failed** (network or 5xx): the heading, the intro and "Start at sign-in settings are unavailable." (`startup-unavailable`), with no switch.
- [ ] AC6. The copy is exactly the Context's wording, keyed on `platform` (`windows`, `linux`, `macos`), on `tray` for Linux only, and on `reason`.
- [ ] AC7. **Registrations and pins**: every place that names the Settings pages names Startup.
  - Static and routing:
    - `settings-pages.js` `PAGES`, with a row after appearance;
    - `areas/admin.js` `GENERAL_SUBS` (second) and `GENERAL_RENDERERS` (`startup: 'renderStartupPage'`), plus the renderer exposed on `App.admin` the way `renderAboutPage` is;
    - `router.js` `SECTIONS`, with a row after appearance, and its header comment table;
    - the `static/index.html` script tag beside the other admin page scripts;
    - the `system-page.js:8` comment.
  - Server side:
    - `the_one/gleepglorp/page.py::SETTINGS_LABELS`;
    - `evals/checks.py`'s settings section list (around `:374`);
    - `scripts/ui_capture.py`'s route list, with a `settings-startup` entry beside `settings-about` (`:1117`).
  - Tests:
    - `tests/test_settings_pages_static.py` (eight → nine, the order pinned);
    - `tests/test_nav_helper.py` (`:55-59`, `("settings/startup", "#admin/startup")`);
    - `tests/test_gleepglorp_page.py`.
  - Browser tests:
    - `tests/browser/_nav.py` (`:39-42`, `:220`);
    - `tests/browser/_lists.py:248-252`;
    - `test_flow_admin_settings_nav.py`;
    - `test_router_core.py` (`:104-107`, `:418-421`);
    - `test_flow_keyboard.py`;
    - `test_flow_jump_to.py:52-56` (the empty palette's cap-8 set changes; update the expectation);
    - `test_flow_narrow_criteria.py:212-216`;
    - `test_flow_gleepglorp_drawer_chat.py:804-808`.
  - Docs:
    - `docs/ui-testid-registry.md` (the new testids and the `settings-nav-` row);
    - `the_one/agents.md`: "Settings nav and pages", and the "About page" section's "fifth and last General page" (`:2718`) and "eight Settings pages" (`:2723`).
  - Before landing, grep `tests/ scripts/ evals/ docs/ the_one/` for every other list of Settings pages (for example `date-and-time` near `appearance`, or `"encryption"` near `"about"`) and update each.
- [ ] AC8. **The app guide.** `guide/settings.md`'s General list gains one short Startup line, and §Saving names Startup among the pages that save as you choose. Both are paid for by trims in the same file, so it stays within the 600-word cap. `overview.md` is changed only if it lists the Settings pages, and is trimmed likewise. `tests/test_gleepglorp_guide.py` passes.
- [ ] AC9. **Browser tests** (`tests/browser/test_flow_settings_startup.py`, which lands in the `settings` lane by its `test_flow_settings_*` name). Stub `GET`/`PUT /api/window/autostart` with `page.route`, as `tests/browser/test_flow_provider_models_patch.py` does, and cover:
  1. Supported and off on Windows: switch unchecked, Windows help and foot lines.
  2. Toggling on sends `PUT {"enabled": true}` and shows checked.
  3. A `PUT` answered 500 with a detail: the switch returns to off, the error and its collapsed details show, and a later success clears them.
  4. macOS copy.
  5. Linux with `tray: false`.
  6. Each unsupported reason: no switch, the right sentence.
  7. GET failure.
  8. One unstubbed test: the real test server answers `no_desktop`, so the page shows the `no_desktop` sentence and no switch.

  The tests navigate through `_nav.py`, never raw hashes (`tests/test_nav_helper.py` guards that).
- [ ] AC10. The static JS/CSS guards pass: `tests/test_ui_guards.py`, `tests/test_token_definitions.py`, `tests/test_design_tokens_a11y.py`, `tests/test_ui_ownership.py`, `tests/test_ui_control_inventory.py` and `tests/test_area_module_size.py`. No HTML-string sinks: build with `App.ui` factories and `el`.
- [ ] AC11. ruff passes. `make test-unit` passes. The `settings` browser lane and the edited browser files pass in Chromium. `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes.

## Verification Steps
- AC1, AC7: `.venv/bin/python -m pytest tests/test_settings_pages_static.py tests/test_nav_helper.py tests/test_gleepglorp_page.py tests/test_gleepglorp_guide.py -x --timeout 30 -q`, plus the edited browser files through `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh <files> -m browser -x --timeout 60`.
- AC2-AC6, AC9: `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/browser/test_flow_settings_startup.py -m browser -x --timeout 60`.
- AC8: `tests/test_gleepglorp_guide.py`.
- AC10: the guard files named above.
- AC11: `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane settings`, then the gate. Record the query and its `standard gate: capped: ...` line in the flight log.

## Implementation Guidance
1. **Page table and router first**, since every pin keys off them: `settings-pages.js` and `router.js`.
2. **The page file.**
   - Model `startup-page.js` on `about-page.js` (sortie 26) for the page shell (`App.admin.renderPage` with `intro`) and on `date-time-page.js` for the save-on-choice and `latest()` pattern.
   - Build the switch with `App.ui.toggle({label, testid, checked, onChange})`.
   - Return `{destroy()}` if the page registers any listener, as Appearance does.
3. **Error details.** Reuse the app's existing collapsed "Technical details" pattern (grep `Technical details` under `static/js/`). If it is a library factory, use it; if each area hand-builds it, follow the nearest admin precedent through `App.ui.disclosure` or the equivalent library control. Never hand-roll a new pattern.
4. **Registrations and pins** (AC7), then the guide (AC8), then the browser tests (AC9).
5. **Testids**: `startup-toggle`, `startup-help`, `startup-foot`, `startup-error`, `startup-unavailable`, and `admin-startup-heading` for the heading. Register them all in `docs/ui-testid-registry.md`.

## Edge Cases
- A second change while a `PUT` is pending: the switch is disabled while pending, so this cannot happen from the UI.
- The page is opened in a browser tab against the desktop app's own server: `GET` returns `supported: true`, and the switch works. That is the same machine and the same user, which is intended.
- Jump to's empty palette (cap 8) shows a different set once Startup sits second in General. Accepted, as in sortie 26. Update its test's expectation; do not change the cap.

## Citation Audit
Checked 2026-12-10 against the worktree at `304fc4cf`:
- `static/js/settings-pages.js` `PAGES` — eight rows, About fifth in General. Verified.
- `static/js/areas/admin.js:10` `GENERAL_SUBS: ['appearance', 'date-and-time', 'prompts', 'encryption', 'about']`; `:205-210` `GENERAL_RENDERERS` with `about: 'renderAboutPage'`. Verified.
- `static/js/router.js:17-20` comment table; `:99-103` `SECTIONS` rows. Verified.
- `static/js/areas/admin/system-page.js:24` `renderPage(container, title, headingId, sectionChildren, opts)` with `opts.intro` and `opts.actions`. Verified.
- `static/js/ui/choice.js:99-131` `App.ui.toggle` — `{el, control, setChecked, setDisabled}`; `onChange(checked)`; `setChecked` is silent. Verified.
- `static/js/areas/admin/date-time-page.js:22` `App.ui.util.latest()`; `:408-415` `save()` through `App.api.fetchJson(..., 'PUT')`. Verified.
- `tests/test_settings_pages_static.py:50`, `tests/test_nav_helper.py:59`, `evals/checks.py:374`, `scripts/ui_capture.py:1117-1119` — each names `about`. Verified.
- "Technical details" appears in `static/js/mcp-error.js`, `areas/admin/tools-editor.js`, `ui/visual-notice.js`, `ui/chart.js` and `areas/chat/transcript.js`. Verified.
