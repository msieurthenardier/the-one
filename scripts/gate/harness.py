"""The gate's harness lists and glob helpers (M39 F1 L2, M39 F4 DD9, sortie 32 DD2, DD3).

Paths whose change can change how every browser test runs (``HARNESS``), the offline history
tools that no browser test depends on (``OFFLINE_TOOLS``) and the paths that can break WebKit
with nothing in a Chromium-only gate to see it (``ENGINE_HARNESS``). Standard library only: the
floor fallback loads this module with the history package unimportable.
"""

from __future__ import annotations

import re


def glob_regex(pattern: str) -> re.Pattern[str]:
    """``**`` crosses directories, ``*`` and ``?`` stay inside one path segment."""
    out: list[str] = []
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
            continue
        if pattern.startswith("**", i):
            out.append(".*")
            i += 2
            continue
        if ch == "*":
            out.append("[^/]*")
        elif ch == "?":
            out.append("[^/]")
        else:
            out.append(re.escape(ch))
        i += 1
    return re.compile("".join(out) + r"\Z")


def glob_match(pattern: str, path: str) -> bool:
    return glob_regex(pattern).match(path) is not None


HARNESS = (
    "tests/browser/conftest.py",
    "tests/conftest.py",
    "tests/browser/_ui_engines.py",
    "tests/browser/_harness_doc.py",
    "tests/browser/_app_spawn.py",
    "tests/browser/_app_pool.py",
    "tests/browser/_floor.py",
    "scripts/run-tests.sh",
    "scripts/standard_gate.sh",
    "scripts/gate/**",
    # The gate imports most of this directory (``stage`` takes the catalog, the record and the
    # failure store from it) and `doodlebug.toml` sets the picker's scope, so a change to either
    # shapes every gate.
    "scripts/test_history/**",
    "doodlebug.toml",
    "Makefile",
    "pyproject.toml",
    "uv.lock",
)

# The offline tools of the history directory: the gate imports neither, so they are not
# harness (``paths.floor_trigger`` checks this list first).
OFFLINE_TOOLS = (
    "scripts/test_history/catalog_cli.py",
    "scripts/test_history/__main__.py",
)

# The engine harness (M39 F4 DD9): paths whose change can break WebKit with nothing in a
# Chromium-only gate to see it, so the gate asks for both engines. Most entries are also in
# HARNESS; `scripts/setup-webkit-userland.sh` and the widget sink (`tests/browser/_widget_sink.py`,
# `scripts/widget_sink.py`, which serve the combined harness document the WebKit escape battery
# loads) are the exceptions. A Playwright bump (pyproject.toml, uv.lock) is the likeliest WebKit
# breaker. Not `ci/tasks/browser.yml`: a local WebKit run does not exercise it. Every non-glob
# entry must exist on disk (tests/test_gate_select.py).
ENGINE_HARNESS = (
    "tests/browser/_ui_engines.py",
    "tests/browser/_harness_doc.py",
    "tests/browser/_widget_sink.py",
    "scripts/widget_sink.py",
    "tests/browser/conftest.py",
    "scripts/setup-webkit-userland.sh",
    "scripts/run-tests.sh",
    "Makefile",
    "pyproject.toml",
    "uv.lock",
)


def engine_harness_match(path: str) -> bool:
    return any(glob_match(g, path) for g in ENGINE_HARNESS)
