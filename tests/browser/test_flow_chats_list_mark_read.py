"""Mark read in the Chats list's Search and filter panel (Mission 38 Flight 2, Leg 4).

"Mark all read" (nothing narrowing) or "Mark N read" acts on exactly the unread chats shown,
never a hidden one. The button is never ``disabled``: at zero and while its request runs it is
``aria-disabled="true"`` and ignores activation, so focus stays on it. The state recovers when
the POST moves nothing (the server pushes nothing) and a failure flashes a fixed sentence.

Falls in the ``chats-list`` browser lane (``test_flow_chats_list_*``).
"""

from __future__ import annotations

import json

import pytest
from browser import _chats_filter as F  # noqa: N812
from browser import _nav
from browser.conftest import RestartableApp
from browser.seeders import seed_mock_agent
from playwright.sync_api import Page, Route, expect

pytestmark = pytest.mark.browser

DOT = ".ui-list-pane-activity--new"


def _world(app: RestartableApp) -> dict[str, str]:
    scribe = seed_mock_agent(app.base_url, app.provider_id, name="Scribe")
    return {
        "Echo": F.seed(app, "Echo", minutes_ago=10),
        "Beta": F.seed(app, "Beta", agent=scribe, minutes_ago=20),
        "Charlie": F.seed(app, "Charlie", minutes_ago=30),
        "Delta": F.seed(app, "Delta", agent=scribe, minutes_ago=40),
    }


def _ready(page: Page, app: RestartableApp, ids: dict[str, str], unread: list[str]) -> None:
    F.open_chats(page, app.base_url)
    expect(F.visible_rows(page)).to_have_count(len(ids), timeout=F.PUSH)
    F.set_unread(app.data_dir, *[ids[t] for t in unread])
    F.refresh_store(page)
    F.open_panel(page)
    expect(F.unread_btn(page)).to_have_text(str(len(unread)))


def _unread_ids(app: RestartableApp) -> set[str]:
    return {sid for sid, (reply, read) in F.read_seqs(app.data_dir).items() if reply > read}


def _rail_name(page: Page) -> str:
    return _nav.destination_locator(page, "chats").get_attribute("aria-label") or ""


def test_mark_all_read_clears_dots_count_and_rail_badge(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    ids = _world(app)
    _ready(page, app, ids, ["Beta", "Charlie", "Delta"])
    expect(F.mark_read(page)).to_have_accessible_name("Mark all read")
    assert "3 unread" in _rail_name(page)
    F.mark_read(page).click()
    expect(F.unread_btn(page)).to_have_text("0", timeout=F.PUSH)
    assert page.locator(DOT).count() == 0
    assert _unread_ids(app) == set()
    assert "unread" not in _rail_name(page)
    # At zero: aria-disabled, never disabled, and focus stayed on the button.
    expect(F.mark_read(page)).to_have_attribute("aria-disabled", "true")
    expect(F.mark_read(page)).to_be_focused()
    assert F.mark_read(page).get_attribute("disabled") is None


def test_mark_n_read_acts_only_on_the_chats_shown(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    ids = _world(app)
    _ready(page, app, ids, ["Beta", "Charlie", "Delta"])
    F.agent_trigger(page).click()
    F.agent_item(page, "Scribe").click()
    F.agent_trigger(page).press("Escape")
    expect(F.mark_read(page)).to_have_accessible_name("Mark 2 read")
    F.mark_read(page).click()
    expect(F.mark_read(page)).to_have_accessible_name("Mark 0 read", timeout=F.PUSH)
    # The hidden unread chat is untouched, in the database and on the page.
    assert _unread_ids(app) == {ids["Charlie"]}
    assert F.store_unread(page) == 1
    expect(F.unread_btn(page)).to_have_text("1")
    assert "1 unread" in _rail_name(page)
    expect(F.mark_read(page)).to_have_attribute("aria-disabled", "true")
    # Back to every agent: the remaining one is marked by "Mark all read".
    F.agent_trigger(page).click()
    F.agent_item(page, "All agents").click()
    F.agent_trigger(page).press("Escape")
    expect(F.mark_read(page)).to_have_accessible_name("Mark all read")
    F.mark_read(page).click()
    expect(F.unread_btn(page)).to_have_text("0", timeout=F.PUSH)
    assert _unread_ids(app) == set()


def test_aria_disabled_while_the_request_runs_and_focus_stays(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    ids = _world(app)
    _ready(page, app, ids, ["Beta", "Charlie"])
    held: list[Route] = []
    page.route("**/api/chat/sessions/read", lambda route: held.append(route))
    F.mark_read(page).click()
    expect(F.mark_read(page)).to_have_attribute("aria-disabled", "true")
    assert F.mark_read(page).get_attribute("disabled") is None
    expect(F.mark_read(page)).to_be_focused()
    page.wait_for_timeout(200)
    assert len(held) == 1
    # A second activation while the request runs is ignored.
    F.mark_read(page).click(force=True)
    F.mark_read(page).press("Enter")
    page.wait_for_timeout(200)
    assert len(held) == 1
    expect(F.mark_read(page)).to_be_focused()
    held[0].continue_()
    expect(F.unread_btn(page)).to_have_text("0", timeout=F.PUSH)
    expect(F.mark_read(page)).to_be_focused()


def test_state_recovers_when_the_post_moves_nothing(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    ids = _world(app)
    _ready(page, app, ids, ["Beta"])
    sent: list[dict] = []

    def handle(route: Route) -> None:
        sent.append(json.loads(route.request.post_data or "{}"))
        route.fulfill(content_type="application/json", body=json.dumps({"marked": 0}))

    page.route("**/api/chat/sessions/read", handle)
    F.mark_read(page).click()
    page.wait_for_timeout(500)
    assert len(sent) == 1
    assert sent[0]["sessions"] == [{"id": ids["Beta"], "reply_seq": 1}]
    # Nothing moved and no push came: the button is live again and still names the work.
    expect(F.mark_read(page)).not_to_have_attribute("aria-disabled", "true")
    expect(F.mark_read(page)).to_have_accessible_name("Mark all read")
    expect(F.mark_read(page)).to_be_focused()
    assert _unread_ids(app) == {ids["Beta"]}


def test_success_announces_how_many_chats_were_marked_read(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    ids = _world(app)
    _ready(page, app, ids, ["Beta", "Charlie", "Delta"])
    F.agent_trigger(page).click()
    F.agent_item(page, "Scribe").click()
    F.agent_trigger(page).press("Escape")
    F.mark_read(page).click()
    flash = page.locator(".app-flash")
    expect(flash).to_have_text("2 chats marked read", timeout=F.PUSH)
    expect(flash).to_have_attribute("role", "status")
    expect(flash).to_have_attribute("aria-live", "polite")
    F.agent_trigger(page).click()
    F.agent_item(page, "All agents").click()
    F.agent_trigger(page).press("Escape")
    F.mark_read(page).click()
    expect(flash).to_have_text("1 chat marked read", timeout=F.PUSH)


def test_failure_flashes_a_fixed_sentence_and_reenables(
    page: Page, app_restartable: RestartableApp
) -> None:
    app = app_restartable
    ids = _world(app)
    _ready(page, app, ids, ["Beta", "Charlie"])
    page.route(
        "**/api/chat/sessions/read",
        lambda route: route.fulfill(
            status=500,
            content_type="application/json",
            body=json.dumps({"detail": "secret db path"}),
        ),
    )
    F.mark_read(page).click()
    flash = page.locator(".app-flash")
    expect(flash).to_have_text("Couldn't mark those chats read. Try again.")
    assert "secret" not in flash.inner_text()
    expect(F.mark_read(page)).not_to_have_attribute("aria-disabled", "true")
    expect(F.mark_read(page)).to_be_focused()
    assert _unread_ids(app) == {ids["Beta"], ids["Charlie"]}
