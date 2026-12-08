"""Guard: nothing under ``tests/browser/`` writes ``os.environ`` after ``pytest_configure``.

The warm app pool (M39 F3) starts a spare during an earlier test, so a spare's environment is
the one in place at its spawn. An environment write inside a test or fixture would reach the
spares started before it, and not the ones after: a hidden order dependence. The one allowed
write is ``conftest.py``'s ``pytest_configure`` (the snapshot-update bridge), before any spawn.
Pass an ``extra_env`` to ``_spawn_app`` instead.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BROWSER = REPO / "tests" / "browser"

# (file name, enclosing function) pairs that may write the environment.
ALLOWED = {("conftest.py", "pytest_configure")}
MUTATORS = {"update", "setdefault", "pop", "clear", "popitem"}
PATCHERS = {"setenv", "delenv", "setitem", "delitem"}


def _is_environ(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "environ"
        and isinstance(node.value, ast.Name)
        and node.value.id == "os"
    ) or (isinstance(node, ast.Name) and node.id == "environ")


def env_writes(src: str, file_name: str) -> list[str]:
    """``file:line (what)`` for every environment write not in ``ALLOWED``."""
    tree = ast.parse(src)
    found: list[str] = []

    def visit(node: ast.AST, func: str | None) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            func = node.name
        what = _write_kind(node)
        if what and (file_name, func) not in ALLOWED:
            found.append(f"{file_name}:{getattr(node, 'lineno', 0)} ({what})")
        for child in ast.iter_child_nodes(node):
            visit(child, func)

    visit(tree, None)
    return found


def _write_kind(node: ast.AST) -> str | None:
    if isinstance(node, ast.Assign | ast.AugAssign | ast.AnnAssign | ast.Delete):
        targets = node.targets if isinstance(node, ast.Assign | ast.Delete) else [node.target]
        for t in targets:
            if isinstance(t, ast.Subscript) and _is_environ(t.value):
                return "os.environ[...] write"
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        attr = node.func.attr
        if _is_environ(node.func.value) and attr in MUTATORS:
            return f"os.environ.{attr}"
        if attr == "putenv" or attr == "unsetenv":
            return f"os.{attr}"
        if attr in PATCHERS and (attr in {"setenv", "delenv"} or _is_environ_arg(node)):
            return f"monkeypatch.{attr}"
    return None


def _is_environ_arg(node: ast.Call) -> bool:
    return bool(node.args) and _is_environ(node.args[0])


def test_the_browser_suite_writes_no_environment_outside_pytest_configure() -> None:
    offenders: list[str] = []
    for path in sorted(BROWSER.rglob("*.py")):
        offenders += env_writes(path.read_text(encoding="utf-8"), path.name)
    assert offenders == [], (
        "tests/browser must not write os.environ (a warm-pool spare keeps the environment it "
        "was spawned with); pass extra_env to _spawn_app instead:\n" + "\n".join(offenders)
    )


def test_the_scanner_finds_each_kind_of_write(tmp_path: Path) -> None:
    src = (
        "import os\n"
        "def a():\n    os.environ['X'] = '1'\n"
        "def b():\n    os.environ.update({'X': '1'})\n"
        "def c():\n    os.putenv('X', '1')\n"
        "def d(monkeypatch):\n    monkeypatch.setenv('X', '1')\n"
        "def e(monkeypatch):\n    monkeypatch.delenv('X')\n"
        "def f(monkeypatch):\n    monkeypatch.setitem(os.environ, 'X', '1')\n"
        "def g():\n    del os.environ['X']\n"
        "def h():\n    return os.environ.get('X'), os.environ['Y']\n"
    )
    found = env_writes(src, "test_scratch.py")
    assert len(found) == 7  # a to g; the reads in h are not writes
    kinds = " ".join(found)
    for what in ("[...] write", "update", "putenv", "setenv", "delenv", "setitem"):
        assert what in kinds


def test_the_allowlisted_write_is_only_the_one_in_pytest_configure() -> None:
    src = "import os\ndef pytest_configure(c):\n    os.environ['_PYTEST_SNAPSHOT_UPDATE'] = '1'\n"
    assert env_writes(src, "conftest.py") == []
    assert env_writes(src, "test_other.py") != []
    moved = "import os\ndef a():\n    os.environ['X'] = '1'\n"
    assert env_writes(moved, "conftest.py") != []
