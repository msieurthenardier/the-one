"""What keeps a backtest change above ten minutes (M39 F1 L5, criterion 6).

``dominant(...)`` looks at a selection's resolution reasons (``path:line -> label (N tests)``),
takes the one that selects the most test files and names its class:

* ``startup floor``: a function that at least ``FLOOR`` of the server-starting test files ran;
* ``python class body`` / ``python module level``: a line outside any function of a Python file;
* ``js top level``: a line outside any function of a static script;
* ``file level``: no function could be found for the line (a line changed since the map);
* ``new file``: the new-file rule;
* ``harness``: a FULL selection;
* ``lanes``: a rule that selects whole lanes.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from scripts.test_map import diff, select

FLOOR = 180
_REASON = re.compile(r"^(?P<path>[^:]+?)(?::(?P<line>\d+))? -> (?P<label>.*) \((?P<n>\d+) tests\)$")
_NEW = re.compile(r"^(?P<path>\S+) is a new file")


def _line_in_class_body(src: str, line: int) -> bool:
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.lineno <= line <= (node.end_lineno or 0):
            return True
    return False


def _classify(repo: Path, rev: str, reason: str) -> tuple[str, int]:
    m = _REASON.match(reason)
    if not m:
        return ("new file" if _NEW.match(reason) else "other"), 0
    n, label, path = int(m["n"]), m["label"], m["path"]
    if "file level" in label:
        return "file level", n
    if label == "top level":
        return "js top level", n
    if label == "module level":
        src = diff.git(repo, "show", f"{rev}:{path}", check=False)
        line = int(m["line"]) if m["line"] else 0
        return ("python class body" if _line_in_class_body(src, line) else "python module level"), n
    if label.startswith("deleted file"):
        return "file level", n
    return ("startup floor" if n >= FLOOR else "function"), n


def dominant(repo: Path, rev: str, sel: select.Selection) -> tuple[str, list[str]]:
    """The class of the biggest reason, and the three biggest reasons as text."""
    if sel.full:
        return "harness", [sel.reason]
    seen: dict[str, int] = {}  # reason -> number of selected files it put there
    for reasons in sel.files.values():
        for r in reasons:
            seen[r] = seen.get(r, 0) + 1
    if not seen:
        return "none", []
    ranked = sorted(seen, key=lambda r: (-seen[r], r))
    top = ranked[0]
    kind = _classify(repo, rev, top)[0]
    if kind == "other" and "lane" in top:
        kind = "lanes"
    return kind, ranked[:3]
