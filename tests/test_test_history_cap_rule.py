"""The new capped-gate rule (M40 F4 Leg 1b, DD3-DD5, DD7): ``cap_rule`` on synthetic ``Inputs``,
the ``cap.inputs``/``cap.run`` split and the ``left out:`` formatter. The rule is switched off at
the gate; these tests are what holds it."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.test_history import cap, cap_render, cap_rule
from scripts.test_map import diff
from scripts.test_map.select import Selection

F = "tests/browser/test_a.py"
G = "tests/browser/test_b.py"
INF = float("inf")


def fn(path: str, name: str) -> str:
    return f"{path}::{name}"


def eng(function: str, *engines: str) -> list[str]:
    return [f"{function}[{e}]" for e in engines]


def params(line=100, per_file=1, edited=10, reserve=30) -> cap_rule.Params:
    return cap_rule.Params(line, per_file, edited, reserve)


def many(path: str, prefix: str, n: int) -> dict[str, list[str]]:
    return {fn(path, f"{prefix}{k}"): [fn(path, f"{prefix}{k}")] for k in range(n)}


def spread(prefix: str, files: int, per_file: int) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for k in range(files):
        out.update(many(f"tests/browser/test_{prefix}{k}.py", "t", per_file))
    return out


def steps(ranked: cap_rule.Ranked) -> list[str]:
    return [p.step for p in ranked.picks]


def narrow(functions: dict[str, list[str]], width: int = 5) -> dict:
    """Function hits and a narrow breadth for every item of *functions*."""
    items = [i for its in functions.values() for i in its]
    return {"function_hits": dict.fromkeys(items, 1), "breadths": {i: [width] for i in items}}


# --- the constants the gate reads ------------------------------------------------------------


def test_the_gate_steps_include_edited_and_the_legacy_steps_do_not() -> None:
    assert cap.STEPS == ("floor", "edited", "change", "in-file", "query", "score")
    assert cap.LEGACY_STEPS == ("floor", "change", "in-file", "query", "score")
    assert cap_rule.RULE_STEPS is cap.STEPS and cap_rule.STEP_EDITED == cap.STEP_EDITED == "edited"


def test_the_parameters_live_in_cap_with_the_approved_values_and_the_rule_re_exports_them() -> None:
    assert cap_rule.Params is cap.Params
    assert cap.PARAMS == cap.Params(
        broad_line=50, change_per_file=1, edited_max=20, query_reserve=30
    )
    assert (cap.BROAD_LINE, cap.CHANGE_PER_FILE, cap.EDITED_MAX, cap.QUERY_RESERVE) == (
        50,
        1,
        20,
        30,
    )
    assert inspect.signature(cap.run).parameters["params"].default is cap.PARAMS


def test_no_params_is_the_old_path_and_params_delegate_to_the_rule() -> None:
    funcs = many(F, "t", 6)
    inp = cap.Inputs(funcs, **narrow(funcs))
    assert cap.rank(inp) == cap.rank(inp, None, None)
    assert set(cap.rank(inp)[1]) == set(cap.LEGACY_STEPS)
    picks, counts = cap.rank(inp, [], params())
    ranked = cap_rule.rank(inp, params())
    assert picks == ranked.picks and counts == ranked.counts
    assert set(counts) == set(cap_rule.RULE_STEPS)
    assert cap.rank(inp)[1]["change"] == 6 and counts["change"] == 6


def test_cap_rule_reads_the_cap_constants_at_call_time_never_by_import() -> None:
    tree = ast.parse(Path(cap_rule.__file__).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.module != "scripts.test_history.cap", "import cap as a module"
    cap_src = Path(cap.__file__).read_text(encoding="utf-8")
    assert "cap_rule" in cap_src.split("def rank(")[1].split("fill = ")[0]  # imported in rank


def test_the_per_file_and_item_limits_are_read_from_cap_at_call_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    funcs = many(F, "t", 30)
    inp = cap.Inputs(funcs, similarity={fn(F, "t0"): 0.5}, files=[F], cap=20)
    base = cap_rule.rank(inp, params(reserve=10, edited=0))
    assert base.counts["query"] >= 3
    monkeypatch.setattr(cap, "QUERY_PER_FILE", 1)
    assert cap_rule.rank(inp, params(reserve=10, edited=0)).counts["query"] == 1
    monkeypatch.setattr(cap, "QUERY_MAX_ITEMS", 2)
    monkeypatch.setattr(cap, "QUERY_PER_FILE", 3)
    assert cap_rule.rank(inp, params(reserve=10, edited=0)).counts["query"] == 2


# --- step 2's order (DD3) ---------------------------------------------------------------------


def order(inp: cap.Inputs, p: cap_rule.Params | None = None) -> list[str]:
    return [s.item for s in cap_rule.step2_order(inp, p or params(50))]


def test_a_narrow_file_level_item_comes_before_a_broad_function_level_one() -> None:
    broad, narrow_f = fn(F, "broad"), fn(G, "narrow")
    inp = cap.Inputs(
        {broad: [broad], narrow_f: [narrow_f]},
        function_hits={broad: 5},
        file_hits={narrow_f: 1},
        breadths={broad: [300], narrow_f: [10]},
    )
    got = cap_rule.step2_order(inp, params(50))
    assert [(s.item, s.level, s.tier) for s in got] == [(narrow_f, "F", 0), (broad, "f", 1)]


def test_function_level_comes_before_file_level_inside_a_tier() -> None:
    f_item, file_item = fn(F, "f"), fn(G, "file")
    inp = cap.Inputs(
        {f_item: [f_item], file_item: [file_item]},
        function_hits={f_item: 1},
        file_hits={file_item: 9},
        breadths={f_item: [20], file_item: [5]},  # the file-level one is the narrower
    )
    assert order(inp) == [f_item, file_item]


def test_change_per_file_spreads_the_first_picks_across_files() -> None:
    a1, a2, a3, b1 = fn(F, "a1"), fn(F, "a2"), fn(F, "a3"), fn(G, "b1")
    inp = cap.Inputs(
        {i: [i] for i in (a1, a2, a3, b1)},
        function_hits=dict.fromkeys((a1, a2, a3, b1), 1),
        breadths={a1: [1], a2: [2], a3: [3], b1: [10]},
    )
    assert order(inp, params(50, per_file=1)) == [a1, b1, a2, a3]
    assert order(inp, params(50, per_file=2)) == [a1, a2, b1, a3]
    assert order(inp, params(50, per_file=3)) == [a1, a2, a3, b1]


def test_the_narrowest_unit_decides_inside_a_pass_then_narrow_hits_then_hits() -> None:
    # narrowest first, even against more hits
    x, y = fn(F, "x"), fn(G, "y")
    inp = cap.Inputs({x: [x], y: [y]}, function_hits={x: 9, y: 1}, breadths={x: [30], y: [5]})
    assert order(inp) == [y, x]
    # equal narrowest: more narrow hits first, even against more hits
    u, v = fn(F, "u"), fn(G, "v")
    inp = cap.Inputs(
        {u: [u], v: [v]},
        function_hits={u: 1, v: 9},
        breadths={u: [5, 6, 7], v: [5, 900]},
    )
    assert order(inp) == [u, v]
    # equal both: more hits, then score
    p, q, r = fn(F, "p"), fn(G, "q"), "tests/browser/test_c.py::r"
    inp = cap.Inputs(
        {p: [p], q: [q], r: [r]},
        function_hits={p: 1, q: 3, r: 1},
        breadths={p: [5], q: [5], r: [5]},
        scores={r: 2},
    )
    assert order(inp) == [q, r, p]


def test_an_item_at_both_levels_is_function_level_with_breadths_counted_over_both() -> None:
    i = fn(F, "i")
    inp = cap.Inputs({i: [i]}, function_hits={i: 2}, file_hits={i: 1}, breadths={i: [5, 600]})
    assert cap_rule.step2_order(inp, params(100)) == [cap_rule.Step2(i, "f", 2, 0, 5, 1)]
    assert cap_rule.step2_order(inp, params(1000))[0].narrow_hits == 2


def test_an_item_with_no_breadths_is_broad_and_still_listed() -> None:
    i, gone = fn(F, "i"), "tests/browser/other.py::gone"
    inp = cap.Inputs({i: [i]}, function_hits={i: 1, gone: 4})  # gone is no candidate
    got = cap_rule.step2_order(inp, params(50))
    assert got == [cap_rule.Step2(i, "f", 1, 1, INF, 0)]
    ranked = cap_rule.rank(inp, params(50))
    assert [p.reason for p in ranked.picks] == ["change:0/1f/b-"]


def test_the_change_reason_names_score_hits_level_tier_and_narrowest() -> None:
    a, b = fn(F, "a"), fn(G, "b")
    inp = cap.Inputs(
        {a: [a], b: [b]},
        function_hits={a: 3},
        file_hits={b: 2},
        breadths={a: [40, 9], b: [700]},
        scores={a: 2},
    )
    got = cap_rule.rank(inp, params(50))
    assert [(p.item, p.reason) for p in got.picks] == [
        (a, "change:2/3f/n9"),
        (b, "change:0/2F/b700"),
    ]


# --- the budget (DD4, DD5) --------------------------------------------------------------------


def test_edited_picks_come_right_after_the_floors_up_to_edited_max_items() -> None:
    e1, e2, e3 = fn(F, "e1"), fn(F, "e2"), fn(F, "e3")
    floor = fn(G, "floor")
    funcs = {e1: [e1], e2: [e2], e3: [e3], floor: [floor]}
    inp = cap.Inputs(
        funcs,
        floors=[("security", "s", [floor])],
        run_floors=True,
        edited=[e1, e2, e3],
        files=[F],
        function_hits={floor: 1},
        breadths={floor: [5]},
    )
    got = cap_rule.rank(inp, params(edited=2))
    assert [(p.step, p.reason, p.item) for p in got.picks] == [
        ("floor", "floor:security:s", floor),
        ("edited", f"edited:{F}", e1),
        ("edited", f"edited:{F}", e2),
        ("in-file", "in-file:edited", e3),  # the rest stay in 3a, as today
    ]
    assert got.counts["edited"] == 2 and got.picked["edited"] == 3  # a leftover is edited
    assert got.picked["in-file"] == 0


def test_an_edited_function_is_all_or_nothing_and_a_later_one_may_still_fit() -> None:
    x1, w, x2 = fn(F, "x1"), fn(F, "w"), fn(F, "x2")
    inp = cap.Inputs({x1: [x1], w: eng(w, "chromium", "webkit"), x2: [x2]}, edited=[x1, w, x2])
    got = cap_rule.rank(inp, params(edited=2))
    assert [p.item for p in got.picks if p.step == "edited"] == [x1, x2]
    assert [p.item for p in got.picks if p.step == "in-file"] == eng(w, "chromium", "webkit")


def test_a_full_change_has_no_edited_picks() -> None:
    e1 = fn(F, "e1")
    inp = cap.Inputs({e1: [e1]}, edited=[e1], by_score=True)
    assert cap_rule.rank(inp, params()).counts["edited"] == 0


def test_the_reserve_is_the_query_reserve_less_what_floors_and_edited_leave() -> None:
    floors = [("security", f"s{k}", [fn(G, f"s{k}")]) for k in range(4)]
    funcs = {fn(G, f"s{k}"): [fn(G, f"s{k}")] for k in range(4)}
    funcs.update(many(F, "e", 3))
    sim = {fn(F, "e0"): 0.5}
    inp = cap.Inputs(
        funcs,
        floors=floors,
        run_floors=True,
        edited=[fn(F, f"e{k}") for k in range(3)],
        similarity=sim,
        cap=20,
    )
    got = cap_rule.rank(inp, params(edited=10, reserve=30))
    assert got.free == 16 and got.counts["edited"] == 3
    assert got.reserve == 13  # min(30, 16 - 3)
    assert cap_rule.rank(inp, params(edited=10, reserve=5)).reserve == 5


def test_the_reserve_is_zero_with_no_similarity_nothing_triggered_or_no_room() -> None:
    funcs = many(F, "t", 5)
    hit = narrow(funcs)
    assert cap_rule.rank(cap.Inputs(funcs, **hit), params()).reserve == 0  # no query
    quiet = cap.Inputs(funcs, similarity={fn(F, "t0"): 0.9})  # a query alone triggers nothing
    got = cap_rule.rank(quiet, params())
    assert got.reserve == 0 and got.picks == []
    floors = [("security", "s", [fn(G, "s")])]
    full = cap.Inputs(
        {**funcs, fn(G, "s"): [fn(G, "s")]},
        floors=floors,
        run_floors=True,
        similarity={fn(F, "t0"): 0.9},
        cap=1,
    )
    got = cap_rule.rank(full, params())
    assert got.free == 0 and got.reserve == 0 and steps(got) == ["floor"]


def test_step_2_stops_at_what_the_reserve_leaves_and_3b_takes_its_reserve() -> None:
    funcs = spread("s", 6, 10)
    funcs.update(spread("q", 20, 3))
    queries = {i: 1.0 - 0.01 * n for n, i in enumerate(i for i in funcs if "test_q" in i)}
    inp = cap.Inputs(funcs, similarity=queries, cap=40, **narrow(spread("s", 6, 10)))
    got = cap_rule.rank(inp, params(edited=0, reserve=10))
    assert got.free == 40 and got.reserve == 10
    assert got.counts["change"] == 30 and got.counts["query"] == 10
    assert sum(got.counts.values()) == 40 and all("test_q" in p.item for p in got.picks[30:])


def test_the_give_back_goes_to_step_2_then_3a_then_3b_up_to_the_query_maximum() -> None:
    funcs = {**many(F, "s", 2), **many(G, "i", 5), **spread("q", 20, 3)}
    queries = {i: 0.9 for i in funcs if "test_q" in i}
    inp = cap.Inputs(
        funcs,
        similarity=queries,
        files=[G],
        cap=30,
        **narrow(many(F, "s", 2)),
    )
    got = cap_rule.rank(inp, params(edited=0, reserve=10))
    assert got.counts == {
        "floor": 0,
        "edited": 0,
        "change": 2,
        "in-file": 5,
        "query": 23,
        "score": 0,
    }
    # fill order was change, query (forward), then in-file, query; the picks are sorted by step
    assert steps(got) == ["change"] * 2 + ["in-file"] * 5 + ["query"] * 23
    assert [p.step for p in got.picks] == sorted(steps(got), key=cap_rule.RULE_STEPS.index)


def test_step_2_continues_into_slots_the_query_could_not_use() -> None:
    funcs = many(F, "s", 30)  # one file: 3b takes at most QUERY_PER_FILE of it
    inp = cap.Inputs(funcs, similarity={fn(F, "s0"): 0.5}, cap=20, **narrow(funcs))
    got = cap_rule.rank(inp, params(edited=0, reserve=10))
    assert got.counts["query"] == cap.QUERY_PER_FILE == 3
    assert got.counts["change"] == 17 and len(got.picks) == 20  # 10 forward, 7 given back


def test_under_chromium_a_flooded_step_2_still_leaves_3b_its_reserve() -> None:
    funcs = {**spread("s", 20, 10), **spread("q", 20, 3), **many(F, "e", 10)}
    funcs.update({fn(G, f"fl{k}"): [fn(G, f"fl{k}")] for k in range(26)})
    floors = [("security", f"fl{k}", [fn(G, f"fl{k}")]) for k in range(26)]
    queries = {i: 0.8 for i in funcs if "test_q" in i}
    inp = cap.Inputs(
        funcs,
        engines=("chromium",),
        floors=floors,
        run_floors=True,
        edited=[fn(F, f"e{k}") for k in range(10)],
        files=[F],
        similarity=queries,
        **narrow(spread("s", 20, 10)),
    )
    got = cap_rule.rank(inp, params(line=100, edited=10, reserve=30))
    assert got.counts == {
        "floor": 26,
        "edited": 10,
        "change": 34,
        "in-file": 0,
        "query": 30,
        "score": 0,
    }
    assert got.reserve == 30 and got.free == 74


def test_under_both_engines_the_query_gets_at_least_reserve_minus_one() -> None:
    q = {fn(f"tests/browser/test_q{k}.py", "t"): [] for k in range(10)}
    funcs = {**spread("s", 8, 5), **{f: eng(f, "chromium", "webkit") for f in q}}
    inp = cap.Inputs(
        funcs,
        similarity={f: 0.7 for f in q},
        cap=20,
        **narrow(spread("s", 8, 5)),
    )
    got = cap_rule.rank(inp, params(edited=0, reserve=5))
    assert got.counts["query"] >= 5 - 1  # an odd reserve strands one slot


def test_score_runs_last_and_on_full_only() -> None:
    a, b = fn(F, "a"), fn(F, "b")
    funcs = {a: [a], b: [b]}
    full = cap.Inputs(funcs, scores={a: 3, b: 1}, by_score=True, run_floors=True)
    got = cap_rule.rank(full, params())
    assert [(p.step, p.reason) for p in got.picks] == [("score", "score:3"), ("score", "score:1")]
    assert cap_rule.rank(cap.Inputs(funcs, scores={a: 3, b: 1}), params()).picks == []


def test_run_floors_false_picks_no_floor_and_leaves_every_slot_free() -> None:
    a = fn(F, "a")
    inp = cap.Inputs({a: [a]}, floors=[("security", "s", [a])], cap=7, function_hits={a: 1})
    got = cap_rule.rank(inp, params())
    assert got.free == 7 and got.counts["floor"] == 0 and steps(got) == ["change"]


def test_a_skipped_group_is_a_warning() -> None:
    a, w = fn(F, "a"), fn(F, "w")
    inp = cap.Inputs({a: [a], w: eng(w, "chromium", "webkit")}, edited=[a, w], cap=2)
    warnings: list[str] = []
    cap_rule.rank(inp, params(edited=10), warnings)
    assert any("skipped 2 item(s) of edited" in x for x in warnings)


# --- the conditional area floor (DD7) ---------------------------------------------------------


def area_inputs(**kw) -> cap.Inputs:
    chats, e1, e2, other, sec = (fn(F, n) for n in ("chats", "e1", "e2", "other", "sec"))
    funcs = {f: [f] for f in (chats, e1, e2, other, sec)}
    base = {
        "functions": funcs,
        "floors": [
            ("area", "chats", [chats]),
            ("area", "api-errors", [e1]),
            ("area", "api-errors", [e2]),
            ("security", "oauth", [sec]),
        ],
        "run_floors": True,
        "area_functions": {"chats": {chats}, "api-errors": {e1, e2}, "other": {other}},
        "area_names": ("chats", "api-errors", "other"),
        "reached": {chats: 900, e1: 40},
    }
    return cap.Inputs(**{**base, **kw})


def floor_reasons(ranked: cap_rule.Ranked) -> list[str]:
    return [p.reason for p in ranked.picks if p.step == "floor"]


def test_an_area_runs_when_its_floor_test_is_reached_and_security_always_runs() -> None:
    got = cap_rule.rank(area_inputs(), params(line=100))
    assert floor_reasons(got) == [
        "floor:area:api-errors",
        "floor:area:api-errors",
        "floor:security:oauth",
    ]
    assert got.areas_run == 1 and got.areas_total == 3 and got.candidates["area"] == 2


def test_areas_count_by_distinct_name_not_by_mark() -> None:
    inp = area_inputs()  # api-errors has two marks and only the first is reached
    got = cap_rule.rank(inp, params(line=100))
    assert got.areas_run == 1  # two groups ran, one name
    wider = cap_rule.rank(inp, params(line=1000))  # chats is reached at 900 too
    assert wider.areas_run == 2 and wider.candidates["area"] == 1


def test_the_line_is_inclusive_and_a_missing_reached_entry_is_not_reached() -> None:
    assert "floor:area:chats" in floor_reasons(cap_rule.rank(area_inputs(), params(line=900)))
    assert "floor:area:chats" not in floor_reasons(cap_rule.rank(area_inputs(), params(line=899)))
    got = cap_rule.rank(area_inputs(reached={}), params(line=500))
    assert floor_reasons(got) == ["floor:security:oauth"] and got.areas_run == 0


@pytest.mark.parametrize("why", ["full", "error", "no-base", "unmeasured"])
def test_every_area_runs_with_its_reason_when_the_gate_cannot_tell(why: str) -> None:
    got = cap_rule.rank(area_inputs(all_areas=why, reached={}), params(line=50))
    assert floor_reasons(got) == [
        f"floor:area:chats:{why}",
        f"floor:area:api-errors:{why}",
        f"floor:area:api-errors:{why}",
        "floor:security:oauth",
    ]
    assert got.areas_run == 2 and got.candidates["area"] == 1  # "other" has no group here


# --- the survey's and the gate's reading of the rule ------------------------------------------


def test_candidates_and_picked_count_what_each_step_could_have_taken() -> None:
    funcs = {**many(F, "s", 12), **many(G, "i", 4), **many("tests/browser/test_e.py", "e", 3)}
    inp = cap.Inputs(
        funcs,
        edited=[fn("tests/browser/test_e.py", f"e{k}") for k in range(3)],
        files=[G, "tests/browser/test_e.py"],
        cap=10,
        **narrow(many(F, "s", 12)),
    )
    got = cap_rule.rank(inp, params(edited=2, reserve=0))
    assert got.candidates == {"change": 12, "edited": 3, "in-file": 4, "area": 0}
    assert got.picked["edited"] == 2 and got.counts["change"] == 8


def test_left_out_line_names_the_query_only_on_a_shortfall_and_the_steps_that_left_out() -> None:
    ranked = cap_rule.Ranked(
        counts={"query": 12},
        candidates={"change": 2244, "edited": 98, "in-file": 10, "area": 6},
        picked={"change": 74, "edited": 20, "in-file": 10},
        reserve=30,
        areas_run=7,
        areas_total=13,
    )
    assert cap_render.left_out_line(ranked) == (
        "left out: change 2,170 of 2,244, edited 78 of 98, query short: 12 of reserve 30, "
        "area floor 6 of 13 not reached"
    )
    # a query that met or beat its reserve (the give-back can raise it) is not "left out"
    for got_query in (30, 40):
        met = cap_rule.Ranked(counts={"query": got_query}, reserve=30, areas_run=13, areas_total=13)
        assert cap_render.left_out_line(met) is None
    nothing = cap_rule.Ranked(
        candidates={"change": 5, "edited": 0, "in-file": 0},
        picked={"change": 5},
        areas_run=13,
        areas_total=13,
    )
    assert cap_render.left_out_line(nothing) is None
    only_infile = cap_rule.Ranked(candidates={"in-file": 9}, picked={"in-file": 4})
    assert cap_render.left_out_line(only_infile) == "left out: in-file 5 of 9"


def _ranked_capped() -> cap.Capped:
    ranked = cap_rule.Ranked(
        counts={"query": 12},
        candidates={"change": 2244, "edited": 98, "in-file": 10, "area": 6},
        picked={"change": 74, "edited": 20, "in-file": 10},
        reserve=30,
        areas_run=7,
        areas_total=13,
    )
    return cap.Capped(
        engines=["chromium"], query="q", ranked=ranked, children=[[F]], child_seconds=[1.0]
    )


def test_the_capped_file_json_and_explain_carry_what_was_left_out() -> None:
    import json

    capped = _ranked_capped()
    text = cap_render.capped_text(capped).splitlines()
    assert text[2:4] == ["# query: q", "# candidates: change=2244 in-file=10 edited=98 area=7/13"]
    data = json.loads(cap_render.as_json(capped, {}))
    # "area" is the areas RUN (7), never ranked.candidates["area"] (the entries not run, 6)
    assert data["candidates"] == {
        "change": 2244,
        "in-file": 10,
        "edited": 98,
        "area": 7,
        "area_total": 13,
    }
    assert data["reserve"] == 30 and data["left_out"].startswith("left out: change 2,170 of 2,244")
    lines = cap_render.summary(capped)
    assert lines[0].startswith("cap: ") and lines[1] == data["left_out"]


def test_without_a_ranking_the_capped_file_and_json_have_no_candidates() -> None:
    import json

    bare = cap.Capped(engines=["chromium"], query="q")
    assert "candidates" not in cap_render.capped_text(bare)
    data = json.loads(cap_render.as_json(bare, {}))
    assert data["left_out"] is None and data["candidates"] is None and data["reserve"] is None
    assert not any(line.startswith("left out:") for line in cap_render.summary(bare))
    quiet = _ranked_capped()
    quiet.ranked = cap_rule.Ranked(areas_run=13, areas_total=13)
    assert json.loads(cap_render.as_json(quiet, {}))["left_out"] is None


# --- the cap.inputs / cap.run split and the new Inputs fields ----------------------------------


def test_all_areas_has_one_why_in_a_fixed_order() -> None:
    change = diff.Change(base="b" * 40, new_rev=None, files=[])
    hits = SimpleNamespace(error=None, unmeasured=[], added=[])
    assert cap._all_areas(Selection(), change, hits) == ""
    assert cap._all_areas(Selection(unmeasured_trigger=True), change, hits) == "unmeasured"
    assert cap._all_areas(Selection(), change, SimpleNamespace(**{**vars(hits), "added": ["x"]}))
    assert cap._all_areas(Selection(), change, SimpleNamespace(**{**vars(hits), "error": "e"})) == (
        "error"
    )
    assert cap._all_areas(Selection(), diff.Change(base=None), hits) == "no-base"
    assert cap._all_areas(Selection(), diff.Change(full_reason="x"), hits) == "no-base"
    assert cap._all_areas(Selection(), change, None) == ""
    full = Selection(unmeasured_trigger=True)
    full.set_full("because")
    assert cap._all_areas(full, diff.Change(base=None), hits) == "full"
    # the first that holds wins: no base before an error before an unmeasured trigger
    both = SimpleNamespace(error="e", unmeasured=["x"], added=[])
    assert cap._all_areas(Selection(unmeasured_trigger=True), change, both) == "error"


def test_floors_also_return_the_floor_functions_per_area_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    a, b, c, d = (fn(F, n) for n in "abcd")
    marks = [
        SimpleNamespace(id=a, kind="area", name="api-errors", cases=None, error=None),
        SimpleNamespace(id=b, kind="area", name="api-errors", cases=None, error=None),
        SimpleNamespace(id=c, kind="area", name="chats", cases=None, error=None),
        SimpleNamespace(id=d, kind="security", name="oauth", cases=None, error=None),
    ]
    monkeypatch.setattr(cap.testfiles, "floor_marks", lambda path, src: marks)
    monkeypatch.setattr(cap, "_read", lambda repo, path: "")
    functions = {f: [f] for f in (a, b, c, d)}
    records = [{"file": F, "marks": ["floor"]}]
    groups, by_area = cap._floors(Path("."), records, functions, [])
    assert [(k, n) for k, n, _i in groups].count(("area", "api-errors")) == 2
    assert by_area == {"api-errors": {a, b}, "chats": {c}}  # security is no area


def test_run_is_inputs_plus_the_rank_and_the_finish(monkeypatch: pytest.MonkeyPatch) -> None:
    funcs = many(F, "t", 4)
    inp = cap.Inputs(funcs, default_seconds=2.0, **narrow(funcs))
    shell = cap.Capped(query="q", engines=["chromium"])
    seen: dict = {}

    def fake_inputs(repo, sel, change, **kw):
        seen.update(kw)
        return shell, inp

    monkeypatch.setattr(cap, "inputs", fake_inputs)
    out = cap.run(Path("."), Selection(), diff.Change(), query="q", cap=50, floors=False)
    assert out is shell and seen["query"] == "q" and seen["cap"] == 50 and seen["floors"] is False
    assert [p.step for p in out.picks] == ["change"] * 4 and out.counts["change"] == 4
    assert out.step2_functions == 4 and out.seconds >= 0
    assert len(out.children) == cap.CHILDREN
    assert max(out.child_seconds) == 8.0  # four unmeasured items at the inputs' own default 2.0


def test_query_picks_take_an_explicit_limit_and_default_to_the_constant() -> None:
    funcs = spread("q", 5, 3)
    inp = cap.Inputs(funcs, similarity={i: 0.5 for i in funcs}, files=["x"])
    fill = cap._Filler(100)
    cap._query_picks(inp, fill, limit=4)
    assert fill.counts["query"] == 4
    cap._query_picks(inp, fill)  # the default: QUERY_MAX_ITEMS, the rest of the 15
    assert fill.counts["query"] == 15
