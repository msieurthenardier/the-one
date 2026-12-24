# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""The sub-agent's name on its start_subagent result line, and the work header's counts
(M41 F2 L4, flight DD6, DD8).

Mock providers only. Covers, as state transitions:

* [turn with two starts] -> [work open]: each ``Started s{seq} "{name}"`` result line shows the
  name as a button (the call line shows none), the text is unchanged, a click opens the run
  matched by its handle although two starts share one tool-call id; Back returns focus to that
  button; a second turn (the script restarts, the ids repeat) opens its own runs, and the first
  turn's buttons still open the first turn's runs;
* [refused start]: no button, no sub-agent words in the header, and a chat with no start makes
  no full list read;
* [working] -> [ended]: the header counts "N sub-agents · N running", then after the turn
  "N ended with an error · N stopped", live from the dock's reads and after a reload from one
  full list read;
* [map lacks the run]: one more list read on the click, then "This sub-agent is no longer
  available." and Back to the button.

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

DONE, SLOW, STOPME = "done-sub", "slow-sub", "stop-sub"
VIEW = '[data-testid="subagent-view"]'
HEADING = '[data-testid="subagent-view-heading"]'
UNAVAILABLE = '[data-testid="subagent-view-unavailable"]'
OPEN = '[data-testid="subagent-tool-open"]'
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
    seed_mock_provider(
        base,
        name=DONE,
        config={
            "delay_ms": 300,
            "responses": [
                {"content": "Checking the clock.", "tool_calls": [CLOCK]},
                {"content": "The clock says noon."},
            ],
        },
    )
    seed_mock_provider(base, name=SLOW, config={"stream_chunks": ["slow "] * 40, "delay_ms": 700})
    seed_mock_provider(
        base,
        name=STOPME,
        config={
            "delay_ms": 4000,
            "responses": [
                {"content": "Half-way narration.", "tool_calls": [CLOCK]},
                {"content": "Done at last."},
            ],
        },
    )
    provider_id = seed_mock_provider(base, name="parent-llm", config={"responses": script})
    agent = seed_mock_agent(base, provider_id, name="tool-parent")
    resp = httpx.put(
        f"{base}/api/agents/{agent}/subagents",
        json={"enabled": True},
        headers=auth_headers_for(base),
        timeout=5,
    )
    assert resp.status_code == 200, resp.text
    return agent


def _begin(page: Page, base: str, agent: str, text: str = "do things") -> str:
    page.set_viewport_size({"width": 1440, "height": 900})
    _nav.goto(page, base, "chats")
    _chats.start_chat(page, agent)
    return _chats.send_first(page, text)


def _runs(base: str, sid: str) -> list[dict]:
    resp = httpx.get(
        f"{base}/api/chat/sessions/{sid}/subagents", headers=auth_headers_for(base), timeout=5
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["subagents"]


def _by_handle(base: str, sid: str, handle: str) -> dict:
    return next(r for r in _runs(base, sid) if r["handle"] == handle)


def _settled(base: str, sid: str, count: int) -> None:
    """Every run of the chat has ended (polled through the API)."""
    import time

    deadline = time.time() + 40
    while time.time() < deadline:
        rows = _runs(base, sid)
        if len(rows) >= count and all(r["state"] not in ("waiting", "running") for r in rows):
            return
        time.sleep(0.3)
    raise AssertionError(
        f"runs did not settle: {[(r['handle'], r['state']) for r in _runs(base, sid)]}"
    )


def _done(page: Page, replies: int = 1) -> None:
    expect(_chats.replies(page)).to_have_count(replies, timeout=60000)


def _open_group(page: Page, nth: int = -1) -> Locator:
    group = _chats.turn_group(page, nth)
    if not _chats.turn_is_open(group):
        _chats.open_turn(group)
    return group


def _button(group: Locator, name: str) -> Locator:
    return group.get_by_role("button", name=f"Open sub-agent {name}", exact=True)


def _open_and_read(page: Page, button: Locator) -> str:
    """Click the button; return the run id the view fetched (from its detail request)."""
    with page.expect_response(
        lambda r: re.search(r"/subagents/[^/?]+$", r.url) is not None and r.request.method == "GET"
    ) as seen:
        button.click()
    expect(page.locator(VIEW)).to_be_visible(timeout=10000)
    return seen.value.url.rsplit("/", 1)[1]


def _back(page: Page) -> None:
    page.get_by_role("button", name="Back to chat").click()
    expect(page.locator(VIEW)).to_be_hidden()


def _focus(page: Page) -> str:
    return page.evaluate(
        "() => document.activeElement.dataset.testid + ':' + (document.activeElement.dataset.handle || '')"
    )


def _no_errors(page: Page) -> None:
    expect(page.locator('[data-testid="chat-error"], [role="alert"]:visible')).to_have_count(0)


def _list_reads(page: Page) -> list[str]:
    """Record the full list reads (no query) of the sub-agent routes."""
    seen: list[str] = []
    page.on(
        "request",
        lambda r: (
            seen.append(r.url) if re.search(r"/subagents$", r.url) and r.method == "GET" else None
        ),
    )
    return seen


# ── the button ────────────────────────────────────────────────────────────


def test_the_name_is_a_button_matched_by_handle_across_repeated_tool_call_ids(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    # Two starts in one turn share the tool-call id "dup"; the script restarts on the next turn,
    # so the second turn repeats both ids again.
    agent = _world(
        base,
        [_start("dup", "one", DONE), _start("dup", "two", DONE), _wait(), {"content": "All done."}],
    )
    sid = _begin(page, base, agent)
    _done(page, 1)
    _settled(base, sid, 2)
    group = _open_group(page)
    one, two = _button(group, "one"), _button(group, "two")
    expect(one).to_have_count(1)
    expect(two).to_have_count(1)
    # Real buttons, visible name inside the accessible name, on the result lines only.
    assert one.evaluate("e => e.tagName") == "BUTTON"
    assert one.inner_text() == "one"
    expect(group.locator(OPEN)).to_have_count(2)
    for line in group.locator('[data-kind="tool"]').all():
        text = " ".join(line.inner_text().split())
        has_button = line.locator(OPEN).count() == 1
        assert has_button == text.startswith("Started s"), text
    # The rest of the line's text is unchanged.
    results = [t for t in _chats.turn_texts(group, "tool") if t.startswith("Started s")]
    assert len(results) == 2
    assert re.fullmatch(
        r'Started s1 "one" on done-sub / mock-default: (running|waiting for a free slot)\.',
        results[0],
    ), results
    assert re.fullmatch(
        r'Started s2 "two" on done-sub / mock-default: (running|waiting for a free slot)\.',
        results[1],
    ), results
    # The header counts the two sub-agents; the calls still count among the tool calls.
    assert re.search(r"Work · 3 tool calls · 2 sub-agents$", _chats.turn_line(group)), (
        _chats.turn_line(group)
    )

    # Each button opens its own run although both calls carry the id "dup"; Back returns here.
    assert _open_and_read(page, two) == _by_handle(base, sid, "s2")["id"]
    expect(page.locator(HEADING)).to_have_text("two")
    _back(page)
    assert _focus(page) == "subagent-tool-open:s2"
    assert _open_and_read(page, one) == _by_handle(base, sid, "s1")["id"]
    expect(page.locator(HEADING)).to_have_text("one")
    _back(page)
    assert _focus(page) == "subagent-tool-open:s1"

    # A second turn repeats the ids and the names; its buttons open its own runs (s3, s4), and
    # the first turn's buttons still open s1 and s2.
    _chats.send_first(page, "again")
    _done(page, 2)
    _settled(base, sid, 4)
    second = _open_group(page, -1)
    assert _open_and_read(page, _button(second, "one")) == _by_handle(base, sid, "s3")["id"]
    _back(page)
    assert _open_and_read(page, _button(second, "two")) == _by_handle(base, sid, "s4")["id"]
    _back(page)
    first = _open_group(page, 0)
    assert _open_and_read(page, _button(first, "one")) == _by_handle(base, sid, "s1")["id"]
    _back(page)
    assert _focus(page) == "subagent-tool-open:s1"
    _no_errors(page)

    # After a reload the same buttons are there, built from the stored text, with ONE full list
    # read for the whole chat.
    reads = _list_reads(page)
    page.reload()
    page.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=15000)
    expect(page.locator(OPEN)).to_have_count(4, timeout=15000)
    page.wait_for_timeout(500)
    assert len(reads) == 1, reads
    first = _open_group(page, 0)
    assert _open_and_read(page, _button(first, "two")) == _by_handle(base, sid, "s2")["id"]
    _back(page)
    assert _focus(page) == "subagent-tool-open:s2"
    assert len(reads) == 1, reads  # the map already held the run


def test_a_refused_start_has_no_button_and_a_chat_with_no_start_reads_no_list(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(base, [_start("r", "nope", "no-such-provider"), {"content": "Refused."}])
    sid = _begin(page, base, agent)
    _done(page, 1)
    group = _open_group(page)
    results = _chats.turn_texts(group, "tool")
    assert len(results) == 2, results
    assert not results[1].startswith("Started s"), results
    expect(group.locator(OPEN)).to_have_count(0)
    line = _chats.turn_line(group)
    assert "sub-agent" not in line and line == "Work · 1 tool call", line
    assert "sub-agent" not in (_chats.turn_name(group) or "")
    # Reload: nothing in the history started a run, so no full list read is made.
    reads = _list_reads(page)
    page.reload()
    page.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=15000)
    expect(_chats.replies(page)).to_have_count(1, timeout=15000)
    page.wait_for_timeout(500)
    assert reads == [], reads
    expect(page.locator(OPEN)).to_have_count(0)
    _no_errors(page)


def test_the_start_result_pattern_reads_awkward_names_and_refuses_other_text(
    app_clean: str, page: Page
) -> None:
    _nav.goto(page, app_clean, "chats")
    page.wait_for_function("() => !!(window.App && App.chat && App.chat.subagents)")
    out = page.evaluate(
        """() => {
          const p = App.chat.subagents.parseStart;
          const pick = (s) => { const r = p(s); return r && [r.handle, r.name, r.before + '|' + r.after]; };
          return [
            pick('Started s12 "say "hi" now" on Local box / big: running.'),
            pick('Started s3 "clipped"'),
            pick('Started s4 "a" on P / m: waiting for a free slot.'),
            pick('The start was refused: no such provider.'),
            pick('> start_subagent(name="x")'),
            pick(null),
          ];
        }"""
    )
    assert out[0] == ["s12", 'say "hi" now', 'Started s12 "|" on Local box / big: running.']
    assert out[1] == ["s3", "clipped", 'Started s3 "|"']
    assert out[2][:2] == ["s4", "a"]
    assert out[3:] == [None, None, None]


# ── the header ────────────────────────────────────────────────────────────


def test_the_header_counts_live_and_after_the_turn_and_after_a_reload(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(
        base,
        [_start("a", "bad", STOPME), _start("b", "slow", SLOW), _wait(), {"content": "Settled."}],
    )
    rewrite = {"on": False}

    def serve(route) -> None:
        resp = route.fetch()
        data = resp.json()
        if rewrite["on"]:
            for row in data.get("subagents", []):
                if row.get("name") == "bad":
                    row["state"] = "error"
        route.fulfill(
            response=resp,
            body=json.dumps(data),
            headers={**resp.headers, "content-length": str(len(json.dumps(data)))},
        )

    page.route(lambda url: re.search(r"/subagents(\?.*)?$", url) is not None, serve)
    sid = _begin(page, base, agent)
    group = _chats.turn_group(page)
    # Working: the count and the running ones, beside (not in) the activity slot.
    expect(group.locator('[data-testid="turn-work-subagents"]')).to_have_text(
        "· 2 sub-agents · 2 running", timeout=30000
    )
    assert _chats.turn_state(group) == "working"
    assert "2 sub-agents, 2 running" in (_chats.turn_name(group) or "")
    # A Stop in the dock updates the header live.
    page.get_by_role("button", name="Stop slow", exact=True).click()
    expect(group.locator('[data-testid="turn-work-subagents"]')).to_have_text(
        "· 2 sub-agents · 1 running", timeout=15000
    )
    # The turn ends; with an error run in the list, the notice reads error first, then stopped.
    _done(page, 1)
    _settled(base, sid, 2)
    rewrite["on"] = True
    reads = _list_reads(page)
    page.reload()
    page.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=15000)
    group = _chats.turn_group(page)
    expect(group.locator('[data-testid="turn-work-subagents"]')).to_have_text(
        "· 2 sub-agents · 1 ended with an error · 1 stopped", timeout=15000
    )
    assert _chats.turn_state(group) == "done"
    assert re.search(
        r"2 sub-agents, 1 ended with an error, 1 stopped$", _chats.turn_name(group) or ""
    ), _chats.turn_name(group)
    assert len(reads) == 1, reads
    # Nothing to report once every run ended well: the notice goes, the count stays.
    rewrite["on"] = False
    page.reload()
    page.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=15000)
    group = _chats.turn_group(page)
    expect(group.locator('[data-testid="turn-work-subagents"]')).to_have_text(
        re.compile(r"^· 2 sub-agents( · 1 stopped)?$"), timeout=15000
    )
    _no_errors(page)
    # The last reload's list read can still be inside ``serve``; closing the context
    # under it raises in the next test's setup.
    page.unroute_all(behavior="ignoreErrors")


def test_a_handle_the_map_lacks_reads_the_list_once_more_then_says_it_is_gone(
    app_clean: str, page: Page
) -> None:
    base = app_clean
    agent = _world(base, [_start("a", "gone-one", DONE), _wait(), {"content": "Fine."}])
    sid = _begin(page, base, agent)
    _done(page, 1)
    _settled(base, sid, 1)
    # Both list reads now answer with no runs (as if they had been deleted).
    page.route(
        lambda url: re.search(r"/subagents(\?current=1)?$", url) is not None,
        lambda route: route.fulfill(
            status=200, content_type="application/json", body='{"subagents": []}'
        ),
    )
    reads = _list_reads(page)
    page.reload()
    page.wait_for_function(_chats._JOINED_ID_JS, arg=sid, timeout=15000)
    expect(page.locator(OPEN)).to_have_count(1, timeout=15000)
    page.wait_for_timeout(500)
    assert len(reads) == 1, reads
    group = _open_group(page)
    button = _button(group, "gone-one")
    button.click()
    view = page.locator(VIEW)
    expect(view).to_be_visible(timeout=10000)
    expect(view.locator(HEADING)).to_have_text("gone-one")
    expect(view.locator(UNAVAILABLE)).to_have_text("This sub-agent is no longer available.")
    assert len(reads) == 2, reads  # one more read, on the click
    _back(page)
    assert _focus(page) == "subagent-tool-open:s1"
    _no_errors(page)
