"""The cap stage (M40 F3 L2): ranking, child groups, the stage's glue and the report seams."""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.test_history import cap, catalog, classify, freshness, report, search, store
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


def test_step2_hits_order_ignores_similarity():
    a, b, c = (fn(F, n) for n in "abc")
    kw = {"function_hits": {a: 5, b: 1, c: 1}, "similarity": {a: 0.2, b: 0.9, c: 0.9}}
    got = cap.rank(inputs(**kw, scores={c: 3}))
    assert picked(got)[0] == (a, "change:0/5f")  # most hits first, though the least similar
    assert "/0.20" not in picked(got)[0][1]


def test_step2_hits_order_keeps_function_level_before_file_level_hits() -> None:
    a, b = fn(F, "a"), fn(F, "b")
    got = cap.rank(inputs(function_hits={a: 1}, file_hits={b: 9}))
    assert [i for i, _ in picked(got)][:2] == [a, b]


def test_step2_items_gives_the_whole_order_with_levels_for_the_diagnostics() -> None:
    a, b, c = (fn(F, n) for n in "abc")
    got = cap.step2_items(inputs(function_hits={a: 1, b: 3}, file_hits={c: 2, a: 8}))
    assert got == [(b, "f", 3), (a, "f", 1), (c, "F", 2)]


def test_in_file_picks_by_query_files_by_best_function_then_functions_by_similarity() -> None:
    funcs = {fn(F, f"f{i}"): [fn(F, f"f{i}")] for i in range(2)}
    funcs.update({fn(G, f"g{i}"): [fn(G, f"g{i}")] for i in range(2)})
    sim = {fn(F, "f0"): 0.3, fn(F, "f1"): 0.5, fn(G, "g0"): 0.1, fn(G, "g1"): 0.6}
    got = cap.rank(inputs(functions=funcs, files=[F, G], similarity=sim))
    assert picked(got) == [
        (fn(G, "g1"), "in-file:1/0.60"),  # file G's best function leads (file rank 1)
        (fn(G, "g0"), "in-file:1/0.10"),
        (fn(F, "f1"), "in-file:2/0.50"),
        (fn(F, "f0"), "in-file:2/0.30"),
    ]


def test_in_file_by_query_keeps_the_edited_first_and_the_per_file_pass_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cap, "INFILE_PER_FILE", 2)
    funcs = {fn(F, f"f{i}"): [fn(F, f"f{i}")] for i in range(4)}
    funcs.update({fn(G, "g0"): [fn(G, "g0")]})
    sim = {fn(F, f"f{i}"): 0.9 - i / 10 for i in range(4)} | {fn(G, "g0"): 0.5}
    got = cap.rank(inputs(functions=funcs, files=[F, G], similarity=sim, edited=[fn(F, "f3")]))
    assert [i.split("::")[1] for i, _ in picked(got)] == ["f3", "f0", "f1", "g0", "f2"]
    assert picked(got)[0][1] == "in-file:edited"


def test_in_file_by_query_ties_break_by_path_and_id() -> None:
    funcs = {fn(G, "b"): [fn(G, "b")], fn(G, "a"): [fn(G, "a")], fn(F, "z"): [fn(F, "z")]}
    got = cap.rank(inputs(functions=funcs, files=[F, G], similarity=dict.fromkeys(funcs, 0.5)))
    assert [i for i, _ in picked(got)] == [fn(F, "z"), fn(G, "a"), fn(G, "b")]


def test_query_picks_run_after_in_file_few_a_file_best_files_first_with_a_total_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cap, "QUERY_PER_FILE", 2)
    monkeypatch.setattr(cap, "QUERY_MAX_ITEMS", 3)
    funcs = {fn(F, f"f{i}"): [fn(F, f"f{i}")] for i in range(3)}
    funcs.update({fn(G, f"g{i}"): [fn(G, f"g{i}")] for i in range(3)})
    sim = {fn(F, f"f{i}"): 0.4 - i / 100 for i in range(3)} | {fn(G, "g0"): 0.1, fn(G, "g1"): 0.8}
    sim[fn(G, "g2")] = 0.7
    got = cap.rank(inputs(functions=funcs, function_hits={fn(F, "f2"): 1}, similarity=sim))
    assert picked(got) == [
        (fn(F, "f2"), "change:0/1f"),
        (fn(G, "g1"), "query:1/0.80"),
        (fn(G, "g2"), "query:1/0.70"),  # at most 2 a file
        (fn(F, "f0"), "query:2/0.40"),  # the third item; then the total limit stops it
    ]
    assert got[1]["query"] == 3


def test_query_picks_run_on_full_and_take_the_representative_items() -> None:
    a = fn(F, "a")
    funcs = {a: eng(a, "chromium", "webkit"), fn(G, "b"): [fn(G, "b")]}
    got = cap.rank(
        inputs(
            functions=funcs, by_score=True, run_floors=True, similarity={a: 0.5, fn(G, "b"): 0.4}
        )
    )
    assert picked(got) == [
        (a + "[chromium]", "query:1/0.50"),
        (a + "[webkit]", "query:1/0.50"),
        (fn(G, "b"), "query:2/0.40"),
    ]


def test_no_similarities_means_no_query_picks_and_the_no_query_in_file_order() -> None:
    assert picked(cap.rank(inputs(functions={fn(F, "a"): [fn(F, "a")]}, by_score=True))) == []
    got = cap.rank(inputs(files=[F], scores={fn(F, "b"): 2}))
    assert picked(got)[0] == (fn(F, "b"), "in-file:score")


def test_a_query_alone_picks_nothing_when_the_change_triggers_nothing() -> None:
    sim = {fn(F, n): 0.9 for n in "abc"}
    inp = inputs(similarity=sim)
    assert inp.triggered is False and cap.rank(inp)[0] == []
    assert inputs(similarity=sim, files=["tests/browser/none.py"]).triggered is True
    for trigger in ({"run_floors": True}, {"by_score": True}, {"function_hits": {"x": 1}}):
        assert inputs(**trigger).triggered is True


def test_a_zero_vector_query_ranks_by_the_tie_breaks_without_a_crash() -> None:
    sim = {fn(F, n): 0.0 for n in "abc"}
    got = cap.rank(inputs(similarity=sim, files=[F]))
    assert [i for i, _ in picked(got)] == [fn(F, n) for n in "abc"]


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


_DIAG = {"fallback_lines": 0, "fallback_paths": [], "added": []}  # the resolver's diagnostics


def _no_model():
    raise OSError("no model in unit tests")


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
    # No model: a query's ranking degrades unless a test installs a fake session.
    monkeypatch.setattr(search, "LOAD_BACKEND", _no_model)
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
        lambda *a, **k: SimpleNamespace(function_hits={}, file_hits={}, warnings=[]),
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


class _FakeSession:
    """Stands in for ``search.Session``: remembers how it was built and ranks as told."""

    made: list = []
    sims: dict = {}

    def __init__(self, repo, directory, *, prepared=None):
        self.args = (repo, directory, prepared)
        _FakeSession.made.append(self)

    def rank(self, query):
        _FakeSession.queries.append(query)
        return [({"test": t}, s) for t, s in self.sims.items()]

    queries: list = []


@pytest.fixture
def fake_session(monkeypatch: pytest.MonkeyPatch):
    _FakeSession.made, _FakeSession.queries = [], []
    monkeypatch.setattr(search, "Session", _FakeSession)
    return _FakeSession


def test_a_query_ranks_once_from_the_stage_s_own_prepared_state(stage, fake_session) -> None:
    fake_session.sims = {stage.b: 0.7, stage.a: 0.2}
    sel = Selection(floor_trigger=True, base="b" * 40, engines=["chromium"])
    got = cap.run(
        Path("."),
        sel,
        stage.change,
        query="the\ncomposer",
        directory=Path("/d"),
    )
    (session,) = fake_session.made
    repo, directory, prepared = session.args
    assert directory == Path("/d") and prepared.directory == Path("/d")
    assert prepared.result is stage.result and prepared.records  # no second sync or annotate
    assert fake_session.queries == ["the composer"]
    # the rule's reason: score/hits, level and the narrow tier with its narrowest breadth
    assert [p.reason for p in got.picks if p.step == "change"] == ["change:0/2f/n1"]
    assert got.step2 == [(stage.b, "f", 2)] and got.step2_functions == 1 and got.step2_files == 0


def test_the_vectors_directory_is_the_history_store_when_history_is_on(
    stage, fake_session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cap.store, "store_dir", lambda *, repo: Path("/store"))
    sel = Selection(floor_trigger=True, base="b" * 40)
    cap.run(Path("."), sel, stage.change, query="q")
    assert fake_session.made[0].args[2].directory == Path("/store")
    monkeypatch.setenv("THE_ONE_TEST_HISTORY", "0")
    cap.run(Path("."), sel, stage.change, query="q")
    assert fake_session.made[1].args[2].directory is None


def test_a_failing_search_degrades_to_the_no_query_order_with_a_warning(stage) -> None:
    sel = Selection(floor_trigger=True, base="b" * 40, engines=["chromium"])
    got = cap.run(Path("."), sel, stage.change, query="q", directory=Path("."))
    warning = next(w for w in got.warnings if w.startswith("query ranking unavailable:"))
    assert "no model in unit tests" in warning and warning.endswith("using the no-query order")
    assert [(p.item, p.reason) for p in got.picks if p.step == "change"] == [
        (stage.b, "change:0/2f/n1")
    ]


def test_a_search_session_that_raises_anything_never_crashes_the_stage(
    stage, fake_session, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(self, query):
        raise ValueError("matrix mismatch")

    monkeypatch.setattr(_FakeSession, "rank", boom)
    got = cap.run(Path("."), Selection(floor_trigger=True), stage.change, query="q")
    assert any("matrix mismatch" in w for w in got.warnings) and got.picks


def test_a_query_alone_opens_no_session_for_a_change_that_triggers_nothing(
    stage, fake_session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        cap.code_match,
        "measured",
        lambda *a, **k: SimpleNamespace(function_hits={}, file_hits={}, warnings=[]),
    )
    got = cap.run(Path("."), Selection(base="b" * 40), stage.change, query="anything")
    assert got.picks == [] and fake_session.made == []


def test_no_query_opens_no_session(stage, fake_session) -> None:
    cap.run(Path("."), Selection(floor_trigger=True), stage.change)
    assert fake_session.made == []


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
