"""The replay's report and its command (M40 F3 DD14): tables from ``replay.run_replay``'s data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.test_history import cap, replay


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
    if not row["caught"]:
        return f"MISS; step 2: {rank}"
    return f"caught at position {row['position']} via {row['step']}; step 2: {rank}"


def _pin(pin: dict[str, Any]) -> str:
    if pin.get("error"):
        return f"per-test store: UNREADABLE ({pin['error']})"
    return (
        f"per-test store: commit {(pin['commit'] or '-')[:9]}, sha256 {pin['sha256']}, "
        f"{pin['passed']} passed records"
    )


def render(data: dict[str, Any]) -> str:
    bar = data["bar"]
    total = len(data["cases"])
    result = data["result"]
    lines = [replay.NOT_BLIND]
    if data["ranking_unavailable"]:
        lines.append(
            "WARNING: the doodlebug ranking was unavailable: every case ran the NO-QUERY order, "
            "so this result is measured without the query"
        )
    b = data["breadth"]
    lines += ["frozen rules (DD14):", *(f"  - {rule}" for rule in data["rules"])]
    lines += [
        _pin(data["store"]),
        "params: " + ", ".join(f"{k} {v}" for k, v in data["params"].items()),
        "",
        "replay: the real catches through the gate's cap stage (Mission 40 Flight 3 DD14)",
        f"classifier version {data['classifier_version']}; breadth: {b['fixing_commits']} "
        f"fixing commit(s), {b['fix_events']} fix event(s), areas {', '.join(b['areas']) or '-'}",
        f"cases {len(data['cases'])} in {data['groups']} shared-input group(s); freshness base "
        f"{(data['base'] or '-')[:9]}",
        "",
        "RESULT",
    ]
    main = result[replay.MAIN.name]
    no_floor = result[replay.NO_FLOOR.name]
    n, nf = caught(main), caught(no_floor)
    floor_n = by_step(main)[cap.STEP_FLOOR]
    note = ""
    if n >= bar and nf < bar:
        note = "  (PASS NOT EARNED: it holds only with the floor's catches)"
    lines.append(
        f"  {verdict(n, bar, total)}; floor-credited {floor_n}; "
        f"without the floor {nf} of {total} ({'PASS' if nf >= bar else 'FAIL'}){note}"
    )
    lines += [
        "",
        "PER CASE (position is the target's place among the picks; step 2 rank is its place in "
        "step 2's order)",
    ]
    for i, case in enumerate(data["cases"], 1):
        lines.append(
            f"  #{i} group {case['group']} {case['target']}  "
            f"[{case['commit']}..{case['fixing_commit']} cutoff {case['cutoff']}]"
        )
        row = main[i - 1]
        extra = ""
        if "step2" in row:
            extra = (
                f"; step 2 size {row['step2']} ({row['step2_functions']} function-level, "
                f"{row['step2_files']} file-level); fallback lines {row['fallback_lines']}"
                f" in {len(row['fallback_paths'])} path(s)"
                f"{'; FLOOR TARGET' if row['floor_target'] else ''}"
            )
        lines.append(f"      {_cell(row)}{extra}")
    lines += ["", "PER-STEP COUNTS (items picked per step, one line per distinct replay)"]
    seen: set[int] = set()
    for case, row in zip(data["cases"], main, strict=True):
        if "counts" not in row or case["group"] in seen:
            continue
        seen.add(case["group"])
        counts = ", ".join(f"{s} {row['counts'].get(s, 0)}" for s in cap.STEPS)
        lines.append(f"  group {case['group']}: {row['picked']} items ({counts})")
    lines += ["", "CONTRIBUTIONS (the step that picked the target)"]
    lines.append("  " + " ".join(f"{s:>8}" for s in (*cap.STEPS, "none")))
    steps = by_step(main)
    lines.append(
        "  " + " ".join(f"{steps[s]:>8}" for s in cap.STEPS) + f" {total - caught(main):>8}"
    )
    for i, _case in enumerate(data["cases"], 1):
        lines.append(f"  #{i} {main[i - 1]['step'] or 'none'}")
    lines += ["", "SENSITIVITY (not the bar)"]
    for variant, label in (
        (replay.NO_FLOOR, "without the floor"),
        (replay.NON_SOURCE, "non-source-only (tests/ paths kept)"),
        (
            replay.LEAK,
            "added files leaking (labelled: the store recorded these files after the failure)",
        ),
    ):
        rows = result[variant.name]
        lines.append(f"  {label}: caught {caught(rows)} of {total}; {_changed(rows, main)}")
    lines += [
        "",
        "BACKTEST (written in hindsight; no bar; hit = a picked item from a failing file)",
    ]
    hits = tried = 0
    for row in data["backtest"]:
        for f in row["files"]:
            lines.append(f"  {row['id']} ({row['commit']}) {f['file']}: {f['state']}")
            if f["state"] in ("hit", "MISS"):
                tried += 1
                hits += f["state"] == "hit"
    lines.append(f"  totals (test gone counted in none): {hits} of {tried}")
    lines += ["", "WARNINGS (distinct, over the main replays)"]
    for text, count in data["warnings"].items():
        tag = " [expected on every replay]" if replay.EXPECTED_WARNING in text else ""
        lines.append(f"  x{count} {text}{tag}")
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
