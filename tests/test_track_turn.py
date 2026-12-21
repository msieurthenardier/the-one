"""``track_turn``: the one turn seam behind the Chats list's working/new-reply state.

Mission 31 Flight 6 leg 10b. A fake listener with ``asyncio.Event``s stands in
for the push; nothing here sleeps for the coalescing window.
"""

from __future__ import annotations

import asyncio

import pytest

from the_one.db import _session_changes
from the_one.sessions import (
    _locks,
    clear_locks_for_test,
    is_session_busy,
    is_session_processing,
    session_locks,
    track_turn,
)


@pytest.fixture(autouse=True)
def _clean():
    clear_locks_for_test()
    _locks._session_inflight.clear()
    _session_changes.clear_for_test()
    yield
    clear_locks_for_test()
    _locks._session_inflight.clear()
    _session_changes.clear_for_test()


async def test_start_and_end_push_and_end_reads_idle() -> None:
    seen: list[tuple[bool, bool]] = []
    _session_changes.add_listener(
        lambda: seen.append((is_session_processing("s"), is_session_busy("s")))
    )
    async with track_turn("s") as turn:
        turn.ran = True
        assert is_session_processing("s")
    assert len(seen) == 2
    start, end = seen
    assert start[0] is True
    assert end[0] is False and end[1] is False


async def test_end_push_fires_after_release_with_events() -> None:
    started, ended = asyncio.Event(), asyncio.Event()
    release = asyncio.Event()
    state: list[bool] = []

    def listener() -> None:
        if not started.is_set():
            started.set()
        else:
            state.append(is_session_processing("s"))
            ended.set()

    _session_changes.add_listener(listener)

    async def turn_body() -> None:
        async with track_turn("s") as turn:
            turn.ran = True
            await release.wait()

    task = asyncio.create_task(turn_body())
    await started.wait()
    assert is_session_processing("s")
    release.set()
    await ended.wait()
    await task
    assert state == [False]


async def test_cancel_before_acquire_does_not_notify() -> None:
    calls: list[int] = []
    _session_changes.add_listener(lambda: calls.append(1))
    await session_locks["s"].acquire()
    entered = False

    async def waiter() -> None:
        nonlocal entered
        async with track_turn("s"):
            entered = True

    task = asyncio.create_task(waiter())
    await asyncio.sleep(0)  # let it reach the lock wait
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    session_locks["s"].release()
    assert entered is False
    assert calls == []


async def test_early_return_without_ran_still_pushes_end() -> None:
    calls: list[int] = []
    _session_changes.add_listener(lambda: calls.append(1))
    async with track_turn("s"):
        pass  # connector early return: ran never set
    assert len(calls) == 2  # start and end pushes, so the row never sticks on busy


async def test_exception_before_ran_still_pushes_end() -> None:
    calls: list[int] = []
    _session_changes.add_listener(lambda: calls.append(1))
    with pytest.raises(RuntimeError):
        async with track_turn("s"):
            raise RuntimeError("boom")
    assert len(calls) == 2
    assert not is_session_processing("s")


async def test_cancel_during_turn_releases_the_lock() -> None:
    inside = asyncio.Event()

    async def body() -> None:
        async with track_turn("s") as turn:
            turn.ran = True
            inside.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(body())
    await inside.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not is_session_processing("s")


async def test_error_during_turn_propagates_and_releases() -> None:
    with pytest.raises(RuntimeError):
        async with track_turn("s") as turn:
            turn.ran = True
            raise RuntimeError("x")
    assert not is_session_processing("s")


async def test_busy_covers_inflight_registry() -> None:
    assert is_session_busy("s") is False
    _locks._session_inflight["s"] = {object()}  # type: ignore[arg-type]
    assert is_session_busy("s") is True


class _Hook:
    """A recording turn-end hook; ``raises`` / ``wait`` shape its behaviour."""

    def __init__(self, raises: BaseException | None = None, wait: asyncio.Event | None = None):
        self.calls: list[str] = []
        self.raises = raises
        self.wait = wait
        self.entered = asyncio.Event()

    async def __call__(self, session_id: str) -> None:
        self.calls.append(session_id)
        self.entered.set()
        if self.wait is not None:
            await self.wait.wait()
        if self.raises is not None:
            raise self.raises


async def test_hook_runs_for_a_turn_that_ran() -> None:
    hook = _Hook()
    _locks.set_turn_end_hook(hook)
    async with track_turn("s") as turn:
        turn.ran = True
    assert hook.calls == ["s"]


async def test_hook_runs_when_the_body_raises() -> None:
    hook = _Hook()
    _locks.set_turn_end_hook(hook)
    with pytest.raises(RuntimeError):
        async with track_turn("s") as turn:
            turn.ran = True
            raise RuntimeError("x")
    assert hook.calls == ["s"]


async def test_hook_skipped_when_the_turn_is_cancelled() -> None:
    hook = _Hook()
    _locks.set_turn_end_hook(hook)
    inside = asyncio.Event()

    async def body() -> None:
        async with track_turn("s") as turn:
            turn.ran = True
            inside.set()
            await asyncio.Event().wait()

    task = asyncio.create_task(body())
    await inside.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert hook.calls == []


async def test_hook_skipped_when_ran_is_false_record_is_false_or_keyword_off() -> None:
    hook = _Hook()
    _locks.set_turn_end_hook(hook)
    async with track_turn("s"):
        pass
    async with track_turn("s") as turn:
        turn.ran = True
        turn.record = False
    async with track_turn("s", record_reply=False) as turn:
        turn.ran = True
    assert hook.calls == []


async def test_a_failing_hook_is_logged_and_the_end_notify_still_runs() -> None:
    calls: list[int] = []
    _session_changes.add_listener(lambda: calls.append(1))
    _locks.set_turn_end_hook(_Hook(raises=RuntimeError("db gone")))
    async with track_turn("s") as turn:
        turn.ran = True
    assert len(calls) == 2
    assert not is_session_processing("s")


async def test_a_cancel_during_the_hook_propagates_and_the_end_notify_runs() -> None:
    calls: list[int] = []
    _session_changes.add_listener(lambda: calls.append(1))
    hook = _Hook(wait=asyncio.Event())
    _locks.set_turn_end_hook(hook)

    async def body() -> None:
        async with track_turn("s") as turn:
            turn.ran = True

    task = asyncio.create_task(body())
    await hook.entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert len(calls) == 2


# ── the release hook (M41 F3 DD4) ────────────────────────────────────────


async def test_release_hook_runs_after_the_end_notify_with_the_lock_free() -> None:
    order: list[str] = []
    _session_changes.add_listener(lambda: order.append("notify"))
    _locks.set_turn_end_hook(None)
    _locks.set_turn_release_hook(
        lambda sid: order.append(f"release:{sid}:{session_locks[sid].locked()}")
    )
    async with track_turn("s") as turn:
        turn.ran = True
    assert order == ["notify", "notify", "release:s:False"]


async def test_release_hook_is_not_called_for_a_cancel_before_the_lock() -> None:
    calls: list[str] = []
    _locks.set_turn_release_hook(calls.append)
    await session_locks["s"].acquire()
    task = asyncio.create_task(_enter_and_leave("s"))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    session_locks["s"].release()
    assert calls == []


async def _enter_and_leave(sid: str) -> None:
    async with track_turn(sid):
        pass


async def test_a_raising_release_hook_is_swallowed() -> None:
    def boom(_sid: str) -> None:
        raise RuntimeError("hook down")

    _locks.set_turn_release_hook(boom)
    async with track_turn("s") as turn:
        turn.ran = True
    assert not is_session_processing("s")


async def test_release_hook_runs_when_the_body_raises_and_for_hold_session_lock() -> None:
    calls: list[tuple[str, bool]] = []
    _locks.set_turn_release_hook(lambda sid: calls.append((sid, session_locks[sid].locked())))
    with pytest.raises(RuntimeError):
        async with track_turn("s"):
            raise RuntimeError("x")
    async with _locks.hold_session_lock("h"):
        assert calls == [("s", False)]
    assert calls == [("s", False), ("h", False)]


def test_is_session_busy_never_creates_a_lock() -> None:
    assert is_session_busy("zzz") is False
    assert "zzz" not in session_locks
