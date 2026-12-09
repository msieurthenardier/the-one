"""Reflog helpers (DD10): the commit a worktree was on at a time, and a branch's next commit.

These outlive the transcript backfill: Leg 2's dirty-tree fill-in for recorded runs uses them.
Times are UTC epoch seconds (the reflog is read with ``--date=unix``); every entry whose message
starts with ``commit`` counts as a commit (``commit``, ``commit (amend)``, ``commit (merge)``,
``commit (initial)``).
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

_CHECKOUT = re.compile(r"^checkout: moving from (\S+) to (\S+)$")
_cache: dict[tuple[str, str], list[Entry]] = {}


@dataclass(frozen=True)
class Entry:
    sha: str
    ts: int  # UTC epoch seconds
    msg: str


def is_commit(entry: Entry) -> bool:
    return entry.msg.startswith("commit")


def read(repo: Path | str, ref: str = "HEAD") -> list[Entry]:
    """The reflog of *ref* in *repo*, oldest first; empty when there is none."""
    key = (str(repo), ref)
    if key in _cache:
        return _cache[key]
    entries: list[Entry] = []
    if Path(repo).is_dir():
        done = subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "reflog",
                "show",
                "--date=unix",
                "--format=%H%x09%gd%x09%gs",
                ref,
                "--",
            ],
            capture_output=True,
            text=True,
        )
        if done.returncode == 0:
            for line in done.stdout.splitlines():
                parts = line.split("\t", 2)
                if len(parts) != 3:
                    continue
                m = re.search(r"@\{(\d+)\}$", parts[1])
                if m:
                    entries.append(Entry(parts[0], int(m.group(1)), parts[2]))
    entries.reverse()  # git prints newest first; keep the stable order for equal times
    entries.sort(key=lambda e: e.ts)
    _cache[key] = entries
    return entries


def clear_cache() -> None:
    _cache.clear()


def _commits_on_branch_from_head(repo: Path | str, branch: str) -> list[Entry]:
    """Commit entries made while HEAD sat on *branch*, from ``checkout: moving from`` entries."""
    entries = read(repo, "HEAD")
    current: str | None = None
    for e in entries:
        m = _CHECKOUT.match(e.msg)
        if m:
            current = m.group(1)  # HEAD was on this branch before the first checkout
            break
    out: list[Entry] = []
    for e in entries:
        m = _CHECKOUT.match(e.msg)
        if m:
            current = m.group(2)
        elif is_commit(e) and current == branch:
            out.append(e)
    return out


def next_commit_on(branch: str, after_ts: int, repo: Path | str) -> str | None:
    """The first commit made on *branch* strictly after *after_ts*, or ``None``.

    Uses the branch's own reflog; a deleted branch has none, so it falls back to the HEAD
    reflog's ``checkout: moving from`` entries to know when HEAD sat on it.
    """
    commits = [e for e in read(repo, f"refs/heads/{branch}") if is_commit(e)]
    if not commits:
        commits = _commits_on_branch_from_head(repo, branch)
    for e in commits:
        if e.ts > after_ts:
            return e.sha
    return None
