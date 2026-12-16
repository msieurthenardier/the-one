# ruff: noqa: E501  (inline JS snippets are evaluated verbatim)
"""Engine-parametrized contract tests for ``App.ui.imageViewer`` (sortie 29 L3, flight DD11, AC5,
AC6, AC7): the in-app viewer with zoom and pan, built on ``App.ui.modal``. The harness has no
server, so ``App.ui.toolImage.url`` is stubbed to a PNG data URI. Chromium and WebKit; lane
``contracts-chat``. Assertions read the viewer's own ``state()`` (zoom is CSS pixels per stored
pixel) and the visible controls; never pixel positions of the image.
"""

from __future__ import annotations

import pytest
from browser._tool_image_page import BAD_URI, IMAGE_ID, load_with_url, png_uri
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser

OPEN_JS = """(args) => {
  const opener = document.createElement('button');
  opener.type = 'button'; opener.textContent = 'View'; opener.setAttribute('data-testid', 'opener');
  document.getElementById('harness-root').appendChild(opener);
  window.__v = App.ui.imageViewer({sessionId: 'chat-1', imageId: args.id, width: args.w, height: args.h});
  window.__v.open(opener);
  return true;
}"""


def _open(page: Page, w: int, h: int, uri: str | None = None, size=(1280, 720)) -> None:
    page.set_viewport_size({"width": size[0], "height": size[1]})
    load_with_url(page, uri or png_uri(w, h))
    page.evaluate(OPEN_JS, {"id": IMAGE_ID, "w": w, "h": h})
    expect(page.locator('[data-testid="image-viewer"]')).to_be_visible()
    # the first measurement happens after layout
    page.wait_for_function("() => __v.state().fit > 0 && __v.state().fit <= 1")


def _s(page: Page) -> dict:
    return page.evaluate("() => __v.state()")


def _level(page: Page) -> str:
    return page.locator('[data-testid="image-viewer-level"]').inner_text().strip()


def _pressed(page: Page, tid: str) -> str:
    return page.locator(f'[data-testid="{tid}"]').get_attribute("aria-pressed")


def test_opens_at_fit_with_names_toolbar_and_a_tall_viewport(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    dlg = page.locator('[data-testid="image-viewer"]')
    expect(dlg.locator("h2")).to_have_text("Image from a tool")
    expect(dlg.locator(".ui-image-viewer-size")).to_have_text("1600 × 900")
    vp = page.locator('[data-testid="image-viewer-viewport"]')
    expect(vp).to_have_attribute("role", "group")
    expect(vp).to_have_attribute("tabindex", "0")
    expect(vp).to_have_attribute("aria-label", "Image viewer: plus and minus zoom, arrow keys pan")
    expect(vp.locator("img")).to_have_attribute("alt", "Image from a tool")
    assert vp.locator("img").evaluate("el => el.draggable") is False
    out = page.locator('[data-testid="image-viewer-level"]')
    assert out.evaluate("el => el.tagName") == "OUTPUT"
    # <output> is an implicit status region: named, and silent until the user acts (4.1.3)
    expect(out).to_have_attribute("aria-label", "Zoom level")
    expect(out).to_have_attribute("aria-live", "off")
    s = _s(page)
    assert s["zoom"] == s["fit"] < 1
    assert _level(page) == f"{round(s['fit'] * 100)}%"
    expect(page.locator('[data-testid="image-viewer-zoom-out"]')).to_be_disabled()
    expect(page.locator('[data-testid="image-viewer-zoom-in"]')).to_be_enabled()
    assert _pressed(page, "image-viewer-fit") == "true"
    assert _pressed(page, "image-viewer-actual") == "false"
    assert vp.bounding_box()["height"] >= 0.6 * 720
    assert (
        page.evaluate("() => document.activeElement.getAttribute('data-testid')")
        == "image-viewer-viewport"
    )
    expect(page.locator('[data-testid="image-viewer-close"]')).to_have_text("Close")
    page.locator('[data-testid="image-viewer-zoom-in"]').click()
    assert out.get_attribute("aria-live") is None  # armed by the first user action
    page.locator('[data-testid="image-viewer-fit"]').click()
    expect(dlg).to_contain_text(
        "Drag to pan when zoomed in. Keys: + and − zoom, 0 fits, 1 shows 100%, arrows pan, Esc closes."
    )
    # the whole image is visible at Fit: the scaled image fits inside the viewport
    img = vp.locator("img").bounding_box()
    box = vp.bounding_box()
    assert img["width"] <= box["width"] + 1 and img["height"] <= box["height"] + 1


def test_zoom_steps_by_1_25_between_fit_and_400_percent_with_disabled_ends(
    engine_page: Page,
) -> None:
    page = engine_page
    _open(page, 1600, 900)
    fit = _s(page)["fit"]
    zin = page.locator('[data-testid="image-viewer-zoom-in"]')
    zout = page.locator('[data-testid="image-viewer-zoom-out"]')
    zin.click()
    assert _s(page)["zoom"] == pytest.approx(fit * 1.25)
    assert _pressed(page, "image-viewer-fit") == "false"
    expect(zout).to_be_enabled()
    zout.click()
    assert _s(page)["zoom"] == pytest.approx(fit)
    expect(zout).to_be_disabled()
    for _ in range(40):
        if zin.is_disabled():
            break
        zin.click()
    assert _s(page)["zoom"] == pytest.approx(4.0)
    assert _level(page) == "400%"
    expect(zin).to_be_disabled()
    # a step from 400% lands on 400/1.25 = 320%
    zout.click()
    assert _level(page) == "320%"


def test_focus_moves_off_a_zoom_button_that_disables_itself(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    zin = page.locator('[data-testid="image-viewer-zoom-in"]')
    zout = page.locator('[data-testid="image-viewer-zoom-out"]')

    def focused() -> str:
        return page.evaluate(
            "() => document.activeElement && document.activeElement.getAttribute('data-testid')"
        )

    zin.click()
    zout.focus()
    zout.press("Enter")  # back to Fit: zoom out disables itself while it holds focus
    expect(zout).to_be_disabled()
    assert focused() == "image-viewer-zoom-in"
    zin.focus()
    for _ in range(40):
        if zin.is_disabled():
            break
        zin.press("Enter")
    expect(zin).to_be_disabled()
    assert focused() == "image-viewer-zoom-out"


def test_fit_and_100_percent_toggle_and_report_pressed(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    page.locator('[data-testid="image-viewer-actual"]').click()
    assert _s(page)["zoom"] == pytest.approx(1.0)
    assert _level(page) == "100%"
    assert _pressed(page, "image-viewer-actual") == "true"
    assert _pressed(page, "image-viewer-fit") == "false"
    page.locator('[data-testid="image-viewer-fit"]').click()
    s = _s(page)
    assert s["zoom"] == pytest.approx(s["fit"]) and s["panX"] == 0 and s["panY"] == 0
    assert _pressed(page, "image-viewer-fit") == "true"
    assert _pressed(page, "image-viewer-actual") == "false"


def test_a_small_image_fits_at_100_percent_and_never_upscales(engine_page: Page) -> None:
    page = engine_page
    _open(page, 200, 120)
    s = _s(page)
    assert s["fit"] == 1 and s["zoom"] == 1
    assert _level(page) == "100%"
    assert _pressed(page, "image-viewer-fit") == "true"
    assert _pressed(page, "image-viewer-actual") == "true"
    expect(page.locator('[data-testid="image-viewer-zoom-out"]')).to_be_disabled()


def test_keys_on_the_viewport_zoom_fit_and_pan(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    fit = _s(page)["fit"]
    kb = page.keyboard
    kb.press("+")
    assert _s(page)["zoom"] == pytest.approx(fit * 1.25)
    kb.press("-")
    assert _s(page)["zoom"] == pytest.approx(fit)
    kb.press("=")
    assert _s(page)["zoom"] == pytest.approx(fit * 1.25)
    kb.press("1")
    assert _s(page)["zoom"] == pytest.approx(1.0)
    kb.press("ArrowLeft")
    assert _s(page)["panX"] == 40
    kb.press("ArrowUp")
    assert _s(page)["panY"] == 40
    kb.press("ArrowRight")
    kb.press("ArrowRight")
    assert _s(page)["panX"] == -40
    kb.press("ArrowDown")
    kb.press("ArrowDown")
    assert _s(page)["panY"] == -40
    kb.press("0")
    s = _s(page)
    assert s["zoom"] == pytest.approx(fit) and s["panX"] == 0 and s["panY"] == 0


def test_the_level_output_is_not_rewritten_while_the_zoom_is_unchanged(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    page.keyboard.press("1")
    page.evaluate(
        """() => {
          const out = document.querySelector('[data-testid="image-viewer-level"]');
          window.__muts = 0;
          new MutationObserver((r) => { window.__muts += r.length; }).observe(
            out, {childList: true, characterData: true, subtree: true});
        }"""
    )
    for key in ("ArrowLeft", "ArrowUp", "ArrowRight", "ArrowDown", "ArrowLeft"):
        page.keyboard.press(key)
    assert _s(page)["panX"] != 0 or _s(page)["panY"] != 0
    page.wait_for_timeout(50)  # observers deliver in a microtask; this is slack only
    assert page.evaluate("() => window.__muts") == 0
    page.keyboard.press("+")
    page.wait_for_function("() => window.__muts > 0")


def test_keys_do_nothing_when_the_viewport_is_not_focused(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    page.locator('[data-testid="image-viewer-fit"]').focus()
    fit = _s(page)["fit"]
    page.keyboard.press("+")
    assert _s(page)["zoom"] == pytest.approx(fit)


def test_zooming_keeps_the_viewport_centre_and_the_pan_is_clamped(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    page.keyboard.press("1")
    vp = page.locator('[data-testid="image-viewer-viewport"]')
    vw = vp.evaluate("el => el.clientWidth")
    # a long drag to the left stops where the image's right edge meets the viewport's
    box = vp.bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx - 3000, cy, steps=4)
    page.mouse.up()
    s = _s(page)
    assert s["panX"] == pytest.approx(-(1600 - vw) / 2)
    # zooming back out scales the pan with the zoom, so the centre stays fixed, then clamps
    before = s["panX"]
    page.keyboard.press("-")
    after = _s(page)
    limit = max(0, (1600 * after["zoom"] - vw) / 2)
    assert after["zoom"] == pytest.approx(0.8)
    assert after["panX"] == pytest.approx(max(-limit, before * 0.8))


def test_dragging_pans_by_the_pointer_delta_and_sets_cursor_classes(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    vp = page.locator('[data-testid="image-viewer-viewport"]')
    # at Fit there is nothing to pan
    assert "is-pannable" not in vp.get_attribute("class")
    page.keyboard.press("1")
    assert "is-pannable" in vp.get_attribute("class")
    assert vp.evaluate("el => getComputedStyle(el).cursor") == "grab"
    box = vp.bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx - 60, cy - 25, steps=3)
    assert "is-dragging" in vp.get_attribute("class")
    assert vp.evaluate("el => getComputedStyle(el).cursor") == "grabbing"
    page.mouse.up()
    s = _s(page)
    assert s["panX"] == pytest.approx(-60) and s["panY"] == pytest.approx(-25)
    assert "is-dragging" not in vp.get_attribute("class")


def test_dragging_at_fit_does_not_pan(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    box = page.locator('[data-testid="image-viewer-viewport"]').bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx - 80, cy, steps=3)
    page.mouse.up()
    assert _s(page)["panX"] == 0


def test_a_view_at_fit_stays_at_fit_when_the_window_resizes(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    before = _s(page)["fit"]
    page.set_viewport_size({"width": 800, "height": 600})
    page.wait_for_function("(f) => __v.state().fit < f", arg=before)
    s = _s(page)
    assert s["zoom"] == pytest.approx(s["fit"])
    assert _level(page) == f"{round(s['fit'] * 100)}%"


def test_a_zoomed_view_survives_a_resize_and_stays_clamped(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    page.keyboard.press("1")
    page.set_viewport_size({"width": 700, "height": 600})
    page.wait_for_function(
        "() => document.querySelector('[data-testid=image-viewer-viewport]').clientWidth < 700"
    )
    s = _s(page)
    assert s["zoom"] == pytest.approx(1.0)


def test_escape_closes_and_focus_returns_to_the_opener(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    page.keyboard.press("Escape")
    expect(page.locator('[data-testid="image-viewer"]')).to_have_count(0)
    assert page.evaluate(
        "() => document.activeElement === document.querySelector('[data-testid=opener]')"
    )


def test_close_button_closes_and_returns_focus(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    page.locator('[data-testid="image-viewer-close"]').click()
    expect(page.locator('[data-testid="image-viewer"]')).to_have_count(0)
    assert page.evaluate(
        "() => document.activeElement === document.querySelector('[data-testid=opener]')"
    )


def test_an_image_that_will_not_load_shows_the_note_and_disables_the_controls(
    engine_page: Page,
) -> None:
    page = engine_page
    page.set_viewport_size({"width": 1280, "height": 720})
    load_with_url(page, BAD_URI)
    page.evaluate(OPEN_JS, {"id": IMAGE_ID, "w": 1600, "h": 900})
    dlg = page.locator('[data-testid="image-viewer"]')
    note = dlg.locator('[role="note"]')
    expect(note).to_be_visible()
    expect(note).to_contain_text("Image not available")
    expect(note).to_contain_text(IMAGE_ID)
    for tid in ("zoom-in", "zoom-out", "fit", "actual"):
        expect(page.locator(f'[data-testid="image-viewer-{tid}"]')).to_be_disabled()
    expect(page.locator('[data-testid="image-viewer-close"]')).to_be_enabled()


def test_a_narrow_short_window_wraps_the_toolbar_and_the_dialog_fits(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900, size=(360, 480))
    box = page.locator('[data-testid="image-viewer"]').evaluate(
        "el => { const c = el.querySelector('.modal-dialog-chooser') || el; const r = c.getBoundingClientRect(); return {l: r.left, t: r.top, r: r.right, b: r.bottom}; }"
    )
    assert box["l"] >= 0 and box["t"] >= 0 and box["r"] <= 360.5 and box["b"] <= 480.5
    close = page.locator('[data-testid="image-viewer-close"]').bounding_box()
    assert close["x"] >= 0 and close["x"] + close["width"] <= 360.5
    for tid in ("zoom-in", "zoom-out", "fit", "actual"):
        b = page.locator(f'[data-testid="image-viewer-{tid}"]').bounding_box()
        assert b["x"] >= 0 and b["x"] + b["width"] <= 360.5, tid
    vp = page.locator('[data-testid="image-viewer-viewport"]').bounding_box()
    assert vp["height"] >= 100 and vp["y"] + vp["height"] <= 480.5


def test_the_page_does_not_scroll_while_the_viewer_is_open(engine_page: Page) -> None:
    page = engine_page
    _open(page, 1600, 900)
    page.keyboard.press("1")
    for key in ("ArrowDown", "ArrowDown", "ArrowRight", "+", "-"):
        page.keyboard.press(key)
    assert page.evaluate("() => [window.scrollX, window.scrollY]") == [0, 0]
