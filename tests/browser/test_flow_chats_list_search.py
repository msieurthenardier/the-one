"""Search in the Chats list's Search and filter panel (Mission 38 Flight 2, Leg 4).

Title and agent name match at once (case- and accent-insensitive); message text is searched
through ``GET /api/chat/search`` about 150 ms after the last keystroke, with the matching line
under the row. Covered here: titles, agent names, accent folding, message hits and snippets, the
toggle, the 2-character query, tool output, the two notes (route stubbed), stale responses
dropped (a held route), the "Searching message text..." empty state, the empty action and hits
surviving a ``sessions`` push.

Falls in the ``chats-list`` browser lane (``test_flow_chats_list_*``). Tests that need real
message hits carry ``requires_chat_search`` (the index needs SQLite 3.45).
"""

from __future__ import annotations

import json

import pytest
from _chat_search_fixtures import requires_chat_search
from browser import _chats_filter as F  # noqa: N812
from browser.conftest import RestartableApp
from browser.seeders import seed_mock_agent, seed_session
from playwright.sync_api import Page, Route, expect

pytestmark = pytest.mark.browser

SNIPPET = ".ui-list-pane-snippet"


def _stub_search(page: Page, body: dict, status: int = 200) -> list[str]:
    """Answer every search request with *body*; returns the list of queries asked."""
    asked: list[str] = []

    def handle(route: Route) -> None:
        asked.append(route.request.url.split("q=", 1)[-1])
        route.fulfill(status=status, content_type="application/json", body=json.dumps(body))

    page.route("**/api/chat/search*", handle)
    return asked


def test_title_and_agent_match_at_once(page: Page, app_restartable: RestartableApp) -> None:
    app = app_restartable
    other = seed_mock_agent(app.base_url, app.provider_id, name="Scribe")
    F.seed(app, "Quarterly Report")
    F.seed(app, "Holiday plans", agent=other)
    F.seed(app, "Café notes")
    F.open_chats(page, app.base_url)
    asked = _stub_search(page, {"available": True, "indexing": False, "results": []})
    F.expect_title_set(page, {"Quarterly Report", "Holiday plans", "Café notes"})

    F.type_query(page, "QUARTERLY")
    F.expect_titles(page, ["Quarterly Report"])
    # Agent name.
    F.type_query(page, "scri")
    F.expect_titles(page, ["Holiday plans"])
    # Accents fold on both sides: "cafe" finds "Café", "café" finds it too.
    F.type_query(page, "cafe")
    F.expect_titles(page, ["Café notes"])
    F.type_query(page, "café")
    F.expect_titles(page, ["Café notes"])
    # The two-character query never reaches the server.
    F.type_query(page, "ca")
    F.expect_titles(page, ["Café notes"])
    assert all(len(q) >= 3 for q in asked), asked
    # Inner whitespace collapses and the ends trim.
    F.type_query(page, "  quarterly   report ")
    F.expect_titles(page, ["Quarterly Report"])


def test_letters_nfd_does_not_decompose_are_not_transliterated(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    F.seed(app, "Straße map")
    F.open_chats(page, app.base_url)
    _stub_search(page, {"available": True, "indexing": False, "results": []})
    F.type_query(page, "strasse")
    expect(F.clear_action(page)).to_be_visible()
    F.type_query(page, "straße")
    F.expect_titles(page, ["Straße map"])


@requires_chat_search
def test_message_text_hit_with_snippet_and_toggle(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    hit = F.seed(app, "Lunch ideas", user="We discussed the zeppelin schedule at length")
    both = F.seed(app, "Zeppelin trip", user="zeppelin tickets")
    F.seed(app, "Unrelated", user="nothing here")
    F.open_chats(page, app.base_url)
    F.type_query(page, "zeppelin")
    F.expect_title_set(page, {"Lunch ideas", "Zeppelin trip"})
    snippet = F.chat_row_for(page, hit).locator(SNIPPET)
    expect(snippet).to_contain_text("zeppelin")
    # A chat whose title already matched shows no snippet.
    assert F.chat_row_for(page, both).locator(SNIPPET).count() == 0
    # Toggle off: only the title match remains, no snippet.
    F.set_message_text(page, False)
    F.expect_titles(page, ["Zeppelin trip"])
    assert page.locator(SNIPPET).count() == 0
    F.set_message_text(page, True)
    F.expect_title_set(page, {"Lunch ideas", "Zeppelin trip"})
    # The query shown again after the toggle reads the snippet again.
    expect(F.chat_row_for(page, hit).locator(SNIPPET)).to_contain_text("zeppelin")


@requires_chat_search
def test_tool_output_is_not_searched(page: Page, app_restartable: RestartableApp) -> None:
    app = app_restartable
    when = "2026-01-01T00:00:00+00:00"
    seed_session(
        app.base_url,
        app.agent_name,
        "Tooling",
        when,
        messages=[
            {"role": "user", "content": "run it"},
            {
                "role": "assistant",
                "content": "done",
                "tool_calls": [
                    {"id": "t1", "name": "bash", "arguments": {"command": "echo narwhal"}}
                ],
            },
            {"role": "tool", "tool_call_id": "t1", "content": "narwhal output text"},
        ],
    )
    F.open_chats(page, app.base_url)
    F.type_query(page, "narwhal")
    expect(F.clear_action(page)).to_be_visible(timeout=F.PUSH)
    assert F.titles(page) == []


def test_unavailable_note_and_failed_request(page: Page, app_restartable: RestartableApp) -> None:
    app = app_restartable
    F.seed(app, "Alpha chat")
    F.open_chats(page, app.base_url)
    _stub_search(page, {"available": False, "indexing": False, "results": []})
    F.type_query(page, "alpha")
    expect(F.msg_note(page)).to_have_text("Message text search isn't available right now.")
    # Titles still match.
    F.expect_titles(page, ["Alpha chat"])
    # The note goes away when message search is not asked for.
    F.set_message_text(page, False)
    expect(F.msg_note(page)).to_have_text("")
    F.set_message_text(page, True)
    expect(F.msg_note(page)).to_have_text("Message text search isn't available right now.")
    # A failed request reads the same.
    page.unroute_all()
    _stub_search(page, {"detail": "boom"}, status=500)
    F.type_query(page, "alphabet")
    expect(F.msg_note(page)).to_have_text("Message text search isn't available right now.")


def test_indexing_note(page: Page, app_restartable: RestartableApp) -> None:
    app = app_restartable
    F.seed(app, "Alpha chat")
    F.open_chats(page, app.base_url)
    _stub_search(page, {"available": True, "indexing": True, "results": []})
    F.type_query(page, "alpha")
    expect(F.msg_note(page)).to_have_text(
        "Still indexing older chats. Some results may be missing."
    )
    page.unroute_all()
    _stub_search(page, {"available": True, "indexing": False, "results": []})
    F.type_query(page, "alphas")
    expect(F.msg_note(page)).to_have_text("")


def test_stale_response_is_dropped_and_searching_state(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    a = F.seed(app, "Chat A")
    b = F.seed(app, "Chat B")
    F.open_chats(page, app.base_url)
    held: dict[str, Route] = {}

    def handle(route: Route) -> None:
        held[route.request.url.split("q=", 1)[-1]] = route

    page.route("**/api/chat/search*", handle)
    F.type_query(page, "wombat")
    deadline_ms = 8000
    page.wait_for_timeout(300)
    assert "wombat" in held
    # Pending and nothing matches: the searching state, not "No chats match.", no action.
    expect(page.locator(".ui-list-pane-empty").first).to_contain_text("Searching message text")
    expect(F.clear_action(page)).to_be_hidden()
    # A newer query supersedes it.
    F.type_query(page, "wombats")
    page.wait_for_timeout(300)
    assert "wombats" in held
    held["wombats"].fulfill(
        content_type="application/json",
        body=json.dumps(
            {"available": True, "indexing": False, "results": [{"id": b, "snippet": "wombats"}]}
        ),
    )
    F.expect_titles(page, ["Chat B"], timeout=deadline_ms)
    # The older response arrives late and is dropped.
    held["wombat"].fulfill(
        content_type="application/json",
        body=json.dumps(
            {"available": True, "indexing": False, "results": [{"id": a, "snippet": "wombat"}]}
        ),
    )
    page.wait_for_timeout(400)
    assert F.titles(page) == ["Chat B"]
    # Typing again clears the hit set at once: B (a hit for the old query only) is gone.
    F.type_query(page, "wombatsx")
    page.wait_for_timeout(100)
    assert F.titles(page) == []
    # A response arriving after the toggle went off is dropped too.
    page.wait_for_timeout(300)
    assert "wombatsx" in held
    F.set_message_text(page, False)
    held["wombatsx"].fulfill(
        content_type="application/json",
        body=json.dumps(
            {"available": True, "indexing": False, "results": [{"id": a, "snippet": "x"}]}
        ),
    )
    page.wait_for_timeout(400)
    assert F.titles(page) == []


def test_zero_hit_search_announces_the_outcome_after_searching(
    page: Page, app_restartable: RestartableApp
) -> None:
    """WCAG 4.1.3: 'Searching message text...' and 'No chats match.' both have 0 shown, yet the
    polite status must carry both, in that order."""
    app = app_restartable
    F.seed(app, "Alpha chat")
    F.open_chats(page, app.base_url)
    page.evaluate(
        """() => {
          const el = document.querySelector('.ui-list-pane-status');
          window.__announced = [];
          new MutationObserver(() => window.__announced.push(el.textContent))
            .observe(el, { childList: true, characterData: true, subtree: true });
        }"""
    )
    held: list[Route] = []
    page.route("**/api/chat/search*", lambda route: held.append(route))
    F.type_query(page, "nomatchatall")
    status = page.locator(".ui-list-pane-status")
    expect(status).to_have_text("Searching message text…")
    page.wait_for_timeout(300)
    assert len(held) == 1
    held[0].fulfill(
        content_type="application/json",
        body=json.dumps({"available": True, "indexing": False, "results": []}),
    )
    expect(status).to_have_text("No chats match.")
    seen = [t for t in page.evaluate("window.__announced") if t]
    assert seen[-2:] == ["Searching message text…", "No chats match."], seen


def test_note_region_is_rendered_when_empty_without_a_layout_gap(
    page: Page, app_restartable: RestartableApp
) -> None:
    """A live region present before its text is announced reliably: the empty note is not
    display:none, has no height and leaves no flex gap below the bar."""
    app = app_restartable
    F.seed(app, "Alpha chat")
    F.open_chats(page, app.base_url)
    F.open_panel(page)
    note = F.msg_note(page)
    expect(note).to_have_text("")
    assert note.evaluate("n => getComputedStyle(n).display") != "none"
    assert note.evaluate("n => n.getAttribute('role')") == "status"
    box = note.evaluate("n => { const r = n.getBoundingClientRect(); return [r.height, r.top]; }")
    assert box[0] == 0
    bar_bottom = (
        F.panel(page)
        .locator("[data-testid='chats-filter-bar']")
        .evaluate("n => n.getBoundingClientRect().bottom")
    )
    assert abs(box[1] - bar_bottom) < 1, (box, bar_bottom)


def test_empty_state_and_its_action(page: Page, app_restartable: RestartableApp) -> None:
    app = app_restartable
    F.seed(app, "Alpha chat")
    F.open_chats(page, app.base_url)
    _stub_search(page, {"available": True, "indexing": False, "results": []})
    F.type_query(page, "nomatchatall")
    empty = page.locator(".ui-list-pane-empty")
    expect(empty.first).to_contain_text("No chats match.")
    expect(F.clear_action(page)).to_be_visible()
    F.az_btn(page).click()
    F.clear_action(page).click()
    expect(F.search_box(page)).to_have_value("")
    expect(F.search_box(page)).to_be_focused()
    F.expect_titles(page, ["Alpha chat"])
    # A-Z is kept by the action.
    expect(F.az_btn(page)).to_have_attribute("aria-pressed", "true")


@requires_chat_search
def test_hits_and_snippets_survive_a_sessions_push(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    hit = F.seed(app, "Lunch ideas", user="the quokka habitat tour")
    F.seed(app, "Other", user="nothing")
    F.open_chats(page, app.base_url)
    F.type_query(page, "quokka")
    F.expect_titles(page, ["Lunch ideas"])
    F.refresh_store(page)
    page.wait_for_timeout(300)
    F.expect_titles(page, ["Lunch ideas"])
    expect(F.chat_row_for(page, hit).locator(SNIPPET)).to_contain_text("quokka")
    # A new chat arriving while narrowing shows only if it matches.
    F.seed(app, "Fresh chat", user="unrelated words")
    F.refresh_store(page)
    page.wait_for_timeout(300)
    F.expect_titles(page, ["Lunch ideas"])
