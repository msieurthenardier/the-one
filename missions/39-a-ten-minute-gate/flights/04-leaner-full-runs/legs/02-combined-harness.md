# Leg: combined-harness

**Status**: completed
**Flight**: [Leaner Full Runs](../flight.md)

## Objective

Make `load_harness` load the contract harness as one cached, escaped document (one
`set_content`, or one `goto` for the widget sink's http page) instead of about 50 separate
injections, and close both code legs on one both-engine full run.

## Context

- Flight DD3, and the planning probe (flight Context): Chromium 140 to 86 ms, WebKit 229 to
  160 ms a load, about 55 s of wall time per both-engine run. The probe's escaped document
  (`scratchpad/f4base/probe_harness.py::combined_doc`) is a working reference: it loaded with no
  page errors, the sentinel set, and 42 scripts (41 assets plus the sentinel).
- **Escaping is required.** `the_one/interfaces/web/static/js/ui/widget-frame.js` holds two
  `</script` sequences, inside string literals (`:439` `'<script>' + PRELUDE + '</script>'`).
  No harness asset contains `<!--` or `-->` today, and no CSS contains `</style`.
- Isolation is unchanged: `engine_page` still gives each test a new context
  (`tests/browser/_ui_engines.py:177`).
- Leg 1 (`engine-tiers`) lands first, uncommitted in the same tree. It adds
  `engines_from_env`, `ENGINE_HARNESS` (`scripts/test_map/rules.py`) and the `gate-release`
  target this leg's gate uses.
- **This leg's gate closes both code legs** (flight Technical Approach): one both-engine full
  run plus Chromium-only runs of the contracts lanes and `layout`.

## Inputs

- Leg 1 landed (status `landed` in its artifact, flight-log entry present).
- `tests/browser/_ui_engines.py::load_harness` (`:214`) as today: `set_content` of a blank page
  or `page.goto(url)`; then the `@layer` statement as the first style tag, each index CSS file
  by `add_style_tag(path=)`, `icons.js` and each `js/ui/` script by `add_script_tag(path=)`, then
  `#harness-root` appended to the body by `evaluate`.
- `tests/browser/_widget_sink.py:59-66`: the sink serves `/harness` (exact path match) as a blank
  document with `Content-Security-Policy: FRAME_POLICY`; any other path is counted in
  `sink.requests`.

## Outputs

- `tests/browser/_harness_doc.py` (new): the document builder, importing neither pytest nor
  Playwright, so `_widget_sink.py` (also imported by `scripts/widget_sink.py`) can use it.
- `tests/browser/_ui_engines.py`: `load_harness` uses the builder; the index-path helpers it
  uses move or are re-exported (check every importer).
- `tests/browser/_widget_sink.py`: `/harness` serves the combined document for the requested
  theme.
- `tests/browser/_widget_harness.py`: unchanged, or the minimal change the URL shape needs.
- `scripts/test_map/rules.py`: `tests/browser/_harness_doc.py` added to `ENGINE_HARNESS`.
- A unit test file for the builder (for example `tests/test_harness_doc.py`).
- Docs: `the_one/agents.md` where it describes the contract harness (find it by
  `load_harness`), one or two lines.

## Acceptance Criteria

1. [ ] **The builder.** `_harness_doc.harness_document(theme: str) -> str` returns, in order:
   `<!doctype html>`; `<head>` with the `@layer` order statement as the first `<style>`, then
   each index CSS file (index order) as an inline `<style>`; `<body>` starting with `icons.js`
   then each index `js/ui/` script (index order) as an inline `<script>`, each ending with a
   `//# sourceURL=<file name>` line; then a sentinel script setting
   `window.__harnessReady = true`; then `<div id="harness-root" data-theme="<theme>">` with
   the same inline `color: var(--fg); background: var(--bg)` style as today. It asserts
   `theme in ("dark", "light")`.
2. [ ] **Escaping.** Case-insensitive regex, not `str.replace`: in JS,
   `re.sub(r"</(script)", r"<\\/\1", s, flags=re.I)`; in CSS, the same for `style`. The builder
   raises a clear error if any asset contains `<!--` (only that; a `-->` such as `i-->0` is
   harmless without an open `<!--`), because `<\!--` is only a valid escape inside a JS string
   and no asset needs one today. A unit test checks, counting case-insensitively: the document
   has exactly one `</script>` per script (assets plus the sentinel); `widget-frame.js`'s
   content round-trips (the escaped text equals the source with only the `</script`
   replacements); the raise on an injected `<!--`, and a mixed-case `</SCRIPT` is escaped (by
   monkeypatching the asset list to temp files).
3. [ ] **Caching.** The asset lists are re-derived from `index.html` on every call (one small
   read). The theme-independent part (head plus inline assets, about 850 KiB) is cached once,
   keyed on `index.html`'s and every asset's `(path, st_mtime_ns)`; the themed `#harness-root`
   is spliced on per call. An edited asset or a new asset in `index.html` rebuilds it in the
   same process. Unit tests: touching a temp asset's mtime rebuilds; the dark and light
   documents differ only in the `data-theme` attribute.
4. [ ] **`load_harness(page, theme="dark", url=None)`** keeps its signature and all 220 call
   sites unchanged.
   - `url is None`: one `page.set_content(harness_document(theme))`.
   - `url` given: `load_harness` appends the theme itself
     (`url + ("&" if "?" in url else "?") + "theme=" + theme`) and does one `page.goto`; the
     sink serves the combined document at that URL (criterion 5). `_widget_harness.py` stays
     unchanged.
   - In both cases it listens for `pageerror` during the load and then asserts, in one
     `evaluate`, `window.__harnessReady === true && !!window.App && !!App.ui`. On failure the
     message includes the collected page errors. (The sentinel alone is not enough: each asset
     is its own script element, so a throwing asset still lets the sentinel run.)
   - The listener is removed after the load, so a test's own `pageerror` handling is unaffected.
5. [ ] **The widget sink** parses the request with `urllib.parse.urlsplit(self.path)`: when the
   path is `HARNESS_PATH`, it reads `theme` with `parse_qs` (dark when absent), serves
   `harness_document(theme)` with the same `Content-Type` and
   `Content-Security-Policy: FRAME_POLICY` headers, and never counts it in `sink.requests`; a
   theme other than dark or light gets a 400, also uncounted. The `sink.routes` check keeps
   running first on the full path. `harness_url` is unchanged (no query). `_widget_sink.py`
   imports the builder as `from browser._harness_doc import ...` (the same `browser.` package
   path `scripts/widget_sink.py:57` uses). `scripts/widget_sink.py` still imports and runs
   (`.venv/bin/python scripts/widget_sink.py --help` or its smallest no-network invocation).
   Confirm no test compares `location.href` with a hardcoded `.../harness`.
6. [ ] **`ENGINE_HARNESS`** (Leg 1's name in `scripts/test_map/rules.py`; re-check the symbol
   and its test file after Leg 1 lands) includes `tests/browser/_harness_doc.py`, with Leg 1's
   selector pins extended by one case for it, and Leg 1's "every non-glob entry exists" pin no
   longer excepting it.
7. [ ] **Probe re-check.** The Developer re-runs `scratchpad/f4base/probe_harness.py`'s timing
   loop against the real `load_harness` (a copy in the scratchpad that calls the new function,
   40 iterations per engine, quiet host if possible) and records median times in the flight log
   beside the planning probe's.
8. [ ] **The gate, for both code legs:**
   - `THE_ONE_TEST_NETNS=1 make test-unit` passes (skip count 15);
   - `THE_ONE_TEST_NETNS=1 TEST_TIMEOUT=3600 make gate-release` passes. It is FULL and both
     engines (the log's `PARALLEL_RESULT` line shows `engines=chromium,webkit`), and every
     `[app-pool]` line shows `fallbacks=0`;
   - the contracts lanes and `layout` pass Chromium-only:
     `THE_ONE_TEST_NETNS=1 THE_ONE_TEST_ENGINES=chromium PYTHON=.venv/bin/python bash
     scripts/run-tests.sh --lane contracts -x --timeout 60`, then the same for `--lane layout`.
     The logs show no `[webkit` ids.
   The flight log records the start load of each run, the `PARALLEL_RESULT` line, the lane
   walls of the contracts lanes and `layout`, and whether the run was quiet (start load below
   about 1.0 with no other test process), so the Flight Director can decide whether it doubles
   as a closing reading (DD6).
9. [ ] **Guards**: ruff check and format clean; `tests/test_python_module_size.py` passes.

## Verification Steps

- Criteria 1-3, 6: `.venv/bin/python -m pytest tests/test_harness_doc.py <Leg 1 selector test
  file> -x --timeout 60 -q`.
- Criterion 4-5: the `contracts-widget` lane in both engines is the real check (inside the
  gate); a quick pre-check is `THE_ONE_TEST_NETNS=1 THE_ONE_REQUIRE_WEBKIT=1
  PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane contracts-widget -x --timeout 60`
  before the full run.
- Criterion 7: the probe copy's output, pasted into the flight log.
- Criterion 8: the commands above, run in that order and never concurrently (unit first, then
  the full run, then the two Chromium-only lane runs). Run each in the background and wait for
  its completion notification.

## Implementation Guidance

1. **Builder module first**, with its unit tests. The builder owns `index_layer_statement`,
   `index_css_paths`, `index_ui_script_paths`, `INDEX_HTML` and `STATIC_DIR` (it must not import
   pytest or Playwright), and `_ui_engines.py` **must re-export all five**:
   `from browser._harness_doc import INDEX_HTML, STATIC_DIR, index_css_paths,
   index_layer_statement, index_ui_script_paths  # noqa: F401` (`canonical-import +
   convenience-re-export`, agents.md). Importers that must keep working unchanged:
   `STATIC_DIR` in `test_ui_editor_contract`, `test_ui_library_contract`,
   `test_ui_modal_contract`, `test_ui_focus_after_contract`, `test_ui_date_picker_contract`,
   `test_ui_api_errors`, `test_ui_time_contract`, `test_flow_admin_tool_config_fields`,
   `test_flow_studio_tool_override_fields`, and an inline import at
   `test_ui_search_list_contract.py:964`; `index_layer_statement` and `index_ui_script_paths` in
   `test_ui_rail_contract.py:12-15`, whose own `_load_components_only` loader
   (`:627-632`) stays untouched; and `tests/test_ui_engines_policy.py`'s imports. Unit tests
   import the builder the way `tests/test_ui_engines_policy.py` imports `_ui_engines`.
2. **`load_harness`** next. Keep the `pageerror` listener scoped (`page.on` then
   `page.remove_listener`).
3. **The sink.** Serve `harness_document(theme)` encoded UTF-8; compute `Content-Length` from the
   bytes. Keep the exact-path guard semantics for counting: only the harness path (with or
   without its query) is uncounted, as today.
4. **Quick checks** on `contracts-controls` and `contracts-widget`, both engines, before the
   full run.
5. **The gate** (criterion 8), then the flight log and leg status.

## Edge Cases

- **A test that calls `load_harness` twice on one page** (none found): `set_content` replaces
  the document, which today's sequence did too.
- **DOM dependence (checked at design review, no blocker):** `document.head` is only appended
  to; `document.styleSheets` users (`test_ui_button_toggle:261`, `test_ui_radio_group:216`)
  walk `cssRules`, same for inline styles; `document.body.innerHTML = ...` in
  `test_ui_confirm` and `test_ui_dialog_rule` wipes the in-body scripts after they ran, which
  is harmless; no asset uses `currentScript` or `document.scripts`; the `set_content` URL is
  `about:blank` as before; `FRAME_POLICY` has no `script-src` or `style-src`, so inline assets
  run under `goto`. Scripts move from `<head>` to the start of `<body>`, which nothing depends
  on.
- **Probe scripts added after load** (`tests/browser/_probe_mount_ui.js` via `add_script_tag`
  in `test_ui_library_contract`) work the same on the new document.
- **Only `pageerror` is collected, not `console.error`.** Intended: the old path surfaced a
  failing asset only through `add_script_tag`'s exception, which is a page error.
- **`add_script_tag(path=)` already appended a sourceURL**: the inline scripts keep one, so
  stack traces in test failures still name the file.
- **`page.set_content` waits for `load`** by default, as before; the sentinel check makes a
  half-parsed document fail.
- **The WebKit `set_content` of an 850 KiB document**: the probe ran it 40 times with no error.
- **A failing gate**: re-run a failed test in isolation (gate-flake triage). A failure that
  passes with the old loader (edit back temporarily, then forward) is this leg's defect.

## Files Affected

- `tests/browser/_harness_doc.py` (new), `tests/browser/_ui_engines.py`,
  `tests/browser/_widget_sink.py`, possibly `tests/browser/_widget_harness.py`
- `scripts/test_map/rules.py` (one path), Leg 1's selector test file (one case)
- `tests/test_harness_doc.py` (new)
- `the_one/agents.md` (one or two lines)

## Citation Audit

Checked against the working tree at `fd6f0b16` (Leg 1 edits `_ui_engines.py` and `rules.py`
first; the Developer re-checks those two citations after Leg 1 lands):

- `tests/browser/_ui_engines.py:214` `load_harness(page, theme="dark", url=None)`: the
  set_content or goto branch, `add_style_tag` per CSS, `add_script_tag(path=)` per script,
  `#harness-root` via `evaluate` — verified (re-check after Leg 1)
- `tests/browser/_ui_engines.py:177` `engine_page`: a new context per test — verified
- `tests/browser/_widget_sink.py:23` imports `FRAME_POLICY` from the app; `:26`
  `HARNESS_PATH = "/harness"`; `:59-66` serves a blank document with the CSP header; `:67-70`
  counts every other non-favicon path; `:123` `harness_url` — verified
- `tests/browser/_widget_harness.py:24` the only `url=` caller — verified
- `scripts/widget_sink.py:57` imports `browser._widget_sink` — verified
- Call shapes: 220 calls; `load_harness(page)` 98, `(engine_page)` 64, `(page, theme)` 18,
  `(engine_page, "dark")` 16, `(engine_page, theme)` 8, `(page, "dark")` 7, `(p)` 6,
  `(p, "dark")` 2, `(page, theme=theme, url=...)` 1 — verified by grep
- Assets: 8 CSS, 41 JS including `icons.js`; `</script` appears twice, only in
  `js/ui/widget-frame.js`; no `<!--`, `-->` or `</style` in any asset — verified by grep
- `scripts/test_map/rules.py` `ENGINE_HARNESS`: added by Leg 1 — re-check after Leg 1
