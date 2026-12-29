"""A join while a sign-in resume runs keeps the cached session (squawk 0568).

Since sortie 40 the resume is a registered turn under the chat's lock, so ``_restore_session``
sees it as any turn; before that it had to look at ``mcp_oauth_flow._resuming``.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from conftest import FakeLLM, StubTool

from tests._schema_template import connect_template_db
from the_one.agent.core import Agent
from the_one.db.codec import decode_messages
from the_one.db.repositories import ChatSessionRepository
from the_one.interfaces.web import app as web_app
from the_one.interfaces.web import mcp_oauth_flow
from the_one.llm.base import Message, ToolCall
from the_one.mcp.errors import MCPAuthRequired
from the_one.tools.base import ToolRegistry

SID = "s-join-resume"


class _SignInTool(StubTool):
    """Refuses with "sign in" until the sign-in is done."""

    signed_in = False

    async def execute(self, **kwargs):
        if not self.signed_in:
            raise MCPAuthRequired("src1")
        return "signed-in result"


class _HeldLLM(FakeLLM):
    """Holds the resumed turn's model call until the test lets it go."""

    def __init__(self, responses, rig) -> None:
        super().__init__(responses)
        self.rig = rig

    async def complete(self, *args, **kwargs):
        if len(self.calls) == 1:
            self.rig.held.set()
            await self.rig.release.wait()
        return await super().complete(*args, **kwargs)


@pytest.fixture
async def rig(tmp_path, monkeypatch):
    conn = await connect_template_db(tmp_path / "join.db")
    tool = _SignInTool(name="connect")
    state = SimpleNamespace(
        tool=tool,
        held=asyncio.Event(),
        release=asyncio.Event(),
        builds=[],
        during_build=None,
        repo=ChatSessionRepository(conn),
    )

    async def create(name="alpha"):
        if state.during_build is not None:
            await state.during_build()
        tools = ToolRegistry()
        tools.register(tool)
        replies = [
            Message.assistant("", tool_calls=[ToolCall(id="tc1", name="connect", arguments={})]),
            Message.assistant("all done"),
        ]
        agent = Agent(llm=_HeldLLM(replies, state), tools=tools, system_prompt="sys")
        state.builds.append(agent)
        return agent

    async def chat_repo():
        return state.repo

    monkeypatch.setattr(web_app, "_sessions", {})
    monkeypatch.setattr(web_app, "_chat_repo", chat_repo)
    monkeypatch.setattr(web_app, "_get_factory", lambda: SimpleNamespace(create=create))
    monkeypatch.setattr(web_app, "get_connection", AsyncMock(return_value=conn))
    monkeypatch.setattr(web_app, "_ensure_ollama_model_loaded", AsyncMock(return_value=None))
    yield state
    state.release.set()
    await _resume_finished()
    await conn.close()


async def _paused_chat(rig):
    """A stored chat paused for a sign-in that has just been completed."""
    session = await web_app._create_session("alpha", session_id=SID)
    await web_app._process_and_broadcast(session, "go")
    assert session.agent._deferred_tool_calls is not None
    rig.tool.signed_in = True
    return session


async def _start_resume(rig, session):
    mcp_oauth_flow._schedule_resume(SID, session)
    await asyncio.wait_for(rig.held.wait(), 5)


async def _resume_finished():
    async def drained():
        while SID in mcp_oauth_flow._resuming:
            await asyncio.sleep(0.01)

    await asyncio.wait_for(drained(), 5)


def _results(events):
    return [e["content"] for e in events if e["type"] == "tool_result"]


async def _stored_replies(rig):
    row = await rig.repo.get(SID)
    return [m.content for m in decode_messages(row.messages) if m.content]


async def test_a_join_during_a_resume_loses_nothing(rig):
    session = await _paused_chat(rig)
    agent = session.agent
    await _start_resume(rig, session)

    joined = await web_app._restore_session(SID)
    sent = _results(joined.session.history)  # what was already sent

    rig.release.set()
    await _resume_finished()
    assert "all done" in await _stored_replies(rig)
    assert sent == ["signed-in result"]
    assert joined.session is session
    assert session.agent is agent
    assert len(rig.builds) == 1  # no rebuild was even started
    later = await web_app._restore_session(SID)
    assert [e["content"] for e in later.session.history if e["type"] == "assistant"] == ["all done"]
    assert _results(later.session.history) == ["signed-in result"]


async def test_a_resume_that_starts_while_the_join_builds_keeps_its_agent(rig):
    session = await _paused_chat(rig)
    agent = session.agent

    async def resume_starts():
        rig.during_build = None
        await _start_resume(rig, session)

    rig.during_build = resume_starts
    # A join of a waiting chat builds nothing (sortie 40 leg 2); a lookup that does not keep
    # the wait (a routine, REST) still builds, and a resume can start under it.
    joined = await web_app._restore_session(SID)

    assert joined.session.agent is agent
    rig.release.set()
    await _resume_finished()
    assert "all done" in await _stored_replies(rig)


async def test_the_join_after_a_resume_rebuilds_the_agent(rig):
    session = await _paused_chat(rig)
    agent = session.agent
    await _start_resume(rig, session)
    rig.release.set()
    await _resume_finished()

    joined = await web_app._restore_session(SID, keep_wait=True)

    assert joined.session is session
    assert session.agent is rig.builds[-1] is not agent
