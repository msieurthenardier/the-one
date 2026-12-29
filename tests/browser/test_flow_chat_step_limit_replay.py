"""The step-limit notice drawn again from the stored record (sortie 39, DD4).

A turn that ended at its step limit stores the count on its last message, and the chat redraws
the notice after a reload, a chat switch or a re-join: the same count, the work group "Paused at
the step limit", no reply bubble the live view did not have, and Continue on the chat's latest
turn only. Stopped turns are real (the mock provider asks for a tool on every call); the
connector, older-turn and blocked cases seed stored history. The live notice is in
``test_flow_chat_transcript_library.py``.
"""

from __future__ import annotations

import re
import uuid
from typing import Any

import pytest
from browser import _chats, _nav
from browser.seeders import seed_mock_agent, seed_mock_provider, seed_session
from playwright.sync_api import Page, Route, expect

from the_one.db.codec import encode_messages
from the_one.llm.base import OPERATOR_VISIBILITY, Message, ToolCall, ToolResult

pytestmark = pytest.mark.browser

NOTICE = '[data-testid="chat-step-limit"]'
LINK = '[data-testid="chat-step-limit-link"]'
CONTINUE = '[data-testid="chat-step-limit-continue"]'
INPUT = '[data-testid="chat-input"]'
SEND = '[data-testid="chat-send-btn"]'
STOP = '[data-testid="chat-stop-btn"]'
STOPPED = '[data-testid="chat-stopped"]'

_WITH_BUTTON = (
    "Stopped: this agent used its 2 steps for this message. "
    "Click Continue or raise max iterations in its settings."
)
_NO_BUTTON = (
    "Stopped: this agent used its 2 steps for this message. "
    "Send another message to continue, or raise max iterations in its settings."
)
_OLDER = "Stopped: this agent used its 2 steps for this message."

_TOOL_REPLY = {
    "content": "Working on it",
    "tool_calls": [{"id": "t1", "name": "current_time", "arguments": {}}],
}


def _suffix() -> str:
    return uuid.uuid4().hex[:6]


def _agent(base: str, **config: Any) -> str:
    """An agent whose every reply asks for a tool, so each turn stops at 2 steps."""
    pid = seed_mock_provider(
        base, name=f"p-{_suffix()}", config={"response": _TOOL_REPLY, **config}
    )
    return seed_mock_agent(base, pid, name=f"sr-{_suffix()}", max_iterations=2)


def _stopped_chat(page: Page, base: str, agent: str) -> str:
    _nav.goto_root(page, base)
    _chats.start_chat(page, agent)
    sid = _chats.send_first(page, "hello")
    expect(page.locator(NOTICE)).to_have_count(1, timeout=20000)
    expect(page.locator(SEND)).to_be_enabled(timeout=15000)
    return sid


def _reload(page: Page, agent: str) -> None:
    page.reload()
    _chats.expect_chat(page, agent, timeout=15000)


def _seeded(base: str, msgs: list[Message], *, agent: str | None = None, **kwargs: Any) -> str:
    return seed_session(
        base,
        agent or _agent(base),
        "Stopped chat",
        "2026-01-02T00:00:00Z",
        messages=encode_messages(msgs),
        **kwargs,
    )


def _open(page: Page, base: str, sid: str) -> None:
    _nav.goto_root(page, base)
    _chats.open_chat(page, sid)
    expect(_chats.messages(page, "user").first).to_be_visible(timeout=10000)


def _stopped_turn(
    text: str = "Working", *, call: str = "c1", vis: str | None = None, ask: str = "go"
) -> list[Message]:
    """A stored turn that ended at 2 steps: one reply with text and a tool call, its result."""
    result = Message.tool(ToolResult(tool_call_id=call, content="ok"), visibility=vis)
    result.step_limit = 2
    return [
        Message.user(ask),
        Message.assistant(
            text, tool_calls=[ToolCall(id=call, name="tool_a", arguments={})], visibility=vis
        ),
        result,
    ]


def _assert_paused(page: Page) -> None:
    group = _chats.turn_group(page)
    expect(group).to_have_attribute("data-state", "step-limit")
    assert _chats.turn_line(group).startswith("Paused at the step limit")


# ── AC7: a reload and a chat switch ───────────────────────────────────────────


def test_the_notice_survives_a_reload_and_a_chat_switch(app_clean: str, page: Page) -> None:
    agent = _agent(app_clean)
    other = _seeded(app_clean, [Message.user("elsewhere")], agent=agent)
    sid = _stopped_chat(page, app_clean, agent)
    notice = page.locator(NOTICE)

    def check() -> None:
        expect(notice).to_have_count(1, timeout=10000)
        expect(notice).to_contain_text(_WITH_BUTTON)
        expect(notice.locator(CONTINUE)).to_be_enabled()
        _assert_paused(page)
        expect(_chats.replies(page)).to_have_count(0)

    check()
    _reload(page, agent)
    check()
    _chats.open_chat(page, other)
    expect(notice).to_have_count(0)
    _chats.open_chat(page, sid)
    check()


# ── AC8: Continue, older turns and a blocked chat ─────────────────────────────


def test_continue_after_a_reload_sends_once_and_the_older_notice_stays_without_it(
    app_clean: str, page: Page
) -> None:
    # The delay keeps the second turn running long enough to reload during it.
    agent = _agent(app_clean, delay_ms=5000)
    _stopped_chat(page, app_clean, agent)
    _reload(page, agent)
    expect(page.locator(CONTINUE)).to_be_enabled(timeout=10000)
    page.locator(CONTINUE).click()
    expect(_chats.messages(page, "user").nth(1)).to_have_text("continue", timeout=10000)

    _reload(page, agent)
    expect(_chats.working_turns(page)).to_have_count(1, timeout=10000)
    notices = page.locator(NOTICE)
    expect(notices).to_have_count(1)
    expect(notices).to_have_text(_OLDER)
    expect(page.locator(CONTINUE)).to_have_count(0)

    expect(notices).to_have_count(2, timeout=30000)
    expect(page.locator(CONTINUE)).to_have_count(1)
    expect(notices.last.locator(CONTINUE)).to_have_count(1)

    _reload(page, agent)
    expect(notices).to_have_count(2, timeout=10000)
    expect(notices.first).to_have_text(_OLDER)
    expect(notices.last).to_contain_text(_WITH_BUTTON)
    expect(page.locator(CONTINUE)).to_have_count(1)
    expect(_chats.messages(page, "user")).to_have_count(2)


def test_a_blocked_chat_has_no_usable_button_and_does_not_offer_one(
    app_clean: str, page: Page
) -> None:
    # A name that never existed: the composer is blocked. A deleted agent has no link (AC10).
    sid = _seeded(app_clean, _stopped_turn(), agent="gone-agent")
    _open(page, app_clean, sid)
    expect(page.locator(INPUT)).to_be_disabled()
    expect(page.locator(NOTICE)).to_have_text(re.compile("^" + re.escape(_NO_BUTTON)))
    expect(page.locator(CONTINUE)).to_be_disabled()
    expect(page.locator(LINK)).to_have_count(0)


# ── AC9: a connector chat ─────────────────────────────────────────────────────


def test_a_connector_chat_keeps_the_delivered_text_in_a_bubble(app_clean: str, page: Page) -> None:
    # The last text is platform-visible (delivered), the earlier one operator-only.
    msgs = _stopped_turn("Private thought", vis=OPERATOR_VISIBILITY)
    msgs.append(
        Message.assistant(
            "Sent to the person", tool_calls=[ToolCall(id="c2", name="tool_a", arguments={})]
        )
    )
    msgs.append(
        Message.tool(ToolResult(tool_call_id="c2", content="ok"), visibility=OPERATOR_VISIBILITY)
    )
    msgs[2].step_limit = None
    msgs[-1].step_limit = 2
    sid = _seeded(app_clean, msgs, platform="discord")
    _open(page, app_clean, sid)
    expect(page.locator(NOTICE)).to_contain_text(_WITH_BUTTON)
    _assert_paused(page)
    expect(_chats.replies(page)).to_have_count(1)
    expect(_chats.replies(page)).to_contain_text("Sent to the person")
    group = _chats.turn_group(page)
    assert "Private thought" in (group.text_content() or "")
    assert "Sent to the person" not in (group.text_content() or "")


def test_a_connector_chat_keeps_operator_only_text_in_the_group(app_clean: str, page: Page) -> None:
    msgs = _stopped_turn("Private thought", vis=OPERATOR_VISIBILITY)
    sid = _seeded(app_clean, msgs, platform="discord")
    _open(page, app_clean, sid)
    expect(page.locator(NOTICE)).to_contain_text(_WITH_BUTTON)
    _assert_paused(page)
    expect(_chats.replies(page)).to_have_count(0)
    assert "Private thought" in (_chats.turn_group(page).text_content() or "")


# ── AC10: the settings link ───────────────────────────────────────────────────


def test_the_link_is_there_after_a_reload(app_clean: str, page: Page) -> None:
    agent = _agent(app_clean)
    _stopped_chat(page, app_clean, agent)
    _reload(page, agent)
    expect(page.locator(LINK)).to_have_text("max iterations", timeout=10000)
    page.locator(LINK).click()
    _nav.expect_route(page, f"agents/{_nav.seg(agent)}/general")


def test_the_link_appears_when_the_agents_list_loads_after_the_replay(
    app_clean: str, page: Page
) -> None:
    agent = _agent(app_clean)
    _stopped_chat(page, app_clean, agent)
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    reads: list[Route] = []
    released = False

    def agents_list(route: Route) -> None:
        # The first read fails (the join does not wait for a successful one); later reads are
        # held until the replay has drawn the notice.
        if released:
            route.continue_()
        elif not reads:
            reads.append(route)
            route.abort()
        else:
            reads.append(route)

    page.route(re.compile(r"/api/agents$"), agents_list)
    _reload(page, agent)
    notice = page.locator(NOTICE)
    expect(notice).to_contain_text("raise max iterations in its settings.", timeout=10000)
    expect(page.locator(LINK)).to_have_count(0)
    assert len(reads) >= 2, "the replay did not read the agents list again"

    released = True
    for held in reads[1:]:
        held.continue_()
    expect(page.locator(LINK)).to_have_text("max iterations", timeout=10000)
    expect(notice).to_contain_text("raise max iterations in its settings.")
    assert errors == []


# ── AC11: a cancelled turn, and a reopened stopped turn ───────────────────────


def test_a_cancelled_turn_shows_no_notice_after_a_reload(app_clean: str, page: Page) -> None:
    agent = _agent(app_clean, delay_ms=5000)
    _nav.goto_root(page, app_clean)
    _chats.start_chat(page, agent)
    _chats.send_first(page, "hello")
    page.locator(STOP).click()
    expect(page.locator(STOPPED)).to_have_count(1, timeout=15000)
    _reload(page, agent)
    expect(_chats.messages(page, "user").first).to_be_visible(timeout=10000)
    expect(page.locator(SEND)).to_be_visible()
    expect(page.locator(NOTICE)).to_have_count(0)


def test_reopening_a_replayed_stopped_turn_leaves_no_stale_notice(
    app_clean: str, page: Page
) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    sid = _seeded(app_clean, _stopped_turn())
    _open(page, app_clean, sid)
    expect(page.locator(NOTICE)).to_have_count(1)
    expect(page.locator(CONTINUE)).to_have_count(1)
    _chats.emit_frame(page, {"type": "thinking", "content": "more thoughts"})
    expect(_chats.working_turns(page)).to_have_count(1)
    expect(page.locator(NOTICE)).to_have_count(0)
    expect(page.locator(CONTINUE)).to_have_count(0)
    assert errors == []
