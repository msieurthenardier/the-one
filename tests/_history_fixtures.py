"""Helpers for the failure-history tests (M40 F1 L2): a scratch git repo, junit, fingerprints."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from scripts.test_history import classify, record

TEST_FILE = "tests/browser/test_a.py"
CODE_FILE = "the_one/mod.py"
NODE = f"{TEST_FILE}::test_x[chromium]"
BASE = f"{TEST_FILE}::test_x"


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def make_repo(tmp: Path) -> Path:
    """A scratch repo with one committed browser test file and one code file."""
    repo = tmp / "repo"
    (repo / "tests" / "browser").mkdir(parents=True)
    (repo / "the_one").mkdir()
    (repo / TEST_FILE).write_text("def test_x():\n    pass\n\n\ndef test_y():\n    pass\n")
    (repo / CODE_FILE).write_text("X = 1\n")
    (repo / "tests" / "conftest.py").write_text("# conftest\n")
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "t@example.invalid")
    git(repo, "config", "user.name", "t")
    commit(repo, "initial", date="2020-01-01T00:00:00Z")
    return repo


def commit(repo: Path, message: str, *, date: str | None = None) -> str:
    """Commit everything; *date* (``YYYY-MM-DDTHH:MM:SSZ``) sets the author and committer time."""
    git(repo, "add", "-A")
    env = {**os.environ, "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date} if date else None
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-q", "-m", message],
        check=True,
        capture_output=True,
        env=env,
    )
    return git(repo, "rev-parse", "HEAD")


def junit(path: Path, cases: list[tuple[str, str, str]], *, raw: str | None = None) -> Path:
    """Write a junit file; *cases* are ``(file, name, outcome)`` (passed|failed|error|skipped)."""
    if raw is not None:
        path.write_text(raw)
        return path
    rows = []
    for file, name, outcome in cases:
        classname = file[: -len(".py")].replace("/", ".")
        inner = {
            "passed": "",
            "failed": "<failure message='boom'>trace</failure>",
            "error": "<error message='boom'>trace</error>",
            "skipped": "<skipped message='skip'/>",
        }[outcome]
        rows.append(
            f'<testcase classname="{classname}" name="{name}" time="1.5">{inner}</testcase>'
        )
    path.write_text(f"<testsuites><testsuite>{''.join(rows)}</testsuite></testsuites>")
    return path


def fingerprint(repo: Path, out: Path, started: str) -> Path:
    """Take a fingerprint of the repo now, with a chosen ``started`` (runs are ordered by it)."""
    data = record.take_fingerprint(repo)
    data["started"] = started
    out.write_text(json.dumps(data))
    return out


def usage(code: bool = True) -> classify.Usage:
    """T exercises ``the_one/mod.py`` (or nothing known when *code* is False)."""
    if not code:
        return classify.Usage()
    return classify.Usage(per_test={BASE: frozenset({CODE_FILE})})


def run(
    repo: Path,
    tmp: Path,
    store_dir: Path,
    started: str,
    cases: list[tuple[str, str, str]],
    *,
    rc: int = 0,
    lane: str = "chats",
    mode: str = "lane",
    use: classify.Usage | None = None,
    tag: str = "r",
) -> dict:
    """Fingerprint the repo now, write a junit, and record a one-lane run."""
    fp = fingerprint(repo, tmp / f"fp-{tag}.json", started)
    xml = junit(tmp / f"{tag}.xml", cases)
    return record.record(
        repo,
        fingerprint_path=fp,
        lanes=[(lane, xml, rc)],
        mode=mode,
        engines=["chromium"],
        directory=store_dir,
        usage=use if use is not None else usage(),
    )
