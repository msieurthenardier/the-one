"""Merge a raw recording dir into one usage map (see ``store`` for the shape).

Raw layout (written by ``tests/browser/_test_map_recording.py``), ``<key>`` is the test file
path percent-encoded (``unquote`` reverses it); ``__unattributed__`` holds records made while
no test was running:

    py/<key>/server-*.cov, pytest-*.cov    coverage data files (sysmon, no contexts)
    js/<key>/*.json                        {"scripts": [{url, parsed_url, functions:
                                           [[name, start, end, count], ...]}]}
    marks/<key>/<kind>-*.json              incomplete | popup | webkit | chromium
    junit/*.xml                            the recording run's junit files (durations)
"""

from __future__ import annotations

import datetime as _dt
import json
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from scripts.test_map import SCHEMA_VERSION, grain
from scripts.test_map.identity import (
    LineIndex,
    normalise_python_path,
    resolve_script,
)

UNATTRIBUTED = "__unattributed__"
STATIC_ROOT = "the_one/interfaces/web/static"


def to_ranges(lines: set[int]) -> list[list[int]]:
    """Sorted line numbers as inclusive ``[first, last]`` ranges."""
    out: list[list[int]] = []
    for line in sorted(lines):
        if out and line == out[-1][1] + 1:
            out[-1][1] = line
        else:
            out.append([line, line])
    return out


def _keys(raw: Path, kind: str) -> list[str]:
    base = raw / kind
    return sorted(p.name for p in base.iterdir() if p.is_dir()) if base.is_dir() else []


def measured_python(repo: Path) -> list[str]:
    return sorted(p.relative_to(repo).as_posix() for p in (repo / "the_one").rglob("*.py"))


def measured_js(repo: Path) -> list[str]:
    root = repo / STATIC_ROOT
    return sorted(p.relative_to(repo).as_posix() for p in root.rglob("*.js"))


def _read_python(raw: Path, key: str) -> dict[str, set[int]]:
    import coverage

    merged: dict[str, set[int]] = defaultdict(set)
    for cov in sorted((raw / "py" / key).glob("*.cov")):
        try:
            data = coverage.CoverageData(basename=str(cov))
            data.read()
            for filename in data.measured_files():
                rel = normalise_python_path(filename)
                if rel is not None:
                    merged[rel].update(data.lines(filename) or [])
        except Exception:  # noqa: BLE001 - an unreadable data file marks the test incomplete
            merged.setdefault("\0unreadable", set())
    return merged


def _read_js_records(raw: Path, key: str) -> list[dict[str, Any]]:
    records = []
    for path in sorted((raw / "js" / key).glob("*.json")):
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            records.append({"unreadable": True, "scripts": []})
    return records


def _marks(raw: Path, key: str) -> set[str]:
    base = raw / "marks" / key
    if not base.is_dir():
        return set()
    return {p.name.split("-", 1)[0] for p in base.glob("*.json")}


def junit_seconds(directory: Path, repo: Path) -> dict[str, float]:
    """Wall seconds per test file, summed from junit testcase times."""
    seconds: dict[str, float] = defaultdict(float)
    for xml in sorted(directory.glob("*.xml")):
        try:
            root = ET.parse(xml).getroot()
        except (ET.ParseError, OSError):
            continue
        for case in root.iter("testcase"):
            path = _classname_to_path(case.get("classname", ""), repo)
            if path:
                seconds[path] += float(case.get("time") or 0.0)
    return {k: round(v, 3) for k, v in seconds.items()}


def classname_parts(classname: str, repo: Path) -> tuple[str, list[str]] | None:
    """``(test file path, class segments)`` of a junit classname (``a.b.test_x.TestC``)."""
    parts = classname.split(".")
    for i in range(len(parts), 0, -1):
        candidate = "/".join(parts[:i]) + ".py"
        if (repo / candidate).is_file():
            return candidate, parts[i:]
    return None


def _classname_to_path(classname: str, repo: Path) -> str | None:
    found = classname_parts(classname, repo)
    return found[0] if found else None


class _JsMerger:
    """Per script: function (start, end) -> test ids that ran it, V8 plus static parse."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self.ran: dict[str, dict[tuple[int, int], set[int]]] = {}
        self._text: dict[str, tuple[LineIndex, set[tuple[int, int]]] | None] = {}
        self.dropped = 0

    def _script(self, path: str) -> tuple[LineIndex, set[tuple[int, int]]] | None:
        if path not in self._text:
            self._text[path] = None
            file = self.repo / path
            if file.is_file():
                from scripts.test_map.static_js import function_ranges

                data = file.read_bytes()
                index = LineIndex(data.decode("utf-8", errors="replace"))
                self._text[path] = (index, function_ranges(data) | {(0, index.length)})
        return self._text[path]

    def add(self, tid: int, scripts: list[dict[str, Any]]) -> None:
        for script in scripts:
            path = resolve_script(script.get("url", "")) or resolve_script(
                script.get("parsed_url", "")
            )
            loaded = self._script(path) if path else None
            if path is None or loaded is None:
                self.dropped += 1
                continue
            funcs = self.ran.setdefault(path, {})
            for _name, start, end, count in script["functions"]:
                if count > 0:
                    funcs.setdefault((start, end), set()).add(tid)

    def finish(self) -> dict[str, list[list[Any]]]:
        out: dict[str, list[list[Any]]] = {}
        for path, ran in sorted(self.ran.items()):
            loaded = self._script(path)
            assert loaded is not None
            index, static = loaded
            by_lines: dict[tuple[int, int], set[int]] = {}
            for start, end in static | set(ran):
                # V8's whole-script end includes an appended sourceURL comment: clamp it.
                key = (index.line_of(start), index.end_line(min(end, index.length)))
                by_lines.setdefault(key, set()).update(ran.get((start, end), set()))
            out[path] = [[s, e, sorted(ids)] for (s, e), ids in sorted(by_lines.items())]
        return out


def build_map(
    raw: Path,
    repo: Path,
    *,
    commit: str,
    harness_dirty: list[str] | None = None,
    durations_dir: Path | None = None,
    coverage_core: str = "sysmon",
) -> dict[str, Any]:
    """Merge *raw* into a map dict. Reads ``the_one/`` and the static JS under *repo*."""
    import coverage

    grain.require(raw, "file")  # first: a ``t-<hash>`` key must never be ``unquote``d to a path
    py_keys, js_keys, mark_keys = _keys(raw, "py"), _keys(raw, "js"), _keys(raw, "marks")
    all_keys = sorted(set(py_keys) | set(js_keys) | set(mark_keys))

    if durations_dir is not None:
        durations = {"source": "plain", "inflated": False, "dir": str(durations_dir)}
        seconds = junit_seconds(durations_dir, repo)
    else:
        durations = {"source": "recording", "inflated": True}
        seconds = junit_seconds(raw / "junit", repo) if (raw / "junit").is_dir() else {}

    paths = {k: unquote(k) for k in all_keys if k != UNATTRIBUTED}
    test_paths = sorted(set(paths.values()) | set(seconds))
    tid_of = {p: i for i, p in enumerate(test_paths)}

    py_files = measured_python(repo)
    pf_id = {p: i for i, p in enumerate(py_files)}
    python: dict[str, dict[str, list[list[int]]]] = {}
    incomplete: set[int] = set()
    not_instrumented: set[int] = set()
    unattributed = {"python_files": 0, "js_records": 0, "marks": 0}
    merger = _JsMerger(repo)

    for key in all_keys:
        if key == UNATTRIBUTED:
            unattributed["python_files"] = len(list((raw / "py" / key).glob("*.cov")))
            unattributed["js_records"] = len(list((raw / "js" / key).glob("*.json")))
            unattributed["marks"] = len(list((raw / "marks" / key).glob("*.json")))
            continue
        tid = tid_of[paths[key]]
        per_file = _read_python(raw, key)
        if per_file.pop("\0unreadable", None) is not None:
            incomplete.add(tid)
        entry = {
            str(pf_id[f]): to_ranges(lines)
            for f, lines in sorted(per_file.items())
            if lines and f in pf_id
        }
        if entry:
            python[str(tid)] = entry
        records = _read_js_records(raw, key)
        if any(r.get("unreadable") for r in records):
            incomplete.add(tid)
        for record in records:
            merger.add(tid, record["scripts"])
        marks = _marks(raw, key)
        if "incomplete" in marks:
            incomplete.add(tid)
        if "popup" in marks or ("webkit" in marks and "chromium" not in marks):
            not_instrumented.add(tid)

    js_files = measured_js(repo)
    js_scripts = merger.finish()
    py_used = {f for entry in python.values() for f in entry}
    js_used = {p for p, funcs in js_scripts.items() if any(ids for _s, _e, ids in funcs)}
    stats = {
        "test_files": len(test_paths),
        "python_files_measured": len(py_files),
        "python_files_used": len(py_used),
        "js_files_measured": len(js_files),
        "js_scripts_seen": len(js_scripts),
        "js_scripts_used": len(js_used),
        "incomplete": len(incomplete),
        "not_instrumented": len(not_instrumented),
        "js_records_dropped": merger.dropped,
    }
    return {
        "schema": SCHEMA_VERSION,
        "coverage_version": coverage.__version__,
        "coverage_core": coverage_core,
        "commit": commit,
        "recorded_at": _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds"),
        "harness_dirty": list(harness_dirty or []),
        "durations": {**durations, "seconds": {str(tid_of[p]): s for p, s in seconds.items()}},
        "tests": test_paths,
        "python_files": py_files,
        "python": python,
        "js_files": js_files,
        "js_scripts": js_scripts,
        "incomplete": sorted(incomplete),
        "not_instrumented": sorted(not_instrumented),
        "unattributed": unattributed,
        "stats": stats,
    }
