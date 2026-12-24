# ruff: noqa: E501  (inline JS snippets are evaluated verbatim)
"""The MCP server page's connection line in Chromium and WebKit (sortie 36).

``areas/studio/mcp-connection-status.js`` mounted on the disk harness, with a fetch the test
answers: the line, how a sign-in starts and ends, and the disabled Reconnect with its note. The flows against the real app are Chromium only
(``test_flow_studio_mcp_editor_status.py``, ``_reconnect.py``).
"""

from __future__ import annotations

import pytest
from browser._ui_engines import STATIC_DIR, load_harness
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

_SCRIPTS = (
    "time.js",
    "mcp-error.js",
    "focus-after.js",
    "store.js",
    "areas/studio/mcp-editor-lifecycle.js",
    "areas/studio/mcp-editor-shared.js",
    "areas/studio/mcp-oauth-consent.js",
    "areas/studio/mcp-connection-status.js",
)

_MOUNT = """(source) => {
  window.__hold = {dirty: false, saving: false};
  window.__tools = 'unset';
  window.__source = source;
  window.__stored = JSON.parse(JSON.stringify(source));
  window.fetch = (url, init) => {
    const method = (init && init.method) || 'GET';
    if (method === 'GET') {
      window.__gets = (window.__gets || 0) + 1;
      return Promise.resolve(new Response(JSON.stringify(window.__stored)));
    }
    return new Promise((resolve, reject) => {
      window.__answer = body => resolve(new Response(JSON.stringify(body)));
      window.__fail = kind => kind === 'network' ? reject(new TypeError('Failed to fetch'))
        : resolve(new Response('Internal Server Error', {status: 500}));
    });
  };
  const mount = window.__mount = App.studio.mcpEditor.lifecycle.createMount();
  window.__line = App.studio.mcpEditor.connectionStatus.create({
    mount: mount, getSource: () => window.__source, getHold: () => window.__hold,
    serverInfo: {update() {}, setTools(t) { window.__tools = t; }}
  });
  const area = document.createElement('div');
  area.className = 'area-studio';
  area.appendChild(window.__line.el);
  document.getElementById('harness-root').appendChild(area);
}"""

_SOURCE = {"id": "s1", "name": "Docs", "type": "streamable-http", "config": {}}

_LINE = '[data-testid="mcp-connection-status"]'
_RECONNECT = '[data-testid="mcp-reconnect-btn"]'


def _mount(page: Page, **source) -> None:  # noqa: ANN003
    load_harness(page)
    for name in _SCRIPTS:
        page.add_script_tag(path=str(STATIC_DIR / "js" / name))
    page.evaluate(_MOUNT, {**_SOURCE, **source})


def test_the_line_goes_from_connecting_to_the_result(engine_page: Page) -> None:
    page = engine_page
    _mount(page)
    line = page.locator(_LINE)
    expect(line).to_have_text("Not connected")
    expect(line).to_have_attribute("role", "status")
    page.locator(_RECONNECT).focus()
    page.keyboard.press("Enter")
    expect(line).to_have_text("Connecting…")
    expect(page.locator(_RECONNECT)).to_be_disabled()
    page.evaluate(
        """() => {
          const at = Date.now() / 1000;
          __stored.config = {_cache: {tools: [{name: 'echo'}], last_updated: at,
            last_check: {status: 'ok', at: at}}};
          __answer({status: 'ok', tools: [{name: 'echo'}]});
        }"""
    )
    expect(line).to_contain_text("Connected · checked")
    expect(page.locator(_RECONNECT)).to_be_enabled()
    expect(page.locator(_RECONNECT)).to_be_focused()
    assert page.evaluate("() => window.__tools") == [{"name": "echo"}]


_ERROR = '[data-testid="mcp-connection-error"]'
_AREA = '[data-testid="mcp-connection-result"]'
_LINK = '[data-testid="mcp-consent-link-open"]'

# The server asks for a sign-in at an address of its own for every check. The stored record is
# the real one: the app is registered (`oauth_active`), with no token.
_ASK = """n => {
  __stored.oauth_active = true;
  __stored.config = {_cache: {last_check: {status: 'auth_required', at: 1}}};
  __answer({status: 'auth_required', sign_in_id: 'sign-in-' + n,
    consent_url: 'https://idp.example.com/authorize?n=' + n});
}"""
# Every text the line and the area say, in order: what a screen reader would announce.
_SAID = """() => {
  window.__said = [];
  const area = document.querySelector('[data-testid="mcp-connection-result"]');
  const line = document.querySelector('[data-testid="mcp-connection-status"]');
  new MutationObserver(() => {
    const status = area.querySelector('[role="status"], [role="alert"]');
    if (status && status.textContent) __said.push(status.textContent);
  }).observe(area, {childList: true, subtree: true, characterData: true});
  new MutationObserver(() => __said.push(line.textContent))
    .observe(line, {childList: true, subtree: true, characterData: true});
}"""


def _await_sign_in(page: Page, popup: str = "null") -> None:
    """Reconnect with the keyboard, up to the sign-in block. ``popup``: what window.open gives."""
    page.clock.install()
    _mount(page)
    page.evaluate(
        f"""() => {{
          window.__urls = [];
          window.__popup = {popup};
          window.open = url => {{ __urls.push(url); return window.__popup; }};
        }}"""
    )
    page.evaluate(_SAID)
    page.locator(_RECONNECT).focus()
    page.keyboard.press("Enter")
    page.evaluate(_ASK, 1)
    expect(page.locator(_LINK)).to_be_focused()
    page.clock.run_for(100)
    expect(page.locator(_AREA)).to_contain_text("Waiting for sign-in…")


_POPUP = "{closed: false, close() { this.closed = true; }}"


def _report(page: Page, **result: str) -> None:
    """The callback page's message."""
    page.evaluate(
        "d => window.postMessage({type: 'mcp-oauth-result', ...d}, '*')",
        {"status": "failed", **result},
    )


_RAW = '[data-testid="mcp-error-raw"]'


def _expect_cancelled(page: Page, why: str = "") -> None:
    area = page.locator(_AREA)
    expect(area.locator('[role="status"]')).to_have_text("Sign-in was cancelled.")
    expect(area.locator("> *")).to_have_count(2 if why else 1)
    if why:
        expect(area.locator("summary")).to_have_text("Technical details")
        expect(area.locator(_RAW)).to_be_hidden()
        expect(area.locator(_RAW)).to_have_text(why)
    expect(page.locator(_LINE)).to_have_text("Sign-in needed")
    expect(page.locator(_LINK)).to_have_count(0)
    expect(page.locator(f"{_AREA} button")).to_have_count(0)
    expect(page.locator(_ERROR)).to_have_count(0)
    assert area.evaluate(
        "a => getComputedStyle(a.firstElementChild).color === getComputedStyle(a).color"
    )
    expect(page.locator(_RECONNECT)).to_be_enabled()
    expect(page.locator(_RECONNECT)).to_be_focused()


def test_after_a_save_the_line_asks_and_reconnect_opens_the_window(engine_page: Page) -> None:
    page = engine_page
    _mount(page)
    page.evaluate(
        """() => {
          window.__opens = 0;
          window.open = () => { __opens += 1; return null; };
          __line.reconnect({noAutoPopup: true});
        }"""
    )
    page.evaluate(_ASK, 1)
    expect(page.locator(_LINE)).to_have_text("Sign-in needed")
    expect(page.locator(".mcp-connection-state button:visible")).to_have_text(["Reconnect"])
    expect(page.locator(_AREA)).to_be_hidden()
    assert page.evaluate("() => window.__opens") == 0
    page.locator(_RECONNECT).focus()
    page.keyboard.press("Enter")
    page.evaluate(_ASK, 2)
    expect(page.locator(_LINK)).to_be_focused()
    assert page.evaluate("() => window.__opens") == 1


def test_a_cancelled_sign_in_is_no_error_and_reconnect_starts_a_fresh_one(
    engine_page: Page,
) -> None:
    page = engine_page
    _await_sign_in(page, _POPUP)
    _report(page, error="access_denied")
    _expect_cancelled(page)
    assert page.evaluate("() => __popup.closed")
    page.clock.run_for(5000)
    said = page.evaluate("() => window.__said")
    assert said == [
        "Connecting…",
        "Sign-in needed",
        "Waiting for sign-in…",
        "Sign-in was cancelled.",
    ]

    page.evaluate(f"() => {{ window.__popup = {_POPUP}; }}")
    page.keyboard.press("Enter")
    expect(page.locator(_AREA)).to_be_hidden()
    page.evaluate(_ASK, 2)
    expect(page.locator(_LINK)).to_have_attribute("href", "https://idp.example.com/authorize?n=2")
    assert page.evaluate("() => window.__urls") == [
        "https://idp.example.com/authorize?n=1",
        "https://idp.example.com/authorize?n=2",
    ]


def test_a_refusal_by_the_service_shows_its_reason_as_text(engine_page: Page) -> None:
    """Some services answer access_denied for a rule of their own, and say why."""
    page = engine_page
    _await_sign_in(page, _POPUP)
    page.evaluate("() => { __stored.cancelled_sign_in_id = 'sign-in-1'; }")
    page.clock.run_for(600)  # the poll knows first; the message brings the reason
    why = "<img src=x onerror='window.__ran = 1'> Not in the allowed group. "
    _report(page, error="access_denied", description=why + "x" * 600)
    _expect_cancelled(page, (why + "x" * 600)[:500] + "…")
    assert page.locator(f"{_AREA} img").count() == 0
    said = page.evaluate("() => window.__said")
    assert said[-1] == "Sign-in was cancelled."


# ── No window handle, no message: the desktop app signs in through the system browser ──


def test_reconnect_starts_over_while_a_sign_in_without_a_window_waits(engine_page: Page) -> None:
    page = engine_page
    _await_sign_in(page)
    button = page.locator(_RECONNECT)
    expect(button).to_be_enabled()
    button.click()
    expect(page.locator(_LINE)).to_have_text("Connecting…")
    expect(button).to_be_disabled()  # a check holds it
    expect(page.locator(_AREA)).to_be_hidden()
    page.evaluate(_ASK, 2)
    expect(page.locator(_LINK)).to_have_attribute("href", "https://idp.example.com/authorize?n=2")
    expect(button).to_be_enabled()
    # The first sign-in is cancelled in its old tab: that is not this one.
    page.evaluate("() => { __stored.cancelled_sign_in_id = 'sign-in-1'; }")
    page.clock.run_for(5000)
    expect(page.locator(_AREA)).to_contain_text("Waiting for sign-in…")


def test_a_cancel_without_a_window_is_learned_from_the_poll(engine_page: Page) -> None:
    page = engine_page
    _await_sign_in(page)
    page.evaluate("() => { __stored.cancelled_sign_in_id = 'sign-in-1'; }")
    page.clock.run_for(1600)
    _expect_cancelled(page)
    gets = page.evaluate("() => window.__gets")
    page.clock.run_for(30_000)
    assert page.evaluate("() => window.__gets") == gets  # no token can come any more


def test_an_answer_without_a_sign_in_id_is_no_cancel(engine_page: Page) -> None:
    page = engine_page
    page.clock.install()
    _mount(page)
    page.evaluate("() => { window.open = () => null; __line.reconnect({}); }")
    page.evaluate("() => __answer({status: 'auth_required', consent_url: 'https://idp.test/a'})")
    expect(page.locator(_LINK)).to_be_visible()
    page.clock.run_for(5000)
    expect(page.locator(_AREA)).to_contain_text("Waiting for sign-in…")


@pytest.mark.parametrize("ending", ["reconnect", "sign-out", "leave", "cancelled"])
def test_the_late_watch_stops(engine_page: Page, ending: str) -> None:
    page = engine_page
    _await_sign_in(page, _POPUP)
    page.evaluate("() => { __popup.closed = true; }")
    page.clock.run_for(3500)
    _expect_cancelled(page)
    gets = page.evaluate("() => window.__gets")
    page.clock.run_for(10_000)
    assert page.evaluate("() => window.__gets") >= gets + 4  # the watch runs (the control)

    if ending == "reconnect":
        page.locator(_RECONNECT).click()
        expect(page.locator(_LINE)).to_have_text("Connecting…")
    elif ending == "sign-out":
        # The page still shows an older sign-in.
        page.evaluate("() => { __source.has_access_token = true; __line.render(); }")
        page.evaluate("() => { delete __stored.config._cache; __stored.oauth_active = false; }")
        page.locator('[data-testid="mcp-sign-out-btn"]').click()
        page.locator('[data-testid="mcp-sign-out-btn"]').click()
        page.evaluate("() => __answer({})")
        expect(page.locator(_LINE)).to_have_text("Not connected")
    elif ending == "leave":
        page.evaluate("() => __mount.destroy()")
    else:
        page.evaluate("() => { __stored.cancelled_sign_in_id = 'sign-in-1'; }")
        page.clock.run_for(4500)
    page.evaluate(
        "() => { window.__posts = 0; const f = window.fetch; window.fetch = (u, i) => {"
        " if (i && i.method === 'POST') __posts += 1; return f(u, i); }; }"
    )
    gets = page.evaluate("() => window.__gets")
    page.evaluate("() => { __stored.has_access_token = true; }")
    page.clock.run_for(30_000)
    assert page.evaluate("() => [window.__gets, window.__posts]") == [gets, 0]


@pytest.mark.parametrize("late", [False, True])
def test_only_a_sign_in_that_finishes_in_time_may_move_the_focus(
    engine_page: Page, late: bool
) -> None:
    page = engine_page
    _await_sign_in(page, _POPUP)
    if late:
        page.evaluate("() => { __popup.closed = true; }")
        page.clock.run_for(3500)
        _expect_cancelled(page)
    page.evaluate("() => { document.activeElement.blur(); __stored.has_access_token = true; }")
    page.clock.run_for(2500)
    expect(page.locator(_LINE)).to_have_text("Connecting…")
    page.evaluate("() => __answer({status: 'ok', tools: [{name: 'echo'}]})")
    expect(page.locator(_RECONNECT)).to_be_enabled()
    page.clock.run_for(100)
    if late:
        assert page.evaluate("() => document.activeElement === document.body")
    else:
        expect(page.locator(_RECONNECT)).to_be_focused()


def test_a_closed_window_ends_as_cancelled_and_a_late_sign_in_still_connects(
    engine_page: Page,
) -> None:
    page = engine_page
    _await_sign_in(page, _POPUP)
    page.evaluate("() => { __popup.closed = true; }")
    page.clock.run_for(1500)
    expect(page.locator(_LINK)).to_be_visible()  # a success closes the window too
    page.clock.run_for(2000)
    _expect_cancelled(page)
    page.clock.run_for(200_000)
    _expect_cancelled(page)
    said = page.evaluate("() => window.__said")
    assert said.count("Sign-in was cancelled.") == 1
    assert said.count("Waiting for sign-in…") == 1

    page.evaluate("() => { __stored.has_access_token = true; }")
    page.clock.run_for(2500)
    expect(page.locator(_LINE)).to_have_text("Connecting…")
    page.evaluate("() => __answer({status: 'ok', tools: [{name: 'echo'}]})")
    expect(page.locator(_AREA)).to_be_hidden()
    expect(page.locator('[data-testid="mcp-sign-out-btn"]')).to_be_visible()


def test_a_window_that_only_looks_closed_keeps_the_sign_in_open(engine_page: Page) -> None:
    """Some sign-in pages cut the tie to the window: `closed` is true while the user is in it.
    This page does not have the focus then, so nothing is said until it has."""
    page = engine_page
    _await_sign_in(page, _POPUP)
    page.evaluate("() => { document.hasFocus = () => false; __popup.closed = true; }")
    page.clock.run_for(20_000)
    expect(page.locator(_LINK)).to_be_visible()
    expect(page.locator(_AREA)).to_contain_text("Waiting for sign-in…")
    page.evaluate("() => { document.hasFocus = () => true; }")
    page.clock.run_for(3500)
    _expect_cancelled(page)


def test_focus_in_the_block_goes_to_reconnect_also_when_it_did_not_come_from_it(
    engine_page: Page,
) -> None:
    """Safari does not focus a clicked button: the user reached the link on their own."""
    page = engine_page
    _mount(page)
    page.evaluate("() => { window.open = () => null; __line.reconnect({}); }")
    page.evaluate(_ASK, 1)
    page.locator(_LINK).focus()
    _report(page, error="access_denied")
    _expect_cancelled(page)


def test_a_reported_success_is_not_taken_for_a_cancel(engine_page: Page) -> None:
    """The callback page closes itself; the token may be stored a little later."""
    page = engine_page
    _await_sign_in(page, _POPUP)
    _report(page, status="success")
    page.evaluate("() => { __popup.closed = true; }")
    page.clock.run_for(10_000)
    expect(page.locator(_AREA)).to_contain_text("Waiting for sign-in…")


@pytest.mark.parametrize("popup", ["null", "{closed: true, close() {}}"])
def test_a_blocked_window_leaves_the_link_as_the_way_in(engine_page: Page, popup: str) -> None:
    page = engine_page
    _await_sign_in(page, popup)
    page.clock.run_for(60_000)
    expect(page.locator(_LINK)).to_be_visible()
    expect(page.locator(_AREA)).to_contain_text("Waiting for sign-in…")


def test_any_other_sign_in_failure_is_an_error_in_plain_words(engine_page: Page) -> None:
    page = engine_page
    _await_sign_in(page, _POPUP)
    _report(page, error="invalid_scope", description="Unknown scope: calendar")
    error = page.locator(_ERROR)
    expect(error).to_have_attribute("role", "alert")
    expect(error.locator(".mcp-error-headline")).to_have_text(
        "The sign-in didn't work. Choose Reconnect to try again."
    )
    raw = error.locator('[data-testid="mcp-error-raw"]')
    expect(raw).to_be_hidden()
    expect(raw).to_have_text("invalid_scope: Unknown scope: calendar")
    expect(page.locator(_LINE)).to_have_text("Sign-in needed")
    expect(page.locator(_RECONNECT)).to_be_focused()


@pytest.mark.parametrize("how", ["expired", "timeout"])
def test_a_sign_in_that_takes_too_long_says_so(engine_page: Page, how: str) -> None:
    page = engine_page
    _await_sign_in(page)
    if how == "expired":
        _report(page, status="expired")
    else:
        page.clock.run_for(121_000)
    expect(page.locator(_ERROR)).to_have_text(
        "The sign-in wasn't finished in time. Choose Reconnect to try again."
    )
    expect(page.locator(_RECONNECT)).to_be_focused()


@pytest.mark.parametrize("refetch", ["answers", "fails"])
def test_a_first_sign_in_never_reads_sign_in_needed_after_connecting(
    engine_page: Page, refetch: str
) -> None:
    """The page learns of the token only from the refetch after the check."""
    page = engine_page
    _await_sign_in(page, _POPUP)
    page.evaluate("() => { __stored.has_access_token = true; }")
    page.clock.run_for(600)
    expect(page.locator(_LINE)).to_have_text("Connecting…")
    page.evaluate(
        """refetch => {
          const at = Date.now() / 1000;
          __stored.config = {_cache: {tools: [{name: 'echo'}], last_updated: at,
            last_check: {status: 'ok', at: at}}};
          window.__said = [];
          if (refetch === 'fails') window.fetch = (f => (u, i) => i && i.method === 'POST'
            ? f(u, i) : Promise.reject(new TypeError('Failed to fetch')))(window.fetch);
          __answer({status: 'ok', tools: [{name: 'echo'}]});
        }""",
        refetch,
    )
    expect(page.locator(_LINE)).to_contain_text("Connected · checked")
    if refetch == "answers":
        expect(page.locator('[data-testid="mcp-sign-out-btn"]')).to_be_visible()
    said = page.evaluate("() => window.__said")
    assert said and all(text.startswith("Connected") for text in said), said


@pytest.mark.parametrize("kind", ["network", "http-500"])
def test_a_check_request_that_fails_is_announced_and_never_reads_connected(
    engine_page: Page, kind: str
) -> None:
    """The app itself did not answer: the reason is an alert, and the line does not go back
    to the "Connected" of an earlier check, also after a repaint, until the next start."""
    page = engine_page
    at = "Date.now() / 1000 - 5"
    _mount(page)
    page.evaluate(
        f"""() => {{
          __source.config = {{_cache: {{tools: [{{name: 'echo'}}], last_updated: {at},
            last_check: {{status: 'ok', at: {at}}}}}}};
          __stored.config = JSON.parse(JSON.stringify(__source.config));
          __line.render();
        }}"""
    )
    line = page.locator(_LINE)
    expect(line).to_contain_text("Connected · checked")
    page.locator(_RECONNECT).click()
    page.evaluate("kind => __fail(kind)", kind)
    expect(line).to_contain_text("Couldn't connect · last connected")
    expect(page.locator(_ERROR)).to_have_attribute("role", "alert")
    expect(page.locator(_RECONNECT)).to_be_enabled()
    expect(page.locator(_RECONNECT)).to_be_focused()
    page.evaluate("() => __line.render()")
    expect(line).to_contain_text("Couldn't connect")

    page.locator(_RECONNECT).click()
    page.evaluate("() => __answer({status: 'ok', tools: [{name: 'echo'}]})")
    expect(line).to_contain_text("Connected · checked")
    expect(page.locator(_ERROR)).to_have_count(0)


def test_an_ordinary_failure_is_announced_by_the_line_alone(engine_page: Page) -> None:
    page = engine_page
    _mount(page)
    page.locator(_RECONNECT).click()
    page.evaluate(
        """() => {
          __stored.config = {_cache: {last_check: {status: 'error', at: 1}}};
          __answer({status: 'error', error: 'MCPConnectionError: refused'});
        }"""
    )
    expect(page.locator(_LINE)).to_have_text("Couldn't connect")
    error = page.locator(_ERROR)
    expect(error).to_be_visible()
    assert error.get_attribute("role") is None
    assert error.locator("[role], [aria-live]").count() == 0


def test_reconnect_hands_its_focus_to_the_sign_in_block(engine_page: Page) -> None:
    page = engine_page
    _mount(page)
    page.evaluate("() => { window.open = () => null; }")
    page.locator(_RECONNECT).focus()
    page.keyboard.press("Enter")
    page.evaluate(
        """() => __answer({status: 'auth_required',
          consent_url: 'https://idp.example.com/authorize'})"""
    )
    expect(page.locator('[data-testid="mcp-consent-link-open"]')).to_be_focused()


def test_a_held_reconnect_keeps_its_tab_stop_and_does_nothing(engine_page: Page) -> None:
    page = engine_page
    _mount(page)
    page.evaluate("() => { __hold.dirty = true; __line.syncControls(); }")
    button = page.locator(_RECONNECT)
    button.focus()
    expect(button).to_be_focused()
    page.keyboard.press("Enter")
    page.keyboard.press("Space")
    expect(page.locator(_LINE)).to_have_text("Not connected")
    assert page.evaluate("() => window.__answer === undefined")


@pytest.mark.parametrize("width", [1280, 360])
def test_unsaved_changes_disable_reconnect_with_a_note(engine_page: Page, width: int) -> None:
    page = engine_page
    page.set_viewport_size({"width": width, "height": 700})
    _mount(page, has_access_token=True)
    button = page.locator(_RECONNECT)
    note = page.locator('[data-testid="mcp-reconnect-note"]')
    expect(note).to_be_hidden()
    page.evaluate("() => { __hold.dirty = true; __line.syncControls(); }")
    expect(button).to_be_disabled()
    expect(note).to_be_visible()
    expect(button).to_have_accessible_description("Save to reconnect")
    row = page.locator(".mcp-connection-status-row")
    assert row.evaluate("r => r.scrollWidth <= r.clientWidth + 1")
    page.evaluate("() => { __hold.dirty = false; __line.syncControls(); }")
    expect(button).to_be_enabled()
    expect(note).to_be_hidden()
    expect(button).to_have_accessible_description("")
