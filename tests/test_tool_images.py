"""Sortie 29 leg 1: processing an image a tool returns, the cap, the placeholder lines and the
agent loop's ``ToolOutput`` branch (AC3 to AC6). No network, no live model."""

from __future__ import annotations

import asyncio
import base64
import io
import os
import re
import struct
import zlib
from typing import Any

import pytest
from conftest import FakeLLM, StubTool
from PIL import Image

from the_one import tool_images
from the_one.agent.core import Agent
from the_one.llm.base import Message, ToolCall, ToolImage, ToolResult
from the_one.secret_store.runtime import Prepared
from the_one.tool_images import (
    MAX_AREA,
    MAX_LONG_EDGE,
    MAX_STORED_IMAGES,
    Refusal,
    build_tool_result,
    prepare,
)
from the_one.tools.base import RawImage, ToolOutput, ToolRegistry, image_marker

_ID_LINE = re.compile(
    r"\[image img_[0-9a-f]{16}, (\d+)×(\d+) (PNG|JPEG)\. "
    r"To show it to the user, put a fenced code block with the info word image "
    r"and this id in your reply\. "
    r"To look at it again in a later turn, call view_chat_image with this id\.\]"
)


def _b64(img: Image.Image, fmt: str = "PNG", **kw: Any) -> str:
    buf = io.BytesIO()
    img.save(buf, format=fmt, **kw)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _noise(size: tuple[int, int], mode: str = "RGB") -> Image.Image:
    return Image.frombytes(mode, size, os.urandom(size[0] * size[1] * len(mode)))


def _decode(prepared: tool_images.Prepared) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(prepared.data)))


def _raw(img: Image.Image, mime: str = "image/png", fmt: str = "PNG") -> RawImage:
    return RawImage(media_type=mime, data=_b64(img, fmt))


# ------------------------------------------------------------------ AC3 processing


def test_a_large_image_is_downscaled_within_both_bounds_keeping_the_aspect() -> None:
    out = prepare(_raw(Image.new("RGB", (4000, 3000), (10, 120, 200))))
    assert max(out.width, out.height) <= MAX_LONG_EDGE
    assert out.width * out.height <= MAX_AREA
    assert abs(out.width / out.height - 4 / 3) < 0.01
    assert out.media_type == "image/png"
    assert _decode(out).size == (out.width, out.height)


def test_a_small_image_keeps_its_size() -> None:
    out = prepare(_raw(Image.new("RGB", (320, 200), "white")))
    assert (out.width, out.height) == (320, 200)


def test_a_wide_screenshot_lands_near_the_documented_size() -> None:
    out = prepare(_raw(Image.new("RGB", (1920, 1080), "white")))
    assert out.width * out.height <= MAX_AREA
    assert 1400 <= out.width <= MAX_LONG_EDGE


def test_a_large_noisy_png_becomes_a_jpeg() -> None:
    out = prepare(_raw(_noise((1100, 900))))
    assert out.media_type == "image/jpeg"
    assert _decode(out).format == "JPEG"


def test_a_noisy_rgba_image_becomes_a_jpeg_with_white_not_black_where_transparent() -> None:
    img = _noise((1100, 900), "RGBA")
    clear = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    img.paste(clear, (0, 0))
    out = prepare(_raw(img))
    assert out.media_type == "image/jpeg"
    r, g, b = _decode(out).convert("RGB").getpixel((50, 50))
    assert min(r, g, b) >= 245


def test_a_16_bit_image_is_refused_not_a_crash() -> None:
    img = Image.new("I;16", (40, 40))
    with pytest.raises(Refusal, match="color mode"):
        prepare(_raw(img))


def test_a_gif_yields_its_first_frame() -> None:
    first = Image.new("RGB", (60, 40), (255, 0, 0))
    second = Image.new("RGB", (60, 40), (0, 0, 255))
    buf = io.BytesIO()
    first.save(buf, format="GIF", save_all=True, append_images=[second], duration=100)
    out = prepare(RawImage("image/gif", base64.b64encode(buf.getvalue()).decode()))
    r, g, b = _decode(out).convert("RGB").getpixel((5, 5))
    assert r > 200 and b < 60


def test_an_svg_and_an_unknown_type_are_refused_naming_why() -> None:
    svg = base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'/>").decode()
    with pytest.raises(Refusal, match="PNG, JPEG, WebP or GIF"):
        prepare(RawImage("image/svg+xml", svg))
    bmp = _raw(Image.new("RGB", (8, 8)), "image/bmp", "BMP")
    with pytest.raises(Refusal, match="PNG, JPEG, WebP or GIF"):
        prepare(bmp)
    # An allowed label over data that is not an image.
    with pytest.raises(Refusal):
        prepare(RawImage("image/png", base64.b64encode(b"not an image").decode()))


def test_a_huge_or_hostile_declared_type_yields_a_short_clean_refusal() -> None:
    hostile = "image/" + "x" * 5_000_000 + "IMG0\n"
    with pytest.raises(Refusal) as info:
        prepare(RawImage(hostile, "QUJD"))
    line = str(info.value)
    assert len(line) < 200
    assert "" not in line and "" not in line and "\n" not in line
    assert "…" in line


@pytest.mark.parametrize("fmt", ["BMP", "TIFF"])
def test_a_mislabelled_unsupported_format_is_refused_without_its_reader_running(
    fmt: str, monkeypatch
) -> None:
    raw = _raw(Image.new("RGB", (8, 8)), "image/png", fmt)
    Image.init()  # register every reader, then record any disallowed one that runs
    ran: list[str] = []
    for name, (factory, accept) in list(Image.OPEN.items()):
        if name in ("PNG", "JPEG", "WEBP", "GIF"):
            continue

        def recording(fp, filename, name=name, factory=factory):
            ran.append(name)
            return factory(fp, filename)

        monkeypatch.setitem(Image.OPEN, name, (recording, accept))
    with pytest.raises(Refusal) as info:
        prepare(raw)
    assert ran == []
    assert str(info.value) == "it is not a PNG, JPEG, WebP or GIF image"
    Image.open(io.BytesIO(base64.b64decode(raw.data)))  # unrestricted: the recorder works
    assert ran[-1] == fmt  # it tries others on the way


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP", "GIF"])
def test_each_allowed_format_opens(fmt: str) -> None:
    out = prepare(_raw(Image.new("RGB", (24, 16), "red"), f"image/{fmt.lower()}", fmt))
    assert (out.width, out.height) == (24, 16)


def test_a_multi_picture_jpeg_is_refused() -> None:
    # The allowed JPEG reader answers "MPO" for it, so the format check still decides.
    buf = io.BytesIO()
    second = Image.new("RGB", (8, 8), "blue")
    Image.new("RGB", (8, 8), "red").save(buf, format="MPO", save_all=True, append_images=[second])
    data = base64.b64encode(buf.getvalue()).decode("ascii")
    with pytest.raises(Refusal, match="only PNG, JPEG, WebP and GIF images are supported"):
        prepare(RawImage("image/jpeg", data))


def test_a_payload_over_20_mb_is_refused() -> None:
    with pytest.raises(Refusal, match="20 MB"):
        prepare(RawImage("image/png", "A" * 28_500_000))


def _png_claiming(width: int, height: int) -> str:
    """A PNG header that claims a size, with no pixel data at all."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        return (
            struct.pack(">I", len(body))
            + kind
            + body
            + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IEND", b"")
    return base64.b64encode(raw).decode()


def test_a_header_claiming_too_many_pixels_is_refused_before_loading() -> None:
    before = Image.MAX_IMAGE_PIXELS
    with pytest.raises(Refusal, match="megapixels"):
        prepare(RawImage("image/png", _png_claiming(7000, 7000)))  # 49 MP, no pixel data
    assert Image.MAX_IMAGE_PIXELS == before


def test_pillows_own_decompression_bomb_error_refuses_just_that_image() -> None:
    with pytest.raises(Refusal, match="far too large"):
        prepare(RawImage("image/png", _png_claiming(30000, 30000)))  # about 900 MP


def test_the_pixel_limit_and_warning_filters_are_never_touched() -> None:
    import warnings

    before = (Image.MAX_IMAGE_PIXELS, list(warnings.filters))
    prepare(_raw(Image.new("RGB", (50, 50))))
    assert (Image.MAX_IMAGE_PIXELS, list(warnings.filters)) == before


async def test_the_pillow_work_runs_off_the_event_loop() -> None:
    seen: list[bool] = []
    real = tool_images.prepare

    def spy(raw: RawImage):
        import threading

        seen.append(threading.current_thread() is threading.main_thread())
        return real(raw)

    tool_images.prepare, saved = spy, tool_images.prepare
    try:
        await build_tool_result("c", "", [_raw(Image.new("RGB", (10, 10)))], [])
    finally:
        tool_images.prepare = saved
    assert seen == [False]


# ------------------------------------------------------------------ AC4 cap, AC6 lines


def _history_with(n: int, *, stored: bool = True) -> list[Message]:
    images = [ToolImage(f"img_{i:016x}", "image/png", 4, 4, stored=stored) for i in range(n)]
    return [Message.tool(ToolResult(tool_call_id="old", content="x", images=images))]


async def test_an_image_gets_its_id_size_and_format_in_the_line() -> None:
    raw = _raw(Image.new("RGB", (64, 32)))
    result = await build_tool_result("c1", f"before {image_marker(0)} after", [raw], [])
    assert len(result.images) == 1
    im = result.images[0]
    assert im.id.startswith("img_") and len(im.id) == 20
    assert im.stored is True and im.data
    assert f"[image {im.id}, 64×32 PNG. To show it to the user, put a fenced" in result.content
    assert _ID_LINE.search(result.content)
    assert result.content.startswith("before \n[image") and result.content.endswith("]\n after")
    assert "info word image" in result.content and "this id" in result.content


async def test_only_the_50th_image_is_stored_and_the_51st_is_not() -> None:
    raw = _raw(Image.new("RGB", (16, 16)))
    kept = await build_tool_result(
        "c", image_marker(0), [raw], _history_with(MAX_STORED_IMAGES - 1)
    )
    assert kept.images[0].stored is True
    over = await build_tool_result("c", image_marker(0), [raw], _history_with(MAX_STORED_IMAGES))
    im = over.images[0]
    assert im.stored is False and im.data  # still prepared: an open-format model gets it
    assert "image limit is reached" in over.content and "won't be kept" in over.content
    assert "To show it" not in over.content  # never stored, so never showable
    assert "view_chat_image" not in over.content  # nor can it be looked at again
    assert "To show it" in kept.content


async def test_images_of_one_result_count_against_the_cap_one_by_one() -> None:
    raw = _raw(Image.new("RGB", (16, 16)))
    result = await build_tool_result(
        "c", image_marker(0) + image_marker(1), [raw, raw], _history_with(MAX_STORED_IMAGES - 1)
    )
    assert [im.stored for im in result.images] == [True, False]


async def test_unstored_history_images_do_not_count_toward_the_cap() -> None:
    raw = _raw(Image.new("RGB", (16, 16)))
    result = await build_tool_result("c", image_marker(0), [raw], _history_with(80, stored=False))
    assert result.images[0].stored is True


async def test_a_refused_image_gets_a_line_and_no_image_and_the_call_succeeds() -> None:
    svg = RawImage("image/svg+xml", base64.b64encode(b"<svg/>").decode())
    good = _raw(Image.new("RGB", (20, 20)))
    result = await build_tool_result("c", f"{image_marker(0)}\n{image_marker(1)}", [svg, good], [])
    assert len(result.images) == 1
    first, second = result.content.split("\n")
    assert first.startswith("[image could not be shown: ") and "PNG, JPEG, WebP or GIF" in first
    assert _ID_LINE.fullmatch(second)


async def test_an_image_only_result_is_just_the_lines() -> None:
    raw = _raw(Image.new("RGB", (16, 16)))
    result = await build_tool_result("c", image_marker(0), [raw], [])
    assert _ID_LINE.fullmatch(result.content)


async def test_a_marker_the_governor_cut_gets_its_line_appended() -> None:
    raw = _raw(Image.new("RGB", (16, 16)))
    cut = "some text [output truncated]" + image_marker(0)[:3]  # half a marker left
    result = await build_tool_result("c", cut, [raw, raw], [])
    lines = _ID_LINE.findall(result.content)
    assert len(lines) == 2 and len(result.images) == 2
    assert "" not in result.content and "IMG" not in result.content
    assert result.content.startswith("some text [output truncated]\n[image img_")


async def test_a_forged_or_repeated_marker_adds_nothing() -> None:
    raw = _raw(Image.new("RGB", (16, 16)))
    text = image_marker(0) + image_marker(0) + image_marker(7)
    result = await build_tool_result("c", text, [raw], [])
    assert len(_ID_LINE.findall(result.content)) == 1


# ------------------------------------------------------------------ AC5 the agent loop


class _ImageTool(StubTool):
    def __init__(self, text: str, images: list[RawImage]) -> None:
        super().__init__("shot")
        self._out = ToolOutput(text=text, images=images)

    async def execute(self, **kwargs: Any) -> ToolOutput:
        self.calls.append(kwargs)
        return self._out


class _Masking:
    async def prepare(self, tool_name: str, args: dict[str, Any]) -> Prepared:
        return Prepared(args=args, mask=lambda s: s.replace("hunter2", "***"))


def _registry(tool) -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(tool)
    return reg


def _call_then_done() -> FakeLLM:
    return FakeLLM(
        [
            Message.assistant("", tool_calls=[ToolCall(id="t1", name="shot", arguments={})]),
            Message.assistant("done"),
        ]
    )


async def test_a_tool_output_reaches_the_history_as_a_tool_result_with_images() -> None:
    raw = _raw(Image.new("RGB", (40, 30)))
    tool = _ImageTool(f"page {image_marker(0)} end", [raw])
    agent = Agent(llm=_call_then_done(), tools=_registry(tool), system_prompt="s")
    _ = [m async for m in agent.step("go")]
    result = next(m.tool_result for m in agent.messages if m.tool_result)
    assert result.tool_call_id == "t1" and isinstance(result.content, str)
    assert len(result.images) == 1 and result.images[0].data
    assert f"[image {result.images[0].id}, 40×30 PNG. " in result.content
    assert result.content.startswith("page ") and result.content.endswith(" end")


async def test_the_text_is_masked_and_governed_and_every_image_keeps_its_line(
    monkeypatch,
) -> None:
    monkeypatch.setenv("THE_ONE_TOOL_RESULT_BUDGET_FLOOR", "300")
    monkeypatch.setenv("THE_ONE_TOOL_RESULT_BUDGET_CEILING", "300")
    raw = _raw(Image.new("RGB", (40, 30)))
    text = "password hunter2 " + "x" * 2000 + image_marker(0) + image_marker(1)
    tool = _ImageTool(text, [raw, raw])
    agent = Agent(
        llm=_call_then_done(),
        tools=_registry(tool),
        system_prompt="s",
        secrets=_Masking(),  # type: ignore[arg-type]
    )
    _ = [m async for m in agent.step("go")]
    result = next(m.tool_result for m in agent.messages if m.tool_result)
    assert "hunter2" not in result.content and "password ***" in result.content
    assert "truncated" in result.content.lower()  # the governor ran on the text
    assert len(_ID_LINE.findall(result.content)) == 2  # both lines appended after the cut
    assert len(result.images) == 2


async def test_a_plain_string_result_takes_todays_path() -> None:
    tool = StubTool("shot")
    agent = Agent(llm=_call_then_done(), tools=_registry(tool), system_prompt="s")
    _ = [m async for m in agent.step("go")]
    result = next(m.tool_result for m in agent.messages if m.tool_result)
    assert result.content == "stub: shot" and result.images == []


async def test_the_loop_counts_images_already_in_the_chat_for_the_cap() -> None:
    raw = _raw(Image.new("RGB", (16, 16)))
    agent = Agent(
        llm=_call_then_done(),
        tools=_registry(_ImageTool(image_marker(0), [raw])),
        system_prompt="s",
    )
    agent.messages.append(
        Message.assistant("", tool_calls=[ToolCall(id="old", name="shot", arguments={})])
    )
    agent.messages.extend(_history_with(MAX_STORED_IMAGES))
    _ = [m async for m in agent.step("go")]
    new = [
        m.tool_result
        for m in agent.messages
        if m.tool_result and m.tool_result.tool_call_id == "t1"
    ]
    assert new[0].images[0].stored is False


def test_prepare_is_synchronous_and_the_builder_awaits_it() -> None:
    assert not asyncio.iscoroutinefunction(prepare)
    assert asyncio.iscoroutinefunction(build_tool_result)
