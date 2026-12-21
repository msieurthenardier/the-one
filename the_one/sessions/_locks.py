"""Shared per-session lock registry.

Both the WS handler (operator-typed messages) and the F3
dispatcher (peer-inbound messages) acquire the SAME asyncio.Lock
per chat_sessions.id. Closes the mission Known Issue raised in
F3 planning where the two paths owned distinct lock identities
and would have raced on agent.messages.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)

# Module-level defaultdict. Locks created lazily on first use.
# F10 hardening flag inherited from F3 _inbound.py:46-50: locks
# accumulate monotonically with session count over process
# lifetime; WeakValueDictionary / TTL / LRU is deferred until
# growth matters.
session_locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


def is_session_processing(session_id: str) -> bool:
    """True iff a lock exists for this session AND is currently held.

    MUST NOT trigger the defaultdict's lazy-create — uses .get(),
    not the [] indexer. Consumed by the WS handler's
    _restore_session and _build_session_joined_ok read paths.
    """
    lock = session_locks.get(session_id)
    return lock is not None and lock.locked()


# Web turns spawned but not yet holding the lock (Mission 31 F6 L10b). Moved here
# from the web app so the REST projection can answer ``is_session_busy`` without
# an import cycle. ONE dict object: ``app.py`` imports it under its old name and
# never rebinds it; ``clear_locks_for_test`` does not touch it.
_session_inflight: dict[str, set[asyncio.Task]] = {}


def is_session_busy(session_id: str) -> bool:
    """True iff a turn holds the session lock OR a web turn is spawned for it."""
    return is_session_processing(session_id) or bool(_session_inflight.get(session_id))


class TurnHandle:
    """Yielded by :func:`track_turn`; the body sets ``ran`` once a turn really starts."""

    __slots__ = ("ran", "record")

    def __init__(self) -> None:
        self.ran = False
        # False when the turn stored no reply (a proposal approval): the turn-end hook skips it.
        self.record = True


# The turn-end hook (Mission 38 F1 DD2): registered by the web app's lifespan, awaited by
# ``track_turn`` when a turn ran. None (unit tests, the CLI) is a no-op, so this module stays
# DB-free.
_turn_end_hook: Callable[[str], Awaitable[None]] | None = None


def set_turn_end_hook(fn: Callable[[str], Awaitable[None]] | None) -> None:
    global _turn_end_hook
    _turn_end_hook = fn


# The release hook (M41 F3 DD4): called synchronously, with the lock free, when a turn that took
# the lock ends (``track_turn``, ``hold_session_lock``). A plain callable, so this module imports
# nothing new; a failure is logged and never propagates.
_turn_release_hook: Callable[[str], None] | None = None


def set_turn_release_hook(fn: Callable[[str], None] | None) -> None:
    global _turn_release_hook
    _turn_release_hook = fn


def _run_release_hook(session_id: str) -> None:
    hook = _turn_release_hook
    if hook is None:
        return
    try:
        hook(session_id)
    except Exception:
        logger.warning("turn-release hook failed", exc_info=True)


def _notify_sessions_changed() -> None:
    # Lazy: the leaf module lives under ``the_one.db``; keep this module import-light.
    from the_one.db._session_changes import notify_sessions_changed

    notify_sessions_changed()


@asynccontextmanager
async def track_turn(session_id: str, *, record_reply: bool = True) -> AsyncIterator[TurnHandle]:
    """Acquire the session lock for a turn and tell the Chats list about it.

    Notifies once the lock is held (start). In a ``finally`` OUTSIDE the lock,
    always notifies again once the start push went out (so an early return or an
    exception before ``turn.ran`` still clears the busy state). The end push
    never reads a held lock. A cancel while waiting for the lock does not notify.

    When the body set ``turn.ran``, left ``turn.record`` true and did not end in
    ``CancelledError``, and ``record_reply`` is true, the registered turn-end hook
    records the finished reply first (an error records, a cancel does not). A hook
    failure is logged; a cancel during the hook propagates, and the end notify
    still runs.
    """
    turn = TurnHandle()
    entered = False
    cancelled = False
    try:
        async with session_locks[session_id]:
            entered = True
            _notify_sessions_changed()
            try:
                yield turn
            except asyncio.CancelledError:
                cancelled = True
                raise
    finally:
        try:
            if turn.ran:
                hook = _turn_end_hook
                if turn.record and record_reply and not cancelled and hook is not None:
                    try:
                        await hook(session_id)
                    except Exception:
                        logger.warning("turn-end hook failed", exc_info=True)
        finally:
            if entered:
                _notify_sessions_changed()
                _run_release_hook(session_id)


@asynccontextmanager
async def hold_session_lock(session_id: str) -> AsyncIterator[None]:
    """Hold the session lock for a short write that is not a turn (M36 F2 L5).

    The same lock object a turn takes, but no ``sessions_changed`` push and no turn count: a
    message appended with no turn must not make the chat flash busy.
    """
    entered = False
    try:
        async with session_locks[session_id]:
            entered = True
            yield
    finally:
        if entered:
            _run_release_hook(session_id)


def clear_locks_for_test() -> None:
    """Drop all locks. Test fixtures only — production code never
    calls this. Mirrors the pre-existing ``_clear_for_test`` on the
    MCP pool module (and, before Mission 23 Flight 1 deleted the
    connector package, the connector pool and dispatcher modules).
    """
    session_locks.clear()
