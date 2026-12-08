"""The Chats rail count at the smallest supported window (Mission 38 Flight 1, Leg 4).

At 624x321 the rail's short-window block tightens the items and lets the rail scroll
(``overflow-x: hidden``). A "99+" badge hangs off the icon's top-right corner; it must sit fully
inside the viewport and the rail's scroll box, and it must not make the item wrap, grow or shift
the label. The count is driven the way the app drives it: through the store's ``'sessions'``
rows. Falls in the ``layout`` lane (``test_flow_narrow_*``).
"""

from __future__ import annotations

import pytest
from browser import _nav
from browser.seeders import SeededApp
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

SMALL = {"width": 624, "height": 321}
RAIL_ITEM = '[data-testid="rail-chats"]'

GEOMETRY_JS = """() => {
  const item = document.querySelector('[data-testid="rail-chats"]');
  const rail = document.querySelector('.ui-rail');
  const badge = item.querySelector('.ui-rail-badge');
  const label = item.querySelector('.ui-rail-label');
  const i = item.getBoundingClientRect(), r = rail.getBoundingClientRect();
  const b = badge.getBoundingClientRect(), l = label.getBoundingClientRect();
  return {
    item: [i.left, i.top, i.width, i.height], label: [l.left, l.top, l.width, l.height],
    badge: [b.left, b.top, b.right, b.bottom], badgeShown: !badge.hidden,
    rail: [r.left, r.top, r.right, r.bottom], railScrollTop: rail.scrollTop,
    railOverflowX: rail.scrollWidth - rail.clientWidth,
    viewport: [innerWidth, innerHeight],
  };
}"""


def _rows(n: int) -> str:
    return (
        "() => App.store.prime('sessions', Array.from({length: %d}, (_, k) => "
        "({id: 's' + k, title: 'c' + k, unread: true, platform: null})))" % n
    )


@pytest.mark.smoke
def test_the_99_plus_badge_fits_the_item_and_the_scrolling_rail_at_the_smallest_window(
    app_with_agent: SeededApp, page: Page
) -> None:
    page.set_viewport_size(SMALL)
    _nav.goto(page, app_with_agent.base_url, "settings")
    page.evaluate("() => App.store.prime('sessions', [])")
    expect(page.locator(f"{RAIL_ITEM} .ui-rail-badge")).to_be_hidden()
    base = page.evaluate(GEOMETRY_JS)
    assert base["badgeShown"] is False

    page.evaluate(_rows(120))
    expect(page.locator(f"{RAIL_ITEM} .ui-rail-badge")).to_have_text("99+")
    expect(page.get_by_role("link", name="Chats, 99+ unread", exact=True)).to_have_count(1)
    g = page.evaluate(GEOMETRY_JS)

    # The item and label are exactly where they were: the badge is out of flow.
    assert g["item"] == base["item"] and g["label"] == base["label"], (base, g)
    assert g["item"][2] == 60  # no wrap or growth (the equality above covers the height)
    # The badge is inside the viewport and the rail's box (so inside its scroll clip).
    bl, bt, br, bb = g["badge"]
    vw, vh = g["viewport"]
    rl, rt, rr, rb = g["rail"]
    assert 0 <= bl and br <= vw and 0 <= bt and bb <= vh, g
    assert rl <= bl and br <= rr and rt <= bt and bb <= rb, g
    assert g["railScrollTop"] == 0 and g["railOverflowX"] <= 0, g
    # And it is what the operator sees at the top of the rail, not a clipped sliver.
    box = page.locator(f"{RAIL_ITEM} .ui-rail-badge").bounding_box()
    assert box is not None and box["width"] >= 18 and box["height"] == 18
