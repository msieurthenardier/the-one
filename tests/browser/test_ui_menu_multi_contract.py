# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""Engine-parametrized contract tests for ``App.ui.menu`` ``multi: true`` (M38 F2 L3):
``menuitemcheckbox`` items that toggle in place, ``setItems`` (same nodes, focus kept),
``setTriggerCount`` and ``setTriggerAriaLabel``.

Every test runs in Chromium and WebKit through ``engine_page`` + ``load_harness``. Falls in the
``contracts-overlay`` browser lane (``test_ui_menu*``).
"""

from __future__ import annotations

import re

import pytest
from browser._a11y_resolvers import assert_controls_labelled_and_described
from browser._ui_engines import load_harness
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

MOUNT_JS = """() => {
  window.__sel = [];
  const rec = (i, checked) => window.__sel.push([i.value, checked]);
  window.__items = (extra) => [
    {value: 'writer', label: 'Writer', count: 3, checked: true, testid: 'mm-writer', onSelect: rec},
    {value: 'coder', label: 'Coder', count: 5, checked: false, testid: 'mm-coder', onSelect: rec},
    {value: 'probe', label: 'Search Probe', checked: false, testid: 'mm-probe', onSelect: rec},
  ].concat(extra || []);
  const root = document.getElementById('harness-root');
  const before = document.createElement('button');
  before.textContent = 'Before'; before.setAttribute('data-testid', 'mm-before');
  const field = document.createElement('input');
  field.setAttribute('aria-label', 'Elsewhere'); field.setAttribute('data-testid', 'mm-input');
  window.__m = App.ui.menu({
    multi: true, popupLabel: 'Agents', testid: 'mm-popup',
    trigger: {label: 'Agents', icon: 'bot', testid: 'mm-trigger'},
    items: window.__items(),
  });
  root.append(before, window.__m.el, field);
  return true;
}"""


def _mount(page: Page, theme: str = "dark") -> None:
    load_harness(page, theme)
    page.evaluate(MOUNT_JS)


def _name(label: str, count: int) -> re.Pattern[str]:
    return re.compile(rf"^{re.escape(label)}\s*,\s*{count}$")


def _active(page: Page) -> str | None:
    return page.evaluate(
        "() => document.activeElement && (document.activeElement.dataset.testid || document.activeElement.tagName)"
    )


def _throws(page: Page, expr: str) -> str:
    return page.evaluate(
        "(src) => { try { (new Function(src))(); return ''; } catch (e) { return e.message; } }",
        expr,
    )


def _open(page: Page) -> None:
    page.get_by_test_id("mm-trigger").click()
    expect(page.get_by_test_id("mm-popup")).to_be_visible()


def _checked(page: Page) -> list[str | None]:
    return page.evaluate(
        "() => Array.from(window.__m.popup.children).map((n) => n.getAttribute('aria-checked'))"
    )


# ── Construction ────────────────────────────────────────────────────────────


def test_multi_requires_popup_label(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    msg = _throws(
        p,
        "App.ui.menu({multi: true, trigger: {label: 'A'}, items: [{value: 'a', label: 'A', checked: false, onSelect() {}}]})",
    )
    assert "multi menu requires popupLabel" in msg


@pytest.mark.parametrize(
    ("items", "needle"),
    [
        ("[{label: 'A', checked: false, onSelect() {}}]", "string value"),
        ("[{value: 'a', label: 'A', onSelect() {}}]", "boolean checked"),
        (
            "[{value: 'a', label: 'A', checked: false, onSelect() {}}, {value: 'a', label: 'B', checked: true, onSelect() {}}]",
            "duplicate item value",
        ),
        ("[]", "must not be empty"),
    ],
)
def test_multi_item_validation(engine_page: Page, items: str, needle: str) -> None:
    p = engine_page
    _mount(p)
    msg = _throws(
        p, f"App.ui.menu({{multi: true, popupLabel: 'X', trigger: {{label: 'A'}}, items: {items}}})"
    )
    assert needle in msg, msg


def test_roles_checked_state_and_popup_name(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    out = p.evaluate(
        """() => {
          const pop = window.__m.popup, t = window.__m.trigger;
          return {
            roles: Array.from(pop.children).map((n) => n.getAttribute('role')),
            checked: Array.from(pop.children).map((n) => n.getAttribute('aria-checked')),
            popLabel: pop.getAttribute('aria-label'), labelledby: pop.getAttribute('aria-labelledby'),
            keys: Object.keys(window.__m).sort().join(','),
          };
        }"""
    )
    assert out["roles"] == ["menuitemcheckbox"] * 3
    assert out["checked"] == ["true", "false", "false"]
    assert out["popLabel"] == "Agents" and out["labelledby"] is None
    assert (
        "setItems" in out["keys"]
        and "setTriggerCount" in out["keys"]
        and "setTriggerAriaLabel" in out["keys"]
    )
    expect(p.get_by_test_id("mm-trigger")).to_have_attribute("aria-haspopup", "menu")


def test_single_select_menus_keep_their_controller_shape(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    keys = p.evaluate(
        "() => Object.keys(App.ui.menu({trigger: {label: 'x'}, items: [{label: 'a', onSelect() {}}]})).sort().join(',')"
    )
    assert (
        keys
        == "close,destroy,el,isOpen,open,popup,setItemChecked,setItemDisabled,setTriggerLabel,trigger"
    )


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_unchecked_box_and_checked_mark_are_drawn(engine_page: Page, theme: str) -> None:
    p = engine_page
    _mount(p, theme)
    _open(p)
    out = p.evaluate(
        """() => Array.from(window.__m.popup.children).map((n) => {
          const box = n.querySelector('.ui-menu-item-check');
          const svg = box.querySelector('svg');
          const b = getComputedStyle(box), s = getComputedStyle(svg);
          return {vis: b.visibility, border: b.borderTopWidth, w: box.getBoundingClientRect().width, mark: s.visibility};
        })"""
    )
    # Every item shows its box; only the checked one shows the mark.
    assert [o["vis"] for o in out] == ["visible"] * 3
    assert [o["border"] for o in out] == ["1px"] * 3
    assert [o["w"] for o in out] == [16, 16, 16]
    assert [o["mark"] for o in out] == ["visible", "hidden", "hidden"]


def test_count_reads_in_the_name_after_a_hidden_comma(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _open(p)
    # The label and the count are separate flex items, so the computed name carries a space at
    # each boundary ("Writer , 3"); it is spoken as "Writer, 3".
    expect(p.get_by_role("menuitemcheckbox", name=_name("Writer", 3))).to_have_count(1)
    expect(p.get_by_role("menuitemcheckbox", name=_name("Coder", 5))).to_have_count(1)
    # No count: the name is just the label.
    expect(p.get_by_role("menuitemcheckbox", name="Search Probe", exact=True)).to_have_count(1)
    out = p.evaluate(
        """() => {
          const c = window.__m.popup.querySelector('.ui-menu-item-count');
          return {text: c.textContent, visibleText: Array.from(c.childNodes).filter((n) => n.nodeType === 3).map((n) => n.nodeValue).join(''),
                  hiddenComma: c.querySelector('.visually-hidden').textContent};
        }"""
    )
    assert out == {"text": ", 3", "visibleText": "3", "hiddenComma": ", "}


# ── Toggling ────────────────────────────────────────────────────────────────


def test_open_lands_on_the_first_item(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    p.evaluate("() => window.__m.setItemChecked(2, true)")
    _open(p)
    assert _active(p) == "mm-writer"


def test_click_toggles_stays_open_and_keeps_focus(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _open(p)
    p.get_by_test_id("mm-coder").click()
    expect(p.get_by_test_id("mm-popup")).to_be_visible()
    expect(p.get_by_test_id("mm-trigger")).to_have_attribute("aria-expanded", "true")
    assert _checked(p) == ["true", "true", "false"]
    assert _active(p) == "mm-coder"
    assert p.evaluate("() => window.__sel") == [["coder", True]]
    p.get_by_test_id("mm-coder").click()
    assert _checked(p) == ["true", "false", "false"]
    assert p.evaluate("() => window.__sel") == [["coder", True], ["coder", False]]


@pytest.mark.parametrize("key", ["Enter", "Space"])
def test_keyboard_toggles_stays_open_and_keeps_focus(engine_page: Page, key: str) -> None:
    p = engine_page
    _mount(p)
    _open(p)
    p.keyboard.press("ArrowDown")  # Coder
    assert _active(p) == "mm-coder"
    p.keyboard.press(key)
    expect(p.get_by_test_id("mm-popup")).to_be_visible()
    assert _checked(p) == ["true", "true", "false"]
    assert _active(p) == "mm-coder"
    assert p.evaluate("() => window.__sel") == [["coder", True]]
    p.keyboard.press("ArrowDown")  # arrows keep roving after a toggle
    assert _active(p) == "mm-probe"


def test_a_disabled_item_does_not_toggle(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _open(p)
    p.evaluate("() => window.__m.setItemDisabled(1, true)")
    p.get_by_test_id("mm-coder").click(force=True)
    assert _checked(p) == ["true", "false", "false"]
    assert p.evaluate("() => window.__sel") == []


def test_escape_closes_and_returns_focus_to_the_trigger(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _open(p)
    p.keyboard.press("ArrowDown")
    p.keyboard.press("Escape")
    expect(p.get_by_test_id("mm-popup")).to_be_hidden()
    assert _active(p) == "mm-trigger"


def test_outside_click_into_an_input_keeps_focus_there(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _open(p)
    p.get_by_test_id("mm-input").click()
    expect(p.get_by_test_id("mm-popup")).to_be_hidden()
    assert _active(p) == "mm-input"


def test_tab_closes_the_menu(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _open(p)
    p.keyboard.press("Tab")
    expect(p.get_by_test_id("mm-popup")).to_be_hidden()
    assert _active(p) != "BODY"


# ── setItems ────────────────────────────────────────────────────────────────


def test_set_items_updates_the_same_nodes_in_place(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _open(p)
    out = p.evaluate(
        """() => {
          const nodes = Array.from(window.__m.popup.children);
          window.__n = nodes;
          const rec = (i, c) => window.__sel2 = (window.__sel2 || []).concat([[i.value, c, i.label]]);
          window.__m.setItems([
            {value: 'writer', label: 'Writer Prime', count: 9, checked: false, onSelect: rec},
            {value: 'coder', label: 'Coder', checked: true, onSelect: rec},
            {value: 'probe', label: 'Search Probe', count: 1, checked: true, onSelect: rec},
          ]);
          const now = Array.from(window.__m.popup.children);
          return {
            same: now.every((n, i) => n === nodes[i]) && now.length === 3,
            labels: now.map((n) => n.querySelector('.ui-menu-item-label').textContent),
            counts: now.map((n) => { const c = n.querySelector('.ui-menu-item-count'); return c ? c.textContent : null; }),
            checked: now.map((n) => n.getAttribute('aria-checked')),
          };
        }"""
    )
    assert out["same"] is True
    assert out["labels"] == ["Writer Prime", "Coder", "Search Probe"]
    assert out["counts"] == [", 9", None, ", 1"]
    assert out["checked"] == ["false", "true", "true"]
    expect(p.get_by_role("menuitemcheckbox", name=_name("Writer Prime", 9))).to_have_count(1)


def test_a_handler_after_set_items_calls_the_new_on_select(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _open(p)
    p.evaluate(
        """() => window.__m.setItems([
          {value: 'writer', label: 'Writer', checked: true, onSelect: (i, c) => window.__fresh = ['new', i.value, c, i.label]},
          {value: 'coder', label: 'Coder', checked: false, onSelect: () => {}},
        ])"""
    )
    p.locator("[role=menuitemcheckbox]").first.click()
    assert p.evaluate("() => window.__fresh") == ["new", "writer", False, "Writer"]
    assert p.evaluate("() => window.__sel") == []  # the original handler never ran


def test_set_items_while_open_keeps_focus_on_the_same_value_node(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _open(p)
    p.keyboard.press("ArrowDown")
    assert _active(p) == "mm-coder"
    out = p.evaluate(
        """() => {
          const focused = document.activeElement;
          const rec = () => {};
          // New first item, the focused one moved to the end, another dropped: the focused
          // node must not be removed or reinserted.
          window.__m.setItems([
            {value: 'new', label: 'Newcomer', checked: false, testid: 'mm-new', onSelect: rec},
            {value: 'writer', label: 'Writer', checked: true, testid: 'mm-writer', onSelect: rec},
            {value: 'coder', label: 'Coder', checked: false, testid: 'mm-coder', onSelect: rec},
          ]);
          const kids = Array.from(window.__m.popup.children);
          return {
            sameNode: document.activeElement === focused, order: kids.map((n) => n.dataset.testid),
            onBody: document.activeElement === document.body,
          };
        }"""
    )
    assert out == {"sameNode": True, "order": ["mm-new", "mm-writer", "mm-coder"], "onBody": False}
    assert _active(p) == "mm-coder"
    p.keyboard.press("ArrowUp")  # roving still works from the kept focus
    assert _active(p) == "mm-writer"


def test_set_items_removing_the_focused_item_falls_back_to_the_first(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    _open(p)
    p.keyboard.press("ArrowDown")
    assert _active(p) == "mm-coder"
    p.evaluate(
        """() => window.__m.setItems([
          {value: 'writer', label: 'Writer', checked: true, testid: 'mm-writer', onSelect: () => {}},
          {value: 'probe', label: 'Search Probe', checked: false, testid: 'mm-probe', onSelect: () => {}},
        ])"""
    )
    assert _active(p) == "mm-writer"
    expect(p.get_by_test_id("mm-popup")).to_be_visible()
    p.keyboard.press("ArrowDown")
    assert _active(p) == "mm-probe"


def test_set_items_validates_like_the_constructor_and_works_closed(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    assert "must not be empty" in _throws(p, "window.__m.setItems([])")
    assert "duplicate item value" in _throws(
        p,
        "window.__m.setItems([{value: 'a', label: 'A', checked: false, onSelect() {}}, {value: 'a', label: 'B', checked: false, onSelect() {}}])",
    )
    # Unchanged after a refused call.
    assert p.evaluate("() => window.__m.popup.children.length") == 3
    p.evaluate(
        "() => window.__m.setItems(window.__items([{value: 'x', label: 'Extra', checked: false, onSelect() {}}]))"
    )
    assert p.evaluate("() => window.__m.popup.children.length") == 4
    # Index-based calls follow the rebuilt order.
    p.evaluate("() => window.__m.setItemChecked(3, true)")
    assert _checked(p) == ["true", "false", "false", "true"]


# ── Trigger ─────────────────────────────────────────────────────────────────


def test_trigger_count_pill_placement_and_hiding(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    # A trailing chevron added by the caller, as the tabs menu does.
    p.evaluate(
        """() => {
          const chev = document.createElement('span');
          chev.className = 'caller-chevron';
          chev.appendChild(App.ui.util.icon('chevron-down'));
          window.__m.trigger.appendChild(chev);
          window.__m.setTriggerCount(2);
        }"""
    )
    pill = p.locator(".ui-menu-trigger-count")
    expect(pill).to_have_count(1)
    expect(pill).to_have_text("2")
    expect(pill).to_have_attribute("aria-hidden", "true")
    order = p.evaluate(
        "() => Array.from(window.__m.trigger.childNodes).map((n) => n.nodeType === 3 ? '#text' : (n.className.baseVal !== undefined ? n.nodeName : n.className))"
    )
    assert order == ["svg", "#text", "ui-menu-trigger-count", "caller-chevron"]
    p.evaluate("() => window.__m.setTriggerCount(7)")
    expect(pill).to_have_text("7")
    for empty in ("0", "''", "null"):
        p.evaluate(f"() => window.__m.setTriggerCount({empty})")
        expect(pill).to_be_hidden()
    p.evaluate("() => window.__m.setTriggerCount(4)")
    expect(pill).to_be_visible()
    # Never part of the trigger's name: aria-hidden.
    expect(p.get_by_test_id("mm-trigger")).to_have_accessible_name("Agents")


@pytest.mark.parametrize(("size", "square"), [("sm", 24), (None, 32)])
def test_icon_only_trigger_grows_to_hold_its_count_pill(
    engine_page: Page, size: str | None, square: int
) -> None:
    p = engine_page
    load_harness(p, "dark")
    p.evaluate(
        """(size) => {
          window.__m = App.ui.menu({
            multi: true, popupLabel: 'Agents', testid: 'mm-popup',
            trigger: {variant: 'ghost', size, icon: 'bot', iconOnly: true, ariaLabel: 'Filter by agent', testid: 'mm-trigger'},
            items: [{value: 'a', label: 'Alpha', checked: false, onSelect() {}}],
          });
          document.getElementById('harness-root').append(window.__m.el);
        }""",
        size,
    )
    measure = """() => {
      const t = window.__m.trigger, r = t.getBoundingClientRect();
      const inside = (e) => { const b = e.getBoundingClientRect(); return b.left >= r.left - 0.5 && b.right <= r.right + 0.5 && b.top >= r.top - 0.5 && b.bottom <= r.bottom + 0.5; };
      const pill = t.querySelector('.ui-menu-trigger-count');
      return {w: r.width, h: r.height, scroll: t.scrollWidth, client: t.clientWidth,
        svg: inside(t.querySelector('svg')), pill: pill && !pill.hidden ? inside(pill) : null};
    }"""
    rest = p.evaluate(measure)
    assert (rest["w"], rest["h"]) == (square, square), rest
    p.evaluate("() => window.__m.setTriggerCount(2)")
    counted = p.evaluate(measure)
    assert counted["scroll"] <= counted["client"], counted
    assert counted["svg"] and counted["pill"], counted
    assert counted["h"] == square and counted["w"] > square, counted
    p.evaluate("() => window.__m.setTriggerCount(0)")
    cleared = p.evaluate(measure)
    assert (cleared["w"], cleared["h"]) == (square, square), cleared


def test_trigger_count_zero_before_any_count_creates_nothing(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    p.evaluate("() => window.__m.setTriggerCount(0)")
    expect(p.locator(".ui-menu-trigger-count")).to_have_count(0)


def test_set_trigger_aria_label_replaces_the_name_and_throws_without_the_visible_text(
    engine_page: Page,
) -> None:
    p = engine_page
    _mount(p)
    p.evaluate("() => window.__m.setTriggerAriaLabel('Agents: Search Probe')")
    expect(p.get_by_test_id("mm-trigger")).to_have_accessible_name("Agents: Search Probe")
    msg = _throws(p, "window.__m.setTriggerAriaLabel('Filter by agent')")
    assert "must contain" in msg
    expect(p.get_by_test_id("mm-trigger")).to_have_accessible_name("Agents: Search Probe")
    # The popup's own name stays fixed while the trigger's changes.
    assert p.evaluate("() => window.__m.popup.getAttribute('aria-label')") == "Agents"


def test_icon_only_trigger_accepts_any_aria_label(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    out = p.evaluate(
        """() => {
          const m = App.ui.menu({multi: true, popupLabel: 'Agents', trigger: {iconOnly: true, icon: 'bot', ariaLabel: 'Filter by agent', testid: 'mi-trigger'},
            items: [{value: 'a', label: 'A', checked: false, onSelect() {}}]});
          document.getElementById('harness-root').appendChild(m.el);
          m.setTriggerAriaLabel('Filter by agent: A');
          return m.trigger.getAttribute('aria-label');
        }"""
    )
    assert out == "Filter by agent: A"
    expect(p.get_by_test_id("mi-trigger")).to_have_accessible_name("Filter by agent: A")


@pytest.mark.parametrize("state", ["closed", "open"])
def test_labelled_and_described(engine_page: Page, state: str) -> None:
    p = engine_page
    _mount(p)
    p.evaluate("() => window.__m.setTriggerCount(2)")
    if state == "open":
        _open(p)
    assert_controls_labelled_and_described(p, "#harness-root")
