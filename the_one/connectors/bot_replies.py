"""The bot reply cap (Sortie 24 DD5).

An agent answers at most :data:`BOT_REPLY_CAP` bot messages in a row in one chat. The chat
key is ``(connector_id, channel_id, thread_id)``, the same key as the session. A person's
message in the chat resets the count (:meth:`BotReplyCap.note_person`); so does a quiet spell
of :data:`BOT_REPLY_IDLE_RESET_SECONDS` since the last *answered* bot message. A message the
cap drops does not move that timer, so a loop that has gone quiet stays quiet.

In memory only: a restart re-allows the cap. ``try_count`` is synchronous (check and
increment in one call, no ``await``), which makes it atomic under asyncio.
"""

from __future__ import annotations

import time
from collections.abc import Callable

BOT_REPLY_CAP = 5
BOT_REPLY_IDLE_RESET_SECONDS = 600

ChatKey = tuple[str, str, str | None]


class BotReplyCap:
    """Per-chat count of consecutive answered bot messages, with an injectable clock."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._counts: dict[ChatKey, tuple[int, float]] = {}

    def note_person(self, key: ChatKey) -> None:
        """An admitted person spoke in this chat: the count starts over."""
        self._counts.pop(key, None)

    def try_count(self, key: ChatKey) -> bool:
        """Count one answered bot message; False when the cap is reached (nothing changes)."""
        now = self._clock()
        count, last = self._counts.get(key, (0, now))
        if count and now - last > BOT_REPLY_IDLE_RESET_SECONDS:
            count = 0
        if count >= BOT_REPLY_CAP:
            return False
        self._counts[key] = (count + 1, now)
        return True
