"""Sortie 29 leg 2: tool images stored with their chat, and gone with it on every path.

The save writes the rows (once), an image no message names is deleted in batches, every deletion
path leaves no row, no orphan and no readable bytes, and each operation folds the WAL once.
Databases come from the schema template; the timing and raw-bytes tests use a WAL-mode file (the
template's DELETE-journal connection understates lock holds).
"""

from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
import sqlite3
import time

import aiosqlite
import pytest
from cryptography.fernet import Fernet

from tests._image_helpers import call, result
from tests._schema_template import connect_template_db, copy_template
from the_one.agent.config import AgentConfig
from the_one.db import _chat_chunks, _chat_images
from the_one.db import connection as db_connection
from the_one.db.codec import decode_messages, encode_messages_with_images
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository, SQLiteAgentStore
from the_one.encryption import Encryptor
from the_one.llm.base import Message, ToolImage
from the_one.tool_images import MAX_STORED_IMAGES, build_tool_result
from the_one.tools.base import RawImage, image_marker

OLD = "2020-01-01T00:00:00+00:00"


def b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def blob_image(i: int, raw: bytes) -> ToolImage:
    return ToolImage(
        id=f"img_{i:016x}", media_type="image/png", width=8, height=8, stored=True, data=b64(raw)
    )


def history(*images: ToolImage) -> list[Message]:
    return [Message.system("sys"), Message.user("look"), call("c1"), result("c1", *images)]


@pytest.fixture
async def conn(tmp_path):
    connection = await connect_template_db(tmp_path / "images.db")
    yield connection
    await connection.close()


@pytest.fixture
async def wal(tmp_path):
    """A WAL-mode connection on a copy of the template, like the app's."""
    path = copy_template(tmp_path / "wal.db")
    connection = await aiosqlite.connect(str(path))
    connection.row_factory = aiosqlite.Row
    await connection.execute("PRAGMA journal_mode=WAL")
    await connection.execute("PRAGMA foreign_keys=ON")
    await connection.execute("PRAGMA secure_delete=ON")
    connection.db_path = path  # type: ignore[attr-defined]
    yield connection
    await connection.close()


async def rows(conn, session_id: str | None = None) -> list[str]:
    sql, args = "SELECT id FROM chat_images ORDER BY id", ()
    if session_id is not None:
        sql, args = "SELECT id FROM chat_images WHERE session_id = ? ORDER BY id", (session_id,)
    async with conn.execute(sql, args) as cur:
        return [r[0] for r in await cur.fetchall()]


async def orphans(conn) -> int:
    async with conn.execute(
        "SELECT count(*) FROM chat_images WHERE session_id NOT IN (SELECT id FROM chat_sessions)"
    ) as cur:
        return (await cur.fetchone())[0]


async def make_chat(repo, sid: str, agent: str = "ag", **kw) -> ChatSession:
    session = ChatSession(id=sid, agent_name=agent, title="t", messages="[]", **kw)
    await repo.create(session)
    return session


async def save(repo, sid: str, messages: list[Message]) -> list[ToolImage]:
    encoded, images = encode_messages_with_images(messages)
    await repo.update((await repo.get(sid)).model_copy(update={"messages": encoded}), images)
    return images


class Spy:
    """Counts calls and write transactions."""

    def __init__(self, monkeypatch) -> None:
        self.checkpoints = 0
        self.transactions: list[float] = []
        real_tx = _chat_images.write_transaction

        async def fake_checkpoint(conn):
            self.checkpoints += 1
            return 0

        @contextlib.asynccontextmanager
        async def timed(conn):
            started = time.monotonic()
            async with real_tx(conn):
                yield
            self.transactions.append(time.monotonic() - started)

        monkeypatch.setattr(db_connection, "checkpoint_wal", fake_checkpoint)
        monkeypatch.setattr(_chat_images, "write_transaction", timed)


# --- AC2: foreign keys -----------------------------------------------------------------------


async def test_foreign_keys_are_on_and_the_image_table_cascades(conn) -> None:
    async with conn.execute("PRAGMA foreign_keys") as cur:
        assert (await cur.fetchone())[0] == 1
    async with conn.execute("PRAGMA foreign_key_list(chat_images)") as cur:
        fk = [dict(r) for r in await cur.fetchall()]
    assert [(f["table"], f["from"], f["on_delete"]) for f in fk] == [
        ("chat_sessions", "session_id", "CASCADE")
    ]


async def test_the_app_connection_has_foreign_keys_on(isolated_db) -> None:
    from the_one.db.connection import get_connection

    app_conn = await get_connection()
    async with app_conn.execute("PRAGMA foreign_keys") as cur:
        assert (await cur.fetchone())[0] == 1


# --- AC3, AC4: the save writes ----------------------------------------------------------------


async def test_a_save_writes_the_rows_decoded_and_never_resends(conn) -> None:
    repo = ChatSessionRepository(conn)
    await make_chat(repo, "c1")
    messages = history(blob_image(1, b"\x89PNG-one"), blob_image(2, b"\x89PNG-two"))
    first = await save(repo, "c1", messages)
    assert len(first) == 2 and all(i.persisted for i in first)
    async with conn.execute("SELECT id, data, width FROM chat_images ORDER BY id") as cur:
        got = [(r[0], bytes(r[1]), r[2]) for r in await cur.fetchall()]
    assert got == [(first[0].id, b"\x89PNG-one", 8), (first[1].id, b"\x89PNG-two", 8)]
    # The same objects: nothing is pending now, and a second save keeps the rows as they are.
    assert encode_messages_with_images(messages)[1] == []
    assert await save(repo, "c1", messages) == []
    assert len(await rows(conn)) == 2


async def test_an_unstored_image_has_no_row_and_the_metadata_stays(conn) -> None:
    repo = ChatSessionRepository(conn)
    await make_chat(repo, "c1")
    over = blob_image(3, b"x")
    over.stored = False
    await save(repo, "c1", history(over))
    assert await rows(conn) == []
    decoded = decode_messages((await repo.get("c1")).messages)
    assert decoded[-1].tool_result.images[0].stored is False


async def test_a_chat_deleted_between_the_check_and_the_write_does_not_fail_the_save(
    wal, monkeypatch
) -> None:
    from the_one.db import _chat_search

    repo = ChatSessionRepository(wal)
    await make_chat(repo, "c1")
    real = _chat_search.extract

    def extract_then_lose_the_chat(messages):
        side = sqlite3.connect(wal.db_path)  # a second writer, between the check and the write
        side.execute("DELETE FROM chat_sessions WHERE id = 'c1'")
        side.commit()
        side.close()
        return real(messages)

    monkeypatch.setattr(_chat_search, "extract", extract_then_lose_the_chat)
    images = await save(repo, "c1", history(blob_image(1, b"gone")))
    assert await rows(wal) == [] and await orphans(wal) == 0
    assert not images[0].persisted


async def test_an_image_free_save_opens_one_write_transaction(conn, monkeypatch) -> None:
    from the_one.db import repositories

    counts = {"n": 0}
    real = repositories.write_transaction

    @contextlib.asynccontextmanager
    async def counting(c):
        counts["n"] += 1
        async with real(c):
            yield

    spy = Spy(monkeypatch)
    monkeypatch.setattr(repositories, "write_transaction", counting)
    parses = {"n": 0}
    real_parse = _chat_images.referenced_ids

    def counting_parse(text):
        parses["n"] += 1
        return real_parse(text)

    monkeypatch.setattr(_chat_images, "referenced_ids", counting_parse)
    repo = ChatSessionRepository(conn)
    await make_chat(repo, "c1")
    counts["n"] = 0
    await save(repo, "c1", [Message.user("hi"), Message.assistant("hello")])
    assert counts["n"] == 1 and spy.transactions == [] and parses["n"] == 0
    # A chat whose images are all still named opens no extra transaction either.
    messages = history(blob_image(1, b"keep"))
    await save(repo, "c1", messages)
    before = counts["n"]
    await save(repo, "c1", messages)
    assert counts["n"] == before + 1 and spy.transactions == []
    assert spy.checkpoints == 0


async def test_the_connector_save_path_passes_the_images() -> None:
    import inspect

    from the_one.connectors import inbound

    assert "encode_messages_with_images" in inspect.getsource(inbound)
    assert "update(updated, images)" in inspect.getsource(inbound)


# --- AC5: unreferenced images ----------------------------------------------------------------


async def test_images_no_saved_message_names_are_deleted_and_the_wal_folds_once(
    conn, monkeypatch
) -> None:
    spy = Spy(monkeypatch)
    repo = ChatSessionRepository(conn)
    await make_chat(repo, "c1")
    await make_chat(repo, "other")
    await save(repo, "other", history(blob_image(9, b"bystander")))
    three = [blob_image(i, b"img%d" % i) for i in (1, 2, 3)]
    await save(repo, "c1", history(*three))
    assert len(await rows(conn, "c1")) == 3
    spy.checkpoints = 0
    await save(repo, "c1", history(three[0]))  # a rewrite that names only the first
    assert await rows(conn, "c1") == [three[0].id]
    assert spy.checkpoints == 1
    assert len(await rows(conn, "other")) == 1


async def test_reset_leaves_the_chat_with_no_images(conn) -> None:
    repo = ChatSessionRepository(conn)
    await make_chat(repo, "c1")
    await save(repo, "c1", history(blob_image(1, b"a"), blob_image(2, b"b")))
    await save(repo, "c1", [Message.system("fresh")])
    assert await rows(conn, "c1") == []


async def test_a_put_keeps_every_image_its_messages_still_name(conn, monkeypatch) -> None:
    from unittest.mock import patch

    from httpx import ASGITransport, AsyncClient

    from tests._api_app import shared_app
    from tests._credential_helpers import auth_headers

    repo = ChatSessionRepository(conn)
    await make_chat(repo, "c1")
    await save(repo, "c1", history(blob_image(1, b"a"), blob_image(2, b"b")))
    with patch("the_one.interfaces.web.api.get_connection", return_value=conn):
        async with AsyncClient(
            transport=ASGITransport(app=shared_app()),
            base_url="http://test",
            headers=auth_headers(),
        ) as client:
            r = await client.put("/api/chat/sessions/c1", json={"title": "renamed"})
    assert r.status_code == 200, r.text
    assert len(await rows(conn, "c1")) == 2
    assert (await repo.get("c1")).title == "renamed"


async def test_referenced_ids_reads_the_saved_messages() -> None:
    encoded, _ = encode_messages_with_images(history(blob_image(1, b"a"), blob_image(2, b"b")))
    assert _chat_images.referenced_ids(encoded) == [f"img_{1:016x}", f"img_{2:016x}"]
    assert _chat_images.referenced_ids("not json") == []
    assert _chat_images.referenced_ids(json.dumps([{"role": "user"}, 3])) == []


async def test_an_image_a_newer_save_references_is_not_taken_by_an_older_delete(conn) -> None:
    repo = ChatSessionRepository(conn)
    await make_chat(repo, "c1")
    messages = history(blob_image(1, b"new"))
    await save(repo, "c1", messages)
    # The older save's reference list names nothing, but the live row names the image.
    gone = await _chat_images.delete_unreferenced(conn, "c1", "[]")
    assert gone == 0 and len(await rows(conn, "c1")) == 1


# --- AC6, AC7, AC8, AC9: deletion paths, checkpoints ------------------------------------------


async def seeded(conn, tmp_path):
    repo = ChatSessionRepository(conn)
    key = Fernet.generate_key()
    store = SQLiteAgentStore(conn, Encryptor(key, key_path=tmp_path / "k.key"))
    await store.save(AgentConfig(name="ag"))
    await store.save(AgentConfig(name="ag-b"))
    await make_chat(repo, "victim", "ag", updated_at=OLD)
    await make_chat(repo, "bystander", "ag-b")
    await save(repo, "victim", history(blob_image(1, b"v1"), blob_image(2, b"v2")))
    await save(repo, "bystander", history(blob_image(3, b"b1")))
    # `save` stamped updated_at to now; age the victim for the sweep.
    await conn.execute("UPDATE chat_sessions SET updated_at = ? WHERE id = 'victim'", (OLD,))
    await conn.commit()
    return repo, store


async def _delete(repo, store, conn):
    await repo.delete("victim")


async def _delete_all(repo, store, conn):
    assert await repo.delete_all_for_agent("ag") == 1


async def _older(repo, store, conn):
    assert await repo.delete_older_than("ag", "2021-01-01T00:00:00+00:00") == ["victim"]


async def _purge(repo, store, conn):
    await repo.purge_messages("victim")


async def _reset(repo, store, conn):
    await repo.update(ChatSession(id="victim", title="t", messages="[]"))


async def _agent(repo, store, conn):
    assert await store.delete("ag") == ["victim"]


async def _sweep(repo, store, conn):
    from the_one.retention import run_purge_sweep

    assert "victim" in (await run_purge_sweep(conn))["ids"]


PATHS = {
    "delete": (_delete, 1),
    "delete_all_for_agent": (_delete_all, 1),
    "delete_older_than": (_older, 1),
    "purge_messages": (_purge, 1),
    "reset_through_update": (_reset, 1),
    "agent_delete": (_agent, 0),  # the route checkpoints once; the store does not
    "retention_sweep": (_sweep, 1),
}


@pytest.mark.parametrize("path", PATHS)
async def test_every_path_leaves_no_victim_image_no_orphan_and_one_checkpoint(
    conn, tmp_path, monkeypatch, path
) -> None:
    action, checkpoints = PATHS[path]
    repo, store = await seeded(conn, tmp_path)
    spy = Spy(monkeypatch)
    await action(repo, store, conn)
    assert await rows(conn, "victim") == []
    assert len(await rows(conn, "bystander")) == 1
    assert await orphans(conn) == 0
    assert spy.checkpoints == checkpoints


async def test_a_gleepglorp_chat_with_an_image_row_goes_with_the_sweep(conn, tmp_path) -> None:
    from the_one.naming import GLEEPGLORP_AGENT_NAME
    from the_one.retention import run_purge_sweep

    repo = ChatSessionRepository(conn)
    await make_chat(repo, "gg", GLEEPGLORP_AGENT_NAME, updated_at=OLD)
    await conn.execute(
        "INSERT INTO chat_images VALUES ('img_gg', 'gg', 'image/png', 1, 1, x'00', ?)", (OLD,)
    )
    await conn.execute("UPDATE chat_sessions SET updated_at = ? WHERE id = 'gg'", (OLD,))
    await conn.commit()
    assert "gg" in (await run_purge_sweep(conn))["ids"]
    assert await rows(conn) == [] and await orphans(conn) == 0


async def test_a_chat_with_no_images_checkpoints_nothing(conn, tmp_path, monkeypatch) -> None:
    repo = ChatSessionRepository(conn)
    await make_chat(repo, "plain")
    await make_chat(repo, "plain2")
    spy = Spy(monkeypatch)
    await repo.purge_messages("plain")
    await repo.delete("plain")
    assert await repo.delete_all_for_agent("ag") == 1
    assert spy.checkpoints == 0


async def test_a_failed_chunked_delete_checkpoints_once_for_an_exception_only(
    conn, tmp_path, monkeypatch
) -> None:
    repo = ChatSessionRepository(conn)
    for sid in ("a", "b"):
        await make_chat(repo, sid)
    await save(repo, "a", history(blob_image(1, b"x")))
    monkeypatch.setattr(_chat_chunks, "CHUNK_MAX_CHATS", 1)
    real = _chat_chunks._delete_one

    def failing(error):
        async def delete_one(c, cond, params, chat_id):
            if chat_id == "b":
                raise error
            return await real(c, cond, params, chat_id)

        return delete_one

    spy = Spy(monkeypatch)
    monkeypatch.setattr(_chat_chunks, "_delete_one", failing(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        await _chat_chunks.delete_chats_chunked(conn, "ag", [])
    assert spy.checkpoints == 1 and await rows(conn) == []

    await make_chat(repo, "a")
    await save(repo, "a", history(blob_image(2, b"y")))
    spy.checkpoints = 0
    monkeypatch.setattr(_chat_chunks, "_delete_one", failing(asyncio.CancelledError()))
    with pytest.raises(asyncio.CancelledError):
        await _chat_chunks.delete_chats_chunked(conn, "ag", [])
    assert spy.checkpoints == 0


async def test_a_heavy_chat_is_a_chunk_of_its_own(conn, monkeypatch) -> None:
    repo = ChatSessionRepository(conn)
    for sid in ("a", "b"):
        await make_chat(repo, sid)
        await save(repo, sid, history(blob_image(ord(sid), os.urandom(2_000_000))))
    async with conn.execute(_chat_chunks._AGENT_SELECT, ("ag", "", 10)) as cur:
        page = [tuple(r) for r in await cur.fetchall()]
    assert [p[0] for p in page] == ["a", "b"]
    assert all(p[2] > 1_900_000 and p[1] > p[2] for p in page)
    opened = {"n": 0}
    real = _chat_chunks.write_transaction

    @contextlib.asynccontextmanager
    async def counting(c):
        opened["n"] += 1
        async with real(c):
            yield

    monkeypatch.setattr(_chat_chunks, "write_transaction", counting)
    await _chat_chunks.delete_chats_chunked(conn, "ag", [])
    assert opened["n"] == 2


# --- AC3, AC8: lock holds --------------------------------------------------------------------

HOLD_BOUND_S = 1.0


@pytest.mark.parametrize("count", [3, 20])
async def test_the_save_with_images_holds_the_write_lock_briefly(wal, count) -> None:
    repo = ChatSessionRepository(wal)
    await make_chat(repo, "c1")
    images = [blob_image(i, os.urandom(1_000_000)) for i in range(count)]
    encoded, pending = encode_messages_with_images(history(*images))
    started = time.monotonic()
    await repo.update((await repo.get("c1")).model_copy(update={"messages": encoded}), pending)
    assert time.monotonic() - started < HOLD_BOUND_S
    assert len(await rows(wal, "c1")) == count


async def test_deleting_fifty_big_images_never_holds_one_transaction_long(wal, monkeypatch) -> None:
    repo = ChatSessionRepository(wal)
    await make_chat(repo, "c1")
    await save(repo, "c1", history(*[blob_image(i, os.urandom(1_000_000)) for i in range(10)]))
    for i in range(10, 50):  # the rest directly (a save would delete what it does not name)
        await wal.execute(
            "INSERT OR IGNORE INTO chat_images VALUES (?, 'c1', 'image/png', 8, 8, ?, ?)",
            (f"img_{i:016x}", os.urandom(1_000_000), OLD),
        )
    await wal.commit()
    spy = Spy(monkeypatch)
    await repo.delete("c1")
    assert await rows(wal) == []
    assert len(spy.transactions) >= 50 // _chat_images.DELETE_BATCH
    assert max(spy.transactions) < HOLD_BOUND_S
    assert spy.checkpoints == 1


# --- AC11, AC15: restart, cap -----------------------------------------------------------------


async def test_the_images_survive_a_restart(wal) -> None:
    repo = ChatSessionRepository(wal)
    await make_chat(repo, "c1")
    await save(repo, "c1", history(blob_image(1, b"one"), blob_image(2, b"two")))
    before = await rows(wal)
    path = wal.db_path
    again = await aiosqlite.connect(str(path))
    again.row_factory = aiosqlite.Row
    try:
        assert await rows(again) == before == [f"img_{1:016x}", f"img_{2:016x}"]
        fresh = ChatSessionRepository(again)
        decoded = decode_messages((await fresh.get("c1")).messages)
    finally:
        await again.close()
    shown = decoded[-1].tool_result.images
    assert [(i.id, i.width, i.height, i.stored, i.data) for i in shown] == [
        (f"img_{1:016x}", 8, 8, True, None),
        (f"img_{2:016x}", 8, 8, True, None),
    ]


async def test_sixty_images_across_turns_store_exactly_fifty(conn) -> None:
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (16, 16)).save(buf, "PNG")
    raw = RawImage("image/png", b64(buf.getvalue()))
    repo = ChatSessionRepository(conn)
    await make_chat(repo, "c1")
    messages: list[Message] = [Message.system("sys")]
    for n in range(60):
        messages.append(call(f"c{n}"))
        tool_result = await build_tool_result(f"c{n}", image_marker(0), [raw], messages)
        messages.append(Message.tool(tool_result))
        await save(repo, "c1", messages)
    stored = [m.tool_result.images[0] for m in messages if m.tool_result]
    assert [i.stored for i in stored].count(True) == MAX_STORED_IMAGES == 50
    assert len(await rows(conn, "c1")) == 50
    assert set(await rows(conn, "c1")) == {i.id for i in stored if i.stored}


# --- AC13: raw bytes -------------------------------------------------------------------------

VICTIM_MARK = b"VICTIM-IMG-MARKER-5c1e9a7b"
BYSTANDER_MARK = b"BYSTANDER-IMG-MARKER-2d8f40e6"


def marked(mark: bytes) -> bytes:
    return b"\x89PNG" + mark + os.urandom(20_000)


async def _raw_world(isolated_db):
    from the_one.config import settings
    from the_one.db.connection import get_connection

    conn = await get_connection()
    store = SQLiteAgentStore(
        conn, Encryptor(Fernet.generate_key(), key_path=settings.data_dir / "img.key")
    )
    await store.save(AgentConfig(name="ag"))
    await store.save(AgentConfig(name="ag-b"))
    repo = ChatSessionRepository(conn)
    await make_chat(repo, "keep-1", "ag-b")
    await make_chat(repo, "victim", "ag")
    await make_chat(repo, "bystander", "ag-b")
    await save(repo, "victim", history(blob_image(1, marked(VICTIM_MARK))))
    await save(repo, "bystander", history(blob_image(2, marked(BYSTANDER_MARK))))
    await conn.execute("UPDATE chat_sessions SET updated_at = ? WHERE id = 'victim'", (OLD,))
    await conn.commit()
    return conn, store, repo


@pytest.mark.parametrize("path", PATHS)
async def test_a_deleted_images_bytes_are_in_neither_the_db_nor_the_wal_file(
    isolated_db, path
) -> None:
    from the_one.config import settings

    action, _ = PATHS[path]
    conn, store, repo = await _raw_world(isolated_db)
    db = settings.db_path
    wal = db.with_name(db.name + "-wal")

    def on_disk(needle: bytes) -> bool:
        return any(p.exists() and needle in p.read_bytes() for p in (db, wal))

    assert on_disk(VICTIM_MARK), "the marker must be on disk before the delete (else vacuous)"
    await action(repo, store, conn)
    if path == "agent_delete":  # the route's own checkpoint
        await db_connection.checkpoint_wal(conn)
    assert not on_disk(VICTIM_MARK)
    async with conn.execute(
        "SELECT 1 FROM chat_images WHERE instr(data, ?) > 0", (BYSTANDER_MARK,)
    ) as cur:
        assert await cur.fetchone() is not None
