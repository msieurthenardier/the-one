# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""Engine-parametrized contract tests for ``App.ui.rail`` (M25 F2 L6): the workbench
rail, plus the global ``.visually-hidden`` utility it ships beside. Keyboard steps use
real ``keyboard.press``. Falls in the ``contracts`` browser lane; every test runs in
Chromium and WebKit.
"""

from __future__ import annotations

import pytest
from browser._a11y_resolvers import assert_controls_labelled_and_described
from browser._ui_engines import (
    STATIC_DIR,
    index_layer_statement,
    index_ui_script_paths,
    load_harness,
)
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

MOUNT_JS = """(opts) => {
  const mk = (extra) => App.ui.rail(Object.assign({
    brand: {src: '/static/brand/topbar-icon-24.png', alt: 'GleepGlorp AI'},
    items: [
      {id: 'chats', label: 'Chats', icon: 'chat', href: '#x-chats', testid: 'r-chats'},
      {id: 'agents', label: 'Agents', icon: 'studio', href: '#x-agents', testid: 'r-agents'},
      {id: 'library', label: 'Library', icon: 'database', href: '#x-library', testid: 'r-library'},
      {id: 'settings', label: 'Settings', icon: 'admin', href: '#x-settings', testid: 'r-settings'},
    ],
  }, extra || {}));
  window.__mk = mk;
  const root = document.getElementById('harness-root');
  const before = document.createElement('button');
  before.textContent = 'Before'; before.setAttribute('data-testid', 'r-before');
  const after = document.createElement('button');
  after.textContent = 'After'; after.setAttribute('data-testid', 'r-after');
  const c = mk(opts || {});
  window.__r = c;
  root.appendChild(before); root.appendChild(c.el); root.appendChild(after);
  return true;
}"""


def _mount(page: Page, opts: str = "{}", theme: str = "dark") -> None:
    load_harness(page, theme)
    page.evaluate(f"({MOUNT_JS})({opts})")


def _active(page: Page) -> str | None:
    return page.evaluate(
        "() => document.activeElement && (document.activeElement.dataset.testid || document.activeElement.tagName)"
    )


def _stops(page: Page) -> list[str]:
    return page.evaluate(
        "() => Array.from(document.querySelectorAll('.ui-rail-item')).map((a) => a.getAttribute('tabindex'))"
    )


def _current(page: Page) -> list[str | None]:
    return page.evaluate(
        "() => Array.from(document.querySelectorAll('.ui-rail-item')).map((a) => a.getAttribute('aria-current'))"
    )


def _throws(page: Page, expr: str) -> str:
    return page.evaluate(
        "(src) => { try { (new Function(src))(); return ''; } catch (e) { return e.message; } }",
        expr,
    )


# ── API and markup ──────────────────────────────────────────────────────────


def test_rail_api_and_markup(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    out = p.evaluate(
        """() => {
          const c = window.__r, nav = c.el;
          const items = Array.from(nav.querySelectorAll('a'));
          const img = nav.querySelector('img');
          return {
            keys: Object.keys(c).sort().join(','),
            tag: nav.tagName, cls: nav.className, label: nav.getAttribute('aria-label'),
            firstChild: nav.firstElementChild.tagName,
            img: img && {alt: img.getAttribute('alt'), w: img.width, h: img.height, cls: img.className},
            tags: items.map((i) => i.tagName + '/' + i.className),
            hrefs: items.map((i) => i.getAttribute('href')),
            labels: items.map((i) => i.querySelector('.ui-rail-label').textContent),
            names: items.map((i) => i.textContent),
            icons: items.map((i) => i.querySelectorAll('.ui-rail-icon > svg[aria-hidden="true"]').length),
            tids: items.map((i) => i.getAttribute('data-testid')),
            current: items.map((i) => i.getAttribute('aria-current')),
          };
        }"""
    )
    assert out["keys"] == "destroy,el,setBadge,setCurrent,setHref"
    assert out["tag"] == "NAV" and out["cls"] == "ui-rail" and out["label"] == "Main"
    assert out["firstChild"] == "IMG"
    assert out["img"] == {"alt": "GleepGlorp AI", "w": 24, "h": 24, "cls": "ui-rail-brand"}
    assert out["tags"] == ["A/ui-rail-item"] * 4
    assert out["hrefs"] == ["#x-chats", "#x-agents", "#x-library", "#x-settings"]
    assert out["labels"] == ["Chats", "Agents", "Library", "Settings"]
    assert out["names"] == out["labels"]  # the link's name is its label; the icon adds nothing
    assert out["icons"] == [1, 1, 1, 1]
    assert out["tids"] == ["r-chats", "r-agents", "r-library", "r-settings"]
    # No currentId given: no aria-current before the first commit.
    assert out["current"] == [None] * 4


def test_rail_label_option_names_the_landmark(engine_page: Page) -> None:
    _mount(engine_page, "{label: 'Rail demo (dark)'}")
    expect(engine_page.get_by_role("navigation", name="Rail demo (dark)")).to_have_count(1)


def test_rail_does_not_bind_clicks_or_read_the_router(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    out = p.evaluate(
        """() => {
          window.App.router = {go() { throw new Error('rail touched the router'); }};
          const a = document.querySelector('[data-testid=r-agents]');
          const ev = new MouseEvent('click', {bubbles: true, cancelable: true, button: 0});
          a.dispatchEvent(ev);
          return {prevented: ev.defaultPrevented, onclick: a.onclick};
        }"""
    )
    # Plain links: navigation belongs to the app's interceptor, not the factory.
    assert out == {"prevented": False, "onclick": None}


# ── selection and the single tab stop ───────────────────────────────────────


def test_rail_current_sets_aria_current_and_the_tab_stop(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{currentId: 'library'}")
    assert _current(p) == [None, None, "page", None]
    assert _stops(p) == ["-1", "-1", "0", "-1"]
    p.evaluate("() => window.__r.setCurrent('chats')")
    assert _current(p) == ["page", None, None, None]
    assert _stops(p) == ["0", "-1", "-1", "-1"]


def test_rail_without_current_makes_the_first_item_the_tab_stop(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    assert _stops(p) == ["0", "-1", "-1", "-1"]
    p.evaluate("() => window.__r.setCurrent('settings')")
    assert _stops(p) == ["-1", "-1", "-1", "0"]
    # An unknown id (or null) clears aria-current and falls back to the first item.
    p.evaluate("() => window.__r.setCurrent('nope')")
    assert _current(p) == [None] * 4 and _stops(p) == ["0", "-1", "-1", "-1"]
    p.evaluate("() => window.__r.setCurrent('agents'); window.__r.setCurrent(null)")
    assert _current(p) == [None] * 4 and _stops(p) == ["0", "-1", "-1", "-1"]


def test_rail_set_current_resets_a_roved_tab_stop(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{currentId: 'chats'}")
    p.focus("[data-testid=r-chats]")
    p.keyboard.press("ArrowDown")
    p.keyboard.press("ArrowDown")
    assert _stops(p) == ["-1", "-1", "0", "-1"]  # roving moved the stop to Library
    p.evaluate("() => window.__r.setCurrent('agents')")
    assert _stops(p) == ["-1", "0", "-1", "-1"]


def test_rail_set_href_updates_one_link(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    p.evaluate("() => window.__r.setHref('agents', '#x-agents/my%20bot/tools')")
    hrefs = p.evaluate(
        "() => Array.from(document.querySelectorAll('.ui-rail-item')).map((a) => a.getAttribute('href'))"
    )
    assert hrefs == ["#x-chats", "#x-agents/my%20bot/tools", "#x-library", "#x-settings"]
    assert "unknown item nope" in _throws(p, "window.__r.setHref('nope', '#x')")


def test_rail_single_tab_stop_arrows_and_clamping(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{currentId: 'agents'}")
    p.focus("[data-testid=r-before]")
    # Positive control: a real Tab moves focus in this engine, onto the current item.
    p.keyboard.press("Tab")
    assert _active(p) == "r-agents"
    # One tab stop: the next Tab leaves the rail, Shift+Tab comes back to the same item.
    p.keyboard.press("Tab")
    assert _active(p) == "r-after"
    p.keyboard.press("Shift+Tab")
    assert _active(p) == "r-agents"
    p.keyboard.press("ArrowDown")
    assert _active(p) == "r-library" and _stops(p) == ["-1", "-1", "0", "-1"]
    p.keyboard.press("ArrowDown")
    assert _active(p) == "r-settings"
    p.keyboard.press("ArrowDown")  # clamped at the end
    assert _active(p) == "r-settings"
    p.keyboard.press("ArrowUp")
    assert _active(p) == "r-library"
    p.keyboard.press("Home")
    assert _active(p) == "r-chats"
    p.keyboard.press("ArrowUp")  # clamped at the start
    assert _active(p) == "r-chats"
    p.keyboard.press("End")
    assert _active(p) == "r-settings"


def test_rail_destroy_unbinds_the_keyboard(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{currentId: 'chats'}")
    p.evaluate("() => window.__r.destroy()")
    p.focus("[data-testid=r-chats]")
    p.keyboard.press("ArrowDown")
    assert _active(p) == "r-chats"


# ── edge rules ──────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("items", "message"),
    [
        ("undefined", "App.ui.rail: items is required"),
        ("[]", "App.ui.rail: items is required"),
        ("[{label: 'X', icon: 'chat'}]", "rail item: id required"),
        ("[{id: 'x', icon: 'chat'}]", "rail item x: label required"),
        ("[{id: 'x', label: 'X'}]", "rail item x: icon required"),
        (
            "[{id: 'x', label: 'X', icon: 'chat'}, {id: 'x', label: 'Y', icon: 'chat'}]",
            "rail duplicate item id x",
        ),
        ("[{id: 'x', label: 'X', icon: 'no-such-icon'}]", 'unknown icon "no-such-icon"'),
    ],
)
def test_rail_edge_rules_throw(engine_page: Page, items: str, message: str) -> None:
    _mount(engine_page)
    assert message in _throws(engine_page, f"App.ui.rail({{items: {items}}});")


# M25 F4 L7 (DD9, DD14): the footer option takes an array of Nodes only.
@pytest.mark.parametrize(
    ("footer", "message"),
    [
        ("'x'", "App.ui.rail: footer must be an array of nodes"),
        ("{}", "App.ui.rail: footer must be an array of nodes"),
        ("document.createElement('b')", "App.ui.rail: footer must be an array of nodes"),
        ("[{}]", "App.ui.rail: footer item 0 is not a node"),
        ("['text']", "App.ui.rail: footer item 0 is not a node"),
        ("[document.createElement('b'), null]", "App.ui.rail: footer item 1 is not a node"),
    ],
)
def test_rail_footer_edge_rules_throw(engine_page: Page, footer: str, message: str) -> None:
    _mount(engine_page)
    items = "[{id: 'a', label: 'A', icon: 'chat', href: '#a'}]"
    assert message in _throws(engine_page, f"App.ui.rail({{items: {items}, footer: {footer}}});")
    # An empty array (or none) is no footer at all.
    assert _throws(engine_page, f"App.ui.rail({{items: {items}, footer: []}});") == ""
    count = engine_page.evaluate(
        f"() => App.ui.rail({{items: {items}, footer: []}}).el.querySelectorAll('.ui-rail-footer').length"
    )
    assert count == 0


# ── the footer slot (M25 F4 L7, DD9, DD14) ──────────────────────────────────

# A footer of a 44px icon-only ghost button (the shell's Jump to shape) and a
# plain node, both built by the caller; the button counts its own clicks.
FOOTER_OPTS = """{footer: (() => {
  window.__footClicks = 0;
  const b = App.ui.button({variant: 'ghost', icon: 'search', iconOnly: true,
                           ariaLabel: 'Jump to (test)', testid: 'r-foot',
                           onClick: () => { window.__footClicks += 1; }});
  const s = document.createElement('span'); s.textContent = 'v1'; s.setAttribute('data-testid', 'r-foot-note');
  return [b, s];
})()}"""


def test_rail_footer_is_pinned_to_the_bottom_and_holds_the_nodes(engine_page: Page) -> None:
    p = engine_page
    _mount(p, FOOTER_OPTS)
    out = p.evaluate(
        """() => {
          const nav = window.__r.el;
          nav.style.height = '480px';
          const footer = nav.lastElementChild, fs = getComputedStyle(footer);
          const btn = footer.querySelector('[data-testid=r-foot]');
          const nb = nav.getBoundingClientRect(), fb = footer.getBoundingClientRect(), bb = btn.getBoundingClientRect();
          const items = Array.from(nav.querySelectorAll('.ui-rail-item'));
          const lastItem = items[items.length - 1].getBoundingClientRect();
          const svg = btn.querySelector('svg').getBoundingClientRect();
          return {
            cls: footer.className, kids: Array.from(footer.children).map((c) => c.dataset.testid),
            items: items.length, inFooter: footer.querySelectorAll('.ui-rail-item').length,
            marginTop: fs.marginTop === 'auto' || parseFloat(fs.marginTop) > 0,
            gapBelowItems: fb.top - lastItem.bottom,
            bottomInset: nb.bottom - fb.bottom, btn: [bb.width, bb.height], svg: [svg.width, svg.height],
            centred: Math.abs((bb.left + bb.right) / 2 - (nb.left + nb.right - 1) / 2) <= 1,
            cls2: btn.className, tabindex: btn.getAttribute('tabindex'),
            name: btn.getAttribute('aria-label'), tag: btn.tagName,
          };
        }"""
    )
    assert out["cls"] == "ui-rail-footer"
    assert out["kids"] == ["r-foot", "r-foot-note"]  # the caller's nodes, in order
    assert out["items"] == 4 and out["inFooter"] == 0  # never a rail item
    # Pinned: the slack sits above it, and the rail's 12px bottom padding below it.
    assert out["marginTop"] is True and out["gapBelowItems"] > 100, out
    assert abs(out["bottomInset"] - 12) <= 0.5, out
    assert out["btn"] == [44, 44] and out["svg"] == [16, 16], out
    assert out["centred"] is True, out
    assert out["cls2"] == "btn-ghost btn-icon" and out["tabindex"] is None
    assert (out["tag"], out["name"]) == ("BUTTON", "Jump to (test)")
    # The click handler is the caller's, on the node itself.
    p.get_by_test_id("r-foot").click()
    assert p.evaluate("() => window.__footClicks") == 1


def test_rail_footer_buttons_are_their_own_tab_stops_outside_the_arrows(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "Object.assign(" + FOOTER_OPTS + ", {currentId: 'agents'})")
    p.focus("[data-testid=r-before]")
    p.keyboard.press("Tab")
    assert _active(p) == "r-agents"  # the rail's one item stop
    p.keyboard.press("Tab")
    assert _active(p) == "r-foot"  # then the footer button, its own stop
    p.keyboard.press("Tab")
    assert _active(p) == "r-after"
    p.keyboard.press("Shift+Tab")
    assert _active(p) == "r-foot"
    # The items' roving keys do nothing on a footer button.
    for key in ("ArrowUp", "ArrowDown", "Home", "End"):
        p.keyboard.press(key)
        assert _active(p) == "r-foot", key
    p.keyboard.press("Shift+Tab")
    assert _active(p) == "r-agents"
    # And the arrows never leave the items for the footer: clamped at Settings.
    p.keyboard.press("End")
    assert _active(p) == "r-settings"
    p.keyboard.press("ArrowDown")
    assert _active(p) == "r-settings"
    assert (
        p.evaluate("() => document.querySelector('[data-testid=r-foot]').getAttribute('tabindex')")
        is None
    )


def test_rail_set_current_and_set_href_never_touch_the_footer(engine_page: Page) -> None:
    p = engine_page
    _mount(p, FOOTER_OPTS)
    before = p.evaluate("() => window.__r.el.querySelector('.ui-rail-footer').outerHTML")
    p.evaluate(
        """() => { const r = window.__r; r.setCurrent('library'); r.setHref('library', '#x-elsewhere');
                    r.setCurrent(null); r.setCurrent('settings'); return true; }"""
    )
    p.focus("[data-testid=r-settings]")
    p.keyboard.press("Home")
    after = p.evaluate("() => window.__r.el.querySelector('.ui-rail-footer').outerHTML")
    assert after == before
    assert p.evaluate("() => window.__r.el.lastElementChild.className") == "ui-rail-footer"


def test_rail_with_a_footer_binds_only_its_own_roving_keydown(engine_page: Page) -> None:
    """No document listener, and nothing bound on the footer's nodes: the
    only listener the factory adds is the rovingFocus keydown on the nav."""
    p = engine_page
    load_harness(p)
    out = p.evaluate(
        """() => {
          const btn = document.createElement('button'); btn.textContent = 'Foot';
          const seen = [];
          const orig = EventTarget.prototype.addEventListener;
          EventTarget.prototype.addEventListener = function (type) {
            seen.push([this === document ? 'document' : (this.tagName || String(this)), type]);
            return orig.apply(this, arguments);
          };
          let c;
          try {
            c = App.ui.rail({items: [{id: 'a', label: 'A', icon: 'chat', href: '#a'}], footer: [btn]});
            document.getElementById('harness-root').appendChild(c.el);
            c.setCurrent('a'); c.setHref('a', '#b');
          } finally {
            EventTarget.prototype.addEventListener = orig;
          }
          c.destroy();
          return seen;
        }"""
    )
    assert out == [["NAV", "keydown"]]


def test_rail_footer_controls_labelled_and_described(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "Object.assign(" + FOOTER_OPTS + ", {currentId: 'chats'})")
    assert_controls_labelled_and_described(p, "[aria-label=Main]")


def test_rail_installs_no_document_listener(engine_page: Page) -> None:
    p = engine_page
    load_harness(p)
    out = p.evaluate(
        """() => {
          const seen = [];
          const orig = document.addEventListener;
          document.addEventListener = function (type) { seen.push(type); return orig.apply(this, arguments); };
          const c = App.ui.rail({items: [{id: 'a', label: 'A', icon: 'chat', href: '#a'}]});
          document.getElementById('harness-root').appendChild(c.el);
          c.setCurrent('a'); c.setHref('a', '#b'); c.destroy();
          document.addEventListener = orig;
          return seen;
        }"""
    )
    assert out == []


# ── labelling and focus ring ────────────────────────────────────────────────


def test_rail_controls_labelled_and_described(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{currentId: 'chats'}")
    assert_controls_labelled_and_described(p, "[aria-label=Main]")


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_rail_keyboard_focus_ring_is_visible(engine_page: Page, theme: str) -> None:
    p = engine_page
    _mount(p, "{currentId: 'agents'}", theme)
    ring_js = """() => {
      const el = document.activeElement, s = getComputedStyle(el);
      return {tid: el.dataset.testid, focusVisible: el.matches(':focus-visible'),
              outlineStyle: s.outlineStyle, outlineWidth: parseFloat(s.outlineWidth),
              outlineColor: s.outlineColor, shadow: s.boxShadow};
    }"""
    rest = p.evaluate(
        "() => { const s = getComputedStyle(document.querySelector('[data-testid=r-chats]')); return {style: s.outlineStyle, shadow: s.boxShadow}; }"
    )
    # Positive control: an unfocused, non-current item carries no ring at all.
    assert rest["style"] == "none" and rest["shadow"] == "none"
    p.focus("[data-testid=r-before]")
    p.keyboard.press("Tab")
    info = p.evaluate(ring_js)
    assert info["tid"] == "r-agents" and info["focusVisible"] is True
    has_outline = info["outlineStyle"] != "none" and info["outlineWidth"] >= 2
    has_inset = "inset" in info["shadow"]
    assert has_outline or has_inset, info
    # And it follows the roving move.
    p.keyboard.press("ArrowDown")
    info = p.evaluate(ring_js)
    assert info["tid"] == "r-library" and info["focusVisible"] is True
    assert info["outlineStyle"] != "none" and info["outlineWidth"] >= 2


# ── the count badge (M38 F1 L4, DD9) ────────────────────────────────────────

BADGE_ITEMS = (
    "[{id: 'chats', label: 'Chats', icon: 'chat', href: '#x-chats', testid: 'r-chats',"
    " badge: 0, badgeLabel: 'unread'},"
    " {id: 'agents', label: 'Agents', icon: 'studio', href: '#x-agents', testid: 'r-agents'}]"
)
BADGE_OPTS = f"{{items: {BADGE_ITEMS}}}"


def _badge_state(page: Page) -> dict:
    return page.evaluate(
        """() => {
          const a = document.querySelector('[data-testid=r-chats]');
          const b = a.querySelector('.ui-rail-icon > .ui-rail-badge');
          const h = a.querySelector(':scope > .visually-hidden');
          return {
            badge: !!b, hiddenAttr: b.hasAttribute('hidden'), ariaHidden: b.getAttribute('aria-hidden'),
            text: b.textContent, run: h.textContent,
            hiddenIsAfterLabel: h.previousElementSibling === a.querySelector('.ui-rail-label'),
            agentsBadges: document.querySelectorAll('[data-testid=r-agents] .ui-rail-badge').length,
          };
        }"""
    )


@pytest.mark.parametrize(
    ("n", "shown", "name"),
    [
        (0, "", "Chats"),
        (1, "1", "Chats, 1 unread"),
        (99, "99", "Chats, 99 unread"),
        (100, "99+", "Chats, 99+ unread"),
    ],
)
def test_rail_badge_markup_and_accessible_name(
    engine_page: Page, n: int, shown: str, name: str
) -> None:
    p = engine_page
    _mount(p, BADGE_OPTS)
    p.evaluate(f"() => window.__r.setBadge('chats', {n})")
    st = _badge_state(p)
    assert st["badge"] and st["ariaHidden"] == "true" and st["hiddenIsAfterLabel"]
    assert st["text"] == shown and st["hiddenAttr"] is (n == 0)
    assert st["run"] == ("" if n == 0 else name.removeprefix("Chats"))
    assert st["agentsBadges"] == 0  # an item without the option has no badge
    # The link's accessible name, as the browser computes it.
    expect(p.get_by_role("link", name=name, exact=True)).to_have_count(1)
    if n:
        expect(p.get_by_role("link", name="Chats", exact=True)).to_have_count(0)


def test_rail_badge_initial_count_and_visibility_at_mount(engine_page: Page) -> None:
    p = engine_page
    items = BADGE_ITEMS.replace("badge: 0", "badge: 3")
    _mount(p, f"{{items: {items}}}")
    st = _badge_state(p)
    assert st["text"] == "3" and st["hiddenAttr"] is False and st["run"] == ", 3 unread"
    expect(p.locator("[data-testid=r-chats] .ui-rail-badge")).to_be_visible()
    p.evaluate("() => window.__r.setBadge('chats', 0)")
    expect(p.locator("[data-testid=r-chats] .ui-rail-badge")).to_be_hidden()


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ("-1", "badge must be a non-negative integer"),
        ("1.5", "badge must be a non-negative integer"),
        ("'3'", "badge must be a non-negative integer"),
        ("null", "badge must be a non-negative integer"),
        ("NaN", "badge must be a non-negative integer"),
        ("Infinity", "badge must be a non-negative integer"),
    ],
)
def test_rail_badge_edge_rules_throw(engine_page: Page, bad: str, message: str) -> None:
    p = engine_page
    _mount(p, BADGE_OPTS)
    item = f"[{{id: 'x', label: 'X', icon: 'chat', badge: {bad}, badgeLabel: 'unread'}}]"
    assert message in _throws(p, f"App.ui.rail({{items: {item}}});")
    assert message in _throws(p, f"window.__r.setBadge('chats', {bad});")
    # A rejected setBadge leaves the badge as it was.
    assert _badge_state(p)["text"] == ""


def test_rail_badge_requires_a_label_and_a_known_badged_item(engine_page: Page) -> None:
    p = engine_page
    _mount(p, BADGE_OPTS)
    msg = _throws(p, "App.ui.rail({items: [{id: 'x', label: 'X', icon: 'chat', badge: 0}]});")
    assert "badgeLabel required with badge" in msg
    assert "has no badge" in _throws(p, "window.__r.setBadge('nope', 1);")
    assert "has no badge" in _throws(p, "window.__r.setBadge('agents', 1);")


def test_rail_set_current_set_href_and_roving_never_touch_the_badge(engine_page: Page) -> None:
    p = engine_page
    _mount(p, BADGE_OPTS)
    p.evaluate("() => window.__r.setBadge('chats', 7)")
    before = _badge_state(p)
    p.evaluate("() => { window.__r.setCurrent('chats'); window.__r.setHref('chats', '#y'); }")
    p.evaluate("() => { window.__r.setCurrent('agents'); window.__r.setCurrent(null); }")
    p.focus("[data-testid=r-chats]")
    p.keyboard.press("ArrowDown")
    p.keyboard.press("ArrowUp")
    assert _badge_state(p) == before
    # setBadge never moves focus.
    assert _active(p) == "r-chats"
    p.evaluate("() => window.__r.setBadge('chats', 8)")
    assert _active(p) == "r-chats"
    assert _badge_state(p)["text"] == "8"


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_rail_badge_look_and_contrast(engine_page: Page, theme: str) -> None:
    p = engine_page
    _mount(p, BADGE_OPTS, theme)
    p.evaluate("() => window.__r.setBadge('chats', 100)")
    out = p.evaluate(
        """() => {
          const a = document.querySelector('[data-testid=r-chats]');
          const b = a.querySelector('.ui-rail-badge'), icon = a.querySelector('.ui-rail-icon');
          const s = getComputedStyle(b), r = b.getBoundingClientRect(), ir = icon.getBoundingClientRect();
          const ar = a.getBoundingClientRect();
          const surface = getComputedStyle(document.querySelector('.ui-rail')).backgroundColor;
          const label = a.querySelector('.ui-rail-label').getBoundingClientRect();
          return {bg: s.backgroundColor, fg: s.color, shadow: s.boxShadow, surface,
                  h: r.height, w: r.width, radius: s.borderRadius, weight: s.fontWeight,
                  nums: s.fontVariantNumeric, pos: s.position,
                  dTop: r.top - ir.top, dRight: r.right - ir.right,
                  inside: r.left >= ar.left && r.right <= ar.right && r.top >= ar.top - 8,
                  itemW: ar.width, itemH: ar.height, labelTop: label.top};
        }"""
    )
    assert out["pos"] == "absolute" and out["h"] == 18 and out["w"] >= 18
    assert out["radius"] == "9px" and out["weight"] in ("600", "700")
    assert "tabular-nums" in out["nums"]
    assert -8 <= out["dTop"] <= -4 and 8 <= out["dRight"] <= 12
    assert out["inside"] and out["itemW"] == 60
    # The 2px ring is the rail's surface colour.
    assert out["shadow"].startswith(out["surface"]) and "2px" in out["shadow"]

    def lum(css: str) -> float:
        nums = [float(x) for x in css[css.index("(") + 1 : css.index(")")].split(",")[:3]]
        c = [v / 255 for v in nums]
        c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    def ratio(a: str, b: str) -> float:
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)

    assert ratio(out["fg"], out["bg"]) >= 4.5, out  # the count against its fill
    assert ratio(out["bg"], out["surface"]) >= 3.0, out  # the fill against the ring


def test_rail_badge_does_not_move_the_item_or_label(engine_page: Page) -> None:
    p = engine_page
    _mount(p, BADGE_OPTS)
    geo = "() => { const a = document.querySelector('[data-testid=r-chats]'); const l = a.querySelector('.ui-rail-label').getBoundingClientRect(); const r = a.getBoundingClientRect(); return [r.width, r.height, l.left, l.top]; }"
    base = p.evaluate(geo)
    for n in (1, 99, 1000):
        p.evaluate(f"() => window.__r.setBadge('chats', {n})")
        assert p.evaluate(geo) == base


# ── the global .visually-hidden utility (AC6) ───────────────────────────────


def _load_components_only(page: Page) -> None:
    """tokens.css + components.css + the library scripts; NOT admin.css/chat.css."""
    page.set_content("<!doctype html><html><head></head><body></body></html>")
    page.add_style_tag(content=index_layer_statement())
    for name in ("tokens.css", "components.css"):
        page.add_style_tag(path=str(STATIC_DIR / "css" / name))
    page.add_script_tag(path=str(STATIC_DIR / "js" / "icons.js"))
    for script in index_ui_script_paths():
        page.add_script_tag(path=str(script))
    page.evaluate(
        """() => { const r = document.createElement('div'); r.id = 'harness-root';
                   r.setAttribute('data-theme', 'dark'); document.body.appendChild(r); }"""
    )


def test_visually_hidden_works_with_only_tokens_and_components_css(engine_page: Page) -> None:
    p = engine_page
    _load_components_only(p)
    out = p.evaluate(
        """() => {
          const root = document.getElementById('harness-root');
          const f = App.ui.field({label: 'Secret name', labelHidden: true,
                                  control: App.ui.textInput({testid: 'vh-input'})});
          const c = App.ui.checkbox({label: 'Hidden choice text', labelHidden: true, testid: 'vh-check'});
          root.appendChild(f.el); root.appendChild(c.el);
          const probe = (n) => {
            const s = getComputedStyle(n), r = n.getBoundingClientRect();
            return {pos: s.position, w: r.width, h: r.height, overflow: s.overflow, clip: s.clip};
          };
          const hidden = Array.from(root.querySelectorAll('.visually-hidden'));
          return {count: hidden.length, texts: hidden.map((n) => n.textContent), boxes: hidden.map(probe)};
        }"""
    )
    assert out["count"] == 2 and sorted(out["texts"]) == ["Hidden choice text", "Secret name"]
    for box in out["boxes"]:
        assert box["pos"] == "absolute" and box["w"] <= 1 and box["h"] <= 1
        assert box["overflow"] == "hidden"
    # Still the accessible name of its control.
    expect(p.get_by_role("textbox", name="Secret name")).to_have_count(1)
