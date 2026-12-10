"""The replay: the real catches through the gate's own cap stage, scored against a fixed bar
(M40 F3 DD14).

Each case is a failing test, the commit it failed at and the commit that fixed it (the frozen
snapshot, ``replay-cases.json``). The replay selects as the gate does (``cap.change_and_files``,
``select.select``, ``cap.run``, no copied logic) over the range ``<commit>..<fixing commit>``
with the frozen rules below, and a case is **caught** when the capped selection includes its
failing test. Missing evidence is a miss, never a pass and never dropped.

The bar (7 of 10) and every rule here were fixed before any result and are not tuned to move one.
This module computes; ``replay_render`` prints.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.test_history import cap, cases, catalog, classify, common, freshness, search, store
from scripts.test_map import select

BAR = 7  # two thirds of 10, rounded up (DD14)
ORDERS = ("hits", "query")
BACKTEST = Path("scripts/test_map/backtest_cases.json")
BACKTEST_KINDS = ("recorded", "derived")
EXPECTED_WARNING = "is not an ancestor of the base"
SEARCH_DOWN = "query ranking unavailable"


@dataclass(frozen=True)
class Variant:
    name: str
    source_only: bool = True
    floors: bool = True
    leak_added: bool = False


MAIN = Variant("main")
NO_FLOOR = Variant("without the floor", floors=False)
NON_SOURCE = Variant("non-source-only", source_only=False)
LEAK = Variant("added files leaking", leak_added=True)
VARIANTS = (MAIN, NO_FLOOR, NON_SOURCE, LEAK)


@dataclass(frozen=True)
class Unit:
    """The inputs a cap run shares between cases (one run per order and variant)."""

    range_spec: str
    new_rev: str
    cutoff: str | None
    query: str
    only: tuple[str, ...] = ()


class Replayer:
    """Runs ``cap.run`` for units, once per (unit, order, variant); an error is kept, not
    raised. ``capped`` is the seam the tests replace."""

    def __init__(self, repo: Path, directory: Path | None, base: str | None):
        self.repo, self.directory, self.base = repo, directory, base
        self._selected: dict[tuple, tuple] = {}
        self._runs: dict[tuple, cap.Capped | str] = {}

    def _select(self, unit: Unit, source_only: bool) -> tuple:
        key = (unit.range_spec, source_only, unit.only)
        if key not in self._selected:
            change, files = cap.change_and_files(
                self.repo, unit.range_spec, source_only=source_only, only=unit.only
            )
            sel = select.select(self.repo, unit.range_spec, source_only=source_only, only=unit.only)
            self._selected[key] = (change, files, sel)
        return self._selected[key]

    def capped(self, unit: Unit, order: str, variant: Variant) -> cap.Capped | str:
        key = (unit, order, variant)
        if key not in self._runs:
            try:
                change, files, sel = self._select(unit, variant.source_only)
                self._runs[key] = cap.run(
                    self.repo,
                    sel,
                    change,
                    cap=cap.CAP,
                    query=unit.query,
                    engines=sel.engines or ["chromium"],
                    directory=self.directory,
                    base=self.base,
                    new_rev=unit.new_rev,
                    cutoff=unit.cutoff,
                    files=files,
                    step2_order=order,
                    floors=variant.floors,
                    leak_added=variant.leak_added,
                )
            except Exception as exc:  # a replay that raises is a miss with its reason
                self._runs[key] = f"{type(exc).__name__}: {exc}"
        return self._runs[key]

    def warnings(self, variant: Variant) -> dict[str, int]:
        """Each warning of the *variant*'s finished runs, with how many runs raised it."""
        out: dict[str, int] = {}
        for key, capped in self._runs.items():
            if not isinstance(capped, str) and key[2] == variant:
                for w in capped.warnings:
                    out[w] = out.get(w, 0) + 1
        return out


def target_of(case: dict[str, Any]) -> str:
    return case.get("current") or case["node"]


def _matching(target: str, item: str) -> bool:
    """A bracketed target is one item; a function id matches any item of that function."""
    return item == target if "[" in target else classify.base_of(item) == target


def judge(target: str, capped: cap.Capped | str, known: set[str] | None) -> dict[str, Any]:
    """One case under one run: caught, the step that picked it, step 2's size and the target's
    rank in it, the resolver diagnostics and the per-step counts. Missing evidence is a miss."""
    row: dict[str, Any] = {"caught": False, "step": None, "floor_target": False, "rank": None}
    if isinstance(capped, str):
        return {**row, "error": f"replay failed: {capped}"}
    base = classify.base_of(target)
    row.update(
        step2=len(capped.step2),
        step2_functions=capped.step2_functions,
        step2_files=capped.step2_files,
        fallback_lines=capped.fallback_lines,
        fallback_paths=list(capped.fallback_paths),
        counts=dict(capped.counts),
        picked=len(capped.picks),
    )
    for n, (item, _mark, _hits) in enumerate(capped.step2, 1):
        if _matching(target, item):
            row["rank"] = n
            break
    if known is not None and base not in known:
        return {**row, "error": "target is not in the catalog"}
    hits = [p for p in capped.picks if _matching(target, p.item)]
    if hits:
        row.update(caught=True, step=hits[0].step, floor_target=hits[0].step == cap.STEP_FLOOR)
    return row


def _unit(case: dict[str, Any], query: str) -> Unit:
    return Unit(
        f"{case['commit']}..{case['fixing_commit']}",
        case["fixing_commit"],
        case.get("cutoff") or case.get("failure_ts"),
        query,
    )


def _cutoff_of(repo: Path, commit: str) -> str | None:
    """The commit's committer date as one of the store's UTC stamps."""
    stamp = common.git(repo, "show", "-s", "--format=%cI", commit)
    when = common.epoch(stamp)
    if when is None:
        return None
    return dt.datetime.fromtimestamp(when, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def snapshot_info(directory: Path) -> dict[str, Any]:
    try:
        data = json.loads((directory / cases.SNAPSHOT_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: data.get(k) for k in ("classifier_version", "written_at")}


def backtest_units(repo: Path) -> list[tuple[dict[str, Any], Unit]]:
    try:
        data = json.loads((repo / BACKTEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for case in data.get("cases", []):
        if case.get("kind") not in BACKTEST_KINDS:
            continue
        commit = case["commit"]
        unit = Unit(
            f"{commit}^1..{commit}",
            commit,
            _cutoff_of(repo, commit),
            search.strip_title(case.get("title") or ""),
            tuple(case.get("breaking_paths") or ()),
        )
        out.append((case, unit))
    return out


def _backtest_row(
    case: dict[str, Any], unit: Unit, replayer: Replayer, files: set[str]
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "id": case.get("id"),
        "commit": case["commit"][:9],
        "title": case.get("title"),
        "query": unit.query,
        "files": [],
    }
    for failing in case.get("failing", []):
        target = failing.get("now") or failing.get("into")
        entry: dict[str, Any] = {"file": target or failing.get("file")}
        if target is None or target not in files:
            entry["state"] = {order: "test gone" for order in ORDERS}
        else:
            entry["state"] = {}
            for order in ORDERS:
                capped = replayer.capped(unit, order, MAIN)
                if isinstance(capped, str):
                    entry["state"][order] = f"error: {capped}"
                else:
                    picked = any(classify.file_of(i) == target for i in capped.items)
                    entry["state"][order] = "hit" if picked else "MISS"
        row["files"].append(entry)
    return row


def run_replay(repo: Path, *, write_capped: Path | None = None) -> dict[str, Any] | str:
    """The whole replay as data, or a string (the reason it cannot run)."""
    directory = store.store_dir(repo=repo)
    found = cases.load_snapshot(directory)
    if not found:
        return f"no replay snapshot at {directory / cases.SNAPSHOT_NAME}; run `cases --snapshot`"
    for commit in sorted({c["fixing_commit"] for c in found}):
        if common.git(repo, "cat-file", "-e", f"{commit}^{{commit}}") is None:
            return f"the fixing commit {commit[:9]} no longer resolves"
    started = time.monotonic()
    load0 = os.getloadavg()[0]
    base = freshness.default_base(repo)
    try:
        synced = catalog.sync(repo, None)
    except Exception as exc:  # a clean one-line reason, not a traceback
        return f"the catalog sync failed: {type(exc).__name__}: {exc}"
    records = catalog.collected_records(synced.catalog)
    known = {r["test"] for r in records}
    known_files = {r["file"] for r in records}
    replayer = Replayer(repo, None, base)
    units = [_unit(c, search.strip_title(c.get("subject") or "")) for c in found]
    groups = list(dict.fromkeys(units))  # cases sharing every input share one run
    out: dict[str, Any] = {
        "classifier_version": snapshot_info(directory).get("classifier_version"),
        "bar": BAR,
        "cases": [
            {
                "node": c["node"],
                "target": target_of(c),
                "commit": c["commit"][:9],
                "fixing_commit": c["fixing_commit"][:9],
                "cutoff": u.cutoff,
                "query": u.query,
                "group": groups.index(u) + 1,
            }
            for c, u in zip(found, units, strict=True)
        ],
        "breadth": {
            "fixing_commits": len({c["fixing_commit"] for c in found}),
            "fix_events": len({c.get("fix_event") or cases.fix_event(c) for c in found}),
            "areas": cases.case_areas(repo, found),
        },
        "base": base,
        "orders": {},
        "groups": len(groups),
    }
    for order in ORDERS:
        out["orders"][order] = {
            v.name: [
                judge(target_of(c), replayer.capped(u, order, v), known)
                for c, u in zip(found, units, strict=True)
            ]
            for v in VARIANTS
        }
    warnings = replayer.warnings(MAIN)
    out["warnings"] = warnings
    out["search_unavailable"] = any(w.startswith(SEARCH_DOWN) for w in warnings)
    out["backtest"] = [_backtest_row(c, u, replayer, known_files) for c, u in backtest_units(repo)]
    if write_capped is not None:
        out["capped_files"] = _write_capped(write_capped, replayer, units)
    out["seconds"] = round(time.monotonic() - started, 1)
    out["load"] = [round(load0, 2), round(os.getloadavg()[0], 2)]
    return out


def _write_capped(directory: Path, replayer: Replayer, units: list[Unit]) -> list[str]:
    """Each distinct main-variant replay's capped file, per order, so a hand run executes
    exactly what the replay selected."""
    from scripts.test_history import cap_render

    directory.mkdir(parents=True, exist_ok=True)
    written = []
    for unit in dict.fromkeys(units):
        for order in ORDERS:
            capped = replayer.capped(unit, order, MAIN)
            if isinstance(capped, str):
                continue
            stamp = "".join(ch for ch in (unit.cutoff or "none") if ch.isdigit())
            path = directory / f"{unit.new_rev[:8]}-{stamp}-{order}.capped"
            path.write_text(cap_render.capped_text(capped), encoding="utf-8")
            written.append(str(path))
    return written
