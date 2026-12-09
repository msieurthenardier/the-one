"""Small shared helpers: timestamps, engines, the repo's state, the usage stores."""

from __future__ import annotations

import datetime as dt
import re
import subprocess
from pathlib import Path

from scripts.test_history import classify

KEEP_PREFIXES = ("the_one/", "tests/", "scripts/", "evals/")
_ENGINE = re.compile(r"\[[^\]]*(chromium|webkit)")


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


def common_dir(repo: Path) -> Path:
    out = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--git-common-dir"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    path = Path(out)
    return (path if path.is_absolute() else repo / path).resolve()


def usage_for(repo: Path) -> classify.Usage:
    """The per-test and file-level usage stores of Mission 39, loaded once."""
    from scripts.test_map import store as map_store

    common = common_dir(repo)
    return classify.Usage.load(map_store.per_test_path(common), map_store.map_path(common))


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
