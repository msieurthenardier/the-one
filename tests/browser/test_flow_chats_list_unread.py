"""The Chats list's unread state and the viewing protocol (Mission 38 Flight 1, Leg 3).

The server stores whether a web chat has a reply nobody has seen (``unread``); the browser tells
the server when an instance is *viewing* a chat (``{"action":"viewing","on":bool}``) and shows
the stored state: a dot, a semibold title and ", Unread" in the row's name. Covered as
two-window flows (window A, the ``page`` fixture, and window B, a separate credentialed
context) over the mock provider with a reply delay:

* a reply that finishes while A is on Settings marks the row unread in B; A opening the chat
  clears it in B without a reload; a reply that finishes while the chat is on screen never
  shows a dot; a reload and a server restart keep it;
* the GleepGlorp drawer: a reply that finishes with the drawer closed is unread, opening it
  clears it;
* the DD4a arrival rule at 767 / 768 / 1440 px and the 767 -> 768 crossing;
* visibility (a hidden page is not viewing; a blurred one is);
* the frames: ``viewing`` is sent on change only, ``off`` precedes ``join``, ``on`` waits for
  ``session_joined``, a rapid X -> Y -> Z switch reads only Z, and ``on`` is re-sent after a
  reconnect.

Falls in the ``chats-list`` browser lane (``test_flow_chats_list_*``). Cases already covered
by unit tests (the server's mark rules, ``tests/test_viewing.py``) are not repeated here.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from browser import _chats, _drawer, _nav
from browser._credential_registry import auth_headers_for
from browser._widget_harness import fake_hidden
from browser.conftest import RestartableApp, credentialed_context
from browser.seeders import SeededApp, seed_session
from playwright.sync_api import Browser, Page, expect

pytestmark = pytest.mark.browser

NEW = ".ui-list-pane-activity--new"
ANY = ".ui-list-pane-activity--working, .ui-list-pane-activity--new"
PUSH = 15000


# ── Helpers ──────────────────────────────────────────────────────────────────


def _set_delay(base: str, provider_id: str, ms: int) -> None:
    r = httpx.put(
        f"{base}/api/providers/{provider_id}",
        json={"config": {"delay_ms": ms}},
        headers=auth_headers_for(base),
        timeout=5.0,
    )
    assert r.status_code == 200, r.text


def _seed(app: SeededApp, title: str, minutes_ago: int = 30) -> str:
    """A web chat with a finished exchange, placed *minutes_ago* in the past."""
    when = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    return seed_session(
        app.base_url,
        app.agent_name,
        title,
        when,
        messages=[
            {"role": "user", "content": "earlier"},
            {"role": "assistant", "content": "earlier reply"},
        ],
    )


def _rest_row(base: str, sid: str) -> dict:
    rows = httpx.get(f"{base}/api/chat/sessions", headers=auth_headers_for(base), timeout=5.0)
    return next(r for r in rows.json() if r["id"] == sid)


def _wait_rest(base: str, sid: str, *, unread: bool, timeout: float = 20.0) -> dict:
    """Poll the REST row until its ``unread`` equals *unread*; returns the row."""
    deadline = time.monotonic() + timeout
    row = _rest_row(base, sid)
    while row["unread"] is not unread:
        assert time.monotonic() < deadline, f"unread never became {unread}: {row}"
        time.sleep(0.1)
        row = _rest_row(base, sid)
    return row


def _store_row_js() -> str:
    return (
        "(id) => { const v = App.store.peek('sessions').value || [];"
        " return v.find((r) => r.id === id) || null; }"
    )


def _wait_reply_seq(page: Page, sid: str, n: int, timeout: float = 20000) -> None:
    """Wait until the page's store row for *sid* has ``reply_seq`` >= *n*: the reply landed."""
    page.wait_for_function(
        "([id, n]) => { const v = App.store.peek('sessions').value || [];"
        " const r = v.find((x) => x.id === id); return !!r && r.reply_seq >= n; }",
        arg=[sid, n],
        timeout=timeout,
    )


def _open(page: Page, base: str, sid: str) -> None:
    """Deep link to a chat and wait until it is joined."""
    _nav.goto(page, base, f"chats/{_nav.seg(sid)}")
    page.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=PUSH)


def _send(page: Page, text: str) -> None:
    box = page.locator('[data-testid="chat-input"]')
    box.fill(text)
    box.press("Enter")


def _li(page: Page, sid: str):
    return page.locator("li").filter(has=_chats.chat_row(page, sid))


def _make_unread(app: SeededApp, page: Page, sid: str, delay_ms: int = 2500) -> None:
    """Window *page* sends a message in chat *sid*, then leaves Chats before the reply lands."""
    _set_delay(app.base_url, app.provider_id, delay_ms)
    _open(page, app.base_url, sid)
    _send(page, "go")
    _nav.open_destination(page, "settings")
    _wait_rest(app.base_url, sid, unread=True)


def _window_b(browser: Browser, base: str, route: str, **kwargs) -> Page:
    """A second window: a separate credentialed context, entered on *route*."""
    ctx = credentialed_context(browser, base, **kwargs)
    b = ctx.new_page()
    _nav.goto(b, base, route)
    return b


class _Events(list):
    """The event record; keeps its page, because the sync Playwright API delivers socket
    events only while the test is inside a Playwright call (never in a ``time.sleep``)."""

    def __init__(self, page: Page) -> None:
        super().__init__()
        self.page = page


def _events(page: Page) -> _Events:
    """A live, ordered record of the page's chat-socket traffic that matters to viewing:
    ``viewing:on`` / ``viewing:off`` / ``join:<id>`` sent and ``joined:<id>`` received."""
    out = _Events(page)

    def on_ws(ws) -> None:  # noqa: ANN001
        def add(kind: str):
            def handler(payload) -> None:  # noqa: ANN001
                try:
                    m = json.loads(payload)
                except (TypeError, ValueError):
                    return
                if not isinstance(m, dict):
                    return
                if kind == "sent":
                    if m.get("action") == "viewing":
                        out.append("viewing:on" if m.get("on") else "viewing:off")
                    elif m.get("action") == "join":
                        out.append("join:" + str(m.get("session_id")))
                elif m.get("type") == "session_joined":
                    out.append("joined:" + str(m.get("session_id")))

            return handler

        ws.on("framesent", add("sent"))
        ws.on("framereceived", add("recv"))

    page.on("websocket", on_ws)
    return out


def _assert_on_waits_for_joined(seq: list[str]) -> None:
    """The safety rule on the wire: no ``viewing:on`` between a ``join`` and its ``joined``."""
    pending: str | None = None
    for item in seq:
        if item.startswith("join:"):
            pending = item[len("join:") :]
        elif item.startswith("joined:") and pending == item[len("joined:") :]:
            pending = None
        elif item == "viewing:on":
            assert pending is None, f"viewing on sent while joining {pending}: {seq}"


def _no_errors(page: Page) -> None:
    expect(page.locator('[data-testid="error-banner"], .ui-banner--error')).to_have_count(0)


# ── 1, 2: a reply while A is away; A opening clears it in B ─────────────────


def test_a_reply_while_away_is_unread_in_b_and_opening_clears_it(
    app_with_agent: SeededApp, page: Page, browser: Browser
) -> None:
    app = app_with_agent
    x, y = _seed(app, "Chat X"), _seed(app, "Chat Y", 40)
    b = _window_b(browser, app.base_url, f"chats/{_nav.seg(y)}")
    b.wait_for_function(_chats._JOINED_ID_JS, arg=y, timeout=PUSH)
    expect(_chats.chat_row(b, x)).to_be_visible(timeout=PUSH)
    expect(_li(b, x).locator(ANY)).to_have_count(0)

    _make_unread(app, page, x)

    # B sees the dot, the semibold title and ", Unread" without any action.
    expect(_li(b, x).locator(NEW)).to_have_count(1, timeout=PUSH)
    expect(_chats.chat_row(b, x)).to_contain_text("Unread")
    expect(_chats.chat_row(b, x).locator(".ui-list-pane-label")).to_have_css("font-weight", "600")
    expect(_li(b, y).locator(ANY)).to_have_count(0)
    # So does the window that sent the message, once it is back on Chats and not on that chat.
    _no_errors(b)

    # A opens the chat: B's row clears with no reload.
    _nav.open_destination(page, "chats")
    _chats.open_chat(page, x)
    expect(_li(b, x).locator(ANY)).to_have_count(0, timeout=PUSH)
    expect(_chats.chat_row(b, x)).not_to_contain_text("Unread")
    _wait_rest(app.base_url, x, unread=False)
    _no_errors(page)
    _no_errors(b)


# ── 3: a reply that finishes while the chat is on screen never shows a dot ──


def test_a_reply_while_on_screen_never_shows_the_dot(
    app_with_agent: SeededApp, page: Page, browser: Browser
) -> None:
    app = app_with_agent
    x, y = _seed(app, "Chat X"), _seed(app, "Chat Y", 40)
    _set_delay(app.base_url, app.provider_id, 1500)
    b = _window_b(browser, app.base_url, f"chats/{_nav.seg(y)}")
    b.wait_for_function(_chats._JOINED_ID_JS, arg=y, timeout=PUSH)
    _open(page, app.base_url, x)
    _send(page, "while you watch")
    # Wait for the reply to land (the store's reply_seq advanced), THEN assert no dot.
    _wait_reply_seq(page, x, 1)
    _wait_reply_seq(b, x, 1)
    page.wait_for_timeout(400)
    expect(_li(page, x).locator(ANY)).to_have_count(0)
    expect(_li(b, x).locator(ANY)).to_have_count(0)
    assert _rest_row(app.base_url, x)["unread"] is False
    _no_errors(page)
    _no_errors(b)


# ── 4: a reload keeps it ────────────────────────────────────────────────────


def test_a_reload_keeps_the_unread_row(
    app_with_agent: SeededApp, page: Page, browser: Browser
) -> None:
    app = app_with_agent
    x, y = _seed(app, "Chat X"), _seed(app, "Chat Y", 40)
    b = _window_b(browser, app.base_url, f"chats/{_nav.seg(y)}")
    _make_unread(app, page, x)
    _wait_reply_seq(b, x, 1)
    b.reload()
    _nav.wait_router_started(b)
    _wait_reply_seq(b, x, 1)
    expect(_li(b, x).locator(NEW)).to_have_count(1, timeout=PUSH)
    expect(_chats.chat_row(b, x)).to_contain_text("Unread")
    _no_errors(b)


# ── 5: a server restart keeps it ────────────────────────────────────────────


def test_a_server_restart_keeps_the_unread_row(
    app_restartable: RestartableApp, page: Page, browser: Browser
) -> None:
    app = app_restartable
    base = app.base_url
    x = seed_session(base, app.agent_name, "Chat X", datetime.now(UTC) - timedelta(minutes=30))
    y = seed_session(base, app.agent_name, "Chat Y", datetime.now(UTC) - timedelta(minutes=40))
    # The two-window helpers take a SeededApp; the restartable handle has the same fields.
    seeded = SeededApp(base_url=base, provider_id=app.provider_id, agent_name=app.agent_name)
    b = _window_b(browser, base, f"chats/{_nav.seg(y)}")
    b.wait_for_function(_chats._JOINED_ID_JS, arg=y, timeout=PUSH)
    _make_unread(seeded, page, x)
    expect(_li(b, x).locator(NEW)).to_have_count(1, timeout=PUSH)
    # Count the list_sessions B sends: a reconnect re-lists, which proves it reconnected.
    b.evaluate(
        """() => {
          window.__listCount = 0;
          const orig = WebSocket.prototype.send;
          WebSocket.prototype.send = function (d) {
            try { if (JSON.parse(d).action === 'list_sessions') window.__listCount++; } catch (e) {}
            return orig.call(this, d);
          };
        }"""
    )
    app.restart()
    b.wait_for_function("() => window.__listCount >= 1", timeout=30000)
    _wait_reply_seq(b, x, 1)
    expect(_li(b, x).locator(NEW)).to_have_count(1, timeout=PUSH)
    expect(_chats.chat_row(b, x)).to_contain_text("Unread")
    _no_errors(b)


# ── 6: the drawer ───────────────────────────────────────────────────────────


def test_a_drawer_reply_with_the_drawer_closed_is_unread_and_opening_clears_it(
    app_with_agent: SeededApp, page: Page
) -> None:
    base = app_with_agent.base_url
    _drawer.ready_with_reply(base, "Drawer says hi", delay_ms=2500)
    _drawer.boot(page, base, "library")
    _drawer.open_drawer(page)
    _drawer.send(page, "hello")
    sid = _drawer.wait_joined(page)
    # Close it before the reply lands; the window never enters Chats (the idle rule would
    # open and read list[0], DD4a).
    page.evaluate("() => App.gleepglorpDrawer.close()")
    expect(page.locator(_drawer.DRAWER)).to_be_hidden()
    row = _wait_rest(base, sid, unread=True)
    assert row["platform"] is None and row["reply_seq"] >= 1
    # The window's store sees the same row (the drawer catches up through the store).
    _wait_reply_seq(page, sid, 1)
    assert page.evaluate(_store_row_js(), sid)["unread"] is True
    # Opening the drawer shows the chat: read.
    _drawer.open_drawer(page)
    _wait_rest(base, sid, unread=False)
    assert "library" in _nav.current_route(page)


# ── 7: the arrival rule at 767 / 768 / 1440 and the crossing ────────────────


def _arrival(app: SeededApp, page: Page, browser: Browser, width: int):
    x = _seed(app, "Chat X")
    _make_unread(app, page, x)
    ctx = credentialed_context(browser, app.base_url, viewport={"width": width, "height": 800})
    c = ctx.new_page()
    # Arrive by the rail (a bare Chats destination: below 768 px the list pane shows, a boot
    # or deep link onto a chat would show its pane).
    _nav.goto(c, app.base_url, "settings")
    _nav.open_destination(c, "chats")
    # The idle rule opens list[0] (X, the newest) at every width.
    c.wait_for_function(_chats._JOINED_ID_JS, arg=x, timeout=PUSH)
    return x, c


@pytest.mark.parametrize("width", [768, 1440])
def test_arriving_at_chats_at_768_and_wider_reads_the_newest_chat(
    app_with_agent: SeededApp, page: Page, browser: Browser, width: int
) -> None:
    x, c = _arrival(app_with_agent, page, browser, width)
    _wait_rest(app_with_agent.base_url, x, unread=False)
    _no_errors(c)


def test_arriving_below_768_reads_nothing_until_the_pane_shows_and_crossing_marks(
    app_with_agent: SeededApp, page: Page, browser: Browser
) -> None:
    base = app_with_agent.base_url
    x, c = _arrival(app_with_agent, page, browser, 767)
    # The chat is bound but the list is on screen: nothing is read.
    c.wait_for_timeout(700)
    assert _rest_row(base, x)["unread"] is True
    expect(_li(c, x).locator(NEW)).to_have_count(1)
    # Crossing to 768 shows both panes: the bound chat is viewed and read.
    c.set_viewport_size({"width": 768, "height": 800})
    _wait_rest(base, x, unread=False)
    expect(_li(c, x).locator(ANY)).to_have_count(0, timeout=PUSH)
    _no_errors(c)


# ── 8: visibility ───────────────────────────────────────────────────────────


def test_a_hidden_page_is_not_viewing_and_a_blurred_one_is(
    app_with_agent: SeededApp, page: Page
) -> None:
    app = app_with_agent
    x = _seed(app, "Chat X")
    _set_delay(app.base_url, app.provider_id, 1500)
    ev = _events(page)
    _open(page, app.base_url, x)
    page.wait_for_function(
        "() => App.areas.find((a) => a.id === 'chat')._sessionState().name === 'joined'"
    )
    assert _wait_events(ev, "viewing:on")
    ev.clear()

    # Hidden: `off` is sent; a reply that lands meanwhile is unread.
    fake_hidden(page, True)
    assert _wait_events(ev, "viewing:off")
    _send(page, "while hidden")
    _wait_reply_seq(page, x, 1)
    row = _wait_rest(app.base_url, x, unread=True)
    assert row["reply_seq"] == 1
    # Back: `on` is sent and the server marks the chat read.
    fake_hidden(page, False)
    assert _wait_events(ev, "viewing:on")
    _wait_rest(app.base_url, x, unread=False)

    # Visible but unfocused still counts as viewing: no `off`, a reply stays read.
    ev.clear()
    page.evaluate("() => window.dispatchEvent(new Event('blur'))")
    _send(page, "while blurred")
    _wait_reply_seq(page, x, 2)
    page.wait_for_timeout(400)
    assert "viewing:off" not in ev, ev
    assert _rest_row(app.base_url, x)["unread"] is False
    _no_errors(page)


def _wait_events(ev: _Events, item: str, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while item not in ev:
        if time.monotonic() > deadline:
            return False
        ev.page.wait_for_timeout(50)
    return True


# ── 9: the frames ───────────────────────────────────────────────────────────


def test_viewing_is_sent_on_change_only_in_the_safe_order_and_re_sent_after_a_reconnect(
    app_with_agent: SeededApp, page: Page
) -> None:
    app = app_with_agent
    x, y = _seed(app, "Chat X"), _seed(app, "Chat Y", 40)
    ev = _events(page)
    _open(page, app.base_url, x)
    assert _wait_events(ev, "viewing:on")
    page.wait_for_timeout(300)
    # One `on` after the join and its reply, and nothing else about viewing.
    assert [e for e in ev if e.startswith("viewing")] == ["viewing:on"], ev
    assert ev.index(f"joined:{x}") < ev.index("viewing:on"), ev

    # A switch inside Chats: off, then join, then (after session_joined) on.
    ev.clear()
    _chats.open_chat(page, y)
    assert _wait_events(ev, "viewing:on")
    assert ev == ["viewing:off", f"join:{y}", f"joined:{y}", "viewing:on"], ev
    _assert_on_waits_for_joined(ev)

    # A reconnect: the fresh socket is told `on` again.
    ev.clear()
    page.evaluate("() => App.areas.find((a) => a.id === 'chat')._ws().close()")
    deadline = time.monotonic() + 15
    while not (ev and ev[-1] == "viewing:on" and f"joined:{y}" in ev):
        assert time.monotonic() < deadline, ev
        page.wait_for_timeout(100)
    assert ev[0] == "viewing:on", ev  # re-sent at open, before the re-join
    _assert_on_waits_for_joined(ev)
    _no_errors(page)


def test_a_rapid_switch_through_an_unread_chat_reads_only_the_last(
    app_with_agent: SeededApp, page: Page, browser: Browser
) -> None:
    app = app_with_agent
    x = _seed(app, "Chat X", 20)
    y = _seed(app, "Chat Y", 40)
    z = _seed(app, "Chat Z", 50)
    maker = credentialed_context(browser, app.base_url).new_page()
    _make_unread(app, maker, y, delay_ms=1200)
    _make_unread(app, maker, z, delay_ms=1200)

    ev = _events(page)
    _open(page, app.base_url, x)
    assert _wait_events(ev, "viewing:on")
    ev.clear()
    # Both clicks run in ONE task, so no frame of Y's join is handled between them.
    page.evaluate(
        """([a, b]) => {
          const row = (id) => document.querySelector(
            '[data-testid="chat-row"][data-id="' + id + '"]');
          row(a).click();
          row(b).click();
        }""",
        [y, z],
    )
    page.wait_for_function(_chats._JOINED_ID_JS, arg=z, timeout=PUSH)
    _wait_rest(app.base_url, z, unread=False)
    # Positive wait done (Z read, which follows Z's join): Y was never displayed, so it is
    # still unread.
    assert _rest_row(app.base_url, y)["unread"] is True
    assert "viewing:off" in ev and ev.index("viewing:off") < ev.index(f"join:{z}"), ev
    _assert_on_waits_for_joined(ev)
    _no_errors(page)
