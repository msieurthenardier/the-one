"""The ``catalog`` commands: ``sync``, ``summary`` and ``show <id>`` (M40 F2 DD10)."""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

from scripts.test_history import aliases, catalog, common, freshness, record, report, store

MAX_LINES = 20


def render_summary(result: catalog.SyncResult, fresh: freshness.Result | None = None) -> str:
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
    lines += freshness_lines(fresh)
    if cat.header.get("collect_pending"):
        lines.append("collect pending: the next collecting sync will collect")
    lines += [f"note: {n}" for n in result.notes]
    return "\n".join(lines) + "\n"


def annotate(
    repo: Path, result: catalog.SyncResult, directory: Path | None
) -> freshness.Result | None:
    """Put each record's ``code`` status and the header's ``freshness`` block on *result*'s
    catalog, reusing the cached block when its key still matches (no git diff, no parse), else
    recomputing and saving the patch onto a re-loaded catalog (skipped when its record ids differ
    from the ones computed for: a concurrent sync wrote in between)."""
    cat = result.catalog
    if not cat.records:
        return None
    directory = (directory or store.store_dir(repo=repo)) if catalog.history_on() else None
    stored = aliases.store_aliases(store.read_all(directory))
    index = aliases.build_index([*stored, *result.aliases])
    key = freshness.cache_key(repo, cat.records, index)
    block = cat.header.get(freshness.HEADER_FIELD)
    if (
        isinstance(block, dict)
        and block.get("key") == key
        and all(freshness.CODE_FIELD in r for r in cat.records.values())
    ):
        return freshness.Result.cached(block, cat.records)
    res = freshness.status(repo, cat.records, index=index)
    for ident, rec in cat.records.items():
        rec[freshness.CODE_FIELD] = res.statuses[ident]
    cat.header[freshness.HEADER_FIELD] = res.block()
    if directory is not None:
        path = catalog.catalog_path(directory, catalog.worktree_of(repo))
        disk = catalog.load(path)
        if disk is not None and set(disk.records) == set(cat.records):
            for ident, rec in disk.records.items():
                rec[freshness.CODE_FIELD] = res.statuses[ident]
            disk.header[freshness.HEADER_FIELD] = res.block()
            try:
                catalog.save(path, disk)
            except OSError:
                pass
    return res


def freshness_lines(res: freshness.Result | None) -> list[str]:
    if res is None:
        return []
    counts = ", ".join(f"{s} {res.counts.get(s, 0)}" for s in freshness.STATUSES)
    lines = [f"code: {counts}"]
    if res.store_commit:
        lines.append(
            f"per-test store: {res.store_commit[:8]}, {res.behind} commit(s) behind the base; "
            f"{len(res.added)} app file(s) added since; "
            f"{len(res.harness_changed)} harness file(s) changed"
        )
    stale = sorted(i for i, s in res.statuses.items() if s == "stale")
    lines += [f"  stale: {i}" for i in stale[:MAX_LINES]]
    if len(stale) > MAX_LINES:
        lines.append(f"  ... and {len(stale) - MAX_LINES} more")
    lines += [f"note: {n}" for n in res.notes]
    return lines


def render_show(rec: dict, seconds: dict[str, float], row: dict | None) -> str:
    lines = [f"{k}: {rec[k]}" for k in rec if k != "minhash"]
    lines.append(f"minhash: {len(rec['minhash'])} values")
    lines.append("seconds: " + (", ".join(f"{k} {v}s" for k, v in sorted(seconds.items())) or "-"))
    if row is None:
        lines.append("report: no row (not collected)")
    else:
        lines.append(
            f"report: score {row['score']}, catches {row['catches']}, flakes {row['flakes']}, "
            f"full runs passed {row['full_runs']}"
        )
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
    fresh = annotate(repo, result, directory)
    if fresh is not None and fresh.warning:
        print(fresh.warning, file=sys.stderr)
    if action == "summary":
        return 0, render_summary(result, fresh)
    rec = result.catalog.records.get(ident or "")
    if rec is None:
        return 2, f"unknown test id: {ident}\n"
    stored = aliases.store_aliases(store.read_all(directory))
    index = aliases.build_index([*stored, *result.aliases])
    live = {r["test"] for r in result.catalog.records.values() if r["collected"]}
    seconds = catalog.durations_by_engine(rec, record.read_durations(directory), index, live)
    data = report.build(
        repo, directory, universe=catalog.universe_of(result.catalog), aliases=result.aliases
    )
    row = next((r for r in data["tests"] if r["test"] == ident), None)
    return 0, render_show(rec, seconds, row)
