"""Sortie 38 leg 3: date and note updates, a deleted note, the notes page's "pending" mark,
a connector sender's name and the web cache's rebuild, each through the real agent and
provider against ``PrefixAPI``.
"""

# ruff: noqa: F811 (fixtures, imported and then named as arguments)
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from _prefix_api import tools_removed
from test_chat_prefix import (  # noqa: F401 (fixtures)
    MODEL,
    SEARCH,
    THINK,
    WEATHER,
    Weather,
    _add_secret,
    _clean_run,
    _edit,
    _forget_refusals,
    _names,
    _new,
    _reopen,
    _stored,
    _systems,
    _turn,
    agents,
    api,
    searching,
    server,
    store,
)

from the_one import time_zones
from the_one.agent import chat_prefix, prompt_layers
from the_one.connectors import inbound, registry
from the_one.connectors.base import InboundEnvelope
from the_one.connectors.manager import ConnectorManager
from the_one.connectors.stub import StubPlugin
from the_one.db.codec import encode_messages, messages_to_ui_events
from the_one.db.connection import get_connection
from the_one.db.models import Connector
from the_one.db.repositories import (
    AgentNoteRepository,
    ChatSessionRepository,
    ConnectorRepository,
)
from the_one.encryption import get_encryptor
from the_one.gleepglorp import settings as gg_settings
from the_one.gleepglorp.notes import GleepGlorpNoteRepository
from the_one.interfaces.web import api as web_api
from the_one.interfaces.web import app as app_module
from the_one.interfaces.web import mcp_oauth_flow
from the_one.llm.base import Message, Role, ToolCall, ToolResult

SUNDAY = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)
TUESDAY = datetime(2026, 12, 29, 12, tzinfo=timezone.utc)
ORIGIN = {
    "untrusted": False,
    "sources": [],
    "origin_kind": "web",
    "origin_session_id": None,
    "origin_label": None,
    "origin_platform": None,
    "origin_peer_id": None,
    "origin_peer_name": None,
}


@pytest.fixture
def clock(monkeypatch):
    """The time, set by the test, read in a zone that does not follow the host's."""
    monkeypatch.setattr(time_zones, "detect_system_zone", lambda: "UTC")
    now = [SUNDAY]
    monkeypatch.setattr(time_zones, "utcnow", lambda: now[0])
    return now


async def _note(text: str):
    note, _ = await AgentNoteRepository(await get_connection()).create("bot", text, **ORIGIN)
    return note


def _sent(body: dict) -> list[list[str]]:
    """The text blocks of each user message that is not a tool result."""
    out = []
    for m in body["messages"]:
        if m["role"] != "user":
            continue
        content = m["content"]
        if isinstance(content, str):
            out.append([content])
        elif all(b["type"] == "text" for b in content):
            out.append([b["text"] for b in content])
    return out


def _updates(body: dict) -> list[str]:
    return [t for texts in _sent(body) for t in texts if t.startswith("[Update:")]


async def _restore(session_id: str = "c"):
    app_module._sessions.clear()
    return (await app_module._restore_session(session_id)).session


# ---------------------------------------------------------------- date and notes


@pytest.mark.parametrize("what", ["date", "zone"])
async def test_a_later_date_goes_before_the_next_message_once(api, agents, clock, caplog, what):
    session = await _new()
    await _turn(session, "hello")
    if what == "date":
        clock[0] = TUESDAY
        expected = "December 29, 2026"
    else:
        setting = time_zones.TimeZoneSetting(mode="zone", zone="Pacific/Kiritimati")
        await time_zones.save_setting(await get_connection(), setting)
        expected = "Pacific/Kiritimati"

    for _ in range(3):  # reopened without a turn: nothing is recorded yet
        await _restore()
    assert (await _stored())[0].prefix["date"] in api.requests[0]["system"][0]["text"]
    await _reopen("what day is it?")

    body = api.requests[-1]
    assert body["system"] == api.requests[0]["system"]
    [update] = _updates(body)
    assert update.startswith("[Update: Today is ") and expected in update
    assert _sent(body)[-1] == [update, "what day is it?"]
    stored = await _stored()
    assert stored[0].prefix["date"] == update[len("[Update: ") : -1]

    await _reopen("and again?")

    assert _updates(api.requests[-1]) == [update]
    _clean_run(api, caplog, sessions_messages=await _stored())


async def test_an_added_or_changed_note_is_sent_and_no_longer_pending(api, agents, clock, caplog):
    note = await _note("Likes tea")
    session = await _new()
    await _turn(session, "hello")

    await _note("Lives in Bath")

    async def pending() -> list[bool]:
        listed = await web_api.list_agent_notes("bot", session_id="c")
        return [n["pending"] for n in listed["notes"]]

    assert await pending() == [False, True]
    await _reopen("where do I live?")

    body = api.requests[-1]
    assert body["system"] == api.requests[0]["system"]
    [update] = _updates(body)
    assert update.startswith("[Update: these saved notes replace the earlier ones.]\nNotes:")
    assert "<saved_notes>\n[1] Likes tea\n[2] Lives in Bath\n</saved_notes>" in update
    assert await pending() == [False, False]
    app_module._sessions.clear()
    assert await pending() == [False, False]  # from the stored row too

    repo = AgentNoteRepository(await get_connection())
    await repo.update_by_operator("bot", note.id, "Likes coffee")
    await _reopen("what do I drink?")

    assert "[1] Likes coffee" in _updates(api.requests[-1])[-1]
    assert len(_updates(api.requests[-1])) == 2
    _clean_run(api, caplog, sessions_messages=await _stored())


async def test_gleepglorp_gets_note_updates_under_its_own_heading(api, store, caplog):
    conn = await get_connection()
    gg = gg_settings.GleepGlorpSettings(enabled=True, provider_config_id="prov-1", model=MODEL)
    await gg_settings.save_settings(conn, gg)
    session = await _new(agent="GleepGlorp")
    await _turn(session, "hello")

    await GleepGlorpNoteRepository(conn).create("GleepGlorp", "Uses the dark theme", **ORIGIN)
    await _reopen("what theme?")

    [update] = _updates(api.requests[-1])
    assert "setup facts and preferences about this app" in update
    assert "[1] Uses the dark theme" in update
    _clean_run(api, caplog)


async def test_a_deleted_note_starts_a_new_record_without_its_text(api, agents, caplog):
    await _note("Likes tea")
    session = await _new()
    await _turn(session, "hello")
    secret = await _note("The door code is under the mat")
    await _reopen("noted?")
    assert "under the mat" in _updates(api.requests[-1])[0]

    await AgentNoteRepository(await get_connection()).delete("bot", secret.id)
    await _reopen("and now?")

    body = api.requests[-1]
    assert "under the mat" not in str(body)
    assert "Likes tea" in body["system"][0]["text"]
    assert _updates(body) == []
    stored = await _stored()
    assert "under the mat" not in encode_messages(stored)
    assert [m.context_update for m in stored] == [None] * len(stored)
    _clean_run(api, caplog)


async def test_a_date_that_cannot_be_read_changes_nothing(api, agents, clock, caplog, monkeypatch):
    session = await _new()
    await _turn(session, "hello")
    recorded = (await _stored())[0].prefix

    def broken(*args, **kwargs):
        raise ValueError("no zone")

    monkeypatch.setattr(time_zones, "date_line", broken)
    clock[0] = TUESDAY
    await _reopen("and now?")

    assert _updates(api.requests[-1]) == []
    assert api.requests[-1]["system"] == api.requests[0]["system"]
    assert (await _stored())[0].prefix == recorded
    _clean_run(api, caplog)


async def test_a_layer_left_out_by_a_failed_read_is_added_later(api, agents, monkeypatch):
    await _add_secret(agents)

    async def broken(*args):
        raise RuntimeError("locked")

    with monkeypatch.context() as patched:
        patched.setattr(prompt_layers, "load_secrets_block", broken)
        session = await _new()
        await _turn(session, "hello")
    assert "secret:city" not in api.requests[0]["system"][0]["text"]
    assert "secrets" not in (await _stored())[0].prefix["sources"]

    await _reopen("and now?")

    assert "secret:city" in api.requests[-1]["system"][0]["text"]
    assert "secrets" in (await _stored())[0].prefix["sources"]


async def test_an_update_waits_while_the_request_ends_with_a_tool_result(api, agents, clock):
    session = await _new()
    await _turn(session, "hello")
    clock[0] = TUESDAY
    agent = (await _restore()).agent
    agent.messages.append(Message.tool(ToolResult(tool_call_id="x", content="r")))

    chat_prefix.before_request(agent, agent._compute_visible_schemas())

    assert [m.context_update for m in agent.messages] == [None] * len(agent.messages)
    assert "December 27" in agent.messages[0].prefix["date"]
    agent.messages.append(Message.user("next"))
    chat_prefix.before_request(agent, agent._compute_visible_schemas())
    assert "December 29" in agent.messages[-1].context_update
    assert "December 29" in agent.messages[0].prefix["date"]


async def test_a_message_added_without_a_turn_keeps_the_record(api, agents, clock, caplog):
    session = await _new()
    await _turn(session, "hello")
    clock[0] = TUESDAY
    session = await _restore()
    head = session.agent.messages[0].prefix

    assert await app_module._RoutineTurnHost().append_marked_message("c", "approved", {})

    stored = await _stored()
    assert stored[-1].content == "approved" and stored[-1].context_update is None
    assert stored[0].prefix["sources"] == head["sources"] and stored[0].prefix["date"]
    await _reopen("and now?")
    body = api.requests[-1]
    assert body["system"] == api.requests[0]["system"]
    assert len(_updates(body)) == 1
    _clean_run(api, caplog, sessions_messages=await _stored())


async def test_the_record_and_updates_stay_out_of_the_transcript_and_the_api(api, agents, clock):
    session = await _new()
    await _turn(session, "hello")
    clock[0] = TUESDAY
    await _reopen("and now?")
    stored = await _stored()

    detail = await web_api.get_chat_session("c")

    assert stored[0].prefix and stored[-2].context_update
    for message in detail["messages"]:
        assert not {"prefix", "tool_changes", "context_update"} & set(message)
    assert "Update:" not in str(messages_to_ui_events(stored))
    from the_one.db._chat_search import extract_texts

    assert "Update:" not in str(extract_texts(encode_messages(stored)))


# ---------------------------------------------------------------- connector chats


async def _inbound(text: str) -> None:
    envelope = InboundEnvelope(
        platform="stub",
        connector_id="conn-1",
        channel_id="ch-1",
        thread_id=None,
        peer_id="peer-1",
        peer_name="Alice",
        text=text,
        is_dm=True,
        mentions_bot=False,
    )
    with patch.object(inbound, "_auto_deliver_reply", AsyncMock()):
        await inbound.dispatch_inbound("conn-1", envelope, manager=ConnectorManager())


@pytest.fixture
async def connector(agents):
    from the_one.agent.factory import set_factory
    from the_one.db.connector_entries import ConnectorEntryRepository

    conn = await get_connection()
    connectors = ConnectorRepository(conn, get_encryptor(app_module.settings.data_dir))
    await connectors.create(Connector(id="conn-1", name="Test", type="stub"))
    await ConnectorEntryRepository(conn).pair_peer("conn-1", "peer-1", "bot")
    StubPlugin.reset_for_test()
    registry.register_for_test("stub", StubPlugin())
    set_factory(app_module._get_factory())
    yield
    set_factory(None)
    registry.clear_for_test()
    StubPlugin.reset_for_test()


async def test_a_connector_chat_gets_updates_too(api, agents, connector, clock, caplog):
    await _inbound("hello")
    clock[0] = TUESDAY
    await _note("Likes tea")

    await _inbound("and now?")

    body = api.requests[-1]
    assert body["system"] == api.requests[0]["system"]
    date, notes = _updates(body)[0].split("\n", 1)
    assert "December 29" in date and "Likes tea" in notes
    assert _sent(body)[-1][-1] == "[from Alice]: and now?"
    _clean_run(api, caplog)


async def test_another_models_connector_request_is_as_before(api, agents, connector):
    await _edit(agents, llm_model="claude-sonnet-5")

    await _inbound("hello")

    assert _sent(api.requests[0]) == [["hello"]]  # the name is added after the turn, as before


# ---------------------------------------------------------------- the web cache


async def _other_writer(
    *, title: str | None = None, text: str | None = "from Alice", given: str | None = None
) -> None:
    repo = ChatSessionRepository(await get_connection())
    row = await repo.get("c")
    update: dict = {}
    if text:
        stored = await _stored()
        stored += [Message.user(text), Message.assistant("noted")]
        if given:
            stored[0].prefix["date"] = given
        update["messages"] = encode_messages(stored)
    if title:
        update["title"] = title
    await repo.update(row.model_copy(update=update))


async def _web_message(session, text: str) -> None:
    await app_module._locked_message_processing(session, text, "web", None)


async def test_a_changed_chat_gets_a_fresh_agent_before_its_turn(api, agents, clock, caplog):
    session = await _new()
    await _turn(session, "hello")
    old = session.agent
    closed = []
    old.aclose = AsyncMock(side_effect=lambda: closed.append(True))
    await _other_writer()
    clock[0] = TUESDAY

    await _web_message(session, "and now?")

    assert session.agent is not old and closed == [True]
    body = api.requests[-1]
    assert "December 29" in _updates(body)[0]
    assert ["from Alice"] in _sent(body)
    _clean_run(api, caplog)


async def test_a_rebuild_also_applies_an_edit(api, agents, caplog):
    session = await _new()
    await _turn(session, "hello")
    await _edit(agents, system_prompt="Answer in French.")
    await _other_writer()

    await _web_message(session, "and now?")

    assert "Answer in French." in api.requests[-1]["system"][0]["text"]


@pytest.mark.parametrize("why", ["title", "pause", "resume", "other model", "marked message"])
async def test_no_rebuild(api, agents, why, monkeypatch):
    if why == "other model":
        await _edit(agents, llm_model="claude-sonnet-5")
    session = await _new()
    await _turn(session, "hello")
    old = session.agent
    await _other_writer(title="Renamed", text=None if why == "title" else "x")
    if why == "pause":
        old._deferred_tool_calls = [ToolCall(id="p", name="current_time", arguments={})]
    if why == "resume":
        monkeypatch.setattr(mcp_oauth_flow, "_resuming", {"c"})
    history = list(old.messages)
    spy = AsyncMock(wraps=chat_prefix.refresh_agent)
    monkeypatch.setattr(chat_prefix, "refresh_agent", spy)

    if why == "marked message":
        # A write between the restore and the lock, so the re-sync in there has work.
        restore = app_module._get_or_restore_session

        async def restore_then_write(sid: str):
            restored = await restore(sid)
            await _other_writer(text="later")
            return restored

        monkeypatch.setattr(app_module, "_get_or_restore_session", restore_then_write)
        await app_module._RoutineTurnHost().append_marked_message("c", "approved", {})
        session = app_module._sessions["c"]
    else:
        await app_module._resync_session_from_db(session)

    assert session.title == "Renamed" or why == "marked message"
    # A rename and a marked message start no turn: no rebuild is even asked for.
    assert spy.await_count == (0 if why in ("title", "marked message") else 1)
    if why != "marked message":  # that path restores, which builds, before it takes the lock
        assert session.agent is old
    if why == "title":
        assert old.messages == history
    elif why != "marked message":
        assert [m.content for m in session.agent.messages[-2:]] == ["x", "noted"]


@pytest.mark.parametrize("which", ["the comparison", "every adoption"])
async def test_an_adoption_that_fails_does_not_lose_the_chat(api, agents, monkeypatch, which):
    session = await _new()
    await _turn(session, "hello")
    old = session.agent
    await _other_writer()
    adopt = chat_prefix.adopt_history

    def failing(agent, stored, *, compare=True):
        if compare or which == "every adoption":
            raise RuntimeError("cannot adopt")
        adopt(agent, stored, compare=compare)

    monkeypatch.setattr(chat_prefix, "adopt_history", failing)
    built = []
    create = app_module._get_factory().create

    async def spy(name: str):
        agent = await create(name)
        agent.aclose = AsyncMock()
        built.append(agent)
        return agent

    monkeypatch.setattr(app_module._get_factory(), "create", spy)

    await _web_message(session, "and now?")

    assert session.agent is old
    [unused] = built
    unused.aclose.assert_awaited_once()
    texts = [m.content for m in await _stored() if m.role != Role.SYSTEM]
    assert texts == ["hello", "ok", "from Alice", "noted", "and now?", "ok"]


@pytest.mark.parametrize("during", ["the build", "the close"])
async def test_a_cancelled_rebuild_leaves_the_whole_chat(api, agents, monkeypatch, during):
    session = await _new()
    await _turn(session, "hello")
    old = session.agent
    await _other_writer()
    started, release, closed = asyncio.Event(), asyncio.Event(), []

    async def slow(*_: object) -> None:
        started.set()
        await release.wait()
        closed.append(True)

    if during == "the build":
        monkeypatch.setattr(app_module._get_factory(), "create", slow)
    else:
        old.aclose = slow
    task = asyncio.create_task(app_module._resync_session_from_db(session))
    await asyncio.wait_for(started.wait(), 5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert (session.agent is old) is (during == "the build")
    texts = [m.content for m in session.agent.messages if m.role != Role.SYSTEM]
    assert texts == ["hello", "ok", "from Alice", "noted"]
    release.set()
    for _ in range(5):
        await asyncio.sleep(0)
    assert closed == ([] if during == "the build" else [True])  # the close is not cut short


@pytest.mark.parametrize("how", ["fails", "is slow"])
async def test_a_rebuild_that_cannot_be_made_keeps_the_stored_record(
    api, agents, server, searching, clock, caplog, monkeypatch, how
):
    api.script(SEARCH, THINK)
    session = await _new()
    await _turn(session, "weather?")
    old = session.agent
    # The other writer's record is newer than this agent: comparing would send an old date.
    await _other_writer(given="Today is a later day.")
    clock[0] = TUESDAY
    old._loaded_schemas.clear()
    old._loaded_tool_names.clear()

    async def create(name: str):
        if how == "fails":
            raise RuntimeError("no provider")
        await asyncio.sleep(5)

    monkeypatch.setattr(app_module._get_factory(), "create", create)
    monkeypatch.setattr(chat_prefix, "REBUILD_TIMEOUT_S", 0.05)

    await _web_message(session, "and now?")

    assert session.agent is old
    assert WEATHER in old._loaded_tool_names
    body = api.requests[-1]
    assert body["system"] == api.requests[0]["system"] and _updates(body) == []
    assert tools_removed(body) == [] and _systems(body) == [[f"+{WEATHER}"]]
    _clean_run(api, caplog)


async def test_a_changed_chat_with_no_record_keeps_the_agents_prompt(api, agents, monkeypatch):
    session = await _new()
    await _other_writer()

    async def create(name: str):
        raise RuntimeError("no provider")

    monkeypatch.setattr(app_module._get_factory(), "create", create)
    await _web_message(session, "and now?")

    assert api.requests[-1]["system"][0]["text"] == session.agent.system_prompt
    stored = await _stored()
    assert stored[0].prefix["tools"] and stored[0].role == Role.SYSTEM


async def test_a_new_note_and_a_tool_turned_off_in_one_reopen(
    api, agents, server, searching, clock, caplog
):
    server.tool = Weather()
    api.script(SEARCH, THINK)
    session = await _new()
    await _turn(session, "weather?")
    server.tool = None
    await _note("Likes tea")

    await _reopen("and now?")

    body = api.requests[-1]
    assert tools_removed(body) == [WEATHER]
    assert "Likes tea" in _updates(body)[0]
    _clean_run(api, caplog)
