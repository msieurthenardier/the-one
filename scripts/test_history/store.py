"""The failure store: four record kinds in JSON lines (DD1; ``alias`` since M40 F2).

``failures.jsonl`` takes live appends (``failure``, ``resolution``, ``run``); ``backfill.jsonl``
holds the one-time transcript backfill and is only read here (nothing in this module writes it,
so it is never raced by live appends). Readers read both files. Every record is checked against
a per-kind field allow-list on the way in, so nothing but DD1's fields can reach the disk (a
transcript's text never can).
"""

from __future__ import annotations

import json
import os
import subprocess
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

STORE_DIRNAME = "the-one-test-history"
ENV_DIR = "THE_ONE_TEST_HISTORY_DIR"
FAILURES_NAME = "failures.jsonl"
BACKFILL_NAME = "backfill.jsonl"
REPO = Path(__file__).resolve().parents[2]

FAILURE_FIELDS = frozenset(
    {
        "kind",
        "id",
        "node",
        "outcome",
        "commit",
        "dirty",
        "lane",
        "mode",
        "engine",
        "ts",
        "started",
        "origin",
        "test_fp",
        "changed",
        "worktree",
        "branch",
    }
)
RESOLUTION_FIELDS = frozenset(
    {
        "kind",
        "failure",
        "node",
        "fixing_commit",
        "dirty",
        "class",
        "fix_paths",
        "ts",
        "origin",
        "worktree",
        "branch",
        # the classification inputs (DD1), so a classifier change can rescore without transcripts
        "exercised_changed",
        "tests_changed",
        # the item that passed when it was not the failed one (a renamed test); history, never
        # rewritten by a later alias
        "passed_as",
    }
)
RUN_FIELDS = frozenset(
    {
        "kind",
        "id",
        "started",
        "ts",
        "mode",
        "origin",
        "commit",
        "dirty",
        "worktree",
        "branch",
        "engines",
        "lanes",
        "collected",
        "passed",
        "failed",
        "errors",
        "skipped_nodes",
        # a capped run only (M40 F3 DD11): the sanitized query and the picked item ids
        "query",
        "items",
        # and, when its capped file had the line (M40 F4 DD8): what each step could have taken
        "candidates",
    }
)
ALIAS_FIELDS = frozenset(
    {
        "kind",
        "id",
        "ts",
        "gone",
        "old",
        "new",
        "how",
        "similarity",
        "worktree",
        "branch",
        "commit",
    }
)
FIELDS = {
    "failure": FAILURE_FIELDS,
    "resolution": RESOLUTION_FIELDS,
    "run": RUN_FIELDS,
    "alias": ALIAS_FIELDS,
}
HOWS = frozenset({"same-body", "similar"})
ORIGINS = frozenset({"gate", "lane", "ci", "backfill", "squawk"})
OUTCOMES = frozenset({"failed", "error"})


def store_dir(*, repo: Path = REPO) -> Path:
    """The history directory: ``THE_ONE_TEST_HISTORY_DIR``, else ``the-one-test-history`` inside
    the git common dir."""
    override = os.environ.get(ENV_DIR)
    if override:
        return Path(override)
    out = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--git-common-dir"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    common = Path(out)
    if not common.is_absolute():
        common = repo / common
    return common.resolve() / STORE_DIRNAME


def new_id() -> str:
    return uuid.uuid4().hex[:16]


def validate(record: dict[str, Any]) -> dict[str, Any]:
    """Return *record* if its kind is known and every field is allowed; else ``ValueError``."""
    kind = record.get("kind")
    if kind not in FIELDS:
        raise ValueError(f"unknown record kind: {kind!r}")
    extra = set(record) - FIELDS[kind]
    if extra:
        raise ValueError(f"{kind} record has fields outside the store schema: {sorted(extra)}")
    if kind == "failure":
        if record.get("outcome") not in OUTCOMES:
            raise ValueError(f"failure outcome must be failed or error: {record.get('outcome')!r}")
        if record.get("origin") not in ORIGINS:
            raise ValueError(f"unknown origin: {record.get('origin')!r}")
    if kind == "alias":
        if record.get("how") not in HOWS:
            raise ValueError(f"alias how must be same-body or similar: {record.get('how')!r}")
        old, new = record.get("old"), record.get("new")
        if not isinstance(old, str) or not isinstance(new, str) or old == new:
            raise ValueError("alias old and new must be two different function ids")
        if "[" in old or "[" in new:
            raise ValueError("alias ids are function ids, not items")
    return record


def encode(record: dict[str, Any]) -> bytes:
    """One validated record as a whole line of UTF-8 JSON."""
    validate(record)
    return (json.dumps(record, separators=(",", ":"), sort_keys=True) + "\n").encode("utf-8")


def append(
    record: dict[str, Any], *, directory: Path | None = None, name: str = FAILURES_NAME
) -> None:
    """Append one record: a single checked ``os.write`` on an ``O_APPEND`` descriptor.

    A whole line goes down in one write, so concurrent runs from separate worktrees append
    whole lines (a ``run`` line with ``skipped_nodes`` can reach tens of KB).
    """
    data = encode(record)
    folder = directory or store_dir()
    folder.mkdir(parents=True, exist_ok=True)
    fd = os.open(folder / name, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        written = os.write(fd, data)
    finally:
        os.close(fd)
    if written != len(data):
        raise OSError(f"short write to {name}: {written} of {len(data)} bytes")


def _read_file(path: Path) -> Iterator[dict[str, Any]]:
    if not path.exists():
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue  # a torn or foreign line never blocks a reader
            if isinstance(rec, dict):
                yield rec


def read_all(directory: Path | None = None) -> list[dict[str, Any]]:
    """Every record of ``failures.jsonl`` then ``backfill.jsonl``, in file order."""
    folder = directory or store_dir()
    return [*_read_file(folder / FAILURES_NAME), *_read_file(folder / BACKFILL_NAME)]


def first_resolutions(records: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """``{failure id: resolution}`` keeping the first resolution seen per failure id."""
    out: dict[str, dict[str, Any]] = {}
    for rec in records:
        if rec.get("kind") == "resolution":
            out.setdefault(rec["failure"], rec)
    return out


def _order_key(rec: dict[str, Any]) -> tuple[str, str]:
    return (rec.get("started") or rec.get("ts") or "", rec.get("id") or "")


def unresolved(
    node: str, worktree: str, *, directory: Path | None = None, records: list | None = None
) -> list[dict[str, Any]]:
    """The unresolved failures of a (node, worktree), ordered by ``started``."""
    recs = read_all(directory) if records is None else records
    resolved = first_resolutions(recs)
    found = [
        r
        for r in recs
        if r.get("kind") == "failure"
        and r.get("node") == node
        and r.get("worktree") == worktree
        and r.get("id") not in resolved
    ]
    return sorted(found, key=_order_key)
