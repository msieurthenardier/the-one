"""The rename matcher (M40 F2 DD4): a pure function over lightweight candidates.

A candidate is a mapping with ``id``, ``file``, ``body_sha`` and ``minhash``. Matching is one to
one and deterministic for a given input, whatever the order it arrives in.
"""

from __future__ import annotations

import difflib
from collections.abc import Iterable, Mapping
from typing import Any

from scripts.test_history import bodies

Candidate = Mapping[str, Any]
Match = tuple[str, str, str, float]  # (old id, new id, how, similarity)


def _name(ident: str) -> str:
    return ident.rsplit("::", 1)[-1]


def match(old: Iterable[Candidate], new: Iterable[Candidate], similar: bool) -> list[Match]:
    """Pair the *old* candidates with the *new* ones.

    1. identical ``body_sha``, one to one: pairs sorted by (same file first, highest name ratio,
       lower old id, lower new id) and assigned greedily;
    2. when *similar*, the rest by MinHash estimate at or above ``SIMILARITY_THRESHOLD``,
       greedily from the highest (ties: same file, lower old id, lower new id).
    """
    olds = {c["id"]: c for c in old}
    news = {c["id"]: c for c in new}
    used_old: set[str] = set()
    used_new: set[str] = set()
    out: list[Match] = []

    by_sha: dict[str, list[str]] = {}
    for nid, n in news.items():
        by_sha.setdefault(n["body_sha"], []).append(nid)
    exact = []
    for oid, o in olds.items():
        for nid in by_sha.get(o["body_sha"], []):
            same = o["file"] == news[nid]["file"]
            ratio = difflib.SequenceMatcher(None, _name(oid), _name(nid)).ratio()
            exact.append((0 if same else 1, -ratio, oid, nid))
    for _same, _ratio, oid, nid in sorted(exact):
        if oid in used_old or nid in used_new:
            continue
        used_old.add(oid)
        used_new.add(nid)
        out.append((oid, nid, "same-body", 1.0))

    if similar:
        close = []
        for oid, o in olds.items():
            if oid in used_old:
                continue
            for nid, n in news.items():
                if nid in used_new:
                    continue
                est = bodies.estimate(o["minhash"], n["minhash"])
                if est >= bodies.SIMILARITY_THRESHOLD:
                    close.append((-est, 0 if o["file"] == n["file"] else 1, oid, nid))
        for neg, _same, oid, nid in sorted(close):
            if oid in used_old or nid in used_new:
                continue
            used_old.add(oid)
            used_new.add(nid)
            out.append((oid, nid, "similar", round(-neg, 3)))
    return sorted(out)
