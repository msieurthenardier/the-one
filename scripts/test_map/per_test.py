"""Build the per-test usage store from a per-test raw dir (M39 F2 L1, DD1).

The raw dir (``THE_ONE_TEST_MAP_GRAIN=test``, see ``tests/browser/_test_map_recording.py``) holds
one key dir per test (``t-<sha1 of the node id>``) under ``py/``, ``js/`` and ``marks/``, and the
per-file keys beside them (the pytest process, a module-scoped server, ``__unattributed__``).

**The store** ``per-test.json.gz`` is gzip-compressed JSON lines: line 1 is the header, every
further line is one test. Usage is interned and run-length coded so it stays small:

* Python: id = ``py_base[file] + line``; ``py_files`` and ``py_base`` give the universe.
* JS: id = index into ``js_ids`` (``[script path, first line, last line]``, sorted).
* A test's ``py`` and ``js`` are flat ``[first, last, first, last, ...]`` id ranges, **after
  the floor**: ids that at least 90% of the tests with usage of that kind ran (``floor``) are
  stored once in the header and left out of every test. Failed, skipped, incomplete and
  ``shared-server`` tests do not count toward the floor.
* ``files[path].pytest_py``: the_one lines the pytest process ran for a test file (per file, the
  recorder cannot split it by test), after its own floor over files (``pytest_floor``).
* ``shared`` is true for a test served by a module, class, package or session scoped server:
  its server usage is cumulative over the module, so its ``py`` is left empty ("unknown").

The build never holds every test's id sets at once: pass 1 reads each test once, counts its ids
for the floor and spools them compressed; pass 2 writes each test's ranges.
"""

from __future__ import annotations

import datetime as _dt
import gzip
import json
import os
import re
import tempfile
import zlib
from array import array
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import quote

from scripts.test_map import SCHEMA_VERSION, grain
from scripts.test_map.build import (
    UNATTRIBUTED,
    _JsMerger,
    _keys,
    measured_python,
)
from scripts.test_map.identity import normalise_python_path, resolve_script

KEY_RE = re.compile(r"^t-[0-9a-f]{16}$")
FLOOR_PERCENT = 90
NODE_FILE = "node.json"


def to_flat_ranges(ids: Any) -> list[int]:
    """Sorted unique ids as ``[first, last, first, last, ...]``."""
    out: list[int] = []
    for i in sorted(set(ids)):
        if out and i == out[-1] + 1:
            out[-1] = i
        else:
            out += [i, i]
    return out


def from_flat_ranges(flat: list[int]) -> set[int]:
    out: set[int] = set()
    for k in range(0, len(flat), 2):
        out.update(range(flat[k], flat[k + 1] + 1))
    return out


def base_id(nodeid: str) -> str:
    """The node id with a parametrize id removed (the last ``::`` segment up to its ``[``)."""
    # A path or a test name never holds ``[``, so the first one opens the parametrize id (whose
    # own text may hold ``::``).
    return nodeid.split("[", 1)[0]


# ── raw readers ────────────────────────────────────────────────────────────


def _json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _mark_files(raw: Path, key: str) -> list[Path]:
    base = raw / "marks" / key
    return sorted(base.glob("*.json")) if base.is_dir() else []


def _marks_of(raw: Path, key: str) -> tuple[set[str], list[dict[str, Any]]]:
    """``(mark kinds, parsed records)`` of a key, node.json excluded."""
    kinds: set[str] = set()
    records: list[dict[str, Any]] = []
    for path in _mark_files(raw, key):
        if path.name == NODE_FILE:
            continue
        rec = _json(path)
        # The record names its kind (a file name like ``shared-server-1-2-3.json`` cannot be split
        # at its first dash); a bare ``{}`` falls back to the name's first part.
        kinds.add((rec or {}).get("kind") or path.name.split("-", 1)[0])
        if rec is not None:
            records.append(rec)
    return kinds, records


def _read_lines(files: list[Path]) -> tuple[dict[str, set[int]], bool]:
    import coverage

    merged: dict[str, set[int]] = {}
    unreadable = False
    for cov in files:
        try:
            data = coverage.CoverageData(basename=str(cov))
            data.read()
            for filename in data.measured_files():
                rel = normalise_python_path(filename)
                if rel is not None:
                    merged.setdefault(rel, set()).update(data.lines(filename) or [])
        except Exception:  # noqa: BLE001 - an unreadable data file marks the test incomplete
            unreadable = True
    return merged, unreadable


def outcome_of(records: list[dict[str, Any]]) -> tuple[str, dict[str, str]]:
    """``(outcome, {phase: outcome})`` from a test's ``outcome`` marks.

    ``failed`` (the call failed), ``error`` (setup or teardown failed), ``skipped``,
    ``xfailed``, ``xpassed``, ``no-call`` (no call report: killed), else ``passed``.
    """
    phases: dict[str, str] = {}
    xfail = False
    for rec in records:
        if rec.get("kind") == "outcome":
            phases[rec.get("phase", "?")] = rec.get("outcome", "?")
            xfail = xfail or bool(rec.get("xfail"))
    if "failed" in phases.values():
        return ("failed" if phases.get("call") == "failed" else "error"), phases
    call = phases.get("call")
    if call == "skipped" or (call is None and "skipped" in phases.values()):
        return ("xfailed" if xfail else "skipped"), phases
    if call is None:
        return "no-call", phases
    return ("xpassed" if xfail else "passed"), phases


# ── the build ──────────────────────────────────────────────────────────────


class _PyIds:
    """Id space of the_one's Python lines: ``base[file] + line``."""

    def __init__(self, repo: Path) -> None:
        self.files = measured_python(repo)
        self.base: dict[str, int] = {}
        self.count: dict[str, int] = {}
        total = 0
        for rel in self.files:
            lines = (repo / rel).read_bytes().count(b"\n") + 1
            self.base[rel], self.count[rel] = total, lines
            total += lines + 1
        self.size = total
        self.dropped = 0

    def ids(self, lines_by_file: dict[str, set[int]]) -> list[int]:
        out: list[int] = []
        for rel, lines in lines_by_file.items():
            base = self.base.get(rel)
            if base is None:
                continue
            limit = self.count[rel]
            for ln in lines:
                if 1 <= ln <= limit:
                    out.append(base + ln)
                else:
                    self.dropped += 1
        return out


def _js_ids(
    raw: Path, key: str, merger: _JsMerger, table: dict[tuple, int]
) -> tuple[set[int], bool]:
    """Interned ids of the functions a key's pages ran (zero-count functions are dropped)."""
    ids: set[int] = set()
    unreadable = False
    for path in sorted((raw / "js" / key).glob("*.json")):
        rec = _json(path)
        if rec is None:
            unreadable = True
            continue
        for script in rec.get("scripts", []):
            repo_path = resolve_script(script.get("url", "")) or resolve_script(
                script.get("parsed_url", "")
            )
            loaded = merger._script(repo_path) if repo_path else None  # noqa: SLF001
            if repo_path is None or loaded is None:
                merger.dropped += 1
                continue
            index = loaded[0]
            for _name, start, end, count in script["functions"]:
                if count > 0:
                    span = (
                        repo_path,
                        index.line_of(start),
                        index.end_line(min(end, index.length)),
                    )
                    ids.add(table.setdefault(span, len(table)))
    return ids, unreadable


def _pack(ids: Any) -> bytes:
    return zlib.compress(array("I", sorted(ids)).tobytes(), 1)


def _unpack(blob: bytes) -> array:
    out = array("I")
    out.frombytes(zlib.decompress(blob))
    return out


def build_per_test(
    raw: Path,
    repo: Path,
    out: Path,
    *,
    commit: str,
    lane_of: dict[str, str],
    in_scope: list[str],
    excluded: dict[str, str],
) -> dict[str, Any]:
    """Write the store at *out* from *raw*; return the run's counts."""
    grain.require(raw, "test")  # first: a per-file raw dir has no per-test keys
    node_keys = [
        k
        for k in _keys(raw, "marks")
        if KEY_RE.match(k) and (raw / "marks" / k / NODE_FILE).is_file()
    ]
    orphans = sorted(
        {k for kind in ("py", "js", "marks") for k in _keys(raw, kind) if KEY_RE.match(k)}
        - set(node_keys)
    )
    nodes = {k: _json(raw / "marks" / k / NODE_FILE) or {} for k in node_keys}
    order = sorted(node_keys, key=lambda k: nodes[k].get("nodeid", k))

    py = _PyIds(repo)
    merger = _JsMerger(repo)
    js_table: dict[tuple, int] = {}
    file_info: dict[str, dict[str, Any]] = {}

    def file_data(path: str) -> dict[str, Any]:
        if path not in file_info:
            fkey = quote(path, safe="")
            kinds, records = _marks_of(raw, fkey)
            shared_fixtures = {
                r.get("fixture")
                for r in records
                if r.get("kind") == "shared-server" and r.get("fixture")
            }
            lines, bad = _read_lines(sorted((raw / "py" / fkey).glob("pytest-*.cov")))
            file_info[path] = {
                "incomplete": "incomplete" in kinds or bad,
                "shared": shared_fixtures,
                "pytest_ids": array("I", sorted(py.ids(lines))),
            }
        return file_info[path]

    spool = tempfile.TemporaryFile()
    meta: list[dict[str, Any]] = []
    py_counts: Counter[int] = Counter()
    js_counts: Counter[int] = Counter()
    eligible_py = eligible_js = 0
    for key in order:
        node = nodes[key]
        nodeid = node.get("nodeid", key)
        path = node.get("file") or nodeid.split("::", 1)[0]
        finfo = file_data(path)
        kinds, records = _marks_of(raw, key)
        outcome, phases = outcome_of(records)
        fixtures = list(node.get("fixtures", []))
        shared = bool(finfo["shared"] & set(fixtures))
        lines, bad_py = _read_lines(sorted((raw / "py" / key).glob("*.cov")))
        py_ids = [] if shared else py.ids(lines)
        js, bad_js = _js_ids(raw, key, merger, js_table)
        incomplete = "incomplete" in kinds or bad_py or bad_js or finfo["incomplete"]
        engines = sorted(kinds & {"chromium", "webkit"})
        flags = sorted(kinds & {"popup", "incomplete"} | ({"incomplete"} if incomplete else set()))
        usable = outcome == "passed" and not incomplete and not shared
        if usable and py_ids:
            eligible_py += 1
            py_counts.update(py_ids)
        if usable and js:
            eligible_js += 1
            js_counts.update(js)
        offset = spool.tell()
        pb, jb = _pack(py_ids), _pack(js)
        spool.write(pb + jb)
        meta.append(
            {
                "id": nodeid,
                "base": base_id(nodeid),
                "file": path,
                "lane": lane_of.get(path, ""),
                "fix": fixtures,
                "out": outcome,
                "phases": phases,
                "eng": engines,
                "marks": flags,
                "shared": shared,
                "pyn": len(set(py_ids)),
                "jsn": len(js),
                "_at": (offset, len(pb), len(jb)),
            }
        )

    # The floor: ids at least 90% of the tests with usage of that kind ran.
    floor_py = {i for i, c in py_counts.items() if c * 100 >= FLOOR_PERCENT * eligible_py}
    floor_js_old = {i for i, c in js_counts.items() if c * 100 >= FLOOR_PERCENT * eligible_js}
    sorted_js = sorted(js_table, key=lambda span: span)
    remap = {js_table[span]: new for new, span in enumerate(sorted_js)}
    floor_js = {remap[i] for i in floor_js_old}
    file_counts: Counter[int] = Counter()
    files_with = 0
    for info in file_info.values():
        if len(info["pytest_ids"]):
            files_with += 1
            file_counts.update(info["pytest_ids"])
    pytest_floor = {i for i, c in file_counts.items() if c * 100 >= FLOOR_PERCENT * files_with}

    header = {
        "schema": SCHEMA_VERSION,
        "kind": "per-test",
        "commit": commit,
        "recorded_at": _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds"),
        "floor_percent": FLOOR_PERCENT,
        "py_files": py.files,
        "py_base": [py.base[f] for f in py.files],
        "py_size": py.size,
        "js_ids": [list(span) for span in sorted_js],
        "floor": {"py": to_flat_ranges(floor_py), "js": to_flat_ranges(floor_js)},
        "pytest_floor": to_flat_ranges(pytest_floor),
        "files": {
            path: {"pytest_py": to_flat_ranges(set(info["pytest_ids"]) - pytest_floor)}
            for path, info in sorted(file_info.items())
        },
        "in_scope": in_scope,
        "excluded": excluded,
        "eligible": {"py": eligible_py, "js": eligible_js},
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.name}.{os.getpid()}.tmp")
    try:
        with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as fh:
            fh.write(json.dumps(header, separators=(",", ":")) + "\n")
            for rec in meta:
                offset, lp, lj = rec.pop("_at")
                spool.seek(offset)
                blob = spool.read(lp + lj)
                rec["py"] = to_flat_ranges(set(_unpack(blob[:lp])) - floor_py)
                rec["js"] = to_flat_ranges({remap[i] for i in _unpack(blob[lp:])} - floor_js)
                fh.write(json.dumps(rec, separators=(",", ":")) + "\n")
        os.replace(tmp, out)
    finally:
        spool.close()
        if tmp.exists():
            tmp.unlink()
    return _stats(
        meta,
        raw=raw,
        orphans=orphans,
        file_info=file_info,
        merger=merger,
        py=py,
        eligible_py=eligible_py,
        eligible_js=eligible_js,
        floor_py=floor_py,
        floor_js=floor_js,
    )


def _stats(
    meta, *, raw, orphans, file_info, merger, py, eligible_py, eligible_js, floor_py, floor_js
):
    outcomes = Counter(m["out"] for m in meta)
    un = {
        "python_files": len(list((raw / "py" / UNATTRIBUTED).glob("*.cov"))),
        "js_records": len(list((raw / "js" / UNATTRIBUTED).glob("*.json"))),
        "marks": len(list((raw / "marks" / UNATTRIBUTED).glob("*.json"))),
    }
    return {
        "tests": len(meta),
        "files": len({m["file"] for m in meta}),
        "outcomes": dict(sorted(outcomes.items())),
        "function_scoped": sum(1 for m in meta if not m["shared"]),
        "shared_server": sum(1 for m in meta if m["shared"]),
        "incomplete": sorted(m["id"] for m in meta if "incomplete" in m["marks"]),
        "not_passed": sorted(m["id"] for m in meta if m["out"] != "passed"),
        "recorded_ids": [m["id"] for m in meta],
        "orphan_keys": len(orphans),
        "unattributed": un,
        "python_lines_dropped": py.dropped,
        "js_records_dropped": merger.dropped,
        "eligible": {"py": eligible_py, "js": eligible_js},
        "floor": {"py": len(floor_py), "js": len(floor_js)},
        "files_with_pytest_data": sum(1 for i in file_info.values() if len(i["pytest_ids"])),
    }


# ── reading the store ──────────────────────────────────────────────────────


def read_header(path: Path) -> dict[str, Any]:
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.loads(fh.readline())


def iter_tests(path: Path):
    """Yield the test records of a store one at a time (the header is line 1)."""
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        fh.readline()
        for line in fh:
            if line.strip():
                yield json.loads(line)
