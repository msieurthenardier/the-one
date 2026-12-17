# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""Engine-parametrized contract tests for ``App.ui.notice`` (M31 F6 L04, flight DD4): a
transcript line, muted or danger, that is not a live region. Chromium and WebKit through
``engine_page`` + ``load_harness`` (no app spawn); falls in the ``contracts-chat`` lane.
"""

from __future__ import annotations

import json

import pytest
from browser._ui_engines import load_harness
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser


def _mount(page: Page, opts: str) -> None:
    load_harness(page)
    page.evaluate(
        """(opts) => {
          window.__n = App.ui.notice(Object.assign({testid: 'n-root'}, opts));
          document.getElementById('harness-root').appendChild(__n.el);
        }""",
        json.loads(opts),
    )


@pytest.mark.floor("area", "ui-contracts")
def test_muted_is_the_default_and_text_is_set_as_text(engine_page: Page) -> None:
    _mount(engine_page, '{"body": "<b>not html</b>"}')
    node = engine_page.get_by_test_id("n-root")
    expect(node).to_have_text("<b>not html</b>")
    assert engine_page.evaluate("() => __n.el.className") == "ui-notice ui-notice--muted"
    assert engine_page.evaluate("() => __n.el.querySelectorAll('b').length") == 0


def test_tones_differ_in_colour_and_unknown_tone_throws(engine_page: Page) -> None:
    page = engine_page
    _mount(page, '{"body": "Quiet"}')
    muted = page.evaluate("() => getComputedStyle(__n.el).color")
    page.evaluate(
        "() => { const d = App.ui.notice({tone: 'danger', body: 'Bad', testid: 'n-bad'}); document.getElementById('harness-root').appendChild(d.el); }"
    )
    danger = page.evaluate(
        "() => getComputedStyle(document.querySelector('[data-testid=n-bad]')).color"
    )
    assert muted != danger
    assert (
        page.evaluate("() => document.querySelector('[data-testid=n-bad]').className")
        == "ui-notice ui-notice--danger"
    )
    err = page.evaluate(
        "() => { try { App.ui.notice({tone: 'loud'}); return null; } catch (e) { return e.message; } }"
    )
    assert "unknown tone" in err


def test_not_a_live_region(engine_page: Page) -> None:
    _mount(engine_page, '{"body": "Line"}')
    attrs = engine_page.evaluate(
        "() => ({role: __n.el.getAttribute('role'), live: __n.el.getAttribute('aria-live'), tab: __n.el.getAttribute('tabindex')})"
    )
    assert attrs == {"role": None, "live": None, "tab": None}


def test_set_replaces_with_text_node_or_empties(engine_page: Page) -> None:
    page = engine_page
    _mount(page, '{"body": "First"}')
    page.evaluate(
        "() => { const b = document.createElement('a'); b.href = '#x'; b.textContent = 'Link'; __n.set(b); }"
    )
    expect(page.get_by_role("link", name="Link")).to_have_count(1)
    page.evaluate("() => __n.set('Second')")
    expect(page.get_by_test_id("n-root")).to_have_text("Second")
    assert page.evaluate("() => __n.el.children.length") == 0
    page.evaluate("() => __n.set(null)")
    expect(page.get_by_test_id("n-root")).to_have_text("")


def test_no_body_and_a_long_unbroken_word_stay_inside(engine_page: Page) -> None:
    page = engine_page
    load_harness(page)
    page.evaluate(
        """() => {
          const frame = document.createElement('div');
          frame.style.cssText = 'display: flex; flex-direction: column; width: 240px;';
          window.__empty = App.ui.notice({testid: 'n-empty'});
          window.__long = App.ui.notice({body: 'x'.repeat(200), testid: 'n-long'});
          frame.appendChild(__empty.el); frame.appendChild(__long.el);
          document.getElementById('harness-root').appendChild(frame);
          window.__frame = frame;
        }"""
    )
    assert page.evaluate("() => __empty.el.textContent") == ""
    assert page.evaluate("() => __long.el.scrollWidth <= __frame.clientWidth + 1") is True


def test_unframed_dom_is_unchanged_by_the_framed_options(engine_page: Page) -> None:
    _mount(engine_page, '{"body": "Plain"}')
    assert engine_page.evaluate("() => __n.el.outerHTML") == (
        '<div class="ui-notice ui-notice--muted" data-testid="n-root">Plain</div>'
    )
    # `action` without `framed` is ignored: the DOM stays the plain one.
    engine_page.evaluate(
        "() => { const d = App.ui.notice({body: 'P', action: document.createElement('button')}); window.__d = d; }"
    )
    assert engine_page.evaluate("() => __d.el.outerHTML") == (
        '<div class="ui-notice ui-notice--muted">P</div>'
    )


def _mount_framed(page: Page) -> None:
    load_harness(page)
    page.evaluate(
        """() => {
          const frame = document.createElement('div');
          frame.style.cssText = 'display: flex; flex-direction: column; width: 600px;';
          const btn = document.createElement('button');
          btn.type = 'button'; btn.textContent = 'Continue';
          window.__n = App.ui.notice({framed: true, body: 'Ran out of room', action: btn, testid: 'n-root'});
          frame.appendChild(__n.el);
          document.getElementById('harness-root').appendChild(frame);
        }"""
    )


def test_framed_dom_classes_icon_and_action_placement(engine_page: Page) -> None:
    page = engine_page
    _mount_framed(page)
    shape = page.evaluate(
        """() => ({
          cls: __n.el.className,
          kids: Array.from(__n.el.childNodes).map((n) => n.nodeType + ':' + (n.className || '')),
          iconHidden: __n.el.firstElementChild.getAttribute('aria-hidden'),
          iconSvg: __n.el.firstElementChild.querySelectorAll('svg').length,
          body: __n.el.querySelector('.ui-notice-body').textContent,
          action: __n.el.querySelector('.ui-notice-action > button').textContent,
          role: __n.el.getAttribute('role'),
          live: __n.el.getAttribute('aria-live'),
        })"""
    )
    assert shape["cls"] == "ui-notice ui-notice--muted ui-notice--framed"
    assert shape["kids"] == ["1:ui-notice-icon", "1:ui-notice-body", "1:ui-notice-action"]
    assert shape["iconHidden"] == "true" and shape["iconSvg"] == 1
    assert shape["body"] == "Ran out of room" and shape["action"] == "Continue"
    assert shape["role"] is None and shape["live"] is None
    # The action sits at the right edge of the row; the row hugs the left (not centred).
    geo = page.evaluate(
        """() => {
          const r = __n.el.getBoundingClientRect();
          const a = __n.el.querySelector('.ui-notice-action').getBoundingClientRect();
          return {alignSelf: getComputedStyle(__n.el).alignSelf, rowLeft: r.left,
                  parentLeft: __n.el.parentElement.getBoundingClientRect().left,
                  gapToRight: r.right - a.right, border: getComputedStyle(__n.el).borderTopWidth};
        }"""
    )
    assert geo["alignSelf"] != "center"
    assert abs(geo["rowLeft"] - geo["parentLeft"]) < 1
    assert geo["gapToRight"] < 16 and geo["border"] == "1px"


def test_framed_set_keeps_the_icon_and_the_action(engine_page: Page) -> None:
    page = engine_page
    _mount_framed(page)
    page.evaluate("() => __n.set('Second')")
    assert page.evaluate("() => __n.el.querySelector('.ui-notice-body').textContent") == "Second"
    assert page.evaluate("() => __n.el.children.length") == 3
    page.evaluate("() => __n.set(null)")
    assert page.evaluate("() => __n.el.querySelector('.ui-notice-body').textContent") == ""
    assert page.evaluate("() => __n.el.querySelectorAll('svg, button').length") == 2


def test_framed_without_action_has_no_action_span(engine_page: Page) -> None:
    page = engine_page
    load_harness(page)
    page.evaluate(
        "() => { window.__n = App.ui.notice({framed: true, body: 'x'}); document.getElementById('harness-root').appendChild(__n.el); }"
    )
    assert page.evaluate("() => __n.el.querySelectorAll('.ui-notice-action').length") == 0
    assert page.evaluate("() => __n.el.children.length") == 2


def test_destroy_is_safe_to_repeat(engine_page: Page) -> None:
    page = engine_page
    _mount(page, '{"body": "Stay"}')
    page.evaluate("() => { __n.destroy(); __n.destroy(); }")
    expect(page.get_by_test_id("n-root")).to_have_text("Stay")
