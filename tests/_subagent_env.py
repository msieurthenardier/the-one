"""Shared apparatus for the sub-agent engine tests (M41 F1 L4): a template database behind the
connection singleton, hand-built ``Agent``s on a scripted ``FakeLLM`` that can be slowed or held,
and the launch and settle helpers. No mock library, no model, no server."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Any

from conftest import FakeLLM

from tests._secret_env import Env, make_env
from the_one.agent.config import AgentConfig
from the_one.agent.core import Agent
from the_one.db import _subagent_runs as store
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository
from the_one.llm.base import Message, TokenUsage, ToolCall
from the_one.subagents.manager import SubagentManager, get_manager
from the_one.tools.base import Tool, ToolRegistry

USAGE = TokenUsage(input_tokens=10, output_tokens=5)
PARAMS: dict[str, Any] = {"type": "object", "properties": {}, "required": []}


class ScriptLLM(FakeLLM):
    """``FakeLLM`` that can sleep per call, wait on ``hold`` before answering, raise once the
    script is used up, and counts its closes. ``entered`` is set at the first call."""

    def __init__(
        self,
        responses: list[Message],
        *,
        delay: float = 0.0,
        hold: asyncio.Event | None = None,
        then_raise: Exception | None = None,
        close_gate: asyncio.Event | None = None,
    ) -> None:
        super().__init__(responses)
        self.delay = delay
        self.hold = hold
        self.then_raise = then_raise
        self.close_gate = close_gate
        self.entered = asyncio.Event()
        self.closed = 0

    async def complete(self, messages, tools=None, *args, **kwargs):  # type: ignore[override]
        self.entered.set()
        if self.hold is not None:
            await self.hold.wait()
        if self.delay:
            await asyncio.sleep(self.delay)
        if not self.responses and self.then_raise is not None:
            raise self.then_raise
        return await super().complete(messages, tools, *args, **kwargs)

    async def aclose(self) -> None:
        self.closed += 1
        if self.close_gate is not None:
            await self.close_gate.wait()


class Fn(Tool):
    """A tool whose body is a coroutine function; counts its calls."""

    parameters = PARAMS

    def __init__(self, name: str, fn: Any = None) -> None:
        super().__init__()
        self.name = name
        self.description = name
        self.fn = fn
        self.calls = 0

    async def execute(self, **kwargs: Any) -> str:
        self.calls += 1
        if self.fn is None:
            return f"{self.name} ok"
        return await self.fn(**kwargs)


def call(cid: str, name: str, **args: Any) -> ToolCall:
    return ToolCall(id=cid, name=name, arguments=args)


def asst(text: str = "", *calls: ToolCall, usage: TokenUsage | None = USAGE, **kw: Any) -> Message:
    return Message.assistant(text, tool_calls=list(calls), usage=usage, **kw)


@dataclass
class Launched:
    id: str
    chat: str
    agent: Agent
    llm: ScriptLLM
    started: bool


@dataclass
class World:
    env: Env
    mgr: SubagentManager

    @property
    def conn(self):
        return self.env.conn

    async def launch(
        self,
        llm: ScriptLLM | list[Message],
        *tools: Tool,
        chat: str = "c1",
        task: str = "go",
        limit: int = 5,
        agent_name: str = "ag",
        max_iterations: int = 20,
        state: str = store.WAITING,
        secrets: Any = None,
    ) -> Launched:
        """Create a run row and submit a hand-built agent. Nothing is awaited after ``submit``
        returns, so a caller can cancel the run before it took a step."""
        llm = llm if isinstance(llm, ScriptLLM) else ScriptLLM(llm)
        registry = ToolRegistry()
        for tool in tools:
            registry.register(tool)
        agent = Agent(
            llm=llm,
            tools=registry,
            system_prompt="sys",
            max_iterations=max_iterations,
            secrets=secrets,
        )
        row = await store.create_run(
            self.conn,
            session_id=chat,
            name="n",
            task=task,
            provider_name="p",
            provider_type="mock",
            model="m",
            tool_call_id=None,
            state=state,
        )
        started = self.mgr.submit(row, agent, task, agent_name, limit)
        return Launched(row["id"], chat, agent, llm, started)

    async def row(self, run: Launched) -> dict[str, Any]:
        got = await store.get(self.conn, run.chat, run.id)
        assert got is not None
        return got

    async def steps(self, run: Launched) -> list[dict[str, Any]]:
        return [json.loads(text) for _, text in await store.steps(self.conn, run.id)]

    async def ended(self, run: Launched, timeout: float = 5.0) -> None:
        """Wait for the run's ended future, then for every manager task (the close) to finish."""
        future = self.mgr.ended_future(run.id)
        if future is not None:
            await asyncio.wait_for(asyncio.shield(future), timeout)
        await self.settle(timeout)

    async def settle(self, timeout: float = 5.0) -> None:
        async def _quiet() -> None:
            while self.mgr._aux:
                await asyncio.sleep(0.01)

        await asyncio.wait_for(_quiet(), timeout)

    async def chat(self, session_id: str, agent: str = "ag") -> None:
        await ChatSessionRepository(self.conn).create(
            ChatSession(id=session_id, agent_name=agent, title="t")
        )


async def make_world(tmp_path, monkeypatch) -> World:
    env = await make_env(tmp_path, monkeypatch)
    await env.store.save(AgentConfig(name="ag"))
    await env.store.save(AgentConfig(name="other"))
    world = World(env, get_manager())
    world.mgr.stop_wait_seconds = 0.4  # shortened for tests: the real wait is 5 seconds
    world.mgr.close_timeout_seconds = 0.5
    for sid in ("c1", "c2"):
        await world.chat(sid)
    await world.chat("c3", "other")
    return world


async def close_world(world: World) -> None:
    tasks = world.mgr.reset_for_test()
    await asyncio.gather(*tasks, return_exceptions=True)
    world.mgr.stop_wait_seconds = 5.0
    world.mgr.close_timeout_seconds = 5.0
    await world.env.conn.close()
