"""The step-2 survey (M40 F4 Leg 1b, DD6): its ranges, its rules, its refusals and the guard that
it never imports or names the frozen failure cases."""

from __future__ import annotations

import ast
import json
import subprocess
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.test_history import cap, classify, common, survey, survey_render
from scripts.test_map import store as map_store
from tests._history_fixtures import CODE_FILE, commit, git, make_repo

F = "tests/browser/test_a.py"


def fn(name: str) -> str:
    return f"{F}::{name}"


def rng(commit_id: str = "abcd1234", subject: str = "a subject") -> survey.Range:
    return survey.Range(commit_id, subject, f"{commit_id}^1..{commit_id}", None)


def result(**kw) -> survey.RangeResult:
    return survey.RangeResult(rng(kw.pop("commit_id", "abcd1234")), **kw)


# --- the ranges -------------------------------------------------------------------------------


@pytest.fixture
def history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A linear repo of five commits c0..c4 and the survey constants pointed at it."""
    repo = make_repo(tmp_path)
    shas = [git(repo, "rev-parse", "HEAD")]
    for n in range(1, 5):
        (repo / CODE_FILE).write_text(f"X = {n + 10}\n")
        shas.append(commit(repo, f"flight/{n}: change {n}", date=f"2020-01-0{n + 1}T10:00:00Z"))
    monkeypatch.setattr(survey, "BOTTOM", shas[1][:8])
    monkeypatch.setattr(survey, "EXCLUDED", (shas[3][:8],))
    monkeypatch.setattr(survey, "NEVER", "f" * 8)
    return repo, shas


def test_the_ranges_run_top_to_bottom_minus_the_excluded_merges(history) -> None:
    repo, shas = history
    got = survey.survey_ranges(repo, shas[4])
    assert [r.commit for r in got] == [shas[4][:8], shas[2][:8], shas[1][:8]]
    assert got[0].spec == f"{shas[4]}^1..{shas[4]}" and got[0].subject == "flight/4: change 4"
    assert got[0].cutoff == "2020-01-05T10:00:00Z"  # the merge's committer date, as a UTC stamp


def test_a_bottom_that_is_not_the_oldest_range_stops_the_survey(history, monkeypatch) -> None:
    repo, shas = history
    monkeypatch.setattr(survey, "BOTTOM", shas[2][:8])
    assert survey.survey_ranges(repo, shas[4])[-1].commit == shas[2][:8]
    # a bottom that is not on the first-parent line (a side commit) leaves another oldest range
    git(repo, "checkout", "-q", "-b", "side", shas[1])
    (repo / CODE_FILE).write_text("X = 99\n")
    side = commit(repo, "side commit", date="2020-01-03T10:00:00Z")
    git(repo, "checkout", "-q", "main")
    monkeypatch.setattr(survey, "BOTTOM", side[:8])
    with pytest.raises(SystemExit, match="not"):
        survey.survey_ranges(repo, shas[4])


def test_the_range_that_holds_a_replay_fixing_commit_is_never_in_the_set(
    history, monkeypatch
) -> None:
    repo, shas = history
    monkeypatch.setattr(survey, "NEVER", shas[2][:8])
    with pytest.raises(SystemExit):
        survey.survey_ranges(repo, shas[4])


# --- the rules --------------------------------------------------------------------------------


def edits(*items: int) -> list[survey.RangeResult]:
    return [
        result(commit_id=f"c{n}", edited_functions=1, edited_items=i) for n, i in enumerate(items)
    ]


def test_edited_max_is_the_smallest_candidate_admitting_four_fifths_of_the_ranges_with_edits() -> (
    None
):
    value, table, n = survey.edited_max_rule(edits(3, 9, 12, 14, 30))
    assert (value, n) == (15, 5) and table == {10: 2, 15: 4, 20: 4}
    assert survey.edited_max_rule(edits(3, 9, 9, 10, 30))[0] == 10  # 4 of 5 at 10
    assert survey.edited_max_rule(edits(3, 9, 12, 18, 30))[0] == 20  # 4 of 5 only at 20
    assert survey.edited_max_rule(edits(30, 40, 50))[0] == 20  # none does: the largest
    # a range with no edited function does not count against it
    quiet = [result(commit_id="q"), *edits(3, 9, 9, 10, 30)]
    assert survey.edited_max_rule(quiet)[:2] == (10, {10: 4, 15: 4, 20: 4})
    assert survey.edited_max_rule([result()])[0] == 20  # no range has edits


def test_admitted_by_names_the_smallest_candidate_that_holds_every_edited_item() -> None:
    assert result(edited_items=10).admitted_by() == 10
    assert result(edited_items=11).admitted_by() == 15
    assert result(edited_items=21).admitted_by() is None


def narrow_results(*rows: dict[int, int], overflow: bool = True) -> list[survey.RangeResult]:
    return [result(commit_id=f"n{n}", overflow=overflow, narrow=row) for n, row in enumerate(rows)]


def test_broad_line_is_the_largest_whose_median_narrow_tier_fits_the_step_2_budget() -> None:
    rows = [
        {50: 5, 100: 20, 200: 80, 500: 300},
        {50: 10, 100: 30, 200: 90, 500: 500},
        {50: 20, 100: 40, 200: 200, 500: 900},
    ]
    line, budget, medians = survey.broad_line_rule(narrow_results(*rows), 26, 10, 30)
    assert budget == 34 and medians == {50: 10, 100: 30, 200: 90, 500: 500}
    assert line == 100  # the median at 200 is 90, over the 34 budget
    line, budget, _ = survey.broad_line_rule(narrow_results(*rows), 26, 10, 25)
    assert budget == 39 and line == 100
    assert (
        survey.broad_line_rule(narrow_results(*rows), 26, 20, 30)[0] == 50
    )  # budget 24: only the 10 fits


def test_broad_line_falls_back_to_the_smallest_and_ignores_ranges_that_do_not_overflow() -> None:
    big = narrow_results({50: 80, 100: 90, 200: 99, 500: 100})
    assert survey.broad_line_rule(big, 26, 10, 30)[0] == 50  # none fits: the smallest
    mixed = [*big, *narrow_results({50: 1, 100: 1, 200: 1, 500: 1}, overflow=False)]
    assert survey.broad_line_rule(mixed, 26, 10, 30)[2][50] == 80  # the quiet range is not in it
    assert survey.broad_line_rule([], 26, 10, 30)[0] == 50  # no overflowing range at all


def test_the_largest_candidate_wins_when_several_fit() -> None:
    small = narrow_results({50: 1, 100: 2, 200: 3, 500: 4})
    assert survey.broad_line_rule(small, 26, 10, 30)[0] == 500


def test_the_full_floor_is_the_most_items_over_ranges_where_floors_trigger() -> None:
    rows = [
        result(run_floors=True, floor_items=26),
        result(run_floors=True, floor_items=22),
        result(run_floors=False, floor_items=0),
    ]
    assert survey.full_floor_size(rows) == 26
    assert survey.full_floor_size([result()]) == 0


# --- analysing a range ------------------------------------------------------------------------


def synthetic_inputs() -> cap.Inputs:
    funcs = {fn(f"t{k}"): [fn(f"t{k}")] for k in range(12)}
    funcs[fn("e1")] = [fn("e1")]
    narrow = {fn(f"t{k}"): [10] for k in range(3)}
    broad = {fn(f"t{k}"): [400] for k in range(3, 12)}
    return cap.Inputs(
        funcs,
        engines=("chromium",),
        function_hits={i: 1 for i in (*narrow, *broad)},
        breadths={**narrow, **broad},
        edited=[fn("e1")],
        files=[F],
        file_rank={F: 1},
        cap=5,
        units=[("a", "function", 3), ("b", "file", 400), ("c", "function", 9)],
    )


def test_analyse_ranks_one_range_under_the_old_rule_and_every_candidate() -> None:
    got = survey.analyse(rng(), synthetic_inputs(), seconds=1.5)
    assert (got.f_candidates, got.file_candidates, got.candidates) == (12, 0, 12)
    assert got.overflow and got.old_no_query.change == 5  # the old rule's step 2 takes every slot
    assert got.narrow == {50: 3, 100: 3, 200: 3, 500: 12}
    assert (got.edited_functions, got.edited_items, got.admitted_by()) == (1, 1, 10)
    assert len(got.grid) == 3 * 2 * 4 * 2
    cell = got.grid[10, 25, 100, 1]
    assert cell.edited == 1 and cell.change + cell.query + cell.edited <= 5
    # the ranked query takes every slot the edited function leaves (reserve = free - edited)
    assert (cell.change, cell.query) == (0, 4)
    old = got.old_no_query  # the old rule: the legacy rule with no query
    assert old.median_narrowest == 10 and old.files == 1 and old.top_share == 1.0
    assert old.areas_run is None and cell.areas_run == 0
    assert [u[2] for u in got.units] == [400, 9, 3]  # by breadth, widest first


def test_summarize_applies_the_rules_to_the_analysed_ranges() -> None:
    rows = [survey.analyse(rng(f"r{n}"), synthetic_inputs()) for n in range(3)]
    summary = survey.summarize(rows, passed=1000)
    assert summary.edited_max == 10 and summary.edited_ranges == 3
    assert summary.overflow_ranges == 3 and summary.passed_records == 1000
    assert set(summary.broad_lines) == {25, 30} and summary.budgets[30] == 100 - 0 - 10 - 30
    assert summary.broad_lines[30] == 500  # the median narrow tier is 12 at most: it fits 60
    assert summary.old_change is not None and set(summary.spread) == {1, 2}
    text = survey_render.summary_text(summary)
    assert "EDITED_MAX 10" in text and "BROAD_LINE 500" in text and "full floor 0" in text


# --- the samples ------------------------------------------------------------------------------


def test_sample_ranges_follow_their_rules_and_say_none_when_nothing_matches() -> None:
    rows = [
        result(commit_id="a", overflow=True, edited_functions=2, f_candidates=5),
        result(commit_id="b", overflow=True, edited_functions=7, f_candidates=9),
        result(commit_id="c", overflow=False, edited_functions=99, f_candidates=40, full=True),
        result(commit_id="d", overflow=True, edited_functions=7, f_candidates=40),
    ]
    picked = {label: r.rng.commit if r else None for label, r in survey.sample_ranges(rows)}
    assert list(picked.values()) == ["b", "c", "c"]  # ties go to the first; c is the only FULL
    none = dict(survey.sample_ranges([result(commit_id="x")]))
    assert [r for r in none.values() if r is not None][:1] == [
        none["range with the largest step 2"]
    ]
    nothing = survey.sample_ranges([])
    assert [r for _label, r in nothing] == [None, None, None]
    assert survey.make_sample("x", None, (10, 30, 100, 1)).commit == ""
    text = survey_render.markdown(
        [], survey.summarize([], 0), [survey.Sample("a FULL range")], _meta()
    )
    assert "### a FULL range\n\nnone" in text


def test_a_sample_prints_picks_the_left_out_line_and_the_area_reasons() -> None:
    row = survey.analyse(rng(), synthetic_inputs())
    sample = survey.make_sample("label", row, (10, 25, 100, 1))
    assert sample.params == (10, 25, 100, 1) and sample.commit == "abcd1234"
    assert sample.picks and all(len(p) == 3 for p in sample.picks)
    assert sample.picks[0][0] == "edited"
    assert sample.left_out is not None and sample.left_out.startswith("left out: ")
    assert sample.area_reasons == []


def _meta() -> dict:
    return {"store": "per-test.json.gz", "store_sha256": "ab" * 32, "ranges": 1, "top": "x"}


def test_the_markdown_and_json_carry_the_pin_the_rules_and_the_tables() -> None:
    rows = [survey.analyse(rng(f"r{n}"), synthetic_inputs()) for n in range(2)]
    summary = survey.summarize(rows, passed=2500)
    samples = survey.build_samples(rows, summary, None)
    text = survey_render.markdown(rows, summary, samples, _meta())
    for needle in (
        "ab" * 32,
        "2,500 passed records",
        "## Summary",
        "EDITED_MAX = 10",
        "BROAD_LINE = ",
        "### Top 5 changed units",
        "## Samples",
        "freshness is ignored",
        "narrow@50 (2.0%)",
    ):
        assert needle in text, needle
    data = json.loads(survey_render.as_json(rows, summary, samples, _meta()))
    assert data["summary"]["edited_max"] == 10 and len(data["ranges"]) == 2
    assert "inp" not in data["ranges"][0] and "10/25/100/1" in data["ranges"][0]["grid"]


# --- the blind checks (DD9) -------------------------------------------------------------------


def big_inputs(*, cap_: int = 100, edited: int = 0, flat: bool = False) -> cap.Inputs:
    """15 files of 10 functions, every one a measured hit in a file doodlebug ranked: step 2
    overflows.
    The odd functions of each file are broad (breadth 400) with more hits; the even ones are
    narrow (breadth 10), or every breadth 10 when *flat*."""
    funcs: dict[str, list[str]] = {}
    hits: dict[str, int] = {}
    widths: dict[str, list[int]] = {}
    for k in range(15):
        for j in range(10):
            name = f"tests/browser/test_f{k}.py::t{j}"
            funcs[name] = [name]
            hits[name] = 5 if j % 2 else 1
            widths[name] = [10 if flat or j % 2 == 0 else 400]
    edit = [f"tests/browser/test_e.py::e{n}" for n in range(edited)]
    funcs.update({e: [e] for e in edit})
    return cap.Inputs(
        funcs,
        engines=("chromium",),
        function_hits=hits,
        breadths=widths,
        edited=edit,
        file_rank={f: n for n, f in enumerate(sorted({classify.file_of(i) for i in funcs}), 1)},
        cap=cap_,
    )


def light(inp: cap.Inputs, name: str = "r") -> survey.RangeResult:
    return survey.analyse_light(rng(name), inp)


def test_the_light_analysis_has_what_the_checks_read_and_no_grid() -> None:
    got = light(big_inputs(edited=3))
    assert got.overflow and got.grid == {} and got.inp is not None
    assert (got.edited_functions, got.edited_items) == (3, 3)
    assert got.old_no_query.change == 100


def test_the_reserve_check_passes_when_the_query_gets_its_reserve() -> None:
    check = survey.check_reserve([light(big_inputs())])
    assert check.passed is True
    assert "1 ranges checked; 0 had an effective reserve below 30" in check.lines[0]


def test_the_reserve_check_counts_an_effective_reserve_below_the_constant() -> None:
    # cap 40 with 15 edited items leaves 25 slots for the query: reserve 25, and it is met
    check = survey.check_reserve([light(big_inputs(cap_=40, edited=15))])
    assert check.passed is True
    assert "1 ranges checked; 1 had an effective reserve below 30" in check.lines[0]


def test_the_reserve_check_fails_with_its_numbers_when_the_query_falls_short() -> None:
    # 120 hits in only 4 files: the quotas 8, 6, 4, 3 give 21 items, under the reserve of 30
    funcs = {
        f"tests/browser/test_f{k}.py::t{j}": [f"x{k}.{j}"] for k in range(4) for j in range(30)
    }
    funcs = {f: [f] for f in funcs}
    inp = cap.Inputs(
        funcs,
        engines=("chromium",),
        function_hits=dict.fromkeys(funcs, 1),
        breadths={f: [10] for f in funcs},
        file_rank={f"tests/browser/test_f{k}.py": k + 1 for k in range(4)},
    )
    check = survey.check_reserve([light(inp, "short")])
    assert check.passed is False
    fail = next(line for line in check.lines if line.startswith("FAIL"))
    assert "short: reserve 30 (want 30), query picks 21, free 100, edited items 0" in fail


def test_the_reserve_check_has_no_verdict_without_an_overflowing_range_with_a_query() -> None:
    quiet = big_inputs()
    quiet.file_rank = {}  # the picker gave no ranking
    for rows in ([], [light(quiet)]):
        check = survey.check_reserve(rows)
        assert check.passed is None and check.lines[0].startswith("no ranges")


def test_the_specificity_check_compares_the_median_narrowest_breadth_of_the_picks() -> None:
    inp = big_inputs(cap_=40)  # the old order takes the broad, many-hit functions first
    check = survey.check_specificity([light(inp), light(inp, "r2")])
    assert check.passed is True
    assert "2 ranges; median narrowest breadth: old rule 400" in check.lines[0]
    assert "the rule 10" in check.lines[0]


def test_the_specificity_check_fails_when_the_rule_is_not_lower() -> None:
    check = survey.check_specificity([light(big_inputs(cap_=40, flat=True))])
    assert check.passed is False and "old rule 10" in check.lines[0]
    none = survey.check_specificity([])
    assert none.passed is None and none.lines[0].startswith("no ranges")


def test_the_edited_check_compares_the_admitted_ranges_to_the_prediction() -> None:
    assert survey.EDITED_PREDICTION == (8, 11)
    fits = [result(commit_id=f"a{n}", edited_functions=1, edited_items=5) for n in range(8)]
    over = [result(commit_id=f"b{n}", edited_functions=1, edited_items=30) for n in range(3)]
    check = survey.check_edited([*fits, *over, result(commit_id="none")])
    assert check.passed is True
    assert "EDITED_MAX 20 admits 8 of 11 ranges with edits; predicted 8 of 11" in check.lines[0]
    off = survey.check_edited([*fits, *over[:2]])
    assert off.passed is False and "admits 8 of 10" in off.lines[0]  # differs: information only
    assert survey.check_edited([result()]).passed is None


def test_the_checks_print_pass_or_fail_with_the_numbers(monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.delenv("THE_ONE_TEST_HISTORY_DIR", raising=False)
    repo = make_repo(tmp_path)
    monkeypatch.setattr(survey.store, "REPO", repo)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    path = map_store.per_test_path(common.common_dir(repo))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"a store")
    seen = {}

    def fake_survey(repo_, history, **kw):
        seen.update(kw)
        return [light(big_inputs(cap_=40), "r1")]

    monkeypatch.setattr(survey, "run_survey", fake_survey)
    monkeypatch.setattr(
        survey.per_test_resolve, "store_usage", lambda p: (SimpleNamespace(tests=[1]), {})
    )
    assert survey.run_command(args(scratch, checks=True)) == 0
    out = capsys.readouterr().out
    assert seen["light"] is True
    assert "1. the reserve is honoured: PASS" in out
    assert "2. specificity improves: PASS" in out
    assert "3. EDITED_MAX admits what the survey predicted (informational): NO RANGES" in out


# --- the command's refusals -------------------------------------------------------------------


def args(history_dir: Path, **kw) -> Namespace:
    base = dict(
        history_dir=str(history_dir), engines="chromium", expect_store=None, top="x",
        params=None, json=False, output=None,
    )  # fmt: skip
    return Namespace(**{**base, **kw})


def test_the_real_history_directory_is_refused(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("THE_ONE_TEST_HISTORY_DIR", raising=False)
    repo = make_repo(tmp_path)
    real = repo / ".git" / "the-one-test-history"
    real.mkdir()
    assert "real history directory" in (survey.check_history_dir(repo, real) or "")
    assert survey.check_history_dir(repo, real / "sub") is not None
    assert "not a directory" in (survey.check_history_dir(repo, tmp_path / "none") or "")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    assert survey.check_history_dir(repo, scratch) is None


def test_the_command_refuses_a_real_dir_an_output_in_the_repo_and_a_wrong_store_hash(
    tmp_path, monkeypatch, capsys
) -> None:
    monkeypatch.delenv("THE_ONE_TEST_HISTORY_DIR", raising=False)
    repo = make_repo(tmp_path)
    monkeypatch.setattr(survey.store, "REPO", repo)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    real = repo / ".git" / "the-one-test-history"
    real.mkdir()
    assert survey.run_command(args(real)) == 2
    assert survey.run_command(args(scratch, output=str(repo / "survey.md"))) == 2
    store_file = map_store.per_test_path(common.common_dir(repo))
    store_file.parent.mkdir(parents=True, exist_ok=True)
    store_file.write_bytes(b"not a real store")
    assert survey.run_command(args(scratch, expect_store="0" * 64)) == 2
    err = capsys.readouterr().err
    assert "real history directory" in err and "outside the repository" in err
    assert "expected " + "0" * 64 in err
    assert not (scratch / "survey.md").exists()


def test_a_missing_per_test_store_is_a_one_line_refusal(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.delenv("THE_ONE_TEST_HISTORY_DIR", raising=False)
    repo = make_repo(tmp_path)
    monkeypatch.setattr(survey.store, "REPO", repo)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    assert not map_store.per_test_path(common.common_dir(repo)).exists()
    assert survey.run_command(args(scratch)) == 2
    err = capsys.readouterr().err
    assert err.startswith("survey: cannot read the per-test store")
    assert len(err.strip().splitlines()) == 1


def test_params_are_four_integers() -> None:
    assert survey.parse_params("10,30,100,1") == (10, 30, 100, 1)
    with pytest.raises(SystemExit):
        survey.parse_params("10,30,100")


def test_the_survey_subcommand_is_registered() -> None:
    done = subprocess.run(
        [".venv/bin/python", "-m", "scripts.test_history", "survey", "--help"],
        capture_output=True,
        text=True,
    )
    assert (
        done.returncode == 0 and "--history-dir" in done.stdout and "--expect-store" in done.stdout
    )


# --- the guard: the survey never reads the frozen failure cases ----------------------------------

_GUARDED = ("survey.py", "survey_render.py", "survey_displace.py")
_FORBIDDEN_STRINGS = ("replay-cases", "backtest_cases", "BACKTEST")


def violations(source: str) -> list[str]:
    """Imports, string literals and attribute accesses that would reach the replay or backtest
    cases."""
    found: list[str] = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if _bad_module(a.name)]
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            found += [mod] if _bad_module(mod) else []
            found += [f"{mod}.{a.name}" for a in node.names if a.name in ("replay", "cases")]
            found += [f"{mod}.{a.name}" for a in node.names if a.name == "backtest"]
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            found += [s for s in _FORBIDDEN_STRINGS if s in node.value]
        elif isinstance(node, ast.Attribute):
            if node.attr == "BACKTEST":
                found.append(".BACKTEST")
            if isinstance(node.value, ast.Name) and node.value.id in ("cases", "replay"):
                found.append(f"{node.value.id}.{node.attr}")
    return found


def _bad_module(name: str) -> bool:
    return name.rsplit(".", 1)[-1] in ("replay", "cases", "backtest", "replay_render")


@pytest.mark.parametrize("name", _GUARDED)
def test_the_survey_never_imports_or_names_the_failure_cases(name: str) -> None:
    path = Path(survey.__file__).with_name(name)
    assert violations(path.read_text(encoding="utf-8")) == []


def test_the_guard_itself_flags_each_way_to_reach_the_cases() -> None:
    assert violations("from scripts.test_history import replay") == ["scripts.test_history.replay"]
    assert violations("import scripts.test_history.cases") == ["scripts.test_history.cases"]
    assert violations("from scripts.test_map import backtest") == ["scripts.test_map.backtest"]
    assert violations("p = 'scripts/replay-cases.json'") == ["replay-cases"]
    assert violations("x = other.BACKTEST") == [".BACKTEST"]
    assert violations("x = cases.load()") == ["cases.load"]
    assert violations("from scripts.test_history import describe, cap") == []
