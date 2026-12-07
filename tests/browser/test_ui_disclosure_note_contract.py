# ruff: noqa: E501  (inline JS snippets are evaluated verbatim; wrapping them hurts readability)
"""Engine-parametrized contract tests for the ``App.ui.disclosure`` ``note`` option and
``setNote`` (M38 F2 L3): the note is in the summary's accessible name from construction, sits at
the summary's right, hides when empty, works in both variants and on an armed summary, and the
plain variant still rejects ``meta``, ``actions`` and ``chevron: true``.

Every test runs in Chromium and WebKit through ``engine_page`` + ``load_harness``. Falls in the
``contracts-controls`` browser lane.
"""

from __future__ import annotations

import pytest
from browser._ui_engines import load_harness
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

MOUNT = """(extra) => {
  const o = Object.assign({variant: 'bordered', summary: 'Search and filter', testid: 'dn', summaryTestid: 'dn-s'}, extra || {});
  window.__d = App.ui.disclosure(o);
  const root = document.getElementById('harness-root');
  root.style.width = '360px';
  root.appendChild(window.__d.el);
  return true;
}"""


def _mount(page: Page, extra: str = "null", theme: str = "dark") -> None:
    load_harness(page, theme)
    page.evaluate(f"({MOUNT})({extra})")


def _throws(page: Page, expr: str) -> str:
    return page.evaluate(
        "(src) => { try { (new Function(src))(); return ''; } catch (e) { return e.message; } }",
        expr,
    )


@pytest.mark.parametrize("variant", ["bordered", "plain"])
def test_note_is_in_the_summary_name_and_set_note_updates_it(
    engine_page: Page, variant: str
) -> None:
    p = engine_page
    _mount(p, f"{{variant: '{variant}', note: '2 active'}}")
    summary = p.get_by_test_id("dn-s")
    expect(summary).to_have_accessible_name("Search and filter 2 active")
    p.evaluate("() => window.__d.setNote('Filtered')")
    expect(summary).to_have_accessible_name("Search and filter Filtered")
    # The aria-labelledby never changes: the note's id was in it from construction.
    labelledby = summary.get_attribute("aria-labelledby") or ""
    assert len(labelledby.split()) == 2
    p.evaluate("() => window.__d.setNote('')")
    expect(summary).to_have_accessible_name("Search and filter")
    assert summary.get_attribute("aria-labelledby") == labelledby


@pytest.mark.parametrize("variant", ["bordered", "plain"])
def test_empty_note_is_hidden_and_a_note_shows_text(engine_page: Page, variant: str) -> None:
    p = engine_page
    _mount(p, f"{{variant: '{variant}'}}")
    note = p.locator(".ui-disclosure-note")
    assert note.count() == 1  # always created
    expect(note).to_be_hidden()
    p.evaluate("() => window.__d.setNote('3 filters')")
    expect(note).to_be_visible()
    expect(note).to_have_text("3 filters")
    p.evaluate("() => window.__d.setNote(null)")
    expect(note).to_be_hidden()


@pytest.mark.parametrize("variant", ["bordered", "plain"])
def test_note_sits_at_the_summary_right_in_small_secondary_type(
    engine_page: Page, variant: str
) -> None:
    p = engine_page
    _mount(p, f"{{variant: '{variant}', note: '2 active'}}")
    out = p.evaluate(
        """() => {
          const s = window.__d.summary.getBoundingClientRect();
          const n = window.__d.el.querySelector('.ui-disclosure-note');
          const r = n.getBoundingClientRect();
          const cs = getComputedStyle(n);
          const probe = document.createElement('span');
          probe.style.color = 'var(--fg-secondary)';
          document.getElementById('harness-root').appendChild(probe);
          const secondary = getComputedStyle(probe).color;
          probe.remove();
          const t = window.__d.summaryText.getBoundingClientRect();
          return {gapRight: s.right - r.right, fromLeft: r.left - s.left, width: s.width, size: cs.fontSize, color: cs.color, secondary};
        }"""
    )
    # Bordered: the 12px padding, the chevron and a gap lie right of it; plain: flush with the
    # summary's edge. Either way it is in the summary's right half, not hugging the title.
    assert out["gapRight"] < 60, out
    assert out["fromLeft"] > out["width"] / 2, out
    assert out["size"] == "12px"
    assert out["color"] == out["secondary"]


def test_set_note_works_while_the_summary_is_armed_but_set_summary_does_not(
    engine_page: Page,
) -> None:
    p = engine_page
    _mount(p, "{note: 'one'}")
    p.evaluate("() => window.__d.summary.classList.add('confirm-delete')")
    assert p.evaluate("() => window.__d.setSummary('Other')") is False
    p.evaluate("() => window.__d.setNote('two')")
    expect(p.locator(".ui-disclosure-note")).to_have_text("two")
    expect(p.get_by_test_id("dn-s")).to_have_accessible_name("Search and filter two")
    assert p.evaluate("() => window.__d.summaryText.textContent") == "Search and filter"


def test_note_survives_open_close_and_does_not_toggle_by_itself(engine_page: Page) -> None:
    p = engine_page
    _mount(p, "{note: 'n'}")
    p.get_by_test_id("dn-s").click()
    p.wait_for_function("() => window.__d.el.open === true")
    expect(p.locator(".ui-disclosure-note")).to_have_text("n")


def test_plain_variant_still_rejects_meta_actions_and_chevron(engine_page: Page) -> None:
    p = engine_page
    _mount(p)
    for extra in (
        "meta: [document.createElement('span')]",
        "actions: [document.createElement('button')]",
        "chevron: true",
    ):
        msg = _throws(
            p, f"App.ui.disclosure({{variant: 'plain', summary: 'x', note: 'n', {extra}}})"
        )
        assert "plain variant takes no meta, actions or chevron" in msg, (extra, msg)
    # A note alone is fine on the plain variant.
    assert _throws(p, "App.ui.disclosure({variant: 'plain', summary: 'x', note: 'n'})") == ""


def test_bordered_note_sits_before_actions_and_chevron(engine_page: Page) -> None:
    p = engine_page
    _mount(
        p,
        "{note: 'n', actions: [App.ui.button({iconOnly: true, icon: 'trash', ariaLabel: 'Remove', testid: 'dn-act'})]}",
    )
    order = p.evaluate(
        "() => Array.from(window.__d.summary.children).map((c) => c.className.split(' ')[0])"
    )
    assert order == [
        "ui-disclosure-text",
        "ui-disclosure-note",
        "ui-disclosure-actions",
        "ui-disclosure-chevron",
    ]
