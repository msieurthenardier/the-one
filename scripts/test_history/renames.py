"""Rename detection inside a catalog sync (M40 F2 DD4, DD5): what disappeared, what appeared,
the tombstones that wait, and the durable ``alias`` records the matches become."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.test_history import common, matching, store

TOMBSTONE_DAYS = 14


@dataclass
class Resolution:
    matches: list[dict[str, Any]] = field(default_factory=list)
    tombstones: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def similarity_allowed(repo: Path, head: str | None) -> bool:
    """True when the previous catalog's *head* is HEAD or one of its ancestors."""
    if not head:
        return False
    return common.git(repo, "merge-base", "--is-ancestor", head, "HEAD") is not None


def _candidate(rec: dict[str, Any], gone: str | None = None) -> dict[str, Any]:
    return {
        "id": rec["test"],
        "file": rec["file"],
        "body_sha": rec["body_sha"],
        "minhash": rec["minhash"],
        "gone": gone,
    }


def _tombstone(rec: dict[str, Any], gone: str) -> dict[str, Any]:
    keys = ("test", "file", "body_sha", "minhash", "items")
    return {**{k: rec[k] for k in keys}, "gone": gone}


def resolve(
    repo: Path, prev: dict[str, dict], records: dict[str, dict], header: dict[str, Any]
) -> Resolution:
    """Match the functions that disappeared (and the tombstones) against those that appeared."""
    out = Resolution()
    now = common.now_iso()
    horizon = (common.epoch(now) or 0) - TOMBSTONE_DAYS * 86400
    held = header.get("tombstones") or []
    tomb_ids = {t["test"] for t in held}
    live = []
    for t in held:
        stamp = common.epoch(t.get("gone"))
        if stamp is not None and stamp >= horizon and t["test"] not in records:
            live.append(t)
    disappeared = {i: r for i, r in prev.items() if i not in records}
    appeared = {i: r for i, r in records.items() if i not in prev and i not in tomb_ids}
    similar = similarity_allowed(repo, header.get("head"))
    if not similar:
        live = []
        if disappeared or appeared or held:
            out.notes.append(
                "branch switch (previous head unknown or not an ancestor): identical bodies "
                "only, tombstones dropped"
            )
    old = [_candidate(r, now) for r in disappeared.values()]
    old += [_candidate(t, t.get("gone")) for t in live]
    pairs = matching.match(old, [_candidate(r) for r in appeared.values()], similar)
    gone = {c["id"]: c["gone"] for c in old}
    for oid, nid, how, sim in pairs:
        if oid != nid:
            out.matches.append(
                {"old": oid, "new": nid, "how": how, "similarity": sim, "gone": gone[oid]}
            )
    matched = {m["old"] for m in out.matches}
    out.tombstones = [t for t in live if t["test"] not in matched]
    if similar:
        out.tombstones += [_tombstone(r, now) for i, r in disappeared.items() if i not in matched]
    return out


def _latest_direction(records: list[dict[str, Any]]) -> dict[frozenset, tuple[str, str]]:
    """``{{a, b}: (old, new)}`` of the latest alias (by ``ts``, file order on a tie) per pair."""
    latest: dict[frozenset, tuple[str, str, str]] = {}
    for rec in records:
        if rec.get("kind") != "alias":
            continue
        key = frozenset((rec.get("old"), rec.get("new")))
        stamp = rec.get("ts") or ""
        if key not in latest or stamp >= latest[key][0]:
            latest[key] = (stamp, rec.get("old"), rec.get("new"))
    return {k: (v[1], v[2]) for k, v in latest.items()}


def mint(
    repo: Path, directory: Path | None, matches: list[dict[str, Any]], notes: list[str]
) -> list[dict[str, Any]]:
    """Append one ``alias`` record per match not already the latest alias between its two ids.

    With no *directory* (history off) nothing is read or written; every match is returned.
    A failed append is noted and the match is still returned."""
    if not matches:
        return []
    latest: dict[frozenset, tuple[str, str]] = {}
    if directory is not None:
        try:
            latest = _latest_direction(store.read_all(directory))
        except OSError as exc:
            notes.append(
                f"aliases not read ({type(exc).__name__}): minting without the duplicate check"
            )
    state = common.repo_state(repo)
    out: list[dict[str, Any]] = []
    for m in matches:
        if latest.get(frozenset((m["old"], m["new"]))) == (m["old"], m["new"]):
            continue
        rec = {
            "kind": "alias",
            "id": store.new_id(),
            "ts": common.now_iso(),
            "gone": m["gone"] or common.now_iso(),
            "old": m["old"],
            "new": m["new"],
            "how": m["how"],
            "similarity": m["similarity"],
            "worktree": state["worktree"],
            "branch": state["branch"],
            "commit": state["commit"],
        }
        if directory is not None:
            try:
                store.append(rec, directory=directory)
            except OSError as exc:
                notes.append(f"alias not written ({type(exc).__name__})")
        out.append(rec)
    return out
