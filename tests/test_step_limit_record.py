"""The stored step-limit record (sortie 39): the codec field, the mark on the web and resume
settle points, the replayed ``step_limit`` event and the provider requests that never carry it.

The connector path is in ``test_connectors_inbound.py``; the live frames' order is in
``test_step_limit_web.py``.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any
from unittest.mock import AsyncMock

import pytest
from conftest import FakeLLM, StubTool

from tests._schema_template import connect_template_db
from tests.test_agent import AuthRequiredStubTool, _install_auth_required_executor
from the_one.agent.config import AgentConfig
from the_one.agent.core import Agent
from the_one.db.codec import (
    decode_messages,
    encode_messages,
    message_from_dict,
    message_to_dict,
    messages_to_ui_events,
)
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository, SQLiteAgentStore
from the_one.interfaces.web import app as web_app
from the_one.interfaces.web.app import (
    Session,
    _process_and_broadcast,
    _restore_session,
    _resume_paused_session,
    _sessions,
)
from the_one.llm._stop_reason import mark_step_limit
from the_one.llm.anthropic_provider import AnthropicProvider
from the_one.llm.base import OPERATOR_VISIBILITY, Message, ToolCall, ToolResult
from the_one.llm.ollama_provider import OllamaProvider
from the_one.llm.openai_provider import OpenAIProvider
from the_one.tools.base import ToolRegistry

_SID = "sl-record"


# ── AC1: the codec ────────────────────────────────────────────────────────────


def _turn() -> list[Message]:
    return [
        Message.user("go"),
        Message.assistant("", tool_calls=[ToolCall(id="c1", name="tool_a", arguments={})]),
        Message.tool(ToolResult(tool_call_id="c1", content="ok")),
    ]


def test_codec_round_trips_the_step_count() -> None:
    msgs = _turn()
    msgs[-1].step_limit = 20
    assert message_to_dict(msgs[-1])["step_limit"] == 20
    assert decode_messages(encode_messages(msgs))[-1].step_limit == 20


def test_a_message_without_the_record_encodes_as_before() -> None:
    for msg in _turn():
        assert "step_limit" not in message_to_dict(msg)
        assert message_to_dict(message_from_dict(message_to_dict(msg))) == message_to_dict(msg)


@pytest.mark.parametrize("bad", ["20", 20.0, True, False, None, [20], {"steps": 20}])
def test_anything_but_an_int_decodes_to_none(bad: Any) -> None:
    row = message_to_dict(_turn()[-1])
    row["step_limit"] = bad
    assert message_from_dict(row).step_limit is None


def test_mark_step_limit_marks_the_last_message_but_never_a_system_one() -> None:
    msgs = _turn()
    assert mark_step_limit(msgs, 3) is msgs[-1]
    assert [m.step_limit for m in msgs] == [None, None, 3]
    system = [Message.system("s")]
    assert mark_step_limit(system, 3) is None and system[0].step_limit is None
    assert mark_step_limit([], 3) is None


def test_replay_emits_the_event_after_the_marked_messages_own_events() -> None:
    msgs = _turn()
    msgs[-1].step_limit = 2
    msgs.append(Message.user("next"))
    events = messages_to_ui_events(msgs)
    assert [e["type"] for e in events] == [
        "user",
        "tool_call",
        "tool_result",
        "step_limit",
        "user",
    ]
    assert events[3] == {"type": "step_limit", "steps": 2}
    msgs[2].visibility = OPERATOR_VISIBILITY
    assert messages_to_ui_events(msgs)[3]["visibility"] == OPERATOR_VISIBILITY


# ── AC5: no provider request carries the record ───────────────────────────────


def _marked_and_plain() -> tuple[list[Message], list[Message]]:
    """One history with the record on a user, an assistant and a tool message, one without."""

    def build() -> list[Message]:
        msgs = [Message.system("s"), *_turn(), Message.assistant("done"), Message.user("more")]
        for m in msgs:
            m.created_at = None
        return msgs

    marked = build()
    for m in marked[1:]:
        m.step_limit = 7
    return marked, build()


def test_the_anthropic_request_is_the_same_with_and_without_the_record() -> None:
    marked, plain = _marked_and_plain()
    provider = AnthropicProvider(model="claude-sonnet-4-6", api_key="test-key")
    a = provider._build_kwargs(marked, None, 1024)
    assert a == provider._build_kwargs(plain, None, 1024)
    assert "step_limit" not in json.dumps(a, default=str)


def test_the_openai_format_request_is_the_same_with_and_without_the_record() -> None:
    marked, plain = _marked_and_plain()
    provider = OpenAIProvider(model="gpt-4o", api_key="test-key")
    a = [provider._to_api_message(m) for m in marked]
    assert a == [provider._to_api_message(m) for m in plain]
    assert "step_limit" not in json.dumps(a, default=str)


@pytest.mark.parametrize("converter", ["_to_api_message", "_to_native_message"])
def test_the_ollama_requests_are_the_same_with_and_without_the_record(converter: str) -> None:
    marked, plain = _marked_and_plain()
    provider = OllamaProvider(model="m", base_url="http://127.0.0.1:1/v1")
    convert = getattr(provider, converter)
    a = [convert(m) for m in marked]
    assert a == [convert(m) for m in plain]
    assert "step_limit" not in json.dumps(a, default=str)


# ── AC2, AC3, AC4, AC6: the web and resume settle points, against a real database ──


def _call(i: int, name: str = "tool_a") -> Message:
    return Message.assistant("", tool_calls=[ToolCall(id=f"c{i}", name=name, arguments={})])


def _agent(responses: list[Message], max_iterations: int, *tools: Any) -> Agent:
    reg = ToolRegistry()
    for t in tools or (StubTool("tool_a"),):
        reg.register(t)
    return Agent(
        llm=FakeLLM(responses), tools=reg, system_prompt="t", max_iterations=max_iterations
    )


@pytest.fixture
async def repo(tmp_path, monkeypatch):
    conn = await connect_template_db(tmp_path / "steps.db")
    chats = ChatSessionRepository(conn)
    await SQLiteAgentStore(conn).save(AgentConfig(name="agent1"))
    monkeypatch.setattr(web_app, "get_connection", AsyncMock(return_value=conn))
    monkeypatch.setattr(web_app, "_ensure_ollama_model_loaded", AsyncMock(return_value=None))
    _sessions.pop(_SID, None)
    yield chats
    _sessions.pop(_SID, None)
    await conn.close()


@pytest.fixture
def frames(monkeypatch) -> list[dict[str, Any]]:
    sent: list[dict[str, Any]] = []

    async def send(session, payload, exclude=None):  # noqa: ARG001
        sent.append(payload)

    monkeypatch.setattr(web_app, "_send_to_session", send)
    return sent


async def _session(repo, agent: Agent, platform: str | None = None) -> Session:
    await repo.create(ChatSession(id=_SID, agent_name="agent1", platform=platform))
    return Session(id=_SID, agent=agent, created="2026-12-28T00:00:00+00:00", platform=platform)


async def _stored(repo) -> list[Message]:
    return decode_messages((await repo.get(_SID)).messages)


def _marks(msgs: list[Message]) -> list[int]:
    return [i for i, m in enumerate(msgs) if m.step_limit is not None]


def _of_type(events: list[dict[str, Any]], kind: str = "step_limit") -> list[dict[str, Any]]:
    return [e for e in events if e.get("type") == kind]


@pytest.mark.parametrize("platform", [None, "discord"])
async def test_a_web_turn_stores_the_count_and_replays_the_live_frame(
    repo, frames, platform
) -> None:
    session = await _session(repo, _agent([_call(1), _call(2)], 2), platform)
    await _process_and_broadcast(session, "go")

    stored = await _stored(repo)
    assert _marks(stored) == [len(stored) - 1]
    assert stored[-1].step_limit == 2

    replayed = messages_to_ui_events(stored)
    (frame,) = _of_type(frames)
    assert _of_type(replayed) == [frame]
    assert frame.get("visibility") == (OPERATOR_VISIBILITY if platform else None)
    assert [e["type"] for e in replayed][-2:] == ["tool_result", "step_limit"]
    assert _of_type(session.history) == [frame]
    assert session.history[-1] == frame
    assert [f["type"] for f in frames][-2:] == ["step_limit", "done"]


async def test_each_stopped_turn_keeps_its_own_record(repo, frames) -> None:
    agent = _agent([_call(1), _call(2), Message.assistant("fine"), _call(3), _call(4)], 2)
    session = await _session(repo, agent)
    await _process_and_broadcast(session, "one")
    first = _marks(await _stored(repo))
    await _process_and_broadcast(session, "two")
    assert _marks(await _stored(repo)) == first  # a normal turn adds none
    await _process_and_broadcast(session, "three")
    stored = await _stored(repo)
    assert _marks(stored) == [*first, len(stored) - 1]


async def test_a_resumed_turn_with_no_steps_left_stores_the_count(repo, frames) -> None:
    # One deferred call and no steps left: the resume removes the sign-in placeholder before
    # it adds the real result, so the history is no longer than before the resume.
    auth = AuthRequiredStubTool(name="tool_b", auth_required_calls=1)
    agent = _agent([_call(1, "tool_b")], 1, auth)
    _install_auth_required_executor(agent, {"tool_b": auth})
    session = await _session(repo, agent)
    await _process_and_broadcast(session, "go")
    assert _marks(await _stored(repo)) == []  # paused: nothing stored
    before = len(agent.messages)
    frames.clear()

    await _resume_paused_session(session)

    assert len(agent.messages) == before
    stored = await _stored(repo)
    assert _marks(stored) == [len(stored) - 1]
    assert stored[-1].step_limit == 1
    (frame,) = _of_type(frames)
    assert frame == {"type": "step_limit", "steps": 1}
    assert _of_type(session.history) == [frame]


async def test_a_re_paused_resume_stores_nothing(repo, frames) -> None:
    auth = AuthRequiredStubTool(name="tool_b", auth_required_calls=2)
    agent = _agent([_call(1, "tool_b")], 1, auth)
    _install_auth_required_executor(agent, {"tool_b": auth})
    session = await _session(repo, agent)
    await _process_and_broadcast(session, "go")
    await _resume_paused_session(session)
    assert _marks(await _stored(repo)) == []
    assert _of_type(session.history) == []


async def test_a_normal_turn_stores_nothing(repo, frames) -> None:
    session = await _session(repo, _agent([Message.assistant("hi")], 2))
    await _process_and_broadcast(session, "go")
    assert _marks(await _stored(repo)) == []
    assert _of_type(frames) == [] and _of_type(session.history) == []


class _BlockingTool(StubTool):
    def __init__(self) -> None:
        super().__init__("tool_a")
        self.started = asyncio.Event()

    async def execute(self, **kwargs: Any) -> str:
        self.started.set()
        await asyncio.Event().wait()
        return "never"  # pragma: no cover


async def test_a_cancelled_turn_stores_nothing(repo, frames) -> None:
    tool = _BlockingTool()
    agent = _agent([_call(1)], 1, tool)
    agent.messages.extend([Message.user("earlier"), Message.assistant("earlier reply")])
    session = await _session(repo, agent)
    task = asyncio.create_task(_process_and_broadcast(session, "go"))
    await tool.started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    stored = await _stored(repo)
    assert len(stored) > 2 and _marks(stored) == []
    assert _of_type(frames) == [] and _of_type(session.history) == []


async def test_a_failed_turn_stores_nothing(repo, frames) -> None:
    # The second reply is missing, so the model call raises after one tool step.
    agent = _agent([_call(1)], 5)
    agent.messages.extend([Message.user("earlier"), Message.assistant("earlier reply")])
    session = await _session(repo, agent)
    await _process_and_broadcast(session, "go")
    assert any(f["type"] == "system" for f in frames)
    stored = await _stored(repo)
    assert len(stored) > 2 and _marks(stored) == []
    assert _of_type(frames) == [] and _of_type(session.history) == []


async def test_a_restart_replays_the_record(repo, frames, monkeypatch) -> None:
    session = await _session(repo, _agent([_call(1), _call(2)], 2))
    await _process_and_broadcast(session, "go")
    assert _SID not in _sessions  # an empty session cache, as after an app restart

    factory = AsyncMock()
    factory.create = AsyncMock(return_value=_agent([], 2))
    monkeypatch.setattr(web_app, "_get_factory", lambda: factory)
    restored = await _restore_session(_SID)

    assert restored.session is not None and restored.session is not session
    assert _of_type(restored.session.history) == [{"type": "step_limit", "steps": 2}]
    assert restored.session.history[-1]["type"] == "step_limit"
