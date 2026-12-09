"""Replay cases (DD9): every catch that has both commits, for Flight 3.

The commits are flight-granular (one commit per flight, then squash merges), so a case carries
``fix_paths`` (the actual fix) and the fixing commit's subject and body, copied in at export
because a squash-merged commit becomes unreachable once its reflog entries expire. The cutoff is
the failure's own timestamp: Flight 3 scores a case on earlier history only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.test_history import common, episodes, record, store

BROWSER = "tests/browser/"


def _message(repo: Path, commit: str) -> tuple[str | None, str | None]:
    subject = common.git(repo, "log", "-1", "--format=%s", commit)
    body = common.git(repo, "log", "-1", "--format=%b", commit)
    return subject, body


def build(
    repo: Path, directory: Path | None = None, *, browser_only: bool = True
) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for ep in episodes.episodes(store.read_all(directory)):
        res = ep.resolution
        if res is None or res["class"] != "catch":
            continue
        if browser_only and not ep.node.startswith(BROWSER):
            continue
        first = ep.first
        fixing = record.fixing_commit(res, repo)
        if not first.get("commit") or not fixing:
            continue
        subject, body = _message(repo, fixing)
        cases.append(
            {
                "node": ep.node,
                "failure": first["id"],
                "commit": first["commit"],
                "fixing_commit": fixing,
                "fix_paths": res.get("fix_paths") or [],
                "subject": subject,
                "body": body,
                "failure_ts": first.get("ts"),
                "fixed_ts": res.get("ts"),
                "cutoff": first.get("ts"),
                "origin": first.get("origin"),
                "worktree": first.get("worktree"),
                "branch": first.get("branch"),
            }
        )
    return sorted(cases, key=lambda c: (c["failure_ts"] or "", c["node"]))


def render(cases: list[dict[str, Any]]) -> str:
    lines = [f"replay cases: {len(cases)}"]
    for c in cases:
        lines.append(
            f"{c['failure_ts']}  {c['node']}\n"
            f"    {c['commit'][:9]} -> {c['fixing_commit'][:9]}  {c['subject'] or '(no message)'}\n"
            f"    fix_paths: {', '.join(c['fix_paths']) or '-'}"
        )
    return "\n".join(lines) + "\n"


def run_cases(
    repo: Path, directory: Path | None, *, as_json: bool, browser_only: bool = True
) -> str:
    cases = build(repo, directory, browser_only=browser_only)
    return json.dumps(cases, indent=1) + "\n" if as_json else render(cases)
