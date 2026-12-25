"""The web layer's side of the sub-agent manager (M41 F1 L6, DD13).

Every function catches and logs its own failure (ids only, never a cancel), so each call site in
``app.py`` and ``api.py`` is one line with no ``try``. **No function here waits for a stop**
(``sync_mark`` waits only for the database): the turn's ``finally`` and the delete, purge and
reset sites run the stop's synchronous first part (stop state, queue removal, task cancel) and
return; the manager holds the tail (the wait for the endings and the ending write) itself. This
module imports neither ``app`` nor ``api``.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import aiosqlite

from the_one.agent._context import TurnContext
from the_one.db import _subagent_runs as subagent_store
from the_one.db._write_lock import write_transaction
from the_one.interfaces.web._subagents_wake import Hold, current_hold, get_scheduler, live_hold
from the_one.subagents.manager import get_manager
from the_one.subagents.notify import notify_changed

logger = logging.getLogger(__name__)


def end_turn(turn: TurnContext) -> None:
    """A call's end: with a live hold of this chat, hand the call's sub-agents to the hold (it
    decides at its own end, ``end_hold``); with none, stop them. Returns at once for a call that
    started none, before touching the manager."""
    if not turn.subagent_runs:
        return
    hold = live_hold(turn.session_id) if turn.session_id else None
    if hold is not None:
        hold.run_ids.extend(r for r in turn.subagent_runs if r not in hold.run_ids)
        return
    try:
        get_manager().end_turn_nowait(list(turn.subagent_runs), turn.session_id)
    except Exception:  # noqa: BLE001 - a turn's end never fails on this
        logger.warning("Could not stop a turn's sub-agents", exc_info=True)


def end_hold(hold: Hold | None, *, leave_running: bool) -> None:
    """A hold's end (still inside the chat lock): close it, then leave its runs running or stop
    them. Synchronous, waits for nothing, never raises; a no-op for ``None``."""
    if hold is None:
        return
    hold.closed = True
    if not hold.run_ids:
        return
    try:
        scheduler = get_scheduler()
        if leave_running:
            get_manager().leave_running(hold.run_ids)
            if scheduler is not None:  # DD6: the check-in runs while background runs live
                scheduler.hold_left_running(hold.session_id)
        else:
            get_manager().end_turn_nowait(list(hold.run_ids), hold.session_id)
            if scheduler is not None:  # a stopped hold wakes nothing for its own runs
                scheduler.forget(hold.session_id, hold.run_ids)
    except Exception:  # noqa: BLE001 - a turn's end never fails on this
        logger.warning("Could not end a hold's sub-agents", exc_info=True)


@asynccontextmanager
async def hold_scope(session_id: str, source: str) -> AsyncIterator[Hold]:
    """One lock hold (DD1), entered inside ``track_turn``: create the hold and set
    ``current_hold`` for the body; a cancel or an exception out of the body marks it failed
    (and is re-raised); at the end, still inside the lock, ``end_hold`` and reset the var."""
    hold = Hold(session_id, source)
    token = current_hold.set(hold)
    try:
        yield hold
    except BaseException:
        hold.failed = True
        raise
    finally:
        end_hold(hold, leave_running=hold.leaves_running())
        current_hold.reset(token)


def subagents_running(session_id: str) -> int:
    """How many sub-agents the chat has live (the Chats list's count); 0 on any failure."""
    try:
        return get_manager().live_count(session_id)
    except Exception:  # noqa: BLE001
        return 0


def wakes_paused(session_id: str) -> bool:
    """Whether the chat's self-started turns stopped at the cap (DD8); False with no scheduler."""
    scheduler = get_scheduler()
    return scheduler is not None and scheduler.wakes_paused(session_id)


def stop_chat(session_id: str) -> None:
    """Stop every live sub-agent of a chat (before a delete, a purge, a reset) and forget the
    chat's turn record (the dock's set of runs)."""
    try:
        scheduler = get_scheduler()
        if scheduler is not None:
            scheduler.drop_chat(session_id)  # no wake for a chat that was stopped or is gone
        get_manager().forget_turn_runs(session_id)
        get_manager().stop_chat_nowait(session_id)
    except Exception:  # noqa: BLE001
        logger.warning("Could not stop a chat's sub-agents: chat=%s", session_id, exc_info=True)


def stop_agent(name: str) -> None:
    """Stop every live sub-agent of every chat of an agent (Purge now, an agent delete)."""
    try:
        scheduler = get_scheduler()
        if scheduler is not None:
            scheduler.drop_agent(name)
        get_manager().stop_agent_nowait(name)
    except Exception:  # noqa: BLE001
        logger.warning("Could not stop an agent's sub-agents: agent=%s", name, exc_info=True)


def stop_background(agent_name: str) -> None:
    """The agent's switch turned off: mark it off, then stop its background runs as
    ``stopped_by_operator`` (a running turn's own runs are left to that turn, whose end stops
    them while the mark is set)."""
    try:
        get_manager().set_agent_off(agent_name, True)
        scheduler = get_scheduler()
        if scheduler is not None:
            scheduler.drop_agent(agent_name)
        get_manager().stop_background_nowait(agent_name)
    except Exception:  # noqa: BLE001
        logger.warning(
            "Could not stop an agent's background runs: agent=%s", agent_name, exc_info=True
        )


def allow_agent(agent_name: str) -> None:
    """The agent's switch turned on: clear the off mark."""
    try:
        get_manager().set_agent_off(agent_name, False)
    except Exception:  # noqa: BLE001
        logger.warning("Could not clear an agent's off mark: agent=%s", agent_name, exc_info=True)


_mark_lock = asyncio.Lock()


def reset_for_test() -> None:
    """Replace the mark lock (tests only): a lock binds to a loop on first contention."""
    global _mark_lock
    _mark_lock = asyncio.Lock()


async def sync_mark(conn: aiosqlite.Connection, agent_name: str) -> None:
    """Make the agent's live off mark follow its stored switch: off stops its background runs
    (``stop_background``), on or no such agent clears the mark. Called after the commit by every
    write that can change the switch or move a name (create, the setter route, rename, delete,
    an approved proposal), never inside a transaction. It re-reads rather than take the written
    value, and holds one lock over read and update, so two writes that cross leave the mark as
    the last commit left the row."""
    try:
        async with _mark_lock:
            # Under the write lock: committed data only (all tasks share one connection).
            async with write_transaction(conn):
                stored = await subagent_store.agent_settings(conn, agent_name)
            if stored is not None and not stored[0]:
                stop_background(agent_name)
            else:
                allow_agent(agent_name)
    except Exception:  # noqa: BLE001 - a write that committed never fails on this
        logger.warning("Could not sync an agent's off mark: agent=%s", agent_name, exc_info=True)


async def reset_chat(session_id: str) -> None:
    """``/reset``: stop the chat's sub-agents, then delete its runs so the next one is ``s1``."""
    stop_chat(session_id)
    try:
        from the_one.db.connection import get_connection  # at call time: the seam tests patch

        conn = await get_connection()
        async with write_transaction(conn):
            await subagent_store.delete_for_chat(conn, session_id)
    except Exception:  # noqa: BLE001
        logger.warning(
            "Could not clear a chat's sub-agent runs: chat=%s", session_id, exc_info=True
        )
    # The windows re-read an empty list (the dock went stale after /reset before this line).
    notify_changed(session_id)


async def startup_sweep() -> None:
    """Startup: every run left ``waiting`` or ``running`` by a stopped app reads ``interrupted``."""
    try:
        await get_manager().sweep_startup()
    except Exception:  # noqa: BLE001 - never blocks boot
        logger.warning("Sub-agent startup sweep failed", exc_info=True)


async def shutdown_drain() -> None:
    """Shutdown: stop everything still live and wait (bounded) for the endings to be written."""
    try:
        await get_manager().drain()
    except Exception:  # noqa: BLE001
        logger.warning("Sub-agent shutdown drain failed", exc_info=True)
