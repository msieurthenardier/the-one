"""Replay cases (DD9): every catch that has both commits, for Flight 3.

The commits are flight-granular (one commit per flight, then squash merges), so a case carries
``fix_paths`` (the actual fix) and the fixing commit's subject and body, copied in at export
because a squash-merged commit becomes unreachable once its reflog entries expire. The cutoff is
the failure's own timestamp: Flight 3 scores a case on earlier history only.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from scripts.test_history import aliases as alias_index
from scripts.test_history import classify, common, episodes, record, report, store

BROWSER = "tests/browser/"


def _message(repo: Path, commit: str) -> tuple[str | None, str | None]:
    subject = common.git(repo, "log", "-1", "--format=%s", commit)
    body = common.git(repo, "log", "-1", "--format=%b", commit)
    return subject, body


def build(
    repo: Path,
    directory: Path | None = None,
    *,
    browser_only: bool = True,
    universe: Iterable[str] | None = None,
    aliases: Iterable[dict[str, Any]] = (),
) -> list[dict[str, Any]]:
    """The catches as cases. With a *universe* (items) the store's records and the aliases (the
    store's plus *aliases*) are canonicalized first; ``node`` stays the historical id and
    ``current`` (only when it differs) names the live one."""
    cases: list[dict[str, Any]] = []
    records = store.read_all(directory)
    functions = {classify.base_of(i) for i in universe or ()}
    index = alias_index.build_index([*alias_index.store_aliases(records), *aliases])
    for ep in episodes.episodes(alias_index.canonicalize(records, functions, index)):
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
        historical = first.get("orig_node") or first["node"]
        cases.append(
            {
                "node": historical,
                **({"current": ep.node} if ep.node != historical else {}),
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
        now = f"  (now {c['current']})" if "current" in c else ""
        lines.append(
            f"{c['failure_ts']}  {c['node']}{now}\n"
            f"    {c['commit'][:9]} -> {c['fixing_commit'][:9]}  {c['subject'] or '(no message)'}\n"
            f"    fix_paths: {', '.join(c['fix_paths']) or '-'}"
        )
    return "\n".join(lines) + "\n"


def run_cases(
    repo: Path, directory: Path | None, *, as_json: bool, browser_only: bool = True
) -> str:
    items, _note, found = report.catalog_universe(repo, directory)
    cases = build(repo, directory, browser_only=browser_only, universe=items, aliases=found)
    return json.dumps(cases, indent=1) + "\n" if as_json else render(cases)
