"""Stored tool images (sortie 29, leg 2): the ``chat_images`` table.

An image a tool returned is kept downscaled, as raw PNG or JPEG bytes, in its own table tied to
its chat by ``ON DELETE CASCADE``. The chat's row carries only the metadata (the codec never
encodes bytes). Writes ride the chat's save transaction; deletes of a chat's images on the paths
that keep the chat row (Purge, a rewrite through ``update``) and on a one-chat delete run in
small batches, each its own ``write_transaction``, so no hold is long. Chunked bulk deletes
(``_chat_chunks``) rely on the cascade inside the chat's own chunk transaction instead.

A rebuild of the chats table that drops it with foreign keys on would cascade every image
away; a future rebuild must turn them off first (``the_one/agents.md``).
"""

from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import Iterable

import aiosqlite

from the_one.db import connection as _connection
from the_one.db._write_lock import write_transaction
from the_one.db.models import now_iso
from the_one.llm.base import ToolImage

# Images deleted per write transaction (about 1 MB each, so one hold stays short).
DELETE_BATCH = 8


async def migrate_v63(conn: aiosqlite.Connection) -> None:
    """Create ``chat_images`` and its index (idempotent)."""
    await conn.execute(
        "CREATE TABLE IF NOT EXISTS chat_images ("
        " id TEXT PRIMARY KEY,"
        " session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,"
        " media_type TEXT NOT NULL,"
        " width INTEGER NOT NULL,"
        " height INTEGER NOT NULL,"
        " data BLOB NOT NULL,"
        " created_at TEXT NOT NULL)"
    )
    await conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_chat_images_session ON chat_images(session_id)"
    )


def pending(images: Iterable[ToolImage] | None) -> list[ToolImage]:
    """The images a save must write: stored, with bytes in memory, not yet written."""
    return [i for i in images or () if i.stored and i.data and not i.persisted]


def mark_persisted(images: list[ToolImage]) -> None:
    for im in images:
        im.persisted = True


def decode_rows(images: list[ToolImage]) -> list[tuple[str, str, int, int, bytes]]:
    """Base64 to bytes, before the write lock (a corrupt one is skipped, never fails a save)."""
    rows = []
    for im in images:
        try:
            raw = base64.b64decode(im.data or "", validate=True)
        except ValueError:
            continue
        rows.append((im.id, im.media_type, im.width, im.height, raw))
    return rows


async def insert(
    conn: aiosqlite.Connection, session_id: str, rows: list[tuple[str, str, int, int, bytes]]
) -> None:
    """Write the rows (inside the caller's transaction); a repeated id is a no-op."""
    stamp = now_iso()
    await conn.executemany(
        "INSERT OR IGNORE INTO chat_images"
        " (id, session_id, media_type, width, height, data, created_at)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(i, session_id, m, w, h, d, stamp) for i, m, w, h, d in rows],
    )


def referenced_ids(messages_json: str) -> list[str]:
    """Every image id the saved messages' ``tool_result.images`` name."""
    try:
        messages = json.loads(messages_json)
    except ValueError:
        return []
    found: list[str] = []
    for m in messages if isinstance(messages, list) else ():
        result = m.get("tool_result") if isinstance(m, dict) else None
        for im in (result.get("images") if isinstance(result, dict) else None) or ():
            if isinstance(im, dict) and isinstance(im.get("id"), str):
                found.append(im["id"])
    return found


async def checkpoint_after(conn: aiosqlite.Connection, deleted: int) -> None:
    """Fold the WAL once, when an operation deleted at least one image row."""
    if deleted > 0:
        await _connection.checkpoint_wal(conn)


async def has_images(conn: aiosqlite.Connection, session_id: str) -> bool:
    async with conn.execute(
        "SELECT 1 FROM chat_images WHERE session_id = ? LIMIT 1", (session_id,)
    ) as cur:
        return await cur.fetchone() is not None


async def read_image(
    conn: aiosqlite.Connection, session_id: str, image_id: str
) -> tuple[str, bytes] | None:
    """``(media_type, bytes)`` of one stored image of this chat, or ``None``. The chat's id is
    in the WHERE clause, so another chat's image is never found (the route's ownership check)."""
    async with conn.execute(
        "SELECT media_type, data FROM chat_images WHERE id = ? AND session_id = ?",
        (image_id, session_id),
    ) as cur:
        row = await cur.fetchone()
    return None if row is None else (str(row[0]), bytes(row[1]))


async def read_image_with_size(
    conn: aiosqlite.Connection, session_id: str, image_id: str
) -> tuple[str, int, int, bytes] | None:
    """``(media_type, width, height, bytes)`` of one stored image of this chat, or ``None``
    (same chat scoping as ``read_image``; ``view_chat_image`` uses it)."""
    async with conn.execute(
        "SELECT media_type, width, height, data FROM chat_images WHERE id = ? AND session_id = ?",
        (image_id, session_id),
    ) as cur:
        row = await cur.fetchone()
    return None if row is None else (str(row[0]), int(row[1]), int(row[2]), bytes(row[3]))


async def _delete_batches(conn: aiosqlite.Connection, probe: str, where: str, params: tuple) -> int:
    """Delete matching images in batches; each batch is its own transaction."""
    total = 0
    while True:
        # Lock-free look first: no write transaction when there is nothing to delete.
        async with conn.execute(f"SELECT 1 FROM chat_images WHERE {probe} LIMIT 1", params) as cur:
            if await cur.fetchone() is None:
                return total
        async with write_transaction(conn):
            async with conn.execute(
                "DELETE FROM chat_images WHERE rowid IN"
                f" (SELECT rowid FROM chat_images WHERE {where} LIMIT {DELETE_BATCH})",
                params,
            ) as cur:
                done = max(cur.rowcount, 0)
        total += done
        if done == 0:
            return total
        await asyncio.sleep(0)


async def delete_for_chat(conn: aiosqlite.Connection, session_id: str) -> int:
    """Delete all of a chat's images in bounded batches; returns how many went."""
    where = "session_id = ?"
    return await _delete_batches(conn, where, where, (session_id,))


async def delete_unreferenced(
    conn: aiosqlite.Connection, session_id: str, messages_json: str
) -> int:
    """Delete the chat's images no saved message names; one checkpoint when any went.

    Each batch re-checks in SQL against the chat's live row, so an image a newer save has
    just written and referenced is never taken (a missing chat row means nothing is kept).
    """
    if not await has_images(conn, session_id):
        return 0
    where = (
        "session_id = ? AND id NOT IN (SELECT value FROM json_each(?))"
        " AND NOT EXISTS (SELECT 1 FROM chat_sessions s WHERE s.id = chat_images.session_id"
        " AND instr(s.messages, chat_images.id) > 0)"
    )
    params = (session_id, json.dumps(referenced_ids(messages_json)))
    deleted = await _delete_batches(conn, where, where, params)
    await checkpoint_after(conn, deleted)
    return deleted
