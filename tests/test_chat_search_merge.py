"""The background merge of the chat search index (M38 F2 L5, DD6).

Erasing a chat with FTS5 ``secure-delete`` costs more the more segments the index has, so a
background task folds them together in bounded ``merge`` steps (each its own write transaction),
started after the start-up task indexed or swept something and after a retention sweep deleted
something. These tests use the real FTS5 table; erasure must stay intact afterwards.
"""

from __future__ import annotations

import asyncio

import pytest

from tests._chat_search_fixtures import (
    assert_erased,
    chat,
    doc_row,
    fresh_index_state,
    leftovers,
    requires_chat_search,
)
from tests._schema_template import connect_template_db
from the_one.db import _chat_search, _chat_search_backfill, _write_lock
from the_one.db import connection as db_connection
from the_one.db._write_lock import write_transaction
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository

pytestmark = requires_chat_search

WORDS = ["otter", "badger", "heron", "marmot", "lizard", "falcon", "walrus", "beetle"]


@pytest.fixture(autouse=True)
def _clean_task_state():
    _write_lock.reset_for_test()  # a contended lock binds to the first loop that waits on it
    _chat_search_backfill.clear_for_test()
    yield
    _chat_search_backfill.clear_for_test()
    _write_lock.reset_for_test()


@pytest.fixture
async def conn(tmp_path):
    connection = await connect_template_db(tmp_path / "t.db")
    await fresh_index_state(connection)
    yield connection
    await connection.close()


async def _many_segments(conn, count: int = 60) -> list[str]:
    """Index *count* chats in as many transactions (one new segment each, as the backfill does)."""
    repo = ChatSessionRepository(conn)
    for i in range(count):
        word = WORDS[i % len(WORDS)]
        await repo.create(
            ChatSession(
                id=f"c{i:03d}",
                messages=chat(f"about the {word} number {i}", f"{word} and more words {i} " * 5),
            )
        )
    return WORDS


async def _data_rows(conn) -> int:
    async with conn.execute("SELECT count(*) FROM chat_search_fts_data") as cur:
        return (await cur.fetchone())[0]


async def _answers(conn) -> dict[str, list[tuple[str, str]]]:
    queries = [*WORDS, "number 7", "and more", "zzzzzz"]
    return {q: (await _chat_search.search(conn, q)).results for q in queries}


# --- merge_index ----------------------------------------------------------------------------


async def test_merge_reduces_the_segments_and_leaves_every_answer_identical(conn):
    await _many_segments(conn)
    before_rows, before_answers = await _data_rows(conn), await _answers(conn)
    assert any(before_answers.values())
    steps = await _chat_search_backfill.merge_index(conn)
    assert steps >= 2  # at least one working step and the final no-work step
    assert await _data_rows(conn) < before_rows
    assert await _answers(conn) == before_answers  # same ids, same snippets


async def test_merge_stops_when_a_step_does_no_work_not_at_the_cap(conn):
    await _many_segments(conn)
    steps = await _chat_search_backfill.merge_index(conn)
    assert steps < _chat_search.MERGE_STEP_CAP
    # Everything is merged: a further step moves total_changes by less than 2 (no work).
    async with write_transaction(conn):
        assert await _chat_search.merge_step(conn) is False
    # And running the whole merge again is one no-work step.
    assert await _chat_search_backfill.merge_index(conn) == 1


async def test_merge_is_bounded_by_the_step_cap(conn, monkeypatch):
    await _many_segments(conn)
    monkeypatch.setattr(_chat_search, "MERGE_PAGES", 1)
    monkeypatch.setattr(_chat_search, "MERGE_STEP_CAP", 2)
    assert await _chat_search_backfill.merge_index(conn) == 2  # still had work: the cap stopped it


async def test_merge_sets_the_persistent_usermerge_config(conn):
    await _many_segments(conn, 8)
    await _chat_search_backfill.merge_index(conn)
    async with conn.execute("SELECT v FROM chat_search_fts_config WHERE k = 'usermerge'") as cur:
        row = await cur.fetchone()
    assert row is not None and row[0] == _chat_search.USERMERGE


async def test_erasure_is_intact_after_a_merge(conn):
    await _many_segments(conn)
    await ChatSessionRepository(conn).create(
        ChatSession(id="victim", messages=chat("a vexillary banner", "vexillary indeed"))
    )
    doc = (await doc_row(conn, "victim"))[0]
    await _chat_search_backfill.merge_index(conn)
    assert [s for s, _ in (await _chat_search.search(conn, "vexillary")).results] == ["victim"]
    await ChatSessionRepository(conn).delete("victim")
    assert_erased(await leftovers(conn, "victim", doc, "vexillary"))


async def test_merge_is_a_no_op_with_the_index_off(conn):
    await _many_segments(conn, 8)
    _chat_search._turn_off(conn, "test")
    before = conn.total_changes
    assert await _chat_search_backfill.merge_index(conn) == 0
    assert conn.total_changes == before


# --- the task -------------------------------------------------------------------------------


@pytest.fixture
def live(conn, monkeypatch):
    monkeypatch.setattr(db_connection, "_connection", conn)
    return conn


@pytest.fixture
def merges(monkeypatch):
    """Record every merge_index call (it still runs for real)."""
    calls: list[object] = []
    real = _chat_search_backfill.merge_index

    async def recording(conn):
        calls.append(conn)
        return await real(conn)

    monkeypatch.setattr(_chat_search_backfill, "merge_index", recording)
    return calls


async def _raw(conn, sid: str, messages: str) -> None:
    await conn.execute(
        "INSERT INTO chat_sessions (id, messages, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (sid, messages, "2026-01-01T00:00:00+00:00", "2026-01-01T00:00:00+00:00"),
    )
    await conn.commit()


async def test_the_startup_task_starts_a_merge_after_it_indexed_something(live, merges):
    await _raw(live, "a", chat("curious otter"))
    await _chat_search_backfill.start_backfill()
    assert _chat_search_backfill._merge_task is not None
    await _chat_search_backfill._merge_task
    assert merges == [live]


async def test_the_startup_task_starts_no_merge_when_it_did_nothing(live, merges):
    await _chat_search_backfill.start_backfill()
    assert _chat_search_backfill._merge_task is None
    assert merges == []


async def test_a_purge_sweep_that_deleted_something_starts_a_merge(live, merges):
    from the_one.retention import run_purge_sweep

    await ChatSessionRepository(live).create(
        ChatSession(
            id="old",
            agent_name="ag",
            messages=chat("ancient otter"),
            updated_at="2020-01-01T00:00:00+00:00",
        )
    )
    await _sweep_with_an_agent(live, run_purge_sweep)
    task = _chat_search_backfill._merge_task
    assert task is not None
    await task
    assert merges == [live]


async def _sweep_with_an_agent(conn, run_purge_sweep):
    """Run the retention sweep with an agent whose window covers the old chat."""
    from cryptography.fernet import Fernet

    from the_one.agent.config import AgentConfig
    from the_one.db.repositories import SQLiteAgentStore
    from the_one.encryption import Encryptor

    key = Fernet.generate_key()
    store = SQLiteAgentStore(conn, Encryptor(key))
    await store.save(AgentConfig(name="ag"))
    await conn.execute("UPDATE agents SET chat_history_retention_days = 1 WHERE name = 'ag'")
    await conn.commit()
    return await run_purge_sweep(conn)


async def test_a_purge_sweep_that_deleted_nothing_starts_no_merge(live, merges):
    from the_one.retention import run_purge_sweep

    await ChatSessionRepository(live).create(
        ChatSession(id="fresh", agent_name="ag", messages=chat("fresh otter"))
    )
    await _sweep_with_an_agent(live, run_purge_sweep)
    assert _chat_search_backfill._merge_task is None
    assert merges == []


async def test_never_two_merges_at_once_and_a_request_during_one_runs_it_once_more(
    live, monkeypatch
):
    running = 0
    peak = 0
    calls = 0
    gate = asyncio.Event()
    entered = asyncio.Event()

    async def gated(_conn):
        nonlocal running, peak, calls
        calls += 1
        running += 1
        peak = max(peak, running)
        entered.set()
        await gate.wait()
        running -= 1
        return 1

    monkeypatch.setattr(_chat_search_backfill, "merge_index", gated)
    first = _chat_search_backfill.start_merge(live)
    await asyncio.wait_for(entered.wait(), 10)
    assert _chat_search_backfill.start_merge(live) is first  # idempotent: the same task
    assert _chat_search_backfill.start_merge(live) is first  # any number of requests: one rerun
    assert _chat_search_backfill.indexing() is False  # a merge is not indexing
    gate.set()
    await first
    assert (calls, peak) == (2, 1)


async def test_a_cancelled_step_rolls_back_alone_and_stop_clears_the_task(live, monkeypatch):
    started = asyncio.Event()

    async def hang(conn_, pages=None, *, configure=False):
        await conn_.execute(
            "INSERT INTO chat_search_docs (session_id, indexed_count, digest) VALUES ('x', 1, 'd')"
        )
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(_chat_search, "merge_step", hang)
    _chat_search_backfill.start_merge(live)
    await asyncio.wait_for(started.wait(), 10)
    await _chat_search_backfill.stop_backfill()
    assert _chat_search_backfill._merge_task is None
    async with live.execute("SELECT count(*) FROM chat_search_docs WHERE session_id = 'x'") as cur:
        assert (await cur.fetchone())[0] == 0  # the step's work rolled back
    async with write_transaction(live):  # and the write lock was released
        await live.execute("SELECT 1")
