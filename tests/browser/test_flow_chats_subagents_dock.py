# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""The sub-agents dock above the chat composer (M41 F2 L2, flight DD1, DD2, DD6, DD7, DD12).

Mock providers only: a parent agent whose script starts sub-agents on slow mock providers
(``stream_chunks`` with ``delay_ms``) and waits for them. Covers, as state transitions:

* [idle] -> [running] -> [done]: the dock appears with the first start, a slow first reply
  reads "Waiting for the model" with a ticking time, the Chats list reads working, and the dock
  hides after the last run ended with that ending announced;
* [limit 1]: the second start reads Waiting "1 of 1 running";
* Stop on one line: it reads "Stopped by you", focus goes to the next line's Stop, the other
  runs on, the composer still shows Stop, and the parent's wait result reads the operator stop;
* Stop all: every run ends "Stopped by you", focus goes to the composer's input, the turn
  carries on to its reply;
* a second window joined mid-run, and a reload mid-run, show the same dock;
* a frame for another chat is ignored, a burst of frames reads at most twice, a 404 is quiet;
* keyboard order and the smallest window.

Falls in the ``chats`` lane via the ``test_flow_chats_*`` glob.
"""

from __future__ import annotations

import httpx
import pytest
from browser import _chats, _nav
from browser._credential_registry import auth_headers_for
from browser.conftest import credentialed_context
from browser.seeders import seed_mock_agent, seed_mock_provider
from playwright.sync_api import Browser, Page, expect

pytestmark = pytest.mark.browser

SLOW, MID = "slow-sub", "mid-sub"
DOCK = '[data-testid="subagent-dock"]'
LINE = '[data-testid="subagent-dock-line"]'
STATE = '[data-testid="subagent-dock-state"]'
STOP = '[data-testid="subagent-dock-stop"]'
STOP_ALL = '[data-testid="subagent-dock-stop-all"]'
STATUS = '[data-testid="subagent-dock-status"]'
INPUT = '[data-testid="chat-input"]'
COMPOSER_STOP = '[data-testid="chat-stop-btn"]'
LIST_WORKING = ".ui-list-pane-activity--working"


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


def _wait() -> dict:
    return {
        "content": "",
        "tool_calls": [{"id": "w1", "name": "wait_for_subagents", "arguments": {}}],
    }


def _world(base: str, script: list[dict], limit: int | None = None) -> str:
    """A slow and a middling sub-agent provider, and a parent agent with the switch on."""
    seed_mock_provider(base, name=SLOW, config={"stream_chunks": ["slow "] * 40, "delay_ms": 700})
    seed_mock_provider(
        base,
        name=MID,
        config={
            "stream_chunks": ["mid "] * 8,
            "delay_ms": 600,
            "response": {"content": "Mid done."},
        },
    )
    provider_id = seed_mock_provider(base, name="parent-llm", config={"responses": script})
    agent = seed_mock_agent(base, provider_id, name="dock-parent")
    body: dict = {"enabled": True}
    if limit is not None:
        body["limit"] = limit
    resp = httpx.put(
        f"{base}/api/agents/{agent}/subagents",
        json=body,
        headers=auth_headers_for(base),
        timeout=5,
    )
    assert resp.status_code == 200, resp.text
    return agent


def _begin(page: Page, base: str, agent: str) -> str:
    page.set_viewport_size({"width": 1440, "height": 900})
    _nav.goto(page, base, "chats")
    _chats.start_chat(page, agent)
    return _chats.send_first(page, "do things in parallel")


def _runs(base: str, sid: str) -> list[dict]:
    resp = httpx.get(
        f"{base}/api/chat/sessions/{sid}/subagents", headers=auth_headers_for(base), timeout=5
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["subagents"]


def _line(page: Page, name: str):
    return page.locator(LINE).filter(has=page.get_by_role("button", name=name, exact=True))


def _cleanup(page: Page) -> None:
    """End a long turn at the end of a test (the composer's Stop ends its sub-agents)."""
    if page.locator(COMPOSER_STOP).is_visible():
        page.locator(COMPOSER_STOP).click()
        expect(page.locator(COMPOSER_STOP)).to_be_hidden(timeout=15000)


def _no_errors(page: Page) -> None:
    expect(page.locator('[data-testid="chat-error"], [role="alert"]:visible')).to_have_count(0)


def test_the_dock_shows_the_wait_ticks_reads_working_then_hides_with_the_ending_announced(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "one", MID), _wait(), {"content": "All reported."}])
    # [dock hidden before any run]
    _nav.goto(page, base, "chats")
    expect(page.locator(DOCK)).to_be_hidden()
    sid = _begin(page, base, agent)

    # [running]: the dock appears with the first start; the landmark is named.
    dock = page.locator(DOCK)
    expect(dock).to_be_visible(timeout=15000)
    expect(page.get_by_role("region", name="Sub-agents")).to_have_count(1)
    expect(page.locator(LINE)).to_have_count(1)
    expect(page.locator('[data-testid="subagent-dock-header"]')).to_contain_text("1 running")
    # DD5: a started sub-agent whose model has said nothing reads "Waiting for the model"; the
    # time ticks without a request.
    line = _line(page, "one")
    expect(line.locator(STATE)).to_contain_text("Waiting for the model", timeout=15000)
    first = line.locator(STATE).inner_text()
    page.wait_for_function(
        "([sel, t]) => document.querySelector(sel).textContent.trim() !== t",
        arg=[f"{LINE} {STATE}", first.strip()],
        timeout=5000,
    )
    # DD12: the chat reads working in the list while its sub-agent runs.
    expect(page.locator(LIST_WORKING).first).to_be_visible(timeout=10000)
    # The composer stays in its working state.
    expect(page.locator(COMPOSER_STOP)).to_be_visible()

    # [done]: the dock hides after the last run ended, and the ending is announced.
    expect(page.locator(STATUS)).to_have_text("one: Done", timeout=30000)
    expect(dock).to_be_hidden()
    expect(_chats.replies(page)).to_have_text("All reported.", timeout=30000)
    assert [r["state"] for r in _runs(base, sid)] == ["done"]
    _no_errors(page)


def test_at_a_limit_of_one_the_second_start_waits(app_clean: str, page: Page) -> None:
    base = app_clean
    agent = _world(
        base,
        [_start("a", "one", SLOW), _start("b", "two", SLOW), _wait(), {"content": "unreached"}],
        limit=1,
    )
    _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(2, timeout=30000)
    expect(_line(page, "two").locator(STATE)).to_have_text(
        "Waiting · 1 of 1 running", timeout=15000
    )
    expect(page.locator('[data-testid="subagent-dock-header"]')).to_have_text(
        "Sub-agents · 1 running · 1 waiting"
    )
    # A waiting line has Stop too.
    expect(page.get_by_role("button", name="Stop two")).to_be_visible()
    _cleanup(page)
    # The turn's end stops them both; the dock goes, each ending announced once.
    expect(page.locator(DOCK)).to_be_hidden(timeout=15000)


def test_stop_on_one_line_ends_only_that_run_and_the_turn_goes_on(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(
        base,
        [_start("a", "one", SLOW), _start("b", "two", MID), _wait(), {"content": "Carried on."}],
    )
    sid = _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(2, timeout=30000)
    expect(_line(page, "one").locator(STATE)).to_contain_text(
        "Waiting for the model", timeout=15000
    )
    page.get_by_role("button", name="Stop one").click()

    # [one stopped]: it reads "Stopped by you"; the other runs on; the composer still works.
    expect(_line(page, "one").locator(STATE)).to_have_text("Stopped by you", timeout=15000)
    expect(page.locator(STATUS)).to_contain_text("one: Stopped by you")
    expect(page.get_by_role("button", name="Stop one")).to_have_count(0)
    expect(_line(page, "two").locator(STATE)).not_to_contain_text("Stopped")
    expect(page.locator(COMPOSER_STOP)).to_be_visible()
    # Focus went to the next line's Stop.
    focused = page.evaluate(
        "() => document.activeElement && document.activeElement.getAttribute('aria-label')"
    )
    assert focused == "Stop two", focused
    expect(page.locator(DOCK)).to_be_visible()

    # The parent's wait ends when the other run does, and its result reads the operator stop.
    expect(_chats.replies(page)).to_have_text("Carried on.", timeout=45000)
    group = _chats.turn_group(page)
    _chats.open_turn(group)
    tools = _chats.turn_texts(group, "tool")
    assert any("your operator stopped it" in t for t in tools), tools
    states = {r["name"]: r["state"] for r in _runs(base, sid)}
    assert states == {"one": "stopped_by_operator", "two": "done"}, states
    expect(page.locator(DOCK)).to_be_hidden()
    _no_errors(page)


def test_stop_all_ends_every_run_and_the_turn_carries_on(app_clean: str, page: Page) -> None:
    base = app_clean
    agent = _world(
        base,
        [_start("a", "one", SLOW), _start("b", "two", SLOW), _wait(), {"content": "Carried on."}],
    )
    sid = _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(2, timeout=30000)
    expect(page.locator(STOP_ALL)).to_be_visible()
    page.get_by_role("button", name="Stop all sub-agents").click()

    expect(page.locator(STATUS)).to_have_text(
        "one: Stopped by you. two: Stopped by you", timeout=15000
    )
    expect(page.locator(DOCK)).to_be_hidden()
    # Focus is on the composer's input; the turn is not ended by it.
    assert (
        page.evaluate("() => document.activeElement && document.activeElement.dataset.testid")
        == "chat-input"
    )
    expect(_chats.replies(page)).to_have_text("Carried on.", timeout=30000)
    assert [r["state"] for r in _runs(base, sid)] == ["stopped_by_operator"] * 2
    _no_errors(page)


def test_a_second_window_and_a_reload_mid_run_show_the_same_dock(
    app_clean: str, page: Page, browser: Browser
) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "one", SLOW), _wait(), {"content": "unreached"}])
    sid = _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)

    # A second window joins the chat mid-run.
    other = credentialed_context(browser, base).new_page()
    _nav.goto(other, base, f"chats/{_nav.seg(sid)}")
    other.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=15000)
    expect(other.locator(DOCK)).to_be_visible(timeout=15000)
    expect(_line(other, "one").locator(STATE)).to_contain_text(
        "Waiting for the model", timeout=15000
    )

    # A reload mid-run shows it again.
    page.reload()
    page.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=15000)
    expect(page.locator(DOCK)).to_be_visible(timeout=15000)
    expect(page.locator(LINE)).to_have_count(1)

    # A Stop in one window reaches the other.
    page.get_by_role("button", name="Stop all sub-agents").click()
    expect(other.locator(STATUS)).to_have_text("one: Stopped by you", timeout=15000)
    expect(other.locator(DOCK)).to_be_hidden()
    _cleanup(page)


def test_frames_for_other_chats_are_ignored_bursts_coalesce_and_a_404_is_quiet(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "one", SLOW), _wait(), {"content": "unreached"}])
    sid = _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    reads: list[str] = []
    page.on("request", lambda r: reads.append(r.url) if "/subagents?current=1" in r.url else None)

    # A frame naming another chat reads nothing.
    _chats.emit_frame(page, {"type": "subagents_changed", "session_id": "not-this-chat"})
    page.wait_for_timeout(500)
    assert reads == [], reads

    # A burst of frames for this chat reads at most twice (one in flight, one trailing).
    page.evaluate(
        """(sid) => {
          const area = window.App.areas.find(a => a.id === 'chat');
          for (let i = 0; i < 8; i++) area._ws().onmessage({data: JSON.stringify({type: 'subagents_changed', session_id: sid})});
        }""",
        sid,
    )
    page.wait_for_timeout(1500)
    assert 1 <= len(reads) <= 2, reads

    # A 404 (the chat is gone) is quiet: no error shown, the dock goes.
    page.route(
        "**/subagents?current=1",
        lambda route: route.fulfill(
            status=404, content_type="application/json", body='{"detail": "Chat not found."}'
        ),
    )
    _chats.emit_frame(page, {"type": "subagents_changed", "session_id": sid})
    expect(page.locator(DOCK)).to_be_hidden(timeout=10000)
    _no_errors(page)
    page.unroute("**/subagents?current=1")
    _cleanup(page)


def test_switching_chats_clears_the_dock_at_once(app_clean: str, page: Page) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "one", SLOW), _wait(), {"content": "unreached"}])
    _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    # A new chat: the dock is gone and stays gone.
    _chats.start_chat(page, agent)
    expect(page.locator(DOCK)).to_be_hidden()
    expect(page.locator(LINE)).to_have_count(0)


def test_keyboard_reaches_each_control_in_order_and_the_smallest_window_does_not_scroll_sideways(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(
        base,
        [_start("a", "one", SLOW), _start("b", "two", SLOW), _wait(), {"content": "unreached"}],
    )
    _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(2, timeout=30000)
    # Tab order: Stop all, then each line's name and Stop.
    page.locator(STOP_ALL).focus()
    order = []
    for _ in range(4):
        page.keyboard.press("Tab")
        order.append(
            page.evaluate(
                "() => { const a = document.activeElement; return a.getAttribute('aria-label') || a.textContent.trim(); }"
            )
        )
    assert order == ["one", "Stop one", "two", "Stop two"], order

    # The smallest window: the dock wraps and nothing scrolls sideways.
    page.set_viewport_size({"width": 320, "height": 480})
    page.wait_for_timeout(300)
    out = page.evaluate(
        """() => {
          const dock = document.querySelector('[data-testid=subagent-dock]');
          const list = document.querySelector('[data-testid=subagent-dock-list]');
          const doc = document.documentElement;
          const r = dock.getBoundingClientRect();
          return {dockSideways: dock.scrollWidth > dock.clientWidth, listSideways: list.scrollWidth > list.clientWidth,
                  pageSideways: doc.scrollWidth > doc.clientWidth, inside: r.left >= 0 && r.right <= window.innerWidth};
        }"""
    )
    assert out == {
        "dockSideways": False,
        "listSideways": False,
        "pageSideways": False,
        "inside": True,
    }, out
    _cleanup(page)
