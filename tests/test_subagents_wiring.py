"""M41 F1 L6 (DD13): the manager's no-wait entry points and the turn's end in the web layer.

A turn's every ending stops exactly the sub-agents that turn started, from one synchronous call
in the turn's ``finally``. Parents here are stub agents that start runs through the test world's
``launch`` (the cases are about the wiring), except the pause case, which is a real ``Agent`` on
the scripted LLM holding leg 5's real tools.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any
from unittest.mock import patch

import pytest
from _subagent_env import Fn, ScriptLLM, World, asst, call, close_world, make_world
from _subagent_tools_env import in_turn, make_tool_world

from the_one.agent._context import current_turn
from the_one.db import _subagent_runs as store
from the_one.interfaces.web import app as web_app
from the_one.interfaces.web.app import Session, _process_and_broadcast, _resume_paused_session
from the_one.llm.base import Message, ToolCall, ToolResult
from the_one.mcp.errors import MCPAuthRequired
from the_one.subagents import wait_tools
from the_one.tools.base import Tool

STOPPED = store.STOPPED_WITH_TURN


@pytest.fixture
async def world(tmp_path, monkeypatch):
    w = await make_world(tmp_path, monkeypatch)
    yield w
    await close_world(w)


async def start_blocked(world: World, chat: str = "c1", **kw: Any):
    """A sub-agent that takes one step, then blocks in a tool: its steps are kept. A run that
    starts (does not queue) is returned once it is inside the tool."""
    entered, gate = asyncio.Event(), asyncio.Event()

    async def body() -> str:
        entered.set()
        await gate.wait()
        return "never"

    llm = ScriptLLM([asst("", call("t1", "work")), asst("report")])
    run = await world.launch(llm, Fn("work", body), chat=chat, **kw)
    if run.started:
        await asyncio.wait_for(entered.wait(), 3)
    return run


# ── the manager's no-wait entry points ───────────────────────────────────


async def test_nowait_entry_points_return_the_held_tail_or_none(world) -> None:
    mgr = world.mgr
    assert mgr.end_turn_nowait([]) is None
    assert mgr.stop_chat_nowait("c1") is None
    assert mgr.stop_agent_nowait("ag") is None
    assert not mgr._aux  # nothing to do: no task is spawned

    a = await start_blocked(world, "c1")
    b = await start_blocked(world, "c2")
    tail = mgr.stop_chat_nowait("c1")
    assert isinstance(tail, asyncio.Task)
    assert mgr._runs[a.id].stop_state == STOPPED  # the synchronous part ran before any await
    assert mgr._runs[a.id].runner.cancelling() == 1  # (a cancel was requested already)
    await tail
    assert (await world.row(a))["state"] == STOPPED
    assert (await world.row(b))["state"] == "running" and mgr.live_ids("c2") == [b.id]

    tail = mgr.stop_agent_nowait("ag")
    assert isinstance(tail, asyncio.Task)
    await tail
    await world.settle()
    assert (await world.row(b))["state"] == STOPPED
    assert len(await world.steps(b)) >= 1  # the work it did is kept


async def test_end_turn_nowait_covers_a_live_row_with_no_live_run_and_skips_no_row(world) -> None:
    row = await store.create_run(
        world.conn,
        session_id="c1",
        name="n",
        task="t",
        provider_name="p",
        provider_type="mock",
        model="m",
        tool_call_id=None,
        state=store.RUNNING,
    )
    tail = world.mgr.end_turn_nowait([row["id"], "sub_0000000000000000"])
    assert isinstance(tail, asyncio.Task)
    await tail
    assert (await store.get(world.conn, "c1", row["id"]))["state"] == STOPPED
    assert await store.get(world.conn, "c1", "sub_0000000000000000") is None  # no row made


# ── the turn's end ───────────────────────────────────────────────────────


class StubParent:
    """What ``_process_and_broadcast`` touches, with a scripted body per user message."""

    max_iterations = 20
    stopped_at_step_limit = False

    class llm:  # noqa: N801
        max_context_tokens = 128_000

    def __init__(self) -> None:
        self.messages: list[Message] = []
        self._deferred_tool_calls = None
        self.bodies: dict[str, Callable[[], Awaitable[list[Message]]]] = {}

    async def step(self, user_input, on_chunk=None, on_usage=None, **kw) -> AsyncIterator[Message]:
        for msg in await self.bodies[user_input]():
            yield msg

    async def resume_after_auth(self) -> AsyncIterator[Message]:
        for msg in await self.bodies["resume"]():
            yield msg


async def starts(world: World, *, count: int = 2, limit: int = 1) -> list:
    """Start ``count`` blocked runs in the current turn (limit 1: one runs, the rest queue)."""
    turn = current_turn.get()
    runs = []
    for _ in range(count):
        run = await start_blocked(world, limit=limit)
        turn.subagent_runs.append(run.id)
        runs.append(run)
    return runs


class Frames:
    """Replaces the web layer's send and save so a turn runs with no sockets."""

    def __init__(self, monkeypatch, *, slow_save: float = 0.0) -> None:
        self.sent: list[dict] = []
        self.saves = 0

        async def send(sess, payload, exclude=None):  # noqa: ARG001
            self.sent.append(payload)

        async def save(sess):  # noqa: ARG001
            self.saves += 1
            if slow_save:
                await asyncio.sleep(slow_save)

        async def noop(sess):  # noqa: ARG001
            return None

        monkeypatch.setattr(web_app, "_send_to_session", send)
        monkeypatch.setattr(web_app, "_save_session_to_db", save)
        monkeypatch.setattr(web_app, "_ensure_ollama_model_loaded", noop)

    def types(self) -> list[str]:
        return [f.get("type") for f in self.sent]


def pause_message() -> Message:
    return Message.tool(
        ToolResult(tool_call_id="tc1", content="sign in", metadata={"is_auth_required": True})
    )


def make_session(agent: Any, sid: str = "c1") -> Session:
    return Session(id=sid, agent=agent, created="2026-12-17T00:00:00+00:00")


ENDINGS = ["reply", "error", "stop", "double-stop", "pause"]


@pytest.mark.parametrize("ending", ENDINGS)
async def test_every_way_a_turn_with_no_hold_ends_stops_its_sub_agents(
    world, monkeypatch, ending
) -> None:
    """The no-hold path (a REST turn, a direct call): ``_process_and_broadcast`` is called
    directly, so no ``current_hold`` is set. The hold cases are in ``test_subagents_hold.py``."""
    frames = Frames(monkeypatch, slow_save=0.05 if ending == "double-stop" else 0.0)
    runs: list = []
    started = asyncio.Event()
    parent = StubParent()

    async def body() -> list[Message]:
        runs.extend(await starts(world))
        started.set()
        if ending == "error":
            raise RuntimeError("boom")
        if ending in ("stop", "double-stop"):
            await asyncio.Event().wait()
        return [pause_message()] if ending == "pause" else []

    parent.bodies["go"] = body
    task = asyncio.create_task(_process_and_broadcast(make_session(parent), "go"))
    if ending in ("stop", "double-stop"):
        await asyncio.wait_for(started.wait(), 3)
        task.cancel()
        if ending == "double-stop":
            await asyncio.sleep(0.01)  # the first cancel is inside the save: land a second there
            task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    else:
        await task
    await world.settle()

    # The turn's own ending is as it was: its frame, its save.
    expected = {"reply": "done", "error": "system", "stop": "cancelled", "pause": "auth_required"}
    if ending != "double-stop":
        assert expected[ending] in frames.types()
    assert frames.saves >= 1
    assert (ending in ("reply", "error")) == ("done" in frames.types())
    # The sub-agents: stopped with the turn, steps kept, clients closed, queue emptied.
    assert [(await world.row(r))["state"] for r in runs] == [STOPPED, STOPPED]
    assert len(await world.steps(runs[0])) >= 1
    assert [r.llm.closed for r in runs] == [1, 1]
    assert world.mgr.live_ids() == [] and world.mgr.counts("c1") == (0, 0)


async def test_a_turn_with_no_sub_agents_never_touches_the_manager(world, monkeypatch) -> None:
    Frames(monkeypatch)
    parent = StubParent()

    async def body() -> list[Message]:
        return []

    parent.bodies["go"] = body
    with patch("the_one.interfaces.web._subagents_wiring.get_manager") as get:
        await _process_and_broadcast(make_session(parent), "go")
    get.assert_not_called()


@pytest.mark.parametrize("ending", ["reply", "error"])
async def test_the_resume_path_stops_the_sub_agents_its_turn_started(
    world, monkeypatch, ending
) -> None:
    Frames(monkeypatch)
    runs: list = []
    parent = StubParent()

    async def body() -> list[Message]:
        runs.extend(await starts(world))
        if ending == "error":
            raise RuntimeError("boom")
        return []

    parent.bodies["resume"] = body
    parent._deferred_tool_calls = [ToolCall(id="tc1", name="t", arguments={})]  # a paused turn
    with patch("the_one.interfaces.web.app.get_connection", return_value=world.conn):
        await _resume_paused_session(make_session(parent))
    await world.settle()
    assert [(await world.row(r))["state"] for r in runs] == [STOPPED, STOPPED]
    assert [r.llm.closed for r in runs] == [1, 1]


async def test_a_turn_stops_exactly_its_own_sub_agents(world, monkeypatch) -> None:
    """A REST turn takes no chat lock: its end must leave a concurrent turn's runs alone."""
    Frames(monkeypatch)
    parent = StubParent()
    mine: dict[str, Any] = {}
    a_started = asyncio.Event()

    async def turn_a() -> list[Message]:
        mine["a"] = (await starts(world, count=1))[0]
        a_started.set()
        await asyncio.Event().wait()
        return []

    async def turn_b() -> list[Message]:
        await a_started.wait()
        mine["b"] = (await starts(world, count=1, limit=5))[0]
        return []

    parent.bodies.update({"a": turn_a, "b": turn_b})
    session = make_session(parent)
    task_a = asyncio.create_task(_process_and_broadcast(session, "a"))
    await _process_and_broadcast(session, "b")  # the REST-style turn finishes first
    await world.settle()
    assert (await world.row(mine["b"]))["state"] == STOPPED
    assert (await world.row(mine["a"]))["state"] == "running"
    assert world.mgr.live_ids() == [mine["a"].id]

    task_a.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task_a
    await world.settle()
    assert (await world.row(mine["a"]))["state"] == STOPPED


# ── a pause in the middle of one assistant message (real tools) ──────────


class SignIn(Tool):
    name = "mcp_probe"
    description = "needs a sign-in until `ok` is set"
    parameters = {"type": "object", "properties": {}, "required": []}
    ok = False

    async def execute(self, **kwargs: Any) -> str:
        if not self.ok:
            raise MCPAuthRequired("src1", source_name="Src")
        return "signed in"


async def test_a_pause_mid_message_stops_both_and_the_resumed_turn_starts_fresh(
    tmp_path, monkeypatch
) -> None:
    tw = await make_tool_world(tmp_path, monkeypatch)
    try:
        Frames(monkeypatch)
        tw.factory.llm_factory = lambda: ScriptLLM([asst("report")], hold=asyncio.Event())
        sign_in = SignIn()
        tw.parent.tools.register(sign_in)
        tw.parent.llm.responses = [  # type: ignore[attr-defined]
            asst(
                "",
                ToolCall(id="a", name="start_subagent", arguments={"name": "one", "task": "t"}),
                ToolCall(id="b", name="start_subagent", arguments={"name": "two", "task": "t"}),
                call("c", "mcp_probe"),
                call("d", "wait_for_subagents"),
            ),
            asst("all done"),
        ]
        session = make_session(tw.parent)
        await _process_and_broadcast(session, "go")
        await tw.settle()
        rows = await tw.rows()
        assert [r["state"] for r in rows] == [STOPPED, STOPPED]  # the pause stopped both
        assert [c.closed for c in tw.factory.clients] == [1, 1]

        sign_in.ok = True
        with patch("the_one.interfaces.web.app.get_connection", return_value=tw.conn):
            await _resume_paused_session(session)
        waits = [
            m.tool_result.content
            for m in tw.parent.messages
            if m.tool_result is not None and m.tool_result.tool_call_id == "d"
        ]
        assert waits and waits[-1] == wait_tools.NOTHING_TO_WAIT_FOR  # a fresh turn context
        with in_turn("c1"):  # naming the handles reaches them, already stopped
            named = await tw.tools["wait_for_subagents"].execute(ids=["s1", "s2"])
        assert named.count("it was stopped when the turn ended") == 2
    finally:
        await close_world(tw.world)
