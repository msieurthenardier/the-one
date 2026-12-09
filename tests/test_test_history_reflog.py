"""The reflog helpers (M40 F1 L1, DD10), on a scratch repo with a real reflog."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from scripts.test_history import reflog

BASE = 1_780_000_000  # a fixed epoch second; commits land at BASE + n * 1000


def git(repo: Path, *args: str, at: int | None = None) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t"}
    env |= {"GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    if at is not None:
        env |= {"GIT_COMMITTER_DATE": f"{at} +0000", "GIT_AUTHOR_DATE": f"{at} +0000"}
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=env
    ).stdout.strip()


def commit(repo: Path, n: int, *extra: str) -> str:
    (repo / "f.txt").write_text(f"{n}\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", f"c{n}", *extra, at=BASE + n * 1000)
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture(autouse=True)
def _fresh_cache():
    reflog.clear_cache()
    yield
    reflog.clear_cache()


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "scratch"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    return path


def test_next_commit_on_counts_every_commit_entry_kind(repo):
    c1 = commit(repo, 1)
    c2 = commit(repo, 2)
    (repo / "f.txt").write_text("amended\n")
    git(repo, "commit", "-q", "-a", "--amend", "-m", "c2b", at=BASE + 3000)
    amended = git(repo, "rev-parse", "HEAD")
    assert amended != c2
    kinds = [e.msg.split(":")[0] for e in reflog.read(repo, "refs/heads/main")]
    assert "commit (initial)" in kinds and "commit (amend)" in kinds
    assert reflog.next_commit_on("main", BASE + 500, repo) == c1
    assert reflog.next_commit_on("main", BASE + 1500, repo) == c2
    assert reflog.next_commit_on("main", BASE + 2500, repo) == amended
    assert reflog.next_commit_on("main", BASE + 3500, repo) is None


def test_next_commit_on_counts_a_merge_commit(repo):
    commit(repo, 1)
    git(repo, "switch", "-q", "-c", "side")
    side = commit(repo, 2)
    git(repo, "switch", "-q", "main")
    (repo / "g.txt").write_text("g\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "main work", at=BASE + 3000)
    git(repo, "merge", "-q", "--no-ff", "--no-commit", "side")
    git(repo, "commit", "-q", "-m", "merge", at=BASE + 4000)  # logged as "commit (merge)"
    merge = git(repo, "rev-parse", "HEAD")
    assert reflog.next_commit_on("side", BASE + 1500, repo) == side
    assert reflog.next_commit_on("main", BASE + 3500, repo) == merge


def test_a_deleted_branch_falls_back_to_the_head_reflog_checkouts(repo):
    commit(repo, 1)
    git(repo, "switch", "-q", "-c", "gone", at=BASE + 1500)
    first = commit(repo, 2)
    second = commit(repo, 3)
    git(repo, "switch", "-q", "main", at=BASE + 3500)
    (repo / "m.txt").write_text("m\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "on main", at=BASE + 4000)
    git(repo, "branch", "-q", "-D", "gone")
    assert [e for e in reflog.read(repo, "refs/heads/gone")] == []
    assert reflog.next_commit_on("gone", BASE + 1600, repo) == first
    assert reflog.next_commit_on("gone", BASE + 2500, repo) == second
    assert reflog.next_commit_on("gone", BASE + 3100, repo) is None  # main's commit is not gone's


def test_the_fallback_knows_the_branch_head_started_on(repo):
    first = commit(repo, 1)
    git(repo, "switch", "-q", "-c", "other", at=BASE + 1500)
    git(repo, "branch", "-q", "-D", "main")
    assert reflog.next_commit_on("main", BASE + 500, repo) == first


def test_a_branch_with_no_commits_after_the_time_is_none(repo):
    commit(repo, 1)
    assert reflog.next_commit_on("main", BASE + 5000, repo) is None
    assert reflog.next_commit_on("nonexistent", 0, repo) is None
