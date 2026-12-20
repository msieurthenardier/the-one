"""The web layer's side of the sub-agent manager (M41 F1 L6, DD13).

Every function catches and logs its own failure (ids only, never a cancel), so each call site in
``app.py`` and ``api.py`` is one line with no ``try``. **No function here waits for a stop**: the
turn's ``finally`` and the delete, purge and reset sites run the stop's synchronous first part
(stop state, queue removal, task cancel) and return; the manager holds the tail (the wait for the
endings and the ending write) itself. This module imports neither ``app`` nor ``api``.
"""

from __future__ import annotations

import logging

from the_one.agent._context import TurnContext
from the_one.db import _subagent_runs as subagent_store
from the_one.db._write_lock import write_transaction
from the_one.subagents.manager import get_manager
from the_one.subagents.notify import notify_changed

logger = logging.getLogger(__name__)


def end_turn(turn: TurnContext) -> None:
    """A turn's end: stop the sub-agents it started. Returns at once for a turn that started
    none, before touching the manager."""
    if not turn.subagent_runs:
        return
    try:
        get_manager().end_turn_nowait(list(turn.subagent_runs), turn.session_id)
    except Exception:  # noqa: BLE001 - a turn's end never fails on this
        logger.warning("Could not stop a turn's sub-agents", exc_info=True)


def stop_chat(session_id: str) -> None:
    """Stop every live sub-agent of a chat (before a delete, a purge, a reset) and forget the
    chat's turn record (the dock's set of runs)."""
    try:
        get_manager().forget_turn_runs(session_id)
        get_manager().stop_chat_nowait(session_id)
    except Exception:  # noqa: BLE001
        logger.warning("Could not stop a chat's sub-agents: chat=%s", session_id, exc_info=True)


def stop_agent(name: str) -> None:
    """Stop every live sub-agent of every chat of an agent (Purge now, an agent delete)."""
    try:
        get_manager().stop_agent_nowait(name)
    except Exception:  # noqa: BLE001
        logger.warning("Could not stop an agent's sub-agents: agent=%s", name, exc_info=True)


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
