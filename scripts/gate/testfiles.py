"""Test-file facts the gate needs: the file universe, lanes, helper imports, floor marks.

Sources are read from the working tree, or from ``git show <rev>:<path>`` in range mode.
"""

from __future__ import annotations

import ast
import fnmatch
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from scripts.gate import diff
from scripts.gate.harness import glob_match


class Sources:
    """The repository's test sources at a revision (``None``: the working tree)."""

    def __init__(self, repo: Path, rev: str | None):
        self.repo, self.rev = repo, rev
        self._cache: dict[str, str] = {}
        self._paths: list[str] | None = None

    def paths(self) -> list[str]:
        """Every file under ``tests/`` at the revision."""
        if self._paths is None:
            if self.rev is None:
                found = [
                    p.relative_to(self.repo).as_posix()
                    for p in (self.repo / "tests").rglob("*")
                    if p.is_file()
                    and "__pycache__" not in p.parts
                    and "__snapshots__" not in p.parts
                ]
            else:
                out = diff.git(self.repo, "ls-tree", "-r", "-z", "--name-only", self.rev, "tests")
                found = [p for p in out.split("\0") if p]
            self._paths = sorted(found)
        return self._paths

    def read(self, path: str) -> str:
        if path not in self._cache:
            if self.rev is None:
                try:
                    text = (self.repo / path).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    text = ""
            else:
                text = diff.git(self.repo, "show", f"{self.rev}:{path}", check=False)
            self._cache[path] = text
        return self._cache[path]

    def browser_tests(self) -> list[str]:
        return [p for p in self.paths() if glob_match("tests/browser/test_*.py", p)]


class Lanes:
    """Canonical lanes and their files, from ``run-tests.sh --lane <lane> --list`` (cached)."""

    def __init__(self, repo: Path):
        self.repo = repo
        self._files: dict[str, list[str]] = {}
        self._names: list[str] | None = None

    def names(self) -> list[str]:
        if self._names is None:
            text = (self.repo / "scripts" / "run-tests.sh").read_text(encoding="utf-8")
            m = re.search(r"^CANON_LANES=\(([^)]*)\)", text, re.MULTILINE)
            if not m:
                raise RuntimeError("scripts/run-tests.sh has no CANON_LANES list")
            self._names = m.group(1).split()
        return self._names

    def expand(self, specs: list[str]) -> list[str]:
        out: list[str] = []
        for spec in specs:
            hits = fnmatch.filter(self.names(), spec)
            if not hits:
                raise RuntimeError(f"no lane matches {spec!r}")
            out.extend(h for h in hits if h not in out)
        return out

    def files(self, lane: str) -> list[str]:
        if lane not in self._files:
            env = {**os.environ}
            env.setdefault("PYTHON", sys.executable)
            done = subprocess.run(
                ["bash", "scripts/run-tests.sh", "--lane", lane, "--list"],
                cwd=self.repo,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            if done.returncode != 0:
                raise RuntimeError(f"run-tests.sh --lane {lane} --list failed: {done.stderr}")
            self._files[lane] = [ln.strip() for ln in done.stdout.splitlines() if ln.strip()]
        return self._files[lane]

    def lane_of(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for lane in self.names():
            for f in self.files(lane):
                out.setdefault(f, lane)
        return out


def _import_names(src: str) -> set[str]:
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.update(alias.name.split("."))
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                names.update(node.module.split("."))
            names.update(a.name for a in node.names)
    return names


def _helper_paths(sources: Sources) -> list[str]:
    out = []
    for p in sources.paths():
        if not p.endswith(".py"):
            continue
        in_browser = glob_match("tests/browser/*.py", p)
        top = glob_match("tests/_*.py", p)
        if (in_browser and not glob_match("tests/browser/test_*.py", p)) or top or _is_conftest(p):
            out.append(p)
    return out


def _is_conftest(path: str) -> bool:
    return Path(path).name == "conftest.py"


def importers(sources: Sources, changed: list[str]) -> dict[str, str]:
    """Browser test file -> reason, for files importing a changed helper (transitively).

    A ``conftest.py`` is imported by no test, but its fixtures reach every test in its directory
    tree; so a walk that arrives at one selects every browser test file under it.
    """
    helpers = _helper_paths(sources)
    stem = {h: Path(h).stem for h in helpers}
    browser = sources.browser_tests()
    candidates = [*helpers, *browser]
    imports = {p: _import_names(sources.read(p)) for p in candidates}
    reached: dict[str, str] = {}

    def reach_conftest(conftest: str, why: str) -> None:
        scope = Path(conftest).parent.as_posix()
        for t in browser:
            if t.startswith(f"{scope}/"):
                reached.setdefault(t, f"{why} (fixtures in {conftest})")

    frontier = [c for c in changed if c in stem]
    done = set(frontier)
    for c in frontier:
        if _is_conftest(c):
            reach_conftest(c, "conftest changed")
    while frontier:
        nxt: list[str] = []
        for h in frontier:
            for p in candidates:
                if p == h or stem[h] not in imports[p]:
                    continue
                if p in stem:
                    if p not in done:
                        done.add(p)
                        nxt.append(p)
                        if _is_conftest(p):
                            reach_conftest(p, f"imports {h}")
                else:
                    reached.setdefault(p, f"imports {h}")
        frontier = nxt
    return reached


def references(sources: Sources, terms: list[str], label: str) -> dict[str, str]:
    """Browser test files whose source (or whose helper's, transitively) contains a term."""
    helpers = _helper_paths(sources)
    hits = [p for p in helpers if any(t in sources.read(p) for t in terms)]
    out = importers(sources, hits)
    for p in hits:
        out.setdefault(p, label)
    for p in sources.browser_tests():
        if any(t in sources.read(p) for t in terms):
            out[p] = label
    return {p: why for p, why in out.items() if p in set(sources.browser_tests())}


def _is_test(node: ast.AST) -> bool:
    return isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test")


def tests_in_file(src: str) -> list[str]:
    """Node-id tails (``name`` or ``Class::name``) of every test in a file."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    out: list[str] = []
    for node in tree.body:
        if _is_test(node):
            out.append(node.name)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            out.extend(f"{node.name}::{n.name}" for n in node.body if _is_test(n))
    return out


@dataclass(frozen=True)
class FloorMark:
    """One ``@pytest.mark.floor(kind, name, cases=None)`` read from the AST."""

    id: str  # ``path::name`` or ``path::Class::name``, no parametrize brackets
    kind: str | None = None
    name: str | None = None
    cases: tuple[str, ...] | None = None  # case ids without the engine prefix; None: the default
    error: str | None = None  # set when the mark is not literal: nothing is guessed


_ENGINE_ITEM = re.compile(r"\[[^\]]*(chromium|webkit)")
_ENGINE_PREFIX = re.compile(r"^(?:chromium|webkit)(?:-|$)")


def function_of(item: str) -> str:
    """The function id of an item id: everything before its first ``[``."""
    return item.partition("[")[0]


def item_engine(item: str) -> str | None:
    """The engine an item id names (same rule as ``engine_of`` in the history package's
    ``common`` module, copied so the floor fallback imports nothing from that package)."""
    m = _ENGINE_ITEM.search(item)
    return m.group(1) if m else None


def case_of(item: str) -> str:
    """The bracket contents of an item id with a leading ``chromium-`` or ``webkit-`` (or the
    bare engine) removed; ``""`` for no brackets or an engine-only case."""
    head, bracket, rest = item.partition("[")
    if not bracket:
        return ""
    inner = rest[:-1] if rest.endswith("]") else rest
    return _ENGINE_PREFIX.sub("", inner, count=1)


def floor_items(items: list[str], cases: tuple[str, ...] | None) -> list[str]:
    """The items of one function a floor mark selects: those whose case is in *cases*, or with
    ``cases=None`` the sorted-first item under each engine (a function with no engine
    parameter has one engine, ``None``)."""
    if cases is not None:
        wanted = set(cases)
        return sorted(i for i in items if case_of(i) in wanted)
    first: dict[str | None, str] = {}
    for item in sorted(items):
        first.setdefault(item_engine(item), item)
    return sorted(first.values())


def _floor_call(node: ast.AST) -> ast.Call | None:
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "floor"
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == "mark"
    ):
        return node
    return None


def _literal(node: ast.AST) -> object:
    return ast.literal_eval(node)


def _read_floor(ident: str, call: ast.Call) -> FloorMark:
    try:
        args = [_literal(a) for a in call.args]
        kwargs = {k.arg: _literal(k.value) for k in call.keywords if k.arg}
        if len(args) > 3 or any(k.arg is None for k in call.keywords):
            raise ValueError("unexpected arguments")
        for key, value in zip(("kind", "name", "cases"), args, strict=False):
            if key in kwargs:
                raise ValueError(f"{key} given twice")
            kwargs[key] = value
        if set(kwargs) - {"kind", "name", "cases"}:
            raise ValueError("unknown keyword")
        kind, name, cases = kwargs.get("kind"), kwargs.get("name"), kwargs.get("cases")
        if not isinstance(kind, str) or not isinstance(name, str):
            raise ValueError("kind and name must be string literals")
        if cases is not None:
            if isinstance(cases, str) or not isinstance(cases, list | tuple):
                raise ValueError("cases must be a tuple or list of strings")
            if not all(isinstance(c, str) for c in cases):
                raise ValueError("cases must be strings")
            cases = tuple(cases)
    except (ValueError, TypeError, SyntaxError) as exc:
        return FloorMark(ident, error=f"not a literal floor mark ({exc})")
    return FloorMark(ident, kind, name, cases)


def _floor_in(value: ast.AST) -> list[ast.Call]:
    items = value.elts if isinstance(value, ast.List | ast.Tuple) else [value]
    return [c for c in map(_floor_call, items) if c is not None]


def _pytestmark_floor(body: list[ast.stmt]) -> list[ast.Call]:
    out: list[ast.Call] = []
    for st in body:
        if isinstance(st, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "pytestmark" for t in st.targets
        ):
            out.extend(_floor_in(st.value))
    return out


FLOOR_ENTRIES_PATH = "tests/browser/_floor.py"


def floor_entries(src: str) -> dict[str, tuple[str, ...]]:
    """``{"area": AREAS, "security": SECURITY}`` read by AST from ``tests/browser/_floor.py``
    (the order is the floor's order); a missing or non-literal tuple reads as empty."""
    out: dict[str, tuple[str, ...]] = {"area": (), "security": ()}
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return out
    wanted = {"AREAS": "area", "SECURITY": "security"}
    for node in tree.body:
        if isinstance(node, ast.AnnAssign) and node.value is not None:
            targets = [node.target]
        elif isinstance(node, ast.Assign):
            targets = node.targets
        else:
            continue
        for t in targets:
            if isinstance(t, ast.Name) and t.id in wanted:
                try:
                    value = ast.literal_eval(node.value)  # type: ignore[arg-type]
                except (ValueError, SyntaxError):
                    continue
                if isinstance(value, tuple | list) and all(isinstance(v, str) for v in value):
                    out[wanted[t.id]] = tuple(value)
    return out


def floor_marks(path: str, src: str) -> list[FloorMark]:
    """Every floor mark in a test file (module ``pytestmark``, class and function decorators),
    one entry per mark per test function, in source order. AST only. A mark whose arguments are
    not literals comes back with ``error`` set and no kind or name."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    module = _pytestmark_floor(tree.body)
    out: list[FloorMark] = []

    def add(ident: str, calls: list[ast.Call]) -> None:
        out.extend(_read_floor(ident, c) for c in calls)

    for node in tree.body:
        if _is_test(node):
            deco = [c for c in map(_floor_call, node.decorator_list) if c is not None]
            add(f"{path}::{node.name}", [*module, *deco])
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            klass = [
                *module,
                *_pytestmark_floor(node.body),
                *(c for c in map(_floor_call, node.decorator_list) if c is not None),
            ]
            for n in node.body:
                if _is_test(n):
                    deco = [c for c in map(_floor_call, n.decorator_list) if c is not None]
                    add(f"{path}::{node.name}::{n.name}", [*klass, *deco])
    return out
