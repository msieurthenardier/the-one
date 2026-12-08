"""Backtest the change selector against history (M39 F1 L4, DD10).

``report(repo, ...)`` returns a markdown report, the same text on every run for the same map,
cases and history:

(a) **Failure replay.** Each recorded cross-lane failure in ``backtest_cases.json`` is replayed
    with the tests dropped from the change and only the breaking source paths kept, and every
    failing browser test file is checked against the selection.
(b) **Merge replay.** The first-parent merges on ``main`` since a date (at least 25, at most 30),
    each as ``X^1..X``, with the estimated gate time and how much of the change fell back to
    file-level lines. Existing browser tests edited by a change are also checked against what
    its source alone selects.

Replays read the test universe, helper imports, smoke tags and lane membership from the working
tree (what a gate would run today); the usage map and its commit give the recorded usage.
"""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass
from pathlib import Path

from scripts.test_map import build, causes, diff, select, store, testfiles, tree_check, tuning
from scripts.test_map.rules import glob_match

CASES = Path(__file__).with_name("backtest_cases.json")
UNIT_SECONDS = 150  # the unit tier always runs in full (DD4)
FULL_GATE_SECONDS = 53 * 60  # today's gate for every change
MIN_CHANGES, MAX_CHANGES = 25, 30
SMALL_PREFIXES = ("squawk", "release", "docs")
LARGE_PREFIXES = ("flight", "sortie", "mission", "merge pull request")
SOURCE_GLOB = "the_one/**"


@dataclass
class Ctx:
    repo: Path
    map_file: str | None
    commit: str
    shared: tuple
    universe: set[str]

    def pick(self, rng: str, **kw) -> select.Selection:
        return select.select(self.repo, rng, self.map_file, shared=self.shared, **kw)

    def before(self, rng: str) -> select.Selection:
        """The change under the Leg 4 selector (the M39 F1 L5 precision rules off)."""
        key = (str(self.repo), self.map_file, self.commit, rng)
        if key not in _BEFORE:
            with tuning.only(()):
                _BEFORE[key] = self.pick(rng)
        return _BEFORE[key]


_BEFORE: dict[tuple, select.Selection] = {}


def _map_commit(repo: Path, map_file: str | None) -> str:
    path = Path(map_file) if map_file else store.map_path(tree_check.common_dir(repo))
    return store.read_map(path)["commit"]


def _context(repo: Path, map_file: str | None) -> Ctx:
    commit = _map_commit(repo, map_file)
    shared = (testfiles.Sources(repo, None), testfiles.Lanes(repo))  # the working tree: today
    return Ctx(repo, map_file, commit, shared, set(shared[0].browser_tests()))


def _why(sel: select.Selection, path: str) -> str:
    if sel.full:
        return f"FULL: {sel.reason}"
    return "; ".join(sel.files[path][:2]) if path in sel.files else "not selected"


def replay_case(ctx: Ctx, case: dict) -> dict:
    sel = ctx.pick(
        f"{case['commit']}^1..{case['commit']}",
        source_only=True,
        only=tuple(case["breaking_paths"]),
    )
    rows = []
    for f in case["failing"]:
        target = f.get("now") or f.get("into")
        if target is None or target not in ctx.universe:
            rows.append((f["file"], "test gone", False, "no longer exists, not replayed"))
            continue
        hit = sel.full or target in sel.files
        rows.append((target, "hit" if hit else "MISS", not hit, _why(sel, target)))
    return {"case": case, "sel": sel, "rows": rows}


def _fmt_lanes(sel: select.Selection) -> str:
    items = sorted(sel.lanes.items(), key=lambda kv: (-kv[1]["files"], kv[0]))
    shown = ", ".join(f"{k} {v['files']}" for k, v in items[:4])
    return shown + (f", +{len(items) - 4}" if len(items) > 4 else "") if items else "-"


def _category(sel: select.Selection) -> str:
    reason = sel.reason
    if reason.startswith("harness or build file changed: "):
        return "harness: " + reason.split(": ", 1)[1].split(" (rule", 1)[0]
    if reason.startswith("unmapped path "):
        return "unmapped: " + reason.split(" ", 3)[2].rstrip(":")
    return reason[:70]


def _kind(subject: str) -> str:
    low = subject.lower()
    if low.startswith(SMALL_PREFIXES):
        return "small"
    return "large" if low.startswith(LARGE_PREFIXES) else "small"


def _changes(repo: Path, head: str, since: str) -> list[tuple[str, str, str]]:
    out = diff.git(repo, "log", "--first-parent", "--format=%h%x09%cs%x09%P%x09%s", head)
    parsed = [ln.split("\t", 3) for ln in out.splitlines() if ln.count("\t") >= 3]
    rows = [(sha, day, subject) for sha, day, parents, subject in parsed if parents]  # not the root
    n = sum(1 for r in rows if r[1] >= since)
    return rows[: max(MIN_CHANGES, min(n, MAX_CHANGES))]


def _name_status(repo: Path, sha: str) -> list[tuple[str, str]]:
    out = diff.git(repo, "diff", "--name-status", "-z", "--no-renames", f"{sha}^1", sha)
    parts = out.split("\0")
    return [(parts[i][:1], parts[i + 1]) for i in range(0, len(parts) - 1, 2)]


def _gate(sel: select.Selection) -> float:
    return float(FULL_GATE_SECONDS if sel.full else UNIT_SECONDS + sel.est_seconds)


def replay_change(ctx: Ctx, sha: str, subject: str) -> dict:
    rng = f"{sha}^1..{sha}"
    sel = ctx.pick(rng)
    changed = _name_status(ctx.repo, sha)
    paths = [p for _s, p in changed]
    # Existing browser tests this change edited, against what its the_one/ source alone selects
    # (skipped for a change with no the_one/ source: a test-only change selects itself).
    has_source = any(glob_match(SOURCE_GLOB, p) for p in paths)
    edited = sorted(p for s, p in changed if s == "M" and p in ctx.universe) if has_source else []
    src = ctx.pick(rng, source_only=True, only=(SOURCE_GLOB,)) if edited else None
    missed = [p for p in edited if src is not None and not src.full and p not in src.files]
    before = ctx.before(rng)
    cause, top = causes.dominant(ctx.repo, sha, sel)
    return {
        "sha": sha,
        "subject": subject,
        "kind": _kind(subject),
        "sel": sel,
        "gate": _gate(sel),
        "before": before,
        "before_gate": _gate(before),
        "cause": cause,
        "top_reasons": top,
        "edited": edited,
        "edited_missed": missed,
        "src_files": 0 if src is None or src.full else len(src.files),
    }


def _percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[max(math.ceil(q * len(ordered)) - 1, 0)]


def _minutes(seconds: float) -> str:
    return f"{seconds / 60:.1f}"


def _summary(rows: list[dict]) -> list[str]:
    def block(label: str, subset: list[dict]) -> str:
        if not subset:
            return f"| {label} | 0 | - | - | - | - |"
        gates = [r["gate"] for r in subset]
        fulls = [r for r in subset if r["sel"].full]
        under = sum(1 for g in gates if g <= 600)
        return (
            f"| {label} | {len(subset)} | {100 * under / len(subset):.0f}% ({under}) "
            f"| {_minutes(statistics.median(gates))} | {_minutes(_percentile(gates, 0.9))} "
            f"| {100 * len(fulls) / len(subset):.0f}% ({len(fulls)}) |"
        )

    out = [
        "| set | changes | gate at most 10 min | median gate (min) | p90 gate (min) | FULL |",
        "|---|---|---|---|---|---|",
        block("all", rows),
        block("squawk, release or docs", [r for r in rows if r["kind"] == "small"]),
        block("flight, sortie or mission", [r for r in rows if r["kind"] == "large"]),
    ]
    reasons: dict[str, list[str]] = {}
    for r in rows:
        if r["sel"].full:
            reasons.setdefault(_category(r["sel"]), []).append(r["sha"])
    out += ["", "FULL by reason:", ""]
    if reasons:
        out += [f"- {k}: {len(v)} ({', '.join(v)})" for k, v in sorted(reasons.items())]
    else:
        out.append("- none")
    return out


def _before_after(rows: list[dict]) -> list[str]:
    """The Leg 4 selector against the tuned one, over the same changes."""

    def stats(label: str, subset: list[dict], key: str, sel_key: str) -> str:
        gates = [r[key] for r in subset]
        under = sum(1 for g in gates if g <= 600)
        fulls = sum(1 for r in subset if r[sel_key].full)
        return (
            f"| {label} | {len(subset)} | {100 * under / len(subset):.0f}% ({under}) "
            f"| {_minutes(statistics.median(gates))} | {_minutes(_percentile(gates, 0.9))} "
            f"| {fulls} |"
        )

    out = [
        "| set | changes | at most 10 min | median (min) | p90 (min) | FULL |",
        "|---|---|---|---|---|---|",
    ]
    sets = [
        ("all", rows),
        ("squawk, release or docs", [r for r in rows if r["kind"] == "small"]),
        ("flight, sortie or mission", [r for r in rows if r["kind"] == "large"]),
    ]
    for label, subset in sets:
        if subset:
            out.append(stats(f"{label}, before", subset, "before_gate", "before"))
            out.append(stats(f"{label}, after", subset, "gate", "sel"))
    return out


def _causes(rows: list[dict]) -> list[str]:
    """Why each change still above ten minutes is above it (the class of its biggest reason)."""
    over = [r for r in rows if r["gate"] > 600]
    out = [
        f"{len(over)} of {len(rows)} changes are still above 10 min. Class of the reason that "
        "puts the most test files in each selection:",
        "",
        "| class | changes | commits |",
        "|---|---|---|",
    ]
    by_class: dict[str, list[str]] = {}
    for r in over:
        by_class.setdefault(r["cause"], []).append(r["sha"])
    for cls, shas in sorted(by_class.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        out.append(f"| {cls} | {len(shas)} | {', '.join(shas)} |")
    out += ["", "Top reasons per change:", ""]
    for r in over:
        top = "; ".join(t[:110] for t in r["top_reasons"][:2])
        out.append(f"- {r['sha']} ({r['cause']}, {_minutes(r['gate'])} min): {top}")
    return out


def _table_a(results: list[dict]) -> list[str]:
    out = [
        "| case | breaking paths | files selected | lanes | est. browser (s) |",
        "|---|---|---|---|---|",
    ]
    for r in results:
        s = r["sel"]
        out.append(
            f"| {r['case']['id']} | {len(r['case']['breaking_paths'])} "
            f"| {'FULL' if s.full else len(s.files)} | {'-' if s.full else _fmt_lanes(s)} "
            f"| {'-' if s.full else f'{s.est_seconds:.0f}'} |"
        )
    out += [
        "",
        "| case | kind | commit | failing file | verdict | selected because |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        c = r["case"]
        for name, verdict, _miss, why in r["rows"]:
            short = name.removeprefix("tests/browser/")
            out.append(
                f"| {c['id']} | {c['kind']} | {c['commit']} | `{short}` | {verdict} | {why[:150]} |"
            )
    return out


def _table_b(rows: list[dict]) -> list[str]:
    out = [
        "| commit | subject | FULL | files | lanes | smoke | browser (s) | gate before (min) "
        "| gate (min) | fallback | pins edited / missed |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        s = r["sel"]
        fb = f"{100 * s.fallback_lines / s.measured_lines:.0f}%" if s.measured_lines else "-"
        full = f"FULL ({_category(s)})" if s.full else "no"
        browser = "-" if s.full else f"{s.est_seconds:.0f}"
        out.append(
            f"| {r['sha']} | {r['subject'][:60].replace('|', '/')} | {full} "
            f"| {'-' if s.full else len(s.files)} | {'-' if s.full else _fmt_lanes(s)} "
            f"| {'-' if s.full else len(s.smoke)} | {browser} | {_minutes(r['before_gate'])} "
            f"| {_minutes(r['gate'])} | {fb} | {len(r['edited'])} / {len(r['edited_missed'])} |"
        )
    return out


def report(
    repo: Path,
    cases_file: str | None = None,
    map_file: str | None = None,
    head: str | None = None,
    since: str = "2026-11-25",
    rules: tuple[str, ...] | None = None,
    durations_from: Path | None = None,
) -> str:
    """``rules``: run with only these precision rules on (a measurement aid; default: all).

    ``durations_from``: a plain run's junit dir; the map's per-file durations are replaced by its
    times in memory (the map file is never rewritten) and the estimates are not deflated.
    """
    seconds = build.junit_seconds(durations_from, repo) if durations_from else None
    _BEFORE.clear()  # cached selections depend on the durations in force
    with tuning.only(tuning.ALL_RULES if rules is None else rules):
        with select.durations_override(seconds):
            return _report(repo, cases_file, map_file, head, since)


def _report(repo: Path, cases_file, map_file, head, since) -> str:
    ctx = _context(repo, map_file)
    cases = json.loads(Path(cases_file or CASES).read_text(encoding="utf-8"))["cases"]
    replayable = [c for c in cases if c["kind"] in ("recorded", "derived")]
    results = [replay_case(ctx, c) for c in replayable]
    misses = [(r["case"]["id"], n) for r in results for n, v, m, _ in r["rows"] if m]
    changes = [replay_change(ctx, c[0], c[2]) for c in _changes(repo, head or ctx.commit, since)]
    pins = sum(len(r["edited"]) for r in changes)
    pin_miss = [(r["sha"], p) for r in changes for p in r["edited_missed"]]

    out = [f"# Selector backtest (map commit {ctx.commit[:8]})", ""]
    out.append("## Divert check")
    out.append("")
    if misses:
        out.append(
            f"{len(misses)} failing file(s) were NOT selected: "
            + ", ".join(f"{c} `{n}`" for c, n in misses)
            + ". See replay (a); the divert criterion applies unless a rule fixes each."
        )
    else:
        out.append(
            "Replay (a): every failing browser test file of every replayable case is selected."
        )
    out += ["", "## Replay (a): recorded failures", ""]
    out += _table_a(results)
    out += ["", "Cases not replayed:", ""]
    out += [
        f"- {c['id']} ({c['kind']}): {c['reason']} Source: {c['source']}."
        for c in cases
        if c["kind"] not in ("recorded", "derived")
    ]
    out += ["", f"## Replay (b): the last {len(changes)} first-parent changes", ""]
    out += _table_b(changes)
    out += ["", "## Summary (replay b)", ""] + _summary(changes)
    out += ["", "Before (the Leg 4 selector) and after (every precision rule):", ""]
    out += _before_after(changes)
    out += ["", "## What keeps a change above 10 min", ""] + _causes(changes)
    out += [""]
    out += ["", f"Today's gate for every change: {_minutes(FULL_GATE_SECONDS)} min.", ""]
    measured = sum(r["sel"].measured_lines for r in changes)
    fell = sum(r["sel"].fallback_lines for r in changes)
    out.append(
        f"File-level fallback (replay b): {fell} of {measured} changed measured lines "
        f"({100 * fell / measured if measured else 0:.0f}%) could not be placed in a function "
        "(a line changed again between the change and the map, or the file has no usable "
        "function map). The shares per change are in the table; older changes fall back more."
    )
    out.append("")
    out.append(
        f"Pins cross-check: {pins} existing browser tests were edited by these changes; "
        f"{len(pin_miss)} were not selected by the change's `the_one/` source alone"
        + (
            ": " + ", ".join(f"{s} `{p.removeprefix('tests/browser/')}`" for s, p in pin_miss)
            if pin_miss
            else "."
        )
    )
    return "\n".join(out) + "\n"
