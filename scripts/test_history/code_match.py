"""The code match: the resolver's hits joined to the catalog, freshness precedence applied
(M40 F3 DD4).

``scripts.test_map.per_test_resolve`` says which recorded test items ran the code a change
touches. A hit is only as good as the record behind it, so this module keeps a hit only when the
catalog function it maps to is ``fresh`` (DD6): the test's body and the code it ran are unchanged
since the store recorded it. ``stale``, ``missing``, ``unknown`` and ``shared`` functions keep no
measured hit (they are counted, so the caller can see what was set aside). The one exception is a
store newer than the base (every status ``unknown`` for that single reason): precedence is off,
every mapped hit counts and a warning says so.

This joins and filters; it does not order. Ranking is the caller's job (Flight 3 Leg 2).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from scripts.test_history import aliases, catalog, freshness
from scripts.test_map import per_test
from scripts.test_map.per_test_resolve import Hits

STORE_NEWER_WARNING = "per-test store is newer than the base: freshness ignored"


@dataclass
class Measured:
    """Hits per **catalog item**, after the freshness filter."""

    function_hits: dict[str, int] = field(default_factory=dict)
    file_hits: dict[str, int] = field(default_factory=dict)
    # catalog item -> the breadths (users per unit) of the kept hits: the store items' lists,
    # concatenated where several store items map to one catalog item. Keys: the kept hit items.
    breadths: dict[str, list[int]] = field(default_factory=dict)
    # canonical function id -> the least breadth over its store items, taken before the
    # freshness filter (every status counts; only functions in the universe)
    reached: dict[str, int] = field(default_factory=dict)
    dropped: dict[str, int] = field(default_factory=dict)  # status -> functions set aside
    dropped_unmapped: int = 0  # store items whose function maps to no current function
    warnings: list[str] = field(default_factory=list)
    hits: Hits | None = None  # the resolver's diagnostics, passed through


def universe_items(cat: catalog.Catalog) -> dict[str, list[str]]:
    """``{function id: its collected items}`` of a catalog: the *universe* ``measured`` takes."""
    return {r["test"]: list(r["items"]) for r in catalog.collected_records(cat)}


def _catalog_item(
    store_item: str, canonical: str, universe: Mapping[str, Sequence[str]]
) -> str | None:
    """The item the store item becomes: the canonical function plus the item's parametrize suffix
    when the catalog has it, else the function's representative (first collected) item."""
    items = universe.get(canonical) or ()
    if not items:
        return None
    suffix = store_item[len(per_test.base_id(store_item)) :]
    wanted = canonical + suffix
    return wanted if wanted in items else items[0]


def measured(
    hits: Hits,
    fresh: freshness.Result | None,
    universe: Mapping[str, Sequence[str]],
    index: aliases.Index,
) -> Measured:
    """The *hits* mapped to catalog items, kept per DD4's precedence.

    *universe* maps each current (collected) function id to its items, in catalog order (see
    ``universe_items``); *index* is the alias index ``freshness.alias_index`` builds, the one
    ``annotate`` uses; *fresh* is the freshness result for the catalog (``None`` is treated as
    every function ``unknown``, so nothing is kept)."""
    out = Measured(hits=hits)
    ignore = bool(fresh is not None and fresh.store_newer)
    if ignore:
        out.warnings.append(STORE_NEWER_WARNING)
    statuses = fresh.statuses if fresh is not None else {}
    functions = set(universe)
    canon: dict[str, str] = {}
    unmapped: set[str] = set()
    set_aside: dict[str, set[str]] = {}
    paired: set[tuple[str, str]] = set()  # (store item, catalog item) whose breadths are in
    for source, target in ((hits.function, out.function_hits), (hits.file, out.file_hits)):
        for store_item, n in source.items():
            base = per_test.base_id(store_item)
            if base not in canon:
                canon[base] = aliases.canonical(base, functions, index)
            func = canon[base]
            if func not in functions:
                unmapped.add(store_item)
                continue
            narrow = min(hits.breadths.get(store_item) or (), default=None)
            if narrow is not None:
                out.reached[func] = min(out.reached.get(func, narrow), narrow)
            status = statuses.get(func, freshness.UNKNOWN)
            if not ignore and status != freshness.FRESH:
                set_aside.setdefault(status, set()).add(func)
                continue
            item = _catalog_item(store_item, func, universe)
            if item is None:
                continue
            target[item] = target.get(item, 0) + n
            if (store_item, item) not in paired:
                paired.add((store_item, item))
                out.breadths.setdefault(item, []).extend(hits.breadths.get(store_item, ()))
    out.dropped_unmapped = len(unmapped)
    out.dropped = {s: len(f) for s, f in sorted(set_aside.items())}
    return out
