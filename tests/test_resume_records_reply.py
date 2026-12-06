"""The MCP sign-in resume records the reply it finishes (Mission 38 F1, DD2).

The resume runs outside ``track_turn``, so ``_resume_paused_session`` records on its own: once on
success, once on error, never when it re-pauses and never for a connector chat.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock, patch

import pytest

from tests._schema_template import connect_template_db
from the_one.agent.config import AgentConfig
from the_one.db import _session_changes
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository, SQLiteAgentStore
from the_one.interfaces.web import app as web_app
from the_one.interfaces.web.app import Session, _resume_paused_session
from the_one.llm.base import Message, ToolCall, ToolResult


@pytest.fixture
async def conn(tmp_path):
    c = await connect_template_db(tmp_path / "resume.db")
    await SQLiteAgentStore(c).save(AgentConfig(name="agent1"))
    yield c
    await c.close()


class _Agent:
    max_iterations = 20
    stopped_at_step_limit = False

    def __init__(self, messages: list[Message], raises: bool = False) -> None:
        self._deferred_tool_calls = [ToolCall(id="tc1", name="t", arguments={})]
        self._resume_messages = messages
        self._raises = raises
        self.messages: list[Message] = []

        class _LLM:
            max_context_tokens = 128_000

        self.llm = _LLM()

    async def resume_after_auth(self) -> AsyncIterator[Message]:
        for m in self._resume_messages:
            yield m
        if self._raises:
            raise RuntimeError("boom")


def _pause_message() -> Message:
    return Message.tool(
        ToolResult(tool_call_id="tc1", content="sign in", metadata={"is_auth_required": True})
    )


async def _resume(conn, agent: _Agent, monkeypatch, *, platform=None) -> tuple[int, int]:
    sid = "s-resume"
    await ChatSessionRepository(conn).create(
        ChatSession(id=sid, agent_name="agent1", platform=platform)
    )
    session = Session(id=sid, agent=agent, created="2026-06-20T00:00:00+00:00")  # type: ignore[arg-type]
    session.platform = platform
    monkeypatch.setattr(web_app, "_ensure_ollama_model_loaded", AsyncMock(return_value=None))
    monkeypatch.setattr(web_app, "_save_session_to_db", AsyncMock(return_value=None))
    monkeypatch.setattr(web_app, "_send_to_session", AsyncMock(return_value=None))
    with patch("the_one.interfaces.web.app.get_connection", return_value=conn):
        await _resume_paused_session(session)
    row = await ChatSessionRepository(conn).get(sid)
    return row.reply_seq, row.read_seq


@pytest.fixture(autouse=True)
def _no_listeners():
    _session_changes.clear_for_test()
    yield
    _session_changes.clear_for_test()


async def test_a_resume_that_completes_records_once(conn, monkeypatch) -> None:
    agent = _Agent([Message.assistant("resumed")])
    assert await _resume(conn, agent, monkeypatch) == (1, 0)


async def test_a_resume_that_errors_records_once(conn, monkeypatch) -> None:
    agent = _Agent([], raises=True)
    assert await _resume(conn, agent, monkeypatch) == (1, 0)


async def test_a_re_paused_resume_records_nothing(conn, monkeypatch) -> None:
    agent = _Agent([_pause_message()])
    assert await _resume(conn, agent, monkeypatch) == (0, 0)


async def test_a_connector_chat_resume_records_nothing(conn, monkeypatch) -> None:
    agent = _Agent([Message.assistant("resumed")])
    assert await _resume(conn, agent, monkeypatch, platform="discord") == (0, 0)
