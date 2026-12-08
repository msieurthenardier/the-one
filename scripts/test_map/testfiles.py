"""Test-file facts the selector needs: the file universe, lanes, helper imports, smoke tags.

Sources are read from the working tree, or from ``git show <rev>:<path>`` in range mode.
"""

from __future__ import annotations

import ast
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

from scripts.test_map import diff
from scripts.test_map.rules import glob_match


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


def _is_smoke_mark(node: ast.AST) -> bool:
    if isinstance(node, ast.Call):
        node = node.func
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "smoke"
        and isinstance(node.value, ast.Attribute)
        and node.value.attr == "mark"
    )


def _marks_smoke(value: ast.AST) -> bool:
    items = value.elts if isinstance(value, ast.List | ast.Tuple) else [value]
    return any(_is_smoke_mark(i) for i in items)


def _is_test(node: ast.AST) -> bool:
    return isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) and node.name.startswith("test")


def _pytestmark_smoke(body: list[ast.stmt]) -> bool:
    for st in body:
        if isinstance(st, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "pytestmark" for t in st.targets
        ):
            if _marks_smoke(st.value):
                return True
    return False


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


def smoke_ids(path: str, src: str) -> list[str]:
    """Node ids (no parametrize brackets) of the tests carrying ``@pytest.mark.smoke``."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    module_all = _pytestmark_smoke(tree.body)
    out: list[str] = []
    for node in tree.body:
        if _is_test(node):
            if module_all or any(_is_smoke_mark(d) for d in node.decorator_list):
                out.append(f"{path}::{node.name}")
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            class_all = (
                module_all
                or _pytestmark_smoke(node.body)
                or any(_is_smoke_mark(d) for d in node.decorator_list)
            )
            for n in node.body:
                if _is_test(n) and (class_all or any(_is_smoke_mark(d) for d in n.decorator_list)):
                    out.append(f"{path}::{node.name}::{n.name}")
    return out
