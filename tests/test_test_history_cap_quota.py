"""The query slots and the candidate order under a doodlebug ranking (sortie 31 DD2 Rule B, DD3):
``cap_quota`` and ``cap_rule`` on synthetic ``Inputs`` that carry ``file_rank``. Pure: no process,
no catalog. The tests of the legacy path (no ``file_rank``) are in ``test_test_history_cap.py``;
the reserve and give-back rule is tested here and in ``test_test_history_cap_rule.py``."""

from __future__ import annotations

import re

from scripts.test_history import cap, cap_quota, cap_render, cap_rule, classify

INF = float("inf")
TRIGGER = ["tests/none.py"]  # a picked file with no function: triggers the change, picks nothing


def fn(path: str, name: str) -> str:
    return f"{path}::{name}"


def path_of(k: int) -> str:
    return f"tests/browser/test_f{k:02d}.py"


def params(line=100, per_file=1, edited=10, reserve=30) -> cap_rule.Params:
    return cap_rule.Params(line, per_file, edited, reserve)


def build(counts: list[int], *, engines=("chromium",), ranked=True, **kw) -> cap.Inputs:
    """Files f00, f01, ... with ``counts[k]`` functions each; file k has rank k + 1."""
    functions: dict[str, list[str]] = {}
    for k, n in enumerate(counts):
        for j in range(n):
            f = fn(path_of(k), f"t{j:02d}")
            functions[f] = [f"{f}[{e}]" for e in engines] if len(engines) == 2 else [f]
    rank = {path_of(k): k + 1 for k in range(len(counts))} if ranked else {}
    kw.setdefault("files", TRIGGER)
    kw.setdefault("cap", 100)
    return cap.Inputs(functions, engines=tuple(engines), file_rank=rank, **kw)


def per_file(ranked: cap_rule.Ranked, step: str = "query") -> list[int]:
    """Functions picked in *step* per file, files in order of their first pick."""
    seen: dict[str, set[str]] = {}
    for p in ranked.picks:
        if p.step == step:
            seen.setdefault(classify.file_of(p.item), set()).add(classify.base_of(p.item))
    return [len(v) for v in seen.values()]


def run_ledger(inp: cap.Inputs, *limits: int, fill=None):
    fill = fill or cap._Filler(inp.cap, cap_rule.RULE_STEPS)
    ledger = cap_quota.Ledger(inp, cap_rule.step2_order(inp, params()))
    for limit in limits:
        ledger.run(fill, limit)
    return ledger, fill


def by_file(fill: cap._Filler) -> dict[str, int]:
    out: dict[str, set[str]] = {}
    for p in fill.picks:
        out.setdefault(classify.file_of(p.item), set()).add(classify.base_of(p.item))
    return {k: len(v) for k, v in out.items()}


# --- the reserve and where Rule B runs ----------------------------------------------------------


def test_the_reserve_opens_on_a_file_rank_when_the_change_triggers() -> None:
    ranked = cap_rule.rank(build([5]), params())
    assert ranked.reserve == 30 and ranked.free == 100
    assert cap_rule.rank(build([5], files=[]), params()).reserve == 0  # nothing triggers
    none = cap.Inputs(build([5]).functions, files=TRIGGER)  # no rank: no reserve at all
    assert cap_rule.rank(none, params()).reserve == 0
    # the reserve is still min(query_reserve, free - edited)
    assert cap_rule.rank(build([5], cap=12), params(reserve=30)).reserve == 12


def test_rule_b_runs_only_with_a_file_rank_and_with_none_there_is_no_query_step() -> None:
    funcs = build([3]).functions
    none = cap_rule.rank(cap.Inputs(funcs, files=TRIGGER), params())
    assert none.counts["query"] == 0 and not any(p.step == "query" for p in none.picks)
    new = [p.reason for p in cap_rule.rank(build([3]), params()).picks]
    assert new and all(re.fullmatch(r"query:1/(hit|passage|order)", r) for r in new)


# --- the quota sequences ------------------------------------------------------------------------


def test_one_engine_quotas_are_8_6_4_3_2_2_then_1_for_every_later_file(monkeypatch) -> None:
    monkeypatch.setattr(cap, "QUERY_MAX_ITEMS", 30)
    got = cap_rule.rank(build([10] * 14), params(reserve=30))
    assert per_file(got) == [8, 6, 4, 3, 2, 2, 1, 1, 1, 1, 1]
    assert got.counts["query"] == 30


def test_both_engines_quotas_are_4_3_2_2_1_1_then_1_and_cost_two_items(monkeypatch) -> None:
    monkeypatch.setattr(cap, "QUERY_MAX_ITEMS", 30)
    inp = build([10] * 14, engines=("chromium", "webkit"))
    got = cap_rule.rank(inp, params(reserve=30))
    assert per_file(got) == [4, 3, 2, 2, 1, 1, 1, 1]  # 15 functions, 30 items
    assert got.counts["query"] == 30


def test_an_odd_reserve_under_both_engines_strands_one_item(monkeypatch) -> None:
    monkeypatch.setattr(cap, "QUERY_MAX_ITEMS", 5)
    got = cap_rule.rank(build([10] * 3, engines=("chromium", "webkit")), params(reserve=5))
    assert got.counts["query"] == 4 and per_file(got) == [2]


def test_the_quota_is_never_zero_and_the_sequences_are_read_from_cap_at_call_time(
    monkeypatch,
) -> None:
    both = ("chromium", "webkit")
    assert [cap_quota.quota_at(n, ("chromium",)) for n in range(1, 9)] == [8, 6, 4, 3, 2, 2, 1, 1]
    assert [cap_quota.quota_at(n, both) for n in range(1, 9)] == [4, 3, 2, 2, 1, 1, 1, 1]
    monkeypatch.setattr(cap, "QUERY_QUOTA_TAIL", 0)
    assert cap_quota.quota_at(50, ("chromium",)) == 1  # never 0
    monkeypatch.setattr(cap, "QUERY_QUOTA", (2, 1))
    monkeypatch.setattr(cap, "QUERY_QUOTA_TAIL", 3)
    monkeypatch.setattr(cap, "QUERY_MAX_ITEMS", 12)
    assert per_file(cap_rule.rank(build([10] * 6), params(reserve=12))) == [2, 1, 3, 3, 3]
    assert cap_quota.quota_text(("chromium",)) == "2,1,3\u2026"
    assert cap_quota.quota_list(both) == [4, 3, 2, 2, 1, 1, 3]


def test_the_quota_sequence_in_use_is_printed_and_carried_in_the_json() -> None:
    capped = cap.Capped(
        engines=["chromium"], query="q", picker={**cap_render_picker(), "name": "doodlebug"}
    )
    assert "query quota: 8,6,4,3,2,2,1\u2026" in cap_render.summary(capped)
    assert cap_render.picker_object(capped)["quota"] == [8, 6, 4, 3, 2, 2, 1]
    both = cap.Capped(
        engines=["chromium", "webkit"], picker={**cap_render_picker(), "name": "doodlebug"}
    )
    assert "query quota: 4,3,2,2,1,1,1\u2026" in cap_render.summary(both)
    off = cap.Capped(engines=["chromium"])
    assert not any(line.startswith("query quota:") for line in cap_render.summary(off))
    assert cap_render.picker_object(off)["quota"] == []


def test_the_capped_file_json_and_explain_carry_the_cap_and_the_picker_either_way() -> None:
    import json

    ranked = cap.Capped(
        cap=77,
        engines=["chromium"],
        query="q",
        picker=cap.picker.Ranking(
            version="0.2.0", mode="keyword", paths=("a", "b"), without_vectors=3
        ).info(),
    )
    down = cap.Capped(
        cap=77, engines=["chromium"], query="q", picker=cap.picker.none("exit 2").info()
    )
    for capped in (ranked, down):
        assert cap_render.capped_text(capped).splitlines()[2:4] == ["# cap: 77", "# query: q"]
    on, off = (json.loads(cap_render.as_json(c, {}))["picker"] for c in (ranked, down))
    assert on.keys() == off.keys() == {*cap.picker.none("x").info().keys()}
    assert on["quota"] == [8, 6, 4, 3, 2, 2, 1] and off["quota"] == [] and off["reason"] == "exit 2"
    assert "picker: doodlebug 0.2.0 (keyword), 2 files ranked, 3 without vectors" in (
        cap_render.summary(ranked)
    )
    assert "picker: none (exit 2)" in cap_render.summary(down)


def cap_render_picker() -> dict:
    return cap.picker.none("x").info()


# --- the carry, the positions and the ledger -----------------------------------------------------


def test_a_file_that_gives_less_than_its_quota_passes_the_rest_down_and_on_down(
    monkeypatch,
) -> None:
    # f00 has 3 (quota 8: 5 over), f01 has 2 (6 + 5 = 11: 9 over), f02 has 20 (4 + 9 = 13)
    monkeypatch.setattr(cap, "QUERY_MAX_ITEMS", 18)
    got = cap_rule.rank(build([3, 2, 20, 20]), params(reserve=18))
    assert per_file(got) == [3, 2, 13]


def test_positions_count_only_files_that_still_have_a_function_to_give() -> None:
    inp = build([4, 20, 20])
    # f00's every item is already a floor pick: it takes no position and no quota
    inp.floors = [
        ("security", "s", [i for f in inp.functions if "f00" in f for i in inp.functions[f]])
    ]
    inp.run_floors = True
    got = cap_rule.rank(inp, params(reserve=14))
    assert per_file(got) == [8, 6]  # f01 is the first position (8), f02 the second (6)
    assert all("f00" not in p.item for p in got.picks if p.step == "query")


def test_a_file_emptied_between_the_passes_takes_no_position() -> None:
    inp = build([8, 4, 20, 20])
    fill = cap._Filler(inp.cap, cap_rule.RULE_STEPS)
    ledger = cap_quota.Ledger(inp, [])
    ledger.run(fill, 8)  # the reserve's pass stops with f00 spent and f01 not visited
    assert by_file(fill) == {path_of(0): 8} and ledger.visited == [path_of(0)]
    for f in inp.functions:  # the in-file step takes all of f01
        if classify.file_of(f) == path_of(1):
            fill.add(cap.STEP_INFILE, "in-file:2", inp.functions[f])
    ledger.run(fill, 8 + 6)
    assert ledger.visited == [path_of(0), path_of(2)]  # f01 got no position
    assert by_file(fill)[path_of(2)] == 6  # position 2, not 3: the quota is 6, not 4


def test_positions_are_fixed_at_the_first_visit_and_pass_2_does_not_renumber() -> None:
    inp = build([20] * 30)
    ledger, fill = run_ledger(inp, 10)  # pass 1 stops inside f01 (8, then 2 of 6)
    assert by_file(fill) == {path_of(0): 8, path_of(1): 2}
    assert ledger.allow[path_of(1)] == 4 and ledger.visited == [path_of(0), path_of(1)]
    ledger.run(fill, 40)
    counts = list(by_file(fill).values())
    assert counts[:8] == [8, 6, 4, 3, 2, 2, 1, 1]  # f01 resumed first; no restart from f00
    assert sum(counts) == 40 and ledger.visited[:3] == [path_of(0), path_of(1), path_of(2)]


def test_the_second_pass_goes_up_to_the_query_maximum_read_at_call_time(monkeypatch) -> None:
    monkeypatch.setattr(cap, "QUERY_MAX_ITEMS", 14)
    got = cap_rule.rank(build([20] * 6), params(reserve=10))
    assert per_file(got) == [8, 6] and got.counts["query"] == 14  # reserve 10, then 14 in all


def test_a_function_that_does_not_fit_the_items_left_is_skipped_and_the_next_one_tried() -> None:
    both = ("chromium", "webkit")
    inp = build([3], engines=both)
    f0, f1, f2 = (fn(path_of(0), f"t0{j}") for j in range(3))
    inp.functions[f2] = [f"{f2}[chromium]"]  # one item only
    inp.scores = {f0: 9, f1: 5, f2: 1}  # the no-query order inside the file
    _ledger, fill = run_ledger(inp, 3)
    assert [p.item for p in fill.picks] == [*inp.functions[f0], *inp.functions[f2]]
    assert f1 not in {classify.base_of(p.item) for p in fill.picks}


def test_a_skipped_function_uses_no_quota(monkeypatch) -> None:
    monkeypatch.setattr(cap, "QUERY_QUOTA_BOTH", (2,))
    both = ("chromium", "webkit")
    inp = build([3], engines=both)
    f0, f1, f2 = (fn(path_of(0), f"t0{j}") for j in range(3))
    inp.functions[f2] = [f"{f2}[chromium]"]
    inp.scores = {f0: 9, f1: 5, f2: 1}
    ledger, fill = run_ledger(inp, 3)
    # allowance 2: t00 (2 items) uses one, t01 does not fit and uses none, t02 uses the second
    assert len(fill.picks) == 3 and ledger.allow[path_of(0)] == 0
    assert fill.picks[-1].item == f"{f2}[chromium]"


def test_the_in_file_step_between_the_passes_is_never_charged_to_a_query_allowance() -> None:
    inp = build([12, 12, 12], files=[path_of(1)])
    got = cap_rule.rank(inp, params(reserve=8))
    assert got.counts["in-file"] == 12 and got.counts["query"] == 8 + 6
    # f00 spent its 8; f01 was taken whole by the in-file step (no position); f02 is position 2
    assert per_file(got) == [8, 6]
    assert [p.reason for p in got.picks if p.step == "in-file"] == ["in-file:2"] * 12


def test_a_file_doodlebug_did_not_rank_sorts_after_every_ranked_file() -> None:
    inp = build([3, 3, 3])
    inp.file_rank = {path_of(2): 1, path_of(1): 2}  # f00 is not ranked and sorts first by path
    _ledger, fill = run_ledger(inp, 30)
    assert list(by_file(fill)) == [path_of(2), path_of(1), path_of(0)]
    assert {p.reason.split("/")[0] for p in fill.picks if "f00" in p.item} == {"query:-"}
    assert cap_quota.label(inp, path_of(2)) == "1"


# --- the order inside a file and the reasons ----------------------------------------------------


def test_inside_a_file_measured_functions_come_first_then_the_passage_then_the_no_query_order() -> (
    None
):
    inp = build([6])
    t = [fn(path_of(0), f"t0{j}") for j in range(6)]
    inp.function_hits = {t[3]: 3, t[1]: 1}
    inp.file_hits = {t[5]: 9}  # file-level evidence only
    inp.breadths = {i: [5] for f in (t[3], t[1], t[5]) for i in inp.functions[f]}
    inp.passage_function = {path_of(0): t[4]}
    inp.scores = {t[2]: 5}  # the no-query order: score, then duration, then id
    _ledger, fill = run_ledger(inp, 30)
    assert [(classify.base_of(p.item), p.reason) for p in fill.picks] == [
        (t[3], "query:1/hit"),
        (t[1], "query:1/hit"),
        (t[5], "query:1/hit"),
        (t[4], "query:1/passage"),
        (t[2], "query:1/order"),
        (t[0], "query:1/order"),
    ]


def test_function_level_evidence_beats_file_level_even_when_the_item_is_later_in_step_2() -> None:
    inp = build([4])
    t = [fn(path_of(0), f"t0{j}") for j in range(4)]
    inp.function_hits = {t[2]: 1}
    inp.file_hits = {t[0]: 5, t[1]: 4}
    inp.breadths = {
        **{i: [90] for i in inp.functions[t[2]]},  # broad tier
        **{i: [1] for f in (t[0], t[1]) for i in inp.functions[f]},  # narrow tier
    }
    order = cap_rule.step2_order(inp, params(line=50))
    assert [s.item for s in order][0] in (t[0], t[1])  # step 2 puts the narrow items first
    _ledger, fill = run_ledger(inp, 30)
    assert [classify.base_of(p.item) for p in fill.picks][:3] == [t[2], t[0], t[1]]


# --- the in-file step under a ranking -----------------------------------------------------------


def test_the_in_file_step_visits_files_in_rank_order_with_unranked_last() -> None:
    inp = build([7, 7, 7], files=[path_of(0), path_of(1), path_of(2)])
    inp.file_rank = {path_of(2): 1, path_of(0): 2}  # f01 is not ranked
    fill = cap._Filler(inp.cap, cap_rule.RULE_STEPS)
    cap_quota.infile_picks(inp, fill)
    reasons = [(classify.file_of(p.item), p.reason) for p in fill.picks]
    per_pass = cap.INFILE_PER_FILE
    first = reasons[: 3 * per_pass]
    assert [r for _p, r in first[:per_pass]] == ["in-file:1"] * per_pass
    assert [p for p, _r in first[per_pass : 2 * per_pass]] == [path_of(0)] * per_pass
    assert [r for _p, r in first[2 * per_pass :]] == ["in-file:-"] * per_pass
    assert len(fill.picks) == 21 and fill.counts["in-file"] == 21


def test_the_in_file_step_takes_the_edited_leftovers_first_and_skips_picked_functions() -> None:
    inp = build([4], files=[path_of(0)])
    t = [fn(path_of(0), f"t0{j}") for j in range(4)]
    inp.edited = [t[3]]
    fill = cap._Filler(inp.cap, cap_rule.RULE_STEPS)
    fill.add(cap.STEP_QUERY, "query:1/hit", inp.functions[t[0]])
    cap_quota.infile_picks(inp, fill)
    got = [(classify.base_of(p.item), p.reason) for p in fill.picks if p.step == "in-file"]
    assert got == [(t[3], "in-file:edited"), (t[1], "in-file:1"), (t[2], "in-file:1")]


def test_without_a_ranking_the_in_file_step_is_the_old_one() -> None:
    inp = build([3], ranked=False, files=[path_of(0)])
    got = cap_rule.rank(inp, params())
    assert {p.reason for p in got.picks} == {"in-file:score"}


# --- step2_order's tail (DD3) -------------------------------------------------------------------


def two_files(*, narrowest: tuple[int, int], rank: dict[str, int] | None) -> cap.Inputs:
    a, b = fn(path_of(0), "t00"), fn(path_of(1), "t00")
    return cap.Inputs(
        {a: [a], b: [b]},
        function_hits={a: 1, b: 1},
        breadths={a: [narrowest[0]], b: [narrowest[1]]},
        file_rank=rank or {},
    )


def files_of(order) -> list[str]:
    return [classify.file_of(s.item) for s in order]


def test_in_the_broad_tier_the_file_rank_leads_the_tail() -> None:
    p = params(line=50)
    plain = cap_rule.step2_order(two_files(narrowest=(60, 90), rank=None), p)
    assert files_of(plain) == [path_of(0), path_of(1)]  # the narrower item first, as before
    ranked = two_files(narrowest=(60, 90), rank={path_of(1): 1, path_of(0): 2})
    order = cap_rule.step2_order(ranked, p)
    assert files_of(order) == [path_of(1), path_of(0)] and {s.tier for s in order} == {1}
    # rank only reorders files against each other: the same file keeps its tie-breaks
    assert files_of(cap_rule.step2_order(ranked, p, use_rank=False)) == files_of(plain)


def test_in_the_narrow_tier_the_narrowest_evidence_still_wins_and_the_rank_breaks_ties() -> None:
    p = params(line=50)
    tied = two_files(narrowest=(5, 5), rank={path_of(1): 1, path_of(0): 2})
    assert files_of(cap_rule.step2_order(tied, p)) == [path_of(1), path_of(0)]
    assert files_of(cap_rule.step2_order(two_files(narrowest=(5, 5), rank=None), p)) == [
        path_of(0),
        path_of(1),
    ]
    # a narrower item wins against a better-ranked file
    narrower = two_files(narrowest=(3, 5), rank={path_of(1): 1, path_of(0): 2})
    order = cap_rule.step2_order(narrower, p)
    assert files_of(order) == [path_of(0), path_of(1)] and {s.tier for s in order} == {0}


def test_an_unranked_file_sorts_after_every_ranked_file_in_both_tiers() -> None:
    p = params(line=50)
    for width in (5, 90):
        inp = two_files(narrowest=(width, width), rank={path_of(1): 7})
        assert files_of(cap_rule.step2_order(inp, p)) == [path_of(1), path_of(0)]


def test_with_no_ranking_the_order_is_the_old_one_and_passes_do_not_change() -> None:
    funcs = {fn(path_of(0), f"t{j}"): [fn(path_of(0), f"t{j}")] for j in range(3)}
    funcs.update({fn(path_of(1), f"t{j}"): [fn(path_of(1), f"t{j}")] for j in range(3)})
    hits = dict.fromkeys((i for its in funcs.values() for i in its), 1)
    inp = cap.Inputs(funcs, function_hits=hits, breadths={i: [5] for i in hits})
    ranked = cap.Inputs(
        funcs,
        function_hits=hits,
        breadths=inp.breadths,
        file_rank={path_of(1): 1, path_of(0): 2},
    )
    old = [s.item for s in cap_rule.step2_order(inp, params(), use_rank=False)]
    assert [s.item for s in cap_rule.step2_order(inp, params())] == old
    # one item per file per pass: the rank swaps the files, never the pass structure
    new = [s.item for s in cap_rule.step2_order(ranked, params())]
    assert [classify.file_of(i) for i in new[:2]] == [path_of(1), path_of(0)]
    assert [classify.file_of(i) for i in new[2:4]] == [path_of(1), path_of(0)]
