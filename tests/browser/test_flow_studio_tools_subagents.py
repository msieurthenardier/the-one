"""The agent editor's Tools-tab Sub-agents section (M41 F1 L3, DD15; mockup 4B).

A switch ("Let this agent start sub-agents") and a limit field ("Running at once"), staged in
the section and sent by the editor's Save through ``PUT /api/agents/{name}/subagents``: only
the keys that differ from the stored values, after the agent's own request, never in the agent
PUT body; a create sends both in its POST (sortie 37). Lane ``agent-tabs`` (the
``test_flow_studio_tools_*`` glob). The flows are state transitions: save and reload, Cancel and
refusals, a server refusal, create and rename, and the accessibility pass.
"""

from __future__ import annotations

import json
import urllib.parse

import httpx
import pytest
from browser import _chats, _drawer, _nav
from browser._a11y_resolvers import assert_controls_labelled_and_described
from browser._credential_registry import auth_headers_for
from browser.seeders import SeededApp
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

SAVE = '[data-testid="save-agent-btn"]'
CANCEL = '[data-testid="cancel-agent-btn"]'
SECTION = '[data-testid="agent-tools-subagents-section"]'
TOGGLE = '[data-testid="agent-subagents-toggle"]'
LIMIT = '[data-testid="agent-subagents-limit"]'
DRAWER_USES = '[data-testid="chat-drawer-uses"]'
ALERT = ".editor-header [role='alert']"
BAD_LIMIT = "Enter a whole number from 1 to 20."


@pytest.fixture
def app_with_agent(app_with_agent: SeededApp) -> SeededApp:
    """The seeded agent with sub-agents switched off (a created agent has them on): these
    flows start from off and turn the switch on."""
    base, agent = app_with_agent.base_url, app_with_agent.agent_name
    r = httpx.put(
        f"{base}/api/agents/{urllib.parse.quote(agent or '')}/subagents",
        json={"enabled": False},
        headers=auth_headers_for(base),
        timeout=5.0,
    )
    assert r.status_code == 200, r.text
    return app_with_agent


def _stored(base: str, name: str) -> dict:
    r = httpx.get(
        f"{base}/api/agents/{urllib.parse.quote(name)}",
        headers=auth_headers_for(base),
        timeout=5.0,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    return {
        "enabled": body["subagents_enabled"],
        "limit": body["subagents_limit"],
        "description": body["description"],
    }


def _capture(page: Page, agent: str) -> dict[str, list]:
    """Every PUT to the agent route and to its sub-agents route (bodies, in order)."""
    seen: dict[str, list] = {"agent": [], "subagents": []}

    def on_agent(route) -> None:  # noqa: ANN001
        if route.request.method == "PUT":
            seen["agent"].append(route.request.post_data_json)
        route.continue_()

    def on_subagents(route) -> None:  # noqa: ANN001
        if route.request.method == "PUT":
            seen["subagents"].append(route.request.post_data_json)
        route.continue_()

    page.route(f"**/api/agents/{agent}", on_agent)
    page.route(f"**/api/agents/{agent}/subagents", on_subagents)
    return seen


def _refuse_limit(page: Page, agent: str) -> None:
    """Answer the sub-agents PUT with a 422 on ``limit`` (pydantic's raw message)."""
    page.route(
        f"**/api/agents/{agent}/subagents",
        lambda route: (
            route.fulfill(
                status=422,
                content_type="application/json",
                body=json.dumps(
                    {
                        "detail": [
                            {
                                "type": "less_than_equal",
                                "loc": ["body", "limit"],
                                "msg": "Input should be less than or equal to 20",
                                "input": 9,
                            }
                        ]
                    }
                ),
            )
            if route.request.method == "PUT"
            else route.continue_()
        ),
    )


def _open(page: Page, base: str, agent: str) -> None:
    _nav.goto_settled(page, base, f"agents/{_nav.seg(agent)}/tools")
    expect(page.locator(SECTION)).to_be_visible(timeout=10000)
    expect(page.locator(SAVE)).to_be_disabled()


def _flip(page: Page) -> None:
    """Click the switch's label (the native input is visually hidden)."""
    page.locator(TOGGLE).locator("xpath=ancestor::label").click()


def _active_testid(page: Page) -> str | None:
    return page.evaluate("document.activeElement && document.activeElement.dataset.testid")


def test_stage_save_reload_and_the_limit_alone(app_with_agent: SeededApp, page: Page) -> None:
    base, agent = app_with_agent.base_url, app_with_agent.agent_name
    assert agent is not None
    _open(page, base, agent)
    seen = _capture(page, agent)

    # [stored off]: the fifth section sits between Secrets and MCP servers.
    titles = page.locator("#agent-tab-panel-tools h2.section-title").evaluate_all(
        "els => els.map(e => e.textContent)"
    )
    assert titles == ["Secrets", "Sub-agents", "MCP servers", "Connectors", "Built-in tools"]
    expect(page.locator(TOGGLE)).not_to_be_checked()
    expect(page.locator(TOGGLE)).to_have_accessible_name("Let this agent start sub-agents")
    expect(page.locator(LIMIT)).to_have_value("5")
    expect(page.locator(LIMIT)).to_be_disabled()
    expect(page.locator(SECTION)).to_contain_text("More than this wait their turn. 1 to 20.")
    # Neither control is part of the agent form's value walk.
    assert page.locator(f"{TOGGLE}[data-field], {LIMIT}[data-field]").count() == 0

    # [stored off] -> [staged]: the switch enables the field and Save; the field keeps its value.
    _flip(page)
    expect(page.locator(TOGGLE)).to_be_checked()
    expect(page.locator(LIMIT)).to_be_enabled()
    expect(page.locator(SAVE)).to_be_enabled()
    # Putting both back to the stored values disables Save again.
    page.locator(LIMIT).fill("3")
    page.locator(LIMIT).fill("5")
    _flip(page)
    expect(page.locator(SAVE)).to_be_disabled()
    expect(page.locator(LIMIT)).to_have_value("5")
    expect(page.locator(LIMIT)).to_be_disabled()

    # [staged] -> [saved]: one sub-agents PUT with both keys, no agent PUT.
    _flip(page)
    page.locator(LIMIT).fill("3")
    page.locator(SAVE).click()
    expect(page.locator(".app-flash")).to_have_text("Agent saved", timeout=10000)
    expect(page.locator(SAVE)).to_be_disabled()
    assert seen["subagents"] == [{"enabled": True, "limit": 3}]
    assert seen["agent"] == []
    expect(page.locator(TOGGLE)).to_be_checked()
    expect(page.locator(LIMIT)).to_have_value("3")
    stored = _stored(base, agent)
    assert (stored["enabled"], stored["limit"]) == (True, 3)

    # [saved] -> [chat drawer], no page reload: the drawer's Sub-agents line shows the saved
    # setting (HAT change 1); the agent row was refetched after the Save.
    page.set_viewport_size({"width": 1440, "height": 900})
    _nav.open_destination(page, "chats")
    _chats.start_chat(page, agent)
    expect(page.locator(f'{DRAWER_USES} [data-group="subagents"] p')).to_have_text(
        "On · up to 3 at once", timeout=8000
    )

    # [saved] -> [reloaded]: the saved values are shown.
    _open(page, base, agent)
    expect(page.locator(TOGGLE)).to_be_checked()
    expect(page.locator(LIMIT)).to_have_value("3")

    # The limit alone: only that key is sent.
    seen = _capture(page, agent)
    page.locator(LIMIT).fill("4")
    page.locator(SAVE).click()
    expect(page.locator(SAVE)).to_be_disabled(timeout=10000)
    assert seen["subagents"] == [{"limit": 4}]
    assert seen["agent"] == []

    # Switch off with the limit changed while on: both keys, since the disabled field keeps it.
    page.locator(LIMIT).fill("9")
    _flip(page)
    expect(page.locator(LIMIT)).to_be_disabled()
    expect(page.locator(LIMIT)).to_have_value("9")
    page.locator(SAVE).click()
    expect(page.locator(SAVE)).to_be_disabled(timeout=10000)
    assert seen["subagents"][-1] == {"enabled": False, "limit": 9}
    stored = _stored(base, agent)
    assert (stored["enabled"], stored["limit"]) == (False, 9)


def test_cancel_and_the_client_side_refusal(app_with_agent: SeededApp, page: Page) -> None:
    base, agent = app_with_agent.base_url, app_with_agent.agent_name
    assert agent is not None
    _open(page, base, agent)
    seen = _capture(page, agent)

    # [staged] -> [cancelled]: stored values, Save disabled.
    _flip(page)
    page.locator(LIMIT).fill("8")
    expect(page.locator(SAVE)).to_be_enabled()
    page.locator(CANCEL).click()
    expect(page.locator(TOGGLE)).not_to_be_checked()
    expect(page.locator(LIMIT)).to_have_value("5")
    expect(page.locator(LIMIT)).to_be_disabled()
    expect(page.locator(SAVE)).to_be_disabled()

    # [bad limit]: empty, then out of range, then not a whole number: each stops the Save.
    _flip(page)
    for bad in ("", "21", "0", "5.5"):
        page.locator(LIMIT).fill(bad)
        expect(page.locator(SAVE)).to_be_enabled()
        page.locator(SAVE).click()
        error = page.locator(SECTION).locator('[role="alert"]')
        expect(error).to_have_text(BAD_LIMIT)
        expect(page.locator(LIMIT)).to_be_focused()
        expect(page.locator(SAVE)).to_be_enabled()
    # A valid value clears the message as it is typed.
    page.locator(LIMIT).fill("7")
    expect(page.locator(SECTION).locator('[role="alert"]')).to_have_count(0)

    # [switch off with a bad limit]: the last valid value comes back and the error clears.
    page.locator(LIMIT).fill("99")
    page.locator(SAVE).click()
    expect(page.locator(SECTION).locator('[role="alert"]')).to_have_text(BAD_LIMIT)
    _flip(page)
    expect(page.locator(LIMIT)).to_have_value("7")
    expect(page.locator(SECTION).locator('[role="alert"]')).to_have_count(0)
    expect(page.locator(LIMIT)).to_be_disabled()
    assert seen["subagents"] == [] and seen["agent"] == []


def test_a_server_refusal_keeps_the_agent_saved_and_the_change_staged(
    app_with_agent: SeededApp, page: Page
) -> None:
    base, agent = app_with_agent.base_url, app_with_agent.agent_name
    assert agent is not None
    _open(page, base, agent)
    seen = _capture(page, agent)
    _refuse_limit(page, agent)

    page.locator('[data-testid="tab-general"]').click()
    page.locator('[data-field="description"]').fill("changed by the test")
    page.locator('[data-testid="tab-tools"]').click()
    _flip(page)
    page.locator(LIMIT).fill("9")
    page.locator(SAVE).click()

    # The agent's own fields saved; the refusal is in plain words on the field and the editor.
    expect(page.locator(ALERT).last).to_contain_text(
        "Saved the agent; sub-agent settings were not saved: Must be at most 20", timeout=10000
    )
    expect(page.locator(SECTION).locator('[role="alert"]')).to_have_text("Must be at most 20")
    # Focus is on the refused field once the focus-after timer has had its turn (WCAG 3.3.1).
    page.wait_for_timeout(300)
    expect(page.locator(LIMIT)).to_be_focused()
    assert len(seen["agent"]) == 1
    assert "subagents_enabled" not in seen["agent"][0]
    assert "subagents_limit" not in seen["agent"][0]
    assert _stored(base, agent)["description"] == "changed by the test"
    assert _stored(base, agent)["enabled"] is False
    # The staged change stays and Save stays enabled.
    expect(page.locator(TOGGLE)).to_be_checked()
    expect(page.locator(LIMIT)).to_have_value("9")
    expect(page.locator(SAVE)).to_be_enabled()

    # A patch (the form is clean now, the section is not) keeps the staged change; the retry
    # goes through and only the sub-agent half is sent (the form is unchanged).
    page.unroute(f"**/api/agents/{agent}/subagents")
    seen = _capture(page, agent)
    page.locator(SAVE).click()
    expect(page.locator(".app-flash")).to_have_text("Agent saved", timeout=10000)
    expect(page.locator(SAVE)).to_be_disabled()
    assert seen["agent"] == []
    assert seen["subagents"] == [{"enabled": True, "limit": 9}]
    stored = _stored(base, agent)
    assert (stored["enabled"], stored["limit"]) == (True, 9)


def _record_creates(page: Page) -> tuple[list[dict], list[str]]:
    """Every POST body to ``/api/agents`` and every request to a sub-agents route."""
    posted: list[dict] = []
    puts: list[str] = []
    page.route(
        "**/api/agents",
        lambda route: (
            posted.append(route.request.post_data_json) if route.request.method == "POST" else None,
            route.continue_(),
        ),
    )
    page.route(
        "**/api/agents/*/subagents",
        lambda route: (puts.append(route.request.method), route.continue_()),
    )
    return posted, puts


def _new_form(page: Page, base: str, name: str) -> None:
    _nav.goto_settled(page, base, "agents/~new")
    page.locator('[data-field="name"]').fill(name)
    page.locator('[data-testid="tab-tools"]').click()


def test_the_new_form_starts_on_and_one_create_carries_the_choice(
    app_with_agent: SeededApp, page: Page
) -> None:
    base = app_with_agent.base_url
    posted, puts = _record_creates(page)

    # [new form, untouched]: on, 5, enabled; leaving asks nothing.
    _nav.goto_settled(page, base, "agents/~new")
    page.locator('[data-testid="tab-tools"]').click()
    expect(page.locator(TOGGLE)).to_be_checked()
    expect(page.locator(LIMIT)).to_have_value("5")
    expect(page.locator(LIMIT)).to_be_enabled()
    expect(page.locator(SAVE)).to_be_disabled()
    page.locator('[data-testid="editor-breadcrumb-link"]').click()
    expect(page.locator(SECTION)).to_have_count(0, timeout=8000)
    expect(page.locator(_drawer.STAY)).to_have_count(0)

    # [switched off] -> [created]: one POST with both values, no PUT, stored off; the section is
    # clean and leaving asks nothing.
    _new_form(page, base, "quiet")
    page.locator(LIMIT).fill("2")
    _flip(page)
    page.locator(SAVE).click()
    expect(page.locator(".app-flash")).to_have_text("Agent created", timeout=10000)
    assert len(posted) == 1
    assert posted[0]["subagents_enabled"] is False and posted[0]["subagents_limit"] == 2
    stored = _stored(base, "quiet")
    assert (stored["enabled"], stored["limit"]) == (False, 2)
    _nav.expect_route(page, "agents/quiet/general", timeout=10000)
    page.locator('[data-testid="tab-tools"]').click()
    expect(page.locator(TOGGLE)).not_to_be_checked()
    expect(page.locator(LIMIT)).to_have_value("2")
    expect(page.locator(SAVE)).to_be_disabled()
    page.locator('[data-testid="editor-breadcrumb-link"]').click()
    expect(page.locator(SECTION)).to_have_count(0, timeout=8000)
    expect(page.locator(_drawer.STAY)).to_have_count(0)

    # [untouched choice]: both values are sent all the same.
    _new_form(page, base, "loud")
    page.locator(SAVE).click()
    expect(page.locator(".app-flash")).to_have_text("Agent created", timeout=10000)
    assert posted[1]["subagents_enabled"] is True and posted[1]["subagents_limit"] == 5
    assert _stored(base, "loud")["enabled"] is True
    assert puts == []


def test_a_create_that_lands_on_another_agent_leaves_its_section_alone(
    app_with_agent: SeededApp, page: Page
) -> None:
    base, agent = app_with_agent.base_url, app_with_agent.agent_name
    assert agent is not None
    held: list = []
    page.route(
        "**/api/agents",
        lambda route: held.append(route) if route.request.method == "POST" else route.continue_(),
    )
    _new_form(page, base, "late")
    page.locator(LIMIT).fill("11")
    page.locator(SAVE).click()
    _wait_held(page, held)
    _nav.set_route(page, f"agents/{_nav.seg(agent)}/tools")
    page.locator('[data-testid="modal-confirm-btn"]').click()
    expect(page.locator(TOGGLE)).not_to_be_checked(timeout=10000)
    held[0].continue_()
    # The created agent arrives in the list; the open agent's section keeps its own values.
    expect(page.locator('a[href*="agents/late"]').first).to_be_attached(timeout=10000)
    page.wait_for_timeout(300)
    expect(page.locator(TOGGLE)).not_to_be_checked()
    expect(page.locator(LIMIT)).to_have_value("5")
    expect(page.locator(SAVE)).to_be_disabled()

    # [a refusal that lands late]: no tab, field error or focus on the agent now open.
    held.clear()
    _new_form(page, base, "later")
    page.locator(SAVE).click()
    _wait_held(page, held)
    _nav.set_route(page, f"agents/{_nav.seg(agent)}/general")
    page.locator('[data-testid="modal-confirm-btn"]').click()
    expect(page.locator('[data-field="description"]')).to_be_visible(timeout=10000)
    detail = [{"type": "value_error", "loc": ["subagents_limit"], "msg": "Refused late."}]
    held[0].fulfill(
        status=422, content_type="application/json", body=json.dumps({"detail": detail})
    )
    expect(page.get_by_text("Refused late.").first).to_be_visible(timeout=10000)
    expect(page.locator('[data-testid="tab-general"]')).to_have_attribute("aria-selected", "true")
    expect(page.locator(SECTION).locator('[role="alert"]')).to_have_count(0)


def _wait_held(page: Page, held: list) -> None:
    """Wait for the request a route handler holds back."""
    for _ in range(250):
        if held:
            break
        page.wait_for_timeout(20)
    assert len(held) == 1


def test_a_save_that_lands_on_another_agent_leaves_its_editor_alone(
    app_with_agent: SeededApp, page: Page
) -> None:
    base, agent = app_with_agent.base_url, app_with_agent.agent_name
    assert agent is not None
    r = httpx.get(f"{base}/api/agents/{agent}", headers=auth_headers_for(base), timeout=5.0)
    other = {k: r.json()[k] for k in ("provider_config_id", "llm_model", "system_prompt")}
    r = httpx.post(
        f"{base}/api/agents",
        json={"name": "second", "subagents_enabled": False, **other},
        headers=auth_headers_for(base),
        timeout=5.0,
    )
    assert r.status_code == 201, r.text
    held: list = []
    page.route(
        f"**/api/agents/{agent}/subagents",
        lambda route: held.append(route) if route.request.method == "PUT" else route.continue_(),
    )
    _open(page, base, agent)
    _flip(page)
    page.locator(LIMIT).fill("11")
    page.locator(SAVE).click()
    _wait_held(page, held)
    _nav.set_route(page, "agents/second/tools")
    page.locator('[data-testid="modal-confirm-btn"]').click()
    expect(page.locator('[data-testid="editor-unsaved"]')).to_have_text("", timeout=10000)
    expect(page.locator(TOGGLE)).not_to_be_checked()
    held[0].continue_()
    expect(page.locator(".app-flash")).to_have_text("Agent saved", timeout=10000)
    # [the second agent's editor]: its own values, clean.
    expect(page.locator(TOGGLE)).not_to_be_checked()
    expect(page.locator(LIMIT)).to_have_value("5")
    expect(page.locator(SAVE)).to_be_disabled()
    # Its own Save writes itself, not the agent saved before.
    page.locator('[data-testid="tab-general"]').click()
    page.locator('[data-field="description"]').fill("mine")
    page.locator(SAVE).click()
    expect(page.locator(SAVE)).to_be_disabled(timeout=10000)
    assert _stored(base, "second")["description"] == "mine"
    assert _stored(base, agent)["description"] != "mine"
    assert _stored(base, agent)["limit"] == 11


def test_a_refused_create_shows_on_the_tools_tab_and_keeps_the_choices(
    app_with_agent: SeededApp, page: Page
) -> None:
    base = app_with_agent.base_url
    refuse = {"key": "subagents_limit"}

    def answer(route) -> None:  # noqa: ANN001
        if route.request.method != "POST":
            route.continue_()
            return
        detail = [{"type": "value_error", "loc": [refuse["key"]], "msg": "Refused by the test."}]
        route.fulfill(
            status=422, content_type="application/json", body=json.dumps({"detail": detail})
        )

    page.route("**/api/agents", answer)
    _new_form(page, base, "refused")
    page.locator(LIMIT).fill("8")
    page.locator('[data-testid="tab-general"]').click()
    page.locator(SAVE).click()

    # [refused limit]: the Tools tab, the message on the field, focus on it.
    expect(page.locator('[data-testid="tab-tools"]')).to_have_attribute("aria-selected", "true")
    expect(page.locator(SECTION).locator('[role="alert"]')).to_have_text("Refused by the test.")
    page.wait_for_timeout(300)
    expect(page.locator(LIMIT)).to_be_focused()
    expect(page.locator(LIMIT)).to_have_value("8")
    expect(page.locator(SAVE)).to_be_enabled()

    # [refused switch]: the Tools tab, the message in the editor's header.
    refuse["key"] = "subagents_enabled"
    page.locator(LIMIT).fill("9")
    page.locator('[data-testid="tab-general"]').click()
    page.locator(SAVE).click()
    expect(page.locator(ALERT).last).to_contain_text("Refused by the test.", timeout=8000)
    expect(page.locator('[data-testid="tab-tools"]')).to_have_attribute("aria-selected", "true")
    expect(page.locator(TOGGLE)).to_be_checked()
    expect(page.locator(LIMIT)).to_have_value("9")
    r = httpx.get(f"{base}/api/agents/refused", headers=auth_headers_for(base), timeout=5.0)
    assert r.status_code == 404


def test_a_stored_agent_without_the_key_reads_off(app_with_agent: SeededApp, page: Page) -> None:
    base, agent = app_with_agent.base_url, app_with_agent.agent_name
    assert agent is not None

    def strip(route) -> None:  # noqa: ANN001
        body = route.fetch().json()
        body.pop("subagents_enabled")
        body.pop("subagents_limit")
        route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

    page.route(f"**/api/agents/{agent}", strip)
    _nav.goto_settled(page, base, f"agents/{_nav.seg(agent)}/tools")
    expect(page.locator(TOGGLE)).not_to_be_checked(timeout=10000)
    expect(page.locator(LIMIT)).to_have_value("5")


def test_a_rename_with_a_staged_change(app_with_agent: SeededApp, page: Page) -> None:
    base, agent = app_with_agent.base_url, app_with_agent.agent_name
    assert agent is not None

    # [rename with a staged change, the PUT refused]: the remounted section holds the staged
    # change under the new name and Save is enabled.
    _open(page, base, agent)
    _refuse_limit(page, "renamed")
    page.locator('[data-testid="tab-general"]').click()
    page.locator('[data-field="name"]').fill("renamed")
    page.locator('[data-testid="tab-tools"]').click()
    _flip(page)
    page.locator(SAVE).click()
    _nav.expect_route(page, "agents/renamed/tools", timeout=10000)
    expect(page.locator(ALERT).last).to_contain_text(
        "Saved the agent; sub-agent settings were not saved", timeout=10000
    )
    expect(page.locator(TOGGLE)).to_be_checked()
    expect(page.locator(SAVE)).to_be_enabled()
    assert _stored(base, "renamed")["enabled"] is False

    # [rename again with the staged change, accepted]: the PUT goes to the new name.
    page.unroute("**/api/agents/renamed/subagents")
    seen = _capture(page, "renamed2")
    page.locator('[data-testid="tab-general"]').click()
    page.locator('[data-field="name"]').fill("renamed2")
    page.locator('[data-testid="tab-tools"]').click()
    page.locator(SAVE).click()
    _nav.expect_route(page, "agents/renamed2/tools", timeout=10000)
    expect(page.locator(SAVE)).to_be_disabled(timeout=10000)
    assert seen["subagents"] == [{"enabled": True}]
    expect(page.locator(TOGGLE)).to_be_checked()
    expect(page.locator(LIMIT)).to_have_value("5")
    assert _stored(base, "renamed2")["enabled"] is True


def test_accessibility_labels_keyboard_and_a_narrow_window(
    app_with_agent: SeededApp, page: Page
) -> None:
    base, agent = app_with_agent.base_url, app_with_agent.agent_name
    assert agent is not None
    _open(page, base, agent)

    # Labelled and described, with the field's error hidden and then shown.
    assert_controls_labelled_and_described(page, SECTION)
    _flip(page)
    page.locator(LIMIT).fill("")
    page.locator(SAVE).click()
    expect(page.locator(SECTION).locator('[role="alert"]')).to_have_text(BAD_LIMIT)
    assert_controls_labelled_and_described(page, SECTION)
    described = page.locator(LIMIT).get_attribute("aria-describedby") or ""
    tokens = described.split()
    assert len(tokens) == 2, described
    assert page.locator(f"#{tokens[0]}").inner_text() == "More than this wait their turn. 1 to 20."
    assert page.locator(f"#{tokens[1]}").inner_text() == BAD_LIMIT
    assert page.locator(f"#{tokens[1]}").get_attribute("role") == "alert"
    expect(page.locator(LIMIT)).to_have_attribute("aria-invalid", "true")
    toggle_described = page.locator(TOGGLE).get_attribute("aria-describedby") or ""
    assert (
        page.locator(f"#{toggle_described.split()[0]}")
        .inner_text()
        .startswith("A sub-agent is a short-lived worker")
    )
    expect(page.locator(TOGGLE)).to_have_attribute("role", "switch")

    # Keyboard only: Space toggles the switch; Tab reaches the field while it is enabled and
    # skips it while the switch is off.
    page.locator(TOGGLE).focus()
    page.keyboard.press("Space")
    expect(page.locator(TOGGLE)).not_to_be_checked()
    page.keyboard.press("Tab")
    assert _active_testid(page) != "agent-subagents-limit"
    page.locator(TOGGLE).focus()
    page.keyboard.press("Space")
    expect(page.locator(TOGGLE)).to_be_checked()
    page.keyboard.press("Tab")
    assert _active_testid(page) == "agent-subagents-limit"

    # A narrow window: no horizontal overflow, both controls visible.
    page.set_viewport_size({"width": 624, "height": 700})
    page.locator(SECTION).scroll_into_view_if_needed()
    expect(page.locator(TOGGLE).locator("xpath=ancestor::label")).to_be_visible()
    expect(page.locator(LIMIT)).to_be_visible()
    overflow = page.evaluate(
        "document.documentElement.scrollWidth - document.documentElement.clientWidth"
    )
    assert overflow <= 0, overflow
    section_box = page.locator(SECTION).bounding_box()
    assert section_box is not None and section_box["x"] + section_box["width"] <= 624
