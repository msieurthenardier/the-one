"""M41 F3 L2 (DD1, DD2): the hold. A web turn under the chat lock leaves the sub-agents it started
running when its last call ended clean, and stops them on every other ending; the REST path and
the sign-in resume have no hold and keep stopping them.

Through the real ``_locked_message_processing`` and the real ``start_subagent`` tool (the
``make_tool_world`` harness); the parent is a stub whose scripted body starts the runs.
"""

# ruff: noqa: F811
from __future__ import annotations

import asyncio
import contextlib
from typing import Any

import pytest
from _subagent_env import ScriptLLM, asst, close_world
from _subagent_tools_env import ToolWorld, in_turn, make_tool_world
from test_subagents_wiring import Frames, StubParent, make_session, pause_message

from tests._routine_app import ScriptLLM as _HarnessLLM
from tests._routine_app import routine_app, wait_for  # noqa: F401
from the_one.db import _subagent_runs as store
from the_one.interfaces.web import _subagents_wiring as wiring
from the_one.interfaces.web import app as web_app
from the_one.interfaces.web._subagents_wake import Hold, current_hold, live_hold
from the_one.llm.base import Message, Role, ToolCall
from the_one.subagents.manager import get_manager

STOPPED = store.STOPPED_WITH_TURN


@pytest.fixture
async def tw(tmp_path, monkeypatch):
    """Limit 1: of two starts, one runs (held on its model) and one queues."""
    t = await make_tool_world(tmp_path, monkeypatch, limit=1)
    t.factory.llm_factory = lambda: ScriptLLM([asst("report")], hold=asyncio.Event())
    yield t
    await close_world(t.world)


async def start_runs(tw: ToolWorld, names: tuple[str, ...] = ("one", "two")) -> None:
    for name in names:
        out = await tw.tools["start_subagent"].execute(name=name, task="t")
        assert out.startswith("Started"), out


async def states(tw: ToolWorld) -> list[str]:
    await tw.settle()
    return [r["state"] for r in await tw.rows()]


def no_resync(monkeypatch) -> None:
    async def noop(_session) -> None:
        return None

    monkeypatch.setattr(web_app, "_resync_session_from_db", noop)


class Turn:
    """One ``_locked_message_processing`` call whose body starts two runs, then ends as told."""

    def __init__(self, tw: ToolWorld, monkeypatch, ending: str, source: str = "web") -> None:
        self.tw, self.ending, self.source = tw, ending, source
        self.frames = Frames(monkeypatch)
        no_resync(monkeypatch)
        self.parent = StubParent()
        self.entered = asyncio.Event()
        self.save_entered = asyncio.Event()
        self.parent.bodies["go"] = self.body
        self.session = make_session(self.parent)
        if ending == "late-error":
            self.session.agent_name = "ag"

            async def boom(name, agent):  # noqa: ARG001
                raise RuntimeError("late")

            monkeypatch.setattr(web_app._self_configuration_pending, "apply_pending_revision", boom)
        if ending == "save-cancel":

            async def slow_save(sess):  # noqa: ARG001
                self.save_entered.set()
                await asyncio.Event().wait()

            monkeypatch.setattr(web_app, "_save_session_to_db", slow_save)

    async def body(self) -> list[Message]:
        await start_runs(self.tw)
        self.entered.set()
        if self.ending == "error":
            raise RuntimeError("boom")
        if self.ending == "cancel":
            await asyncio.Event().wait()
        if self.ending == "pause":
            return [pause_message()]
        if self.ending == "step-limit":
            self.parent.stopped_at_step_limit = True
        if self.ending == "cut-off":
            cut = Message(role=Role.ASSISTANT, content="cut", stop_reason="max_tokens")
            self.parent.messages.append(cut)  # the cut-off check reads the agent's messages
            return [cut]
        return []

    async def run(self) -> None:
        task = asyncio.create_task(
            web_app._locked_message_processing(self.session, "go", self.source, None, {})
        )
        if self.ending == "cancel":
            await asyncio.wait_for(self.entered.wait(), 3)
            task.cancel()
        if self.ending == "save-cancel":
            await asyncio.wait_for(self.save_entered.wait(), 3)
            task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


async def test_a_clean_web_reply_leaves_the_started_run_running_and_stops_the_queued_one(
    tw, monkeypatch
) -> None:
    await Turn(tw, monkeypatch, "reply").run()
    assert await states(tw) == ["running", STOPPED]
    (rows,) = [await tw.rows()]
    assert get_manager().background_ids("c1") == [rows[0]["id"]]  # background: the run goes on
    assert get_manager().live_ids("c1") == [rows[0]["id"]]


async def test_a_clean_wake_turn_leaves_its_runs_running_too(tw, monkeypatch) -> None:
    await Turn(tw, monkeypatch, "reply", source="subagent").run()
    assert await states(tw) == ["running", STOPPED]


@pytest.mark.parametrize(
    "ending",
    [
        "cancel",
        "error",
        "pause",
        "step-limit",
        "cut-off",
        "late-error",
        "save-cancel",
    ],
)
async def test_every_other_ending_stops_both_runs(tw, monkeypatch, ending) -> None:
    await Turn(tw, monkeypatch, ending).run()
    assert await states(tw) == [STOPPED, STOPPED]
    assert get_manager().live_ids("c1") == []


@pytest.mark.parametrize("source", ["routine", "proposal"])
async def test_a_routine_or_proposal_turn_that_replies_cleanly_still_stops_its_runs(
    tw, monkeypatch, source
) -> None:
    await Turn(tw, monkeypatch, "reply", source=source).run()
    assert await states(tw) == [STOPPED, STOPPED]


async def test_a_switched_off_agent_keeps_nothing_running(tw, monkeypatch) -> None:
    get_manager().set_agent_off("ag", True)
    await Turn(tw, monkeypatch, "reply").run()
    assert await states(tw) == [STOPPED, STOPPED]


async def test_a_refused_graceful_return_still_closes_the_hold(tw, monkeypatch) -> None:
    """GleepGlorp's not-ready path returns early: the hold still goes through ``end_hold``."""
    Frames(monkeypatch)
    no_resync(monkeypatch)
    seen: list[Hold] = []
    real = wiring.end_hold

    def spy(hold, **kw):
        seen.append(hold)
        real(hold, **kw)

    async def conn():
        return tw.conn

    monkeypatch.setattr(wiring, "end_hold", spy)
    monkeypatch.setattr(web_app, "get_connection", conn)
    session = make_session(StubParent())
    session.agent_name = web_app.GLEEPGLORP_AGENT_NAME
    info: dict[str, Any] = {}
    await web_app._locked_message_processing(session, "hi", "web", None, info)
    assert info["error"]  # refused: the settings are not ready
    assert len(seen) == 1 and seen[0].closed and seen[0].run_ids == []
    assert current_hold.get() is None  # the ContextVar is back


# ── the wiring ───────────────────────────────────────────────────────────


async def test_a_call_inside_a_live_hold_hands_its_runs_over_and_stops_nothing(tw) -> None:
    async with wiring.hold_scope("c1", "web") as hold:
        assert live_hold("c1") is hold and live_hold("other") is None
        with in_turn("c1", turn_key=hold) as turn:
            await start_runs(tw, ("one",))
            wiring.end_turn(turn)
            wiring.end_turn(turn)  # no duplicates
        assert hold.run_ids == turn.subagent_runs and len(hold.run_ids) == 1
        assert await states(tw) != [STOPPED]  # nothing stopped
        assert get_manager().live_ids("c1") == hold.run_ids
        hold.last_clean = True
    assert hold.closed and live_hold("c1") is None
    assert await states(tw) != [STOPPED]  # left running, now background
    assert get_manager().live_ids("c1") == hold.run_ids
    assert get_manager().background_ids("c1") == hold.run_ids


async def test_end_turn_with_a_closed_or_foreign_hold_stops_the_runs(tw) -> None:
    for hold in (Hold("c1", "web", closed=True), Hold("other-chat", "web")):
        token = current_hold.set(hold)
        try:
            with in_turn("c1") as turn:
                await start_runs(tw, ("one",))
                wiring.end_turn(turn)
        finally:
            current_hold.reset(token)
        assert hold.run_ids == []
    assert await states(tw) == [STOPPED, STOPPED]


async def test_a_task_made_inside_a_hold_stops_its_runs_after_the_hold_ended(tw) -> None:
    """The task inherits ``current_hold``; by the time it ends a turn the hold is closed."""
    gate = asyncio.Event()

    async def child() -> None:
        await gate.wait()
        with in_turn("c1") as turn:
            await start_runs(tw, ("one",))
            wiring.end_turn(turn)

    async with wiring.hold_scope("c1", "web"):
        task = asyncio.create_task(child())
    gate.set()
    await task
    assert await states(tw) == [STOPPED]


async def test_end_hold_is_a_no_op_for_none_and_for_an_empty_hold() -> None:
    wiring.end_hold(None, leave_running=True)
    hold = Hold("c1", "web")
    wiring.end_hold(hold, leave_running=False)
    assert hold.closed


async def test_a_failure_inside_end_hold_never_escapes(tw, monkeypatch) -> None:
    def boom(self, ids):  # noqa: ARG001
        raise RuntimeError("manager down")

    monkeypatch.setattr(type(get_manager()), "leave_running", boom)
    hold = Hold("c1", "web", run_ids=["sub_x"])
    wiring.end_hold(hold, leave_running=True)
    assert hold.closed


async def test_two_calls_under_one_hold_file_their_runs_in_one_record(tw, monkeypatch) -> None:
    Frames(monkeypatch)
    parent = StubParent()

    async def first() -> list[Message]:
        await start_runs(tw, ("one",))
        return []

    async def second() -> list[Message]:
        await start_runs(tw, ("two",))
        return []

    parent.bodies.update({"a": first, "b": second})
    session = make_session(parent)
    async with wiring.hold_scope("c1", "web"):
        await web_app._process_and_broadcast(session, "a", source="web")
        await web_app._process_and_broadcast(session, "b", source="subagent")
    ids = [r["id"] for r in await tw.rows()]
    assert len(ids) == 2 and get_manager().turn_runs("c1") == ids


async def test_a_cancelled_wake_call_still_binds_its_mark_to_the_stored_message(
    monkeypatch,
) -> None:
    Frames(monkeypatch)
    parent = StubParent()
    entered = asyncio.Event()

    async def body() -> list[Message]:
        parent.messages.append(Message.user("s1 returned"))
        entered.set()
        await asyncio.Event().wait()
        return []

    parent.bodies["s1 returned"] = body
    wake = {"kind": "checkin", "handles": ["s1"], "names": ["Scout"]}
    task = asyncio.create_task(
        web_app._process_and_broadcast(
            make_session(parent),
            "s1 returned",
            source="subagent",
            turn_info={"subagent_wake": wake},
        )
    )
    await asyncio.wait_for(entered.wait(), 3)
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    assert parent.messages[0].subagent_wake == wake


async def test_a_later_call_that_ends_unclean_stops_the_runs_of_the_whole_hold(
    tw, monkeypatch
) -> None:
    """Each call resets the clean flag: a clean first call does not carry a failed second."""
    Frames(monkeypatch)
    parent = StubParent()

    async def first() -> list[Message]:
        await start_runs(tw, ("one",))
        return []

    async def second() -> list[Message]:
        raise RuntimeError("boom")

    parent.bodies.update({"a": first, "b": second})
    session = make_session(parent)
    async with wiring.hold_scope("c1", "web") as hold:
        await web_app._process_and_broadcast(session, "a", source="web")
        assert hold.last_clean is True
        await web_app._process_and_broadcast(session, "b", source="subagent")
        assert hold.last_clean is False
    assert await states(tw) == [STOPPED]


async def test_the_list_payloads_say_how_many_sub_agents_the_chat_has_running(
    tw, monkeypatch
) -> None:
    from the_one.db.models import ChatSession
    from the_one.interfaces.web import api as web_api

    session = make_session(StubParent())
    row = ChatSession(id="c1", agent_name="ag", title="t")
    assert web_app._build_session_joined_ok(session)["subagents_running"] == 0
    with in_turn("c1"):
        await start_runs(tw)  # one started, one queued: both count
    assert web_app._build_session_joined_ok(session)["subagents_running"] == 2
    assert web_app._session_to_list_payload(row)["subagents_running"] == 2
    assert web_api._session_summary(row)["subagents_running"] == 2
    assert web_app._session_to_list_payload(row)["busy"] is False  # busy is a turn, not a run
    other = ChatSession(id="elsewhere", agent_name="ag", title="t")
    assert web_app._session_to_list_payload(other)["subagents_running"] == 0
    monkeypatch.setattr(
        type(get_manager()), "live_count", lambda self, sid: (_ for _ in ()).throw(KeyError(sid))
    )
    assert web_app._session_to_list_payload(row)["subagents_running"] == 0  # a failure reads 0


async def test_a_call_with_no_hold_files_the_record_under_its_own_context(tw, monkeypatch) -> None:
    Frames(monkeypatch)
    parent = StubParent()

    async def start_one() -> list[Message]:
        await start_runs(tw, ("one",))
        return []

    parent.bodies.update({"a": start_one, "b": start_one})
    session = make_session(parent)
    await web_app._process_and_broadcast(session, "a")
    await web_app._process_and_broadcast(session, "b")
    ids = [r["id"] for r in await tw.rows()]
    assert get_manager().turn_runs("c1") == ids[-1:]  # the second call replaced the record


# ── the wake mark on the live event ──────────────────────────────────────


async def test_the_live_user_event_and_the_stored_message_carry_the_mark(monkeypatch) -> None:
    frames = Frames(monkeypatch)
    parent = StubParent()
    taint: list[Any] = []

    async def body() -> list[Message]:
        from the_one.agent._context import current_turn

        taint.append(list(current_turn.get().untrusted_sources))
        parent.messages.append(Message.user("s1 returned"))
        return []

    parent.bodies["s1 returned"] = body
    wake = {"kind": "returned", "handles": ["s1"], "names": ["Scout"], "junk": 1}
    session = make_session(parent)
    await web_app._process_and_broadcast(
        session, "s1 returned", source="subagent", turn_info={"subagent_wake": wake}
    )
    (user,) = [f for f in frames.sent if f.get("type") == "user"]
    assert user["subagent_wake"] == {"kind": "returned", "handles": ["s1"], "names": ["Scout"]}
    assert user["session_id"] == "c1" and user["content"] == "s1 returned"
    assert parent.messages[0].subagent_wake == user["subagent_wake"]
    assert taint == [["subagent:report"]]
    # A bad mark is dropped, not stored.
    parent.messages.clear()
    await web_app._process_and_broadcast(
        session, "s1 returned", source="web", turn_info={"subagent_wake": {"kind": "x"}}
    )
    assert parent.messages[0].subagent_wake is None
    assert "subagent_wake" not in [f for f in frames.sent if f.get("type") == "user"][-1]


# ── the paths with no hold ───────────────────────────────────────────────


class StartsThenReplies(_HarnessLLM):
    """The parent (it holds ``start_subagent``) starts one sub-agent and replies at once; the
    sub-agent sleeps long."""

    async def complete(self, messages, tools=None, temperature=0.0, max_tokens=16384, **kw):
        names = {t.get("name") for t in tools or []}
        if "start_subagent" not in names:
            await asyncio.sleep(30)
            return Message.assistant(content="the sub-agent report")
        if not any(m.role == Role.TOOL for m in messages):
            call = ToolCall(id="s", name="start_subagent", arguments={"name": "one", "task": "t"})
            return Message.assistant(content="", tool_calls=[call])
        return Message.assistant(content="started it, back soon")


async def test_the_rest_chat_path_stops_its_runs_whatever_source_it_sends(
    routine_app, monkeypatch
) -> None:
    h = routine_app
    llm = StartsThenReplies()
    monkeypatch.setattr("the_one.agent.factory.get_provider", lambda name, **kw: llm)
    resp = await h.api("PUT", "/api/agents/bot/subagents", json={"enabled": True})
    assert resp.status_code == 200, resp.text
    resp = await h.api(
        "POST", "/api/chat", json={"message": "go", "source": "web", "agent_name": "bot"}
    )
    body = resp.json()
    assert body["messages"][-1]["content"] == "started it, back soon", body
    mgr = get_manager()
    await wait_for(lambda: not mgr.live_ids() and not mgr._aux)
    resp = await h.api("GET", f"/api/chat/sessions/{body['session_id']}/subagents")
    assert [r["state"] for r in resp.json()["subagents"]] == [STOPPED]
    assert mgr.background_ids(body["session_id"]) == []
