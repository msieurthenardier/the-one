"""The replay's report and its command (M40 F3 DD14): tables from ``replay.run_replay``'s data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.test_history import cap, replay

RULES = (
    "frozen rules (DD14): bar 7 of 10 cases; range <commit>..<fixing commit>, source-only; "
    "freshness against today's merge-base; the resolver's new_rev is the fixing commit; scores "
    "and churn see only history before the failure (the case's cutoff); added files get no "
    "per-test hit; query = the fixing commit's subject with its label stripped; engines "
    "chromium unless the selector sets them; cap 100; candidates are today's catalog. Missing "
    "evidence (target not in the catalog, change not computable, replay error) is a miss."
)


def caught(rows: list[dict[str, Any]]) -> int:
    return sum(1 for r in rows if r["caught"])


def verdict(n: int, bar: int, total: int) -> str:
    return f"caught {n} of {total} (bar {bar}): {'PASS' if n >= bar else 'FAIL'}"


def by_step(rows: list[dict[str, Any]]) -> dict[str, int]:
    out = dict.fromkeys(cap.STEPS, 0)
    for r in rows:
        if r["caught"]:
            out[r["step"]] += 1
    return out


def _changed(rows: list[dict[str, Any]], main: list[dict[str, Any]]) -> str:
    moved = [
        f"#{i} {'gained' if r['caught'] else 'lost'}"
        for i, (r, m) in enumerate(zip(rows, main, strict=True), 1)
        if r["caught"] != m["caught"]
    ]
    return ", ".join(moved) or "no case changed"


def _cell(row: dict[str, Any]) -> str:
    if row.get("error") and not row["caught"]:
        return f"MISS ({row['error']})"
    rank = f"rank {row['rank']}" if row["rank"] else "no hit"
    return f"{'caught' if row['caught'] else 'MISS'} via {row['step'] or 'none'}; step 2: {rank}"


def render(data: dict[str, Any]) -> str:
    bar = data["bar"]
    total = len(data["cases"])
    orders = data["orders"]
    lines = ["replay: the real catches through the gate's cap stage (Mission 40 Flight 3 DD14)"]
    if data["search_unavailable"]:
        lines.append(
            "WARNING: the query ranking was unavailable: every case ran the NO-QUERY order, so "
            "this result is measured without the query"
        )
    b = data["breadth"]
    lines += [
        f"classifier version {data['classifier_version']}; breadth: {b['fixing_commits']} "
        f"fixing commit(s), {b['fix_events']} fix event(s), areas {', '.join(b['areas']) or '-'}",
        f"cases {len(data['cases'])} in {data['groups']} shared-input group(s); freshness base "
        f"{(data['base'] or '-')[:9]}",
        RULES,
        "",
        "RESULT",
    ]
    for order in replay.ORDERS:
        main = orders[order][replay.MAIN.name]
        no_floor = orders[order][replay.NO_FLOOR.name]
        n, nf = caught(main), caught(no_floor)
        floor_n = by_step(main)[cap.STEP_FLOOR]
        note = ""
        if n >= bar and nf < bar:
            note = "  (PASS NOT EARNED: it holds only with the floor's catches)"
        lines.append(
            f"  step 2 order {order}: {verdict(n, bar, total)}; floor-credited {floor_n}; "
            f"without the floor {nf} of {total} ({'PASS' if nf >= bar else 'FAIL'}){note}"
        )
    lines += ["", "PER CASE (step 2 rank is the target's place in step 2's order)"]
    for i, case in enumerate(data["cases"], 1):
        lines.append(
            f"  #{i} group {case['group']} {case['target']}  "
            f"[{case['commit']}..{case['fixing_commit']} cutoff {case['cutoff']}]"
        )
        for order in replay.ORDERS:
            row = orders[order][replay.MAIN.name][i - 1]
            extra = ""
            if "step2" in row:
                extra = (
                    f"; step 2 size {row['step2']} ({row['step2_functions']} function-level, "
                    f"{row['step2_files']} file-level); fallback lines {row['fallback_lines']}"
                    f" in {len(row['fallback_paths'])} path(s)"
                    f"{'; FLOOR TARGET' if row['floor_target'] else ''}"
                )
            lines.append(f"      {order:5} {_cell(row)}{extra}")
    lines += ["", "PER-STEP COUNTS (items picked per step, one line per distinct replay)"]
    seen: set[tuple] = set()
    for order in replay.ORDERS:
        for case, row in zip(data["cases"], orders[order][replay.MAIN.name], strict=True):
            if "counts" not in row or (case["group"], order) in seen:
                continue
            seen.add((case["group"], order))
            counts = ", ".join(f"{s} {row['counts'].get(s, 0)}" for s in cap.STEPS)
            lines.append(f"  group {case['group']} {order:5}: {row['picked']} items ({counts})")
    lines += ["", "CONTRIBUTIONS (the step that picked the target)"]
    header = "  " + " ".join(f"{s:>8}" for s in (*cap.STEPS, "none"))
    lines.append(f"{header}")
    for order in replay.ORDERS:
        main = orders[order][replay.MAIN.name]
        steps = by_step(main)
        row = " ".join(f"{steps[s]:>8}" for s in cap.STEPS) + f" {total - caught(main):>8}"
        lines.append(f"  {order:5}{row}")
    for i, case in enumerate(data["cases"], 1):
        picks = [orders[o][replay.MAIN.name][i - 1]["step"] or "none" for o in replay.ORDERS]
        lines.append(f"  #{i} " + ", ".join(f"{o} {s}" for o, s in zip(replay.ORDERS, picks)))
    lines += ["", "SENSITIVITY (not the bar)"]
    for variant, label in (
        (replay.NO_FLOOR, "without the floor"),
        (replay.NON_SOURCE, "non-source-only (tests/ paths kept)"),
        (
            replay.LEAK,
            "added files leaking (labelled: the store recorded these files after the failure)",
        ),
    ):
        for order in replay.ORDERS:
            rows = orders[order][variant.name]
            main = orders[order][replay.MAIN.name]
            lines.append(
                f"  {label}, {order}: caught {caught(rows)} of {total}; {_changed(rows, main)}"
            )
    lines += [
        "",
        "BACKTEST (written in hindsight; no bar; hit = a picked item from a failing file)",
    ]
    totals = {o: [0, 0] for o in replay.ORDERS}
    for row in data["backtest"]:
        for f in row["files"]:
            cells = ", ".join(f"{o} {f['state'][o]}" for o in replay.ORDERS)
            lines.append(f"  {row['id']} ({row['commit']}) {f['file']}: {cells}")
            for o in replay.ORDERS:
                if f["state"][o] in ("hit", "MISS"):
                    totals[o][1] += 1
                    totals[o][0] += f["state"][o] == "hit"
    lines.append(
        "  totals (test gone counted in none): "
        + "; ".join(f"{o} {h} of {n}" for o, (h, n) in totals.items())
    )
    lines += ["", "WARNINGS (distinct, over the main replays)"]
    for text, n in data["warnings"].items():
        tag = " [expected on every replay]" if replay.EXPECTED_WARNING in text else ""
        lines.append(f"  x{n} {text}{tag}")
    lines += [
        "",
        f"replay wall time {data['seconds']}s; host load (1 min) {data['load'][0]} at start, "
        f"{data['load'][1]} at end",
    ]
    for path in data.get("capped_files", []):
        lines.append(f"capped file: {path}")
    return "\n".join(lines) + "\n"


def run_command(repo: Path, *, as_json: bool, write_capped: Path | None) -> tuple[int, str, str]:
    """``(exit code, stdout, stderr)`` of ``replay``."""
    data = replay.run_replay(repo, write_capped=write_capped)
    if isinstance(data, str):
        return 1, "", f"replay: {data}\n"
    return 0, (json.dumps(data, indent=1) + "\n") if as_json else render(data), ""
