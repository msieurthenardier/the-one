"""Classification of a resolved failure (DD3).

For a failure of test T and the next run that covers T and passes it:

    T's code changed? | tests changed? | class
    yes               | no             | catch      (+1)
    no                | yes            | test-fix   (-1)
    no                | no             | flake      (-1)
    yes               | yes            | change     ( 0)

"T's code changed" means the paths that changed between the two runs intersect the files T
exercises, from Mission 39's per-test usage store (the per-test floor left out, JS through
``js_ids``) with the file-level map as the fallback. With neither, the class is ``unknown``.
"Tests changed" means T's own file or the browser harness changed. ``authoring`` is a failure
before T's function was first committed; ``infra`` is a lane that errored as a whole.
"""

from __future__ import annotations

import bisect
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scripts.test_map.per_test import iter_tests, read_header
from scripts.test_map.store import read_map

VERSION = 1  # bump when a classification rule changes (it is written into the replay snapshot)
SCORES = {"catch": 1, "flake": -1, "test-fix": -1}
HARNESS_DIR = "tests/browser/"


def base_of(node: str) -> str:
    """The node id without its parametrize id (``file::name`` or ``file::Class::name``)."""
    return node.split("[", 1)[0]


def file_of(node: str) -> str:
    return node.split("::", 1)[0]


def function_name(node: str) -> str:
    return base_of(node).rsplit("::", 1)[-1]


def tests_changed(test_file: str, changed: set[str] | frozenset[str]) -> bool:
    """T's own ``test_fp`` changed: its file, ``tests/conftest.py`` or a browser harness module."""
    for path in changed:
        if path in (test_file, "tests/conftest.py"):
            return True
        if path.startswith(HARNESS_DIR):
            name = path.rsplit("/", 1)[-1]
            if not name.startswith("test_"):
                return True
    return False


def classify(code_changed: bool | None, tests_were_changed: bool) -> str:
    """DD3's table; ``None`` for code means T's usage is unknown."""
    if code_changed is None:
        return "unknown"
    if code_changed:
        return "change" if tests_were_changed else "catch"
    return "test-fix" if tests_were_changed else "flake"


def score(cls: str) -> int:
    return SCORES.get(cls, 0)


def infra_lane(*, items: int, errored: int, has_junit: bool) -> bool:
    """A lane with no junit, or whose every item errored, blew up as a whole."""
    return (not has_junit) or (items > 0 and errored >= items)


# -- T's exercised files ------------------------------------------------------------------


def _py_files_of(flat: list[int], py_files: list[str], py_base: list[int]) -> set[str]:
    """The Python files whose ids fall in flat ``[first, last, ...]`` ranges."""
    out: set[str] = set()
    for k in range(0, len(flat), 2):
        lo, hi = flat[k], flat[k + 1]
        i = max(bisect.bisect_right(py_base, lo) - 1, 0)
        while i < len(py_files) and (py_base[i] <= hi):
            out.add(py_files[i])
            i += 1
    return out


def _js_files_of(flat: list[int], js_ids: list[list[Any]]) -> set[str]:
    out: set[str] = set()
    for k in range(0, len(flat), 2):
        for idx in range(flat[k], flat[k + 1] + 1):
            out.add(js_ids[idx][0])
    return out


@dataclass
class Usage:
    """The files each test function exercises, loaded once from the two Mission 39 stores."""

    per_test: dict[str, frozenset[str]] = field(default_factory=dict)  # base node id -> files
    by_file: dict[str, frozenset[str]] = field(default_factory=dict)  # test file -> files

    def exercised(self, node: str, earlier: Sequence[str] = ()) -> frozenset[str] | None:
        """The files *node*'s test function exercises, or ``None`` when no store knows it.

        *earlier* are the function ids it was called before (nearest first): the node's own
        per-test entry, else the first predecessor's, else the file-level map of the node's
        file, else of a predecessor's file."""
        base = base_of(node)
        if base in self.per_test:
            return self.per_test[base]
        for old in earlier:
            if old in self.per_test:
                return self.per_test[old]
        if file_of(node) in self.by_file:
            return self.by_file[file_of(node)]
        for old in earlier:
            if file_of(old) in self.by_file:
                return self.by_file[file_of(old)]
        return None

    @classmethod
    def load(cls, per_test_path: Path | None, map_path: Path | None) -> Usage:
        usage = cls()
        if per_test_path is not None and per_test_path.exists():
            usage._load_per_test(per_test_path)
        if map_path is not None and map_path.exists():
            usage._load_map(map_path)
        return usage

    def _load_per_test(self, path: Path) -> None:
        header = read_header(path)
        py_files, py_base, js_ids = header["py_files"], header["py_base"], header["js_ids"]
        file_level: dict[str, set[str]] = {
            f: _py_files_of(info.get("pytest_py") or [], py_files, py_base)
            for f, info in header.get("files", {}).items()
        }
        acc: dict[str, set[str]] = {}
        for t in iter_tests(path):
            if t.get("shared"):
                continue  # a shared server's usage is cumulative: left to the file-level map
            files = _py_files_of(t.get("py") or [], py_files, py_base)
            files |= _js_files_of(t.get("js") or [], js_ids)
            files |= file_level.get(t["file"], set())
            acc.setdefault(base_of(t["id"]), set()).update(files)
        self.per_test = {k: frozenset(v) for k, v in acc.items()}

    def _load_map(self, path: Path) -> None:
        data = read_map(path)
        tests, py_files = data["tests"], data["python_files"]
        sets: dict[int, set[str]] = {i: set() for i in range(len(tests))}
        for tid, per_file in data["python"].items():
            sets[int(tid)].update(py_files[int(fid)] for fid in per_file)
        for script, funcs in data["js_scripts"].items():
            for _start, _end, ids in funcs:
                for tid in ids:
                    sets[tid].add(script)
        self.by_file = {tests[i]: frozenset(s) for i, s in sets.items()}


# -- the episode's class ---------------------------------------------------------------------


@dataclass(frozen=True)
class Verdict:
    cls: str
    exercised_changed: tuple[str, ...]
    tests_changed: bool


def classify_changes(
    usage: Usage, node: str, changed: set[str] | frozenset[str], earlier: Sequence[str] = ()
) -> Verdict:
    """The class of a failure of *node* given the paths changed up to its covering pass.

    *earlier* are *node*'s earlier names; "tests changed" still uses the node's own file (a fix
    across a rename scores ``change``)."""
    exercised = usage.exercised(node, earlier)
    touched = tuple(sorted(set(changed) & exercised)) if exercised is not None else ()
    code = None if exercised is None else bool(touched)
    was = tests_changed(file_of(node), changed)
    return Verdict(classify(code, was), touched, was)


# -- authoring --------------------------------------------------------------------------------

_first_commit: dict[tuple[str, str, str], int | None] = {}


def first_commit_ts(repo: Path, test_file: str, name: str) -> int | None:
    """Committer time of the first commit that added ``def <name>`` to *test_file*, or ``None``
    when no commit ever did (a function that was never committed)."""
    key = (str(repo), test_file, name)
    if key not in _first_commit:
        done = subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "log",
                f"-Sdef {name}(",
                "--reverse",
                "--format=%ct",
                "--",
                test_file,
            ],
            capture_output=True,
            text=True,
        )
        lines = done.stdout.split() if done.returncode == 0 else []
        _first_commit[key] = int(lines[0]) if lines else None
    return _first_commit[key]


def is_authoring(repo: Path, node: str, failure_ts: int, earlier: Sequence[str] = ()) -> bool:
    """A failure before T's function was first committed (or when it never was).

    *earlier* are T's earlier function ids; the first commit is the earliest over T and each of
    them, each in its own file (a move changes the file)."""
    times = [first_commit_ts(repo, file_of(f), function_name(f)) for f in (node, *earlier)]
    known = [t for t in times if t is not None]
    return not known or failure_ts < min(known)
