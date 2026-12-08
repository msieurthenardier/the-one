"""The redundancy shortlister on synthetic stores (Mission 39 / Flight 2 / Leg 1). No browser.

Usage is given as id ranges, so a cover is easy to read: python ids 0-999 are "lines", js ids
are shifted past ``PY_SIZE`` by the loader.
"""

from __future__ import annotations

import random
from typing import Any

import pytest

from scripts.test_map import redundancy as red
from scripts.test_map.redundancy import Unit

PY_SIZE = 4000
HEADER: dict[str, Any] = {
    "py_size": PY_SIZE,
    "py_files": ["the_one/a.py"],
    "py_base": [0],
    "js_ids": [["the_one/interfaces/web/static/js/m.js", i, i] for i in range(1, 41)],
}


def rec(
    name: str,
    py: list[int] | None = None,
    js: list[int] | None = None,
    *,
    file: str = "tests/browser/test_flow_x.py",
    lane: str = "chats",
    jsn: int | None = None,
    eng: tuple[str, ...] = ("chromium",),
    out: str = "passed",
    shared: bool = False,
    marks: tuple[str, ...] = (),
) -> dict[str, Any]:
    nodeid = f"{file}::{name}"
    return {
        "id": nodeid,
        "base": nodeid.split("[", 1)[0],
        "file": file,
        "lane": lane,
        "py": py or [],
        "js": js or [],
        "jsn": jsn if jsn is not None else (1 if js else 0),
        "eng": list(eng),
        "out": out,
        "shared": shared,
        "marks": list(marks),
    }


def units(records: list[dict[str, Any]], smoke: set[str] | None = None) -> dict[str, Unit]:
    secs = {r["id"]: 10.0 for r in records}
    loaded = red.load_units(HEADER, records, secs, smoke or set())
    red.classify(loaded)
    return {u.base.split("::", 1)[1]: u for u in loaded}


def names(covers: list[Unit]) -> list[str]:
    return sorted(c.base.split("::")[-1] for c in covers)


# ── masks ──────────────────────────────────────────────────────────────────


def test_mask_of_matches_a_set_for_ranges_across_byte_edges() -> None:
    rng = random.Random(7)
    for _ in range(50):
        ids = sorted(rng.sample(range(200), rng.randint(0, 60)))
        flat: list[int] = []
        for i in ids:
            if flat and i == flat[-1] + 1:
                flat[-1] = i
            else:
                flat += [i, i]
        assert set(red.bits_of(red.mask_of(flat, 40))) == set(ids)
    assert set(red.bits_of(red.mask_of([5, 20], 4))) == set(range(5, 21))


# ── the classes ────────────────────────────────────────────────────────────


def test_startup_only_when_the_distinctive_set_is_empty_and_never_a_cover() -> None:
    t = units(
        [
            rec("t_empty", jsn=0),
            rec("t_floor_only", jsn=9),
            rec("t_real", [10, 20], [0, 1]),
        ]
    )
    assert t["t_empty"].klass == "startup-only" and t["t_empty"].reason == "browserless"
    assert t["t_floor_only"].klass == "startup-only"
    assert t["t_floor_only"].reason == "no usage beyond the floor"
    assert t["t_real"].klass == "keep"  # an empty unit covers nothing
    assert t["t_real"].covers == []


def test_contained_needs_both_kinds_covered_by_one_unit() -> None:
    t = units(
        [
            rec("t_small", [10, 20], [0, 1]),
            rec("t_big", [0, 50], [0, 5]),
            rec("t_js_miss", [0, 50], [1, 5]),  # python holds t_small, JS lacks id 0
        ]
    )
    assert t["t_small"].klass == "contained"
    assert names(t["t_small"].covers) == ["t_big"]  # t_js_miss holds one kind only
    t = units([rec("t_small", [10, 20], [0, 1]), rec("t_js_miss", [0, 50], [1, 5])])
    assert t["t_small"].klass == "keep"


def test_contained_needs_a_non_empty_distinctive_set() -> None:
    t = units([rec("t_empty", jsn=0), rec("t_big", [0, 50], [0, 5])])
    assert t["t_empty"].klass == "startup-only"  # an empty set is a subset of everything
    assert t["t_empty"].covers == []


def test_union_covers_every_element_with_at_most_three_others() -> None:
    t = units([rec("t_u", [10, 29]), rec("t_a", [0, 19]), rec("t_b", [20, 39])])
    assert t["t_u"].klass == "union"
    assert names(t["t_u"].covers) == ["t_a", "t_b"]
    # four disjoint quarters need four covers: more than three is a keep
    t = units(
        [
            rec("t_u", [0, 39]),
            rec("t_a", [0, 9]),
            rec("t_b", [10, 19]),
            rec("t_c", [20, 29]),
            rec("t_d", [30, 39]),
        ]
    )
    assert t["t_u"].klass == "keep"
    assert len(t["t_u"].covers) <= red.MAX_COVERS
    # three covers are enough
    t = units([rec("t_u", [0, 29]), rec("t_a", [0, 9]), rec("t_b", [10, 19]), rec("t_c", [20, 29])])
    assert t["t_u"].klass == "union" and len(t["t_u"].covers) == 3


def test_a_cover_is_never_the_candidate_or_its_siblings() -> None:
    t = units(
        [
            rec("t_p[a]", [0, 9]),
            rec("t_p[b]", [0, 99]),  # the same unit as t_p[a]: one base id, usage united
            rec("t_other", [0, 4]),
        ]
    )
    assert set(t) == {"t_p", "t_other"}
    assert len(t["t_p"].ids) == 2
    assert t["t_other"].klass == "contained" and names(t["t_other"].covers) == ["t_p"]
    assert t["t_p"].klass == "keep"  # its own parameters do not count as covers


def test_near_is_within_two_percent_and_twenty_ids_and_a_miss_is_a_keep() -> None:
    t = units([rec("t_n", [0, 999]), rec("t_v", [0, 979])])  # 1000 ids: 2% is 20
    assert t["t_n"].klass == "near" and t["t_n"].uncovered == 20
    t = units([rec("t_n", [0, 999]), rec("t_v", [0, 978])])  # 21 uncovered: one past the line
    assert t["t_n"].klass == "keep"
    t = units([rec("t_n", [0, 2499]), rec("t_v", [0, 2479])])  # 2% of 2500 is 50, the cap is 20
    assert t["t_n"].klass == "near"
    t = units([rec("t_n", [0, 2499]), rec("t_v", [0, 2478])])
    assert t["t_n"].klass == "keep"


def test_a_union_cover_set_also_counts_toward_near() -> None:
    t = units([rec("t_n", [0, 999]), rec("t_a", [0, 400]), rec("t_b", [401, 979])])
    assert t["t_n"].klass == "near" and len(t["t_n"].covers) == 2


def test_browserless_hint_flags_server_only_usage_without_deciding() -> None:
    t = units([rec("t_api", [5, 9], jsn=0)])
    assert t["t_api"].klass == "keep" and t["t_api"].hint is True


# ── exclusions ─────────────────────────────────────────────────────────────


def test_a_parametrized_test_is_one_unit_with_the_union_of_its_parameters() -> None:
    t = units([rec("t_p[a]", [0, 4]), rec("t_p[b]", [5, 9]), rec("t_q", [0, 9])])
    assert set(t) == {"t_p", "t_q"}
    assert t["t_p"].klass == "contained" and t["t_q"].klass == "contained"  # equal sets


def test_engine_variants_are_covered_only_by_a_test_running_the_same_engines() -> None:
    webkit = rec("t_w", [0, 9], eng=("webkit",))
    t = units([webkit, rec("t_c", [0, 99], eng=("chromium",))])
    assert t["t_w"].klass == "keep"
    t = units([webkit, rec("t_both", [0, 99], eng=("chromium", "webkit"))])
    assert t["t_w"].klass == "contained"
    t = units([rec("t_c", [0, 9]), rec("t_both", [0, 99], eng=("chromium", "webkit"))])
    assert t["t_c"].klass == "contained"  # a cover that runs more engines is fine


@pytest.mark.parametrize("bad", ["failed", "error", "skipped", "xfailed", "xpassed", "no-call"])
def test_unrun_tests_are_neither_candidates_nor_covers(bad: str) -> None:
    t = units([rec("t_x", [0, 9], out=bad), rec("t_y", [0, 9]), rec("t_z", [0, 99])])
    assert t["t_x"].klass == "keep" and t["t_x"].reason.startswith("not passed")
    assert names(t["t_y"].covers) == ["t_z"]  # t_x is not a cover
    t = units([rec("t_x", [0, 99], out=bad), rec("t_y", [0, 9])])
    assert t["t_y"].klass == "keep"


def test_incomplete_and_popup_tests_are_excluded() -> None:
    t = units(
        [
            rec("t_inc", [0, 9], marks=("incomplete",)),
            rec("t_pop", [0, 9], marks=("popup",)),
            rec("t_cov", [0, 99], marks=("incomplete",)),
            rec("t_y", [0, 9]),
        ]
    )
    assert t["t_inc"].reason == "incomplete recording"
    assert t["t_pop"].reason.startswith("popup")
    assert t["t_y"].klass == "keep"  # the only cover is incomplete


def test_a_shared_server_unit_is_compared_by_js_only_and_never_covers_server_usage() -> None:
    t = units(
        [
            rec("t_s", [], [0, 1], shared=True),
            rec("t_big", [0, 9], [0, 5]),
            rec("t_c", [0, 9], [0, 1]),
            rec("t_s2", [], [0, 9], shared=True),  # holds t_c's JS but none of its server lines
        ]
    )
    assert t["t_s"].klass == "contained"  # its JS alone is the evidence
    assert "server usage unknown" in red._unit_json(HEADER, t["t_s"])["note"]
    assert t["t_c"].klass == "contained"
    assert names(t["t_c"].covers) == ["t_big"]


def test_a_shared_server_unit_with_no_distinctive_js_is_kept_not_startup_only() -> None:
    t = units([rec("t_s", [], [], shared=True)])
    assert t["t_s"].klass == "keep" and "unknown" in t["t_s"].reason


def test_a_smoke_test_is_kept_by_rule_but_may_still_cover() -> None:
    records = [rec("t_smoke", [0, 9]), rec("t_x", [0, 4]), rec("t_big", [0, 99])]
    t = units(records, smoke={"tests/browser/test_flow_x.py::t_smoke"})
    assert t["t_smoke"].klass == "keep" and "smoke" in t["t_smoke"].reason
    assert t["t_x"].klass == "contained"
    assert names(t["t_x"].covers) == ["t_big", "t_smoke"]


def test_a_smoke_unit_with_no_distinctive_usage_is_keep_not_startup_only() -> None:
    t = units([rec("t_smoke")], smoke={"tests/browser/test_flow_x.py::t_smoke"})
    assert t["t_smoke"].klass == "keep"
    assert "smoke" in t["t_smoke"].reason


# ── the report ─────────────────────────────────────────────────────────────


def test_summary_share_divert_and_the_split_trigger() -> None:
    records = [rec("t_small", [10, 20]), rec("t_big", [0, 50]), rec("t_far", [100, 200])]
    loaded = red.load_units(HEADER, records, {r["id"]: 10.0 for r in records}, set())
    red.classify(loaded)
    s = red.summarize(loaded)
    assert s["scope_seconds"] == 30.0
    assert s["candidates"] == {"units": 1, "files": 1, "seconds": 10.0, "share": 0.3333}
    assert s["divert"] is False
    assert s["split"]["triggered"] is False
    few = red.summarize([Unit("a::t", "a.py", "chats", seconds=100.0), loaded[0]])
    assert few["divert"] is True  # no candidate holds 5% of the time
    many = [
        Unit(f"f{i}.py::t", f"f{i}.py", "chats", ids=["x"], seconds=1.0, klass="contained")
        for i in range(red.SPLIT_FILES + 1)
    ]
    assert red.summarize(many)["split"]["triggered"] is True


def test_report_renders_the_divert_line_first() -> None:
    records = [rec("t_a", [0, 9]), rec("t_b", [0, 99])]
    loaded = red.load_units(HEADER, records, {r["id"]: 1.0 for r in records}, set())
    red.classify(loaded)
    result = {
        "store": {"commit": "abcdef123", "recorded_at": "now"},
        "excluded_files": {"tests/browser/test_ui_x.py": "no spawner"},
        "in_scope_files": 1,
        "summary": red.summarize(loaded),
        "units": [red._unit_json(HEADER, u) for u in loaded],
    }
    text = red.render_markdown(result)
    assert text.splitlines()[2].startswith(("**DIVERT", "Divert criterion not met"))
    assert "## Leg 2 split inputs" in text and "test_ui_x.py" in text
    assert '"base"' in red.render_json(result)
