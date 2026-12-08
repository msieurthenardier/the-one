"""The redundancy shortlister (M39 F2 L1, DD2): which tests' usage other tests cover.

Reads the per-test store (``per_test.py``) and the durable baseline and shortlists candidates
for Leg 2's assertion review. **It never decides**: a test whose server lines and JS functions
another test also runs may still assert something nobody else does. Usage here is what the app
served (server Python lines) and what the page ran (JS functions), after the 90% floor; the
pytest process's own lines are test scaffolding and are not compared.

Representation: a unit's usage is one Python big int, ``py | (js << py_size)``; "A is covered by B"
is ``a & b == a``. A **unit** is a base id: a parametrized test with all its parameters (the
union of their usage); siblings are never covers.

Classes (on post-floor sets, ``X`` = the unit's distinctive usage):

* ``startup-only``: ``X`` is empty (``browserless`` label: it ran no JS at all). Never a cover.
* ``contained``: ``X`` is non-empty and **one** other unit's usage holds all of it (both kinds).
* ``union``: ``X`` is non-empty and a greedy set of two or three others holds all of it.
* ``near``: not the above, but at most three others hold all but 2% (and at most 20 ids) of it.
* ``keep``: everything else, with the reason (``excluded``, ``smoke``, ``no cover``, ...).

A ``browserless hint`` flags a ``keep`` unit with server usage but no JS beyond the floor; it is
a hint only (a test that drives the API without a page is not thereby a duplicate).

Exclusions: failed, skipped, xfailed, xpassed, ``incomplete`` and popup units are neither
candidates nor covers; engine variants: a cover must run every engine the candidate runs;
``shared-server`` units (module-scoped server, its usage cumulative) are compared by JS only and
are never covers for server usage; smoke-marked units are ``keep`` by rule.
"""

from __future__ import annotations

import json
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.test_map import baseline, per_test, testfiles

MAX_COVERS = 3
NEAR_FRACTION = 0.02
NEAR_MAX_IDS = 20
DIVERT_SHARE = 0.05
SPLIT_CANDIDATES = 60
SPLIT_FILES = 25
CANDIDATE_CLASSES = ("startup-only", "contained", "union")
ALL_CLASSES = ("startup-only", "contained", "union", "near", "keep")


def mask_of(flat: list[int], nbytes: int) -> int:
    """A big-int bitmask from flat ``[first, last, ...]`` id ranges."""
    buf = bytearray(nbytes)
    for k in range(0, len(flat), 2):
        first, stop = flat[k], flat[k + 1] + 1
        lo, hi = first >> 3, (stop - 1) >> 3
        if lo == hi:
            buf[lo] |= ((1 << (stop - first)) - 1) << (first & 7)
        else:
            buf[lo] |= (0xFF << (first & 7)) & 0xFF
            if hi - lo > 1:
                buf[lo + 1 : hi] = b"\xff" * (hi - lo - 1)
            buf[hi] |= (1 << (((stop - 1) & 7) + 1)) - 1
    return int.from_bytes(buf, "little")


def bits_of(mask: int):
    """The set bit positions of *mask*, ascending."""
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


@dataclass
class Unit:
    base: str
    file: str
    lane: str
    ids: list[str] = field(default_factory=list)
    seconds: float = 0.0
    py: int = 0  # server lines, post-floor
    js: int = 0  # JS functions, post-floor, already shifted past the Python bits
    raw_js: int = 0  # JS functions before the floor (0: the page ran no JS at all)
    shared: bool = False
    eng: frozenset = frozenset()
    smoke: bool = False
    flags: set = field(default_factory=set)
    outcomes: set = field(default_factory=set)
    klass: str = "keep"
    reason: str = ""
    covers: list = field(default_factory=list)
    uncovered: int = 0
    hint: bool = False
    distinct: int = 0

    @property
    def usage(self) -> int:
        return self.py | self.js

    @property
    def x(self) -> int:
        """The distinctive set (JS only for a ``shared-server`` unit: server usage unknown)."""
        return self.js if self.shared else self.py | self.js

    @property
    def excluded(self) -> str:
        bad = sorted(self.outcomes - {"passed"})
        if bad:
            return "not passed: " + ", ".join(bad)
        if "incomplete" in self.flags:
            return "incomplete recording"
        if "popup" in self.flags:
            return "popup page (JS not fully recorded)"
        return ""


def load_units(
    header: dict[str, Any],
    records: Any,
    seconds: dict[str, float],
    smoke: set[str],
) -> list[Unit]:
    """Group the store's tests into units (one per base id) with their bitmasks."""
    py_size = int(header["py_size"])
    nbytes = (py_size + len(header["js_ids"]) + 8) // 8 + 1
    units: dict[str, Unit] = {}
    for rec in records:
        unit = units.get(rec["base"])
        if unit is None:
            unit = units[rec["base"]] = Unit(rec["base"], rec["file"], rec["lane"])
        unit.ids.append(rec["id"])
        unit.seconds += seconds.get(rec["id"], 0.0)
        unit.py |= mask_of(rec["py"], nbytes)
        unit.js |= mask_of(rec["js"], nbytes) << py_size
        unit.raw_js += int(rec.get("jsn", 0))
        unit.shared = unit.shared or bool(rec.get("shared"))
        unit.eng |= frozenset(rec.get("eng", ()))
        unit.flags |= set(rec.get("marks", ()))
        unit.outcomes.add(rec.get("out", "passed"))
    for unit in units.values():
        unit.smoke = unit.base in smoke
    return sorted(units.values(), key=lambda u: u.base)


def _engines_ok(cover: Unit, cand: Unit) -> bool:
    return cand.eng <= cover.eng


def classify(units: list[Unit]) -> None:
    """Set ``klass``, ``reason``, ``covers``, ``uncovered`` and ``hint`` on every unit."""
    pool_full = [u for u in units if not u.excluded and not u.shared and u.usage]
    pool_js = [u for u in units if not u.excluded and u.js]
    for u in units:
        u.distinct = u.x.bit_count()
        if u.excluded:
            u.reason = u.excluded
            continue
        if u.shared and not u.js:
            u.reason = "shared-server unit with no distinctive JS (server usage unknown)"
            continue
        if u.smoke:
            u.hint = bool(u.x) and not u.shared and not u.js and bool(u.py)
            u.reason = "smoke-marked (keep by rule)"
            continue
        if not u.x:
            u.klass = "startup-only"
            u.reason = "browserless" if not u.raw_js else "no usage beyond the floor"
            continue
        u.hint = not u.shared and not u.js and bool(u.py)
        u.klass, u.covers, u.uncovered = find_cover(u, pool_js if u.shared else pool_full)
        if u.klass == "keep":
            u.reason = "no cover"


def find_cover(u: Unit, pool: list[Unit]) -> tuple[str, list[Unit], int]:
    """``(class, covers, uncovered ids)``: ``contained``, ``union``, ``near`` or ``keep``."""
    x = u.x
    total = x.bit_count()
    pick = (lambda c: c.js) if u.shared else (lambda c: c.usage)
    partial: list[tuple[Unit, int]] = []
    singles: list[Unit] = []
    for c in pool:
        if c.base == u.base or not _engines_ok(c, u):
            continue
        cm = pick(c)
        inter = x & cm
        if not inter:
            continue
        if inter == x:
            singles.append(c)
        else:
            partial.append((c, cm))
    if singles:
        best = sorted(singles, key=lambda c: (pick(c).bit_count(), c.base))[:MAX_COVERS]
        return "contained", best, 0
    picks: list[Unit] = []
    remaining = x
    for _ in range(MAX_COVERS):
        choice: tuple[tuple[int, int, str], Unit, int] | None = None
        for c, cm in partial:
            gain = (remaining & cm).bit_count()
            if not gain:
                continue
            score = (-gain, cm.bit_count(), c.base)
            if choice is None or score < choice[0]:
                choice = (score, c, cm)
        if choice is None:
            break
        _score, c, cm = choice
        picks.append(c)
        remaining &= ~cm
        partial = [(p, m) for p, m in partial if p is not c]
        if not remaining:
            break
    left = remaining.bit_count()
    if picks and not remaining:
        return "union", picks, 0
    if picks and left <= NEAR_MAX_IDS and left <= NEAR_FRACTION * total:
        return "near", picks, left
    return "keep", [], left


# ── the report ─────────────────────────────────────────────────────────────


def _decode(header: dict[str, Any], mask: int) -> dict[str, Any]:
    py_size = int(header["py_size"])
    bases = header["py_base"]
    files = header["py_files"]
    js_ids = header["js_ids"]
    py_files: dict[str, int] = defaultdict(int)
    scripts: dict[str, int] = defaultdict(int)
    lines = functions = 0
    for bit in bits_of(mask):
        if bit < py_size:
            py_files[files[bisect_right(bases, bit) - 1]] += 1
            lines += 1
        else:
            scripts[js_ids[bit - py_size][0]] += 1
            functions += 1
    return {
        "py_lines": lines,
        "py_files": len(py_files),
        "js_functions": functions,
        "js_scripts": len(scripts),
        "top_py": sorted(py_files, key=lambda f: (-py_files[f], f))[:3],
        "top_js": sorted(scripts, key=lambda f: (-scripts[f], f))[:3],
    }


def _unit_json(header: dict[str, Any], u: Unit) -> dict[str, Any]:
    out = {
        "base": u.base,
        "file": u.file,
        "lane": u.lane,
        "tests": len(u.ids),
        "seconds": round(u.seconds, 2),
        "class": u.klass,
        "reason": u.reason,
        "shared_server": u.shared,
        "engines": sorted(u.eng),
        "smoke": u.smoke,
        "browserless_hint": u.hint,
        "covers": [{"base": c.base, "lane": c.lane, "file": c.file} for c in u.covers],
        "uncovered": u.uncovered,
        "distinct_bits": u.distinct,
    }
    if u.klass in ("contained", "union", "near") or (u.klass == "keep" and u.hint):
        out["distinct"] = _decode(header, u.x)
    if u.shared:
        out["note"] = "server usage unknown (module-scoped server): compared by JS only"
    if "webkit" in u.eng:
        out["note"] = "runs WebKit: JS is not recorded for that engine"
    return out


def summarize(units: list[Unit]) -> dict[str, Any]:
    by_lane: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(lambda: [0, 0.0]))
    total: dict[str, list] = defaultdict(lambda: [0, 0.0])
    hints = [0, 0.0]
    excluded = [0, 0.0]
    for u in units:
        for table in (by_lane[u.lane], total):
            table[u.klass][0] += 1
            table[u.klass][1] += u.seconds
        if u.klass == "keep" and u.hint:
            hints[0] += 1
            hints[1] += u.seconds
        if u.excluded:
            excluded[0] += 1
            excluded[1] += u.seconds
    scope_seconds = sum(u.seconds for u in units)

    def share(classes: tuple[str, ...]) -> dict[str, Any]:
        picked = [u for u in units if u.klass in classes]
        sec = sum(u.seconds for u in picked)
        return {
            "units": len(picked),
            "files": len({u.file for u in picked}),
            "seconds": round(sec, 1),
            "share": round(sec / scope_seconds, 4) if scope_seconds else 0.0,
        }

    candidates = share(CANDIDATE_CLASSES)
    with_near = share((*CANDIDATE_CLASSES, "near"))
    return {
        "units": len(units),
        "tests": sum(len(u.ids) for u in units),
        "scope_seconds": round(scope_seconds, 1),
        "total": {k: [v[0], round(v[1], 1)] for k, v in sorted(total.items())},
        "by_lane": {
            lane: {k: [v[0], round(v[1], 1)] for k, v in sorted(t.items())}
            for lane, t in sorted(by_lane.items())
        },
        "candidates": candidates,
        "candidates_with_near": with_near,
        "browserless_hints": {"units": hints[0], "seconds": round(hints[1], 1)},
        "excluded": {"units": excluded[0], "seconds": round(excluded[1], 1)},
        "divert": candidates["share"] < DIVERT_SHARE and with_near["share"] < DIVERT_SHARE,
        "split": {
            "candidates": candidates["units"],
            "files": candidates["files"],
            "with_near": with_near["units"],
            "with_near_files": with_near["files"],
            "trigger_candidates": SPLIT_CANDIDATES,
            "trigger_files": SPLIT_FILES,
            "triggered": candidates["units"] > SPLIT_CANDIDATES
            or candidates["files"] > SPLIT_FILES,
            "triggered_with_near": with_near["units"] > SPLIT_CANDIDATES
            or with_near["files"] > SPLIT_FILES,
        },
    }


def smoke_set(repo: Path, files: list[str]) -> set[str]:
    out: set[str] = set()
    for path in files:
        out.update(testfiles.smoke_ids(path, (repo / path).read_text(encoding="utf-8")))
    return out


def run(repo: Path, store_path: Path, baseline_path: Path) -> dict[str, Any]:
    header = per_test.read_header(store_path)
    seconds = baseline.seconds_by_id(baseline.read_baseline(baseline_path))
    units = load_units(header, per_test.iter_tests(store_path), seconds, set())
    units = _with_smoke(repo, units)
    classify(units)
    summary = summarize(units)
    return {
        "store": {"commit": header["commit"], "recorded_at": header["recorded_at"]},
        "excluded_files": header.get("excluded", {}),
        "in_scope_files": len(header.get("in_scope", [])),
        "summary": summary,
        "units": [_unit_json(header, u) for u in units],
    }


def _with_smoke(repo: Path, units: list[Unit]) -> list[Unit]:
    smoke = smoke_set(repo, sorted({u.file for u in units}))
    for u in units:
        u.smoke = u.base in smoke
    return units


def render_json(result: dict[str, Any]) -> str:
    return json.dumps(result, indent=1, sort_keys=False) + "\n"


def _row(u: dict[str, Any]) -> str:
    d = u.get("distinct", {})
    covers = "; ".join(f"`{c['base'].removeprefix('tests/browser/')}`" for c in u["covers"])
    shared = f"{d.get('py_lines', 0)} lines/{d.get('py_files', 0)} files, " if d else ""
    funcs = f"{d.get('js_functions', 0)} fns/{d.get('js_scripts', 0)} scripts" if d else ""
    note = f" ({u['note']})" if u.get("note") else ""
    return (
        f"| {u['class']}{' +hint' if u['browserless_hint'] else ''} "
        f"| `{u['base'].removeprefix('tests/browser/')}` | {u['lane']} | {u['seconds']} "
        f"| {covers or u['reason']} | {shared}{funcs}{note} |"
    )


def render_markdown(result: dict[str, Any]) -> str:
    s = result["summary"]
    out = ["# Redundancy shortlist (M39 F2 L1)", ""]
    c, cn = s["candidates"], s["candidates_with_near"]
    verdict = (
        "**DIVERT CRITERION MET: every class other than keep holds under 5% of in-scope test "
        "time.**"
        if s["divert"]
        else "Divert criterion not met: the candidates hold at least 5% of in-scope test time."
    )
    out += [verdict, ""]
    out += [
        f"- Store: commit {result['store']['commit'][:8]}, "
        f"recorded {result['store']['recorded_at']}",
        f"- {s['units']} units ({s['tests']} tests) in {result['in_scope_files']} in-scope files; "
        f"baseline seconds {s['scope_seconds']}",
        f"- Candidates (startup-only, contained, union): {c['units']} units in {c['files']} files, "
        f"{c['seconds']} s = {100 * c['share']:.1f}% of in-scope time",
        f"- With near: {cn['units']} units in {cn['files']} files, {cn['seconds']} s = "
        f"{100 * cn['share']:.1f}%",
        f"- Browserless hints (keep, server usage only): {s['browserless_hints']['units']} units, "
        f"{s['browserless_hints']['seconds']} s. A hint only: a test with no page is not thereby "
        "a duplicate.",
        f"- Excluded units (failed, skipped, incomplete, popup): {s['excluded']['units']}, "
        f"{s['excluded']['seconds']} s",
        "",
        "## Leg 2 split inputs",
        "",
        f"- Candidates: {s['split']['candidates']} units in {s['split']['files']} files "
        f"(trigger: over {SPLIT_CANDIDATES} units or over {SPLIT_FILES} files): "
        f"{'TRIGGERED' if s['split']['triggered'] else 'not triggered'}",
        f"- With near: {s['split']['with_near']} units in {s['split']['with_near_files']} files: "
        f"{'TRIGGERED' if s['split']['triggered_with_near'] else 'not triggered'}",
        "",
        "## By class",
        "",
        "| class | units | baseline s |",
        "|---|---|---|",
    ]
    out += [f"| {k} | {v[0]} | {v[1]} |" for k, v in s["total"].items()]
    out += [
        "",
        "## By lane",
        "",
        "| lane | " + " | ".join(ALL_CLASSES) + " |",
        "|---|" + "---|" * 5,
    ]
    for lane, table in s["by_lane"].items():
        cells = [f"{table[k][0]} / {table[k][1]} s" if k in table else "-" for k in ALL_CLASSES]
        out.append(f"| {lane} | " + " | ".join(cells) + " |")
    out += ["", "## Candidates", ""]
    out += [
        "| class | unit | lane | baseline s | covered by | distinctive usage |",
        "|---|---|---|---|---|---|",
    ]
    for cls in ("startup-only", "contained", "union", "near"):
        rows = [u for u in result["units"] if u["class"] == cls]
        rows.sort(key=lambda u: (-u["seconds"], u["base"]))
        out += [_row(u) for u in rows]
    hints = [u for u in result["units"] if u["class"] == "keep" and u["browserless_hint"]]
    out += ["", "## Browserless hints (keep)", ""]
    out += [
        "| class | unit | lane | baseline s | why kept | distinctive usage |",
        "|---|---|---|---|---|---|",
    ]
    out += [_row(u) for u in sorted(hints, key=lambda u: (-u["seconds"], u["base"]))]
    out += ["", "## Files out of scope", ""]
    out += [f"- `{p}`: {r}" for p, r in sorted(result["excluded_files"].items())]
    return "\n".join(out) + "\n"
