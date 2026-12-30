"""Sortie 38 leg 2: one start per chat. The chat record, tool changes, adoption after an
edit, and the API's refusals, each through the real agent and provider against ``PrefixAPI``.
"""

# ruff: noqa: F811 (the findings' fixtures, imported and then named as arguments)
from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from _prefix_api import thinking_sent, tools_added, tools_removed
from conftest import StubTool
from test_prefix_findings import MODEL, _step, _web_turn, api, store  # noqa: F401 (fixtures)

from the_one.agent import chat_prefix
from the_one.agent.config import AgentConfig
from the_one.agent.factory import AgentFactory, set_factory
from the_one.agent.history_repair import repair_unanswered_tool_calls
from the_one.config import settings
from the_one.connectors import inbound, registry
from the_one.connectors.base import InboundEnvelope
from the_one.connectors.manager import ConnectorManager
from the_one.connectors.stub import StubPlugin
from the_one.db._subagent_runs import set_agent_settings
from the_one.db.codec import decode_messages, encode_messages, message_from_dict
from the_one.db.connection import get_connection
from the_one.db.models import Connector
from the_one.db.repositories import (
    AgentRuleRepository,
    ChatSessionRepository,
    ConnectorRepository,
    SecretRepository,
    ToolConfigRepository,
)
from the_one.encryption import get_encryptor
from the_one.gleepglorp import settings as gg_settings
from the_one.interfaces.web import app as app_module
from the_one.llm import _anthropic_tools
from the_one.llm.anthropic_plan_provider import AnthropicPlanTokenProvider
from the_one.llm.base import Message, Role, ToolCall, ToolResult
from the_one.mcp.errors import MCPAuthRequired
from the_one.self_configuration import pending

WEATHER = "mcp__stub__weather"
SEARCH = [("thinking", "look"), ("tool", "search_tools", {"query": "weather"})]
THINK = [("thinking", "t"), ("text", "ok")]


class Weather(StubTool):
    def __init__(self, description: str = "Weather for a place.", parameters=None) -> None:
        super().__init__(WEATHER)
        self.description = description
        self.parameters = parameters or {"type": "object", "properties": {"place": {}}}
        self.signed_out = False

    async def execute(self, **kwargs: Any) -> str:
        if self.signed_out:
            raise MCPAuthRequired(
                source_id="s", source_name="stub", resource_metadata_url="", consent_url=""
            )
        return "sunny"


class Server:
    """A fake MCP provider: one tool while the server is up."""

    def __init__(self) -> None:
        self.tool: Weather | None = Weather()

    async def get_tools_for_agent(self, config, *, agent_name: str) -> list:
        return [self.tool] if self.tool is not None else []


@pytest.fixture(autouse=True)
def _forget_refusals():
    _anthropic_tools.clear_no_inline()
    yield
    _anthropic_tools.clear_no_inline()


@pytest.fixture
def server() -> Server:
    return Server()


@pytest.fixture
async def agents(store, server, monkeypatch):
    """The findings' ``bot``, with the fake server attached."""
    await _edit(store, mcp_source_ids=["src-1"])
    factory = AgentFactory(store=store, mcp_provider=server)
    monkeypatch.setattr(app_module, "_get_factory", lambda: factory)
    return store


@pytest.fixture
def searching(monkeypatch):
    """Tools are found by search, not all sent up front."""
    monkeypatch.setenv("THE_ONE_TOOL_EXPOSURE_FRACTION", "0")


async def _edit(agents, **changes: Any) -> None:
    try:
        config = await agents.load("bot")
    except KeyError:
        config = AgentConfig(name="bot", provider_config_id="prov-1", llm_model=MODEL)
    await agents.save(config.model_copy(update=changes))


async def _new(session_id: str = "c", agent: str = "bot"):
    return await app_module._create_session(agent_name=agent, session_id=session_id)


async def _turn(session, text: str) -> None:
    await _step(session.agent, text)
    await app_module._save_session_to_db(session)


async def _reopen(text: str, session_id: str = "c"):
    app_module._sessions.clear()
    await _web_turn(session_id, text)
    return app_module._sessions[session_id]


async def _stored(session_id: str = "c") -> list[Message]:
    row = await ChatSessionRepository(await get_connection()).get(session_id)
    return decode_messages(row.messages)


def _names(body: dict) -> list[str]:
    return [t["name"] for t in body["tools"]]


def _systems(body: dict) -> list[list[str]]:
    """Each mid-chat message as ``["+name", "-name"]``."""
    return [
        [
            ("+" if b["type"] == "tool_addition" else "-")
            + (b["tool"].get("name") or b["tool"]["definition"]["name"])
            for b in m["content"]
        ]
        for m in body["messages"]
        if m["role"] == "system"
    ]


def _clean_run(api, caplog, *, sessions_messages: list[Message] | None = None) -> None:
    assert api.violations == []
    assert [r for r in caplog.records if "different conversation" in r.getMessage()] == []
    for m in sessions_messages or []:
        assert m.thinking_withheld is False


def _turn_off(agent, name: str) -> None:
    del agent.tools._tools[name]
    agent._loaded_schemas[:] = [s for s in agent._loaded_schemas if s["name"] != name]
    agent._loaded_tool_names.discard(name)


def _turn_on(agent, tool) -> None:
    agent.tools.register(tool)
    agent._loaded_schemas.append(tool.to_schema())
    agent._loaded_tool_names.add(tool.name)


# ---------------------------------------------------------------- the rule holds


async def test_a_found_tool_survives_reopening_and_an_outage(
    api,
    agents,
    server,
    searching,
    caplog,
):
    api.script(SEARCH, [("thinking", "a"), ("tool", WEATHER, {})], THINK)
    session = await _new()
    first_system = None
    await _turn(session, "weather?")
    first_system = api.requests[0]["system"]
    assert tools_added(api.requests[1]) == [WEATHER]

    await _reopen("again?")
    assert api.requests[-1]["tools"] == api.requests[0]["tools"]

    server.tool = None
    await _reopen("and now?")
    assert tools_removed(api.requests[-1]) == [WEATHER]

    server.tool = Weather()
    api.script([("thinking", "b"), ("tool", WEATHER, {})], THINK)
    await _reopen("back?")
    assert _systems(api.requests[-1])[-1] == [f"+{WEATHER}"]

    stored = await _stored()
    assert api.requests[-1]["system"] == first_system
    assert all(len(_names(r)) == len(set(_names(r))) for r in api.requests)
    _clean_run(api, caplog, sessions_messages=stored)


async def test_the_same_in_a_connector_chat(api, agents, server, searching, caplog):
    from the_one.db.connector_entries import ConnectorEntryRepository

    conn = await get_connection()
    await ConnectorRepository(conn, get_encryptor(settings.data_dir)).create(
        Connector(id="conn-1", name="Test", type="stub")
    )
    await ConnectorEntryRepository(conn).pair_peer("conn-1", "peer-1", "bot")
    StubPlugin.reset_for_test()
    registry.register_for_test("stub", StubPlugin())
    envelope = InboundEnvelope(
        platform="stub",
        connector_id="conn-1",
        channel_id="ch-1",
        thread_id=None,
        peer_id="peer-1",
        peer_name=None,  # the sender's name from the first request is leg 3's
        text="hello",
        is_dm=True,
        mentions_bot=False,
    )
    api.script(SEARCH, THINK, THINK, THINK, THINK)
    set_factory(AgentFactory(store=agents, mcp_provider=server))
    try:
        from unittest.mock import AsyncMock, patch

        with patch.object(inbound, "_auto_deliver_reply", AsyncMock()):
            for tool in (Weather(), Weather(), None, Weather()):
                server.tool = tool
                await inbound.dispatch_inbound("conn-1", envelope, manager=ConnectorManager())
    finally:
        set_factory(None)
        registry.clear_for_test()
        StubPlugin.reset_for_test()

    assert len(api.requests) == 5
    assert _systems(api.requests[-1]) == [[f"+{WEATHER}"], [f"-{WEATHER}"], [f"+{WEATHER}"]]
    assert len({json.dumps(r["tools"]) for r in api.requests}) == 1
    _clean_run(api, caplog)


async def test_a_changed_definition_replaces_the_old_one(api, agents, server, caplog):
    session = await _new()
    await _turn(session, "hello")
    server.tool = Weather("Weather, with wind.")
    await _reopen("again?")

    [message] = [m for m in api.requests[-1]["messages"] if m["role"] == "system"]
    [block] = message["content"]
    assert block["tool"]["definition"]["description"] == "Weather, with wind."
    await _reopen("and again?")
    assert _systems(api.requests[-1]) == [[f"+{WEATHER}"]]
    _clean_run(api, caplog)


async def test_a_tool_turned_off_is_removed_and_cannot_run(api, agents, searching, caplog):
    api.script(SEARCH, THINK)
    session = await _new()
    await _turn(session, "weather?")
    await _edit(agents, disabled_tools=[WEATHER])

    session = await _reopen("again?")

    assert _systems(api.requests[-1])[-1] == [f"-{WEATHER}"]
    assert tools_removed(api.requests[-1]) == [WEATHER]
    result = await session.agent._execute_tool(ToolCall(id="x", name=WEATHER, arguments={}))
    assert result.is_error
    _clean_run(api, caplog, sessions_messages=await _stored())


async def test_reset_starts_again_with_the_baseline_never_removed(api, agents, searching):
    api.script(SEARCH, THINK)
    session = await _new()
    await _turn(session, "weather?")
    session.agent.reset()
    await _turn(session, "hello")

    assert WEATHER not in _names(api.requests[-1])
    assert {"search_tools", "continue"} <= set(_names(api.requests[-1]))
    assert api.violations == []


# ---------------------------------------------------------------- edits still apply


async def _add_rule(agents) -> None:
    await AgentRuleRepository(await get_connection()).create("bot", "Always say please.")


async def _add_secret(agents) -> None:
    repo = SecretRepository(await get_connection(), get_encryptor(settings.data_dir))
    secret = await repo.create("Home", "d", ["current_time"], [{"key": "city", "value": "Bath"}])
    await _edit(agents, secret_ids=[secret.id])


async def _switch_execution_off(agents) -> None:
    repo = ToolConfigRepository(await get_connection(), get_encryptor(settings.data_dir))
    for name in ("shell", "python_exec"):
        await repo.upsert(name, {}, enabled=False)


EDITS = {
    "instructions": {"system_prompt": "Answer in French."},
    "rich_visuals": {"rich_visuals": False},
    "notes": {"notes_enabled": False},
    "knowledge": {"kb_ids": ["kb-missing"]},
    "execution": {"disabled_tools": ["shell", "python_exec"]},
    "execution/global": _switch_execution_off,
    "rules": _add_rule,
    "secrets": _add_secret,
}


# Every setting on a model that runs the thinking check, one on a model that does not.
@pytest.mark.parametrize(
    "field,model", [*((field, MODEL) for field in EDITS), ("instructions", "claude-opus-4-8")]
)
async def test_an_edit_starts_a_new_record(api, agents, searching, caplog, field, model):
    api.unchecked.add("claude-opus-4-8")
    await _edit(agents, llm_model=model, notes_enabled=True)
    api.script(SEARCH, THINK)
    session = await _new()
    await _turn(session, "weather?")
    before = (await _stored())[0].prefix["sources"]
    await _edit(agents, system_prompt="")  # no change: the same record
    await _reopen("same?")
    assert (await _stored())[0].prefix["sources"] == before
    api.violations.clear()
    caplog.clear()

    edit = EDITS[field]
    if callable(edit):
        await edit(agents)
    else:
        await _edit(agents, **edit)
    fresh = await app_module._get_factory().create("bot")
    await _reopen("and now?")

    stored = await _stored()
    record = stored[0].prefix
    changed = [f for f in record["sources"] if record["sources"][f] != before.get(f)]
    assert changed == [field.split("/")[0]]
    assert stored[0].content == fresh.system_prompt
    body = api.requests[-1]
    assert body["system"][0]["text"] == fresh.system_prompt
    assert _systems(body) == [] and all(m.tool_changes is None for m in stored)
    assert WEATHER in _names(body)  # found before, still available
    checks = model == MODEL
    old_replies = [m for m in stored[:-1] if m.role == Role.ASSISTANT and m.thinking]
    assert [m.thinking_withheld for m in old_replies[:-1]] == [checks] * (len(old_replies) - 1)
    assert bool(thinking_sent(body)) is not checks
    if checks:
        assert [r for r in caplog.records if "different conversation" in r.getMessage()] == []


@pytest.mark.parametrize(
    "before,after", [(False, False), (True, True), (False, True), (True, False)]
)
async def test_a_record_from_before_the_sub_agent_hash(api, agents, caplog, before, after):
    """Squawk 0567: updating restarts nothing; a switch flipped before the first turn after
    it starts one new record."""
    await set_agent_settings(await get_connection(), "bot", enabled=before)
    session = await _new()
    await _turn(session, "hello")
    first = api.requests[0]
    del session.agent.messages[0].prefix["sources"]["subagents"]
    await app_module._save_session_to_db(session)

    await set_agent_settings(await get_connection(), "bot", enabled=after)
    await _reopen("after the update?")
    body = api.requests[-1]
    assert _systems(body) == []
    if before is after:
        assert body["system"] == first["system"] and thinking_sent(body)
    else:
        assert thinking_sent(body) == []  # a new record
        assert ("Sub-agents: be proactive" in body["system"][0]["text"]) is after
        assert ("start_subagent" in _names(body)) is after
    assert "subagents" in (await _stored())[0].prefix["sources"]
    await _reopen("and again?")
    assert api.requests[-1]["system"] == body["system"] and thinking_sent(api.requests[-1])
    assert api.violations == []


@pytest.mark.parametrize("change", [{"web_access": False}, {"memory": False}])
async def test_gleepglorp_web_access_and_memory_start_a_new_record(
    api,
    store,
    caplog,
    change,
):
    conn = await get_connection()
    gg = gg_settings.GleepGlorpSettings(enabled=True, provider_config_id="prov-1", model=MODEL)
    await gg_settings.save_settings(conn, gg)
    session = await _new(agent="GleepGlorp")
    await _turn(session, "hello")
    assert "fetch_url" in _names(api.requests[0])
    assert "Sub-agents: be proactive" not in api.requests[0]["system"][0]["text"]
    await _reopen("same?")
    assert thinking_sent(api.requests[-1])

    await gg_settings.save_settings(conn, gg.model_copy(update=change))
    await _reopen("and now?")

    body = api.requests[-1]
    assert thinking_sent(body) == [] and _systems(body) == []
    assert ("fetch_url" in _names(body)) is change.get("web_access", True)
    _clean_run(api, caplog)


async def test_what_is_not_an_edit_keeps_the_record(api, agents, server, caplog, monkeypatch):
    session = await _new()
    await _turn(session, "hello")
    first = api.requests[0]
    # A platform text that changed with an update, another exposure decision, an outage,
    # another model, and a setting that cannot be read just now.
    from the_one.agent import platform_prompt

    monkeypatch.setattr(platform_prompt, "render_platform", lambda caps: "NEW PLATFORM TEXT")
    monkeypatch.setattr(
        "the_one.agent.prompt_layers.render_platform", lambda caps: "NEW PLATFORM TEXT"
    )
    monkeypatch.setenv("THE_ONE_TOOL_EXPOSURE_FRACTION", "0")
    server.tool = None
    await _edit(agents, llm_model="claude-opus-5-6")

    async def unreadable(conn, name):
        raise OSError("disk")

    monkeypatch.setattr(chat_prefix, "_rules_field", unreadable)
    await _reopen("and now?")

    body = api.requests[-1]
    assert body["system"] == first["system"] and body["tools"] == first["tools"]
    assert thinking_sent(body)
    assert (await _stored())[0].prefix["sources"].keys() >= {"rules"}


async def test_a_setting_missing_from_the_record_but_readable_now_is_an_edit(
    api,
    agents,
    caplog,
    monkeypatch,
):
    real = chat_prefix._rules_field

    async def unreadable(conn, name):
        raise OSError("disk")

    monkeypatch.setattr(chat_prefix, "_rules_field", unreadable)
    session = await _new()
    await _turn(session, "hello")
    assert "rules" not in (await _stored())[0].prefix["sources"]

    monkeypatch.setattr(chat_prefix, "_rules_field", real)
    await _reopen("and now?")

    assert thinking_sent(api.requests[-1]) == []
    assert "rules" in (await _stored())[0].prefix["sources"]


async def test_an_agents_own_change_makes_one_new_record(api, agents, caplog):
    session = await _new()
    await _turn(session, "hello")
    await _edit(agents, system_prompt="Answer in French.")
    pending.record("bot", system_prompt="Answer in French.")
    assert await pending.apply_pending_revision("bot", session.agent)
    await _turn(session, "and now?")

    await _reopen("after?")

    assert "Answer in French." in api.requests[-1]["system"][0]["text"]
    assert len(thinking_sent(api.requests[-1])) == 1  # the reply made under the new record
    _clean_run(api, caplog)


async def test_a_chat_with_no_record_keeps_the_agents_prompt_and_starts_one(api, agents):
    session = await _new()
    await _turn(session, "hello")
    stored = await _stored()
    stored[0] = Message.system("an old or hand-written prompt")
    repo = ChatSessionRepository(await get_connection())
    row = await repo.get("c")
    await repo.update(row.model_copy(update={"messages": encode_messages(stored)}))

    await _reopen("and now?")

    assert api.requests[-1]["system"] == api.requests[0]["system"]
    assert thinking_sent(api.requests[-1]) == []
    assert (await _stored())[0].prefix["tools"]
    assert api.violations == []


@pytest.mark.parametrize("recorded", [True, False])
async def test_a_resync_takes_the_other_writers_record_without_comparing(api, agents, recorded):
    session = await _new()
    await _turn(session, "hello")
    stored = await _stored()
    stored[0] = Message.system("the other writer's prompt")
    if recorded:
        stored[0].prefix = {"tools": [], "sources": {"instructions": "newer"}, "rejected": []}
    repo = ChatSessionRepository(await get_connection())
    row = await repo.get("c")
    await repo.update(row.model_copy(update={"messages": encode_messages(stored)}))

    await app_module._resync_session_from_db(session, rebuild=False)

    head = session.agent.messages[0]
    assert head.content == (stored[0].content if recorded else session.agent.system_prompt)
    assert head.prefix["sources"] == (
        {"instructions": "newer"} if recorded else session.agent.sources
    )


# ---------------------------------------------------------------- requests


async def test_a_new_chats_first_request_is_the_agents_prompt_and_tools(api, agents):
    session = await _new()
    agent = session.agent
    tools = [agent.llm._to_anthropic_tool(s) for s in agent._compute_visible_schemas()]
    await _turn(session, "hello")

    assert api.requests[0]["system"][0]["text"] == agent.system_prompt
    assert api.requests[0]["tools"] == tools
    assert "inline-tools" not in api.headers[0].get("anthropic-beta", "")


@pytest.mark.parametrize(
    ("model", "takes"),
    [
        ("claude-opus-4-8", True),
        ("claude-opus-4-7", False),
        ("claude-opus-5", True),
        ("claude-sonnet-5", False),
        ("claude-sonnet-5-5", True),
        ("claude-haiku-4-5", False),
        ("claude-haiku-5-5", True),
        ("claude-fable-5", True),
        ("claude-mythos-5", True),
        ("claude-fable-4", False),
        ("claude-sonnet-5-6-20261101", True),
        ("claude-3-5-sonnet-latest", False),
        ("anthropic/claude-sonnet-5.6", False),
        ("gpt-5", False),
    ],
)
def test_which_models_take_changes(model, takes):
    from the_one.llm.anthropic_provider import AnthropicProvider

    assert AnthropicProvider(model=model, api_key="k").appends_changes is takes


async def test_several_calls_and_a_sign_in_pause(api, agents, server, searching, caplog):
    server.tool.signed_out = True
    api.script(
        SEARCH,
        [("thinking", "a"), ("tool", WEATHER, {}), ("tool", "current_time", {})],
        THINK,
        THINK,
    )
    session = await _new()
    await _step(session.agent, "weather?")
    assert session.agent._deferred_tool_calls is not None
    server.tool.signed_out = False
    _turn_on(session.agent, StubTool("late_tool"))
    async for _ in session.agent.resume_after_auth():
        pass
    await _turn(session, "thanks")

    body = api.requests[-1]
    assert _systems(body) == [[f"+{WEATHER}"], ["+late_tool"]]
    results = [i for i, m in enumerate(body["messages"]) if "tool_use_id" in json.dumps(m)]
    late = max(i for i, m in enumerate(body["messages"]) if m["role"] == "system")
    assert late == max(results) + 1  # after both results, before the reply
    _clean_run(api, caplog)


async def test_a_repaired_call_a_failed_turn_and_an_empty_reply(api, agents, caplog):
    session = await _new()
    await _turn(session, "hello")
    stored = await _stored()
    stored += [
        Message.user("do it"),
        Message.assistant("", tool_calls=[ToolCall(id="t1", name="current_time", arguments={})]),
    ]
    repo = ChatSessionRepository(await get_connection())
    row = await repo.get("c")
    await repo.update(row.model_copy(update={"messages": encode_messages(stored)}))
    app_module._sessions.clear()
    session = (await app_module._restore_session("c")).session
    agent = session.agent

    _turn_on(agent, StubTool("one"))
    api.fail_next("boom")
    with pytest.raises(Exception, match="boom"):
        await _step(agent, "go on")
    # An empty reply is left out; the changes around it still make one legal message.
    api.script([("thinking", "only thinking")])
    _turn_on(agent, StubTool("two"))
    await _step(agent, "again")
    _turn_on(agent, StubTool("three"))
    await _turn(session, "and again")
    await _reopen("after")

    assert _systems(api.requests[-1])[0] == ["+one", "+two", "+three"]
    assert api.violations == []


async def test_a_cancelled_turn(api, agents, caplog):
    class Stopped(StubTool):
        async def execute(self, **kwargs: Any) -> str:
            raise asyncio.CancelledError

    session = await _new()
    agent = session.agent
    await _step(agent, "hello")
    _turn_on(agent, Stopped("stopped"))
    api.script([("thinking", "a"), ("tool", "stopped", {})])
    with pytest.raises(asyncio.CancelledError):
        await _step(agent, "go")
    repair_unanswered_tool_calls(agent.messages)  # as the web's cancel does
    _turn_off(agent, "stopped")

    await _turn(session, "and now?")

    assert _systems(api.requests[-1]) == [["+stopped"], ["-stopped"]]
    _clean_run(api, caplog)


async def test_a_tool_toggled_off_and_on_sends_nothing(api, agents, caplog):
    session = await _new()
    agent = session.agent
    await _step(agent, "hello")
    tool = agent.tools.get("current_time")
    _turn_off(agent, "current_time")
    api.fail_next("boom")
    with pytest.raises(Exception, match="boom"):
        await _step(agent, "off")
    assert _systems(api.requests[-1]) == [["-current_time"]]
    _turn_on(agent, tool)

    await _step(agent, "on")

    assert _systems(api.requests[-1]) == []
    assert "inline-tools" not in api.headers[-1].get("anthropic-beta", "")
    _clean_run(api, caplog)


async def test_an_unsendable_tool_is_never_removed_by_reference(api, agents, server, caplog):
    server.tool = Weather(parameters={"type": "array"})
    session = await _new()
    await _turn(session, "hello")
    assert WEATHER not in _names(api.requests[0])
    server.tool = None

    await _reopen("and now?")

    assert _systems(api.requests[-1]) == []
    _clean_run(api, caplog)


async def test_refused_tool_messages_fall_back_to_the_full_list(api, agents, searching, caplog):
    api.refuse_inline = True
    api.script(SEARCH, THINK)
    session = await _new()

    await _turn(session, "weather?")
    await _turn(session, "and now?")

    # The search, the refused request, the full list (which changes what the search's
    # thinking was made with, so it is recovered once), its retry, the next turn.
    assert len(api.requests) == 5 and api.violations == ["tools"]
    for request, headers in zip(api.requests[2:], api.headers[2:]):
        assert _systems(request) == [] and WEATHER in _names(request)
        betas = headers["anthropic-beta"]
        assert "inline-tools" not in betas and "thinking-binding-controls" in betas


@pytest.mark.parametrize("stream", [False, True])
async def test_the_plan_header_stays_when_tool_messages_are_refused(api, stream):
    api.refuse_inline = True
    provider = AnthropicPlanTokenProvider(
        model=MODEL, access_token="tok", config={"thinking_enabled": True}
    )
    first = StubTool("t").to_schema()
    system, user = Message.system("sys"), Message.user("q")
    system.prefix = {"tools": [first], "sources": {}, "rejected": []}
    user.tool_changes = [{"add": StubTool("u").to_schema()}]

    if stream:
        assert [c async for c in provider.stream([system, user], [first])]
    else:
        await provider.complete([system, user], [first])

    refused, retry = [{b.strip() for b in h["anthropic-beta"].split(",")} for h in api.headers]
    oauth, binding = "oauth-2025-04-20", "thinking-binding-controls-2026-08-01"
    assert refused == {oauth, binding, _anthropic_tools.INLINE_BETA}
    assert retry == {oauth, binding}
    assert _names(api.requests[-1]) == ["t", "u"]


@pytest.mark.parametrize("identified", [True, False])
async def test_a_refused_added_definition_is_left_out(
    api,
    agents,
    server,
    searching,
    caplog,
    identified,
):
    api.bad_definitions[WEATHER] = identified
    api.script(SEARCH, THINK)
    session = await _new()
    await _turn(session, "weather?")

    assert [m["role"] for m in api.requests[-1]["messages"]].count("system") == 0
    record = (await _stored())[0].prefix
    assert [r["name"] for r in record["rejected"]] == [WEATHER]
    count = len(api.requests)
    await _reopen("again?")
    assert len(api.requests) == count + 1  # first time, and still left out
    assert thinking_sent(api.requests[-1])
    assert api.violations == []

    api.script(SEARCH, THINK)  # found again, unchanged: still not offered
    await _reopen("search again?")
    assert tools_added(api.requests[-1]) == []

    api.bad_definitions.clear()
    server.tool = Weather("Mended.")
    api.script(SEARCH, THINK)
    await _reopen("mended?")
    assert tools_added(api.requests[-1]) == [WEATHER]
    assert api.violations == []


async def test_a_refused_definition_in_the_first_list_is_left_out(api, agents, server, caplog):
    session = await _new()
    await _turn(session, "hello")
    first_system = api.requests[0]["system"]
    api.bad_definitions[WEATHER] = True
    count = len(api.requests)

    await _turn(session, "and now?")

    assert len(api.requests) == count + 2  # refused, then sent again
    body = api.requests[-1]
    assert WEATHER not in _names(body) and body["system"] == first_system
    assert thinking_sent(body) == []
    await _reopen("after?")
    body = api.requests[-1]
    assert len(api.requests) == count + 3 and WEATHER not in _names(body)
    assert len(thinking_sent(body)) == 1 and _systems(body) == []

    api.bad_definitions.clear()
    server.tool = Weather("Mended.")
    await _reopen("mended?")
    assert tools_added(api.requests[-1]) == [WEATHER]
    assert api.violations == []


async def test_a_rejected_tool_is_still_named_on_a_model_without_a_record(api, agents):
    await _edit(agents, llm_model="claude-sonnet-5")
    api.bad_definitions[WEATHER] = True
    session = await _new()

    with pytest.raises(Exception, match=f"rejected tool '{WEATHER}'"):
        await _step(session.agent, "hello")


@pytest.mark.parametrize("model", ["claude-sonnet-5", "claude-haiku-4-5"])
async def test_a_chat_moved_to_an_older_model_sends_no_changes(api, agents, searching, model):
    api.script(SEARCH, THINK)
    session = await _new()
    await _turn(session, "weather?")
    await _edit(agents, llm_model=model)

    await _reopen("and now?")

    body = api.requests[-1]
    assert _systems(body) == [] and "inline-tools" not in api.headers[-1].get("anthropic-beta", "")
    assert body["system"] == api.requests[0]["system"]  # the fresh prompt, unchanged here
    stored = await _stored()
    assert stored[0].prefix is None and all(m.tool_changes is None for m in stored)


# ---------------------------------------------------------------- safety and upkeep


async def test_a_revoked_secret_cannot_be_used_in_a_chat_that_listed_it(api, agents):
    await _add_secret(agents)
    session = await _new()
    await _turn(session, "hello")
    await _edit(agents, secret_ids=[])
    session = (await app_module._restore_session("c")).session

    call = ToolCall(id="x", name="current_time", arguments={"timezone": "{{secret:city}}"})
    result = await session.agent._execute_tool(call)

    assert result.is_error and "Bath" not in result.content


def test_the_old_sub_agent_switch_is_read_from_what_the_record_shows():
    """Squawk 0567: a tool added or removed mid-chat counts, and so does a refused one."""
    start = {"name": "start_subagent"}
    added, removed = Message.user("a"), Message.user("b")
    added.tool_changes = [{"add": start}]
    removed.tool_changes = [{"remove": "start_subagent"}]

    def had(first, history, rejected=()) -> bool:
        record = {"tools": first, "sources": {}, "rejected": list(rejected)}
        current = {"subagents": chat_prefix._digest(True)}
        out = chat_prefix._with_subagents_field(record, history, current)
        return out["sources"]["subagents"] == current["subagents"]

    assert had([], [added]) and not had([start], [removed])
    assert had([], [], rejected=[{"name": "start_subagent", "hash": "h"}])


def test_the_record_round_trips_and_other_shapes_are_left_out():
    head = Message.system("p")
    head.prefix = {"tools": [{"name": "t"}], "sources": {"rules": "ab"}, "rejected": []}
    user = Message.user("q")
    user.tool_changes = [{"add": {"name": "t"}}, {"remove": "u"}]
    stored = [head, user, Message.tool(ToolResult(tool_call_id="1", content="r"))]

    back = decode_messages(encode_messages(stored))
    assert back[0].prefix == head.prefix and back[1].tool_changes == user.tool_changes
    assert back[2].prefix is None and back[2].tool_changes is None
    bad = message_from_dict(
        {
            "role": "user",
            "content": "q",
            "prefix": {"tools": ["x"]},
            "tool_changes": [{"add": "x"}, 3],
            "a_key_from_a_later_version": 1,
        }
    )
    assert bad.prefix is None and bad.tool_changes is None
    assert "prefix" not in encode_messages([Message.user("q")])
