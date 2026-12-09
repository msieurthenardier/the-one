"""Change maps (DD1): which ``the_one/`` and ``tests/`` paths differ from HEAD, with their blobs.

A map is ``{path: blob-sha | None}`` (``None`` means deleted), untracked files included. The
change between two runs is the paths whose effective blob differs between the two
``(commit, map)`` states. Any hash works; this is not a cryptographic use.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

TRACKED_DIRS = ("the_one", "tests")


def _git(repo: Path, *args: str, stdin: str | None = None) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, input=stdin, check=True
    )
    return done.stdout


def _hash_paths(repo: Path, paths: list[str]) -> dict[str, str | None]:
    """Blob sha per path; ``None`` for a path that no longer exists."""
    existing = [p for p in paths if (repo / p).is_file()]
    shas: list[str] = []
    if existing:
        shas = _git(repo, "hash-object", "--stdin-paths", stdin="\n".join(existing) + "\n").split()
    found = dict(zip(existing, shas, strict=True))
    return {p: found.get(p) for p in paths}


def change_map(repo: Path) -> dict[str, str | None]:
    """The ``{path: blob | None}`` map of every tracked-dir path that differs from HEAD."""
    out = _git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", *TRACKED_DIRS)
    paths: list[str] = []
    fields = out.split("\0")
    i = 0
    while i < len(fields):
        entry = fields[i]
        i += 1
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        paths.append(path)
        if "R" in status or "C" in status:  # a rename or copy lists its source next
            if status[0] == "R" and i < len(fields):
                paths.append(fields[i])  # the old path is gone
            i += 1
    unique = sorted({p for p in paths if p.split("/", 1)[0] in TRACKED_DIRS})
    return _hash_paths(repo, unique)


def _blobs_at(repo: Path, commit: str, paths: list[str]) -> dict[str, str | None]:
    if not paths:
        return {}
    stdin = "".join(f"{commit}:{p}\n" for p in paths)
    done = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "--batch-check"],
        capture_output=True,
        text=True,
        input=stdin,
        check=True,
    )
    out: dict[str, str | None] = {}
    for p, line in zip(paths, done.stdout.splitlines(), strict=True):
        parts = line.split()
        out[p] = parts[0] if len(parts) >= 3 and parts[1] == "blob" else None
    return out


def changed_paths(
    repo: Path,
    first: tuple[str, dict[str, str | None]],
    second: tuple[str, dict[str, str | None]],
) -> set[str]:
    """The paths that differ between two ``(commit, change map)`` states."""
    (c1, m1), (c2, m2) = first, second
    candidates = set(m1) | set(m2)
    if c1 != c2:
        diff = _git(repo, "diff", "--name-only", "-z", c1, c2, "--", *TRACKED_DIRS)
        candidates |= {p for p in diff.split("\0") if p}
    ordered = sorted(candidates)

    def effective(commit: str, cmap: dict[str, str | None]) -> dict[str, str | None]:
        base = _blobs_at(repo, commit, [p for p in ordered if p not in cmap])
        return {p: (cmap[p] if p in cmap else base[p]) for p in ordered}

    e1, e2 = effective(c1, m1), effective(c2, m2)
    return {p for p in ordered if e1[p] != e2[p]}
