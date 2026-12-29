"""The two live frames that say a turn stopped short: ``cut_off`` and ``step_limit``.

``cut_off`` (sortie 30 DD5) is broadcast-only: a re-join replays it from the stored message.
``step_limit`` (sortie 39 DD3) is also added to ``Session.history``, because a join during the
next turn replays the cached history instead of rebuilding it from the messages.

Both are built by the codec from the stored message, so the live frame and the replayed event
agree. Kept out of ``app.py`` (at its module-size ceiling) so each settle point is one line.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from the_one.db.codec import cut_off_event, step_limit_event
from the_one.llm.base import Message


async def send_cut_off(
    send: Callable[[Any, dict[str, Any]], Awaitable[None]], session: Any, msg: Message | None
) -> None:
    """Send ``cut_off_event(msg)`` to the session's subscribers when a reply was cut off.

    Called immediately before ``done``; ``msg`` is ``None`` for a turn that was not cut off.
    """
    if msg is not None:
        await send(session, cut_off_event(msg))


async def send_step_limit(
    send: Callable[[Any, dict[str, Any]], Awaitable[None]], session: Any, msg: Message | None
) -> None:
    """Add ``step_limit_event(msg)`` to the session's history and send it to its subscribers.

    Called immediately before ``done``; ``msg`` is the message ``mark_step_limit`` marked, or
    ``None`` for a turn that did not end at its step limit.
    """
    if msg is not None:
        event = step_limit_event(msg)
        session.add_event(event)
        await send(session, event)
