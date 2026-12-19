"""The survey's displacement figures (sortie 31 DD3, leg 2 pass B): what doodlebug's file rank takes
away from the function-level narrow-tier change picks, on hand-built inputs (no process, no
doodlebug), and how the survey sums them, lists the ranges the picker did not rank and prints
the threshold line."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from scripts.test_history import cap, cap_rule, survey, survey_displace, survey_render

# no reserve, so the change step alone fills the cap and the rank key is the only difference
NO_RESERVE = cap_rule.Params(100, 1, 10, 0)


def fn(file: str, name: str = "t") -> str:
    return f"tests/browser/test_{file}.py::{name}"


def inputs(files: dict[str, int], rank: dict[str, int], *, cap_: int, narrowest=None) -> cap.Inputs:
    """One narrow-tier function (equal evidence) in each of *files*, ranked by *rank*."""
    narrowest = narrowest or {}
    funcs = {fn(f): [fn(f)] for f in files}
    return cap.Inputs(
        funcs,
        engines=("chromium",),
        function_hits={i: 1 for i in funcs},
        breadths={fn(f): [narrowest.get(f, 10)] for f in files},
        file_rank={f"tests/browser/test_{f}.py": n for f, n in rank.items()},
        cap=cap_,
    )


def abcd(rank: dict[str, int], cap_: int = 2, **kw) -> cap.Inputs:
    return inputs(dict.fromkeys("abcd", 0), rank, cap_=cap_, **kw)


# --- one range ---------------------------------------------------------------------------------


def test_the_rank_key_displaces_the_narrow_function_picks_the_order_would_have_taken() -> None:
    # no rank key: ties break on the item id, so a and b are picked; d and c lead the rank
    got = survey_displace.displacement(abcd({"d": 1, "c": 2, "a": 3, "b": 4}), NO_RESERVE)
    assert (got.picked, got.displaced) == (2, 2)
    assert (got.literal_picked, got.literal_displaced) == (2, 2)
    assert got.cap_bound  # a and b of four were left out of two slots, c and d taken


def test_a_rank_that_agrees_with_the_order_displaces_nothing() -> None:
    got = survey_displace.displacement(abcd({"a": 1, "b": 2, "c": 3, "d": 4}), NO_RESERVE)
    assert (got.picked, got.displaced, got.literal_displaced) == (2, 0, 0)


def test_a_narrower_item_still_wins_against_a_better_ranked_file() -> None:
    inp = inputs(dict.fromkeys("xy", 0), {"y": 1, "x": 2}, cap_=1, narrowest={"x": 5, "y": 10})
    got = survey_displace.displacement(inp, NO_RESERVE)
    assert (got.picked, got.displaced) == (1, 0)  # x is narrower: the narrow tier keeps it


def test_the_cap_is_not_bound_when_every_candidate_is_picked() -> None:
    got = survey_displace.displacement(abcd({"d": 1, "c": 2, "a": 3, "b": 4}, cap_=10), NO_RESERVE)
    assert (got.picked, got.displaced, got.cap_bound) == (4, 0, False)


def test_the_order_only_figure_leaves_out_the_reserves_own_squeeze_the_literal_one_counts_it() -> (
    None
):
    # the gate's params: a ranked query reserves the whole 4-slot cap for the query step, so the
    # change step picks nothing; with the rank fields empty there is no reserve and it picks 3
    inp = inputs(dict.fromkeys("abc", 0), {"a": 1, "b": 2, "c": 3}, cap_=4)
    got = survey_displace.displacement(inp, cap.PARAMS)
    assert (got.picked, got.displaced) == (0, 0)  # the order alone moves nothing
    assert (got.literal_picked, got.literal_displaced) == (3, 3)


def test_the_broad_tier_figure_counts_the_picks_the_rank_key_moves_there() -> None:
    wide = dict.fromkeys("abcd", 400)  # past the line: the broad tier, where the rank leads
    got = survey_displace.displacement(
        abcd({"d": 1, "c": 2, "a": 3, "b": 4}, narrowest=wide), NO_RESERVE
    )
    assert (got.broad_picked, got.broad_displaced) == (2, 2)
    assert (got.picked, got.displaced) == (0, 0)  # nothing of it is in the narrow tier
    narrow = survey_displace.displacement(abcd({"d": 1, "c": 2, "a": 3, "b": 4}), NO_RESERVE)
    assert (narrow.broad_picked, narrow.broad_displaced) == (0, 0)


def test_a_range_with_no_narrow_function_pick_reports_zero_of_zero() -> None:
    broad = inputs({"a": 0}, {"a": 1}, cap_=5, narrowest={"a": 400})
    got = survey_displace.displacement(broad, NO_RESERVE)
    assert (got.picked, got.displaced, got.literal_picked, got.literal_displaced) == (0, 0, 0, 0)


# --- the survey sums them ----------------------------------------------------------------------

Disp = survey_displace.Displacement
PICKER = {"name": "doodlebug", "mode": "fused", "ranked": 4, "without_vectors": 3, "reason": ""}


def ranked_range(name: str, rank: dict[str, int], **picker) -> survey.RangeResult:
    inp = abcd(rank)
    return survey.analyse(survey.Range(name, "s", f"{name}^1..{name}", None), inp, 0.0, True,
                          {**PICKER, **picker})  # fmt: skip


def unranked_range(name: str, reason: str) -> survey.RangeResult:
    # the picker gave no ranking: the inputs carry no file_rank, and the range's reason says why
    inp = abcd({})
    picker = {"name": "none", "mode": "", "ranked": 0, "without_vectors": 0, "reason": reason}
    return survey.analyse(
        survey.Range(name, "s", f"{name}^1..{name}", None), inp, 0.0, False, picker
    )


def held(commit: str, d: Disp | None, **picker) -> survey.RangeResult:
    """A range result carrying a displacement of our own (the figures are tested above)."""
    rng = survey.Range(commit, "s", f"{commit}^1..{commit}", None)
    return survey.RangeResult(rng, picker={**PICKER, **picker}, displacement=d)


def test_the_figures_are_summed_over_the_ranges_the_picker_ranked() -> None:
    rows = [
        held("r1", Disp(10, 2, 14, 5, True), without_vectors=0),
        held("r2", Disp(30, 1, 33, 3, False), without_vectors=5, mode="keyword"),
        held("r3", Disp(0, 0, 4, 4, True), without_vectors=2),
    ]
    summary = survey.summarize(rows, passed=100)
    assert summary.ranked_ranges == 3 and summary.unranked == []
    assert (summary.order_displaced, summary.order_picked) == (3, 40)
    assert (summary.literal_displaced, summary.literal_picked) == (12, 51)
    assert summary.cap_bound_ranges == 2
    assert summary.modes == {"fused": 2, "keyword": 1}
    assert sorted(summary.without_vectors) == [0, 2, 5]


def test_the_ranges_the_picker_did_not_rank_stay_out_of_both_sums_and_are_listed() -> None:
    ranked = held("r1", Disp(10, 2, 14, 5, True), without_vectors=1)
    down = held("u1", None, mode="", without_vectors=0, reason="dbug not found")
    quiet = held("u2", None, mode="", without_vectors=0, reason="nothing to rank")
    down.query_ok = False
    got = survey.summarize([down, ranked, quiet], passed=100)
    assert got.unranked == [("u1", "dbug not found"), ("u2", "nothing to rank")]
    assert got.ranked_ranges == 1 and got.without_vectors == [1] and got.modes == {"fused": 1}
    assert (got.order_displaced, got.order_picked) == (2, 10)
    assert (got.literal_displaced, got.literal_picked, got.cap_bound_ranges) == (5, 14, 1)
    assert got.query_unavailable == 1


def test_a_range_with_a_ranking_is_never_listed_as_unranked() -> None:
    got = survey.summarize([ranked_range("r1", {"a": 1})], passed=1)
    assert got.unranked == []


# --- the threshold and the report --------------------------------------------------------------


def test_one_in_ten_is_ok_and_more_than_one_in_ten_diverts() -> None:
    assert not survey_displace.diverts(10, 100) and survey_displace.diverts(11, 100)
    assert not survey_displace.diverts(0, 0) and not survey_displace.diverts(1, 10)
    assert survey_displace.diverts(2, 10)
    assert (
        survey_displace.threshold_line(10, 100)
        == "displacement (order only): 10 of 100 (10.0%) - at or under 10%: ok"
    )
    assert survey_displace.threshold_line(11, 100).endswith("(11.0%) - over 10%: DIVERT")
    assert survey_displace.share(0, 0) == "0 of 0 (-)"


def test_the_report_prints_the_threshold_line_both_figures_and_the_unranked_ranges() -> None:
    rows = [
        ranked_range("r1", {"d": 1, "c": 2, "a": 3, "b": 4}, without_vectors=4),
        unranked_range("u1", "timed out after 60s"),
    ]
    summary = survey.summarize(rows, passed=100)
    samples = survey.build_samples(rows, summary, None)
    meta = {"store": "s", "store_sha256": "ab" * 32, "ranges": 2, "top": "x"}
    text = survey_render.markdown(rows, summary, samples, meta)
    ok = summary.order_displaced * 10 <= summary.order_picked
    assert survey_displace.threshold_line(summary.order_displaced, summary.order_picked) in text
    assert ("- at or under 10%: ok" in text) is ok
    assert "displacement (literal, rank fields empty against ranked; for information)" in text
    assert "ranges with a cap-bound change step: 1 of 1 ranked" in text
    assert "ranges the picker did not rank (1; in neither sum): u1 (timed out after 60s)" in text
    assert "without vectors per range: min 4, median 4.0, max 4" in text
    assert "| u1 | - | - | - | - | not ranked | - |" in text
    err = survey_render.summary_text(summary)
    assert "displacement (order only):" in err and "u1 (timed out after 60s)" in err


# --- the survey wires the picker in ------------------------------------------------------------


def test_the_survey_records_the_pickers_mode_and_without_vectors_for_each_range(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    rng = survey.Range("r1", "flight/1: a subject", "r1^1..r1", "2020-01-01T00:00:00Z")
    monkeypatch.setattr(survey, "survey_ranges", lambda repo, top: [rng])
    monkeypatch.setattr(survey.select, "select", lambda repo, spec: None)
    change = SimpleNamespace(new_rev="r1")
    monkeypatch.setattr(survey.cap, "change_and_files", lambda repo, spec: (change, []))
    calls = []

    def fake_inputs(repo, sel, change_, **kw):
        calls.append((change_.new_rev, kw["query"]))
        out = SimpleNamespace(warnings=[], picker={**PICKER, "mode": "keyword"})
        return out, abcd({"d": 1, "c": 2, "a": 3, "b": 4})

    monkeypatch.setattr(survey.cap, "inputs", fake_inputs)
    got = survey.run_survey(tmp_path, tmp_path, engines=["chromium"])
    assert calls == [("r1", "a subject")]  # one picker-backed build per range, at its revision
    assert got[0].picker["mode"] == "keyword" and got[0].picker["without_vectors"] == 3
    assert got[0].query_ok and got[0].displacement is not None


def test_the_survey_reads_the_cap_stages_down_warning(
    monkeypatch: pytest.MonkeyPatch, tmp_path
) -> None:
    rng = survey.Range("r1", "flight/1: a subject", "r1^1..r1", "2020-01-01T00:00:00Z")
    monkeypatch.setattr(survey, "survey_ranges", lambda repo, top: [rng])
    monkeypatch.setattr(survey.select, "select", lambda repo, spec: None)
    change = SimpleNamespace(new_rev="r1")
    monkeypatch.setattr(survey.cap, "change_and_files", lambda repo, spec: (change, []))

    def down(repo, sel, change_, **kw):
        warning = f"{cap.PICKER_DOWN}: dbug not found; using the no-query order"
        return SimpleNamespace(warnings=[warning], picker=dict(PICKER)), abcd({"d": 1})

    monkeypatch.setattr(survey.cap, "inputs", down)
    got = survey.run_survey(tmp_path, tmp_path, engines=["chromium"])
    assert got[0].query_ok is False
