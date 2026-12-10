"""Line resolution: which recorded tests ran the code a change touches (M39 F1 L2, DD1).

``Usage`` indexes a map. ``Resolver`` turns a changed measured file (hunks with old-side lines)
into a ``Resolution``: ``(reason, test ids)`` items, plus reasons that select smoke only
(a function no recorded test ran, or a pure addition of definitions). Test ids are indexes into
the map's ``tests``.
"""

from __future__ import annotations

import ast
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

from scripts.test_map import diff, imports, static_js, tuning
from scripts.test_map.rules import glob_match

_JS_DEF_KINDS = frozenset(
    {"function_declaration", "generator_function_declaration", "class_declaration", "comment"}
)


@dataclass
class Resolution:
    items: list[tuple[str, set[int]]] = field(default_factory=list)
    smoke_reasons: list[str] = field(default_factory=list)

    def add(self, reason: str, users: set[int]) -> None:
        if users:
            self.items.append((f"{reason} ({len(users)} tests)", users))
        else:
            self.smoke_reasons.append(f"{reason} (0 tests: no recorded test ran it)")


@dataclass(frozen=True)
class Unit:
    key: tuple
    label: str
    users: frozenset[int]


@dataclass(frozen=True)
class Span:
    start: int  # first decorator line, else the def line
    body: int
    end: int
    name: str


def py_spans(src: str) -> list[Span] | None:
    """Every function span of a module (``None`` when it does not parse)."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return None
    spans: list[Span] = []

    def visit(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                start = min([child.lineno, *(d.lineno for d in child.decorator_list)])
                name = prefix + child.name
                spans.append(
                    Span(start, child.body[0].lineno, child.end_lineno or child.lineno, name)
                )
                visit(child, name + ".")
            elif isinstance(child, ast.ClassDef):
                visit(child, prefix + child.name + ".")
            else:
                visit(child, prefix)

    visit(tree, "")
    return spans


class Usage:
    """Read-side index over a loaded map."""

    def __init__(self, data: dict):
        self.data = data
        self.tests: list[str] = data["tests"]
        self.py_fid = {p: i for i, p in enumerate(data["python_files"])}
        self.js_scripts: dict[str, list] = data["js_scripts"]
        self._by_file: dict[int, dict[int, list]] | None = None

    def measured(self, path: str) -> bool:
        return path in self.py_fid or path in self.js_scripts

    def _index(self) -> dict[int, dict[int, list]]:
        if self._by_file is None:
            idx: dict[int, dict[int, list]] = {}
            for tid, files in self.data["python"].items():
                for fid, ranges in files.items():
                    idx.setdefault(int(fid), {})[int(tid)] = ranges
            self._by_file = idx
        return self._by_file

    def py_all(self, path: str) -> set[int]:
        return set(self._index().get(self.py_fid.get(path, -1), {}))

    def py_range(self, path: str, lo: int, hi: int) -> set[int]:
        users = self._index().get(self.py_fid.get(path, -1), {})
        return {
            tid
            for tid, ranges in users.items()
            if any(first <= hi and last >= lo for first, last in ranges)
        }

    def py_glob(self, pattern: str) -> set[int]:
        out: set[int] = set()
        for path in self.py_fid:
            if glob_match(pattern, path):
                out |= self.py_all(path)
        return out

    def js_entries(self, path: str) -> list:
        return self.js_scripts.get(path, [])

    def js_top_index(self, path: str) -> int | None:
        entries = self.js_entries(path)
        if not entries:
            return None
        return min(range(len(entries)), key=lambda i: (entries[i][0], -entries[i][1], i))

    def js_functions(self, path: str) -> set[int]:
        """Test ids that ran any function of the script (the top level excluded)."""
        top = self.js_top_index(path)
        out: set[int] = set()
        for i, entry in enumerate(self.js_entries(path)):
            if i != top:
                out.update(entry[2])
        return out

    def js_glob_functions(self, pattern: str, exclude: str = "") -> set[int]:
        out: set[int] = set()
        for path in self.js_scripts:
            if path != exclude and glob_match(pattern, path):
                out |= self.js_functions(path)
        return out

    def js_top_in_dir(self, directory: str, exclude: str = "") -> set[int]:
        """Test ids that ran the top level of any script directly in ``directory``."""
        out: set[int] = set()
        for path in self.js_scripts:
            if path == exclude or path.rpartition("/")[0] != directory:
                continue
            top = self.js_top_index(path)
            if top is not None:
                out.update(self.js_entries(path)[top][2])
        return out

    def js_everything(self, path: str) -> set[int]:
        return {t for entry in self.js_entries(path) for t in entry[2]}


class _PyModel:
    def __init__(self, usage: Usage, path: str, spans: list[Span]):
        self.usage, self.path, self.spans = usage, path, spans

    def inner(self, a: int, b: int) -> Unit | None:
        best = None
        for s in self.spans:
            if (
                s.start <= min(a, b)
                and max(a, b) <= s.end
                and (best is None or s.end - s.start < best.end - best.start)
            ):
                best = s
        if best is None:
            return None
        users = frozenset(self.usage.py_range(self.path, best.body, best.end))
        return Unit(("py", best.start), best.name, users)

    def module_unit(self) -> Unit:
        return Unit(("py", "module"), "module level", frozenset(self.usage.py_all(self.path)))

    def only_defs(self, added: tuple[str, ...]) -> bool:
        try:
            tree = ast.parse(textwrap.dedent("\n".join(added)))
        except SyntaxError:
            return False
        return all(
            isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) for n in tree.body
        )


class _JsModel:
    def __init__(self, usage: Usage, path: str):
        self.usage, self.path = usage, path
        self.entries = usage.js_entries(path)
        self.top = usage.js_top_index(path)

    def inner(self, a: int, b: int) -> Unit | None:
        best = None
        for i, (s, e, _ids) in enumerate(self.entries):
            if (
                i != self.top
                and s <= min(a, b)
                and max(a, b) <= e
                and (best is None or e - s < self.entries[best][1] - self.entries[best][0])
            ):
                best = i
        if best is None:
            return None
        s, e, ids = self.entries[best]
        return Unit(("js", s, e), f"function at lines {s}-{e}", frozenset(ids))

    def module_unit(self) -> Unit:
        ids = self.entries[self.top][2] if self.top is not None else []
        return Unit(("js", "top"), "top level", frozenset(ids))

    def only_defs(self, added: tuple[str, ...]) -> bool:
        kinds = static_js.top_level_kinds("\n".join(added))
        return kinds is not None and all(k in _JS_DEF_KINDS for k in kinds)


class Resolver:
    def __init__(
        self,
        repo: Path,
        usage: Usage,
        map_commit: str,
        base: str,
        in_history: bool,
        new_rev: str | None = None,
        end_rev: str | None = None,
    ):
        """``new_rev`` set: the map's commit is the change's end revision or a descendant (a
        backtest). The change itself lies inside ``base..map``, so its own lines would all
        read as "changed since the map"; instead its new-side lines are translated from
        ``new_rev`` to the map, which is what the map would have recorded had it been built on
        the post-change code. ``end_rev`` is the change's own end revision (``None``: the
        working tree), which the import-only test reads next to the base."""
        self.repo, self.usage = repo, usage
        self.map_commit, self.base, self.in_history = map_commit, base, in_history
        self.new_rev, self.end_rev = new_rev, end_rev
        # Backtest counters: changed lines of modified measured files, and how many of them
        # were selected at file level because they could not be resolved to a function.
        self.measured_lines = 0
        self.fallback_lines = 0

    def file_level(self, path: str, why: str) -> Resolution:
        users = (
            self.usage.py_all(path)
            if path in self.usage.py_fid
            else (self.usage.js_everything(path))
        )
        res = Resolution()
        res.add(f"{path} -> {why}", set(users))
        return res

    def deleted(self, path: str) -> Resolution:
        return self.file_level(path, "deleted file, every test that ran it")

    def _model(self, path: str):
        if path in self.usage.py_fid:
            src = diff.git(self.repo, "show", f"{self.map_commit}:{path}", check=False)
            spans = py_spans(src) if src else None
            return None if spans is None else _PyModel(self.usage, path, spans)
        if self.usage.js_entries(path):
            return _JsModel(self.usage, path)
        return None

    def _drop_import_hunks(self, path: str, hunks: list[diff.Hunk], res: Resolution):
        """Hunks that are not import-only; import-only ones add a smoke reason to ``res``."""
        if not tuning.enabled(tuning.IMPORTS) or not path.endswith(".py"):
            return hunks
        old = diff.git(self.repo, "show", f"{self.base}:{path}", check=False)
        if self.end_rev is None:
            try:
                new = (self.repo / path).read_text(encoding="utf-8", errors="replace")
            except OSError:
                return hunks
        else:
            new = diff.git(self.repo, "show", f"{self.end_rev}:{path}", check=False)
        if not old or not new:
            return hunks
        rest = []
        for h in hunks:
            if imports.import_only(path, old, new, h):
                res.smoke_reasons.append(
                    f"{path}:{h.new_start if h.new_count else h.old_start} -> "
                    "module-level import bindings only (floor)"
                )
            else:
                rest.append(h)
        return rest

    def modified(self, path: str, hunks: list[diff.Hunk]) -> Resolution:
        new_side = self.new_rev is not None

        def span(h: diff.Hunk) -> tuple[int, int]:
            return (h.new_start, h.new_count) if new_side else (h.old_start, h.old_count)

        self.measured_lines += sum(max(span(h)[1], 1) for h in hunks)
        res, seen = Resolution(), set()
        hunks = self._drop_import_hunks(path, hunks, res)
        if not hunks:
            return res
        spans = [span(h) for h in hunks]
        total = sum(max(count, 1) for _start, count in spans)
        if not self.in_history:
            self.fallback_lines += total
            return self.file_level(path, "map commit not in local history, file level")
        model = self._model(path)
        if model is None:
            self.fallback_lines += total
            return self.file_level(path, "no usable function map, file level")
        anchor = self.new_rev if new_side else self.base
        shift = diff.Shift.between(self.repo, anchor, self.map_commit, path)

        def unit(u: Unit, line: int) -> None:
            if u.key not in seen:
                seen.add(u.key)
                res.add(f"{path}:{line} -> {u.label}", set(u.users))

        fell = 0
        for h, (start, count) in zip(hunks, spans, strict=True):
            if count == 0:
                fell += self._insertion(path, h, start, model, shift, res, unit, new_side)
                continue
            for line in range(start, start + count):
                mapped = shift.translate(line)
                if mapped is None:
                    self.fallback_lines += total - fell
                    return self.file_level(path, f"line {line} changed since the map, file level")
                u = model.inner(mapped, mapped)
                unit(u if u is not None else model.module_unit(), line)
        self.fallback_lines += fell
        return res

    def _insertion(self, path, h, a, model, shift, res, unit, deletion=False) -> int:
        """Resolve a pure insertion after line ``a`` (in new-side mode, a pure deletion: the
        deleted code is not in the map, so a boundary deletion is module level, never smoke).
        Returns 1 when it fell back to file level, else 0."""
        b = a + 1
        ta = shift.translate(a) if a >= 1 else 0
        tb = shift.translate(b)
        if ta is None or tb is None:
            unit_file = self.file_level(path, f"line {a} changed since the map, file level")
            res.items.extend(unit_file.items)
            res.smoke_reasons.extend(unit_file.smoke_reasons)
            return 1
        u = model.inner(ta, tb) if a >= 1 else None
        if u is not None:
            unit(u, a)
        elif not deletion and model.only_defs(h.added):
            res.smoke_reasons.append(
                f"{path}:{a} -> adds only new definitions (no recorded test ran them)"
            )
        else:
            unit(model.module_unit(), a)
        return 0
