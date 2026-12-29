"""The web turn's hold and the wake scheduler (M41 F3 DD1, DD4, DD5, DD6, DD8).

A web turn the app runs under the chat lock is one *hold*. ``_locked_message_processing`` creates
a :class:`Hold`, sets :data:`current_hold` for the body and, at the end, hands the hold to
``_subagents_wiring.end_hold``, which leaves its sub-agents running or stops them. The hold
travels in a ContextVar and not in ``turn_info`` (the REST path, the sign-in resume and connector
turns never set one, so they keep stopping a turn's sub-agents).

The :class:`WakeScheduler` is the server's side of "the agent wakes when its sub-agents return":
the manager's wake hook reports a return, a settle window collects returns that come close
together, and when the chat is idle the scheduler starts one self-started turn (``subagent``
source) that names them. While background runs live it also starts a check-in turn every
interval. A hold whose last call ends with returns waiting *continues* (``run_hold``). Twenty
self-started holds in a row, with no operator hold between, stop the wakes (DD8).

This module imports neither ``app`` nor ``api``; ``app.py`` hands it the few objects it needs
through :func:`install`.
"""

from __future__ import annotations

import asyncio
import contextvars
import itertools
import logging
from collections.abc import Awaitable, Callable, Container, Coroutine
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from the_one.agent._context import current_turn
from the_one.db import _subagent_runs as store
from the_one.db import codec
from the_one.sessions._locks import set_turn_release_hook
from the_one.subagents import results
from the_one.subagents.manager import get_manager
from the_one.subagents.notify import notify_changed

logger = logging.getLogger(__name__)

# The sources whose hold may leave its sub-agents running: the operator's own message and a
# self-started turn. A routine or proposal hold never does.
LEAVES_RUNNING_SOURCES = ("web", "subagent")

WAKE_SETTLE_SECONDS = 2.0  # returns this close together make one wake
MAX_CONTINUATIONS = 5  # extra calls one hold may run for returns that came during it
MAX_SELF_STARTED = 20  # self-started holds in a row before the wakes stop (DD8)
CLOSE_WAIT_SECONDS = 1.0


@dataclass
class Hold:
    """One lock hold: the chat, the source, the sub-agent runs its calls started and how it
    ended. ``last_clean`` is the last call's own flag (set at the end of its ``try`` body),
    ``failed`` is set by a cancel or an exception anywhere in the hold, ``closed`` once its
    end ran (a task created inside the hold, which inherits the ContextVar, then sees it closed).
    ``continuations`` counts the extra calls the hold ran; ``next`` is the run ids the last call
    took for a continuation (cleared at the start of every call)."""

    session_id: str
    source: str
    run_ids: list[str] = field(default_factory=list)
    last_clean: bool = False
    failed: bool = False
    closed: bool = False
    continuations: int = 0
    next: list[str] = field(default_factory=list)

    def leaves_running(self) -> bool:
        """DD1: the body finished without a cancel or an exception, its last call was clean and
        its source is the operator's or a wake's."""
        return not self.failed and self.last_clean and self.source in LEAVES_RUNNING_SOURCES

    def begin_call(self) -> None:
        """A call starts: it is not clean until its own end says so, and no list is carried."""
        self.last_clean = False
        self.next = []


current_hold: ContextVar[Hold | None] = ContextVar("current_hold", default=None)
"""The hold the current task runs inside; ``None`` outside one."""


def live_hold(session_id: str) -> Hold | None:
    """The current hold, only when it is set, not closed and for this chat."""
    hold = current_hold.get()
    if hold is None or hold.closed or hold.session_id != session_id:
        return None
    return hold


def cleared_context() -> contextvars.Context:
    """A copy of the current context with no hold and no turn: a task made from the manager's
    finish task or a done-callback would otherwise inherit the finishing turn's variables."""
    ctx = contextvars.copy_context()
    ctx.run(current_hold.set, None)
    ctx.run(current_turn.set, None)
    return ctx


async def _read_rows(session_id: str, run_ids: list[str]) -> list[dict[str, Any]]:
    from the_one.db.connection import get_connection  # at call time: the seam tests patch

    return await store.get_many(await get_connection(), session_id, run_ids)


def _mark(kind: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The wake mark, read back through the codec so the live event and the stored message agree."""
    shown = rows[: results.WAKE_LINE_CAP]
    mark = {
        "kind": kind,
        "handles": [results.handle_of(r) for r in shown],
        "names": [results.clip_name(r["name"]) for r in shown],
    }
    return codec.read_subagent_wake(mark) or {"kind": kind, "handles": [], "names": []}


@dataclass
class _Chat:
    """What the scheduler remembers about one chat. Created only by ``on_return`` and by a hold
    end that left runs in the background; a chat with neither has no entry."""

    agent_name: str
    generation: int
    returned: list[str] = field(default_factory=list)
    announced: set[str] = field(default_factory=set)
    settle: asyncio.Task | None = None
    recheck: asyncio.Task | None = None
    timer: asyncio.Task | None = None
    self_started: int = 0

    def pending(self) -> list[str]:
        return [i for i in self.returned if i not in self.announced]


class WakeScheduler:
    """Collects returns, starts wake and check-in turns. Every callable it needs comes in at
    construction (``app.py`` builds them), so it is tested alone with fakes."""

    def __init__(
        self,
        *,
        is_session_busy: Callable[[str], bool],
        sessions: dict[str, Any],
        resuming: Container[str],
        get_or_restore: Callable[[str], Awaitable[Any]],
        spawn: Callable[[Any, dict[str, Any]], Any],
        read_rows: Callable[[str, list[str]], Awaitable[list[dict[str, Any]]]] = _read_rows,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        interval: Callable[[], float] = results.checkin_seconds,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._is_session_busy = is_session_busy
        self._sessions = sessions
        self._resuming = resuming
        self._get_or_restore = get_or_restore
        self._spawn = spawn
        self._read_rows = read_rows
        self._sleep = sleep
        self.interval = interval
        self._now = now
        self.settle_seconds = WAKE_SETTLE_SECONDS
        self.closed = False
        self._chats: dict[str, _Chat] = {}
        self._tasks: set[asyncio.Task] = set()
        self._generations = itertools.count(1)

    # ── the predicate: one source of truth ──────────────────────────────

    def is_paused_cached(self, session_id: str) -> bool:
        """The cached chat's agent is paused for a sign-in (read, never restored)."""
        session = self._sessions.get(session_id)
        agent = getattr(session, "agent", None)
        return agent is not None and getattr(agent, "_deferred_tool_calls", None) is not None

    def is_busy(self, session_id: str) -> bool:
        return (
            self._is_session_busy(session_id)
            or self.is_paused_cached(session_id)
            or session_id in self._resuming
        )

    # ── state ────────────────────────────────────────────────────────────

    def _task(self, coro: Coroutine[Any, Any, None]) -> asyncio.Task:
        """A scheduler task, in a context with no hold and no turn (see ``cleared_context``)."""
        task = asyncio.create_task(coro, context=cleared_context())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    def _chat(self, session_id: str, agent_name: str | None) -> _Chat:
        chat = self._chats.get(session_id)
        if chat is None:
            chat = self._chats[session_id] = _Chat(agent_name or "", next(self._generations))
        elif agent_name:
            chat.agent_name = agent_name
        return chat

    @staticmethod
    def _cancel(chat: _Chat) -> None:
        me = asyncio.current_task()
        for task in (chat.settle, chat.recheck, chat.timer):
            if task is not None and task is not me:
                task.cancel()

    def _discard(self, session_id: str, chat: _Chat) -> None:
        if self._chats.get(session_id) is chat:
            del self._chats[session_id]
        chat.generation = -1  # a try_wake holding this object sees the change
        self._cancel(chat)

    def get_state(self, session_id: str) -> _Chat | None:
        return self._chats.get(session_id)

    # ── the three triggers ───────────────────────────────────────────────

    def on_return(self, session_id: str, run_id: str, agent_name: str) -> None:
        """The manager's wake hook: a returning run. Synchronous."""
        if self.closed:
            return
        chat = self._chat(session_id, agent_name)
        if run_id not in chat.announced and run_id not in chat.returned:
            chat.returned.append(run_id)
        if chat.settle is None or chat.settle.done():
            chat.settle = self._task(self._settle(session_id))

    async def _settle(self, session_id: str) -> None:
        await self._sleep(self.settle_seconds)
        chat = self._chats.get(session_id)
        if chat is None:
            return
        chat.settle = None
        await self.try_wake(session_id, "returned")

    def turn_ended(self, session_id: str) -> None:
        """The release hook: a turn of any kind released the chat's lock (or a resume ended).
        Synchronous; returns at once for a chat with no state."""
        if self.closed:
            return
        chat = self._chats.get(session_id)
        if chat is None:
            return
        if chat.recheck is None or chat.recheck.done():
            chat.recheck = self._task(self._recheck(session_id))

    async def _recheck(self, session_id: str) -> None:
        await self._sleep(self.settle_seconds)
        chat = self._chats.get(session_id)
        if chat is None:
            return
        chat.recheck = None
        if get_manager().background_ids(session_id):
            self.arm_checkin(session_id)
        elif chat.timer is not None:
            chat.timer.cancel()
            chat.timer = None
        if chat.pending():
            await self.try_wake(session_id, "returned")
        if not chat.pending() and not get_manager().background_ids(session_id):
            self._discard(session_id, chat)

    def arm_checkin(self, session_id: str, agent_name: str | None = None) -> None:
        """Start (or restart) the chat's check-in timer."""
        if self.closed:
            return
        chat = self._chat(session_id, agent_name)
        if chat.timer is not None and chat.timer is not asyncio.current_task():
            chat.timer.cancel()
        chat.timer = self._task(self._timer(session_id))

    def hold_left_running(self, session_id: str) -> None:
        """A hold left runs in the background: arm the check-in if the chat has any."""
        name = get_manager().background_agent(session_id)
        if name is not None:
            self.arm_checkin(session_id, name)

    async def _timer(self, session_id: str) -> None:
        await self._sleep(self.interval())
        chat = self._chats.get(session_id)
        if chat is None or chat.timer is not asyncio.current_task():
            return
        chat.timer = None
        if get_manager().background_ids(session_id):
            await self.try_wake(session_id, "checkin")

    # ── starting a turn ──────────────────────────────────────────────────

    def _may_start(self, chat: _Chat, session_id: str) -> bool:
        return (
            not self.closed
            and not self.is_busy(session_id)
            and chat.self_started < MAX_SELF_STARTED
            and not get_manager().is_agent_off(chat.agent_name)
        )

    async def try_wake(self, session_id: str, kind: str) -> None:
        """Start one self-started turn for the chat if every condition holds; otherwise leave
        the ids where they are. A failure is logged and starts nothing."""
        try:
            await self._try_wake(session_id, kind)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - a wake never takes the loop down
            logger.warning("A sub-agent wake failed (%s): chat=%s", type(exc).__name__, session_id)

    async def _try_wake(self, session_id: str, kind: str) -> None:
        chat = self._chats.get(session_id)
        if chat is None or not self._may_start(chat, session_id):
            return
        if kind == "returned":
            if not await self._any_undelivered(session_id, chat):
                return
        elif not get_manager().background_ids(session_id):
            return
        if self.is_paused_cached(session_id):
            return  # a paused chat is never restored: that would rebuild its agent
        generation = chat.generation
        restored = await self._get_or_restore(session_id)
        session = getattr(restored, "session", None)
        if session is None:
            logger.info("A sub-agent wake found its chat gone or degraded: chat=%s", session_id)
            self._discard(session_id, chat)
            return
        # Everything below is synchronous up to the spawn (the ``_schedule_resume`` pattern).
        if self._chats.get(session_id) is not chat or chat.generation != generation:
            return
        if not self._may_start(chat, session_id) or self.is_paused_cached(session_id):
            return
        if kind == "returned" and not chat.pending():
            return
        if kind == "checkin" and not get_manager().background_ids(session_id):
            return
        self._spawn(session, {"subagent_wake": {"kind": kind}})

    async def _any_undelivered(self, session_id: str, chat: _Chat) -> bool:
        """Drop the returned ids whose report was already collected; whether any is left."""
        ids = chat.pending()
        if not ids:
            return False
        rows = await self._read_rows(session_id, ids)
        open_ids = {r["id"] for r in rows if r["delivered_at"] is None}
        chat.returned = [i for i in chat.returned if i not in ids or i in open_ids]
        return bool(chat.pending())

    # ── the turn's message ───────────────────────────────────────────────

    async def take_pending(self, session_id: str) -> list[str]:
        """The only way ids leave ``returned`` to be named: ``returned - announced``, kept only
        when the report is still undelivered; the kept ids become ``announced``. A store failure
        returns ``[]`` and moves nothing."""
        chat = self._chats.get(session_id)
        if chat is None:
            return []
        ids = chat.pending()
        if not ids:
            return []
        try:
            rows = await self._read_rows(session_id, ids)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not read returned sub-agents (%s)", type(exc).__name__)
            return []
        if self._chats.get(session_id) is not chat:
            return []
        open_ids = {r["id"] for r in rows if r["delivered_at"] is None}
        keep = [i for i in ids if i in open_ids]
        chat.returned = [i for i in chat.returned if i not in ids]
        chat.announced.update(keep)
        return keep

    async def text_for(self, session_id: str, run_ids: list[str]) -> tuple[str, dict] | None:
        """The ``returned`` message and mark for these runs; ``None`` when no row is left."""
        rows = results.wake_rows(await self._read_rows(session_id, run_ids))
        if not rows:
            return None
        return results.wake_text(rows), _mark("returned", rows)

    async def build_wake(self, session_id: str, kind: str) -> tuple[str, dict] | None:
        """The message and mark of a self-started turn, built inside the lock; ``None`` for an
        empty wake (every report already collected, or nothing running). A non-empty wake counts
        toward the cap."""
        pending = await self.take_pending(session_id)
        if kind == "returned":
            built = await self.text_for(session_id, pending) if pending else None
        else:
            running = await self._read_rows(session_id, get_manager().background_ids(session_id))
            returned = await self._read_rows(session_id, pending) if pending else []
            built = None
            if running or returned:
                built = (
                    results.checkin_text(running, returned, self._now()),
                    _mark("checkin", [*running, *returned]),
                )
        chat = self._chats.get(session_id)
        if built is not None and chat is not None:
            chat.self_started += 1
            if chat.self_started == MAX_SELF_STARTED:
                notify_changed(session_id)  # the dock's cap line may show now
        return built

    # ── the cap and the operator ─────────────────────────────────────────

    def operator_hold_started(self, session_id: str) -> None:
        """An operator hold started: the count of self-started holds in a row resets. Creates no
        state for a chat that has none."""
        chat = self._chats.get(session_id)
        if chat is not None:
            was_at_cap = chat.self_started >= MAX_SELF_STARTED
            chat.self_started = 0
            if was_at_cap:
                notify_changed(session_id)  # the dock's cap line goes

    def wakes_paused(self, session_id: str) -> bool:
        """The cap was reached and something still waits on the operator: a background run or a
        return not yet handed over. So the dock's cap line shows exactly while it matters."""
        chat = self._chats.get(session_id)
        if chat is None or chat.self_started < MAX_SELF_STARTED:
            return False
        return bool(get_manager().background_ids(session_id) or chat.pending())

    # ── ends and drops ───────────────────────────────────────────────────

    def forget(self, session_id: str, run_ids: list[str]) -> None:
        """A hold that stops its runs: they wake nothing."""
        chat = self._chats.get(session_id)
        if chat is not None:
            chat.returned = [i for i in chat.returned if i not in run_ids]

    def drop_chat(self, session_id: str) -> None:
        chat = self._chats.get(session_id)
        if chat is not None:
            self._discard(session_id, chat)

    def drop_agent(self, agent_name: str) -> None:
        for session_id, chat in list(self._chats.items()):
            if chat.agent_name == agent_name:
                self._discard(session_id, chat)

    async def close(self) -> None:
        """Shutdown: stop first, then cancel and wait (bounded) for every task."""
        self.closed = True
        me = asyncio.current_task()
        tasks = [t for t in self._tasks if t is not me]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=CLOSE_WAIT_SECONDS)
        self._chats.clear()


_scheduler: WakeScheduler | None = None


def get_scheduler() -> WakeScheduler | None:
    return _scheduler


def install(
    *,
    is_session_busy: Callable[[str], bool],
    sessions: dict[str, Any],
    resuming: Container[str],
    get_or_restore: Callable[[str], Awaitable[Any]],
    spawn: Callable[[Any, dict[str, Any]], Any],
) -> WakeScheduler:
    """Build the scheduler from ``app.py``'s objects and register its two hooks."""
    global _scheduler
    scheduler = WakeScheduler(
        is_session_busy=is_session_busy,
        sessions=sessions,
        resuming=resuming,
        get_or_restore=get_or_restore,
        spawn=spawn,
    )
    _scheduler = scheduler
    get_manager().set_wake_hook(scheduler.on_return)
    set_turn_release_hook(scheduler.turn_ended)
    return scheduler


async def uninstall() -> None:
    """Shutdown, the first step: close the scheduler, then clear both hooks and the registration.
    Never raises."""
    global _scheduler
    scheduler = _scheduler
    if scheduler is not None:
        try:
            await scheduler.close()
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "The sub-agent wake scheduler did not close cleanly (%s)", type(exc).__name__
            )
    get_manager().set_wake_hook(None)
    set_turn_release_hook(None)
    _scheduler = None


def wake_recheck(session_id: str) -> None:
    """A turn task (a sign-in resume is one) ended: the scheduler looks at the chat again. A
    no-op with no scheduler; ``app._register_turn_task``'s done-callback calls it."""
    scheduler = _scheduler
    if scheduler is not None:
        scheduler.turn_ended(session_id)


def reset_for_test() -> None:
    """Forget the registration (and cancel what the scheduler left) between tests."""
    global _scheduler
    scheduler, _scheduler = _scheduler, None
    if scheduler is not None:
        scheduler.closed = True
        for task in list(scheduler._tasks):
            try:
                task.cancel()
            except RuntimeError:  # the loop is already closed
                pass


# ── the hold's calls (DD5) ────────────────────────────────────────────────


def wake_kind(turn_info: dict[str, Any] | None) -> str | None:
    """The kind a self-started turn was spawned with, or ``None``."""
    mark = (turn_info or {}).get("subagent_wake")
    kind = mark.get("kind") if isinstance(mark, dict) else None
    return kind if kind in ("returned", "checkin") else None


async def pending_for(hold: Hold, clean: bool) -> list[str]:
    """DD5: the run ids a clean call takes for a continuation (``[]`` when it may not continue).
    Swallows its own failures; a cancel goes to the caller's handler."""
    scheduler = _scheduler
    if (
        scheduler is None
        or not clean
        or hold.source not in LEAVES_RUNNING_SOURCES
        or hold.continuations >= MAX_CONTINUATIONS
    ):
        return []
    try:
        return await scheduler.take_pending(hold.session_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not take returned sub-agents (%s)", type(exc).__name__)
        return []


def done_frame(hold: Hold | None) -> dict[str, Any]:
    """The ``done`` frame: ``continues`` when the hold will run another call."""
    if hold is not None and hold.next:
        return {"type": "done", "continues": True}
    return {"type": "done"}


def between_step(
    running_tasks: set[asyncio.Task], cancel_tokens: dict[str, dict[str, bool]], session_id: str
) -> Callable[[], None]:
    """The step run synchronously between two calls of a hold: the task is no longer "running
    inside a call" (so a Stop now is answered with one ``cancelled`` by the spawn wrapper)."""

    def between() -> None:
        running_tasks.discard(asyncio.current_task())  # type: ignore[arg-type]
        token = cancel_tokens.get(session_id)
        if token is not None:
            token["running"] = False

    return between


async def run_hold(
    hold: Hold,
    turn: Any,
    turn_info: dict[str, Any] | None,
    running_tasks: set[asyncio.Task],
    cancel_tokens: dict[str, dict[str, bool]],
    first_call: Callable[[], Awaitable[Any]],
    next_call: Callable[[str, dict[str, Any]], Awaitable[Any]],
    send_done: Callable[[], Awaitable[Any]] | None = None,
) -> None:
    """Drive one hold: the first call, then a continuation for the returns that came during it.

    A ``subagent`` hold with a wake kind builds its message first (inside the lock); an empty
    wake ends the hold with nothing recorded. The between-calls step (``between_step`` over
    ``app.py``'s ``_running_tasks`` and ``_cancel_tokens``) runs synchronously after each call,
    before any await.

    A ``done`` with ``continues`` is always followed by a terminal frame (M41 F3 L4): when the
    announced continuation does not run (its rows are gone, or its build failed) ``send_done``
    sends one plain ``done`` so the browser frees its composer."""
    scheduler = _scheduler
    sid = hold.session_id
    between = between_step(running_tasks, cancel_tokens, sid)
    if hold.source == "web" and scheduler is not None:
        scheduler.operator_hold_started(sid)
    kind = wake_kind(turn_info) if hold.source == "subagent" else None
    if kind is None:
        await first_call()
    else:
        built = await scheduler.build_wake(sid, kind) if scheduler is not None else None
        if built is None:
            turn.record = False
            return
        await next_call(*built)
    between()
    while hold.last_clean and hold.next and hold.continuations < MAX_CONTINUATIONS:
        assert scheduler is not None  # hold.next is only ever set from a scheduler's take
        try:
            built = await scheduler.text_for(sid, hold.next)
        except Exception as exc:  # noqa: BLE001 - the announced call is dropped, not the turn
            logger.warning("Could not build a continuation (%s): chat=%s", type(exc).__name__, sid)
            built = None
        if built is None:
            break
        hold.continuations += 1
        await next_call(*built)
        between()
    if hold.next and send_done is not None:
        await send_done()  # the last ``done`` said ``continues`` and no call followed
