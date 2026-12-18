"""Shared apparatus for the sub-agent tool tests (M41 F1 L5): leg 4's world (a template database
behind the connection singleton, the manager) plus two stored providers, a scripted stand-in for
the factory, and a bound parent ``Agent`` holding the real four tools.

No mock library, no model, no server. A test plays the web layer: it sets ``current_turn`` with
``in_turn`` and calls ``end_turn`` itself."""

from __future__ import annotations

import contextlib
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from _subagent_env import ScriptLLM, World, asst, make_world

from the_one.agent._context import TurnContext, current_turn
from the_one.agent.config import AgentConfig
from the_one.agent.core import Agent
from the_one.agent.factory import AgentNotFoundError
from the_one.db import _subagent_runs as store
from the_one.db.models import LLMProviderConfig
from the_one.db.repositories import LLMProviderRepository
from the_one.llm.base import Message
from the_one.subagents.tool_provider import SubagentToolProvider
from the_one.tools.base import Tool, ToolRegistry

PARENT = "ag"
OWN_PROVIDER_ID = "p-own"
OTHER_PROVIDER_ID = "p-other"
PROVIDER_KEY = "sk-never-in-a-result-4271"
PROVIDER_URL = "http://never-in-a-result.invalid:4271"


class FakeFactory:
    """The part of ``AgentFactory`` the tools use: ``store``, ``_load_config`` and
    ``build_subagent``. A build returns a hand-built ``Agent`` on a ``ScriptLLM`` made from
    ``script`` (one report by default); ``before_build`` runs first (a hold, a failure);
    ``llm_factory`` replaces the client."""

    def __init__(self, store_: Any) -> None:
        self.store = store_
        self.script: list[Message] = [asst("the report")]
        self.before_build: Callable[[], Awaitable[None]] | None = None
        self.llm_factory: Callable[[], ScriptLLM] | None = None
        self.tools: list[Tool] = []
        self.built: list[Agent] = []
        self.configs: list[AgentConfig] = []

    async def _load_config(self, name: str) -> AgentConfig:
        if not await self.store.exists(name):
            raise AgentNotFoundError(f"Unknown agent: {name}")
        return await self.store.load(name)

    async def build_subagent(self, config: AgentConfig) -> Agent:
        self.configs.append(config)
        if self.before_build is not None:
            await self.before_build()
        llm = self.llm_factory() if self.llm_factory else ScriptLLM(list(self.script))
        registry = ToolRegistry()
        for tool in self.tools:
            registry.register(tool)
        agent = Agent(llm=llm, tools=registry, system_prompt="sub", max_iterations=5)
        self.built.append(agent)
        return agent

    @property
    def clients(self) -> list[ScriptLLM]:
        return [a.llm for a in self.built]  # type: ignore[misc]


@dataclass
class ToolWorld:
    world: World
    factory: FakeFactory
    parent: Agent
    tools: dict[str, Tool] = field(default_factory=dict)

    @property
    def conn(self) -> Any:
        return self.world.conn

    async def rows(self, chat: str = "c1") -> list[dict[str, Any]]:
        return await store.list_for_chat(self.conn, chat)

    async def settle(self) -> None:
        await self.world.settle()


def parent_llm(*, window: int = 128_000, bytes_per_token: float = 3.5) -> ScriptLLM:
    llm = ScriptLLM([])
    llm.max_context_tokens = window
    llm.bytes_per_token = bytes_per_token
    return llm


async def make_tool_world(tmp_path, monkeypatch, *, switch: bool = True, limit: int = 5):
    """The world, two providers (a key and a base URL that must never appear in a result), the
    stored agent ``ag`` on the first with its switch, and its bound tools."""
    world = await make_world(tmp_path, monkeypatch)
    repo = LLMProviderRepository(world.conn, world.env.enc)
    await repo.create(
        LLMProviderConfig(
            id=OWN_PROVIDER_ID,
            name="Local box",
            type="mock",
            base_url=PROVIDER_URL,
            api_key=PROVIDER_KEY,
        )
    )
    await repo.create(
        LLMProviderConfig(id=OTHER_PROVIDER_ID, name="Cloud", type="mock", base_url="http://c")
    )
    await world.env.store.save(
        AgentConfig(name=PARENT, provider_config_id=OWN_PROVIDER_ID, llm_model="big-model")
    )
    await store.set_agent_settings(world.conn, PARENT, enabled=switch, limit=limit)
    factory = FakeFactory(world.env.store)
    parent = Agent(llm=parent_llm(), tools=ToolRegistry(), system_prompt="parent")
    tools = {
        t.name: t
        for t in await SubagentToolProvider(factory).get_tools_for_agent(  # type: ignore[arg-type]
            AgentConfig(name=PARENT, subagents_enabled=True), agent_name=PARENT
        )
    }
    for tool in tools.values():
        parent.tools.register(tool)
        tool.bind_agent(parent)  # type: ignore[attr-defined]
    return ToolWorld(world, factory, parent, tools)


@contextlib.contextmanager
def in_turn(session_id: str | None = "c1", **kw: Any) -> Iterator[TurnContext]:
    """Set ``current_turn`` the way the web layer does, and reset it on exit."""
    turn = TurnContext(session_id=session_id, **kw)
    token = current_turn.set(turn)
    try:
        yield turn
    finally:
        current_turn.reset(token)
