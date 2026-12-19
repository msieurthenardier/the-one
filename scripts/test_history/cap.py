"""The cap stage: pick at most N browser test items for a change (M40 F3 DD1, DD7, DD8, DD11).

``run`` turns a selection (``scripts.test_map.select``), the change it came from and the test
catalog into a **capped selection**: collected item ids, each with the step that picked it and a
reason, split into three balanced child groups for ``run-tests.sh``. The order (DD7), until the
cap:

1. **floors**: the area entries whose floor test the change reaches (every one when the gate
   cannot tell), then the security floor;
2. **edited**: the functions a changed test file edits, up to ``EDITED_MAX`` items;
3. **measured hits**: items the per-test store says ran the code the change touches, kept by
   freshness precedence (``code_match``), ordered by specificity;
4. **3a, weak picks** (``_infile_picks``): every other collected function of a file the selector
   picked (by score, then duration);
5. **3b, query picks**: under a doodlebug ranking only (``cap_quota``, ``cap_rule``), with
   ``QUERY_RESERVE`` slots guaranteed; the legacy rule has no such step;
6. **by score** (``_score_picks``), FULL only: functions with a positive score.

The gate ranks with ``cap_rule`` under ``PARAMS``; ``rank(inp)`` with no params is Flight 3's
legacy rule, kept for the survey's comparison and its tests (``LEGACY_STEPS``).

100 is a ceiling, not a target: a change that triggers nothing picks nothing, a query alone
included (``Inputs.triggered``). The ranking (``rank``) is pure: inputs in, ordered picks out, so
the replay calls the same function.
"""

from __future__ import annotations

import ast
import os
import re
import statistics
import time
from pathlib import Path
from typing import Any

from scripts.test_history import (
    cap_rule,
    catalog,
    classify,
    code_match,
    common,
    freshness,
    picker,
    record,
    report,
)

# The shared types and step constants live in ``cap_types``; every name is re-exported here, and
# ``cap`` stays their public spelling (``cap.Inputs``, ``cap.Pick``, ``cap.CAP``, ...).
from scripts.test_history.cap_types import (
    BOTH_ENGINES,
    CAP,
    LEGACY_STEPS,
    STEP_CHANGE,
    STEP_EDITED,  # noqa: F401
    STEP_FLOOR,
    STEP_INFILE,
    STEP_QUERY,  # noqa: F401
    STEP_SCORE,
    STEPS,  # noqa: F401
    CapError,
    Capped,
    Inputs,
    Params,
    Pick,
)
from scripts.test_map import diff, per_test_resolve, rules, testfiles
from scripts.test_map.select import Selection

# 3a: at most this many functions a file per pass (DD8; tuned at the checkpoint)
INFILE_PER_FILE = 5
QUERY_MAX_ITEMS = 40  # 3b: at most this many items in all (DD8; tuned at the checkpoint)
CHILDREN = 3

# 3b under a doodlebug ranking (``cap_quota``, DD2 Rule B): functions a file may give, by the
# file's position among the files that still have one to give; read at call time. A function
# costs two items under both engines, so that sequence is the first one halved, rounded up. The
# tail is the quota of every later file (never 0).
QUERY_QUOTA = (8, 6, 4, 3, 2, 2)
QUERY_QUOTA_BOTH = (4, 3, 2, 2, 1, 1)
QUERY_QUOTA_TAIL = 1


# Each value: approved by the operator at the Leg 1b checkpoint, 2026-12-10 (survey.md); changing
# it is an operator decision, like CAP.
EDITED_MAX = 20
QUERY_RESERVE = 30
BROAD_LINE = 50
CHANGE_PER_FILE = 1
PARAMS = Params(BROAD_LINE, CHANGE_PER_FILE, EDITED_MAX, QUERY_RESERVE)

FLOOR_AREA, FLOOR_SECURITY = "floor:area:", "floor:security:"
CHANGE, IN_FILE, QUERY, SCORE = "change:", "in-file:", "query:", "score:"
NO_QUERY_WARNING = "no query given: in-file picks ordered by score and duration"
PICKER_DOWN = "doodlebug ranking unavailable"  # the warning's prefix (survey and replay match it)
HISTORY_OFF_WARNING = (
    "THE_ONE_TEST_HISTORY=0: the cap stage works in memory (the catalog is rebuilt, not kept)"
)


def collected_count_warning(result: catalog.SyncResult) -> str | None:
    """The warning for a collect that found fewer browser items than the catalog it replaced (a
    harness edit can silently skip or deselect tests the capped set never runs); None on a first
    catalog, an unchanged or higher count, or when no collect ran."""
    before, after = result.items_before, result.items_after
    if before is None or after is None or after >= before:
        return None
    return (
        f"collected browser items fell from {before} to {after} since the last catalog: "
        "tests may be skipped or deselected"
    )


_BROWSER_TEST = "tests/browser/test_*.py"
_SELECTION_BASE: Any = object()  # base= default: the selection's own base


def sanitize_query(query: str | None) -> str:
    """CR, LF and tabs become spaces, then stripped and cut to 500 characters (DD11)."""
    return re.sub(r"[\r\n\t]", " ", query or "").strip()[: record.QUERY_MAX]


def gate_engines(sel: Selection | None, engines: list[str] | None = None) -> list[str]:
    """The engines the gate runs: *engines*, else the selection's, else ``THE_ONE_TEST_ENGINES``
    (unset or unusable: both), in canonical order."""
    raw: list[str] | None = engines or (sel.engines if sel is not None else None)
    if not raw:
        env = os.environ.get("THE_ONE_TEST_ENGINES")
        raw = [p.strip() for p in env.split(",")] if env is not None else list(BOTH_ENGINES)
    picked = [e for e in BOTH_ENGINES if e in raw]
    return picked or list(BOTH_ENGINES)


def change_and_files(
    repo: Path, range_spec: str | None, *, source_only: bool = False, only: tuple[str, ...] = ()
) -> tuple[diff.Change, list[diff.FileChange]]:
    """The change a selection came from and the files the resolver reads, with ``--source-only``
    and ``--only`` applied as the selector applies them (the replay calls this too)."""
    change = diff.compute_change(repo, range_spec)
    files = list(change.files)
    if source_only:
        files = [f for f in files if not f.path.startswith("tests/")]
    if only:
        files = [f for f in files if any(rules.glob_match(g, f.path) for g in only)]
    return change, files


# -- ranking (pure) -------------------------------------------------------------------------


class _Filler:
    def __init__(self, cap: int, steps: tuple[str, ...] = LEGACY_STEPS):
        self.cap, self.picks, self.seen = cap, [], set()
        self.counts = dict.fromkeys(steps, 0)
        self.skipped: list[str] = []  # a group that did not fit the slots left, said aloud

    def add(self, step: str, reason: str, items: list[str], limit: int | None = None) -> bool:
        """Pick the not-yet-picked *items* together; skipped (False) when none is new, they do
        not all fit under the cap (recorded in ``skipped``), or the step would pass its
        *limit* of items."""
        new = [i for i in dict.fromkeys(items) if i not in self.seen]
        if not new:
            return False
        left = self.cap - len(self.picks)
        if len(new) > left:
            self.skipped.append(
                f"cap: skipped {len(new)} item(s) of {step} ({reason}): {left} slot(s) left"
            )
            return False
        if limit is not None and self.counts[step] + len(new) > limit:
            return False
        for item in new:
            self.picks.append(Pick(item, step, reason))
            self.seen.add(item)
        self.counts[step] += len(new)
        return True

    @property
    def full(self) -> bool:
        return len(self.picks) >= self.cap


def _twin(item: str, engines: tuple[str, ...]) -> str | None:
    """The same case under the other gate engine, or ``None``."""
    engine = common.engine_of(item)
    others = [e for e in engines if e != engine]
    if engine is None or not others:
        return None
    head, bracket, rest = item.partition("[")
    return head + bracket + rest.replace(engine, others[0], 1)


def step2_items(inp: Inputs) -> list[tuple[str, str, int]]:
    """Step 2's whole order: ``(item, level, hits)`` for every measured-hit candidate, function
    level (``f``) before file level (``F``), each by hits, score, churn and duration: the legacy
    rule's order (the gate's is ``cap_rule``'s specificity order)."""
    candidates = {i for items in inp.functions.values() for i in items}
    fn = {i: n for i, n in inp.function_hits.items() if i in candidates}
    fl = {i: n for i, n in inp.file_hits.items() if i in candidates and i not in fn}

    def key(level: dict[str, int], i: str) -> tuple:
        base = classify.base_of(i)
        return (
            -level[i],
            -inp.scores.get(base, 0),
            -inp.churn.get(base, 0),
            inp.seconds.get(i, inp.default_seconds),
            i,
        )

    out: list[tuple[str, str, int]] = []
    for level, mark in ((fn, "f"), (fl, "F")):
        out.extend((i, mark, level[i]) for i in sorted(level, key=lambda i: key(level, i)))
    return out


def _score(inp: Inputs, function: str) -> int:
    return inp.scores.get(function, 0)


def _seconds(inp: Inputs, item: str) -> float:
    return inp.seconds.get(item, inp.default_seconds)


def _unpicked(inp: Inputs, fill: _Filler, function: str) -> bool:
    """No item of *function* is picked yet (read against the live ``fill.seen``)."""
    return not any(i in fill.seen for i in inp.functions.get(function, ()))


def _fkey(inp: Inputs, function: str) -> tuple:
    """3a's no-query order: score, then the function's own duration, then id."""
    rep = testfiles.floor_items(inp.functions[function], None)
    return (-_score(inp, function), sum(_seconds(inp, i) for i in rep), function)


def _floor_picks(inp: Inputs, fill: _Filler) -> None:
    """1. floors."""
    if inp.run_floors:
        for kind, name, items in inp.floors:
            prefix = FLOOR_AREA if kind == "area" else FLOOR_SECURITY
            fill.add(STEP_FLOOR, prefix + name, items)


def _change_picks(inp: Inputs, fill: _Filler) -> None:
    """2. measured hits."""
    for item, mark, n in step2_items(inp):
        if fill.full:
            break
        base = classify.base_of(item)
        fill.add(STEP_CHANGE, f"{CHANGE}{_score(inp, base)}/{n}{mark}", [item])


def _infile_picks(inp: Inputs, fill: _Filler) -> None:
    """3a. the functions a changed test file edits, then the rest of the picked files'."""
    for function in inp.edited:
        if function in inp.functions and _unpicked(inp, fill, function) and not fill.full:
            items = testfiles.floor_items(inp.functions[function], None)
            fill.add(STEP_INFILE, f"{IN_FILE}edited", items)
    picked_files = set(inp.files)
    queues: dict[str, list[str]] = {}
    for function in inp.functions:
        if classify.file_of(function) in picked_files:
            queues.setdefault(classify.file_of(function), []).append(function)
    for queue in queues.values():
        queue.sort(key=lambda f: _fkey(inp, f))
    file_order = sorted(queues, key=lambda p: (_fkey(inp, queues[p][0]), p))
    while any(queues.values()) and not fill.full:
        for path in file_order:
            batch, queues[path] = queues[path][:INFILE_PER_FILE], queues[path][INFILE_PER_FILE:]
            for function in batch:
                if _unpicked(inp, fill, function) and not fill.full:
                    items = testfiles.floor_items(inp.functions[function], None)
                    fill.add(STEP_INFILE, f"{IN_FILE}score", items)


def _score_picks(inp: Inputs, fill: _Filler) -> None:
    """5. positive scores, FULL only."""
    if inp.by_score:
        for function in sorted(
            (f for f in inp.functions if _score(inp, f) > 0),
            key=lambda f: (-_score(inp, f), f),
        ):
            if fill.full:
                break
            have = inp.functions[function]
            caught = [i for i in inp.catch_items.get(function, []) if i in have]
            if not caught:
                caught = testfiles.floor_items(have, None)
            items = set(caught)
            items.update(t for t in (_twin(i, inp.engines) for i in caught) if t in have)
            fill.add(STEP_SCORE, f"{SCORE}{_score(inp, function)}", sorted(items))


def rank(
    inp: Inputs, warnings: list[str] | None = None, params: Params | None = None
) -> tuple[list[Pick], dict[str, int]]:
    """The picks in order with their reasons, and the item count per step (DD7, DD8). A group
    skipped for want of slots (a floor's included) is appended to *warnings*. With *params* the
    parameterized rule ranks instead; none is Flight 3's legacy rule (the gate uses ``run``)."""
    if params is not None:
        ranked = cap_rule.rank(inp, params, warnings)
        return ranked.picks, ranked.counts
    fill = _Filler(inp.cap)
    _floor_picks(inp, fill)
    _change_picks(inp, fill)
    _infile_picks(inp, fill)
    _score_picks(inp, fill)
    if warnings is not None:
        warnings.extend(fill.skipped)
    return fill.picks, fill.counts


# -- child groups ----------------------------------------------------------------------------


def split_children(
    items: list[str], seconds: dict[str, float], default: float, n: int = CHILDREN
) -> tuple[list[list[str]], list[float]]:
    """Group *items* by file, place file groups longest-first onto the lightest of *n* children;
    each file stays in one child, ties break by path."""
    by_file: dict[str, list[str]] = {}
    for item in items:
        by_file.setdefault(classify.file_of(item), []).append(item)
    weight = {p: sum(seconds.get(i, default) for i in its) for p, its in by_file.items()}
    groups: list[list[str]] = [[] for _ in range(n)]
    loads = [0.0] * n
    for path in sorted(by_file, key=lambda p: (-weight[p], p)):
        k = loads.index(min(loads))
        groups[k].extend(by_file[path])
        loads[k] += weight[path]
    return groups, [round(x, 1) for x in loads]


# -- inputs from the tree --------------------------------------------------------------------


def _test_spans(src: str) -> list[tuple[str, int, int]]:
    """``(id tail, first line, last line)`` of every test function, decorators included."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    out: list[tuple[str, int, int]] = []

    def add(node: Any, tail: str) -> None:
        first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
        out.append((tail, first, node.end_lineno or node.lineno))

    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            if node.name.startswith("test"):
                add(node, node.name)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for n in node.body:
                if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name.startswith(
                    "test"
                ):
                    add(n, f"{node.name}::{n.name}")
    return out


def edited_functions(
    repo: Path, change: diff.Change, picked: list[str], paths: set[str] | None = None
) -> list[str]:
    """The test functions the changed browser test files in *picked* edit: a hunk's new-side
    range (a pure deletion counts as the point ``new_start``) inside a function's span; every
    function of a new file. With *paths*, only changed files in it count (the gate's
    ``--source-only`` / ``--only`` restriction)."""
    sources = testfiles.Sources(repo, change.new_rev)
    wanted = set(picked)
    out: list[str] = []
    for fc in change.files:
        if (
            fc.path not in wanted
            or (paths is not None and fc.path not in paths)
            or not rules.glob_match(_BROWSER_TEST, fc.path)
            or fc.status == "D"
        ):
            continue
        spans = _test_spans(sources.read(fc.path))
        if fc.status == "A":
            out.extend(f"{fc.path}::{tail}" for tail, _a, _b in spans)
            continue
        for hunk in diff.file_hunks(repo, change, fc.path):
            lo = hunk.new_start
            hi = lo + max(hunk.new_count, 1) - 1
            for tail, first, last in spans:
                if first <= hi and lo <= last and f"{fc.path}::{tail}" not in out:
                    out.append(f"{fc.path}::{tail}")
    return out


def _floors(
    repo: Path, records: list[dict], functions: dict[str, list[str]], warnings: list[str]
) -> tuple[list[tuple[str, str, list[str]]], dict[str, set[str]]]:
    """The floor's groups in ``AREAS`` then ``SECURITY`` order: one per mark, its items under
    the gate engines (its ``cases``, else the first under each engine); and, per area name,
    the function ids its marks name (a name can have several marks)."""
    entries = testfiles.floor_entries(_read(repo, testfiles.FLOOR_ENTRIES_PATH))
    order = {(k, n): i for k, names in entries.items() for i, n in enumerate(names)}
    kinds = list(entries)
    found: list[tuple[tuple, str, str, list[str]]] = []
    area_functions: dict[str, set[str]] = {}
    paths = sorted({r["file"] for r in records if "floor" in (r.get("marks") or [])})
    for path in paths:
        for mark in testfiles.floor_marks(path, _read(repo, path)):
            if mark.error:
                warnings.append(f"{mark.id}: {mark.error}")
                continue
            if mark.id not in functions:
                continue  # not collected under the gate engines
            items = testfiles.floor_items(functions[mark.id], mark.cases)
            key = (
                kinds.index(mark.kind) if mark.kind in kinds else len(kinds),
                order.get((mark.kind, mark.name), len(order)),
                mark.id,
            )
            found.append((key, mark.kind or "", mark.name or "", items))
            if mark.kind == "area":
                area_functions.setdefault(mark.name or "", set()).add(mark.id)
    groups = [(kind, name, items) for _k, kind, name, items in sorted(found, key=lambda t: t[0])]
    return groups, area_functions


def _read(repo: Path, path: str) -> str:
    try:
        return (repo / path).read_text(encoding="utf-8")
    except OSError:
        return ""


def _all_areas(sel: Selection, change: diff.Change, hits: per_test_resolve.Hits | None) -> str:
    """Why every area entry runs (DD7), or ``""``: the first that holds of FULL, no base, a
    resolver error, an unmeasured trigger (the selector's, or the store-relative unmeasured or
    added paths of the resolver)."""
    if sel.full:
        return "full"
    if change.full_reason or change.base is None:
        return "no-base"
    if hits is not None and hits.error:
        return "error"
    unmeasured = hits is not None and (hits.unmeasured or hits.added)
    if sel.unmeasured_trigger or unmeasured:
        return "unmeasured"
    return ""


# -- the stage -------------------------------------------------------------------------------


def _passage_functions(
    repo: Path, rev: str | None, ranking: picker.Ranking, functions: dict[str, list[str]]
) -> dict[str, str]:
    """File -> the collected test function whose span holds the file's passage, read from the
    source at the ranked revision (the working tree when *rev* is ``None``). A passage outside
    every test function (the docstring, a helper) gives no entry. Only line numbers are read."""
    sources = testfiles.Sources(repo, rev)
    out: dict[str, str] = {}
    for path, (first, last) in ranking.spans.items():
        for tail, lo, hi in _test_spans(sources.read(path)):
            if lo <= first and last <= hi and f"{path}::{tail}" in functions:
                out[path] = f"{path}::{tail}"
                break
    return out


def _rank_by_picker(repo: Path, out: Capped, inp: Inputs, rev: str | None, query: str) -> None:
    """Ask doodlebug for the file ranking (``picker``, DD1) and fill ``Inputs.file_rank`` and
    ``Inputs.passage_function``. No ranking is a warning and the no-query order, never a crash."""
    files = {classify.file_of(f) for f in inp.functions}
    ranking = picker.rank_files(repo, query, rev, files)
    out.picker = ranking.info()
    if not ranking.ok:
        out.warnings.append(f"{PICKER_DOWN}: {ranking.reason}; using the no-query order")
        return
    try:
        inp.passage_function = _passage_functions(repo, rev, ranking, inp.functions)
    except Exception:  # a passage is a hint; losing it never loses the ranking
        inp.passage_function = {}
    inp.file_rank = ranking.file_rank


def inputs(
    repo: Path,
    sel: Selection,
    change: diff.Change,
    *,
    cap: int = CAP,
    query: str = "",
    engines: list[str] | None = None,
    directory: Path | None = None,
    base: Any = _SELECTION_BASE,
    new_rev: Any = per_test_resolve._AUTO,
    cutoff: str | None = None,
    files: list[diff.FileChange] | None = None,
    floors: bool = True,
    leak_added: bool = False,
) -> tuple[Capped, Inputs]:
    """Everything ``run`` does before ranking: the ``Capped`` shell (query, engines, warnings)
    and the ``Inputs`` the rank reads. Arguments as ``run``'s. The survey builds this once per
    range and ranks it under many parameter sets."""
    repo = Path(repo)
    out = Capped(
        cap=cap,
        query=sanitize_query(query),
        full=sel.full,
        full_reason=sel.reason,
        full_kind=sel.full_kind,
    )
    out.engines = gate_engines(sel, engines)
    out.warnings.extend(sel.warnings)
    if not catalog.history_on():
        out.warnings.append(HISTORY_OFF_WARNING)
    result = catalog.sync(repo, directory)
    cat = result.catalog
    records = catalog.collected_records(cat)
    if result.collect_error or not records:
        raise CapError(result.collect_error or "the test catalog has no collected tests")
    if (fell := collected_count_warning(result)) is not None:
        out.warnings.append(fell)
    base = sel.base if base is _SELECTION_BASE else base
    default = freshness.default_base(repo)
    explicit = {} if base is None or base == default else {"base": base}
    fresh = freshness.annotate(repo, result, directory, **explicit)
    if fresh is not None and fresh.warning:
        out.warnings.append(fresh.warning)
    gate = tuple(out.engines)
    functions: dict[str, list[str]] = {}
    for rec in records:
        items = [i for i in rec["items"] if common.engine_of(i) in (None, *gate)]
        if rec.get("lane") and items:
            functions[rec["test"]] = items
    candidates = {i for its in functions.values() for i in its}
    durations = record.read_durations(directory) if directory else record.read_durations()
    default_seconds = statistics.median(durations.values()) if durations else 1.0
    inp = Inputs(
        functions,
        gate,
        seconds={i: durations[i] for i in candidates if i in durations},
        default_seconds=default_seconds,
        run_floors=bool((sel.floor_trigger or sel.full) and floors),
        by_score=sel.full,
        files=list(sel.files),
        cap=cap,
    )
    if inp.run_floors:
        inp.floors, inp.area_functions = _floors(repo, records, functions, out.warnings)
        inp.area_names = testfiles.floor_entries(_read(repo, testfiles.FLOOR_ENTRIES_PATH))["area"]
    hits = None
    if change.full_reason or change.base is None:
        out.warnings.append(f"no measured hits: {change.full_reason or 'the change has no base'}")
    else:
        hits = per_test_resolve.resolve(
            repo, change, new_rev=new_rev, files=files, leak_added=leak_added
        )
        if hits.error:
            out.warnings.append(f"code match unavailable: {hits.error}")
        else:
            out.fallback_lines = hits.fallback_lines
            out.fallback_paths = list(hits.fallback_paths)
            out.added = list(hits.added)
            measured = code_match.measured(
                hits,
                fresh,
                code_match.universe_items(cat),
                freshness.alias_index(directory, result.aliases),
            )
            out.warnings.extend(measured.warnings)
            inp.function_hits = {i: n for i, n in measured.function_hits.items() if i in candidates}
            inp.file_hits = {i: n for i, n in measured.file_hits.items() if i in candidates}
            inp.breadths = {i: b for i, b in measured.breadths.items() if i in candidates}
            inp.reached = dict(measured.reached)
    if hits is not None:
        inp.units, inp.hits_error = list(hits.units), hits.error
    inp.all_areas = _all_areas(sel, change, hits)
    if sel.files:
        only = None if files is None else {f.path for f in files}
        inp.edited = [
            f for f in edited_functions(repo, change, list(sel.files), only) if f in functions
        ]
        if not out.query:
            out.warnings.append(NO_QUERY_WARNING)
    out.picker = picker.none("nothing to rank" if out.query else "no query").info()
    if inp.triggered:
        if out.query:
            _rank_by_picker(repo, out, inp, change.new_rev, out.query)
        universe = catalog.universe_of(cat)
        rows = report.scores(
            repo, directory, universe=universe, aliases=result.aliases, until=cutoff
        )
        inp.scores = {f: r["score"] for f, r in rows.items()}
        inp.churn = {f: r["churn"] for f, r in rows.items()}
        inp.catch_items = {f: r["catch_items"] for f, r in rows.items()}
    return out, inp


def run(
    repo: Path,
    sel: Selection,
    change: diff.Change,
    *,
    cap: int = CAP,
    query: str = "",
    engines: list[str] | None = None,
    directory: Path | None = None,
    base: Any = _SELECTION_BASE,
    new_rev: Any = per_test_resolve._AUTO,
    cutoff: str | None = None,
    files: list[diff.FileChange] | None = None,
    floors: bool = True,
    leak_added: bool = False,
    params: Params = PARAMS,
) -> Capped:
    """Pick at most *cap* items for *sel* (computed for *change*). *base* is the freshness base
    (default the selection's), *new_rev* goes to the resolver, *cutoff* bounds the scores and
    churn (an ISO time), *files* restricts the resolver's files. Raises ``CapError`` when the
    catalog sync's collect fails; a resolver error is a warning, never a crash.

    Ranks with ``cap_rule`` under *params*. Seams for the replay (the gate sets none):
    ``floors=False`` (step 1 skipped, so its slots go to the others) and *leak_added* (the
    resolver's sensitivity rule)."""
    t0 = time.monotonic()
    out, inp = inputs(
        repo,
        sel,
        change,
        cap=cap,
        query=query,
        engines=engines,
        directory=directory,
        base=base,
        new_rev=new_rev,
        cutoff=cutoff,
        files=files,
        floors=floors,
        leak_added=leak_added,
    )
    ranked = cap_rule.rank(inp, params, out.warnings)
    out.ranked = ranked
    out.picks, out.counts = ranked.picks, ranked.counts
    out.step2 = [(s.item, s.level, s.hits) for s in ranked.step2]
    out.step2_functions = sum(1 for _i, mark, _n in out.step2 if mark == "f")
    out.step2_files = len(out.step2) - out.step2_functions
    out.children, out.child_seconds = split_children(
        out.items, inp.seconds, inp.default_seconds, CHILDREN
    )
    out.seconds = round(time.monotonic() - t0, 2)
    return out
