"""Builders for histories that hold tool images (sortie 29), shared by the wire and provider
tests."""

from __future__ import annotations

from the_one.llm.base import Message, ThinkingBlock, ToolCall, ToolImage, ToolResult

B64 = "QUJDREVGR0g="  # any base64 text: providers pass it through unchanged


def img(
    i: int, *, stored: bool = True, data: str | None = B64, withheld: bool = False
) -> ToolImage:
    return ToolImage(
        id=f"img_{i:016x}",
        media_type="image/png",
        width=10,
        height=10,
        stored=stored,
        data=data,
        withheld=withheld,
    )


def call(cid: str, *more: str) -> Message:
    ids = (cid, *more)
    return Message.assistant(
        "", tool_calls=[ToolCall(id=c, name="shot", arguments={}) for c in ids]
    )


def result(cid: str, *images: ToolImage, content: str = "shot done") -> Message:
    return Message.tool(ToolResult(tool_call_id=cid, content=content, images=list(images)))


def thinking(text: str = "reasoning") -> list[ThinkingBlock]:
    return [ThinkingBlock(type="thinking", thinking=text, signature=f"sig-{text}")]


def turn_with_images(*images: ToolImage) -> list[Message]:
    """system, user, then one assistant step whose single tool result carries ``images``."""
    return [Message.system("sys"), Message.user("look"), call("c1"), result("c1", *images)]
