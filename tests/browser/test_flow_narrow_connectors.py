# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""Narrow window and intermediate width: the agent Connectors section and the Library connector
page (sortie 23 leg 3, AC6).

One case for each surface, each at the smallest supported window (624x321) and at 900px. Rows
wrap (below 768px the owner chip, Take over and the trash drop below the name), the page never
scrolls sideways and no two controls of a row overlap. Runs in Chromium and WebKit
(``engine_browser`` + ``credentialed_context``); run the lane with ``THE_ONE_REQUIRE_WEBKIT=1``.
"""

from __future__ import annotations

import pytest
from browser import _nav
from browser.conftest import credentialed_context
from browser.seeders import ConnectorWorld
from playwright.sync_api import expect

pytestmark = pytest.mark.browser

SMALL = {"width": 624, "height": 321}
MID = {"width": 900, "height": 700}
SIZES = pytest.mark.parametrize("size", [SMALL, MID], ids=["624x321", "900x700"])

# For each visible row of `rowSel`: the boxes of its controls and name, the pairs of controls
# that overlap by more than 1px each way, and the page's sideways overflow.
_GEOMETRY_JS = """([rowSel, partSels]) => {
  const vis = (e) => !!e && e.getClientRects().length > 0;
  const box = (e) => { const r = e.getBoundingClientRect(); return {l: r.left, t: r.top, r: r.right, b: r.bottom}; };
  const doc = document.scrollingElement;
  const out = {overflow: doc.scrollWidth - doc.clientWidth, rows: []};
  for (const row of document.querySelectorAll(rowSel)) {
    if (!vis(row)) continue;
    const parts = {};
    for (const [name, sel] of Object.entries(partSels)) {
      const e = row.querySelector(sel);
      if (vis(e)) parts[name] = box(e);
    }
    const names = Object.keys(parts);
    const overlaps = [];
    for (let i = 0; i < names.length; i++) {
      for (let j = i + 1; j < names.length; j++) {
        const a = parts[names[i]], b = parts[names[j]];
        const w = Math.min(a.r, b.r) - Math.max(a.l, b.l);
        const h = Math.min(a.b, b.b) - Math.max(a.t, b.t);
        if (w > 1 && h > 1) overlaps.push([names[i], names[j]]);
      }
    }
    const rb = box(row);
    const outside = names.filter((n) => parts[n].r > rb.r + 1 || parts[n].l < rb.l - 1);
    out.rows.push({text: row.textContent.slice(0, 30), parts, overlaps, outside});
  }
  return out;
}"""

AGENT_PARTS = {
    "switch": ".ui-toggle",
    "name": ".agent-connector-text",
    "owner": ".agent-connector-owner",
    "take": '[data-testid="agent-connector-take-over"]',
    "always": ".ui-checkbox",
}
LIBRARY_PARTS = {
    "name": ".connector-entry-text",
    "chip": ".chip",
    "trash": '[data-testid="connector-entry-remove-btn"]',
}


def _check(geo: dict, size: dict) -> None:
    assert geo["overflow"] <= 0, geo
    assert geo["rows"], geo
    for row in geo["rows"]:
        assert not row["overlaps"], row
        assert not row["outside"], row


@SIZES
def test_agent_section_rows_wrap_and_never_overflow(
    engine_browser, app_with_connector_world: ConnectorWorld, size: dict
) -> None:
    world = app_with_connector_world
    context = credentialed_context(engine_browser, world.base_url, viewport=size)
    page = context.new_page()
    try:
        _nav.goto_settled(page, world.base_url, f"agents/{_nav.seg(world.writer)}/tools")
        tile = page.locator('[data-testid="agent-connector-tile"]').first
        expect(tile).to_be_visible(timeout=10000)
        expand = tile.locator('[data-testid="agent-connector-expand"]')
        if expand.get_attribute("aria-expanded") != "true":
            expand.click()
        expect(tile.locator('[data-testid="agent-connector-body"]')).to_be_visible()
        # Stage a take over so the take-over note and Undo are part of the measured row.
        tile.locator('[data-testid="agent-connector-take-over"]:visible').first.click()
        geo = page.evaluate(_GEOMETRY_JS, ['[data-testid="agent-connector-row"]', AGENT_PARTS])
        _check(geo, size)
        if size["width"] < 768:
            # The owner chip and Take over drop below the name.
            other = next(r for r in geo["rows"] if "owner" in r["parts"])
            assert other["parts"]["owner"]["t"] >= other["parts"]["name"]["b"] - 1, other
            assert other["parts"]["take"]["t"] >= other["parts"]["name"]["b"] - 1, other
    finally:
        context.close()


@SIZES
def test_library_connector_rows_wrap_and_never_overflow(
    engine_browser, app_with_connector_world: ConnectorWorld, size: dict
) -> None:
    world = app_with_connector_world
    context = credentialed_context(engine_browser, world.base_url, viewport=size)
    page = context.new_page()
    try:
        _nav.goto_settled(page, world.base_url, f"library/connectors/{world.connector_id}")
        expect(page.locator('[data-testid="connector-peers-section"]')).to_be_visible(timeout=10000)
        geo = page.evaluate(_GEOMETRY_JS, ['[data-testid="connector-entry-row"]', LIBRARY_PARTS])
        _check(geo, size)
        if size["width"] < 768:
            # The chip and the trash drop below the name.
            for row in geo["rows"]:
                assert row["parts"]["chip"]["t"] >= row["parts"]["name"]["b"] - 1, row
                assert row["parts"]["trash"]["t"] >= row["parts"]["name"]["b"] - 1, row
    finally:
        context.close()
