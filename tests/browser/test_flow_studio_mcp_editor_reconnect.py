# ruff: noqa: E501  (inline JS snippets are evaluated verbatim)
"""MCP source editor browser tests: saving connects by itself (sortie 36).

A save starts a connection check without a click and without waiting for it, also over a check
or a sign-in that is still running; unsaved changes hold Reconnect; a check that ends after the
page was left and opened again still shows. The overlap tests hold the server's answers and
release them in the order under test. Shared helpers live in browser/_mcp_editor.py."""

from __future__ import annotations

import re

import pytest
from browser import _lists, _nav
from browser._mcp_editor import (
    _CONSENT_URL,
    _OK_TOOLS,
    _RECONNECT,
    _RESULT,
    _STATUS,
    _cache,
    _count,
    _get_source,
    _hold_requests,
    _install_counter,
    _open_editor,
    _save_edit,
    _seed_state,
    _seed_stdio,
    _seed_stdio_cached,
    _stub_connect,
    _stub_stored_check,
    _wait_held,
    _yield_macrotasks,
)
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

_NAME = '[data-field="name"]'
_URL = '[data-field="url"]'
_NOTE = '[data-testid="mcp-reconnect-note"]'
_SIGN_IN = '[data-testid="mcp-sign-in-btn"]'
_ITEMS = '[data-testid="mcp-tools-list"] [data-testid="mcp-tool-item"]'
_AUTH = {"status": "auth_required", "consent_url": _CONSENT_URL}
_FAILED = {"status": "error", "error": "MCPConnectionError: refused"}


def _connect_path(sid: str) -> str:
    return f"/api/mcp-sources/{sid}/test/connect"


def _hold_connects(page: Page, sid: str) -> list:
    return _hold_requests(page, re.compile(rf".*{re.escape(_connect_path(sid))}$"), "POST")


def _wait_count(page: Page, held: list, n: int) -> None:
    for _ in range(200):
        if len(held) >= n:
            return
        page.evaluate("() => new Promise(r => setTimeout(r, 20))")
    raise AssertionError(f"expected {n} held requests, saw {len(held)}")


def _tools(*names: str) -> dict:
    return {
        **_OK_TOOLS,
        "tools": [{"name": n, "description": "", "input_schema": {}} for n in names],
    }


def _answer(page: Page, route, reply: dict) -> None:
    """Send a held answer and let the page take it in."""
    with page.expect_response(lambda r: r.url == route.request.url):
        route.fulfill(json=reply)
    _yield_macrotasks(page)


# ── A save connects ──────────────────────────────────────────────────


@pytest.mark.parametrize("kind", ["stdio", "streamable-http"])
def test_every_save_connects_without_a_click(app_clean: str, page: Page, kind: str) -> None:
    """Also a save that changes only the name, and one of a local program."""
    seed = _seed_stdio if kind == "stdio" else _seed_state
    sid = seed(app_clean, f"save-{kind}")
    bodies = _stub_connect(page, app_clean, sid, _tools("a", "b"))
    _open_editor(page, app_clean, sid)
    assert bodies == []  # opening the page is no save
    page.locator(_NAME).fill(f"save-{kind}-2")
    _save_edit(page)
    expect(page.locator(_STATUS)).to_have_attribute("data-mcp-state", "connected", timeout=8000)
    expect(page.locator(_ITEMS)).to_have_count(2)
    assert bodies == [None]


def test_a_save_does_not_wait_for_the_check(app_clean: str, page: Page) -> None:
    """With the check still held, the save has flashed, the form is clean and editable, and
    focus is where a save leaves it."""
    sid = _seed_state(app_clean, "no-wait")
    _install_counter(page)
    _stub_connect(page, app_clean, sid, _FAILED)
    held = _hold_connects(page, sid)
    _open_editor(page, app_clean, sid)
    page.locator(_NAME).fill("no-wait-2")
    _save_edit(page)
    _wait_held(page, held, "POST", _connect_path(sid))
    expect(page.locator(_STATUS)).to_have_text("Connecting…")
    expect(page.locator('[data-testid="save-mcp-source-btn"]')).to_be_disabled()
    expect(page.locator(".editor-title")).to_be_focused()
    name = page.locator(_NAME)
    name.fill("no-wait-3")
    expect(page.locator('[data-testid="save-mcp-source-btn"]')).to_be_enabled()
    held[0].fallback()  # to the stub, whose refetch agrees with its answer
    expect(page.locator(_STATUS)).to_contain_text("Couldn't connect")
    expect(name).to_be_focused()
    expect(name).to_have_value("no-wait-3")


def test_a_save_with_a_new_address_drops_the_old_servers_tools_at_once(
    app_clean: str, page: Page
) -> None:
    sid = _seed_stdio_cached(app_clean, "new-command", _cache())
    _install_counter(page)
    held = _hold_connects(page, sid)
    _open_editor(page, app_clean, sid)
    expect(page.locator(_ITEMS)).to_have_count(1)
    page.locator('[data-field="command"]').fill("another-program")
    _save_edit(page)
    _wait_held(page, held, "POST", _connect_path(sid))
    expect(page.locator(_ITEMS)).to_have_count(0)
    _stub_stored_check(page, app_clean, "error")
    _answer(page, held[0], _FAILED)
    # Never connected at this address: no "last connected".
    expect(page.locator(_STATUS)).to_have_text("Couldn't connect")


def test_a_refused_save_starts_no_check(app_clean: str, page: Page) -> None:
    sid = _seed_state(app_clean, "refused-save")
    _install_counter(page)
    page.route(
        f"**/api/mcp-sources/{sid}",
        lambda route: (
            route.fulfill(status=422, json={"detail": "not here"})
            if route.request.method == "PUT"
            else route.fallback()
        ),
    )
    _open_editor(page, app_clean, sid)
    page.locator(_NAME).fill("refused-save-2")
    page.locator('[data-testid="save-mcp-source-btn"]').click()
    expect(page.locator(".editor-error")).to_contain_text("not here", timeout=8000)
    _yield_macrotasks(page)
    assert _count(page, "POST", _connect_path(sid)) == 0


# ── A sign-in after a save, and after Reconnect ──────────────────────


def test_a_save_that_needs_a_sign_in_shows_the_button_and_opens_nothing(
    app_clean: str, page: Page
) -> None:
    sid = _seed_state(app_clean, "save-signin")
    _stub_connect(page, app_clean, sid, _AUTH)
    _open_editor(page, app_clean, sid)
    page.evaluate(
        "() => { window.__opens = 0; window.open = () => { __opens += 1; return null; }; }"
    )
    page.locator(_NAME).fill("save-signin-2")
    _save_edit(page)
    sign_in = page.locator(_SIGN_IN)
    expect(sign_in).to_be_visible(timeout=8000)
    expect(page.locator(_STATUS)).to_have_text("Sign-in needed")
    expect(page.locator(_RECONNECT)).to_be_enabled()
    assert page.evaluate("() => window.__opens") == 0
    sign_in.focus()
    page.keyboard.press("Enter")
    expect(page.locator('[data-testid="mcp-consent-link-open"]')).to_be_focused(timeout=8000)
    expect(sign_in).to_be_hidden()
    assert page.evaluate("() => window.__opens") == 1
    page.unroute_all(behavior="wait")


def test_a_click_that_needs_a_sign_in_opens_the_window(app_clean: str, page: Page) -> None:
    sid = _seed_state(app_clean, "click-signin")
    _stub_connect(page, app_clean, sid, _AUTH)
    _open_editor(page, app_clean, sid)
    page.evaluate(
        "() => { window.__opens = 0; window.open = () => { __opens += 1; return null; }; }"
    )
    page.locator(_RECONNECT).click()
    # Reconnect is held while the sign-in is awaited: its focus goes to the way in.
    expect(page.locator('[data-testid="mcp-consent-link-open"]')).to_be_focused(timeout=8000)
    expect(page.locator(_SIGN_IN)).to_be_hidden()
    assert page.evaluate("() => window.__opens") == 1
    page.unroute_all(behavior="wait")


# ── Unsaved changes ──────────────────────────────────────────────────


def test_unsaved_changes_hold_reconnect_and_say_why(app_clean: str, page: Page) -> None:
    sid = _seed_state(app_clean, "dirty-hold", cache=_cache())
    _open_editor(page, app_clean, sid)
    button, note = page.locator(_RECONNECT), page.locator(_NOTE)
    expect(note).to_be_hidden()
    expect(button).to_have_accessible_description("")
    page.locator(_URL).fill("https://example.com/other")
    expect(button).to_be_disabled()
    expect(note).to_be_visible()
    expect(note).to_have_text("Save to reconnect")
    expect(button).to_have_accessible_description("Save to reconnect")
    page.locator('[data-testid="cancel-mcp-source-btn"]').click()
    expect(button).to_be_enabled()
    expect(note).to_be_hidden()
    expect(button).to_have_accessible_description("")


# ── A save during a check, and during a sign-in ──────────────────────


@pytest.mark.parametrize("old", ["ok", "error", "auth_required", "http-500"])
@pytest.mark.parametrize("old_first", [True, False], ids=["old-first", "old-last"])
def test_a_save_during_a_check_starts_over_and_the_old_answer_does_nothing(
    app_clean: str, page: Page, old: str, old_first: bool
) -> None:
    """The first check's answer is held past the save, and released before or after the new
    check's. It shows nothing, releases nothing and moves no focus."""
    sid = _seed_state(app_clean, "overlap", cache=_cache())
    _stub_connect(page, app_clean, sid, _tools("new-a", "new-b"))
    held = _hold_connects(page, sid)
    _open_editor(page, app_clean, sid)
    page.evaluate(
        "() => { window.__opens = 0; window.open = () => { __opens += 1; return null; }; }"
    )
    page.locator(_RECONNECT).click()
    _wait_count(page, held, 1)
    page.locator(_NAME).fill("overlap-2")
    _save_edit(page)
    _wait_count(page, held, 2)
    name = page.locator(_NAME)
    name.focus()

    def answer_old() -> None:
        if old == "http-500":
            with page.expect_response(lambda r: r.url.endswith(_connect_path(sid))):
                held[0].fulfill(status=500, body="old failure")
            _yield_macrotasks(page)
        else:
            replies = {"ok": _tools("old"), "error": _FAILED, "auth_required": _AUTH}
            _answer(page, held[0], replies[old])

    if old_first:
        answer_old()
        expect(page.locator(_STATUS)).to_have_text("Connecting…")
        expect(page.locator(_RECONNECT)).to_be_disabled()
        expect(page.locator(_RESULT)).to_be_hidden()
        expect(name).to_be_focused()
    held[1].fallback()
    expect(page.locator(_ITEMS)).to_have_count(2, timeout=8000)
    expect(page.locator(_STATUS)).to_contain_text("Connected · checked")
    if not old_first:
        answer_old()
    expect(page.locator(_ITEMS)).to_have_count(2)
    expect(page.locator(_ITEMS).first).to_contain_text("new-a")
    expect(page.locator(_STATUS)).to_contain_text("Connected · checked")
    expect(page.locator(_RESULT)).to_be_hidden()
    expect(page.locator(_SIGN_IN)).to_be_hidden()
    expect(page.locator(_RECONNECT)).to_be_enabled()
    expect(name).to_be_focused()
    assert page.evaluate("() => window.__opens") == 0


def test_a_save_during_a_sign_in_ends_its_wait_and_starts_over(app_clean: str, page: Page) -> None:
    """The sign-in window's poll stops (no request after the save's own), its block goes, and
    its late message changes nothing; the new check answers."""
    sid = _seed_state(app_clean, "signin-overlap")
    _install_counter(page)
    page.clock.install()
    _stub_connect(page, app_clean, sid, _tools("new-a", "new-b"))
    held = _hold_connects(page, sid)
    _open_editor(page, app_clean, sid)
    page.evaluate("() => { window.open = () => null; }")
    page.locator(_RECONNECT).click()
    _wait_count(page, held, 1)
    held[0].fulfill(json=_AUTH)
    block = page.locator('[data-testid="mcp-consent-link-open"]')
    expect(block).to_be_visible(timeout=8000)
    page.clock.run_for(1100)
    path = f"/api/mcp-sources/{sid}"
    assert _count(page, "GET", path) >= 2  # the poll runs (the control)

    page.locator(_NAME).fill("signin-overlap-2")
    _save_edit(page)
    _wait_count(page, held, 2)
    expect(block).to_have_count(0)
    expect(page.locator(_STATUS)).to_have_text("Connecting…")
    polls = _count(page, "GET", path)
    page.clock.run_for(5000)
    _yield_macrotasks(page)
    assert _count(page, "GET", path) == polls
    page.evaluate(
        "() => window.postMessage({type: 'mcp-oauth-result', status: 'failed',"
        " description: 'late'}, window.location.origin)"
    )
    _yield_macrotasks(page)
    expect(page.locator(_STATUS)).to_have_text("Connecting…")
    expect(page.locator(_RECONNECT)).to_be_disabled()
    expect(page.locator(_RESULT)).to_be_hidden()
    held[1].fallback()
    expect(page.locator(_ITEMS)).to_have_count(2, timeout=8000)
    expect(page.locator(_RECONNECT)).to_be_enabled()
    page.unroute_all(behavior="wait")


def test_a_superseded_answer_is_never_shown(app_clean: str, page: Page) -> None:
    """Another window changed the server while this check ran: the page shows what is stored
    now and no error."""
    sid = _seed_state(app_clean, "superseded", cache=_cache())
    page.route(
        f"**{_connect_path(sid)}",
        lambda route: route.fulfill(
            json={"status": "superseded", "error": "The server changed during the check."}
        ),
    )
    _open_editor(page, app_clean, sid)
    page.locator(_RECONNECT).click()
    expect(page.locator(_RECONNECT)).to_be_enabled(timeout=8000)
    expect(page.locator(_STATUS)).to_contain_text("Connected · checked")
    expect(page.locator(_RESULT)).to_be_hidden()
    expect(page.locator("body")).not_to_contain_text("changed during the check")


# ── Leaving and coming back ──────────────────────────────────────────


def test_a_check_that_ends_after_the_page_was_reopened_still_shows(
    app_clean: str, page: Page
) -> None:
    """The first page's check ends after its server is open again: the new page reads the
    record again and shows the result."""
    sid = _seed_state(app_clean, "come-back")
    _seed_stdio(app_clean, "elsewhere")
    _stub_connect(page, app_clean, sid, _tools("a", "b"))
    held = _hold_connects(page, sid)
    _open_editor(page, app_clean, sid)
    page.locator(_RECONNECT).click()
    _wait_count(page, held, 1)
    _lists.open_item(page, "library/mcp", "elsewhere")
    expect(page.locator(".editor-title")).to_have_text("elsewhere", timeout=8000)
    _lists.open_item(page, "library/mcp", "come-back")
    expect(page.locator(".editor-title")).to_have_text("come-back", timeout=8000)
    expect(page.locator(_STATUS)).to_have_text("Not connected")
    held[0].fallback()
    expect(page.locator(_STATUS)).to_contain_text("Connected · checked", timeout=8000)
    expect(page.locator(_ITEMS)).to_have_count(2)


def test_a_missing_per_agent_value_is_an_ordinary_result(app_clean: str, page: Page) -> None:
    """A "Set per agent" row with no value: the real check says so after the save."""
    sid = _seed_state(app_clean, "per-agent")
    _open_editor(page, app_clean, sid)
    page.locator('[data-testid="kv-add-row-btn"]').click()
    row = page.locator('[data-testid="mcp-kv-table"] tbody tr').last
    row.locator("td").nth(0).locator("input").fill("X-Key")
    _save_edit(page)
    expect(page.locator(_STATUS)).to_have_attribute("data-mcp-state", "error", timeout=20000)
    expect(page.locator('[data-testid="mcp-connection-error"]')).to_be_visible()
    expect(page.locator(_RECONNECT)).to_be_enabled()
    assert _get_source(app_clean, sid)["config"]["_cache"]["last_check"]["status"] == "error"


def test_the_library_page_is_untouched_by_an_editor_left_mid_check(
    app_clean: str, page: Page
) -> None:
    sid = _seed_state(app_clean, "left-mid-check")
    _stub_connect(page, app_clean, sid, _tools("a"))
    held = _hold_connects(page, sid)
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    _open_editor(page, app_clean, sid)
    page.locator(_RECONNECT).click()
    _wait_count(page, held, 1)
    _nav.open_destination(page, "settings")
    held[0].fallback()
    _nav.open_destination(page, "library")
    expect(_lists.list_row(page, "library/mcp", "left-mid-check")).to_be_visible(timeout=8000)
    assert errors == []
