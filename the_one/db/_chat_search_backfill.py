"""Startup sweep and background backfill of the chat search index (Mission 38 F2 Leg 2).

After an upgrade every existing chat has no ``chat_search_docs`` row. One background task,
started by the app lifespan, first erases orphan index rows (:func:`_chat_search.sweep_orphans`)
and then indexes every chat the index does not hold, newest first, in batches capped by text
bytes. Candidates are read by keyset (``updated_at``, ``id``), so a chat with no indexable text
(which never gets a docs row) is passed once per run and never stalls it. Extraction runs in a
worker thread; each batch is one ``write_transaction`` that re-checks every chat (still there,
same ``updated_at`` and message length, still unindexed) before indexing it, so a save or delete
that lands between the read and the batch wins.

``indexing()`` is the flag the search route reports: true from :func:`start_backfill` until the
task ends for any reason.

The merge (Leg 5): :func:`merge_index` folds the index's segments with bounded FTS5 ``merge``
steps (``_chat_search.MERGE_PAGES`` pages, each its own ``write_transaction`` so no step holds the
write lock long) so each later erasure touches fewer segments and costs less. One merge task runs
at a time (:func:`start_merge`; a second request while one runs sets a dirty flag and the running
task goes round once more). It is started by the start-up task after a run that indexed or swept
anything and by the retention sweep after it deleted anything, never awaited inline, and it does
not count as ``indexing()``.
"""

from __future__ import annotations

import asyncio
import logging

from the_one.db import _chat_search, connection
from the_one.db._write_lock import write_transaction

_logger = logging.getLogger(__name__)

BATCH_BYTES = 2_000_000
PAGE_SIZE = 100
_AFTER_NEWEST = "~"  # sorts after every ISO timestamp and every chat id

_CANDIDATES_SQL = (
    "SELECT s.id, s.updated_at FROM chat_sessions s"
    " LEFT JOIN chat_search_docs d ON d.session_id = s.id"
    " WHERE d.doc_id IS NULL AND (s.updated_at, s.id) < (?, ?)"
    " ORDER BY s.updated_at DESC, s.id DESC LIMIT ?"
)

_task: asyncio.Task[None] | None = None
_indexing = False
_merge_task: asyncio.Task[None] | None = None
_merge_dirty = False


def indexing() -> bool:
    """Whether the sweep or backfill is (still) running."""
    return _indexing


async def _flush(conn, batch: list[tuple[str, str, int, _chat_search.Extracted]]) -> int:
    """Index *batch* in one transaction, skipping chats that changed since they were read."""
    done = 0
    async with write_transaction(conn):
        for session_id, updated_at, length, ex in batch:
            async with conn.execute(
                "SELECT s.updated_at, length(s.messages),"
                " (SELECT 1 FROM chat_search_docs d WHERE d.session_id = s.id)"
                " FROM chat_sessions s WHERE s.id = ?",
                (session_id,),
            ) as cur:
                row = await cur.fetchone()
            if row is None or row[0] != updated_at or row[1] != length or row[2] is not None:
                continue
            await _chat_search.index_chat(conn, session_id, ex)
            done += 1
    return done


async def backfill(conn) -> int:
    """Index every chat that has no docs row, newest first. Returns the chats indexed."""
    indexed = 0
    batch: list[tuple[str, str, int, _chat_search.Extracted]] = []
    batch_bytes = 0
    cursor = (_AFTER_NEWEST, _AFTER_NEWEST)
    while _chat_search.index_available(conn):
        async with conn.execute(_CANDIDATES_SQL, (*cursor, PAGE_SIZE)) as cur:
            page = [(row[0], row[1]) for row in await cur.fetchall()]
        if not page:
            break
        for session_id, updated_at in page:
            cursor = (updated_at, session_id)
            async with conn.execute(
                "SELECT updated_at, length(messages), messages FROM chat_sessions WHERE id = ?",
                (session_id,),
            ) as cur:
                row = await cur.fetchone()
            await asyncio.sleep(0)
            if row is None:
                continue
            ex = await asyncio.to_thread(_chat_search.extract, row[2])
            if not ex.texts:
                continue
            size = sum(len(text) for _, text in ex.texts)
            if batch and batch_bytes + size > BATCH_BYTES:
                indexed += await _flush(conn, batch)
                batch, batch_bytes = [], 0
                await asyncio.sleep(0)
            batch.append((session_id, row[0], row[1], ex))
            batch_bytes += size
        if batch:
            indexed += await _flush(conn, batch)
            batch, batch_bytes = [], 0
            await asyncio.sleep(0)
    return indexed


async def merge_index(conn) -> int:
    """Merge the index's segments in bounded steps; returns the steps run.

    Each step is one ``write_transaction`` of ``_chat_search.MERGE_PAGES`` pages with a yield
    between (a cancelled step rolls back alone). Stops when a step did no work (its
    ``total_changes`` moved by less than 2) or after ``MERGE_STEP_CAP`` steps; the next call
    carries on. The first step also writes the persistent ``usermerge`` setting. A no-op when the
    index is off.
    """
    steps = 0
    while steps < _chat_search.MERGE_STEP_CAP and _chat_search.index_available(conn):
        async with write_transaction(conn):
            worked = await _chat_search.merge_step(conn, configure=steps == 0)
        steps += 1
        if not worked:
            break
        await asyncio.sleep(0)
    return steps


async def _merge_run(conn) -> None:
    global _merge_dirty
    try:
        if conn is None:
            conn = await connection.get_connection()
        while True:
            _merge_dirty = False
            steps = await merge_index(conn)
            _logger.info("chat search: merge ran %d steps", steps)
            if not _merge_dirty:
                break
    except asyncio.CancelledError:
        raise
    except Exception:
        _logger.exception("chat search: the merge failed")


def start_merge(conn=None) -> asyncio.Task[None]:
    """Start the background merge (idempotent); while one runs, ask it to go round once more."""
    global _merge_task, _merge_dirty
    if _merge_task is not None and not _merge_task.done():
        _merge_dirty = True
        return _merge_task
    _merge_task = asyncio.get_running_loop().create_task(_merge_run(conn))
    return _merge_task


async def _run() -> None:
    global _indexing
    try:
        conn = await connection.get_connection()
        swept = count = 0
        try:
            async with write_transaction(conn):
                swept = await _chat_search.sweep_orphans(conn)
            if swept:
                _logger.info("chat search: erased the index rows of %d missing chats", swept)
        except asyncio.CancelledError:
            raise
        except Exception:
            _logger.exception("chat search: the orphan sweep failed")
        try:
            if _chat_search.index_available(conn):
                count = await backfill(conn)
                if count:
                    _logger.info("chat search: backfilled %d chats", count)
        except asyncio.CancelledError:
            raise
        except Exception:
            _logger.exception("chat search: the backfill failed")
        if (swept or count) and _chat_search.index_available(conn):
            start_merge(conn)
    except asyncio.CancelledError:
        raise
    except Exception:
        _logger.exception("chat search: the background task failed")
    finally:
        _indexing = False


def start_backfill() -> asyncio.Task[None]:
    """Start the sweep-then-backfill task (idempotent); ``indexing()`` is true at once."""
    global _task, _indexing
    if _task is not None and not _task.done():
        return _task
    conn = connection._connection
    _indexing = conn is None or _chat_search.index_available(conn)
    _task = asyncio.get_running_loop().create_task(_run())
    return _task


async def stop_backfill() -> None:
    """Cancel the backfill and merge tasks, await them and clear the module state."""
    global _task, _indexing, _merge_task, _merge_dirty
    tasks = [_task, _merge_task]
    try:
        for task in tasks:
            if task is not None:
                task.cancel()
        for task in tasks:
            if task is None:
                continue
            try:
                await task
            except asyncio.CancelledError:
                pass
            except Exception:  # noqa: BLE001 - shutdown must not fail
                _logger.exception("chat search: the background task ended with an error")
    finally:
        _task = None
        _merge_task = None
        _merge_dirty = False
        _indexing = False


def clear_for_test() -> None:
    """Drop the task references and flags without awaiting (the conftest reset)."""
    global _task, _indexing, _merge_task, _merge_dirty
    for task in (_task, _merge_task):
        if task is not None and not task.done():
            try:
                task.cancel()
            except RuntimeError:  # loop already closed
                pass
    _task = None
    _merge_task = None
    _merge_dirty = False
    _indexing = False
