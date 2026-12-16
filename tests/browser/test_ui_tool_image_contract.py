# ruff: noqa: E501  (inline JS snippets are evaluated verbatim)
"""Engine-parametrized contract tests for ``App.ui.toolImage`` (sortie 29 L3, flight DD11, AC3,
AC4, AC7): the compact preview card for a stored tool image. The disk harness has no server, so
``App.ui.toolImage.url`` is stubbed to a PNG data URI (or to a broken one for the not-available
state). Chromium and WebKit; lane ``contracts-chat``.
"""

from __future__ import annotations

import pytest
from browser._tool_image_page import BAD_URI, IMAGE_ID, load_with_url, png_uri
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

MAKE_JS = """(args) => {
  const host = document.createElement('div');
  host.id = 'host';
  host.style.width = args.width + 'px';
  document.getElementById('harness-root').appendChild(host);
  window.__layouts = 0;
  const c = App.ui.toolImage({sessionId: 'chat-1', imageId: args.id, testid: 'chat-image', onLayout: () => { window.__layouts++; }});
  host.appendChild(c.el);
  const fig = c.el;
  const img = fig.querySelector('img');
  return {
    ariaDisabled: fig.querySelector('[data-testid=chat-image-view]').getAttribute('aria-disabled'),
    nativelyDisabled: fig.querySelector('[data-testid=chat-image-view]').disabled,
    caption: fig.querySelector('.ui-tool-image-label').textContent,
    ratio: fig.querySelector('.ui-tool-image-frame').style.aspectRatio,
    attrs: [img.getAttribute('loading'), img.getAttribute('decoding'), img.getAttribute('alt'), img.draggable],
    srcAfterAttrs: img.getAttribute('src') !== null,
  };
}"""


def _make(page: Page, uri: str, width: int = 500, image_id: str = IMAGE_ID):
    load_with_url(page, uri)
    return page.evaluate(MAKE_JS, {"width": width, "id": image_id})


def test_card_structure_before_and_after_load(engine_page: Page) -> None:
    page = engine_page
    before = _make(page, png_uri(400, 250))
    # state at construction, before the load event: nothing is known yet
    # View stays in the tab order (aria-disabled, not native) until the load (WCAG 4.1.2)
    assert before["ariaDisabled"] == "true" and before["nativelyDisabled"] is False
    assert before["caption"] == "Image from a tool"
    assert before["ratio"] == ""
    # alt is empty: the figcaption names the image (WCAG 1.1.1, no duplicate announcement)
    assert before["attrs"] == ["lazy", "async", "", False]
    fig = page.locator('[data-testid="chat-image"]')
    expect(fig).to_have_attribute("data-image-id", IMAGE_ID)
    assert fig.evaluate("el => el.tagName") == "FIGURE"
    view = page.locator('[data-testid="chat-image-view"]')
    expect(view).to_be_enabled()
    expect(view).not_to_have_attribute("aria-disabled", "true")
    expect(view).to_have_attribute("aria-label", "View image")
    assert view.inner_text().strip() == "View"
    assert (
        page.locator("figcaption")
        .inner_text()
        .replace("\n", " ")
        .startswith("Image from a tool · 400 × 250")
    )
    assert (
        page.locator(".ui-tool-image-size")
        .evaluate("el => getComputedStyle(el).fontFamily")
        .lower()
        .find("mono")
        >= 0
    )
    assert (
        page.locator(".ui-tool-image-frame").evaluate("el => el.style.aspectRatio") == "400 / 250"
    )
    assert page.evaluate("() => window.__layouts") == 1
    assert page.evaluate("() => window.__urls") == ["chat-1/" + IMAGE_ID]


def test_card_is_320_wide_and_never_wider_than_its_container(engine_page: Page) -> None:
    page = engine_page
    _make(page, png_uri(400, 250), width=500)
    expect(page.locator('[data-testid="chat-image-view"]')).to_be_enabled()
    assert (
        page.locator('[data-testid="chat-image"]').evaluate(
            "el => el.getBoundingClientRect().width"
        )
        == 320
    )
    page.evaluate("() => { document.getElementById('host').style.width = '200px'; }")
    assert (
        page.locator('[data-testid="chat-image"]').evaluate(
            "el => el.getBoundingClientRect().width"
        )
        <= 200
    )


def test_a_tall_image_keeps_its_box_within_the_height_cap(engine_page: Page) -> None:
    page = engine_page
    _make(page, png_uri(100, 900))
    expect(page.locator('[data-testid="chat-image-view"]')).to_be_enabled()
    h = page.locator(".ui-tool-image-frame").evaluate("el => el.getBoundingClientRect().height")
    assert h <= 400.5
    fit = page.locator("img.ui-tool-image-img").evaluate("el => getComputedStyle(el).objectFit")
    assert fit == "contain"


def test_a_failed_load_becomes_the_not_available_note_with_the_id_and_no_view_button(
    engine_page: Page,
) -> None:
    page = engine_page
    _make(page, BAD_URI)
    note = page.locator('[data-testid="chat-image-missing"]')
    expect(note).to_be_visible()
    expect(note).to_have_attribute("role", "note")
    expect(note).to_contain_text("Image not available")
    expect(note).to_contain_text(IMAGE_ID)
    assert (
        page.locator(".ui-tool-image-missing-id")
        .evaluate("el => getComputedStyle(el).fontFamily")
        .lower()
        .find("mono")
        >= 0
    )
    assert page.locator('[data-testid="chat-image"] button').count() == 0
    assert page.locator('[data-testid="chat-image"] img').count() == 0
    assert note.evaluate("el => getComputedStyle(el).borderTopStyle") == "dashed"
    assert page.evaluate("() => window.__layouts") == 1


def test_view_opens_a_fresh_viewer_and_focus_returns_to_view(engine_page: Page) -> None:
    page = engine_page
    _make(page, png_uri(400, 250))
    view = page.locator('[data-testid="chat-image-view"]')
    expect(view).to_be_enabled()
    view.click()
    dlg = page.locator('[data-testid="image-viewer"]')
    expect(dlg).to_be_visible()
    expect(dlg.locator("h2")).to_have_text("Image from a tool")
    page.keyboard.press("Escape")
    expect(dlg).to_have_count(0)
    assert (
        page.evaluate(
            "() => document.activeElement && document.activeElement.getAttribute('data-testid')"
        )
        == "chat-image-view"
    )
    # a second click builds a new viewer: zoom state is not carried over
    view.click()
    expect(page.locator('[data-testid="image-viewer"]')).to_be_visible()
    assert page.locator('[data-testid="image-viewer-fit"]').get_attribute("aria-pressed") == "true"


def test_a_narrow_card_keeps_view_visible_and_wraps_the_caption(engine_page: Page) -> None:
    page = engine_page
    _make(page, png_uri(400, 250), width=220)
    view = page.locator('[data-testid="chat-image-view"]')
    expect(view).to_be_enabled()
    fb = page.locator('[data-testid="chat-image"]').bounding_box()
    vb = view.bounding_box()
    assert vb["x"] >= fb["x"] and vb["x"] + vb["width"] <= fb["x"] + fb["width"] + 0.5
    label = page.locator(".ui-tool-image-label")
    # the caption wraps instead of clipping, so "· W × H" stays readable (WCAG 1.4.4, 1.4.10)
    assert label.evaluate("el => getComputedStyle(el).textOverflow") != "ellipsis"
    assert label.evaluate("el => el.scrollWidth <= el.clientWidth") is True
    assert label.evaluate("el => el.getBoundingClientRect().height") > 20  # two lines


def test_the_card_text_is_never_html(engine_page: Page) -> None:
    page = engine_page
    _make(page, BAD_URI, image_id="<b>x</b>")
    note = page.locator('[data-testid="chat-image-missing"]')
    expect(note).to_contain_text("<b>x</b>")
    assert note.locator("b").count() == 0
