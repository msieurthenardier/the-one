"""The live ``cut_off`` event (sortie 30 DD5): broadcast-only, never stored.

Kept out of ``app.py`` (at its module-size ceiling) so each settle point is one line.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from the_one.db.codec import cut_off_event
from the_one.llm.base import Message


async def send_cut_off(
    send: Callable[[Any, dict[str, Any]], Awaitable[None]], session: Any, msg: Message | None
) -> None:
    """Send ``cut_off_event(msg)`` to the session's subscribers when a reply was cut off.

    Called immediately before ``done``; ``msg`` is ``None`` for a turn that was not cut off.
    """
    if msg is not None:
        await send(session, cut_off_event(msg))
