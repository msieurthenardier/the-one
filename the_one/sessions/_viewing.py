"""Which chat each socket shows, and whether it is viewing it (Mission 38 F1, DD3/DD5).

A socket *shows* a chat when the web socket loop's ``session`` variable is bound to it (or its
join came back degraded: the client shows the history though the socket never subscribed). It is
*viewing* when the client said ``{"action": "viewing", "on": true}``: the chat is on screen in a
visible window. :func:`is_viewed` is true when any viewing socket shows the chat. Synchronous and
stdlib-only: every update lands before the caller's next await, so a record that runs afterwards
sees it (the race argument in DD2).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

logger = logging.getLogger(__name__)

# ws -> [shows (chat id | None), viewing]. Keyed by socket identity (sockets are not hashable by
# value in every test double, so ``id(ws)`` is the key).
_state: dict[int, list[Any]] = {}

# Tracked mark tasks (the socket loop has no task set of its own). The lifespan cancels and
# gathers them before it unregisters the turn-end hook.
_mark_tasks: set[asyncio.Task] = set()


def set_shows(ws: Any, session_id: str | None) -> None:
    entry = _state.setdefault(id(ws), [None, False])
    entry[0] = session_id


def set_viewing(ws: Any, on: bool) -> bool:
    """Set the viewing flag; True when it changed."""
    entry = _state.setdefault(id(ws), [None, False])
    changed = entry[1] != on
    entry[1] = on
    return changed


def shows(ws: Any) -> str | None:
    entry = _state.get(id(ws))
    return entry[0] if entry else None


def is_viewing(ws: Any) -> bool:
    entry = _state.get(id(ws))
    return bool(entry and entry[1])


def forget(ws: Any) -> None:
    _state.pop(id(ws), None)


def is_viewed(session_id: str) -> bool:
    return any(entry[1] and entry[0] == session_id for entry in _state.values())


def viewing_action(ws: Any, payload: dict, get_conn: Callable[[], Awaitable[Any]]) -> None:
    """Apply a ``viewing`` frame (no reply frame). The registry updates before any await.

    A non-bool ``on`` is ignored. ``on: true`` with a chat shown spawns a mark of that chat
    (even if the flag did not change: a re-send after a reconnect re-marks); ``off`` marks
    nothing. With no chat shown (a ``viewing`` before any join) nothing happens.
    """
    on = payload.get("on")
    if not isinstance(on, bool):
        return
    set_viewing(ws, on)
    if on:
        spawn_mark(ws, get_conn)


def show(ws: Any, session_id: str, get_conn: Callable[[], Awaitable[Any]]) -> None:
    """The socket now shows ``session_id`` (call after the reply frame went out).

    A socket that is already viewing gets the chat marked read by a tracked task, so a join
    reply never waits on the global write lock.
    """
    set_shows(ws, session_id)
    if is_viewing(ws):
        spawn_mark(ws, get_conn)


def clear_shows_if(ws: Any, session_id: str) -> None:
    """Clear *shows* when it is ``session_id`` (compare the registry, not the loop's variable)."""
    if shows(ws) == session_id:
        set_shows(ws, None)


def spawn_mark(ws: Any, get_conn: Callable[[], Awaitable[Any]]) -> None:
    """Start a tracked task that marks the chat this socket shows as read."""
    session_id = shows(ws)
    if session_id is None:
        return

    async def _run() -> None:
        from the_one.db._read_state import mark_viewed_via

        try:
            await mark_viewed_via(get_conn, session_id)
        except Exception:
            logger.warning("viewing mark failed", exc_info=True)

    task = asyncio.get_running_loop().create_task(_run())
    _mark_tasks.add(task)
    task.add_done_callback(_mark_tasks.discard)


async def drain_marks() -> None:
    """Cancel and gather the pending mark tasks (lifespan shutdown)."""
    tasks = list(_mark_tasks)
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)


def clear_for_test() -> None:
    _state.clear()
    for task in list(_mark_tasks):
        try:
            task.cancel()
        except RuntimeError:  # its loop is already closed
            pass
    _mark_tasks.clear()
