"""Sortie 29 leg 5: ``view_chat_image``, the tool that shows a stored image of this chat again.

Scoping by chat, the shown-again image (same id, no new row, no cap count), and the factory's
registration (every agent and GleepGlorp, not in the catalogue). Databases come from the schema
template; no network, no live model."""

from __future__ import annotations

import base64
import io
from typing import Any
from unittest.mock import patch

import pytest
from _image_helpers import call, img, result
from conftest import FakeLLM
from PIL import Image

from tests._schema_template import connect_template_db
from tests.test_factory_disable_enforcement import InMemoryStore, StubProvider, _build_factory
from the_one.agent._context import current_chat_session_id
from the_one.agent.config import AgentConfig
from the_one.agent.core import Agent
from the_one.db import _chat_images
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository
from the_one.llm import _image_wire as wire
from the_one.llm.base import Message, ToolCall
from the_one.tool_images import build_tool_result, stored_count
from the_one.tools.base import StoredImage, ToolOutput, ToolRegistry, image_marker
from the_one.tools.image_tools import ViewImageTool, view_image_tools

ID_A = "img_" + "a" * 16
ID_B = "img_" + "b" * 16


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (12, 8), (200, 30, 30)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
async def conn(tmp_path):
    connection = await connect_template_db(tmp_path / "view.db")
    repo = ChatSessionRepository(connection)
    for sid in ("chat-1", "chat-2"):
        await repo.create(ChatSession(id=sid, agent_name="ag", title="t", messages="[]"))
    await _chat_images.insert(connection, "chat-1", [(ID_A, "image/png", 12, 8, _png())])
    await connection.commit()
    yield connection
    await connection.close()


async def _run(conn, session_id: str | None, image_id: Any) -> str | ToolOutput:
    token = current_chat_session_id.set(session_id)
    try:
        with patch("the_one.db.connection.get_connection", return_value=conn):
            return await ViewImageTool().execute(image_id=image_id)
    finally:
        current_chat_session_id.reset(token)


async def test_the_chats_own_stored_image_comes_back_with_its_id_and_size(conn) -> None:
    out = await _run(conn, "chat-1", ID_A)
    assert isinstance(out, ToolOutput) and out.text == image_marker(0)
    [shown] = out.images
    assert isinstance(shown, StoredImage)
    assert (shown.id, shown.width, shown.height) == (ID_A, 12, 8)
    assert base64.b64decode(shown.data) == _png()


async def test_another_chats_image_is_never_returned(conn) -> None:
    out = await _run(conn, "chat-2", ID_A)
    assert out == f"No stored image {ID_A} in this chat."


async def test_a_gleepglorp_chat_and_an_agent_chat_never_reach_each_others_images(conn) -> None:
    """GleepGlorp chats are ordinary chat rows (agent_name GleepGlorp), scoped by chat id."""
    await ChatSessionRepository(conn).create(
        ChatSession(id="chat-gg", agent_name="GleepGlorp", title="t", messages="[]")
    )
    await _chat_images.insert(conn, "chat-gg", [(ID_B, "image/png", 12, 8, _png())])
    await conn.commit()
    assert await _run(conn, "chat-gg", ID_A) == f"No stored image {ID_A} in this chat."
    assert await _run(conn, "chat-1", ID_B) == f"No stored image {ID_B} in this chat."
    assert isinstance(await _run(conn, "chat-gg", ID_B), ToolOutput)
    assert isinstance(await _run(conn, "chat-1", ID_A), ToolOutput)


@pytest.mark.parametrize("session_id, image_id", [("chat-1", ID_B), (None, ID_A)])
async def test_an_unknown_image_or_no_chat_gets_the_miss_text(conn, session_id, image_id) -> None:
    assert await _run(conn, session_id, image_id) == f"No stored image {image_id} in this chat."


@pytest.mark.parametrize(
    "bad", ["img_short", "../etc/passwd", ID_A + " ", ID_A + "\n", "IMG_" + "a" * 16, 7]
)
async def test_a_malformed_id_is_refused_before_any_database_access(bad) -> None:
    with patch("the_one.db.connection.get_connection", side_effect=AssertionError("db touched")):
        out = await ViewImageTool().execute(image_id=bad)
    assert out == "No stored image with that id in this chat."  # and the bad id is not echoed


async def test_a_shown_again_image_keeps_its_id_adds_no_row_and_counts_once(conn) -> None:
    shown = (await _run(conn, "chat-1", ID_A)).images[0]  # type: ignore[union-attr]
    earlier = img(1)
    earlier.id = ID_A  # the earlier screenshot of this chat, same id
    history = [Message.user("look"), call("old"), result("old", earlier)]
    before = stored_count(history)
    first = await build_tool_result("v1", image_marker(0), [shown], history)
    history.append(Message.tool(first))
    second = await build_tool_result("v2", image_marker(0), [shown], history)  # twice in a turn
    history.append(Message.tool(second))
    for r in (first, second):
        [im] = r.images
        assert im.id == ID_A and im.stored and im.persisted and im.data
        assert "shown again" in r.content and "view_chat_image" not in r.content
    assert stored_count(history) == before == 1
    # No row is added: a save inserts only images that are not yet persisted.
    assert _chat_images.pending(first.images + second.images) == []
    async with conn.execute("SELECT count(*) FROM chat_images") as cur:
        assert (await cur.fetchone())[0] == 1


async def test_the_loop_gives_the_model_the_image_in_the_current_turn(conn) -> None:
    reg = ToolRegistry()
    reg.register(ViewImageTool())
    llm = FakeLLM(
        [
            Message.assistant(
                "",
                tool_calls=[
                    ToolCall(id="t1", name="view_chat_image", arguments={"image_id": ID_A})
                ],
            ),
            Message.assistant("it is red"),
        ]
    )
    agent = Agent(llm=llm, tools=reg, system_prompt="s")
    token = current_chat_session_id.set("chat-1")
    try:
        with patch("the_one.db.connection.get_connection", return_value=conn):
            _ = [m async for m in agent.step("what was in the screenshot?")]
    finally:
        current_chat_session_id.reset(token)
    res = next(m.tool_result for m in agent.messages if m.tool_result)
    [im] = res.images
    assert im.id == ID_A and im.persisted and im.stored
    assert _chat_images.pending(res.images) == []  # a save adds no row
    # Each provider family's wire carries it as an image of this turn.
    turn = window = wire.window(agent.messages, policy="anthropic")["t1"]
    assert [i.id for i in turn] == [ID_A]
    assert window[0].data == im.data
    blocks = wire.anthropic_tool_result_content(res.content, res.images)
    assert [b["type"] for b in blocks] == ["text", "image"]
    openai = wire.image_user_message(res.images, native=False)
    assert openai["content"][1]["type"] == "image_url" and ID_A in openai["content"][0]["text"]
    assert wire.image_user_message(res.images, native=True)["images"] == [im.data]


# ------------------------------------------------------------------ the factory

NAME = "view_chat_image"


def test_the_tool_text_is_the_operators_wording() -> None:
    [tool] = view_image_tools("a")
    schema = tool.to_schema()
    assert tool.name == NAME
    assert tool.description == "Look again at an image a tool returned earlier in this chat by id."
    assert tool.parameters["properties"]["image_id"]["description"] == (
        "The image id, like img_0123456789abcdef."
    )
    assert schema["name"] == NAME


async def _tool_names(db_conn, **kwargs) -> tuple[list[str], list[str]]:
    store = InMemoryStore()
    cfg = AgentConfig(name="a", provider_config_id="test-provider", llm_model="m", **kwargs)
    with (
        patch("the_one.mcp._tool_provider.MCPToolProvider.get_tools_for_agent", return_value=[]),
        patch("the_one.agent.factory._build_source_index"),
    ):
        agent = await _build_factory(db_conn, store, cfg, StubProvider())
    return agent.tools.tool_names, [s["name"] for s in agent._loaded_schemas]


@pytest.mark.parametrize(
    "kwargs",
    [
        {},
        {"disabled_tools": [NAME]},  # no per-agent switch: a disabled_tools entry changes nothing
        {"enabled_tools": ["read_file"]},  # nor does a built-in whitelist
    ],
)
async def test_every_agent_has_it_registered_and_seeded(tmp_path, kwargs) -> None:
    db = await connect_template_db(tmp_path / "factory.db")
    try:
        tools, seed = await _tool_names(db, **kwargs)
    finally:
        await db.close()
    assert NAME in tools and NAME in seed


def test_it_is_not_in_the_catalogue() -> None:
    """Not a built-in: `/api/tools`, the settings page and GleepGlorp's `tool_config` kinds
    all read `_TOOL_CLASSES`. GleepGlorp having it is pinned by the exact tool set in
    `tests/test_gleepglorp_build.py::test_the_minimal_allowlist`."""
    from the_one.tools.builtins import _TOOL_CLASSES

    assert NAME not in _TOOL_CLASSES
