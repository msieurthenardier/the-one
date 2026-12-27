"""The sortie 38 findings, each driven through its own code path against ``PrefixAPI``.

A request that changes what an earlier thinking block was made with is refused, the provider
recovers, and here that recovery counts as a failure. Setup checks use ``require`` (never
``assert``), so only the mismatch itself can be the failure.
"""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, patch

import pytest
from _prefix_api import PrefixAPI, recovery_warnings, require, thinking_sent, tools_added

from the_one.agent.config import AgentConfig
from the_one.agent.factory import AgentFactory, set_factory
from the_one.config import settings
from the_one.connectors import inbound, registry
from the_one.connectors.base import InboundEnvelope
from the_one.connectors.manager import ConnectorManager
from the_one.connectors.stub import StubPlugin
from the_one.db.connection import get_connection
from the_one.db.models import Connector, LLMProviderConfig
from the_one.db.repositories import (
    AgentNoteRepository,
    ConnectorRepository,
    LLMProviderRepository,
    SQLiteAgentStore,
)
from the_one.encryption import get_encryptor
from the_one.interfaces.web import app as app_module
from the_one.llm import _anthropic_append
from the_one.self_configuration import pending
from the_one.sessions import clear_for_test as clear_sessions_registry

MODEL = "claude-sonnet-5-6"
SEARCH = [("thinking", "look"), ("tool", "search_tools", {"query": "file"})]


@pytest.fixture
def api(monkeypatch, caplog):
    _anthropic_append.clear_no_binding()
    monkeypatch.delenv("THE_ONE_ANTHROPIC_EXTENDED_THINKING", raising=False)
    caplog.set_level(logging.WARNING, logger="the_one.llm._anthropic_append")
    yield PrefixAPI().install(monkeypatch)
    app_module._sessions.clear()
    clear_sessions_registry()
    pending.clear_for_test()


@pytest.fixture
async def store(isolated_db, monkeypatch) -> SQLiteAgentStore:
    conn = await get_connection()
    providers = LLMProviderRepository(conn, get_encryptor(settings.data_dir))
    await providers.create(
        LLMProviderConfig(
            id="prov-1",
            name="claude",
            type="anthropic",
            api_key="sk-test",
            base_url="",
            config={"thinking_enabled": True},
        )
    )
    agents = SQLiteAgentStore(conn)
    await agents.save(
        AgentConfig(name="bot", provider_config_id="prov-1", llm_model=MODEL, notes_enabled=True)
    )
    monkeypatch.setattr(app_module, "_get_factory", lambda: AgentFactory(store=agents))
    return agents


async def _step(agent, text: str) -> None:
    async for _ in agent.step(text):
        pass


def _no_recovery(api: PrefixAPI, caplog, kind: str) -> None:
    api.assert_no_mismatch(kind)
    assert recovery_warnings(caplog) == []


async def _web_turn(session_id: str, text: str) -> None:
    """One turn of a reopened web chat: restore (as a join does), step, save."""
    restored = await app_module._restore_session(session_id)
    require(restored.session is not None, f"restore failed: {restored.status}")
    await _step(restored.session.agent, text)
    await app_module._save_session_to_db(restored.session)


async def test_finding_1_a_tool_found_mid_turn(api, store, caplog, monkeypatch):
    monkeypatch.setenv("THE_ONE_TOOL_EXPOSURE_FRACTION", "0")  # or every tool is sent up front
    api.script(SEARCH)
    agent = await AgentFactory(store=store).create("bot")
    await _step(agent, "find a tool")

    require(len(api.requests) >= 2 and thinking_sent(api.requests[1]), "no thinking was replayed")
    require(tools_added(api.requests[1]), "no tool was found")
    _no_recovery(api, caplog, "tools")


async def test_finding_2_reopening_a_chat_drops_its_found_tools(api, store, caplog, monkeypatch):
    monkeypatch.setenv("THE_ONE_TOOL_EXPOSURE_FRACTION", "0")
    api.script(SEARCH)
    session = await app_module._create_session(agent_name="bot", session_id="chat-2")
    await _step(session.agent, "find a tool")
    await app_module._save_session_to_db(session)
    # Whatever the search itself cost is finding 1's; only the reopened turn counts here.
    api.violations.clear()
    caplog.clear()
    before = len(api.requests)

    await _web_turn("chat-2", "and now?")

    require(thinking_sent(api.requests[before]), "the reopened chat replayed no thinking")
    _no_recovery(api, caplog, "tools")


async def test_finding_3_reopening_a_chat_rebuilds_its_system_prompt(api, store, caplog):
    session = await app_module._create_session(agent_name="bot", session_id="chat-3")
    await _step(session.agent, "hello")
    await app_module._save_session_to_db(session)
    await AgentNoteRepository(await get_connection()).create(
        "bot",
        "The user likes tea.",
        untrusted=False,
        sources=[],
        origin_kind="other",
        origin_session_id=None,
        origin_label=None,
        origin_platform=None,
        origin_peer_id=None,
        origin_peer_name=None,
    )

    await _web_turn("chat-3", "and now?")

    require(thinking_sent(api.requests[1]), "the reopened chat replayed no thinking")
    _no_recovery(api, caplog, "system")


async def test_finding_4_an_agent_changes_its_own_instructions(api, store, caplog):
    agent = await AgentFactory(store=store).create("bot")
    await _step(agent, "hello")
    pending.record("bot", system_prompt="Answer in French.")
    require(await pending.apply_pending_revision("bot", agent), "nothing was applied")

    await _step(agent, "and now?")

    require(len(api.requests) == 2 and api.replies[0], "the first reply did not think")
    require("Answer in French." in str(api.requests[1]["system"]), "the change did not apply")
    _no_recovery(api, caplog, "system")
    # The old thinking is left out from the start, not after a refusal.
    assert thinking_sent(api.requests[1]) == []


async def test_finding_5_a_reply_that_alternates_thinking_and_text(api, store, caplog):
    api.script(
        [
            ("thinking", "a"),
            ("text", "Let me look."),
            ("thinking", "b"),
            ("tool", "current_time", {}),
        ]
    )
    session = await app_module._create_session(agent_name="bot", session_id="chat-5")
    await _step(session.agent, "what time is it?")

    require(len(api.requests) == 2 and len(thinking_sent(api.requests[1])) == 2, "no replay")
    _no_recovery(api, caplog, "reply")
    # And again from the stored chat.
    await app_module._save_session_to_db(session)
    app_module._sessions.clear()
    await _web_turn("chat-5", "thanks")
    require(len(thinking_sent(api.requests[2])) == 3, "the stored thinking was not replayed")
    _no_recovery(api, caplog, "reply")


async def test_finding_6_a_connector_message_is_renamed_after_its_turn(api, store, caplog):
    from the_one.db.connector_entries import ConnectorEntryRepository

    conn = await get_connection()
    connectors = ConnectorRepository(conn, get_encryptor(settings.data_dir))
    await connectors.create(Connector(id="conn-1", name="Test", type="stub"))
    await ConnectorEntryRepository(conn).pair_peer("conn-1", "peer-1", "bot")
    StubPlugin.reset_for_test()
    registry.register_for_test("stub", StubPlugin())
    envelope = InboundEnvelope(
        platform="stub",
        connector_id="conn-1",
        channel_id="ch-1",
        thread_id=None,
        peer_id="peer-1",
        peer_name="Alice",
        text="hello",
        is_dm=True,
        mentions_bot=False,
    )
    set_factory(AgentFactory(store=store))
    try:
        # Delivery has no live client here; only the two turns' requests matter.
        with patch.object(inbound, "_auto_deliver_reply", AsyncMock()):
            await inbound.dispatch_inbound("conn-1", envelope, manager=ConnectorManager())
            await inbound.dispatch_inbound("conn-1", envelope, manager=ConnectorManager())
    finally:
        set_factory(None)
        registry.clear_for_test()
        StubPlugin.reset_for_test()

    # ``dispatch_inbound`` swallows a failed turn, so read what was sent.
    require(len(api.requests) >= 2 and thinking_sent(api.requests[1]), "the second turn never ran")
    assert "[from Alice]: hello" in str(api.requests[0]["messages"])
    _no_recovery(api, caplog, "messages")
