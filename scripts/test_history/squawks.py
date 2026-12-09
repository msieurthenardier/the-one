"""Squawk flake labels (DD8): browser tests a squawk calls flaky become ``flake`` episodes.

A squawk whose title or Report says "flak" and that names browser tests (a node id, or a test
name defined under ``tests/browser/``) adds, per named test, one ``failure`` with
``origin: squawk`` and a matching ``flake`` resolution. The record ids derive from the squawk id
and the test, so a second run adds nothing.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from scripts.test_history import store

_NODE = re.compile(r"(tests/browser/test_\w+\.py)::(?:\w+::)?(test_\w+)")
_NAME = re.compile(r"\btest_\w+")
_DEF = re.compile(r"^\s*(?:async\s+)?def (test_\w+)\s*\(", re.M)
_REPORTED = re.compile(r"^\*\*Reported\*\*:\s*(\d{4}-\d{2}-\d{2})", re.M)


def browser_defs(repo: Path) -> dict[str, set[str]]:
    """``{function name: {test files that define it}}`` under ``tests/browser/``."""
    out: dict[str, set[str]] = {}
    for path in sorted((repo / "tests" / "browser").glob("test_*.py")):
        rel = f"tests/browser/{path.name}"
        for name in _DEF.findall(path.read_text(encoding="utf-8", errors="replace")):
            out.setdefault(name, set()).add(rel)
    return out


def _report_text(text: str) -> tuple[str, str]:
    title = text.splitlines()[0] if text else ""
    m = re.search(r"^## Report\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return title, m.group(1) if m else ""


def named_tests(text: str, defs: dict[str, set[str]]) -> set[str]:
    """The browser test base ids (``file::name``) a flaky squawk names, else an empty set."""
    title, report = _report_text(text)
    body = f"{title}\n{report}"
    if "flak" not in body.lower():
        return set()
    found: set[str] = set()
    explicit: set[str] = set()
    for path, name in _NODE.findall(body):
        if path in defs.get(name, ()):
            found.add(f"{path}::{name}")
            explicit.add(name)
    for name in _NAME.findall(body):
        if name not in explicit and name in defs:
            found |= {f"{path}::{name}" for path in defs[name]}
    return found


def _key(squawk: str, node: str) -> str:
    return hashlib.sha1(f"squawk|{squawk}|{node}".encode()).hexdigest()[:16]


def import_squawks(repo: Path, directory: Path | None = None) -> tuple[int, int, int]:
    """Import every flaky squawk; returns ``(squawks with tests, tests imported, skipped)``,
    where *skipped* counts tests already in the store."""
    folder = directory or store.store_dir()
    have = {r.get("id") for r in store.read_all(folder) if r.get("kind") == "failure"}
    defs = browser_defs(repo)
    squawks = tests = skipped = 0
    for path in sorted((repo / "squawks").glob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        nodes = named_tests(text, defs)
        if not nodes:
            continue
        squawks += 1
        sid = path.name.split("-", 1)[0]
        m = _REPORTED.search(text)
        ts = f"{m.group(1)}T00:00:00Z" if m else "1970-01-01T00:00:00Z"
        for node in sorted(nodes):
            fid = _key(sid, node)
            if fid in have:
                skipped += 1
                continue
            store.append(
                {
                    "kind": "failure",
                    "id": fid,
                    "node": node,
                    "outcome": "failed",
                    "commit": None,
                    "dirty": None,
                    "lane": None,
                    "mode": None,
                    "engine": None,
                    "ts": ts,
                    "started": ts,
                    "origin": "squawk",
                    "test_fp": None,
                    "changed": None,
                    "worktree": None,
                    "branch": None,
                },
                directory=folder,
            )
            store.append(
                {
                    "kind": "resolution",
                    "failure": fid,
                    "node": node,
                    "fixing_commit": None,
                    "dirty": None,
                    "class": "flake",
                    "fix_paths": [],
                    "ts": ts,
                    "origin": "squawk",
                    "worktree": None,
                    "branch": None,
                    "exercised_changed": [],
                    "tests_changed": False,
                },
                directory=folder,
            )
            tests += 1
    return squawks, tests, skipped
