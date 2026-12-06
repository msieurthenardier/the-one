"""The viewing registry and the WS ``viewing`` action (Mission 38 F1, DD3/DD5).

Drives the real ``websocket_endpoint`` against the fake socket and fake factory of
``tests/test_ws_start_session.py``, with the turn-end hook registered the way the lifespan does
(a ``TestClient`` without ``with`` never runs it).
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from tests.test_ws_start_session import (
    STEP_TIMEOUT_S,
    Do,
    FakeWebSocket,
    WaitFrame,
    _drain_turns,
    _FakeFactory,
    _precreate,
    _Recorder,
    _reset_state,
    _sid,
    _start,
)
from the_one.db import _read_state, _session_changes, _write_lock
from the_one.db.connection import get_connection
from the_one.db.repositories import ChatSessionRepository
from the_one.interfaces.web import app as app_module
from the_one.interfaces.web.app import _inflight_tasks, websocket_endpoint
from the_one.sessions import _viewing
from the_one.sessions._locks import set_turn_end_hook


@pytest.fixture(autouse=True)
async def env(isolated_db, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[_Recorder]:  # noqa: ARG001
    rec = _Recorder()
    factory = _FakeFactory(rec)
    monkeypatch.setattr(app_module, "_get_factory", lambda: factory)
    _reset_state()
    _write_lock.reset_for_test()  # the module lock binds to the first loop that contends it
    _session_changes.clear_for_test()
    set_turn_end_hook(_read_state.make_turn_end_hook(get_connection))
    yield rec
    for t in list(_inflight_tasks):
        t.cancel()
    if _inflight_tasks:
        await asyncio.gather(*list(_inflight_tasks), return_exceptions=True)
    _reset_state()
    _session_changes.clear_for_test()


async def _seqs(sid: str) -> tuple[int, int]:
    row = await ChatSessionRepository(await get_connection()).get(sid)
    return row.reply_seq, row.read_seq


async def _settle_marks() -> None:
    tasks = list(_viewing._mark_tasks)
    if tasks:
        await asyncio.gather(*tasks)


async def _run(ws: FakeWebSocket) -> None:
    await asyncio.wait_for(websocket_endpoint(ws), STEP_TIMEOUT_S * 3)  # type: ignore[arg-type]
    await _drain_turns()


def _first_turn_done() -> Do:
    """Wait for the spawned turn (and its end hook) to finish while the socket is connected."""
    return Do(_drain_turns)


# ── registry semantics ───────────────────────────────────────────────────────────────────────


def test_registry_semantics() -> None:
    a, b = object(), object()
    assert _viewing.shows(a) is None and not _viewing.is_viewing(a)
    _viewing.set_shows(a, "s1")
    assert _viewing.shows(a) == "s1"
    assert not _viewing.is_viewed("s1")  # shows, but not viewing
    assert _viewing.set_viewing(a, True) is True
    assert _viewing.set_viewing(a, True) is False  # no change
    assert _viewing.is_viewed("s1") and not _viewing.is_viewed("s2")
    _viewing.set_shows(b, "s1")
    _viewing.set_viewing(b, True)
    _viewing.set_viewing(a, False)
    assert _viewing.is_viewed("s1")  # any viewing socket is enough
    _viewing.clear_shows_if(b, "other")
    assert _viewing.shows(b) == "s1"
    _viewing.clear_shows_if(b, "s1")
    assert _viewing.shows(b) is None and not _viewing.is_viewed("s1")
    _viewing.forget(a)
    assert _viewing.shows(a) is None
    _viewing.clear_for_test()
    assert _viewing._state == {}


# ── the WS action ────────────────────────────────────────────────────────────────────────────


async def test_a_reply_that_finishes_while_viewing_stays_read() -> None:
    sid = _sid(1)
    ws = FakeWebSocket(
        [
            {"action": "viewing", "on": True},
            _start(sid),
            WaitFrame("session_joined"),
            _first_turn_done(),
        ]
    )
    await _run(ws)
    assert await _seqs(sid) == (1, 1)


async def test_a_reply_that_finishes_while_shown_but_not_viewing_is_unread() -> None:
    sid = _sid(2)
    ws = FakeWebSocket([_start(sid), WaitFrame("session_joined"), _first_turn_done()])
    await _run(ws)
    assert await _seqs(sid) == (1, 0)


async def test_viewing_on_clears_an_unread_chat_and_off_does_not() -> None:
    sid = _sid(3)
    ws = FakeWebSocket(
        [
            _start(sid),
            _first_turn_done(),
            {"action": "viewing", "on": False},
            Do(_settle_marks),
            Do(lambda: _expect(sid, (1, 0))),
            {"action": "viewing", "on": True},
            Do(_settle_marks),
            Do(lambda: _expect(sid, (1, 1))),
        ]
    )
    await _run(ws)


async def _expect(sid: str, want: tuple[int, int]) -> None:
    assert await _seqs(sid) == want


async def test_a_non_bool_on_is_ignored() -> None:
    sid = _sid(4)
    ws = FakeWebSocket(
        [
            _start(sid),
            _first_turn_done(),
            {"action": "viewing", "on": "yes"},
            {"action": "viewing"},
            Do(_settle_marks),
            Do(lambda: _expect(sid, (1, 0))),
        ]
    )
    await _run(ws)


async def test_viewing_before_any_join_is_a_no_op() -> None:
    ws = FakeWebSocket([{"action": "viewing", "on": True}, {"action": "list_sessions"}])
    await _run(ws)
    assert ws.types() == ["session_list"]
    assert _viewing._mark_tasks == set()


async def test_a_repeated_viewing_on_with_nothing_unread_sends_no_push() -> None:
    sid = _sid(5)
    pushes: list[int] = []
    ws = FakeWebSocket(
        [
            {"action": "viewing", "on": True},
            _start(sid),
            _first_turn_done(),
            Do(lambda: _session_changes.add_listener(lambda: pushes.append(1))),
            {"action": "viewing", "on": True},
            {"action": "viewing", "on": True},
            Do(_settle_marks),
        ]
    )
    await _run(ws)
    assert pushes == []


async def test_a_degraded_join_counts_as_shows(env: _Recorder) -> None:
    sid = _sid(6)
    await _precreate(sid)
    app_module._sessions.clear()
    env.missing_agents.add("alpha")
    seen: dict[str, object] = {}

    async def probe() -> None:
        seen["shows"] = _viewing.shows(ws)
        seen["viewed"] = _viewing.is_viewed(sid)
        # a reply recorded now finds a viewer, so the chat stays read
        await _read_state.record_reply(await get_connection(), sid, _viewing.is_viewed)

    ws = FakeWebSocket(
        [
            {"action": "viewing", "on": True},
            {"action": "join", "session_id": sid},
            WaitFrame("session_joined"),
            Do(probe),
        ]
    )
    await _run(ws)
    assert app_module._sessions.get(sid) is None  # degraded: never bound in memory
    assert seen == {"shows": sid, "viewed": True}
    assert await _seqs(sid) == (1, 1)


async def test_leave_and_join_failed_and_delete_clear_shows() -> None:
    sid = _sid(7)
    seen: list[str | None] = []
    ws = FakeWebSocket(
        [
            _start(sid),
            Do(lambda: seen.append(_viewing.shows(ws))),
            {"action": "leave"},
            Do(lambda: seen.append(_viewing.shows(ws))),
            {"action": "join", "session_id": sid},
            WaitFrame("session_joined", 2),
            Do(lambda: seen.append(_viewing.shows(ws))),
            {"action": "join", "session_id": _sid(99)},
            WaitFrame("join_failed"),
            Do(lambda: seen.append(_viewing.shows(ws))),
            {"action": "join", "session_id": sid},
            WaitFrame("session_joined", 3),
            {"action": "delete_session", "session_id": sid},
            WaitFrame("session_deleted"),
            Do(lambda: seen.append(_viewing.shows(ws))),
        ]
    )
    await _run(ws)
    assert seen == [sid, None, sid, None, None]


async def test_disconnect_forgets_the_socket() -> None:
    sid = _sid(8)
    ws = FakeWebSocket([{"action": "viewing", "on": True}, _start(sid)])
    await _run(ws)
    assert _viewing.shows(ws) is None and not _viewing.is_viewing(ws)
    assert not _viewing.is_viewed(sid)


async def test_a_reply_recorded_while_a_mark_is_queued_on_the_write_lock_ends_read() -> None:
    sid = _sid(9)
    state: dict[str, object] = {}

    async def hold() -> None:
        conn = await get_connection()
        gate = asyncio.Event()

        async def holder() -> None:
            async with _write_lock.write_transaction(conn):
                await gate.wait()

        state["gate"] = gate
        state["holder"] = asyncio.create_task(holder())
        await asyncio.sleep(0)

    async def finish() -> None:
        conn = await get_connection()
        rec = asyncio.create_task(_read_state.record_reply(conn, sid, _viewing.is_viewed))
        await asyncio.sleep(0)
        state["gate"].set()  # type: ignore[attr-defined]
        await asyncio.gather(state["holder"], rec, *_viewing._mark_tasks)  # type: ignore[arg-type]

    ws = FakeWebSocket(
        [
            _start(sid),
            _first_turn_done(),
            Do(hold),
            {"action": "viewing", "on": True},
            Do(finish),
            Do(lambda: _expect(sid, (2, 2))),
        ]
    )
    await _run(ws)


# ── /reset clears unread on all three paths (DD7) ────────────────────────────────────────────


class _Req:
    def __init__(self, payload: dict) -> None:
        self._payload = payload
        self.headers = {"content-type": "application/json"}

    async def json(self) -> dict:
        return self._payload


async def test_reset_on_the_ws_message_path_clears_unread() -> None:
    sid = _sid(10)
    ws = FakeWebSocket(
        [
            _start(sid),
            _first_turn_done(),
            Do(lambda: _expect(sid, (1, 0))),
            {"action": "message", "message": "/reset"},
            WaitFrame("system"),
            Do(lambda: _expect(sid, (1, 1))),
        ]
    )
    await _run(ws)


async def test_reset_on_the_rest_routes_clears_unread() -> None:
    sid = _sid(11)
    sid2 = _sid(12)

    async def first() -> None:
        await _expect(sid, (1, 0))
        await app_module.chat_reset(_Req({"session_id": sid}))  # type: ignore[arg-type]
        await _expect(sid, (1, 1))

    async def second() -> None:
        await _expect(sid2, (1, 0))
        await app_module.chat(_Req({"message": "/reset", "session_id": sid2}))  # type: ignore[arg-type]
        await _expect(sid2, (1, 1))

    ws = FakeWebSocket(
        [
            _start(sid),
            _first_turn_done(),
            _start(sid2),
            _first_turn_done(),
            Do(first),
            Do(second),
        ]
    )
    await _run(ws)
