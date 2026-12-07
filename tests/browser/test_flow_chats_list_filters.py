"""Unread, Agent and A-Z in the Chats list's Search and filter panel (Mission 38 F2, Leg 4).

Covers the Unread toggle and its count, the multi-select Agent menu (checks, the count pill, the
trigger's name, "All agents", an agent whose chats are gone leaving the choice), A-Z (one group,
no headings), combinations with search, the pending row (exempt, first), the header note's four
cases, the reset on a new visit (and no reset inside Chats), focus staying in the Agent menu
across a ``sessions`` push, and an open chat whose row the filter hides.

Falls in the ``chats-list`` browser lane (``test_flow_chats_list_*``).
"""

from __future__ import annotations

import httpx
import pytest
from browser import _chats, _nav
from browser import _chats_filter as F  # noqa: N812
from browser._a11y_resolvers import assert_controls_labelled_and_described
from browser._credential_registry import auth_headers_for
from browser.conftest import RestartableApp
from browser.seeders import seed_mock_agent
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

DOT = ".ui-list-pane-activity--new"


def _world(app: RestartableApp) -> dict[str, str]:
    """Five chats over two agents; returns title -> id. Beta and Delta use Scribe."""
    scribe = seed_mock_agent(app.base_url, app.provider_id, name="Scribe")
    ids = {
        "Echo": F.seed(app, "Echo", minutes_ago=10),
        "Beta": F.seed(app, "Beta", agent=scribe, minutes_ago=20),
        "alpha": F.seed(app, "alpha", minutes_ago=30),
        "Delta": F.seed(app, "Delta", agent=scribe, minutes_ago=40),
        "Charlie": F.seed(app, "Charlie", minutes_ago=50),
    }
    return ids


def _open(page: Page, app: RestartableApp) -> None:
    F.open_chats(page, app.base_url)
    expect(F.visible_rows(page)).to_have_count(5, timeout=F.PUSH)


def test_panel_arrives_collapsed_with_named_controls(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    _world(app)
    _open(page, app)
    assert F.panel(page).get_attribute("open") is None
    expect(F.summary(page)).to_contain_text("Search and filter")
    assert F.header_note(page) == ""
    F.open_panel(page)
    bar = page.get_by_role("group", name="Filter and sort")
    expect(bar).to_be_visible()
    expect(F.search_box(page)).to_have_accessible_name("Search chats")
    expect(F.unread_btn(page)).to_have_accessible_name("Unread only, 0")
    expect(F.unread_btn(page)).to_have_text("0")
    expect(F.az_btn(page)).to_have_accessible_name("Sort by title")
    expect(F.agent_trigger(page)).to_have_accessible_name("Filter by agent: all agents")
    expect(F.mark_read(page)).to_have_accessible_name("Mark all read")
    expect(F.mark_read(page)).to_have_attribute("aria-disabled", "true")
    assert F.mark_read(page).get_attribute("aria-label") is None


def test_expanded_panel_controls_are_labelled_and_described(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    _world(app)
    _open(page, app)
    F.open_panel(page)
    F.agent_trigger(page).click()
    expect(F.agent_menu(page)).to_be_visible()
    assert_controls_labelled_and_described(page, '[data-testid="chats-filter"]')


def test_unread_toggle_and_count(page: Page, app_restartable: RestartableApp) -> None:
    app = app_restartable
    ids = _world(app)
    _open(page, app)
    F.set_unread(app.data_dir, ids["Beta"], ids["Charlie"])
    F.refresh_store(page)
    F.open_panel(page)
    expect(F.unread_btn(page)).to_have_accessible_name("Unread only, 2")
    expect(F.unread_btn(page)).to_have_text("2")
    assert page.locator(DOT).count() == 2
    # The rail badge counts the same rows.
    assert F.store_unread(page) == 2
    F.unread_btn(page).click()
    expect(F.unread_btn(page)).to_have_attribute("aria-pressed", "true")
    F.expect_title_set(page, {"Beta", "Charlie"})
    assert F.header_note(page) == "2 of 5 shown"
    F.unread_btn(page).click()
    expect(F.unread_btn(page)).to_have_attribute("aria-pressed", "false")
    expect(F.visible_rows(page)).to_have_count(5)
    assert F.header_note(page) == ""


def test_agent_menu_multi_select(page: Page, app_restartable: RestartableApp) -> None:
    app = app_restartable
    ids = _world(app)
    _open(page, app)
    F.open_panel(page)
    F.agent_trigger(page).click()
    expect(F.agent_menu(page)).to_be_visible()
    expect(F.agent_menu(page)).to_have_accessible_name("Agents")
    expect(F.agent_item(page, "All agents")).to_have_attribute("aria-checked", "true")
    expect(F.agent_item(page, "Scribe")).to_have_accessible_name(
        __import__("re").compile(r"^Scribe\s*,\s*2$")
    )
    expect(F.agent_item(page, "test-agent")).to_have_accessible_name(
        __import__("re").compile(r"^test-agent\s*,\s*3$")
    )
    F.agent_item(page, "Scribe").click()
    expect(F.agent_menu(page)).to_be_visible()  # a multi menu stays open
    expect(F.agent_item(page, "Scribe")).to_have_attribute("aria-checked", "true")
    expect(F.agent_item(page, "All agents")).to_have_attribute("aria-checked", "false")
    expect(F.agent_trigger(page)).to_have_accessible_name("Filter by agent: Scribe")
    F.expect_title_set(page, {"Beta", "Delta"})
    assert F.header_note(page) == "2 of 5 shown"
    F.agent_item(page, "test-agent").click()
    expect(F.agent_trigger(page)).to_have_accessible_name("Filter by agent: Scribe, test-agent")
    expect(F.visible_rows(page)).to_have_count(5)
    # "All agents" clears the choice.
    F.agent_item(page, "All agents").click()
    expect(F.agent_trigger(page)).to_have_accessible_name("Filter by agent: all agents")
    expect(F.agent_item(page, "All agents")).to_have_attribute("aria-checked", "true")
    # An agent whose chats are all gone leaves the choice.
    F.agent_item(page, "Scribe").click()
    F.expect_title_set(page, {"Beta", "Delta"})
    for title in ("Beta", "Delta"):
        r = httpx.delete(
            f"{app.base_url}/api/chat/sessions/{ids[title]}",
            headers=auth_headers_for(app.base_url),
            timeout=5.0,
        )
        assert r.status_code in (200, 204), r.text
    F.refresh_store(page)
    expect(F.agent_trigger(page)).to_have_accessible_name("Filter by agent: all agents")
    expect(F.visible_rows(page)).to_have_count(3)


def test_az_is_one_group_without_headings(page: Page, app_restartable: RestartableApp) -> None:
    app = app_restartable
    _world(app)
    _open(page, app)
    F.open_panel(page)
    assert page.locator(".ui-list-pane-caption").count() >= 1
    F.az_btn(page).click()
    expect(F.az_btn(page)).to_have_attribute("aria-pressed", "true")
    F.expect_titles(page, ["alpha", "Beta", "Charlie", "Delta", "Echo"])
    assert page.locator(".ui-list-pane-caption").count() == 0
    assert F.header_note(page) == "All chats · A–Z"
    F.az_btn(page).click()
    assert page.locator(".ui-list-pane-caption").count() >= 1
    assert F.header_note(page) == ""


def test_combination_and_header_note(page: Page, app_restartable: RestartableApp) -> None:
    app = app_restartable
    ids = _world(app)
    _open(page, app)
    F.set_unread(app.data_dir, ids["Beta"], ids["Delta"], ids["Charlie"])
    F.refresh_store(page)
    F.open_panel(page)
    F.unread_btn(page).click()
    F.agent_trigger(page).click()
    F.agent_item(page, "Scribe").click()
    F.expect_title_set(page, {"Beta", "Delta"})
    F.type_query(page, "delta")
    F.expect_titles(page, ["Delta"])
    assert F.header_note(page) == "1 of 5 shown"
    F.az_btn(page).click()
    assert F.header_note(page) == "1 of 5 shown · A–Z"
    # The note is kept while collapsed.
    F.summary(page).click()
    assert F.panel(page).get_attribute("open") is None
    assert F.header_note(page) == "1 of 5 shown · A–Z"
    # Filters combine: no match shows the empty state with its action.
    F.open_panel(page)
    F.type_query(page, "echo")
    expect(F.clear_action(page)).to_be_visible()
    F.clear_action(page).click()
    expect(F.search_box(page)).to_have_value("")
    expect(F.unread_btn(page)).to_have_attribute("aria-pressed", "false")
    expect(F.agent_trigger(page)).to_have_accessible_name("Filter by agent: all agents")
    expect(F.visible_rows(page)).to_have_count(5)
    assert F.header_note(page) == "All chats · A–Z"


def test_pending_row_is_exempt_and_first(page: Page, app_restartable: RestartableApp) -> None:
    app = app_restartable
    _world(app)
    _open(page, app)
    F.open_panel(page)
    F.az_btn(page).click()
    F.type_query(page, "charlie")
    F.expect_titles(page, ["Charlie"])
    _chats.pick(page, app.agent_name)
    expect(_chats.pending_row(page)).to_be_visible(timeout=F.PUSH)
    # The pending row shows although it does not match, and it is the first row of the list.
    first = page.locator('[data-testid="chat-row"]:visible').first
    expect(first).to_have_attribute("data-pending", "true")
    F.expect_titles(page, ["Charlie"])
    # Header counts exclude it.
    assert F.header_note(page).startswith("1 of 5 shown")


def test_reset_on_a_new_visit_but_not_inside_chats(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    ids = _world(app)
    _open(page, app)
    F.set_unread(app.data_dir, ids["Beta"])
    F.refresh_store(page)

    def narrow(query: str = "bet", title: str = "Beta") -> None:
        F.open_panel(page)
        F.unread_btn(page).click()
        F.az_btn(page).click()
        F.agent_trigger(page).click()
        F.agent_item(page, "Scribe").click()
        F.agent_trigger(page).press("Escape")
        F.search_box(page).fill(query)
        F.set_message_text(page, False)
        F.expect_titles(page, [title])

    def expect_fresh() -> None:
        assert F.panel(page).get_attribute("open") is None
        expect(F.visible_rows(page)).to_have_count(5)
        assert F.header_note(page) == ""
        F.open_panel(page)
        expect(F.search_box(page)).to_have_value("")
        expect(F.unread_btn(page)).to_have_attribute("aria-pressed", "false")
        expect(F.az_btn(page)).to_have_attribute("aria-pressed", "false")
        expect(F.agent_trigger(page)).to_have_accessible_name("Filter by agent: all agents")
        assert F.message_toggle(page).is_checked()

    narrow()
    # Opening a chat inside Chats changes nothing.
    _chats.open_chat(page, ids["Beta"])
    assert F.search_box(page).input_value() == "bet"
    expect(F.unread_btn(page)).to_have_attribute("aria-pressed", "true")
    expect(F.az_btn(page)).to_have_attribute("aria-pressed", "true")
    assert F.panel(page).get_attribute("open") is not None
    # (Viewing Beta marked it read, so the Unread filter now hides its row: the chat stays open.)
    assert _chats.current_session_id(page) == ids["Beta"]
    # Chats -> Settings -> Chats resets.
    _nav.open_destination(page, "settings")
    _nav.open_destination(page, "chats")
    expect_fresh()
    # (Beta is the open chat, so another unread Scribe chat carries the second round.)
    F.set_unread(app.data_dir, ids["Delta"])
    F.refresh_store(page)
    narrow("del", "Delta")
    # Chats -> rail (Agents) -> Chats resets too.
    _nav.open_destination(page, "agents")
    _nav.open_destination(page, "chats")
    expect_fresh()


def test_sessions_push_keeps_focus_in_the_agent_menu(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    _world(app)
    _open(page, app)
    F.open_panel(page)
    F.agent_trigger(page).click()
    F.agent_item(page, "Scribe").focus()
    F.refresh_store(page)
    page.wait_for_timeout(300)
    inside = page.evaluate(
        "() => { const m = document.querySelector('[data-testid=\"chats-filter-agent-menu\"]');"
        " return !!m && m.contains(document.activeElement) && document.activeElement !== m; }"
    )
    assert inside, "focus left the Agent menu on a sessions push"
    expect(F.agent_menu(page)).to_be_visible()


def test_an_open_chat_whose_row_is_hidden_keeps_working(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    ids = _world(app)
    _open(page, app)
    _chats.open_chat(page, ids["Echo"])
    assert _chats.current_session_id(page) == ids["Echo"]
    F.type_query(page, "delta")
    F.expect_titles(page, ["Delta"])
    assert _chats.current_session_id(page) == ids["Echo"]
    # Focus is not lost to <body> and the chat still answers.
    active = page.evaluate("() => document.activeElement && document.activeElement.tagName")
    assert active not in (None, "BODY")
    page.get_by_role("textbox", name="Message").first.fill("still here")
    expect(page.locator('[data-testid="chat-input"]')).to_have_value("still here")
