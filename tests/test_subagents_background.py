"""M41 F3 L1 (DD2, DD7, DD11): the manager's background runs, the wake hook, the live-count
push, Stop all's count and the shutdown drain's two endings."""

from __future__ import annotations

import asyncio
import logging
import time

import pytest
from _subagent_env import ScriptLLM, asst, close_world, make_world

from the_one.db import _session_changes
from the_one.db import _subagent_runs as store
from the_one.subagents.manager import DRAIN_REASON, WAKE_STATES


@pytest.fixture
async def w(tmp_path, monkeypatch):
    world = await make_world(tmp_path, monkeypatch)
    yield world
    await close_world(world)


def held(**kw) -> ScriptLLM:
    return ScriptLLM([asst("r")], hold=asyncio.Event(), **kw)


# ── leave_running ────────────────────────────────────────────────────────


async def test_leave_running_makes_a_started_run_background_and_stops_a_queued_one(w) -> None:
    started = await w.launch(held(), limit=1)
    queued = await w.launch(held(), limit=1)
    assert (started.started, queued.started) == (True, False)
    w.mgr.leave_running([started.id, queued.id, "sub_" + "0" * 16, started.id])
    await w.settle()
    assert w.mgr.background_ids("c1") == [started.id]
    assert (await w.row(started))["state"] in (store.WAITING, store.RUNNING)
    assert (await w.row(queued))["state"] == store.STOPPED_WITH_TURN
    assert w.mgr.live_count("c1") == 1 and w.mgr.live_count("c2") == 0
    assert w.mgr.background_ids("c2") == []


async def test_leave_running_stops_a_run_whose_agent_is_off_and_leaves_a_stopping_one(w) -> None:
    off = await w.launch(held(), agent_name="ag")
    other = await w.launch(held(), chat="c3", agent_name="other")
    stopping = await w.launch(held(), chat="c2", agent_name="third")  # its agent is not off
    w.mgr.set_agent_off("ag", True)
    w.mgr._runs[stopping.id].stop_state = store.STOPPED_BY_AGENT  # a stopper got there first
    w.mgr.leave_running([off.id, other.id, stopping.id])
    assert w.mgr._runs[stopping.id].background is False
    assert w.mgr._runs[stopping.id].stop_state == store.STOPPED_BY_AGENT
    await w.ended(off)
    assert (await w.row(off))["state"] == store.STOPPED_WITH_TURN
    assert w.mgr.background_ids("c3") == [other.id]
    w.mgr.set_agent_off("ag", False)
    assert w.mgr._agents_off == set()
    w.mgr.set_agent_off("ag", True)
    w.mgr.reset_for_test()
    assert w.mgr._agents_off == set()  # reset clears the mark


# ── stop_background_nowait ───────────────────────────────────────────────


async def test_stop_background_stops_only_the_agents_background_runs(w) -> None:
    bg = await w.launch(held(), chat="c1")
    turn_run = await w.launch(held(), chat="c1")
    other = await w.launch(held(), chat="c3", agent_name="other")
    w.mgr.leave_running([bg.id, other.id])
    assert w.mgr.stop_background_nowait("nobody") is None
    tail = w.mgr.stop_background_nowait("ag")
    assert tail is not None
    await tail
    assert (await w.row(bg))["state"] == store.STOPPED_BY_OPERATOR
    assert (await w.row(turn_run))["state"] in (store.WAITING, store.RUNNING)
    assert (await w.row(other))["state"] in (store.WAITING, store.RUNNING)


# ── the wake hook ────────────────────────────────────────────────────────


async def test_the_hook_fires_once_per_returning_ending_after_the_run_is_released(w) -> None:
    calls: list[tuple[str, str, str, list[str], int]] = []

    def hook(session_id: str, run_id: str, agent_name: str) -> None:
        calls.append(
            (session_id, run_id, agent_name, w.mgr.live_ids(session_id), w.mgr.live_count("c1"))
        )

    w.mgr.set_wake_hook(hook)
    gate = asyncio.Event()
    run = await w.launch(ScriptLLM([asst("done")], hold=gate))
    w.mgr.leave_running([run.id])
    gate.set()
    await w.ended(run)
    assert calls == [("c1", run.id, "ag", [], 0)]  # out of the manager when the hook runs
    assert (await w.row(run))["state"] == store.DONE


async def test_the_hook_fires_for_a_run_that_is_not_background_too(w) -> None:
    calls: list[str] = []
    w.mgr.set_wake_hook(lambda s, r, a: calls.append(r))
    run = await w.launch(ScriptLLM([asst("done")]))
    await w.ended(run)
    assert calls == [run.id]


async def test_the_hook_does_not_fire_for_a_stop_an_interruption_or_a_lost_write(w) -> None:
    calls: list[str] = []
    w.mgr.set_wake_hook(lambda s, r, a: calls.append(r))
    stopped = await w.launch(held())
    await w.mgr.stop_run("c1", stopped.id, store.STOPPED_BY_OPERATOR)
    drained = await w.launch(held())
    w.mgr.leave_running([drained.id])
    await w.mgr.drain(wait_seconds=2)
    assert calls == []
    assert set(WAKE_STATES) == {"done", "error", "needs_sign_in", "step_limit", "out_of_room"}


async def test_the_hook_does_not_fire_when_the_ending_did_not_land(w, monkeypatch) -> None:
    calls: list[str] = []
    w.mgr.set_wake_hook(lambda s, r, a: calls.append(r))

    async def refused(conn, run_id, **kw):  # the row had already ended: the write is a no-op
        return False

    monkeypatch.setattr(store, "end_run", refused)
    run = await w.launch(ScriptLLM([asst("late")]))
    await w.ended(run)
    assert calls == []
    assert w.mgr.live_ids() == []  # the run was still released


async def test_the_hook_does_not_fire_for_a_run_abandoned_mid_ending(w, monkeypatch) -> None:
    calls: list[str] = []
    w.mgr.set_wake_hook(lambda s, r, a: calls.append(r))
    gate = asyncio.Event()
    real = store.end_run

    async def slow_end(conn, run_id, **kw):
        await gate.wait()
        return await real(conn, run_id, **kw)

    monkeypatch.setattr(store, "end_run", slow_end)
    run = await w.launch(ScriptLLM([asst("done")]))
    live = w.mgr._runs[run.id]
    while live.finishing is None:
        await asyncio.sleep(0.01)
    live.abandoned = True  # the manager was reset while the ending was being written
    gate.set()
    await asyncio.wait([live.finishing], timeout=3)
    assert calls == []


async def test_a_raising_hook_is_logged_and_the_finish_goes_on(w, caplog) -> None:
    def boom(session_id: str, run_id: str, agent_name: str) -> None:
        raise RuntimeError("secret text")

    w.mgr.set_wake_hook(boom)
    with caplog.at_level(logging.WARNING):
        run = await w.launch(ScriptLLM([asst("done")]))
        await w.ended(run)
    assert (await w.row(run))["state"] == store.DONE
    assert run.llm.closed == 1  # the close still ran
    assert any("wake hook failed (RuntimeError)" in r.getMessage() for r in caplog.records)
    assert "secret text" not in caplog.text


# ── the live-count push ──────────────────────────────────────────────────


async def test_the_live_count_pushes_once_per_submit_and_per_release(w) -> None:
    pushes: list[int] = []

    def spy() -> None:
        pushes.append(w.mgr.live_count("c1"))

    _session_changes.add_listener(spy)
    try:
        gate = asyncio.Event()
        run = await w.launch(ScriptLLM([asst("r")], hold=gate))
        assert pushes == [1]  # one per submit, after the run is registered
        gate.set()
        await w.ended(run)
        assert pushes == [1, 0]  # one per release, after the run is forgotten
        forgotten = await w.launch(held())
        assert pushes == [1, 0, 1]
        before = len(pushes)
        w.mgr.reset_for_test()  # a reset run pushes nothing when its task unwinds
        await asyncio.sleep(0.2)
        assert len(pushes) == before
        assert forgotten.id not in w.mgr.live_ids()
    finally:
        _session_changes.remove_listener(spy)


async def test_a_run_the_manager_no_longer_holds_pushes_nothing_on_release(w) -> None:
    pushes: list[int] = []
    spy = lambda: pushes.append(1)  # noqa: E731
    run = await w.launch(held())
    live = w.mgr._runs[run.id]
    _session_changes.add_listener(spy)
    try:
        w.mgr._release(live)
        w.mgr._release(live)  # already forgotten: no second change to tell the list about
    finally:
        _session_changes.remove_listener(spy)
    assert pushes == [1]


# ── Stop all's count ─────────────────────────────────────────────────────


async def test_stop_chat_counts_only_the_runs_it_stopped(w, monkeypatch) -> None:
    gate = asyncio.Event()
    real = store.end_run

    async def slow_end(conn, run_id, **kw):  # keeps the first run finishing for a moment
        if kw.get("state") == store.DONE:
            await gate.wait()
        return await real(conn, run_id, **kw)

    monkeypatch.setattr(store, "end_run", slow_end)
    done = await w.launch(ScriptLLM([asst("r")]), limit=5)
    running = await w.launch(held(), limit=5)
    deadline = time.monotonic() + 3
    while w.mgr._runs[done.id].finishing is None and time.monotonic() < deadline:
        await asyncio.sleep(0.01)
    assert w.mgr._runs[done.id].finishing is not None  # finishing, not yet written
    asyncio.get_running_loop().call_later(0.1, gate.set)
    count = await w.mgr.stop_chat("c1", store.STOPPED_BY_OPERATOR)
    assert count == 1
    assert (await w.row(done))["state"] == store.DONE  # keeps its own ending
    assert (await w.row(running))["state"] == store.STOPPED_BY_OPERATOR
    again = await w.mgr.stop_chat("c1", store.STOPPED_BY_OPERATOR)
    assert again == 0


async def test_a_run_already_stopping_is_not_counted_again(w) -> None:
    run = await w.launch(held())
    w.mgr._runs[run.id].stop_state = store.STOPPED_BY_AGENT
    assert await w.mgr.stop_chat("c1", store.STOPPED_BY_OPERATOR) == 0
    assert (await w.row(run))["state"] == store.STOPPED_BY_AGENT


# ── the drain ────────────────────────────────────────────────────────────


async def test_only_the_drain_can_end_a_run_interrupted(w) -> None:
    run = await w.launch(held())
    with pytest.raises(ValueError):
        await w.mgr.stop_run("c1", run.id, store.INTERRUPTED)
    with pytest.raises(ValueError):
        w.mgr._begin([], [], store.INTERRUPTED, 1.0)


async def test_the_drain_ends_background_runs_interrupted_and_the_turns_runs_stopped(w) -> None:
    bg = await w.launch(held(), chat="c1")
    turn_run = await w.launch(held(), chat="c2")
    w.mgr.leave_running([bg.id])
    await w.mgr.drain(wait_seconds=2)
    first, second = await w.row(bg), await w.row(turn_run)
    assert (first["state"], first["reason"]) == (store.INTERRUPTED, DRAIN_REASON)
    assert (second["state"], second["reason"]) == (store.STOPPED_WITH_TURN, None)
    assert [bg.llm.closed, turn_run.llm.closed] == [1, 1]  # the clients were closed on return
    assert w.mgr.live_ids() == []


async def test_a_run_already_stopping_keeps_its_stop_when_the_drain_comes(w) -> None:
    bg = await w.launch(held())
    w.mgr.leave_running([bg.id])
    await w.mgr.stop_run("c1", bg.id, store.STOPPED_BY_OPERATOR)
    await w.mgr.drain(wait_seconds=1)
    assert (await w.row(bg))["state"] == store.STOPPED_BY_OPERATOR


async def test_the_drain_with_nothing_live_returns_at_once(w) -> None:
    start = time.monotonic()
    await w.mgr.drain()
    assert time.monotonic() - start < 0.2


async def test_the_drain_waits_for_the_clients_to_close(w) -> None:
    gate = asyncio.Event()
    bg = await w.launch(ScriptLLM([asst("r")], hold=asyncio.Event(), close_gate=gate))
    w.mgr.leave_running([bg.id])
    asyncio.get_running_loop().call_later(0.2, gate.set)  # a close that takes a moment
    await w.mgr.drain(wait_seconds=2)
    assert gate.is_set()  # the drain returned only after the close finished


async def test_a_slow_close_delays_the_drain_only_up_to_its_bound(w) -> None:
    bg = await w.launch(ScriptLLM([asst("r")], hold=asyncio.Event(), close_gate=asyncio.Event()))
    w.mgr.leave_running([bg.id])
    start = time.monotonic()
    await w.mgr.drain(wait_seconds=2)
    took = time.monotonic() - start
    assert took < w.mgr.close_timeout_seconds + 1 + 0.5  # the bound, never the stuck close
    assert (await w.row(bg))["state"] == store.INTERRUPTED
