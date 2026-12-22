"""The chat search sweep and backfill (M38 F2 L2, DD5 and DD6)."""

from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from tests._chat_search_fixtures import (
    assert_erased,
    chat,
    doc_row,
    fresh_index_state,
    fts_rowids,
    leftovers,
    mj,
    msg,
    requires_chat_search,
)
from tests._credential_helpers import auth_headers
from tests._schema_template import connect_template_db, copy_template
from the_one.db import _chat_search, _chat_search_backfill
from the_one.db import connection as db_connection
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository

pytestmark = requires_chat_search

GONE = "vexillary"
KEPT = "plumbing"


@pytest.fixture(autouse=True)
def _clean_task_state():
    _chat_search_backfill.clear_for_test()
    yield
    _chat_search_backfill.clear_for_test()


@pytest.fixture
async def conn(tmp_path):
    connection = await connect_template_db(tmp_path / "t.db")
    await fresh_index_state(connection)
    yield connection
    await connection.close()


async def _raw(conn, sid: str, messages: str, updated_at: str) -> None:
    """A chat row with no docs row (as after the upgrade)."""
    await conn.execute(
        "INSERT INTO chat_sessions (id, messages, created_at, updated_at) VALUES (?, ?, ?, ?)",
        (sid, messages, updated_at, updated_at),
    )
    await conn.commit()


def _ts(n: int) -> str:
    return f"2026-01-01T00:{n // 60:02d}:{n % 60:02d}.000000+00:00"


async def _docs(conn) -> list[str]:
    async with conn.execute("SELECT session_id FROM chat_search_docs ORDER BY doc_id") as cur:
        return [r[0] for r in await cur.fetchall()]


async def _ids(conn, word: str) -> list[str]:
    return [sid for sid, _ in (await _chat_search.search(conn, word)).results]


# --- sweep ----------------------------------------------------------------------------------


async def _index_victim(conn) -> int:
    repo = ChatSessionRepository(conn)
    await repo.create(ChatSession(id="victim", messages=chat(f"about {GONE}", f"{GONE} yes")))
    await repo.create(ChatSession(id="kept", messages=chat(f"{KEPT} here")))
    doc = await doc_row(conn, "victim")
    assert doc is not None
    return doc[0]


async def test_sweep_erases_orphan_docs_and_orphan_fts_rows(conn):
    doc_id = await _index_victim(conn)
    kept_doc = (await doc_row(conn, "kept"))[0]
    kept_rows = await fts_rowids(conn, kept_doc)
    # The chat vanishes by raw SQL (no forget_chats): its docs row and text are orphans.
    await conn.execute("DELETE FROM chat_sessions WHERE id = 'victim'")
    # Plus FTS rows whose range has no docs row at all.
    orphan_range = 900
    await conn.execute(
        "INSERT INTO chat_search_fts(rowid, text) VALUES (?, ?)",
        ((orphan_range << 20) | 3, "zzorphanword tail"),
    )
    await conn.commit()
    assert await fts_rowids(conn, doc_id)

    async with conn_write(conn):
        swept = await _chat_search.sweep_orphans(conn)
    assert swept == 1
    assert_erased(await leftovers(conn, "victim", doc_id, GONE))
    assert await fts_rowids(conn, orphan_range) == []
    report = await leftovers(conn, "nobody", orphan_range, "zzorphanword")
    assert report["vocab_instances"] == 0 and report["content_rows"] == 0
    assert await fts_rowids(conn, kept_doc) == kept_rows
    assert await _ids(conn, KEPT) == ["kept"]


def conn_write(conn):
    from the_one.db._write_lock import write_transaction

    return write_transaction(conn)


async def test_sweep_with_the_index_off_removes_orphan_docs_rows_only(conn):
    await _index_victim(conn)
    await conn.execute("DELETE FROM chat_sessions WHERE id = 'victim'")
    await conn.commit()
    _chat_search._turn_off(conn, "test")
    async with conn_write(conn):
        assert await _chat_search.sweep_orphans(conn) == 1
    assert await doc_row(conn, "victim") is None
    assert await doc_row(conn, "kept") is not None


# --- backfill -------------------------------------------------------------------------------


async def test_backfill_indexes_every_chat_newest_first(conn):
    await _raw(conn, "oldest", chat("zanzibar tales"), _ts(1))
    for i in range(2, 9):
        await _raw(conn, f"mid{i}", chat(f"middle number {i}"), _ts(i))
    await _raw(conn, "newest", chat("quokka facts"), _ts(30))
    await _raw(conn, "notext", mj(msg("system", "only system")), _ts(40))
    assert await _docs(conn) == []

    assert await _chat_search_backfill.backfill(conn) == 9
    docs = await _docs(conn)
    assert docs[0] == "newest" and docs[-1] == "oldest" and "notext" not in docs
    assert await _ids(conn, "zanzibar") == ["oldest"]
    assert await _ids(conn, "quokka") == ["newest"]
    assert await _chat_search_backfill.backfill(conn) == 0


async def test_no_text_chats_never_stall_the_run(conn, monkeypatch):
    monkeypatch.setattr(_chat_search_backfill, "PAGE_SIZE", 3)
    await _raw(conn, "old-text", chat("hello pelican"), _ts(1))
    for i in range(10, 20):
        await _raw(conn, f"empty{i}", mj(msg("tool", "x")), _ts(i))
    assert await _chat_search_backfill.backfill(conn) == 1
    assert await _docs(conn) == ["old-text"]
    assert await _ids(conn, "pelican") == ["old-text"]


async def test_a_chat_deleted_before_the_batch_is_not_indexed(conn, monkeypatch):
    await _raw(conn, "doomed", chat("doomed lemur"), _ts(5))
    await _raw(conn, "safe", chat("safe walrus"), _ts(4))
    real = _chat_search_backfill._flush

    async def racing(c, batch):
        await ChatSessionRepository(c).delete("doomed")
        return await real(c, batch)

    monkeypatch.setattr(_chat_search_backfill, "_flush", racing)
    assert await _chat_search_backfill.backfill(conn) == 1
    assert await _docs(conn) == ["safe"]
    assert await _ids(conn, "lemur") == []
    async with conn.execute("SELECT count(*) FROM chat_search_fts_docsize") as cur:
        assert (await cur.fetchone())[0] == 1


async def test_a_chat_saved_before_the_batch_keeps_exactly_its_saves_index(conn, monkeypatch):
    await _raw(conn, "busy", chat("first heron"), _ts(5))
    real = _chat_search_backfill._flush
    repo = ChatSessionRepository(conn)

    async def racing(c, batch):
        await repo.update(ChatSession(id="busy", messages=chat("second heron", "reply ibis")))
        return await real(c, batch)

    monkeypatch.setattr(_chat_search_backfill, "_flush", racing)
    assert await _chat_search_backfill.backfill(conn) == 0
    doc = await doc_row(conn, "busy")
    assert doc is not None and doc[1] == 2
    assert len(await fts_rowids(conn, doc[0])) == 2
    assert await _ids(conn, "first heron") == []
    assert await _ids(conn, "ibis") == ["busy"]


async def test_a_chat_that_gains_text_after_the_run_is_indexed_by_its_save(conn):
    await _raw(conn, "late", mj(msg("system", "nothing yet")), _ts(5))
    assert await _chat_search_backfill.backfill(conn) == 0
    await ChatSessionRepository(conn).update(
        ChatSession(id="late", messages=mj(msg("user", "now a marmoset")))
    )
    assert await _ids(conn, "marmoset") == ["late"]


async def test_a_batch_never_exceeds_the_byte_cap_except_for_one_big_chat(conn, monkeypatch):
    monkeypatch.setattr(_chat_search_backfill, "BATCH_BYTES", 100)
    await _raw(conn, "big", chat("b" * 500), _ts(9))
    for i in range(1, 7):
        await _raw(conn, f"small{i}", chat("s" * 30), _ts(i))
    real = _chat_search_backfill._flush
    sizes: list[tuple[int, int]] = []

    async def spy(c, batch):
        total = sum(len(t) for *_, ex in batch for _, t in ex.texts)
        sizes.append((len(batch), total))
        return await real(c, batch)

    monkeypatch.setattr(_chat_search_backfill, "_flush", spy)
    assert await _chat_search_backfill.backfill(conn) == 7
    for count, total in sizes:
        assert total <= 100 or count == 1, sizes
    assert (1, 500) in sizes


async def test_extraction_runs_off_the_event_loop(conn, monkeypatch):
    await _raw(conn, "a", chat("thread check"), _ts(1))
    seen: list[int] = []
    real = _chat_search.extract

    def spy(messages_json):
        seen.append(threading.get_ident())
        return real(messages_json)

    monkeypatch.setattr(_chat_search, "extract", spy)
    await _chat_search_backfill.backfill(conn)
    assert seen and threading.get_ident() not in seen


async def test_index_off_does_not_index_and_the_route_says_so(conn, monkeypatch):
    from unittest.mock import patch

    from tests._api_app import shared_app

    await _raw(conn, "a", chat("quiet badger"), _ts(1))
    _chat_search._turn_off(conn, "test")
    monkeypatch.setattr(db_connection, "_connection", conn)
    task = _chat_search_backfill.start_backfill()
    assert _chat_search_backfill.indexing() is False
    await task
    assert await _docs(conn) == []
    assert _chat_search_backfill.indexing() is False
    with patch("the_one.interfaces.web.api.get_connection", return_value=conn):
        async with AsyncClient(
            transport=ASGITransport(app=shared_app()),
            base_url="http://test",
            headers=auth_headers(),
        ) as client:
            r = await client.get("/api/chat/search", params={"q": "badger"})
    assert r.json() == {"available": False, "indexing": False, "results": []}


# --- task lifecycle -------------------------------------------------------------------------


@pytest.fixture
def live(conn, monkeypatch):
    monkeypatch.setattr(db_connection, "_connection", conn)
    return conn


async def test_start_is_idempotent_and_indexing_follows_the_task(live):
    await _raw(live, "a", chat("curious otter"), _ts(1))
    first = _chat_search_backfill.start_backfill()
    assert _chat_search_backfill.indexing() is True
    assert _chat_search_backfill.start_backfill() is first
    await first
    assert _chat_search_backfill.indexing() is False
    assert await _ids(live, "otter") == ["a"]


async def test_a_backfill_error_is_logged_not_raised(live, monkeypatch, caplog):
    async def boom(_conn):
        raise RuntimeError("backfill exploded")

    monkeypatch.setattr(_chat_search_backfill, "backfill", boom)
    task = _chat_search_backfill.start_backfill()
    await task
    assert _chat_search_backfill.indexing() is False
    assert "backfill failed" in caplog.text


async def test_a_sweep_error_still_lets_the_backfill_run(live, monkeypatch, caplog):
    await _raw(live, "a", chat("sturdy newt"), _ts(1))

    async def boom(_conn):
        raise RuntimeError("sweep exploded")

    monkeypatch.setattr(_chat_search, "sweep_orphans", boom)
    await _chat_search_backfill.start_backfill()
    assert "sweep failed" in caplog.text
    assert await _ids(live, "newt") == ["a"]
    assert _chat_search_backfill.indexing() is False


async def test_stop_mid_batch_rolls_back_and_clears_state(live, monkeypatch):
    await _raw(live, "a", chat("midway gecko"), _ts(1))
    started = asyncio.Event()

    async def hang(_conn, _sid, _ex):
        started.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(_chat_search, "index_chat", hang)
    _chat_search_backfill.start_backfill()
    await asyncio.wait_for(started.wait(), 10)
    await _chat_search_backfill.stop_backfill()
    assert _chat_search_backfill.indexing() is False
    assert await _docs(live) == []
    assert _chat_search_backfill._task is None
    # The write lock was released by the rollback: a new transaction can run.
    async with conn_write(live):
        await live.execute("UPDATE chat_sessions SET title = 't' WHERE id = 'a'")


# --- the real lifespan ----------------------------------------------------------------------


@pytest.fixture
def _isolated_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from the_one.config import settings

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    copy_template(settings.db_path)
    monkeypatch.setattr(db_connection, "_connection", None)
    yield tmp_path
    monkeypatch.setattr(db_connection, "_connection", None)


@pytest.mark.usefixtures("reset_lifespan_singletons")
async def test_lifespan_backfills_and_stops_the_task(_isolated_data_dir) -> None:
    import aiosqlite
    from asgi_lifespan import LifespanManager

    from the_one.config import settings
    from the_one.interfaces.web.app import app

    async with aiosqlite.connect(str(settings.db_path)) as db:
        for i in range(5):
            await db.execute(
                "INSERT INTO chat_sessions (id, messages, updated_at) VALUES (?, ?, ?)",
                (f"c{i}", json.dumps([{"role": "user", "content": f"lifespan okapi {i}"}]), _ts(i)),
            )
        await db.commit()

    # A busy host can take far longer than LifespanManager's 5 s default to start or stop the
    # real app (squawk 0483), so these per-phase ceilings only catch a hang; the unit tier's
    # 120 s per-test timeout still bounds the whole test.
    async with LifespanManager(app, startup_timeout=60, shutdown_timeout=60):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://127.0.0.1", headers=auth_headers()
        ) as client:
            task = _chat_search_backfill._task
            assert task is not None, "the lifespan did not start the backfill"
            await asyncio.wait_for(task, 60)
            body = (await client.get("/api/chat/search", params={"q": "okapi"})).json()
            assert body["available"] is True and body["indexing"] is False
            assert [r["id"] for r in body["results"]] == ["c4", "c3", "c2", "c1", "c0"]
    assert _chat_search_backfill.indexing() is False
    assert _chat_search_backfill._task is None
