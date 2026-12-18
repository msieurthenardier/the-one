"""The cap stage (M40 F3 L2): ranking, child groups, the stage's glue and the report seams."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.test_history import (
    cap,
    cap_render,
    catalog,
    classify,
    freshness,
    picker,
    report,
    store,
)
from scripts.test_map import diff
from scripts.test_map.select import Selection

F = "tests/browser/test_a.py"
G = "tests/browser/test_b.py"


def fn(path: str, name: str) -> str:
    return f"{path}::{name}"


def eng(function: str, *engines: str) -> list[str]:
    return [f"{function}[{e}]" for e in engines]


def inputs(**kw) -> cap.Inputs:
    functions = kw.pop("functions", None)
    if functions is None:
        functions = {fn(F, n): [fn(F, n)] for n in "abc"}
    return cap.Inputs(functions, **kw)


def picked(result) -> list[tuple[str, str]]:
    picks, _ = result
    return [(p.item, p.reason) for p in picks]


# --- the pure pieces -----------------------------------------------------------------------


def test_the_query_is_sanitized_once() -> None:
    assert cap.sanitize_query("a\r\nb\tc  ") == "a  b c"
    assert cap.sanitize_query("  " + "x" * 600) == "x" * 500
    assert cap.sanitize_query(None) == "" and cap.sanitize_query("--flag") == "--flag"


def test_the_gate_engines_come_from_the_call_the_selection_then_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sel = Selection()
    monkeypatch.delenv("THE_ONE_TEST_ENGINES", raising=False)
    assert cap.gate_engines(sel) == ["chromium", "webkit"]
    monkeypatch.setenv("THE_ONE_TEST_ENGINES", "webkit")
    assert cap.gate_engines(sel) == ["webkit"]
    sel.engines = ["chromium", "webkit"]
    assert cap.gate_engines(sel) == ["chromium", "webkit"]
    assert cap.gate_engines(sel, ["chromium"]) == ["chromium"]
    monkeypatch.setenv("THE_ONE_TEST_ENGINES", "nonsense")
    assert cap.gate_engines(Selection()) == ["chromium", "webkit"]


def test_floors_run_only_when_asked_in_the_floor_order_with_their_reasons() -> None:
    floors = [("area", "chats", [fn(F, "a")]), ("security", "oauth-callback", [fn(F, "b")])]
    assert picked(cap.rank(inputs(floors=floors))) == []
    got = cap.rank(inputs(floors=floors, run_floors=True))
    assert picked(got) == [
        (fn(F, "a"), "floor:area:chats"),
        (fn(F, "b"), "floor:security:oauth-callback"),
    ]
    assert got[1]["floor"] == 2


def test_a_no_op_change_picks_nothing() -> None:
    assert cap.rank(inputs())[0] == []


def test_hits_put_function_level_first_then_more_hits_score_churn_duration_id() -> None:
    funcs = {fn(F, n): [fn(F, n)] for n in ("w", "x", "y", "z", "k", "m")}
    got = cap.rank(
        inputs(
            functions=funcs,
            function_hits={fn(F, "w"): 1, fn(F, "x"): 5, fn(F, "y"): 1, fn(F, "z"): 1},
            file_hits={fn(F, "k"): 9, fn(F, "m"): 2, fn(F, "x"): 7},  # x: function level wins
            scores={fn(F, "y"): 2},
            churn={fn(F, "z"): 4},
            seconds={fn(F, "w"): 9.0, fn(F, "z"): 1.0},
        )
    )
    assert picked(got) == [
        (fn(F, "x"), "change:0/5f"),  # most hits
        (fn(F, "y"), "change:2/1f"),  # then score
        (fn(F, "z"), "change:0/1f"),  # then churn
        (fn(F, "w"), "change:0/1f"),  # then everything equal but a longer duration... last
        (fn(F, "k"), "change:0/9F"),  # file level after, more hits first
        (fn(F, "m"), "change:0/2F"),
    ]


def test_a_floor_item_that_is_also_a_hit_is_picked_once_as_floor() -> None:
    a = fn(F, "a")
    got = cap.rank(inputs(floors=[("area", "chats", [a])], run_floors=True, function_hits={a: 3}))
    assert picked(got) == [(a, "floor:area:chats")]
    assert got[1]["change"] == 0


def test_a_hit_outside_the_candidates_is_skipped_not_an_error() -> None:
    got = cap.rank(inputs(function_hits={"tests/browser/other.py::x[webkit]": 2}))
    assert picked(got) == []


def test_the_cap_skips_a_group_that_does_not_fit_and_keeps_filling() -> None:
    a, b, c = (fn(F, n) for n in "abc")
    funcs = {a: [a], b: eng(b, "chromium", "webkit"), c: [c]}
    floors = [("area", "x", [a]), ("area", "y", eng(b, "chromium", "webkit")), ("area", "z", [c])]
    got = cap.rank(inputs(functions=funcs, floors=floors, run_floors=True, cap=2))
    assert [i for i, _ in picked(got)] == [a, c]  # b's pair did not fit; c did
    assert len(cap.rank(inputs(functions=funcs, floors=floors, run_floors=True, cap=1))[0]) == 1


def test_a_skipped_floor_group_is_a_warning_naming_it() -> None:
    a, b, c = (fn(F, n) for n in "abc")
    funcs = {a: [a], b: eng(b, "chromium", "webkit"), c: [c]}
    floors = [("area", "x", [a]), ("area", "y", eng(b, "chromium", "webkit")), ("area", "z", [c])]
    warnings: list[str] = []
    cap.rank(inputs(functions=funcs, floors=floors, run_floors=True, cap=2), warnings)
    assert len(warnings) == 1
    assert "skipped 2 item(s) of floor" in warnings[0] and "y" in warnings[0]
    assert "1 slot(s) left" in warnings[0]
    quiet: list[str] = []
    cap.rank(inputs(functions=funcs, floors=floors, run_floors=True, cap=10), quiet)
    assert quiet == []


def test_in_file_picks_the_edited_functions_first_then_score_and_duration() -> None:
    a, b, c = (fn(F, n) for n in "abc")
    got = cap.rank(
        inputs(
            files=[F],
            edited=[c],
            scores={b: 2},
            seconds={a: 5.0},
        )
    )
    assert picked(got) == [(c, "in-file:edited"), (b, "in-file:score"), (a, "in-file:score")]
    assert got[1]["in-file"] == 3


def test_in_file_takes_a_representative_item_per_gate_engine() -> None:
    a = fn(F, "a")
    items = [*eng(a, "webkit", "chromium"), a + "[chromium-z]"]
    got = cap.rank(inputs(functions={a: items}, files=[F]))
    # the sorted-first item per engine ("-" sorts before "]"), not the collection order
    assert [i for i, _ in picked(got)] == [a + "[chromium-z]", a + "[webkit]"]


def test_in_file_passes_take_at_most_the_per_file_limit_each_in_file_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cap, "INFILE_PER_FILE", 2)
    funcs = {fn(F, f"f{i}"): [fn(F, f"f{i}")] for i in range(5)}
    funcs.update({fn(G, f"g{i}"): [fn(G, f"g{i}")] for i in range(3)})
    scores = {fn(G, "g0"): 9}  # b's best function leads, so file G goes first
    got = cap.rank(inputs(functions=funcs, files=[F, G], scores=scores))
    names = [i.split("::")[1] for i, _ in picked(got)]
    assert names == ["g0", "g1", "f0", "f1", "g2", "f2", "f3", "f4"]


def test_in_file_skips_a_function_with_an_item_already_picked_and_unpicked_files() -> None:
    a, b = fn(F, "a"), fn(F, "b")
    got = cap.rank(
        inputs(
            functions={a: [a], b: [b], fn(G, "x"): [fn(G, "x")]},
            files=[F],
            function_hits={a: 1},
        )
    )
    assert picked(got) == [(a, "change:0/1f"), (b, "in-file:score")]  # a not again; G not picked


def test_a_picked_file_with_no_collected_function_picks_nothing() -> None:
    assert cap.rank(inputs(files=["tests/browser/test_none.py"]))[0] == []


def test_by_score_runs_on_full_only_and_adds_the_other_engine_twin() -> None:
    a, b = fn(F, "a"), fn(F, "b")
    funcs = {a: eng(a, "chromium", "webkit"), b: [b]}
    kw = {"functions": funcs, "scores": {a: 2, b: 1}, "catch_items": {a: [a + "[chromium]"]}}
    assert picked(cap.rank(inputs(**kw))) == []
    got = cap.rank(inputs(**kw, by_score=True))
    assert picked(got) == [
        (a + "[chromium]", "score:2"),
        (a + "[webkit]", "score:2"),
        (b, "score:1"),
    ]
    only = cap.rank(inputs(**kw, by_score=True, engines=("chromium",)))
    assert [i for i, _ in picked(only)] == [a + "[chromium]", b]


# --- the query orders (L3 A2-A6) ------------------------------------------------------------


def test_step2_hits_order_keeps_function_level_before_file_level_hits() -> None:
    a, b = fn(F, "a"), fn(F, "b")
    got = cap.rank(inputs(function_hits={a: 1}, file_hits={b: 9}))
    assert [i for i, _ in picked(got)][:2] == [a, b]


def test_step2_items_gives_the_whole_order_with_levels_for_the_diagnostics() -> None:
    a, b, c = (fn(F, n) for n in "abc")
    got = cap.step2_items(inputs(function_hits={a: 1, b: 3}, file_hits={c: 2, a: 8}))
    assert got == [(b, "f", 3), (a, "f", 1), (c, "F", 2)]


def test_the_legacy_in_file_step_orders_by_score_and_needs_a_picked_file() -> None:
    assert picked(cap.rank(inputs(functions={fn(F, "a"): [fn(F, "a")]}, by_score=True))) == []
    got = cap.rank(inputs(files=[F], scores={fn(F, "b"): 2}))
    assert picked(got)[0] == (fn(F, "b"), "in-file:score")


def test_nothing_triggered_picks_nothing_and_every_trigger_counts() -> None:
    inp = inputs()
    assert inp.triggered is False and cap.rank(inp)[0] == []
    assert inputs(files=["tests/browser/none.py"]).triggered is True
    for trigger in ({"run_floors": True}, {"by_score": True}, {"function_hits": {"x": 1}}):
        assert inputs(**trigger).triggered is True


def test_children_are_balanced_longest_first_and_a_file_stays_in_one() -> None:
    items = [f"tests/browser/t{i}.py::a" for i in range(1, 6)] + ["tests/browser/t1.py::b"]
    seconds = {
        "tests/browser/t1.py::a": 10.0,
        "tests/browser/t1.py::b": 10.0,
        "tests/browser/t2.py::a": 12.0,
        "tests/browser/t3.py::a": 9.0,
        "tests/browser/t4.py::a": 8.0,
        "tests/browser/t5.py::a": 1.0,
    }
    groups, loads = cap.split_children(items, seconds, default=1.0)
    # t1 (20 s) goes first, t2 (12) to the next child, t3 (9) to the third, t4 (8) to the
    # lightest (the third), t5 (1) to the lightest (the second); t1's two tests stay together.
    assert groups == [
        ["tests/browser/t1.py::a", "tests/browser/t1.py::b"],
        ["tests/browser/t2.py::a", "tests/browser/t5.py::a"],
        ["tests/browser/t3.py::a", "tests/browser/t4.py::a"],
    ]
    assert loads == [20.0, 13.0, 17.0]


def test_fewer_than_three_children_are_fine_and_a_missing_item_takes_the_default() -> None:
    groups, loads = cap.split_children([fn(F, "a")], {}, default=0.5)
    assert [len(g) for g in groups] == [1, 0, 0] and loads == [0.5, 0.0, 0.0]
    assert cap.split_children([], {}, 1.0)[0] == [[], [], []]


def test_children_tie_break_by_path() -> None:
    items = [fn(G, "a"), fn(F, "a")]
    groups, _ = cap.split_children(items, {fn(G, "a"): 3.0, fn(F, "a"): 3.0}, 1.0)
    assert groups[0] == [fn(F, "a")] and groups[1] == [fn(G, "a")]


# --- the changed test functions ------------------------------------------------------------

TEST_SRC = """import pytest


@pytest.mark.parametrize("v", [1, 2])
def test_one(v):
    assert v


def test_two():
    x = 1
    assert x


class TestG:
    def test_method(self):
        assert True
"""


def _hunk(start: int, count: int) -> diff.Hunk:
    return diff.Hunk(start, count, start, count)


def test_edited_functions_map_hunks_to_the_enclosing_test_span(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "tests/browser").mkdir(parents=True)
    (tmp_path / F).write_text(TEST_SRC)
    (tmp_path / G).write_text(TEST_SRC)
    change = diff.Change(
        base="b",
        files=[diff.FileChange(F, "M"), diff.FileChange(G, "A"), diff.FileChange("x.py", "M")],
    )
    hunks = {F: [_hunk(4, 1), _hunk(10, 2)]}  # the decorator line of test_one; test_two's body
    monkeypatch.setattr(diff, "file_hunks", lambda repo, c, p: hunks.get(p, []))
    got = cap.edited_functions(tmp_path, change, [F, G, "x.py"])
    assert got == [fn(F, "test_one"), fn(F, "test_two")] + [
        fn(G, n) for n in ("test_one", "test_two", "TestG::test_method")
    ]
    hunks[F] = [_hunk(15, 0)]  # a pure deletion counts as the point new_start
    assert cap.edited_functions(tmp_path, change, [F]) == [fn(F, "TestG::test_method")]
    assert cap.edited_functions(tmp_path, change, []) == []  # a file the selector did not pick


def test_edited_functions_honour_the_paths_restriction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "tests/browser").mkdir(parents=True)
    (tmp_path / F).write_text(TEST_SRC)
    (tmp_path / G).write_text(TEST_SRC)
    change = diff.Change(base="b", files=[diff.FileChange(F, "A"), diff.FileChange(G, "A")])
    monkeypatch.setattr(diff, "file_hunks", lambda repo, c, p: [])
    every = cap.edited_functions(tmp_path, change, [F, G])
    assert cap.edited_functions(tmp_path, change, [F, G], {F, G}) == every
    assert cap.edited_functions(tmp_path, change, [F, G], {G}) == [
        x for x in every if x.startswith(G)
    ]
    assert cap.edited_functions(tmp_path, change, [F, G], set()) == []  # source-only: no tests


def test_the_stage_passes_the_gates_files_as_the_edited_paths(
    stage, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list = []
    monkeypatch.setattr(cap, "edited_functions", lambda *a, **k: seen.append(a[3:]) or [])
    sel = Selection(files={F: ["changed"]}, base="b" * 40)
    cap.run(Path("."), sel, stage.change, directory=Path("."))
    cap.run(Path("."), sel, stage.change, directory=Path("."), files=[diff.FileChange("a.py", "M")])
    assert seen == [(None,), ({"a.py"},)]


def test_change_and_files_applies_source_only_and_only(monkeypatch: pytest.MonkeyPatch) -> None:
    change = diff.Change(
        base="b",
        files=[
            diff.FileChange("the_one/a.py", "M"),
            diff.FileChange("tests/browser/t.py", "M"),
            diff.FileChange("scripts/x.py", "M"),
        ],
    )
    monkeypatch.setattr(diff, "compute_change", lambda repo, spec: change)
    got, files = cap.change_and_files(Path("."), None)
    assert got is change and len(files) == 3
    _, files = cap.change_and_files(Path("."), None, source_only=True)
    assert [f.path for f in files] == ["the_one/a.py", "scripts/x.py"]
    _, files = cap.change_and_files(Path("."), None, source_only=True, only=("scripts/*",))
    assert [f.path for f in files] == ["scripts/x.py"]
    assert len(change.files) == 3  # the change itself is untouched


# --- the stage -----------------------------------------------------------------------------


# the resolver's diagnostics
_DIAG = {"fallback_lines": 0, "fallback_paths": [], "added": [], "unmeasured": [], "units": []}


def _record(test: str, items: list[str], *, lane: str | None = "chats", marks=()) -> dict:
    return {
        "test": test,
        "file": test.split("::")[0],
        "collected": True,
        "items": items,
        "lane": lane,
        "marks": list(marks),
    }


@pytest.fixture
def stage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """``cap.run`` against a fake catalog, resolver and scores (no git, no collect)."""
    a, b, c = (fn(F, n) for n in "abc")
    records = {
        a: _record(a, eng(a, "chromium", "webkit"), marks=("floor",)),
        b: _record(b, [b]),
        c: _record(c, [c], lane=None),  # in no canonical lane: never picked
    }
    state = SimpleNamespace(
        result=catalog.SyncResult(catalog.Catalog({}, records)),
        hits=SimpleNamespace(error=None, function={}, file={}, **_DIAG),
        calls=[],
    )
    # No real doodlebug in a unit test: a fake picker answers (default: no ranking) and keeps
    # its calls; a test sets ``state.answer`` to a ``picker.Ranking`` to rank.
    state.answer = picker.none("no picker in unit tests")
    state.picker_calls = []

    def fake_rank_files(repo, query, rev, files):
        state.picker_calls.append((repo, query, rev, set(files)))
        return state.answer

    monkeypatch.setattr(cap.picker, "rank_files", fake_rank_files)
    monkeypatch.setattr(cap.catalog, "sync", lambda repo, directory=None: state.result)
    monkeypatch.setattr(cap.freshness, "default_base", lambda repo: "main-base")
    monkeypatch.setattr(
        cap.freshness,
        "annotate",
        lambda repo, result, directory, **kw: (
            state.calls.append(kw)
            or freshness.Result(
                {a: freshness.FRESH, b: freshness.FRESH, c: freshness.FRESH}, {}, store_newer=False
            )
        ),
    )
    monkeypatch.setattr(cap.freshness, "alias_index", lambda directory, found=(): None)
    monkeypatch.setattr(cap.per_test_resolve, "resolve", lambda *a_, **k: state.hits)
    monkeypatch.setattr(
        cap.code_match,
        "measured",
        lambda hits, fresh, universe, index: SimpleNamespace(
            function_hits={b: 2, c: 1},
            file_hits={},
            warnings=["measured warning"],
            breadths={b: [1], c: [1]},  # the rule's inputs: unit breadths per item,
            reached={a: 1},  # and the least breadth that reaches each floor function
        ),
    )
    monkeypatch.setattr(
        cap.report,
        "scores",
        lambda repo, directory, **kw: {
            f: {"score": 0, "churn": 0, "catch_items": []} for f in (a, b, c)
        },
    )
    monkeypatch.setattr(cap.record, "read_durations", lambda directory=None: {b: 3.0})
    monkeypatch.setattr(
        cap.testfiles,
        "floor_marks",
        lambda path, src: [
            SimpleNamespace(id=a, kind="area", name="chats", cases=None, error=None)
        ],
    )
    monkeypatch.setattr(cap, "_read", lambda repo, path: "")
    monkeypatch.setenv("THE_ONE_TEST_HISTORY", "1")
    state.a, state.b, state.c = a, b, c
    state.change = diff.Change(base="b" * 40, new_rev=None, files=[diff.FileChange(F, "M")])
    return state


def test_the_stage_ranks_with_the_rule_under_the_given_params_and_keeps_its_result(stage) -> None:
    sel = Selection(floor_trigger=True, base="b" * 40, engines=["chromium"])
    got = cap.run(Path("."), sel, stage.change, directory=Path("."))
    assert got.ranked is not None and got.ranked.picks == got.picks
    assert set(got.counts) == set(cap.STEPS) and got.counts["edited"] == 0
    assert got.step2 == [(s.item, s.level, s.hits) for s in got.ranked.step2]
    # a's floor test is reached at breadth 1: a line of 0 leaves the area entry out
    tight = cap.Params(broad_line=0, change_per_file=1, edited_max=20, query_reserve=30)
    none = cap.run(Path("."), sel, stage.change, directory=Path("."), params=tight)
    assert none.counts["floor"] == 0 and got.counts["floor"] == 1


def test_the_stage_picks_floors_then_hits_under_the_gate_engines(stage) -> None:
    sel = Selection(floor_trigger=True, base="b" * 40, engines=["chromium"])
    got = cap.run(Path("."), sel, stage.change, query="a\nb", directory=Path("."))
    assert [(p.item, p.step) for p in got.picks] == [
        (stage.a + "[chromium]", "floor"),
        (stage.b, "change"),
    ]  # c is in no lane; a's webkit item is outside the gate
    assert got.engines == ["chromium"] and got.query == "a b"
    assert got.counts["floor"] == 1 and got.counts["change"] == 1
    assert "measured warning" in got.warnings
    assert sum(len(g) for g in got.children) == 2 and len(got.children) == 3
    assert stage.calls == [{"base": "b" * 40}]  # a base other than the default is explicit


def test_the_stages_base_is_the_default_when_it_matches(stage) -> None:
    cap.run(Path("."), Selection(base="main-base"), stage.change, directory=Path("."))
    assert stage.calls == [{}]
    stage.calls.clear()
    cap.run(Path("."), Selection(base="x"), stage.change, base="main-base", directory=Path("."))
    assert stage.calls == [{}]


def test_a_failed_collect_raises_cap_error(stage) -> None:
    stage.result.collect_error = "collect-only failed: TimeoutExpired"
    with pytest.raises(cap.CapError, match="TimeoutExpired"):
        cap.run(Path("."), Selection(), stage.change, directory=Path("."))
    stage.result.collect_error = None
    stage.result.catalog.records.clear()
    with pytest.raises(cap.CapError):
        cap.run(Path("."), Selection(), stage.change, directory=Path("."))


def test_a_resolver_error_is_a_warning_and_floors_still_run(stage) -> None:
    stage.hits = SimpleNamespace(
        error="FileNotFoundError: per-test.json.gz", function={}, file={}, **_DIAG
    )
    sel = Selection(floor_trigger=True, base="b" * 40)
    got = cap.run(Path("."), sel, stage.change, directory=Path("."))
    assert got.counts["change"] == 0 and got.counts["floor"] == 2
    assert any("code match unavailable" in w for w in got.warnings)


def test_a_change_with_no_base_has_no_hits_and_says_so(stage) -> None:
    change = diff.Change(full_reason="no main or origin/main")
    sel = Selection(full=True, reason="no main")
    got = cap.run(Path("."), sel, change, directory=Path("."))
    assert got.full and got.full_reason == "no main" and got.counts["change"] == 0
    assert any("no measured hits" in w for w in got.warnings)
    assert got.counts["floor"] == 2  # floors run on FULL


def _sync_result(before: int | None, after: int | None) -> catalog.SyncResult:
    return catalog.SyncResult(
        catalog.Catalog({}, {}), collected=after is not None, items_before=before, items_after=after
    )


def test_a_collect_that_finds_fewer_items_warns_with_both_numbers() -> None:
    warning = cap.collected_count_warning(_sync_result(120, 90))
    assert warning is not None and "120" in warning and "90" in warning


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (None, 90),  # a first catalog: nothing to compare with
        (90, 90),  # unchanged
        (90, 120),  # higher
        (120, None),  # no collect ran
        (None, None),
    ],
)
def test_no_collected_count_warning_on_a_first_catalog_a_steady_or_higher_count_or_no_collect(
    before: int | None, after: int | None
) -> None:
    assert cap.collected_count_warning(_sync_result(before, after)) is None


def test_the_stage_adds_the_collected_count_warning_to_its_warnings(stage) -> None:
    stage.result.items_before, stage.result.items_after = 50, 40
    got = cap.run(Path("."), Selection(base="b" * 40), stage.change, directory=Path("."))
    assert [w for w in got.warnings if "fell from 50 to 40" in w]
    stage.result.items_after = 50
    got = cap.run(Path("."), Selection(base="b" * 40), stage.change, directory=Path("."))
    assert not [w for w in got.warnings if "fell from" in w]


@pytest.mark.parametrize("kind", ["harness", "unmapped", "change", "map", "error"])
def test_the_capped_selection_carries_the_full_kind_to_its_json(stage, kind: str) -> None:
    sel = Selection()
    sel.set_full(f"because {kind}", kind)
    got = cap.run(Path("."), sel, stage.change, directory=Path("."))
    assert got.full_kind == kind and got.full_reason == f"because {kind}"
    assert json.loads(cap_render.as_json(got, {}))["full_kind"] == kind


def test_a_selection_that_is_not_full_has_no_full_kind_in_the_capped_json(stage) -> None:
    got = cap.run(Path("."), Selection(base="b" * 40), stage.change, directory=Path("."))
    assert got.full_kind is None
    assert json.loads(cap_render.as_json(got, {}))["full_kind"] is None


def test_history_off_works_in_memory_and_says_so(stage, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("THE_ONE_TEST_HISTORY", "0")
    got = cap.run(Path("."), Selection(), stage.change, directory=Path("."))
    assert cap.HISTORY_OFF_WARNING in got.warnings


def test_a_change_that_triggers_nothing_picks_nothing(
    stage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cap.code_match,
        "measured",
        lambda *a, **k: SimpleNamespace(
            function_hits={}, file_hits={}, warnings=[], breadths={}, reached={}
        ),
    )
    got = cap.run(Path("."), Selection(base="b" * 40), stage.change, directory=Path("."))
    assert got.picks == [] and got.children == [[], [], []]


def test_the_no_query_warning_is_given_only_with_picked_files(
    stage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cap, "edited_functions", lambda *a, **k: [stage.b])
    sel = Selection(files={F: ["changed"]}, base="b" * 40)
    assert (
        cap.NO_QUERY_WARNING in cap.run(Path("."), sel, stage.change, directory=Path(".")).warnings
    )
    with_query = cap.run(Path("."), sel, stage.change, query="x", directory=Path("."))
    assert cap.NO_QUERY_WARNING not in with_query.warnings and with_query.query == "x"


def test_a_query_asks_the_picker_once_for_the_changes_revision_and_the_collected_files(
    stage,
) -> None:
    stage.answer = picker.Ranking(version="0.2.0", mode="fused", paths=(F,), without_vectors=2)
    sel = Selection(floor_trigger=True, base="b" * 40, engines=["chromium"])
    got = cap.run(Path("."), sel, stage.change, query="the\ncomposer", directory=Path("/d"))
    # one call: the sanitized query, the change's new revision (None: the working tree) and the
    # files of the collected functions (c is in no lane, but its file is a's)
    assert stage.picker_calls == [(Path("."), "the composer", None, {F})]
    assert got.picker == {
        "name": "doodlebug",
        "version": "0.2.0",
        "mode": "fused",
        "ranked": 1,
        "without_vectors": 2,
        "reason": "",
        "quota": [],
    }
    # the rule's reason: score/hits, level and the narrow tier with its narrowest breadth
    assert [p.reason for p in got.picks if p.step == "change"] == ["change:0/2f/n1"]
    assert got.step2 == [(stage.b, "f", 2)] and got.step2_functions == 1 and got.step2_files == 0


def test_the_inputs_hold_the_file_rank(stage) -> None:
    stage.answer = picker.Ranking(version="0.2.0", mode="fused", paths=(F,))
    sel = Selection(floor_trigger=True, base="b" * 40, engines=["chromium"])
    _out, inp = cap.inputs(Path("."), sel, stage.change, query="q", directory=Path("."))
    assert inp.file_rank == {F: 1}


def test_the_picker_is_asked_for_the_revision_the_change_names(stage) -> None:
    change = diff.Change(base="b" * 40, new_rev="abc123", files=[diff.FileChange(F, "M")])
    sel = Selection(floor_trigger=True, base="b" * 40, engines=["chromium"])
    cap.inputs(Path("."), sel, change, query="q", directory=Path("."), new_rev="zzz")
    assert [call[2] for call in stage.picker_calls] == ["abc123"]  # not inputs' own new_rev


def test_a_failed_picker_degrades_to_the_no_query_order_with_a_warning(stage) -> None:
    stage.answer = picker.none("exit 2")
    sel = Selection(floor_trigger=True, base="b" * 40, engines=["chromium"])
    got = cap.run(Path("."), sel, stage.change, query="q", directory=Path("."))
    assert "doodlebug ranking unavailable: exit 2; using the no-query order" in got.warnings
    assert got.picker == picker.none("exit 2").info()
    assert [(p.item, p.reason) for p in got.picks if p.step == "change"] == [
        (stage.b, "change:0/2f/n1")
    ]


def test_a_missing_doodlebug_never_crashes_the_stage(monkeypatch: pytest.MonkeyPatch) -> None:
    # the real picker, pointed at nothing: no process is started
    monkeypatch.setenv("DBUG", "/nonexistent/dbug")
    picker.clear_cache()
    out = cap.Capped(query="q")
    inp = cap.Inputs({F + "::a": [F + "::a"]})
    cap._rank_by_picker(Path("."), out, inp, None, "q")
    assert out.picker["name"] == "none" and out.picker["reason"] == "dbug not found"
    assert out.warnings == [
        "doodlebug ranking unavailable: dbug not found; using the no-query order"
    ]
    assert inp.file_rank == {}
    picker.clear_cache()


def test_a_query_alone_asks_the_picker_nothing_for_a_change_that_triggers_nothing(
    stage, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cap.code_match,
        "measured",
        lambda *a, **k: SimpleNamespace(
            function_hits={}, file_hits={}, warnings=[], breadths={}, reached={}
        ),
    )
    got = cap.run(Path("."), Selection(base="b" * 40), stage.change, query="anything")
    assert got.picks == [] and stage.picker_calls == []
    assert got.picker == picker.none("nothing to rank").info()
    assert not any(w.startswith(cap.PICKER_DOWN) for w in got.warnings)


def test_no_query_asks_the_picker_nothing(stage) -> None:
    got = cap.run(Path("."), Selection(floor_trigger=True), stage.change)
    assert stage.picker_calls == [] and got.picker == picker.none("no query").info()


def test_the_passage_function_is_read_at_the_ranked_revision_and_outside_a_function_is_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = (
        '"""docstring"""\n'  # 1
        "\n"
        "def helper():\n"  # 3
        "    return 1\n"
        "\n"
        "def test_one():\n"  # 6
        "    assert 1\n"  # 7
        "\n"
        "class TestG:\n"  # 9
        "    def test_two(self):\n"  # 10
        "        assert 2\n"  # 11
    )
    made: list = []

    class Sources:
        def __init__(self, repo, rev):
            made.append((repo, rev))

        def read(self, path):
            return source

    monkeypatch.setattr(cap.testfiles, "Sources", Sources)
    c, d = "tests/browser/test_c.py", "tests/browser/test_d.py"
    functions = {fn(F, "test_one"): [], fn(G, "test_one"): [], fn(c, "test_one"): []}
    ranking = picker.Ranking(
        paths=(F, G, c, d),
        spans={
            F: (6, 7),  # inside test_one
            G: (5, 7),  # starts before the function
            c: (1, 1),  # the docstring: no function
            d: (10, 11),  # inside TestG::test_two, which is not collected there
        },
    )
    got = cap._passage_functions(Path("r"), "abc", ranking, functions)
    assert got == {F: fn(F, "test_one")} and made == [(Path("r"), "abc")]
    cap._passage_functions(Path("r"), None, ranking, functions)
    assert made[-1] == (Path("r"), None)  # the working tree


def test_the_replay_seams_skip_the_floor_and_reach_the_resolver(
    stage, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = {}
    monkeypatch.setattr(
        cap.per_test_resolve, "resolve", lambda *a, **k: seen.update(k) or stage.hits
    )
    sel = Selection(floor_trigger=True, base="b" * 40, engines=["chromium"])
    off = cap.run(Path("."), sel, stage.change, floors=False, leak_added=True)
    assert off.counts["floor"] == 0 and off.counts["change"] == 1
    assert seen["leak_added"] is True
    cap.run(Path("."), sel, stage.change)
    assert seen["leak_added"] is False  # the gate never sets it


def test_the_resolver_diagnostics_reach_capped_and_the_json(stage) -> None:
    from scripts.test_history import cap_render

    stage.hits = SimpleNamespace(
        error=None,
        function={},
        file={},
        fallback_lines=3,
        fallback_paths=["x.js"],
        added=["new.js"],
        unmeasured=[],
        units=[],
    )
    got = cap.run(Path("."), Selection(floor_trigger=True), stage.change)
    assert (got.fallback_lines, got.fallback_paths, got.added) == (3, ["x.js"], ["new.js"])
    text = cap_render.summary(got)
    assert any(
        "1 function-level, 0 file-level" in line and "fallback lines 3" in line for line in text
    )
    import json

    data = json.loads(cap_render.as_json(got, {}))
    assert data["step2"] == [{"item": stage.b, "level": "f", "hits": 2}]
    assert data["fallback_paths"] == ["x.js"] and data["added"] == ["new.js"]


# --- the report seams (B2b, B8) ------------------------------------------------------------


def _failure(fid: str, ts: str, node: str = "tests/browser/test_a.py::test_x[chromium]") -> dict:
    return {
        "kind": "failure",
        "id": fid,
        "node": node,
        "outcome": "failed",
        "commit": "abc",
        "dirty": False,
        "ts": ts,
        "origin": "gate",
        "worktree": "/w",
        "branch": "b",
    }


def _resolution(fid: str, ts: str, cls: str = "catch") -> dict:
    return {"kind": "resolution", "failure": fid, "node": "n", "class": cls, "ts": ts}


def test_until_ignores_a_resolution_after_the_cutoff(tmp_path: Path) -> None:
    store.append(_failure("f1", "2026-12-01T10:00:00Z"), directory=tmp_path)
    store.append(_resolution("f1", "2026-12-05T10:00:00Z"), directory=tmp_path)
    universe = ["tests/browser/test_a.py::test_x[chromium]"]
    usage = classify.Usage.load(None, None)
    func = "tests/browser/test_a.py::test_x"
    now = report.scores(tmp_path, tmp_path, universe=universe, usage=usage)
    assert now[func]["score"] == 1 and now[func]["catch_items"] == [universe[0]]
    before = report.scores(
        tmp_path, tmp_path, universe=universe, usage=usage, until="2026-12-03T00:00:00Z"
    )
    assert before[func]["score"] == 0 and before[func]["catch_items"] == []
    full = report.build(
        tmp_path,
        tmp_path,
        universe=universe,
        usage=usage,
        use_git_history=False,
        until="2026-12-03T00:00:00Z",
    )
    assert full["tests"][0]["catches"] == 0 and full["tests"][0]["open"] == 1
    unset = report.build(tmp_path, tmp_path, universe=universe, usage=usage, use_git_history=False)
    assert unset["tests"][0]["catches"] == 1


def test_scores_agree_with_the_report_build(tmp_path: Path) -> None:
    for i, cls in enumerate(("catch", "flake", "test-fix")):
        node = f"tests/browser/test_a.py::test_{cls.replace('-', '_')}"
        store.append(_failure(f"f{i}", f"2026-12-01T10:0{i}:00Z", node), directory=tmp_path)
        store.append(_resolution(f"f{i}", f"2026-12-01T11:0{i}:00Z", cls), directory=tmp_path)
    universe = [
        "tests/browser/test_a.py::test_catch",
        "tests/browser/test_a.py::test_flake",
        "tests/browser/test_a.py::test_test_fix",
        "tests/browser/test_a.py::test_quiet",
    ]
    usage = classify.Usage.load(None, None)
    lean = report.scores(tmp_path, tmp_path, universe=universe, usage=usage)
    full = report.build(tmp_path, tmp_path, universe=universe, usage=usage, use_git_history=False)
    assert {r["test"]: r["score"] for r in full["tests"]} == {
        k: v["score"] for k, v in lean.items()
    }
    assert sorted(v["score"] for v in lean.values()) == [-1, -1, 0, 1]


def test_churn_index_passes_until_to_git_log_and_moves_the_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def fake_run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, "\x00a.py\nb.py\x00a.py\n", "")

    monkeypatch.setattr(report.subprocess, "run", fake_run)
    index = report.churn_index(Path("."))
    assert index == {"a.py": {0, 1}, "b.py": {0}}
    assert "--since=90.days" in calls[-1] and not any(a.startswith("--until") for a in calls[-1])
    report.churn_index(Path("."), until="2026-12-01T00:00:00Z")
    assert "--until=2026-12-01T00:00:00Z" in calls[-1]
    assert "--since=2026-09-02T00:00:00Z" in calls[-1]  # 90 days before the cutoff
    assert "--since=90.days" not in calls[-1]
