"""The smoke set guard (M39 F1 L3, DD5).

`@pytest.mark.smoke` goes on one or two short, broad browser tests in every canonical lane. A
change to `the_one/` code or static assets always runs them (the selector's smoke rule), so the
set must cover every lane and stay small. Lane files come from `run-tests.sh --lane X --list`
and markers from an `ast` scan: this test never runs pytest on the browser suite.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from scripts.test_map.testfiles import smoke_ids

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "run-tests.sh"
MAX_SMOKE = 60


def _canonical_lanes() -> list[str]:
    text = SCRIPT.read_text(encoding="utf-8")
    m = re.search(r"^CANON_LANES=\(([^)]*)\)", text, re.M)
    assert m, "CANON_LANES not found in run-tests.sh"
    return m.group(1).split()


def _lane_files(lane: str) -> list[str]:
    proc = subprocess.run(
        ["bash", str(SCRIPT), "--lane", lane, "--list"],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=30,
        # A caller's engine variables must not change a --list (M39 F4 DD1); an invalid
        # exported value would exit 2 here.
        env={
            k: v
            for k, v in os.environ.items()
            if k not in ("THE_ONE_TEST_ENGINES", "THE_ONE_REQUIRE_WEBKIT")
        },
    )
    assert proc.returncode == 0, proc.stderr
    return [line for line in proc.stdout.splitlines() if line.strip()]


def _smoke_by_lane() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for lane in _canonical_lanes():
        ids: list[str] = []
        for path in _lane_files(lane):
            src = (REPO / path).read_text(encoding="utf-8")
            ids.extend(smoke_ids(path, src))
        out[lane] = ids
    return out


def test_every_canonical_lane_has_a_smoke_test() -> None:
    by_lane = _smoke_by_lane()
    assert len(by_lane) == 26
    empty = [lane for lane, ids in by_lane.items() if not ids]
    assert not empty, f"lanes with no @pytest.mark.smoke test: {empty}"


def test_the_smoke_set_stays_small() -> None:
    by_lane = _smoke_by_lane()
    total = sum(len(ids) for ids in by_lane.values())
    assert total <= MAX_SMOKE, f"{total} smoke tests (max {MAX_SMOKE}): {by_lane}"
    too_many = {lane: ids for lane, ids in by_lane.items() if len(ids) > 2}
    assert not too_many, f"more than two smoke tests in a lane: {too_many}"


def test_smoke_is_a_registered_marker() -> None:
    text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^\s*"smoke:', text, re.M)
