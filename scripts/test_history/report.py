"""The report, from the store alone plus the current test universe.

Per test function: open failures, the count of its failure episodes and the last failure. Failures
are no longer scored (catch / flake / fix needed the test map, retired in sortie 32); the report
shows the run totals and what failed.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from scripts.test_history import aliases as alias_index
from scripts.test_history import classify, common, episodes, record, store

BROWSER = "tests/browser/"


_ERROR_LINE = re.compile(r"^ERROR (tests/browser/\S+)", re.M)


def collect_universe(repo: Path, timeout: int = 300) -> tuple[list[str] | None, str | None]:
    """The browser test ids of ``pytest --collect-only`` (both engines), or ``(None, why)``."""
    ids, _errored, why = collect_items(repo, timeout)
    return ids, why


def collect_items(repo: Path, timeout: int = 300) -> tuple[list[str] | None, set[str], str | None]:
    """``(ids, errored files, why)`` of ``pytest --collect-only`` (both engines).

    A file that fails to import is named on an ``ERROR <path>`` line; the other files' items are
    still listed (the exit code is ignored). ``ids`` is ``None`` when nothing was collected."""
    env = {
        **os.environ,
        "THE_ONE_TEST_ENGINES": "chromium,webkit",
        "PYTEST_ADDOPTS": "",
    }
    try:
        done = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "tests/browser",
                "-m",
                "browser",
                "--collect-only",
                "-q",
                "-p",
                "no:cacheprovider",
            ],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return None, set(), f"collect-only failed: {type(exc).__name__}"
    ids = [ln.strip() for ln in done.stdout.splitlines() if ln.startswith(BROWSER) and "::" in ln]
    errored = set(_ERROR_LINE.findall(done.stdout))
    if not ids:
        return None, errored, f"collect-only found no tests (exit {done.returncode})"
    return ids, errored, None


def _function_of(item: str) -> str:
    return classify.base_of(item)


def build(
    repo: Path,
    directory: Path | None = None,
    *,
    since_days: int | None = None,
    universe: list[str] | None = None,
    note: str | None = None,
    aliases: Iterable[dict[str, Any]] = (),
) -> dict[str, Any]:
    """The report data: per-function rows, retired tests and the run totals.

    The store's alias records plus *aliases* (a sync's in-memory ones) carry a renamed test's
    history to its current id: the records are canonicalized against the universe's functions
    before episodes and runs are built (no universe: no change)."""
    records = store.read_all(directory)
    functions: dict[str, list[str]] = {}
    for item in universe or []:
        functions.setdefault(_function_of(item), []).append(item)
    fset = set(functions)
    alias_idx = alias_index.build_index([*alias_index.store_aliases(records), *aliases])
    records = alias_index.canonicalize(records, fset, alias_idx)
    cutoff = None
    if since_days is not None:
        cutoff = common.iso(time.time() - since_days * 86400)
    eps = [
        e
        for e in episodes.episodes(records)
        if e.node.startswith(BROWSER) and (cutoff is None or (e.first.get("ts") or "") >= cutoff)
    ]
    runs = [
        r
        for r in records
        if r.get("kind") == "run" and (cutoff is None or (r.get("ts") or "") >= cutoff)
    ]
    rows: dict[str, dict[str, Any]] = {}

    def row(func: str) -> dict[str, Any]:
        return rows.setdefault(func, {"test": func, "open": 0, "failures": 0, "last_failure": None})

    for func in functions:
        row(func)
    for ep in eps:
        r = row(_function_of(ep.node))
        r["failures"] += 1
        if ep.cls == "open":
            r["open"] += 1
        last = ep.last
        if r["last_failure"] is None or (last.get("ts") or "") > r["last_failure"]["ts"]:
            res = ep.resolution
            r["last_failure"] = {
                "ts": last.get("ts"),
                "commit": last.get("commit"),
                "fixing_commit": record.fixing_commit(res, repo) if res else None,
            }
    tests = sorted((r for r in rows.values() if r["test"] in functions), key=_sort_key)
    retired = sorted((r for r in rows.values() if r["test"] not in functions), key=_sort_key)
    if universe is None:  # no universe: every test with history is listed, none is retired
        tests, retired = retired, []
    return {
        "generated": common.now_iso(),
        "since_days": since_days,
        "universe_note": note,
        "totals": {
            "tests": len(tests),
            "retired_with_history": len(retired),
            "runs": len(runs),
            "full_runs": sum(1 for r in runs if r.get("mode") == "full"),
        },
        "tests": tests,
        "retired": retired,
    }


def _sort_key(r: dict[str, Any]) -> tuple:
    return (-r["failures"], -r["open"], r["test"])


def _last(r: dict[str, Any]) -> str:
    last = r["last_failure"]
    if not last:
        return "-"
    fix = (last["fixing_commit"] or "-")[:9]
    return f"{(last['ts'] or '-')[:10]} {(last['commit'] or '-')[:9]}->{fix}"


def render(data: dict[str, Any]) -> str:
    t = data["totals"]
    window = f"last {data['since_days']} days" if data["since_days"] else "all history"
    lines = [
        f"test history report ({window}); generated {data['generated']}",
        f"tests: {t['tests']}; recorded runs: {t['runs']} ({t['full_runs']} full)",
    ]
    if data["universe_note"]:
        lines.append(f"warning: {data['universe_note']}; listing the tests with history only")
    lines += ["", "open failures  test  [last failure]"]
    for r in data["tests"]:
        lines.append(f"{r['open']:>4} {r['failures']:>8}  {r['test']}  [{_last(r)}]")
    if data["retired"]:
        lines += ["", f"retired tests with history ({len(data['retired'])})"]
        for r in data["retired"]:
            lines.append(f"{r['open']:>4} {r['failures']:>8}  {r['test']}  [{_last(r)}]")
    return "\n".join(lines) + "\n"


def catalog_universe(
    repo: Path, directory: Path | None
) -> tuple[list[str] | None, str | None, list[dict[str, Any]]]:
    """``(items, note, aliases)`` from a collecting catalog sync (its notes go to stderr).

    When the sync's collect failed, or no function is collected, there is no universe: the
    items are ``None`` and the note says why, as a failed ``collect_universe`` did."""
    from scripts.test_history import catalog  # catalog imports report: no module-level cycle

    try:
        result = catalog.sync(repo, directory)
    except Exception as exc:
        return None, f"catalog sync failed: {type(exc).__name__}", []
    for line in result.notes:
        print(f"note: {line}", file=sys.stderr)
    items = catalog.universe_of(result.catalog)
    if result.collect_error or not items:
        return None, result.collect_error or "catalog has no collected tests", []
    return items, None, result.aliases


def run_report(repo: Path, directory: Path | None, *, since_days: int | None, as_json: bool) -> str:
    universe, note, found = catalog_universe(repo, directory)
    data = build(
        repo, directory, since_days=since_days, universe=universe, note=note, aliases=found
    )
    if as_json:
        return json.dumps(data, indent=1) + "\n"
    return render(data)
