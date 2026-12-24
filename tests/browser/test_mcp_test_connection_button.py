"""Browser tests for what a connection check puts in the Server and Tools sections of the MCP
server editor: the announced capabilities and each tool's input schema.

The Reconnect button itself is in ``test_flow_studio_mcp_editor_status.py`` (it replaced the
Test button this file is named after, sortie 36).

``page.route()`` answers ``/api/mcp-sources/{id}/test/connect`` with a synthetic payload, so the
page renders without a real MCP server.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from browser import _nav
from browser._mcp_editor import _OK_TOOLS, _RECONNECT, _seed_http
from playwright.sync_api import Page, expect


@pytest.mark.browser
def test_capability_flags_render_for_announced_capabilities(
    app_with_data_dir: tuple[str, Path], page: Page
) -> None:
    """The "Offers" fact lists only the announced (non-null) capabilities.

    The API drops an operator-supplied ``_cache`` on a save, so the cache is seeded the way
    /test/connect persists it: straight into the source row.
    """
    app_clean, data_dir = app_with_data_dir
    sid = _seed_http(app_clean, "polish-cap-source")
    cache = {
        "tools": [],
        "server_info": {"name": "cap-server", "version": "1.2.3"},
        "capabilities": {
            "tools": {},
            "resources": {},
            "prompts": None,
            "logging": None,
            "completions": None,
            "tasks": None,
        },
    }
    conn = sqlite3.connect(str(data_dir / "the-one.db"))
    try:
        row = conn.execute("SELECT config FROM mcp_sources WHERE id = ?", (sid,)).fetchone()
        config = json.loads(row[0])
        config["_cache"] = cache
        conn.execute("UPDATE mcp_sources SET config = ? WHERE id = ?", (json.dumps(config), sid))
        conn.commit()
    finally:
        conn.close()

    _nav.goto_settled(page, app_clean, f"library/mcp/{_nav.seg(sid)}")
    section = page.locator('[data-testid="mcp-server-info-section"]')
    expect(section).to_be_visible(timeout=8000)
    offers = section.locator('[data-testid="mcp-server-offers"] dd')
    expect(offers).to_have_text("Tools, Resources")


def _reconnect_with_tool(page: Page, base: str, name: str, schema: dict):
    """Reconnect to a server that answers one tool with *schema*, and open that tool."""
    sid = _seed_http(base, name)
    tool = {"name": "echo", "description": "echo back", "input_schema": schema}
    page.route(
        f"**/api/mcp-sources/{sid}/test/connect",
        lambda route: route.fulfill(json={**_OK_TOOLS, "tools": [tool]}),
    )
    _nav.goto_settled(page, base, f"library/mcp/{_nav.seg(sid)}")
    page.locator(_RECONNECT).click(timeout=8000)
    item = page.locator('[data-testid="mcp-tool-item"]')
    expect(item).to_have_count(1, timeout=8000)
    item.locator("summary").click()
    return item


@pytest.mark.browser
def test_input_schema_renders_pretty_json_in_tool_body(app_clean: str, page: Page) -> None:
    schema = {"type": "object", "properties": {"x": {"type": "string"}}}
    _reconnect_with_tool(page, app_clean, "polish-schema-source", schema)
    pre = page.locator('[data-testid="mcp-tool-schema"]')
    expect(pre).to_be_visible(timeout=4000)
    expect(pre).to_have_text(json.dumps(schema, indent=2))


@pytest.mark.browser
def test_empty_input_schema_does_not_render_schema_details(app_clean: str, page: Page) -> None:
    item = _reconnect_with_tool(page, app_clean, "polish-empty-schema-source", {})
    expect(item).to_contain_text("No input schema.")
    expect(page.locator('[data-testid="mcp-tool-schema"]')).to_have_count(0)
