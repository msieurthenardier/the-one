"""Chunked bulk chat deletes keep the erasure contract (M38 F2 L5, DD5).

``delete_older_than`` (the retention sweep), ``delete_all_for_agent`` and an agent delete remove
many chats. Each runs as chunks of WHOLE chats, one ``write_transaction`` per chunk, so the write
lock is never held for the whole delete, and no chat's delete is ever separated from its erasure
from the search index.
"""

from __future__ import annotations

import asyncio
import contextlib

import pytest
from cryptography.fernet import Fernet

from tests._chat_search_fixtures import (
    assert_erased,
    chat,
    doc_row,
    fresh_index_state,
    fts_rowids,
    leftovers,
    requires_chat_search,
)
from tests._schema_template import connect_template_db
from the_one.agent.config import AgentConfig
from the_one.db import _chat_chunks, _chat_search, _session_changes, _write_lock
from the_one.db._write_lock import write_transaction
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository, SQLiteAgentStore
from the_one.encryption import Encryptor

pytestmark = requires_chat_search

OLD = "2020-01-01T00:00:00+00:00"
CUTOFF = "2021-01-01T00:00:00+00:00"
NEW = "2026-06-01T00:00:00+00:00"


@pytest.fixture(autouse=True)
def _fresh_write_lock():
    """A contended asyncio.Lock binds to the first loop that waits on it: give each test its own."""
    _write_lock.reset_for_test()
    yield
    _write_lock.reset_for_test()


@pytest.fixture
async def conn(tmp_path):
    connection = await connect_template_db(tmp_path / "t.db")
    await fresh_index_state(connection)
    yield connection
    await connection.close()


def _word(i: int) -> str:
    """A word per chat that shares no trigram with another chat's word or with the bystander's.

    Six CJK characters, a different block of six per chat, so every trigram is the chat's own.
    """
    return "".join(chr(0x4E00 + i * 6 + k) for k in range(6))


def _sid(i: int) -> str:
    return f"c{i:02d}"


class World:
    def __init__(self, conn, tmp_path):
        self.conn = conn
        self.repo = ChatSessionRepository(conn)
        key = Fernet.generate_key()
        self.store = SQLiteAgentStore(conn, Encryptor(key, key_path=tmp_path / "k.key"))
        self.docs: dict[str, int] = {}

    async def build(self, count: int, *, agent: str = "ag", updated_at: str = OLD):
        await self.store.save(AgentConfig(name=agent))
        await self.store.save(AgentConfig(name="other"))
        for i in range(count):
            await self.repo.create(
                ChatSession(
                    id=_sid(i),
                    agent_name=agent,
                    messages=chat(f"tell me about {_word(i)}", f"{_word(i)} it is"),
                    updated_at=updated_at,
                )
            )
            self.docs[_sid(i)] = (await doc_row(self.conn, _sid(i)))[0]
        await self.repo.create(
            ChatSession(id="bystander", agent_name="other", messages=chat("plumbing here"))
        )

    async def assert_gone(self, i: int) -> None:
        assert_erased(await leftovers(self.conn, _sid(i), self.docs[_sid(i)], _word(i)))
        async with self.conn.execute(
            "SELECT count(*) FROM chat_sessions WHERE id = ?", (_sid(i),)
        ) as cur:
            assert (await cur.fetchone())[0] == 0

    async def assert_kept(self, i: int) -> None:
        doc = await doc_row(self.conn, _sid(i))
        assert doc is not None and await fts_rowids(self.conn, doc[0])
        assert [s for s, _ in (await _chat_search.search(self.conn, _word(i))).results] == [_sid(i)]

    async def assert_bystander_kept(self) -> None:
        doc = await doc_row(self.conn, "bystander")
        assert doc is not None and await fts_rowids(self.conn, doc[0])


@pytest.fixture
def transactions(monkeypatch):
    """Log every write_transaction the helper opens: ``chunk-start`` and ``chunk-end``."""
    log: list[str] = []

    @contextlib.asynccontextmanager
    async def logged(conn):
        async with write_transaction(conn):
            log.append("chunk-start")
            yield
        log.append("chunk-end")

    monkeypatch.setattr(_chat_chunks, "write_transaction", logged)
    return log


@pytest.fixture
def small_chunks(monkeypatch):
    monkeypatch.setattr(_chat_chunks, "CHUNK_MAX_CHATS", 3)
    monkeypatch.setattr(_chat_chunks, "CHUNK_BUDGET_S", 3600.0)


# --- chunking -------------------------------------------------------------------------------


async def test_delete_older_than_deletes_and_erases_every_chat_across_chunks(
    conn, tmp_path, small_chunks, transactions
):
    w = World(conn, tmp_path)
    await w.build(8)
    ids = await w.repo.delete_older_than("ag", CUTOFF)
    assert ids == [_sid(i) for i in range(8)]  # every id, in id order
    assert transactions.count("chunk-start") == 3  # 3 + 3 + 2 whole chats
    for i in range(8):
        await w.assert_gone(i)  # including the second and third chunks
    await w.assert_bystander_kept()


async def test_delete_all_for_agent_deletes_and_erases_every_chat_across_chunks(
    conn, tmp_path, small_chunks, transactions
):
    w = World(conn, tmp_path)
    await w.build(8)
    assert await w.repo.delete_all_for_agent("ag") == 8
    assert transactions.count("chunk-start") == 3
    for i in range(8):
        await w.assert_gone(i)
    await w.assert_bystander_kept()


async def test_agent_delete_chunks_the_chats_then_removes_the_agent(
    conn, tmp_path, small_chunks, transactions
):
    w = World(conn, tmp_path)
    await w.build(7)
    assert await w.store.delete("ag") == [_sid(i) for i in range(7)]
    assert transactions.count("chunk-start") == 3  # the final transaction is not a chunk
    assert not await w.store.exists("ag")
    for i in range(7):
        await w.assert_gone(i)
    await w.assert_bystander_kept()


async def test_a_chunk_always_takes_one_chat_so_a_huge_chat_is_a_chunk_of_its_own(
    conn, tmp_path, monkeypatch, transactions
):
    monkeypatch.setattr(
        _chat_chunks, "CHUNK_BUDGET_S", 0.0
    )  # already over budget at the first chat
    w = World(conn, tmp_path)
    await w.build(5)
    assert len(await w.repo.delete_older_than("ag", CUTOFF)) == 5
    assert transactions.count("chunk-start") == 5
    for i in range(5):
        await w.assert_gone(i)


async def test_a_chat_that_would_run_the_chunk_past_its_budget_starts_the_next_chunk(
    conn, tmp_path, monkeypatch, transactions
):
    """Predicted cost = the chunk's time per byte so far times the chat's bytes."""
    clock = [0.0]
    monkeypatch.setattr(_chat_chunks.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(_chat_chunks, "CHUNK_BUDGET_S", 0.5)
    original = _chat_chunks._delete_one

    async def ticking(conn_, cond, params, chat_id):
        clock[0] += 0.1  # every chat "costs" 0.1 s of lock time
        return await original(conn_, cond, params, chat_id)

    monkeypatch.setattr(_chat_chunks, "_delete_one", ticking)
    w = World(conn, tmp_path)
    await w.store.save(AgentConfig(name="ag"))
    for i, text in enumerate(["small", "small", "big " * 5000, "small"]):
        await w.repo.create(
            ChatSession(id=_sid(i), agent_name="ag", messages=chat(text), updated_at=OLD)
        )
    assert len(await w.repo.delete_older_than("ag", CUTOFF)) == 4
    # c00 and c01 fit; the huge c02 would not (predicted well over the budget) so it opens the
    # second chunk, which c03 (tiny, so predicted to fit) then joins. With no prediction all four
    # would share one chunk (0.4 s of the 0.5 s budget).
    assert transactions.count("chunk-start") == 2


async def test_the_write_lock_is_released_between_chunks(
    conn, tmp_path, small_chunks, transactions, monkeypatch
):
    w = World(conn, tmp_path)
    await w.build(8)
    first_chunk = asyncio.Event()
    order: list[str] = []
    original = _chat_chunks._delete_one

    async def spy(conn_, cond, params, chat_id):
        first_chunk.set()
        return await original(conn_, cond, params, chat_id)

    monkeypatch.setattr(_chat_chunks, "_delete_one", spy)

    async def saver():
        await first_chunk.wait()  # queue for the lock while chunk one holds it
        await w.repo.create(ChatSession(id="newcomer", agent_name="other", messages=chat("hi")))
        order.append(f"saved after {transactions.count('chunk-end')} chunks")

    task = asyncio.create_task(saver())
    await w.repo.delete_older_than("ag", CUTOFF)
    await task
    # The save landed between two chunks, not after the whole delete.
    assert order == ["saved after 1 chunks"], order


async def test_a_chat_saved_during_the_sweep_is_not_deleted_keeps_its_index_and_is_returned(
    conn, tmp_path, small_chunks
):
    w = World(conn, tmp_path)
    await w.build(5)
    # Hold the write lock so the helper has selected its first page and waits for the lock,
    # then bump one selected chat's updated_at (a save) before the chunk's transaction runs.
    async with write_transaction(conn):
        task = asyncio.create_task(w.repo.delete_older_than("ag", CUTOFF))
        await asyncio.sleep(0.3)  # the helper has read its page and is waiting for the lock
        await conn.execute("UPDATE chat_sessions SET updated_at = ? WHERE id = ?", (NEW, _sid(1)))
    ids = await task
    assert ids == [_sid(i) for i in range(5)]  # the superset: the bumped chat is still returned
    await w.assert_kept(1)  # not deleted, index intact
    for i in (0, 2, 3, 4):
        await w.assert_gone(i)


async def test_the_index_off_still_chunks(conn, tmp_path, small_chunks, transactions):
    w = World(conn, tmp_path)
    await w.build(7)
    _chat_search._turn_off(conn, "test")
    assert len(await w.repo.delete_older_than("ag", CUTOFF)) == 7
    assert transactions.count("chunk-start") == 3
    async with conn.execute(
        "SELECT count(*) FROM chat_search_docs WHERE session_id LIKE 'c%'"
    ) as cur:
        assert (await cur.fetchone())[0] == 0


# --- partial failure ------------------------------------------------------------------------


class Boom(Exception):  # noqa: N818 - a test double, not an error type
    pass


def _fail_on(monkeypatch, chat_id: str):
    """Make the chunk fail right AFTER it deleted *chat_id* (its erasure and delete are done)."""
    original = _chat_chunks._delete_one

    async def failing(conn_, cond, params, cid):
        result = await original(conn_, cond, params, cid)
        if cid == chat_id:
            raise Boom("injected")
        return result

    monkeypatch.setattr(_chat_chunks, "_delete_one", failing)
    return original


async def test_a_failed_chunk_rolls_back_whole_and_earlier_chunks_stay_erased(
    conn, tmp_path, small_chunks, monkeypatch
):
    """Chunk two (c03-c05) fails after c04 was already forgotten and deleted inside it."""
    w = World(conn, tmp_path)
    await w.build(8)
    calls: list[str] = []
    _session_changes.add_listener(lambda: calls.append("changed"))
    _fail_on(monkeypatch, _sid(4))
    with pytest.raises(Boom) as info:
        await w.repo.delete_older_than("ag", CUTOFF)
    # The first chunk's chats are deleted and erased; the exception carries exactly their ids.
    assert info.value.partial_chat_ids == [_sid(0), _sid(1), _sid(2)]
    for i in range(3):
        await w.assert_gone(i)
    # The failed chunk rolled back WHOLE: its chats still exist and still have their index
    # rows, c04 included (deleted and forgotten inside the transaction that failed).
    for i in range(3, 8):
        await w.assert_kept(i)
    await w.assert_bystander_kept()
    assert calls == ["changed"]  # notify_sessions_changed fired once, for the committed chunk


async def test_a_failure_in_the_first_chunk_deletes_nothing_and_carries_no_ids(
    conn, tmp_path, small_chunks, monkeypatch
):
    w = World(conn, tmp_path)
    await w.build(5)
    calls: list[str] = []
    _session_changes.add_listener(lambda: calls.append("changed"))
    _fail_on(monkeypatch, _sid(1))
    with pytest.raises(Boom) as info:
        await w.repo.delete_all_for_agent("ag")
    assert getattr(info.value, "partial_chat_ids", []) == []
    for i in range(5):
        await w.assert_kept(i)
    assert calls == []


async def test_an_agent_delete_interrupted_after_a_chunk_leaves_the_agent_and_a_retry_finishes(
    conn, tmp_path, small_chunks, monkeypatch
):
    w = World(conn, tmp_path)
    await w.build(7)
    calls: list[str] = []
    _session_changes.add_listener(lambda: calls.append("changed"))
    original = _fail_on(monkeypatch, _sid(4))
    with pytest.raises(Boom) as info:
        await w.store.delete("ag")
    assert info.value.partial_chat_ids == [_sid(0), _sid(1), _sid(2)]
    assert await w.store.exists("ag")  # the agent row stays; it has fewer chats
    for i in range(3):
        await w.assert_gone(i)
    for i in range(3, 7):
        await w.assert_kept(i)
    assert calls == ["changed"]  # sessions_changed is pushed for the chats that are gone
    # A retry completes (no KeyError from the started delete) and returns what it deleted.
    monkeypatch.setattr(_chat_chunks, "_delete_one", original)
    assert await w.store.delete("ag") == [_sid(i) for i in range(3, 7)]
    assert not await w.store.exists("ag")
    for i in range(7):
        await w.assert_gone(i)
    await w.assert_bystander_kept()


async def test_an_agent_delete_removes_chats_created_while_it_ran(
    conn, tmp_path, small_chunks, monkeypatch
):
    """The final transaction deletes (and un-indexes) chats that appeared after the chunks."""
    w = World(conn, tmp_path)
    await w.build(4)
    original = _chat_chunks.delete_chats_chunked

    async def then_a_newcomer(conn_, name, ids_out, **kw):
        result = await original(conn_, name, ids_out, **kw)
        await w.repo.create(
            ChatSession(id="late", agent_name=name, messages=chat(f"late arrival {_word(9)}"))
        )
        return result

    monkeypatch.setattr("the_one.db.repositories.delete_chats_chunked", then_a_newcomer)
    ids = await w.store.delete("ag")
    assert ids == [_sid(i) for i in range(4)] + ["late"]
    assert await doc_row(conn, "late") is None
    async with conn.execute("SELECT count(*) FROM chat_sessions WHERE agent_name = 'ag'") as cur:
        assert (await cur.fetchone())[0] == 0
    assert (await _chat_search.search(conn, _word(9))).results == []
    assert not await w.store.exists("ag")


# --- the callers evict what the chunks deleted ----------------------------------------------


@pytest.fixture
def evicted(monkeypatch):
    """Replace the app's eviction with a recorder (both callers import it at call time)."""
    from the_one.interfaces.web import app as web_app

    seen: list[list[str]] = []

    async def record(ids):
        seen.append(list(ids))
        return []

    monkeypatch.setattr(web_app, "_evict_deleted_sessions", record)
    return seen


async def test_a_failed_sweep_evicts_the_chunks_it_committed(
    conn, tmp_path, small_chunks, monkeypatch, evicted
):
    from the_one.retention import run_purge_sweep

    w = World(conn, tmp_path)
    await w.build(8)
    await conn.execute("UPDATE agents SET chat_history_retention_days = 1 WHERE name = 'ag'")
    await conn.commit()
    _fail_on(monkeypatch, _sid(4))
    with pytest.raises(Boom):
        await run_purge_sweep(conn)
    assert evicted == [[_sid(0), _sid(1), _sid(2)]]


async def test_a_sweep_evicts_the_earlier_agents_chats_too_when_a_later_agent_fails(
    conn, tmp_path, small_chunks, monkeypatch, evicted
):
    from the_one.retention import run_purge_sweep

    w = World(conn, tmp_path)
    await w.build(2, agent="aaa")  # sorts first, completes
    for i in range(2):
        await w.repo.create(
            ChatSession(id=f"z{i}", agent_name="zzz", messages=chat(f"zed {i}"), updated_at=OLD)
        )
    await w.store.save(AgentConfig(name="zzz"))
    await conn.execute("UPDATE agents SET chat_history_retention_days = 1")
    await conn.commit()
    original = _chat_chunks._delete_one

    async def failing(conn_, cond, params, cid):
        result = await original(conn_, cond, params, cid)
        if cid == "z0":
            raise Boom("injected")
        return result

    monkeypatch.setattr(_chat_chunks, "_delete_one", failing)
    with pytest.raises(Boom):
        await run_purge_sweep(conn)
    assert evicted == [[_sid(0), _sid(1)]]


async def test_the_agent_delete_route_evicts_the_chunks_it_committed(
    conn, tmp_path, small_chunks, monkeypatch, evicted
):
    from unittest.mock import patch

    from httpx import ASGITransport, AsyncClient

    from tests._api_app import shared_app
    from tests._credential_helpers import auth_headers

    w = World(conn, tmp_path)
    await w.build(7)
    _fail_on(monkeypatch, _sid(4))

    async def store():
        return w.store

    with patch("the_one.interfaces.web.api._agent_store", store):
        async with AsyncClient(
            transport=ASGITransport(app=shared_app(), raise_app_exceptions=False),
            base_url="http://test",
            headers=auth_headers(),
        ) as client:
            r = await client.delete("/api/agents/ag")
    assert r.status_code == 500
    assert evicted == [[_sid(0), _sid(1), _sid(2)]]
    assert await w.store.exists("ag")


async def test_the_purge_now_route_evicts_the_chunks_it_committed(
    conn, tmp_path, small_chunks, monkeypatch, evicted
):
    from unittest.mock import patch

    from httpx import ASGITransport, AsyncClient

    from tests._api_app import shared_app
    from tests._credential_helpers import auth_headers

    w = World(conn, tmp_path)
    await w.build(7)
    _fail_on(monkeypatch, _sid(4))

    async def repo():
        return w.repo

    with patch("the_one.interfaces.web.api._chat_repo", repo):
        async with AsyncClient(
            transport=ASGITransport(app=shared_app(), raise_app_exceptions=False),
            base_url="http://test",
            headers=auth_headers(),
        ) as client:
            r = await client.delete("/api/agents/ag/chat/sessions")
    assert r.status_code == 500
    assert evicted == [[_sid(0), _sid(1), _sid(2)]]
