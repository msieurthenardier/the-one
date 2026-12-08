"""The precision rules added in M39 F1 L5, each switchable so a backtest can measure it alone.

The switches exist for the backtest only (``backtest --rules`` and the per-rule effect table);
the selector itself always runs with every rule on.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from contextlib import contextmanager

from scripts.test_map import diff

NEW_FILES = "new-files"
VERSION_LINE = "version-line"
IMPORTS = "imports"
RUN_TESTS_LANES = "run-tests-lanes"
ALL_RULES = (NEW_FILES, VERSION_LINE, IMPORTS, RUN_TESTS_LANES)

VERSION_FILE = "the_one/__init__.py"
_VERSION_LINE = re.compile(r"""^\s*__version__\s*=\s*(['"])[^'"]*\1\s*(#.*)?$""")

_enabled: set[str] = set(ALL_RULES)


def enabled(name: str) -> bool:
    return name in _enabled


@contextmanager
def only(names: Iterable[str]) -> Iterator[None]:
    """Run with exactly these rules on (an empty set is the Leg 4 selector)."""
    global _enabled
    unknown = set(names) - set(ALL_RULES)
    if unknown:
        raise ValueError(f"unknown rule(s): {', '.join(sorted(unknown))}")
    saved, _enabled = _enabled, set(names)
    try:
        yield
    finally:
        _enabled = saved


def version_only(hunks: list[diff.Hunk]) -> bool:
    """True when every changed line, on both sides, is the ``__version__ = "..."`` assignment
    or blank, and at least one is the assignment."""
    seen = False
    for h in hunks:
        for line in (*h.added, *h.removed):
            if _VERSION_LINE.match(line):
                seen = True
            elif line.strip():
                return False
    return seen
