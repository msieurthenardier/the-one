"""Following a test through its aliases (M40 F2 DD5): pure functions over alias dicts.

An ``alias`` record says function ``old`` is now function ``new``. The store's aliases and the
in-memory ones of a sync (one mint can appear in both, with one ``id``) are built into an
``Index`` once per read; every function here takes that index. ``universe`` is a set of function
ids (callers holding items reduce them with ``classify.base_of``); with no universe (``None`` or
empty: no catalog) every id maps to itself, so a missing catalog never moves history.

``ts`` orders the choice among the aliases of one id (latest first, equal ``ts`` by file order,
later first); it does not constrain hops, because ``ts`` is the mint time in whichever worktree
synced, not the order of the renames.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from scripts.test_history import classify

MAX_STEPS = 200_000  # a safety cap on one walk; every realistic graph ends far below it


@dataclass
class Index:
    """The aliases by ``old`` and by ``new``, each list ordered by ``ts`` then file order."""

    forward: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    reverse: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    rank: dict[int, int] = field(default_factory=dict, repr=False)  # id(alias) -> sort position
    _reach: tuple[Any, set[str]] | None = field(default=None, repr=False)

    def __bool__(self) -> bool:
        return bool(self.forward)

    def key(self, alias: dict[str, Any]) -> int:
        return self.rank[id(alias)]


def build_index(aliases: Iterable[dict[str, Any]]) -> Index:
    """An ``Index`` of *aliases*, one per ``id`` (the first seen wins), in the given file order."""
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for a in aliases:
        ident = a.get("id")
        if ident is not None:
            if ident in seen:
                continue
            seen.add(ident)
        if isinstance(a.get("old"), str) and isinstance(a.get("new"), str):
            unique.append(a)
    ordered = sorted(enumerate(unique), key=lambda p: (p[1].get("ts") or "", p[0]))
    index = Index()
    for rank, (_, a) in enumerate(ordered):
        index.rank[id(a)] = rank
        index.forward.setdefault(a["old"], []).append(a)
        index.reverse.setdefault(a["new"], []).append(a)
    return index


def store_aliases(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in records if r.get("kind") == "alias"]


def _reach(universe: set[str] | frozenset[str], index: Index) -> set[str]:
    """The ids that can reach the universe through aliases (the universe's own ids included),
    from one reverse breadth-first pass, cached per ``(index, universe)``."""
    cached = index._reach
    if cached is not None and cached[0] is universe:
        return cached[1]
    seen = {u for u in universe if u in index.reverse}
    queue = list(seen)
    while queue:
        node = queue.pop()
        for a in index.reverse.get(node, ()):
            if a["old"] not in seen:
                seen.add(a["old"])
                queue.append(a["old"])
    index._reach = (universe, seen)
    return seen


def canonical(function: str, universe: set[str] | frozenset[str] | None, index: Index) -> str:
    """The live function that *function*'s history belongs to, else *function* itself.

    A function in the universe maps to itself (identity wins, whatever aliases exist). Otherwise
    a depth-first walk over the aliases whose ``old`` is the current id, each node's outgoing
    aliases latest first, a per-path visited set (a cycle ends that path only), returns the first
    universe function reached. Only ids that can reach the universe are expanded."""
    if not universe or function in universe or not index:
        return function
    reach = _reach(universe, index)
    if function not in reach:
        return function
    path = {function}
    stack = [(function, iter(reversed(index.forward.get(function, ()))))]
    steps = 0
    while stack:
        node, edges = stack[-1]
        for a in edges:
            steps += 1
            if steps > MAX_STEPS:
                return function
            target = a["new"]
            if target in universe:
                return target
            if target in reach and target not in path:
                path.add(target)
                stack.append((target, iter(reversed(index.forward.get(target, ())))))
                break
        else:
            stack.pop()
            path.discard(node)
    return function


def canonical_node(node: str, universe: set[str] | frozenset[str] | None, index: Index) -> str:
    """The function part mapped, the parametrize suffix kept (``old[x]`` to ``new[x]``). If the
    new function's parametrize ids differ, the mapped item matches nothing live."""
    base = classify.base_of(node)
    mapped = canonical(base, universe, index)
    return node if mapped == base else mapped + node[len(base) :]


def predecessors(
    function: str, universe: set[str] | frozenset[str] | None, index: Index
) -> list[str]:
    """Every function that reaches *function* backwards through aliases, nearest first (within a
    level, latest ``ts`` first), each once. Excludes *function* and every live id (a live copy
    lends neither its first-commit time nor its usage, and its own ancestors are its own)."""
    if not index:
        return []
    live = universe or frozenset()
    seen = {function}
    out: list[str] = []
    level = [function]
    while level:
        found: list[dict[str, Any]] = []
        for node in level:
            found += index.reverse.get(node, ())
        found.sort(key=index.key, reverse=True)
        level = []
        for a in found:
            old = a["old"]
            if old in seen:
                continue
            seen.add(old)
            if old in live:
                continue
            out.append(old)
            level.append(old)
    return out


def canonicalize(
    records: list[dict[str, Any]], universe: set[str] | frozenset[str] | None, index: Index
) -> list[dict[str, Any]]:
    """The records with ``failure.node``, ``resolution.node`` and every ``run.skipped_nodes``
    entry mapped to their canonical function. Only records that change are copied (shallow, with
    a read-only ``orig_node`` on a failure or resolution whose node changed: the copies never
    reach ``store.append``); with no aliases or no universe it returns *records* itself. Nothing
    given is mutated."""
    if not universe or not index:
        return records
    memo: dict[str, str] = {}

    def mapped(node: str) -> str:
        if node not in memo:
            memo[node] = canonical_node(node, universe, index)
        return memo[node]

    out: list[dict[str, Any]] = []
    for rec in records:
        kind = rec.get("kind")
        if kind in ("failure", "resolution") and isinstance(rec.get("node"), str):
            new = mapped(rec["node"])
            if new != rec["node"]:
                rec = {**rec, "node": new, "orig_node": rec["node"]}
        elif kind == "run" and rec.get("skipped_nodes"):
            skipped = rec["skipped_nodes"]
            new_skipped = list(dict.fromkeys(mapped(n) for n in skipped))
            if new_skipped != skipped:
                rec = {**rec, "skipped_nodes": new_skipped}
        out.append(rec)
    return out
