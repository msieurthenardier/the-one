"""M41 F1 L5 (DD3, DD5, DD11): the tool family's gate and factory hook, ``list_subagent_models``,
the refused names, the shared governor function and the trust list."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

import pytest
from _subagent_env import ScriptLLM, close_world
from _subagent_tools_env import PROVIDER_KEY, PROVIDER_URL, in_turn, make_tool_world

from the_one.agent import _governor, tool_names
from the_one.agent._context import TurnContext
from the_one.agent.config import AgentConfig
from the_one.agent.factory import AgentFactory
from the_one.db import _subagent_runs as store
from the_one.llm.model_listing import ModelListingError
from the_one.secret_store.refused import is_refused_tool
from the_one.subagents import tools as tools_mod
from the_one.subagents.tool_provider import SubagentToolProvider
from the_one.tools.builtins import _TOOL_CLASSES

NAMES = ["list_subagent_models", "start_subagent", "wait_for_subagents", "stop_subagent"]


def test_the_names_the_turn_field_and_the_trust_list() -> None:
    assert list(tool_names.SUBAGENT_TOOL_NAMES) == NAMES
    assert tool_names.START_SUBAGENT_TOOL_NAME == "start_subagent"
    one, two = TurnContext(), TurnContext()
    assert one.subagent_runs == [] and one.subagent_runs is not two.subagent_runs
    from the_one.agent.taint import TRUSTED_TOOL_NAMES

    assert not set(NAMES) & set(TRUSTED_TOOL_NAMES)
    assert all(is_refused_tool(n) for n in NAMES)
    assert not set(NAMES) & set(_TOOL_CLASSES)  # not built-ins: the built-in route lists these
    static = Path(tools_mod.__file__).parents[1] / "interfaces" / "web" / "static"
    assert not [p for p in static.rglob("*.js") if any(n in p.read_text() for n in NAMES)]


async def test_the_provider_gives_four_tools_only_when_on_and_makes_no_database_call(
    monkeypatch,
) -> None:
    async def no_db() -> Any:
        raise AssertionError("the provider touched the database")

    monkeypatch.setattr("the_one.db.connection.get_connection", no_db)
    provider = SubagentToolProvider()
    on = AgentConfig(name="ag", subagents_enabled=True)
    tools = await provider.get_tools_for_agent(on, agent_name="ag")
    assert [t.name for t in tools] == NAMES and all(t._agent_name == "ag" for t in tools)
    for reserved in ("default", "Default", "GleepGlorp", "gleepglorp"):
        assert await provider.get_tools_for_agent(on, agent_name=reserved) == []
    assert await provider.get_tools_for_agent(AgentConfig(name="ag"), agent_name="ag") == []


async def test_the_factory_registers_seeds_and_binds_only_when_on(tmp_path, monkeypatch) -> None:
    w = await make_tool_world(tmp_path, monkeypatch)
    try:

        class _LLM(ScriptLLM):
            pass

        monkeypatch.setattr("the_one.agent.factory.get_provider", lambda name, **kw: _LLM([]))
        store_ = w.world.env.store
        for name, over in (
            ("on", {}),
            # outside every filter: none of these touches the four tools
            ("filtered", {"disabled_tools": NAMES, "enabled_tools": ["read_file"]}),
            ("overridden", {"tool_overrides": {n: {"x": 1} for n in NAMES}}),
            ("off", {}),
        ):
            await store_.save(
                AgentConfig(
                    name=name,
                    provider_config_id="p-own",
                    llm_model="m",
                    **over,  # type: ignore[arg-type]
                )
            )
            await store.set_agent_settings(w.conn, name, enabled=name != "off")
        factory = AgentFactory(store=store_, mcp_provider=None, kb_provider=None)

        def visible(agent) -> set[str]:
            return {s["name"] for s in agent._compute_visible_schemas()}

        for name in ("on", "filtered", "overridden"):
            agent = await factory.create(name)
            assert set(NAMES) <= set(agent.tools.tool_names) and set(NAMES) <= visible(agent)
            assert all(agent.tools.get(n)._agent is agent for n in NAMES)  # bound
            assert all(agent.tools.get(n)._agent_name == name for n in NAMES)
            assert all(agent.tools.get(n)._factory is factory for n in NAMES)

        # off: nothing new, and the prompt and starting schemas are what a provider that
        # returns nothing would give (the build before this leg)
        class _Nothing:
            async def get_tools_for_agent(self, config, *, agent_name):
                return []

        baseline = AgentFactory(
            store=store_, mcp_provider=None, kb_provider=None, subagents_provider=_Nothing()
        )
        off, base = await factory.create("off"), await baseline.create("off")
        assert not set(NAMES) & set(off.tools.tool_names) and not set(NAMES) & visible(off)
        assert off.system_prompt == base.system_prompt
        assert off._compute_visible_schemas() == base._compute_visible_schemas()
        assert sorted(off.tools.tool_names) == sorted(base.tools.tool_names)

        # GleepGlorp's build path asserts the switch is off
        with pytest.raises(AssertionError):
            await factory._build(
                AgentConfig(
                    name="GleepGlorp",
                    provider_config_id="p-own",
                    llm_model="m",
                    subagents_enabled=True,
                ),
                gleepglorp=True,
            )
    finally:
        await close_world(w.world)


# ── list_subagent_models ─────────────────────────────────────────────────


@pytest.fixture
async def tw(tmp_path, monkeypatch):
    t = await make_tool_world(tmp_path, monkeypatch)
    yield t
    await close_world(t.world)


def listing(monkeypatch, models=None, raises=None, hang=False):
    async def fake(provider):
        if hang:
            await asyncio.Event().wait()
        if raises is not None:
            raise raises
        return models

    monkeypatch.setattr("the_one.llm.model_listing.list_models_for_provider", fake)


async def test_the_overview_names_providers_and_the_agents_own(tw) -> None:
    with in_turn():
        text = await tw.tools["list_subagent_models"].execute()
    assert text.splitlines()[:2] == [
        "Providers: Cloud (mock), Local box (mock).",
        "You run on Local box (mock), model big-model.",
    ]
    assert PROVIDER_KEY not in text and PROVIDER_URL not in text


async def test_a_listing_shows_what_the_provider_reports_filters_and_caps(tw, monkeypatch) -> None:
    models = [
        {"id": "alpha-1", "name": "Alpha One", "context_length": 8000, "capabilities": ["tools"]},
        {"id": "beta", "name": "beta", "context_length": None, "capabilities": ["vision"]},
        {"id": "gamma", "name": "Gamma"},
    ]
    listing(monkeypatch, models)
    tool = tw.tools["list_subagent_models"]
    text = await tool.execute(provider="cloud")
    assert text.splitlines() == [
        "Cloud (mock) models:",
        "alpha-1 (Alpha One), context 8000 tokens, uses tools",
        "beta, no tool support",
        "gamma (Gamma)",
    ]
    assert (await tool.execute(provider="Cloud", search=" ONE ")).splitlines()[1:] == [
        "alpha-1 (Alpha One), context 8000 tokens, uses tools"
    ]
    assert "no models match" in await tool.execute(provider="Cloud", search="zzz")
    listing(monkeypatch, [{"id": f"m{i:03}", "name": f"m{i:03}"} for i in range(130)])
    lines = (await tool.execute(provider="Cloud")).splitlines()
    assert len(lines) == 1 + 100 + 1 and lines[-1].startswith("...and 30 more")
    with pytest.raises(ValueError, match="The providers are: Cloud, Local box"):
        await tool.execute(provider="nobody")


@pytest.mark.parametrize("how", ["listing-error", "plain-exception", "timeout"], ids=lambda s: s)
async def test_a_failed_listing_is_a_plain_error_that_leaks_nothing(
    tw, monkeypatch, caplog, how
) -> None:
    leak = f"detail {PROVIDER_KEY} {PROVIDER_URL}"
    if how == "listing-error":
        listing(monkeypatch, raises=ModelListingError(502, leak))
    elif how == "plain-exception":
        listing(monkeypatch, raises=RuntimeError(leak))
    else:
        monkeypatch.setattr(tools_mod, "LISTING_TIMEOUT_SECONDS", 0.1)
        listing(monkeypatch, hang=True)
    caplog.set_level(logging.DEBUG)
    with pytest.raises(ValueError) as err:
        await tw.tools["list_subagent_models"].execute(provider="Local box")
    assert str(err.value) == tools_mod.LISTING_FAILED
    assert "directly" in str(err.value)
    for secret in (PROVIDER_KEY, PROVIDER_URL, "detail"):
        assert secret not in str(err.value) and secret not in caplog.text


# ── the shared budget function and the placeholder refusal ───────────────


@pytest.mark.parametrize(
    ("window", "per_token", "want"),
    [
        (128_000, 3.5, 56_000),
        (200_000, 3.7, 92_500),
        (1_000, 4.0, 64_000),  # a small window is floored to 128k tokens first
        (None, 4.0, 64_000),
        (10_000_000, 4.0, 262_144),  # the ceiling
    ],
)
def test_the_budget_function_is_the_governors(window, per_token, want) -> None:
    fraction, floor, ceiling = _governor.governor_defaults()
    got = _governor.tool_result_budget_bytes(
        window, fraction=fraction, floor=floor, ceiling=ceiling, bytes_per_token=per_token
    )
    assert got == want
    # the governor clips at exactly this size
    kw = dict(fraction=fraction, floor=floor, ceiling=ceiling, bytes_per_token=per_token)
    assert _governor.govern_tool_content("x" * want, window, **kw) == "x" * want
    assert _governor.govern_tool_content("x" * (want + 1), window, **kw) != "x" * (want + 1)
    assert _governor.tool_result_budget_bytes(window, **{**kw, "floor": 70_000}) >= 70_000


async def test_a_secret_placeholder_in_a_start_is_refused_before_it_runs(tw) -> None:
    from the_one.agent.config import AgentConfig as Cfg
    from the_one.secret_store.runtime import SecretResolver

    secret = await tw.world.env.secret("Home", tools=("start_subagent",))  # as if stored so
    await tw.world.env.store.save(
        Cfg(name="ag", provider_config_id="p-own", llm_model="big", secret_ids=[secret.id])
    )
    tw.parent._secrets = SecretResolver("ag")
    from the_one.llm.base import ToolCall

    call = ToolCall(
        id="t1",
        name="start_subagent",
        arguments={"name": "x", "task": "use {{secret:home_city}}"},
    )
    with in_turn() as turn:
        result = await tw.parent._execute_tool(call)
    assert result.is_error
    assert result.content == "Secret `home_city` can't be used with the tool `start_subagent`."
    assert await tw.rows() == [] and turn.subagent_runs == []
    assert tw.factory.built == []  # refused before `execute` ran: nothing was even built
