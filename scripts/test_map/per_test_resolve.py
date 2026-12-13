"""Which recorded tests ran the code a change touches, from the per-test store (M40 F3 DD3).

``store_usage`` shapes the per-test store (``per-test.json.gz``, one record per test item) as the
map ``Usage`` the line resolver reads; ``resolve`` runs the unchanged ``usage.Resolver`` over a
change and returns ``Hits``: per test **item id**, how many distinct changed units it ran at
function level and at file level.

This models measured Python and static JavaScript only. Rule-claimed paths (CSS, other static
assets, the harness) are the selector's business, so ``Hits`` is not a stand-in for a whole
selection. Nothing in this package imports ``scripts.test_history`` at module level (a guard test
pins it): the history tooling calls in, not the other way round.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.test_map import diff, per_test, rules, select, store
from scripts.test_map.usage import Resolution, Resolver, Usage

PASSED = "passed"
FUNCTION = "function"
FILE = "file"
_AUTO: Any = object()


# ── the adapter ──────────────────────────────────────────────────────────────


def store_usage(path: Path) -> tuple[Usage, dict[str, Any]]:
    """``(Usage, header)`` built from the per-test store at *path*.

    ``Usage.tests`` holds the item ids of the ``passed`` records (the ones freshness counts), and
    every user is an index into it. Python ranges are line pairs per file index, converted from
    the store's flat global ids. JS entries follow ``js_ids`` order, **every span with an entry
    even when no test ran it**: the floor strips a script's top-level span from every record, and
    dropping the empty entry would make a real function read as the top level."""
    header = per_test.read_header(path)
    py_files: list[str] = header.get("py_files") or []
    py_base: list[int] = header.get("py_base") or []
    js_ids: list[list] = header.get("js_ids") or []
    tests: list[str] = []
    python: dict[int, dict[int, list[list[int]]]] = {}
    js_users: list[list[int]] = [[] for _ in js_ids]
    for rec in per_test.iter_tests(path):
        if rec.get("out") != PASSED:
            continue
        index = len(tests)
        tests.append(rec["id"])
        files: dict[int, list[list[int]]] = {}
        flat = rec.get("py") or []
        for k in range(0, len(flat) - 1, 2):
            first, last = flat[k], flat[k + 1]
            i = bisect_right(py_base, first) - 1
            if i >= 0:
                files.setdefault(i, []).append([first - py_base[i], last - py_base[i]])
        if files:
            python[index] = files
        for js_index in per_test.from_flat_ranges(rec.get("js") or []):
            if 0 <= js_index < len(js_users):
                js_users[js_index].append(index)
    js_scripts: dict[str, list] = {}
    for (script, first, last), users in zip(js_ids, js_users, strict=True):
        js_scripts.setdefault(script, []).append([first, last, users])
    data = {
        "tests": tests,
        "python_files": py_files,
        "python": python,
        "js_scripts": js_scripts,
    }
    return Usage(data), header


# ── the resolver ─────────────────────────────────────────────────────────────


@dataclass
class Hits:
    """What a change hits. ``function`` and ``file`` map a test item id to the number of distinct
    changed units (function units, or files at file level) whose users include the item."""

    function: dict[str, int] = field(default_factory=dict)
    file: dict[str, int] = field(default_factory=dict)
    units: list[tuple[str, str, int]] = field(default_factory=list)  # (label, level, n items)
    # test item id -> the user count of every resolution entry (unit) it hits, either level
    breadths: dict[str, list[int]] = field(default_factory=dict)
    store_commit: str | None = None
    base: str | None = None
    new_rev: str | None = None
    measured_lines: int = 0
    fallback_lines: int = 0
    fallback_paths: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)
    unmeasured: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    error: str | None = None


class _Recording(Resolver):
    """A ``Resolver`` that remembers which resolution entries came from ``file_level``, so a
    ``Resolution`` that mixes function-level and file-level units of one file (``_insertion``
    appends a file-level entry to one) is told apart per entry, not per path."""

    def __init__(self, *args: Any, **kw: Any):
        super().__init__(*args, **kw)
        self.file_level_reasons: set[str] = set()

    def file_level(self, path: str, why: str) -> Resolution:
        res = super().file_level(path, why)
        self.file_level_reasons.update(reason for reason, _ in res.items)
        return res


def _common_dir(repo: Path) -> Path:
    out = diff.git(repo, "rev-parse", "--git-common-dir").strip()
    path = Path(out)
    return (path if path.is_absolute() else repo / path).resolve()


def resolve(
    repo: Path,
    change: diff.Change,
    *,
    store_path: Path | None = None,
    new_rev: Any = _AUTO,
    files: list[diff.FileChange] | None = None,
    leak_added: bool = False,
) -> Hits:
    """The tests' hits for *change* (all of its files, or *files*, so a caller can apply
    source-only). Never raises: any failure comes back as ``Hits.error``.

    *new_rev* defaults as ``select._select`` decides it: the change's own end revision when the
    store commit is that revision or a descendant (the line numbers are then translated from it),
    else ``None``. An explicit value bypasses that check on purpose: the replay (DD14) resolves a
    historical range against today's store, whose commit is neither an ancestor nor a descendant
    of the range's end, and the caller says which revision's lines the hunks name.

    *leak_added* (the replay's sensitivity row, never the gate): an added file the store measures
    is resolved at file level instead of being listed in ``Hits.added``. The store recorded it
    after the failure, so this leaks the answer."""
    hits = Hits(base=change.base)
    try:
        return _resolve(repo, change, store_path, new_rev, files, hits, leak_added)
    except Exception as exc:
        hits.function, hits.file, hits.units, hits.breadths = {}, {}, [], {}
        hits.error = f"{type(exc).__name__}: {exc}"
        return hits


def _resolve(
    repo: Path,
    change: diff.Change,
    store_path: Path | None,
    new_rev: Any,
    files: list[diff.FileChange] | None,
    hits: Hits,
    leak_added: bool = False,
) -> Hits:
    if change.full_reason:
        hits.notes.append(f"no change to resolve: {change.full_reason}")
        return hits
    path = store_path or store.per_test_path(_common_dir(repo))
    data, header = store_usage(path)
    commit = header["commit"]
    hits.store_commit = commit
    in_history = diff.commit_exists(repo, commit)
    if new_rev is _AUTO:
        new_rev = (
            change.new_rev
            if in_history and select._descends(repo, change.new_rev, commit)
            else None
        )
    hits.new_rev = new_rev
    resolver = _Recording(repo, data, commit, change.base, in_history, new_rev, change.new_rev)
    function: dict[int, int] = {}
    level_file: dict[int, int] = {}
    breadths: dict[int, list[int]] = {}
    for fc in files if files is not None else change.files:
        if not rules.is_measured_kind(fc.path):
            continue
        if fc.status == "A" and not (leak_added and data.measured(fc.path)):
            hits.added.append(fc.path)
            continue
        if not data.measured(fc.path):
            hits.unmeasured.append(fc.path)
            continue
        if fc.status == "A":  # leak_added: the store recorded this file after the failure
            res = resolver.file_level(fc.path, "added file (leaks)")
        elif fc.status == "D":
            res = resolver.deleted(fc.path)
        else:
            fell = resolver.fallback_lines
            res = resolver.modified(fc.path, diff.file_hunks(repo, change, fc.path))
            if resolver.fallback_lines > fell:
                hits.fallback_paths.append(fc.path)
        hits.notes.extend(res.smoke_reasons)
        for reason, users in res.items:
            at_file = reason in resolver.file_level_reasons
            counts = level_file if at_file else function
            for user in users:
                counts[user] = counts.get(user, 0) + 1
                breadths.setdefault(user, []).append(len(users))
            hits.units.append((reason, FILE if at_file else FUNCTION, len(users)))
    hits.function = {data.tests[i]: n for i, n in sorted(function.items())}
    hits.file = {data.tests[i]: n for i, n in sorted(level_file.items())}
    hits.breadths = {data.tests[i]: b for i, b in sorted(breadths.items())}
    hits.measured_lines = resolver.measured_lines
    hits.fallback_lines = resolver.fallback_lines
    return hits
