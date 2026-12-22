"""The ``catalog`` commands: ``sync``, ``summary`` and ``show <id>`` (M40 F2 DD10)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from scripts.test_history import aliases, catalog, common, record, report, store

MAX_LINES = 20


def alias_index(directory: Path | None, found: Iterable[dict[str, Any]] = ()) -> aliases.Index:
    """The alias index over the history store's aliases and the *found* ones of a sync."""
    return aliases.build_index([*aliases.store_aliases(store.read_all(directory)), *found])


def render_summary(result: catalog.SyncResult) -> str:
    cat = result.catalog
    recs = list(cat.records.values())
    collected = [r for r in recs if r["collected"]]
    lane_counts = Counter(r["lane"] or "-" for r in collected)
    engine_items: Counter[str] = Counter()
    for r in collected:
        for item in r["items"]:
            engine_items[common.engine_of(item) or "-"] += 1
    lines = [
        f"functions: {len(collected)} collected, {len(recs) - len(collected)} not collected "
        f"({len(recs)} records)",
        f"items: {sum(len(r['items']) for r in collected)}; "
        f"files: {len({r['file'] for r in recs})}",
        "lanes: " + ", ".join(f"{k} {v}" for k, v in sorted(lane_counts.items())),
        "engines: " + ", ".join(f"{k} {v}" for k, v in sorted(engine_items.items())),
        result.cost_line(),
    ]
    minted = cat.header.get("minted") or []
    lines.append(f"aliases minted by the last minting sync: {len(minted)}")
    lines += [
        f"  {m['old']} -> {m['new']}  {m['how']}  {m['similarity']}" for m in minted[:MAX_LINES]
    ]
    if len(minted) > MAX_LINES:
        lines.append(f"  ... and {len(minted) - MAX_LINES} more")
    lines.append(f"tombstones held: {len(cat.header.get('tombstones') or [])}")
    if cat.header.get("collect_pending"):
        lines.append("collect pending: the next collecting sync will collect")
    lines += [f"note: {n}" for n in result.notes]
    return "\n".join(lines) + "\n"


def render_show(rec: dict, seconds: dict[str, float], row: dict | None) -> str:
    lines = [f"{k}: {rec[k]}" for k in rec if k != "minhash"]
    lines.append(f"minhash: {len(rec['minhash'])} values")
    lines.append("seconds: " + (", ".join(f"{k} {v}s" for k, v in sorted(seconds.items())) or "-"))
    if row is None:
        lines.append("report: no row (not collected)")
    else:
        lines.append(f"report: failures {row['failures']}, open {row['open']}")
    return "\n".join(lines) + "\n"


def run(
    repo: Path, directory: Path | None, action: str, ident: str | None, *, force: bool
) -> tuple[int, str]:
    """``(exit code, text)`` of one ``catalog`` command."""
    if action == "show" and not ident:
        return 2, "catalog show needs a test id\n"
    result = catalog.sync(repo, directory, force_collect=force and action == "sync")
    if action == "sync":
        return 0, "".join(f"note: {n}\n" for n in result.notes) + result.cost_line() + "\n"
    if action == "summary":
        return 0, render_summary(result)
    rec = result.catalog.records.get(ident or "")
    if rec is None:
        return 2, f"unknown test id: {ident}\n"
    index = alias_index(directory, result.aliases)
    live = {r["test"] for r in result.catalog.records.values() if r["collected"]}
    seconds = catalog.durations_by_engine(rec, record.read_durations(directory), index, live)
    data = report.build(
        repo, directory, universe=catalog.universe_of(result.catalog), aliases=result.aliases
    )
    row = next((r for r in data["tests"] if r["test"] == ident), None)
    return 0, render_show(rec, seconds, row)
