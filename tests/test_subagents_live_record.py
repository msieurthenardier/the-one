"""M41 F2 L1: the live record. A content-free ``subagents_changed`` frame on every change, the
manager's turn record, running tokens, the race fix and the operator's stop (DD1, DD3, DD4, DD7).

The frame is observed at the call-time seam ``the_one.sessions._broadcast.broadcast_to_session``.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from _subagent_env import Fn, ScriptLLM, asst, call, close_world, make_world
from _subagent_tools_env import in_turn, make_tool_world

from the_one.agent._context import TurnContext
from the_one.db import _subagent_runs as store
from the_one.subagents import notify
from the_one.subagents import tools as tools_mod
from the_one.subagents.manager import MAX_TURN_RUNS

FRAME = {"type": "subagents_changed", "session_id": "c1"}


class Frames:
    """Records every frame with the row's state at the moment it was sent."""

    def __init__(self, world) -> None:
        self.world = world
        self.sent: list[tuple[str, dict[str, Any], str | None]] = []
        self.block: asyncio.Event | None = None

    async def __call__(self, session_id: str, payload: dict[str, Any], **_: Any) -> None:
        rows = await store.list_for_chat(self.world.conn, session_id)
        self.sent.append((session_id, payload, rows[-1]["state"] if rows else None))
        if self.block is not None:
            await self.block.wait()

    @property
    def payloads(self) -> list[dict[str, Any]]:
        return [p for _, p, _ in self.sent]

    async def flush(self) -> None:
        while notify._held:
            await asyncio.gather(*list(notify._held))


@pytest.fixture
async def w(tmp_path, monkeypatch):
    world = await make_world(tmp_path, monkeypatch)
    frames = Frames(world)
    monkeypatch.setattr("the_one.sessions._broadcast.broadcast_to_session", frames)
    world.frames = frames  # type: ignore[attr-defined]
    yield world
    for task in list(notify._held):
        task.cancel()
    await close_world(world)


@pytest.fixture
async def tw(tmp_path, monkeypatch):
    t = await make_tool_world(tmp_path, monkeypatch)
    frames = Frames(t.world)
    monkeypatch.setattr("the_one.sessions._broadcast.broadcast_to_session", frames)
    t.frames = frames  # type: ignore[attr-defined]
    yield t
    for task in list(notify._held):
        task.cancel()
    await close_world(t.world)


# ── the frame (DD1) ──────────────────────────────────────────────────────


async def test_notify_changed_is_synchronous_content_free_and_never_raises(w, monkeypatch) -> None:
    notify.notify_changed("c1")
    notify.notify_changed(None)  # no chat: nothing
    await w.frames.flush()
    assert w.frames.payloads == [FRAME]

    async def boom(*a: Any, **k: Any) -> None:
        raise RuntimeError("socket gone")

    monkeypatch.setattr("the_one.sessions._broadcast.broadcast_to_session", boom)
    notify.notify_changed("c1")
    await asyncio.gather(*list(notify._held))  # the failure is logged at debug, not raised


async def test_a_reset_tells_the_chats_windows_after_the_runs_are_deleted(w, monkeypatch) -> None:
    """M41 F2 L3: ``reset_chat`` sends one frame after deleting the runs, so a window's dock
    re-reads an empty list (it went stale after /reset before)."""
    from the_one.interfaces.web import _subagents_wiring

    await w.launch(ScriptLLM([asst("report")]), Fn("work"))
    await w.settle()
    await w.frames.flush()
    w.frames.sent.clear()
    seen: list[list[dict]] = []

    class Rows(Frames):
        async def __call__(self, session_id, payload, **kw):
            seen.append(await store.list_for_chat(w.conn, session_id))
            await super().__call__(session_id, payload, **kw)

    rows = Rows(w)
    monkeypatch.setattr("the_one.sessions._broadcast.broadcast_to_session", rows)
    await _subagents_wiring.reset_chat("c1")
    await rows.flush()
    assert rows.payloads and rows.payloads[-1] == FRAME
    assert seen[-1] == []  # the last frame went out after the runs were gone


async def test_a_run_sends_a_frame_for_its_start_steps_and_ending(w) -> None:
    run = await w.launch(ScriptLLM([asst("", call("t1", "work")), asst("report")]), Fn("work"))
    await w.ended(run)
    await w.frames.flush()
    states = [s for _, _, s in w.frames.sent]
    assert set(w.frames.payloads[i]["type"] for i in range(len(states))) == {"subagents_changed"}
    assert all(p == FRAME for p in w.frames.payloads)
    # mark_running, three step writes (assistant, tool result, assistant) and the ending
    assert len(states) >= 5
    assert states[-1] == "done"  # the last frame was sent after the ending was written
    assert "running" in states


async def test_the_start_tool_sends_a_frame_after_submit(tw) -> None:
    gate = asyncio.Event()
    tw.factory.llm_factory = lambda: ScriptLLM([asst("r")], hold=gate)
    with in_turn() as turn:
        await tw.tools["start_subagent"].execute(name="a", task="t")
    await tw.frames.flush()
    assert FRAME in tw.frames.payloads
    gate.set()
    await tw.world.mgr.end_turn(turn.subagent_runs)


async def test_an_orphan_ending_sends_a_frame_only_when_written_and_chat_known(w) -> None:
    rows = []
    for _ in range(3):
        rows.append(
            await store.create_run(
                w.conn,
                session_id="c1",
                name="n",
                task="t",
                provider_name=None,
                provider_type=None,
                model=None,
                tool_call_id=None,
                state=store.RUNNING,
            )
        )
    ids = [r["id"] for r in rows]
    await w.mgr.end_turn_nowait(ids[:1])  # chat unknown: written, no frame
    await w.settle()
    await w.frames.flush()
    assert w.frames.payloads == []
    await w.mgr.end_turn_nowait(ids[1:], "c1")
    await w.settle()
    await w.frames.flush()
    assert w.frames.payloads == [FRAME, FRAME]
    # already ended: nothing written, nothing sent
    await w.mgr.end_turn_nowait(ids, "c1")
    await w.settle()
    await w.frames.flush()
    assert len(w.frames.payloads) == 2
    # another chat's id with this chat's session id is skipped
    other = await store.create_run(
        w.conn,
        session_id="c2",
        name="n",
        task="t",
        provider_name=None,
        provider_type=None,
        model=None,
        tool_call_id=None,
        state=store.RUNNING,
    )
    await w.mgr.end_turn_nowait([other["id"]], "c1")
    await w.settle()
    await w.frames.flush()
    assert len(w.frames.payloads) == 2
    assert (await store.get(w.conn, "c2", other["id"]))["state"] == "running"


async def test_the_startup_sweep_sends_none(w) -> None:
    await store.create_run(
        w.conn,
        session_id="c1",
        name="n",
        task="t",
        provider_name=None,
        provider_type=None,
        model=None,
        tool_call_id=None,
        state=store.RUNNING,
    )
    assert await w.mgr.sweep_startup() == 1
    await w.frames.flush()
    assert w.frames.payloads == []


async def test_undo_sends_a_frame_only_for_a_row_it_ended(w) -> None:
    row = await store.create_run(
        w.conn,
        session_id="c1",
        name="n",
        task="t",
        provider_name=None,
        provider_type=None,
        model=None,
        tool_call_id=None,
    )
    await tools_mod._undo(row["id"], None, "c1", end_row=True)
    await w.frames.flush()
    assert w.frames.payloads == [FRAME]
    await tools_mod._undo(row["id"], None, "c1", end_row=True)  # already ended
    await tools_mod._undo(row["id"], None, "c1", end_row=False)
    await w.frames.flush()
    assert len(w.frames.payloads) == 1


async def test_a_send_that_never_returns_delays_neither_the_slot_nor_the_future(w) -> None:
    w.frames.block = asyncio.Event()  # every send blocks forever
    first = await w.launch(ScriptLLM([asst("done")]), limit=1)
    second = await w.launch(ScriptLLM([asst("done")]), limit=1)
    await asyncio.wait_for(asyncio.shield(w.mgr.ended_future(first.id)), 3)
    await asyncio.wait_for(second.llm.entered.wait(), 3)  # the slot was freed
    await w.ended(second)
    assert (await w.row(first))["state"] == "done"
    assert (await w.row(second))["state"] == "done"
    assert w.mgr._aux == set()


# ── the race fix (DD3) ───────────────────────────────────────────────────


@pytest.fixture
async def finishing(w):
    """A live run held between ``finish_task`` and ``_finish``'s first step, with the driver's
    own ending (``step_limit``) chosen."""
    hold = asyncio.Event()
    run = await w.launch(ScriptLLM([asst("late")], hold=hold))
    await asyncio.wait_for(run.llm.entered.wait(), 3)
    live = w.mgr._runs[run.id]
    w.mgr.finish_task(live, store.STEP_LIMIT, "its limit")  # not yet started: no await since
    return run, live


@pytest.mark.parametrize("how", ["stop_run", "stop_chat", "drain"])
async def test_a_stop_between_finish_and_its_first_step_keeps_the_drivers_ending(
    w, finishing, how
) -> None:
    run, live = finishing
    if how == "stop_run":
        assert await w.mgr.stop_run("c1", run.id, store.STOPPED_BY_OPERATOR) is True
    elif how == "stop_chat":
        # a finishing run is not given a stop state, so it is not counted (squawk 0523)
        assert await w.mgr.stop_chat("c1", state=store.STOPPED_BY_OPERATOR) == 0
    else:
        await w.mgr.drain()
    assert live.stop_state is None  # the stop changed nothing
    await w.settle()
    row = await w.row(run)
    assert (row["state"], row["reason"]) == ("step_limit", "its limit")
    assert live.ended.done() and w.mgr.ended_future(run.id) is None


# ── the turn record (DD7) ────────────────────────────────────────────────


async def test_the_turn_record_follows_the_turn_object(w) -> None:
    turn_a, turn_b = TurnContext(session_id="c1"), TurnContext(session_id="c1")
    first = await w.launch(ScriptLLM([asst("a")]), chat="c1")  # launch passes no turn key
    assert first.id not in w.mgr.turn_runs("c1")
    ids: list[str] = []
    for key in (turn_a, turn_a):
        ids.append(await _submit_with(w, key))
    assert w.mgr.turn_runs("c1") == ids
    copy = w.mgr.turn_runs("c1")
    copy.append("x")
    assert w.mgr.turn_runs("c1") == ids  # a copy
    second = await _submit_with(w, turn_b)  # a different object replaces the record
    assert w.mgr.turn_runs("c1") == [second]
    assert w.mgr.turn_runs("c2") == []
    third = await _submit_with(w, None)  # no key: no record change
    assert third not in w.mgr.turn_runs("c1") and w.mgr.turn_runs("c1") == [second]


async def _submit_with(w, key, chat: str = "c1") -> str:
    from _subagent_env import Launched  # noqa: F401

    llm = ScriptLLM([asst("x")])
    from the_one.agent.core import Agent
    from the_one.tools.base import ToolRegistry

    agent = Agent(llm=llm, tools=ToolRegistry(), system_prompt="s", max_iterations=3)
    row = await store.create_run(
        w.conn,
        session_id=chat,
        name="n",
        task="t",
        provider_name=None,
        provider_type=None,
        model=None,
        tool_call_id=None,
    )
    w.mgr.submit(row, agent, "t", "ag", 5, turn_key=key)
    return row["id"]


async def test_the_record_holds_at_most_twenty_and_a_strong_reference(w) -> None:
    turn = TurnContext(session_id="c1")
    ids = [await _submit_with(w, turn) for _ in range(MAX_TURN_RUNS + 3)]
    assert w.mgr.turn_runs("c1") == ids[:MAX_TURN_RUNS]
    assert w.mgr._turn_runs["c1"][0] is turn


async def test_the_record_survives_the_turns_end_and_stop_all_but_not_resets(w) -> None:
    turn = TurnContext(session_id="c1")
    gate = asyncio.Event()
    ids = []
    for _ in range(2):
        llm = ScriptLLM([asst("x")], hold=gate)
        run = await w.launch(llm, chat="c1")
        w.mgr._turn_runs["c1"] = (turn, [*w.mgr.turn_runs("c1"), run.id])
        ids.append(run.id)
    await w.mgr.end_turn(ids)  # a turn's end keeps it
    assert w.mgr.turn_runs("c1") == ids
    live = await w.launch(ScriptLLM([asst("y")], hold=gate), chat="c1")
    assert await w.mgr.stop_chat("c1", state=store.STOPPED_BY_OPERATOR) == 1  # Stop all keeps it
    assert w.mgr.turn_runs("c1") == ids and live.id not in w.mgr.turn_runs("c1")
    w.mgr.forget_turn_runs("c1")
    assert w.mgr.turn_runs("c1") == []


async def test_the_wiring_and_agent_stops_clear_the_record(w) -> None:
    from the_one.interfaces.web import _subagents_wiring as wiring

    turn = TurnContext(session_id="c1")
    for chat in ("c1", "c2"):
        await _submit_with(w, turn, chat)
    assert w.mgr.turn_runs("c1") and w.mgr.turn_runs("c2")
    wiring.stop_chat("c1")  # delete, purge and reset all pass through it
    assert w.mgr.turn_runs("c1") == [] and w.mgr.turn_runs("c2") != []
    await w.settle()
    await _submit_with(w, turn, "c2")
    await w.mgr.stop_agent("ag")
    assert w.mgr.turn_runs("c2") == []
    w.mgr._turn_runs["c1"] = (turn, ["x"])
    w.mgr.reset_for_test()
    assert w.mgr.turn_runs("c1") == []


async def test_the_start_tool_files_each_run_under_its_turn_object(tw) -> None:
    mgr = tw.world.mgr
    with in_turn() as one:
        await tw.tools["start_subagent"].execute(name="a", task="t")
        await tw.tools["start_subagent"].execute(name="b", task="t")
    assert len(mgr.turn_runs("c1")) == 2 and mgr._turn_runs["c1"][0] is one
    with in_turn() as two:
        await tw.tools["start_subagent"].execute(name="c", task="t")
    assert len(mgr.turn_runs("c1")) == 1 and mgr._turn_runs["c1"][0] is two
    await tw.world.settle()
    assert mgr.limit_for("c1") == 5 and mgr.limit_for("never") == 5


async def test_end_turn_passes_the_chat_so_an_orphan_sends_a_frame(w) -> None:
    from the_one.interfaces.web import _subagents_wiring as wiring

    row = await store.create_run(
        w.conn,
        session_id="c1",
        name="n",
        task="t",
        provider_name=None,
        provider_type=None,
        model=None,
        tool_call_id=None,
        state=store.RUNNING,
    )
    turn = TurnContext(session_id="c1")
    turn.subagent_runs.append(row["id"])
    wiring.end_turn(turn)
    await w.settle()
    await w.frames.flush()
    assert w.frames.payloads == [FRAME]
    assert (await store.get(w.conn, "c1", row["id"]))["state"] == "stopped_with_turn"


# ── running tokens (DD4) ─────────────────────────────────────────────────


async def test_tokens_accumulate_per_step_and_the_ending_overwrites(w) -> None:
    hold = asyncio.Event()
    entered = asyncio.Event()

    async def body() -> str:
        entered.set()
        await hold.wait()
        return "x"

    llm = ScriptLLM([asst("", call("t1", "work")), asst("", call("t2", "work")), asst("fin")])
    run = await w.launch(llm, Fn("work", body))
    await asyncio.wait_for(entered.wait(), 3)
    row = await w.row(run)
    assert (row["input_tokens"], row["output_tokens"]) == (10, 5)  # one assistant step so far
    hold.set()
    await w.ended(run)
    row = await w.row(run)
    assert (row["input_tokens"], row["output_tokens"]) == (30, 15)  # the ending's own totals


async def test_a_replacement_append_adds_no_tokens(w) -> None:
    from the_one.subagents import driver

    run = await w.launch(ScriptLLM([asst("a")], hold=asyncio.Event()))
    await asyncio.wait_for(run.llm.entered.wait(), 3)
    live = w.mgr._runs[run.id]
    live.agent.messages.append(asst("first"))
    assert await driver._store_new(w.conn, live)
    before = await w.row(run)
    assert before["input_tokens"] == 10
    live.agent.messages[-1] = asst("replaced")  # the loop replaced the last stored message
    assert await driver._store_new(w.conn, live)
    after = await w.row(run)
    assert after["step_count"] == before["step_count"] + 1
    assert after["input_tokens"] == 10 and after["output_tokens"] == 5


async def test_a_tool_step_adds_no_tokens(w) -> None:
    run = await w.launch(ScriptLLM([asst("", call("t1", "work")), asst("fin")]), Fn("work"))
    await w.ended(run)
    assert (await w.row(run))["input_tokens"] == 20


# ── the cleaner of tests: the chats' sub-agents under a stop route ───────


async def test_an_operator_stop_reaches_the_agents_next_wait_and_the_turn_goes_on(tw) -> None:
    from the_one.subagents.manager import get_manager

    gate = asyncio.Event()
    tw.factory.llm_factory = lambda: ScriptLLM([asst("r")], hold=gate)
    with in_turn() as turn:
        await tw.tools["start_subagent"].execute(name="job", task="t")
        run_id = turn.subagent_runs[0]
        await get_manager().stop_run("c1", run_id, store.STOPPED_BY_OPERATOR)
        text = await tw.tools["wait_for_subagents"].execute()
        assert "your operator stopped it" in text
        assert turn.subagent_runs == [run_id]  # the turn is untouched
    await get_manager().end_turn(turn.subagent_runs)
    assert (await store.get(tw.conn, "c1", run_id))["state"] == "stopped_by_operator"
