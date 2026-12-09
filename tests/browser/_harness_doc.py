"""The contract harness as one escaped document (M39 F4 L2, DD3).

``harness_document(theme)`` returns the whole ``App.ui`` harness as a single HTML string: the
``@layer`` order statement and every index CSS file as inline ``<style>`` tags in ``<head>``;
``icons.js`` and every ``js/ui/`` script as inline ``<script>`` tags after them, still in
``<head>`` (each with a ``//# sourceURL=`` line); a sentinel script; then ``<body>`` holding only
the themed ``#harness-root``. Scripts stay in ``<head>`` as the old ``add_script_tag`` sequence
had them, for fidelity. Root-relative ``@font-face`` URLs would resolve against the sink's http
origin under ``goto`` and count as stray requests in the widget escape battery, so
``neutralize_font_urls`` rewrites them to ``url(data:,)`` (flight log, "Gate fix 1").
Load order is derived from ``static/index.html`` (never a hardcoded list).

Imports neither pytest nor Playwright: ``_widget_sink.py`` (also used by
``scripts/widget_sink.py``) serves it, and ``_ui_engines.load_harness`` sets it as page content.

The theme-independent part is cached per process, keyed on ``index.html`` and every asset's
``(path, st_mtime_ns)``, so an edited asset rebuilds it. ``</script`` and ``</style`` are escaped
case-insensitively (``widget-frame.js`` holds two inside string literals); a raw ``<!--`` has no
safe escape that fits every context, so it raises.
"""

from __future__ import annotations

import re
from pathlib import Path

STATIC_DIR = Path(__file__).resolve().parents[2] / "the_one" / "interfaces" / "web" / "static"
INDEX_HTML = STATIC_DIR / "index.html"

SENTINEL = "window.__harnessReady = true;"

_SCRIPT_CLOSE = re.compile(r"</(script)", re.I)
_STYLE_CLOSE = re.compile(r"</(style)", re.I)


def _index_text() -> str:
    return INDEX_HTML.read_text()


def index_layer_statement() -> str:
    m = re.search(r"<style>\s*(@layer [^<]+?;)\s*</style>", _index_text())
    assert m, "no @layer order statement found in static/index.html"
    return m.group(1)


def index_css_paths() -> list[Path]:
    hrefs = re.findall(r'<link[^>]+href="/static/(css/[^"]+\.css)"', _index_text())
    return [STATIC_DIR / h for h in hrefs]


def index_ui_script_paths() -> list[Path]:
    srcs = re.findall(r'<script[^>]+src="/static/(js/ui/[^"]+\.js)"', _index_text())
    return [STATIC_DIR / s for s in srcs]


def _escape(text: str, pattern: re.Pattern[str], name: str) -> str:
    if "<!--" in text:
        raise ValueError(
            f"harness asset {name} contains '<!--', which the document builder rejects"
        )
    return pattern.sub(r"<\\/\1", text)


_FONT_URL = re.compile(r"""url\(\s*(['"]?)/static/fonts/[^)]*\)""")
FONT_NEUTRAL_URL = "url(data:,)"


def neutralize_font_urls(css: str) -> str:
    """Point every ``url(/static/fonts/...)`` at an empty data URL.

    The old loader injected CSS into ``about:blank``, where those root-relative URLs never
    resolved, so no font was fetched. As one document served from the widget sink they resolve
    to the sink and WebKit fetches the font at first text layout, which the escape battery
    counts as an escaped request. A data URL never touches the network and the family falls
    back, exactly as before; the sink keeps counting every path."""
    return _FONT_URL.sub(FONT_NEUTRAL_URL, css)


def _css_tag(text: str, name: str) -> str:
    text = neutralize_font_urls(text)
    return f"<style>\n{_escape(text, _STYLE_CLOSE, name)}\n</style>\n"


def _js_tag(text: str, name: str) -> str:
    return f"<script>\n{_escape(text, _SCRIPT_CLOSE, name)}\n//# sourceURL={name}\n</script>"


_cache: dict[str, object] = {"key": None, "prefix": ""}


def _build_prefix(css: list[Path], scripts: list[Path], layer: str) -> str:
    parts = [
        '<!doctype html>\n<html>\n<head>\n<meta charset="utf-8">\n',
        f"<style>{layer}</style>\n",  # text starts with "@layer": a contract test reads it
    ]
    parts += [_css_tag(p.read_text(), p.name) for p in css]
    parts += [_js_tag(p.read_text(), p.name) for p in scripts]
    parts.append(f"<script>{SENTINEL}</script>")
    parts.append("</head>\n<body>")
    return "".join(parts)


def _prefix() -> str:
    css = index_css_paths()
    scripts = [STATIC_DIR / "js" / "icons.js", *index_ui_script_paths()]
    layer = index_layer_statement()
    key = tuple((str(p), p.stat().st_mtime_ns) for p in (INDEX_HTML, *css, *scripts))
    if _cache["key"] != (key, layer):
        _cache["prefix"] = _build_prefix(css, scripts, layer)
        _cache["key"] = (key, layer)
    return str(_cache["prefix"])


def harness_document(theme: str) -> str:
    """The full harness document for ``theme`` (``dark`` or ``light``)."""
    assert theme in ("dark", "light"), theme
    root = (
        f'<div id="harness-root" data-theme="{theme}" '
        'style="color: var(--fg); background: var(--bg)"></div></body></html>'
    )
    return _prefix() + root
