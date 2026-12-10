"""The floor guard (M40 F3 DD9; it replaced the M39 smoke-set guard).

`@pytest.mark.floor(kind, name, cases=None)` marks the browser tests every capped gate runs
(`tests/browser/_floor.py`). Every entry needs a mark, every mark an entry, and the floor stays
at most 40 items under both engines. Lane files come from `run-tests.sh --lane X --list` and
marks from an `ast` scan; one `pytest --collect-only` subprocess counts the floor's items.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

from browser import _floor

from scripts.test_map import testfiles
from scripts.test_map.testfiles import floor_marks

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "run-tests.sh"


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


# The marks are read by AST; the item count comes from one collect subprocess with the case
# filter on (about 3-4 s).

MAX_FLOOR_ITEMS = 40


def _floor_marks() -> list:
    marks = []
    for lane in _canonical_lanes():
        for path in _lane_files(lane):
            src = (REPO / path).read_text(encoding="utf-8")
            marks.extend(floor_marks(path, src))
    return marks


def _floor_collect() -> list[str]:
    """The ``-m "browser and floor"`` items under both engines with the case filter on (the
    environment is built as ``_lane_files`` builds it, then the engines and the filter)."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("THE_ONE_TEST_ENGINES", "THE_ONE_REQUIRE_WEBKIT")
    }
    env.update(THE_ONE_TEST_ENGINES="chromium,webkit", THE_ONE_FLOOR_CASES="1", PYTEST_ADDOPTS="")
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-m",
            "browser and floor",
            "-p",
            "no:cacheprovider",
            "tests/browser",
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    return [ln.strip() for ln in proc.stdout.splitlines() if ln.startswith("tests/browser/")]


def test_every_floor_entry_has_a_mark_and_every_mark_names_an_entry() -> None:
    marks = _floor_marks()
    assert not [m for m in marks if m.error], [m for m in marks if m.error]
    entries = {"area": _floor.AREAS, "security": _floor.SECURITY}
    for kind, names in entries.items():
        assert len(set(names)) == len(names), f"duplicate {kind} entry"
        for name in names:
            assert any(m.kind == kind and m.name == name for m in marks), f"{kind}:{name}"
    for m in marks:
        assert m.kind in entries, f"{m.id}: unknown floor kind {m.kind!r}"
        assert m.name in entries[m.kind], f"{m.id}: {m.name!r} is not a {m.kind} entry"


def test_the_floor_stays_small_and_every_named_case_exists() -> None:
    start = time.monotonic()
    items = _floor_collect()
    seconds = time.monotonic() - start
    print(f"floor collect: {seconds:.1f}s, {len(items)} item(s)")
    assert items, "the floor collected no items"
    assert len(items) <= MAX_FLOOR_ITEMS, f"{len(items)} floor items (max {MAX_FLOOR_ITEMS})"
    have = {testfiles.function_of(i): [] for i in items}
    for i in items:
        have[testfiles.function_of(i)].append(i)
    for m in _floor_marks():
        if m.cases is None:
            assert m.id in have, f"{m.id}: no floor item collected"
            continue
        cases = {testfiles.case_of(i) for i in have.get(m.id, [])}
        missing = set(m.cases) - cases
        assert not missing, f"{m.id}: floor cases that match no item: {sorted(missing)}"


def test_floor_is_a_registered_marker() -> None:
    text = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'^\s*"floor\(', text, re.M)
