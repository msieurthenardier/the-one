"""Which browser test files can spawn a test server (M39 F2 L1, DD1), derived by ``ast``.

A function is a **spawner** if it calls ``_spawn_app`` or calls (or, for a fixture, requests)
another spawner, closed transitively by name over every ``tests/browser/*.py``. A test file is
**in scope** for the per-test recording if any of its tests is a spawner (it calls one or
requests a spawner fixture, directly, through a file-local fixture, ``usefixtures`` or
``getfixturevalue``). No name list: a new spawner fixture joins by being written.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path

ROOT_SPAWN = "_spawn_app"
BROWSER_DIR = "tests/browser"


@dataclass
class Func:
    name: str
    path: str
    is_test: bool
    is_fixture: bool = False
    calls: set[str] = field(default_factory=set)
    requests: set[str] = field(default_factory=set)


def _strings(node: ast.AST) -> set[str]:
    return {
        n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)
    }


def _marker_requests(nodes: list[ast.expr]) -> set[str]:
    """Fixture names a ``usefixtures`` marker in *nodes* names."""
    out: set[str] = set()
    for d in nodes:
        if isinstance(d, ast.Call):
            func = d.func
            if isinstance(func, ast.Attribute) and func.attr == "usefixtures":
                for arg in d.args:
                    out |= _strings(arg)
    return out


def _pytestmark_requests(body: list[ast.stmt]) -> set[str]:
    out: set[str] = set()
    for st in body:
        if isinstance(st, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "pytestmark" for t in st.targets
        ):
            items = st.value.elts if isinstance(st.value, ast.List | ast.Tuple) else [st.value]
            out |= _marker_requests(list(items))
    return out


def _calls(node: ast.AST) -> tuple[set[str], set[str]]:
    """``(names called, fixture names passed to getfixturevalue)`` in a function body."""
    called: set[str] = set()
    dynamic: set[str] = set()
    for n in ast.walk(node):
        if not isinstance(n, ast.Call):
            continue
        func = n.func
        name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
        if name:
            called.add(name)
        if name == "getfixturevalue":
            for arg in n.args:
                dynamic |= _strings(arg)
    return called, dynamic


def _is_fixture(node: ast.expr) -> bool:
    if isinstance(node, ast.Call):
        node = node.func
    return (isinstance(node, ast.Attribute) and node.attr == "fixture") or (
        isinstance(node, ast.Name) and node.id == "fixture"
    )


def parse_functions(path: str, src: str) -> list[Func]:
    """Every function of a module (module level, methods and nested), with calls and requests."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    module_requests = _pytestmark_requests(tree.body)
    class_requests: dict[int, set[str]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            req = _pytestmark_requests(node.body) | _marker_requests(node.decorator_list)
            for child in ast.walk(node):
                class_requests.setdefault(id(child), set()).update(req)
    out: list[Func] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        args = node.args
        names = {a.arg for a in [*args.posonlyargs, *args.args, *args.kwonlyargs]}
        names.discard("self")
        names.discard("request")
        called, dynamic = _calls(node)
        requests = names | dynamic | _marker_requests(node.decorator_list)
        requests |= module_requests | class_requests.get(id(node), set())
        fixture = any(_is_fixture(d) for d in node.decorator_list)
        out.append(
            Func(
                node.name,
                path,
                node.name.startswith("test") and not fixture,
                fixture,
                called,
                requests,
            )
        )
    return out


def spawner_names(funcs: list[Func]) -> set[str]:
    """Names of functions that spawn a server, closed transitively (by name)."""
    spawning = {f.name for f in funcs if ROOT_SPAWN in f.calls and not f.is_test}
    spawning.add(ROOT_SPAWN)
    changed = True
    while changed:
        changed = False
        for f in funcs:
            if f.is_test or f.name in spawning:
                continue
            # A helper's parameters are values (``app_clean`` is a URL there): only a fixture
            # requests another fixture.
            reaches = f.calls | (f.requests if f.is_fixture else set())
            if reaches & spawning:
                spawning.add(f.name)
                changed = True
    return spawning


def is_spawning_test(f: Func, spawners: set[str]) -> bool:
    return bool((f.calls | f.requests) & spawners)


def _is_test_file(path: str) -> bool:
    return path.rsplit("/", 1)[1].startswith("test_")


def derive(repo: Path) -> tuple[list[str], dict[str, str]]:
    """``(in-scope test files, {excluded test file: reason})`` over ``tests/browser/test_*.py``."""
    files = sorted(p.relative_to(repo).as_posix() for p in (repo / BROWSER_DIR).glob("*.py"))
    by_file = {
        path: parse_functions(path, (repo / path).read_text(encoding="utf-8")) for path in files
    }
    shared = [f for path, funcs in by_file.items() if not _is_test_file(path) for f in funcs]
    inside: list[str] = []
    excluded: dict[str, str] = {}
    for path in files:
        if not _is_test_file(path):
            continue
        # A test file sees the shared fixtures (conftest, helper modules) and its own: another
        # test file's local fixtures must not leak in by name.
        spawners = spawner_names([*shared, *by_file[path]])
        tests = [f for f in by_file[path] if f.is_test]
        if any(is_spawning_test(f, spawners) for f in tests):
            inside.append(path)
        elif tests:
            excluded[path] = "no test requests or calls a server spawner"
        else:
            excluded[path] = "no test functions"
    return inside, excluded
