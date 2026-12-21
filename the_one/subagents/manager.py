"""The sub-agent manager: runs sub-agents as tasks under a per-chat limit, records their
endings and stops them safely under any cancel (M41 DD6, DD12, DD13).

One process-wide instance behind ``get_manager()``; nothing loop-bound exists at import. This
module imports nothing from ``the_one.interfaces``, so the eval harness can run it.

**Never call a manager function inside a ``write_transaction`` block.** The write lock is not
re-entrant, and the finish and stop paths write.

The live run (``driver.LiveRun``) is the manager's record of one run: its built agent, its
driver task (none while queued), its stop state, and an ended future. The manager forgets a
run when it ends.

**One finish path** (``finish_task``). Ending a run is one idempotent routine, reached from the
driver's own exit, from a done-callback on its task (a task cancelled before its first step
never ran its body) and from a stopper's backstop: write the ending (only while the row is
still ``waiting`` or ``running``), then release the slot, forget the run and resolve its ended
future (synchronous, always both), then close the built agent, bounded by a short timeout. It
runs as its own task held here, and the driver awaits it through ``asyncio.shield``: a second
cancel of the driver cannot interrupt it, and a stuck close cannot delay the record or the slot.

**One stop path** (``_stop``, behind ``end_turn``, ``stop_run``, ``stop_chat``, ``stop_agent``).
Before its first ``await``: for each named live run, set the stop state if none is set (the
first stopper wins), take it out of the queue if it is queued, and cancel its task. Then, in an
inner task held here and awaited through ``asyncio.shield``: wait at most ``stop_wait_seconds``
on the runs' ended futures (``asyncio.wait`` cancels nothing), then run the finish path for any
run still live. A cancel of the caller abandons only the shield. Waiters and stoppers wait on
ended futures, never on driver tasks.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Callable, Coroutine, Sequence
from typing import Any

from the_one.agent.core import Agent
from the_one.db import _subagent_runs as store
from the_one.db._session_changes import notify_sessions_changed
from the_one.subagents import results
from the_one.subagents.driver import LiveRun, drive, summarize
from the_one.subagents.notify import notify_changed

logger = logging.getLogger(__name__)

DEFAULT_LIMIT = 5
MAX_TURN_RUNS = 20  # a turn starts at most this many (tools.MAX_STARTS_PER_TURN)
SWEPT_REASON = "The app stopped while this sub-agent was running."
DRAIN_REASON = "The app closed while this sub-agent was running."
STOP_STATES = (store.STOPPED_BY_AGENT, store.STOPPED_BY_OPERATOR, store.STOPPED_WITH_TURN)
WAKE_STATES = results.WAKE_STATES  # defined beside ``wake_rows``, which the eval harness shares


class SubagentManager:
    def __init__(self) -> None:
        self._runs: dict[str, LiveRun] = {}
        self._running: dict[str, int] = {}  # chat id -> runs holding a slot
        self._queues: dict[str, deque[LiveRun]] = {}  # chat id -> waiting runs, start order
        self._limits: dict[str, int] = {}  # chat id -> the last limit read
        # chat id -> (the turn object, the run ids it started): the chat's latest turn, kept
        # after its runs are released so the dock can show their endings (see ``turn_runs``).
        self._turn_runs: dict[str, tuple[object, list[str]]] = {}
        self._aux: set[asyncio.Task] = set()  # finish, stop and pump tasks, held strongly
        self._agents_off: set[str] = set()  # agents whose switch is off (see ``leave_running``)
        # Called with (chat id, run id, agent name) after a returning ending is written.
        self._wake_hook: Callable[[str, str, str], None] | None = None
        # Parameters a test can shorten.
        self.stop_wait_seconds: float = 5.0
        self.close_timeout_seconds: float = 5.0

    # ── the caller's side ────────────────────────────────────────────────

    def submit(
        self,
        row: dict[str, Any],
        agent: Agent,
        task: str,
        agent_name: str,
        limit: int,
        *,
        turn_key: object | None = None,
    ) -> bool:
        """Register a created run row with its built agent. Synchronous: it either creates the
        driver task or queues the run, and returns whether the run started. ``limit`` is what
        the caller just read from the agent's row; a queued run's start re-reads it.
        ``turn_key`` (the turn's own object, ``None`` for no record) files the run in the
        chat's turn record: the same object appends, a different one replaces the record."""
        loop = asyncio.get_running_loop()
        run = LiveRun(
            id=row["id"],
            session_id=row["session_id"],
            agent_name=agent_name,
            agent=agent,
            task=task,
            ended=loop.create_future(),
            base=len(agent.messages),
        )
        chat = run.session_id
        self._runs[run.id] = run
        self._queues.setdefault(chat, deque()).append(run)
        self._limits[chat] = max(1, int(limit))
        if turn_key is not None:
            record = self._turn_runs.get(chat)
            if record is not None and record[0] is turn_key:
                if len(record[1]) < MAX_TURN_RUNS:
                    record[1].append(run.id)
            else:
                self._turn_runs[chat] = (turn_key, [run.id])
        self._start_ready(chat, self._limits[chat])
        logger.info("Sub-agent %s submitted (%s)", run.id, "started" if run.runner else "queued")
        notify_sessions_changed()  # the chat's live count changed
        return run.runner is not None

    # ── background runs ──────────────────────────────────────────────────

    def set_wake_hook(self, fn: Callable[[str, str, str], None] | None) -> None:
        """Register (or clear) the wake hook: ``fn(session_id, run_id, agent_name)``, called
        synchronously from the finish path for each returning ending (``WAKE_STATES``), after the
        run is out of the manager. A failure is logged and never reaches the finish path."""
        self._wake_hook = fn

    def set_agent_off(self, agent_name: str, off: bool) -> None:
        """Mark an agent's switch off (or on): ``leave_running`` stops, not keeps, its runs."""
        (self._agents_off.add if off else self._agents_off.discard)(agent_name)

    def is_agent_off(self, agent_name: str) -> bool:
        """Whether the agent's switch is marked off (a wake must not start for it)."""
        return agent_name in self._agents_off

    def leave_running(self, run_ids: Sequence[str]) -> None:
        """A turn ended and these runs are to carry on. Synchronous. Per live run: one already
        stopping or finishing is left alone; one whose agent is marked off, or still queued, is
        stopped as ``stopped_with_turn``; a started one becomes ``background``. Ids with no live
        run are ignored."""
        stop: list[LiveRun] = []
        changed: dict[str, None] = {}  # the chats whose runs this call changed, in order
        for run_id in dict.fromkeys(run_ids):
            run = self._runs.get(run_id)
            if run is None or run.stop_state is not None or run.finishing is not None:
                continue
            if run.agent_name in self._agents_off or run.runner is None:
                stop.append(run)
            else:
                run.background = True
            changed[run.session_id] = None
        if stop:
            self._begin(stop, [], store.STOPPED_WITH_TURN, self.stop_wait_seconds)
        for session_id in changed:
            notify_changed(session_id)  # the dock re-reads: the Background badge shows

    def background_ids(self, session_id: str) -> list[str]:
        """The live runs of a chat that were left running."""
        return [r.id for r in self._runs.values() if r.session_id == session_id and r.background]

    def background_agent(self, session_id: str) -> str | None:
        """The agent name of a chat's background runs, or ``None`` when it has none."""
        runs = [r for r in self._runs.values() if r.session_id == session_id and r.background]
        return runs[0].agent_name if runs else None

    def live_count(self, session_id: str) -> int:
        """The chat's live runs, queued or started."""
        return sum(1 for r in self._runs.values() if r.session_id == session_id)

    def stop_background_nowait(self, agent_name: str) -> asyncio.Task | None:
        """The switch turned off: stop the agent's background runs as ``stopped_by_operator``,
        without waiting. A running turn's own runs are left to that turn."""
        runs = [r for r in self._runs.values() if r.agent_name == agent_name and r.background]
        return self._stop_nowait(runs, [], store.STOPPED_BY_OPERATOR, self.stop_wait_seconds)

    def turn_runs(self, session_id: str) -> list[str]:
        """The run ids of the chat's latest turn that started one (a copy; empty after a
        restart). Kept until the chat's next turn starts a run or the record is cleared: by
        ``forget_turn_runs`` (the chat's delete, purge and reset), by ``stop_agent`` and by
        ``reset_for_test``. Not cleared by ``end_turn`` (the endings land after the turn's end
        and the dock shows them), by ``stop_chat`` (Stop all keeps the stopped runs listed) or
        by a run's release."""
        record = self._turn_runs.get(session_id)
        return list(record[1]) if record is not None else []

    def forget_turn_runs(self, session_id: str) -> None:
        """Clear a chat's turn record."""
        self._turn_runs.pop(session_id, None)

    def limit_for(self, session_id: str) -> int:
        """The limit the manager is using for a chat (the last one read, else the default)."""
        return self._limits.get(session_id, DEFAULT_LIMIT)

    def ended_future(self, run_id: str) -> asyncio.Future | None:
        """The future resolved (with ``None``) when the run has ended, its slot is free and it
        is forgotten; ``None`` when there is no live run (it has ended, or never existed)."""
        run = self._runs.get(run_id)
        return run.ended if run is not None else None

    def counts(self, session_id: str) -> tuple[int, int]:
        """``(running, queued)`` for a chat."""
        return self._running.get(session_id, 0), len(self._queues.get(session_id, ()))

    async def end_turn(self, run_ids: Sequence[str]) -> None:
        """Stop exactly these runs as ``stopped_with_turn``. An id with no live run has its row's
        ending written if the row is live; an id with no row is skipped. Returns at once for an
        empty list."""
        await self._await_tail(self.end_turn_nowait(run_ids))

    def end_turn_nowait(
        self, run_ids: Sequence[str], session_id: str | None = None
    ) -> asyncio.Task | None:
        """``end_turn`` without the wait (the web layer's entry point, DD13): synchronous, runs
        the stop's first part for each listed run and returns the manager-held tail task, or
        ``None`` when there was nothing to do (an empty list). ``session_id`` is the turn's
        chat: with it an orphan's row is looked up in that chat and its ending sends a frame."""
        ids = list(dict.fromkeys(run_ids))
        runs = [self._runs[i] for i in ids if i in self._runs]
        orphans = [(session_id, i) for i in ids if i not in self._runs]
        return self._stop_nowait(runs, orphans, store.STOPPED_WITH_TURN, self.stop_wait_seconds)

    async def stop_run(self, session_id: str, run_id: str, state: str) -> bool:
        """Stop one run of this chat with ``state``; True when it was live."""
        live = self._runs.get(run_id)
        if live is not None and live.session_id == session_id:
            await self._stop([live], [], state, self.stop_wait_seconds)
            return True
        await self._stop([], [(session_id, run_id)], state, self.stop_wait_seconds)
        return False

    async def stop_chat(self, session_id: str, state: str = store.STOPPED_WITH_TURN) -> int:
        """Stop every live run of a chat (call before deleting it); returns how many."""
        runs = [r for r in self._runs.values() if r.session_id == session_id]
        return await self._stop(runs, [], state, self.stop_wait_seconds)

    def stop_chat_nowait(self, session_id: str) -> asyncio.Task | None:
        """``stop_chat`` without the wait: the tail task, or ``None`` (and no task) when the
        chat has no live run."""
        runs = [r for r in self._runs.values() if r.session_id == session_id]
        return self._stop_nowait(runs, [], store.STOPPED_WITH_TURN, self.stop_wait_seconds)

    async def stop_agent(self, agent_name: str, state: str = store.STOPPED_WITH_TURN) -> int:
        """Stop every live run of every chat of an agent (Purge now); returns how many."""
        runs = [r for r in self._runs.values() if r.agent_name == agent_name]
        for chat in {r.session_id for r in runs}:
            self.forget_turn_runs(chat)
        return await self._stop(runs, [], state, self.stop_wait_seconds)

    def stop_agent_nowait(self, agent_name: str) -> asyncio.Task | None:
        """``stop_agent`` without the wait: the tail task, or ``None`` with no live run."""
        runs = [r for r in self._runs.values() if r.agent_name == agent_name]
        for chat in {r.session_id for r in runs}:
            self.forget_turn_runs(chat)
        return self._stop_nowait(runs, [], store.STOPPED_WITH_TURN, self.stop_wait_seconds)

    async def sweep_startup(self) -> int:
        """The startup sweep: every ``waiting`` or ``running`` row is ``interrupted``. Nothing
        resumes. Returns the count."""
        conn = await self._conn()
        count = await store.interrupt_live(conn, SWEPT_REASON)
        logger.info("Sub-agent startup sweep: %d interrupted", count)
        return count

    async def drain(self, wait_seconds: float = 3.0) -> None:
        """Shutdown: stop everything live with the stop path. Background runs end
        ``interrupted`` with ``DRAIN_REASON``, the others ``stopped_with_turn``. Returns when all
        have ended or after ``wait_seconds``, then waits for the touched runs' finish tasks (their
        client closes), at most ``close_timeout_seconds + 1``."""
        runs = list(self._runs.values())
        if not runs:
            return
        background = [r for r in runs if r.background]
        rest = [r for r in runs if not r.background]
        tails = [
            self._begin(background, [], store.INTERRUPTED, wait_seconds, DRAIN_REASON, True)[0],
            self._begin(rest, [], store.STOPPED_WITH_TURN, wait_seconds)[0],
        ]
        await asyncio.gather(*(self._await_tail(t) for t in tails))
        finishing = [
            r.finishing for r in runs if r.finishing is not None and not r.finishing.done()
        ]
        if finishing:
            await asyncio.wait(finishing, timeout=self.close_timeout_seconds + 1)

    def reset_for_test(self) -> list[asyncio.Task]:
        """Cancel and forget everything live; nothing more is written for a forgotten run.
        Returns the cancelled tasks so an async fixture can await them."""
        tasks: list[asyncio.Task] = []
        for run in self._runs.values():
            run.abandoned = True
            if run.runner is not None:
                tasks.append(run.runner)
        tasks.extend(self._aux)
        self._runs.clear()
        self._running.clear()
        self._queues.clear()
        self._limits.clear()
        self._turn_runs.clear()
        self._agents_off.clear()
        self._wake_hook = None
        self._aux.clear()
        for task in tasks:
            try:
                task.cancel()
            except RuntimeError:  # its loop is closed
                pass
        return tasks

    # ── starting ─────────────────────────────────────────────────────────

    def _start_ready(self, chat: str, limit: int) -> None:
        """Start queued runs of a chat, in order, while fewer than ``limit`` hold a slot."""
        queue = self._queues.get(chat)
        loop = asyncio.get_running_loop()
        while queue and self._running.get(chat, 0) < limit:
            run = queue.popleft()
            self._running[chat] = self._running.get(chat, 0) + 1
            run.holds_slot = True
            run.runner = loop.create_task(drive(run, self.finish_task))
            run.runner.add_done_callback(lambda t, r=run: self._on_runner_done(r, t))
        if queue is not None and not queue:
            self._queues.pop(chat, None)

    def _on_runner_done(self, run: LiveRun, task: asyncio.Task) -> None:
        if not task.cancelled():
            task.exception()  # retrieved: the driver logs its own errors
        if not run.abandoned:
            self.finish_task(run, None, None)  # a no-op unless the body never ran

    async def _pump(self, session_id: str, agent_name: str) -> None:
        """After a slot frees: re-read the agent's limit, then start what fits."""
        limit = self._limits.get(session_id, DEFAULT_LIMIT)
        try:
            settings = await store.agent_settings(await self._conn(), agent_name)
            if settings is not None:
                limit = settings[1]
        except Exception:  # noqa: BLE001 - keep the last known limit
            logger.warning("Could not read a sub-agent limit; keeping the last one")
        self._limits[session_id] = max(1, limit)
        self._start_ready(session_id, self._limits[session_id])

    # ── the one finish path ──────────────────────────────────────────────

    def finish_task(
        self, run: LiveRun, state: str | None, reason: str | None
    ) -> asyncio.Task | None:
        """The run's one finish task, created on the first call (later calls return it and
        change nothing). ``None`` for a run forgotten by ``reset_for_test``. The run's stop
        state, when set, decides the ending; otherwise ``state`` and ``reason`` do."""
        if run.abandoned:
            return None
        if run.finishing is None:
            run.finishing = self._spawn(self._finish(run, state, reason))
        return run.finishing

    async def _finish(self, run: LiveRun, state: str | None, reason: str | None) -> None:
        final = run.stop_state or state or store.STOPPED_WITH_TURN
        wrote = False
        try:
            report, tokens_in, tokens_out = summarize(run.agent.messages, run.base)
            wrote = await store.end_run(
                await self._conn(),
                run.id,
                state=final,
                reason=run.stop_reason if run.stop_state else reason,
                report=report,
                input_tokens=tokens_in,
                output_tokens=tokens_out,
            )
            logger.info("Sub-agent %s ended: %s (written: %s)", run.id, final, wrote)
        except Exception as exc:  # noqa: BLE001 - the slot and the future still go
            logger.warning("Could not write a sub-agent ending (%s)", type(exc).__name__)
        finally:
            self._release(run)
        # After the write and the release, before the close (which can take seconds): a held
        # send task, so a slow socket delays nothing here.
        notify_changed(run.session_id)
        if wrote and not run.abandoned and final in WAKE_STATES and self._wake_hook is not None:
            try:
                self._wake_hook(run.session_id, run.id, run.agent_name)
            except Exception as exc:  # noqa: BLE001 - a hook never reaches the finish path
                logger.warning("A sub-agent wake hook failed (%s)", type(exc).__name__)
        try:
            await asyncio.wait_for(run.agent.aclose(), timeout=self.close_timeout_seconds)
        except Exception as exc:  # noqa: BLE001 - includes the close timeout
            logger.warning("Could not close a sub-agent's client (%s)", type(exc).__name__)

    def _release(self, run: LiveRun) -> None:
        """Synchronous, always both: free the slot and resolve the ended future. Also forgets
        the run and schedules the queue's next start."""
        chat = run.session_id
        was_live = self._runs.get(run.id) is run
        if run.holds_slot:
            run.holds_slot = False
            left = self._running.get(chat, 1) - 1
            if left > 0:
                self._running[chat] = left
            else:
                self._running.pop(chat, None)
        if was_live:
            del self._runs[run.id]
            notify_sessions_changed()  # the chat's live count changed
        queue = self._queues.get(chat)
        if queue is not None and run in queue:
            queue.remove(run)
        if not run.ended.done():
            try:
                run.ended.set_result(None)
            except RuntimeError:  # its loop is closed
                pass
        if not run.abandoned and self._queues.get(chat):
            self._spawn(self._pump(chat, run.agent_name))

    # ── the one stop path ────────────────────────────────────────────────

    def _begin_stop(self, run: LiveRun, state: str, reason: str | None = None) -> bool:
        """Synchronous. The first stopper's state (and reason) stays; a queued run leaves the
        queue (so no slot release can start it); a started run's task is cancelled; a queued
        run has no task, so its finish is started here. A run that is already finishing keeps
        its own ending (done, a step limit, ...): the stop changes nothing for it. Returns
        whether this call gave the run its stop state (False when finishing or already
        stopping)."""
        if run.finishing is not None:
            return False
        gave = run.stop_state is None
        if gave:
            run.stop_state = state
            run.stop_reason = reason
        queue = self._queues.get(run.session_id)
        if queue is not None and run in queue:
            queue.remove(run)
            if not queue:
                self._queues.pop(run.session_id, None)
        if run.runner is not None:
            run.runner.cancel()
        else:
            self.finish_task(run, None, None)
        return gave

    async def _stop(
        self,
        runs: list[LiveRun],
        orphans: list[tuple[str | None, str]],
        state: str,
        wait: float,
    ) -> int:
        """Stop and wait; returns how many runs this call gave a stop state."""
        tail, count = self._begin(runs, orphans, state, wait)
        await self._await_tail(tail)
        return count

    def _stop_nowait(
        self,
        runs: list[LiveRun],
        orphans: list[tuple[str | None, str]],
        state: str,
        wait: float,
    ) -> asyncio.Task | None:
        """The stop's synchronous first part plus the held tail; ``None`` (no task) when there
        is no run and no row that could be live."""
        if not runs and not orphans:
            return None
        return self._begin(runs, orphans, state, wait)[0]

    def _begin(
        self,
        runs: list[LiveRun],
        orphans: list[tuple[str | None, str]],
        state: str,
        wait: float,
        reason: str | None = None,
        allow_interrupted: bool = False,
    ) -> tuple[asyncio.Task, int]:
        """The stop's synchronous first part: ``(the held tail, runs given a stop state)``.
        ``interrupted`` is accepted only through ``allow_interrupted`` (the drain's)."""
        if state not in STOP_STATES and not (allow_interrupted and state == store.INTERRUPTED):
            raise ValueError(f"Not a stop state: {state}")
        count = sum(self._begin_stop(run, state, reason) for run in runs)
        return self._spawn(self._stop_tail(runs, orphans, state, wait)), count

    @staticmethod
    async def _await_tail(tail: asyncio.Task | None) -> None:
        if tail is not None:
            await asyncio.shield(tail)

    async def _stop_tail(
        self,
        runs: list[LiveRun],
        orphans: list[tuple[str | None, str]],
        state: str,
        wait: float,
    ) -> None:
        pending = [r.ended for r in runs if not r.ended.done()]
        if pending:
            await asyncio.wait(pending, timeout=wait)
        for run in runs:
            if not run.ended.done():  # a task that did not unwind: write the stop ourselves
                finishing = self.finish_task(run, None, None)
                if finishing is not None:
                    await finishing
        if orphans:
            try:
                conn = await self._conn()
                for session_id, run_id in orphans:
                    if session_id is not None and await store.get(conn, session_id, run_id) is None:
                        continue
                    wrote = await store.end_run(conn, run_id, state=state)
                    if wrote and session_id is not None:
                        notify_changed(session_id)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Could not end a sub-agent row (%s)", type(exc).__name__)

    # ── plumbing ─────────────────────────────────────────────────────────

    def _spawn(self, coro: Coroutine[Any, Any, None]) -> asyncio.Task:
        task = asyncio.get_running_loop().create_task(coro)
        self._aux.add(task)
        task.add_done_callback(self._aux_done)
        return task

    def _aux_done(self, task: asyncio.Task) -> None:
        self._aux.discard(task)
        if not task.cancelled() and task.exception() is not None:
            logger.warning("A sub-agent manager task failed (%s)", type(task.exception()).__name__)

    @staticmethod
    async def _conn():
        from the_one.db.connection import get_connection

        return await get_connection()

    def live_ids(self, session_id: str | None = None) -> list[str]:
        """The ids of the live (queued or started) runs, of one chat or of all."""
        return [r.id for r in self._runs.values() if session_id in (None, r.session_id)]


_manager: SubagentManager | None = None


def get_manager() -> SubagentManager:
    """The process-wide manager, created on first use."""
    global _manager
    if _manager is None:
        _manager = SubagentManager()
    return _manager


def reset_for_test() -> list[asyncio.Task]:
    """Cancel and forget everything live (tests only); a no-op before first use."""
    return _manager.reset_for_test() if _manager is not None else []
