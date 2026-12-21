"""M41 F3 L3 (DD4, DD6, DD8, DD11): the wake scheduler alone, with fakes for everything it is
handed (busy predicate, sessions, restore, spawn, store reads, the manager) and a short settle
window and check-in interval. Nothing here sleeps longer than a few settle windows."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest

from the_one.agent._context import TurnContext, current_turn
from the_one.interfaces.web import _subagents_wake as wake
from the_one.interfaces.web._subagents_wake import Hold, WakeScheduler, current_hold
from the_one.sessions import _locks
from the_one.subagents.manager import get_manager

SETTLE = 0.02
SID = "c1"


class FakeMgr:
    """The manager's part the scheduler reads."""

    def __init__(self) -> None:
        self.bg: dict[str, list[str]] = {}
        self.off: set[str] = set()
        self.hook: Any = None

    def background_ids(self, sid: str) -> list[str]:
        return list(self.bg.get(sid, []))

    def background_agent(self, sid: str) -> str | None:
        return "ag" if self.bg.get(sid) else None

    def is_agent_off(self, name: str) -> bool:
        return name in self.off

    def set_wake_hook(self, fn: Any) -> None:
        self.hook = fn


def make_row(rid: str, seq: int, name: str = "Scout", **over: Any) -> dict:
    base = {
        "id": rid,
        "seq": seq,
        "name": name,
        "state": "done",
        "reason": None,
        "model": "m",
        "delivered_at": None,
        "started_at": None,
        "step_count": 2,
    }
    return {**base, **over}


class Rig:
    def __init__(self, monkeypatch) -> None:
        self.mgr = FakeMgr()
        monkeypatch.setattr(wake, "get_manager", lambda: self.mgr)
        self.busy: set[str] = set()
        self.sessions: dict[str, Any] = {}
        self.resuming: set[str] = set()
        self.spawned: list[tuple[Any, dict]] = []
        self.restore_calls: list[str] = []
        self.restore_gate: asyncio.Event | None = None
        self.restore_to_none = False
        self.read_fails = False
        self.rows: dict[str, dict] = {}
        self.sched = WakeScheduler(
            is_session_busy=lambda sid: sid in self.busy,
            sessions=self.sessions,
            resuming=self.resuming,
            get_or_restore=self.restore,
            spawn=self.spawn,
            read_rows=self.read_rows,
            interval=lambda: 0.03,
            now=lambda: datetime(2026, 12, 20, tzinfo=timezone.utc),
        )
        self.sched.settle_seconds = SETTLE
        self.session = SimpleNamespace(id=SID, agent=SimpleNamespace(_deferred_tool_calls=None))

    async def restore(self, sid: str) -> Any:
        self.restore_calls.append(sid)
        if self.restore_gate is not None:
            await self.restore_gate.wait()
        if self.restore_to_none:
            return SimpleNamespace(session=None, status="agent_deleted")
        return SimpleNamespace(session=self.session, status="ok")

    def spawn(self, session: Any, info: dict) -> None:
        self.spawned.append((session, info))

    async def read_rows(self, sid: str, ids: list[str]) -> list[dict]:
        if self.read_fails:
            raise RuntimeError("store down")
        return [self.rows[i] for i in ids if i in self.rows]

    def add(self, rid: str, seq: int = 1, **over: Any) -> str:
        self.rows[rid] = make_row(rid, seq, **over)
        return rid

    def returns(self, rid: str, sid: str = SID, agent: str = "ag") -> None:
        self.sched.on_return(sid, rid, agent)


@pytest.fixture
def rig(monkeypatch) -> Rig:
    return Rig(monkeypatch)


async def until(cond, timeout: float = 3.0) -> None:
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        if cond():
            return
        await asyncio.sleep(0.005)
    raise AssertionError("condition not met in time")


async def settle(rig: Rig, windows: int = 4) -> None:
    await asyncio.sleep(rig.sched.settle_seconds * windows)


# ── registration ─────────────────────────────────────────────────────────


async def test_install_registers_both_hooks_and_uninstall_closes_first_then_clears_them() -> None:
    assert wake.get_scheduler() is None
    sched = wake.install(
        is_session_busy=lambda sid: False,
        sessions={},
        resuming=set(),
        get_or_restore=lambda sid: None,  # type: ignore[arg-type, return-value]
        spawn=lambda s, i: None,
    )
    assert wake.get_scheduler() is sched
    assert get_manager()._wake_hook == sched.on_return
    assert _locks._turn_release_hook == sched.turn_ended
    await wake.uninstall()
    assert sched.closed and wake.get_scheduler() is None
    assert get_manager()._wake_hook is None and _locks._turn_release_hook is None


async def test_only_a_return_creates_a_chat_state(rig: Rig) -> None:
    rig.sched.turn_ended("nobody")  # no state: returns at once, schedules nothing
    rig.sched.operator_hold_started("nobody")
    rig.sched.forget("nobody", ["x"])
    rig.sched.drop_chat("nobody")
    assert rig.sched.get_state("nobody") is None and not rig.sched._tasks
    assert rig.sched.wakes_paused("nobody") is False
    rig.returns(rig.add("sub_a"))
    assert rig.sched.get_state(SID) is not None


# ── the settle window, the predicate and the spawn ───────────────────────


async def test_two_returns_inside_the_window_start_one_turn(rig: Rig) -> None:
    rig.returns(rig.add("sub_a", 1))
    rig.returns(rig.add("sub_b", 2))
    rig.returns("sub_a")  # a repeat adds nothing
    await until(lambda: rig.spawned)
    await settle(rig)
    assert len(rig.spawned) == 1
    assert rig.spawned[0] == (rig.session, {"subagent_wake": {"kind": "returned"}})
    assert rig.sched.get_state(SID).returned == ["sub_a", "sub_b"]  # named later, by take_pending


async def test_a_busy_chat_starts_nothing_and_the_turns_end_takes_the_ids(rig: Rig) -> None:
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a"))
    await settle(rig)
    assert rig.spawned == [] and rig.restore_calls == []
    rig.busy.discard(SID)
    rig.sched.turn_ended(SID)
    await until(lambda: rig.spawned)
    assert len(rig.spawned) == 1


async def test_a_pending_recheck_is_not_duplicated(rig: Rig) -> None:
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a"))
    rig.sched.turn_ended(SID)
    first = rig.sched.get_state(SID).recheck
    rig.sched.turn_ended(SID)
    assert rig.sched.get_state(SID).recheck is first


async def test_a_paused_chat_is_never_restored_and_resuming_counts_as_busy(rig: Rig) -> None:
    rig.sessions[SID] = rig.session
    rig.session.agent._deferred_tool_calls = [object()]
    assert rig.sched.is_paused_cached(SID) and rig.sched.is_busy(SID)
    rig.returns(rig.add("sub_a"))
    await settle(rig)
    assert rig.restore_calls == [] and rig.spawned == []
    rig.session.agent._deferred_tool_calls = None
    rig.resuming.add(SID)
    assert rig.sched.is_busy(SID)
    rig.sched.turn_ended(SID)
    await settle(rig)
    assert rig.spawned == []
    rig.resuming.discard(SID)
    rig.sched.turn_ended(SID)
    await until(lambda: rig.spawned)


async def test_a_chat_that_pauses_during_the_restore_starts_nothing(rig: Rig) -> None:
    rig.sessions[SID] = rig.session
    rig.restore_gate = asyncio.Event()
    rig.returns(rig.add("sub_a"))
    await until(lambda: rig.restore_calls)
    rig.session.agent._deferred_tool_calls = [object()]
    rig.restore_gate.set()
    await settle(rig)
    assert rig.spawned == []
    assert rig.sched.get_state(SID).pending() == ["sub_a"]  # the id stays


async def test_a_chat_that_goes_busy_during_the_restore_starts_nothing(rig: Rig) -> None:
    rig.restore_gate = asyncio.Event()
    rig.returns(rig.add("sub_a"))
    await until(lambda: rig.restore_calls)
    rig.busy.add(SID)
    rig.restore_gate.set()
    await settle(rig)
    assert rig.spawned == []


async def test_a_drop_during_the_restore_starts_nothing_the_generation_changed(rig: Rig) -> None:
    rig.restore_gate = asyncio.Event()
    rig.returns(rig.add("sub_a"))
    await until(lambda: rig.restore_calls)
    rig.sched.drop_chat(SID)
    rig.returns(rig.add("sub_b", 2))  # a new state, a new generation: the old try_wake is stale
    rig.restore_gate.set()
    await settle(rig)
    assert len(rig.spawned) <= 1
    first_state = rig.sched.get_state(SID)
    assert first_state is None or first_state.generation > 0


async def test_a_gone_or_degraded_chat_drops_its_state(rig: Rig) -> None:
    rig.restore_to_none = True
    rig.returns(rig.add("sub_a"))
    await until(lambda: rig.restore_calls)
    await settle(rig)
    assert rig.spawned == [] and rig.sched.get_state(SID) is None


async def test_a_switched_off_agent_gets_no_wake_even_without_a_drop(rig: Rig) -> None:
    rig.mgr.off.add("ag")
    rig.returns(rig.add("sub_a"))
    await settle(rig)
    assert rig.spawned == [] and rig.restore_calls == []


async def test_reports_already_collected_start_nothing_and_leave_the_ids(rig: Rig) -> None:
    rig.returns(rig.add("sub_a", delivered_at="2026-12-20T00:00:00+00:00"))
    await settle(rig)
    assert rig.spawned == [] and rig.restore_calls == []
    assert rig.sched.get_state(SID).returned == []


async def test_a_failure_in_try_wake_is_logged_and_leaves_the_ids(rig: Rig) -> None:
    rig.read_fails = True
    rig.returns(rig.add("sub_a"))
    await settle(rig)
    assert rig.spawned == []
    assert rig.sched.get_state(SID).returned == ["sub_a"]


async def test_the_spawn_runs_with_no_hold_and_no_turn_even_from_inside_one(rig: Rig) -> None:
    seen: list[tuple[Any, Any]] = []

    def spawn(session: Any, info: dict) -> None:
        seen.append((current_hold.get(), current_turn.get()))

    rig.sched._spawn = spawn
    hold_token = current_hold.set(Hold(SID, "web"))
    turn_token = current_turn.set(TurnContext(session_id=SID))
    try:
        rig.returns(rig.add("sub_a"))  # from inside a finishing turn's context
        await until(lambda: seen)
    finally:
        current_hold.reset(hold_token)
        current_turn.reset(turn_token)
    assert seen == [(None, None)]


async def test_a_spawned_turn_made_with_the_cleared_context_sees_neither(rig: Rig) -> None:
    probe: list[tuple[Any, Any]] = []

    async def first_statement() -> None:
        probe.append((current_hold.get(), current_turn.get()))

    tasks: list[asyncio.Task] = []

    def spawn(session: Any, info: dict) -> None:
        tasks.append(asyncio.create_task(first_statement(), context=wake.cleared_context()))

    rig.sched._spawn = spawn
    hold_token = current_hold.set(Hold(SID, "web"))
    try:
        await asyncio.create_task(asyncio.sleep(0))
        spawn(None, {})
    finally:
        current_hold.reset(hold_token)
    await asyncio.gather(*tasks)
    assert probe == [(None, None)]


# ── take_pending and forget ──────────────────────────────────────────────


async def test_take_pending_moves_ids_to_announced_once(rig: Rig) -> None:
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a", 1))
    rig.returns(rig.add("sub_b", 2, delivered_at="x"))
    assert await rig.sched.take_pending(SID) == ["sub_a"]  # b was collected: dropped
    state = rig.sched.get_state(SID)
    assert state.announced == {"sub_a"} and state.returned == []
    assert await rig.sched.take_pending(SID) == []
    rig.returns("sub_a")  # never re-named
    assert rig.sched.get_state(SID).returned == []
    assert await rig.sched.take_pending("other") == []


async def test_a_store_failure_in_take_pending_moves_nothing(rig: Rig) -> None:
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a"))
    rig.read_fails = True
    assert await rig.sched.take_pending(SID) == []
    assert rig.sched.get_state(SID).pending() == ["sub_a"]


async def test_forget_removes_ids_from_returned(rig: Rig) -> None:
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a", 1))
    rig.returns(rig.add("sub_b", 2))
    rig.sched.forget(SID, ["sub_a"])
    assert rig.sched.get_state(SID).returned == ["sub_b"]


# ── drops and close ──────────────────────────────────────────────────────


async def test_drop_chat_and_drop_agent_cancel_the_tasks_and_bump_the_generation(rig: Rig) -> None:
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a"))
    rig.sched.on_return("c2", "sub_z", "other")
    state = rig.sched.get_state(SID)
    task = state.settle
    rig.sched.drop_agent("ag")
    assert rig.sched.get_state(SID) is None and rig.sched.get_state("c2") is not None
    assert state.generation == -1
    await asyncio.sleep(0)
    assert task.cancelled()
    rig.sched.drop_chat("c2")
    assert rig.sched.get_state("c2") is None


async def test_a_task_that_drops_its_own_chat_is_not_cancelled_by_it(rig: Rig) -> None:
    rig.restore_to_none = True  # try_wake discards the chat from inside the settle task
    rig.returns(rig.add("sub_a"))
    task = rig.sched.get_state(SID).settle
    await task
    assert not task.cancelled() and rig.sched.get_state(SID) is None


async def test_a_task_still_registered_on_its_chat_survives_dropping_that_chat(rig: Rig) -> None:
    state = rig.sched._chat(SID, "ag")

    async def drops_itself() -> str:
        rig.sched.drop_chat(SID)
        await asyncio.sleep(0)  # a cancel aimed at this very task would land here
        return "done"

    state.timer = rig.sched._task(drops_itself())
    other = rig.sched._task(asyncio.sleep(30))
    state.recheck = other
    assert await state.timer == "done"
    await asyncio.sleep(0)
    assert other.cancelled() and rig.sched.get_state(SID) is None


async def test_close_marks_closed_first_cancels_everything_and_silences_the_entry_points(
    rig: Rig,
) -> None:
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a"))
    rig.sched.arm_checkin(SID)
    rig.mgr.bg[SID] = ["sub_a"]
    tasks = list(rig.sched._tasks)
    assert tasks
    await rig.sched.close()
    assert rig.sched.closed and all(t.done() for t in tasks)
    rig.returns("sub_new")
    rig.sched.turn_ended(SID)
    rig.sched.arm_checkin(SID)
    await rig.sched.try_wake(SID, "returned")
    assert not rig.sched._tasks and rig.spawned == []


async def test_close_is_bounded_when_a_task_ignores_the_cancel(rig: Rig, monkeypatch) -> None:
    monkeypatch.setattr(wake, "CLOSE_WAIT_SECONDS", 0.05)
    stubborn = asyncio.Event()

    async def ignore() -> None:
        while not stubborn.is_set():
            try:
                await asyncio.sleep(1)
            except asyncio.CancelledError:
                continue

    task = rig.sched._task(ignore())
    await asyncio.sleep(0)  # let it start: a cancel before its first step would just end it
    loop = asyncio.get_running_loop()
    start = loop.time()
    await rig.sched.close()
    assert loop.time() - start < 1.0
    stubborn.set()
    await task


# ── the re-check ─────────────────────────────────────────────────────────


async def test_the_recheck_rearms_the_timer_while_background_runs_live(rig: Rig) -> None:
    rig.mgr.bg[SID] = ["sub_r"]
    rig.returns(rig.add("sub_a"))
    rig.busy.add(SID)
    await settle(rig)
    rig.sched.turn_ended(SID)
    await until(lambda: rig.sched.get_state(SID).timer is not None)


async def test_the_recheck_cancels_the_timer_and_drops_an_empty_state(rig: Rig) -> None:
    rig.mgr.bg[SID] = ["sub_r"]
    rig.sched.arm_checkin(SID, "ag")
    timer = rig.sched.get_state(SID).timer
    rig.mgr.bg[SID] = []  # the last background run ended or was stopped
    rig.sched.turn_ended(SID)
    await until(lambda: rig.sched.get_state(SID) is None)
    await asyncio.sleep(0)
    assert timer.cancelled() or timer.done()


# ── the check-in ─────────────────────────────────────────────────────────


async def test_the_checkin_fires_each_interval_and_stops_with_the_last_background_run(
    rig: Rig,
) -> None:
    rig.mgr.bg[SID] = ["sub_r"]
    rig.sched.hold_left_running(SID)
    await until(lambda: len(rig.spawned) == 1)
    assert rig.spawned[0][1] == {"subagent_wake": {"kind": "checkin"}}
    rig.sched.hold_left_running(SID)  # the check-in turn's hold ends: armed again
    await until(lambda: len(rig.spawned) == 2)
    rig.mgr.bg[SID] = []
    rig.sched.hold_left_running(SID)  # nothing in the background: nothing armed
    rig.sched.arm_checkin(SID, "ag")
    await settle(rig, 6)
    assert len(rig.spawned) == 2


async def test_a_busy_chat_skips_the_checkin_and_the_recheck_rearms_it(rig: Rig) -> None:
    rig.mgr.bg[SID] = ["sub_r"]
    rig.busy.add(SID)
    rig.sched.hold_left_running(SID)
    await settle(rig, 4)
    assert rig.spawned == [] and rig.sched.get_state(SID).timer is None
    rig.busy.discard(SID)
    rig.sched.turn_ended(SID)
    await until(lambda: rig.spawned)


# ── the message, the count and the cap ───────────────────────────────────


async def test_build_wake_names_the_returned_runs_and_counts_one(rig: Rig) -> None:
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a", 1, name="Scout"))
    rig.returns(rig.add("sub_b", 2, name="Digger"))
    text, mark = await rig.sched.build_wake(SID, "returned")
    assert mark == {"kind": "returned", "handles": ["s1", "s2"], "names": ["Scout", "Digger"]}
    assert text.startswith(wake.results.WAKE_SENTENCE) and 's2 "Digger"' in text
    assert rig.sched.get_state(SID).self_started == 1
    assert await rig.sched.build_wake(SID, "returned") is None  # nothing left: empty
    assert rig.sched.get_state(SID).self_started == 1  # an empty wake does not count


async def test_a_wake_whose_reports_were_collected_meanwhile_is_empty(rig: Rig) -> None:
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a"))
    rig.rows["sub_a"]["delivered_at"] = "x"
    assert await rig.sched.build_wake(SID, "returned") is None
    assert rig.sched.get_state(SID).self_started == 0


async def test_build_wake_for_a_checkin_lists_running_and_returned(rig: Rig) -> None:
    rig.busy.add(SID)
    rig.mgr.bg[SID] = ["sub_r"]
    rig.add("sub_r", 3, name="Runner", state="running", model="mock-2")
    rig.returns(rig.add("sub_a", 1, name="Scout"))
    text, mark = await rig.sched.build_wake(SID, "checkin")
    assert mark["kind"] == "checkin" and mark["handles"] == ["s3", "s1"]
    assert 's3 "Runner" (model mock-2): waiting, 2 steps' in text
    assert "These have returned since:" in text and 's1 "Scout"' in text
    rig.mgr.bg[SID] = []
    rig.sched.get_state(SID).announced.add("sub_a")
    assert await rig.sched.build_wake(SID, "checkin") is None  # no background run, no returns


async def test_the_cap_stops_the_wakes_and_the_returns_stay(rig: Rig, monkeypatch) -> None:
    monkeypatch.setattr(wake, "MAX_SELF_STARTED", 2)
    rig.returns(rig.add("sub_a", 1))
    await until(lambda: len(rig.spawned) == 1)
    assert (await rig.sched.build_wake(SID, "returned"))[0]  # the 1st hold ran
    rig.returns(rig.add("sub_b", 2))
    await until(lambda: len(rig.spawned) == 2)
    assert await rig.sched.build_wake(SID, "returned")  # the 2nd (the last) hold ran
    assert rig.sched.wakes_paused(SID) is False  # at the cap, but nothing waits on the operator
    rig.returns(rig.add("sub_c", 3))
    await settle(rig)
    assert len(rig.spawned) == 2  # the 3rd starts nothing
    assert rig.sched.get_state(SID).pending() == ["sub_c"]  # it stays for the operator's hold
    assert rig.sched.wakes_paused(SID) is True  # a return waits
    rig.sched.operator_hold_started(SID)
    assert rig.sched.wakes_paused(SID) is False
    assert await rig.sched.take_pending(SID) == ["sub_c"]  # a continuation of that hold takes it


async def test_two_chats_keep_independent_state(rig: Rig, monkeypatch) -> None:
    monkeypatch.setattr(wake, "MAX_SELF_STARTED", 1)
    rig.returns(rig.add("sub_a", 1))
    await until(lambda: len(rig.spawned) == 1)
    await rig.sched.build_wake(SID, "returned")
    rig.mgr.bg[SID] = ["sub_bg"]  # a background run waits on the operator
    assert rig.sched.wakes_paused(SID) and not rig.sched.wakes_paused("c2")
    rig.sched.on_return("c2", rig.add("sub_b", 2), "ag2")
    await until(lambda: len(rig.spawned) == 2)
    rig.sched.drop_chat(SID)
    assert rig.sched.get_state("c2") is not None and not rig.sched.wakes_paused(SID)


# ── run_hold, driven by fake calls ───────────────────────────────────────


class FakeTurn:
    record = True


async def test_run_hold_continues_while_the_call_is_clean_and_ids_wait(
    rig: Rig, monkeypatch
) -> None:
    monkeypatch.setattr(wake, "_scheduler", rig.sched)
    rig.busy.add(SID)
    rig.add("sub_a", 1)
    rig.add("sub_b", 2)
    hold = Hold(SID, "web")
    running = {asyncio.current_task()}
    tokens = {SID: {"sent": False, "running": True}}
    log: list[str] = []
    batches = [["sub_a"], ["sub_b"], []]

    def step(label: str) -> None:
        hold.begin_call()
        hold.next = batches.pop(0)
        hold.last_clean = True
        log.append(label)

    async def first() -> None:
        running.add(asyncio.current_task())
        step("first")

    async def nxt(text: str, mark: dict) -> None:
        running.add(asyncio.current_task())
        step(f"next:{mark['handles']}")

    real = rig.sched.text_for

    async def spy(sid: str, ids: list[str]):
        log.append(f"build:running={asyncio.current_task() in running}")
        return await real(sid, ids)

    rig.sched.text_for = spy  # type: ignore[method-assign]
    await wake.run_hold(hold, FakeTurn(), None, running, tokens, first, nxt)
    assert log == [
        "first",
        "build:running=False",  # between() had already run, before any await
        "next:['s1']",
        "build:running=False",
        "next:['s2']",
    ]
    assert hold.continuations == 2 and tokens[SID]["running"] is False
    assert rig.sched.get_state(SID) is None or rig.sched.get_state(SID).self_started == 0


async def test_run_hold_stops_at_the_continuation_bound(rig: Rig, monkeypatch) -> None:
    monkeypatch.setattr(wake, "_scheduler", rig.sched)
    monkeypatch.setattr(wake, "MAX_CONTINUATIONS", 2)
    rig.add("sub_a", 1)
    hold = Hold(SID, "web")
    calls: list[str] = []

    async def call(*args: Any) -> None:
        hold.begin_call()
        hold.next = ["sub_a"]  # the call's own read is bounded in app.py; the loop is too
        hold.last_clean = True
        calls.append("x")

    await wake.run_hold(hold, FakeTurn(), None, set(), {}, call, call)
    assert len(calls) == 3 and hold.continuations == 2


async def test_run_hold_never_continues_after_an_unclean_call(rig: Rig, monkeypatch) -> None:
    monkeypatch.setattr(wake, "_scheduler", rig.sched)
    rig.add("sub_a", 1)
    hold = Hold(SID, "web")
    calls: list[str] = []

    async def call(*args: Any) -> None:
        hold.begin_call()
        hold.next = ["sub_a"]
        calls.append("x")  # last_clean stays False

    await wake.run_hold(hold, FakeTurn(), None, set(), {}, call, call)
    assert calls == ["x"]


async def test_an_empty_wake_ends_the_hold_with_nothing_recorded_and_no_count(
    rig: Rig, monkeypatch
) -> None:
    monkeypatch.setattr(wake, "_scheduler", rig.sched)
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a", delivered_at="x"))
    hold, turn = Hold(SID, "subagent"), FakeTurn()
    called: list[str] = []

    async def call(*args: Any) -> None:
        called.append("call")

    info = {"subagent_wake": {"kind": "returned"}}
    await wake.run_hold(hold, turn, info, set(), {}, call, call)
    assert called == [] and turn.record is False
    assert rig.sched.get_state(SID).self_started == 0 and hold.continuations == 0
    assert rig.spawned == []  # no second wake


async def test_a_web_hold_resets_the_count_and_a_wake_hold_builds_its_text(
    rig: Rig, monkeypatch
) -> None:
    monkeypatch.setattr(wake, "_scheduler", rig.sched)
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a"))
    rig.sched.get_state(SID).self_started = 7
    hold, turn = Hold(SID, "subagent"), FakeTurn()
    texts: list[str] = []

    async def nxt(text: str, mark: dict) -> None:
        texts.append(text)

    await wake.run_hold(hold, turn, {"subagent_wake": {"kind": "returned"}}, set(), {}, nxt, nxt)
    assert len(texts) == 1 and rig.sched.get_state(SID).self_started == 8

    async def first() -> None:
        return None

    await wake.run_hold(Hold(SID, "web"), turn, None, set(), {}, first, nxt)
    assert rig.sched.get_state(SID).self_started == 0
    assert wake.wake_kind({"subagent_wake": {"kind": "bad"}}) is None


def test_the_done_frame_and_the_pending_gate() -> None:
    hold = Hold(SID, "web")
    assert wake.done_frame(None) == {"type": "done"}
    assert wake.done_frame(hold) == {"type": "done"}
    hold.next = ["sub_a"]
    assert wake.done_frame(hold) == {"type": "done", "continues": True}


async def test_pending_for_reads_only_for_a_clean_operator_or_wake_hold_under_the_bound(
    rig: Rig, monkeypatch
) -> None:
    monkeypatch.setattr(wake, "_scheduler", rig.sched)
    rig.busy.add(SID)
    rig.returns(rig.add("sub_a"))
    assert await wake.pending_for(Hold(SID, "web"), False) == []  # unclean
    assert await wake.pending_for(Hold(SID, "routine"), True) == []  # wrong source
    assert (
        await wake.pending_for(Hold(SID, "web", continuations=wake.MAX_CONTINUATIONS), True) == []
    )
    assert rig.sched.get_state(SID).pending() == ["sub_a"]
    assert await wake.pending_for(Hold(SID, "web"), True) == ["sub_a"]
    monkeypatch.setattr(wake, "_scheduler", None)
    assert await wake.pending_for(Hold(SID, "web"), True) == []


async def test_pending_for_swallows_a_failure(rig: Rig, monkeypatch) -> None:
    monkeypatch.setattr(wake, "_scheduler", rig.sched)

    async def boom(sid: str) -> list[str]:
        raise RuntimeError("x")

    rig.sched.take_pending = boom  # type: ignore[method-assign]
    assert await wake.pending_for(Hold(SID, "web"), True) == []


# ── the wiring's calls into the scheduler ────────────────────────────────


@pytest.fixture
def wired(rig: Rig, monkeypatch) -> Rig:
    from the_one.interfaces.web import _subagents_wiring as wiring

    monkeypatch.setattr(wiring, "get_scheduler", lambda: rig.sched)
    mgr = get_manager()
    monkeypatch.setattr(mgr, "end_turn_nowait", lambda *a, **k: None)
    monkeypatch.setattr(mgr, "leave_running", lambda ids: None)
    monkeypatch.setattr(mgr, "stop_chat_nowait", lambda sid: None)
    monkeypatch.setattr(mgr, "stop_agent_nowait", lambda name: None)
    monkeypatch.setattr(mgr, "stop_background_nowait", lambda name: None)
    return rig


async def test_a_hold_that_stops_its_runs_forgets_them_and_one_that_leaves_them_arms_the_checkin(
    wired: Rig,
) -> None:
    from the_one.interfaces.web import _subagents_wiring as wiring

    wired.busy.add(SID)
    wired.returns(wired.add("sub_a", 1))
    wired.returns(wired.add("sub_b", 2))
    wiring.end_hold(Hold(SID, "web", run_ids=["sub_a"]), leave_running=False)
    assert wired.sched.get_state(SID).returned == ["sub_b"]  # a stopped hold wakes nothing for it
    assert wired.sched.get_state(SID).timer is None
    wired.mgr.bg[SID] = ["sub_b"]
    wiring.end_hold(Hold(SID, "web", run_ids=["sub_b"]), leave_running=True)
    assert wired.sched.get_state(SID).timer is not None  # armed: the chat has a background run
    assert wired.sched.get_state(SID).returned == ["sub_b"]


async def test_the_stops_drop_the_scheduler_state_and_wakes_paused_reads_it(wired: Rig) -> None:
    from the_one.interfaces.web import _subagents_wiring as wiring

    wired.busy.add(SID)
    wired.returns(wired.add("sub_a"))
    wired.sched.on_return("c2", "sub_z", "other")
    wired.sched.on_return("c3", "sub_y", "other")
    wiring.stop_chat(SID)
    assert wired.sched.get_state(SID) is None
    wiring.stop_agent("other")
    assert wired.sched.get_state("c2") is None and wired.sched.get_state("c3") is None
    wired.sched.on_return("c4", "sub_x", "third")
    wiring.stop_background("third")
    assert wired.sched.get_state("c4") is None
    assert get_manager().is_agent_off("third")
    wired.sched._chat("c5", "ag").self_started = wake.MAX_SELF_STARTED
    wired.mgr.bg["c5"] = ["sub_bg"]
    assert wiring.wakes_paused("c5") is True and wiring.wakes_paused("c6") is False


async def test_the_turn_tasks_done_callback_runs_after_the_inflight_set_is_cleared(
    rig: Rig, monkeypatch
) -> None:
    from the_one.interfaces.web import app as web_app

    seen: list[tuple[str, bool]] = []
    monkeypatch.setattr(
        rig.sched,
        "turn_ended",
        lambda sid: seen.append((sid, sid in _locks._session_inflight)),
    )
    monkeypatch.setattr(wake, "_scheduler", rig.sched)
    session = SimpleNamespace(id="c9")
    done = asyncio.create_task(asyncio.sleep(0))
    web_app._register_turn_task(session, done)  # type: ignore[arg-type]
    cancelled = asyncio.create_task(asyncio.sleep(30))  # cancelled before it did anything
    web_app._register_turn_task(session, cancelled)  # type: ignore[arg-type]
    cancelled.cancel()
    await asyncio.gather(done, cancelled, return_exceptions=True)
    await asyncio.sleep(0)
    assert len(seen) == 2 and {sid for sid, _ in seen} == {"c9"}
    assert seen[-1] == ("c9", False)  # the last one: the set had emptied and was cleared
    assert "c9" not in _locks._session_inflight


async def test_the_wiring_is_a_no_op_with_no_scheduler(monkeypatch) -> None:
    from the_one.interfaces.web import _subagents_wiring as wiring

    assert wake.get_scheduler() is None
    wiring.stop_chat("c1")
    wiring.stop_agent("ag")
    wiring.stop_background("ag")
    wiring.end_hold(Hold("c1", "web", run_ids=["sub_x"]), leave_running=False)
    wake.wake_recheck("c1")
    assert wiring.wakes_paused("c1") is False
