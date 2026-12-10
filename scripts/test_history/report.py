"""Scores and the report (DD6), from the store alone plus the current test universe.

Score per test function: catches minus flakes minus test-fixes over its episodes. ``change``,
``authoring``, ``unknown``, ``infra`` and ``open`` count 0, and no failures means 0.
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
from scripts.test_history import classify, common, episodes, lanes, record, store

BROWSER = "tests/browser/"
_DEF = re.compile(r"^\+\s*(?:async\s+)?def (test_\w+)\s*\(")
CHURN_DAYS = 90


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


def first_def_times(repo: Path) -> dict[tuple[str, str], int]:
    """``{(test file, function): committer time of the first commit that added its def}``.

    One ``git log -p`` over ``tests/browser``; history before a file rename is missed."""
    done = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "log",
            "--reverse",
            "--no-renames",
            "--no-merges",
            "--format=C\t%ct",
            "-p",
            "-U0",
            "-G",
            "def test_",
            "--",
            "tests/browser",
        ],
        capture_output=True,
        text=True,
    )
    out: dict[tuple[str, str], int] = {}
    ts = 0
    path = ""
    for line in done.stdout.splitlines():
        if line.startswith("C\t"):
            ts = int(line[2:])
        elif line.startswith("+++ b/"):
            path = line[6:]
        elif line.startswith("+"):
            m = _DEF.match(line)
            if m:
                out.setdefault((path, m.group(1)), ts)
    return out


def churn_index(
    repo: Path, days: int = CHURN_DAYS, until: str | None = None
) -> dict[str, set[int]]:
    """``{file: {commit index}}`` for commits of the last *days* days (one ``git log`` call).

    *until* (an ISO time; the replay seam) ends the window there, and the window is the *days*
    before it, so a replay at an old cutoff sees that time's churn. Unset: as it always was."""
    window = [f"--since={days}.days"]
    if until:
        at = common.epoch(until)
        window = [f"--until={until}"]
        if at is not None:
            window.append(f"--since={common.iso(at - days * 86400)}")
    done = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "log",
            *window,
            "--no-merges",
            "--name-only",
            "--format=%x00",
        ],
        capture_output=True,
        text=True,
    )
    index: dict[str, set[int]] = {}
    for i, block in enumerate(done.stdout.split("\0")[1:]):
        for name in block.split("\n"):
            if name.strip():
                index.setdefault(name.strip(), set()).add(i)
    return index


def _function_of(item: str) -> str:
    return classify.base_of(item)


def _full_runs(
    runs: list[dict[str, Any]],
    failed_in: dict[tuple, set[str]],
    functions: dict[str, list[str]],
    file_lane: dict[str, str],
    first_def: dict[tuple[str, str], int],
) -> dict[str, int]:
    """Full runs each function passed: the engines cover its items, its lane produced junit and
    was not killed, the run is on or after its def's first commit, and no item failed or was
    skipped."""
    counts = dict.fromkeys(functions, 0)
    for run in runs:
        if run.get("mode") != "full":
            continue
        engines = set(run.get("engines") or [])
        run_ts = common.epoch(run.get("ts")) or 0
        bad = failed_in.get((run.get("started"), run.get("worktree")), set())
        bad = bad | set(run.get("skipped_nodes") or [])
        bad_functions = {_function_of(n) for n in bad}
        for func, items in functions.items():
            lane = file_lane.get(classify.file_of(func))
            if lane is None or (run.get("lanes") or {}).get(lane, {}).get("status") not in (
                "ok",
                "failed",
            ):
                continue
            item_engines = {e for e in map(common.engine_of, items) if e}
            if item_engines and not item_engines <= engines:
                continue
            born = first_def.get((classify.file_of(func), classify.function_name(func)))
            if born is not None and run_ts < born:
                continue
            if func not in bad_functions:
                counts[func] += 1
    return counts


def _until(records: list[dict[str, Any]], until: str | None) -> list[dict[str, Any]]:
    """The *records* of every kind stamped no later than *until* (a record with no ``ts`` stays).
    Applied before canonicalization and ``episodes()``: a failure before the cutoff whose catch or
    flake resolution came after it then reads as open, so its class cannot leak into a replay."""
    if until is None:
        return records
    return [r for r in records if not r.get("ts") or r["ts"] <= until]


def scores(
    repo: Path,
    directory: Path | None,
    *,
    universe: list[str],
    aliases: Iterable[dict[str, Any]] = (),
    until: str | None = None,
    usage: classify.Usage | None = None,
) -> dict[str, dict[str, Any]]:
    """Per function of *universe*: ``score``, ``churn`` and ``catch_items`` (the failed items of
    its catch episodes), nothing else. The cap stage's lean path: no ``first_def_times`` (a
    whole-history ``git log -p``) and no ``_full_runs``. *until* is the replay seam of ``build``."""
    records = _until(store.read_all(directory), until)
    functions: dict[str, list[str]] = {}
    for item in universe:
        functions.setdefault(_function_of(item), []).append(item)
    fset = set(functions)
    alias_idx = alias_index.build_index([*alias_index.store_aliases(records), *aliases])
    records = alias_index.canonicalize(records, fset, alias_idx)
    rows: dict[str, dict[str, Any]] = {
        f: {"score": 0, "churn": 0, "catch_items": []} for f in functions
    }
    for ep in episodes.episodes(records):
        func = _function_of(ep.node)
        if not ep.node.startswith(BROWSER) or func not in rows:
            continue
        if ep.cls == "catch":
            rows[func]["score"] += 1
            rows[func]["catch_items"].append(ep.node)
        elif ep.cls in ("flake", "test-fix"):
            rows[func]["score"] -= 1
    index = churn_index(repo, until=until)
    usage = usage if usage is not None else common.usage_for(repo)
    for func, row in rows.items():
        earlier = alias_index.predecessors(func, fset, alias_idx)
        commits: set[int] = set()
        for f in usage.exercised(func, earlier) or ():
            commits |= index.get(f, set())
        row["churn"] = len(commits)
    return rows


def build(
    repo: Path,
    directory: Path | None = None,
    *,
    since_days: int | None = None,
    universe: list[str] | None = None,
    note: str | None = None,
    usage: classify.Usage | None = None,
    use_git_history: bool = True,
    aliases: Iterable[dict[str, Any]] = (),
    until: str | None = None,
) -> dict[str, Any]:
    """The report data: per-function rows, deletion candidates, retired tests and totals.

    The store's alias records plus *aliases* (a sync's in-memory ones) carry a renamed test's
    history to its current id: the records are canonicalized against the universe's functions
    before episodes, runs and ``failed_in`` are built (no universe: no change). *until* drops
    every record stamped after it first (the replay seam)."""
    records = _until(store.read_all(directory), until)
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
        return rows.setdefault(
            func,
            {
                "test": func,
                "score": 0,
                "catches": 0,
                "flakes": 0,
                "test_fixes": 0,
                "changes": 0,
                "open": 0,
                "last_failure": None,
            },
        )

    for func in functions:
        row(func)
    for ep in eps:
        r = row(_function_of(ep.node))
        key = {
            "catch": "catches",
            "flake": "flakes",
            "test-fix": "test_fixes",
            "change": "changes",
            "open": "open",
        }.get(ep.cls)
        if key:
            r[key] += 1
        last = ep.last
        if r["last_failure"] is None or (last.get("ts") or "") > r["last_failure"]["ts"]:
            res = ep.resolution
            r["last_failure"] = {
                "ts": last.get("ts"),
                "node": ep.node,
                "class": ep.cls,
                "commit": last.get("commit"),
                "fixing_commit": record.fixing_commit(res, repo) if res else None,
            }
    for r in rows.values():
        r["score"] = r["catches"] - r["flakes"] - r["test_fixes"]
    failed_in: dict[tuple, set[str]] = {}
    for rec in records:
        if rec.get("kind") == "failure":
            failed_in.setdefault((rec.get("started"), rec.get("worktree")), set()).add(rec["node"])
    full: dict[str, int] = {}
    if functions and use_git_history and any(r.get("mode") == "full" for r in runs):
        full = _full_runs(runs, failed_in, functions, lanes.file_lanes(repo), first_def_times(repo))
    index = {}
    if use_git_history:  # unset: the call is exactly what it always was
        index = churn_index(repo) if until is None else churn_index(repo, until=until)
    usage = usage if usage is not None else common.usage_for(repo)
    for func, r in rows.items():
        r["full_runs"] = full.get(func, 0)
        earlier = alias_index.predecessors(func, fset, alias_idx)
        files = usage.exercised(func, earlier)
        commits: set[int] = set()
        for f in files or ():
            commits |= index.get(f, set())
        r["churn"] = len(commits)
    tests = sorted((r for r in rows.values() if r["test"] in functions), key=_sort_key)
    retired = sorted((r for r in rows.values() if r["test"] not in functions), key=_sort_key)
    if universe is None:  # no universe: every test with history is listed, none is retired
        tests, retired = retired, []
    candidates = sorted(
        (r for r in tests if r["catches"] == 0), key=lambda r: (-r["full_runs"], r["test"])
    )
    return {
        "generated": common.now_iso(),
        "since_days": since_days,
        "universe_note": note,
        "totals": {
            "tests": len(tests),
            "nonzero_score": sum(1 for r in tests if r["score"] != 0),
            "with_catch": sum(1 for r in tests if r["catches"] > 0),
            "deletion_candidates": len(candidates),
            "retired_with_history": len(retired),
            "runs": len(runs),
            "full_runs": sum(1 for r in runs if r.get("mode") == "full"),
        },
        "tests": tests,
        "deletion_candidates": [
            {"test": r["test"], "full_runs": r["full_runs"], "churn": r["churn"]}
            for r in candidates
        ],
        "retired": retired,
    }


def _sort_key(r: dict[str, Any]) -> tuple:
    return (-r["score"], -r["catches"], r["test"])


def _last(r: dict[str, Any]) -> str:
    last = r["last_failure"]
    if not last:
        return "-"
    fix = (last["fixing_commit"] or "-")[:9]
    return f"{(last['ts'] or '-')[:10]} {last['class']} {(last['commit'] or '-')[:9]}->{fix}"


def render(data: dict[str, Any]) -> str:
    t = data["totals"]
    window = f"last {data['since_days']} days" if data["since_days"] else "all history"
    lines = [
        f"test history report ({window}); generated {data['generated']}",
        f"tests: {t['tests']}; with a nonzero score: {t['nonzero_score']}; "
        f"with a catch: {t['with_catch']}; deletion candidates: {t['deletion_candidates']}; "
        f"recorded runs: {t['runs']} ({t['full_runs']} full)",
    ]
    if data["universe_note"]:
        lines.append(f"warning: {data['universe_note']}; listing the tests with history only")
    lines += ["", "score catch flake fix open churn fullruns  test  [last failure]"]
    for r in data["tests"]:
        lines.append(
            f"{r['score']:>5} {r['catches']:>5} {r['flakes']:>5} {r['test_fixes']:>3} "
            f"{r['open']:>4} {r['churn']:>5} {r['full_runs']:>8}  {r['test']}  [{_last(r)}]"
        )
    lines += [
        "",
        f"deletion candidates ({len(data['deletion_candidates'])}): no catch in the window",
    ]
    lines.append("fullruns churn  test")
    for c in data["deletion_candidates"]:
        lines.append(f"{c['full_runs']:>8} {c['churn']:>5}  {c['test']}")
    if data["retired"]:
        lines += ["", f"retired tests with history ({len(data['retired'])})"]
        for r in data["retired"]:
            lines.append(
                f"{r['score']:>5} {r['catches']:>5} {r['flakes']:>5} {r['test_fixes']:>3}"
                f"  {r['test']}  [{_last(r)}]"
            )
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
