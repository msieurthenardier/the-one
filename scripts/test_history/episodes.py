"""Episodes read from the store (DD1): one bug scores at most one result.

Consecutive failures of a node up to its covering pass are one episode. A recorded pass writes
one resolution per closed failure, all with the class of the earliest; the readers here count the
earliest failure's resolution only. The backfill and squawk imports write one resolution per
episode, so they group alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from scripts.test_history import store


@dataclass
class Episode:
    node: str
    worktree: str | None
    failures: list[dict[str, Any]] = field(default_factory=list)  # earliest first
    resolution: dict[str, Any] | None = None  # the earliest failure's resolution

    @property
    def first(self) -> dict[str, Any]:
        return self.failures[0]

    @property
    def last(self) -> dict[str, Any]:
        return self.failures[-1]

    @property
    def cls(self) -> str:
        return self.resolution["class"] if self.resolution else "open"


def _order(rec: dict[str, Any]) -> tuple[str, str]:
    return (rec.get("started") or rec.get("ts") or "", rec.get("id") or "")


def episodes(records: list[dict[str, Any]]) -> list[Episode]:
    """Every episode of the store's failures, resolved or open, in no particular order."""
    resolutions = store.first_resolutions(records)
    groups: dict[tuple, list[dict[str, Any]]] = {}
    open_groups: dict[tuple, list[dict[str, Any]]] = {}
    for rec in records:
        if rec.get("kind") != "failure":
            continue
        res = resolutions.get(rec["id"])
        if res is None:
            open_groups.setdefault((rec["node"], rec.get("worktree")), []).append(rec)
        else:
            key = (rec["node"], rec.get("worktree"), res.get("ts"), res.get("origin"))
            if res.get("origin") in ("backfill", "squawk"):
                key += (rec["id"],)  # one resolution per episode: group alone
            groups.setdefault(key, []).append(rec)
    out: list[Episode] = []
    alone: dict[tuple, list[Episode]] = {}
    for key, failures in groups.items():
        failures.sort(key=_order)
        ep = Episode(key[0], key[1], failures, resolutions[failures[0]["id"]])
        out.append(ep)
        if len(key) == 5:
            alone.setdefault((key[0], key[1]), []).append(ep)
    for key, failures in open_groups.items():
        failures.sort(key=_order)
        rest = []
        for f in failures:
            owner = _owner(alone.get(key, []), f) if f.get("origin") == "backfill" else None
            if owner is not None:  # a later failure of an episode the backfill resolved once
                owner.failures.append(f)
            else:
                rest.append(f)
        if rest:
            out.append(Episode(key[0], key[1], rest, None))
    return out


def _owner(candidates: list[Episode], failure: dict[str, Any]) -> Episode | None:
    """The backfill episode a later, unresolved failure belongs to: it started no later than the
    failure and its pass came no earlier."""
    at = failure.get("ts") or ""
    for ep in candidates:
        if _order(ep.first)[0] <= _order(failure)[0] and at <= (ep.resolution or {}).get("ts", ""):
            return ep
    return None
