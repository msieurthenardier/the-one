"""The routes a router or app serves, with their full paths (sortie 34).

``fastapi`` 0.168 no longer copies an included router's routes into the parent's ``routes``:
it keeps one entry without a ``path`` that wraps the original router and the prefix it was
included under. A test that lists routes walks through here, so that a route in a sub-router
is not silently left out.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any


def iter_routes(routes: Iterable[Any], prefix: str = "") -> Iterator[tuple[str, Any]]:
    """``(full path, route)`` for every route in ``routes``, included routers walked."""
    for route in routes:
        original = getattr(route, "original_router", None)
        if original is not None:
            context = getattr(route, "include_context", None)
            yield from iter_routes(original.routes, prefix + (getattr(context, "prefix", "") or ""))
            continue
        path = getattr(route, "path", None)
        if path is not None:
            yield prefix + path, route
