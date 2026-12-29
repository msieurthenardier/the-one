"""M41 F1 L6 (DD13): the delete, purge, Purge now, agent delete, eviction and ``/reset`` sites.

Each site runs against the real database singleton and the real manager: live sub-agents are
seeded in several chats, the site is driven through its real handler, and after a settle exactly
the runs the site names are gone, their clients closed, and the others untouched.
"""

from __future__ import annotations

import asyncio
import json
import logging
from types import SimpleNamespace
from typing import Any

import pytest
from _subagent_env import Fn, Launched, ScriptLLM, World, asst, call
from httpx import ASGITransport, AsyncClient
from starlette.websockets import WebSocketDisconnect

from tests._api_app import shared_app
from tests._credential_helpers import auth_headers
from the_one.agent.config import AgentConfig
from the_one.config import settings
from the_one.db import _subagent_runs as store
from the_one.db.connection import get_connection
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository, SQLiteAgentStore
from the_one.encryption import get_encryptor
from the_one.interfaces.web import app as web_app
from the_one.interfaces.web.app import RestoredSession, Session
from the_one.llm.base import Message
from the_one.subagents.manager import get_manager


class FakeWS:
    """A WebSocket that plays a script of frames, then disconnects."""

    def __init__(self, script: list[dict]) -> None:
        self.script = list(script)
        self.sent: list[dict] = []

    async def accept(self) -> None:
        pass

    async def receive_text(self) -> str:
        await asyncio.sleep(0)
        if not self.script:
            raise WebSocketDisconnect()
        return json.dumps(self.script.pop(0))

    async def send_json(self, data: dict) -> None:
        self.sent.append(data)


class ResetAgent:
    max_iterations = 20
    stopped_at_step_limit = False

    class llm:  # noqa: N801
        max_context_tokens = 128_000

    def __init__(self) -> None:
        self.messages: list[Message] = []
        self._deferred_tool_calls = None
        self.resets = 0

    def reset(self) -> None:
        self.resets += 1


@pytest.fixture
async def w(isolated_db, monkeypatch):
    conn = await get_connection()
    store_ = SQLiteAgentStore(conn, get_encryptor(settings.data_dir))
    for name in ("ag", "other"):
        await store_.save(AgentConfig(name=name))
    chats = ChatSessionRepository(conn)
    for sid, agent in (("c1", "ag"), ("c2", "ag"), ("c3", "other")):
        await chats.create(ChatSession(id=sid, agent_name=agent, title="t"))
    world = World(env=SimpleNamespace(conn=conn), mgr=get_manager())  # type: ignore[arg-type]
    world.mgr.stop_wait_seconds = 0.4
    world.mgr.close_timeout_seconds = 0.5

    async def quiet(*a: Any, **kw: Any) -> None:
        return None

    monkeypatch.setattr(web_app, "_send_to_session", quiet)
    monkeypatch.setattr(web_app, "_save_session_to_db", quiet)
    yield world
    web_app._sessions.clear()
    await asyncio.gather(*world.mgr.reset_for_test(), return_exceptions=True)
    world.mgr.stop_wait_seconds = 5.0
    world.mgr.close_timeout_seconds = 5.0


async def live_run(world: World, chat: str, agent: str) -> Launched:
    """A sub-agent started and blocked inside a tool, in ``chat`` under ``agent``."""
    entered = asyncio.Event()

    async def body() -> str:
        entered.set()
        await asyncio.Event().wait()
        return "never"

    llm = ScriptLLM([asst("", call("t1", "work")), asst("report")])
    run = await world.launch(llm, Fn("work", body), chat=chat, agent_name=agent)
    await asyncio.wait_for(entered.wait(), 3)
    return run


@pytest.fixture
async def client(w):
    async with AsyncClient(
        transport=ASGITransport(app=shared_app()), base_url="http://test", headers=auth_headers()
    ) as c:
        yield c


# ── the delete, purge, Purge now and agent delete sites ──────────────────


async def ws_delete(client, sid: str) -> None:
    await web_app.websocket_endpoint(  # type: ignore[arg-type]
        FakeWS([{"action": "delete_session", "session_id": sid}])
    )


async def rest_delete(client, sid: str) -> None:
    assert (await client.delete(f"/api/chat/sessions/{sid}")).status_code == 200


async def rest_purge(client, sid: str) -> None:
    assert (await client.post(f"/api/chat/sessions/{sid}/purge")).status_code == 200


async def evict(client, sid: str) -> None:
    await web_app._evict_deleted_sessions([sid])


async def purge_now(client, sid: str) -> None:
    assert (await client.delete("/api/agents/ag/chat/sessions")).status_code == 200


async def delete_agent(client, sid: str) -> None:
    assert (await client.delete("/api/agents/ag")).status_code == 200


# site -> the chats whose runs it stops (of c1 and c2 under "ag", c3 under "other")
SITES = {
    "websocket-delete": (ws_delete, {"c1"}),
    "rest-delete": (rest_delete, {"c1"}),
    "rest-purge": (rest_purge, {"c1"}),
    "eviction": (evict, {"c1"}),
    "purge-now": (purge_now, {"c1", "c2"}),
    "agent-delete": (delete_agent, {"c1", "c2"}),
}


@pytest.mark.parametrize("site", list(SITES))
async def test_each_site_stops_the_sub_agents_it_names_and_no_others(
    w, client, site, caplog
) -> None:
    drive, stopped = SITES[site]
    runs = {
        "c1": await live_run(w, "c1", "ag"),
        "c2": await live_run(w, "c2", "ag"),
        "c3": await live_run(w, "c3", "other"),
    }
    with caplog.at_level(logging.ERROR):
        await drive(client, "c1")
        await w.settle()
    assert sorted(w.mgr.live_ids()) == sorted(r.id for c, r in runs.items() if c not in stopped)
    assert {c: r.llm.closed for c, r in runs.items()} == {
        c: int(c in stopped) for c in runs
    }  # a stopped run's client is closed; the others stay open
    # A step or ending write that lands after the delete is a quiet no-op.
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
    for sid in stopped:  # a chat that survives its site shows the ending, with its steps
        row = await store.get(w.conn, sid, runs[sid].id)
        assert row is None or row["state"] == store.STOPPED_WITH_TURN


# ── a deleted chat's running turn is cancelled (squawks 0515, 0429) ─────────


class CachedAgent(ResetAgent):
    async def aclose(self) -> None:
        pass


async def held_turn(sid: str) -> asyncio.Task:
    """A fake running turn of ``sid``: a task registered in-flight, blocked until cancelled."""
    session = Session(id=sid, agent=CachedAgent(), created="2026-12-17T00:00:00+00:00")  # type: ignore[arg-type]
    web_app._sessions[sid] = session
    task = asyncio.get_running_loop().create_task(asyncio.Event().wait())
    web_app._session_inflight.setdefault(sid, set()).add(task)
    return task


async def chat_rows(w, ids: tuple[str, ...]) -> set[str]:
    marks = ", ".join("?" for _ in ids)
    async with w.conn.execute(f"SELECT id FROM chat_sessions WHERE id IN ({marks})", ids) as cur:
        return {r[0] for r in await cur.fetchall()}


@pytest.fixture
def inflight_clean():
    yield
    web_app._session_inflight.clear()
    web_app._cancel_tokens.clear()


async def test_the_websocket_delete_cancels_the_running_turn_and_tells_the_other_window(
    w, inflight_clean
) -> None:
    from the_one.sessions._broadcast import add_subscriber, remove_subscriber

    task = await held_turn("c1")
    other = FakeWS([])
    add_subscriber("c1", other)
    try:
        deleting = FakeWS([{"action": "delete_session", "session_id": "c1"}])
        await web_app.websocket_endpoint(deleting)  # type: ignore[arg-type]
    finally:
        remove_subscriber("c1", other)
    assert task.cancelled()
    assert "c1" not in web_app._sessions
    assert await chat_rows(w, ("c1",)) == set()  # no row left after the cancel
    assert [m["type"] for m in deleting.sent].count("session_deleted") == 1
    assert [m["type"] for m in other.sent].count("session_deleted") == 1


async def test_the_rest_delete_cancels_the_running_turn(w, client, inflight_clean) -> None:
    task = await held_turn("c1")
    assert (await client.delete("/api/chat/sessions/c1")).status_code == 200
    assert task.cancelled() and "c1" not in web_app._sessions
    assert await chat_rows(w, ("c1",)) == set()
    assert (await client.delete("/api/chat/sessions/nope")).status_code == 404  # evicts nothing


async def test_purge_now_cancels_and_evicts_the_agents_running_turns(
    w, client, inflight_clean
) -> None:
    mine, theirs = await held_turn("c1"), await held_turn("c3")
    assert (await client.delete("/api/agents/ag/chat/sessions")).status_code == 200
    assert mine.cancelled() and "c1" not in web_app._sessions
    assert not theirs.done() and "c3" in web_app._sessions  # another agent's chat is untouched
    assert await chat_rows(w, ("c1", "c2", "c3")) == {"c3"}
    theirs.cancel()


# ── the three /reset sites ───────────────────────────────────────────────


def cached(sid: str) -> Session:
    session = Session(id=sid, agent=ResetAgent(), created="2026-12-17T00:00:00+00:00")  # type: ignore[arg-type]
    web_app._sessions[sid] = session
    return session


class FakeRequest:
    headers = {"content-type": "application/json"}

    def __init__(self, payload: dict) -> None:
        self.payload = payload

    async def json(self) -> dict:
        return self.payload


async def reset_chat_route(sid: str) -> None:
    await web_app.chat_reset(FakeRequest({"session_id": sid}))  # type: ignore[arg-type]


async def reset_rest_chat(sid: str) -> None:
    out = await web_app.chat(FakeRequest({"message": "/reset", "session_id": sid}))  # type: ignore[arg-type]
    assert out["messages"][0]["content"] == "Context cleared."


async def reset_websocket(sid: str, monkeypatch) -> None:
    async def restored(session_id: str, **_kwargs) -> RestoredSession:
        return RestoredSession(web_app._sessions[session_id], web_app.SESSION_STATUS_OK)

    monkeypatch.setattr(web_app, "_get_or_restore_session", restored)
    await web_app.websocket_endpoint(  # type: ignore[arg-type]
        FakeWS([{"action": "join", "session_id": sid}, {"message": "/reset"}])
    )


@pytest.mark.parametrize("site", ["chat-reset-route", "rest-chat", "websocket"])
async def test_a_reset_stops_and_clears_the_chats_runs_so_the_next_is_s1(
    w, monkeypatch, site
) -> None:
    session = cached("c1")
    first = await live_run(w, "c1", "ag")
    other = await live_run(w, "c2", "ag")
    if site == "chat-reset-route":
        await reset_chat_route("c1")
    elif site == "rest-chat":
        monkeypatch.setattr(
            web_app,
            "_get_or_restore_session",
            lambda sid: asyncio.sleep(0, RestoredSession(session, web_app.SESSION_STATUS_OK)),
        )
        await reset_rest_chat("c1")
    else:
        await reset_websocket("c1", monkeypatch)
    await w.settle()
    assert session.agent.resets == 1
    assert w.mgr.live_ids() == [other.id]  # c1's run is stopped, c2's is not
    assert first.llm.closed == 1 and other.llm.closed == 0
    assert await store.list_for_chat(w.conn, "c1") == []  # the record is empty
    again = await store.create_run(
        w.conn,
        session_id="c1",
        name="n",
        task="t",
        provider_name="p",
        provider_type="mock",
        model="m",
        tool_call_id=None,
    )
    assert again["seq"] == 1  # the next sub-agent is s1
    assert len(await store.list_for_chat(w.conn, "c2")) == 1  # another chat's record is kept
