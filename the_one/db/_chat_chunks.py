"""Chunked bulk chat deletes (Mission 38 Flight 2, Leg 5).

The retention sweep (``delete_older_than``), "Purge now" (``delete_all_for_agent``) and an agent
delete remove many chats. With FTS5 ``secure-delete`` each chat's erasure from the search index
costs real time (tens of milliseconds for a median chat, seconds for a huge one) and it lands
inside the global write lock, so one transaction over a thousand chats would hold the lock for
the sum. This module deletes them in chunks instead.

* A chunk is ONE ``write_transaction`` holding WHOLE chats: for each chat in turn the index rows
  (:func:`_chat_search.forget_chats`), then its GleepGlorp proposals and fills, then the chat row.
  A chunk never splits a chat's delete from its erasure, and a failed chunk rolls back whole.
* A chunk stops taking chats once it has held the lock about :data:`CHUNK_BUDGET_S` (time-based,
  so it adapts to the index size) or at :data:`CHUNK_MAX_CHATS`, and it does not take a chat whose
  predicted erasure time (the worst seconds-per-byte any chat of this delete has cost, times the
  chat's bytes; small chats are the worst per byte) would run it past the budget. It always takes
  at least one chat (a huge single chat is a chunk of its own; its erasure is one unsplittable
  hold).
* Chats are selected by keyset (``id > last``, in id order) over the path's condition, outside the
  lock, so the loop always ends; a chat that stops matching (a save bumped its ``updated_at``)
  is simply not deleted, and every statement re-checks the condition inside the transaction.
  The ids of a chat selected but no longer matching are still reported (the superset the retention
  sweep has always returned).
* ``await asyncio.sleep(0)`` between chunks, so another writer's turn comes between them.
* The ids of each committed chunk are appended to the caller's list as it commits. On any
  failure the exception carries them as ``partial_chat_ids`` (see :func:`attach_partial`), so the
  caller can still evict those chats' in-memory sessions: a chat deleted by an earlier chunk is
  gone and erased from the index even though the whole operation failed.

``where`` conditions are module-constant literals; values travel as parameters and the one chat
of each step as a one-element JSON array (``json_each``), so ``forget_chats``'s literal-only
contract holds.
"""

from __future__ import annotations

import asyncio
import json
import time

import aiosqlite

from the_one.db import _chat_search
from the_one.db import connection as _connection
from the_one.db._session_changes import notify_sessions_changed
from the_one.db._write_lock import write_transaction

CHUNK_BUDGET_S = 0.2
CHUNK_MAX_CHATS = 50
_MIN_COST_BYTES = 4096  # a chat counts as at least this big when estimating its erasure cost
# The estimate never drops below this (measured: a large chat on a 10,000-chat index costs about
# 1-5 microseconds per byte, a median chat 10-30), so a chat that happened to erase cheaply
# does not talk the chunk into taking a costly one next.
_FLOOR_RATE = 2e-6

# Per-chat conditions (the last parameter is the JSON array holding the one chat id).
_AGENT_COND = "agent_name = ? AND id IN (SELECT value FROM json_each(?))"
_OLDER_COND = "agent_name = ? AND updated_at < ? AND id IN (SELECT value FROM json_each(?))"

# Keyset selection (the last two parameters are the last id and the page size); the second column
# is the chat's size in bytes, the cost predictor.
# Sortie 29 DD9: the size adds the chat's image bytes (so a heavy chat is a chunk of its own);
# the third column is the image part alone, which says whether a checkpoint is due.
_IMG = (
    "(SELECT COALESCE(SUM(length(data)), 0) FROM chat_images WHERE session_id = chat_sessions.id)"
)
_SIZE = f"length(CAST(messages AS BLOB)) + {_IMG}, {_IMG}"
_AGENT_SELECT = (
    f"SELECT id, {_SIZE} FROM chat_sessions WHERE agent_name = ? AND id > ? ORDER BY id LIMIT ?"
)
_OLDER_SELECT = (
    f"SELECT id, {_SIZE} FROM chat_sessions"
    " WHERE agent_name = ? AND updated_at < ? AND id > ? ORDER BY id LIMIT ?"
)


def attach_partial(exc: BaseException, chat_ids: list[str]) -> None:
    """Record on *exc* the ids of the chats an earlier chunk already deleted (and erased)."""
    try:
        existing = list(getattr(exc, "partial_chat_ids", []))
        exc.partial_chat_ids = [*existing, *(i for i in chat_ids if i not in existing)]
    except Exception:  # noqa: BLE001 - an exception that refuses attributes still propagates
        pass


async def _delete_one(conn: aiosqlite.Connection, cond: str, params: tuple, chat_id: str) -> int:
    """Delete one chat and everything keyed to it, inside the caller's transaction."""
    bound = (*params, json.dumps([chat_id]))
    await conn.execute(
        "DELETE FROM gleepglorp_proposals WHERE session_id IN"
        f" (SELECT id FROM chat_sessions WHERE {cond})",
        bound,
    )
    await conn.execute(
        "DELETE FROM gleepglorp_fills WHERE session_id IN"
        f" (SELECT id FROM chat_sessions WHERE {cond})",
        bound,
    )
    await _chat_search.forget_chats(conn, cond, bound)
    async with conn.execute(f"DELETE FROM chat_sessions WHERE {cond}", bound) as cur:
        return max(cur.rowcount, 0)


async def delete_chats_chunked(
    conn: aiosqlite.Connection,
    agent_name: str,
    ids_out: list[str],
    *,
    cutoff: str | None = None,
    notify: bool = True,
    checkpoint: bool = True,
) -> int:
    """Delete an agent's chats (only those with ``updated_at < cutoff`` when given) in chunks.

    Appends every processed chat id to *ids_out* as its chunk commits and returns the number of
    chat rows actually deleted. ``notify_sessions_changed()`` runs once, in a ``finally``, when
    any chunk committed (``notify=False`` leaves that to the caller). A failure re-raises with
    the committed ids on ``exc.partial_chat_ids``. When a committed chunk deleted chats that held
    images, the WAL is checkpointed once at the end (``checkpoint=False`` leaves that to a caller
    that does it itself; a failure still checkpoints, best effort, for an ``Exception`` only).
    """
    if cutoff is None:
        cond, select, params = _AGENT_COND, _AGENT_SELECT, (agent_name,)
    else:
        cond, select, params = _OLDER_COND, _OLDER_SELECT, (agent_name, cutoff)
    committed = False
    deleted = 0
    last = ""
    had_images = False  # a committed chunk deleted a chat that held image bytes
    worst_rate = _FLOOR_RATE  # seconds per byte, the largest any chat of this delete has cost
    try:
        while True:
            async with conn.execute(select, (*params, last, CHUNK_MAX_CHATS)) as cur:
                page = [(row[0], row[1], row[2]) for row in await cur.fetchall()]
            if not page:
                break
            done: list[str] = []
            chunk_images = 0
            async with write_transaction(conn):
                started = time.monotonic()
                for chat_id, size, image_bytes in page:
                    size = max(size, _MIN_COST_BYTES)
                    began = time.monotonic()
                    # Predict this chat's cost from the worst seconds-per-byte any chat of this
                    # delete has shown (small chats cost the most per byte) and leave it to the
                    # next chunk if it would not fit; the first chat of a chunk is always taken.
                    if done and (began - started) + worst_rate * size > CHUNK_BUDGET_S:
                        break
                    deleted += await _delete_one(conn, cond, params, chat_id)
                    done.append(chat_id)
                    chunk_images += image_bytes
                    now = time.monotonic()
                    worst_rate = max(worst_rate, (now - began) / size)
                    if now - started >= CHUNK_BUDGET_S:
                        break
            # Committed: the chunk's chats are gone and erased from the index.
            committed = True
            had_images = had_images or chunk_images > 0
            ids_out.extend(done)
            last = done[-1]
            await asyncio.sleep(0)
        if checkpoint and had_images:
            await _connection.checkpoint_wal(conn)
    except BaseException as exc:
        attach_partial(exc, ids_out)
        if isinstance(exc, Exception) and had_images:  # best effort; never on a cancel
            await _connection.checkpoint_wal(conn)
        raise
    finally:
        if committed and notify:
            notify_sessions_changed()
    return deleted
