"""Id helpers and the facts a resolution still records.

A failure that a later run passes gets a class: ``authoring`` (the failure came before T's
function was first committed), ``infra`` (a lane that errored as a whole) or ``unknown``. The
old catch / flake / test-fix / change scoring needed the test map and is retired (sortie 32);
old records keep the classes they were written with. "Tests changed" means T's own file or the
browser harness changed.
"""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from pathlib import Path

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


def infra_lane(*, items: int, errored: int, has_junit: bool) -> bool:
    """A lane with no junit, or whose every item errored, blew up as a whole."""
    return (not has_junit) or (items > 0 and errored >= items)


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
