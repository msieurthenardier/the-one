"""Recording a run (DD2, DD3, DD5, DD7): the fingerprint before it, the records after it.

``fingerprint`` is taken when a run starts (``fingerprint.json``, plus ``run.json`` for a
``--parallel`` run). ``record`` reads the junit of the lanes the run scheduled, appends one
``failure`` per failed or errored item and one ``run`` line, closes the episodes the passes
resolve, and refreshes ``durations.json``. Nothing here may fail the runner: the shell calls it
under ``|| true`` and a time limit.
"""

from __future__ import annotations

import hashlib
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from scripts.test_history import changes, classify, common, reflog, store
from scripts.test_map.baseline import node_id

DURATIONS_NAME = "durations.json"
KILLED_RCS = (137, 143)
ORIGIN_OF_MODE = {"full": "gate", "select": "gate", "capped": "gate", "lane": "lane"}


# -- the fingerprint -------------------------------------------------------------------------


def _digest(*chunks: bytes) -> str:
    h = hashlib.sha1()
    for c in chunks:
        h.update(c)
        h.update(b"\0")
    return h.hexdigest()[:16]


def file_fingerprints(repo: Path) -> dict[str, str]:
    """Per browser test file: a hash of the file, ``tests/conftest.py`` and every non-``test_*``
    module under ``tests/browser/`` (a harness change counts as a test change)."""
    browser = repo / "tests" / "browser"
    parts: list[bytes] = []
    conftest = repo / "tests" / "conftest.py"
    if conftest.is_file():
        parts.append(conftest.read_bytes())
    for path in sorted(browser.iterdir()) if browser.is_dir() else []:
        if path.is_file() and path.suffix in (".py", ".js") and not path.name.startswith("test_"):
            parts.append(path.name.encode() + b"\0" + path.read_bytes())
    shared = _digest(*parts)
    return {
        f"tests/browser/{p.name}": _digest(p.read_bytes(), shared.encode())
        for p in sorted(browser.glob("test_*.py"))
    }


def write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def take_fingerprint(repo: Path) -> dict[str, Any]:
    state = common.repo_state(repo)
    cmap = changes.change_map(repo) if state["commit"] else {}
    state["dirty"] = bool(state["dirty"] or cmap)
    return {
        "started": common.now_iso(),
        **state,
        "changed": cmap,
        "test_fp": file_fingerprints(repo),
    }


def fingerprint(
    repo: Path,
    out: Path,
    *,
    run_out: Path | None = None,
    mode: str = "lane",
    engines: list[str] | None = None,
    lanes: list[str] | None = None,
) -> dict[str, Any]:
    fp = take_fingerprint(repo)
    write_json_atomic(out, fp)
    if run_out is not None:
        write_json_atomic(
            run_out,
            {
                "started": fp["started"],
                "mode": mode,
                "engines": engines or [],
                "lanes": lanes or [],
                "lane_rc": {},
            },
        )
    return fp


# -- reading junit ---------------------------------------------------------------------------


class LaneResult:
    """One lane's junit: item outcomes by node id (``passed``, ``failed``, ``error``,
    ``skipped``) and seconds."""

    def __init__(self, lane: str) -> None:
        self.lane = lane
        self.outcomes: dict[str, str] = {}
        self.seconds: dict[str, float] = {}
        self.has_junit = False

    @property
    def errored(self) -> int:
        return sum(1 for o in self.outcomes.values() if o == "error")


def read_junit(lane: str, path: Path | None, repo: Path) -> LaneResult:
    res = LaneResult(lane)
    if path is None or not path.is_file() or path.stat().st_size == 0:
        return res
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return res
    res.has_junit = True
    for case in root.iter("testcase"):
        built = node_id(case.get("classname", ""), case.get("name", ""), repo)
        if built is None:
            continue
        nid = built[0]
        if case.find("failure") is not None:
            outcome = "failed"
        elif case.find("error") is not None:
            outcome = "error"
        elif case.find("skipped") is not None:
            outcome = "skipped"
        else:
            outcome = "passed"
        if res.outcomes.get(nid) in ("failed", "error"):
            continue  # a failure is never overwritten by a later pass of the same id
        res.outcomes[nid] = outcome
        if outcome != "skipped":
            res.seconds[nid] = round(float(case.get("time") or 0.0), 3)
    return res


def lane_status(rc: int | None, result: LaneResult) -> str:
    if not result.has_junit:
        return "no-junit"
    if rc is None:
        return "unknown"  # an unparsable or missing rc is never counted as a clean lane
    if rc in KILLED_RCS:
        return "killed"
    return "ok" if not rc else "failed"


# -- durations (DD7) -------------------------------------------------------------------------


def durations_path(directory: Path | None = None) -> Path:
    return (directory or store.store_dir()) / DURATIONS_NAME


def read_durations(directory: Path | None = None) -> dict[str, float]:
    path = durations_path(directory)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def update_durations(new: dict[str, float], directory: Path | None = None) -> None:
    """Replace ``durations.json`` whole (temp file and rename) with the old seconds plus *new*.

    The read-modify-write takes no lock: two concurrent recorders can lose one seconds update,
    which is benign (the write is atomic, so the file is never torn, and the next run refreshes it).
    """
    merged = {**read_durations(directory), **new}
    write_json_atomic(durations_path(directory), merged)


def seed_durations(repo: Path, directory: Path | None = None, *, force: bool = False) -> int:
    """Seed ``durations.json`` once from Mission 39's ``baseline-f1.json``; returns the count
    seeded, or ``-1`` when the file exists (and *force* is off) or there is no baseline."""
    from scripts.test_map import baseline
    from scripts.test_map import store as map_store

    if durations_path(directory).exists() and not force:
        return -1
    path = map_store.baseline_path(common.common_dir(repo))
    if not path.is_file():
        return -1
    seconds = {
        n: round(s, 3) for n, s in baseline.seconds_by_id(baseline.read_baseline(path)).items()
    }
    update_durations(seconds, directory)
    return len(seconds)


# -- resolving episodes (DD3) ----------------------------------------------------------------


def _engine(node: str, engines: list[str]) -> str | None:
    return common.engine_of(node) or (engines[0] if len(engines) == 1 else None)


def resolve_passes(
    repo: Path,
    *,
    records: list[dict[str, Any]],
    passed: set[str],
    run: dict[str, Any],
    fp: dict[str, Any],
    usage: classify.Usage | None,
    origin: str,
    ts: str,
) -> list[dict[str, Any]]:
    """The ``resolution`` records this run's passes write.

    Only ``gate`` and ``lane`` failures of the same worktree that started before this run are
    closed (backfill failures never are); one pass closes every such failure of the node, all
    classified on the earliest.
    """
    resolved = store.first_resolutions(records)
    pending = {
        r["node"]
        for r in records
        if r.get("kind") == "failure"
        and r.get("origin") in ("gate", "lane")
        and r.get("id") not in resolved
    }
    out: list[dict[str, Any]] = []
    delta_cache: dict[tuple, set[str] | None] = {}
    for node in sorted(passed & pending):
        open_failures = [
            f
            for f in store.unresolved(node, fp["worktree"], records=records)
            if f.get("origin") in ("gate", "lane")
            and (f.get("started") or "") < (run["started"] or "")
        ]
        if not open_failures:
            continue
        first = open_failures[0]
        if not first.get("commit") or not fp.get("commit") or first.get("changed") is None:
            continue  # no change map to take a delta from: the failure stays open
        key = (first["commit"], json.dumps(first["changed"], sort_keys=True))
        if key not in delta_cache:
            try:
                delta_cache[key] = changes.changed_paths(
                    repo, (first["commit"], first["changed"]), (fp["commit"], fp["changed"])
                )
            except Exception:  # an unreachable commit: the delta is unknown
                delta_cache[key] = None
        delta = delta_cache[key]
        if usage is None:  # loaded only when a pass closes a failure
            usage = common.usage_for(repo)
        verdict = classify.classify_changes(usage, node, delta or set())
        failed_at = common.epoch(first.get("ts")) or 0
        if delta is None:
            cls = "unknown"
        elif classify.is_authoring(repo, node, failed_at):
            cls = "authoring"
        else:
            cls = verdict.cls
        fix_paths = sorted(p for p in (delta or ()) if p.startswith(common.KEEP_PREFIXES))
        for failure in open_failures:
            out.append(
                {
                    "kind": "resolution",
                    "failure": failure["id"],
                    "node": node,
                    "fixing_commit": fp["commit"],
                    "dirty": fp["dirty"],
                    "class": cls,
                    "fix_paths": fix_paths,
                    "ts": ts,
                    "origin": origin,
                    "worktree": fp["worktree"],
                    "branch": fp.get("branch"),
                    "exercised_changed": list(verdict.exercised_changed),
                    "tests_changed": verdict.tests_changed,
                }
            )
    return out


# -- record ----------------------------------------------------------------------------------


def _failure(
    node: str, outcome: str, lane: str, mode: str, origin: str, engines: list[str], fp: dict, ts
) -> dict[str, Any]:
    return {
        "kind": "failure",
        "id": store.new_id(),
        "node": node,
        "outcome": outcome,
        "commit": fp.get("commit"),
        "dirty": fp.get("dirty"),
        "lane": lane,
        "mode": mode,
        "engine": _engine(node, engines),
        "ts": ts,
        "started": fp["started"],
        "origin": origin,
        "test_fp": fp.get("test_fp", {}).get(classify.file_of(node)),
        "changed": fp.get("changed"),
        "worktree": fp.get("worktree"),
        "branch": fp.get("branch"),
    }


def record(
    repo: Path,
    *,
    fingerprint_path: Path,
    lanes: list[tuple[str, Path | None, int | None]],
    mode: str,
    engines: list[str],
    origin: str | None = None,
    directory: Path | None = None,
    usage: classify.Usage | None = None,
) -> dict[str, Any]:
    """Append the run's records; *lanes* is ``[(lane, junit path, raw rc)]``. Returns a summary."""
    origin = origin or ORIGIN_OF_MODE.get(mode, "gate")
    fp = json.loads(fingerprint_path.read_text(encoding="utf-8"))
    results = [(lane, read_junit(lane, path, repo), rc) for lane, path, rc in lanes]
    folder = directory or store.store_dir()
    ts = common.now_iso()
    run = {"started": fp["started"]}
    records = store.read_all(folder)

    new_failures: list[dict[str, Any]] = []
    new_resolutions: list[dict[str, Any]] = []
    lanes_out: dict[str, dict[str, Any]] = {}
    counts = {"collected": 0, "passed": 0, "failed": 0, "errors": 0}
    skipped: list[str] = []
    passed: set[str] = set()
    for lane, res, rc in results:
        lanes_out[lane] = {"rc": rc, "status": lane_status(rc, res)}
        infra = classify.infra_lane(
            items=len(res.outcomes), errored=res.errored, has_junit=res.has_junit
        )
        for nid, outcome in sorted(res.outcomes.items()):
            counts["collected"] += 1
            if outcome == "passed":
                counts["passed"] += 1
                passed.add(nid)
            elif outcome == "skipped":
                skipped.append(nid)
            else:
                counts["failed" if outcome == "failed" else "errors"] += 1
                fail = _failure(nid, outcome, lane, mode, origin, engines, fp, ts)
                new_failures.append(fail)
                if infra:  # an environment blow-up: closed at once, never a flake
                    new_resolutions.append(_infra_resolution(fail, fp, origin, ts))
    new_resolutions += resolve_passes(
        repo,
        records=records,
        passed=passed,
        run=run,
        fp=fp,
        usage=usage,
        origin=origin,
        ts=ts,
    )
    run_record = {
        "kind": "run",
        "id": store.new_id(),
        "started": fp["started"],
        "ts": ts,
        "mode": mode,
        "origin": origin,
        "commit": fp.get("commit"),
        "dirty": fp.get("dirty"),
        "worktree": fp.get("worktree"),
        "branch": fp.get("branch"),
        "engines": engines,
        "lanes": lanes_out,
        **counts,
        "skipped_nodes": sorted(skipped),
    }
    for rec in (*new_failures, *new_resolutions, run_record):
        store.append(rec, directory=folder)
    seconds = {n: s for _, res, _ in results for n, s in res.seconds.items()}
    if seconds:
        update_durations(seconds, folder)
    return {
        "run": run_record["id"],
        "failures": len(new_failures),
        "resolutions": len(new_resolutions),
    }


def _infra_resolution(fail: dict, fp: dict, origin: str, ts: str) -> dict[str, Any]:
    return {
        "kind": "resolution",
        "failure": fail["id"],
        "node": fail["node"],
        "fixing_commit": None,
        "dirty": None,
        "class": "infra",
        "fix_paths": [],
        "ts": ts,
        "origin": origin,
        "worktree": fp.get("worktree"),
        "branch": fp.get("branch"),
        "exercised_changed": [],
        "tests_changed": False,
    }


def load_run_json(directory: Path) -> dict[str, Any]:
    return json.loads((directory / "run.json").read_text(encoding="utf-8"))


def record_parallel(
    repo: Path,
    directory: Path,
    rcs: dict[str, int | None],
    *,
    origin: str = "gate",
    store_directory: Path | None = None,
    usage: classify.Usage | None = None,
) -> dict[str, Any]:
    """Record a ``--parallel`` run from its lane dir: ``run.json``, ``fingerprint.json`` and one
    ``<lane>.xml`` per scheduled lane. *rcs* are the raw lane rcs and are written into
    ``run.json``."""
    run = load_run_json(directory)
    run["lane_rc"] = {lane: rcs.get(lane) for lane in run["lanes"]}
    write_json_atomic(directory / "run.json", run)
    lanes = [(lane, directory / f"{lane}.xml", run["lane_rc"].get(lane)) for lane in run["lanes"]]
    return record(
        repo,
        fingerprint_path=directory / "fingerprint.json",
        lanes=lanes,
        mode=run["mode"],
        engines=run["engines"],
        origin=origin,
        directory=store_directory,
        usage=usage,
    )


# -- the head commit a dirty pass was waiting for (DD1) -------------------------------------


def fixing_commit(res: dict[str, Any], repo: Path) -> str | None:
    """A resolution's fixing commit, read: a dirty pass's fix was uncommitted then, so it is the
    next commit on the branch after the pass (through the reflog helpers)."""
    if res.get("dirty") and res.get("branch"):
        at = common.epoch(res.get("ts"))
        worktree = res.get("worktree")
        where = Path(worktree) if worktree and Path(worktree).is_dir() else repo
        return reflog.next_commit_on(res["branch"], at or 0, where)
    return res.get("fixing_commit")
