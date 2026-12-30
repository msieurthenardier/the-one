"""M41 F1 L4 (DD9): a sub-agent's copied config and its build by the real factory.

The notes layer, the routine tools and the self-configuration surface stay out; everything keyed
by the parent's name (rules, secrets, tools, knowledge) is the parent's.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from _subagent_env import ScriptLLM
from conftest import StubTool

from tests._agent_mcp_world import KEY2, SID, world
from tests._secret_env import make_env
from the_one.agent.config import AgentConfig
from the_one.agent.factory import AgentFactory
from the_one.agent.tool_names import SUBAGENT_TOOL_NAMES
from the_one.db import _notes
from the_one.db.models import MCPSource
from the_one.db.repositories import (
    AgentNoteRepository,
    AgentRuleRepository,
    MCPSourceRepository,
    SQLiteAgentStore,
)
from the_one.mcp._tool_provider import MCPToolProvider
from the_one.notes.tool_provider import NotesToolProvider
from the_one.routines.tool_provider import RoutineToolProvider
from the_one.subagents.config import subagent_config
from the_one.subagents.prompt import SUBAGENT_PROMPT

PERSONA = "PERSONA-TEXT-OF-THE-PARENT"
NOTE = "NOTE-TEXT-OF-THE-PARENT"
RULE = "RULE-TEXT-OF-THE-OPERATOR"
SURFACE_TOOL = "mcp__self-configuration__update_my_description"


@pytest.fixture
async def env(tmp_path, monkeypatch):
    e = await make_env(tmp_path, monkeypatch)
    yield e
    await e.conn.close()


async def _sources(env) -> None:
    repo = MCPSourceRepository(env.conn, env.enc)
    await repo.create(
        MCPSource(
            id="sc-1",
            name="self-configuration",
            type="streamable-http",
            config={"url": "http://x", "self_configuration": {"agent": "parent"}},
        )
    )
    await repo.create(
        MCPSource(id="gh-1", name="github", type="streamable-http", config={"url": "http://y"})
    )


async def _provider(env) -> None:
    await env.conn.execute(
        "INSERT OR IGNORE INTO llm_providers (id, name, type, base_url, created_at, updated_at)"
        " VALUES ('p-parent', 'p', 'mock', '', 't', 't')"
    )
    await env.conn.commit()


async def _parent(env, **over: Any) -> AgentConfig:
    await _provider(env)
    base: dict[str, Any] = dict(
        name="parent",
        description="the parent",
        provider_config_id="p-parent",
        llm_model="big-model",
        system_prompt=PERSONA,
        disabled_tools=["web_search"],
        kb_ids=["kb-1"],
        secret_ids=[],
        mcp_source_ids=["gh-1", "sc-1", "gone-1"],
        tool_overrides={"shell": {"timeout": 5}},
        mcp_overrides={"self-configuration": {"stale": 1}, "github": {"enabled_tools": ["a"]}},
        max_iterations=7,
        chat_history_retention_days=9,
        rich_visuals=True,
    )
    await env.store.save(AgentConfig(**{**base, **over}))
    await env.store.set_notes_enabled("parent", True)
    await env.store.set_routines_self_config("parent", enabled=True)
    await env.conn.execute(
        "UPDATE agents SET subagents_enabled = 1, subagents_limit = 3 WHERE name = 'parent'"
    )
    await env.conn.commit()
    return await env.store.load("parent")


async def test_the_copy_changes_the_named_fields_and_nothing_else(env) -> None:
    await _sources(env)
    parent = await _parent(env)
    before = parent.model_dump()
    sub = await subagent_config(parent, provider_config_id="p-sub", llm_model="small-model")
    after, original = sub.model_dump(), parent.model_dump()
    assert original == before  # the parent's own config is not touched
    changed = {k for k in after if after[k] != original[k]}
    assert changed == {
        "provider_config_id",
        "llm_model",
        "system_prompt",
        "notes_enabled",
        "routines_self_config_enabled",
        "subagents_enabled",
        "rich_visuals",
        "mcp_source_ids",
        "mcp_overrides",
    }
    assert sub.name == "parent" and sub.system_prompt == SUBAGENT_PROMPT
    assert (sub.provider_config_id, sub.llm_model) == ("p-sub", "small-model")
    assert not (sub.notes_enabled or sub.routines_self_config_enabled or sub.subagents_enabled)
    assert not sub.rich_visuals
    # the surface is dropped; a source whose row cannot be loaded stays
    assert sub.mcp_source_ids == ["gh-1", "gone-1"] and parent.mcp_source_ids[1] == "sc-1"
    assert sub.mcp_overrides == {"github": {"enabled_tools": ["a"]}}
    assert "self-configuration" in parent.mcp_overrides
    assert sub.mcp_source_ids is not parent.mcp_source_ids
    assert sub.mcp_overrides is not parent.mcp_overrides
    assert (sub.max_iterations, sub.disabled_tools, sub.kb_ids) == (7, ["web_search"], ["kb-1"])


async def test_a_parent_with_no_overrides_and_no_sources_copies_cleanly(env) -> None:
    parent = await _parent(env, mcp_source_ids=[], mcp_overrides=None, tool_overrides=None)
    sub = await subagent_config(parent, provider_config_id="p", llm_model="m")
    assert sub.mcp_source_ids == [] and sub.mcp_overrides is None and sub.tool_overrides is None


# ── the build ────────────────────────────────────────────────────────────


class RecordingMCP:
    """An MCP provider that hands out the surface's tool only when the config names its row,
    and records which source ids each build asked it about."""

    def __init__(self) -> None:
        self.asked: list[list[str]] = []

    async def get_tools_for_agent(self, config: AgentConfig, agent_name: str | None = None):
        self.asked.append(list(config.mcp_source_ids))
        tools = [StubTool("mcp__github__list_repos", agent_name=agent_name)]
        if "sc-1" in config.mcp_source_ids:
            tools.append(StubTool(SURFACE_TOOL, agent_name=agent_name))
        return tools


@pytest.fixture
def clients(monkeypatch) -> list[ScriptLLM]:
    made: list[ScriptLLM] = []

    def get_provider(name: str, **kw: Any) -> ScriptLLM:
        made.append(ScriptLLM([]))
        return made[-1]

    monkeypatch.setattr("the_one.agent.factory.get_provider", get_provider)
    return made


async def _world(env) -> tuple[AgentFactory, RecordingMCP, AgentConfig, Any]:
    await _sources(env)
    secret = await env.secret("Weather key", tools=("shell",), pairs=[{"key": "wx", "value": "v"}])
    parent = await _parent(env, secret_ids=[secret.id])
    await AgentRuleRepository(env.conn).create("parent", RULE)
    await AgentNoteRepository(env.conn).create(
        "parent",
        NOTE,
        untrusted=False,
        sources=[],
        origin_kind="other",
        origin_session_id=None,
        origin_label=None,
        origin_platform=None,
        origin_peer_id=None,
        origin_peer_name=None,
    )
    mcp = RecordingMCP()
    return AgentFactory(store=env.store, mcp_provider=mcp, kb_provider=None), mcp, parent, secret


async def test_the_built_sub_agent_has_the_parents_tools_less_four_families(env, clients) -> None:
    factory, mcp, parent_cfg, secret = await _world(env)
    parent = await factory.create("parent")
    sub = await factory.build_subagent(
        await subagent_config(parent_cfg, provider_config_id="p-parent", llm_model="m")
    )
    notes = {
        t.name
        for t in await NotesToolProvider().get_tools_for_agent(parent_cfg, agent_name="parent")
    }
    routines = {
        t.name
        for t in await RoutineToolProvider().get_tools_for_agent(parent_cfg, agent_name="parent")
    }
    # the factory's own provider gives the parent the four sub-agent tools (its switch is on)
    assert set(SUBAGENT_TOOL_NAMES) <= set(parent.tools.tool_names)
    assert notes and routines and SURFACE_TOOL in parent.tools.tool_names
    gone = notes | routines | {SURFACE_TOOL} | set(SUBAGENT_TOOL_NAMES)
    assert set(parent.tools.tool_names) - gone == set(sub.tools.tool_names)
    assert not gone & set(sub.tools.tool_names)
    # no connection to the surface was asked for, and it is not in the starting schemas
    assert "sc-1" not in mcp.asked[-1] and "sc-1" in mcp.asked[0]
    assert not gone & {s["name"] for s in sub._compute_visible_schemas()}
    text = sub.system_prompt
    assert SUBAGENT_PROMPT in text and RULE in text and "Weather key" in text
    assert PERSONA not in text and NOTE not in text
    assert _notes.NOTES_HEADING not in text and "<saved_notes>" not in text
    # the parent's own text still has them: the difference is the build, not the data
    assert PERSONA in parent.system_prompt and NOTE in parent.system_prompt
    # Squawk 0567: the sentence is the parent's alone, and not for a model without tools.
    assert "Sub-agents: be proactive" in parent.system_prompt
    assert "Sub-agents: be proactive" not in text
    assert "Sub-agents: be proactive" not in parent.degraded_system_prompt
    assert sub.max_iterations == 7
    assert sub._secrets is not None and sub._secrets.agent_name == "parent"


async def test_a_sub_agent_build_leaves_the_parents_next_build_as_it_was(env, clients) -> None:
    factory, _, parent_cfg, _ = await _world(env)
    first = await factory.create("parent")
    await factory.build_subagent(
        await subagent_config(parent_cfg, provider_config_id="p-parent", llm_model="m")
    )
    again = await factory.create("parent")
    assert sorted(again.tools.tool_names) == sorted(first.tools.tool_names)
    assert (
        again.system_prompt.split("\n\n---\n\n")[:-1]
        == first.system_prompt.split("\n\n---\n\n")[:-1]
    )


async def test_a_sub_agent_build_does_not_change_the_parents_cached_tool_rows(
    tmp_path, monkeypatch
) -> None:
    async with world(tmp_path, monkeypatch) as w:
        await w.save_agent("par", KEY2)
        first = await w.build_tools("par")
        row = await w.cache.get("par", SID)
        assert row is not None
        cfg = await SQLiteAgentStore(w.conn, w.encryptor).load("par")
        sub_cfg = await subagent_config(cfg, provider_config_id=None, llm_model="m")
        sub_tools = await MCPToolProvider().get_tools_for_agent(sub_cfg, agent_name="par")
        assert {t.name for t in sub_tools} == set(first)
        assert await w.cache.get("par", SID) == row  # the same row, as it was
        assert set(await w.build_tools("par")) == set(first)  # the parent's next build


@pytest.mark.parametrize("how", ["raises", "cancelled"])
async def test_a_failed_or_cancelled_build_closes_the_client_it_made(
    env, clients, monkeypatch, how
) -> None:
    factory, *_ = await _world(env)
    gate = asyncio.Event()

    async def failing_list(self):
        if how == "raises":
            raise RuntimeError("tool config store down")
        await gate.wait()

    monkeypatch.setattr("the_one.db.repositories.ToolConfigRepository.list", failing_list)
    if how == "raises":
        with pytest.raises(RuntimeError):
            await factory.create("parent")
    else:
        task = asyncio.create_task(factory.create("parent"))
        await asyncio.sleep(0.1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert len(clients) == 1 and clients[0].closed == 1


async def test_the_default_build_is_unchanged_by_the_new_options(env, clients) -> None:
    factory, _, _, _ = await _world(env)
    agent = await factory.create("parent")
    assert NOTE in agent.system_prompt and PERSONA in agent.system_prompt
    assert clients[0].closed == 0  # a good build closes nothing
