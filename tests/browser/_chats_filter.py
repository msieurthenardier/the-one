"""Locators and seeding helpers for the Chats list's Search and filter panel (M38 F2 L4).

Shared by the ``test_flow_chats_list_*`` search, filter and Mark read files. The panel's test
ids are in ``docs/ui-testid-registry.md``; agent menu items share one test id and are told
apart by accessible name (``agent_item``).
"""

from __future__ import annotations

import re
import sqlite3
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from browser import _chats, _nav
from browser._credential_registry import auth_headers_for
from browser.seeders import SeededApp, seed_session
from playwright.sync_api import Locator, Page, expect

PUSH = 15000


def msgs(user: str, assistant: str = "ok") -> list[dict]:
    return [{"role": "user", "content": user}, {"role": "assistant", "content": assistant}]


def seed(
    app: SeededApp,
    title: str,
    *,
    agent: str | None = "default",
    minutes_ago: int = 30,
    user: str = "earlier",
    assistant: str = "earlier reply",
) -> str:
    """A web chat with one finished exchange, *minutes_ago* in the past (agent None: none)."""
    when = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    name = app.agent_name if agent == "default" else agent
    return seed_session(app.base_url, name, title, when, messages=msgs(user, assistant))


def open_chats(page: Page, base: str) -> None:
    _nav.goto(page, base, "chats")
    expect(page.locator('[data-testid="chats-filter"]')).to_be_attached(timeout=PUSH)


def chat_row_for(page: Page, sid: str) -> Locator:
    return _chats.chat_row(page, sid)


def panel(page: Page) -> Locator:
    return page.locator('[data-testid="chats-filter"]')


def summary(page: Page) -> Locator:
    return page.locator('[data-testid="chats-filter-summary"]')


def open_panel(page: Page) -> None:
    if panel(page).get_attribute("open") is None:
        summary(page).click()
    expect(search_box(page)).to_be_visible()


def search_box(page: Page) -> Locator:
    return page.locator('[data-testid="chats-search"]')


def message_toggle(page: Page) -> Locator:
    return page.locator('[data-testid="chats-search-message-text"]')


def set_message_text(page: Page, on: bool) -> None:
    """Flip "Include message text" through its visible label (the native input is covered)."""
    if message_toggle(page).is_checked() != on:
        page.get_by_text("Include message text", exact=True).click()
    assert message_toggle(page).is_checked() == on


def unread_btn(page: Page) -> Locator:
    return page.locator('[data-testid="chats-filter-unread"]')


def az_btn(page: Page) -> Locator:
    return page.locator('[data-testid="chats-filter-az"]')


def agent_trigger(page: Page) -> Locator:
    return page.locator('[data-testid="chats-filter-agent"]')


def agent_menu(page: Page) -> Locator:
    return page.locator('[data-testid="chats-filter-agent-menu"]')


def agent_item(page: Page, name: str) -> Locator:
    return agent_menu(page).get_by_role(
        "menuitemcheckbox", name=re.compile(rf"^{re.escape(name)}(\s*,\s*\d+)?$")
    )


def mark_read(page: Page) -> Locator:
    return page.locator('[data-testid="chats-mark-read"]')


def msg_note(page: Page) -> Locator:
    return page.locator('[data-testid="chats-search-note"]')


def clear_action(page: Page) -> Locator:
    return page.locator('[data-testid="chats-filter-clear"]')


def header_note(page: Page) -> str:
    """The collapsed header's note: the summary text after "Search and filter"."""
    text = " ".join(summary(page).inner_text().split())
    return text.replace("Search and filter", "", 1).strip()


def visible_rows(page: Page) -> Locator:
    return page.locator('[data-testid="chat-row"][data-id]:visible')


def titles(page: Page) -> list[str]:
    """The visible session rows' titles, top to bottom."""
    rows = visible_rows(page)
    out = []
    for i in range(rows.count()):
        out.append(rows.nth(i).inner_text().split("\n")[0].strip())
    return out


def expect_titles(page: Page, want: list[str], timeout: float = 8000) -> None:
    """Wait until the visible rows' titles equal *want* (order as listed)."""
    deadline = time.monotonic() + timeout / 1000
    got: list[str] = []
    while time.monotonic() < deadline:
        got = titles(page)
        if got == want:
            return
        time.sleep(0.05)
    raise AssertionError(f"visible titles {got!r} != {want!r}")


def expect_title_set(page: Page, want: set[str], timeout: float = 8000) -> None:
    deadline = time.monotonic() + timeout / 1000
    got: list[str] = []
    while time.monotonic() < deadline:
        got = titles(page)
        if set(got) == want and len(got) == len(want):
            return
        time.sleep(0.05)
    raise AssertionError(f"visible titles {got!r} != {sorted(want)!r}")


def type_query(page: Page, text: str) -> None:
    open_panel(page)
    box = search_box(page)
    box.fill("")
    box.press_sequentially(text)


def rest_rows(base: str) -> list[dict]:
    r = httpx.get(f"{base}/api/chat/sessions", headers=auth_headers_for(base), timeout=5.0)
    return r.json()


def wait_indexed(base: str, word: str, want: int, timeout: float = 30.0) -> None:
    """Poll the search route until *word* finds *want* chats and indexing is done."""
    deadline = time.monotonic() + timeout
    body: dict = {}
    while time.monotonic() < deadline:
        body = httpx.get(
            f"{base}/api/chat/search",
            params={"q": word},
            headers=auth_headers_for(base),
            timeout=10.0,
        ).json()
        if not body.get("indexing") and len(body.get("results", [])) >= want:
            return
        time.sleep(0.2)
    raise AssertionError(f"search for {word!r} never found {want}: {body}")


def row_ids(page: Page) -> list[str]:
    return page.evaluate(
        "() => Array.from(document.querySelectorAll('[data-testid=\"chat-row\"][data-id]'))"
        ".filter((r) => !r.closest('li').hidden).map((r) => r.dataset.id)"
    )


def store_unread(page: Page) -> int:
    return page.evaluate(
        "() => (App.store.peek('sessions').value || []).filter((r) => r.unread).length"
    )


def set_unread(data_dir: Path, *sids: str, reply_seq: int = 1) -> None:
    """Make the chats unread by writing the stored read state (reply_seq above read_seq).

    The write goes straight to the app's database; call ``refresh_store`` for the page to see it.
    """
    conn = sqlite3.connect(str(data_dir / "the-one.db"), timeout=10)
    try:
        for sid in sids:
            conn.execute(
                "UPDATE chat_sessions SET reply_seq = ?, read_seq = 0 WHERE id = ?",
                (reply_seq, sid),
            )
        conn.commit()
    finally:
        conn.close()


def refresh_store(page: Page) -> None:
    """Ask the page's `sessions` store for the server's current list (as the push would)."""
    page.evaluate("() => App.store.get('sessions', { force: true }).then(() => true)")


def read_seqs(data_dir: Path) -> dict[str, tuple[int, int]]:
    """{id: (reply_seq, read_seq)} straight from the database (read-only)."""
    conn = sqlite3.connect(f"file:{data_dir / 'the-one.db'}?mode=ro", uri=True, timeout=10)
    try:
        rows = conn.execute("SELECT id, reply_seq, read_seq FROM chat_sessions").fetchall()
    finally:
        conn.close()
    return {r[0]: (r[1], r[2]) for r in rows}
