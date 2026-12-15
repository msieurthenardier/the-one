# ruff: noqa: E501  (inline JS snippets are evaluated verbatim)
"""Browser flow tests for a tool image shown in chat (sortie 29 L3, flight DD10-DD12, AC2-AC4, AC8).

An ``image`` fenced block in an assistant reply, whose body is one stored-image id, draws the
compact preview card (``App.ui.toolImage``) when the reply renders and after a reload, with the
real bytes served by the route; View opens the viewer; an id that is not an image of this chat
shows "Image not available" with the id. Seeds go through the real API and the real database
(the image row after the chat row, and referenced by a tool result, as the save would leave it).
Chromium; the ``chats-transcript`` lane.
"""

from __future__ import annotations

import io
import sqlite3
from pathlib import Path

import pytest
from browser import _chats, _nav
from browser.seeders import seed_mock_agent, seed_mock_provider, seed_session
from browser.test_flow_chat_turn_work import DONE, _chunk, _frames, _Script, _user
from PIL import Image
from playwright.sync_api import Page, expect

from the_one.db.codec import encode_messages
from the_one.llm.base import Message, ToolCall, ToolImage, ToolResult

pytestmark = pytest.mark.browser

CARD = '[data-testid="chat-image"]'
VIEW = '[data-testid="chat-image-view"]'
MISSING = '[data-testid="chat-image-missing"]'
LOG = ".area-chat .messages"
IMG = "img_0123456789abcdef"
UNKNOWN = "img_deadbeefdeadbeef"


def _png(w: int = 64, h: int = 40) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (30, 140, 90)).save(buf, format="PNG")
    return buf.getvalue()


def _fence(image_id: str) -> str:
    return f"```image\n{image_id}\n```\n"


def _turn(n: int, image_id: str, reply: str, size=(64, 40)) -> list[Message]:
    img = ToolImage(id=image_id, media_type="image/png", width=size[0], height=size[1])
    return [
        Message.user(f"shot {n}"),
        Message.assistant("", tool_calls=[ToolCall(id=f"c{n}", name="shot", arguments={})]),
        Message.tool(ToolResult(tool_call_id=f"c{n}", content=f"[image {image_id}]", images=[img])),
        Message.assistant(reply),
    ]


def _insert(data_dir: Path, sid: str, image_id: str, data: bytes, size=(64, 40)) -> None:
    conn = sqlite3.connect(str(data_dir / "the-one.db"), timeout=10)
    try:
        conn.execute(
            "INSERT INTO chat_images VALUES (?, ?, 'image/png', ?, ?, ?, '2026-01-01T00:00:00+00:00')",
            (image_id, sid, size[0], size[1], data),
        )
        conn.commit()
    finally:
        conn.close()


def _agent(base: str) -> str:
    return seed_mock_agent(base, seed_mock_provider(base))


def _seed(
    base: str,
    data_dir: Path,
    messages: list[Message],
    images: dict[str, bytes],
    agent: str | None = None,
) -> str:
    sid = seed_session(
        base,
        agent or _agent(base),
        "image chat",
        "2026-10-27T09:00:00+00:00",
        messages=encode_messages(messages),
    )
    for image_id, data in images.items():
        _insert(data_dir, sid, image_id, data)
    return sid


def _open(page: Page, base: str, sid: str) -> None:
    page.set_viewport_size({"width": 1440, "height": 900})
    _nav.goto(page, base, "chats")
    _chats.open_chat(page, sid)


def _at_bottom(page: Page) -> bool:
    return page.evaluate(
        f"() => {{ const m = document.querySelector('{LOG}'); return m.scrollHeight - m.scrollTop - m.clientHeight <= 2; }}"
    )


def test_a_shown_image_draws_the_card_with_the_real_bytes_opens_the_viewer_and_survives_a_reload(
    app_with_data_dir: tuple[str, Path], page: Page
) -> None:
    base, data_dir = app_with_data_dir
    sid = _seed(base, data_dir, _turn(1, IMG, "Here:\n\n" + _fence(IMG) + "\nDone."), {IMG: _png()})
    _open(page, base, sid)
    card = page.locator(CARD)
    expect(card).to_have_count(1)
    expect(card).to_have_attribute("data-image-id", IMG)
    expect(page.locator(VIEW)).to_be_enabled(timeout=10000)
    assert page.locator(f"{CARD} img").evaluate("el => [el.naturalWidth, el.naturalHeight]") == [
        64,
        40,
    ]
    assert "· 64 × 40" in page.locator(f"{CARD} figcaption").inner_text()
    # the fence's id text is not shown as a code well
    expect(_chats.replies(page).last).not_to_contain_text(IMG)
    expect(_chats.replies(page).last).to_contain_text("Done.")
    page.locator(VIEW).click()
    expect(page.locator('[data-testid="image-viewer"]')).to_be_visible()
    expect(page.locator('[data-testid="image-viewer-level"]')).to_have_text("100%")
    page.keyboard.press("Escape")
    expect(page.locator('[data-testid="image-viewer"]')).to_have_count(0)
    page.reload()
    _chats.expect_chat(page, "test-agent", timeout=10000)
    expect(page.locator(CARD)).to_have_count(1, timeout=10000)
    expect(page.locator(VIEW)).to_be_enabled(timeout=10000)


def test_a_wrong_id_shows_not_available_with_the_id_and_no_view_button(
    app_with_data_dir: tuple[str, Path], page: Page
) -> None:
    base, data_dir = app_with_data_dir
    sid = _seed(base, data_dir, _turn(1, IMG, "Look:\n\n" + _fence(UNKNOWN)), {IMG: _png()})
    _open(page, base, sid)
    note = page.locator(MISSING)
    expect(note).to_be_visible(timeout=10000)
    expect(note).to_contain_text("Image not available")
    expect(note).to_contain_text(UNKNOWN)
    expect(note).to_have_attribute("role", "note")
    expect(page.locator(VIEW)).to_have_count(0)


def test_another_chats_image_is_not_available_here(
    app_with_data_dir: tuple[str, Path], page: Page
) -> None:
    base, data_dir = app_with_data_dir
    agent = _agent(base)
    _seed(base, data_dir, _turn(1, IMG, "x"), {IMG: _png()}, agent)
    reply = "Look:\n\n" + _fence(IMG)
    sid = _seed(base, data_dir, _turn(1, UNKNOWN, reply), {UNKNOWN: _png()}, agent)
    _open(page, base, sid)
    expect(page.locator(MISSING)).to_be_visible(timeout=10000)
    expect(page.locator(MISSING)).to_contain_text(IMG)


@pytest.mark.parametrize(
    "reply",
    [
        "```image\nnot an id\n```\n",
        f"```image\n{IMG} extra\n```\n",
        "```image\n```\n",
        f"```image\n{IMG}\n{IMG}\n```\n",
        f"```image\n{IMG}",  # a cut-off fence
    ],
)
def test_any_other_body_or_an_unterminated_fence_stays_a_code_well(
    app_with_data_dir: tuple[str, Path], page: Page, reply: str
) -> None:
    base, data_dir = app_with_data_dir
    sid = _seed(base, data_dir, _turn(1, IMG, reply), {IMG: _png()})
    _open(page, base, sid)
    expect(_chats.replies(page).last).to_be_visible(timeout=10000)
    expect(page.locator(CARD)).to_have_count(0)
    expect(page.locator(MISSING)).to_have_count(0)
    expect(_chats.replies(page).last.locator("pre")).to_have_count(1)


def test_a_log_pinned_to_the_bottom_stays_there_when_an_image_loads_late(
    app_with_data_dir: tuple[str, Path], page: Page
) -> None:
    base, data_dir = app_with_data_dir
    msgs: list[Message] = []
    for n in range(10):
        msgs += [Message.user(f"q{n}"), Message.assistant(("Some words. " * 30) + f"({n})")]
    tall = _png(100, 400)
    msgs += _turn(99, IMG, "The last one:\n\n" + _fence(IMG), size=(100, 400))
    sid = _seed(base, data_dir, msgs, {})
    _insert(data_dir, sid, IMG, tall, size=(100, 400))
    held: list = []
    page.route("**/api/chat/sessions/*/images/*", lambda route: held.append(route))
    _open(page, base, sid)
    expect(page.locator(CARD)).to_have_count(1, timeout=10000)
    for _ in range(100):
        if held:
            break
        page.wait_for_timeout(50)
    assert held, "the image request never started"
    assert _at_bottom(page)
    box_before = page.locator(f"{CARD} .ui-tool-image-frame").evaluate(
        "el => el.getBoundingClientRect().height"
    )
    held[0].continue_()
    expect(page.locator(VIEW)).to_be_enabled(timeout=10000)
    box_after = page.locator(f"{CARD} .ui-tool-image-frame").evaluate(
        "el => el.getBoundingClientRect().height"
    )
    assert box_after > box_before + 50, (
        box_before,
        box_after,
    )  # the box changed: a real late layout
    assert _at_bottom(page)


def test_a_chat_with_many_images_fetches_only_the_ones_near_the_viewport(
    app_with_data_dir: tuple[str, Path], page: Page
) -> None:
    base, data_dir = app_with_data_dir
    ids = [f"img_{i:016x}" for i in range(1, 31)]
    msgs: list[Message] = []
    for n, image_id in enumerate(ids):
        msgs += _turn(n, image_id, f"Number {n}.\n\n" + _fence(image_id))
    sid = _seed(base, data_dir, msgs, {})
    for image_id in ids:
        _insert(data_dir, sid, image_id, _png())
    requested: list[str] = []
    page.on("request", lambda r: requested.append(r.url) if "/images/" in r.url else None)
    _open(page, base, sid)
    expect(page.locator(CARD)).to_have_count(30, timeout=15000)
    expect(page.locator(f'{CARD}[data-image-id="{ids[-1]}"] img')).to_be_visible()
    page.wait_for_timeout(1000)
    first = len(set(requested))
    assert 1 <= first <= 15, requested  # far fewer than the 30 cards
    # scrolling up brings more in
    for _ in range(40):
        page.evaluate(
            f"() => {{ const m = document.querySelector('{LOG}'); m.scrollTop = Math.max(0, m.scrollTop - 600); }}"
        )
        page.wait_for_timeout(100)
    page.wait_for_timeout(500)
    assert len(set(requested)) > first


def test_a_streamed_image_block_shows_only_the_phrase_then_the_card_when_the_reply_lands(
    app_with_data_dir: tuple[str, Path], page: Page
) -> None:
    base, data_dir = app_with_data_dir
    sid = seed_session(base, _agent(base), "live", "2026-10-27T09:00:00+00:00")
    _insert(data_dir, sid, IMG, _png())
    _Script(swallow=True).install(page)
    page.set_viewport_size({"width": 1440, "height": 900})
    _nav.goto_root(page, base)
    _chats.open_chat(page, sid)
    _frames(page, _user("show"), _chunk("Here it is:\n\n```ima"))
    group = _chats.turn_group(page)
    expect(_chats.turn_preview(group)).to_have_text("Here it is:")
    _frames(page, _chunk("ge\n" + IMG + "\n```\n"))
    expect(_chats.turn_preview(group)).to_contain_text("Adding an image")
    expect(page.locator(LOG)).not_to_contain_text(IMG)
    expect(page.locator(CARD)).to_have_count(0)
    _frames(page, _chunk("Enjoy."))
    expect(page.locator(LOG)).not_to_contain_text(IMG)
    _frames(page, DONE)
    expect(_chats.replies(page).locator(CARD)).to_have_count(1)
    expect(page.locator(VIEW)).to_be_enabled(timeout=10000)
    expect(_chats.replies(page)).not_to_contain_text(IMG)
