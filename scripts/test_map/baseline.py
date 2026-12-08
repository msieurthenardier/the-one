"""The durable per-test baseline (M39 F2 L1, DD7): node id, file, lane and seconds per test.

Built from a plain gate run's junit dir (one XML per lane) and stored beside the map as
``baseline-f1.json`` so the audit's "before" times outlive the scratch dir. A node id is
``path::[Class::]name`` with the parametrize id kept in ``name`` (the pytest node id).
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from scripts.test_map.build import classname_parts


def node_id(classname: str, name: str, repo: Path) -> tuple[str, str] | None:
    """``(node id, test file path)`` of a junit testcase, or ``None`` for an unknown module."""
    found = classname_parts(classname, repo)
    if found is None:
        return None
    path, classes = found
    return "::".join([path, *classes, name]), path


def rows_from_junit(directory: Path, repo: Path, lane_of: dict[str, str]) -> list[dict[str, Any]]:
    """One row per junit testcase, in file order of the XML files."""
    rows: list[dict[str, Any]] = []
    for xml in sorted(directory.glob("*.xml")):
        for case in ET.parse(xml).getroot().iter("testcase"):
            built = node_id(case.get("classname", ""), case.get("name", ""), repo)
            if built is None:
                continue
            nid, path = built
            rows.append(
                {
                    "id": nid,
                    "file": path,
                    "lane": lane_of.get(path, xml.stem),
                    "seconds": float(case.get("time") or 0.0),
                }
            )
    return rows


def write_baseline(path: Path, directory: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "schema": 1,
        "source": str(directory),
        "recorded_at": _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds"),
        "rows": rows,
    }
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(body, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def read_baseline(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def seconds_by_id(data: dict[str, Any]) -> dict[str, float]:
    out: dict[str, float] = {}
    for row in data["rows"]:
        out[row["id"]] = out.get(row["id"], 0.0) + row["seconds"]
    return out


def sums(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """``{"lane": {lane: (tests, seconds)}, "class": {...}}`` for the flight log."""
    by_lane: dict[str, list[float]] = {}
    by_class: dict[str, list[float]] = {}
    for row in data["rows"]:
        name = row["file"].rsplit("/", 1)[1]
        cls = (
            "flow"
            if name.startswith("test_flow_")
            else "ui"
            if name.startswith("test_ui_")
            else "other"
        )
        for table, key in ((by_lane, row["lane"]), (by_class, cls)):
            entry = table.setdefault(key, [0, 0.0])
            entry[0] += 1
            entry[1] += row["seconds"]
    return {
        "lane": {k: (int(v[0]), round(v[1], 1)) for k, v in sorted(by_lane.items())},
        "class": {k: (int(v[0]), round(v[1], 1)) for k, v in sorted(by_class.items())},
    }
