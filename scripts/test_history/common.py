"""Small shared helpers: timestamps, engines, the repo's state."""

from __future__ import annotations

import datetime as dt
import hashlib
import re
import subprocess
from collections.abc import Iterable
from pathlib import Path

KEEP_PREFIXES = ("the_one/", "tests/", "scripts/", "evals/")
CATALOG_DIRNAME = "catalog"
_ENGINE = re.compile(r"\[[^\]]*(chromium|webkit)")


def worktree_key(worktree: str) -> str:
    return hashlib.blake2b(worktree.encode(), digest_size=16).hexdigest()[:12]


def catalog_file(directory: Path, worktree: str) -> Path:
    """Where a worktree's catalog lives (here, not in ``catalog``, so the recorder can check for
    it without importing numpy)."""
    return directory / CATALOG_DIRNAME / f"{worktree_key(worktree)}.json.gz"


def iso(ts: float) -> str:
    return dt.datetime.fromtimestamp(ts, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_iso() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def epoch(stamp: str | None) -> int | None:
    """Epoch seconds of one of this store's ISO stamps; ``None`` when unreadable."""
    if not stamp:
        return None
    try:
        return int(dt.datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def engine_of(node: str) -> str | None:
    """The engine named by a parametrize id (``[chromium]``, ``[webkit-...]``), if any."""
    m = _ENGINE.search(node)
    return m.group(1) if m else None


def git(repo: Path, *args: str) -> str | None:
    """Stdout of a git command in *repo*, stripped; ``None`` when it fails."""
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def blob_sha(data: bytes) -> str:
    """The sha1 ``git hash-object`` gives *data* (``blob <len>\\0`` + bytes), in process."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def cat_files(repo: Path, rev: str, paths: Iterable[str]) -> dict[str, bytes | None]:
    """The content of each ``rev:path`` through one ``git cat-file --batch``; ``None`` when a
    path is missing at *rev* (or git fails)."""
    wanted = list(paths)
    out: dict[str, bytes | None] = dict.fromkeys(wanted)
    if not wanted:
        return out
    try:
        done = subprocess.run(
            ["git", "-C", str(repo), "cat-file", "--batch"],
            input="".join(f"{rev}:{p}\n" for p in wanted).encode(),
            capture_output=True,
        )
    except OSError:
        return out
    data, pos = done.stdout, 0
    for path in wanted:
        end = data.find(b"\n", pos)
        if end < 0:
            break
        header = data[pos:end].split()
        pos = end + 1
        if len(header) == 3 and header[1] == b"blob":
            size = int(header[2])
            out[path] = data[pos : pos + size]
            pos += size + 1
    return out


def common_dir(repo: Path) -> Path:
    out = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--git-common-dir"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    path = Path(out)
    return (path if path.is_absolute() else repo / path).resolve()


def sha256_file(path: Path) -> str:
    """The hex sha256 of the file at *path*, read in blocks."""
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _ref_exists(repo: Path, ref: str) -> bool:
    return git(repo, "rev-parse", "--verify", "-q", ref) not in (None, "")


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


def repo_state(repo: Path) -> dict:
    """``commit``, ``dirty``, ``worktree`` and ``branch`` of *repo* now (git may be missing)."""
    commit = git(repo, "rev-parse", "HEAD")
    tracked = git(repo, "status", "--porcelain", "--untracked-files=no")
    return {
        "commit": commit,
        "dirty": bool(tracked) if tracked is not None else None,
        "worktree": git(repo, "rev-parse", "--show-toplevel") or str(repo),
        "branch": git(repo, "symbolic-ref", "--short", "-q", "HEAD") or None,
    }
