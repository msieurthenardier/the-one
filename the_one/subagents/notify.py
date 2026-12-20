"""The sub-agents' change frame (M41 F2 DD1): one content-free ``subagents_changed`` frame to a
chat's windows whenever its sub-agents change, so a window re-reads the routes.

``notify_changed`` is synchronous and never raises. It spawns a held task that awaits the
socket send, so nothing on a sub-agent's own path (its steps, its slot release, a stopper's
wait) ever waits for a socket. The frame carries no run content. This module imports nothing
from ``manager``, ``driver`` or ``tools``: they import it.

Call it only after the write it reports, never inside a ``write_transaction``.
"""

from __future__ import annotations

import asyncio
import logging

logger = logging.getLogger(__name__)

# Send tasks are held here until done, so none is collected while it runs.
_held: set[asyncio.Task] = set()


async def _send(session_id: str) -> None:
    try:
        # At call time: tests patch ``the_one.sessions._broadcast.broadcast_to_session``.
        from the_one.sessions._broadcast import broadcast_to_session

        await broadcast_to_session(
            session_id, {"type": "subagents_changed", "session_id": session_id}
        )
    except Exception as exc:  # noqa: BLE001 - a lost frame is read at the next one or a reload
        logger.debug("subagents_changed send failed (%s)", type(exc).__name__)


def notify_changed(session_id: str | None) -> None:
    """Tell the chat's windows that its sub-agents changed. A no-op without a chat id or a
    running loop."""
    if not session_id:
        return
    try:
        task = asyncio.get_running_loop().create_task(_send(session_id))
    except RuntimeError:  # no running loop
        return
    _held.add(task)
    task.add_done_callback(_held.discard)
