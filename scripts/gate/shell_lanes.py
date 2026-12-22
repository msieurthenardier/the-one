"""The lane-definition regions of ``scripts/run-tests.sh`` (M39 F1 L5, kept by sortie 32).

The lane-definition block, the ``BUDGET`` table and the ``CANON_LANES`` / ``LANE_LIST``
definitions say which lane a test file runs in, not what a test does. ``regions`` returns their
line ranges; the runner's tests use it to assert that the history and doodlebug hooks sit
outside them.
"""

from __future__ import annotations

import re

_PAT_START = re.compile(r"^[a-z_]+_pat=\(")
_RESOLVE = re.compile(r"^resolve_lane\(\)\s*\{")


def _statement_end(lines: list[str], i: int) -> int:
    """Index of the last line of the (possibly backslash-continued) statement starting at i."""
    while lines[i].rstrip().endswith("\\") and i + 1 < len(lines):
        i += 1
    return i


def regions(text: str) -> list[tuple[int, int]]:
    """1-based inclusive line ranges of the lane definitions."""
    lines = text.splitlines()
    out: list[tuple[int, int]] = []
    start = next((i for i, ln in enumerate(lines) if _PAT_START.match(ln)), None)
    res = next((i for i, ln in enumerate(lines) if _RESOLVE.match(ln)), None)
    if start is not None and res is not None and res > start:
        end = next((i for i in range(res, len(lines)) if lines[i].startswith("  esac")), None)
        if end is not None:
            if end + 1 < len(lines) and lines[end + 1].startswith("}"):
                end += 1
            out.append((start + 1, end + 1))
    for i, ln in enumerate(lines):
        if ln.startswith("declare -A BUDGET=("):
            end = next((j for j in range(i, len(lines)) if lines[j].startswith(")")), i)
            out.append((i + 1, end + 1))
        elif ln.startswith(("CANON_LANES=(", "LANE_LIST=")):
            out.append((i + 1, _statement_end(lines, i) + 1))
    return out
