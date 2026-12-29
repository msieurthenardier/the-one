"""Chat read state (Mission 38 F1, DD1/DD2/DD5/DD7).

Two counters per web chat: ``reply_seq`` counts finished replies, ``read_seq`` is the highest
``reply_seq`` the operator has read. A chat is unread when ``platform IS NULL AND reply_seq >
read_seq``. Nothing here touches ``updated_at``, ``title`` or ``messages``: a read must not move
the list's recency order or the retention clock. Every function is one ``write_transaction`` and
notifies ``sessions_changed`` (after the commit) only when a row actually changed.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Iterable

import aiosqlite

from the_one.db._session_changes import notify_sessions_changed
from the_one.db._write_lock import write_transaction

logger = logging.getLogger(__name__)

ConnGetter = Callable[[], Awaitable[aiosqlite.Connection]]


async def record_reply(
    conn: aiosqlite.Connection, session_id: str, viewed_fn: Callable[[str], bool]
) -> bool:
    """Count one finished reply; read at once when ``viewed_fn(session_id)`` says it is on screen.

    ``viewed_fn`` is evaluated after the write lock is held, so a ``viewing`` mark (which takes
    the same lock) cannot slip between the check and the write. Connector chats never change.
    """
    async with write_transaction(conn):
        viewed = 1 if viewed_fn(session_id) else 0
        cur = await conn.execute(
            "UPDATE chat_sessions SET reply_seq = reply_seq + 1,"
            " read_seq = CASE WHEN :viewed THEN reply_seq + 1 ELSE read_seq END"
            " WHERE id = :id AND platform IS NULL",
            {"viewed": viewed, "id": session_id},
        )
        changed = cur.rowcount > 0
    if changed:
        notify_sessions_changed()
    return changed


async def mark_viewed(conn: aiosqlite.Connection, session_id: str) -> bool:
    """A viewing socket shows this chat: it has every reply so far, so mark it all read."""
    async with write_transaction(conn):
        cur = await conn.execute(
            "UPDATE chat_sessions SET read_seq = reply_seq"
            " WHERE id = ? AND platform IS NULL AND read_seq < reply_seq",
            (session_id,),
        )
        changed = cur.rowcount > 0
    if changed:
        notify_sessions_changed()
    return changed


async def mark_read(conn: aiosqlite.Connection, pairs: Iterable[tuple[str, int]]) -> int:
    """Bulk read: ``read_seq`` moves to ``min(seen, reply_seq)``, never backwards.

    Returns the number of chats whose ``read_seq`` moved. A reply that finished after the
    caller's snapshot stays unread; unknown ids and connector chats are skipped.
    """
    moved = 0
    async with write_transaction(conn):
        for session_id, seen in pairs:
            cur = await conn.execute(
                "UPDATE chat_sessions SET read_seq = MAX(read_seq, MIN(:seen, reply_seq))"
                " WHERE id = :id AND platform IS NULL AND MIN(:seen, reply_seq) > read_seq",
                {"seen": seen, "id": session_id},
            )
            moved += max(cur.rowcount, 0)
    if moved:
        notify_sessions_changed()
    return moved


async def clear_unread(conn: aiosqlite.Connection, session_id: str) -> bool:
    """``/reset``: a cleared chat has nothing left to read."""
    async with write_transaction(conn):
        cur = await conn.execute(
            "UPDATE chat_sessions SET read_seq = reply_seq WHERE id = ? AND platform IS NULL "
            "AND read_seq < reply_seq",
            (session_id,),
        )
        changed = cur.rowcount > 0
    if changed:
        notify_sessions_changed()
    return changed


async def record_for_session(get_conn: ConnGetter, session_id: str) -> bool:
    """Record a reply on the connection ``get_conn()`` returns now (never one captured earlier)."""
    from the_one.sessions._viewing import is_viewed

    return await record_reply(await get_conn(), session_id, is_viewed)


def make_turn_end_hook(get_conn: ConnGetter) -> Callable[[str], Awaitable[None]]:
    """The hook ``track_turn`` awaits at the end of a turn that ran (DD2)."""

    async def hook(session_id: str) -> None:
        await record_for_session(get_conn, session_id)

    return hook


async def record_resume(get_conn: ConnGetter, session: object) -> None:
    """Record the reply an MCP sign-in resume finished. The resume holds the chat's lock through
    ``track_turn(record_reply=False)`` and records here, so that a resume that pauses again
    records nothing.

    Never raises (a failed record must not read as a failed resume), except ``CancelledError``.
    """
    if getattr(session, "platform", None) is not None:
        return
    try:
        await record_for_session(get_conn, session.id)  # type: ignore[attr-defined]
    except Exception:
        logger.warning("recording the resumed reply failed", exc_info=True)


async def mark_viewed_via(get_conn: ConnGetter, session_id: str) -> bool:
    """:func:`mark_viewed` on the connection ``get_conn()`` returns now."""
    return await mark_viewed(await get_conn(), session_id)


async def clear_unread_via(get_conn: ConnGetter, session_id: str) -> None:
    """:func:`clear_unread` after a ``/reset``; a failure is logged, never raised."""
    try:
        await clear_unread(await get_conn(), session_id)
    except Exception:
        logger.warning("clearing unread after /reset failed", exc_info=True)
