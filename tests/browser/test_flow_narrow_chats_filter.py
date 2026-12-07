# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""Narrow window: the Chats list's Search and filter panel (Mission 38 F2, Leg 4).

At the smallest supported window (624x321) and at 900px the panel's header (with its note), the
search field, the "Include message text" toggle, the icon bar (with "Mark N read" at the right)
and the message note neither wrap nor overlap, stay inside the list column, and nothing scrolls
sideways. Runs in Chromium and WebKit (``engine_browser`` + ``credentialed_context``); run the
lane with ``THE_ONE_REQUIRE_WEBKIT=1``.
"""

from __future__ import annotations

import json
import re

import pytest
from browser import _chats_filter as F  # noqa: N812
from browser import _nav
from browser.conftest import RestartableApp, credentialed_context
from playwright.sync_api import expect

pytestmark = pytest.mark.browser

SMALL = {"width": 624, "height": 321}
MID = {"width": 900, "height": 700}
SIZES = pytest.mark.parametrize("size", [SMALL, MID], ids=["624x321", "900x700"])

_GEOMETRY_JS = """() => {
  const q = (s) => document.querySelector(s);
  const box = (e) => { const r = e.getBoundingClientRect(); return {l: r.left, t: r.top, r: r.right, b: r.bottom, h: r.height}; };
  const doc = document.scrollingElement;
  const list = q('[data-testid="chats-list"]');
  const parts = {
    summary: q('[data-testid="chats-filter-summary"]'),
    search: q('[data-testid="chats-search"]'),
    toggle: q('[data-testid="chats-search-message-text"]').closest('label'),
    unread: q('[data-testid="chats-filter-unread"]'),
    az: q('[data-testid="chats-filter-az"]'),
    agent: q('[data-testid="chats-filter-agent"]'),
    mark: q('[data-testid="chats-mark-read"]'),
    note: q('[data-testid="chats-search-note"]'),
  };
  const out = {overflow: doc.scrollWidth - doc.clientWidth, listOverflow: list.scrollWidth - list.clientWidth, boxes: {}, overlaps: [], outside: []};
  const lb = box(list);
  const bar = ['unread', 'az', 'agent', 'mark'];
  for (const [n, e] of Object.entries(parts)) {
    if (!e || e.getClientRects().length === 0) continue;
    const b = box(e);
    out.boxes[n] = b;
    if (b.r > lb.r + 1 || b.l < lb.l - 1) out.outside.push(n);
  }
  for (let i = 0; i < bar.length; i++) {
    for (let j = i + 1; j < bar.length; j++) {
      const a = out.boxes[bar[i]], c = out.boxes[bar[j]];
      const w = Math.min(a.r, c.r) - Math.max(a.l, c.l);
      const h = Math.min(a.b, c.b) - Math.max(a.t, c.t);
      if (w > 1 && h > 1) out.overlaps.push([bar[i], bar[j]]);
    }
  }
  // Content fits its own box (an outer-box check misses a clipped icon or pill).
  out.clipped = bar.filter((n) => parts[n].scrollWidth > parts[n].clientWidth);
  // One row: every bar control sits on the same line (no wrapping).
  const tops = bar.map((n) => out.boxes[n].t);
  out.barRowSpread = Math.max(...tops) - Math.min(...tops);
  // The header note and the summary text share one line.
  out.summaryHeight = out.boxes.summary.h;
  return out;
}"""


@SIZES
def test_panel_never_wraps_overlaps_or_overflows(
    engine_browser, app_restartable: RestartableApp, size: dict
) -> None:
    app = app_restartable
    ids = [F.seed(app, f"Chat {i}", minutes_ago=10 + i) for i in range(12)]
    F.set_unread(app.data_dir, *ids)
    context = credentialed_context(engine_browser, app.base_url, viewport=size)
    page = context.new_page()
    try:
        # Arrive by the rail: below 768 px the list pane shows (a boot onto Chats opens a chat).
        _nav.goto_settled(page, app.base_url, "settings")
        _nav.open_destination(page, "chats")
        expect(F.panel(page)).to_be_attached(timeout=F.PUSH)
        F.refresh_store(page)
        # Route the message search so the note shows, with a long header note too.
        page.route(
            "**/api/chat/search*",
            lambda route: route.fulfill(
                content_type="application/json",
                body=json.dumps({"available": True, "indexing": True, "results": []}),
            ),
        )
        F.open_panel(page)
        F.az_btn(page).click()
        # An agent chosen shows the count pill inside the icon-only Agent trigger.
        F.agent_trigger(page).click()
        F.agent_item(page, app.agent_name).click()
        page.keyboard.press("Escape")
        expect(
            page.locator('[data-testid="chats-filter-agent"] .ui-menu-trigger-count')
        ).to_be_visible()
        F.search_box(page).fill("chat")
        expect(F.msg_note(page)).to_have_text(
            "Still indexing older chats. Some results may be missing."
        )
        # From 768 px the newest chat opens and is viewed, so it is not counted (the dot rule).
        expect(F.mark_read(page)).to_have_accessible_name(re.compile(r"^Mark 1[12] read$"))
        geo = page.evaluate(_GEOMETRY_JS)
        assert geo["overflow"] <= 0, geo
        assert geo["listOverflow"] <= 0, geo
        assert not geo["overlaps"], geo
        assert not geo["outside"], geo
        assert not geo["clipped"], geo
        assert geo["barRowSpread"] <= 1, geo
        # Collapsed: the summary and its note stay on the row they started on.
        F.summary(page).click()
        geo = page.evaluate(_GEOMETRY_JS)
        assert geo["overflow"] <= 0, geo
        assert "summary" in geo["boxes"] and not geo["outside"], geo
        assert geo["summaryHeight"] <= 40, geo
    finally:
        context.close()
