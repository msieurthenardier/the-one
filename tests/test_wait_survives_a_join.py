"""Opening a chat that waits for a sign-in keeps its place (sortie 40 leg 2).

Real ``websocket_endpoint``, ``Agent``, database, reaper and sign-in outcome
(``mcp_oauth_flow._report_resolved``); only the socket, the factory and the model are stand-ins.
"""

from __future__ import annotations

import asyncio
import json
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from conftest import FakeLLM, StubTool
from starlette.websockets import WebSocketDisconnect

from tests._schema_template import connect_template_db
from the_one.agent.core import Agent
from the_one.db.codec import decode_messages, encode_messages
from the_one.db.repositories import ChatSessionRepository
from the_one.interfaces.web import app as web_app
from the_one.interfaces.web import mcp_oauth_flow
from the_one.llm.base import Message, Role, ThinkingBlock, ToolCall
from the_one.mcp.errors import MCPAuthRequired
from the_one.sessions import add_subscriber, remove_subscriber, session_locks, subscribers_for
from the_one.tools.base import ToolRegistry

SID = "5a1c0" * 6 + "5a"  # 32 hex digits, as `start_session` requires


class _SignInTool(StubTool):
    """Refuses with "sign in" until the sign-in is done."""

    signed_in = False

    async def execute(self, **kwargs):
        if not self.signed_in:
            raise MCPAuthRequired("src1")
        return "signed-in result"


class _LLM(FakeLLM):
    """Every agent built for the test takes its replies from the same script."""

    def __init__(self, rig) -> None:
        super().__init__([])
        self.rig = rig

    async def complete(self, *args, **kwargs):
        self.responses = self.rig.replies
        return await super().complete(*args, **kwargs)


class _Window:
    """A browser window: sends its actions, then goes away."""

    def __init__(self, *actions: dict[str, Any]) -> None:
        self.frames: list[dict[str, Any]] = []
        self._actions = [json.dumps(a) for a in actions]

    async def accept(self) -> None: ...

    async def receive_text(self) -> str:
        if not self._actions:
            raise WebSocketDisconnect()
        return self._actions.pop(0)

    async def send_json(self, frame: dict[str, Any]) -> None:
        self.frames.append(json.loads(json.dumps(frame)))

    def of(self, type_: str) -> list[dict[str, Any]]:
        return [f for f in self.frames if f["type"] == type_]


class _Watcher(_Window):
    """A window that stays open, for the frames of what happens next."""


def _calls(*ids: str) -> Message:
    return Message.assistant(
        "", tool_calls=[ToolCall(id=i, name="connect", arguments={}) for i in ids]
    )


@pytest.fixture
async def rig(tmp_path, monkeypatch):
    conn = await connect_template_db(tmp_path / "wait.db")
    state = SimpleNamespace(
        conn=conn,
        tool=_SignInTool(name="connect"),
        builds=[],
        replies=[],
        during_build=None,
        repo=ChatSessionRepository(conn),
    )

    async def create(name="alpha"):
        if state.during_build is not None:
            during, state.during_build = state.during_build, None
            await during()
        tools = ToolRegistry()
        tools.register(state.tool)
        agent = Agent(llm=_LLM(state), tools=tools, system_prompt="sys")
        state.builds.append(agent)
        return agent

    async def chat_repo():
        return state.repo

    monkeypatch.setattr(web_app, "_sessions", {})
    monkeypatch.setattr(web_app, "_chat_repo", chat_repo)
    monkeypatch.setattr(web_app, "_get_factory", lambda: SimpleNamespace(create=create))
    monkeypatch.setattr(web_app, "get_connection", AsyncMock(return_value=conn))
    monkeypatch.setattr(web_app, "_ensure_ollama_model_loaded", AsyncMock(return_value=None))
    session_locks.pop(SID, None)
    yield state
    await _finished()
    for socket in list(subscribers_for(SID)):
        remove_subscriber(SID, socket)
    session_locks.pop(SID, None)
    await conn.close()


async def _finished() -> None:
    async def drain():
        while tasks := web_app._inflight_resume_tasks | web_app._inflight_tasks:
            await asyncio.wait(set(tasks))
            await asyncio.sleep(0)

    await asyncio.wait_for(drain(), 5)


async def _pause(rig, session) -> None:
    """A message stops at a sign-in; the person then completes it in the other tab."""
    rig.replies += [_calls("tc1", "tc2"), Message.assistant("all done")]
    await web_app._process_and_broadcast(session, "go")
    assert session.agent._deferred_tool_calls is not None
    rig.tool.signed_in = True


async def _waiting_chat(rig):
    """A chat with one finished turn that then waits on two calls."""
    session = await web_app._create_session("alpha", session_id=SID)
    rig.tool.signed_in = True
    answer = Message.assistant("first answer")
    answer.thinking = [ThinkingBlock(type="thinking", thinking="weighing it", signature="s")]
    rig.replies += [_calls("tc0"), answer]
    await web_app._process_and_broadcast(session, "first")
    rig.tool.signed_in = False
    await _pause(rig, session)
    return session


async def _open(action: dict[str, Any] | None = None) -> _Window:
    window = _Window(action or {"action": "join", "session_id": SID})
    await web_app.websocket_endpoint(window)
    return window


async def _sign_in_finishes(source_id: str = "src1") -> None:
    flow = mcp_oauth_flow._Flow((SID, source_id), 0)
    await mcp_oauth_flow._report_resolved(flow, SID, source_id, "tc1")
    await _finished()


def _results(events: list[dict[str, Any]]) -> list[str]:
    return [e["tool_call_id"] for e in events if e["type"] == "tool_result"]


async def _stored(rig) -> list[Message]:
    return decode_messages((await rig.repo.get(SID)).messages)


# ── AC1, AC2, AC3, AC6: the wait is kept ─────────────────────────────────


async def test_two_windows_join_a_waiting_chat_and_the_sign_in_carries_it_on(rig):
    session = await _waiting_chat(rig)
    agent = session.agent
    deferred, steps = agent._deferred_tool_calls, agent._remaining_iterations
    builds = len(rig.builds)

    first, second = await _open(), await _open()

    assert session.agent is agent and len(rig.builds) == builds
    assert agent._deferred_tool_calls is deferred and agent._remaining_iterations == steps
    for window in (first, second):
        (joined,) = window.of("session_joined")
        # The earlier turn's result stays; the paused calls have none (no placeholder,
        # and no "interrupted" result for the call behind it).
        assert _results(joined["history"]) == ["tc0"]
        assert [e["content"] for e in joined["history"] if e["type"] == "thinking"] == [
            "weighing it"
        ]
        assert [e["type"] for e in joined["history"]].count("tool_call") == 3
        assert [f["source_id"] for f in window.of("auth_required")] == ["src1"]

    await _sign_in_finishes()

    stored = await _stored(rig)
    assert [m.tool_result.tool_call_id for m in stored if m.role == Role.TOOL] == [
        "tc0",
        "tc1",
        "tc2",
    ]
    assert [m.content for m in stored if m.role == Role.ASSISTANT and m.content] == [
        "first answer",
        "all done",
    ]
    (after,) = (await _open()).of("session_joined")
    assert _results(after["history"]) == ["tc0", "tc1", "tc2"]
    assert session.agent is rig.builds[-1] is not agent  # the wait is over: settings apply


async def test_after_a_new_message_ends_the_wait_a_join_rebuilds_the_agent(rig):
    session = await _waiting_chat(rig)
    agent = session.agent
    rig.replies[:] = [Message.assistant("moving on")]
    await web_app._spawn_web_message(session, "never mind", None)

    await _open()

    assert session.agent is rig.builds[-1] is not agent


async def test_the_start_session_lookup_keeps_the_wait(rig):
    session = await _waiting_chat(rig)
    agent = session.agent

    window = await _open(
        {"action": "start_session", "session_id": SID, "agent_name": "alpha", "message": "go"}
    )

    assert session.agent is agent and agent._deferred_tool_calls is not None
    assert window.of("auth_required")


# ── AC4: what ends the wait, and what does not ───────────────────────────


async def test_a_chat_another_writer_changed_is_rebuilt_with_no_card(rig):
    session = await _waiting_chat(rig)
    agent = session.agent
    row = await rig.repo.get(SID)
    messages = decode_messages(row.messages) + [Message.user("from the phone")]
    await rig.repo.update(row.model_copy(update={"messages": encode_messages(messages)}))

    window = await _open()

    assert session.agent is not agent and session.agent._deferred_tool_calls is None
    assert not window.of("auth_required")
    watcher = _Watcher()
    add_subscriber(SID, watcher)
    await _sign_in_finishes()
    assert [f for f in watcher.of("done") if f.get("wait_ended")]
    assert not watcher.of("turn_resumed")


async def test_a_rename_of_the_chat_and_of_its_agent_keeps_the_wait(rig):
    session = await _waiting_chat(rig)
    agent = session.agent
    row = await rig.repo.get(SID)
    await rig.repo.update(row.model_copy(update={"title": "Renamed"}))
    # An agent rename re-points the row with its own statement (`SQLiteAgentStore.rename`).
    await rig.conn.execute("UPDATE chat_sessions SET agent_name='beta' WHERE id=?", (SID,))
    await rig.conn.commit()

    (joined,) = (await _open()).of("session_joined")

    assert (joined["title"], joined["agent_name"]) == ("Renamed", "beta")
    assert session.agent is agent and agent._deferred_tool_calls is not None
    watcher = _Watcher()
    add_subscriber(SID, watcher)
    await _sign_in_finishes()
    assert watcher.of("turn_resumed") and not [f for f in watcher.of("done") if f.get("wait_ended")]
    assert (await rig.repo.get(SID)).title == "Renamed"


# ── AC4b: only the two WebSocket lookups keep it ─────────────────────────


class _Request:
    async def json(self) -> dict[str, Any]:
        return {"message": "never mind", "session_id": SID}


@pytest.mark.parametrize("caller", ["routine", "rest"])
async def test_a_routine_and_a_rest_message_rebuild_the_agent(rig, caller):
    session = await _waiting_chat(rig)
    agent = session.agent

    if caller == "routine":
        await web_app._RoutineTurnHost().get_or_restore(SID)
    else:
        rig.replies[:] = [Message.assistant("rest reply")]
        await web_app.chat(_Request())

    assert session.agent is rig.builds[-1] is not agent


# ── AC5: a turn that pauses while a join is under way ────────────────────


@pytest.mark.parametrize("during", ["row_read", "build"])
async def test_a_turn_that_pauses_while_a_join_is_under_way_keeps_its_agent(
    rig, monkeypatch, during
):
    session = await web_app._create_session("alpha", session_id=SID)
    agent = session.agent

    async def turn() -> None:
        await _pause(rig, session)

    if during == "build":
        rig.during_build = turn
    else:
        real_get = rig.repo.get

        async def get_then_pause(session_id):
            row = await real_get(session_id)
            monkeypatch.setattr(rig.repo, "get", real_get)
            await turn()
            return row

        monkeypatch.setattr(rig.repo, "get", get_then_pause)

    builds = len(rig.builds)

    window = await _open()

    assert session.agent is agent and agent._deferred_tool_calls is not None
    assert window.of("auth_required")
    # A row read before the pause is not used at all; a pause during the build is found after it.
    assert len(rig.builds) == builds + (during == "build")


# ── AC7, AC8: the reaper and a delete ────────────────────────────────────


async def test_the_reaper_keeps_a_waiting_chat_for_a_day(rig):
    session = await _waiting_chat(rig)
    other = await web_app._create_session("alpha", session_id="s-idle")

    session.last_activity = other.last_activity = time.monotonic() - 2_000
    assert await web_app._reap_web_sessions_once() == ["s-idle"]
    session.last_activity = time.monotonic() - 23 * 3600
    assert await web_app._reap_web_sessions_once() == []
    session.last_activity = time.monotonic() - 25 * 3600
    assert await web_app._reap_web_sessions_once() == [SID]


async def test_a_sign_in_after_the_waiting_chat_is_deleted_does_nothing(rig):
    session = await _waiting_chat(rig)
    agent = session.agent
    await _open({"action": "delete_session", "session_id": SID})
    unused = len(rig.replies)

    await _sign_in_finishes()

    assert SID not in web_app._sessions and SID not in mcp_oauth_flow._resuming
    assert len(rig.replies) == unused  # the model was not called
    assert agent.messages[-1].tool_result is not None  # nothing ran after the refusal
    with pytest.raises(KeyError):
        await rig.repo.get(SID)
