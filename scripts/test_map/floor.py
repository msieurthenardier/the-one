"""The crash fallback: a capped selection of the floor alone (M40 F3 DD12).

``python -m scripts.test_map floor`` reads the floor marks of the canonical lanes' browser test
files by AST and writes a capped file (see ``scripts.test_history.cap_render``) of function-level
ids, run under both engines with ``THE_ONE_FLOOR_CASES=1``. It needs no map, no history store, no
catalog and no pytest collect, and imports nothing from ``scripts.test_history``: a broken history
package cannot break it. Its three children are filled round-robin by file in path order (there
are no durations to balance on).
"""

from __future__ import annotations

from pathlib import Path

from scripts.test_map import testfiles

CHILDREN = 3
ENGINES = "chromium,webkit"


def floor_ids(repo: Path) -> dict[str, list[str]]:
    """``{file: [function ids]}`` of the floor, files in path order, ids in source order."""
    lanes = testfiles.Lanes(repo)
    paths = sorted({f for lane in lanes.names() for f in lanes.files(lane)})
    out: dict[str, list[str]] = {}
    for path in paths:
        try:
            src = (repo / path).read_text(encoding="utf-8")
        except OSError:
            continue
        ids = list(dict.fromkeys(m.id for m in testfiles.floor_marks(path, src) if not m.error))
        if ids:
            out[path] = ids
    return out


def capped_text(repo: Path) -> str:
    groups: list[list[str]] = [[] for _ in range(CHILDREN)]
    for n, ids in enumerate(floor_ids(repo).values()):
        groups[n % CHILDREN].extend(ids)
    lines = ["# capped", f"# engines: {ENGINES}", "# query:", "# floor-cases"]
    for n, group in enumerate(groups):
        lines.append(f"# child {n + 1}")
        lines.extend(group)
    return "\n".join(lines) + "\n"
