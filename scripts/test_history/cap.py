"""The cap stage: pick at most N browser test items for a change (M40 F3 DD1, DD7, DD8, DD11).

``run`` turns a selection (``scripts.test_map.select``), the change it came from and the test
catalog into a **capped selection**: collected item ids, each with the step that picked it and a
reason, split into three balanced child groups for ``run-tests.sh``. The order (DD7), until the
cap:

1. **floors** (``floor_trigger`` or FULL): the area floor, then the security floor;
2. **measured hits**: items the per-test store says ran the code the change touches, kept by
   freshness precedence (``code_match``); function level before file level;
3. **3a, weak picks**: the functions a changed test file edits, then every other collected
   function of a file the selector picked (ordered by the query: files by their best
   function's similarity, then the functions; no query: by score, then duration);
4. **3b, query picks**: the query's best functions in any file (a few a file, a few dozen
   items in all); skipped with no query;
5. **by score**, FULL only: functions with a positive score.

Step 2 has two orders (``STEP2_ORDER``): ``hits`` and ``query`` (similarity first).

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
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.test_history import (
    catalog,
    classify,
    code_match,
    common,
    freshness,
    record,
    report,
    store,
)
from scripts.test_map import diff, per_test_resolve, rules, testfiles
from scripts.test_map.select import Selection

CAP = 100  # the most items a gate runs; raising it is an operator decision
# 3a: at most this many functions a file per pass (DD8; tuned at the checkpoint)
INFILE_PER_FILE = 5
QUERY_PER_FILE = 3  # 3b: at most this many functions a file (DD8; tuned at the checkpoint)
QUERY_MAX_ITEMS = 40  # 3b: at most this many items in all (DD8; tuned at the checkpoint)
# Step 2's order: "hits" (hits, score, churn, duration) or "query" (similarity first, then the
# same keys). The operator picks at the Leg 3 checkpoint.
STEP2_ORDER = "hits"
CHILDREN = 3
BOTH_ENGINES = ("chromium", "webkit")

# The steps, in order, and the reason prefixes (DD12's --explain contract).
STEP_FLOOR, STEP_CHANGE, STEP_INFILE, STEP_QUERY, STEP_SCORE = (
    "floor",
    "change",
    "in-file",
    "query",
    "score",
)
STEPS = (STEP_FLOOR, STEP_CHANGE, STEP_INFILE, STEP_QUERY, STEP_SCORE)
FLOOR_AREA, FLOOR_SECURITY = "floor:area:", "floor:security:"
CHANGE, IN_FILE, QUERY, SCORE = "change:", "in-file:", "query:", "score:"
NO_QUERY_WARNING = "no query given: in-file picks ordered by score and duration"
HISTORY_OFF_WARNING = (
    "THE_ONE_TEST_HISTORY=0: the cap stage works in memory (a cold embed, about 12 s)"
)
_BROWSER_TEST = "tests/browser/test_*.py"
_SELECTION_BASE: Any = object()  # base= default: the selection's own base


class CapError(RuntimeError):
    """The cap stage cannot run (the catalog sync's collect failed): the CLI exits non-zero and
    the gate falls back to the floor (DD12)."""


@dataclass
class Pick:
    item: str
    step: str
    reason: str


@dataclass
class Capped:
    picks: list[Pick] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)  # step -> items
    engines: list[str] = field(default_factory=list)
    query: str = ""
    warnings: list[str] = field(default_factory=list)
    children: list[list[str]] = field(default_factory=list)  # three groups of item ids
    child_seconds: list[float] = field(default_factory=list)
    seconds: float = 0.0  # the stage's own time
    cap: int = CAP
    full: bool = False
    full_reason: str = ""
    # Diagnostics the replay reads (no copied logic): step 2's whole order, then the resolver's.
    step2: list[tuple[str, str, int]] = field(default_factory=list)  # item, "f"|"F", hits
    step2_functions: int = 0
    step2_files: int = 0
    fallback_lines: int = 0
    fallback_paths: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)

    @property
    def items(self) -> list[str]:
        return [p.item for p in self.picks]


@dataclass
class Inputs:
    """Everything ``rank`` needs, already resolved to catalog items under the gate engines."""

    functions: dict[str, list[str]]  # function id -> its candidate items
    engines: tuple[str, ...] = BOTH_ENGINES
    scores: dict[str, int] = field(default_factory=dict)
    churn: dict[str, int] = field(default_factory=dict)
    catch_items: dict[str, list[str]] = field(default_factory=dict)
    seconds: dict[str, float] = field(default_factory=dict)
    default_seconds: float = 1.0
    floors: list[tuple[str, str, list[str]]] = field(default_factory=list)  # kind, name, items
    function_hits: dict[str, int] = field(default_factory=dict)
    file_hits: dict[str, int] = field(default_factory=dict)
    files: list[str] = field(default_factory=list)  # the selector's picked files, in order
    edited: list[str] = field(default_factory=list)  # functions a changed test file edits
    run_floors: bool = False
    by_score: bool = False  # FULL
    cap: int = CAP
    similarity: dict[str, float] = field(default_factory=dict)  # function id -> query cosine
    step2_order: str = STEP2_ORDER

    @property
    def triggered(self) -> bool:
        """The one trigger (A0): floors run, a measured hit, picked files or FULL. A change that
        triggers nothing picks nothing, a query alone included."""
        return bool(
            self.run_floors or self.function_hits or self.file_hits or self.files or self.by_score
        )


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
    def __init__(self, cap: int):
        self.cap, self.picks, self.seen = cap, [], set()
        self.counts = dict.fromkeys(STEPS, 0)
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


def _file_key(function: str) -> str:
    return classify.file_of(function)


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
    level (``f``) before file level (``F``), each in ``inp.step2_order``. ``rank`` picks from it
    and the replay reads it for a target's rank."""
    candidates = {i for items in inp.functions.values() for i in items}
    fn = {i: n for i, n in inp.function_hits.items() if i in candidates}
    fl = {i: n for i, n in inp.file_hits.items() if i in candidates and i not in fn}
    by_query = inp.step2_order == "query" and bool(inp.similarity)

    def key(level: dict[str, int], i: str) -> tuple:
        base = classify.base_of(i)
        rest = (
            -level[i],
            -inp.scores.get(base, 0),
            -inp.churn.get(base, 0),
            inp.seconds.get(i, inp.default_seconds),
            i,
        )
        return (-round(inp.similarity.get(base, 0.0), 6), *rest) if by_query else rest

    out: list[tuple[str, str, int]] = []
    for level, mark in ((fn, "f"), (fl, "F")):
        out.extend((i, mark, level[i]) for i in sorted(level, key=lambda i: key(level, i)))
    return out


def _sim(inp: Inputs, function: str) -> float:
    return inp.similarity.get(function, 0.0)


def _query_order(inp: Inputs, groups: dict[str, list[str]]) -> tuple[list[str], dict[str, int]]:
    """Order each file's functions by similarity (ties: id) and the files by their best
    function's similarity (ties: path); returns the file order and each file's 1-based rank."""
    for queue in groups.values():
        queue.sort(key=lambda f: (-round(_sim(inp, f), 6), f))
    order = sorted(groups, key=lambda p: (-round(_sim(inp, groups[p][0]), 6), p))
    return order, {p: n for n, p in enumerate(order, 1)}


def rank(inp: Inputs, warnings: list[str] | None = None) -> tuple[list[Pick], dict[str, int]]:
    """The picks in order with their reasons, and the item count per step (DD7, DD8). A group
    skipped for want of slots (a floor's included) is appended to *warnings*."""
    fill = _Filler(inp.cap)
    score = lambda f: inp.scores.get(f, 0)  # noqa: E731
    seconds = lambda i: inp.seconds.get(i, inp.default_seconds)  # noqa: E731
    by_query = bool(inp.similarity)

    if inp.run_floors:  # 1. floors
        for kind, name, items in inp.floors:
            prefix = FLOOR_AREA if kind == "area" else FLOOR_SECURITY
            fill.add(STEP_FLOOR, prefix + name, items)

    show_sim = inp.step2_order == "query" and by_query  # 2. measured hits
    for item, mark, n in step2_items(inp):
        if fill.full:
            break
        base = classify.base_of(item)
        sim = f"/{_sim(inp, base):.2f}" if show_sim else ""
        fill.add(STEP_CHANGE, f"{CHANGE}{score(base)}/{n}{mark}{sim}", [item])

    def unpicked(function: str) -> bool:
        return not any(i in fill.seen for i in inp.functions.get(function, ()))

    for function in inp.edited:  # 3a. the functions a changed test file edits, then the rest
        if function in inp.functions and unpicked(function) and not fill.full:
            items = testfiles.floor_items(inp.functions[function], None)
            fill.add(STEP_INFILE, f"{IN_FILE}edited", items)
    picked_files = set(inp.files)
    queues: dict[str, list[str]] = {}
    for function in inp.functions:
        if _file_key(function) in picked_files and (not by_query or unpicked(function)):
            queues.setdefault(_file_key(function), []).append(function)

    def fkey(function: str) -> tuple:
        rep = testfiles.floor_items(inp.functions[function], None)
        return (-score(function), sum(seconds(i) for i in rep), function)

    if by_query:  # files by their best remaining function, fixed before the first pass
        file_order, file_rank = _query_order(inp, queues)
    else:
        for queue in queues.values():
            queue.sort(key=fkey)
        file_order = sorted(queues, key=lambda p: (fkey(queues[p][0]), p))
        file_rank = {}
    while any(queues.values()) and not fill.full:
        for path in file_order:
            batch, queues[path] = queues[path][:INFILE_PER_FILE], queues[path][INFILE_PER_FILE:]
            for function in batch:
                if unpicked(function) and not fill.full:
                    items = testfiles.floor_items(inp.functions[function], None)
                    why = f"{file_rank[path]}/{_sim(inp, function):.2f}" if by_query else "score"
                    fill.add(STEP_INFILE, f"{IN_FILE}{why}", items)

    if by_query and inp.triggered:  # 3b. the query's best functions in any file
        remaining: dict[str, list[str]] = {}
        for function in inp.functions:
            if unpicked(function):
                remaining.setdefault(_file_key(function), []).append(function)
        order, file_rank = _query_order(inp, remaining)
        for path in order:
            for function in remaining[path][:QUERY_PER_FILE]:
                if fill.full or fill.counts[STEP_QUERY] >= QUERY_MAX_ITEMS:
                    break
                items = testfiles.floor_items(inp.functions[function], None)
                fill.add(
                    STEP_QUERY,
                    f"{QUERY}{file_rank[path]}/{_sim(inp, function):.2f}",
                    items,
                    limit=QUERY_MAX_ITEMS,
                )

    if inp.by_score:  # 5. positive scores, FULL only
        for function in sorted(
            (f for f in inp.functions if score(f) > 0), key=lambda f: (-score(f), f)
        ):
            if fill.full:
                break
            have = inp.functions[function]
            caught = [i for i in inp.catch_items.get(function, []) if i in have]
            if not caught:
                caught = testfiles.floor_items(have, None)
            items = set(caught)
            items.update(t for t in (_twin(i, inp.engines) for i in caught) if t in have)
            fill.add(STEP_SCORE, f"{SCORE}{score(function)}", sorted(items))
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


def edited_functions(repo: Path, change: diff.Change, picked: list[str]) -> list[str]:
    """The test functions the changed browser test files in *picked* edit: a hunk's new-side
    range (a pure deletion counts as the point ``new_start``) inside a function's span; every
    function of a new file."""
    sources = testfiles.Sources(repo, change.new_rev)
    wanted = set(picked)
    out: list[str] = []
    for fc in change.files:
        if (
            fc.path not in wanted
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
) -> list[tuple[str, str, list[str]]]:
    """The floor's groups in ``AREAS`` then ``SECURITY`` order: one per mark, its items under
    the gate engines (its ``cases``, else the first under each engine)."""
    entries = testfiles.floor_entries(_read(repo, testfiles.FLOOR_ENTRIES_PATH))
    order = {(k, n): i for k, names in entries.items() for i, n in enumerate(names)}
    kinds = list(entries)
    found: list[tuple[tuple, str, str, list[str]]] = []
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
    return [(kind, name, items) for _k, kind, name, items in sorted(found, key=lambda t: t[0])]


def _read(repo: Path, path: str) -> str:
    try:
        return (repo / path).read_text(encoding="utf-8")
    except OSError:
        return ""


# -- the stage -------------------------------------------------------------------------------


def _similarities(
    repo: Path,
    directory: Path | None,
    out: Capped,
    inp: Inputs,
    result: catalog.SyncResult,
    fresh: freshness.Result | None,
    records: list[dict],
) -> None:
    """Rank every collected record by the query once, through a ``search.Session`` built from
    what ``run`` already holds (no second sync or annotate). Any failure leaves no similarities
    and a warning: the no-query order everywhere, never a crash (DD8)."""
    try:
        from scripts.test_history import search  # numpy and the model: only when a query ranks

        resolved = directory or (store.store_dir(repo=repo) if catalog.history_on() else None)
        session = search.Session(
            repo, directory, prepared=search.Prepared(result, fresh, resolved, records)
        )
        inp.similarity = {rec["test"]: sim for rec, sim in session.rank(out.query)}
    except Exception as exc:
        inp.similarity = {}
        out.warnings.append(f"query ranking unavailable: {exc}; using the no-query order")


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
    step2_order: str | None = None,
    floors: bool = True,
    leak_added: bool = False,
) -> Capped:
    """Pick at most *cap* items for *sel* (computed for *change*). *base* is the freshness base
    (default the selection's), *new_rev* goes to the resolver, *cutoff* bounds the scores and
    churn (an ISO time), *files* restricts the resolver's files. Raises ``CapError`` when the
    catalog sync's collect fails; a resolver error is a warning, never a crash.

    Seams for the replay (the gate sets none): *step2_order* (``hits`` or ``query``, default
    ``STEP2_ORDER``), ``floors=False`` (step 1 skipped, so its slots go to the others) and
    *leak_added* (the resolver's sensitivity rule)."""
    t0 = time.monotonic()
    repo = Path(repo)
    out = Capped(cap=cap, query=sanitize_query(query), full=sel.full, full_reason=sel.reason)
    out.engines = gate_engines(sel, engines)
    out.warnings.extend(sel.warnings)
    if not catalog.history_on():
        out.warnings.append(HISTORY_OFF_WARNING)
    result = catalog.sync(repo, directory)
    cat = result.catalog
    records = catalog.collected_records(cat)
    if result.collect_error or not records:
        raise CapError(result.collect_error or "the test catalog has no collected tests")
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
        step2_order=step2_order or STEP2_ORDER,
    )
    if inp.run_floors:
        inp.floors = _floors(repo, records, functions, out.warnings)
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
    if sel.files:
        inp.edited = [f for f in edited_functions(repo, change, list(sel.files)) if f in functions]
        if not out.query:
            out.warnings.append(NO_QUERY_WARNING)
    if inp.triggered:
        if out.query:
            _similarities(repo, directory, out, inp, result, fresh, records)
        universe = catalog.universe_of(cat)
        rows = report.scores(
            repo, directory, universe=universe, aliases=result.aliases, until=cutoff
        )
        inp.scores = {f: r["score"] for f, r in rows.items()}
        inp.churn = {f: r["churn"] for f, r in rows.items()}
        inp.catch_items = {f: r["catch_items"] for f, r in rows.items()}
    out.picks, out.counts = rank(inp, out.warnings)
    out.step2 = step2_items(inp)
    out.step2_functions = sum(1 for _i, mark, _n in out.step2 if mark == "f")
    out.step2_files = len(out.step2) - out.step2_functions
    out.children, out.child_seconds = split_children(
        out.items, inp.seconds, default_seconds, CHILDREN
    )
    out.seconds = round(time.monotonic() - t0, 2)
    return out
