"""A sign-in resume runs as a turn (sortie 40 leg 1).

Everything goes through the real ``_schedule_resume``, ``track_turn``, ``Agent``, database and
subscriber registry. The gates below only hold a real call at a point where Stop or another
message arrives. A connector turn is stood in for by what ``dispatch_inbound`` does to a chat:
take its lock with ``track_turn`` and rewrite the stored row.
"""

from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from conftest import FakeLLM, StubTool

from tests._schema_template import connect_template_db
from the_one.agent.core import Agent
from the_one.db.codec import decode_messages, encode_messages
from the_one.db.repositories import ChatSessionRepository
from the_one.interfaces.web import _resume, mcp_oauth_flow
from the_one.interfaces.web import app as web_app
from the_one.llm.base import OPERATOR_VISIBILITY, Message, Role, ThinkingBlock, ToolCall
from the_one.mcp.errors import MCPAuthRequired
from the_one.sessions import (
    add_subscriber,
    is_session_busy,
    is_session_processing,
    remove_subscriber,
    session_locks,
    track_turn,
)
from the_one.tools.base import ToolRegistry

SID = "s-resume-turn"
SEND = "send_to_platform_channel"


class Gate:
    """Holds the first caller of :meth:`pass_` once armed."""

    def __init__(self) -> None:
        self.armed = False
        self.reached = asyncio.Event()
        self.release = asyncio.Event()

    async def pass_(self) -> None:
        if self.armed:
            self.armed = False
            self.reached.set()
            await self.release.wait()

    async def wait(self) -> None:
        await asyncio.wait_for(self.reached.wait(), 5)


class _SignInTool(StubTool):
    """Refuses with "sign in" until the sign-in is done."""

    signed_in = False

    async def execute(self, **kwargs):
        self.calls.append(kwargs)
        if not self.signed_in:
            raise MCPAuthRequired("src1")
        return "signed-in result"


class _OtherTool(StubTool):
    gate: Gate
    refuses = False

    async def execute(self, **kwargs):
        self.calls.append(kwargs)
        await self.gate.pass_()
        if self.refuses:
            raise MCPAuthRequired("src2")
        return "[platform-send-ok] sent" if self.name == SEND else "second result"


class _LLM(FakeLLM):
    def __init__(self, rig) -> None:
        super().__init__([])
        self.rig = rig

    async def complete(self, *args, **kwargs):
        await self.rig.llm_gate.pass_()
        if self.rig.llm_error:
            raise RuntimeError("model is down")
        self.responses = self.rig.replies
        return await super().complete(*args, **kwargs)


class _Socket:
    def __init__(self, rig) -> None:
        self.rig = rig

    async def send_json(self, frame: dict[str, Any]) -> None:
        self.rig.frames.append(frame)
        self.rig.log.append(frame["type"])
        if self.rig.on_frame is not None:
            await self.rig.on_frame(frame)


@pytest.fixture
async def rig(tmp_path, monkeypatch):
    conn = await connect_template_db(tmp_path / "resume.db")
    state = SimpleNamespace(
        repo=ChatSessionRepository(conn),
        llm_gate=Gate(),
        tool_gate=Gate(),
        model_gate=Gate(),
        save_gate=Gate(),
        llm_error=False,
        on_frame=None,
        frames=[],
        log=[],
        replies=[],
        builds=[],
    )
    connect = _SignInTool(name="connect")
    other = _OtherTool(name="other")
    send = _OtherTool(name=SEND)
    other.gate = send.gate = state.tool_gate
    state.connect, state.other, state.send = connect, other, send

    async def create(name="alpha"):
        tools = ToolRegistry()
        for tool in (connect, other, send):
            tools.register(tool)
        agent = Agent(llm=_LLM(state), tools=tools, system_prompt="sys")
        state.builds.append(agent)
        return agent

    async def chat_repo():
        return state.repo

    async def load_model(session) -> None:
        await state.model_gate.pass_()

    real_save = web_app._save_session_to_db

    async def save(session) -> None:
        await state.save_gate.pass_()
        await real_save(session)
        state.log.append("saved")

    monkeypatch.setattr(web_app, "_sessions", {})
    monkeypatch.setattr(web_app, "_chat_repo", chat_repo)
    monkeypatch.setattr(web_app, "_get_factory", lambda: SimpleNamespace(create=create))
    monkeypatch.setattr(web_app, "get_connection", AsyncMock(return_value=conn))
    monkeypatch.setattr(web_app, "_ensure_ollama_model_loaded", load_model)
    monkeypatch.setattr(web_app, "_save_session_to_db", save)
    socket = _Socket(state)
    add_subscriber(SID, socket)
    session_locks.pop(SID, None)
    yield state
    for gate in (state.llm_gate, state.tool_gate, state.model_gate, state.save_gate):
        gate.armed = False
        gate.release.set()
    await _finished()
    remove_subscriber(SID, socket)
    session_locks.pop(SID, None)
    await conn.close()


async def _finished() -> None:
    """Every turn, resume and stop-save spawned for the chat has ended."""

    async def drain():
        while True:
            tasks = [t for t in web_app._inflight_resume_tasks | web_app._inflight_tasks]
            if not tasks:
                return
            await asyncio.wait(tasks)
            await asyncio.sleep(0)

    await asyncio.wait_for(drain(), 5)


def _calls(*names: str) -> Message:
    return Message.assistant(
        "", tool_calls=[ToolCall(id=f"tc-{n}", name=n, arguments={}) for n in names]
    )


async def _paused(rig, *names: str, platform: str | None = None):
    """A stored chat paused for a sign-in that has just been completed."""
    session = await web_app._create_session("alpha", session_id=SID)
    session.platform = platform
    rig.replies[:] = [_calls(*(names or ("connect",))), Message.assistant("all done")]
    await web_app._process_and_broadcast(session, "go")
    assert session.agent._deferred_tool_calls is not None
    rig.connect.signed_in = True
    rig.frames.clear()
    rig.log.clear()
    return session


def _sign_in_done(session) -> None:
    mcp_oauth_flow._schedule_resume(SID, session)


def _of(rig, type_: str) -> list[dict[str, Any]]:
    return [f for f in rig.frames if f["type"] == type_]


async def _stored(rig) -> list[Message]:
    return decode_messages((await rig.repo.get(SID)).messages)


def _assert_one_result_per_call_in_order(messages: list[Message]) -> None:
    """Every assistant tool call is followed at once by exactly its results, in call order."""
    for i, msg in enumerate(messages):
        if msg.role == Role.ASSISTANT and msg.tool_calls:
            ids = [tc.id for tc in msg.tool_calls]
            got = [m.tool_result.tool_call_id for m in messages[i + 1 : i + 1 + len(ids)]]
            assert got == ids
    results = [m.tool_result.tool_call_id for m in messages if m.role == Role.TOOL]
    assert len(results) == len(set(results))


async def _other_writer(rig, text: str, hold: Gate | None = None) -> None:
    """What a connector turn does to the chat: lock, then rewrite the stored row."""
    async with track_turn(SID, record_reply=False):
        if hold is not None:
            await hold.pass_()
        row = await rig.repo.get(SID)
        messages = decode_messages(row.messages)
        messages += [Message.user(text, peer_name="peer"), Message.assistant("to the peer")]
        await rig.repo.update(row.model_copy(update={"messages": encode_messages(messages)}))


# ── AC1, AC12: the claim and the registration ────────────────────────────


async def test_two_sign_ins_start_one_resume_registered_before_it_runs(rig):
    session = await _paused(rig)
    _sign_in_done(session)
    _sign_in_done(session)

    assert is_session_busy(SID) and not is_session_processing(SID)
    assert len(web_app._session_inflight[SID]) == 1
    session.last_activity = time.monotonic() - 10_000
    socket = next(iter(web_app.subscribers_for(SID)))
    remove_subscriber(SID, socket)
    assert await web_app._reap_web_sessions_once() == []  # scheduled, no lock yet
    add_subscriber(SID, socket)
    rig.llm_gate.armed = True
    await rig.llm_gate.wait()
    assert is_session_processing(SID)
    assert time.monotonic() - session.last_activity < 60
    rig.llm_gate.release.set()
    await _finished()
    assert len(rig.connect.calls) == 2  # the refused one and one resume
    assert len(_of(rig, "done")) == 1
    assert SID not in mcp_oauth_flow._resuming


async def test_a_second_pause_is_claimed_while_the_first_resume_finishes(rig):
    session = await _paused(rig)
    rig.replies[:] = [_calls("other"), Message.assistant("after both")]
    rig.other.refuses = True
    rig.save_gate.armed = True  # the first resume re-paused and is saving
    _sign_in_done(session)
    await rig.save_gate.wait()
    second = session.agent._deferred_tool_calls
    assert second is not None
    rig.other.refuses = False

    _sign_in_done(session)

    assert mcp_oauth_flow._resuming[SID] is second
    rig.save_gate.release.set()
    await _finished()
    assert (await _stored(rig))[-1].content == "after both"
    assert len(_of(rig, "done")) == 1
    assert SID not in mcp_oauth_flow._resuming


# ── AC2: other messages wait ─────────────────────────────────────────────


@pytest.mark.parametrize("writer", ["web", "connector"])
async def test_a_message_during_the_resume_runs_after_it(rig, writer):
    session = await _paused(rig, "connect", "other")
    rig.llm_gate.armed = True
    _sign_in_done(session)
    await rig.llm_gate.wait()
    if writer == "web":
        rig.replies.append(Message.assistant("second reply"))
        task = web_app._spawn_web_message(session, "and then", None)
    else:
        task = asyncio.create_task(_other_writer(rig, "and then"))
    await asyncio.wait_for(_queued_on_the_lock(), 5)
    assert not task.done()

    rig.llm_gate.release.set()
    await task
    await _finished()

    messages = await _stored(rig)
    _assert_one_result_per_call_in_order(messages)
    texts = [m.content for m in messages if m.role in (Role.USER, Role.ASSISTANT) and m.content]
    assert texts[:3] == ["go", "all done", "and then"]
    assert not _of(rig, "system")


# ── AC3: Stop ────────────────────────────────────────────────────────────


async def _queued_on_the_lock() -> None:
    while not session_locks[SID]._waiters:
        await asyncio.sleep(0)


async def _stop_at(rig, session, point: str) -> None:
    """Bring the resume to ``point``, press Stop, and let everything end."""
    other_turn = None
    held = Gate()
    if point == "waiting":
        pass
    elif point == "lock":
        held.armed = True
        other_turn = asyncio.create_task(_other_writer(rig, "peer says", held))
        await held.wait()
    if point != "waiting":
        gate = {
            "before": rig.model_gate,
            "during": rig.tool_gate,
            "save": rig.save_gate,
        }.get(point)
        if gate is not None:
            gate.armed = True
        _sign_in_done(session)
        if gate is not None:
            await gate.wait()
        elif point == "lock":
            await asyncio.wait_for(_queued_on_the_lock(), 5)
        elif point == "after":

            async def stop_after_done(frame):
                if frame["type"] == "done":
                    rig.on_frame = None
                    for task in web_app._session_inflight[SID]:
                        asyncio.get_running_loop().call_soon(task.cancel)

            rig.on_frame = stop_after_done
            await _finished()
            return
    await _resume.stop_chat(session)
    held.release.set()
    if other_turn is not None:
        await other_turn
    await _finished()


@pytest.mark.parametrize("point", ["not_started", "lock", "before", "during", "save", "waiting"])
async def test_stop_ends_the_wait_with_one_cancelled(rig, point):
    session = await _paused(rig, "connect", "other")
    agent = session.agent

    await _stop_at(rig, session, point)

    assert len(_of(rig, "cancelled")) == 1
    assert not _of(rig, "done")
    assert agent._deferred_tool_calls is None
    assert SID not in mcp_oauth_flow._resuming
    answered = {m.tool_result.tool_call_id for m in agent.messages if m.role == Role.TOOL}
    assert {"tc-connect", "tc-other"} <= answered
    if point in ("during", "save"):  # finished work is kept
        stored = [m.content for m in await _stored(rig) if m.role == Role.TOOL]
        assert "signed-in result" in stored
    if point == "lock":  # the other turn's messages are not written over
        assert "peer says" in [m.content for m in await _stored(rig)]
    socket = _Socket(rig)
    rig.frames.clear()
    joined = await web_app._restore_session(SID)
    await web_app._send_pause_snapshot_if_needed(joined.session, socket)
    assert not _of(rig, "auth_required")


async def test_stop_on_a_waiting_chat_does_not_write_over_a_connector_turn(rig):
    session = await _paused(rig)
    await _other_writer(rig, "peer says")

    await _resume.stop_chat(session)
    await _finished()

    assert "peer says" in [m.content for m in await _stored(rig)]
    assert len(_of(rig, "cancelled")) == 1


def _assert_stopped_once(rig, session) -> None:
    assert len(_of(rig, "cancelled")) == 1
    assert not _of(rig, "done")
    assert session.agent._deferred_tool_calls is None
    assert not is_session_busy(SID)


@pytest.mark.parametrize("point", ["before", "during"])
async def test_a_second_stop_cannot_interrupt_the_first(rig, point):
    """Leg 01 review: the second cancel lands in the stop's own save."""
    session = await _paused(rig, "connect", "other")
    gate = rig.model_gate if point == "before" else rig.tool_gate
    gate.armed = True
    _sign_in_done(session)
    await gate.wait()
    rig.save_gate.armed = True  # the save the first Stop makes
    await _resume.stop_chat(session)
    await rig.save_gate.wait()

    await _resume.stop_chat(session)
    await asyncio.sleep(0)
    rig.save_gate.release.set()
    await _finished()

    _assert_stopped_once(rig, session)
    stored = await _stored(rig)
    _assert_one_result_per_call_in_order(stored)
    if point == "during":
        assert "signed-in result" in [m.content for m in stored if m.role == Role.TOOL]


async def test_two_stops_while_the_pausing_turn_is_in_its_loop(rig):
    """The turn answers under the second Stop's token, so the first must not answer again."""
    card = Gate()
    card.armed = True

    async def hold_the_card(frame):
        if frame["type"] == "auth_required":
            rig.on_frame = None
            await card.pass_()

    session = await web_app._create_session("alpha", session_id=SID)
    rig.replies[:] = [_calls("connect")]
    rig.on_frame = hold_the_card
    web_app._spawn_web_message(session, "go", None)
    await card.wait()

    await _resume.stop_chat(session)
    await _resume.stop_chat(session)
    await _finished()

    _assert_stopped_once(rig, session)


@pytest.mark.parametrize("point", ["lock", "during", "waiting", "tail"])
async def test_two_stops_at_once_send_one_cancelled(rig, point):
    # Not for a task that has not started: each ``cancel`` is answered there, the socket's
    # contract of at most one ``cancelled`` per ``cancel``.
    held = Gate()
    other_turn = None
    if point == "tail":  # the pausing turn is still saving
        session = await web_app._create_session("alpha", session_id=SID)
        rig.replies[:] = [_calls("connect")]
        rig.save_gate.armed = True
        web_app._spawn_web_message(session, "go", None)
        await rig.save_gate.wait()
    else:
        session = await _paused(rig, "connect", "other")
        if point == "lock":
            held.armed = True
            other_turn = asyncio.create_task(_other_writer(rig, "peer says", held))
            await held.wait()
        if point == "during":
            rig.tool_gate.armed = True
        if point != "waiting":
            _sign_in_done(session)
        if point == "lock":
            await asyncio.wait_for(_queued_on_the_lock(), 5)
        if point == "during":
            await rig.tool_gate.wait()

    await _resume.stop_chat(session)
    await _resume.stop_chat(session)
    held.release.set()
    if other_turn is not None:
        await other_turn
    await _finished()

    _assert_stopped_once(rig, session)


@pytest.mark.parametrize("state", ["waiting", "tail"])
async def test_a_second_stop_while_a_waiting_chat_is_saved_sends_nothing_more(rig, state):
    if state == "waiting":
        session = await _paused(rig)
        rig.save_gate.armed = True
    else:
        session = await web_app._create_session("alpha", session_id=SID)
        rig.replies[:] = [_calls("connect")]
        rig.save_gate.armed = True
        web_app._spawn_web_message(session, "go", None)
        await rig.save_gate.wait()  # the pausing turn's own save
        rig.save_gate = stop_save = Gate()
        stop_save.armed = True
    await _resume.stop_chat(session)
    await rig.save_gate.wait()  # the save that ends the wait

    await _resume.stop_chat(session)
    rig.save_gate.release.set()
    await _finished()

    _assert_stopped_once(rig, session)


async def test_stop_on_a_waiting_chat_answers_before_a_connector_turn_ends(rig):
    session = await _paused(rig)
    held = Gate()
    held.armed = True
    other = asyncio.create_task(_other_writer(rig, "peer says", held))
    await held.wait()

    await _resume.stop_chat(session)

    assert len(_of(rig, "cancelled")) == 1  # not once the connector turn lets go
    held.release.set()
    await other
    await _finished()
    assert len(_of(rig, "cancelled")) == 1
    assert "peer says" in [m.content for m in await _stored(rig)]


async def test_a_web_message_right_behind_a_stop_runs_after_it(rig):
    session = await _paused(rig, "connect", "other")
    rig.replies[:] = [Message.assistant("next reply")]

    await _resume.stop_chat(session)
    task = web_app._spawn_web_message(session, "next", None)
    await task
    await _finished()

    assert rig.log.index("cancelled") < rig.log.index("done")
    assert len(_of(rig, "cancelled")) == 1 and len(_of(rig, "done")) == 1
    stored = await _stored(rig)
    _assert_one_result_per_call_in_order(stored)
    assert [m.content for m in stored][-2:] == ["next", "next reply"]
    assert len(rig.connect.calls) == 1


@pytest.mark.parametrize("end", ["stop", "failure"])
async def test_a_connector_resume_cut_short_stays_operator_only(rig, end):
    """Leg 01 review: a ``continue`` result is never yielded, so only the turn's own start
    reaches it."""
    session = await _paused(rig, platform="discord")
    rig.replies[:] = [_calls("continue"), _calls("other"), Message.assistant("never")]
    start = next(i for i, m in enumerate(session.agent.messages) if m.tool_calls)

    async def cut_at_the_next_model_call(frame):
        if frame["type"] == "tool_call" and frame["name"] == "other":
            rig.on_frame = None
            rig.llm_gate.armed = True
            rig.llm_error = end == "failure"

    rig.on_frame = cut_at_the_next_model_call
    _sign_in_done(session)
    await rig.llm_gate.wait()
    if end == "stop":
        await _resume.stop_chat(session)
    rig.llm_gate.release.set()
    await _finished()

    messages = await _stored(rig)
    ids = [m.tool_result.tool_call_id for m in messages if m.role == Role.TOOL]
    assert ids == ["tc-connect", "tc-continue", "tc-other"]
    assert {m.visibility for m in messages[start:]} == {OPERATOR_VISIBILITY}


async def test_stop_while_the_pausing_turn_is_still_saving_ends_the_wait(rig):
    session = await web_app._create_session("alpha", session_id=SID)
    rig.replies[:] = [_calls("connect")]
    rig.save_gate.armed = True  # the card is out, the turn that sent it is not over
    turn = web_app._spawn_web_message(session, "go", None)
    await rig.save_gate.wait()
    assert _of(rig, "auth_required")

    await _resume.stop_chat(session)
    await _finished()

    assert turn.done()
    assert len(_of(rig, "cancelled")) == 1
    assert session.agent._deferred_tool_calls is None
    _assert_one_result_per_call_in_order(await _stored(rig))


async def test_a_cancel_after_done_sends_nothing_more(rig):
    session = await _paused(rig)

    await _stop_at(rig, session, "after")

    assert len(_of(rig, "done")) == 1
    assert not _of(rig, "cancelled")


# ── AC4, AC5: an overtaken wait ──────────────────────────────────────────


def _wait_ended(rig) -> list[dict[str, Any]]:
    return [f for f in _of(rig, "done") if f.get("wait_ended")]


@pytest.mark.parametrize("when", ["before", "holding", "web"])
async def test_an_overtaken_wait_never_runs_the_paused_call(rig, when):
    session = await _paused(rig)
    if when == "before":
        await _other_writer(rig, "later")
        _sign_in_done(session)
    elif when == "holding":
        held = Gate()
        held.armed = True
        other = asyncio.create_task(_other_writer(rig, "later", held))
        await held.wait()
        _sign_in_done(session)
        held.release.set()
        await other
    else:
        rig.replies[:] = [Message.assistant("web reply")]
        await web_app._spawn_web_message(session, "later", None)
        rig.frames.clear()
        _sign_in_done(session)
    await _finished()

    assert len(rig.connect.calls) == 1  # only the refused one
    assert len(_of(rig, "done")) == 1
    assert _wait_ended(rig)[0]["session_id"] == SID
    assert not _of(rig, "turn_resumed")
    assert session.agent._deferred_tool_calls is None

    rig.replies[:] = [Message.assistant("next reply")]
    await web_app._spawn_web_message(session, "next", None)
    contents = [m.content for m in await _stored(rig)]
    assert "later" in contents and contents[-1] == "next reply"
    assert not _of(rig, "system")


async def test_a_sign_in_during_another_turn_sends_nothing(rig):
    session = await _paused(rig)
    rig.replies[:] = [Message.assistant("web reply")]
    rig.llm_gate.armed = True
    task = web_app._spawn_web_message(session, "never mind", None)
    await rig.llm_gate.wait()
    rig.frames.clear()

    _sign_in_done(session)

    assert not web_app._inflight_resume_tasks  # nothing was spawned that could send
    assert rig.frames == []
    rig.llm_gate.release.set()
    await task
    await _finished()
    assert not _wait_ended(rig)


async def test_a_rename_during_the_wait_does_not_end_it(rig):
    session = await _paused(rig)
    row = await rig.repo.get(SID)
    await rig.repo.update(row.model_copy(update={"title": "Renamed"}))

    _sign_in_done(session)
    await _finished()

    assert len(rig.connect.calls) == 2
    assert not _wait_ended(rig)
    assert session.title == "Renamed"


# ── AC6: something always follows turn_resumed ───────────────────────────


async def test_a_failed_resume_says_so_then_sends_done(rig):
    session = await _paused(rig, "connect", "other")
    rig.llm_error = True

    _sign_in_done(session)
    await _finished()

    types = [t for t in rig.log if t in ("turn_resumed", "system", "done")]
    assert types == ["turn_resumed", "system", "done"]
    assert session.agent._deferred_tool_calls is None
    _assert_one_result_per_call_in_order(await _stored(rig))


async def test_a_failed_model_load_still_ends_the_turn(rig, monkeypatch):
    session = await _paused(rig, "connect", "other")
    monkeypatch.setattr(
        web_app, "_ensure_ollama_model_loaded", AsyncMock(side_effect=RuntimeError("no model"))
    )

    _sign_in_done(session)
    await _finished()

    assert rig.log.index("system") < rig.log.index("done")
    assert session.agent._deferred_tool_calls is None
    _assert_one_result_per_call_in_order(await _stored(rig))


async def test_a_reset_in_the_gap_is_followed_by_done(rig):
    session = await _paused(rig)

    async def reset_on_resumed(frame):
        if frame["type"] == "turn_resumed":
            session.agent.reset()

    rig.on_frame = reset_on_resumed
    _sign_in_done(session)
    await _finished()

    assert rig.log.index("turn_resumed") < rig.log.index("done")
    assert len(rig.connect.calls) == 1


# ── AC9: the Sign in card ────────────────────────────────────────────────


async def test_the_card_is_not_replayed_for_a_claimed_pause_but_is_for_a_new_one(rig):
    session = await _paused(rig)
    rig.replies[:] = [_calls("other"), Message.assistant("after both")]
    rig.other.refuses = True
    rig.model_gate.armed = True
    rig.save_gate.armed = True
    _sign_in_done(session)
    await rig.model_gate.wait()
    await web_app._send_pause_snapshot_if_needed(session, _Socket(rig))
    assert not _of(rig, "auth_required")

    rig.model_gate.release.set()
    await rig.save_gate.wait()  # re-paused, still the same resume
    rig.frames.clear()
    await web_app._send_pause_snapshot_if_needed(session, _Socket(rig))
    assert [f["source_id"] for f in _of(rig, "auth_required")] == ["src2"]
    rig.save_gate.release.set()


# ── AC10, AC11: what is stored and sent, and in what order ───────────────


async def test_a_connector_chats_resume_is_tagged_from_the_first_result(rig):
    session = await _paused(rig, "connect", SEND, platform="discord")

    _sign_in_done(session)
    await _finished()

    messages = await _stored(rig)
    start = next(i for i, m in enumerate(messages) if m.tool_calls)
    assert [m.visibility for m in messages[start:]] == [
        OPERATOR_VISIBILITY,  # the assistant message
        OPERATOR_VISIBILITY,  # the first real result (squawk 0565)
        None,  # the successful platform send
        OPERATOR_VISIBILITY,  # the reply
    ]
    assert [f.get("visibility") for f in _of(rig, "tool_result")] == [OPERATOR_VISIBILITY, None]
    assert [f.get("visibility") for f in _of(rig, "assistant")] == [OPERATOR_VISIBILITY]


async def test_the_resume_saves_before_done_and_sends_thinking(rig):
    session = await _paused(rig)
    reply = Message.assistant("all done")
    reply.thinking = [ThinkingBlock(type="thinking", thinking="weighing it", signature="s")]
    rig.replies[:] = [reply]
    session.agent.max_iterations = 1
    session.agent._remaining_iterations = 1

    _sign_in_done(session)
    await _finished()

    log = [t for t in rig.log if t in ("turn_resumed", "thinking", "saved", "done")]
    assert log == ["turn_resumed", "thinking", "saved", "done"]
    assert _of(rig, "thinking")[0]["content"] == "weighing it"
