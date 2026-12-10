"""The Library connector page: Pairing's Pair with, Paired people and Channels (sortie 23 leg 3:
AC1, AC5's Library half, AC7's Library list action).

Lane ``connectors``. The world is ``seeders.ConnectorWorld`` (see the agent-section file):
``Home Chat`` is an enabled stub connector with three paired people and three channels,
``Old Discord`` a disabled discord connector with one unowned channel named ``receipts``.
"""

from __future__ import annotations

import re

import httpx
import pytest
from browser import _lists, _nav
from browser._credential_registry import auth_headers_for
from browser.seeders import ConnectorWorld, connector_rows, seed_connector
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

ROW = '[data-testid="connector-entry-row"]'
REMOVE = '[data-testid="connector-entry-remove-btn"]'
ARMED = re.compile(r"confirm-delete")


def _open(page: Page, world: ConnectorWorld, connector_id: str | None = None) -> None:
    cid = connector_id or world.connector_id
    _nav.goto_settled(page, world.base_url, f"library/connectors/{cid}")
    expect(page.locator('[data-testid="connector-peers-section"]')).to_be_visible(timeout=10000)


def _row(page: Page, text: str):  # noqa: ANN202
    return page.locator(ROW).filter(has=page.locator(".connector-entry-name", has_text=text))


def _delete_confirmed(button) -> None:  # noqa: ANN001
    button.click()
    expect(button).to_have_class(ARMED)
    button.click()


# ── AC1: the page ───────────────────────────────────────────────────────


@pytest.mark.floor("area", "connectors")
def test_sections_are_in_the_designed_order_and_create_mode_has_no_lists(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    titles = page.locator(".studio-section-content .section-title").evaluate_all(
        "els => els.map(e => e.textContent.trim())"
    )
    wanted = ["Identity", "Setup steps", "Pairing", "Paired people", "Channels", "Diagnostics"]
    assert [t for t in titles if t in wanted] == wanted
    assert page.locator('[data-testid="delete-connector-btn"]').count() == 1
    # Create mode shows none of the three.
    _nav.goto_settled(page, world.base_url, "library/connectors/~new")
    expect(page.locator('[data-testid="save-connector-btn"]')).to_be_visible(timeout=8000)
    for testid in (
        "connector-pairing-btn",
        "connector-peers-section",
        "connector-channels-section",
    ):
        expect(page.locator(f'[data-testid="{testid}"]')).to_have_count(0)


def test_rows_show_name_id_owner_or_warning_and_a_named_trash(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    priya = _row(page, "Priya S.")
    expect(priya).to_contain_text("@priya")
    expect(priya.locator('[data-testid="connector-entry-owner"]')).to_have_text("writer")
    expect(priya.locator(REMOVE)).to_have_accessible_name("Unpair Priya S.")
    tomas = _row(page, "Tomas")
    expect(tomas.locator('[data-testid="connector-entry-warning"]')).to_have_text(
        "No agent, DMs dropped"
    )
    expect(tomas).to_contain_text("peer-tomas")
    lounge = _row(page, "lounge")
    expect(lounge.locator('[data-testid="connector-entry-warning"]')).to_have_text(
        "No agent, messages dropped"
    )
    # A discord connector names a channel with its hash.
    _open(page, world, world.discord_id)
    receipts = _row(page, "#receipts")
    expect(receipts.locator(REMOVE)).to_have_accessible_name("Delete #receipts")


def test_a_connector_with_no_rows_shows_the_empty_lines(app_with_agent, page: Page) -> None:
    base = app_with_agent.base_url
    cid = seed_connector(base, "Empty Discord")
    _nav.goto_settled(page, base, f"library/connectors/{cid}")
    empties = page.locator('[data-testid="connector-entries-empty"]')
    expect(empties.first).to_have_text(
        "No paired people yet. Generate a pairing code above, or add a bot below."
    )
    expect(empties.last).to_have_text("No channels yet.")


def test_unpair_is_a_two_step_confirm_and_applies_at_once(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    trash = _row(page, "Tomas").locator(REMOVE)
    trash.click()
    # First press only arms; nothing is deleted yet.
    expect(trash).to_have_class(ARMED)
    assert len(connector_rows(world.base_url, world.connector_id)["peers"]) == 3
    trash.click()
    expect(_row(page, "Tomas")).to_have_count(0)
    assert [p["peer_id"] for p in connector_rows(world.base_url, world.connector_id)["peers"]] == [
        "peer-priya",
        "peer-marcus",
    ]
    # An action applies at once: the page never goes dirty.
    expect(page.locator('[data-testid="save-connector-btn"]')).to_be_disabled()


def test_a_list_action_keeps_an_unsaved_identity_edit_and_the_focus(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    """AC7: deleting a peer patches only the two list hosts; the Identity edit, the page's
    dirty state and the focus survive, and focus lands on the next row's trash."""
    world = app_with_connector_world
    _open(page, world)
    name = page.locator('[data-field="name"]')
    name.fill("Home Chat (renamed, unsaved)")
    expect(page.locator('[data-testid="save-connector-btn"]')).to_be_enabled()
    page.evaluate("document.querySelector('[data-field=name]').dataset.mark = 'same'")
    gets: list[str] = []
    page.on(
        "request",
        lambda r: gets.append(r.url) if "/api/connectors" in r.url and r.method == "GET" else None,
    )
    trash = _row(page, "Priya S.").locator(REMOVE)
    trash.focus()
    _delete_confirmed(trash)
    expect(_row(page, "Priya S.")).to_have_count(0)
    # The same input node, still holding the edit, and the page is still dirty.
    assert page.evaluate("document.querySelector('[data-field=name]').dataset.mark") == "same"
    expect(name).to_have_value("Home Chat (renamed, unsaved)")
    expect(page.locator('[data-testid="save-connector-btn"]')).to_be_enabled()
    # Focus moved to the next row's trash (Marcus).
    expect(_row(page, "Marcus").locator(REMOVE)).to_be_focused()
    # The record was read back once for the action.
    assert any(u.endswith(f"/api/connectors/{world.connector_id}") for u in gets)


def test_deleting_the_last_row_focuses_the_lists_heading(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world, world.discord_id)
    trash = _row(page, "#receipts").locator(REMOVE)
    trash.focus()
    _delete_confirmed(trash)
    expect(page.locator('[data-testid="connector-entries-empty"]').last).to_have_text(
        "No channels yet."
    )
    expect(page.locator('[data-testid="connector-channels-section"] h2')).to_be_focused()


def test_the_list_alerts_are_empty_and_hidden_until_a_failure_and_clear_on_success(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    """Squawk 0458: the Paired people alert holds nothing and is hidden at load, shows the
    failure text (unhidden before it is filled), and is emptied and hidden by the next success."""
    world = app_with_connector_world
    _open(page, world)
    peers = page.locator('[data-testid="connector-peers-error"]')
    channels = page.locator('[data-testid="connector-channels-error"]')
    for alert in (peers, channels):
        expect(alert).to_have_attribute("role", "alert")
        expect(alert).to_have_attribute("hidden", "")
        expect(alert).to_have_text("")
    # Record, per mutation, whether the node was hidden when its text changed.
    page.evaluate(
        """() => {
          const el = document.querySelector('[data-testid="connector-peers-error"]');
          const label = el.querySelector('.ui-status-text');
          window.__alert = [];
          new MutationObserver(() => window.__alert.push([el.hidden, label.textContent]))
            .observe(label, { childList: true, characterData: true, subtree: true });
        }"""
    )

    def fail(route) -> None:  # noqa: ANN001
        route.fulfill(status=500, content_type="application/json", body='{"detail": "nope"}')

    page.route("**/peers/peer-tomas", fail)
    trash = _row(page, "Tomas").locator(REMOVE)
    _delete_confirmed(trash)
    expect(peers).to_be_visible()
    expect(peers).to_contain_text("nope")
    expect(channels).to_have_attribute("hidden", "")
    assert page.evaluate("window.__alert")[-1][0] is False
    # The next success clears it.
    page.unroute("**/peers/peer-tomas")
    _delete_confirmed(_row(page, "Tomas").locator(REMOVE))
    expect(_row(page, "Tomas")).to_have_count(0)
    expect(peers).to_have_attribute("hidden", "")
    expect(peers).to_have_text("")


# ── Pair with ───────────────────────────────────────────────────────────


def test_pair_with_offers_no_agent_and_every_named_agent_and_sends_json(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    select = page.locator('[data-testid="connector-pair-agent"]')
    labels = select.locator("option").all_text_contents()
    assert labels == ["No agent yet", "editor", "scribe", "writer"]
    assert select.get_attribute("data-field") is None
    bodies: list[tuple[str | None, str | None]] = []

    def on_code(route) -> None:  # noqa: ANN001
        req = route.request
        bodies.append((req.post_data, req.headers.get("content-type")))
        route.continue_()

    page.route("**/pairing-code", on_code)
    select.select_option("scribe")
    # Choosing an agent never dirties the page.
    expect(page.locator('[data-testid="save-connector-btn"]')).to_be_disabled()
    page.locator('[data-testid="connector-pairing-btn"]').click()
    expect(page.locator('[data-testid="connector-pairing-agent"]')).to_have_text(
        "Whoever pairs with it is switched on for scribe."
    )
    select.select_option("")
    page.locator('[data-testid="connector-pairing-btn"]').click()
    expect(page.locator('[data-testid="connector-pairing-agent"]')).to_contain_text("No agent yet")
    assert bodies[0] == ('{"agent":"scribe"}', "application/json")
    assert bodies[1] == (None, "application/json")


# ── AC5: the add box on the Library page ────────────────────────────────


def test_add_box_adds_a_channel_by_name_with_no_agent(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    box = page.locator('[data-testid="connector-add-input"]')
    box.fill("announ")
    page.locator('[data-testid="connector-add-option"]').filter(has_text="announcements").click()
    row = _row(page, "announcements")
    expect(row.locator('[data-testid="connector-entry-warning"]')).to_have_text(
        "No agent, messages dropped"
    )
    channel = next(
        c
        for c in connector_rows(world.base_url, world.connector_id)["channels"]
        if c["channel_id"] == "ch-announce"
    )
    assert channel["agent"] is None
    expect(page.locator('[data-testid="connector-add-status"]')).to_have_text("Added announcements")
    # Now the option is "Already added" and picking it only says so.
    box.fill("announ")
    option = page.locator('[data-testid="connector-add-option"]').filter(has_text="announcements")
    expect(option).to_contain_text("Already added")
    option.click()
    expect(page.locator('[data-testid="connector-add-status"]')).to_have_text("Already added")
    expect(_row(page, "announcements")).to_have_count(1)
    expect(page.locator('[data-testid="save-connector-btn"]')).to_be_disabled()


def test_paste_an_id_adds_a_row_showing_its_id_and_a_clash_is_said_on_the_box(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    page.locator('[data-testid="connector-add-paste-btn"]').click()
    paste = page.locator('[data-testid="connector-add-paste-input"]')
    paste.fill("ch-pasted")
    page.locator('[data-testid="connector-add-paste-go"]').click()
    expect(_row(page, "ch-pasted")).to_contain_text("name not known yet")
    expect(page.locator('[data-testid="connector-add-status"]')).to_have_text("Added ch-pasted")
    # Pasting an id that already has a row is the server's 409, shown on the box.
    page.locator('[data-testid="connector-add-paste-btn"]').click()
    paste.fill("ch-lounge")
    page.locator('[data-testid="connector-add-paste-go"]').click()
    expect(page.locator('[data-testid="connector-add-status"]')).to_contain_text(
        "already on this connector"
    )


def test_a_failed_options_fetch_leaves_the_box_with_paste_an_id(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    page.route("**/channel-options", lambda route: route.fulfill(status=500, body="boom"))
    _open(page, world)
    box = page.locator('[data-testid="connector-add-box"]')
    expect(box).to_be_visible()
    expect(box).to_contain_text("No channels to offer yet")
    expect(page.locator('[data-testid="connector-add-paste-btn"]')).to_be_visible()
    # The rest of the page is intact.
    expect(_row(page, "Priya S.")).to_be_visible()


def test_a_list_action_leaves_the_library_list_current(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    """The action invalidates the `connectors` store: the Library list's "N agents" follows."""
    world = app_with_connector_world
    _open(page, world)
    row = _lists.list_row(page, "library/connectors", world.connector_name)
    expect(row).to_contain_text("2 agents")
    # editor owns Marcus and ops: remove both and only writer is left.
    _delete_confirmed(_row(page, "Marcus").locator(REMOVE))
    expect(_row(page, "Marcus")).to_have_count(0)
    _delete_confirmed(_row(page, "ops").locator(REMOVE))
    expect(_row(page, "ops")).to_have_count(0)
    expect(row).to_contain_text("1 agent", timeout=8000)
    r = httpx.get(
        f"{world.base_url}/api/connectors/{world.connector_id}",
        headers=auth_headers_for(world.base_url),
        timeout=5.0,
    )
    assert {p["agent"] for p in r.json()["peers"]} == {"writer", None}


# ── Add a bot (sortie 24 leg 3) ─────────────────────────────────────────

BOT_INPUT = '[data-testid="connector-add-bot-input"]'
BOT_AGENT = '[data-testid="connector-add-bot-agent"]'
BOT_BTN = '[data-testid="connector-add-bot-btn"]'
BOT_STATUS = '[data-testid="connector-add-bot-status"]'


def test_add_a_bot_shows_the_success_line_a_bot_row_and_clears_the_input(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    section = page.locator('[data-testid="connector-add-bot-section"]')
    expect(section).to_be_visible()
    expect(section.get_by_role("heading", name="Add a bot")).to_be_visible()
    select = page.locator(BOT_AGENT)
    assert select.locator("option").all_text_contents() == [
        "No agent yet",
        "editor",
        "scribe",
        "writer",
    ]
    # The box is a pure request: no data-field, and typing never dirties the page.
    assert select.get_attribute("data-field") is None
    assert page.locator(BOT_INPUT).get_attribute("data-field") is None
    page.locator(BOT_INPUT).fill("7311458820")
    expect(page.locator('[data-testid="save-connector-btn"]')).to_be_disabled()
    select.select_option("scribe")
    page.locator(BOT_BTN).click()
    expect(page.locator(BOT_STATUS)).to_have_text("Added 7311458820, on for scribe.")
    expect(page.locator(BOT_INPUT)).to_have_value("")
    expect(page.locator(BOT_INPUT)).to_be_focused()
    row = _row(page, "7311458820")
    expect(row.locator('[data-testid="connector-entry-bot-chip"]')).to_have_text("Bot")
    expect(row.locator('[data-testid="connector-entry-owner"]')).to_have_text("scribe")
    expect(row.locator(REMOVE)).to_have_accessible_name("Remove 7311458820")
    expect(page.locator('[data-testid="save-connector-btn"]')).to_be_disabled()
    bot = next(
        p
        for p in connector_rows(world.base_url, world.connector_id)["peers"]
        if p["peer_id"] == "7311458820"
    )
    assert bot["is_bot"] is True
    assert bot["agent"] == "scribe"
    # A person row has no Bot chip and keeps "Unpair".
    priya = _row(page, "Priya S.")
    expect(priya.locator('[data-testid="connector-entry-bot-chip"]')).to_have_count(0)


def test_a_bot_with_no_agent_warns_and_its_trash_says_remove(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    page.locator(BOT_INPUT).fill("7311458821")
    page.locator(BOT_INPUT).press("Enter")
    expect(page.locator(BOT_STATUS)).to_have_text("Added 7311458821.")
    row = _row(page, "7311458821")
    expect(row.locator('[data-testid="connector-entry-warning"]')).to_have_text("No agent, ignored")
    trash = row.locator(REMOVE)
    trash.click()
    expect(trash).to_have_class(ARMED)
    trash.click()
    expect(_row(page, "7311458821")).to_have_count(0)
    # People keep their wording.
    expect(_row(page, "Tomas").locator('[data-testid="connector-entry-warning"]')).to_have_text(
        "No agent, DMs dropped"
    )


def test_a_409_and_a_422_show_the_api_message_and_keep_the_input(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    page.locator(BOT_INPUT).fill("7311458822")
    page.locator(BOT_BTN).click()
    expect(page.locator(BOT_STATUS)).to_have_text("Added 7311458822.")
    # The same id again is the server's 409, verbatim.
    page.locator(BOT_INPUT).fill("7311458822")
    page.locator(BOT_BTN).click()
    expect(page.locator(BOT_STATUS)).to_have_text("7311458822 is already on this list.")
    expect(page.locator(BOT_INPUT)).to_have_value("7311458822")
    expect(page.locator(BOT_INPUT)).to_be_focused()
    # A non-numeric id is the server's 422: its message, not "peer_id: ...".
    page.locator(BOT_INPUT).fill("not-a-number")
    page.locator(BOT_BTN).click()
    expect(page.locator(BOT_STATUS)).to_have_text("Enter the bot's numeric id.")
    expect(page.locator(BOT_INPUT)).to_have_value("not-a-number")
    # An empty id says so locally, with no request.
    seen: list[str] = []
    page.route("**/peers", lambda route: (seen.append(route.request.method), route.continue_()))
    page.locator(BOT_INPUT).fill("  ")
    page.locator(BOT_BTN).click()
    expect(page.locator(BOT_STATUS)).to_have_text("Enter the bot's numeric id.")
    assert seen == []
    expect(page.locator('[data-testid="save-connector-btn"]')).to_be_disabled()
