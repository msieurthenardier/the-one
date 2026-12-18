"""The step-2 survey (M40 F4 DD6): ``python -m scripts.test_history survey``.

It builds the cap stage's ``Inputs`` once for each of the survey ranges (the first-parent merges
on main from ``--top`` back to ``BOTTOM``), then re-ranks them in memory under the old rule and
under every candidate ``cap_rule.Params``, and applies DD6's rules to the four parameters. The
operator approves the values from the report; nothing here reaches a gate.

Every setting is explicit: the history directory is a scratch copy (``--history-dir``, never the
real one), the per-test store is pinned by its hash (``--expect-store``), the engine is forced
(``--engines``, Chromium) and each range's cutoff is its merge's committer date. The survey
never reads the frozen failure cases: a guard test pins that this module and ``survey_render``
import and name none of them. This module computes; ``survey_render`` prints.
"""

from __future__ import annotations

import argparse
import datetime as dt
import statistics
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.test_history import (
    cap,
    cap_render,
    cap_rule,
    classify,
    common,
    describe,
    store,
    survey_displace,
)
from scripts.test_map import per_test_resolve, select, testfiles
from scripts.test_map import store as map_store

BOTTOM = "a2546415"  # the oldest survey range's merge; never older
EXCLUDED = ("e6e57c49", "af60ecfa")  # merges that are backtest commits
NEVER = "f1607fc4"  # holds a replay fixing commit: never in the range set
DEFAULT_TOP = "835178a6"
EDITED_CANDIDATES = (10, 15, 20)
RESERVES = (25, 30)
LINES = (50, 100, 200, 500)
PER_FILE = (1, 2)
EDITED_SHARE = (4, 5)  # the smallest EDITED_MAX admitting 4/5 of the ranges with edits
DIVERT_SECONDS = 15.0
SAMPLE_PER_FILE, SAMPLE_RESERVE = 1, 30


@dataclass(frozen=True)
class Range:
    commit: str
    subject: str
    spec: str
    cutoff: str | None


@dataclass
class Cell:
    """What one ranking picked, in the numbers the report shows."""

    counts: dict[str, int] = field(default_factory=dict)
    change: int = 0
    query: int = 0
    edited: int = 0
    median_narrowest: float | None = None  # of the picked step-2 items
    files: int = 0  # distinct files among the step-2 picks
    top_share: float | None = None  # the largest file's share of the step-2 picks
    areas_run: int | None = None  # None: the old rule has no conditional floor
    areas_total: int = 0


@dataclass
class RangeResult:
    rng: Range
    full: bool = False
    seconds: float = 0.0
    query_ok: bool = True
    run_floors: bool = False
    floor_items: int = 0
    f_candidates: int = 0
    file_candidates: int = 0
    overflow: bool = False  # the old rule with no query: step 2 has more candidates than picks
    narrow: dict[int, int] = field(default_factory=dict)  # line -> narrow-tier size
    edited_functions: int = 0
    edited_items: int = 0
    old_no_query: Cell = field(default_factory=Cell)  # the old rule (legacy rule, no query)
    grid: dict[tuple[int, int, int, int], Cell] = field(default_factory=dict)  # E, R, L, C
    units: list[tuple[str, str, int]] = field(default_factory=list)  # top 5 by breadth
    hits_error: str | None = None
    all_areas: str = ""
    # the cap stage's picker object (name, version, mode, ranked, without_vectors, reason)
    picker: dict[str, Any] = field(default_factory=dict)
    # None: the picker gave no ranking for this range (it is in neither displacement sum)
    displacement: survey_displace.Displacement | None = None
    inp: cap.Inputs | None = field(default=None, repr=False)

    @property
    def candidates(self) -> int:
        return self.f_candidates + self.file_candidates

    def admitted_by(self) -> int | None:
        """The smallest candidate ``EDITED_MAX`` that admits every edited function."""
        return next((e for e in EDITED_CANDIDATES if self.edited_items <= e), None)


@dataclass
class Summary:
    passed_records: int = 0
    full_floor: int = 0
    edited_max: int = EDITED_CANDIDATES[-1]
    edited_table: dict[int, int] = field(default_factory=dict)  # E -> ranges admitted
    edited_ranges: int = 0
    budgets: dict[int, int] = field(default_factory=dict)  # R -> step-2 budget
    broad_lines: dict[int, int] = field(default_factory=dict)  # R -> the rule's line
    # R -> {line: median narrow-tier size over the overflowing ranges} (same for every R)
    narrow_medians: dict[int, dict[int, float | None]] = field(default_factory=dict)
    overflow_ranges: int = 0
    gives_up: dict[int, float | None] = field(default_factory=dict)  # R -> median change picks
    old_change: float | None = None  # median change picks, the old rule with the query
    spread: dict[int, tuple[float | None, float | None]] = field(default_factory=dict)
    query_unavailable: int = 0
    # sortie 31 DD3: the picker's mode and "without vectors" per ranked range, the ranges it did
    # not rank (commit, reason: in neither displacement sum) and the two displacement figures
    ranked_ranges: int = 0
    modes: dict[str, int] = field(default_factory=dict)
    without_vectors: list[int] = field(default_factory=list)
    unranked: list[tuple[str, str]] = field(default_factory=list)
    cap_bound_ranges: int = 0
    order_displaced: int = 0
    order_picked: int = 0
    literal_displaced: int = 0
    literal_picked: int = 0
    broad_displaced: int = 0
    broad_picked: int = 0


@dataclass
class Sample:
    label: str
    commit: str = ""
    subject: str = ""
    params: tuple[int, int, int, int] | None = None  # E, R, L, C
    picks: list[tuple[str, str, str]] = field(default_factory=list)  # step, reason, item
    left_out: str | None = None
    area_reasons: list[str] = field(default_factory=list)


def median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


# -- ranges ----------------------------------------------------------------------------------


def survey_ranges(repo: Path, top: str = DEFAULT_TOP) -> list[Range]:
    """The first-parent merges ``top`` back to ``BOTTOM`` (included), minus ``EXCLUDED``, each
    as the range ``<merge>^1..<merge>``. Asserts the bottom and that ``NEVER`` is absent."""
    out = common.git(repo, "log", "--first-parent", "--format=%H%x09%cI%x09%s", f"{BOTTOM}^..{top}")
    if not out:
        raise SystemExit(f"survey: no commits in {BOTTOM}^..{top}")
    rows = [line.split("\t", 2) for line in out.splitlines()]
    if not rows[-1][0].startswith(BOTTOM):
        raise SystemExit(f"survey: the bottom range is {rows[-1][0][:8]}, not {BOTTOM}")
    ranges: list[Range] = []
    for sha, stamp, subject in rows:
        if sha.startswith(EXCLUDED):
            continue
        if sha.startswith(NEVER):
            raise SystemExit(f"survey: {NEVER} is in the range set")
        when = common.epoch(stamp)
        cutoff = (
            dt.datetime.fromtimestamp(when, dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            if when is not None
            else None
        )
        ranges.append(Range(sha[:8], subject, f"{sha}^1..{sha}", cutoff))
    return ranges


# -- one ranking's numbers -------------------------------------------------------------------


def narrowest_of(inp: cap.Inputs, item: str) -> int | None:
    widths = inp.breadths.get(item)
    return min(widths) if widths else None


def cell_of(
    inp: cap.Inputs,
    picks: list[cap.Pick],
    counts: dict[str, int],
    ranked: cap_rule.Ranked | None = None,
) -> Cell:
    change = [p.item for p in picks if p.step == cap.STEP_CHANGE]
    narrow = [n for n in (narrowest_of(inp, i) for i in change) if n is not None]
    files = Counter(classify.file_of(i) for i in change)
    return Cell(
        counts=dict(counts),
        change=len(change),
        query=counts.get(cap.STEP_QUERY, 0),
        edited=counts.get(cap_rule.STEP_EDITED, 0),
        median_narrowest=median(narrow),
        files=len(files),
        top_share=(max(files.values()) / len(change)) if change else None,
        areas_run=ranked.areas_run if ranked else None,
        areas_total=ranked.areas_total if ranked else 0,
    )


def old_cell(inp: cap.Inputs) -> Cell:
    picks, counts = cap.rank(inp, [])
    return cell_of(inp, picks, counts)


def rule_cell(inp: cap.Inputs, params: cap_rule.Params) -> Cell:
    ranked = cap_rule.rank(inp, params, [])
    return cell_of(inp, ranked.picks, ranked.counts, ranked)


def edited_cost(inp: cap.Inputs) -> tuple[int, int]:
    """``(functions, items)`` of the functions a changed test file edits, under the gate
    engines (none on a FULL change)."""
    if inp.by_score:
        return 0, 0
    functions = dict.fromkeys(f for f in inp.edited if f in inp.functions)
    items = sum(len(testfiles.floor_items(inp.functions[f], None)) for f in functions)
    return len(functions), items


def analyse_light(
    rng: Range,
    inp: cap.Inputs,
    seconds: float = 0.0,
    query_ok: bool = True,
    picker: dict[str, Any] | None = None,
) -> RangeResult:
    """What the blind checks read: the old rule's cells, the overflow flag and the edited cost,
    without the candidate-parameter grid. The old rule is the legacy rule with no query."""
    result = RangeResult(
        rng,
        full=inp.by_score,
        seconds=seconds,
        query_ok=query_ok,
        picker=dict(picker or {}),
        inp=inp,
    )
    order = cap.step2_items(inp)
    result.old_no_query = old_cell(inp)
    result.overflow = len(order) > result.old_no_query.change
    result.edited_functions, result.edited_items = edited_cost(inp)
    return result


def analyse(
    rng: Range,
    inp: cap.Inputs,
    seconds: float = 0.0,
    query_ok: bool = True,
    picker: dict[str, Any] | None = None,
) -> RangeResult:
    """Rank *inp* (built with the query's doodlebug ranking) under the old rule (no query) and
    under every candidate parameter set, and measure what the rank displaces (sortie 31 DD3)."""
    result = RangeResult(
        rng,
        full=inp.by_score,
        seconds=seconds,
        query_ok=query_ok,
        picker=dict(picker or {}),
        inp=inp,
    )
    result.run_floors = inp.run_floors
    result.floor_items = sum(len(items) for _k, _n, items in inp.floors)
    order = cap.step2_items(inp)
    result.f_candidates = sum(1 for _i, mark, _n in order if mark == "f")
    result.file_candidates = len(order) - result.f_candidates
    result.old_no_query = old_cell(inp)
    result.overflow = len(order) > result.old_no_query.change
    if inp.file_rank:
        result.displacement = survey_displace.displacement(inp)
    for line in LINES:
        probe = cap_rule.Params(line, 1, 0, 0)
        result.narrow[line] = sum(1 for s in cap_rule.step2_order(inp, probe) if s.tier == 0)
    result.edited_functions, result.edited_items = edited_cost(inp)
    for e in EDITED_CANDIDATES:
        for r in RESERVES:
            for line in LINES:
                for c in PER_FILE:
                    result.grid[e, r, line, c] = rule_cell(inp, cap_rule.Params(line, c, e, r))
    result.units = sorted(inp.units, key=lambda u: -u[2])[:5]
    result.hits_error, result.all_areas = inp.hits_error, inp.all_areas
    return result


# -- DD6's rules -----------------------------------------------------------------------------


def full_floor_size(results: list[RangeResult]) -> int:
    """The most floor items over the ranges where the floors trigger (the whole floor)."""
    return max((r.floor_items for r in results if r.run_floors), default=0)


def edited_max_rule(results: list[RangeResult]) -> tuple[int, dict[int, int], int]:
    """The smallest of 10/15/20 that admits every edited function on at least 4/5 of the ranges
    with edits, else the largest. Returns ``(value, ranges admitted per candidate, ranges
    with edits)``."""
    with_edits = [r for r in results if r.edited_functions]
    table = {e: sum(1 for r in with_edits if r.edited_items <= e) for e in EDITED_CANDIDATES}
    num, den = EDITED_SHARE
    for e in EDITED_CANDIDATES:
        if with_edits and table[e] * den >= num * len(with_edits):
            return e, table, len(with_edits)
    return EDITED_CANDIDATES[-1], table, len(with_edits)


def broad_line_rule(
    results: list[RangeResult], full_floor: int, edited_max: int, reserve: int
) -> tuple[int, int, dict[int, float | None]]:
    """The largest line whose median narrow-tier size over the ranges that overflow under the
    old rule fits ``100 - full floor - EDITED_MAX - reserve``, else the smallest. Returns
    ``(line, budget, median per line)``."""
    budget = cap.CAP - full_floor - edited_max - reserve
    over = [r for r in results if r.overflow]
    medians = {line: median([r.narrow[line] for r in over]) for line in LINES}
    fitting = [line for line in LINES if medians[line] is not None and medians[line] <= budget]
    return (max(fitting) if fitting else LINES[0]), budget, medians


def _displacement_totals(out: Summary, results: list[RangeResult]) -> None:
    """The picker's modes, "without vectors" and the two displacement sums over the ranges it
    ranked; the ranges it did not rank are listed with their reason and left out of every sum."""
    for r in results:
        d = r.displacement
        if d is None:
            out.unranked.append((r.rng.commit, str(r.picker.get("reason") or "no ranking")))
            continue
        out.ranked_ranges += 1
        mode = str(r.picker.get("mode") or "-")
        out.modes[mode] = out.modes.get(mode, 0) + 1
        out.without_vectors.append(int(r.picker.get("without_vectors") or 0))
        out.cap_bound_ranges += d.cap_bound
        out.order_displaced += d.displaced
        out.order_picked += d.picked
        out.literal_displaced += d.literal_displaced
        out.literal_picked += d.literal_picked
        out.broad_displaced += d.broad_displaced
        out.broad_picked += d.broad_picked


def summarize(results: list[RangeResult], passed: int) -> Summary:
    out = Summary(passed_records=passed)
    out.full_floor = full_floor_size(results)
    out.edited_max, out.edited_table, out.edited_ranges = edited_max_rule(results)
    out.overflow_ranges = sum(1 for r in results if r.overflow)
    out.query_unavailable = sum(1 for r in results if not r.query_ok)
    for r in RESERVES:
        out.broad_lines[r], out.budgets[r], out.narrow_medians[r] = broad_line_rule(
            results, out.full_floor, out.edited_max, r
        )
    _displacement_totals(out, results)
    over = [r for r in results if r.overflow and r.inp is not None and r.inp.file_rank]
    out.old_change = median([r.old_no_query.change for r in over])
    for r in RESERVES:
        key = (out.edited_max, r, out.broad_lines[r], 1)
        out.gives_up[r] = median([x.grid[key].change for x in over])
    line = out.broad_lines[SAMPLE_RESERVE]
    for c in PER_FILE:
        cells = [x.grid[out.edited_max, SAMPLE_RESERVE, line, c] for x in over]
        out.spread[c] = (
            median([float(cl.files) for cl in cells]),
            median([cl.top_share for cl in cells if cl.top_share is not None]),
        )
    return out


# -- samples ---------------------------------------------------------------------------------


def sample_ranges(results: list[RangeResult]) -> list[tuple[str, RangeResult | None]]:
    """The three sample ranges, by rule: the overflowing range with the most edited functions,
    the range with the largest step 2, one FULL range (``None``: no range matches)."""
    edited = [r for r in results if r.overflow and r.edited_functions]
    full = [r for r in results if r.full]
    return [
        ("overflowing range with the most edited functions", _best(edited, "edited_functions")),
        ("range with the largest step 2", _best(results, "candidates")),
        ("a FULL range", full[0] if full else None),
    ]


def _best(rows: list[RangeResult], attr: str) -> RangeResult | None:
    best = None
    for r in rows:
        if best is None or getattr(r, attr) > getattr(best, attr):
            best = r
    return best


def make_sample(label: str, r: RangeResult | None, params: tuple[int, int, int, int]) -> Sample:
    if r is None or r.inp is None:
        return Sample(label)
    e, res, line, c = params
    ranked = cap_rule.rank(r.inp, cap_rule.Params(line, c, e, res), [])
    return Sample(
        label,
        r.rng.commit,
        r.rng.subject,
        params,
        [(p.step, p.reason, p.item) for p in ranked.picks],
        cap_render.left_out_line(ranked),
        sorted({p.reason for p in ranked.picks if p.reason.startswith(cap.FLOOR_AREA)}),
    )


# -- the command -----------------------------------------------------------------------------


def _inside(path: Path, parent: Path) -> bool:
    return path == parent or parent in path.parents


def check_history_dir(repo: Path, history: Path) -> str | None:
    """Why *history* may not be used (the real history directory), or ``None``."""
    resolved = history.resolve()
    real = [
        (common.common_dir(repo) / store.STORE_DIRNAME).resolve(),
        store.store_dir(repo=repo).resolve(),
    ]
    if any(_inside(resolved, r) for r in real):
        return f"--history-dir {history} is the real history directory: copy it first"
    if not resolved.is_dir():
        return f"--history-dir {history} is not a directory"
    return None


def parse_params(text: str) -> tuple[int, int, int, int]:
    """``E,R,L,C``: edited max, query reserve, broad line, change per file."""
    try:
        e, r, line, c = (int(p) for p in text.split(","))
    except ValueError:
        raise SystemExit("survey: --params wants E,R,L,C (four integers)") from None
    return e, r, line, c


def run_survey(
    repo: Path,
    history: Path,
    *,
    engines: list[str],
    top: str = DEFAULT_TOP,
    progress: Any = None,
    light: bool = False,
) -> list[RangeResult]:
    results: list[RangeResult] = []
    ranges = survey_ranges(repo, top)
    for n, rng in enumerate(ranges):
        sel = select.select(repo, rng.spec)
        change, files = cap.change_and_files(repo, rng.spec)
        query = describe.strip_title(rng.subject)
        args = dict(query=query, directory=history, engines=engines, files=files, cutoff=rng.cutoff)
        t0 = time.monotonic()
        # the picker ranks at the range's own revision (``change.new_rev``), once per range
        out, inp = cap.inputs(repo, sel, change, **args)
        cap.rank(inp, [])
        seconds = time.monotonic() - t0
        ok = not any(w.startswith(cap.PICKER_DOWN) for w in out.warnings)
        make = analyse_light if light else analyse
        results.append(make(rng, inp, round(seconds, 2), ok, out.picker))
        if progress:
            progress(n + 1, len(ranges), rng, seconds)
    return results


def build_samples(
    results: list[RangeResult], summary: Summary, params: tuple[int, int, int, int] | None
) -> list[Sample]:
    shown = params or (
        summary.edited_max,
        SAMPLE_RESERVE,
        summary.broad_lines[SAMPLE_RESERVE],
        SAMPLE_PER_FILE,
    )
    return [make_sample(label, r, shown) for label, r in sample_ranges(results)]


# -- the blind checks (DD9) --------------------------------------------------------------------

# survey.md's recorded prediction of EDITED_MAX 20: (ranges admitting every edited function,
# ranges with edits). A differing count is information for the operator, never a reason to
# change a value.
EDITED_PREDICTION = (8, 11)


@dataclass
class Check:
    name: str
    passed: bool | None  # None: no ranges to judge (neither PASS nor FAIL)
    lines: list[str] = field(default_factory=list)


def check_reserve(results: list[RangeResult]) -> Check:
    """On every overflowing range whose query ranked, the reserve is honoured: ``reserve ==
    min(QUERY_RESERVE, free - edited items)`` and 3b picked at least that many."""
    check = Check("the reserve is honoured", None)
    ranges = [r for r in results if r.overflow and r.inp is not None and r.inp.file_rank]
    if not ranges:
        check.lines.append("no ranges (no overflowing range had a doodlebug ranking)")
        return check
    bad: list[str] = []
    short = 0
    for r in ranges:
        ranked = cap_rule.rank(r.inp, cap.PARAMS, [])
        edited = ranked.counts.get(cap.STEP_EDITED, 0)
        room = ranked.free - edited
        want = max(0, min(cap.QUERY_RESERVE, room))
        got = ranked.counts.get(cap.STEP_QUERY, 0)
        short += ranked.reserve < cap.QUERY_RESERVE
        if ranked.reserve != want or got < ranked.reserve:
            bad.append(
                f"{r.rng.commit}: reserve {ranked.reserve} (want {want}), query picks {got}, "
                f"free {ranked.free}, edited items {edited}"
            )
    check.passed = not bad
    check.lines.append(
        f"{len(ranges)} ranges checked; {short} had an effective reserve below "
        f"{cap.QUERY_RESERVE} (free slots minus edited items was smaller)"
    )
    check.lines.extend(f"FAIL {line}" for line in bad)
    return check


def check_specificity(results: list[RangeResult]) -> Check:
    """The median over the overflowing ranges (with step-2 picks on both sides) of the median
    narrowest breadth of the picked step-2 items is lower under the rule than the old rule's
    (with the query). Items with no breadths are left out of each range's median."""
    check = Check("specificity improves", None)
    old: list[float] = []
    new: list[float] = []
    for r in results:
        if not r.overflow or r.inp is None:
            continue
        before = r.old_no_query.median_narrowest
        after = rule_cell(r.inp, cap.PARAMS).median_narrowest
        if before is not None and after is not None:
            old.append(before)
            new.append(after)
    if not old:
        check.lines.append("no ranges (no overflowing range had step-2 picks on both sides)")
        return check
    check.passed = median(new) < median(old)  # type: ignore[operator]
    check.lines.append(
        f"{len(old)} ranges; median narrowest breadth: old rule "
        f"{median(old)}, the rule {median(new)}"
    )
    return check


def check_edited(results: list[RangeResult]) -> Check:
    """Informational: the ranges with edits that EDITED_MAX admits, against the prediction."""
    check = Check("EDITED_MAX admits what the survey predicted (informational)", None)
    with_edits = [r for r in results if r.edited_functions]
    if not with_edits:
        check.lines.append("no ranges (no range has edited functions)")
        return check
    got = (sum(1 for r in with_edits if r.edited_items <= cap.PARAMS.edited_max), len(with_edits))
    check.passed = got == EDITED_PREDICTION
    check.lines.append(
        f"EDITED_MAX {cap.PARAMS.edited_max} admits {got[0]} of {got[1]} ranges with edits; "
        f"predicted {EDITED_PREDICTION[0]} of {EDITED_PREDICTION[1]}"
    )
    return check


def run_checks(results: list[RangeResult]) -> list[Check]:
    return [check_reserve(results), check_specificity(results), check_edited(results)]


def run_command(args: argparse.Namespace) -> int:
    from scripts.test_history import survey_render

    repo = store.REPO
    history = Path(args.history_dir)
    why = check_history_dir(repo, history)
    if why:
        print(f"survey: {why}", file=sys.stderr)
        return 2
    if args.output and _inside(Path(args.output).resolve(), repo.resolve()):
        print("survey: --output must be outside the repository", file=sys.stderr)
        return 2
    per_test = map_store.per_test_path(common.common_dir(repo))
    try:
        digest = common.sha256_file(per_test)
    except OSError as exc:
        print(f"survey: cannot read the per-test store {per_test}: {exc.strerror}", file=sys.stderr)
        return 2
    if args.expect_store and digest != args.expect_store:
        print(
            f"survey: the per-test store hash is {digest}, expected {args.expect_store}",
            file=sys.stderr,
        )
        return 2
    passed = len(per_test_resolve.store_usage(per_test)[0].tests)
    engines = [p.strip() for p in args.engines.split(",") if p.strip()]

    def progress(n: int, total: int, rng: Range, seconds: float) -> None:
        print(f"survey: {n}/{total} {rng.commit} {seconds:.1f}s", file=sys.stderr, flush=True)

    checks = getattr(args, "checks", False)
    results = run_survey(
        repo, history, engines=engines, top=args.top, progress=progress, light=checks
    )
    if checks:
        text = survey_render.checks_text(run_checks(results), len(results), digest)
        sys.stdout.write(text)
        return 0
    summary = summarize(results, passed)
    shown = parse_params(args.params) if args.params else None
    samples = build_samples(results, summary, shown)
    meta = {
        "store": str(per_test.name),
        "store_sha256": digest,
        "history_dir": str(history),
        "engines": engines,
        "top": args.top,
        "ranges": len(results),
    }
    text = (
        survey_render.as_json(results, summary, samples, meta)
        if args.json
        else survey_render.markdown(results, summary, samples, meta)
    )
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"survey: wrote {args.output}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    slow = [r for r in results if r.seconds > DIVERT_SECONDS]
    for r in slow:
        print(
            f"survey: DIVERT: {r.rng.commit} took {r.seconds:.1f}s (over {DIVERT_SECONDS:.0f}s)",
            file=sys.stderr,
        )
    print(survey_render.summary_text(summary), file=sys.stderr)
    return 0


def to_json_dict(obj: Any) -> Any:
    """A dataclass tree as JSON-able data (tuple keys joined, ``inp`` dropped)."""
    if isinstance(obj, dict):
        return {
            ("/".join(map(str, k)) if isinstance(k, tuple) else str(k)): to_json_dict(v)
            for k, v in obj.items()
        }
    if isinstance(obj, list | tuple):
        return [to_json_dict(v) for v in obj]
    if hasattr(obj, "__dataclass_fields__"):
        return {k: to_json_dict(getattr(obj, k)) for k in obj.__dataclass_fields__ if k != "inp"}
    return obj
