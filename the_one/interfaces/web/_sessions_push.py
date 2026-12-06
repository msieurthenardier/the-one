"""The coalescing ``sessions_changed`` push listener, moved out of ``app.py`` in Mission 38
Flight 1 (DD10). ``_push`` reads ``_chat_repo`` and ``_session_to_list_payload`` from the app
module at call time (a function-local import, so there is no import cycle and a test that
patches them on the app module still takes effect)."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from the_one.sessions import all_sockets, broadcast_to_all

# Keeps the old logger name so the "read failed" record is unchanged by the move.
logger = logging.getLogger("the_one.interfaces.web.app")


class _SessionsPushListener:
    """Coalesces `sessions_changed` signals into one trailing push.

    `notify` is the db-layer listener: callable from any thread. The first
    signal arms a push `WINDOW` seconds later; further signals inside the
    window fold into it. The push clears `pending` BEFORE reading, so a
    write landing during the read arms a new push (no write is lost).
    """

    WINDOW = 0.25

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self.pending: asyncio.Task[None] | None = None
        self._tasks: set[asyncio.Task[None]] = set()
        self.closed = False

    def notify(self) -> None:
        if self.closed:
            return
        try:
            on_loop = asyncio.get_running_loop() is self.loop
        except RuntimeError:
            on_loop = False
        if on_loop:
            self._schedule()
            return
        if self.loop.is_closed():
            return
        try:
            self.loop.call_soon_threadsafe(self._schedule)
        except RuntimeError:
            return  # loop closed between the check and the call

    def _schedule(self) -> None:
        if self.closed or self.pending is not None:
            return
        task = self.loop.create_task(self._push())
        self.pending = task
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _push(self) -> None:
        from the_one.interfaces.web import app as _app

        await asyncio.sleep(self.WINDOW)
        self.pending = None
        if self.closed or not all_sockets():
            return
        try:
            rows = await (await _app._chat_repo()).list_summaries()
        except Exception:
            logger.warning("sessions_changed read failed; no push sent", exc_info=True)
            return
        await broadcast_to_all(
            {
                "type": "sessions_changed",
                "sessions": [_app._session_to_list_payload(r) for r in rows],
            }
        )

    async def close(self) -> None:
        self.closed = True
        self.pending = None
        for task in list(self._tasks):
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
