"""``GET /api/chat/search`` (M38 F2 L2, DD1) and the search timing in the unit tier."""

from __future__ import annotations

import json
import time
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient

from tests._api_app import shared_app
from tests._chat_search_fixtures import chat, fresh_index_state, requires_chat_search
from tests._credential_helpers import auth_headers
from tests._schema_template import connect_template_db
from the_one.db import _chat_search, _chat_search_backfill
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository

pytestmark = requires_chat_search


@pytest.fixture
async def env(tmp_path):
    conn = await connect_template_db(tmp_path / "s.db")
    await fresh_index_state(conn)
    _chat_search_backfill.clear_for_test()
    with patch("the_one.interfaces.web.api.get_connection", return_value=conn):
        async with AsyncClient(
            transport=ASGITransport(app=shared_app()),
            base_url="http://test",
            headers=auth_headers(),
        ) as c:
            yield c, conn
    _chat_search_backfill.clear_for_test()
    await conn.close()


async def _add(conn, sid: str, user: str, assistant: str | None, stamp: str) -> None:
    await ChatSessionRepository(conn).create(
        ChatSession(id=sid, messages=chat(user, assistant), updated_at=stamp)
    )


async def test_results_match_search_in_order_with_the_shape(env):
    c, conn = env
    await _add(conn, "old", "pelican facts", None, "2026-01-01T00:00:00+00:00")
    await _add(conn, "new", "more pelican facts", "pelicans fly", "2026-02-01T00:00:00+00:00")
    r = await c.get("/api/chat/search", params={"q": "pelican"})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"available", "indexing", "results"}
    assert body["available"] is True and body["indexing"] is False
    expected = (await _chat_search.search(conn, "pelican")).results
    assert [(h["id"], h["snippet"]) for h in body["results"]] == expected
    assert [h["id"] for h in body["results"]] == ["new", "old"]
    assert all(set(h) == {"id", "snippet"} for h in body["results"])


@pytest.mark.parametrize("params", [{}, {"q": ""}, {"q": "   "}, {"q": "ab"}])
async def test_blank_or_short_q_returns_no_results(env, params):
    c, _ = env
    r = await c.get("/api/chat/search", params=params)
    assert r.status_code == 200
    assert r.json() == {"available": True, "indexing": False, "results": []}


async def test_indexing_reflects_the_backfill(env, monkeypatch):
    c, _ = env
    monkeypatch.setattr(_chat_search_backfill, "_indexing", True)
    assert (await c.get("/api/chat/search", params={"q": "abc"})).json()["indexing"] is True


async def test_a_one_megabyte_q_is_refused_before_any_work():
    from fastapi import HTTPException

    from the_one.interfaces.web.chat_search_api import search_chats

    # httpx caps a URL at 65,536 characters, so the 1 MB case calls the route function itself.
    with pytest.raises(HTTPException) as info:
        await search_chats("hunter2-" * 131072)
    assert info.value.status_code == 422
    assert "hunter2" not in json.dumps(info.value.detail)


@pytest.mark.parametrize("length", [201, 60000])
async def test_an_overlong_q_is_a_422_that_never_echoes_it(env, length):
    c, _ = env
    secret = "hunter2-" * 200
    q = (secret * (length // len(secret) + 1))[:length]
    r = await c.get("/api/chat/search", params={"q": q})
    assert r.status_code == 422
    assert r.json()["detail"][0]["loc"] == ["query", "q"]
    assert "hunter2" not in r.text and len(r.text) < 400


async def test_a_200_character_q_is_allowed(env):
    c, _ = env
    assert (await c.get("/api/chat/search", params={"q": "x" * 200})).status_code == 200


# The 401 without a credential is pinned by tests/test_credential_gate.py (it gates every route;
# the shared app has no gate middleware).


# --- timing (unit tier) -----------------------------------------------------------------------

_WORDS = (
    "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar"
    " papa quebec romeo sierra tango uniform victor whiskey xray yankee zulu apple banana cherry"
    " mango melon peach plum grape lemon lime kiwi fig date nut seed root leaf stem bark"
).split()


async def test_search_cpu_p95_over_a_thousand_chats_is_under_1_s(tmp_path):
    # A regression alarm, not the product target (squawk 0483). CPU time (all threads, so the
    # database thread too), so that waiting for a busy host does not count.
    conn = await connect_template_db(tmp_path / "big.db")
    await fresh_index_state(conn)
    try:
        rows = []
        for i in range(1000):
            msgs = []
            for j in range(6):
                words = [_WORDS[(i * 7 + j * 3 + k) % len(_WORDS)] for k in range(40)]
                words.append(f"unique{i:04d}x")
                msgs.append(
                    {"role": "user" if j % 2 == 0 else "assistant", "content": " ".join(words)}
                )
            rows.append(
                (f"c{i}", json.dumps(msgs), f"2026-01-01T00:{i // 60:02d}:{i % 60:02d}+00:00")
            )
        await conn.executemany(
            "INSERT INTO chat_sessions (id, messages, updated_at) VALUES (?, ?, ?)", rows
        )
        await conn.commit()
        assert await _backfill(conn) == 1000
        queries = ["alpha", "banana", "unique0500x", "pap", "mango melon", "lemon lime kiwi", "zzz"]
        for q in queries:
            await _chat_search.search(conn, q)  # warm
        samples = []
        for _ in range(5):
            for q in queries:
                t0 = time.process_time()
                await _chat_search.search(conn, q)
                samples.append(time.process_time() - t0)
        samples.sort()
        p95 = samples[int(len(samples) * 0.95) - 1]
        assert p95 < 1.0, p95
    finally:
        await conn.close()


async def _backfill(conn) -> int:
    return await _chat_search_backfill.backfill(conn)
