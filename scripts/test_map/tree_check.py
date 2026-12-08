"""The clean-tree rule for ``make test-map`` (flight decision: recorded sources only).

The map's line numbers depend on ``the_one/`` only, so only a change there (tracked or
untracked) refuses a recording. Harness changes (tests, scripts, pyproject, uv.lock, Makefile)
are allowed and listed in the map header as ``harness_dirty``.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

# The measured files: every the_one/**/*.py and every static *.js. Other files under the_one/
# (agents.md, guides, CSS, HTML) do not move a recorded file's line numbers.
RECORDED_SOURCES = (
    ":(glob)the_one/**/*.py",
    ":(glob)the_one/interfaces/web/static/**/*.js",
)
HARNESS_PATHS = ("tests", "scripts", "pyproject.toml", "uv.lock", "Makefile")


class NotAGitCheckoutError(RuntimeError):
    pass


def _git(repo: Path, *args: str) -> str:
    try:
        done = subprocess.run(
            ["git", "-C", str(repo), *args], capture_output=True, text=True, check=False
        )
    except FileNotFoundError as exc:
        raise NotAGitCheckoutError("git is not installed") from exc
    if done.returncode != 0:
        raise NotAGitCheckoutError(done.stderr.strip() or "not a git checkout")
    return done.stdout


def _status_paths(repo: Path, paths: tuple[str, ...]) -> list[str]:
    out = _git(repo, "status", "--porcelain=v1", "-z", "-uall", "--", *paths)
    entries = out.split("\0")
    found: list[str] = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        if "R" in status or "C" in status:
            i += 1  # the rename's source path follows as its own entry
        found.append(path)
    return sorted(set(found))


def recorded_source_changes(repo: Path) -> list[str]:
    """Measured files under ``the_one/`` that differ from HEAD (tracked or untracked)."""
    return _status_paths(repo, RECORDED_SOURCES)


def harness_dirty(repo: Path) -> list[str]:
    """Harness paths that differ from HEAD (allowed; recorded in the map header)."""
    return _status_paths(repo, HARNESS_PATHS)


def head_commit(repo: Path) -> str:
    return _git(repo, "rev-parse", "HEAD").strip()


def common_dir(repo: Path) -> Path:
    raw = _git(repo, "rev-parse", "--git-common-dir").strip()
    path = Path(raw)
    return path if path.is_absolute() else (repo / path).resolve()


def check_clean(repo: Path) -> tuple[list[str], list[str]]:
    """Return ``(refusal_reasons, harness_dirty)``. No reasons means a recording may proceed."""
    try:
        changed = recorded_source_changes(repo)
        harness = harness_dirty(repo)
    except NotAGitCheckoutError as exc:
        return [f"not a git checkout ({exc}); the map records the commit it was built at"], []
    if changed:
        shown = ", ".join(changed[:10]) + (" ..." if len(changed) > 10 else "")
        return [
            f"the recorded sources (the_one/) differ from HEAD: {shown}. Commit or revert them "
            "first: the map's line numbers must match its commit."
        ], harness
    return [], harness
