"""Module-level import bindings and the import-only hunk test (M39 F1 L5, criterion 3).

A change whose every changed line belongs to a module-level import statement that only adds,
removes or reorders a binding cannot change what a recorded test ran, so it selects smoke only.
Left at module level (the caller resolves them as before):

* a name bound on both sides from a different source (``from a import x`` -> ``from b import x``);
* a removed binding whose old line carries ``noqa: F401`` (a re-export read from other files);
* any change in an ``__init__.py`` (the package attributes are the API);
* a ``from m import *``;
* imports inside ``try:`` (an ``ImportError`` fallback changes behavior) and inside functions.

Accepted limit (leg 5): a newly added import of a module with import-time side effects can make
new code run that no recorded test ran; the hunk still selects smoke only.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import PurePosixPath

from scripts.test_map import diff

_NOQA_F401 = re.compile(r"noqa\s*:\s*[^#]*\bF401\b", re.IGNORECASE)
Key = tuple  # (module, name, asname, level)


@dataclass(frozen=True)
class Stmt:
    first: int
    last: int
    keys: tuple[Key, ...]
    star: bool


def _is_type_checking(test: ast.expr) -> bool:
    if isinstance(test, ast.Name):
        return test.id == "TYPE_CHECKING"
    return isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"


def _collect(body: list[ast.stmt], out: list[Stmt]) -> None:
    for node in body:
        if isinstance(node, ast.Import):
            keys = tuple((a.name, None, a.asname, 0) for a in node.names)
            out.append(Stmt(node.lineno, node.end_lineno or node.lineno, keys, False))
        elif isinstance(node, ast.ImportFrom):
            keys = tuple((node.module or "", a.name, a.asname, node.level) for a in node.names)
            star = any(a.name == "*" for a in node.names)
            out.append(Stmt(node.lineno, node.end_lineno or node.lineno, keys, star))
        elif isinstance(node, ast.If) and _is_type_checking(node.test):
            _collect(node.body, out)


def module_imports(src: str) -> list[Stmt] | None:
    """The module-level import statements (and those under ``if TYPE_CHECKING:``), or ``None``
    when the source does not parse."""
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return None
    out: list[Stmt] = []
    _collect(tree.body, out)
    return out


def bound_name(key: Key) -> str:
    module, name, asname, _level = key
    if name is None:  # ``import a.b.c`` binds ``a``
        return asname or module.split(".")[0]
    return asname or name


def _side_ok(
    stmts: list[Stmt],
    lines: list[str],
    first: int,
    count: int,
    other_keys: set[Key],
    other_names: set[str],
    removed_side: bool,
) -> tuple[bool, bool]:
    """Whether every line ``first..first+count-1`` of one side is blank, a comment, or part of a
    qualifying import statement; second value: at least one import line was seen."""
    saw = False
    for ln in range(first, first + count):
        text = lines[ln - 1].strip() if 0 < ln <= len(lines) else None
        if text is None:
            return False, saw
        stmt = next((s for s in stmts if s.first <= ln <= s.last), None)
        if stmt is None:
            if text and not text.startswith("#"):
                return False, saw
            continue
        saw = True
        if stmt.star:
            return False, saw
        for key in stmt.keys:
            if key in other_keys:
                continue  # the binding survives (a reorder or reformat)
            if bound_name(key) in other_names:
                return False, saw  # the name is bound from a different source on the other side
            if removed_side and any(
                _NOQA_F401.search(lines[i - 1]) for i in range(stmt.first, stmt.last + 1)
            ):
                return False, saw  # a removed re-export
    return True, saw


def import_only(path: str, old_src: str, new_src: str, h: diff.Hunk) -> bool:
    """True when this hunk only adds, removes or reorders module-level import bindings."""
    if PurePosixPath(path).name == "__init__.py":
        return False
    old, new = module_imports(old_src), module_imports(new_src)
    if old is None or new is None:
        return False
    old_keys = {k for s in old for k in s.keys}
    new_keys = {k for s in new for k in s.keys}
    old_names = {bound_name(k) for k in old_keys}
    new_names = {bound_name(k) for k in new_keys}
    old_ok, old_saw = _side_ok(
        old, old_src.splitlines(), h.old_start, h.old_count, new_keys, new_names, True
    )
    if not old_ok:
        return False
    new_ok, new_saw = _side_ok(
        new, new_src.splitlines(), h.new_start, h.new_count, old_keys, old_names, False
    )
    return new_ok and (old_saw or new_saw)
