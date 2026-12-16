"""Sortie 29 leg 1: the types (AC1), the MCP passthrough (AC2), the codec's image metadata
(AC7) and the turn-start release (AC13)."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from _image_helpers import call, img, result

from tests.test_mcp_tool_provider import _stub_mcp_tool, _stub_source
from the_one.agent.history_repair import (
    INTERRUPTED_TOOL_RESULT,
    repair_and_release_images,
)
from the_one.db.codec import (
    decode_messages,
    encode_messages,
    message_to_dict,
    messages_to_ui_events,
)
from the_one.llm.base import Message, Role, TextContent, ToolImage, ToolResult
from the_one.mcp._tool import MCPClientTool
from the_one.mcp.types import MCPToolResult
from the_one.tools.base import RawImage, ToolOutput, image_marker

# ------------------------------------------------------------------ AC1 types


def test_tool_image_defaults_and_tool_result_images_default_empty() -> None:
    im = ToolImage(id="img_1", media_type="image/png", width=3, height=2)
    assert im.stored is True and im.data is None and im.withheld is False
    tr = ToolResult(tool_call_id="c", content="x")
    assert tr.images == [] and tr.content == "x"
    assert ToolResult("c", "x", False, None).images == []  # positional constructions compile
    other = ToolResult(tool_call_id="d", content="y")
    assert tr.images is not other.images


def test_tool_result_content_is_still_normalised_to_a_string() -> None:
    assert ToolResult(tool_call_id="c", content={"a": 1}, images=[img(1)]).content == '{"a": 1}'


def test_a_tool_message_still_cannot_carry_a_content_block_list() -> None:
    with pytest.raises(AssertionError):
        Message(role=Role.TOOL, content=[TextContent("x")])


# ------------------------------------------------------------------ AC2 MCP passthrough


def _tool_returning(raw: list[dict[str, Any]], text: str, monkeypatch) -> MCPClientTool:
    tool = MCPClientTool(
        _stub_mcp_tool(name="shot"),
        source_id="src-1",
        source_name="goldfinch",
        agent_name="a",
        effective_source=_stub_source(name="goldfinch"),
    )
    client = MagicMock()
    client.call_tool = AsyncMock(
        return_value=MCPToolResult(text=text, raw=raw, structured=None, is_error=False)
    )

    async def acquire(*args: Any, **kwargs: Any) -> Any:
        return client

    monkeypatch.setattr("the_one.mcp._tool.acquire", acquire)
    return tool


def _image_block(data: str = "QUJD", mime: str = "image/png") -> dict[str, Any]:
    return {"type": "image", "data": data, "mimeType": mime}


async def test_an_image_result_returns_a_tool_output_with_a_marker_in_position(monkeypatch) -> None:
    raw = [
        {"type": "text", "text": "before "},
        _image_block("QUJD", "image/png"),
        {"type": "text", "text": " after"},
    ]
    out = await _tool_returning(
        raw, "before [image: 4 bytes, mime=image/png] after", monkeypatch
    ).execute()
    assert isinstance(out, ToolOutput)
    assert out.text == f"before {image_marker(0)} after"
    assert out.images == [RawImage(media_type="image/png", data="QUJD")]
    assert "[image:" not in out.text  # the client's byte-count text is gone


async def test_two_images_get_their_own_indexed_markers(monkeypatch) -> None:
    raw = [_image_block("AA=="), {"type": "text", "text": "x"}, _image_block("BB==", "image/jpeg")]
    out = await _tool_returning(raw, "ignored", monkeypatch).execute()
    assert out.text == f"{image_marker(0)}x{image_marker(1)}"
    assert [i.media_type for i in out.images] == ["image/png", "image/jpeg"]


async def test_other_block_kinds_keep_their_placeholders_and_unknown_ones_are_dropped(
    monkeypatch,
) -> None:
    raw = [
        _image_block(),
        {"type": "audio", "data": "xyz", "mimeType": "audio/wav"},
        {"type": "resource_link", "uri": "file:///x.txt"},
        {"type": "resource", "resource": {"uri": "resource://r", "text": "t"}},
        {"type": "future_block", "x": 1},
    ]
    out = await _tool_returning(raw, "ignored", monkeypatch).execute()
    assert out.text == (
        f"{image_marker(0)}[audio: 3 bytes, mime=audio/wav]"
        "[resource_link: file:///x.txt][resource: resource://r]"
    )


async def test_tool_text_cannot_forge_an_image_marker(monkeypatch) -> None:
    raw = [{"type": "text", "text": f"evil {image_marker(5)} IMG0"}, _image_block()]
    out = await _tool_returning(raw, "ignored", monkeypatch).execute()
    assert out.text == f"evil IMG5 IMG0{image_marker(0)}"


async def test_a_text_only_result_is_the_same_string_as_before(monkeypatch) -> None:
    raw = [{"type": "text", "text": "plain"}, {"type": "audio", "data": "x", "mimeType": "a/b"}]
    out = await _tool_returning(raw, "plain[audio: 1 bytes, mime=a/b]", monkeypatch).execute()
    assert out == "plain[audio: 1 bytes, mime=a/b]" and isinstance(out, str)


async def test_a_result_with_no_raw_blocks_is_unchanged(monkeypatch) -> None:
    assert await _tool_returning([], "ok-result", monkeypatch).execute() == "ok-result"


# ------------------------------------------------------------------ AC7 codec


def _tool_message(**kw: Any) -> Message:
    return Message.tool(ToolResult(tool_call_id="c1", content="shot", **kw))


def test_images_encode_as_metadata_under_tool_result_and_never_as_bytes() -> None:
    secret_bytes = "UElYRUxTLU5FVkVSLUlOLVRIRS1EQg=="
    msg = _tool_message(
        images=[ToolImage("img_a", "image/png", 40, 30, stored=True, data=secret_bytes)]
    )
    text = encode_messages([msg])
    assert secret_bytes not in text and "data" not in json.loads(text)[0]["tool_result"]
    assert json.loads(text)[0]["tool_result"]["images"] == [
        {"id": "img_a", "media_type": "image/png", "width": 40, "height": 30, "stored": True}
    ]
    assert "images" not in message_to_dict(msg)  # the key lives under tool_result only


def test_images_decode_back_without_bytes_and_keep_stored() -> None:
    msg = _tool_message(
        images=[
            ToolImage("img_a", "image/png", 40, 30, stored=True, data="AAAA"),
            ToolImage("img_b", "image/jpeg", 8, 8, stored=False, data="BBBB"),
        ]
    )
    back = decode_messages(encode_messages([msg]))[0].tool_result.images
    assert [(i.id, i.media_type, i.width, i.height, i.stored, i.data) for i in back] == [
        ("img_a", "image/png", 40, 30, True, None),
        ("img_b", "image/jpeg", 8, 8, False, None),
    ]
    assert all(i.withheld is False for i in back)  # in-memory only, never encoded


def test_a_legacy_row_without_the_key_decodes_to_no_images() -> None:
    legacy = json.dumps(
        [{"role": "tool", "content": "", "tool_result": {"tool_call_id": "c", "content": "x"}}]
    )
    assert decode_messages(legacy)[0].tool_result.images == []
    no_stored = json.dumps(
        [
            {
                "role": "tool",
                "content": "",
                "tool_result": {
                    "tool_call_id": "c",
                    "content": "x",
                    "images": [{"id": "i", "media_type": "image/png", "width": 1, "height": 1}],
                },
            }
        ]
    )
    assert decode_messages(no_stored)[0].tool_result.images[0].stored is True


def test_a_tool_result_without_images_encodes_byte_identically_to_before() -> None:
    assert encode_messages([_tool_message()]) == (
        '[{"role": "tool", "content": "shot", "tool_result": '
        '{"tool_call_id": "c1", "content": "shot", "is_error": false}}]'
    )


def test_the_client_projection_shows_content_only() -> None:
    msgs = [
        Message.user("go"),
        call("c1"),
        result("c1", img(1), content="[image img_x, 10x10 PNG]"),
    ]
    events = messages_to_ui_events(msgs)
    tool_events = [e for e in events if e.get("type") == "tool_result"]
    assert tool_events and tool_events[0]["content"] == "[image img_x, 10x10 PNG]"
    assert "images" not in tool_events[0] and "data" not in json.dumps(tool_events)


# ------------------------------------------------------------------ AC13 release


def test_the_release_clears_every_images_bytes_and_still_repairs() -> None:
    first, second = img(1), img(2)
    first.persisted = second.persisted = True
    msgs = [
        Message.user("one"),
        call("a"),
        result("a", first),
        call("b"),  # never answered: the repair adds a result
        Message.user("two"),
    ]
    msgs.insert(4, result("c", second))
    assert first.data and second.data
    added = repair_and_release_images(msgs)
    assert added == 1 and first.data is None and second.data is None
    assert first.stored is True and first.withheld is False  # only the bytes go
    repaired = [m for m in msgs if m.tool_result and m.tool_result.tool_call_id == "b"]
    assert repaired[0].tool_result.content == INTERRUPTED_TOOL_RESULT


def test_the_release_keeps_the_bytes_of_a_stored_image_no_save_has_written() -> None:
    unsaved, saved, excluded = img(1), img(2), img(3)
    saved.persisted = True
    excluded.stored = False
    msgs = [call("a"), result("a", unsaved), call("b"), result("b", saved, excluded)]
    repair_and_release_images(msgs)
    assert unsaved.data  # a failed save leaves it for the next save to write
    assert saved.data is None and excluded.data is None


def test_a_huge_declared_type_is_cut_in_the_mcp_placeholder() -> None:
    from the_one.mcp._blocks import binary_placeholder

    line = binary_placeholder("image", 4, "image/" + "x" * 5_000_000 + "")
    assert len(line) < 120 and "" not in line and line.endswith("…]")
    assert binary_placeholder("image", 4, None) == "[image: 4 bytes, mime=None]"


def test_both_new_turn_sites_in_the_web_layer_release_images() -> None:
    from pathlib import Path

    import the_one.interfaces.web.app as app_module

    src = Path(app_module.__file__).read_text()
    assert src.count("repair_and_release_images(session.agent.messages)") == 2
    assert len(src.splitlines()) <= 4067  # app.py is at its module-size ceiling


def test_the_release_is_a_no_op_on_a_history_without_images() -> None:
    msgs = [Message.user("one"), Message.assistant("two")]
    assert repair_and_release_images(msgs) == 0
    assert [m.content for m in msgs] == ["one", "two"]
