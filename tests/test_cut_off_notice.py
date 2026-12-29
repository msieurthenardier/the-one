"""Sortie 30 leg 2: the ``cut_off`` event (codec, live settle send, REST, ``turn_cut_off``)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from conftest import FakeLLM, StubTool

from tests.test_agent import AuthRequiredStubTool, _install_auth_required_executor
from the_one.agent.core import Agent
from the_one.db.codec import cut_off_event, messages_to_ui_events
from the_one.interfaces.web import app as web_app
from the_one.interfaces.web.app import Session, _process_and_broadcast, _resume_paused_session
from the_one.llm._stop_reason import turn_cut_off
from the_one.llm.base import Message, TokenUsage, ToolCall
from the_one.tools.base import ToolRegistry


def _cut(text: str = "part", tokens: int | None = 16384, reason: str = "max_tokens") -> Message:
    usage = TokenUsage(input_tokens=10, output_tokens=tokens) if tokens is not None else None
    return Message.assistant(text, usage=usage, stop_reason=reason)


def _call(i: int, name: str = "tool_a") -> Message:
    return Message.assistant("", tool_calls=[ToolCall(id=f"c{i}", name=name, arguments={})])


# ── the event and the replay projection (AC1) ─────────────────────────────


def test_cut_off_event_payload():
    assert cut_off_event(_cut()) == {
        "type": "cut_off",
        "reason": "max_tokens",
        "output_tokens": 16384,
    }
    assert cut_off_event(_cut(tokens=None, reason="context_window")) == {
        "type": "cut_off",
        "reason": "context_window",
        "output_tokens": None,
    }


def test_cut_off_event_carries_visibility_only_when_set():
    msg = _cut()
    msg.visibility = "operator"
    assert cut_off_event(msg)["visibility"] == "operator"
    assert "visibility" not in cut_off_event(_cut())


def test_replay_emits_the_event_right_after_the_reply_events_and_nowhere_else():
    thinking_only = Message.assistant(
        "", stop_reason="max_tokens", usage=TokenUsage(input_tokens=1, output_tokens=5)
    )
    events = messages_to_ui_events(
        [Message.user("hi"), _cut("part"), Message.user("again"), Message.assistant("fine")]
    )
    assert [e["type"] for e in events] == ["user", "assistant", "cut_off", "user", "assistant"]
    assert events[2] == cut_off_event(_cut("part"))
    only = messages_to_ui_events([Message.user("hi"), thinking_only])
    assert [e["type"] for e in only] == ["user", "cut_off"]


def test_replay_of_a_legacy_history_is_unchanged():
    msgs = [Message.user("hi"), _call(1), Message.assistant("done")]
    assert [e["type"] for e in messages_to_ui_events(msgs)] == ["user", "tool_call", "assistant"]


def test_replay_ignores_a_stop_reason_on_a_tool_call_message():
    msg = Message.assistant(
        "", tool_calls=[ToolCall(id="c", name="t", arguments={})], stop_reason="max_tokens"
    )
    assert "cut_off" not in [e["type"] for e in messages_to_ui_events([msg])]


def test_turn_cut_off_returns_the_final_reply_only():
    final = _cut("final")
    with_calls = Message.assistant(
        "x", tool_calls=[ToolCall(id="c", name="t", arguments={})], stop_reason="max_tokens"
    )
    msgs = [Message.user("go"), with_calls, Message.assistant("fine")]
    assert turn_cut_off(msgs, 0) is None
    assert turn_cut_off([Message.user("go"), with_calls, final], 0) is final
    # an earlier turn's cut-off is outside the slice
    assert turn_cut_off([_cut("old"), Message.user("go")], 1) is None
    assert turn_cut_off([], 0) is None


# ── the web turn paths (AC2, AC3) ─────────────────────────────────────────


def _agent(responses: list[Message], max_iterations: int = 5, *tools: Any) -> Agent:
    reg = ToolRegistry()
    for t in tools or (StubTool("tool_a"),):
        reg.register(t)
    return Agent(
        llm=FakeLLM(responses), tools=reg, system_prompt="t", max_iterations=max_iterations
    )


@pytest.fixture
def sink(monkeypatch) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(web_app, "_ensure_ollama_model_loaded", AsyncMock(return_value=None))

    async def save(session):  # noqa: ARG001
        events.append(("save", {}))

    async def send(session, payload, exclude=None):  # noqa: ARG001
        events.append(("send", payload))

    monkeypatch.setattr(web_app, "_save_session_to_db", save)
    monkeypatch.setattr(web_app, "_send_to_session", send)
    return events


def _types(events) -> list[str]:
    return [p["type"] if k == "send" else "<save>" for k, p in events]


def _session(agent: Agent) -> Session:
    return Session(id="co-1", agent=agent, created="2026-10-27T00:00:00+00:00")


def _frames(events, kind: str = "cut_off") -> list[dict[str, Any]]:
    return [p for k, p in events if k == "send" and p["type"] == kind]


async def test_settle_sends_cut_off_immediately_before_done(sink) -> None:
    session = _session(_agent([_cut()]))
    info: dict[str, Any] = {}
    await _process_and_broadcast(session, "go", turn_info=info)
    assert _types(sink)[-2:] == ["cut_off", "done"]
    assert _types(sink).index("<save>") < _types(sink).index("cut_off")
    assert _frames(sink) == [cut_off_event(session.agent.messages[-1])]
    assert info["cut_off"] == "max_tokens"


async def test_cut_off_is_broadcast_only(sink) -> None:
    session = _session(_agent([_cut()]))
    await _process_and_broadcast(session, "go")
    assert all(e.get("type") != "cut_off" for e in session.history)


async def test_connector_session_event_carries_the_final_visibility(sink) -> None:
    session = _session(_agent([_cut()]))
    session.platform = "discord"
    await _process_and_broadcast(session, "go")
    (frame,) = _frames(sink)
    assert frame["visibility"] == session.agent.messages[-1].visibility
    assert frame == cut_off_event(session.agent.messages[-1])


async def test_normal_turn_sends_no_cut_off(sink) -> None:
    session = _session(_agent([Message.assistant("hi")]))
    info: dict[str, Any] = {}
    await _process_and_broadcast(session, "go", turn_info=info)
    assert "cut_off" not in _types(sink)
    assert info["cut_off"] is None


async def test_errored_turn_sends_no_cut_off_and_never_the_previous_one(sink) -> None:
    agent = _agent([_cut()])
    session = _session(agent)
    await _process_and_broadcast(session, "first")
    sink.clear()

    async def boom(*a, **k):
        raise RuntimeError("provider down")
        yield  # pragma: no cover

    agent.step = boom  # type: ignore[method-assign]
    info: dict[str, Any] = {}
    await _process_and_broadcast(session, "second", turn_info=info)
    assert "cut_off" not in _types(sink)
    assert info["cut_off"] is None


async def test_a_cut_off_reply_with_tool_calls_that_continued_sends_none(sink) -> None:
    mid = Message.assistant(
        "x",
        tool_calls=[ToolCall(id="c1", name="tool_a", arguments={})],
        stop_reason="max_tokens",
    )
    session = _session(_agent([mid, Message.assistant("all done")]))
    await _process_and_broadcast(session, "go")
    assert "cut_off" not in _types(sink)


async def test_a_step_limit_turn_sends_no_cut_off(sink) -> None:
    session = _session(_agent([_call(1), _call(2)], 2))
    await _process_and_broadcast(session, "go")
    assert "cut_off" not in _types(sink)


async def test_resume_settle_sends_cut_off_before_done_with_the_stored_visibility(sink) -> None:
    auth = AuthRequiredStubTool(name="tool_b", auth_required_calls=1)
    agent = _agent([_call(1, "tool_b"), _cut("after login")], 5, auth)
    _install_auth_required_executor(agent, {"tool_b": auth})
    session = _session(agent)
    session.platform = "discord"
    await _process_and_broadcast(session, "go")
    assert "done" not in _types(sink)
    sink.clear()
    await _resume_paused_session(session)
    types = _types(sink)
    assert types.index("cut_off") == types.index("done") - 1
    (frame,) = _frames(sink)
    # Sortie 40 DD5: the resume tags before it sends, as an ordinary turn does.
    assert frame == {
        "type": "cut_off",
        "reason": "max_tokens",
        "output_tokens": 16384,
        "visibility": "operator",
    }


async def test_re_paused_resume_sends_no_cut_off(sink) -> None:
    auth = AuthRequiredStubTool(name="tool_b", auth_required_calls=2)
    agent = _agent([_call(1, "tool_b"), _cut()], 5, auth)
    _install_auth_required_executor(agent, {"tool_b": auth})
    session = _session(agent)
    await _process_and_broadcast(session, "go")
    sink.clear()
    await _resume_paused_session(session)
    assert "cut_off" not in _types(sink)


class _Req:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._p = payload

    async def json(self) -> dict[str, Any]:
        return self._p


async def test_rest_chat_result_carries_the_reason(sink, monkeypatch) -> None:
    session = _session(_agent([_cut(reason="context_window")]))
    monkeypatch.setattr(web_app, "_create_session", AsyncMock(return_value=session))
    result = await web_app.chat(_Req({"message": "go"}))  # type: ignore[arg-type]
    assert result["cut_off"] == "context_window"


async def test_rest_chat_result_has_no_key_otherwise(sink, monkeypatch) -> None:
    session = _session(_agent([Message.assistant("hi")]))
    monkeypatch.setattr(web_app, "_create_session", AsyncMock(return_value=session))
    result = await web_app.chat(_Req({"message": "go"}))  # type: ignore[arg-type]
    assert "cut_off" not in result
