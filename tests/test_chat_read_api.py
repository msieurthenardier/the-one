"""``POST /api/chat/sessions/read`` and the read-state strip on create/PUT (Mission 38 F1)."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient

from tests._api_app import shared_app
from tests._credential_helpers import auth_headers
from tests._schema_template import connect_template_db
from the_one.db import _read_state

NEVER = lambda _sid: False  # noqa: E731


@pytest.fixture
async def env(tmp_path):
    conn = await connect_template_db(tmp_path / "read.db")
    with patch("the_one.interfaces.web.api.get_connection", return_value=conn):
        transport = ASGITransport(app=shared_app())
        async with AsyncClient(
            transport=transport, base_url="http://test", headers=auth_headers()
        ) as c:
            yield c, conn
    await conn.close()


async def _make(c: AsyncClient, sid: str, **extra) -> None:
    r = await c.post("/api/chat/sessions", json={"id": sid, **extra})
    assert r.status_code == 201, r.text


async def _reply(conn, sid: str, n: int = 1) -> None:
    for _ in range(n):
        await _read_state.record_reply(conn, sid, NEVER)


async def test_marks_one_then_zero_on_repeat(env) -> None:
    c, conn = env
    await _make(c, "a")
    await _reply(conn, "a")
    body = {"sessions": [{"id": "a", "reply_seq": 1}]}
    assert (await c.post("/api/chat/sessions/read", json=body)).json() == {"marked": 1}
    assert (await c.post("/api/chat/sessions/read", json=body)).json() == {"marked": 0}
    row = next(r for r in (await c.get("/api/chat/sessions")).json() if r["id"] == "a")
    assert row["unread"] is False and row["reply_seq"] == 1


async def test_a_reply_after_the_snapshot_stays_unread_and_a_high_value_clamps(env) -> None:
    c, conn = env
    await _make(c, "a")
    await _make(c, "b")
    await _reply(conn, "a", 2)
    await _reply(conn, "b")
    r = await c.post(
        "/api/chat/sessions/read",
        json={"sessions": [{"id": "a", "reply_seq": 1}, {"id": "b", "reply_seq": 50}]},
    )
    assert r.json() == {"marked": 2}
    rows = {r["id"]: r for r in (await c.get("/api/chat/sessions")).json()}
    assert rows["a"]["unread"] is True and rows["a"]["reply_seq"] == 2
    assert rows["b"]["unread"] is False


async def test_unknown_ids_and_connector_chats_count_zero(env) -> None:
    c, conn = env
    await _make(c, "x", platform="discord")
    r = await c.post(
        "/api/chat/sessions/read",
        json={"sessions": [{"id": "x", "reply_seq": 3}, {"id": "nope", "reply_seq": 3}]},
    )
    assert r.json() == {"marked": 0}
    row = next(r for r in (await c.get("/api/chat/sessions")).json() if r["id"] == "x")
    assert row["unread"] is False


@pytest.mark.parametrize(
    "body",
    [
        {"sessions": "a"},
        {},
        {"sessions": ["a"]},
        {"sessions": [{"reply_seq": 1}]},
        {"sessions": [{"id": 5, "reply_seq": 1}]},
        {"sessions": [{"id": "a"}]},
        {"sessions": [{"id": "a", "reply_seq": "1"}]},
        {"sessions": [{"id": "a", "reply_seq": 1.5}]},
        {"sessions": [{"id": "a", "reply_seq": True}]},
        {"sessions": [{"id": "a", "reply_seq": -1}]},
    ],
)
async def test_bad_bodies_are_422_without_echoing_input(env, body) -> None:
    c, _ = env
    r = await c.post("/api/chat/sessions/read", json=body)
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, list) and all(set(d) == {"type", "loc", "msg"} for d in detail)
    assert "input" not in r.text


async def test_5001_entries_is_422_and_5000_is_accepted(env) -> None:
    c, _ = env
    over = {"sessions": [{"id": str(i), "reply_seq": 1} for i in range(5001)]}
    r = await c.post("/api/chat/sessions/read", json=over)
    assert r.status_code == 422
    ok = {"sessions": [{"id": str(i), "reply_seq": 1} for i in range(5000)]}
    assert (await c.post("/api/chat/sessions/read", json=ok)).json() == {"marked": 0}


async def test_create_ignores_a_client_reply_seq(env) -> None:
    c, _ = env
    r = await c.post("/api/chat/sessions", json={"id": "k", "reply_seq": 5, "read_seq": 2})
    assert r.status_code == 201
    assert r.json()["reply_seq"] == 0 and r.json()["unread"] is False


async def test_put_ignores_a_client_read_seq_and_keeps_the_stored_values(env) -> None:
    c, conn = env
    await _make(c, "p")
    await _reply(conn, "p", 3)
    r = await c.put("/api/chat/sessions/p", json={"title": "T", "read_seq": 9, "reply_seq": 0})
    assert r.status_code == 200
    assert r.json()["reply_seq"] == 3 and r.json()["unread"] is True
    async with conn.execute("SELECT reply_seq, read_seq FROM chat_sessions WHERE id='p'") as cur:
        assert tuple(await cur.fetchone()) == (3, 0)


async def test_the_route_needs_the_credential(tmp_path, monkeypatch) -> None:
    from the_one import api_credential
    from the_one.config import settings

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(api_credential, "_cache", {})
    monkeypatch.setattr(api_credential, "_sources", [api_credential.FileCredentialSource()])
    from the_one.interfaces.web.app import app  # the real app: its gate is registered

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as c:
        r = await c.post("/api/chat/sessions/read", json={"sessions": []})
    assert r.status_code == 401
