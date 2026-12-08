"""Browser tests for the agent-editor Self-configuration tab (M21 F01 L02,
AC12).

Covers:
  1. Off-by-default rendering (status line + Enable button).
  2. Enabling from the tab creates the surface row and makes it appear on
     the Tools tab with a locked (checked+disabled) attach toggle plus
     editable per-tool checkboxes.
  3. Disabling from the tab removes the surface row from the Tools tab.
"""

from __future__ import annotations

import httpx
import pytest
from browser import _nav
from browser._credential_registry import auth_headers_for
from browser._self_config import ENABLE_SWITCH, click_switch
from playwright.sync_api import Page, expect


def _seed_agent(base_url: str, name: str) -> dict:
    r = httpx.post(
        f"{base_url}/api/agents",
        json={"name": name, "description": "self-configuration tab test agent"},
        timeout=5.0,
        headers=auth_headers_for(base_url),
    )
    assert r.status_code in (200, 201), f"seed agent failed: {r.status_code} {r.text}"
    return r.json()


def _navigate_to_self_configuration_tab(page: Page, base_url: str, agent_name: str) -> None:
    _nav.goto(page, base_url, f"agents/{_nav.seg(agent_name)}/self-configuration")
    expect(page.locator('[data-testid="tab-self-configuration"]')).to_have_attribute(
        "aria-selected", "true", timeout=8000
    )


@pytest.mark.browser
@pytest.mark.smoke
def test_tab_renders_disabled_by_default(app_clean: str, page: Page) -> None:
    _seed_agent(app_clean, "self-config-default-agent")
    _navigate_to_self_configuration_tab(page, app_clean, "self-config-default-agent")

    status = page.locator('[data-testid="self-configuration-status"]')
    expect(status).to_contain_text("disabled", timeout=8000)
    # HAT UX pass (M21 F02 L04): the enable/disable control is now a
    # switch checkbox (`App.ui.toggle`), not a button with "Enable"/"Disable"
    # text — assert the checked state instead.
    toggle = page.locator('[data-testid="self-configuration-toggle-btn"]')
    expect(toggle).not_to_be_checked()


@pytest.mark.browser
def test_enable_shows_no_row_on_tools_tab(app_clean: str, page: Page) -> None:
    _seed_agent(app_clean, "self-config-enable-agent")
    _navigate_to_self_configuration_tab(page, app_clean, "self-config-enable-agent")

    toggle = page.locator('[data-testid="self-configuration-toggle-btn"]')
    expect(toggle).not_to_be_checked(timeout=8000)
    click_switch(page, ENABLE_SWITCH)

    status = page.locator('[data-testid="self-configuration-status"]')
    expect(status).to_contain_text("enabled", timeout=8000)
    expect(toggle).to_be_checked()

    # Confirm server-side: exactly one streamable-http surface row, attached.
    agent = httpx.get(
        f"{app_clean}/api/agents/self-config-enable-agent",
        timeout=5.0,
        headers=auth_headers_for(app_clean),
    ).json()
    assert len(agent["mcp_source_ids"]) == 1
    source_id = agent["mcp_source_ids"][0]

    # Tools tab shows no tile for the surface (sortie 08): the Self-configuration
    # tab is the only control, and with no other MCP source the empty state shows.
    page.locator('[data-testid="tab-tools"]').click()
    expect(page.locator('[data-testid="tab-tools"]')).to_have_attribute(
        "aria-selected", "true", timeout=8000
    )
    expect(page.locator('[data-testid="mcp-empty-state"]')).to_be_visible(timeout=8000)
    expect(page.locator(f'[data-source-id="{source_id}"]')).to_have_count(0)
    expect(page.locator(f'[data-testid="mcp-source-toggle-{source_id}"]')).to_have_count(0)


@pytest.mark.browser
def test_disable_removes_row_from_mcps_tab(app_clean: str, page: Page) -> None:
    _seed_agent(app_clean, "self-config-disable-agent")
    _navigate_to_self_configuration_tab(page, app_clean, "self-config-disable-agent")

    toggle = page.locator('[data-testid="self-configuration-toggle-btn"]')
    expect(toggle).not_to_be_checked(timeout=8000)
    click_switch(page, ENABLE_SWITCH)
    expect(toggle).to_be_checked(timeout=8000)

    click_switch(page, ENABLE_SWITCH)
    status = page.locator('[data-testid="self-configuration-status"]')
    expect(status).to_contain_text("disabled", timeout=8000)
    expect(toggle).not_to_be_checked()

    page.locator('[data-testid="tab-tools"]').click()
    expect(page.locator('[data-testid="tab-tools"]')).to_have_attribute(
        "aria-selected", "true", timeout=8000
    )
    expect(page.locator('[data-testid="mcp-empty-state"]')).to_be_visible(timeout=8000)

    agent = httpx.get(
        f"{app_clean}/api/agents/self-config-disable-agent",
        timeout=5.0,
        headers=auth_headers_for(app_clean),
    ).json()
    assert agent["mcp_source_ids"] == []
