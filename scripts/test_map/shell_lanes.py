"""Lane-definition edits of ``scripts/run-tests.sh`` select by lane membership (M39 F1 L5, crit. 4).

A change to the script whose every changed line lies in the lane-definition block, the ``BUDGET``
table, the ``CANON_LANES`` / ``LANE_LIST`` definitions, or is a comment or blank line (on the
side it lives on) cannot change what a test does, only which lane it runs in. Its effect is the
set of browser test files whose lane differs between the two revisions: each revision's copy of
the script is run as ``bash <copy> --lane <lane> --list`` from the repository root against the
current ``tests/browser``. Any other changed line, or any unexpected failure, is FULL (the
caller's default).
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from scripts.test_map import diff

SCRIPT = "scripts/run-tests.sh"
_PAT_START = re.compile(r"^[a-z_]+_pat=\(")
_RESOLVE = re.compile(r"^resolve_lane\(\)\s*\{")
_CANON = re.compile(r"^CANON_LANES=\(([^)]*)\)", re.MULTILINE)

_cache: dict[str, dict[str, frozenset[str]]] = {}  # script hash -> lane -> files


def _statement_end(lines: list[str], i: int) -> int:
    """Index of the last line of the (possibly backslash-continued) statement starting at i."""
    while lines[i].rstrip().endswith("\\") and i + 1 < len(lines):
        i += 1
    return i


def regions(text: str) -> list[tuple[int, int]]:
    """1-based inclusive line ranges where a changed line is allowed."""
    lines = text.splitlines()
    out: list[tuple[int, int]] = []
    start = next((i for i, ln in enumerate(lines) if _PAT_START.match(ln)), None)
    res = next((i for i, ln in enumerate(lines) if _RESOLVE.match(ln)), None)
    if start is not None and res is not None and res > start:
        end = next((i for i in range(res, len(lines)) if lines[i].startswith("  esac")), None)
        if end is not None:
            if end + 1 < len(lines) and lines[end + 1].startswith("}"):
                end += 1
            out.append((start + 1, end + 1))
    for i, ln in enumerate(lines):
        if ln.startswith("declare -A BUDGET=("):
            end = next((j for j in range(i, len(lines)) if lines[j].startswith(")")), i)
            out.append((i + 1, end + 1))
        elif ln.startswith(("CANON_LANES=(", "LANE_LIST=")):
            out.append((i + 1, _statement_end(lines, i) + 1))
    return out


def _allowed(lines: list[str], ranges: list[tuple[int, int]], first: int, count: int) -> bool:
    for ln in range(first, first + count):
        text = lines[ln - 1].strip() if 0 < ln <= len(lines) else None
        if text is None:
            return False
        if not text or text.startswith("#"):
            continue
        if not any(a <= ln <= b for a, b in ranges):
            return False
    return True


def lanes_of(text: str) -> list[str]:
    m = _CANON.search(text)
    return m.group(1).split() if m else []


def _membership(repo: Path, text: str, tmp: str) -> dict[str, frozenset[str]] | None:
    """lane -> files for one revision of the script, or ``None`` on an unexpected failure."""
    tests_dir = repo / "tests" / "browser"
    listing = "\n".join(sorted(os.listdir(tests_dir))) if tests_dir.is_dir() else ""
    # per revision of the script, and per tests/browser listing (the lanes are globs over it)
    key = hashlib.sha1(f"{repo}\0{listing}\0{text}".encode()).hexdigest()
    if key in _cache:
        return _cache[key]
    copy = Path(tmp) / f"run-tests-{key[:12]}.sh"
    copy.write_text(text, encoding="utf-8")
    env = {**os.environ}
    env.setdefault("PYTHON", sys.executable)
    out: dict[str, frozenset[str]] = {}
    for lane in lanes_of(text):
        done = subprocess.run(
            ["bash", str(copy), "--lane", lane, "--list"],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if done.returncode != 0:
            return None
        out[lane] = frozenset(ln.strip() for ln in done.stdout.splitlines() if ln.strip())
    _cache[key] = out
    return out


def _read(repo: Path, rev: str | None, path: str) -> str:
    if rev is None:
        return (repo / path).read_text(encoding="utf-8", errors="replace")
    return diff.git(repo, "show", f"{rev}:{path}")


def moved_files(repo: Path, change: diff.Change) -> tuple[set[str], str] | str:
    """The files whose lane differs between the change's two revisions, with a reason; or a
    string saying why the change is not a pure lane-definition edit (the caller goes FULL)."""
    old = _read(repo, change.base, SCRIPT)
    new = _read(repo, change.new_rev, SCRIPT)
    hunks = diff.file_hunks(repo, change, SCRIPT)
    old_lines, new_lines = old.splitlines(), new.splitlines()
    old_regions, new_regions = regions(old), regions(new)
    for h in hunks:
        if not _allowed(old_lines, old_regions, h.old_start, h.old_count):
            return f"line {h.old_start} (old revision) is outside the lane definitions"
        if not _allowed(new_lines, new_regions, h.new_start, h.new_count):
            return f"line {h.new_start} (new revision) is outside the lane definitions"
    with tempfile.TemporaryDirectory(prefix="test-map-lanes-") as tmp:
        before = _membership(repo, old, tmp)
        after = _membership(repo, new, tmp)
    if before is None or after is None:
        return "a lane listing failed on one revision"
    moved: set[str] = set()
    for lane in {*before, *after}:
        moved |= before.get(lane, frozenset()) ^ after.get(lane, frozenset())
    return moved, f"{SCRIPT} lane definitions changed: {len(moved)} file(s) changed lane"
