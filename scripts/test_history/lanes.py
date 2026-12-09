"""Lane membership through today's definitions (``run-tests.sh --lane X --list``)."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path


def canonical_lanes(repo: Path) -> list[str]:
    """The ``CANON_LANES=(...)`` list of ``scripts/run-tests.sh``."""
    text = (repo / "scripts" / "run-tests.sh").read_text(encoding="utf-8")
    m = re.search(r"^CANON_LANES=\(([^)]*)\)", text, re.M)
    return m.group(1).split() if m else []


def lane_files(repo: Path, lane: str) -> frozenset[str]:
    done = subprocess.run(
        ["bash", "scripts/run-tests.sh", "--lane", lane, "--list"],
        cwd=repo,
        capture_output=True,
        text=True,
        env={"PATH": os.environ.get("PATH", "")},
    )
    if done.returncode != 0:
        return frozenset()
    return frozenset(ln.strip() for ln in done.stdout.splitlines() if ln.strip())


def file_lanes(repo: Path) -> dict[str, str]:
    """``{test file: canonical lane}``."""
    out: dict[str, str] = {}
    for lane in canonical_lanes(repo):
        for f in lane_files(repo, lane):
            out.setdefault(f, lane)
    return out
