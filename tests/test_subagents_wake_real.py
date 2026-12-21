"""M41 F3 L3 (DD4, DD5, DD6, DD8, DD11): the wake and the continuation through the real
``_spawn_subagent_turn``, ``_register_turn_task`` and ``_locked_message_processing``.

The harness is the routine app (a real lifespan, a real database, the scheduler installed by the
lifespan); the parent and its sub-agents are one scripted model. A sub-agent finishes when the
test sets the gate of its task. Each test is its own scenario; the settle window and the check-in
interval are short (set on the live scheduler)."""

# ruff: noqa: F811
from __future__ import annotations

import asyncio
from typing import Any

import pytest
from _subagent_env import close_world  # noqa: F401

from tests._routine_app import ScriptLLM as _HarnessLLM
from tests._routine_app import routine_app, wait_for  # noqa: F401
from the_one.db import _subagent_runs as store
from the_one.db.connection import get_connection
from the_one.db.repositories import AgentNoteRepository
from the_one.interfaces.web import _subagents_wake as wake
from the_one.interfaces.web import _subagents_wiring as wiring
from the_one.interfaces.web import app as web_app
from the_one.interfaces.web import mcp_oauth_flow
from the_one.llm.base import Message, Role, ToolCall
from the_one.sessions._locks import is_session_busy
from the_one.subagents.manager import DRAIN_REASON, get_manager

SETTLE = 0.05
STOPPED = store.STOPPED_WITH_TURN


class WakeLLM(_HarnessLLM):
    """The parent (it holds ``start_subagent``) and its sub-agents. ``go...`` starts
    ``starts``; a sub-agent ends when the gate of its task is set; a wake or check-in message
    is answered with ``got them``."""

    def __init__(self) -> None:
        super().__init__()
        self.gates: dict[str, asyncio.Event] = {}
        self.starts: list[tuple[str, str]] = [("one", "ta")]
        self.wait_in_turn = False
        self.reply_gate: asyncio.Event | None = None
        self.wake_gate: asyncio.Event | None = None
        self.save_note = False
        self.parent_calls = 0
        self.wake_inputs: list[str] = []

    def gate(self, task: str) -> asyncio.Event:
        return self.gates.setdefault(task, asyncio.Event())

    async def complete(self, messages, tools=None, temperature=0.0, max_tokens=16384, **kw):
        names = {t.get("name") for t in tools or []}
        if "start_subagent" not in names:  # a sub-agent
            first = next(m.content for m in messages if m.role == Role.USER)
            for task, gate in list(self.gates.items()):
                if task in str(first):
                    await gate.wait()
                    break
            else:
                await asyncio.Event().wait()
            return Message.assistant(content=f"report for {first}")
        self.parent_calls += 1
        at = max(i for i, m in enumerate(messages) if m.role == Role.USER)
        text = messages[at].content if isinstance(messages[at].content, str) else ""
        called = [
            tc.name
            for m in messages[at + 1 :]
            if m.role == Role.ASSISTANT
            for tc in (m.tool_calls or [])
        ]
        if text.startswith("go"):
            if "start_subagent" not in called:
                for _, task in self.starts:
                    self.gate(task)  # registered before the sub-agent looks for it
                calls = [
                    ToolCall(id=f"st{i}", name="start_subagent", arguments={"name": n, "task": t})
                    for i, (n, t) in enumerate(self.starts)
                ]
                return Message.assistant(content="", tool_calls=calls)
            if self.wait_in_turn and "wait_for_subagents" not in called:
                call = ToolCall(id="w1", name="wait_for_subagents", arguments={})
                return Message.assistant(content="", tool_calls=[call])
            if self.reply_gate is not None:
                await self.reply_gate.wait()
            return Message.assistant(content="started")
        self.wake_inputs.append(text)
        if self.wake_gate is not None:
            await self.wake_gate.wait()
        if self.save_note and "save_note" not in called:
            call = ToolCall(id="n1", name="save_note", arguments={"text": "from the wake turn"})
            return Message.assistant(content="", tool_calls=[call])
        return Message.assistant(content="got them")


class World:
    def __init__(self, h: Any, llm: WakeLLM, frames: list[dict]) -> None:
        self.h, self.llm, self.frames = h, llm, frames
        self.sessions: list[web_app.Session] = []

    async def chat(self) -> web_app.Session:
        session = await web_app._create_session("bot", "web")
        self.sessions.append(session)
        return session

    def send(self, session: web_app.Session, text: str = "go") -> asyncio.Task:
        return web_app._spawn_web_message(session, text, object())  # type: ignore[arg-type]

    async def idle(self, session: web_app.Session) -> None:
        await wait_for(lambda: not is_session_busy(session.id))

    async def go(self, session: web_app.Session, text: str = "go") -> None:
        self.send(session, text)
        await asyncio.sleep(0.01)
        await self.idle(session)

    def wakes(self, session: web_app.Session) -> list[Message]:
        return [
            m
            for m in session.agent.messages
            if m.role == Role.USER and getattr(m, "subagent_wake", None)
        ]

    def types(self) -> list[str]:
        return [f.get("type") for f in self.frames]

    async def rows(self, session: web_app.Session) -> list[dict]:
        return await store.list_for_chat(await get_connection(), session.id)

    async def quiet(self, windows: int = 6) -> None:
        await asyncio.sleep(SETTLE * windows)

    def gate_open(self, *tasks: str) -> None:
        for task in tasks:
            self.llm.gate(task).set()

    async def returned(self, session: web_app.Session, count: int = 1) -> None:
        """Wait until the scheduler has heard of ``count`` returns (or announced them)."""

        def heard() -> bool:
            state = wake.get_scheduler().get_state(session.id)
            return state is not None and len(state.returned) + len(state.announced) >= count

        await wait_for(heard)


@pytest.fixture
async def wk(routine_app, monkeypatch):
    h = routine_app
    llm = WakeLLM()
    monkeypatch.setattr("the_one.agent.factory.get_provider", lambda name, **kw: llm)
    resp = await h.api("PUT", "/api/agents/bot/subagents", json={"enabled": True, "limit": 5})
    assert resp.status_code == 200, resp.text
    scheduler = wake.get_scheduler()
    assert scheduler is not None  # the lifespan installed it
    scheduler.settle_seconds = SETTLE
    scheduler.interval = lambda: 600.0  # a test that wants check-ins shortens it
    frames: list[dict] = []
    real = web_app._send_to_session

    async def record(session, payload, *a, **kw):
        frames.append(payload)
        return await real(session, payload, *a, **kw)

    monkeypatch.setattr(web_app, "_send_to_session", record)
    w = World(h, llm, frames)
    yield w
    for gate in llm.gates.values():
        gate.set()
    for event in (llm.reply_gate, llm.wake_gate):
        if event is not None:
            event.set()


# ── the wake turn ────────────────────────────────────────────────────────


async def test_a_return_with_the_chat_idle_starts_one_marked_wake_turn(wk: World) -> None:
    s = await wk.chat()
    await wk.go(s)
    (run,) = await wk.rows(s)
    assert run["state"] == "running" and get_manager().background_ids(s.id) == [run["id"]]
    assert wk.llm.parent_calls == 2 and wk.wakes(s) == []
    wk.gate_open("ta")
    await wait_for(lambda: wk.llm.wake_inputs)
    await wk.idle(s)
    await wk.quiet()
    (msg,) = wk.wakes(s)
    assert msg.subagent_wake == {"kind": "returned", "handles": ["s1"], "names": ["one"]}
    assert 's1 "one": finished' in msg.content and "wait_for_subagents" in msg.content
    assert s.agent.messages[-1].content == "got them"
    assert wk.llm.parent_calls == 3  # one wake turn, no second
    user = [f for f in wk.frames if f.get("type") == "user" and f.get("subagent_wake")]
    assert len(user) == 1 and user[0]["source"] == "subagent"
    assert wk.types().count("done") == 2 and all("continues" not in f for f in wk.frames)


async def test_two_returns_inside_the_settle_window_make_one_turn_naming_both(wk: World) -> None:
    wk.llm.starts = [("one", "ta"), ("two", "tb")]
    wake.get_scheduler().settle_seconds = 0.3
    s = await wk.chat()
    await wk.go(s)
    wk.gate_open("ta", "tb")
    await wait_for(lambda: wk.llm.wake_inputs, timeout=5)
    await wk.idle(s)
    await wk.quiet(2)
    (msg,) = wk.wakes(s)
    assert msg.subagent_wake["handles"] == ["s1", "s2"]
    assert wk.llm.parent_calls == 3 and len(wk.llm.wake_inputs) == 1


async def test_a_dock_stop_and_the_agents_own_stop_wake_nothing(wk: World) -> None:
    wk.llm.starts = [("one", "ta"), ("two", "tb")]
    s = await wk.chat()
    await wk.go(s)
    one, two = await wk.rows(s)
    resp = await wk.h.api("POST", f"/api/chat/sessions/{s.id}/subagents/{one['id']}/stop")
    assert resp.status_code == 200, resp.text
    await get_manager().stop_run(s.id, two["id"], store.STOPPED_BY_AGENT)
    await wk.quiet()
    assert wk.wakes(s) == [] and wk.llm.parent_calls == 2


async def test_a_return_while_the_cached_chat_is_paused_neither_rebuilds_nor_wakes(
    wk: World,
) -> None:
    s = await wk.chat()
    await wk.go(s)
    agent = s.agent
    agent._deferred_tool_calls = [object()]  # paused for a sign-in
    wk.gate_open("ta")
    await wk.returned(s)
    await wk.quiet()
    assert web_app._sessions[s.id].agent is agent  # no restore rebuilt it
    assert wk.wakes(s) == [] and wk.llm.parent_calls == 2
    agent._deferred_tool_calls = None
    wake.wake_recheck(s.id)  # the resume's end
    await wait_for(lambda: wk.wakes(s))


async def test_a_return_while_a_resume_is_scheduled_waits_for_the_resumes_callback(
    wk: World, monkeypatch
) -> None:
    s = await wk.chat()
    await wk.go(s)
    agent = s.agent
    agent._deferred_tool_calls = [object()]
    resume_gate = asyncio.Event()

    async def fake_resume(session) -> None:
        await resume_gate.wait()
        session.agent._deferred_tool_calls = None

    monkeypatch.setattr(web_app, "_resume_paused_session", fake_resume)
    mcp_oauth_flow._schedule_resume(s.id, s)
    assert s.id in mcp_oauth_flow._resuming
    wk.gate_open("ta")
    await wk.returned(s)
    await wk.quiet()
    assert wk.wakes(s) == []
    resume_gate.set()
    await wait_for(lambda: wk.wakes(s))  # the done-callback led to the re-check


async def test_a_return_between_the_pending_read_and_the_holds_end_is_taken_by_the_recheck(
    wk: World, monkeypatch
) -> None:
    s = await wk.chat()
    real = wake.pending_for
    fired: list[bool] = []

    async def late(hold, clean):
        taken = await real(hold, clean)
        if not fired:  # the return lands right after the read, before the hold's end
            fired.append(True)
            wk.gate_open("ta")
            await wk.returned(s)
        return taken

    monkeypatch.setattr(wake, "pending_for", late)
    wk.send(s)
    await wait_for(lambda: fired)
    await wait_for(lambda: wk.wakes(s), timeout=8)
    await wk.idle(s)
    assert [f.get("continues") for f in wk.frames if f.get("type") == "done"] == [None, None]
    assert len(wk.wakes(s)) == 1


async def test_a_wait_that_claimed_the_report_first_leaves_it_out(wk: World) -> None:
    wk.llm.wait_in_turn = True
    s = await wk.chat()
    wk.send(s)
    await wait_for(lambda: wk.llm.parent_calls >= 2)
    await asyncio.sleep(0.05)
    wk.gate_open("ta")  # it ends while the parent waits: the wait collects the report
    await wk.idle(s)
    await wk.quiet()
    assert wk.wakes(s) == [] and wk.llm.wake_inputs == []
    assert all("continues" not in f for f in wk.frames)


async def test_a_wake_with_no_report_left_records_nothing_and_counts_nothing(wk: World) -> None:
    s = await wk.chat()
    await wk.go(s)
    scheduler = wake.get_scheduler()
    (run,) = await wk.rows(s)
    real = scheduler._get_or_restore
    calls_before = wk.llm.parent_calls

    async def claim_then_restore(sid: str):
        out = await real(sid)
        await store.claim_delivered(await get_connection(), [run["id"]])  # a wait won the claim
        return out

    spawned: list[Any] = []
    real_spawn = scheduler._spawn

    def spy_spawn(session, info):
        spawned.append(info)
        return real_spawn(session, info)

    scheduler._get_or_restore = claim_then_restore
    scheduler._spawn = spy_spawn
    before = len(s.agent.messages)
    wk.gate_open("ta")
    await wait_for(lambda: spawned, timeout=5)  # the wake turn started: and found nothing to say
    await wk.idle(s)
    await wk.quiet(8)
    assert len(spawned) == 1 and len(s.agent.messages) == before and wk.wakes(s) == []
    assert wk.llm.parent_calls == calls_before  # no model call
    state = scheduler.get_state(s.id)
    assert state is None or state.self_started == 0
    assert wk.types().count("done") == 1 and wk.types().count("user") == 1  # only the first turn


async def test_a_note_written_inside_a_wake_turn_is_flagged_untrusted(wk: World) -> None:
    wk.llm.save_note = True
    resp = await wk.h.api("PUT", "/api/agents/bot/notes/settings", json={"enabled": True})
    assert resp.status_code == 200, resp.text
    s = await wk.chat()
    await wk.go(s)
    wk.gate_open("ta")
    await wait_for(lambda: wk.wakes(s))
    await wk.idle(s)
    await wk.quiet(2)
    notes = await AgentNoteRepository(await get_connection()).list_for_agent("bot")
    mine = [n for n in notes if n.text == "from the wake turn"]
    assert mine and mine[0].untrusted is True
    assert "subagent:report" in mine[0].untrusted_sources


async def test_the_wake_turn_starts_with_no_hold_and_no_turn_inherited(
    wk: World, monkeypatch
) -> None:
    """The return is reported from the finishing sub-agent's task, which inherits the parent's
    hold and turn context; the wake turn must start with neither."""
    from the_one.agent._context import current_turn

    seen: list[tuple[Any, Any]] = []
    real = web_app._locked_message_processing

    async def probe(session, user_input, source, *a, **kw):
        if source == "subagent":
            seen.append((wake.current_hold.get(), current_turn.get()))
        return await real(session, user_input, source, *a, **kw)

    monkeypatch.setattr(web_app, "_locked_message_processing", probe)
    s = await wk.chat()
    await wk.go(s)
    await wk.quiet(4)  # the first turn's own re-check is over: only the return's settle task acts
    wk.gate_open("ta")
    await wait_for(lambda: seen)
    await wk.idle(s)
    assert seen == [(None, None)]


# ── drops ────────────────────────────────────────────────────────────────


async def return_with_the_window_open(wk: World, s: web_app.Session) -> None:
    wake.get_scheduler().settle_seconds = 0.4
    await wk.go(s)
    wk.gate_open("ta")
    await wk.returned(s)


async def test_a_deleted_chat_drops_its_pending_wake(wk: World) -> None:
    s = await wk.chat()
    await return_with_the_window_open(wk, s)
    resp = await wk.h.api("DELETE", f"/api/chat/sessions/{s.id}")
    assert resp.status_code in (200, 204), resp.text
    assert wake.get_scheduler().get_state(s.id) is None
    await asyncio.sleep(0.7)
    assert wk.llm.wake_inputs == [] and wk.llm.parent_calls == 2


async def test_a_reset_drops_its_pending_wake(wk: World) -> None:
    s = await wk.chat()
    await return_with_the_window_open(wk, s)
    await wiring.reset_chat(s.id)
    assert wake.get_scheduler().get_state(s.id) is None
    await asyncio.sleep(0.7)
    assert wk.llm.wake_inputs == [] and wk.llm.parent_calls == 2


async def test_switching_the_agent_off_drops_its_pending_wake(wk: World) -> None:
    s = await wk.chat()
    await return_with_the_window_open(wk, s)
    resp = await wk.h.api("PUT", "/api/agents/bot/subagents", json={"enabled": False})
    assert resp.status_code == 200, resp.text
    assert wake.get_scheduler().get_state(s.id) is None
    await asyncio.sleep(0.7)
    assert wk.llm.wake_inputs == [] and wk.llm.parent_calls == 2


async def test_a_switched_off_agent_gets_no_wake_even_when_the_drop_is_skipped(wk: World) -> None:
    s = await wk.chat()
    await return_with_the_window_open(wk, s)
    get_manager().set_agent_off("bot", True)  # the mark alone: no drop ran
    assert wake.get_scheduler().get_state(s.id) is not None
    await asyncio.sleep(0.7)
    assert wk.llm.wake_inputs == [] and wk.llm.parent_calls == 2


async def test_two_chats_keep_independent_wake_state(wk: World, monkeypatch) -> None:
    monkeypatch.setattr(wake, "MAX_SELF_STARTED", 1)
    a, b = await wk.chat(), await wk.chat()
    wk.llm.starts = [("one", "ta")]
    await wk.go(a)
    wk.llm.starts = [("two", "tb")]
    await wk.go(b)
    scheduler = wake.get_scheduler()
    wk.gate_open("ta")
    await wait_for(lambda: wk.wakes(a))
    await wk.idle(a)
    # The cap is reached for a only; nothing waits on the operator, so no cap line yet.
    assert scheduler.get_state(a.id).self_started >= 1
    assert scheduler.wakes_paused(a.id) is False and scheduler.wakes_paused(b.id) is False
    wk.gate_open("tb")
    await wait_for(lambda: wk.wakes(b))  # a's cap did not touch b


# ── the continuation ─────────────────────────────────────────────────────


async def hold_with_a_return(wk: World, s: web_app.Session) -> None:
    """A web turn whose last model call waits; a run returns while it waits."""
    wk.llm.reply_gate = asyncio.Event()
    wk.send(s)
    await wait_for(lambda: wk.llm.parent_calls >= 2)
    wk.gate_open("ta")
    await wk.returned(s)


async def test_a_return_during_a_hold_continues_it_with_continues_on_the_first_done(
    wk: World,
) -> None:
    s = await wk.chat()
    await hold_with_a_return(wk, s)
    wk.llm.reply_gate.set()
    await wait_for(lambda: wk.llm.wake_inputs)
    await wk.idle(s)
    await wk.quiet(3)
    dones = [f for f in wk.frames if f.get("type") == "done"]
    assert [f.get("continues") for f in dones] == [True, None]
    (msg,) = wk.wakes(s)
    assert msg.subagent_wake["handles"] == ["s1"] and msg.subagent_wake["kind"] == "returned"
    assert len(wk.llm.wake_inputs) == 1 and wk.llm.parent_calls == 3  # no later turn re-names it
    assert len(wk.wakes(s)) == 1


async def test_a_run_that_ended_unwaited_during_the_hold_wakes_the_agent_once(wk: World) -> None:
    wk.llm.starts = [("one", "ta"), ("two", "tb")]
    s = await wk.chat()
    wk.llm.reply_gate = asyncio.Event()
    wk.send(s)
    await wait_for(lambda: wk.llm.parent_calls >= 2)
    wk.gate_open("ta", "tb")
    await wk.returned(s, 2)
    wk.llm.reply_gate.set()
    await wk.idle(s)
    await wk.quiet(8)
    (msg,) = wk.wakes(s)
    assert msg.subagent_wake["handles"] == ["s1", "s2"]
    assert len(wk.llm.wake_inputs) == 1


async def test_after_the_continuation_bound_the_recheck_takes_the_rest(
    wk: World, monkeypatch
) -> None:
    monkeypatch.setattr(wake, "MAX_CONTINUATIONS", 1)
    wk.llm.starts = [("one", "ta"), ("two", "tb")]
    s = await wk.chat()
    wk.llm.reply_gate = asyncio.Event()
    wk.send(s)
    await wait_for(lambda: wk.llm.parent_calls >= 2)
    wk.gate_open("ta")
    await wk.returned(s)
    wk.llm.wake_gate = asyncio.Event()  # the continuation call waits; the other run returns now
    wk.llm.reply_gate.set()
    await wait_for(lambda: wk.llm.wake_inputs)
    wk.gate_open("tb")
    await wk.returned(s, 2)
    wk.llm.wake_gate.set()  # the continuation ends: it is the last (the bound), no `continues`
    await wait_for(lambda: len(wk.llm.wake_inputs) == 2, timeout=8)
    await wk.idle(s)
    dones = [f for f in wk.frames if f.get("type") == "done"]
    assert dones[0].get("continues") is True and "continues" not in dones[1]
    assert [m.subagent_wake["handles"] for m in wk.wakes(s)] == [["s1"], ["s2"]]


# ── Stop between the calls of a hold ─────────────────────────────────────


async def cancel_scenario(wk: World, monkeypatch, where: str) -> web_app.Session:
    """A hold with a continuation pending and a second run still going; a Stop at ``where``."""
    wk.llm.starts = [("one", "ta"), ("two", "tb")]
    s = await wk.chat()
    reached = asyncio.Event()
    block = asyncio.Event()

    async def stall() -> None:
        reached.set()
        await block.wait()

    if where == "pending-read":
        real_take = wake.WakeScheduler.take_pending

        async def take(self, sid):
            await real_take(self, sid)
            await stall()

        monkeypatch.setattr(wake.WakeScheduler, "take_pending", take)
    elif where == "build":

        async def text_for(self, sid, ids):
            await stall()

        monkeypatch.setattr(wake.WakeScheduler, "text_for", text_for)
    elif where == "save":
        real_save = web_app._save_session_to_db
        seen: list[bool] = []

        async def save(session):
            if wake.live_hold(session.id) is not None and not seen and session.id == s.id:
                if any(m.content == "started" for m in session.agent.messages):
                    seen.append(True)
                    await stall()
            return await real_save(session)

        monkeypatch.setattr(web_app, "_save_session_to_db", save)
    elif where == "before-try":
        real_load = web_app._ensure_ollama_model_loaded
        calls: list[int] = []

        async def load(session):
            calls.append(1)
            if len(calls) == 2:  # the continuation's start, before its `try`
                await stall()
            return await real_load(session)

        monkeypatch.setattr(web_app, "_ensure_ollama_model_loaded", load)
    wk.llm.reply_gate = asyncio.Event()
    wk.send(s)
    await wait_for(lambda: wk.llm.parent_calls >= 2)
    wk.gate_open("ta")
    await wk.returned(s)
    wk.llm.reply_gate.set()
    await asyncio.wait_for(reached.wait(), 8)
    await web_app._cancel_session_tasks(s.id, s)
    await wk.idle(s)
    return s


@pytest.mark.parametrize("where", ["pending-read", "save", "build", "before-try"])
async def test_a_stop_at_any_await_between_two_calls_sends_exactly_one_cancelled(
    wk: World, monkeypatch, where
) -> None:
    s = await cancel_scenario(wk, monkeypatch, where)
    await wk.quiet(3)
    assert wk.types().count("cancelled") == 1
    assert "done" not in wk.types()[wk.types().index("cancelled") :]
    rows = {r["name"]: r["state"] for r in await wk.rows(s)}
    assert rows["two"] == STOPPED  # the hold failed: its still-running run was stopped
    assert wk.wakes(s) == [] or where == "before-try"
    assert get_manager().background_ids(s.id) == []


# ── the check-in, the cap and the shutdown ───────────────────────────────


async def test_the_checkin_starts_a_turn_each_interval_while_a_run_is_in_the_background(
    wk: World,
) -> None:
    wake.get_scheduler().interval = lambda: 0.2
    s = await wk.chat()
    await wk.go(s)
    await wait_for(lambda: wk.llm.wake_inputs, timeout=5)
    await wk.idle(s)
    (msg, *_) = wk.wakes(s)
    assert msg.subagent_wake["kind"] == "checkin" and msg.subagent_wake["handles"] == ["s1"]
    assert "Your sub-agents are still running: 1." in msg.content
    await wait_for(lambda: len(wk.llm.wake_inputs) >= 2, timeout=5)  # armed again by the hold


async def test_twenty_self_started_holds_in_a_row_stop_the_wakes_until_the_operator_speaks(
    wk: World, monkeypatch
) -> None:
    monkeypatch.setattr(wake, "MAX_SELF_STARTED", 2)
    wake.get_scheduler().interval = lambda: 0.2  # check-in turns are the self-started ones
    s = await wk.chat()
    await wk.go(s)
    await wait_for(lambda: len(wk.llm.wake_inputs) >= 2, timeout=8)
    await wait_for(lambda: wake.get_scheduler().wakes_paused(s.id))
    await wk.idle(s)
    resp = await wk.h.api("GET", f"/api/chat/sessions/{s.id}/subagents", params={"current": "1"})
    assert resp.json()["wakes_paused"] is True
    seen = len(wk.llm.wake_inputs)
    await wk.quiet(8)
    assert len(wk.llm.wake_inputs) == seen  # no third
    await wk.go(s, "go again")  # the operator's hold resets the count
    assert wake.get_scheduler().wakes_paused(s.id) is False
    resp = await wk.h.api("GET", f"/api/chat/sessions/{s.id}/subagents", params={"current": "1"})
    assert resp.json()["wakes_paused"] is False


async def test_a_rest_message_does_not_reset_the_count(wk: World, monkeypatch) -> None:
    monkeypatch.setattr(wake, "MAX_SELF_STARTED", 1)
    wake.get_scheduler().interval = lambda: 0.2
    s = await wk.chat()
    await wk.go(s)
    await wait_for(lambda: wake.get_scheduler().wakes_paused(s.id), timeout=8)
    await wk.idle(s)
    resp = await wk.h.api(
        "POST",
        "/api/chat",
        json={"message": "plain", "source": "web", "agent_name": "bot", "session_id": s.id},
    )
    assert resp.status_code == 200, resp.text
    assert wake.get_scheduler().wakes_paused(s.id) is True


async def test_a_clean_shutdown_ends_a_background_run_interrupted_and_starts_no_wake(
    wk: World,
) -> None:
    s = await wk.chat()
    await wk.go(s)
    (run,) = await wk.rows(s)
    await wake.uninstall()  # the lifespan's first shutdown step
    await wiring.shutdown_drain()
    row = await store.get(await get_connection(), s.id, run["id"])
    assert row["state"] == store.INTERRUPTED and row["reason"] == DRAIN_REASON
    await wk.quiet(4)
    assert wk.llm.wake_inputs == [] and wk.llm.parent_calls == 2


# ── a second call's budget is fresh ──────────────────────────────────────


async def test_each_call_of_a_hold_has_its_own_turn_context_and_budget(monkeypatch) -> None:
    from test_subagents_wiring import Frames, StubParent, make_session

    from the_one.agent._context import current_turn

    Frames(monkeypatch)
    seen: list[Any] = []
    parent = StubParent()

    async def body() -> list[Message]:
        ctx = current_turn.get()
        seen.append((ctx, ctx.writes))
        ctx.writes += 3  # a call spends its note budget
        return []

    parent.bodies.update({"a": body, "b": body})
    session = make_session(parent)
    async with wiring.hold_scope("c1", "web"):
        await web_app._process_and_broadcast(session, "a", source="web")
        await web_app._process_and_broadcast(session, "b", source="subagent")
    assert seen[0][0] is not seen[1][0]
    assert seen[1][1] == 0  # the second call's budget is full
