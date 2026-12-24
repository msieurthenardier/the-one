# ruff: noqa: E501  (inline JS snippets are evaluated verbatim)
"""The MCP server page's connection line in Chromium and WebKit (sortie 36).

``areas/studio/mcp-connection-status.js`` mounted on the disk harness, with a fetch the test
answers: the line, the Sign in button after a check nobody clicked for, and the disabled
Reconnect with its note. The flows against the real app are Chromium only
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
    if (method === 'GET') return Promise.resolve(new Response(JSON.stringify(window.__stored)));
    return new Promise((resolve, reject) => {
      window.__answer = body => resolve(new Response(JSON.stringify(body)));
      window.__fail = kind => kind === 'network' ? reject(new TypeError('Failed to fetch'))
        : resolve(new Response('Internal Server Error', {status: 500}));
    });
  };
  const mount = App.studio.mcpEditor.lifecycle.createMount();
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


def test_a_check_after_a_save_offers_sign_in_and_moves_focus_to_its_link(
    engine_page: Page,
) -> None:
    page = engine_page
    _mount(page)
    page.evaluate(
        """() => {
          window.__opens = 0;
          window.open = () => { __opens += 1; return null; };
          __line.reconnect({noAutoPopup: true});
          __stored.config = {_cache: {last_check: {status: 'auth_required', at: 1}}};
          __answer({status: 'auth_required', consent_url: 'https://idp.example.com/authorize'});
        }"""
    )
    button = page.locator('[data-testid="mcp-sign-in-btn"]')
    expect(button).to_be_visible()
    expect(button).to_have_text("Sign in")
    expect(page.locator(_LINE)).to_have_text("Sign-in needed")
    assert page.evaluate("() => window.__opens") == 0
    button.focus()
    page.keyboard.press("Enter")
    expect(page.locator('[data-testid="mcp-consent-link-open"]')).to_be_focused()
    expect(button).to_be_hidden()
    expect(page.locator(_RECONNECT)).to_be_disabled()
    assert page.evaluate("() => window.__opens") == 1


_ERROR = '[data-testid="mcp-connection-error"]'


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
