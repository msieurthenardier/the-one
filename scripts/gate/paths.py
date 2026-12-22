"""The gate's path triggers and engines (sortie 32 DD2, DD3, DD6).

Pure functions of changed paths. Imports only ``scripts.gate.harness`` (never anything from
the history package), so the floor fallback can load it with history unimportable.

- ``floor_trigger(path)``: the path can change what the app does or how the harness runs it, so
  the floor (every area and security entry) runs.
- ``browser_relevant(path)``: the path can change a browser test's outcome (the floor trigger,
  the browser tests, the shared test helpers and fixtures), so a ranking may add tests.
"""

from __future__ import annotations

from scripts.gate.harness import (
    ENGINE_HARNESS,
    HARNESS,
    OFFLINE_TOOLS,
    engine_harness_match,
    glob_match,
)

BOTH_ENGINES = ("chromium", "webkit")

# the_one/ files that are documentation, not behavior
_APP_DOCS = ("the_one/agents.md", "the_one/**/README.md")
_APP = "the_one/**"

_BROWSER_RELEVANT_EXTRA = (
    "tests/browser/**",
    "tests/_*.py",
    "tests/conftest.py",
    "tests/fixtures/**",
)


def _any(patterns: tuple[str, ...], path: str) -> bool:
    return any(glob_match(g, path) for g in patterns)


def floor_trigger(path: str) -> bool:
    """True when *path* makes the gate run the floor."""
    if glob_match(_APP, path):
        return not _any(_APP_DOCS, path)
    if _any(OFFLINE_TOOLS, path):
        return False
    return _any(HARNESS, path) or _any(ENGINE_HARNESS, path)


def browser_relevant(path: str) -> bool:
    """True when *path* can change a browser test's outcome (ranked may run)."""
    return floor_trigger(path) or _any(_BROWSER_RELEVANT_EXTRA, path)


def floor_runs(paths: list[str]) -> bool:
    return any(floor_trigger(p) for p in paths)


def ranked_runs(paths: list[str]) -> bool:
    return any(browser_relevant(p) for p in paths)


def gate_engines(
    changed: list[str] | None, not_computable: str = ""
) -> tuple[list[str] | None, str]:
    """``(engines, why)`` for a change: both engines (with the reason) when the change was not
    computable (*not_computable* is its reason) or a changed path is in the engine harness;
    ``(None, "")`` otherwise, meaning the caller's ``THE_ONE_TEST_ENGINES`` (Chromium from the
    Makefile)."""
    if not_computable:
        return list(BOTH_ENGINES), f"change not computable: {not_computable}"
    hits = [p for p in changed or [] if engine_harness_match(p)]
    if hits:
        shown = ", ".join(hits[:3]) + (f" (+{len(hits) - 3} more)" if len(hits) > 3 else "")
        return list(BOTH_ENGINES), f"engine harness changed: {shown}"
    return None, ""
