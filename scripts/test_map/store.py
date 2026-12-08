"""Where the usage map lives and how to read and write it (the API a selector imports).

The map is one gzip-compressed JSON file, ``map.json.gz``, in
``$(git rev-parse --git-common-dir)/the-one-test-map/`` (shared by every worktree). Raw data
for a recording run sits beside it in ``raw-<timestamp>/`` until a successful build deletes it.

Map shape (``schema`` 1), ids are indexes into ``tests`` / ``python_files``:

    schema, coverage_version, coverage_core, commit, recorded_at
    harness_dirty        [paths]      harness files that differed from HEAD at record time
    durations            {"source": "recording"|"plain", "inflated": bool, "seconds": {id: s}}
    tests                [test file path]
    python_files         [every the_one/**/*.py at the commit, including files no test ran]
    python               {test id: {python file id: [[first, last], ...]}}   executed lines
    js_files             [every static *.js at the commit]
    js_scripts           {repo path: [[start line, end line, [test ids]], ...]}
                         every function (V8-recorded or from the static parse), 1-based and
                         inclusive; the entry spanning the whole file is the script's top
                         level; an empty id list means no test ran that function
    incomplete           [test ids]   a killed server or failed recording call: data may be short
    not_instrumented     [test ids]   JS not recorded (a popup, or only WebKit pages)
    unattributed         counts of records made while no test was running
    stats                counts for the run
"""

from __future__ import annotations

import gzip
import json
import os
from pathlib import Path
from typing import Any

MAP_NAME = "map.json.gz"
STORE_DIRNAME = "the-one-test-map"


def store_dir(common_dir: Path) -> Path:
    return common_dir / STORE_DIRNAME


def map_path(common_dir: Path) -> Path:
    return store_dir(common_dir) / MAP_NAME


BASELINE_NAME = "baseline-f1.json"
PER_TEST_NAME = "per-test.json.gz"
SHORTLIST_NAME = "shortlist-f2.json"


def baseline_path(common_dir: Path) -> Path:
    return store_dir(common_dir) / BASELINE_NAME


def per_test_path(common_dir: Path) -> Path:
    return store_dir(common_dir) / PER_TEST_NAME


def shortlist_path(common_dir: Path) -> Path:
    return store_dir(common_dir) / SHORTLIST_NAME


def write_map_atomic(path: Path, data: dict[str, Any]) -> None:
    """Write *data* to *path* through a temp file and a rename."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as fh:
            json.dump(data, fh, separators=(",", ":"))
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def read_map(path: Path) -> dict[str, Any]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def expand_ranges(ranges: list[list[int]]) -> set[int]:
    """Turn ``[[first, last], ...]`` back into a set of line numbers."""
    out: set[int] = set()
    for first, last in ranges:
        out.update(range(first, last + 1))
    return out


def python_lines(data: dict[str, Any], test: str) -> dict[str, set[int]]:
    """Executed Python lines per source file for a test file path (empty if unknown)."""
    try:
        tid = data["tests"].index(test)
    except ValueError:
        return {}
    files = data["python_files"]
    return {
        files[int(fid)]: expand_ranges(ranges)
        for fid, ranges in data["python"].get(str(tid), {}).items()
    }


def js_function_users(data: dict[str, Any], script: str) -> list[tuple[int, int, list[str]]]:
    """``(start, end, [test file paths])`` for each recorded function of a script."""
    tests = data["tests"]
    return [(s, e, [tests[t] for t in ids]) for s, e, ids in data["js_scripts"].get(script, [])]
