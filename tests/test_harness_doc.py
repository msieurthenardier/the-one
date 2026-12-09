"""Unit tests (unmarked) for the contract harness document builder (M39 F4 L2, DD3).

``tests/browser/_harness_doc.py`` builds the whole ``App.ui`` harness as one escaped HTML
document. No browser here; the contract lanes are the end-to-end check.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from browser import _harness_doc as hd
from browser import _ui_engines

SCRIPT_CLOSE = re.compile(r"</script>", re.I)


def test_document_order_and_shape() -> None:
    doc = hd.harness_document("dark")
    assert doc.startswith("<!doctype html>")
    head, body = doc.rsplit("</head>\n<body>", 1)  # a CSS comment may say "<body>"
    # the @layer statement is the first style tag, then each index css file in order
    assert re.search(r'<head>\s*<meta charset="utf-8">\s*<style>@layer ', head)
    assert head.count("\n<style>") == 1 + len(hd.index_css_paths())
    # icons.js first, then each index script in order (all in head, as add_script_tag had
    # them), then the sentinel; the body holds only the root
    positions = [
        head.index(f"//# sourceURL={p.name}\n")
        for p in [hd.STATIC_DIR / "js" / "icons.js", *hd.index_ui_script_paths()]
    ]
    assert positions == sorted(positions)
    assert head.index(hd.SENTINEL) > positions[-1]
    assert body.startswith('<div id="harness-root" data-theme="dark"')
    assert "color: var(--fg); background: var(--bg)" in body


def test_theme_is_asserted() -> None:
    with pytest.raises(AssertionError):
        hd.harness_document("sepia")


def test_one_script_close_per_script() -> None:
    doc = hd.harness_document("dark")
    scripts = 1 + len(hd.index_ui_script_paths()) + 1  # icons.js, ui scripts, sentinel
    assert len(SCRIPT_CLOSE.findall(doc)) == scripts


def test_widget_frame_round_trips_with_only_script_closes_replaced() -> None:
    src = (hd.STATIC_DIR / "js" / "ui" / "widget-frame.js").read_text()
    assert "</script" in src  # the reason escaping exists
    escaped = re.sub(r"</(script)", r"<\\/\1", src, flags=re.I)
    assert escaped in hd.harness_document("dark")
    assert escaped.replace("<\\/script", "</script") == src


def _fake_tree(tmp_path: Path, monkeypatch, js_text: str) -> Path:
    static = tmp_path / "static"
    (static / "css").mkdir(parents=True)
    (static / "js" / "ui").mkdir(parents=True)
    (static / "js" / "icons.js").write_text("window.icons = 1;")
    (static / "css" / "a.css").write_text("a { color: red }")
    asset = static / "js" / "ui" / "a.js"
    asset.write_text(js_text)
    (static / "index.html").write_text(
        "<style>@layer base, components;</style>\n"
        '<link rel="stylesheet" href="/static/css/a.css">\n'
        '<script src="/static/js/ui/a.js"></script>\n'
    )
    monkeypatch.setattr(hd, "STATIC_DIR", static)
    monkeypatch.setattr(hd, "INDEX_HTML", static / "index.html")
    monkeypatch.setitem(hd._cache, "key", None)
    # restored with the key at teardown, so a fake prefix never outlives the test
    monkeypatch.setitem(hd._cache, "prefix", "")
    return asset


def test_raw_html_comment_open_raises(tmp_path, monkeypatch) -> None:
    _fake_tree(tmp_path, monkeypatch, "var s = '<!-- x';")
    with pytest.raises(ValueError, match="<!--"):
        hd.harness_document("dark")


def test_close_sequences_are_escaped_case_insensitively(tmp_path, monkeypatch) -> None:
    _fake_tree(tmp_path, monkeypatch, "var s = '</SCRIPT>' + '</Script >'; var a = 0; // i-->0")
    doc = hd.harness_document("dark")
    assert len(SCRIPT_CLOSE.findall(doc)) == 3  # icons.js, a.js, sentinel
    assert "<\\/SCRIPT>" in doc and "<\\/Script >" in doc


def test_cache_rebuilds_on_an_asset_change_and_a_new_asset(tmp_path, monkeypatch) -> None:
    asset = _fake_tree(tmp_path, monkeypatch, "var one = 1;")
    assert "var one = 1;" in hd.harness_document("dark")
    asset.write_text("var two = 2;")
    st = asset.stat()
    os.utime(asset, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000))
    doc = hd.harness_document("dark")
    assert "var two = 2;" in doc and "var one = 1;" not in doc
    # a new asset listed in index.html is picked up in the same process
    (hd.STATIC_DIR / "js" / "ui" / "b.js").write_text("var bee = 3;")
    index = hd.INDEX_HTML
    index.write_text(index.read_text() + '<script src="/static/js/ui/b.js"></script>\n')
    st = index.stat()
    os.utime(index, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000))
    assert "var bee = 3;" in hd.harness_document("dark")


def test_the_cached_part_is_built_once_when_nothing_changes(monkeypatch) -> None:
    hd.harness_document("dark")
    calls: list[int] = []
    monkeypatch.setattr(hd, "_build_prefix", lambda *a: calls.append(1) or "")
    hd.harness_document("light")
    assert calls == []


def test_font_urls_never_reach_the_document() -> None:
    # served from the widget sink, /static/fonts/... would resolve to the sink and be counted
    doc = hd.harness_document("dark")
    assert "@font-face" in doc  # fonts.css is part of the harness
    assert "/static/fonts/" not in doc
    assert hd.FONT_NEUTRAL_URL in doc


def test_neutralize_font_urls_is_narrow() -> None:
    css = "a{src:url('/static/fonts/A.woff2') format('x')} b{src:url(\"/static/fonts/B.woff2\")}"
    out = hd.neutralize_font_urls(css)
    assert out == "a{src:url(data:,) format('x')} b{src:url(data:,)}"
    other = "i{background:url('/static/img/x.png')}"
    assert hd.neutralize_font_urls(other) == other


def test_dark_and_light_differ_only_in_data_theme() -> None:
    dark = hd.harness_document("dark")
    light = hd.harness_document("light")
    assert dark != light
    # the CSS has its own data-theme selectors; only the root element differs
    root = '<div id="harness-root" data-theme="'
    assert dark.replace(root + "dark", root + "light") == light


def test_ui_engines_re_exports_the_builder_names() -> None:
    for name in (
        "INDEX_HTML",
        "STATIC_DIR",
        "index_css_paths",
        "index_layer_statement",
        "index_ui_script_paths",
    ):
        assert getattr(_ui_engines, name) is getattr(hd, name)
