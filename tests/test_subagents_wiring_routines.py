"""M41 F1 L6 (DD13): a routine run whose agent starts sub-agents and waits for them.

Through the real lifespan and the real agent factory (the ``routine_app`` harness): a normal run
records ``ok``; one cut by its time limit records ``failed`` as today and leaves nothing running.
"""

# ruff: noqa: F811
from __future__ import annotations

import asyncio

import pytest

from tests._routine_app import ScriptLLM as _HarnessLLM
from tests._routine_app import routine_app, wait_for  # noqa: F401
from the_one.llm.base import Message, Role, ToolCall
from the_one.routines import runner
from the_one.subagents.manager import get_manager

pytestmark = pytest.mark.usefixtures("reset_lifespan_singletons")


class BranchingLLM(_HarnessLLM):
    """The parent (it holds ``start_subagent``) starts one sub-agent, waits, then replies; a
    sub-agent (it does not) sleeps ``sub_delay`` seconds, then reports."""

    sub_delay = 0.0

    async def complete(self, messages, tools=None, temperature=0.0, max_tokens=16384, **kw):
        names = {t.get("name") for t in tools or []}
        if "start_subagent" not in names:
            if self.sub_delay:
                await asyncio.sleep(self.sub_delay)
            return Message.assistant(content="the sub-agent report")
        results = sum(1 for m in messages if m.role == Role.TOOL)
        if results == 0:
            call = ToolCall(id="s", name="start_subagent", arguments={"name": "one", "task": "t"})
            return Message.assistant(content="", tool_calls=[call])
        if results == 1:
            return Message.assistant(
                content="", tool_calls=[ToolCall(id="w", name="wait_for_subagents", arguments={})]
            )
        return Message.assistant(content="all done")


@pytest.fixture
async def routines(routine_app, monkeypatch):
    h = routine_app
    llm = BranchingLLM()
    monkeypatch.setattr("the_one.agent.factory.get_provider", lambda name, **kw: llm)
    h.llm = llm  # type: ignore[assignment]
    resp = await h.api("PUT", "/api/agents/bot/subagents", json={"enabled": True})
    assert resp.status_code == 200, resp.text
    return h


async def settled() -> None:
    mgr = get_manager()
    await wait_for(lambda: not mgr.live_ids() and not mgr._aux)


async def runs_of(h, run: dict) -> list[dict]:
    resp = await h.api("GET", f"/api/chat/sessions/{run['session_id']}/subagents")
    assert resp.status_code == 200, resp.text
    return resp.json()["subagents"]


async def test_a_run_that_starts_and_waits_for_sub_agents_records_ok(routines) -> None:
    rt = await routines.routine()
    await routines.run_now(rt["id"])
    run = await routines.last_run(rt["id"])
    assert run["outcome"] == "ok", run
    await settled()
    assert [r["state"] for r in await runs_of(routines, run)] == ["done"]


async def test_a_run_cut_by_its_time_limit_fails_as_today_and_leaves_none_running(
    routines, monkeypatch
) -> None:
    monkeypatch.setattr(runner, "_TIMEOUT_FLOOR_SECONDS", 0.1)
    monkeypatch.setenv("THE_ONE_ROUTINE_RUN_TIMEOUT_SECONDS", "0.6")
    routines.llm.sub_delay = 30.0
    rt = await routines.routine()
    await routines.run_now(rt["id"])
    run = await routines.last_run(rt["id"])
    assert run["outcome"] == "failed", run
    assert run["reason"].startswith("The run took longer than 1 minute")
    await settled()
    rows = await runs_of(routines, run)
    assert [r["state"] for r in rows] == ["stopped_with_turn"]
    assert get_manager().live_ids() == []
