# Sortie: An About page

**Status**: completed

## Charter

### Outcome
Settings has an About page that shows which build of the app is running and where it lives, and copies those details in one click for a bug report.

### Why Now
The running version shows only in the CLI (`the-one --version`) and in the `/api/config` payload; nothing in the UI shows which build or data folder the operator is looking at (operator request, 2026-12-09: "add all the things").

### Success Criteria
- [ ] `#settings/about` shows the running version, and it equals `the_one.__version__`.
- [ ] The page also shows, each with its own test id: build (packaged or from source), Python version, operating system, SQLite version, database schema version, data folder, start time, address (host and port) and dev mode; plus links to the release notes for this version, the repository and the license.
- [ ] **Copy details** puts every fact (not the links) on the clipboard as plain `Label: value` lines.
- [ ] The page is in the Settings nav, Jump to, GleepGlorp's page awareness and the app guide, and every test that lists the Settings pages names it.

### Constraints
- Read-only: the page changes nothing and shows no secret (no key, token, credential, provider detail or environment variable).
- The facts come from a new credentialed `GET /api/about`; the boot-blocking `/api/config` keeps its shape.
- No platform prompt text changes (no GleepGlorp read tool or prompt change), so no eval run.
- Out of scope (operator, 2026-12-09): a "Run diagnostics" button that runs `the-one doctor` from the UI. Logged as a follow-up candidate.

### Approved mockup
Mockup version 1: https://claude.ai/artifact/SkAkgEWn9rMZ3E69QmBJD7 (private to the operator). **Approved as drawn** (operator, 2026-12-09); version 2 (same URL) moves About into the General group, after Encryption (operator, 2026-12-09), and is the reference. It is a layout and copy reference drawn in the app's tokens; the build uses the existing `App.ui` factories (`pageHeader` with an action, `section`, `facts`, `status`, `copyButton`). Its toggle shows the loaded state and the "details unavailable" state.

---

## Pre-Flight

### Objective
Add an eighth Settings page, About, as the last page of the **General** group. A new module `the_one/about.py` gathers the facts, and a new router `the_one/interfaces/web/about_api.py` serves them at `GET /api/about`. A new client file `static/js/areas/admin/about-page.js` renders them as four sections (Version, Runtime, Data, Project) under a page header whose action is **Copy details**. The page is registered in the page table, the router's `SECTIONS`, the admin area, GleepGlorp's page labels, the app guide, the eval route checker, the test-id registry and `the_one/agents.md`, and every test that pins the Settings page list is updated (DD9 lists them).

### Open Questions
- [x] What does the page show? → the charter's list (operator, 2026-12-09: charter agreed)
- [x] Run `the-one doctor` from the UI? → no, a follow-up (operator, 2026-12-09)
- [x] Which links? → release notes for this version, repository, license (operator, 2026-12-09)
- [x] Where in the nav? → the General group, after Encryption (operator, 2026-12-09, revising "own group, last"; DD1)
- [x] HAT? → yes, a short guided HAT leg (operator, 2026-12-09)
- [x] Mockup approved? → version 1 as drawn, then version 2 (About under General) with the spec (operator, 2026-12-09: "approved from my end")
- [x] Which address does the page show? → the socket the request arrived on, falling back to settings (Flight Director, design review; DD3)
- [x] Start time: process start or server ready? → when `the_one.about` is imported at app load, seconds before ready; good enough for a bug report, and `app.py` stays within its ceiling (Flight Director, design review; DD3)

### Design Decisions

**DD1. Placement: the fifth page of the General group, after Encryption, at `#settings/about`.**
- Operator, 2026-12-09 (revising an earlier "own group, last" answer): About goes under **General**. Jump to lists it as "Settings · General"; the Defaults for agents group stays last.
- Trade-off: About is not at the very bottom of the nav, where many apps put it.

**DD2. The facts come from a new `GET /api/about`, in its own router.**
- `the_one/interfaces/web/about_api.py` defines `router = APIRouter()` with one GET route, attached in `api.py` with `router.include_router(...)` after the GleepGlorp proposal routes, the way `secrets_api.py` and `routines_api.py` are. That adds about four lines to `api.py`, which sits at its ceiling in `tests/test_python_module_size.py::ALLOWANCE` (5048); the leg raises that ceiling by the lines it adds, with the reason in the comment.
- The route sits under the credential gate like every route except `/api/live`. It is GET-only and changes nothing.
- `/api/config` is unchanged: it blocks boot, and the page fetches its own facts when it opens.
- Trade-off: one more request on a page visit. The page shows the version from `App.config.version` at once, so a failed request still shows the version (DD7).

**DD3. `the_one/about.py` gathers the facts; the route only serializes them.**
- `async def gather_about(conn, address: tuple[str, int] | None) -> dict`. The route in `about_api.py` gets the connection through `api`'s module global (`_api.get_connection()`, the `secrets_api.py` pattern, so tests that patch `the_one.interfaces.web.api.get_connection` reach it) and the address from `request.scope.get("server")`. It returns:
  - `version`: `the_one.__version__`
  - `build`: `"packaged"` when `the_one.platform.env.is_frozen()`, else `"source"`
  - `python`: `platform.python_version()`
  - `os`: a short system string built from `platform.system()`, the full release and `platform.machine()` (for example `Linux 6.18.58.1-microsoft-standard-WSL2 (x86_64)`, keeping the WSL marker; `Windows 11 (AMD64)`; `macOS 15.1 (arm64)` through `platform.mac_ver()[0]`, falling back to `Darwin` and the kernel release when that is empty). Any exception falls back to `platform.system()` alone, so the OS string can never fail the route. The leg pins each rule, the empty `mac_ver` included, in a unit test per OS with `monkeypatch`.
  - The static facts (version, build, python, os, sqlite) are computed once, on the first request, in a worker thread (`asyncio.to_thread`) and cached: on Windows `platform` queries WMI, which can be slow. Nothing runs at import, so startup is unchanged.
  - `sqlite`: `sqlite3.sqlite_version` (the library the app links, the one chat search depends on)
  - `schema_version`: `SELECT MAX(version) FROM schema_version` on the passed connection, read with `async with conn.execute(...)` so the cursor is finalized (`db/connection.py` warns that an unfinalized statement pins the WAL snapshot); any read error gives `null`, and the rest still returns
  - `data_dir`: `str(settings.data_dir)`
  - `started_at`: an ISO-8601 UTC time captured when `the_one.about` is first imported (at app load, through `api.py` importing the router at its foot; seconds before the server is ready); no lifespan edit to `app.py`, which is also at its ceiling. Tests never assert it is near "now" (`shared_app()` is in-process and long-lived).
  - `host` and `port`: from the `address` argument, the socket the request arrived on. Only when it is `None` do they fall back to `settings.host` and `settings.port`. Reason: the browser-test harness launches `python -m uvicorn --port N` without `THE_ONE_PORT` (`tests/browser/_app_spawn.py:176-177`), so `settings.port` reads 8484 there; the desktop launcher (`shell.py:622`) and `the-one serve` agree either way.
  - `dev_mode`: `settings.dev_mode`
  - `links`: `{release_notes, repository, license}` (DD4)
- It imports without the web app, so a later CLI or GleepGlorp use needs no route.

**DD4. Links are built on the server from one constant.**
- `REPO_URL = "https://github.com/msieurthenardier/the-one"` in `the_one/about.py`, with a comment naming the other copies (`packaging/product.toml:10`, `the_one/llm/openrouter_provider.py:56`). The repository is public, so the links resolve for anyone.
- Releases are created as drafts (`release.yml`), and a branch that bumps the version ahead of its tag has no tag yet: in both cases the release-notes link is a 404 until the release is published. Accepted; the HAT knows.
- `release_notes`: `{REPO_URL}/releases/tag/v{version}` when the version is a plain `X.Y.Z` (the release workflow tags `v*`); for any other version, such as `X.Y.Z.devN`, `{REPO_URL}/releases`.
- `repository`: `REPO_URL`. `license`: `{"name": "MIT", "url": "{REPO_URL}/blob/main/LICENSE"}` (`pyproject.toml` `license = "MIT"`; `LICENSE` at the repo root).
- The client renders each as an `<a target="_blank" rel="noopener noreferrer">` gated by `App.safeUrl`, the pattern in `areas/studio/mcp-server-info.js::websiteValue`. In the desktop window pywebview hands a `_blank` link to the system browser (`the_one/agents.md` "Sign-in from the webview (sortie 04)"). The link's accessible name carries "(opens in your browser)" as the consent link does.

**DD5. Copy details copies the facts, not the links, as plain lines.**
- `App.ui.copyButton` (its `.el`, since `pageHeader`'s `actions` is one node) in the page header's actions, with `testid: 'about-copy'` and a `text` function that builds `Label: value` lines in page order from the loaded facts (Version through Database schema, as shown, the start time as shown in the operator's zone). The links are left out. The data folder is included: the operator copies on purpose and can edit before pasting. The HAT confirms this.
- The button's own "Copied" feedback and announcement (`ui/copy.js`) are used; no new status region.

**DD6. Rendering and code layout.**
- A new file `static/js/areas/admin/about-page.js` exports `App.admin.renderAboutPage(container)`, loaded by a `<script>` tag in `static/index.html` after `date-time-page.js`.
- The page goes through the General pages' shared `App.admin.renderPage(container, title, headingId, children)` (`system-page.js:22-28`), so its geometry matches the other General pages. `renderPage` gains an optional fifth `opts` argument `{intro, actions}` passed through to `App.ui.pageHeader`; the four existing callers are unchanged. That is the only growth in `system-page.js` (a few lines). The children are four `App.ui.section`s (Version, Runtime, Data, Project; `ui/editor.js:451`), each an `App.ui.facts` list with the `about-<fact>` ids as `valueTestid`. Paths and version strings use the facts list's `mono` option.
- `about-page.js` uses no class token another module owns in a string (`tests/test_ui_ownership.py` ratchet: no `page-title`, `ui-facts`, `editor-section`).
- `areas/admin.js` registers it in its General-page dispatch: `'about'` in `GENERAL_SUBS` and `about: 'renderAboutPage'` in `GENERAL_RENDERERS`. `serializeState`, `hydrateState` and `_refresh` key on `GENERAL_SUBS`; the leave guard ignores General pages, so About is never dirty. The literal label `'About'` must not appear in `admin.js`, `router.js` or `tools-page.js` code (`test_settings_pages_static.py::test_admin_and_router_hold_no_copy_of_the_labels`).
- The start time is shown through `App.time.formatDateTime` in the operator's zone, with the zone name after it, and re-renders on `App.time.onChange(paint, ownerEl)` with an owner element inside the page, so the listener drops when the page leaves (`time.js:93-96`), as the Encryption page does.
- A late response cannot repaint a page that has gone: a generation token plus an `isConnected` check, the Encryption page's pattern (`system-page.js:304-352`).
- No new `App.ui` control. `docs/ui-control-inventory.md`'s pageHeader row (line 105) adds About to its consumers through `renderPage`; the new test ids get rows in `docs/ui-testid-registry.md`, and its `settings-nav-` row (line 845) adds the `about` suffix.

**DD7. Failure states.**
- While the request is pending each value shows "…", as the Encryption page does, and Copy details is disabled, so it never copies "…".
- If `/api/about` fails, the page shows the version from `App.config.version`, hides the other sections and the Copy button, and shows `App.ui.status` (danger) "The app details are unavailable." (`about-error`), as drawn in the mockup.
- A `null` schema version shows "Unavailable" in its row only.

**DD8. GleepGlorp knows the page by name only.**
- `the_one/gleepglorp/page.py::SETTINGS_LABELS` gains `"about": "About"` (pinned to the page table by `tests/test_gleepglorp_page.py`). No read tool, prompt or tool-description change, so no eval run (CLAUDE.md "Prompt evals"). GleepGlorp answering "which version am I on" is a follow-up candidate.
- `evals/checks.py::_SETTINGS_SECTIONS` (a hand copy nothing pins) gains `about`, so an eval reply linking `#settings/about` is not scored as a bad route. It is check code, not prompt text: no eval run.
- The app guide: an About line in `guide/settings.md`'s General list and About in `guide/overview.md`'s list of General pages (line 33). Both are near `tests/test_gleepglorp_guide.py`'s 600-word cap per topic (settings.md 576, overview.md 599), so the leg trims other wording in the same files to fit.

**DD9. Test ids and tests.**
- Test ids: `about-page`, `about-copy`, `about-error`, one `about-<fact>` per value (`about-version`, `about-build`, `about-python`, `about-os`, `about-sqlite`, `about-schema-version`, `about-data-dir`, `about-started`, `about-address`, `about-dev-mode`) and `about-link-release-notes`, `about-link-repository`, `about-link-license`.
- Unit: `tests/test_about.py` for `gather_about` (each field, the release link for a plain and a dev version, the OS string per platform with the empty `mac_ver` and the exception fallbacks, the address fallback to settings when `None`, a schema read failure). The schema read runs on `tests/_schema_template.py::connect_template_memory()` and asserts `schema.CURRENT_VERSION` (never `ensure_schema`/`init_db` directly). The route's 200 and shape use `tests/_api_app.py::shared_app()`; its 401 without a credential follows `tests/test_encryption_status.py:70-86` (its own app with `CredentialGateMiddleware`), with a `tests/test_api_app_guard.py::ALLOWLIST` entry if that test imports the router.
- The router: `static/js/router.js` `SECTIONS` gains `{ dest: 'settings', area: 'admin', route: 'about', sub: 'about', create: false }` after the encryption row, and its header comment table (lines 15-21) the matching line; `test_settings_pages_static.py::test_router_settings_routes_equal_the_table_sections` pins it. The leg adds the page table row and this row first, since every pin keys off them.
- Page-list pins that fail without a change: `tests/test_settings_pages_static.py` (eight pages; the test name changes from "seven"), `tests/browser/_lists.py`, `tests/browser/test_flow_jump_to.py`, `tests/browser/test_flow_narrow_criteria.py`, `tests/browser/test_flow_admin_settings_nav.py` (`GROUPS`, the General list), `tests/browser/test_flow_keyboard.py` (`_SETTINGS_NAV_ORDER`), `tests/browser/test_router_core.py` where it lists sections, and `tests/test_gleepglorp_guide.py` through the guide lines.
- For consistency (nothing fails without them): `tests/browser/_nav.py::legacy_hash` and its rows in `tests/test_nav_helper.py`, `tests/browser/test_flow_gleepglorp_drawer_chat.py:802-810`, and the route lists in `scripts/ui_capture.py`.
- Docs: `the_one/agents.md` "Settings nav and pages" (the "three/four General pages" wording becomes five) and the `system-page.js` header comment.
- Browser: `tests/browser/test_flow_settings_about.py` (joins the `settings` lane by its `test_flow_settings_*` glob): open About from the nav; the version equals `__version__`; every fact id has text; links have `target=_blank`, `rel` with `noopener` and the expected `href`; **Copy details** shows its copied state; the error state with `/api/about` routed to a 500.
- Snapshot baselines are not used (user-global rule).

### Citation Audit

Verified against the working tree at `2383852d` (main).

| Citation | Status |
|---|---|
| `the_one/__init__.py::__version__` — the one release version string ("1.3.0") | verified |
| `the_one/interfaces/web/api.py::get_config` — `GET /api/config` returns `version`; `app.js` stores it as `App.config.version` at boot (`static/js/app.js:251-263`) | verified |
| `the_one/interfaces/web/api.py` — sub-routers attach with `router.include_router(...)` after the route declarations (`_routines_router`, `_secrets_router`, `_gleepglorp_proposals_router`) | verified |
| `tests/test_python_module_size.py::ALLOWANCE` — `interfaces/web/api.py: 5048` and `interfaces/web/app.py: 4067`, both at their current length | verified |
| `the_one/platform/env.py::is_frozen` — true under PyInstaller (`sys.frozen` or `sys._MEIPASS`) | verified |
| `the_one/db/schema.py::_get_version` — `SELECT MAX(version) FROM schema_version`, 0 when the table is missing (private; `about.py` runs its own query) | verified |
| `the_one/config.py::Settings` — `port: int = 8484`, `data_dir: Path`; `the_one/interfaces/desktop/shell.py:622` sets `settings.port = sel_port` | verified |
| `static/js/settings-pages.js::PAGES` — `{section, label, group}` rows read by the nav, router and Jump to | verified |
| `static/js/areas/admin.js` — `GENERAL_SUBS` and `GENERAL_RENDERERS` map a section to an `App.admin.render*Page` name | verified |
| `static/js/areas/admin.js:131-139` — nav groups are built from the table in order, one per distinct `group` | verified |
| `static/js/router.js:96-103` — the Settings `SECTIONS` rows `{dest, area, route, sub, create}`, pinned to the page table by `test_settings_pages_static.py` (design review) | verified |
| `static/js/areas/admin/system-page.js:22-28::renderPage` — `(container, title, headingId, sectionChildren)`, wraps in `admin-form` / `admin-system-section`, no actions slot (design review) | verified |
| `the_one/interfaces/web/secrets_api.py:158` — a sub-router reads the connection as `_api.get_connection()` so api-level patches reach it | verified |
| `tests/browser/_app_spawn.py:176-177` — browser tests launch uvicorn with `--port N` and no `THE_ONE_PORT` (design review) | verified (Architect) |
| `tests/_api_app.py` — `shared_app()` is a bare `FastAPI()` plus the router, no credential gate; `tests/test_encryption_status.py:70-86` adds the gate itself (design review) | verified (Architect) |
| `the_one/db/schema.py::CURRENT_VERSION` — 61 at `2383852d` | verified |
| `static/js/ui/page.js::App.ui.facts` — `{rows: [{label, value, mono, testid, valueTestid}], testid}` | verified |
| `static/js/ui/copy.js::App.ui.copyButton` — `text` may be a function; clipboard with an `execCommand` fallback | verified |
| `static/js/areas/studio/mcp-server-info.js::websiteValue` — `App.safeUrl`, then `<a target=_blank rel="noopener noreferrer">` | verified |
| `static/index.html:218-219` — the admin page scripts are loaded by tag (`system-page.js`, `date-time-page.js`) | verified |
| `the_one/gleepglorp/page.py::SETTINGS_LABELS` — copy of the page table, pinned by `tests/test_gleepglorp_page.py:33` | verified |
| `scripts/run-tests.sh::settings_all_pat` — `test_flow_settings_*` lands in the `settings` lane (minus the tools files) | verified |

### Prerequisites
- [x] Branch `sortie/26-an-about-page` in its own worktree (`.claude/worktrees/sortie-26-an-about-page`) from main `2383852d`, apart from the Mission 40 flight 2 work in the main checkout.
- [x] Mockup approved by the operator (2026-12-09); version 2 is the reference.
- [x] HAT: a scratch dev instance on port 8490 or higher with a scratch data folder under `$HOME`, started from the worktree's venv (re-checked at HAT time; CLAUDE.md "Behavior-test credential convention").

### Design Review
Cycle 1 (Architect, Opus, 2026-12-09): **approve with changes**, all incorporated:
- high: the address comes from the request's socket, not `settings.port`, which is wrong under the browser harness (DD3)
- high: the missing registrations and pins: `router.js` `SECTIONS`, `test_flow_admin_settings_nav.py`, `test_flow_keyboard.py`, `evals/checks.py`, the registry's `settings-nav-` row, plus the consistency set (DD8, DD9)
- medium: the 401 test follows `test_encryption_status.py`, since `shared_app()` has no credential gate (DD9)
- medium: `gather_about` takes the connection, read through `_api.get_connection()`; the test uses the schema template (DD3, DD9)
- medium: About goes through `App.admin.renderPage`, which gains an optional `{intro, actions}` (DD6)
- medium: the guide's 600-word cap; `overview.md` is named too (DD8)
- low: stale App-group text and citation dropped; the stale-response guard, the owned time listener and Copy disabled while pending (DD6, DD7); the OS string is cached, off the event loop, never fails, and keeps the full kernel release (DD3)

A second cycle was skipped: the fixes are precise and leave the structure (one router, one module, one page file, one leg) unchanged.

### Pre-Flight Checklist
- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete — every code-asserting design decision verified
- [x] Prerequisites verified (the HAT instance is re-checked at HAT time)
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach
One feature slice. Server first (`the_one/about.py`, `about_api.py`, the attach line in `api.py`, unit tests), then the client (page table row, `about-page.js`, the script tag, the admin registration), then the surrounding registrations (GleepGlorp labels, the guide, the test-id registry, `the_one/agents.md` "Settings nav and pages"), then the page-list pins and the browser flow. Gate: `make gate` (the unit tier plus the browser tests the change touches, which includes the `settings` lane files and the page-list pins).

### Checkpoints
- [x] `GET /api/about` returns every fact, with a credential only
- [x] `#settings/about` renders the four sections and Copy details
- [x] Nav, Jump to, router title, GleepGlorp label and guide name the page
- [ ] `make gate` green

### Adaptation Criteria

**Divert if**:
- A fact needs a new dependency, a subprocess or a schema change to read.

**Acceptable variations**:
- The exact OS string format and section titles (HAT may adjust).
- Placing the start-time capture elsewhere if import order makes the module time misleading, as long as `app.py` stays within its ceiling.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses.

- [x] `about-page` - `GET /api/about`, the About page, its registrations and every test that names the Settings pages
- [x] `hat` *(optional, operator opted in)* - Guided HAT on a scratch instance: the page in both themes and at a narrow width, the links, Copy details and the error state

---

## Post-Flight

### Completion Checklist
- [x] All legs completed
- [ ] Code merged
- [ ] Tests passing
- [ ] Documentation updated (`the_one/agents.md`, the app guide, `docs/ui-testid-registry.md`)

### Verification
`make gate` green on the branch. In the HAT, on a scratch instance: open Settings → General → About; the version matches `the-one --version`; every fact is filled; each link opens the right page in the system browser; Copy details pastes the facts; with the instance's `/api/about` failing (routed in the browser test, or described), the version still shows and the error line appears.
