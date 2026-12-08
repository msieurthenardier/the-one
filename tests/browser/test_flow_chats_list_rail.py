"""The Chats rail item's unread count (Mission 38 Flight 1, Leg 4).

The rail item shows how many chats are unread, on every destination: hidden at 0, the count
otherwise, part of the link's accessible name ("Chats, 1 unread"). The count is the number of
store rows the server marks unread, so it is right after a reload and after a reply that lands
while the operator is on Settings, Agents or Library. Falls in the ``chats-list`` browser lane
(``test_flow_chats_list_*``).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from browser import _chats, _nav
from browser._credential_registry import auth_headers_for
from browser.seeders import SeededApp, seed_session
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

PUSH = 15000
BADGE = '[data-testid="rail-chats"] .ui-rail-badge'


def _seed(app: SeededApp, title: str, minutes_ago: int = 30) -> str:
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


def _set_delay(app: SeededApp, ms: int) -> None:
    r = httpx.put(
        f"{app.base_url}/api/providers/{app.provider_id}",
        json={"config": {"delay_ms": ms}},
        headers=auth_headers_for(app.base_url),
        timeout=5.0,
    )
    assert r.status_code == 200, r.text


def _unread_ids(base: str) -> set[str]:
    r = httpx.get(f"{base}/api/chat/sessions", headers=auth_headers_for(base), timeout=5.0)
    return {row["id"] for row in r.json() if row["unread"]}


def _wait_unread(base: str, sid: str, page: Page) -> None:
    page.wait_for_function(
        "async ([base, sid, h]) => { const r = await fetch(base + '/api/chat/sessions',"
        " {headers: h}); const rows = await r.json();"
        " const x = rows.find((v) => v.id === sid); return !!x && x.unread === true; }",
        arg=[base, sid, auth_headers_for(base)],
        timeout=PUSH,
    )


def _make_unread(app: SeededApp, page: Page, sid: str) -> None:
    """Send in chat *sid*, then leave Chats before the (delayed) reply lands."""
    _set_delay(app, 2500)
    _nav.goto(page, app.base_url, f"chats/{_nav.seg(sid)}")
    page.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=PUSH)
    box = page.locator('[data-testid="chat-input"]')
    box.fill("go")
    box.press("Enter")
    _nav.open_destination(page, "settings")
    _wait_unread(app.base_url, sid, page)


def _expect_count(page: Page, n: int) -> None:
    if n == 0:
        expect(page.locator(BADGE)).to_be_hidden(timeout=PUSH)
        expect(page.get_by_role("link", name="Chats", exact=True)).to_have_count(1)
        return
    expect(page.locator(BADGE)).to_have_text(str(n), timeout=PUSH)
    expect(page.get_by_role("link", name=f"Chats, {n} unread", exact=True)).to_have_count(1)


@pytest.mark.smoke
def test_a_reply_while_away_raises_the_rail_count_everywhere_and_reading_clears_it(
    app_with_agent: SeededApp, page: Page
) -> None:
    app = app_with_agent
    x = _seed(app, "Chat X")
    _seed(app, "Chat Y", 40)
    _nav.goto(page, app.base_url, "settings")
    _expect_count(page, 0)

    _make_unread(app, page, x)

    # Raised on Settings, then on Agents and Library, with no reload.
    _expect_count(page, 1)
    for dest in ("agents", "library", "settings"):
        _nav.open_destination(page, dest)
        _expect_count(page, 1)
    assert _unread_ids(app.base_url) == {x}

    # Reading the chat (Chats opens the newest, X) hides it, on that page and the others.
    _nav.open_destination(page, "chats")
    page.wait_for_function(_chats._JOINED_ID_JS, arg=x, timeout=PUSH)
    _expect_count(page, 0)
    _nav.open_destination(page, "library")
    _expect_count(page, 0)
    assert _unread_ids(app.base_url) == set()


def test_the_rail_count_survives_a_reload_and_counts_each_unread_chat(
    app_with_agent: SeededApp, page: Page
) -> None:
    app = app_with_agent
    x = _seed(app, "Chat X")
    y = _seed(app, "Chat Y", 40)
    _make_unread(app, page, x)
    _expect_count(page, 1)
    page.reload()
    _nav.wait_router_started(page)
    _expect_count(page, 1)

    _make_unread(app, page, y)
    _expect_count(page, 2)
    page.reload()
    _nav.wait_router_started(page)
    _expect_count(page, 2)
    expect(page.locator('[data-testid="error-banner"], .ui-banner--error')).to_have_count(0)
