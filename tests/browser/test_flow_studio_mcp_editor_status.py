# ruff: noqa: E501  (inline JS snippets are evaluated verbatim)
"""MCP source editor browser tests: the connection line, Reconnect and Sign out.

One Reconnect button since sortie 36 (Test, Reset connection and Forget tools list are gone).
What a save does to the connection is in test_flow_studio_mcp_editor_reconnect.py; shared
helpers live in browser/_mcp_editor.py."""

from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import pytest
from browser import _nav
from browser._mcp_editor import (
    _OK_TOOLS,
    _RECONNECT,
    _RESULT,
    _SIGN_OUT,
    _STATUS,
    _cache,
    _fake_open,
    _get_source,
    _hold_requests,
    _install_counter,
    _open,
    _open_editor,
    _seed_http,
    _seed_mcp_source,
    _seed_oauth_source,
    _seed_state,
    _seed_stdio,
    _seed_stdio_cached,
    _stub_connect,
    _stub_signin_routes,
    _wait_held,
)
from playwright.sync_api import Page, expect

_UNREACHABLE = "http://127.0.0.1:9/mcp"


_OAUTH_SECRETS = {"access_token": "tok", "dcr_credentials": {"client_id": "cid"}}


_TOOL_ITEMS = '[data-testid="mcp-tools-list"] [data-testid="mcp-tool-item"]'


_EMPTY_HINT = "Press Reconnect to load this server's tools."


# ── What the line says ───────────────────────────────────────────────


@pytest.mark.browser
def test_cached_tools_render_on_initial_mount(app_clean: str, page: Page) -> None:
    """A stored tools list shows without a click, and the line reads "Connected · checked
    {clock time}" (a legacy cache without last_check falls back to last_updated)."""
    sid = _seed_state(app_clean, "cached-source", cache=_cache())
    _open(page, app_clean, sid)
    expect(page.locator(_TOOL_ITEMS)).to_have_count(1)
    expect(page.locator(_RESULT)).to_be_hidden()
    status = page.locator(_STATUS)
    expect(status).to_have_text(re.compile(r"^Connected · checked \d{1,2}:\d{2} (AM|PM)$"))
    expect(status.locator('[data-testid="mcp-connection-led"]')).to_have_count(1)
    expect(page.locator(f".mcp-connection-status-row {_STATUS}")).to_have_count(1)


@pytest.mark.browser
def test_the_line_shows_a_clock_time_not_a_relative_one(app_clean: str, page: Page) -> None:
    """DD14: local 12-hour through App.time.formatClock, never "N minutes ago"."""
    cache = {**_cache(), "last_updated": time.time() - 7 * 60}
    sid = _seed_state(app_clean, "relative-time-source", cache=cache)
    _open(page, app_clean, sid)
    text = page.locator(_STATUS).inner_text()
    assert re.fullmatch(
        r"Connected · checked (?:[A-Z][a-z]{2} \d{1,2}, \d{4}, )?\d{1,2}:\d{2} (AM|PM)", text
    ), text


@pytest.mark.browser
@pytest.mark.parametrize(
    ("label", "kw", "state"),
    [
        ("connected", {"cache": "tools"}, "connected"),
        ("none", {}, "none"),
        ("error", {"cache": "error"}, "error"),
        ("signin", {"secrets": {"dcr_credentials": {"client_id": "cid"}}}, "signin"),
    ],
)
def test_status_line_equals_mcp_state_for_each_seeded_state(
    app_clean: str, page: Page, label: str, kw: dict, state: str
) -> None:
    """Derived relationship: the editor's status line and App.usage.mcpState agree,
    and the line's words come from App.usage.mcpStateLabel."""
    if kw.get("cache") == "tools":
        kw = {**kw, "cache": _cache(last_check={"status": "ok", "at": time.time()})}
    elif kw.get("cache") == "error":
        kw = {**kw, "cache": _cache(tools=False, last_check={"status": "error", "at": time.time()})}
    sid = _seed_state(app_clean, f"state-{label}", **kw)
    _open(page, app_clean, sid)
    line = page.locator(_STATUS)
    expect(line).to_have_count(1)
    got = page.evaluate(
        """async (id) => {
          const src = await (await fetch('/api/mcp-sources/' + id)).json();
          const s = App.usage.mcpState(src);
          return {state: s.state, label: App.usage.mcpStateLabel(s.state)};
        }""",
        sid,
    )
    assert got["state"] == state
    expect(line).to_have_attribute("data-mcp-state", state)
    expect(line).to_contain_text(got["label"])
    # The LED is decorative: the words carry the state (defect 11).
    expect(page.locator('[data-testid="mcp-connection-led"]')).to_have_attribute(
        "aria-hidden", "true"
    )
    if state == "connected":
        expect(line).to_have_text(re.compile(r"Connected · checked \d{1,2}:\d{2} (AM|PM)"))
        expect(line).to_have_attribute("data-state", "success")


# ── Reconnect ────────────────────────────────────────────────────────


@pytest.mark.browser
@pytest.mark.parametrize("kind", ["stdio", "streamable-http"])
def test_reconnect_sits_on_the_line_and_the_old_controls_are_gone(
    app_clean: str, page: Page, kind: str
) -> None:
    """Reconnect shows beside the line for a local and a remote server with a stored tools
    list; the header has only Cancel and Save; Test, Reset and Forget are gone."""
    sid = (
        _seed_stdio_cached(app_clean, "where-stdio", _cache())
        if kind == "stdio"
        else _seed_state(app_clean, "where-http", cache=_cache())
    )
    _open(page, app_clean, sid)
    button = page.locator(f".mcp-connection-status-row {_RECONNECT}")
    expect(button).to_be_visible()
    expect(button).to_be_enabled()
    expect(button).to_have_text("Reconnect")
    expect(page.locator('[data-testid="mcp-reconnect-note"]')).to_be_hidden()
    expect(page.locator(_SIGN_OUT)).to_be_hidden()
    assert page.locator(".editor-header .form-actions button").all_inner_texts() == [
        "Cancel",
        "Save",
    ]
    for words in ("Test", "Reset connection", "Forget tools list"):
        expect(page.get_by_role("button", name=words, exact=True)).to_have_count(0)


@pytest.mark.browser
def test_a_new_server_form_has_no_connection_line(app_clean: str, page: Page) -> None:
    _nav.goto_settled(page, app_clean, "library/mcp/~new")
    expect(page.locator('[data-testid="save-mcp-source-btn"]')).to_be_visible(timeout=8000)
    expect(page.locator(_RECONNECT)).to_have_count(0)
    expect(page.locator(_STATUS)).to_have_count(0)


@pytest.mark.browser
@pytest.mark.parametrize("start", ["connected", "failed", "never"])
def test_reconnect_ends_with_the_new_result_and_tools(
    app_clean: str, page: Page, start: str
) -> None:
    """One click, whatever the connection was: no body goes out, the line says Connected,
    and the tools are the new ones."""
    caches = {
        "connected": {"cache": _cache(last_check={"status": "ok", "at": time.time()})},
        "failed": {"cache": _cache(last_check={"status": "error", "at": time.time()})},
        "never": {},
    }
    sid = _seed_state(app_clean, f"from-{start}", **caches[start])
    tools = [{"name": n, "description": "", "input_schema": {}} for n in ("fresh-a", "fresh-b")]
    bodies = _stub_connect(page, app_clean, sid, {**_OK_TOOLS, "tools": tools})
    _open(page, app_clean, sid)
    page.locator(_RECONNECT).click()
    expect(page.locator(_STATUS)).to_have_text(
        re.compile(r"Connected · checked \d{1,2}:\d{2} (AM|PM)"), timeout=8000
    )
    expect(page.locator(_TOOL_ITEMS)).to_have_count(2)
    expect(page.locator(_TOOL_ITEMS).first).to_contain_text("fresh-a")
    expect(page.locator(_RESULT)).to_be_hidden()
    expect(page.locator(_RECONNECT)).to_be_enabled()
    expect(page.locator(_RECONNECT)).to_be_focused()
    assert bodies == [None]


@pytest.mark.browser
def test_a_failed_reconnect_keeps_the_tools_and_survives_reopen(app_clean: str, page: Page) -> None:
    """A real refused connection: "Couldn't connect · last connected {time}", the old tools
    still listed, also after the page is opened again."""
    sid = _seed_state(
        app_clean,
        "a9-source",
        url=_UNREACHABLE,
        cache=_cache(last_check={"status": "ok", "at": time.time() - 30}),
    )
    _open(page, app_clean, sid)
    line = page.locator(_STATUS)
    expect(line).to_contain_text("Connected")
    page.locator(_RECONNECT).click()
    failed = re.compile(r"Couldn't connect · last connected \d{1,2}:\d{2} (AM|PM)")
    expect(line).to_have_text(failed, timeout=15000)
    expect(page.locator('[data-testid="mcp-connection-error"]')).to_be_visible()
    expect(page.locator(_TOOL_ITEMS)).to_have_count(1)
    _nav.goto_settled(page, app_clean, "library")
    _open(page, app_clean, sid)
    expect(page.locator(_STATUS)).to_have_text(failed)
    expect(page.locator(_TOOL_ITEMS)).to_have_count(1)


@pytest.mark.browser
def test_a_real_local_program_reconnects(app_clean: str, page: Page) -> None:
    """The hello fixture over stdio, twice: a second Reconnect works from connected too."""
    root = Path(__file__).resolve().parents[2]
    sid = _seed_mcp_source(
        app_clean,
        {
            "name": "real-stdio",
            "type": "stdio",
            "config": {
                "command": sys.executable,
                "args": ["-m", "tests.fixtures.mcp.hello_server", "--stdio"],
                "cwd": str(root),
                "env": {"PYTHONPATH": str(root)},
            },
            "secrets": {},
        },
    )
    _open(page, app_clean, sid)
    button = page.locator(_RECONNECT)
    stamps = []
    for _ in range(2):
        button.click()
        expect(page.locator(_STATUS)).to_have_attribute(
            "data-mcp-state", "connected", timeout=30000
        )
        expect(button).to_be_enabled()
        stamps.append(_get_source(app_clean, sid)["config"]["_cache"]["last_check"]["at"])
    assert stamps[1] > stamps[0]
    assert page.locator(_TOOL_ITEMS).count() > 0
    expect(page.locator(_SIGN_OUT)).to_be_hidden()


@pytest.mark.browser
def test_connecting_is_announced_once_and_disturbs_nothing(app_clean: str, page: Page) -> None:
    """The line is the one live region and is written once per state: "Connecting…", then the
    result. The tools stay, and typing in a field keeps its focus and text."""
    sid = _seed_state(app_clean, "announce", cache=_cache())
    _install_counter(page)
    _stub_connect(page, app_clean, sid, {"status": "error", "error": "MCPConnectionError: refused"})
    held = _hold_requests(page, re.compile(rf".*/api/mcp-sources/{sid}/test/connect$"), "POST")
    _open(page, app_clean, sid)
    line = page.locator(_STATUS)
    expect(line).to_have_attribute("role", "status")
    page.evaluate(
        """(sel) => {
          const el = document.querySelector(sel);
          window.__said = [];
          new MutationObserver(() => { __said.push(el.textContent); })
            .observe(el, {childList: true, characterData: true, subtree: true});
        }""",
        _STATUS,
    )
    page.locator(_RECONNECT).click()
    _wait_held(page, held, "POST", f"/api/mcp-sources/{sid}/test/connect")
    expect(line).to_have_text("Connecting…")
    expect(line).to_have_attribute("data-mcp-state", "connecting")
    expect(page.locator(_RECONNECT)).to_be_disabled()
    expect(page.locator(_TOOL_ITEMS)).to_have_count(1)
    name = page.locator('[data-field="name"]')
    name.focus()
    name.press("End")
    name.press_sequentially("-typed")
    held[0].fallback()
    err = page.locator('[data-testid="mcp-connection-error"]')
    expect(err).to_be_visible()
    expect(line).to_contain_text("Couldn't connect")
    expect(name).to_be_focused()
    expect(name).to_have_value("announce-typed")
    said = page.evaluate("() => window.__said")
    assert len(said) == len(set(said)), said
    assert said[0] == "Connecting…" and said[-1].startswith("Couldn't connect"), said
    # The error block is no second announcement.
    assert err.get_attribute("role") is None
    expect(page.locator(f"{_RESULT} [role]")).to_have_count(0)


@pytest.mark.browser
def test_result_area_follows_the_status_line_and_is_hidden_at_rest(
    app_clean: str, page: Page
) -> None:
    """A8: the result area is in the Connection section, directly after the status row."""
    sid = _seed_state(app_clean, "a8-source")
    _open(page, app_clean, sid)
    layout = page.evaluate(
        """([line, result]) => {
          const area = document.querySelector(result);
          return {
            next: document.querySelector(line).parentElement.nextElementSibling === area,
            section: area.closest('.editor-section').querySelector('.section-title').textContent,
            hidden: area.hidden,
          };
        }""",
        [_STATUS, _RESULT],
    )
    assert layout == {"next": True, "section": "Connection", "hidden": True}
    expect(page.locator('[data-testid="mcp-tools-section"]')).to_contain_text(_EMPTY_HINT)


@pytest.mark.browser
@pytest.mark.parametrize(
    "reply",
    [
        {"status": "error", "error": "boom"},
        {"status": "auth_required", "consent_url": "https://example.com/consent"},
    ],
)
def test_every_outcome_refetches_the_mcp_list(app_clean: str, page: Page, reply: dict) -> None:
    sid = _seed_state(app_clean, "refetch-source")
    page.route(f"**/api/mcp-sources/{sid}/test/connect", lambda route: route.fulfill(json=reply))
    page.add_init_script("window.open = function () { return null; };")
    _open_editor(page, app_clean, sid)
    with page.expect_request(
        lambda r: r.method == "GET" and r.url.split("?")[0].endswith("/api/mcp-sources"),
        timeout=8000,
    ):
        page.locator(_RECONNECT).click()


@pytest.mark.browser
@pytest.mark.parametrize(
    ("kind", "headline"),
    [
        (
            "stdio",
            "The server's command didn't start or stopped. Open Technical details for its output.",
        ),
        (
            "streamable-http",
            "Couldn't connect to this server. Check that it's running and that its address and "
            "headers are right, then try again.",
        ),
    ],
)
def test_connection_error_headline_follows_the_transport(
    app_clean: str, page: Page, kind: str, headline: str
) -> None:
    """A18: one headline per transport."""
    seed = _seed_stdio if kind == "stdio" else _seed_http
    sid = seed(app_clean, f"a18-{kind}")
    page.route(
        f"**/api/mcp-sources/{sid}/test/connect",
        lambda route: route.fulfill(
            json={"status": "error", "error": "MCPConnectionError: Connection closed"}
        ),
    )
    _open(page, app_clean, sid)
    page.locator(_RECONNECT).click()
    expect(page.locator(".mcp-error-headline")).to_have_text(headline, timeout=8000)


@pytest.mark.browser
def test_a_narrow_window_wraps_the_line(app_clean: str, page: Page) -> None:
    sid = _seed_state(app_clean, "narrow", secrets=_OAUTH_SECRETS, cache=_cache())
    page.set_viewport_size({"width": 360, "height": 740})
    _open(page, app_clean, sid)
    page.locator('[data-field="name"]').fill("narrow-edited")
    expect(page.locator('[data-testid="mcp-reconnect-note"]')).to_be_visible()
    over = page.evaluate(
        """() => {
          const row = document.querySelector('.mcp-connection-status-row');
          const r = row.getBoundingClientRect();
          return Array.from(row.children).filter(c => !c.hidden).filter(c => {
            const b = c.getBoundingClientRect();
            return b.right > r.right + 1 || b.left < r.left - 1;
          }).length;
        }"""
    )
    assert over == 0


# ── Sign out ─────────────────────────────────────────────────────────


@pytest.mark.browser
def test_sign_out_shows_only_when_signed_in(app_clean: str, page: Page) -> None:
    cases = {
        "signed-in": (_seed_state(app_clean, "so-in", secrets=_OAUTH_SECRETS), True),
        "registered": (
            _seed_state(app_clean, "so-reg", secrets={"dcr_credentials": {"client_id": "c"}}),
            False,
        ),
        "no-sign-in": (_seed_state(app_clean, "so-none", cache=_cache()), False),
        "stdio": (_seed_stdio_cached(app_clean, "so-stdio", _cache()), False),
    }
    for key, (sid, shown) in cases.items():
        _nav.goto_settled(page, app_clean, "library")
        _open(page, app_clean, sid)
        assert page.locator(_SIGN_OUT).is_visible() is shown, key


@pytest.mark.browser
def test_sign_out_asks_first_and_a_lapsed_question_signs_nobody_out(
    app_clean: str, page: Page
) -> None:
    sid = _seed_state(app_clean, "so-lapse", secrets=_OAUTH_SECRETS)
    _open(page, app_clean, sid)
    button = page.locator(_SIGN_OUT)
    expect(button).to_have_text("Sign out")
    button.click()
    expect(button).to_have_text("Sign out?")
    expect(button).to_have_class(re.compile(r"\bconfirm-delete\b"))
    expect(button).not_to_have_class(re.compile(r"\bconfirm-delete\b"), timeout=4000)
    expect(button).to_have_class(re.compile(r"\bconfirm-lapsed\b"))
    expect(button).to_have_text("Sign out")
    assert _get_source(app_clean, sid)["has_access_token"] is True


@pytest.mark.browser
def test_sign_out_leaves_not_connected_with_focus_on_reconnect(app_clean: str, page: Page) -> None:
    """In place: no remount, the tools emptied, the stored sign-in gone."""
    sid = _seed_state(app_clean, "so-clean", secrets=_OAUTH_SECRETS, cache=_cache())
    _open(page, app_clean, sid)
    page.evaluate("() => { document.querySelector('.editor-title').__marker = 1; }")
    button = page.locator(_SIGN_OUT)
    button.click()
    button.click()
    expect(button).to_be_hidden(timeout=8000)
    expect(page.locator(_STATUS)).to_have_text("Not connected")
    expect(page.locator(_RECONNECT)).to_be_focused()
    expect(page.locator(".app-flash")).to_have_text("Signed out")
    assert page.evaluate("() => document.querySelector('.editor-title').__marker") == 1
    expect(page.locator('[data-testid="mcp-tools-list"]')).to_be_hidden()
    expect(page.locator('[data-testid="mcp-tools-section"]')).to_contain_text(_EMPTY_HINT)
    expect(page.locator(".editor-error")).to_have_text("")
    stored = _get_source(app_clean, sid)
    assert stored["has_access_token"] is False
    assert "_cache" not in stored["config"]


@pytest.mark.browser
def test_sign_out_keeps_unsaved_edits(app_clean: str, page: Page) -> None:
    """Reconnect is disabled by the edit, so focus goes to the title, never to the body."""
    sid = _seed_state(app_clean, "so-dirty", secrets=_OAUTH_SECRETS, cache=_cache())
    _open(page, app_clean, sid)
    page.locator('[data-field="name"]').fill("renamed-unsaved")
    button = page.locator(_SIGN_OUT)
    button.click()
    button.click()
    expect(button).to_be_hidden(timeout=8000)
    expect(page.locator('[data-field="name"]')).to_have_value("renamed-unsaved")
    expect(page.locator('[data-testid="editor-unsaved"]')).to_have_text("Unsaved changes")
    expect(page.locator(_RECONNECT)).to_be_disabled()  # held, and still focusable
    expect(page.locator(_RECONNECT)).to_be_focused()


@pytest.mark.browser
def test_a_refused_sign_out_says_so_and_keeps_the_button(app_clean: str, page: Page) -> None:
    sid = _seed_state(app_clean, "so-refused", secrets=_OAUTH_SECRETS)
    page.route(
        f"**/api/mcp-sources/{sid}/connection",
        lambda route: route.fulfill(status=500, json={"detail": "database is locked"}),
    )
    _open(page, app_clean, sid)
    button = page.locator(_SIGN_OUT)
    button.click()
    button.click()
    expect(page.locator(".editor-error")).to_have_text("database is locked", timeout=8000)
    expect(button).to_be_visible()
    expect(button).to_have_text("Sign out")
    expect(button).to_be_focused()


@pytest.mark.browser
def test_sign_out_during_a_check_ends_it(app_clean: str, page: Page) -> None:
    """The held answer arrives after the sign-out and shows nothing."""
    sid = _seed_state(app_clean, "so-during", secrets=_OAUTH_SECRETS, cache=_cache())
    _install_counter(page)
    path = f"/api/mcp-sources/{sid}/test/connect"
    held = _hold_requests(page, re.compile(rf".*{re.escape(path)}$"), "POST")
    _open(page, app_clean, sid)
    page.locator(_RECONNECT).click()
    _wait_held(page, held, "POST", path)
    button = page.locator(_SIGN_OUT)
    button.click()
    button.click()
    expect(page.locator(_STATUS)).to_have_text("Not connected", timeout=8000)
    expect(page.locator(_RECONNECT)).to_be_enabled()
    with page.expect_response(lambda r: r.url.endswith(path)):
        held[0].fulfill(json=_OK_TOOLS)
    page.evaluate("() => new Promise(r => setTimeout(r, 0))")
    expect(page.locator(_STATUS)).to_have_text("Not connected")
    expect(page.locator(_TOOL_ITEMS)).to_have_count(0)


@pytest.mark.browser
def test_sign_out_appears_after_a_sign_in_without_a_reload(app_clean: str, page: Page) -> None:
    """The refetch after a sign-in lands shows Sign out, at rest."""
    sid = _seed_oauth_source(app_clean, "so-appears")
    state = _stub_signin_routes(page, app_clean, sid)
    _open_editor(page, app_clean, sid)
    _fake_open(page)
    expect(page.locator(_SIGN_OUT)).to_be_hidden()
    page.locator(_RECONNECT).click()
    expect(page.locator('[data-testid="mcp-consent-link-url"]')).to_be_visible(timeout=8000)
    state["token"] = True
    expect(page.locator(_SIGN_OUT)).to_be_visible(timeout=10000)
    expect(page.locator(_SIGN_OUT)).to_have_text("Sign out")
    page.unroute_all(behavior="wait")


# ── A sign-in that is awaited ────────────────────────────────────────


@pytest.mark.browser
def test_reconnect_and_save_stay_live_while_a_sign_in_waits(app_clean: str, page: Page) -> None:
    sid = _seed_oauth_source(app_clean, "hold-signin")
    state = _stub_signin_routes(page, app_clean, sid)
    _open(page, app_clean, sid)
    _fake_open(page)
    button = page.locator(_RECONNECT)
    button.click()
    expect(page.locator('[data-testid="mcp-consent-link-url"]')).to_be_visible(timeout=8000)
    expect(page.locator(_STATUS)).to_have_text("Sign-in needed")
    expect(button).to_be_enabled()
    page.locator('[data-field="name"]').fill("hold-signin-edited")
    expect(page.locator('[data-testid="save-mcp-source-btn"]')).to_be_enabled()
    expect(button).to_be_disabled()  # unsaved changes hold it, not the sign-in
    page.locator('[data-field="name"]').fill("hold-signin")
    expect(button).to_be_enabled()
    state["token"] = True
    expect(page.locator(_STATUS)).to_contain_text("Connected", timeout=10000)
    expect(button).to_be_enabled()
    page.unroute_all(behavior="wait")


@pytest.mark.browser
def test_a_failed_sign_in_says_so_and_leaves_reconnect_live(app_clean: str, page: Page) -> None:
    sid = _seed_oauth_source(app_clean, "hold-cancel")
    _stub_signin_routes(page, app_clean, sid)
    _open_editor(page, app_clean, sid)
    _fake_open(page)
    button = page.locator(_RECONNECT)
    button.click()
    expect(page.locator('[data-testid="mcp-consent-link-url"]')).to_be_visible(timeout=8000)
    page.evaluate(
        "() => window.postMessage({type: 'mcp-oauth-result', status: 'failed',"
        " description: 'denied'}, window.location.origin)"
    )
    expect(page.locator(_RESULT)).to_contain_text("The sign-in didn't work.")
    expect(button).to_be_enabled()
    page.unroute_all(behavior="wait")
