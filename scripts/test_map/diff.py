"""What changed, and how old-side lines translate to the map's commit (M39 F1 L2, DD6, DD1).

The change is read with ``git diff -U0 --no-renames`` (a rename is a delete plus an add).
Working-tree mode diffs the merge-base of HEAD and the newer of ``main`` / ``origin/main``
against the working tree (staged and unstaged) plus untracked files under ``the_one/``,
``tests/`` and ``scripts/``; range mode diffs ``A`` against ``B``. Hunk line numbers are
old-side (the base's), which is what the map's translation works from.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

UNTRACKED_ROOTS = ("the_one", "tests", "scripts")
_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class GitError(RuntimeError):
    pass


def git(repo: Path, *args: str, check: bool = True) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, check=False, text=False
    )
    if check and done.returncode != 0:
        err = done.stderr.decode("utf-8", "replace").strip()
        raise GitError(f"git {' '.join(args[:3])} failed: {err}")
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


@dataclass(frozen=True)
class Hunk:
    old_start: int
    old_count: int  # 0: a pure insertion after old line ``old_start``
    new_start: int
    new_count: int
    added: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()


@dataclass
class FileChange:
    path: str
    status: str  # "A" added (or untracked), "M" modified, "D" deleted
    untracked: bool = False


@dataclass
class Change:
    base: str | None = None
    new_rev: str | None = None  # None: the working tree
    files: list[FileChange] = field(default_factory=list)
    ignored_untracked: list[str] = field(default_factory=list)
    full_reason: str | None = None


def commit_exists(repo: Path, rev: str) -> bool:
    return bool(git(repo, "cat-file", "-t", f"{rev}^{{commit}}", check=False).strip())


def _ref_exists(repo: Path, ref: str) -> bool:
    return bool(git(repo, "rev-parse", "--verify", "-q", ref, check=False).strip())


def main_ref(repo: Path) -> str | None:
    """The newer of ``main`` and ``origin/main`` (origin when main is its ancestor)."""
    has_local = _ref_exists(repo, "refs/heads/main")
    has_origin = _ref_exists(repo, "refs/remotes/origin/main")
    if has_origin and has_local:
        done = subprocess.run(
            ["git", "-C", str(repo), "merge-base", "--is-ancestor", "main", "origin/main"],
            capture_output=True,
            check=False,
        )
        return "origin/main" if done.returncode == 0 else "main"
    if has_origin:
        return "origin/main"
    return "main" if has_local else None


def _name_status(repo: Path, *revs: str) -> list[FileChange]:
    out = git(repo, "diff", "--name-status", "-z", "--no-renames", *revs)
    parts = out.split("\0")
    files: list[FileChange] = []
    i = 0
    while i + 1 < len(parts):
        status, path = parts[i][:1], parts[i + 1]
        files.append(FileChange(path, status if status in "AD" else "M"))
        i += 2
    return files


def _lines(out: str) -> list[str]:
    return [p for p in out.split("\0") if p]


def compute_change(repo: Path, range_spec: str | None) -> Change:
    if range_spec:
        if ".." not in range_spec or "..." in range_spec:
            raise GitError(f"--range wants A..B, got {range_spec!r}")
        a, b = range_spec.split("..", 1)
        if not a or not b:
            raise GitError(f"--range wants A..B, got {range_spec!r}")
        base = git(repo, "rev-parse", "--verify", f"{a}^{{commit}}").strip()
        new = git(repo, "rev-parse", "--verify", f"{b}^{{commit}}").strip()
        return Change(base=base, new_rev=new, files=_name_status(repo, base, new))
    ref = main_ref(repo)
    if ref is None:
        return Change(full_reason="no main or origin/main to take the merge-base with")
    base = git(repo, "merge-base", "HEAD", ref).strip()
    files = _name_status(repo, base)
    seen = {f.path for f in files}
    ignored: list[str] = []
    for path in _lines(git(repo, "ls-files", "-z", "--others", "--exclude-standard")):
        if path.split("/", 1)[0] in UNTRACKED_ROOTS and path not in seen:
            files.append(FileChange(path, "A", untracked=True))
        elif path.split("/", 1)[0] not in UNTRACKED_ROOTS:
            ignored.append(path)
    return Change(base=base, files=files, ignored_untracked=sorted(ignored))


def parse_hunks(diff_text: str) -> list[Hunk]:
    hunks: list[Hunk] = []
    cur: dict | None = None
    for line in diff_text.splitlines():
        m = _HUNK.match(line)
        if m:
            if cur:
                hunks.append(_make(cur))
            cur = {
                "o": int(m.group(1)),
                "oc": 1 if m.group(2) is None else int(m.group(2)),
                "n": int(m.group(3)),
                "nc": 1 if m.group(4) is None else int(m.group(4)),
                "add": [],
                "rem": [],
            }
        elif cur is not None and line.startswith("+"):
            cur["add"].append(line[1:])
        elif cur is not None and line.startswith("-"):
            cur["rem"].append(line[1:])
    if cur:
        hunks.append(_make(cur))
    return hunks


def _make(cur: dict) -> Hunk:
    return Hunk(cur["o"], cur["oc"], cur["n"], cur["nc"], tuple(cur["add"]), tuple(cur["rem"]))


def file_hunks(repo: Path, change: Change, path: str) -> list[Hunk]:
    revs = [change.base] if change.new_rev is None else [change.base, change.new_rev]
    return parse_hunks(git(repo, "diff", "-U0", "--no-renames", "--no-color", *revs, "--", path))


class Shift:
    """Translate base-side line numbers to the map commit's, from ``git diff base map``."""

    def __init__(self, hunks: list[Hunk] | None = None):
        self._hunks = sorted(hunks or [], key=lambda h: h.old_start)

    @classmethod
    def between(cls, repo: Path, base: str, map_commit: str, path: str) -> Shift:
        if base == map_commit:
            return cls()
        text = git(repo, "diff", "-U0", "--no-renames", "--no-color", base, map_commit, "--", path)
        return cls(parse_hunks(text))

    def translate(self, line: int) -> int | None:
        """The map-side line, or ``None`` when the line lies inside a changed hunk."""
        offset = 0
        for h in self._hunks:
            if h.old_count == 0:
                if h.old_start < line:
                    offset += h.new_count
                else:
                    break
            elif h.old_start + h.old_count - 1 < line:
                offset += h.new_count - h.old_count
            elif h.old_start <= line:
                return None
            else:
                break
        return line + offset
