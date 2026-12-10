# Leg: about-page

**Status**: completed
**Flight**: [An About page](../flight.md)

## Objective
Serve the app's facts at a credentialed, read-only `GET /api/about` and show them on a new Settings page, About (`#settings/about`, the fifth General page), with **Copy details**, registered everywhere the Settings pages are named.

## Context
- Flight design decisions DD1-DD9 in `../flight.md` are the spec; this leg implements all of them. Mockup version 2 (https://claude.ai/artifact/SkAkgEWn9rMZ3E69QmBJD7) is the layout and copy reference: sections Version, Runtime, Data, Project; labels "Version", "Build", "Release notes", "Started", "Address", "Dev mode", "Python", "Operating system", "SQLite", "Data folder", "Database schema", "Repository", "License"; intro "Which version of GleepGlorp AI is running, and where it keeps its data."; error "The app details are unavailable."
- The design review (flight.md "Design Review") already moved the address to the request socket, the connection to `_api.get_connection()`, and named every pin; this leg's guidance carries those.
- No prior legs. The branch is `sortie/26-an-about-page` in the worktree `/home/cprch/projects/the-one/.claude/worktrees/sortie-26-an-about-page`, which has its own `.venv` (built 2026-12-09 with `uv sync --all-extras --frozen`). All commands run from the worktree, with the worktree's `.venv`.

## Inputs
- Main at `2383852d` plus the sortie artifacts (`sorties/26-an-about-page/`).

## Outputs
- New: `the_one/about.py`, `the_one/interfaces/web/about_api.py`, `the_one/interfaces/web/static/js/areas/admin/about-page.js`, `tests/test_about.py`, `tests/browser/test_flow_settings_about.py`.
- Modified: see Files Affected.

## Acceptance Criteria
- [ ] AC1. `GET /api/about` with a credential returns 200 and exactly the keys `version, build, python, os, sqlite, schema_version, data_dir, started_at, host, port, dev_mode, links`; `links` is `{release_notes, repository, license: {name, url}}`. Without a credential it is 401. It is registered GET-only.
- [ ] AC2. `version` equals `the_one.__version__`; `build` is `"packaged"` when `the_one.platform.env.is_frozen()` is true, else `"source"`; `schema_version` is `the_one.db.schema.CURRENT_VERSION` on a template database and `null` when the read raises or `MAX` is NULL; `host`/`port` come from the request's socket only when it is a non-empty str host and an int port, and otherwise (absent, `("test", None)` under httpx's ASGI transport, a unix socket's `(path, None)`) fall back to `settings.host`/`settings.port`. `port` is always an int.
- [ ] AC3. `release_notes` is `{REPO_URL}/releases/tag/v{version}` for a plain `X.Y.Z` version and `{REPO_URL}/releases` for any other (for example `1.4.0.dev1`); `repository` is `REPO_URL`; `license` is `{"name": "MIT", "url": "{REPO_URL}/blob/main/LICENSE"}`.
- [ ] AC4. The OS string follows DD3 on Linux (full kernel release kept), Windows and macOS (`mac_ver()[0]`, falling back to `Darwin <release>` when empty); any exception while building it gives `platform.system()` alone. The static facts are computed once and off the event loop.
- [ ] AC5. `#settings/about` renders, under one `h1` "About" with the intro, the four sections with every fact in its `about-<fact>` element (`valueTestid`) and the three links (`about-link-release-notes`, `about-link-repository`, `about-link-license`) as `<a>` with `target="_blank"`, `rel` containing `noopener` and `noreferrer`, and an accessible "(opens in your browser)" suffix. The version shown equals `__version__`.
- [ ] AC6. **Copy details** (`about-copy`) is disabled until the facts load, then copies `Label: value` lines for every fact in page order, skipping exactly the three link rows (Release notes, Repository, License), and shows the control's own "Copied" feedback (the button text).
- [ ] AC7. When `/api/about` fails, the page shows the version from `App.config.version`, hides the other sections and the Copy button, and shows `about-error` "The app details are unavailable." A late response after leaving the page does not repaint it; the start-time listener is owned by an element in the page.
- [ ] AC8. About is the fifth link of the General group in the Settings nav, is listed by Jump to as "Settings · General" (found by a query; see step 5 on the empty list's cap), gives the router's announced label and document title "About", and GleepGlorp's page line reads `Settings › About`.
- [ ] AC9. Every place that names the Settings pages names About (Implementation Guidance step 5), and the app guide describes it within the 600-word cap.
- [ ] AC10. `THE_ONE_TEST_NETNS=1 make gate` passes, and the static JS/CSS guards pass.

## Verification Steps
- AC1-AC4: `.venv/bin/python -m pytest tests/test_about.py -x --timeout 30 -q`.
- AC5-AC8: `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh tests/browser/test_flow_settings_about.py -m browser -x --timeout 60`, plus the existing nav, Jump to, keyboard and router files named in step 5.
- AC9: `.venv/bin/python -m pytest tests/test_settings_pages_static.py tests/test_gleepglorp_page.py tests/test_gleepglorp_guide.py tests/test_nav_helper.py tests/test_api_app_guard.py -x --timeout 30 -q`; `grep -rn "knowledge-indexing" tests/ scripts/ evals/ docs/` shows no Settings list left without `about`.
- AC10: `THE_ONE_TEST_NETNS=1 make gate` (record its `standard gate: ...` selection line in the flight log); `.venv/bin/python -m pytest tests/test_ui_guards.py tests/test_token_definitions.py tests/test_design_tokens_a11y.py tests/test_ui_ownership.py tests/test_ui_control_inventory.py tests/test_area_module_size.py tests/test_python_module_size.py -x --timeout 60 -q`.

## Implementation Guidance

1. **Page table and router first** (every pin keys off them).
   - `static/js/settings-pages.js`: add `{ section: 'about', label: 'About', group: 'General' }` after the encryption row; update the header comment if it counts pages.
   - `static/js/router.js`: add `{ dest: 'settings', area: 'admin', route: 'about', sub: 'about', create: false }` after the encryption row in `SECTIONS`, and the matching line in the header comment table (lines 15-21).

2. **Server facts: `the_one/about.py`.**
   - `REPO_URL` constant with a comment naming its other copies (`packaging/product.toml:10`, `the_one/llm/openrouter_provider.py:56`).
   - `STARTED_AT` captured at import as an aware UTC datetime (ISO string in the payload).
   - A cached sync function for the static facts (version, build, python, os, sqlite), called through `asyncio.to_thread` on first use (for example `functools.cache` on the sync function; the async wrapper awaits `to_thread` only while the cache is cold, or simply always, since a cached call is cheap).
   - `_os_string()` per DD3, with try/except falling back to `platform.system()`.
   - `release_notes_url(version)`: a plain `X.Y.Z` (regex `^\d+\.\d+\.\d+$`) gets the tag URL, anything else the releases list.
   - Name the cached sync function (for example `_static_facts`) so tests can call `_static_facts.cache_clear()`.
   - `async def gather_about(conn, address)`: the schema read `async with conn.execute("SELECT MAX(version) FROM schema_version") as cur: row = await cur.fetchone()`; a `None` row or NULL value gives `None`, and any exception gives `None` (log at DEBUG, not WARNING: a missing table on a fresh read is not an operator problem). `address` is `(host: str, port: int)` or `None`; `gather_about` itself also falls back to settings when either part is missing or of the wrong type, so `port` is always an int.
   - Import-cheap: stdlib plus `the_one.config.settings` and `the_one.platform.env.is_frozen`; nothing heavy at import.

3. **The route: `the_one/interfaces/web/about_api.py`.**
   - `router = APIRouter()`; `@router.get("/about")`; module docstring like `secrets_api.py`'s (no prefix; `api.py` attaches it).
   - `conn = await _api.get_connection()`, where `_api` is a copy of `secrets_api.py`'s local `_ApiModule` proxy (a class whose `__getattr__` imports `the_one.interfaces.web.api` at call time, then `_api = _ApiModule()`, around lines 38-49). Copy it verbatim; never a top-level `from the_one.interfaces.web import api`, which breaks when `about_api` is imported first (the 401 test does that) because `api.py` imports its routers at its foot.
   - `address = request.scope.get("server")`; pass it on only when it is a 2-sequence whose host is a non-empty str and whose port is an int, else `None`.
   - Attach in `api.py` after the GleepGlorp proposals block (around `:5014-5021`), in the same commented style (import with `# noqa: E402`, then `router.include_router(...)`); raise `tests/test_python_module_size.py::ALLOWANCE["interfaces/web/api.py"]` by exactly the lines added, with the reason in a comment.

4. **The page: `static/js/areas/admin/about-page.js`** (new; IIFE, `'use strict'`, DOM APIs only, no HTML-string sink).
   - `system-page.js::renderPage` gains an optional fifth argument `opts` (`{intro, actions}`) passed to `App.ui.pageHeader`; existing callers unchanged. Update its header comment ("three General pages") and export.
   - `App.admin.renderAboutPage(container)`: `renderPage(container, 'About', <headingId>, children, {intro, actions: copy.el})`. Children: four `App.ui.section`s (`ui/editor.js:451`: `title`, `children`, `testid`), each holding one `App.ui.facts` list (`valueTestid` per fact, `mono` for version strings, the data folder, the address and the schema).
   - Rows: the three links are `App.ui.facts` rows in their sections (Release notes in Version; Repository and License in Project) whose value is an `<a>` node, with the `about-link-*` testid on the link and no `valueTestid`. Copy skips exactly these three rows.
   - `App.ui.copyButton` returns `{el, button}` and has no disabled option: disable with `copy.button.disabled = true/false`, hide with `copy.el.hidden = true` (the global `[hidden]` rule in `base.css` wins over `.ui-copy`'s display).
   - Pending: each value "…", Copy disabled. Loaded: fill values; Build shows "Packaged" or "From source"; Dev mode "On"/"Off"; schema `null` shows "Unavailable"; Started through `App.time.formatDateTime(iso)` plus `App.time.zone()` in parentheses (the zone key: an IANA name or an offset), re-painted by `App.time.onChange(paint, ownerEl)` with `ownerEl` inside the page.
   - Links: `App.safeUrl(url)`; when safe, `<a href target="_blank" rel="noopener noreferrer">` with the visible text (release notes: "What's new in {version}", or "All releases" for a non-tag version; repository: the URL without `https://`; license: "MIT") plus a visually hidden " (opens in your browser)" span (reuse the existing visually-hidden class; do not mint a new owned token); unsafe renders the text inert.
   - Stale guard: a generation counter and `container.isConnected` (or an element's) check before painting, as `system-page.js:304-352`.
   - Failure: the Version section shows `App.config.version` only; the other three sections and Copy are hidden; `App.ui.status({state: 'danger', text: 'The app details are unavailable.', live: 'off'})` with `about-error`.
   - Copy text: the facts in page order, `Label: value`, joined by `\n`, as displayed (the start time as shown).
   - `static/index.html`: a `<script>` tag for `about-page.js` after `date-time-page.js`.
   - `areas/admin.js`: `'about'` in `GENERAL_SUBS` and `about: 'renderAboutPage'` in `GENERAL_RENDERERS`. Never the literal `'About'` in `admin.js`, `router.js` or `tools-page.js`.
   - No owned class token from another module in a string (`tests/test_ui_ownership.py`). If the page needs CSS, add it to `admin.css` under an `about-` prefix.

5. **Every place that names the Settings pages.**
   - Required: `tests/test_settings_pages_static.py:43-52` (eight pages; rename the "seven" test), `tests/browser/_lists.py:251::SETTINGS_PAGE_TITLES` (the new browser test's helpers need it), `tests/browser/test_flow_jump_to.py:50-58` (the row) and the cap fix below, `tests/browser/test_flow_admin_settings_nav.py:43::GROUPS` (General), `tests/browser/test_flow_keyboard.py:202-210::_SETTINGS_NAV_ORDER`, `the_one/gleepglorp/page.py:44-52::SETTINGS_LABELS`, `evals/checks.py:368-376::_SETTINGS_SECTIONS` together with `tests/browser/_nav.py` (`tests/test_evals_gleepglorp_checks.py` holds a parity test between them): in `_nav.py` add `about` wherever it lists Settings sections (`legacy_hash`'s allow-tuple at `:219`, the header route table near `:41` as `settings/about -> #admin/about`, and any hard-coded list in `canonical`/`new_hash`), plus the matching row in `tests/test_nav_helper.py` (near `:58`).
   - **Jump to's cap.** `test_flow_jump_to.py:746-754::test_an_empty_install_lists_new_chat_and_the_settings_pages` asserts New chat plus every Settings page "at the empty mix's cap of 8". With About that is 9 against `App.jumpTo.CAP` = 8, so the empty list shows New chat plus the first seven pages and Knowledge indexing drops off (still found by typing). This is accepted (Flight Director, leg design review: the cap is an existing rule and the page is one query away). Change the test to assert the capped list (`SETTINGS_PAGES[:7]`) and fix its comment; the `inp.fill("settings")` check (~`:726`) lands exactly on the cap: update its "Seven pages" comment and confirm nothing else matches "settings".
   - Recommended (no failure without them, but they keep coverage whole): `tests/browser/test_flow_narrow_criteria.py:210::SETTINGS_PAGES` (puts About under the narrow-window criteria in both engines), `tests/browser/test_router_core.py:106` and `:419` (round-trip samples), `tests/browser/test_flow_gleepglorp_drawer_chat.py:802-810`, `scripts/ui_capture.py` (~`:1097`) route lists.
   - Grep to be sure: `grep -rn "'encryption'\|\"encryption\"" tests/ scripts/ evals/ the_one/ docs/` and check each hit that lists Settings pages.

6. **Docs.**
   - `the_one/gleepglorp/guide/settings.md`: an About bullet in the General list ("[About](#settings/about): ..."), and `guide/overview.md` line 33 adds **About**. `settings.md` is at 576 words and `overview.md` at 599 against the 600-token cap (`tests/test_gleepglorp_guide.py` counts `\S+`), so both need a trim elsewhere in the same file, without dropping facts. The guide text names no code (no `App.*`, no endpoint, nothing the test's internal-name check refuses); it says what the page shows and that **Copy details** copies it for a bug report.
   - `docs/ui-testid-registry.md`: rows for every new test id; the `settings-nav-` row (around line 845) adds `about`.
   - `docs/ui-control-inventory.md`: the pageHeader row (around line 105) adds About to its consumers through `renderPage`.
   - `the_one/agents.md` "Settings nav and pages": the General split now has five pages; a short "About page (sortie 26)" bullet: the route, `the_one/about.py`, the address and start-time rules, the release link rule, Copy details, the tests.
   - `SECURITY-MODEL.md`: optional one line that `/api/about` returns the data folder to a credential holder (the 422 messages already do); add it if the document lists read routes that return host paths.

7. **Tests.**
   - `tests/test_about.py` (unit): each field; release links for `1.3.0` and `1.4.0.dev1`; the OS string on Linux, Windows, macOS with `mac_ver` empty, and an exception, through `monkeypatch` of `platform` functions (`_static_facts.cache_clear()` around each); the address as `("127.0.0.1", 8491)`, `None`, `("test", None)` and `("/run/x.sock", None)`, the last three falling back to settings; schema on `tests/_schema_template.py::connect_template_memory()` equals `CURRENT_VERSION`, and a connection whose `execute` raises gives `None`.
   - The route: build a small app, `FastAPI()` plus `CredentialGateMiddleware` plus `app.include_router(about_api.router, prefix="/api")`, the way `tests/test_encryption_status.py:70-86` adds the gate. Through it: 401 without a credential, 200 with one (the key set, `port` an int), POST 405, and the router has exactly one route. This shape does not match `tests/test_api_app_guard.py`'s patterns (`include_router(router)` / `api_router`), so add no ALLOWLIST entry unless the guard flags the file (a stale entry fails `test_allowlist_entries_still_build_an_app`); run the guard to confirm.
   - `tests/browser/test_flow_settings_about.py` (settings lane by its glob): navigate through `tests/browser/_nav.py` / `_lists.py` helpers; the nav link order; `h1`; each fact id non-empty and not "…"; the version equals `__version__`; the address port equals the test server's port (`urlsplit(app_clean).port`; `app_clean` yields the base URL, `tests/browser/conftest.py:151`); link attributes and hrefs; Copy enabled after load and its button text reads "Copied" after a press (not the clipboard); the failure state via `page.route("**/api/about", ...)` returning 500 (version shown, `about-error` visible, sections and Copy hidden). No snapshot baselines.
   - Never assert `started_at` is near "now" in `shared_app()` tests.

## Edge Cases
- **Dev version** (`X.Y.Z.devN`): release link goes to the releases list; the link text says "All releases".
- **Draft release or a version ahead of its tag**: the tag link 404s; accepted (flight DD4).
- **Schema read fails** (locked or missing table): `null`, shown as "Unavailable"; the route still 200.
- **No usable socket in scope** (httpx's ASGI transport gives `("test", None)`, a unix socket `(path, None)`): fall back to settings.
- **Wildcard or IPv6 bind**: the socket reports the address the client used; an IPv6 host is shown in brackets (`[::1]:8484`).
- **Navigating away mid-request**: the late response is dropped by the generation and `isConnected` check.
- **Time-zone change while the page is open**: the start time re-paints through `App.time.onChange`.
- **Narrow window**: the facts list's own narrow rules apply; nothing new.

## Files Affected
- `the_one/about.py` - new: facts, links, start time
- `the_one/interfaces/web/about_api.py` - new: `GET /api/about`
- `the_one/interfaces/web/api.py` - attach the router
- `tests/test_python_module_size.py` - raise the `api.py` ceiling by the lines added
- `the_one/interfaces/web/static/js/settings-pages.js` - the About row
- `the_one/interfaces/web/static/js/router.js` - the `SECTIONS` row and header comment
- `the_one/interfaces/web/static/js/areas/admin.js` - `GENERAL_SUBS`, `GENERAL_RENDERERS`
- `the_one/interfaces/web/static/js/areas/admin/system-page.js` - `renderPage` optional `opts`; header comment
- `the_one/interfaces/web/static/js/areas/admin/about-page.js` - new: the page
- `the_one/interfaces/web/static/index.html` - script tag
- `the_one/interfaces/web/static/css/admin.css` - only if the page needs styles
- `the_one/gleepglorp/page.py` - `SETTINGS_LABELS`
- `the_one/gleepglorp/guide/settings.md`, `the_one/gleepglorp/guide/overview.md` - About
- `evals/checks.py` - `_SETTINGS_SECTIONS`
- `docs/ui-testid-registry.md`, `docs/ui-control-inventory.md`, `the_one/agents.md` (and optionally `SECURITY-MODEL.md`)
- `tests/test_about.py`, `tests/browser/test_flow_settings_about.py` - new
- `tests/test_settings_pages_static.py`, `tests/browser/_lists.py`, `tests/browser/test_flow_jump_to.py`, `tests/browser/test_flow_narrow_criteria.py`, `tests/browser/test_flow_admin_settings_nav.py`, `tests/browser/test_flow_keyboard.py`, `tests/browser/test_router_core.py`, `tests/browser/_nav.py`, `tests/test_nav_helper.py`, `tests/browser/test_flow_gleepglorp_drawer_chat.py`, `scripts/ui_capture.py`

## Design Review
Developer (Sonnet), 2026-12-09: **approve with changes**, all incorporated: Jump to's empty-list cap (accepted, test updated: step 5); the socket address can carry a `None` port (validated, fallback: AC2, step 3); the `_ApiModule` proxy copied verbatim (step 3); the route tests go through a small gated app, no ALLOWLIST entry (step 7); the guide budgets and the no-code-names rule (step 6); the pin list reclassified, `_nav.py` and its parity test with `evals/checks.py` (step 5); the copy button's `{el, button}` handles, link rows as facts rows, the cache name, the zone key. Questions answered: the links are facts rows; `port` is always an int. A second review was skipped: precise, non-structural fixes.

## Citation Audit
Checked against the worktree at `2383852d` on 2026-12-09.
- `static/js/router.js:96-103` - the Settings `SECTIONS` rows, encryption then tools - verified
- `evals/checks.py:368-376::_SETTINGS_SECTIONS` - seven sections, no about - verified
- `guide/overview.md:33` - "**Appearance**, **Date and time**, **Prompts** and **Encryption**." - verified
- `tests/browser/test_flow_admin_settings_nav.py:41-45::GROUPS` - General list of four - verified
- `tests/browser/test_flow_keyboard.py:202-210::_SETTINGS_NAV_ORDER` - seven sections - verified
- `tests/test_api_app_guard.py::ALLOWLIST` - `test_encryption_status.py` listed for adding the credential gate - verified
- `the_one/interfaces/web/secrets_api.py:158` - `conn = await _api.get_connection()` - verified
- `the_one/db/schema.py::CURRENT_VERSION` - 61 - verified
- `tests/test_makefile_verify_serving.py` - the admin asset list is derived from disk, so `about-page.js` needs no Makefile edit - verified
- `tests/test_index_asset_cache_busting.py` - checks refs are unique and versioned, no fixed script count - verified
- `system-page.js:22-28::renderPage`, `:304-352` (Encryption stale guard and `App.time.onChange` owner), `ui/editor.js:451::App.ui.section`, `ui/page.js::App.ui.facts`, `ui/copy.js::App.ui.copyButton`, `app.js::App.safeUrl` - verified by the flight design review (Architect, 2026-12-09)

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
