"""Chat read state (Mission 38 F1): ``reply_seq`` / ``read_seq`` and the turn-end hook."""

from __future__ import annotations

import asyncio

import aiosqlite
import pytest

from tests._schema_template import connect_template_db
from the_one.db import _read_state, _session_changes
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository
from the_one.sessions import _locks, _viewing, clear_for_test, track_turn


@pytest.fixture(autouse=True)
def _clean():
    clear_for_test()
    _session_changes.clear_for_test()
    yield
    clear_for_test()
    _session_changes.clear_for_test()


@pytest.fixture
async def conn(tmp_path):
    c = await connect_template_db(tmp_path / "rs.db")
    yield c
    await c.close()


async def _add(conn, sid="s1", platform=None) -> ChatSessionRepository:
    repo = ChatSessionRepository(conn)
    await repo.create(ChatSession(id=sid, platform=platform))
    return repo


async def _seqs(conn, sid="s1") -> tuple[int, int]:
    async with conn.execute(
        "SELECT reply_seq, read_seq FROM chat_sessions WHERE id=?", (sid,)
    ) as c:
        r = await c.fetchone()
    return r[0], r[1]


async def _updated_at(conn, sid="s1") -> str:
    async with conn.execute("SELECT updated_at FROM chat_sessions WHERE id=?", (sid,)) as c:
        return (await c.fetchone())[0]


def _getter(conn):
    async def get():
        return conn

    return get


async def test_a_new_chat_starts_read(conn) -> None:
    await _add(conn)
    assert await _seqs(conn) == (0, 0)


async def test_record_reply_counts_and_marks_unread(conn) -> None:
    await _add(conn)
    assert await _read_state.record_reply(conn, "s1", lambda _s: False) is True
    assert await _seqs(conn) == (1, 0)
    await _read_state.record_reply(conn, "s1", lambda _s: False)
    assert await _seqs(conn) == (2, 0)


async def test_record_reply_viewed_stays_read(conn) -> None:
    await _add(conn)
    await _read_state.record_reply(conn, "s1", lambda _s: True)
    assert await _seqs(conn) == (1, 1)


async def test_record_reply_evaluates_viewed_after_the_write_lock_is_held(conn) -> None:
    from the_one.db import _write_lock

    await _add(conn)
    seen: list[bool] = []

    def viewed(_sid: str) -> bool:
        seen.append(_write_lock._lock.locked())
        return False

    await _read_state.record_reply(conn, "s1", viewed)
    assert seen == [True]


async def test_connector_chat_never_changes(conn) -> None:
    await _add(conn, "c1", platform="discord")
    assert await _read_state.record_reply(conn, "c1", lambda _s: False) is False
    assert await _read_state.mark_viewed(conn, "c1") is False
    assert await _read_state.mark_read(conn, [("c1", 5)]) == 0
    assert await _seqs(conn, "c1") == (0, 0)


async def test_clear_unread_skips_a_connector_chat(conn) -> None:
    await _add(conn, "c1", platform="discord")
    await conn.execute("UPDATE chat_sessions SET reply_seq = 3, read_seq = 0 WHERE id = 'c1'")
    await conn.commit()
    calls: list[int] = []
    _session_changes.add_listener(lambda: calls.append(1))
    assert await _read_state.clear_unread(conn, "c1") is False
    assert await _seqs(conn, "c1") == (3, 0)
    assert calls == []


async def test_no_write_moves_updated_at(conn) -> None:
    await _add(conn)
    before = await _updated_at(conn)
    await _read_state.record_reply(conn, "s1", lambda _s: False)
    await _read_state.mark_viewed(conn, "s1")
    await _read_state.record_reply(conn, "s1", lambda _s: False)
    await _read_state.mark_read(conn, [("s1", 1)])
    await _read_state.clear_unread(conn, "s1")
    assert await _updated_at(conn) == before


async def test_notifies_only_when_a_row_changed(conn) -> None:
    await _add(conn)
    calls: list[int] = []
    _session_changes.add_listener(lambda: calls.append(1))
    await _read_state.mark_viewed(conn, "s1")  # nothing unread
    await _read_state.clear_unread(conn, "s1")
    await _read_state.mark_read(conn, [("s1", 3), ("nope", 1)])
    await _read_state.record_reply(conn, "nope", lambda _s: False)
    assert calls == []
    await _read_state.record_reply(conn, "s1", lambda _s: False)
    assert len(calls) == 1
    await _read_state.mark_viewed(conn, "s1")
    assert len(calls) == 2


async def test_mark_viewed_reads_everything_so_far(conn) -> None:
    await _add(conn)
    for _ in range(3):
        await _read_state.record_reply(conn, "s1", lambda _s: False)
    assert await _read_state.mark_viewed(conn, "s1") is True
    assert await _seqs(conn) == (3, 3)
    assert await _read_state.mark_viewed(conn, "s1") is False


async def test_mark_read_moves_once_then_zero(conn) -> None:
    await _add(conn)
    await _read_state.record_reply(conn, "s1", lambda _s: False)
    assert await _read_state.mark_read(conn, [("s1", 1)]) == 1
    assert await _read_state.mark_read(conn, [("s1", 1)]) == 0
    assert await _seqs(conn) == (1, 1)


async def test_mark_read_clamps_to_the_stored_reply_seq(conn) -> None:
    await _add(conn)
    await _read_state.record_reply(conn, "s1", lambda _s: False)
    assert await _read_state.mark_read(conn, [("s1", 99)]) == 1
    assert await _seqs(conn) == (1, 1)


async def test_mark_read_never_moves_backwards(conn) -> None:
    await _add(conn)
    for _ in range(3):
        await _read_state.record_reply(conn, "s1", lambda _s: False)
    await _read_state.mark_read(conn, [("s1", 3)])
    assert await _read_state.mark_read(conn, [("s1", 1)]) == 0
    assert await _seqs(conn) == (3, 3)


async def test_a_reply_after_the_callers_snapshot_stays_unread(conn) -> None:
    await _add(conn)
    await _read_state.record_reply(conn, "s1", lambda _s: False)
    await _read_state.record_reply(conn, "s1", lambda _s: False)  # landed after the snapshot of 1
    await _read_state.mark_read(conn, [("s1", 1)])
    assert await _seqs(conn) == (2, 1)


async def test_clear_unread_and_purge_messages(conn) -> None:
    repo = await _add(conn)
    await _read_state.record_reply(conn, "s1", lambda _s: False)
    assert await _read_state.clear_unread(conn, "s1") is True
    assert await _seqs(conn) == (1, 1)
    await _read_state.record_reply(conn, "s1", lambda _s: False)
    assert await _seqs(conn) == (2, 1)
    await repo.purge_messages("s1")
    assert await _seqs(conn) == (2, 2)


async def test_list_summaries_carries_the_counters(conn) -> None:
    repo = await _add(conn)
    await _read_state.record_reply(conn, "s1", lambda _s: False)
    [row] = await repo.list_summaries()
    assert (row.reply_seq, row.read_seq) == (1, 0)


async def test_create_and_update_never_write_the_counters(conn) -> None:
    repo = ChatSessionRepository(conn)
    await repo.create(ChatSession(id="s1", reply_seq=5, read_seq=2))
    assert await _seqs(conn) == (0, 0)
    await _read_state.record_reply(conn, "s1", lambda _s: False)
    session = await repo.get("s1")
    session.reply_seq, session.read_seq = 9, 9
    await repo.update(session)
    assert await _seqs(conn) == (1, 0)


async def test_unread_survives_a_new_connection_on_the_same_file(tmp_path) -> None:
    path = tmp_path / "restart.db"
    c1 = await connect_template_db(path)
    await _add(c1)
    await _read_state.record_reply(c1, "s1", lambda _s: False)
    await c1.close()
    c2 = await aiosqlite.connect(str(path))
    try:
        async with c2.execute("SELECT reply_seq, read_seq FROM chat_sessions") as c:
            assert tuple(await c.fetchone()) == (1, 0)
    finally:
        await c2.close()


# ── the turn-end hook, end to end through track_turn ─────────────────────────────────────────


async def test_a_normal_turn_records_unread(conn) -> None:
    await _add(conn)
    _locks.set_turn_end_hook(_read_state.make_turn_end_hook(_getter(conn)))
    async with track_turn("s1") as turn:
        turn.ran = True
    assert await _seqs(conn) == (1, 0)


async def test_a_turn_that_raises_records(conn) -> None:
    await _add(conn)
    _locks.set_turn_end_hook(_read_state.make_turn_end_hook(_getter(conn)))
    with pytest.raises(RuntimeError):
        async with track_turn("s1") as turn:
            turn.ran = True
            raise RuntimeError("x")
    assert await _seqs(conn) == (1, 0)


async def test_a_cancelled_turn_does_not_record(conn) -> None:
    await _add(conn)
    _locks.set_turn_end_hook(_read_state.make_turn_end_hook(_getter(conn)))
    inside = asyncio.Event()

    async def body() -> None:
        async with track_turn("s1") as turn:
            turn.ran = True
            inside.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(body())
    await inside.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert await _seqs(conn) == (0, 0)


async def test_not_ran_record_false_and_keyword_off_record_nothing(conn) -> None:
    await _add(conn)
    _locks.set_turn_end_hook(_read_state.make_turn_end_hook(_getter(conn)))
    async with track_turn("s1"):
        pass
    async with track_turn("s1") as turn:
        turn.ran = True
        turn.record = False
    async with track_turn("s1", record_reply=False) as turn:
        turn.ran = True
    assert await _seqs(conn) == (0, 0)


async def test_a_viewed_chat_stays_read_through_a_turn(conn) -> None:
    await _add(conn)
    ws = object()
    _viewing.set_shows(ws, "s1")
    _viewing.set_viewing(ws, True)
    _locks.set_turn_end_hook(_read_state.make_turn_end_hook(_getter(conn)))
    async with track_turn("s1") as turn:
        turn.ran = True
    assert await _seqs(conn) == (1, 1)


async def test_the_hook_reads_the_connection_at_call_time(conn) -> None:
    await _add(conn)
    holder = {"c": None}

    async def get():
        return holder["c"]

    _locks.set_turn_end_hook(_read_state.make_turn_end_hook(get))
    holder["c"] = conn  # set after the hook was built
    async with track_turn("s1") as turn:
        turn.ran = True
    assert await _seqs(conn) == (1, 0)


async def test_record_resume_records_once_and_skips_connector_chats(conn) -> None:
    await _add(conn)
    await _add(conn, "c1", platform="discord")
    await _read_state.record_resume(_getter(conn), ChatSession(id="s1"))
    await _read_state.record_resume(_getter(conn), ChatSession(id="c1", platform="discord"))
    assert await _seqs(conn) == (1, 0)
    assert await _seqs(conn, "c1") == (0, 0)


async def test_record_resume_swallows_a_failure() -> None:
    async def broken():
        raise RuntimeError("no connection")

    await _read_state.record_resume(broken, ChatSession(id="s1"))
