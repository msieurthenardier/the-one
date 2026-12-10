"""The floor: browser tests that run in every capped gate (M40 F3 DD7, DD9).

``@pytest.mark.floor(kind, name, cases=None)`` marks a test as part of the area floor (one happy
path per main area, plus the contract of the most-used ``App.ui`` factories) or the security
floor (the checks that must never go unrun). ``name`` is an entry of ``AREAS`` or ``SECURITY``
below; ``tests/test_floor_set.py`` guards the set (every entry has a test, every mark names an
entry, at most 40 items under both engines).

``cases`` names parametrize cases without the engine prefix; the default is the first case under
each engine. With ``THE_ONE_FLOOR_CASES=1`` (the crash fallback and the guard) the collection
hook in ``conftest.py`` keeps only those items of a floor-marked function. The selection logic
is ``scripts.test_map.testfiles.floor_items``, shared with the cap stage.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from scripts.test_map import testfiles

AREAS: tuple[str, ...] = (
    "chats",  # a message sent and a reply shown
    "agents",  # create, edit and delete an agent
    "library",  # a Library MCP editor: save, cancel and test
    "settings",  # the settings navigation and its picker
    "knowledge",  # the knowledge grid over real inventory
    "connectors",  # the Library connector page's sections
    "gleepglorp",  # a GleepGlorp chat starts, replies and opens its drawer
    "shell",  # the router commits a route once the area has mounted
    "providers",  # first-start provider setup
    "mcp",  # creating an MCP server
    "ui-contracts",  # the App.ui notice and the modal-dialog Escape rule
    "chart-corpus",  # the chart format validator accepts every valid corpus file
    "api-errors",  # the API error shapes every page consumes (fetchJson, fieldErrors)
)
SECURITY: tuple[str, ...] = (
    "widget-sandbox",  # the widget frame is sandboxed and its policy cannot be loosened
    "widget-links",  # a widget cannot open a connection through a link or reroute one
    "oauth-callback",  # the cross-site OAuth callback and a forged OAuth message
    "credential-wiring",  # the page's credential and an agent's stored MCP credentials
    "markdown-sanitization",  # markdown renders script and unsafe hrefs as inert text
)


def filter_items(items: Sequence[Any]) -> tuple[list[Any], list[Any]]:
    """``(kept, removed)`` of collected pytest *items* under ``THE_ONE_FLOOR_CASES``.

    A function carrying a ``floor`` mark keeps the items its marks select (the union over its
    marks); an item of a function with no ``floor`` mark is untouched."""
    by_function: dict[str, list[Any]] = {}
    for item in items:
        by_function.setdefault(testfiles.function_of(item.nodeid), []).append(item)
    removed_ids: set[int] = set()
    for group in by_function.values():
        marks = [m for item in group for m in item.iter_markers(name="floor")]
        if not marks:
            continue
        by_id = {item.nodeid: item for item in group}
        keep: set[str] = set()
        for mark in {_cases_of(m) for m in marks}:
            keep.update(testfiles.floor_items(list(by_id), mark))
        removed_ids.update(id(item) for item in group if item.nodeid not in keep)
    kept = [item for item in items if id(item) not in removed_ids]
    return kept, [item for item in items if id(item) in removed_ids]


def _cases_of(mark: Any) -> tuple[str, ...] | None:
    cases = mark.kwargs.get("cases", mark.args[2] if len(mark.args) > 2 else None)
    return None if cases is None else tuple(cases)
