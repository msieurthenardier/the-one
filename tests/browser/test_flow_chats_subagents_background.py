# ruff: noqa: E501  (inline JS snippets and selectors are evaluated verbatim)
"""Sub-agents left running, in the browser (M41 F3 L4, flight DD5, DD10).

Mock providers only. The mock parent picks a scripted entry by the number of tool results after
the last user message, so a wake turn (its own user message) restarts the script at entry 0:
every script here starts with a ``start_subagent`` call, and the sub-agent providers are deleted
once the runs are going, so the wake turn's repeat of that call is refused and it carries on to
its reply. Covers, as state transitions:

* [idle] -> [reply, background running] -> [returned] -> [wake reply]: the composer is free after
  the reply, the dock shows the Background badge and "running in the background", the Chats row
  counts the run and does not read working; the return draws a "Sub-agent returned" line, a work
  group and the wake reply; a reload draws the same line and no wake bubble;
* [operator turn] -> [return during the turn] -> [continuation] -> [held message sent];
* unread wins over working in a second window while a run is still going;
* Stop all after the reply stops the runs and starts no turn;
* a check-in line (the server's check-in interval set to its floor, 5 s).

Falls in the ``chats`` lane via the ``test_flow_chats_*`` glob.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from browser import _chats, _nav
from browser._credential_registry import auth_headers_for
from browser._credential_registry import unregister as _unregister_credential
from browser.conftest import _spawn_app, _teardown_proc, credentialed_context
from browser.seeders import seed_mock_agent, seed_mock_provider, seed_session
from playwright.sync_api import Browser, Page, expect

pytestmark = pytest.mark.browser

DOCK = '[data-testid="subagent-dock"]'
LINE = '[data-testid="subagent-dock-line"]'
BADGE = '[data-testid="subagent-dock-badge"]'
HEADER = '[data-testid="subagent-dock-header"]'
STOP_ALL = '[data-testid="subagent-dock-stop-all"]'
WAKE = '[data-testid="chat-subagent-wake-line"]'
COMPOSER_STOP = '[data-testid="chat-stop-btn"]'
SEND = '[data-testid="chat-send-btn"]'
INPUT = '[data-testid="chat-input"]'
QUEUED = '[data-testid="pending-queued"]'
WORKING = ".ui-list-pane-activity--working"
UNREAD = ".ui-list-pane-activity--new"
WAKE_TEXT = "Sub-agents you left running have returned."


def _start(call_id: str, label: str, provider: str) -> dict:
    return {
        "content": "",
        "tool_calls": [
            {
                "id": call_id,
                "name": "start_subagent",
                "arguments": {
                    "name": label,
                    "task": f"Do the {label} task.",
                    "provider": provider,
                    "model": "mock-default",
                },
            }
        ],
    }


class World:
    def __init__(self, base: str, agent: str, providers: dict[str, str]) -> None:
        self.base = base
        self.agent = agent
        self.providers = providers

    def drop_providers(self) -> None:
        """Delete the sub-agent providers: runs already built carry on, a repeated start is refused."""
        for pid in self.providers.values():
            r = httpx.delete(
                f"{self.base}/api/providers/{pid}", headers=auth_headers_for(self.base), timeout=5
            )
            assert r.status_code in (200, 204), r.text


def _world(
    base: str,
    script: list[dict],
    *,
    parent_config: dict | None = None,
    mid_chunks: int = 12,
    mid_delay: int = 600,
) -> World:
    providers = {
        "slow-sub": seed_mock_provider(
            base, name="slow-sub", config={"stream_chunks": ["slow "] * 40, "delay_ms": 700}
        ),
        "mid-sub": seed_mock_provider(
            base,
            name="mid-sub",
            config={
                "stream_chunks": ["mid "] * mid_chunks,
                "delay_ms": mid_delay,
                "response": {"content": "Mid done."},
            },
        ),
    }
    parent = seed_mock_provider(
        base, name="parent-llm", config={"responses": script, **(parent_config or {})}
    )
    agent = seed_mock_agent(base, parent, name="bg-parent")
    resp = httpx.put(
        f"{base}/api/agents/{agent}/subagents",
        json={"enabled": True},
        headers=auth_headers_for(base),
        timeout=5,
    )
    assert resp.status_code == 200, resp.text
    return World(base, agent, providers)


def _begin(page: Page, w: World, text: str = "do things in the background") -> str:
    page.set_viewport_size({"width": 1440, "height": 900})
    _nav.goto(page, w.base, "chats")
    _chats.start_chat(page, w.agent)
    return _chats.send_first(page, text)


def _runs(base: str, sid: str) -> list[dict]:
    resp = httpx.get(
        f"{base}/api/chat/sessions/{sid}/subagents", headers=auth_headers_for(base), timeout=5
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["subagents"]


def _no_errors(page: Page) -> None:
    expect(page.locator('[data-testid="chat-error"], [role="alert"]:visible')).to_have_count(0)


def _stop_everything(page: Page) -> None:
    if page.locator(STOP_ALL).is_visible():
        page.locator(STOP_ALL).click()


def test_reply_then_background_then_returned_then_the_wake_reply(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    w = _world(base, [_start("a", "one", "mid-sub"), {"content": "Started it, carrying on."}])
    # [idle] -> [reply, background running]
    sid = _begin(page, w)
    expect(_chats.replies(page)).to_have_count(1, timeout=30000)
    expect(_chats.replies(page)).to_contain_text("Started it, carrying on.")
    expect(page.locator(COMPOSER_STOP)).to_be_hidden()  # the composer is free
    expect(page.locator(SEND)).to_be_enabled()
    dock = page.locator(DOCK)
    expect(dock).to_be_visible(timeout=15000)
    expect(page.locator(LINE)).to_have_count(1)
    expect(page.locator(BADGE)).to_have_text("Background")
    expect(page.locator(HEADER)).to_have_text("Sub-agents · 1 running in the background")
    row = _chats.chat_row(page, sid)
    expect(row).to_contain_text("1 sub-agent running")
    expect(row.locator("xpath=ancestor::li").locator(WORKING)).to_have_count(0)
    _no_errors(page)
    w.drop_providers()  # the wake turn repeats the script's start; it is refused

    # [returned]: a line, a work group, the wake reply.
    expect(page.locator(WAKE)).to_have_count(1, timeout=45000)
    wake = page.locator(WAKE)
    expect(wake).to_have_attribute("data-kind", "returned")
    expect(wake.locator(".chip")).to_have_text("Sub-agent returned")
    expect(wake).to_contain_text("one finished")
    expect(page.get_by_role("button", name="Open one")).to_have_count(1)
    expect(_chats.replies(page)).to_have_count(2, timeout=30000)
    expect(page.locator(COMPOSER_STOP)).to_be_hidden(timeout=15000)
    expect(dock).to_be_hidden(timeout=15000)
    expect(row).not_to_contain_text("sub-agent running")
    expect(_chats.messages(page, "user")).to_have_count(1)  # the wake is no bubble
    assert WAKE_TEXT not in page.content()
    _no_errors(page)

    # A reload draws the same line from the replay, and no wake bubble.
    page.reload()
    page.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=15000)
    expect(page.locator(WAKE)).to_have_count(1)
    expect(page.locator(WAKE).locator(".chip")).to_have_text("Sub-agent returned")
    expect(_chats.messages(page, "user")).to_have_count(1)
    assert WAKE_TEXT not in page.content()
    _no_errors(page)


def test_a_return_during_the_turn_continues_it_and_the_held_message_waits(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    # Slow parent calls (about 3 s each) with a fast sub-agent: it returns during the second call.
    w = _world(
        base,
        [_start("a", "one", "mid-sub"), {"content": "Working on it."}],
        parent_config={"stream_chunks": ["go "] * 5, "delay_ms": 600},
        mid_chunks=3,
        mid_delay=400,
    )
    frames = _chats.chat_frames(page)
    # [operator turn]: the sub-agent starts, then the operator sends a message, which is held.
    sid = _begin(page, w)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    w.drop_providers()
    box = page.locator(INPUT)
    box.fill("and then this")
    box.press("Enter")
    expect(page.locator(QUEUED)).to_be_visible()
    # [after the first reply]: Stop stays shown, Send stays off, the message stays held.
    expect(_chats.replies(page)).to_have_count(1, timeout=30000)
    expect(page.locator(COMPOSER_STOP)).to_be_visible()
    expect(page.locator(SEND)).to_be_disabled()
    expect(page.locator(QUEUED)).to_be_visible()
    assert not [f for f in frames if f.get("message") == "and then this"], frames
    # [return] -> [continuation]: the line and the continuation's reply follow.
    expect(page.locator(WAKE)).to_have_count(1, timeout=30000)
    expect(page.locator(WAKE)).to_have_attribute("data-kind", "returned")
    expect(_chats.replies(page)).to_have_count(2, timeout=30000)
    # [held message sent] after the hold's last done: its bubble, then its turn.
    expect(_chats.messages(page, "user").filter(has_text="and then this")).to_have_count(
        1, timeout=30000
    )
    expect(page.locator(QUEUED)).to_be_hidden()
    expect(page.locator(COMPOSER_STOP)).to_be_hidden(timeout=45000)
    expect(page.locator(SEND)).to_be_enabled()
    assert sid == _chats.current_session_id(page)
    _no_errors(page)


def test_unread_wins_over_working_while_a_run_still_goes(
    app_clean: str, page: Page, browser: Browser
) -> None:
    base = app_clean
    w = _world(
        base,
        [
            _start("a", "one", "mid-sub"),
            _start("b", "two", "slow-sub"),
            {"content": "Both started."},
        ],
        mid_chunks=10,
    )
    elsewhere = seed_session(base, w.agent, "elsewhere", "2026-12-20T09:00:00+00:00")
    sid = _begin(page, w)
    expect(_chats.replies(page)).to_have_count(1, timeout=30000)
    expect(page.locator(LINE)).to_have_count(2, timeout=15000)
    w.drop_providers()
    # Neither window is viewing the chat when the wake's reply lands: this one goes to Settings,
    # the other sits on another chat (a visible pane on the chat counts as viewing).
    _nav.goto(page, base, "settings")
    other = credentialed_context(browser, base).new_page()
    other.set_viewport_size({"width": 1440, "height": 900})
    _nav.goto(other, base, "chats")
    _chats.open_chat(other, elsewhere)
    row = _chats.chat_row(other, sid).locator("xpath=ancestor::li")
    expect(row).to_contain_text("2 sub-agents running", timeout=15000)

    # After the wake's reply the chat reads unread (never working), and its text still counts the
    # run that goes on.
    expect(row.locator(UNREAD)).to_have_count(1, timeout=60000)
    expect(row.locator(WORKING)).to_have_count(0)
    expect(row).to_contain_text("1 sub-agent running")
    # Opening the chat in the first window shows no dot there and clears it in the other.
    _nav.goto(page, base, f"chats/{_nav.seg(sid)}")
    page.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=15000)
    mine = _chats.chat_row(page, sid).locator("xpath=ancestor::li")
    expect(mine.locator(UNREAD)).to_have_count(0)
    expect(row.locator(UNREAD)).to_have_count(0, timeout=15000)
    expect(row.locator(WORKING)).to_have_count(0)
    expect(row).to_contain_text("1 sub-agent running")
    expect(page.locator(WAKE)).to_have_count(1)
    expect(page.locator(BADGE)).to_have_count(1)
    _stop_everything(page)


def test_stop_all_after_the_reply_stops_the_runs_and_starts_no_turn(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    w = _world(
        base,
        [
            _start("a", "one", "slow-sub"),
            _start("b", "two", "slow-sub"),
            {"content": "Both started."},
        ],
    )
    sid = _begin(page, w)
    expect(_chats.replies(page)).to_have_count(1, timeout=30000)
    expect(page.locator(LINE)).to_have_count(2, timeout=15000)
    expect(page.locator(BADGE)).to_have_count(2)
    expect(page.locator(HEADER)).to_have_text("Sub-agents · 2 running in the background")
    page.locator(STOP_ALL).click()
    expect(page.locator(DOCK)).to_be_hidden(timeout=15000)
    runs = _runs(base, sid)
    assert sorted(r["state"] for r in runs) == ["stopped_by_operator"] * 2, runs
    # No turn starts (a stop is no return), and the composer stays free.
    page.wait_for_timeout(3500)
    expect(page.locator(WAKE)).to_have_count(0)
    expect(_chats.working_turns(page)).to_have_count(0)
    expect(page.locator(COMPOSER_STOP)).to_be_hidden()
    expect(page.locator(SEND)).to_be_enabled()
    expect(_chats.replies(page)).to_have_count(1)
    assert [r["state"] for r in _runs(base, sid)] == ["stopped_by_operator"] * 2
    _no_errors(page)


@pytest.fixture
def app_checkin(tmp_path: Path) -> Iterator[str]:
    """An app whose check-in interval is the floor (5 s)."""
    base, proc, _credential, _data_dir = _spawn_app(
        tmp_path, extra_env={"THE_ONE_SUBAGENT_CHECKIN_SECONDS": "5"}
    )
    try:
        yield base
    finally:
        _unregister_credential(base)
        _teardown_proc(proc)


def test_a_check_in_line_shows_while_a_run_goes_on(app_checkin: str, page: Page) -> None:
    base = app_checkin
    w = _world(base, [_start("a", "one", "slow-sub"), {"content": "Started it."}])
    _begin(page, w)
    expect(_chats.replies(page)).to_have_count(1, timeout=30000)
    expect(page.locator(BADGE)).to_have_count(1, timeout=15000)
    w.drop_providers()
    wake = page.locator(WAKE)
    expect(wake).to_have_count(1, timeout=45000)
    expect(wake).to_have_attribute("data-kind", "checkin")
    expect(wake).to_contain_text("Check-in · 1 sub-agent still running · ")
    expect(_chats.replies(page)).to_have_count(2, timeout=30000)
    expect(page.locator(COMPOSER_STOP)).to_be_hidden(timeout=15000)
    assert WAKE_TEXT not in page.content()
    _stop_everything(page)
