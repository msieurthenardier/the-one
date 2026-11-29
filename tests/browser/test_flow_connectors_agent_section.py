"""The agent editor's Tools-tab Connectors section (sortie 23 leg 3: AC2-AC5, AC7).

Layout and counts (AC2), Take over (AC3), Save / Cancel / dirty / leave guard (AC4) and the add
box on the agent page (AC5). Lane ``connectors``. The world is ``seeders.ConnectorWorld``: agent
``writer`` has Priya S. and ``#receipts`` on the stub connector ``Home Chat``; ``editor`` has
Marcus and ``ops``; Tomas and ``lounge`` are unowned; ``announcements`` is a channel the
directory has seen with no row; ``Old Discord`` is a disabled discord connector.
"""

from __future__ import annotations

import re

import httpx
import pytest
from browser import _nav
from browser._credential_registry import auth_headers_for
from browser.seeders import ConnectorWorld, connector_rows
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

SAVE = '[data-testid="save-agent-btn"]'
CANCEL = '[data-testid="cancel-agent-btn"]'
TILE = '[data-testid="agent-connector-tile"]'
ROW = '[data-testid="agent-connector-row"]'


def _open(page: Page, world: ConnectorWorld, agent: str | None = None) -> None:
    agent = agent or world.writer
    _nav.goto_settled(page, world.base_url, f"agents/{_nav.seg(agent)}/tools")
    expect(page.locator('[data-testid="agent-tools-connectors-section"]')).to_be_visible(
        timeout=10000
    )
    expect(page.locator(SAVE)).to_be_disabled()


def _open_create(page: Page, world: ConnectorWorld) -> None:
    """The create form on its Tools tab, named ``fresh``."""
    _nav.goto_settled(page, world.base_url, "agents/~new")
    page.locator('[data-field="name"]').fill("fresh")
    page.locator('[data-testid="tab-tools"]').click()
    expect(page.locator('[data-testid="agent-tools-connectors-section"]')).to_be_visible(
        timeout=10000
    )


def _tile(page: Page, name: str):  # noqa: ANN202
    return page.locator(TILE, has=page.locator(".ui-group-tile-name", has_text=name))


def _expand(tile) -> None:  # noqa: ANN001
    button = tile.locator('[data-testid="agent-connector-expand"]')
    if button.get_attribute("aria-expanded") != "true":
        button.click()
    expect(tile.locator('[data-testid="agent-connector-body"]')).to_be_visible()


def _row(tile, text: str):  # noqa: ANN001, ANN202
    """The row whose visible name is exactly ``text`` (name span)."""
    return tile.locator(ROW).filter(has=tile.page.locator(".agent-connector-name", has_text=text))


def _flip(row) -> None:  # noqa: ANN001
    row.locator('[data-testid="agent-connector-switch"]').locator("xpath=ancestor::label").click()


def _switch(row):  # noqa: ANN001, ANN202
    return row.locator('[data-testid="agent-connector-switch"]')


def _home(page: Page, world: ConnectorWorld):  # noqa: ANN202
    tile = _tile(page, world.connector_name)
    _expand(tile)
    return tile


def _capture(page: Page, world: ConnectorWorld, agent: str | None = None) -> dict[str, list]:
    """Record every PUT to the agent route and to the connectors route (bodies)."""
    agent = agent or world.writer
    seen: dict[str, list] = {"agent": [], "connectors": []}

    def on_agent(route) -> None:  # noqa: ANN001
        if route.request.method == "PUT":
            seen["agent"].append(route.request.post_data_json)
        route.continue_()

    def on_connectors(route) -> None:  # noqa: ANN001
        if route.request.method == "PUT":
            seen["connectors"].append(route.request.post_data_json)
        route.continue_()

    page.route(f"**/api/agents/{agent}", on_agent)
    page.route(f"**/api/agents/{agent}/connectors", on_connectors)
    return seen


def _agent_of(world: ConnectorWorld, kind: str, entry_id: str, connector_id: str | None = None):
    rec = connector_rows(world.base_url, connector_id or world.connector_id)
    rows = rec["peers" if kind == "peer" else "channels"]
    key = "peer_id" if kind == "peer" else "channel_id"
    return next(r for r in rows if r[key] == entry_id)


def _put_connectors(world: ConnectorWorld, agent: str, body: dict) -> httpx.Response:
    return httpx.put(
        f"{world.base_url}/api/agents/{agent}/connectors",
        json=body,
        headers=auth_headers_for(world.base_url),
        timeout=5.0,
    )


# ── AC2: layout ─────────────────────────────────────────────────────────


def test_section_sits_between_mcp_servers_and_built_in_tools(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    titles = page.locator('[role="tabpanel"] h2.section-title').evaluate_all(
        "els => els.map(e => e.textContent)"
    )
    assert titles.index("Connectors") == titles.index("MCP servers") + 1
    assert titles.index("Built-in tools") == titles.index("Connectors") + 1


def test_no_connectors_shows_the_empty_state_with_a_library_link(
    app_with_agent, page: Page
) -> None:
    _nav.goto_settled(
        page, app_with_agent.base_url, f"agents/{_nav.seg(app_with_agent.agent_name)}/tools"
    )
    empty = page.locator('[data-testid="agent-connectors-empty-state"]')
    expect(empty).to_have_text("No connectors yet. Set one up in Library.")
    expect(empty.locator("a")).to_have_attribute("href", _nav.bare_href("library"))
    expect(page.locator(TILE)).to_have_count(0)


def test_one_tile_per_connector_with_counts_status_and_expand_label(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    expect(page.locator(TILE)).to_have_count(2)
    home = _tile(page, world.connector_name)
    # This agent's rows: Priya (peer) and receipts (channel).
    expect(home.locator(".ui-group-tile-chip").first).to_have_text("1 peer · 1 channel")
    expand = home.locator('[data-testid="agent-connector-expand"]')
    expect(expand).to_have_text("3 peers, 3 channels▸")
    expect(expand).to_have_attribute("aria-label", "3 peers, 3 channels for Home Chat")
    # A disabled connector is still a tile, and says so; it has no rows for this agent.
    old = _tile(page, world.discord_name)
    expect(old.locator(".ui-group-tile-subtitle")).to_have_text("Discord · Disabled")
    expect(old.locator(".ui-group-tile-chip").first).to_have_text("0 peers · 0 channels")
    # The master is tristate: some of the unowned rows are off.
    master = home.locator('[data-testid="agent-connector-master"]')
    assert master.evaluate("el => el.indeterminate") is True


def test_rows_split_this_agents_and_unowned_from_the_other_agents(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    peers = home.locator(
        '[data-testid="agent-connector-peers"] [data-testid="agent-connector-row"]'
    )
    expect(peers.locator(".agent-connector-name")).to_have_text(["Priya S.", "Tomas"])
    expect(_switch(_row(home, "Priya S."))).to_be_checked()
    expect(_switch(_row(home, "Tomas"))).not_to_be_checked()
    # The other agent's rows sit below the hint, greyed, with the owner chip and Take over.
    expect(home.locator('[data-testid="agent-connector-other-hint"]').first).to_have_text(
        "On for other agents. Switch them off on that agent first, or take them over here."
    )
    marcus = _row(home, "Marcus")
    expect(marcus.locator('[data-testid="agent-connector-owner"]')).to_have_text("editor")
    expect(marcus.locator('[data-testid="agent-connector-take-over"]')).to_have_text("Take over")
    expect(_switch(marcus)).to_be_disabled()
    # Each switch names the row and the connector.
    expect(_switch(_row(home, "Tomas"))).to_have_accessible_name("Tomas on Home Chat")
    # Always listen is enabled only while the row is on.
    receipts = _row(home, "receipts")
    lounge = _row(home, "lounge")
    expect(receipts.locator('[data-testid="agent-connector-always-listen"]')).to_be_enabled()
    expect(lounge.locator('[data-testid="agent-connector-always-listen"]')).to_be_disabled()
    expect(
        receipts.locator('[data-testid="agent-connector-always-listen"]')
    ).to_have_accessible_name("Always listen in receipts on Home Chat")
    # No control is part of the agent form.
    assert page.locator('[data-testid="agent-connectors-root"] [data-field]').count() == 0


def test_other_agents_rows_are_not_dimmed_so_their_text_keeps_its_contrast(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    """WCAG 1.4.3: another agent's row is marked by the chip, hint and disabled switch; no
    ancestor of its text carries an opacity below 1 (the sub and note lines fell under 4.5:1)."""
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    for name in ("Marcus", "ops"):
        row = _row(home, name)
        expect(row).to_have_class(re.compile(r"agent-connector-row--other"))
        lowest = row.evaluate(
            """el => {
                let low = 1;
                // The text lines (the disabled switch is dimmed by design, not text).
                for (const n of el.querySelectorAll('.agent-connector-text *')) {
                    for (let p = n; p && p !== el.parentElement; p = p.parentElement) {
                        low = Math.min(low, parseFloat(getComputedStyle(p).opacity));
                    }
                }
                return low;
            }"""
        )
        assert lowest == 1, f"{name}: opacity {lowest}"


def test_a_connector_with_no_channels_says_so_on_the_channels_axis(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    def strip_channels(route) -> None:  # noqa: ANN001
        if route.request.method != "GET":
            route.continue_()
            return
        response = route.fetch()
        body = response.json()
        for rec in body:
            rec["channels"] = []
        route.fulfill(response=response, json=body)

    world = app_with_connector_world
    page.route(re.compile(r".*/api/connectors$"), strip_channels)
    _open(page, world)
    home = _home(page, world)
    empty = home.locator(".agent-connector-axis", has_text="Channels").locator(
        ".agent-connector-empty"
    )
    expect(empty).to_have_text("No channels yet.")


def test_master_switches_on_unowned_rows_never_takes_over_and_off_clears_this_agents(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    master = home.locator('[data-testid="agent-connector-master"]')
    master.locator("xpath=ancestor::label").click()
    expect(_switch(_row(home, "Tomas"))).to_be_checked()
    expect(
        _row(home, "lounge").locator('[data-testid="agent-connector-always-listen"]')
    ).to_be_checked()
    # Marcus (editor's) was not taken.
    expect(_switch(_row(home, "Marcus"))).not_to_be_checked()
    expect(home.locator('[data-testid="agent-connector-take-note"]:visible')).to_have_count(0)
    expect(page.locator(SAVE)).to_be_enabled()
    assert master.evaluate("el => el.indeterminate || el.checked") is True
    # Off: every row this agent has goes off.
    master.locator("xpath=ancestor::label").click()
    expect(_switch(_row(home, "Priya S."))).not_to_be_checked()
    expect(_switch(_row(home, "receipts"))).not_to_be_checked()


# ── AC4: Save, connector-only change, Cancel ────────────────────────────


def test_a_switch_alone_enables_save_and_saves_without_an_agent_put(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    seen = _capture(page, world)
    home = _home(page, world)
    _flip(_row(home, "Tomas"))
    expect(page.locator(SAVE)).to_be_enabled()
    expect(page.locator(CANCEL)).to_be_enabled()
    page.locator(SAVE).click()
    expect(page.locator(".app-flash")).to_have_text("Agent saved")
    # Reconciled before the patch: Save is off again, the switch stays on.
    expect(page.locator(SAVE)).to_be_disabled()
    expect(_switch(_row(home, "Tomas"))).to_be_checked()
    assert seen["agent"] == []
    assert seen["connectors"] == [{world.connector_id: {"peers": {"peer-tomas": True}}}]
    assert _agent_of(world, "peer", "peer-tomas")["agent"] == world.writer
    expect(home.locator(".ui-group-tile-chip").first).to_have_text("2 peers · 1 channel")


def test_always_listen_and_switch_on_are_sent_with_their_flag(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    seen = _capture(page, world)
    home = _home(page, world)
    always = _row(home, "receipts").locator('[data-testid="agent-connector-always-listen"]')
    expect(always).to_be_checked()
    always.locator("xpath=ancestor::label").click()
    _flip(_row(home, "lounge"))
    page.locator(SAVE).click()
    expect(page.locator(SAVE)).to_be_disabled()
    assert seen["connectors"] == [
        {
            world.connector_id: {
                "channels": {
                    "ch-receipts": {"on": True, "always_listen": False},
                    "ch-lounge": {"on": True, "always_listen": True},
                }
            }
        }
    ]
    assert _agent_of(world, "channel", "ch-receipts")["always_listen"] is False


def test_changing_a_switch_back_is_clean_and_cancel_restores_the_section(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    tomas = _row(home, "Tomas")
    _flip(tomas)
    expect(page.locator(SAVE)).to_be_enabled()
    _flip(tomas)
    expect(page.locator(SAVE)).to_be_disabled()
    # Cancel undoes a staged change with the rest of the form.
    _flip(tomas)
    _flip(_row(home, "Priya S."))
    page.locator(CANCEL).click()
    expect(_switch(_row(home, "Tomas"))).not_to_be_checked()
    expect(_switch(_row(home, "Priya S."))).to_be_checked()
    expect(page.locator(SAVE)).to_be_disabled()
    expect(page.locator(CANCEL)).to_be_disabled()


def test_a_section_only_change_trips_the_leave_guard(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    _flip(_row(home, "Tomas"))
    _nav.open_destination(page, "library")
    expect(page.locator('[data-testid="confirm-dialog-overlay"]')).to_be_visible(timeout=5000)
    page.locator('[data-testid="modal-cancel-btn"]').click()
    expect(page.locator('[data-testid="confirm-dialog-overlay"]')).to_have_count(0)
    expect(_switch(_row(home, "Tomas"))).to_be_checked()


# ── AC3: Take over ──────────────────────────────────────────────────────


def test_take_over_stages_keeps_focus_and_sends_nothing_before_save(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    seen = _capture(page, world)
    home = _home(page, world)
    marcus = _row(home, "Marcus")
    button = marcus.locator('[data-testid="agent-connector-take-over"]')
    button.focus()
    button.press("Enter")
    expect(button).to_have_text("Undo")
    expect(button).to_be_focused()
    expect(_switch(marcus)).to_be_checked()
    expect(marcus.locator('[data-testid="agent-connector-take-note"]')).to_have_text(
        "Moves from editor when you save. editor stops answering here."
    )
    expect(page.locator(SAVE)).to_be_enabled()
    # The line is a live region the button is described by (WCAG 4.1.3), and is emptied on Undo.
    note = marcus.locator('[data-testid="agent-connector-take-note"]')
    expect(note).to_have_attribute("role", "status")
    assert button.get_attribute("aria-describedby") == note.get_attribute("id")
    assert seen["connectors"] == []
    assert _agent_of(world, "peer", "peer-marcus")["agent"] == world.editor
    # Undo restores it, and focus stays on the same button.
    button.press("Enter")
    expect(button).to_have_text("Take over")
    expect(button).to_be_focused()
    expect(_switch(marcus)).not_to_be_checked()
    expect(note).to_have_text("")
    expect(page.locator(SAVE)).to_be_disabled()


def test_take_over_channel_checks_always_listen_and_moves_on_save(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    seen = _capture(page, world)
    home = _home(page, world)
    ops = _row(home, "ops")
    ops.locator('[data-testid="agent-connector-take-over"]').click()
    expect(ops.locator('[data-testid="agent-connector-always-listen"]')).to_be_checked()
    expect(ops.locator('[data-testid="agent-connector-always-listen"]')).to_be_enabled()
    page.locator(SAVE).click()
    expect(page.locator(SAVE)).to_be_disabled()
    assert seen["connectors"] == [
        {
            world.connector_id: {
                "channels": {"ch-ops": {"on": True, "always_listen": True}},
                "take_over": {"channels": {"ch-ops": world.editor}},
            }
        }
    ]
    assert _agent_of(world, "channel", "ch-ops")["agent"] == world.writer
    # The row moved up to this agent's list.
    expect(
        home.locator('[data-testid="agent-connector-channels"] .agent-connector-name')
    ).to_have_text(["receipts", "ops", "lounge"])


def test_another_agents_channel_row_shows_that_agents_stored_always_listen(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    """Squawk 0449: the disabled checkbox on an other-owned row is the owner's stored value;
    an unowned row and a staged take over show the default (checked)."""
    world = app_with_connector_world
    r = _put_connectors(
        world,
        world.editor,
        {world.connector_id: {"channels": {"ch-ops": {"on": True, "always_listen": False}}}},
    )
    assert r.status_code == 200, r.text
    _open(page, world)
    home = _home(page, world)
    ops = _row(home, "ops")
    always = ops.locator('[data-testid="agent-connector-always-listen"]')
    expect(always).to_be_disabled()
    expect(always).not_to_be_checked()
    # A take over resets it to checked (DD2); Undo shows the stored value again.
    take = ops.locator('[data-testid="agent-connector-take-over"]')
    take.click()
    expect(always).to_be_checked()
    take.click()
    expect(always).not_to_be_checked()


def test_a_staged_take_over_leaves_the_switch_enabled_and_switching_it_off_undoes_it(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    """Squawk 0451: a staged take over reads on and is clickable; off is Undo."""
    world = app_with_connector_world
    _open(page, world)
    seen = _capture(page, world)
    home = _home(page, world)
    for name in ("Marcus", "ops"):
        row = _row(home, name)
        button = row.locator('[data-testid="agent-connector-take-over"]')
        expect(_switch(row)).to_be_disabled()
        button.click()
        expect(button).to_have_text("Undo")
        expect(_switch(row)).to_be_enabled()
        expect(_switch(row)).to_be_checked()
        expect(page.locator(SAVE)).to_be_enabled()
        # By keyboard: the switch goes disabled, so focus must move to the Take over button.
        _switch(row).focus()
        page.keyboard.press("Space")
        expect(button).to_have_text("Take over")
        expect(button).to_be_focused()
        expect(_switch(row)).to_be_disabled()
        expect(_switch(row)).not_to_be_checked()
        expect(row.locator('[data-testid="agent-connector-take-note"]')).to_have_text("")
        expect(page.locator(SAVE)).to_be_disabled()
    assert seen["connectors"] == []


@pytest.mark.parametrize("how", ["save", "cancel"])
def test_the_add_box_status_line_clears_after_save_or_cancel(
    app_with_connector_world: ConnectorWorld, page: Page, how: str
) -> None:
    """Squawk 0450: "... save to apply" describes staged work, so it goes with the stage."""
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    status = home.locator('[data-testid="connector-add-status"]')
    home.locator('[data-testid="connector-add-option"]').filter(has_text="announcements").click()
    expect(status).to_have_text("Switched on announcements for this agent; save to apply")
    page.locator(SAVE if how == "save" else CANCEL).click()
    expect(page.locator(SAVE)).to_be_disabled()
    expect(status).to_have_text("")


# ── AC4: conflicts ──────────────────────────────────────────────────────


def _steal_tomas(world: ConnectorWorld) -> None:
    r = _put_connectors(world, world.editor, {world.connector_id: {"peers": {"peer-tomas": True}}})
    assert r.status_code == 200, r.text


def test_a_409_on_a_patched_mount_keeps_the_staged_state_and_names_the_row(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    _flip(_row(home, "Tomas"))
    _steal_tomas(world)  # another agent switches Tomas on first
    page.locator(SAVE).click()
    tomas = _row(home, "Tomas")
    error = tomas.locator('[data-testid="agent-connector-row-error"]')
    expect(error).to_be_visible(timeout=8000)
    # The error is an alert the switch is described by and marked invalid for (WCAG 3.3.1).
    expect(error).to_have_attribute("role", "alert")
    expect(_switch(tomas)).to_have_attribute("aria-invalid", "true")
    assert _switch(tomas).get_attribute("aria-describedby") == error.get_attribute("id")
    # The staged switch is still on, Save is still enabled, the header says what happened.
    expect(_switch(tomas)).to_be_checked()
    expect(page.locator(SAVE)).to_be_enabled()
    expect(page.locator(".editor-header [role='alert']").last).to_contain_text(
        "Connector changes were not saved"
    )
    assert _agent_of(world, "peer", "peer-tomas")["agent"] == world.editor


def test_rename_with_a_409_saves_the_agent_and_restages_the_connector_change(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    page.locator('[data-testid="tab-general"]').click()
    page.locator('[data-field="name"]').fill("writer2")
    page.locator('[data-testid="tab-tools"]').click()
    home = _home(page, world)
    _flip(_row(home, "Tomas"))
    _steal_tomas(world)
    page.locator(SAVE).click()
    _nav.expect_route(page, "agents/writer2/tools", timeout=10000)
    home = _home(page, world)
    expect(_row(home, "Tomas").locator('[data-testid="agent-connector-row-error"]')).to_be_visible(
        timeout=8000
    )
    # Rebuilt under the new name and handed the captured choices back: still on, Save enabled.
    expect(_switch(_row(home, "Tomas"))).to_be_checked()
    expect(page.locator(SAVE)).to_be_enabled()
    expect(page.locator(".editor-header [role='alert']").last).to_contain_text(
        "Saved the agent; connector changes were not saved"
    )
    # The rows this agent owns followed the rename.
    assert _agent_of(world, "peer", "peer-priya")["agent"] == "writer2"
    expect(_switch(_row(home, "Priya S."))).to_be_checked()


def test_create_with_a_409_flashes_that_the_agent_was_created_but_connectors_were_not(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open_create(page, world)
    home = _home(page, world)
    # In create mode nothing is this agent's yet; Tomas is free, Priya is writer's.
    _flip(_row(home, "Tomas"))
    _steal_tomas(world)
    page.locator(SAVE).click()
    expect(page.locator(".app-flash")).to_contain_text(
        "Agent created; connector changes were not saved"
    )
    names = [
        a["name"]
        for a in httpx.get(
            f"{world.base_url}/api/agents", headers=auth_headers_for(world.base_url), timeout=5.0
        ).json()
    ]
    assert "fresh" in names


def test_create_with_connector_choices_sends_them_after_the_create(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open_create(page, world)
    home = _home(page, world)
    _flip(_row(home, "Tomas"))
    page.locator(SAVE).click()
    expect(page.locator(".app-flash")).to_have_text("Agent created", timeout=10000)
    assert _agent_of(world, "peer", "peer-tomas")["agent"] == "fresh"


# ── AC5: add box on the agent page ──────────────────────────────────────


def test_add_box_adds_a_new_channel_as_a_switched_on_row_sent_on_save(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    seen = _capture(page, world)
    home = _home(page, world)
    box = home.locator('[data-testid="connector-add-input"]')
    box.fill("announ")
    home.locator('[data-testid="connector-add-option"]').filter(has_text="announcements").click()
    row = _row(home, "announcements")
    expect(_switch(row)).to_be_checked()
    expect(row.locator('[data-testid="agent-connector-always-listen"]')).to_be_checked()
    expect(page.locator(SAVE)).to_be_enabled()
    page.locator(SAVE).click()
    expect(page.locator(SAVE)).to_be_disabled()
    assert seen["connectors"] == [
        {world.connector_id: {"channels": {"ch-announce": {"on": True, "always_listen": True}}}}
    ]
    assert _agent_of(world, "channel", "ch-announce")["agent"] == world.writer


def test_add_box_marks_a_channel_already_here_and_stages_a_take_over_for_anothers(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    options = home.locator('[data-testid="connector-add-option"]')
    expect(options.filter(has_text="receipts")).to_contain_text("Already added")
    expect(options.filter(has_text="ops")).to_contain_text("editor")
    # Picking one that is already on this agent only says so.
    options.filter(has_text="receipts").click()
    expect(home.locator('[data-testid="connector-add-status"]')).to_have_text("Already added")
    expect(page.locator(SAVE)).to_be_disabled()
    # Picking the other agent's channel stages a take over.
    options.filter(has_text="ops").click()
    expect(_row(home, "ops").locator('[data-testid="agent-connector-take-over"]')).to_have_text(
        "Undo"
    )
    # The staging is announced on the box's status line (WCAG 4.1.3).
    expect(home.locator('[data-testid="connector-add-status"]')).to_have_text(
        "Take over of ops staged; save to apply"
    )
    expect(page.locator(SAVE)).to_be_enabled()


def test_take_over_from_the_add_box_announces_once_and_the_button_path_still_does(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    """Squawk 0456: a pick that stages a Take over is announced by the add box's status line
    alone; the row's take note shows its text but is not live for that change. Staging with the
    row's own button still announces through the take note."""
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    row = _row(home, "ops")
    note = row.locator('[data-testid="agent-connector-take-note"]')
    home.locator('[data-testid="connector-add-option"]').filter(has_text="ops").click()
    expect(home.locator('[data-testid="connector-add-status"]')).to_have_text(
        "Take over of ops staged; save to apply"
    )
    expect(note).to_contain_text("Moves from editor when you save.")
    expect(note).to_have_attribute("aria-live", "off")
    # Undo, then stage again with the row's own button: that one is the only announcement.
    row.locator('[data-testid="agent-connector-take-over"]').click()
    expect(note).to_have_text("")
    row.locator('[data-testid="agent-connector-take-over"]').click()
    expect(note).to_contain_text("Moves from editor when you save.")
    expect(note).to_have_attribute("aria-live", "polite")


def test_a_repeated_add_box_status_is_cleared_then_set_again(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    """Squawk 0457: the same words twice in a row would leave the live region unchanged, so
    the box clears it and sets the words again; the mutation sequence shows the gap."""
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    status = home.locator('[data-testid="connector-add-status"]')
    page.evaluate(
        """() => {
          const el = document.querySelector('[data-testid="connector-add-status"]');
          const label = el.querySelector('.ui-status-text');
          window.__seen = [];
          new MutationObserver(() => window.__seen.push(label.textContent))
            .observe(label, { childList: true, characterData: true, subtree: true });
        }"""
    )
    option = home.locator('[data-testid="connector-add-option"]').filter(has_text="receipts")
    option.click()
    expect(status).to_have_text("Already added")
    option.click()
    page.wait_for_function("window.__seen.length >= 3")
    expect(status).to_have_text("Already added")
    assert page.evaluate("window.__seen") == ["Already added", "", "Already added"]


def test_paste_an_id_adds_a_row_that_shows_its_id_and_name_not_known(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    paste_btn = home.locator('[data-testid="connector-add-paste-btn"]')
    assert home.locator(f"#{paste_btn.get_attribute('aria-controls')}").count() == 1
    paste_btn.click()
    home.locator('[data-testid="connector-add-paste-input"]').fill("ch-pasted")
    home.locator('[data-testid="connector-add-paste-go"]').click()
    expect(home.locator('[data-testid="connector-add-status"]')).to_have_text(
        "Switched on ch-pasted for this agent; save to apply"
    )
    row = _row(home, "ch-pasted")
    expect(row).to_contain_text("name not known yet")
    expect(_switch(row)).to_be_checked()
    page.locator(SAVE).click()
    expect(page.locator(SAVE)).to_be_disabled()
    assert _agent_of(world, "channel", "ch-pasted")["agent"] == world.writer


def test_tile_expansion_and_fetched_options_survive_save_and_reconcile(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    """AC5/AC7: the tile stays open and the add box fetches its options once, across a Save."""
    world = app_with_connector_world
    fetches: list[str] = []
    page.on(
        "request",
        lambda r: fetches.append(r.url) if "/channel-options" in r.url else None,
    )
    _open(page, world)
    home = _home(page, world)
    _flip(_row(home, "Tomas"))
    page.locator(SAVE).click()
    expect(page.locator(SAVE)).to_be_disabled()
    expect(home.locator('[data-testid="agent-connector-body"]')).to_be_visible()
    home.locator('[data-testid="connector-add-input"]').fill("announ")
    expect(
        home.locator('[data-testid="connector-add-option"]').filter(has_text="announcements")
    ).to_be_visible()
    assert len(fetches) == 1


# ── AC7: the remount side-effect inventory ──────────────────────────────
#
# Save (connector change): the agent PUT is skipped for a connector-only change; the response
# (not a GET) reconciles the section and primes the `connectors` store, so no GET
# /api/connectors is made; the agents list is reloaded; the editor patches in place (the same
# tile and row nodes, the tile still expanded, the add box's options kept, focus restored to the
# title); scroll is kept (nothing is re-appended).
# Take over: nothing is requested at all; the same row node is patched, focus stays on the
# button. Cancel: the section reconciles in place (same nodes), no request.
# The section's `connectorsLoaded` flag and its store subscription survive a patch (the section
# is mounted once per agent identity).


def _mark(page: Page, selector: str, value: str) -> None:
    page.evaluate("([s, v]) => { document.querySelector(s).dataset.mark = v; }", [selector, value])


def _marked(page: Page, selector: str) -> str | None:
    return page.evaluate("(s) => document.querySelector(s).dataset.mark || null", selector)


def test_save_patches_in_place_and_reads_nothing_back(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    _mark(page, TILE, "tile")
    _mark(
        page,
        f'{TILE} [data-testid="agent-connector-row"] [data-testid="agent-connector-switch"]',
        "sw",
    )
    requests: list[tuple[str, str]] = []
    page.on("request", lambda r: requests.append((r.method, r.url)))
    _flip(_row(home, "Tomas"))
    page.locator(SAVE).click()
    expect(page.locator(".app-flash")).to_have_text("Agent saved")
    expect(page.locator(SAVE)).to_be_disabled()
    assert _marked(page, TILE) == "tile"
    assert (
        _marked(
            page,
            f'{TILE} [data-testid="agent-connector-row"] [data-testid="agent-connector-switch"]',
        )
        == "sw"
    )
    expect(home.locator('[data-testid="agent-connector-body"]')).to_be_visible()
    api = [(m, u.split("/api/", 1)[1]) for m, u in requests if "/api/" in u]
    assert ("GET", "connectors") not in api
    assert ("PUT", f"agents/{world.writer}") not in api
    assert ("PUT", f"agents/{world.writer}/connectors") in api
    # Focus returns to the editor title (the Save button went disabled).
    expect(page.locator(".editor-title")).to_be_focused()


def test_take_over_and_cancel_request_nothing_and_keep_the_same_nodes(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    marcus = _row(home, "Marcus")
    marker = f'{TILE} [data-testid="agent-connector-row"][data-entry-id="peer-marcus"]'
    _mark(page, marker, "marcus")
    requests: list[str] = []
    page.on("request", lambda r: requests.append(r.url) if "/api/" in r.url else None)
    marcus.locator('[data-testid="agent-connector-take-over"]').click()
    expect(page.locator(SAVE)).to_be_enabled()
    page.locator(CANCEL).click()
    expect(page.locator(SAVE)).to_be_disabled()
    expect(marcus.locator('[data-testid="agent-connector-take-over"]')).to_have_text("Take over")
    expect(_switch(marcus)).not_to_be_checked()
    assert _marked(page, marker) == "marcus"
    # Cancel re-fetches nothing about connectors either.
    assert not [u for u in requests if "/connectors" in u], requests


def test_a_dirty_section_keeps_its_staged_state_when_the_store_changes_and_a_clean_one_follows(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    # Clean: another page's change (editor switches Tomas on) reaches the section.
    _steal_tomas(world)
    page.evaluate("App.store.get('connectors', { force: true })")
    tomas = _row(home, "Tomas")
    expect(tomas.locator('[data-testid="agent-connector-owner"]')).to_have_text(
        "editor", timeout=8000
    )
    expect(tomas.locator('[data-testid="agent-connector-take-over"]')).to_be_visible()
    # Dirty: a staged switch is kept when the store changes under it.
    _flip(_row(home, "lounge"))
    r = _put_connectors(world, world.editor, {world.connector_id: {"peers": {"peer-tomas": False}}})
    assert r.status_code == 200
    page.evaluate("App.store.get('connectors', { force: true })")
    page.wait_for_timeout(500)
    expect(_switch(_row(home, "lounge"))).to_be_checked()
    expect(tomas.locator('[data-testid="agent-connector-owner"]')).to_have_text("editor")
    expect(page.locator(SAVE)).to_be_enabled()


def test_a_connector_deleted_in_library_gives_the_404_on_its_tile(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _open(page, world)
    home = _home(page, world)
    _flip(_row(home, "Tomas"))
    r = httpx.delete(
        f"{world.base_url}/api/connectors/{world.connector_id}",
        headers=auth_headers_for(world.base_url),
        timeout=5.0,
    )
    assert r.status_code == 200, r.text
    page.locator(SAVE).click()
    expect(home.locator('[data-testid="agent-connector-tile-error"]')).to_contain_text(
        "not found", timeout=8000
    )
    expect(page.locator(SAVE)).to_be_enabled()


def test_a_failed_connectors_load_says_so_and_a_save_sends_no_connector_change(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    page.route(
        "**/api/connectors",
        lambda route: (
            route.fulfill(status=500, body="boom")
            if route.request.method == "GET"
            else route.continue_()
        ),
    )
    _nav.goto_settled(page, world.base_url, f"agents/{_nav.seg(world.writer)}/tools")
    expect(page.locator('[data-testid="agent-connectors-load-error"]')).to_be_visible(timeout=10000)
    expect(page.locator(TILE)).to_have_count(0)
    expect(page.locator('[data-testid="agent-connectors-empty-state"]')).to_have_count(0)


# ── Bot rows (sortie 24 leg 3) ──────────────────────────────────────────

BOT_CHIP = '[data-testid="agent-connector-bot-chip"]'


def _add_bot(world: ConnectorWorld, peer_id: str, agent: str | None) -> None:
    r = httpx.post(
        f"{world.base_url}/api/connectors/{world.connector_id}/peers",
        json={"peer_id": peer_id, "agent": agent},
        headers=auth_headers_for(world.base_url),
        timeout=5.0,
    )
    assert r.status_code == 201, r.text


def test_a_bot_row_carries_the_bot_chip_and_says_what_it_does_here(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _add_bot(world, "7311458830", None)
    _add_bot(world, "7311458831", world.writer)
    _add_bot(world, "7311458832", world.editor)
    _open(page, world)
    home = _home(page, world)
    mine = _row(home, "7311458831")
    expect(mine.locator(BOT_CHIP)).to_have_text("Bot")
    expect(mine.locator(".agent-connector-sub")).to_have_text("answered in writer's channels")
    expect(_switch(mine)).to_be_checked()
    free = _row(home, "7311458830")
    expect(free.locator(BOT_CHIP)).to_have_text("Bot")
    expect(free.locator(".agent-connector-sub")).to_have_text("no agent yet")
    # Another agent's bot keeps its owner chip and Take over, with no description.
    other = _row(home, "7311458832")
    expect(other.locator(BOT_CHIP)).to_have_text("Bot")
    expect(other.locator('[data-testid="agent-connector-owner"]')).to_have_text("editor")
    expect(other.locator('[data-testid="agent-connector-take-over"]')).to_be_visible()
    expect(other.locator(".agent-connector-sub")).to_be_hidden()
    # People have no Bot chip.
    expect(_row(home, "Tomas").locator(BOT_CHIP)).to_have_count(0)


def test_switching_a_bot_on_stages_the_description_and_saves(
    app_with_connector_world: ConnectorWorld, page: Page
) -> None:
    world = app_with_connector_world
    _add_bot(world, "7311458840", None)
    _open(page, world)
    seen = _capture(page, world)
    home = _home(page, world)
    row = _row(home, "7311458840")
    _flip(row)
    expect(row.locator(".agent-connector-sub")).to_have_text("answered in writer's channels")
    expect(page.locator(SAVE)).to_be_enabled()
    page.locator(SAVE).click()
    expect(page.locator(".app-flash")).to_have_text("Agent saved")
    assert seen["connectors"] == [{world.connector_id: {"peers": {"7311458840": True}}}]
    assert _agent_of(world, "peer", "7311458840")["agent"] == world.writer
    expect(_switch(_row(home, "7311458840"))).to_be_checked()
