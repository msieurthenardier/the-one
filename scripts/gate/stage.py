"""The gate's I/O stage (sortie 32 DD1 to DD6, DD9, DD12): the change, the catalog, doodlebug.

``run`` computes the change, decides the triggers (``scripts.gate.paths``), and, when something
can change a browser test's outcome, syncs the test catalog, resolves the floor, the edited
functions and doodlebug's ranking into catalog items, hands them to the pure rule
(``scripts.gate.rule``) and splits the picks into three children. It reads no test map and no
per-test store. A catalog or git failure raises; ``scripts.gate.__main__`` turns that into an
``error`` and a non-zero exit, so the gate takes the floor fallback.

Helpers copied from the retired cap stage (``scripts.test_history.cap``): ``_test_spans``,
``edited_functions``, ``_floors``, ``_passage_functions``, ``split_children``,
``sanitize_query``, ``collected_count_warning``.
"""

from __future__ import annotations

import ast
import os
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.gate import diff, harness, paths, picker, rule, testfiles
from scripts.test_history import catalog, common, record

CAP = rule.CAP
CHILDREN = 3
HISTORY_OFF_WARNING = (
    "THE_ONE_TEST_HISTORY=0: the gate builds the catalog in memory (rebuilt, not kept)"
)
NO_CHANGE = "no browser-relevant change"
_BROWSER_TEST = "tests/browser/test_*.py"


@dataclass
class Outcome:
    """What ``run`` decided, for ``scripts.gate.render``."""

    cap: int = CAP
    query: str = ""
    engines: list[str] = field(default_factory=lambda: ["chromium"])
    engines_why: str = ""
    result: rule.RuleResult = field(default_factory=rule.RuleResult)
    children: list[list[str]] = field(default_factory=lambda: [[] for _ in range(CHILDREN)])
    child_seconds: list[float] = field(default_factory=lambda: [0.0] * CHILDREN)
    picker: dict = field(default_factory=dict)
    ranked_line: str = ""
    ranked_files: int = 0  # files doodlebug ranked that have collected functions
    warnings: list[str] = field(default_factory=list)


def sanitize_query(query: str | None) -> str:
    """CR, LF and tabs become spaces, then stripped and cut to ``record.QUERY_MAX``."""
    text = (query or "").replace("\r", " ").replace("\n", " ").replace("\t", " ")
    return text.strip()[: record.QUERY_MAX]


def collected_count_warning(result: catalog.SyncResult) -> str | None:
    """The warning for a collect that found fewer browser items than the catalog it replaced;
    None on a first catalog, an unchanged or higher count, or when no collect ran."""
    before, after = result.items_before, result.items_after
    if before is None or after is None or after >= before:
        return None
    return (
        f"collected browser items fell from {before} to {after} since the last catalog: "
        "tests may be skipped or deselected"
    )


def engines_for(changed: list[str], not_computable: str) -> tuple[list[str], str]:
    """The gate engines and, for both, why: the path rules' answer when it asks for both, else
    the caller's ``THE_ONE_TEST_ENGINES`` (unset or unusable: both), in canonical order."""
    asked, why = paths.gate_engines(changed, not_computable)
    raw = asked
    if not raw:
        env = os.environ.get("THE_ONE_TEST_ENGINES")
        raw = [p.strip() for p in env.split(",")] if env is not None else list(paths.BOTH_ENGINES)
    picked = [e for e in paths.BOTH_ENGINES if e in raw]
    return picked or list(paths.BOTH_ENGINES), why if asked else ""


def split_children(
    items: list[str], seconds: dict[str, float], default: float, n: int = CHILDREN
) -> tuple[list[list[str]], list[float]]:
    """Group *items* by file, place file groups longest-first onto the lightest of *n* children;
    each file stays in one child, ties break by path."""
    by_file: dict[str, list[str]] = {}
    for item in items:
        by_file.setdefault(rule.file_of(item), []).append(item)
    weight = {p: sum(seconds.get(i, default) for i in its) for p, its in by_file.items()}
    groups: list[list[str]] = [[] for _ in range(n)]
    loads = [0.0] * n
    for path in sorted(by_file, key=lambda p: (-weight[p], p)):
        k = loads.index(min(loads))
        groups[k].extend(by_file[path])
        loads[k] += weight[path]
    return groups, [round(x, 1) for x in loads]


def _read(repo: Path, path: str) -> str:
    try:
        return (repo / path).read_text(encoding="utf-8")
    except OSError:
        return ""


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
    function of a new file; nothing from a deleted file."""
    sources = testfiles.Sources(repo, change.new_rev)
    wanted = set(picked)
    out: list[str] = []
    for fc in change.files:
        if (
            fc.path not in wanted
            or not harness.glob_match(_BROWSER_TEST, fc.path)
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
    files = sorted({r["file"] for r in records if "floor" in (r.get("marks") or [])})
    for path in files:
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


def _passage_functions(
    repo: Path, rev: str | None, ranking: picker.Ranking, functions: dict[str, list[str]]
) -> dict[str, str]:
    """File -> the collected test function whose span holds the file's passage, read from the
    source at the ranked revision (``None``: the working tree). A passage outside every test
    function gives no entry. Only line numbers are read."""
    sources = testfiles.Sources(repo, rev)
    out: dict[str, str] = {}
    for path, (first, last) in ranking.spans.items():
        for tail, lo, hi in _test_spans(sources.read(path)):
            if lo <= first and last <= hi and f"{path}::{tail}" in functions:
                out[path] = f"{path}::{tail}"
                break
    return out


def ranked_line(ranking: picker.Ranking | None, why_none: str) -> str:
    """The ``ranked:`` line's text after ``ranked: ``."""
    if ranking is None:
        return f"none ({why_none})"
    if ranking.ok:
        return (
            f"doodlebug {ranking.version} ({ranking.mode}), {len(ranking.paths)} files ranked, "
            f"{ranking.without_vectors} without vectors"
        )
    if ranking.reason == "dbug not found":
        return "none (doodlebug not installed)"
    return f"none (doodlebug failed: {ranking.reason})"


def run(repo: Path, *, cap: int = CAP, query: str | None = None, range_spec: str | None = None):
    """The gate's selection for the change; see the module docstring. Raises on a malformed
    range, a git failure, or a catalog that cannot be built."""
    repo = Path(repo)
    out = Outcome(cap=cap, query=sanitize_query(query))
    change = diff.compute_change(repo, range_spec)
    not_computable = change.full_reason or ""
    changed = [f.path for f in change.files]
    out.engines, out.engines_why = engines_for(changed, not_computable)
    if not_computable:
        out.warnings.append(f"change not computable ({not_computable}): floor and both engines")
    relevant = bool(not_computable) or paths.ranked_runs(changed)
    if not relevant:  # nothing can change a browser test's outcome: stop before the catalog
        out.picker = picker.picker_info("none", reason=NO_CHANGE)
        out.ranked_line = ranked_line(None, NO_CHANGE)
        return out
    run_floors = bool(not_computable) or paths.floor_runs(changed)
    if not catalog.history_on():
        out.warnings.append(HISTORY_OFF_WARNING)
    result = catalog.sync(repo)
    records = catalog.collected_records(result.catalog)
    if result.collect_error or not records:
        raise RuntimeError(result.collect_error or "the test catalog has no collected tests")
    if (fell := collected_count_warning(result)) is not None:
        out.warnings.append(fell)
    gate = tuple(out.engines)
    functions: dict[str, list[str]] = {}
    for rec in records:
        items = [i for i in rec["items"] if common.engine_of(i) in (None, *gate)]
        if rec.get("lane") and items:
            functions[rec["test"]] = items
    candidates = {i for its in functions.values() for i in its}
    durations = record.read_durations()
    default = statistics.median(durations.values()) if durations else 1.0
    inp = rule.RuleInput(
        functions,
        engines=gate,
        run_floors=run_floors,
        seconds={i: durations[i] for i in candidates if i in durations},
        default_seconds=default,
        cap=cap,
    )
    if run_floors:
        inp.floors = _floors(repo, records, functions, out.warnings)
    if not not_computable:
        browser_tests = [p for p in changed if harness.glob_match(_BROWSER_TEST, p)]
        inp.edited = [f for f in edited_functions(repo, change, browser_tests) if f in functions]
    ranking: picker.Ranking | None = None
    if out.query:
        ranking = picker.rank_files(
            repo, out.query, change.new_rev, {rule.file_of(f) for f in functions}
        )
        if ranking.ok:
            inp.ranked_files = list(ranking.paths)
            try:
                inp.passage = _passage_functions(repo, change.new_rev, ranking, functions)
            except Exception:  # a passage is a hint; losing it never loses the ranking
                inp.passage = {}
    out.picker = (
        ranking.info() if ranking is not None else picker.picker_info("none", reason="no query")
    )
    out.ranked_line = ranked_line(ranking, "no query")
    out.ranked_files = len(ranking.paths) if ranking is not None and ranking.ok else 0
    out.result = rule.pick(inp)
    out.warnings.extend(out.result.warnings)
    out.children, out.child_seconds = split_children(out.result.items, inp.seconds, default)
    return out
