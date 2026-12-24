# ruff: noqa: E501  (inline JS snippets and selectors are evaluated verbatim)
"""The client of a left-running sub-agent, driven by synthetic frames (M41 F3 L4, flight DD5,
DD10): a ``done`` with ``continues`` keeps the turn running, a wake or check-in message is a quiet
line (never a bubble), a replayed one is the same line, and a wake turn is a turn in flight.
Frames go through ``_chats.emit_frame`` (the real ``ws.onmessage`` path); no run happens. The
stubbed-route dock cases (the cap line from a read with ``wakes_paused``) are here too.
Chromium; falls in the ``chats`` lane.
"""

from __future__ import annotations

import pytest
from browser import _chats, _nav
from browser.seeders import SeededApp, seed_session
from playwright.sync_api import Page, expect

from the_one.db.codec import encode_messages
from the_one.llm.base import Message

pytestmark = pytest.mark.browser

SECRET = "SECRET-MODEL-FACING-TEXT"


def _wake(sid: str, kind: str = "returned", n: int = 1, **over: object) -> dict:
    handles = [f"s{i + 1}" for i in range(n)]
    names = ["Scout", "Digger", "Mapper"][:n]
    return {
        "type": "user",
        "content": SECRET,
        "source": "subagent",
        "session_id": sid,
        "subagent_wake": {"kind": kind, "handles": handles, "names": names},
        **over,
    }


def _open(page: Page, app: SeededApp, title: str = "wake chat") -> str:
    sid = seed_session(app.base_url, app.agent_name, title, "2026-12-20T09:00:00+00:00")
    page.set_viewport_size({"width": 1440, "height": 900})
    _nav.goto(page, app.base_url, "chats")
    _chats.open_chat(page, sid)
    return sid


def _log(page: Page):
    return page.locator(".messages:not(#gleepglorp-drawer *)").first


def _line(page: Page):
    return page.locator('[data-testid="chat-subagent-wake-line"]')


def test_a_checkin_frame_is_a_line_and_a_turn_in_flight(
    app_with_agent: SeededApp, page: Page
) -> None:
    sid = _open(page, app_with_agent)
    stop = page.locator('[data-testid="chat-stop-btn"]')
    expect(stop).to_be_hidden()
    _chats.emit_frame(page, _wake(sid, "checkin", 2))
    line = _line(page)
    expect(line).to_have_count(1)
    expect(line).to_have_attribute("data-kind", "checkin")
    expect(line).to_contain_text("Check-in · 2 sub-agents still running · ")
    # A line, never a bubble; the model-facing text is not in the page at all.
    expect(_chats.messages(page, "user")).to_have_count(0)
    assert SECRET not in page.content()
    assert "[subagent]" not in _log(page).inner_text()
    # The self-started turn reads as a turn in flight, the way a routine's does.
    expect(_chats.working_turns(page)).to_have_count(1)
    expect(stop).to_be_visible()
    expect(page.locator('[data-testid="chat-send-btn"]')).to_be_disabled()
    # A frame for another chat starts no turn here (the line is drawn as any user frame is).
    _chats.emit_frame(page, _wake("other-chat", "checkin", 1))
    expect(_chats.working_turns(page)).to_have_count(1)


def test_a_returned_frame_names_one_run_with_an_open_button(
    app_with_agent: SeededApp, page: Page
) -> None:
    sid = _open(page, app_with_agent)
    _chats.emit_frame(page, _wake(sid, "returned", 1))
    line = _line(page)
    expect(line).to_have_attribute("data-kind", "returned")
    expect(line.locator(".chip")).to_have_count(0)
    expect(line).to_contain_text("Sub-agent returned: Scout · ")
    button = page.get_by_role("button", name="Open Scout")
    expect(button).to_have_count(1)
    expect(button).to_have_text("Scout")
    # One style, left-aligned: the name carries no chrome and the line's own size and colour.
    style = line.evaluate(
        """el => {
          const b = el.querySelector('[data-handle]');
          const s = getComputedStyle(b), l = getComputedStyle(el);
          return {
            pad: s.paddingLeft, border: s.borderTopWidth, bg: s.backgroundColor,
            size: s.fontSize === l.fontSize, color: s.color === l.color,
            weight: s.fontWeight === l.fontWeight,
            align: l.alignSelf.replace('flow-', 'flex-'),  // Chromium 161: flow-start
          };
        }"""
    )
    assert style == {
        "pad": "0px",
        "border": "0px",
        "bg": "rgba(0, 0, 0, 0)",
        "size": True,
        "color": True,
        "weight": True,
        "align": "flex-start",
    }
    assert SECRET not in page.content()
    # Several runs: the line names none, and has no button.
    _chats.emit_frame(page, _wake(sid, "returned", 3))
    expect(_line(page).last).to_contain_text("3 sub-agents returned · ")
    expect(_line(page).last.get_by_role("button")).to_have_count(0)
    # The button opens the run's view (the run is unknown here: its "no longer available" state).
    button.click()
    expect(page.locator('[data-testid="subagent-view"]')).to_be_visible()


def test_a_restored_event_with_the_mark_is_the_same_line(
    app_with_agent: SeededApp, page: Page
) -> None:
    wake = Message.user(SECRET)
    wake.subagent_wake = {"kind": "returned", "handles": ["s1"], "names": ["Scout"]}
    sid = seed_session(
        app_with_agent.base_url,
        app_with_agent.agent_name,
        "restored wake",
        "2026-12-20T09:00:00+00:00",
        messages=encode_messages([Message.user("start it"), wake, Message.assistant("All done.")]),
    )
    page.set_viewport_size({"width": 1440, "height": 900})
    _nav.goto(page, app_with_agent.base_url, "chats")
    _chats.open_chat(page, sid)
    line = _line(page)
    expect(line).to_have_count(1)
    expect(line).to_contain_text("Sub-agent returned: Scout")
    # Only the operator's own message is a bubble; the wake's text is nowhere in the page.
    expect(_chats.messages(page, "user")).to_have_count(1)
    assert SECRET not in page.content()
    assert "[restored]" not in _log(page).inner_text()


def test_a_continuing_done_keeps_the_turn_running_and_the_held_message_held(
    app_with_agent: SeededApp, page: Page
) -> None:
    frames = _chats.chat_frames(page)  # before the page loads: it hooks the socket's constructor
    sid = _open(page, app_with_agent)
    stop = page.locator('[data-testid="chat-stop-btn"]')
    send = page.locator('[data-testid="chat-send-btn"]')
    # A turn in flight that this window did not start (a wake), a message held meanwhile.
    _chats.emit_frame(page, _wake(sid, "returned", 1))
    expect(stop).to_be_visible()
    box = page.locator('[data-testid="chat-input"]')
    box.fill("one more thing")
    box.press("Enter")
    expect(page.locator('[data-testid="pending-queued"]')).to_be_visible()
    frames.clear()
    # The call's reply lands and its done says the hold continues.
    _chats.emit_frame(page, {"type": "assistant_chunk", "content": "First reply."})
    _chats.emit_frame(page, {"type": "done", "continues": True})
    expect(_chats.replies(page)).to_contain_text("First reply.")
    expect(stop).to_be_visible()
    expect(send).to_be_disabled()
    expect(page.locator('[data-testid="pending-queued"]')).to_be_visible()
    page.wait_for_timeout(300)
    assert not [f for f in frames if f.get("message")], "the held message was sent too early"
    # The continuation: its marked frame, its reply, then a plain done frees everything.
    _chats.emit_frame(page, _wake(sid, "returned", 1))
    expect(_line(page)).to_have_count(2)  # the first call's line and the continuation's
    expect(_chats.working_turns(page)).to_have_count(1)
    _chats.emit_frame(page, {"type": "assistant_chunk", "content": "Second reply."})
    _chats.emit_frame(page, {"type": "done"})
    expect(_chats.replies(page)).to_contain_text(["First reply.", "Second reply."])
    page.wait_for_timeout(400)
    assert [f for f in frames if f.get("message") == "one more thing"], frames


def test_a_plain_done_after_a_continuing_one_frees_the_composer(
    app_with_agent: SeededApp, page: Page
) -> None:
    sid = _open(page, app_with_agent)
    stop = page.locator('[data-testid="chat-stop-btn"]')
    _chats.emit_frame(page, _wake(sid, "returned", 1))
    _chats.emit_frame(page, {"type": "assistant_chunk", "content": "Reply."})
    _chats.emit_frame(page, {"type": "done", "continues": True})
    expect(stop).to_be_visible()
    # The announced continuation never runs: the server's closing plain done is the terminal frame.
    _chats.emit_frame(page, {"type": "done"})
    expect(stop).to_be_hidden()
    expect(page.locator('[data-testid="chat-send-btn"]')).to_be_enabled()
    expect(_chats.working_turns(page)).to_have_count(0)


def test_a_rejoin_in_the_gap_leaves_no_empty_working_group(
    app_with_agent: SeededApp, page: Page
) -> None:
    sid = _open(page, app_with_agent)
    _chats.emit_frame(page, _wake(sid, "returned", 1))
    _chats.emit_frame(page, {"type": "assistant_chunk", "content": "First reply."})
    _chats.emit_frame(page, {"type": "done", "continues": True})
    expect(_chats.working_turns(page)).to_have_count(0)
    # A re-join in the gap opens the (empty) work group of a turn in flight, as session_joined does.
    page.evaluate("() => App.areas.find(a => a.id === 'chat')._turnWork().begin()")
    expect(_chats.working_turns(page)).to_have_count(1)
    # The continuation's marked frame arrives: exactly one working group, not two.
    _chats.emit_frame(page, _wake(sid, "returned", 1))
    expect(_chats.working_turns(page)).to_have_count(1)
    expect(_chats.turn_groups(page)).to_have_count(1)


def test_a_cancelled_frame_still_ends_the_whole_hold(app_with_agent: SeededApp, page: Page) -> None:
    sid = _open(page, app_with_agent)
    stop = page.locator('[data-testid="chat-stop-btn"]')
    _chats.emit_frame(page, _wake(sid, "returned", 1))
    _chats.emit_frame(page, {"type": "done", "continues": True})
    expect(stop).to_be_visible()
    _chats.emit_frame(page, {"type": "cancelled"})
    expect(stop).to_be_hidden()
    expect(page.locator('[data-testid="chat-send-btn"]')).to_be_enabled()


def test_the_dock_reads_the_cap_line_from_the_read_and_stays_shown(
    app_with_agent: SeededApp, page: Page
) -> None:
    sid = _open(page, app_with_agent)
    dock = page.locator('[data-testid="subagent-dock"]')
    cap = page.locator('[data-testid="subagent-dock-cap"]')
    ended = {
        "id": "sub_" + "a" * 16,
        "handle": "s1",
        "name": "Scout",
        "model": "m",
        "provider_name": "P",
        "state": "done",
        "started_at": "2026-12-20T09:00:00+00:00",
        "ended_at": "2026-12-20T09:00:05+00:00",
        "tool_calls": 1,
        "background": False,
    }
    body = {"subagents": [ended], "limit": 5, "wakes_paused": True}
    page.route(
        f"**/api/chat/sessions/{sid}/subagents?current=1",
        lambda route: route.fulfill(status=200, content_type="application/json", json=body),
    )
    _chats.emit_frame(page, {"type": "subagents_changed", "session_id": sid})
    expect(dock).to_be_visible()
    expect(cap).to_contain_text("stopped continuing on its own.")
    expect(cap).to_contain_text("handed over with your next message.")
    expect(page.locator('[data-testid="subagent-dock-line"]')).to_have_count(1)
    # Announced once through the persistent status node, not again on a later read.
    status = page.locator('[data-testid="subagent-dock-status"]')
    expect(status).to_contain_text("stopped continuing on its own.")
    page.evaluate(
        "() => { document.querySelector('[data-testid=subagent-dock-status]').textContent = ''; }"
    )
    _chats.emit_frame(page, {"type": "subagents_changed", "session_id": sid})
    page.wait_for_timeout(400)
    expect(status).to_have_text("")
    # The cap clears with the next read.
    body["wakes_paused"] = False
    _chats.emit_frame(page, {"type": "subagents_changed", "session_id": sid})
    expect(dock).to_be_hidden()
