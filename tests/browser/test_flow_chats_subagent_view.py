# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""The read-only sub-agent view that takes over the chat pane (M41 F2 L3, flight DD8, DD14).

Mock providers only: a parent agent whose script starts sub-agents on mock providers and waits
for them (the sub-agent providers script a tool call, a narration, a report, a cut-off or a slow
reply). Covers, as state transitions:

* [chat] -> [view of a done run] -> [chat]: the takeover hides the log, banner, dock and
  composer by one class on the chrome, focus lands on the h2, the task bubble, the work, the
  report with its duration and tokens, no Continue; Back restores the chat, the dock and focus;
* [view of a run that ran out of room]: the ending words and reason, its last words kept as
  narration (no report), a cut-off notice with no Continue;
* [view of a live run]: it follows the run to its report without a reload, keeps the group
  open, leaves the parent's own turn work alone, and the parent's reply landing meanwhile
  neither closes the view nor marks the chat unread;
* Stop from the view: "Stopped by you", Stop gone and focus on the heading, no report promoted
  from the half-finished run's last narration;
* an error run (reason), a 404 on open and on a later read;
* Back restoring a scrolled-up transcript and a pinned one, closing on a chat switch, on leaving
  Chats and on another window's /reset;
* the one h1, the page's single role=log, both themes' contrast, the smallest window, keyboard.

Falls in the ``chats`` lane via the ``test_flow_chats_*`` glob.
"""

from __future__ import annotations

import json
import re

import httpx
import pytest
from browser import _chats, _nav
from browser._credential_registry import auth_headers_for
from browser.seeders import seed_mock_agent, seed_mock_provider
from playwright.sync_api import Locator, Page, expect

pytestmark = pytest.mark.browser

DONE, CUT, SLOW, LIVE, STOPME = "done-sub", "cut-sub", "slow-sub", "live-sub", "stop-sub"
VIEW = '[data-testid="subagent-view"]'
DOCK = '[data-testid="subagent-dock"]'
LINE = '[data-testid="subagent-dock-line"]'
DOCK_STATE = '[data-testid="subagent-dock-state"]'
STATE = '[data-testid="subagent-view-state"]'
HEADING = '[data-testid="subagent-view-heading"]'
VIEW_STOP = '[data-testid="subagent-view-stop"]'
BACK = '[data-testid="subagent-view-back"]'
USER = '[data-testid="message"].ui-message--user'
ASSISTANT = '[data-testid="message"].ui-message--assistant'
ATTRIBUTION = ".ui-message-attribution"
CONTINUE = '[data-testid="chat-cut-off-continue"], [data-testid="chat-step-limit-continue"]'
INPUT = '[data-testid="chat-input"]'
COMPOSER_STOP = '[data-testid="chat-stop-btn"]'
CLOCK = {"id": "c1", "name": "current_time", "arguments": {}}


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


def _world(base: str, script: list[dict]) -> str:
    """The sub-agent providers and a parent agent (with the switch on) running *script*."""
    seed_mock_provider(
        base,
        name=DONE,
        config={
            "delay_ms": 300,
            "input_tokens": 120,
            "responses": [
                {"content": "Checking the clock.", "tool_calls": [CLOCK]},
                {"content": "The clock says noon."},
            ],
        },
    )
    seed_mock_provider(
        base,
        name=CUT,
        config={
            "response": {
                "content": "A partial answer.",
                "stop_reason": "max_tokens",
                "output_tokens": 50,
            }
        },
    )
    seed_mock_provider(base, name=SLOW, config={"stream_chunks": ["slow "] * 40, "delay_ms": 700})
    seed_mock_provider(
        base,
        name=LIVE,
        config={
            "delay_ms": 2500,
            "input_tokens": 80,
            "responses": [
                {"content": "First narration.", "tool_calls": [CLOCK]},
                {"content": "Final live report."},
            ],
        },
    )
    seed_mock_provider(
        base,
        name=STOPME,
        config={
            "delay_ms": 4000,
            "responses": [
                {"content": "Half-way narration.", "tool_calls": [CLOCK]},
                {"content": "Never reached."},
            ],
        },
    )
    provider_id = seed_mock_provider(base, name="parent-llm", config={"responses": script})
    agent = seed_mock_agent(base, provider_id, name="view-parent")
    resp = httpx.put(
        f"{base}/api/agents/{agent}/subagents",
        json={"enabled": True},
        headers=auth_headers_for(base),
        timeout=5,
    )
    assert resp.status_code == 200, resp.text
    return agent


def _begin(page: Page, base: str, agent: str, width: int = 1440, height: int = 900) -> str:
    page.set_viewport_size({"width": width, "height": height})
    _nav.goto(page, base, "chats")
    _chats.start_chat(page, agent)
    return _chats.send_first(page, "do things in parallel")


def _runs(base: str, sid: str) -> list[dict]:
    resp = httpx.get(
        f"{base}/api/chat/sessions/{sid}/subagents", headers=auth_headers_for(base), timeout=5
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["subagents"]


def _run(base: str, sid: str, name: str) -> dict:
    return next(r for r in _runs(base, sid) if r["name"] == name)


def _line(page: Page, name: str) -> Locator:
    return page.locator(LINE).filter(has=page.get_by_role("button", name=name, exact=True))


def _open(page: Page, name: str) -> Locator:
    _line(page, name).get_by_role("button", name=name, exact=True).click()
    view = page.locator(VIEW)
    expect(view).to_be_visible(timeout=10000)
    expect(view.locator(HEADING)).to_have_text(name)
    return view


def _back(page: Page) -> None:
    page.get_by_role("button", name="Back to chat").click()
    expect(page.locator(VIEW)).to_be_hidden()


def _cleanup(page: Page) -> None:
    """End a long turn at the end of a test (the composer's Stop ends its sub-agents)."""
    if page.locator(VIEW).is_visible():
        _back(page)
    if page.locator(COMPOSER_STOP).is_visible():
        page.locator(COMPOSER_STOP).click()
        expect(page.locator(COMPOSER_STOP)).to_be_hidden(timeout=15000)


def _active_testid(page: Page) -> str | None:
    return page.evaluate("() => document.activeElement && document.activeElement.dataset.testid")


def _parent_turn(page: Page) -> dict:
    """What the parent chat's own turn work group (the one outside the view) shows."""
    return page.evaluate(
        """() => {
          const groups = Array.from(document.querySelectorAll('[data-testid="turn-work"]'))
            .filter((g) => !g.closest('[data-testid="subagent-view"]') && !g.closest('#gleepglorp-drawer'));
          return groups.map((g) => ({
            state: g.getAttribute('data-state'),
            items: Array.from(g.querySelectorAll('[data-kind]')).map((i) => i.getAttribute('data-kind') + ':' + i.textContent.trim().slice(0, 60)),
          }));
        }"""
    )


def _wait_parent_waiting(page: Page) -> None:
    """The parent's group holds its wait_for_subagents call (so its items are stable)."""
    page.wait_for_function(
        """() => Array.from(document.querySelectorAll('[data-testid="turn-work"]'))
          .filter((g) => !g.closest('[data-testid="subagent-view"]'))
          .some((g) => g.textContent.includes('wait_for_subagents'))""",
        timeout=30000,
    )


def _no_errors(page: Page) -> None:
    expect(page.locator('[data-testid="chat-error"], [role="alert"]:visible')).to_have_count(0)


# ── content and takeover ──────────────────────────────────────────────────


def test_a_done_run_opens_read_only_and_back_restores_the_chat_and_focus(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(
        base,
        [_start("a", "one", DONE), _start("c", "two", SLOW), _wait(), {"content": "unreached"}],
    )
    sid = _begin(page, base, agent)
    expect(_line(page, "one").locator(DOCK_STATE)).to_contain_text("Done", timeout=30000)
    _wait_parent_waiting(page)
    parent_before = _parent_turn(page)
    assert len(parent_before) == 1, parent_before

    # [chat] -> [view]: the dock's name opens it.
    view = _open(page, "one")
    chrome = page.locator(".area-chat .chat-chrome")
    expect(chrome).to_have_class(re.compile(r"chat-chrome--subagent"))
    # The log, banner, dock and composer are not displayed; the header and view are.
    for hidden in (".messages", ".chat-health-banner", DOCK, ".ui-composer", INPUT):
        expect(page.locator(hidden).first).to_be_hidden()
    expect(page.locator('[data-testid="chat-header"]')).to_be_visible()
    # The view's root is a chrome child, between the dock and the composer, with neither class.
    shape = page.evaluate(
        """() => {
          const v = document.querySelector('[data-testid="subagent-view"]');
          const kids = Array.from(v.parentElement.children);
          return {parentIsChrome: v.parentElement.classList.contains('chat-chrome'), cls: v.className,
                  prev: kids[kids.indexOf(v) - 1].getAttribute('data-testid'),
                  next: kids[kids.indexOf(v) + 1].className, hash: location.hash};
        }"""
    )
    assert shape["parentIsChrome"] and shape["prev"] == "subagent-dock", shape
    assert "ui-composer" in shape["next"], shape
    assert "chat-chrome" not in shape["cls"].split() and "messages" not in shape["cls"].split(), (
        shape
    )
    # The URL did not change.
    assert _nav.routes_equal(_nav.route_from_hash(shape["hash"]), f"chats/{_nav.seg(sid)}"), shape

    # Focus is on the heading, an h2; the page still has one visible h1.
    assert _active_testid(page) == "subagent-view-heading"
    assert page.evaluate("() => document.activeElement.tagName") == "H2"
    expect(page.locator("h1:visible")).to_have_count(1)
    expect(page.locator("main header, [role='banner']")).to_have_count(
        1
    )  # the app's, not the view's

    # Header: the sub-title, model and the state line (the dock's words).
    expect(view.locator('[data-testid="subagent-view-subtitle"]')).to_have_text(
        "Sub-agent of view-parent"
    )
    expect(view.locator('[data-testid="subagent-view-model"]')).to_have_text(
        f"mock-default · {DONE}"
    )
    expect(view.locator(STATE)).to_have_text(re.compile(r"^Done · 1 tool call · \d+:\d{2}$"))
    expect(view.locator(VIEW_STOP)).to_have_count(0)

    # The task as an operator-style bubble, then the work, then the report.
    expect(view.locator(USER)).to_have_text("Do the one task.")
    expect(view.locator(ATTRIBUTION).first).to_contain_text("Task from view-parent")
    assert view.locator(ATTRIBUTION).first.evaluate(
        "e => e.classList.contains('ui-message-attribution--you')"
    )
    group = view.locator('[data-testid="turn-work"]')
    expect(group).to_have_count(1)
    _chats.open_turn(group)
    tools = _chats.turn_texts(group, "tool")
    assert any(t.startswith("> current_time(") for t in tools), tools
    assert "Checking the clock." in _chats.turn_texts(group, "narration")
    expect(view.locator(ASSISTANT)).to_have_text("The clock says noon.")
    row = _run(base, sid, "one")
    report_attr = view.locator(ATTRIBUTION).nth(1)
    expect(report_attr).to_contain_text("Report to view-parent")
    text = report_attr.inner_text()
    assert re.search(r"Report to view-parent · .+ · \d+:\d{2} · \d+ in · \d+ out", text), text
    assert f"{row['input_tokens']} in · {row['output_tokens']} out" in text, (text, row)
    expect(view.locator(CONTINUE)).to_have_count(0)
    # The composer's place says it cannot be messaged.
    expect(view.locator('[data-testid="subagent-view-footer"]')).to_have_text(
        "A sub-agent takes its task from view-parent and cannot be messaged."
    )
    # The view adds no role=log and no second live region: the page's one log is the chat's.
    expect(page.locator("[role='log']")).to_have_count(1)
    expect(view.locator("[role='log'], [aria-live]")).to_have_count(0)
    # Every control in the view is named.
    for btn in view.get_by_role("button").all():
        assert btn.inner_text().strip() or btn.get_attribute("aria-label"), btn.evaluate(
            "e => e.outerHTML"
        )
    # The page-wide helpers still mean the parent chat.
    assert _chats.replies(page).count() == 0
    assert _chats.turn_groups(page).count() == 1

    # [view] -> [chat]: Back restores everything; focus returns to the dock's name for "one".
    _back(page)
    expect(chrome).not_to_have_class(re.compile(r"chat-chrome--subagent"))
    expect(page.locator(".messages")).to_be_visible()
    expect(page.locator(DOCK)).to_be_visible()
    expect(page.locator(INPUT)).to_be_visible()
    assert (
        page.evaluate(
            "() => document.activeElement.dataset.testid + ':' + document.activeElement.textContent"
        )
        == "subagent-dock-name:one"
    )
    assert view.locator("*").count() == 0  # torn down, empty and hidden
    assert _parent_turn(page) == parent_before  # the parent's own work is untouched
    _no_errors(page)
    _cleanup(page)


def test_a_run_that_ran_out_of_room_shows_its_ending_and_reason_with_no_continue_or_report(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(
        base, [_start("a", "cut", CUT), _start("c", "two", SLOW), _wait(), {"content": "unreached"}]
    )
    sid = _begin(page, base, agent)
    expect(_line(page, "cut").locator(DOCK_STATE)).to_have_text("Ran out of room", timeout=30000)
    view = _open(page, "cut")
    expect(view.locator(STATE)).to_have_text("Ran out of room")
    expect(view.locator('[data-testid="subagent-view-reason"]')).to_have_text(
        "A reply was cut off before it finished."
    )
    # The cut-off notice shows; its Continue never does, and nothing is promoted to a report.
    expect(view.locator('[data-testid="chat-cut-off"]')).to_have_count(1)
    expect(view.locator(CONTINUE)).to_have_count(0)
    expect(view.locator(ASSISTANT)).to_have_count(0)
    group = view.locator('[data-testid="turn-work"]')
    _chats.open_turn(group)
    assert "A partial answer." in _chats.turn_texts(group, "narration")
    assert _run(base, sid, "cut")["state"] == "out_of_room"
    # Nothing was posted into the parent chat.
    _back(page)
    assert _chats.messages(page, "user").count() == 1
    _no_errors(page)
    _cleanup(page)


def test_an_error_run_shows_its_reason_and_a_404_says_it_is_no_longer_available(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "two", SLOW), _wait(), {"content": "unreached"}])
    sid = _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    real = httpx.get(
        f"{base}/api/chat/sessions/{sid}/subagents/{_run(base, sid, 'two')['id']}",
        headers=auth_headers_for(base),
        timeout=5,
    ).json()

    # An error run (a fixture of the route's answer): the ending words and its reason.
    failed = {
        **real,
        "state": "error",
        "reason": "The provider refused the request.",
        "ended_at": real["started_at"],
        "events": [],
        "last_seq": 0,
    }

    def serve_error(route):
        route.fulfill(status=200, content_type="application/json", body=json.dumps(failed))

    page.route("**/subagents/sub_*", serve_error)
    view = _open(page, "two")
    expect(view.locator(STATE)).to_have_text("Ended with an error")
    expect(view.locator('[data-testid="subagent-view-reason"]')).to_have_text(
        "The provider refused the request."
    )
    expect(view.locator(USER)).to_have_text("Do the two task.")
    expect(view.locator(ASSISTANT)).to_have_count(0)
    expect(view.locator(VIEW_STOP)).to_have_count(0)
    _back(page)
    page.unroute("**/subagents/sub_*")

    # A 404 on open: the words, with Back; the chat is still behind it.
    def serve_404(route):
        route.fulfill(
            status=404, content_type="application/json", body='{"detail": "Sub-agent not found."}'
        )

    page.route("**/subagents/sub_*", serve_404)
    view = _open(page, "two")
    expect(view.locator('[data-testid="subagent-view-unavailable"]')).to_have_text(
        "This sub-agent is no longer available."
    )
    expect(view.locator(VIEW_STOP)).to_have_count(0)
    assert _active_testid(page) == "subagent-view-heading"
    _back(page)
    page.unroute("**/subagents/sub_*")

    # A 404 on a later live read keeps the content and adds the line; live reads stop.
    view = _open(page, "two")
    expect(view.locator(USER)).to_have_text("Do the two task.")
    expect(view.locator(VIEW_STOP)).to_have_count(1)
    reads: list[str] = []
    page.on("request", lambda r: reads.append(r.url) if "/subagents/sub_" in r.url else None)
    page.route("**/subagents/sub_*", serve_404)
    _chats.emit_frame(page, {"type": "subagents_changed", "session_id": sid})
    expect(view.locator('[data-testid="subagent-view-unavailable"]')).to_have_text(
        "This sub-agent is no longer available."
    )
    expect(view.locator(USER)).to_have_text("Do the two task.")
    n = len(reads)
    _chats.emit_frame(page, {"type": "subagents_changed", "session_id": sid})
    page.wait_for_timeout(400)
    assert len(reads) == n, reads  # no further live reads
    page.unroute("**/subagents/sub_*")
    _back(page)
    _cleanup(page)


# ── live ──────────────────────────────────────────────────────────────────


def test_the_view_follows_a_live_run_to_its_report_and_the_parents_reply_changes_nothing(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "live", LIVE), _wait(), {"content": "Parent done."}])
    sid = _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    _wait_parent_waiting(page)
    parent_before = _parent_turn(page)

    # [running, nothing said yet]: the task bubble and the state line only, with Stop.
    view = _open(page, "live")
    expect(view.locator(STATE)).to_contain_text("Waiting for the model")
    expect(view.locator(USER)).to_have_text("Do the live task.")
    expect(view.locator('[data-testid="turn-work"]')).to_have_count(0)
    stop = view.get_by_role("button", name="Stop live")
    expect(stop).to_be_visible()
    # The elapsed time ticks without a request.
    first = view.locator(STATE).inner_text()
    page.wait_for_function(
        "([sel, t]) => document.querySelector(sel).textContent.trim() !== t",
        arg=[f"{VIEW} {STATE}", first.strip()],
        timeout=5000,
    )

    # [first step lands]: the work group appears by itself; open it and keep it open.
    group = view.locator('[data-testid="turn-work"]')
    expect(group).to_have_count(1, timeout=20000)
    _chats.open_turn(group)
    expect(group.locator('[data-kind="narration"]').first).to_contain_text("First narration.")
    assert _parent_turn(page) == parent_before  # the parent's live turn work is unchanged

    # [done]: the report and the ending arrive without a reload; Stop goes; the group stays open.
    expect(view.locator(STATE)).to_have_text(re.compile(r"^Done · "), timeout=30000)
    expect(view.locator(VIEW_STOP)).to_have_count(0)
    expect(view.locator(ASSISTANT)).to_have_text("Final live report.")
    assert _chats.turn_is_open(view.locator('[data-testid="turn-work"]'))
    expect(view.locator(CONTINUE)).to_have_count(0)

    # The parent's reply lands while the view is open: the view stays and the chat is read.
    page.wait_for_function(
        "() => document.body.textContent.includes('Parent done.')", timeout=30000
    )
    expect(view).to_be_visible()
    expect(page.locator(".area-chat .chat-chrome")).to_have_class(
        re.compile(r"chat-chrome--subagent")
    )
    rows = httpx.get(f"{base}/api/chat/sessions", headers=auth_headers_for(base), timeout=5).json()
    assert next(r for r in rows if r["id"] == sid)["unread"] is False
    _back(page)
    expect(_chats.replies(page)).to_have_text("Parent done.")
    _no_errors(page)


def test_stop_from_the_view_ends_the_run_and_promotes_no_report(app_clean: str, page: Page) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "stopme", STOPME), _wait(), {"content": "Carried on."}])
    sid = _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    view = _open(page, "stopme")
    group = view.locator('[data-testid="turn-work"]')
    expect(group).to_have_count(1, timeout=20000)
    _chats.open_turn(group)
    expect(group.locator('[data-kind="narration"]').first).to_contain_text("Half-way narration.")

    # Stop: the state line reads the ending, Stop leaves and focus goes to the heading.
    view.get_by_role("button", name="Stop stopme").click()
    expect(view.locator(STATE)).to_have_text("Stopped by you", timeout=15000)
    expect(view.locator(VIEW_STOP)).to_have_count(0)
    assert _active_testid(page) == "subagent-view-heading"
    # The last narration stays narration: no report bubble from a stopped run.
    expect(view.locator(ASSISTANT)).to_have_count(0)
    assert "Half-way narration." in _chats.turn_texts(
        view.locator('[data-testid="turn-work"]'), "narration"
    )
    assert _run(base, sid, "stopme")["state"] == "stopped_by_operator"
    # The turn goes on.
    _back(page)
    expect(_chats.replies(page)).to_have_text("Carried on.", timeout=30000)
    _no_errors(page)


# ── Back, close events ────────────────────────────────────────────────────


def test_back_restores_a_scrolled_up_transcript_and_a_pinned_one(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "two", SLOW), _wait(), {"content": "unreached"}])
    _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    # Give the transcript something to scroll (a filler block in the log).
    page.evaluate(
        """() => {
          const log = document.querySelector('.area-chat .messages');
          const pad = document.createElement('div');
          pad.style.cssText = 'flex:none;height:3000px';
          log.appendChild(pad);
          log.scrollTop = 400;
        }"""
    )
    page.wait_for_timeout(200)
    _open(page, "two")
    _back(page)
    top = page.evaluate("() => document.querySelector('.area-chat .messages').scrollTop")
    assert abs(top - 400) <= 2, top

    # A pinned transcript stays pinned.
    page.evaluate(
        "() => { const l = document.querySelector('.area-chat .messages'); l.scrollTop = l.scrollHeight; }"
    )
    page.wait_for_timeout(200)
    _open(page, "two")
    _back(page)
    page.wait_for_timeout(300)
    gap = page.evaluate(
        "() => { const l = document.querySelector('.area-chat .messages'); return l.scrollHeight - l.scrollTop - l.clientHeight; }"
    )
    assert gap <= 80, gap
    _cleanup(page)


def test_back_falls_to_the_composer_when_the_dock_line_has_gone(app_clean: str, page: Page) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "live", LIVE), _wait(), {"content": "Parent done."}])
    _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    view = _open(page, "live")
    # The run ends while the view is open and the dock goes with it.
    expect(view.locator(STATE)).to_have_text(re.compile(r"^Done · "), timeout=30000)
    expect(page.locator(DOCK)).to_be_hidden(timeout=10000)
    page.wait_for_function(
        "() => document.body.textContent.includes('Parent done.')", timeout=30000
    )
    _back(page)
    assert _active_testid(page) == "chat-input"
    _no_errors(page)


def test_the_view_closes_on_a_chat_switch_on_leaving_chats_and_on_another_windows_reset(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "two", SLOW), _wait(), {"content": "unreached"}])
    sid = _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    chrome = page.locator(".area-chat .chat-chrome")

    # Leaving Chats closes it (no Back step); returning shows the chat.
    _open(page, "two")
    _nav.open_destination(page, "library")
    _nav.open_destination(page, "chats")
    expect(page.locator(VIEW)).to_be_hidden()
    expect(chrome).not_to_have_class(re.compile(r"chat-chrome--subagent"))
    expect(page.locator(".messages")).to_be_visible()

    # A reconnect-style same-id re-join does not close it.
    view = _open(page, "two")
    _chats.emit_frame(page, {"type": "subagents_changed", "session_id": sid})
    page.wait_for_timeout(300)
    expect(view).to_be_visible()

    # Another window's /reset closes it (the "Context cleared." frame); the runs are gone.
    resp = httpx.post(
        f"{base}/api/chat/reset",
        json={"session_id": sid},
        headers=auth_headers_for(base),
        timeout=10,
    )
    assert resp.status_code == 200, resp.text
    expect(page.locator(VIEW)).to_be_hidden(timeout=10000)
    expect(chrome).not_to_have_class(re.compile(r"chat-chrome--subagent"))
    expect(page.locator(DOCK)).to_be_hidden(timeout=10000)  # the dock re-read an empty list
    assert _runs(base, sid) == []
    _no_errors(page)


def test_switching_to_a_new_chat_closes_the_view(app_clean: str, page: Page) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "two", SLOW), _wait(), {"content": "unreached"}])
    _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    _open(page, "two")
    _chats.start_chat(page, agent)
    expect(page.locator(VIEW)).to_be_hidden()
    expect(page.locator(".area-chat .chat-chrome")).not_to_have_class(
        re.compile(r"chat-chrome--subagent")
    )
    expect(page.locator(VIEW).locator("*")).to_have_count(0)
    expect(page.locator(INPUT)).to_be_visible()


def test_a_reload_with_the_view_open_shows_the_chat(app_clean: str, page: Page) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "two", SLOW), _wait(), {"content": "unreached"}])
    sid = _begin(page, base, agent)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    _open(page, "two")
    page.reload()
    page.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=15000)
    expect(page.locator(VIEW)).to_be_hidden()
    expect(page.locator(".messages")).to_be_visible()
    expect(page.locator(LINE)).to_have_count(1, timeout=15000)  # the run can be reopened
    _open(page, "two")
    _cleanup(page)


# ── look ──────────────────────────────────────────────────────────────────


def _rgb(css: str) -> tuple[float, float, float]:
    m = re.search(r"rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?", css)
    assert m, css
    return float(m.group(1)), float(m.group(2)), float(m.group(3))


def _lum(rgb: tuple[float, float, float]) -> float:
    def ch(v: float) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (ch(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_the_views_text_has_contrast_in_both_themes(app_clean: str, page: Page, theme: str) -> None:
    base = app_clean
    agent = _world(
        base, [_start("a", "cut", CUT), _start("c", "two", SLOW), _wait(), {"content": "unreached"}]
    )
    _begin(page, base, agent)
    expect(_line(page, "cut").locator(DOCK_STATE)).to_have_text("Ran out of room", timeout=30000)
    page.evaluate(f"() => document.documentElement.setAttribute('data-theme', '{theme}')")
    _open(page, "cut")
    items = page.evaluate(
        """() => {
          const view = document.querySelector('[data-testid="subagent-view"]');
          const bgOf = (n) => { for (let e = n; e; e = e.parentElement) { const c = getComputedStyle(e).backgroundColor;
            if (c && !/rgba\\(.*,\\s*0\\)$/.test(c) && c !== 'transparent') return c; } return 'rgb(255,255,255)'; };
          const sels = ['[data-testid="subagent-view-heading"]', '[data-testid="subagent-view-subtitle"]',
            '[data-testid="subagent-view-model"]', '[data-testid="subagent-view-state"]',
            '[data-testid="subagent-view-reason"]', '[data-testid="subagent-view-footer"]',
            '[data-testid="subagent-view-back"]'];
          return sels.map((s) => { const n = view.querySelector(s); return {sel: s, color: getComputedStyle(n).color, bg: bgOf(n)}; });
        }"""
    )
    for item in items:
        ratio = _contrast(_rgb(item["color"]), _rgb(item["bg"]))
        assert ratio >= 4.5, (theme, item, ratio)
    _cleanup(page)


def test_at_the_smallest_window_nothing_scrolls_sideways_and_the_keyboard_reaches_each_control(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "live", LIVE), _wait(), {"content": "Parent done."}])
    _begin(page, base, agent, width=320, height=480)
    expect(page.locator(LINE)).to_have_count(1, timeout=30000)
    view = _open(page, "live")
    out = page.evaluate(
        """() => {
          const v = document.querySelector('[data-testid="subagent-view"]');
          const log = v.querySelector('[data-testid="subagent-view-log"]');
          const doc = document.documentElement;
          const r = v.getBoundingClientRect();
          return {viewSideways: v.scrollWidth > v.clientWidth, logSideways: log.scrollWidth > log.clientWidth,
                  pageSideways: doc.scrollWidth > doc.clientWidth, inside: r.left >= 0 && r.right <= window.innerWidth};
        }"""
    )
    assert out == {
        "viewSideways": False,
        "logSideways": False,
        "pageSideways": False,
        "inside": True,
    }, out
    # Keyboard: from the heading, Tab reaches Back, then Stop is reachable in order.
    page.locator(HEADING).focus()
    order = []
    for _ in range(3):
        page.keyboard.press("Tab")
        order.append(
            page.evaluate(
                "() => { const a = document.activeElement; return a.getAttribute('aria-label') || a.textContent.trim(); }"
            )
        )
    assert "Stop live" in order, order
    # Escape is not bound: the view stays.
    page.keyboard.press("Escape")
    expect(view).to_be_visible()
    # Back is a real button reachable by the keyboard: shift-Tab from the heading.
    page.locator(HEADING).focus()
    page.keyboard.press("Shift+Tab")
    assert _active_testid(page) == "subagent-view-back"
    page.keyboard.press("Enter")
    expect(page.locator(VIEW)).to_be_hidden()
    _cleanup(page)
