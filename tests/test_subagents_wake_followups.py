"""M41 F3 L4: the server follow-ups the browser leg needed. The cap's flips and a background
reply send the dock's re-read frame, ``wakes_paused`` is true only while something waits on the
operator, and a ``done`` with ``continues`` is always followed by a terminal frame."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from _subagent_env import ScriptLLM, asst, close_world, make_world
from test_subagents_wake import SID, FakeTurn, Rig

from the_one.interfaces.web import _subagents_wake as wake
from the_one.interfaces.web._subagents_wake import Hold
from the_one.subagents import manager as manager_module


@pytest.fixture
def rig(monkeypatch) -> Rig:
    return Rig(monkeypatch)


@pytest.fixture
async def w(tmp_path, monkeypatch):
    world = await make_world(tmp_path, monkeypatch)
    yield world
    await close_world(world)


async def test_the_cap_sends_the_frame_when_it_is_reached_and_when_it_is_reset(
    rig: Rig, monkeypatch
) -> None:
    sent: list[str] = []
    monkeypatch.setattr(wake, "notify_changed", sent.append)
    monkeypatch.setattr(wake, "MAX_SELF_STARTED", 2)
    rig.returns(rig.add("sub_a", 1))
    await rig.sched.build_wake(SID, "returned")
    assert sent == []  # the 1st of 2: no flip
    rig.returns(rig.add("sub_b", 2))
    await rig.sched.build_wake(SID, "returned")
    assert sent == [SID]  # the 2nd reached the cap
    rig.sched.operator_hold_started(SID)
    assert sent == [SID, SID]  # the operator's hold reset it
    rig.sched.operator_hold_started(SID)
    assert sent == [SID, SID]  # nothing flipped the second time


async def test_wakes_paused_is_true_only_while_something_waits_on_the_operator(
    rig: Rig, monkeypatch
) -> None:
    monkeypatch.setattr(wake, "MAX_SELF_STARTED", 1)
    rig.returns(rig.add("sub_a", 1))
    await rig.sched.build_wake(SID, "returned")
    assert rig.sched.get_state(SID).self_started == 1
    assert rig.sched.wakes_paused(SID) is False  # at the cap, nothing waits
    rig.mgr.bg[SID] = ["sub_bg"]
    assert rig.sched.wakes_paused(SID) is True  # a background run waits
    rig.mgr.bg[SID] = []
    rig.returns(rig.add("sub_b", 2))
    assert rig.sched.wakes_paused(SID) is True  # a return waits
    assert await rig.sched.take_pending(SID) == ["sub_b"]
    assert rig.sched.wakes_paused(SID) is False


async def _drive(rig: Rig, monkeypatch, *, text_for: Any = None) -> tuple[Hold, list[str]]:
    monkeypatch.setattr(wake, "_scheduler", rig.sched)
    rig.add("sub_a", 1)
    hold = Hold(SID, "web")
    sent: list[str] = []

    async def first() -> None:
        hold.begin_call()
        hold.next = ["sub_a"]  # the call's done frame said continues
        hold.last_clean = True

    async def nxt(text: str, mark: dict) -> None:
        sent.append("continuation")
        hold.begin_call()
        hold.last_clean = True

    async def send_done() -> None:
        sent.append("done")

    if text_for is not None:
        rig.sched.text_for = text_for  # type: ignore[method-assign]
    await wake.run_hold(hold, FakeTurn(), None, set(), {}, first, nxt, send_done)
    return hold, sent


async def test_a_continues_done_is_followed_by_a_plain_done_when_the_build_gives_nothing(
    rig: Rig, monkeypatch
) -> None:
    async def nothing(sid: str, ids: list[str]) -> None:
        return None

    hold, sent = await _drive(rig, monkeypatch, text_for=nothing)
    assert sent == ["done"] and hold.continuations == 0


async def test_a_continues_done_is_followed_by_a_plain_done_when_the_build_fails(
    rig: Rig, monkeypatch
) -> None:
    async def boom(sid: str, ids: list[str]) -> None:
        raise RuntimeError("store down")

    hold, sent = await _drive(rig, monkeypatch, text_for=boom)
    assert sent == ["done"]


async def test_no_closing_done_when_the_continuation_runs(rig: Rig, monkeypatch) -> None:
    hold, sent = await _drive(rig, monkeypatch)
    assert sent == ["continuation"]  # its own done is the terminal frame


async def test_leave_running_sends_the_frame_for_each_changed_chat(w, monkeypatch) -> None:
    sent: list[str] = []
    monkeypatch.setattr(manager_module, "notify_changed", sent.append)
    a = await w.launch(ScriptLLM([asst("r")], hold=asyncio.Event()), chat="c1")
    b = await w.launch(ScriptLLM([asst("r")], hold=asyncio.Event()), chat="c2")
    w.mgr.leave_running([a.id, b.id, "sub_" + "0" * 16])
    assert sorted(set(sent)) == ["c1", "c2"] and sent.count("c1") == 1
    sent.clear()
    w.mgr.leave_running(["sub_" + "0" * 16])  # no live run: nothing changed
    assert sent == []
