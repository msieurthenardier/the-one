# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""Engine-parametrized contract tests for the ``App.ui.button`` additions of M38 F2 L3:
``pressed`` / ``setPressed`` / the ``btn-toggle`` marker, ``setLabel`` (label-in-name), the
two shapes the Chats list panel uses (the A-Z toggle and the Unread toggle), and the pressed
style (scoped to ``btn-toggle``, shape as well as colour, 3:1 in both themes).

Every test runs in Chromium and WebKit through ``engine_page`` + ``load_harness``. Falls in the
``contracts-controls`` browser lane.
"""

from __future__ import annotations

import re

import pytest
from browser._ui_engines import load_harness
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

THEMES = ["dark", "light"]


def _mount(page: Page, theme: str = "dark") -> None:
    load_harness(page, theme)
    # Computed colours are read right after a state change: switch the transitions off.
    page.add_style_tag(content="* { transition: none !important; }")
    page.evaluate(
        """() => {
          const root = document.getElementById('harness-root');
          root.style.padding = '16px';
          window.__b = {};
          const add = (key, opts) => {
            const b = App.ui.button(opts);
            window.__b[key] = b;
            root.appendChild(b);
            return b;
          };
          add('az', {variant: 'ghost', iconOnly: true, icon: 'sort-az', ariaLabel: 'Sort by title', pressed: false, testid: 't-az'});
          add('unread', {variant: 'ghost', size: 'sm', icon: 'dot', label: '3', ariaLabel: 'Unread only, 3', pressed: false, testid: 't-unread'});
          add('plain', {variant: 'ghost', iconOnly: true, icon: 'bot', ariaLabel: 'Agent drawer', testid: 't-plain'});
          add('secondary', {variant: 'secondary', label: 'Filter', pressed: true, testid: 't-sec'});
          return true;
        }"""
    )


def _throws(page: Page, expr: str) -> str:
    return page.evaluate(
        "(src) => { try { (new Function(src))(); return ''; } catch (e) { return e.message; } }",
        expr,
    )


def _rgb(css: str) -> tuple[float, float, float]:
    m = re.search(r"rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)", css)
    assert m, css
    return float(m.group(1)), float(m.group(2)), float(m.group(3))


def _over(css: str, base: tuple[float, float, float]) -> tuple[float, float, float]:
    m = re.search(r"rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)(?:,\s*([\d.]+))?", css)
    assert m, css
    alpha = float(m.group(4)) if m.group(4) is not None else 1.0
    fg = (float(m.group(1)), float(m.group(2)), float(m.group(3)))
    return tuple(f * alpha + b * (1 - alpha) for f, b in zip(fg, base, strict=True))  # type: ignore[return-value]


def _lum(rgb: tuple[float, float, float]) -> float:
    def ch(v: float) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (ch(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


STYLE_JS = """(key) => {
  const cs = getComputedStyle(window.__b[key]);
  return {shadow: cs.boxShadow, bg: cs.backgroundColor, color: cs.color, border: cs.borderTopColor};
}"""


def test_pressed_sets_aria_pressed_and_marker_only_when_given(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    out = p.evaluate(
        """() => {
          const info = (k) => { const b = window.__b[k]; return [b.getAttribute('aria-pressed'), b.classList.contains('btn-toggle')]; };
          return {az: info('az'), unread: info('unread'), plain: info('plain'), sec: info('secondary')};
        }"""
    )
    assert out["az"] == ["false", True]
    assert out["unread"] == ["false", True]
    assert out["sec"] == ["true", True]
    assert out["plain"] == [None, False]


def test_pressed_must_be_a_boolean(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    for bad in ("'true'", "1", "null"):
        msg = _throws(p, f"App.ui.button({{label: 'x', pressed: {bad}}})")
        assert "pressed must be a boolean" in msg, (bad, msg)


def test_set_pressed_flips_and_throws_on_a_plain_button(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    p.evaluate("() => App.ui.button.setPressed(window.__b.az, true)")
    expect(p.get_by_test_id("t-az")).to_have_attribute("aria-pressed", "true")
    p.evaluate("() => App.ui.button.setPressed(window.__b.az, false)")
    expect(p.get_by_test_id("t-az")).to_have_attribute("aria-pressed", "false")
    msg = _throws(p, "App.ui.button.setPressed(window.__b.plain, true)")
    assert "setPressed" in msg
    assert p.get_by_test_id("t-plain").get_attribute("aria-pressed") is None


def test_az_toggle_shape_and_name(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    az = p.get_by_test_id("t-az")
    expect(az).to_have_accessible_name("Sort by title")
    out = p.evaluate(
        """() => { const b = window.__b.az; return {icon: b.classList.contains('btn-icon'), svg: !!b.querySelector('svg path[d="M7 20V4"]'), text: b.textContent}; }"""
    )
    assert out == {"icon": True, "svg": True, "text": ""}
    p.evaluate("() => App.ui.button.setPressed(window.__b.az, true)")
    expect(az).to_have_accessible_name("Sort by title")  # the fixed name, pressed or not
    expect(az).to_have_attribute("aria-pressed", "true")


def test_unread_toggle_shape_and_set_label(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    un = p.get_by_test_id("t-unread")
    expect(un).to_have_accessible_name("Unread only, 3")
    out = p.evaluate(
        """() => { const b = window.__b.unread; return {sm: b.classList.contains('btn-sm'), icon: b.classList.contains('btn-icon'), text: b.textContent, circle: !!b.querySelector('svg circle')}; }"""
    )
    assert out == {"sm": True, "icon": False, "text": "3", "circle": True}
    p.evaluate("() => App.ui.button.setLabel(window.__b.unread, '12', 'Unread only, 12')")
    expect(un).to_have_accessible_name("Unread only, 12")
    assert p.evaluate("() => window.__b.unread.textContent") == "12"
    # A count of 0 shows "0" and the name contains it.
    p.evaluate("() => App.ui.button.setLabel(window.__b.unread, '0', 'Unread only, 0')")
    assert p.evaluate("() => window.__b.unread.textContent") == "0"
    expect(un).to_have_accessible_name("Unread only, 0")
    # The icon is untouched by label changes (one svg, still first).
    assert p.evaluate(
        "() => window.__b.unread.querySelectorAll('svg').length === 1 && window.__b.unread.firstChild.nodeName.toLowerCase() === 'svg'"
    )


def test_set_label_requires_aria_label_to_contain_the_text(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    for expr in (
        "App.ui.button.setLabel(window.__b.unread, '9', 'Mark the unread chats')",
        "App.ui.button.setLabel(window.__b.unread, '9')",
    ):
        assert "ariaLabel must contain" in _throws(p, expr), expr
    # Nothing changed by a refused call.
    assert p.evaluate("() => window.__b.unread.textContent") == "3"
    assert p.get_by_test_id("t-unread").get_attribute("aria-label") == "Unread only, 3"
    # Case-insensitive containment.
    p.evaluate("() => App.ui.button.setLabel(window.__b.unread, 'UNREAD', 'unread only')")
    assert p.get_by_test_id("t-unread").get_attribute("aria-label") == "unread only"


def test_set_label_creates_and_removes_the_text_node(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    out = p.evaluate(
        """() => {
          const b = App.ui.button({icon: 'check', pressed: false});
          document.getElementById('harness-root').appendChild(b);
          const r = [];
          r.push(b.textContent);
          App.ui.button.setLabel(b, 'Done');
          r.push(b.textContent, b.hasAttribute('aria-label'), b.firstChild.nodeName.toLowerCase());
          App.ui.button.setLabel(b, '');
          r.push(b.textContent, b.childNodes.length);
          return r;
        }"""
    )
    assert out == ["", "Done", False, "svg", "", 1]


@pytest.mark.parametrize("theme", THEMES)
def test_pressed_style_differs_by_shape_and_holds_3_to_1(engine_page: Page, theme: str) -> None:
    p = engine_page
    _mount(p, theme)
    ground = _rgb(
        p.evaluate(
            "() => getComputedStyle(document.getElementById('harness-root')).backgroundColor"
        )
    )
    for key in ("az", "unread", "secondary"):
        if key == "secondary":
            p.evaluate("() => App.ui.button.setPressed(window.__b.secondary, false)")
        rest = p.evaluate(STYLE_JS, key)
        p.evaluate(f"() => App.ui.button.setPressed(window.__b.{key}, true)")
        # Move the pointer off, so a hover wash never decides the result.
        p.mouse.move(0, 0)
        pressed = p.evaluate(STYLE_JS, key)
        assert pressed["shadow"] != rest["shadow"], (key, rest, pressed)
        assert pressed["shadow"] not in ("none", ""), (key, pressed)
        assert pressed["bg"] != rest["bg"], (key, rest, pressed)
        # The shape: a 2px inset ring (the colour is the first token of the shadow value).
        assert "inset" in pressed["shadow"] and "2px" in pressed["shadow"], pressed
        ring = _rgb(pressed["shadow"])
        assert _contrast(ring, ground) >= 3.0, (theme, key, ring, ground)
        # The wash is translucent: composite it over the ground, then the ring over the wash.
        wash = _over(pressed["bg"], ground)
        assert _contrast(ring, wash) >= 3.0, (theme, key, ring, wash)


@pytest.mark.parametrize("theme", THEMES)
def test_a_hand_set_aria_pressed_on_a_plain_button_is_not_restyled(
    engine_page: Page, theme: str
) -> None:
    """The agent drawer toggle sets ``aria-pressed`` itself on a ghost icon-only button
    without ``pressed``: no ``btn-toggle`` rule may apply to it."""
    p = engine_page
    _mount(p, theme)
    p.mouse.move(0, 0)
    rest = p.evaluate(STYLE_JS, "plain")
    p.evaluate("() => window.__b.plain.setAttribute('aria-pressed', 'true')")
    assert p.evaluate(STYLE_JS, "plain") == rest
    p.evaluate("() => window.__b.plain.setAttribute('aria-pressed', 'false')")
    assert p.evaluate(STYLE_JS, "plain") == rest


@pytest.mark.parametrize("theme", THEMES)
def test_toggle_scoping_by_selector_not_bare_aria_pressed(engine_page: Page, theme: str) -> None:
    """The stylesheet scopes the pressed look to ``.btn-toggle``: no rule in components.css
    styles a bare ``[aria-pressed]`` selector."""
    p = engine_page
    _mount(p, theme)
    out = p.evaluate(
        """() => {
          const bare = [];
          const scoped = [];
          const walk = (rules) => {
            for (const r of rules) {
              if (r.cssRules && !r.selectorText) walk(r.cssRules);
              if (!r.selectorText) continue;
              for (const sel of r.selectorText.split(',')) {
                const s = sel.trim();
                if (!/aria-pressed/.test(s)) continue;
                (/\\.btn-toggle\\[aria-pressed/.test(s) ? scoped : bare).push(s);
              }
            }
          };
          for (const sheet of document.styleSheets) { try { walk(sheet.cssRules); } catch (e) {} }
          return {bare, scoped};
        }"""
    )
    assert out["bare"] == [], out["bare"]
    assert len(out["scoped"]) >= 2, out["scoped"]
    assert all(
        s.startswith((".btn-ghost.btn-toggle", ".btn-outlined-primary.btn-toggle"))
        for s in out["scoped"]
    )


def test_icons_exist_and_render_through_util_icon(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    out = p.evaluate(
        """() => ['sort-az', 'check-check', 'dot'].map((n) => {
          const svg = App.ui.util.icon(n);
          return [n, svg.nodeName.toLowerCase(), svg.getAttribute('aria-hidden'), svg.childNodes.length > 0];
        })"""
    )
    assert out == [
        ["sort-az", "svg", "true", True],
        ["check-check", "svg", "true", True],
        ["dot", "svg", "true", True],
    ]
