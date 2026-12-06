# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""The Chats list search at 1,000 chats (Mission 38 Flight 2, Leg 4; DD8).

Writes 1,000 chats straight into a stopped server's database (the start-up backfill indexes
them: rows written after start-up are never backfilled), restarts it, waits for the index to
finish, then types 20 distinct message-only words and times each from the last keystroke to the
hit row (with its snippet) being visible. The 95th percentile must stay under 1 second; the
numbers are printed (``-s``) and recorded in the flight log.

Falls in the ``chats-list`` browser lane (``test_flow_chats_list_*``); needs the chat search
index (SQLite 3.45).
"""

from __future__ import annotations

import random
import sqlite3
import statistics
import time
from datetime import UTC, datetime, timedelta

import pytest
from _chat_search_fixtures import requires_chat_search
from browser import _chats_filter as F  # noqa: N812
from browser.conftest import RestartableApp, _teardown_proc
from playwright.sync_api import Page, expect

from the_one.db.codec import encode_messages
from the_one.llm.base import Message, Role

pytestmark = [pytest.mark.browser, requires_chat_search]

CHATS = 1000
SAMPLES = 20
WORDS = (
    "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar "
    "papa quebec romeo sierra tango uniform victor whiskey xray yankee zulu planning budget "
    "meeting draft review launch deploy server client report notes summary agenda design"
).split()


def _marker(i: int) -> str:
    return f"zorblat{i:04d}x"


def _write_chats(app: RestartableApp) -> None:
    rng = random.Random(7)
    now = datetime.now(UTC)
    conn = sqlite3.connect(str(app.data_dir / "the-one.db"), timeout=30)
    try:
        rows = []
        for i in range(CHATS):
            msgs = []
            for k in range(rng.randint(6, 24)):
                text = " ".join(rng.choice(WORDS) for _ in range(rng.randint(8, 60)))
                if k == 2 and i % 50 == 0:
                    text += f" and then we found {_marker(i)} in the notes"
                role = Role.USER if k % 2 == 0 else Role.ASSISTANT
                msgs.append(Message(role=role, content=text))
            stamp = (now - timedelta(minutes=i + 5)).isoformat()
            rows.append(
                (
                    f"timed-{i:04d}",
                    app.agent_name,
                    f"Chat {i:04d}",
                    encode_messages(msgs),
                    stamp,
                    stamp,
                )
            )
        conn.executemany(
            "INSERT INTO chat_sessions (id, agent_name, title, messages, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            rows,
        )
        conn.commit()
    finally:
        conn.close()


def test_search_stays_under_a_second_at_1000_chats(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    _teardown_proc(app.proc)
    _write_chats(app)
    app.restart()
    F.wait_indexed(app.base_url, _marker(0), 1, timeout=180)

    F.open_chats(page, app.base_url)
    expect(F.visible_rows(page)).to_have_count(CHATS + 0, timeout=60000)
    F.open_panel(page)
    box = F.search_box(page)

    hit_js = (
        "(id) => { const r = document.querySelector('[data-testid=\"chat-row\"][data-id=\"'+id+'\"]');"
        " if (!r || r.closest('li').hidden) return false;"
        " const rows = document.querySelectorAll('[data-testid=\"chat-row\"][data-id]');"
        " let shown = 0; rows.forEach((x) => { if (!x.closest('li').hidden) shown++; });"
        " return shown === 1 && !!r.querySelector('.ui-list-pane-snippet'); }"
    )
    times: list[float] = []
    for n in range(SAMPLES):
        i = n * 50
        box.fill("")
        page.wait_for_function(
            "(n) => document.querySelectorAll('[data-testid=\"chat-row\"][data-id]').length === n"
            " && !Array.from(document.querySelectorAll('li')).some((l) => l.hidden && l.querySelector('[data-id]'))",
            arg=CHATS,
            timeout=30000,
        )
        box.press_sequentially(_marker(i), delay=0)
        t0 = time.perf_counter()
        page.wait_for_function(hit_js, arg=f"timed-{i:04d}", timeout=10000, polling="raf")
        times.append(time.perf_counter() - t0)

    ordered = sorted(times)
    p50 = statistics.median(ordered)
    p95 = ordered[min(len(ordered) - 1, int(round(0.95 * len(ordered))) - 1)]
    print(
        f"\nchat search at {CHATS} chats: n={len(times)} p50={p50 * 1000:.0f} ms "
        f"p95={p95 * 1000:.0f} ms max={ordered[-1] * 1000:.0f} ms"
    )
    assert len(times) >= 20
    assert p95 < 1.0, f"p95 {p95:.3f}s over the 1 s bar: {times}"
