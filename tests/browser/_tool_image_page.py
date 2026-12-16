# ruff: noqa: E501  (the inline JS snippet is evaluated verbatim)
"""Shared builders for the tool image contract tests (sortie 29 L3): PNG data URIs standing in
for the stored-image route (``App.ui.toolImage.url`` is stubbed on the disk harness, which has
no server) and the harness load."""

from __future__ import annotations

import base64
import io

from browser._ui_engines import load_harness
from PIL import Image
from playwright.sync_api import Page

IMAGE_ID = "img_0123456789abcdef"
BAD_URI = "data:image/png;base64,AAAA"  # decodes to nothing: the load fails


def png_uri(width: int, height: int) -> str:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), (40, 120, 200)).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def load_with_url(page: Page, uri: str, theme: str = "dark") -> None:
    """Load the harness and make the route URL resolve to ``uri``."""
    load_harness(page, theme)
    page.evaluate(
        "(u) => { window.__urls = []; App.ui.toolImage.url = (s, i) => { window.__urls.push(s + '/' + i); return u; }; }",
        uri,
    )
