# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""Engine-parametrized contract tests for the ``App.ui.listPane`` additions of M38 F2 L3:
``filterBlock``, the chats row ``snippet`` (the row's description, never part of its name, patched
on reused armed rows), ``setViewFilter`` (one pass, ANDed with the query, announces a changed
count, focus never drops to ``body``) and ``emptyAction``.

Every test runs in Chromium and WebKit through ``engine_page`` + ``load_harness`` (armed-row tests
use the harness-loaded ui/confirm.js; no app spawn). Falls in the ``contracts-overlay`` browser
lane.
"""

from __future__ import annotations

import re

import pytest
from browser._a11y_resolvers import assert_controls_labelled_and_described
from browser._ui_engines import load_harness
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

# A chats pane in a 300px column: items a..e (button rows with a time and an agent meta). A
# per-test `opts` object (JS source) is merged over the defaults.
MOUNT_JS = """(opts) => {
  window.__calls = 0;
  const mk = (ids, extra) => ids.map((id) => Object.assign({
    id, label: 'Chat ' + id, time: '10:4' + (id.charCodeAt(0) % 10), meta: 'agent-' + id,
    testid: 'fr-row-' + id, onSelect: () => {},
  }, (extra && extra[id]) || {}));
  window.__mk = mk;
  const root = document.getElementById('harness-root');
  const before = document.createElement('button');
  before.textContent = 'Before'; before.setAttribute('data-testid', 'fr-before');
  const block = document.createElement('button');
  block.textContent = 'New chat'; block.setAttribute('data-testid', 'fr-new');
  const fb = document.createElement('div');
  fb.textContent = 'Search panel'; fb.setAttribute('data-testid', 'fr-fb');
  const col = document.createElement('div');
  col.style.cssText = 'width: 300px; height: 420px; display: flex; flex-direction: column; background: var(--sidebar-bg);';
  const base = {
    title: 'Chats', testid: 'fr-root', rowStyle: 'chats', block, filterBlock: fb, count: true,
    items: mk(['a', 'b', 'c', 'd', 'e']),
  };
  const c = App.ui.listPane(Object.assign(base, opts || {}));
  col.appendChild(c.el);
  root.append(before, col);
  window.__pane = c;
  window.__even = (item) => { window.__calls++; return ['b', 'd'].indexOf(item.id) !== -1; };
  return true;
}"""


def _mount(page: Page, opts: str = "{}", theme: str = "dark") -> None:
    load_harness(page, theme)
    page.evaluate(f"({MOUNT_JS})({opts})")


def _focused(page: Page) -> str | None:
    return page.evaluate(
        "() => document.activeElement && (document.activeElement.dataset.testid || document.activeElement.tagName)"
    )


def _visible_ids(page: Page) -> list[str]:
    return page.evaluate(
        "() => Array.from(document.querySelectorAll('.ui-list-pane-list > li:not([hidden]) > .ui-list-pane-row')).map((r) => r.dataset.testid.replace('fr-row-', ''))"
    )


def _status(page: Page) -> str:
    return page.evaluate("() => document.querySelector('.ui-list-pane-status').textContent")


def _throws(page: Page, expr: str) -> str:
    return page.evaluate(
        "(src) => { try { (new Function(src))(); return ''; } catch (e) { return e.message; } }",
        expr,
    )


# ── filterBlock ─────────────────────────────────────────────────────────────


def test_filter_block_sits_after_the_block_and_before_the_filter_and_list(
    engine_page: Page,
) -> None:
    p = engine_page
    _mount(p, "{filter: {placeholder: 'Filter', testid: 'fr-filter'}}")
    out = p.evaluate(
        """() => Array.from(document.querySelector('[data-testid=fr-root]').children).map((c) =>
          c.tagName.toLowerCase() + '.' + c.className.split(' ')[0] + (c.querySelector('[data-testid=fr-fb]') ? '[fb]' : '') + (c.querySelector('[data-testid=fr-new]') ? '[block]' : ''))"""
    )
    assert out[:3] == [
        "header.ui-list-pane-header",
        "div.ui-list-pane-block[block]",
        "div.ui-list-pane-filter-block[fb]",
    ]
    assert out.index("div.ui-list-pane-filter-block[fb]") < out.index("div.ui-list-pane-body")
    # The wrapper holds the caller's node and is laid out between the block and the list.
    boxes = p.evaluate(
        """() => ['ui-list-pane-block', 'ui-list-pane-filter-block', 'ui-list-pane-body'].map((c) =>
          document.querySelector('.' + c).getBoundingClientRect().top)"""
    )
    assert boxes == sorted(boxes) and len(set(boxes)) == 3


def test_filter_block_without_a_block_follows_the_header(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{block: undefined}")
    out = p.evaluate(
        "() => Array.from(document.querySelector('[data-testid=fr-root]').children).slice(0, 2).map((c) => c.className.split(' ')[0])"
    )
    assert out == ["ui-list-pane-header", "ui-list-pane-filter-block"]


def test_filter_block_must_be_a_node(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    assert "filterBlock must be a node" in _throws(
        p, "App.ui.listPane({title: 'x', filterBlock: 'text', items: []})"
    )


def test_a_pane_without_the_new_options_is_unchanged(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{filterBlock: undefined, count: false}")
    out = p.evaluate(
        """() => ({fb: !!document.querySelector('.ui-list-pane-filter-block'), snip: !!document.querySelector('.ui-list-pane-snippet'),
                  described: !!document.querySelector('[aria-describedby]'), ctlKeys: Object.keys(window.__pane).sort().join(','),
                  emptyBtn: !!document.querySelector('.ui-list-pane-empty button'),
                  emptyTabindex: document.querySelector('.ui-empty-title').hasAttribute('tabindex')})"""
    )
    assert out["fb"] is False and out["snip"] is False and out["described"] is False
    assert out["emptyBtn"] is False and out["emptyTabindex"] is False
    assert "setViewFilter" in out["ctlKeys"]


# ── snippet ─────────────────────────────────────────────────────────────────

SNIPPET_ITEMS = "{items: window.__mk(['a', 'b'], {a: {snippet: 'the quarterly budget draft'}})}"


def _row_name(page: Page, testid: str) -> str:
    snap = page.get_by_test_id(testid).aria_snapshot()
    m = re.search(r'"(.*)"', snap)
    assert m, snap
    return m.group(1)


def test_snippet_is_between_the_two_lines_aria_hidden_and_the_description(
    engine_page: Page,
) -> None:
    p = engine_page
    _mount(
        p,
        "{items: [{id: 'a', label: 'Chat a', time: '9:00', meta: 'agent-a', snippet: 'the quarterly budget draft', testid: 'fr-row-a', onSelect() {}}]}",
    )
    out = p.evaluate(
        """() => {
          const row = document.querySelector('[data-testid=fr-row-a]');
          const kids = Array.from(row.children).map((c) => c.className);
          const s = row.querySelector('.ui-list-pane-snippet');
          const cs = getComputedStyle(s);
          return {kids, hidden: s.getAttribute('aria-hidden'), described: row.getAttribute('aria-describedby') === s.id && !!s.id,
                  text: s.textContent, ws: cs.whiteSpace, overflow: cs.overflow, ellipsis: cs.textOverflow};
        }"""
    )
    assert out["kids"] == ["ui-list-pane-line", "ui-list-pane-snippet", "ui-list-pane-line"]
    assert out["hidden"] == "true" and out["described"] is True
    assert (out["ws"], out["overflow"], out["ellipsis"]) == ("nowrap", "hidden", "ellipsis")
    expect(p.get_by_test_id("fr-row-a")).to_have_accessible_description(
        "the quarterly budget draft"
    )


def test_snippet_is_not_part_of_the_rows_name(engine_page: Page) -> None:
    """Falsification: drop aria-hidden from the snippet span and the name gains its text."""
    p = engine_page
    _mount(
        p,
        "{items: [{id: 'a', label: 'Chat a', time: '9:00', meta: 'agent-a', snippet: 'the quarterly budget draft', testid: 'fr-row-a', onSelect() {}}, {id: 'b', label: 'Chat a', time: '9:00', meta: 'agent-a', testid: 'fr-row-b', onSelect() {}}]}",
    )
    with_snippet = _row_name(p, "fr-row-a")
    without = _row_name(p, "fr-row-b")
    assert with_snippet == without, (with_snippet, without)
    assert "quarterly" not in with_snippet
    expect(p.get_by_test_id("fr-row-b")).to_have_accessible_description("")


def test_snippet_ignored_outside_the_chats_style(engine_page: Page) -> None:
    p = engine_page
    _mount(
        p,
        "{rowStyle: 'library', items: [{id: 'a', label: 'Chat a', snippet: 'nope', testid: 'fr-row-a', onSelect() {}}]}",
    )
    assert p.evaluate("() => document.querySelectorAll('.ui-list-pane-snippet').length") == 0
    assert p.get_by_test_id("fr-row-a").get_attribute("aria-describedby") is None


def test_an_armed_row_gets_its_snippet_added_changed_and_removed_on_the_same_node(
    engine_page: Page,
) -> None:
    p = engine_page
    _mount(p)
    p.evaluate(
        """() => { const li = document.querySelector('[data-testid=fr-row-b]').parentNode;
          window.__li = li; window.__row = li.firstElementChild; App.ui.confirm(li, () => {}); }"""
    )

    def state() -> dict:
        return p.evaluate(
            """() => { const li = document.querySelector('[data-testid=fr-row-b]').parentNode;
              const row = li.firstElementChild; const s = row.querySelector('.ui-list-pane-snippet');
              return {sameLi: li === window.__li, sameRow: row === window.__row, armed: li.classList.contains('confirm-delete'),
                      snippet: s ? s.textContent : null, hidden: s ? s.getAttribute('aria-hidden') : null,
                      described: s ? row.getAttribute('aria-describedby') === s.id : row.getAttribute('aria-describedby'),
                      kids: Array.from(row.children).map((c) => c.className),
                      snippetNode: s ? (window.__snipNode = window.__snipNode || s) === s : null};
            }"""
        )

    def push(snippet: str | None) -> None:
        extra = "{}" if snippet is None else f"{{b: {{snippet: '{snippet}'}}}}"
        p.evaluate(f"() => window.__pane.setItems(window.__mk(['a', 'b', 'c', 'd', 'e'], {extra}))")

    push("first hit")
    s = state()
    assert s["sameLi"] and s["sameRow"] and s["armed"]
    assert s["snippet"] == "first hit" and s["hidden"] == "true" and s["described"] is True
    assert s["kids"] == ["ui-list-pane-line", "ui-list-pane-snippet", "ui-list-pane-line"]
    push("second hit")
    s = state()
    assert s["sameLi"] and s["sameRow"] and s["armed"]
    assert s["snippet"] == "second hit" and s["snippetNode"] is True  # the same span, updated
    push(None)
    s = state()
    assert s["sameLi"] and s["sameRow"] and s["armed"]
    assert s["snippet"] is None and s["described"] is None
    assert s["kids"] == ["ui-list-pane-line", "ui-list-pane-line"]


# ── setViewFilter ───────────────────────────────────────────────────────────


def test_view_filter_hides_rows_in_one_pass_and_updates_the_count(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    assert p.evaluate("() => document.querySelector('.ui-list-pane-total').textContent") == "5 of 5"
    p.evaluate("() => { window.__calls = 0; window.__pane.setViewFilter(window.__even); }")
    assert _visible_ids(p) == ["b", "d"]
    assert p.evaluate("() => window.__calls") == 5  # one call per row, one pass
    assert p.evaluate("() => document.querySelector('.ui-list-pane-total').textContent") == "2 of 5"
    # Rows are never rebuilt: the nodes survive.
    p.evaluate("() => window.__pane.setViewFilter(null)")
    assert _visible_ids(p) == ["a", "b", "c", "d", "e"]
    assert p.evaluate("() => document.querySelector('.ui-list-pane-total').textContent") == "5 of 5"


def test_view_filter_does_not_rebuild_rows_and_rederives_the_tab_stop(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    p.evaluate("() => { window.__rowB = document.querySelector('[data-testid=fr-row-b]'); }")
    p.evaluate("() => window.__pane.setViewFilter(window.__even)")
    out = p.evaluate(
        """() => ({same: document.querySelector('[data-testid=fr-row-b]') === window.__rowB,
                  stops: Array.from(document.querySelectorAll('.ui-list-pane-row')).filter((r) => r.tabIndex === 0).map((r) => r.dataset.testid)})"""
    )
    assert out == {"same": True, "stops": ["fr-row-b"]}  # a hidden first row gave up the stop


def test_view_filter_combines_with_the_query(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{filter: {placeholder: 'Filter', testid: 'fr-filter'}}")
    p.evaluate("() => window.__pane.setViewFilter(window.__even)")
    p.get_by_test_id("fr-filter").fill("agent-d")
    assert _visible_ids(p) == ["d"]
    p.get_by_test_id("fr-filter").fill("agent-a")  # visible by query, hidden by the view filter
    assert _visible_ids(p) == []
    p.get_by_test_id("fr-filter").fill("")
    assert _visible_ids(p) == ["b", "d"]
    p.evaluate("() => window.__pane.setViewFilter(null)")
    assert _visible_ids(p) == ["a", "b", "c", "d", "e"]


def test_view_filter_is_the_only_filter_without_a_filter_option(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{filter: undefined}")
    assert p.evaluate("() => !!document.querySelector('.ui-list-pane-filter')") is False
    p.evaluate("() => window.__pane.setViewFilter(window.__even)")
    assert _visible_ids(p) == ["b", "d"]


def test_set_view_filter_rejects_a_non_function(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    assert "takes a function or null" in _throws(p, "window.__pane.setViewFilter('x')")


def test_view_filter_announces_the_count_only_when_it_changes(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    assert _status(p) == ""
    p.evaluate("() => window.__pane.setViewFilter(window.__even)")
    assert _status(p) == "2 results"  # the first call with a filter announces
    # Same shown count with a different predicate: the status is not rewritten.
    p.evaluate("() => { document.querySelector('.ui-list-pane-status').textContent = 'sentinel'; }")
    p.evaluate("() => window.__pane.setViewFilter((i) => ['a', 'c'].indexOf(i.id) !== -1)")
    assert _status(p) == "sentinel"
    p.evaluate("() => window.__pane.setViewFilter((i) => i.id === 'a')")
    assert _status(p) == "1 result"
    # Clearing the filter clears the status and forgets the last count, so the next call announces.
    p.evaluate("() => window.__pane.setViewFilter(null)")
    assert _status(p) == ""
    p.evaluate("() => window.__pane.setViewFilter((i) => i.id === 'a')")
    assert _status(p) == "1 result"


def test_view_filter_with_no_match_announces_the_empty_text(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{emptyText: (q) => q ? 'Nothing for ' + q : 'No chats match these filters'}")
    p.evaluate("() => window.__pane.setViewFilter(() => false)")
    assert _status(p) == "No chats match these filters"
    expect(p.locator(".ui-list-pane-empty .ui-empty-title")).to_have_text(
        "No chats match these filters"
    )


def test_set_query_stays_silent_even_with_a_view_filter(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{filter: {placeholder: 'Filter', testid: 'fr-filter'}}")
    p.evaluate("() => window.__pane.setViewFilter(window.__even)")
    assert _status(p) == "2 results"
    p.evaluate("() => window.__pane.setQuery('agent-b')")
    assert _status(p) == ""
    assert _visible_ids(p) == ["b"]


def test_a_query_alone_still_announces_every_keystroke(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{filter: {placeholder: 'Filter', testid: 'fr-filter'}}")
    f = p.get_by_test_id("fr-filter")
    f.fill("agent")
    assert _status(p) == "5 results"
    p.evaluate("() => { document.querySelector('.ui-list-pane-status').textContent = 'sentinel'; }")
    f.press("End")
    f.press_sequentially("-")  # agent- : still 5 shown, but a query-only pane announces as before
    assert _status(p) == "5 results"


# ── focus ───────────────────────────────────────────────────────────────────


def test_hiding_the_focused_row_moves_focus_to_the_first_visible_row(engine_page: Page) -> None:
    """Falsification: skip the fallback and focus drops to <body>."""
    p = engine_page
    _mount(p)
    p.get_by_test_id("fr-row-a").focus()
    assert _focused(p) == "fr-row-a"
    p.evaluate("() => window.__pane.setViewFilter(window.__even)")
    assert _focused(p) == "fr-row-b"
    assert p.evaluate("() => document.activeElement.tabIndex") == 0
    # Focus on a row that stays visible is left alone.
    p.get_by_test_id("fr-row-d").focus()
    p.evaluate("() => window.__pane.setViewFilter((i) => ['b', 'd'].indexOf(i.id) !== -1)")
    assert _focused(p) == "fr-row-d"


def test_focus_outside_the_list_is_left_alone(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    p.get_by_test_id("fr-new").focus()
    p.evaluate("() => window.__pane.setViewFilter(window.__even)")
    assert _focused(p) == "fr-new"


def test_hiding_every_row_moves_focus_to_the_empty_action(engine_page: Page) -> None:
    p = engine_page
    _mount(
        p,
        "{emptyAction: {label: 'Clear filters', testid: 'fr-empty-act', onClick: () => { window.__cleared = (window.__cleared || 0) + 1; }}}",
    )
    p.get_by_test_id("fr-row-c").focus()
    p.evaluate("() => window.__pane.setViewFilter(() => false)")
    assert _focused(p) == "fr-empty-act"
    p.keyboard.press("Enter")
    assert p.evaluate("() => window.__cleared") == 1


def test_hiding_every_row_without_an_action_focuses_the_empty_title(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{emptyText: 'No chats match'}")
    p.get_by_test_id("fr-row-c").focus()
    p.evaluate("() => window.__pane.setViewFilter(() => false)")
    out = p.evaluate(
        """() => { const a = document.activeElement; return {title: a.classList.contains('ui-empty-title'), tabindex: a.getAttribute('tabindex'), text: a.textContent}; }"""
    )
    assert out == {"title": True, "tabindex": "-1", "text": "No chats match"}
    assert _focused(p) != "BODY"


def test_a_sessions_push_with_a_view_filter_keeps_the_filter_and_focus(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    p.evaluate("() => window.__pane.setViewFilter(window.__even)")
    p.get_by_test_id("fr-row-d").focus()
    p.evaluate("() => window.__pane.setItems(window.__mk(['a', 'b', 'c', 'd', 'e', 'f']))")
    assert _visible_ids(p) == ["b", "d"]
    assert _focused(p) == "fr-row-d"
    # The focused row's chat disappears from the push: focus falls to a visible row, never <body>.
    p.evaluate("() => window.__pane.setItems(window.__mk(['a', 'b', 'c', 'e']))")
    assert _visible_ids(p) == ["b"]
    assert _focused(p) == "fr-row-b"


def test_a_sessions_push_that_leaves_nothing_visible_focuses_the_empty_state(
    engine_page: Page,
) -> None:
    p = engine_page
    _mount(p, "{emptyAction: {label: 'Clear filters', testid: 'fr-empty-act', onClick() {}}}")
    p.evaluate("() => window.__pane.setViewFilter(window.__even)")
    p.get_by_test_id("fr-row-d").focus()
    p.evaluate("() => window.__pane.setItems(window.__mk(['a', 'c', 'e']))")
    assert _visible_ids(p) == []
    assert _focused(p) == "fr-empty-act"


# ── emptyAction ─────────────────────────────────────────────────────────────


def test_empty_action_shows_only_when_items_exist_and_all_are_hidden(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{emptyAction: {label: 'Clear filters', testid: 'fr-empty-act', onClick() {}}}")
    act = p.get_by_test_id("fr-empty-act")
    assert act.count() == 1  # built once, at construction
    expect(act).to_be_hidden()
    p.evaluate("() => window.__pane.setViewFilter(window.__even)")
    expect(act).to_be_hidden()  # some rows still show
    p.evaluate("() => window.__pane.setViewFilter(() => false)")
    expect(act).to_be_visible()
    expect(act).to_have_accessible_name("Clear filters")
    p.evaluate("() => window.__pane.setViewFilter(null)")
    expect(act).to_be_hidden()
    assert p.evaluate("() => document.querySelectorAll('[data-testid=fr-empty-act]').length") == 1


def test_empty_action_never_shows_for_a_pane_with_no_items(engine_page: Page) -> None:
    p = engine_page
    _mount(
        p,
        "{items: [], emptyAction: {label: 'Clear filters', testid: 'fr-empty-act', onClick() {}}, emptyText: 'No chats yet'}",
    )
    expect(p.get_by_test_id("fr-empty-act")).to_be_hidden()
    p.evaluate("() => window.__pane.setViewFilter(() => false)")
    expect(p.get_by_test_id("fr-empty-act")).to_be_hidden()
    expect(p.locator(".ui-list-pane-empty")).to_be_visible()


def test_empty_action_shows_for_a_query_that_hides_everything(engine_page: Page) -> None:
    p = engine_page
    _mount(
        p,
        "{filter: {placeholder: 'Filter', testid: 'fr-filter'}, emptyAction: {label: 'Clear filters', testid: 'fr-empty-act', onClick() {}}}",
    )
    p.get_by_test_id("fr-filter").fill("zzz-nothing")
    expect(p.get_by_test_id("fr-empty-act")).to_be_visible()
    p.get_by_test_id("fr-filter").fill("")
    expect(p.get_by_test_id("fr-empty-act")).to_be_hidden()


def test_empty_action_variant_and_gap(engine_page: Page) -> None:
    p = engine_page
    _mount(
        p,
        "{emptyAction: {label: 'Clear filters', testid: 'fr-empty-act', variant: 'primary', onClick() {}}}",
    )
    p.evaluate("() => window.__pane.setViewFilter(() => false)")
    act = p.get_by_test_id("fr-empty-act")
    expect(act).to_be_visible()
    expect(act).to_have_class(re.compile(r"\bbtn-filled-primary\b"))
    gap = p.evaluate(
        "() => { const a = document.querySelector('[data-testid=fr-empty-act]');"
        " const t = a.parentElement.querySelector('.ui-empty-title');"
        " return a.getBoundingClientRect().top - t.getBoundingClientRect().bottom; }"
    )
    assert gap >= 8, gap
    # Default stays secondary.
    _mount(p, "{emptyAction: {label: 'Clear filters', testid: 'fr-empty-act', onClick() {}}}")
    p.evaluate("() => window.__pane.setViewFilter(() => false)")
    expect(p.get_by_test_id("fr-empty-act")).to_have_class(re.compile(r"\bbtn-outlined-primary\b"))
    assert 'unknown variant "loud"' in _throws(
        p,
        "App.ui.listPane({title: 'x', items: [], emptyAction: {label: 'x', variant: 'loud', onClick() {}}})",
    )


def test_empty_action_needs_label_and_on_click(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    assert "emptyAction needs label and onClick" in _throws(
        p, "App.ui.listPane({title: 'x', items: [], emptyAction: {label: 'x'}})"
    )


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_labelled_and_described(engine_page: Page, theme: str) -> None:
    p = engine_page
    _mount(
        p,
        "{items: [{id: 'a', label: 'Chat a', time: '9:00', meta: 'agent-a', snippet: 'the quarterly budget draft', testid: 'fr-row-a', onSelect() {}}, {id: 'b', label: 'Chat b', meta: 'agent-b', testid: 'fr-row-b', onSelect() {}}], emptyAction: {label: 'Clear filters', testid: 'fr-empty-act', onClick() {}}}",
        theme,
    )
    assert_controls_labelled_and_described(p, "#harness-root")
    p.evaluate("() => window.__pane.setViewFilter(() => false)")
    assert_controls_labelled_and_described(p, "#harness-root")
