"""Replay cases (DD9): every catch that has both commits, for Flight 3.

The commits are flight-granular (one commit per flight, then squash merges), so a case carries
``fix_paths`` (the actual fix) and the fixing commit's subject and body, copied in at export
because a squash-merged commit becomes unreachable once its reflog entries expire. The cutoff is
the failure's own timestamp: Flight 3 scores a case on earlier history only.
"""

from __future__ import annotations

import hashlib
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


def build_all(
    repo: Path, directory: Path | None, *, browser_only: bool = True
) -> list[dict[str, Any]]:
    """The cases as ``cases`` exports them (a collecting catalog sync gives the universe)."""
    items, _note, found = report.catalog_universe(repo, directory)
    return build(repo, directory, browser_only=browser_only, universe=items, aliases=found)


def run_cases(
    repo: Path, directory: Path | None, *, as_json: bool, browser_only: bool = True
) -> str:
    cases = build_all(repo, directory, browser_only=browser_only)
    return json.dumps(cases, indent=1) + "\n" if as_json else render(cases)


# ── the frozen replay set (Flight 3 DD14) ─────────────────────────────────────────────────────

REF_PREFIX = "refs/the-one-test-history/catch-"  # local only: never pushed, never a branch
SNAPSHOT_NAME = "replay-cases.json"
SNAPSHOT_VERSION = 1


def fix_event(case: dict[str, Any]) -> str:
    """A stable key for (fixing commit, sorted fix paths): one fix, however many tests it fixed."""
    paths = sorted(case.get("fix_paths") or [])
    digest = hashlib.blake2b("\n".join(paths).encode(), digest_size=4).hexdigest()
    return f"{case['fixing_commit'][:8]}:{digest}"


def ref_name(commit: str) -> str:
    return f"{REF_PREFIX}{commit[:8]}"


def ensure_refs(repo: Path, cases: Iterable[dict[str, Any]]) -> list[dict[str, str]]:
    """Make ``refs/the-one-test-history/catch-<8 hex>`` point at each distinct fixing commit.

    A squash-merged commit is reachable only through reflog entries that expire; the ref keeps it.
    An existing correct ref is left alone; a name that points elsewhere (an 8-hex prefix
    collision) and a commit that no longer resolves are reported, never raised. Returns one
    ``{"commit", "ref", "status"}`` per commit, status ``exists``, ``created``, ``conflict`` or
    ``unresolved``."""
    out: list[dict[str, str]] = []
    for commit in sorted({c["fixing_commit"] for c in cases}):
        ref = ref_name(commit)
        full = common.git(repo, "rev-parse", "--verify", "-q", f"{commit}^{{commit}}")
        current = common.git(repo, "rev-parse", "--verify", "-q", ref)
        if current is not None:
            status = "exists" if full is not None and current == full else "conflict"
        elif full is None:
            status = "unresolved"
        else:
            made = common.git(repo, "update-ref", ref, full)
            status = "created" if made is not None else "unresolved"
        out.append({"commit": commit, "ref": ref, "status": status})
    return out


def load_snapshot(directory: Path) -> list[dict[str, Any]] | None:
    """The frozen cases, or ``None`` when the snapshot is missing or unreadable."""
    try:
        data = json.loads((directory / SNAPSHOT_NAME).read_text(encoding="utf-8"))
        found = data["cases"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return found if isinstance(found, list) else None


def write_snapshot(
    repo: Path, directory: Path, cases: list[dict[str, Any]], *, force: bool = False
) -> bool:
    """Write ``<directory>/replay-cases.json``; ``False`` (nothing written) when a readable
    snapshot exists and *force* is not set: the set is frozen."""
    if not force and load_snapshot(directory) is not None:
        return False
    data = {
        "version": SNAPSHOT_VERSION,
        "written_at": common.now_iso(),
        "classifier_version": classify.VERSION,
        "cases": [{**c, "fix_event": fix_event(c)} for c in cases],
    }
    directory.mkdir(parents=True, exist_ok=True)
    tmp = directory / f"{SNAPSHOT_NAME}.tmp"
    tmp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    tmp.replace(directory / SNAPSHOT_NAME)
    return True


def case_areas(repo: Path, cases: Iterable[dict[str, Any]]) -> list[str]:
    """The distinct areas of the cases: a case file's lane, else its file stem."""
    from scripts.test_history import lanes

    by_file = lanes.file_lanes(repo)
    areas = set()
    for c in cases:
        path = classify.file_of(c.get("current") or c["node"])
        areas.add(by_file.get(path) or Path(path).stem)
    return sorted(areas)


def run_snapshot(repo: Path, directory: Path | None, *, force: bool) -> str:
    """``cases --snapshot``: build the cases, ensure the refs, write the snapshot unless frozen."""
    target = directory or store.store_dir(repo=repo)
    frozen = not force and load_snapshot(target) is not None
    cases = load_snapshot(target) if frozen else build_all(repo, directory)
    assert cases is not None
    lines = []
    if frozen:
        lines.append(f"replay set is frozen: {len(cases)} case(s) in {target / SNAPSHOT_NAME}")
        lines.append("(pass --force to rebuild it)")
    else:
        write_snapshot(repo, target, cases, force=True)
        lines.append(f"wrote {len(cases)} case(s) to {target / SNAPSHOT_NAME}")
    refs = ensure_refs(repo, cases)
    commits = sorted({c["fixing_commit"] for c in cases})
    events = sorted({fix_event(c) for c in cases})
    lines.append(f"fixing commits: {len(commits)} ({', '.join(c[:9] for c in commits)})")
    lines.append(f"fix events: {len(events)}")
    lines.append(f"areas: {', '.join(case_areas(repo, cases)) or '-'}")
    for r in refs:
        lines.append(f"ref {r['ref']}: {r['status']}")
    return "\n".join(lines) + "\n"
