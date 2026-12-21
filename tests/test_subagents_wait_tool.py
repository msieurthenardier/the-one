"""M41 F1 L5 (DD7, DD14): ``wait_for_subagents`` and ``stop_subagent``: scope, check-in,
delivery once and only if returned, sizing to the parent's budget, and stopping."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any

import pytest
from _subagent_env import Fn, ScriptLLM, asst, call, close_world
from _subagent_tools_env import ToolWorld, in_turn, make_tool_world, parent_llm

from the_one.agent._governor import govern_tool_content, governor_defaults
from the_one.db import _subagent_runs as store
from the_one.subagents import results
from the_one.subagents import tools as tools_mod
from the_one.subagents.manager import get_manager
from the_one.subagents.wait_tools import WaitForSubagentsTool

START, WAIT, STOP = "start_subagent", "wait_for_subagents", "stop_subagent"


@pytest.fixture
async def tw(tmp_path, monkeypatch):
    t = await make_tool_world(tmp_path, monkeypatch)
    t.tools[WAIT].interval_seconds = 0.25  # the seam: a short check-in, no long sleep
    yield t
    await close_world(t.world)


async def start(tw: ToolWorld, **kw: Any) -> str:
    kw.setdefault("name", "job")
    kw.setdefault("task", "do it")
    return await tw.tools[START].execute(**kw)


async def wait(tw: ToolWorld, **kw: Any) -> str:
    return await tw.tools[WAIT].execute(**kw)


async def ended_row(tw: ToolWorld, name: str, report: str | None, *, state=store.DONE) -> dict:
    """A finished run made straight in the store (no live run behind it)."""
    row = await store.create_run(
        tw.conn,
        session_id="c1",
        name=name,
        task="t",
        provider_name="Local box",
        provider_type="mock",
        model="m",
        tool_call_id=None,
    )
    await store.end_run(tw.conn, row["id"], state=state, report=report)
    return row


def holding(tw: ToolWorld, hold: asyncio.Event) -> None:
    tw.factory.llm_factory = lambda: ScriptLLM([asst("final report")], hold=hold)


# ── scope ────────────────────────────────────────────────────────────────


async def test_nothing_to_wait_for_and_a_mix_of_handles_in_one_result(tw) -> None:
    with in_turn() as turn:
        assert "nothing to wait for" in await wait(tw)
        assert "nothing to wait for" in await wait(tw, ids=[])
        turn.subagent_runs.append("sub_" + "0" * 16)  # an id with no row is skipped silently
        assert "nothing to wait for" in await wait(tw)
        delivered = await ended_row(tw, "old", "old report")
        await store.claim_delivered(tw.conn, [delivered["id"]])
        await ended_row(tw, "fresh", "fresh report", state=store.STOPPED_BY_AGENT)
        hold = asyncio.Event()
        holding(tw, hold)
        await start(tw, name="busy")  # s3
        text = await wait(tw, ids=["S3", "s2", "s1", "s9", "bogus", "s1"])
    lines = text.split("\n\n")
    assert len(lines) == 5  # s1 listed once; each handle has its own block
    assert lines[0].startswith('s3 "busy": still running (model big-model)')
    assert lines[1].startswith('s2 "fresh": you stopped it.\nIts last message before it ended:')
    assert "fresh report" in lines[1]
    assert lines[2] == 's1 "old": ended; you already received its report.'
    assert lines[3] == "s9: no sub-agent with that handle in this chat."
    assert lines[4].startswith("bogus: no sub-agent")
    await get_manager().end_turn(turn.subagent_runs)


async def test_no_ids_covers_only_this_turn_and_explicit_ids_reach_an_earlier_one(tw) -> None:
    with in_turn() as first:
        await start(tw, name="early")
        await tw.world.ended(_Id(first.subagent_runs[0]))
    await get_manager().end_turn(first.subagent_runs)
    hold = asyncio.Event()
    holding(tw, hold)
    with in_turn() as second:
        await start(tw, name="late")
        text = await wait(tw)  # waits one check-in: s2 is still running
        assert "s2" in text and "s1" not in text and "still running" in text
        # a run that had already ended answers at once, however long the interval
        tw.tools[WAIT].interval_seconds = 30.0
        began = time.monotonic()
        text = await asyncio.wait_for(wait(tw, ids=["s1"]), 3)
        assert time.monotonic() - began < 2
        assert text.startswith('s1 "early": finished.\nReport:\nthe report')
    await get_manager().end_turn(second.subagent_runs)


class _Id:
    def __init__(self, run_id: str) -> None:
        self.id = run_id


# ── check-in and delivery ────────────────────────────────────────────────


async def test_a_check_in_names_live_runs_and_a_later_wait_delivers_once(tw) -> None:
    gate = asyncio.Event()

    async def block(**_: Any) -> str:
        await gate.wait()
        return "done"

    tw.factory.tools = [Fn("fetch", block)]
    tw.factory.llm_factory = lambda: ScriptLLM(
        [asst("", call("c1", "fetch")), asst("all done, report")]
    )
    with in_turn() as turn:
        await start(tw, name="slow")
        for _ in range(200):  # until the assistant step with its tool call is recorded
            if (await tw.rows())[0]["step_count"] >= 1:
                break
            await asyncio.sleep(0.01)
        began = time.monotonic()
        check_in = await wait(tw)
        assert 0.2 <= time.monotonic() - began < 3
        assert 's1 "slow": still running (model big-model)' in check_in
        assert "1 steps, last tool: fetch." in check_in
        assert (await tw.rows())[0]["delivered_at"] is None
        gate.set()
        text = await wait(tw)
        assert text == 's1 "slow": finished.\nReport:\nall done, report'
        assert (await tw.rows())[0]["delivered_at"] is not None
        again = await wait(tw)
    assert again == 's1 "slow": ended; you already received its report.'
    await get_manager().end_turn(turn.subagent_runs)


@pytest.mark.parametrize("second_cancel", [False, True], ids=["one-cancel", "two-cancels"])
async def test_a_cancel_around_the_claim_releases_what_it_won(tw, monkeypatch, second_cancel):
    row = await ended_row(tw, "r", "a report")
    real = store.claim_delivered
    entered, release = asyncio.Event(), asyncio.Event()

    async def slow_claim(conn, ids):
        won = await real(conn, ids)  # written ...
        entered.set()
        await release.wait()  # ... but the call is cancelled before it returns
        return won

    monkeypatch.setattr(store, "claim_delivered", slow_claim)
    with in_turn() as turn:
        turn.subagent_runs.append(row["id"])
        task = asyncio.create_task(wait(tw))
        await asyncio.wait_for(entered.wait(), 5)
        task.cancel()
        if second_cancel:
            await asyncio.sleep(0)
            task.cancel()
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        await asyncio.gather(*tools_mod._held)
    monkeypatch.setattr(store, "claim_delivered", real)
    assert (await tw.rows())[0]["delivered_at"] is None  # never marked without being returned
    with in_turn() as turn:
        turn.subagent_runs.append(row["id"])
        assert "a report" in await wait(tw)  # it arrives on the next call


async def test_two_concurrent_waits_deliver_a_report_to_one(tw) -> None:
    row = await ended_row(tw, "r", "the one report")
    with in_turn() as turn:
        turn.subagent_runs.append(row["id"])
        texts = await asyncio.gather(wait(tw), wait(tw))
    carrying = [t for t in texts if "the one report" in t]
    already = [t for t in texts if t == 's1 "r": ended; you already received its report.']
    assert (len(carrying), len(already)) == (1, 1)


async def test_a_report_claimed_elsewhere_reads_already_received(tw, monkeypatch) -> None:
    row = await ended_row(tw, "r", "a report")
    real = store.list_for_chat

    async def stale(conn, session_id):  # the row is read, then another waiter claims it
        rows = await real(conn, session_id)
        await store.claim_delivered(conn, [row["id"]])
        return rows

    monkeypatch.setattr(store, "list_for_chat", stale)
    with in_turn() as turn:
        turn.subagent_runs.append(row["id"])
        text = await wait(tw)
    assert text == 's1 "r": ended; you already received its report.'


async def test_a_claimed_report_that_did_not_fit_is_released(tw, monkeypatch) -> None:
    first = await ended_row(tw, "r", "x" * 4000)
    second = await ended_row(tw, "s", "y" * 4000)
    monkeypatch.setattr(WaitForSubagentsTool, "_available_bytes", lambda self: 420)
    with in_turn() as turn:
        turn.subagent_runs.extend([first["id"], second["id"]])
        text = await wait(tw)
    assert "xxx" in text and "yyy" not in text and "did not fit" in text
    rows = {r["id"]: r for r in await tw.rows()}
    assert rows[first["id"]]["delivered_at"] is not None  # delivered
    assert rows[second["id"]]["delivered_at"] is None  # claimed, then released


async def test_a_cancel_during_a_wait_marks_nothing_and_leaves_the_runs_to_the_turn(tw) -> None:
    hold = asyncio.Event()
    holding(tw, hold)
    tw.tools[WAIT].interval_seconds = 30.0
    with in_turn() as turn:
        await start(tw)
        task = asyncio.create_task(wait(tw))
        await asyncio.sleep(0.1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert (await tw.rows())[0]["state"] in (store.WAITING, store.RUNNING)
    await get_manager().end_turn(turn.subagent_runs)  # the web layer's finally
    row = (await tw.rows())[0]
    assert (row["state"], row["delivered_at"]) == (store.STOPPED_WITH_TURN, None)


async def test_wait_and_stop_answer_after_the_switch_goes_off_but_start_and_list_refuse(tw) -> None:
    hold = asyncio.Event()
    holding(tw, hold)
    with in_turn() as turn:
        await start(tw)
        await store.set_agent_settings(tw.conn, "ag", enabled=False)
        for name, kw in ((START, {"name": "x", "task": "y"}), ("list_subagent_models", {})):
            with pytest.raises(ValueError, match="turned off"):
                await tw.tools[name].execute(**kw)
        assert "still running" in await wait(tw)
        assert (await tw.tools[STOP].execute(id="s1")).startswith('Stopped s1 "job"')
        ghost = type(tw.tools[WAIT])("ghost", tw.factory)
        for tool, kw in ((ghost, {}), (type(tw.tools[STOP])("ghost", tw.factory), {"id": "s1"})):
            with pytest.raises(ValueError, match="no longer exists"):
                await tool.execute(**kw)
    await get_manager().end_turn(turn.subagent_runs)


# ── sizing ───────────────────────────────────────────────────────────────

OLLAMA = (128_000, 3.5, 56_000)
ANTHROPIC = (200_000, 3.7, 92_500)


@pytest.mark.parametrize("density", [OLLAMA, ANTHROPIC], ids=["ollama", "anthropic"])
async def test_a_result_fits_the_parents_budget_and_held_reports_arrive_next(tw, density) -> None:
    window, per_token, budget = density
    tw.parent.llm = parent_llm(window=window, bytes_per_token=per_token)
    assert tw.parent._govern("x" * budget) == "x" * budget  # the governor's own budget
    assert len(tw.parent._govern("x" * (budget + 1)).encode()) > budget  # marker added: clipped
    ids = []
    for i, ch in enumerate("ABCD"):
        row = await ended_row(tw, f"r{i}", ch * 40_000 + "é" * 20_000)
        ids.append(row["id"])
    seen: list[str] = []
    with in_turn() as turn:
        turn.subagent_runs.extend(ids)
        for _ in range(4):
            text = await wait(tw)
            assert len(text.encode()) <= budget - results.MARGIN_BYTES < budget
            fraction, floor, ceiling = governor_defaults()
            assert (
                govern_tool_content(
                    text,
                    window,
                    fraction=fraction,
                    floor=floor,
                    ceiling=ceiling,
                    bytes_per_token=per_token,
                )
                == text
            )
            assert tw.parent._govern(text) == text
            assert "\ufffd" not in text and results.CUT_LINE in text
            got = [c for c in "ABCD" if f"\n{c * 50}" in text]
            seen += got
            if "ready but did not fit" not in text:
                break
    assert sorted(seen) == list("ABCD")  # each report arrived, once
    for row in await tw.rows():
        assert row["delivered_at"] is not None


@pytest.mark.parametrize(
    ("report", "cut"),
    [("x" * 1000, False), ("x" * 1001, True), ("é" * 501, True), ("é" * 500, False)],
    ids=["exactly-a-third", "one-over", "multibyte-over", "multibyte-exact"],
)
def test_one_report_takes_at_most_a_third_cut_on_a_character_boundary(report, cut) -> None:
    row = {
        "id": "sub_1",
        "seq": 1,
        "name": "n",
        "state": store.DONE,
        "reason": None,
        "report": report,
        "delivered_at": None,
        "model": "m",
        "step_count": 1,
        "started_at": None,
    }
    text, delivered = results.build_wait_result(
        [results.WaitItem("s1", row)], avail_bytes=3000, now=datetime.now(timezone.utc)
    )
    assert delivered == ["sub_1"] and (results.CUT_LINE in text) is cut
    body = text.split("Report:\n", 1)[1].replace("\n" + results.CUT_LINE, "")
    assert len(body.encode()) <= 1000 and "\ufffd" not in text
    if not cut:
        assert body == report


def test_the_check_in_interval_default_floor_and_bad_values(monkeypatch) -> None:
    monkeypatch.delenv(results.CHECKIN_ENV, raising=False)
    assert results.checkin_seconds() == 900
    for raw, want in (("30", 30), ("2", 5), ("0", 5), ("-4", 5), ("soon", 900), ("nan", 900)):
        monkeypatch.setenv(results.CHECKIN_ENV, raw)
        assert results.checkin_seconds() == want


async def test_the_loops_limit_is_the_interval_plus_a_minute(tw, monkeypatch) -> None:
    tool = tw.tools[WAIT]
    tool.interval_seconds = None
    monkeypatch.setenv(results.CHECKIN_ENV, "20")
    assert tool.call_timeout_seconds == 80
    monkeypatch.setenv(results.CHECKIN_ENV, "900")  # read at call time
    assert tool.call_timeout_seconds == 960
    assert tw.tools[START].call_timeout_seconds is None  # the other three keep the default


# ── stop_subagent ────────────────────────────────────────────────────────


async def test_stop_ends_one_run_as_stopped_by_the_agent_and_keeps_its_steps(tw) -> None:
    gate = asyncio.Event()

    async def block(**_: Any) -> str:
        await gate.wait()
        return "x"

    tw.factory.tools = [Fn("fetch", block)]
    tw.factory.llm_factory = lambda: ScriptLLM([asst("", call("c1", "fetch")), asst("late")])
    stop = tw.tools[STOP].execute
    with in_turn() as turn:
        await start(tw, name="one")
        for _ in range(200):
            if (await tw.rows())[0]["step_count"] >= 1:
                break
            await asyncio.sleep(0.01)
        assert await stop(id=" S1 ") == 'Stopped s1 "one". Its steps so far are kept.'
        row = (await tw.rows())[0]
        assert (row["state"], row["step_count"] >= 1) == (store.STOPPED_BY_AGENT, True)
        assert await stop(id="s1") == 's1 "one" had already ended: you stopped it.'
        assert await stop(id="s7") == "s7: no sub-agent with that handle in this chat."
        for bad in (None, "", "one", "s0"):
            with pytest.raises(ValueError, match="handle"):
                await stop(id=bad)
    await get_manager().end_turn(turn.subagent_runs)


async def test_stopping_a_queued_run_ends_it_before_it_ever_runs(tmp_path, monkeypatch) -> None:
    t = await make_tool_world(tmp_path, monkeypatch, limit=1)
    try:
        hold = asyncio.Event()
        holding(t, hold)
        with in_turn() as turn:
            await start(t, name="a")
            await start(t, name="b")
            assert (await t.tools[STOP].execute(id="s2")).startswith('Stopped s2 "b"')
            rows = {r["name"]: r for r in await t.rows()}
            assert rows["b"]["state"] == store.STOPPED_BY_AGENT and rows["b"]["started_at"] is None
            assert rows["a"]["state"] in (store.WAITING, store.RUNNING)
        await get_manager().end_turn(turn.subagent_runs)
    finally:
        await close_world(t.world)
