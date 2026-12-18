"""M41 F1 L4: the sub-agent manager and driver (DD6, DD10, DD12, DD13, DD14).

Hand-built ``Agent``s on a scripted ``FakeLLM``, a template database behind the connection
singleton, no server. The weight is on behaviour under cancellation: one finish path (a task
cancelled before its first step, a second cancel during the ending) and one stop path (the
queue, a cancel of the stopper, a tool that swallows its cancel).
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
import time

import pytest
from _subagent_env import (
    Fn,
    ScriptLLM,
    asst,
    call,
    close_world,
    make_world,
)

from tests._secret_env import SIMPLE
from the_one.agent._context import TurnContext, current_chat_session_id, current_turn
from the_one.db import _subagent_runs as store
from the_one.db import _write_lock
from the_one.db.codec import message_from_dict, messages_to_ui_events
from the_one.db.repositories import ChatSessionRepository
from the_one.llm.base import Message
from the_one.mcp.errors import MCPAuthRequired
from the_one.secret_store.runtime import SecretResolver
from the_one.subagents import driver
from the_one.tools.base import RawImage, ToolOutput, image_marker


@pytest.fixture
async def w(tmp_path, monkeypatch):
    world = await make_world(tmp_path, monkeypatch)
    yield world
    await close_world(world)


def _live_nothing(w) -> None:
    assert w.mgr.live_ids() == []
    assert w.mgr.counts("c1") == (0, 0)


# ── endings (DD14) ────────────────────────────────────────────────────────

CUT = {"stop_reason": "max_tokens"}
ENDING_CASES = [
    pytest.param(
        lambda: ScriptLLM([asst("the report")]),
        20,
        ("done", None, "the report", (10, 5), 1),
        id="done",
    ),
    pytest.param(
        lambda: ScriptLLM([asst("", call("c1", "echo")), asst("final")]),
        20,
        ("done", None, "final", (20, 10), 3),
        id="done-after-a-tool",
    ),
    pytest.param(
        # a `continue` result is appended by the loop and never yielded: still a stored step
        lambda: ScriptLLM([asst("", call("c1", "continue", reason="more")), asst("end")]),
        20,
        ("done", None, "end", (20, 10), 3),
        id="continue-result-is-stored",
    ),
    pytest.param(
        lambda: ScriptLLM([asst("partial", call("c1", "echo")), asst("", call("c2", "echo"))]),
        2,
        ("step_limit", "limit of 2 steps", "partial", (20, 10), 4),
        id="step-limit",
    ),
    pytest.param(
        lambda: ScriptLLM([asst("cut off", **CUT)]),
        20,
        ("out_of_room", "cut off", "cut off", (10, 5), 1),
        id="out-of-room",
    ),
    pytest.param(
        lambda: ScriptLLM([], then_raise=RuntimeError("provider says no")),
        20,
        ("error", "provider says no", None, (0, 0), 0),
        id="error-at-the-first-call",
    ),
    pytest.param(
        lambda: ScriptLLM([asst("", call("c1", "echo"))], then_raise=RuntimeError("late failure")),
        20,
        ("error", "late failure", None, (10, 5), 2),
        id="error-after-work-keeps-the-steps",
    ),
]


@pytest.mark.parametrize(("make_llm", "max_iterations", "expected"), ENDING_CASES)
async def test_each_ending_reaches_the_record_and_frees_everything(
    w, make_llm, max_iterations, expected
) -> None:
    state, reason, report, tokens, n_steps = expected
    llm = make_llm()
    run = await w.launch(llm, Fn("echo"), max_iterations=max_iterations, task="TASKTEXT")
    assert run.started
    await w.ended(run)
    row = await w.row(run)
    assert row["state"] == state
    assert (reason is None and row["reason"] is None) or reason in row["reason"]
    assert row["report"] == report
    assert (row["input_tokens"], row["output_tokens"]) == tokens
    assert row["started_at"] is not None and row["ended_at"] is not None
    stored = await w.steps(run)
    assert row["step_count"] == len(stored) == n_steps
    assert "TASKTEXT" not in json.dumps(stored)  # the task is on the row, not a step
    # every stored step decodes and renders like a chat's
    messages_to_ui_events([message_from_dict(d) for d in stored])
    assert llm.closed == 1  # the provider client is closed on every ending
    _live_nothing(w)
    assert w.mgr.ended_future(run.id) is None


async def test_an_error_reason_is_clipped_to_500_characters(w) -> None:
    run = await w.launch(ScriptLLM([], then_raise=RuntimeError("x" * 2000)))
    await w.ended(run)
    row = await w.row(run)
    assert row["state"] == "error" and len(row["reason"]) == 500


@pytest.mark.parametrize("paused_at", [0, 1])
async def test_a_sign_in_ends_the_run_and_stores_no_consent_url(w, paused_at) -> None:
    consent = "https://idp.example/consent?token=SECRETTOKEN"

    async def sign_in() -> str:
        raise MCPAuthRequired(
            "src-1", source_name="github", resource_metadata_url=consent, consent_url=consent
        )

    other = Fn("other")
    first = [call("c0", "other")] if paused_at else []
    calls = [*first, call("c1", "github"), call("c2", "other"), call("c3", "other")]
    run = await w.launch([asst("", *calls)], Fn("github", sign_in), other)
    await w.ended(run)
    row = await w.row(run)
    assert row["state"] == "needs_sign_in" and "github" in row["reason"]
    stored = await w.steps(run)
    text = json.dumps(stored) + json.dumps(row)
    assert "SECRETTOKEN" not in text and "idp.example" not in text
    results = {d["tool_result"]["tool_call_id"]: d["tool_result"] for d in stored[1:]}
    assert set(results) == {c.id for c in calls}  # every stored call has a result
    assert results["c1"]["content"] == "This tool needs a sign-in, and a sub-agent cannot sign in."
    assert "metadata" not in results["c1"]
    assert results["c2"]["content"] == results["c3"]["content"] == "Not run."
    assert other.calls == paused_at  # only the call before the pause ran
    assert run.llm.closed == 1
    _live_nothing(w)


# ── what a stored step holds (DD12) ──────────────────────────────────────


async def test_an_image_placeholder_is_replaced_and_no_image_data_is_stored(w) -> None:
    import base64
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "red").save(buf, format="PNG")
    raw = RawImage("image/png", base64.b64encode(buf.getvalue()).decode())

    async def shot() -> ToolOutput:
        return ToolOutput(f"before {image_marker(0)} after", [raw])

    run = await w.launch([asst("", call("c1", "shot")), asst("seen")], Fn("shot", shot))
    await w.ended(run)
    live_result = run.agent.messages[3].tool_result  # what the sub-agent's model saw
    assert live_result.images and "[image img_" in live_result.content
    text = json.dumps(await w.steps(run))
    assert "img_" not in text and '"images"' not in text and "base64" not in text
    assert driver.IMAGE_NOT_KEPT in text
    assert "before" in text and "after" in text


def test_encode_step_drops_images_metadata_and_every_image_id() -> None:
    from the_one.llm.base import ToolResult

    body = (
        "a\n[image img_0123456789abcdef, 8×8 PNG. To show it, use this id.]\n"
        "b img_fedcba9876543210 c"
    )
    msg = Message.tool(
        ToolResult(tool_call_id="c1", content=body, metadata={"consent_url": "https://x/y"})
    )
    stored = json.loads(driver.encode_step(msg))
    assert set(stored["tool_result"]) == {"tool_call_id", "content", "is_error"}
    assert "img_" not in stored["tool_result"]["content"]
    assert stored["tool_result"]["content"].startswith("a\n[image not kept in this record]\nb ")


async def test_a_sub_agents_secret_call_stores_the_placeholder_never_the_value(w) -> None:
    secret = await w.env.secret(
        "Api", tools=("use_secret",), pairs=[{"key": "api", "value": SIMPLE}]
    )
    await w.env.grant("ag", secret.id)
    seen: list[str] = []

    async def use_secret(**kw) -> str:
        seen.append(kw["token"])
        return f"server saw {kw['token']}"

    run = await w.launch(
        [asst("", call("c1", "use_secret", token="{{secret:api}}")), asst("done")],
        Fn("use_secret", use_secret),
        # a resolver built under another name: only the chat id on the driver's own turn
        # context leads to the parent's grants
        secrets=SecretResolver("not-the-parent"),
    )
    await w.ended(run)
    assert seen == [SIMPLE]  # the tool got the value
    stored = json.dumps(await w.steps(run))
    assert SIMPLE not in stored and "{{secret:api}}" in stored
    assert SIMPLE not in json.dumps(await w.row(run))


# ── the driver's context (DD10) ──────────────────────────────────────────


async def test_each_run_sets_its_own_turn_context_and_chat_id(w) -> None:
    parent = TurnContext(session_id="c1")
    token_turn, token_chat = current_turn.set(parent), current_chat_session_id.set("parent-chat")
    seen: list[tuple[TurnContext | None, str | None]] = []
    gate = asyncio.Event()

    async def spy() -> str:
        turn = current_turn.get()
        assert turn is not None
        turn.writes += 1  # mutating the sub-agent's own object only
        seen.append((turn, current_chat_session_id.get()))
        await gate.wait()
        return "ok"

    try:
        first = await w.launch([asst("", call("c1", "spy")), asst("x")], Fn("spy", spy), limit=1)
        second = await w.launch([asst("", call("c1", "spy")), asst("x")], Fn("spy", spy), limit=1)
        assert (first.started, second.started) == (True, False)  # the second is queued
        while len(seen) < 1:
            await asyncio.sleep(0.01)
        gate.set()  # the first ends; its slot release starts the second, from another task
        await w.ended(first)
        await w.ended(second)
    finally:
        current_turn.reset(token_turn)
        current_chat_session_id.reset(token_chat)
    assert len(seen) == 2
    (turn_a, chat_a), (turn_b, chat_b) = seen
    assert turn_a is not turn_b and parent not in (turn_a, turn_b)
    assert (chat_a, chat_b) == ("c1", "c1") and (turn_a.session_id, turn_b.session_id) == (
        "c1",
    ) * 2
    assert parent.writes == 0 and parent.session_id == "c1"  # the parent's object is untouched
    assert current_turn.get() is None and current_chat_session_id.get() is None


# ── the slot rule (DD6) ──────────────────────────────────────────────────


async def test_submit_is_synchronous_and_says_whether_the_run_started(w) -> None:
    assert not inspect.iscoroutinefunction(w.mgr.submit)
    hold = asyncio.Event()
    runs = [await w.launch(ScriptLLM([asst("r")], hold=hold), limit=2) for _ in range(3)]
    assert [r.started for r in runs] == [True, True, False]
    assert w.mgr.counts("c1") == (2, 1)
    hold.set()
    for r in runs:
        await w.ended(r)
    assert [(await w.row(r))["state"] for r in runs] == ["done"] * 3


@pytest.mark.parametrize(
    ("new_limit", "started_after_first_ends"), [(2, 1), (1, 0), (4, 2)], ids=["same", "lower", "up"]
)
async def test_queued_runs_start_in_order_under_the_limit_read_when_a_slot_frees(
    w, new_limit, started_after_first_ends
) -> None:
    holds = [asyncio.Event() for _ in range(4)]
    runs = [await w.launch(ScriptLLM([asst("r")], hold=h), limit=2) for h in holds]
    await asyncio.wait_for(runs[1].llm.entered.wait(), 3)
    assert [(await w.row(r))["state"] for r in runs] == ["running", "running", "waiting", "waiting"]
    await store.set_agent_settings(w.conn, "ag", limit=new_limit)
    holds[0].set()  # the first ends: the limit is re-read before the next queued run starts
    await w.ended(runs[0])
    await asyncio.sleep(0.2)
    rows = [(await w.row(r))["state"] for r in runs]
    assert rows[:2] == ["done", "running"]  # lowering the limit stopped nothing
    started = [s for s in rows[2:] if s == "running"]
    assert len(started) == started_after_first_ends
    if started:  # start order: the older queued run first
        assert rows[2] == "running"
    for h in holds:
        h.set()
    for r in runs:
        await w.ended(r)
    assert [(await w.row(r))["state"] for r in runs] == ["done"] * 4


async def test_two_chats_of_one_agent_count_separately(w) -> None:
    hold = asyncio.Event()
    a = await w.launch(ScriptLLM([asst("r")], hold=hold), chat="c1", limit=1)
    b = await w.launch(ScriptLLM([asst("r")], hold=hold), chat="c2", limit=1)
    c = await w.launch(ScriptLLM([asst("r")], hold=hold), chat="c1", limit=1)
    assert (a.started, b.started, c.started) == (True, True, False)
    assert (w.mgr.counts("c1"), w.mgr.counts("c2")) == ((1, 1), (1, 0))
    hold.set()
    for r in (a, b, c):
        await w.ended(r)


async def test_three_runs_with_a_delay_each_finish_side_by_side(w) -> None:
    delay = 0.4
    start = time.monotonic()
    runs = [await w.launch(ScriptLLM([asst("r")], delay=delay), limit=5) for _ in range(3)]
    for r in runs:
        await w.ended(r)
    assert time.monotonic() - start < 2 * delay


# ── one finish path ──────────────────────────────────────────────────────


@pytest.mark.parametrize("how", ["cancel-the-task", "end-turn"])
async def test_a_task_cancelled_before_its_first_step_still_ends_through_the_finish_path(
    w, how
) -> None:
    run = await w.launch([asst("never")])
    # no await between submit and the cancel: the task never ran a line of its body
    if how == "cancel-the-task":
        w.mgr._runs[run.id].runner.cancel()
        await w.ended(run)
    else:
        await w.mgr.end_turn([run.id])
        await w.settle()
    row = await w.row(run)
    assert row["state"] == "stopped_with_turn" and row["ended_at"] is not None
    assert run.llm.calls == [] and run.llm.closed == 1
    _live_nothing(w)


async def test_a_second_cancel_during_the_drivers_own_ending_cannot_interrupt_it(w) -> None:
    run = await w.launch(ScriptLLM([asst("r")], hold=asyncio.Event()))
    await asyncio.wait_for(run.llm.entered.wait(), 3)
    runner = w.mgr._runs[run.id].runner
    async with _write_lock.write_transaction(w.conn):  # the ending's write must wait for this
        stopper = asyncio.create_task(w.mgr.end_turn([run.id]))
        await asyncio.sleep(0.1)  # the driver is cancelled and is awaiting its finish task
        runner.cancel()  # the second cancel, during the ending
        await asyncio.sleep(0.1)
        assert runner.done()
    await asyncio.wait_for(stopper, 3)
    await w.settle()
    row = await w.row(run)
    assert row["state"] == "stopped_with_turn"  # the write was not interrupted
    assert run.llm.closed == 1 and w.mgr.ended_future(run.id) is None
    _live_nothing(w)


async def test_a_stuck_close_delays_neither_the_record_nor_the_slot(w) -> None:
    gate = asyncio.Event()  # the client's close never finishes (until the test opens it)
    first = await w.launch(ScriptLLM([asst("done")], close_gate=gate), limit=1)
    second = await w.launch(ScriptLLM([asst("done")]), limit=1)
    await asyncio.wait_for(asyncio.shield(w.mgr.ended_future(first.id)), 3)
    assert (await w.row(first))["state"] == "done"  # written, though the close is stuck
    await asyncio.wait_for(second.llm.entered.wait(), 3)  # and the slot is free
    assert first.llm.closed == 1
    await w.ended(second)
    # the close is bounded by the manager's timeout, so the stuck one ends by itself
    await w.settle()
    assert w.mgr._aux == set()


async def test_the_ending_is_written_once(w) -> None:
    run = await w.launch(ScriptLLM([asst("late report")], hold=(hold := asyncio.Event())))
    await asyncio.wait_for(run.llm.entered.wait(), 3)
    # something ends the row first; the run's own, later ending must not overwrite it
    assert await store.end_run(w.conn, run.id, state="stopped_by_operator") is True
    hold.set()
    await w.ended(run)
    row = await w.row(run)
    assert row["state"] == "stopped_by_operator" and row["report"] is None
    assert await w.steps(run) == []  # an ended run takes no more steps


# ── one stop path ────────────────────────────────────────────────────────


def _linger_tool(release: asyncio.Event, linger: bool) -> Fn:
    """A tool that swallows its cancel: at once, or after ``release`` is set."""
    tool = Fn("stubborn")
    tool.started = asyncio.Event()  # type: ignore[attr-defined]

    async def body() -> str:
        tool.started.set()  # type: ignore[attr-defined]
        try:
            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            if linger:
                await release.wait()
        return "swallowed"

    tool.fn = body
    return tool


@pytest.mark.parametrize("linger", [False, True], ids=["swallows-at-once", "lingers"])
async def test_a_tool_that_swallows_the_cancel_costs_no_further_model_call(w, linger) -> None:
    release = asyncio.Event()
    tool = _linger_tool(release, linger)
    llm = ScriptLLM([asst("", call("c1", "stubborn")), asst("a second model call")])
    run = await w.launch(llm, tool)
    await asyncio.wait_for(tool.started.wait(), 3)  # type: ignore[attr-defined]
    await w.mgr.end_turn([run.id])
    row = await w.row(run)
    assert row["state"] == "stopped_with_turn"  # written by the driver, or by the backstop
    assert w.mgr.counts("c1") == (0, 0)  # the slot is already free
    release.set()
    await w.settle()
    assert len(llm.calls) == 1  # the driver stopped at its next step: no further model call
    assert (await w.row(run))["state"] == "stopped_with_turn"  # and kept its ending
    assert llm.closed == 1


async def test_a_cancel_of_the_stopper_during_its_wait_abandons_only_the_shield(w) -> None:
    release = asyncio.Event()
    tool = _linger_tool(release, linger=True)
    run = await w.launch([asst("", call("c1", "stubborn")), asst("x")], tool)
    await asyncio.wait_for(tool.started.wait(), 3)  # type: ignore[attr-defined]
    stopper = asyncio.create_task(w.mgr.end_turn([run.id]))
    await asyncio.sleep(0.1)  # inside the wait, which the tool's linger makes last
    stopper.cancel()
    with pytest.raises(asyncio.CancelledError):
        await stopper
    # the inner task still completes: after the wait, it writes the stop itself
    await asyncio.wait_for(asyncio.shield(w.mgr.ended_future(run.id)), 3)
    assert (await w.row(run))["state"] == "stopped_with_turn"
    assert w.mgr.counts("c1") == (0, 0)
    release.set()
    await w.settle()


async def test_end_turn_tolerates_missing_runs_and_returns_at_once_for_none(w) -> None:
    start = time.monotonic()
    await w.mgr.end_turn([])
    assert time.monotonic() - start < 0.1
    row = await store.create_run(
        w.conn, session_id="c1", name="n", task="t", provider_name=None, provider_type=None,
        model=None, tool_call_id=None,
    )  # fmt: skip
    # a live row with no live run is ended; an id with no row is skipped silently
    await w.mgr.end_turn([row["id"], "sub_" + "0" * 16, row["id"]])
    got = await store.get(w.conn, "c1", row["id"])
    assert got["state"] == "stopped_with_turn" and got["ended_at"] is not None
    await w.mgr.end_turn([row["id"]])  # an ended row stays as it is
    assert (await store.get(w.conn, "c1", row["id"]))["state"] == "stopped_with_turn"


STOP_CALLS = {
    "end_turn": (
        lambda w, r: w.mgr.end_turn([r["a1"].id, r["a2"].id]),
        {"a1": "stopped_with_turn", "a2": "stopped_with_turn", "b1": "running", "o1": "running"},
    ),
    "stop_run": (
        lambda w, r: w.mgr.stop_run("c1", r["a1"].id, store.STOPPED_BY_AGENT),
        # the slot a1 frees starts the queued a2, which nobody stopped
        {"a1": "stopped_by_agent", "a2": "running", "b1": "running", "o1": "running"},
    ),
    "stop_chat": (
        lambda w, r: w.mgr.stop_chat("c1"),
        {"a1": "stopped_with_turn", "a2": "stopped_with_turn", "b1": "running", "o1": "running"},
    ),
    "stop_agent": (
        lambda w, r: w.mgr.stop_agent("ag"),
        {"a1": "stopped_with_turn", "a2": "stopped_with_turn", "b1": "stopped_with_turn",
         "o1": "running"},
    ),
}  # fmt: skip


@pytest.mark.parametrize("which", list(STOP_CALLS))
async def test_each_stop_call_stops_exactly_what_it_names(w, which) -> None:
    await store.set_agent_settings(w.conn, "ag", limit=1)
    hold = asyncio.Event()  # never set: every run waits in its model call
    runs = {
        "a1": await w.launch(ScriptLLM([asst("r")], hold=hold), chat="c1", limit=1),
        "a2": await w.launch(ScriptLLM([asst("r")], hold=hold), chat="c1", limit=1),
        "b1": await w.launch(ScriptLLM([asst("r")], hold=hold), chat="c2", limit=1),
        "o1": await w.launch(
            ScriptLLM([asst("r")], hold=hold), chat="c3", agent_name="other", limit=1
        ),
    }
    await asyncio.wait_for(runs["a1"].llm.entered.wait(), 3)
    assert (await w.row(runs["a2"]))["state"] == "waiting"
    call_stop, expected = STOP_CALLS[which]
    await call_stop(w, runs)
    await w.settle()
    if expected["a2"] == "running":
        await asyncio.wait_for(runs["a2"].llm.entered.wait(), 3)
    assert {k: (await w.row(r))["state"] for k, r in runs.items()} == expected
    for key, state in expected.items():
        if state != "running":  # a stopped run's client was closed
            assert runs[key].llm.closed == 1
    # a run stopped while it waited never ran
    if expected["a2"] != "running":
        assert (await w.row(runs["a2"]))["started_at"] is None and not runs[
            "a2"
        ].llm.entered.is_set()


async def test_a_listed_queued_run_is_not_started_by_another_runs_slot_release(
    w, monkeypatch
) -> None:
    hold = asyncio.Event()
    running = await w.launch(ScriptLLM([asst("r")], hold=hold), limit=1)
    queued = await w.launch(ScriptLLM([asst("r")], hold=hold), limit=1)
    unlisted = await w.launch(ScriptLLM([asst("r")], hold=hold), limit=1)
    await asyncio.wait_for(running.llm.entered.wait(), 3)
    real_end_run = store.end_run

    async def slow_for_the_queued_one(conn, run_id, **kw):
        if run_id == queued.id:  # its ending lands after the running run's slot is released
            await asyncio.sleep(0.3)
        return await real_end_run(conn, run_id, **kw)

    monkeypatch.setattr(store, "end_run", slow_for_the_queued_one)
    await w.mgr.end_turn([running.id, queued.id])
    await w.settle()
    await asyncio.wait_for(unlisted.llm.entered.wait(), 3)  # the next in line, not listed
    assert not queued.llm.entered.is_set() and queued.llm.calls == []
    row = await w.row(queued)
    assert row["state"] == "stopped_with_turn" and row["started_at"] is None
    assert queued.llm.closed == 1  # a queued run's built agent is closed
    assert (await w.row(unlisted))["state"] == "running"  # another turn's run keeps running


# ── quiet stops, the sweep, the drain ────────────────────────────────────


@pytest.mark.parametrize("case", ["chat-deleted-mid-run", "ended-before-it-began"])
async def test_a_run_whose_row_is_gone_or_ended_stops_quietly(w, case, caplog) -> None:
    caplog.set_level(logging.DEBUG)

    async def delete_the_chat() -> str:
        await ChatSessionRepository(w.conn).delete("c1")
        return "deleted"

    if case == "chat-deleted-mid-run":
        llm = ScriptLLM([asst("", call("c1", "del")), asst("never reached")])
        run = await w.launch(llm, Fn("del", delete_the_chat))
        expected_calls = 1
    else:
        llm = ScriptLLM([asst("never reached")])
        run = await w.launch(llm, state="done")  # a stop landed between submit and the start
        expected_calls = 0
    await w.ended(run)
    assert len(llm.calls) == expected_calls  # no further model call
    assert llm.closed == 1
    _live_nothing(w)
    loud = [r for r in caplog.records if r.name.startswith("the_one.subagents")]
    assert not [r for r in loud if r.levelno >= logging.WARNING]


async def test_the_startup_sweep_marks_live_rows_interrupted(w) -> None:
    rows = [
        await store.create_run(
            w.conn, session_id="c1", name="n", task="t", provider_name=None, provider_type=None,
            model=None, tool_call_id=None, state=state,
        )
        for state in ("waiting", "running", "done")
    ]  # fmt: skip
    assert await w.mgr.sweep_startup() == 2
    got = [(await store.get(w.conn, "c1", r["id"])) for r in rows]
    assert [g["state"] for g in got] == ["interrupted", "interrupted", "done"]
    assert got[0]["reason"] == "The app stopped while this sub-agent was running."


async def test_the_drain_stops_everything_live(w) -> None:
    hold = asyncio.Event()
    runs = [await w.launch(ScriptLLM([asst("r")], hold=hold), limit=1) for _ in range(2)]
    await asyncio.wait_for(runs[0].llm.entered.wait(), 3)
    await w.mgr.drain(wait_seconds=2)
    await w.settle()
    assert [(await w.row(r))["state"] for r in runs] == ["stopped_with_turn"] * 2
    assert [r.llm.closed for r in runs] == [1, 1]
    assert w.mgr.live_ids() == []


async def test_the_app_log_carries_ids_and_states_never_text(w, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    run = await w.launch(
        ScriptLLM([asst("REPORTTEXT")], then_raise=RuntimeError("boom")), task="TASKTEXT"
    )
    await w.ended(run)
    err = await w.launch(ScriptLLM([], then_raise=RuntimeError("ERRORTEXT")), task="TASKTEXT")
    await w.ended(err)
    logged = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("the_one.sub"))
    assert run.id in logged and "done" in logged
    assert "TASKTEXT" not in logged and "REPORTTEXT" not in logged and "ERRORTEXT" not in logged


def test_the_manager_module_imports_nothing_from_the_web_layer() -> None:
    import ast

    import the_one.subagents.driver as drv
    import the_one.subagents.manager as mgr

    for module in (mgr, drv):
        for node in ast.walk(ast.parse(inspect.getsource(module))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            if isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            assert not [n for n in names if n.startswith("the_one.interfaces")]


async def test_reset_cancels_and_forgets_everything_live(w) -> None:
    hold = asyncio.Event()
    runs = [await w.launch(ScriptLLM([asst("r")], hold=hold), limit=1) for _ in range(2)]
    await asyncio.wait_for(runs[0].llm.entered.wait(), 3)
    tasks = w.mgr.reset_for_test()
    await asyncio.gather(*tasks, return_exceptions=True)
    assert w.mgr.live_ids() == [] and w.mgr.counts("c1") == (0, 0) and not w.mgr._aux
