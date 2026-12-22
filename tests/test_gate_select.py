"""The standard gate's selection (sortie 32): the triggers, the engines and the pick rule.

Pure unit tests, no git and no browser: ``scripts/gate/paths.py`` (path triggers, engines) and
``scripts/gate/rule.py`` (floor, then edited, then ranked).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.gate import harness, paths, rule

BOTH = ("chromium", "webkit")


def fn(n: int, file: str = "a", engines: tuple[str, ...] = ("chromium",)) -> tuple[str, list[str]]:
    function = f"tests/browser/test_{file}.py::test_{n:02d}"
    return function, [f"{function}[{e}]" for e in engines]


def build(files: dict[str, int], engines: tuple[str, ...] = ("chromium",)) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for file, count in files.items():
        for n in range(count):
            function, items = fn(n, file, engines)
            out[function] = items
    return out


def path(file: str) -> str:
    return f"tests/browser/test_{file}.py"


def run(functions, **kw) -> rule.RuleResult:
    return rule.pick(rule.RuleInput(functions=functions, **kw))


def taken(result: rule.RuleResult, step: str) -> list[str]:
    return [p.item for p in result.picks if p.step == step]


def names(result: rule.RuleResult, step: str) -> list[str]:
    return [i.split("::")[1].split("[")[0] for i in taken(result, step)]


# ---- AC3: the floor trigger ------------------------------------------------------------------


@pytest.mark.parametrize(
    "changed",
    [
        "the_one/agent/loop.py",
        "the_one/interfaces/web/static/js/app.js",
        "the_one/interfaces/web/static/css/base.css",
        "the_one/gleepglorp/guide/x.md",
        "tests/browser/conftest.py",
        "tests/browser/_floor.py",
        "scripts/run-tests.sh",
        "scripts/gate/rule.py",
        "scripts/test_history/record.py",
        "doodlebug.toml",
        "pyproject.toml",
        "uv.lock",
    ],
)
def test_floor_trigger_fires(changed: str) -> None:
    assert paths.floor_trigger(changed)
    assert paths.floor_runs(["docs/x.md", changed])


@pytest.mark.parametrize(
    "changed",
    [
        "the_one/agents.md",
        "the_one/connectors/README.md",
        "the_one/README.md",
        "CLAUDE.md",
        "missions/01/mission.md",
        "evals/run.py",
        "tests/test_x.py",
        "tests/browser/test_x.py",
        "scripts/test_history/catalog_cli.py",
        "scripts/test_history/__main__.py",
    ],
)
def test_floor_trigger_does_not_fire(changed: str) -> None:
    assert not paths.floor_trigger(changed)
    assert not paths.floor_runs([changed])


def test_floor_runs_over_no_paths_is_false() -> None:
    assert not paths.floor_runs([])


# ---- AC4: the ranked trigger -----------------------------------------------------------------


@pytest.mark.parametrize(
    "changed",
    [
        "tests/browser/_nav.py",
        "tests/_credential_helpers.py",
        "tests/conftest.py",
        "tests/fixtures/charts/x.json",
        "tests/browser/test_x.py",
        "the_one/agent/loop.py",
        "scripts/gate/paths.py",
    ],
)
def test_browser_relevant_ranks(changed: str) -> None:
    assert paths.browser_relevant(changed)
    assert paths.ranked_runs(["docs/x.md", changed])


@pytest.mark.parametrize(
    "changed",
    [
        "tests/test_x.py",
        "docs/x.md",
        "squawks/x.md",
        ".doodlebug/results/x.json",
        "the_one/agents.md",
    ],
)
def test_not_browser_relevant_does_not_rank(changed: str) -> None:
    assert not paths.browser_relevant(changed)
    assert not paths.ranked_runs([changed])


def test_floor_trigger_implies_browser_relevant() -> None:
    for p in ("the_one/x.py", "pyproject.toml", "scripts/run-tests.sh"):
        assert paths.floor_trigger(p) and paths.browser_relevant(p)


# ---- engines (DD6) ---------------------------------------------------------------------------


def test_engines_default_to_none_for_an_ordinary_change() -> None:
    assert paths.gate_engines(["the_one/x.py", "tests/browser/test_a.py"]) == (None, "")


def test_engine_harness_path_asks_for_both_engines() -> None:
    engines, why = paths.gate_engines(["the_one/x.py", "tests/browser/_ui_engines.py"])
    assert engines == list(BOTH)
    assert why == "engine harness changed: tests/browser/_ui_engines.py"


def test_engine_reason_lists_three_and_counts_the_rest() -> None:
    changed = ["Makefile", "pyproject.toml", "uv.lock", "scripts/run-tests.sh"]
    _engines, why = paths.gate_engines(changed)
    assert why == "engine harness changed: Makefile, pyproject.toml, uv.lock (+1 more)"


def test_change_not_computable_asks_for_both_engines() -> None:
    engines, why = paths.gate_engines(None, "bad range")
    assert engines == list(BOTH) and why == "change not computable: bad range"


# ---- the harness lists (scripts/gate/harness.py) ---------------------------------------------

REPO_ROOT = Path(__file__).resolve().parent.parent
SETUP = "scripts/setup-webkit-userland.sh"
SINK = ("tests/browser/_widget_sink.py", "scripts/widget_sink.py")


def test_a_recorder_change_is_harness_and_the_catalog_command_is_not() -> None:
    assert any(harness.glob_match(g, "scripts/test_history/record.py") for g in harness.HARNESS)
    assert not any(
        harness.glob_match(g, "scripts/test_history/record.py") for g in harness.OFFLINE_TOOLS
    )
    assert any(
        harness.glob_match(g, "scripts/test_history/catalog_cli.py") for g in harness.OFFLINE_TOOLS
    )
    assert paths.floor_trigger("scripts/test_history/record.py")
    assert not paths.floor_trigger("scripts/test_history/catalog_cli.py")


def test_the_harness_names_the_gate_the_floor_helper_and_not_the_retired_map() -> None:
    assert "scripts/gate/**" in harness.HARNESS and "tests/browser/_floor.py" in harness.HARNESS
    assert not [g for g in harness.HARNESS if "test_map" in g]


def test_every_non_glob_engine_harness_path_exists() -> None:
    for entry in harness.ENGINE_HARNESS:
        if "*" not in entry:
            assert (REPO_ROOT / entry).exists(), entry


def test_the_html_builder_and_the_widget_sink_are_engine_harness_but_not_floor_harness() -> None:
    for entry in ("tests/browser/_harness_doc.py", SETUP, *SINK):
        assert harness.engine_harness_match(entry)
    # the userland script and the sink do not change the floor decision on their own harness list
    for entry in (SETUP, *SINK):
        assert not any(harness.glob_match(g, entry) for g in harness.HARNESS)
    for entry in harness.ENGINE_HARNESS:
        assert entry in (SETUP, *SINK) or any(
            harness.glob_match(g, entry) for g in harness.HARNESS
        ), entry


def test_glob_match_crosses_directories_only_with_a_double_star() -> None:
    assert harness.glob_match("scripts/gate/**", "scripts/gate/a/b.py")
    assert harness.glob_match("the_one/**/README.md", "the_one/README.md")
    assert harness.glob_match("scripts/*.sh", "scripts/x.sh")
    assert not harness.glob_match("scripts/*.sh", "scripts/a/x.sh")
    assert harness.glob_match("a?c", "abc") and not harness.glob_match("a?c", "a/c")


# ---- AC2: the rule ---------------------------------------------------------------------------


def test_the_three_steps_in_order_and_reasons() -> None:
    functions = build({"a": 3, "b": 3, "c": 3})
    floor_items = [fn(0, "c")[1][0]]
    result = run(
        functions,
        run_floors=True,
        floors=[("area", "chats", floor_items)],
        edited=[fn(1, "a")[0]],
        ranked_files=[path("b")],
    )
    steps = [p.step for p in result.picks]
    assert steps == sorted(steps, key=rule.STEPS.index)
    assert result.picks[0].reason == "floor:area:chats"
    assert result.picks[1].reason == f"edited:{path('a')}"
    assert {p.reason for p in result.picks[2:]} == {"ranked:1"}
    assert result.counts == {"floor": 1, "edited": 1, "ranked": 3}
    assert result.candidates == {"floor": 1, "edited": 1, "ranked": 3}


def test_floor_groups_keep_their_order_and_security_reason() -> None:
    functions = build({"a": 2})
    a, b = fn(0)[1], fn(1)[1]
    result = run(functions, run_floors=True, floors=[("area", "x", a), ("security", "y", b)])
    assert [p.reason for p in result.picks] == ["floor:area:x", "floor:security:y"]


def test_floor_does_not_run_without_the_trigger() -> None:
    result = run(build({"a": 2}), run_floors=False, floors=[("area", "x", fn(0)[1])])
    assert result.picks == [] and result.candidates["floor"] == 0


def test_nothing_is_picked_twice() -> None:
    functions = build({"a": 3})
    same = fn(0)[1]
    result = run(
        functions,
        run_floors=True,
        floors=[("area", "x", same)],
        edited=[fn(0)[0], fn(1)[0]],
        ranked_files=[path("a")],
    )
    assert len(result.items) == len(set(result.items)) == 3
    assert [p.step for p in result.picks] == ["floor", "edited", "ranked"]


def test_edited_limit_is_in_items_not_functions() -> None:
    functions = build({"a": 30})
    edited = [fn(n)[0] for n in range(30)]
    result = run(functions, edited=edited)
    assert result.counts["edited"] == rule.EDITED_MAX == 20
    assert result.candidates["edited"] == 30
    assert result.edited_left_out == edited[20:]


def test_edited_limit_counts_both_engine_items() -> None:
    functions = build({"a": 30}, BOTH)
    result = run(functions, engines=BOTH, edited=[fn(n)[0] for n in range(30)])
    assert result.counts["edited"] == 20  # ten functions at two items
    assert len(result.edited_left_out) == 20


def test_edited_goes_in_diff_order_and_skips_uncollected() -> None:
    functions = build({"a": 3})
    edited = [fn(2)[0], "tests/browser/test_a.py::test_gone", fn(0)[0]]
    result = run(functions, edited=edited)
    assert names(result, "edited") == ["test_02", "test_00"]


def test_edited_takes_one_item_per_engine_under_both() -> None:
    function = "tests/browser/test_a.py::test_p"
    items = [f"{function}[{e}-{c}]" for e in BOTH for c in ("x", "y")]
    result = run({function: items}, engines=BOTH, edited=[function])
    assert result.items == [f"{function}[chromium-x]", f"{function}[webkit-x]"]


def test_a_position_only_for_a_file_with_an_unpicked_function() -> None:
    # file a is fully picked by the edited step, so it takes no position: b is first (allowance 8)
    functions = build({"a": 2, "b": 12, "c": 12})
    result = run(
        functions,
        edited=[fn(0, "a")[0], fn(1, "a")[0]],
        ranked_files=[path("a"), path("b"), path("c")],
        cap=2 + 8 + 6,
    )
    ranked = [p for p in result.picks if p.step == "ranked"]
    assert [p.reason for p in ranked] == ["ranked:2"] * 8 + ["ranked:3"] * 6


def test_quota_sequence_by_position() -> None:
    functions = build({f: 20 for f in "abcdefgh"})
    ranked_files = [path(f) for f in "abcdefgh"]
    result = run(functions, ranked_files=ranked_files, cap=8 + 6 + 4 + 3 + 2 + 2 + 1 + 1)
    counts = [sum(p.reason == f"ranked:{n}" for p in result.picks) for n in range(1, 9)]
    assert counts == [8, 6, 4, 3, 2, 2, 1, 1]


def test_quota_halves_under_both_engines() -> None:
    functions = build({f: 10 for f in "abcdefg"}, BOTH)
    result = run(
        functions,
        engines=BOTH,
        ranked_files=[path(f) for f in "abcdefg"],
        cap=2 * (4 + 3 + 2 + 2 + 1 + 1 + 1),
    )
    counts = [sum(p.reason == f"ranked:{n}" for p in result.picks) for n in range(1, 8)]
    assert counts == [8, 6, 4, 4, 2, 2, 2]  # items: two a function
    assert rule.quota_at(1, BOTH) == 4 and rule.quota_at(9, BOTH) == 1
    assert rule.quota_at(1, ("chromium",)) == 8 and rule.quota_at(9, ("chromium",)) == 1


def test_a_skipped_function_costs_no_quota() -> None:
    # Under both engines a function costs two items. Three slots: one function fits, the second
    # cannot (quota pass and fill pass both try it); the warning is said once.
    functions = build({"a": 2}, BOTH)
    result = run(functions, engines=BOTH, ranked_files=[path("a")], cap=3)
    assert len(result.items) == 2
    assert (
        len([w for w in result.warnings if w.startswith("cap: skipped 2 item(s) of ranked")]) == 1
    )


def test_a_function_that_does_not_fit_is_skipped_and_the_next_tried() -> None:
    big, small = "tests/browser/test_a.py::test_big", "tests/browser/test_a.py::test_small"
    # big costs two items (one a gate engine), small one; one slot is left
    functions = {
        big: [f"{big}[chromium]", f"{big}[webkit]"],
        small: [f"{small}[chromium]"],
    }
    result = run(functions, engines=BOTH, passage={path("a"): big}, ranked_files=[path("a")], cap=1)
    assert result.items == [f"{small}[chromium]"]
    assert result.warnings == ["cap: skipped 2 item(s) of ranked (ranked:1): 1 slot(s) left"]


def test_skipped_function_leaves_its_allowance_to_the_quota() -> None:
    # a: allowance 8, but only the one function fits (cap 3 after floor); costs no quota and the
    # remaining functions still go in the fill pass when slots exist: nothing exceeds the cap.
    functions = build({"a": 10, "b": 10})
    result = run(functions, ranked_files=[path("a"), path("b")], cap=9)
    assert names(result, "ranked")[:8] == [f"test_{n:02d}" for n in range(8)]
    assert result.picks[8].reason == "ranked:2"
    assert len(result.items) == 9


def test_carry_passes_unspent_allowance_to_the_next_file() -> None:
    # a has 2 functions (allowance 8): 6 are carried; b (position 2, allowance 6) gets 12
    functions = build({"a": 2, "b": 30, "c": 30})
    result = run(functions, ranked_files=[path("a"), path("b"), path("c")], cap=2 + 12 + 4)
    # in pick order (the quota pass, not the fill pass): without the carry b would stop at 6 and
    # c's four would come before b's other six
    reasons = [p.reason for p in result.picks]
    assert reasons == ["ranked:1"] * 2 + ["ranked:2"] * 12 + ["ranked:3"] * 4


def test_carry_reaches_a_file_that_the_cap_would_otherwise_cut() -> None:
    functions = build({"a": 2, "b": 30, "c": 30})
    result = run(functions, ranked_files=[path("a"), path("b"), path("c")], cap=2 + 10)
    assert [p.reason for p in result.picks] == ["ranked:1"] * 2 + ["ranked:2"] * 10


def test_carry_chains_through_files_that_run_dry() -> None:
    functions = build({"a": 1, "b": 1, "c": 40, "d": 40})
    ranked_files = [path(f) for f in "abcd"]
    result = run(functions, ranked_files=ranked_files, cap=1 + 1 + 16 + 3)
    # c's own 4, plus a's unspent 7 and b's unspent 5, then d's own 3: all in the quota pass
    reasons = [p.reason for p in result.picks]
    assert reasons == ["ranked:1", "ranked:2"] + ["ranked:3"] * (4 + 7 + 5) + ["ranked:4"] * 3


def test_fill_pass_takes_the_rest_in_rank_order_without_quota() -> None:
    functions = build({"a": 10, "b": 10})
    result = run(functions, ranked_files=[path("a"), path("b")])
    assert len(result.items) == 20
    reasons = [p.reason for p in result.picks]
    # quota pass: a 8, b 6; fill pass: the rest of a (2) then of b (4)
    assert reasons == ["ranked:1"] * 8 + ["ranked:2"] * 6 + ["ranked:1"] * 2 + ["ranked:2"] * 4
    assert names(result, "ranked")[8 + 6 : 8 + 6 + 2] == ["test_08", "test_09"]
    assert result.ranked_not_reached == []


def test_fill_pass_stops_at_the_cap() -> None:
    functions = build({"a": 60, "b": 60})
    result = run(functions, ranked_files=[path("a"), path("b")])
    assert len(result.items) == rule.CAP == 100
    assert result.candidates["ranked"] == 120


def test_the_cap_is_never_exceeded_across_steps() -> None:
    functions = build({"a": 60, "b": 60})
    floors = [("area", "x", [i for n in range(50) for i in fn(n, "a")[1]])]
    result = run(
        functions,
        run_floors=True,
        floors=floors,
        edited=[fn(n, "b")[0] for n in range(30)],
        ranked_files=[path("a"), path("b")],
        cap=75,
    )
    assert len(result.items) == 75
    assert result.counts["floor"] == 50
    assert result.counts["edited"] == 20
    assert result.counts["ranked"] == 5


def test_passage_function_goes_first_then_shortest_then_id() -> None:
    functions = build({"a": 4})
    seconds = {fn(0)[1][0]: 5.0, fn(1)[1][0]: 1.0, fn(2)[1][0]: 1.0, fn(3)[1][0]: 9.0}
    result = run(
        functions,
        ranked_files=[path("a")],
        passage={path("a"): fn(3)[0]},
        seconds=seconds,
    )
    assert names(result, "ranked") == ["test_03", "test_01", "test_02", "test_00"]


def test_default_seconds_stand_in_for_unrecorded_items() -> None:
    functions = build({"a": 3})
    seconds = {fn(0)[1][0]: 7.0, fn(2)[1][0]: 0.5}  # test_01 has none: default 2.0
    result = run(functions, ranked_files=[path("a")], seconds=seconds, default_seconds=2.0)
    assert names(result, "ranked") == ["test_02", "test_01", "test_00"]


def test_an_unranked_file_is_never_visited() -> None:
    functions = build({"a": 3, "b": 3, "z": 50})
    result = run(functions, ranked_files=[path("b"), path("a")])
    assert {p.item.split("::")[0] for p in result.picks} == {path("a"), path("b")}
    assert result.candidates["ranked"] == 6


def test_a_ranked_file_without_collected_functions_is_dropped() -> None:
    functions = build({"a": 2})
    result = run(functions, ranked_files=["tests/browser/test_gone.py", path("a")])
    assert {p.reason for p in result.picks} == {"ranked:1"}


def test_not_reached_files_are_listed() -> None:
    functions = build({"a": 20, "b": 20, "c": 20})
    result = run(functions, ranked_files=[path("a"), path("b"), path("c")], cap=8)
    assert result.ranked_not_reached == [path("b"), path("c")]


def test_edited_left_out_excludes_a_function_the_floor_took() -> None:
    functions = build({"a": 25})
    floor_items = fn(0)[1]
    edited = [fn(n)[0] for n in range(25)]
    result = run(functions, run_floors=True, floors=[("area", "x", floor_items)], edited=edited)
    assert result.counts["edited"] == 20
    assert result.edited_left_out == edited[21:]


def test_ranked_picks_stop_when_the_edited_step_filled_the_cap() -> None:
    functions = build({"a": 5, "b": 5})
    result = run(
        functions, edited=[fn(n, "a")[0] for n in range(5)], ranked_files=[path("b")], cap=5
    )
    assert result.counts == {"floor": 0, "edited": 5, "ranked": 0}
    assert result.ranked_not_reached == [path("b")]
