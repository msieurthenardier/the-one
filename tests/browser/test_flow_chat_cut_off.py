"""The cut-off notice and its Continue button in the web transcript (sortie 30 leg 2, DD5).

A reply that ran out of room draws a framed row (``chat-cut-off``) directly under the turn's
reply, or under its work group when the reply has no text, live and after a reload. Continue
(``chat-cut-off-continue``) is offered only on the chat's latest turn. The mock provider scripts
``stop_reason`` and ``output_tokens`` per response. Position is asserted by DOM order, never by
a screenshot.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from browser import _chats, _nav
from browser.seeders import seed_mock_agent, seed_mock_provider, seed_session
from playwright.sync_api import Page, expect

from the_one.db.codec import encode_messages
from the_one.llm.base import Message, ThinkingBlock, TokenUsage

pytestmark = pytest.mark.browser

NOTICE = '[data-testid="chat-cut-off"]'
CONTINUE = '[data-testid="chat-cut-off-continue"]'
INPUT = '[data-testid="chat-input"]'
SEND = '[data-testid="chat-send-btn"]'

_LIMIT_TEXT = (
    "The reply ran out of room before it finished: it used all 16,384 output tokens it was allowed."
)
_CONTEXT_TEXT = (
    "The reply ran out of room before it finished: the conversation filled the model's "
    "context window."
)

# The log's direct children as a compact kind list, in DOM order.
_KINDS_JS = """() => Array.from(document.querySelector('.area-chat .messages').children).map(e => {
  const t = e.getAttribute('data-testid');
  if (t === 'turn-work') return 'work';
  if (t === 'message') {
    const role = e.className.match(/ui-message--(user|assistant|tool|system)/)[1];
    return role + ':' + e.textContent.trim().slice(0, 24);
  }
  if (e.classList.contains('ui-message-attribution')) return 'attr';
  return t || e.className || e.tagName;
})"""

_CUT = {"content": "Partial answer", "stop_reason": "max_tokens", "output_tokens": 16384}


def _suffix() -> str:
    return uuid.uuid4().hex[:6]


def _agent(base: str, **config: Any) -> str:
    pid = seed_mock_provider(base, name=f"p-{_suffix()}", config=config or None)
    return seed_mock_agent(base, pid, name=f"co-{_suffix()}")


def _joined(page: Page, base: str, agent: str, text: str = "hello") -> None:
    _nav.goto_root(page, base)
    _chats.start_chat(page, agent)
    _chats.send_first(page, text)
    expect(page.locator(SEND)).to_be_enabled(timeout=15000)


def _cut_reply(text: str = "partial", tokens: int = 16384, reason: str = "max_tokens") -> Message:
    return Message.assistant(
        text, usage=TokenUsage(input_tokens=10, output_tokens=tokens), stop_reason=reason
    )


def _seeded(base: str, msgs: list[Message], *, agent: str | None = None) -> tuple[str, str]:
    if agent is None:
        agent = _agent(base)
    sid = seed_session(
        base, agent, "Cut off", "2026-01-02T00:00:00Z", messages=encode_messages(msgs)
    )
    return agent, sid


def _open(page: Page, base: str, sid: str) -> None:
    _nav.goto_root(page, base)
    _chats.open_chat(page, sid)
    expect(_chats.messages(page, "user").first).to_be_visible(timeout=10000)


def _body(page: Page, nth: int = -1) -> str:
    return page.locator(NOTICE).nth(nth).locator(".ui-notice-body").inner_text()


# ── AC5, AC6: where the notice sits, live and after a reload ──────────────────────────────


def test_the_notice_follows_the_reply_live_and_after_a_reload(app_clean: str, page: Page) -> None:
    agent = _agent(app_clean, response=_CUT)
    _joined(page, app_clean, agent)
    expect(page.locator(NOTICE)).to_have_count(1, timeout=15000)
    assert _body(page) == _LIMIT_TEXT

    def tail() -> list[str]:
        kinds = page.evaluate(_KINDS_JS)
        return kinds[kinds.index("assistant:Partial answer") :]

    # The reply's attribution line belongs to the reply; the notice follows both, last in the log.
    assert tail() == ["assistant:Partial answer", "attr", "chat-cut-off"], tail()
    page.reload()
    _chats.expect_chat(page, agent, timeout=10000)
    expect(page.locator(NOTICE)).to_have_count(1, timeout=10000)
    assert _body(page) == _LIMIT_TEXT
    assert tail() == ["assistant:Partial answer", "attr", "chat-cut-off"], tail()


def test_a_reply_with_no_text_puts_the_notice_after_its_work_group(
    app_clean: str, page: Page
) -> None:
    agent = _agent(
        app_clean,
        response={
            "content": "",
            "thinking": [{"type": "thinking", "thinking": "pondering", "signature": "s"}],
            "stop_reason": "max_tokens",
            "output_tokens": 16384,
        },
    )
    _joined(page, app_clean, agent)
    expect(page.locator(NOTICE)).to_have_count(1, timeout=15000)

    def tail() -> list[str]:
        kinds = page.evaluate(_KINDS_JS)
        return kinds[kinds.index("work") :]

    assert tail() == ["work", "chat-cut-off"], tail()
    page.reload()
    _chats.expect_chat(page, agent, timeout=10000)
    expect(page.locator(NOTICE)).to_have_count(1, timeout=10000)
    assert tail() == ["work", "chat-cut-off"], tail()


def test_a_context_window_cut_off_has_its_own_copy(app_clean: str, page: Page) -> None:
    agent = _agent(
        app_clean,
        response={"content": "Partial", "stop_reason": "context_window", "output_tokens": 50},
    )
    _joined(page, app_clean, agent)
    expect(page.locator(NOTICE)).to_have_count(1, timeout=15000)
    assert _body(page) == _CONTEXT_TEXT


def test_a_normal_reply_draws_no_notice(app_clean: str, page: Page) -> None:
    agent = _agent(app_clean, response={"content": "All done"})
    _joined(page, app_clean, agent)
    expect(_chats.messages(page, "assistant")).to_have_count(1, timeout=10000)
    expect(page.locator(NOTICE)).to_have_count(0)
    page.reload()
    _chats.expect_chat(page, agent, timeout=10000)
    expect(_chats.messages(page, "assistant")).to_have_count(1, timeout=10000)
    expect(page.locator(NOTICE)).to_have_count(0)


# ── AC7: Continue ─────────────────────────────────────────────────────────────────────────


def test_continue_sends_one_message_and_only_the_latest_turn_has_it(
    app_clean: str, page: Page
) -> None:
    agent = _agent(app_clean, response=_CUT)
    _joined(page, app_clean, agent)
    btn = page.locator(CONTINUE)
    expect(btn).to_have_count(1, timeout=15000)
    expect(btn).to_have_text("Continue")
    assert btn.evaluate("e => e.tagName") == "BUTTON"
    # It sits at the right of the framed row, inside the notice.
    assert page.locator(f"{NOTICE} {CONTINUE}").count() == 1
    btn.click()
    expect(_chats.messages(page, "user").nth(1)).to_have_text("continue", timeout=10000)
    # The mock cuts the next reply off too: two notices, the older one without its button.
    expect(page.locator(NOTICE)).to_have_count(2, timeout=15000)
    expect(page.locator(CONTINUE)).to_have_count(1, timeout=10000)
    expect(page.locator(NOTICE).first.locator(CONTINUE)).to_have_count(0)
    expect(page.locator(NOTICE).last.locator(CONTINUE)).to_have_count(1)
    # After a reload the same holds: Continue on the latest turn only.
    page.reload()
    _chats.expect_chat(page, agent, timeout=10000)
    expect(page.locator(NOTICE)).to_have_count(2, timeout=10000)
    expect(page.locator(CONTINUE)).to_have_count(1)
    expect(page.locator(NOTICE).last.locator(CONTINUE)).to_have_count(1)


def test_an_older_cut_off_turn_has_no_continue_after_a_reload(app_clean: str, page: Page) -> None:
    _, sid = _seeded(
        app_clean,
        [
            Message.user("first"),
            _cut_reply("old partial"),
            Message.user("second"),
            Message.assistant("a whole reply"),
        ],
    )
    _open(page, app_clean, sid)
    expect(page.locator(NOTICE)).to_have_count(1)
    expect(page.locator(CONTINUE)).to_have_count(0)
    _, sid2 = _seeded(
        app_clean,
        [
            Message.user("first"),
            _cut_reply("old partial"),
            Message.user("second"),
            _cut_reply("new partial"),
        ],
    )
    _open(page, app_clean, sid2)
    expect(page.locator(NOTICE)).to_have_count(2)
    expect(page.locator(CONTINUE)).to_have_count(1)
    expect(page.locator(NOTICE).last.locator(CONTINUE)).to_have_count(1)
    expect(page.locator(NOTICE).first.locator(CONTINUE)).to_have_count(0)


def test_a_frame_from_elsewhere_removes_the_button(app_clean: str, page: Page) -> None:
    agent, sid = _seeded(app_clean, [Message.user("go"), _cut_reply()])
    _open(page, app_clean, sid)
    expect(page.locator(CONTINUE)).to_have_count(1)
    page.evaluate(
        """() => App.areas.find(a => a.id === 'chat')._turnFrames()
            .handle({type: 'user', content: 'from another tab'})"""
    )
    expect(page.locator(CONTINUE)).to_have_count(0)
    expect(page.locator(NOTICE)).to_have_count(1)


def test_a_blocked_chat_disables_continue(app_clean: str, page: Page) -> None:
    # A name that never existed: the composer is blocked, so Continue is built but disabled.
    sid = seed_session(
        app_clean,
        "gone-agent",
        "Gone chat",
        "2026-01-02T00:00:00Z",
        messages=encode_messages([Message.user("go"), _cut_reply()]),
    )
    _nav.goto_root(page, app_clean)
    _chats.open_chat(page, sid)
    expect(_chats.messages(page, "user").first).to_be_visible(timeout=10000)
    expect(page.locator(INPUT)).to_be_disabled()
    expect(page.locator(NOTICE)).to_have_count(1)
    expect(page.locator(CONTINUE)).to_be_disabled()


def test_reopening_a_replayed_cut_off_turn_leaves_no_stale_notice(
    app_clean: str, page: Page
) -> None:
    """The last turn is replayed closed with its notice and Continue; a live frame then re-opens
    it as a live turn (`ensureOpen` -> `clearLog`): the old notice and its button go, no error."""
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    agent, sid = _seeded(
        app_clean,
        [
            Message.user("go"),
            Message.assistant(
                "",
                tool_calls=[],
                thinking=[ThinkingBlock(type="thinking", thinking="pondering", signature="s")],
                usage=TokenUsage(input_tokens=1, output_tokens=7),
                stop_reason="max_tokens",
            ),
        ],
    )
    _open(page, app_clean, sid)
    expect(page.locator(NOTICE)).to_have_count(1)
    expect(page.locator(CONTINUE)).to_have_count(1)
    page.evaluate(
        """() => App.areas.find(a => a.id === 'chat')._turnFrames()
            .handle({type: 'thinking', content: 'more thoughts'})"""
    )
    expect(page.locator(NOTICE)).to_have_count(0)
    expect(page.locator(CONTINUE)).to_have_count(0)
    assert errors == []
