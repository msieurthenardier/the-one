"""The gate's stage, renderer and entry point (sortie 32 leg 1 pass B).

The stage runs against a fake catalog, a fake doodlebug and a fake change in a scratch repo: no
git, no collect, no browser. ``tests/test_gate_select.py`` covers the pure rule and the triggers.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.gate import __main__ as gate_main
from scripts.gate import diff, floor, picker, render, stage
from scripts.test_history import catalog

REPO = Path(__file__).resolve().parent.parent

SRC = "def test_one():\n    pass\n\n\ndef test_two():\n    pass\n"  # one: 1-2, two: 5-6
A, B, C = (f"tests/browser/test_{n}.py" for n in "abc")


def _record(function: str, *, marks: tuple[str, ...] = ()) -> dict:
    path = function.split("::", 1)[0]
    return {
        "test": function,
        "file": path,
        "collected": True,
        "lane": "shared",
        "marks": list(marks),
        "items": [f"{function}[chromium]", f"{function}[webkit]"],
    }


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """``stage.run`` against five fake functions in three files; ``w.change`` is the change,
    ``w.answer`` doodlebug's answer; ``w.calls`` records what the fakes were asked."""
    (tmp_path / "tests" / "browser").mkdir(parents=True)
    for path in (A, B, C):
        (tmp_path / path).write_text(SRC, encoding="utf-8")
    functions = [f"{p}::{n}" for p in (A, B, C) for n in ("test_one", "test_two")]
    floor_fn = f"{C}::test_one"
    records = [_record(f, marks=("floor",) if f == floor_fn else ()) for f in functions]
    w = SimpleNamespace(
        repo=tmp_path,
        floor_fn=floor_fn,
        functions=functions,
        calls=[],
        hunks={},
        result=catalog.SyncResult(catalog.Catalog({}, {r["test"]: r for r in records})),
        answer=picker.Ranking(version="0.5.0", mode="fused", paths=(B, A, C)),
        change=diff.Change(
            base="b" * 40,
            new_rev=None,
            files=[diff.FileChange("the_one/x.py", "M"), diff.FileChange(A, "M")],
        ),
    )
    w.hunks[A] = [diff.Hunk(5, 2, 5, 2)]  # test_two

    def rank_files(repo, query, rev, files):
        w.calls.append(("rank", query, rev, set(files)))
        if not w.answer.ok:
            return w.answer
        kept = tuple(p for p in w.answer.paths if p in files)
        return picker.Ranking(
            version=w.answer.version,
            mode=w.answer.mode,
            paths=kept,
            without_vectors=w.answer.without_vectors,
        )

    def sync(repo, directory=None):
        w.calls.append(("sync",))
        return w.result

    monkeypatch.setattr(stage.picker, "rank_files", rank_files)
    monkeypatch.setattr(stage.catalog, "sync", sync)
    monkeypatch.setattr(stage.diff, "compute_change", lambda repo, spec: w.change)
    monkeypatch.setattr(stage.diff, "file_hunks", lambda repo, c, p: w.hunks.get(p, []))
    monkeypatch.setattr(stage.record, "read_durations", lambda directory=None: {})
    monkeypatch.setattr(stage, "_read", lambda repo, path: "")
    monkeypatch.setattr(
        stage.testfiles,
        "floor_marks",
        lambda path, src: [
            SimpleNamespace(id=floor_fn, kind="area", name="chats", cases=None, error=None)
        ],
    )
    monkeypatch.setenv("THE_ONE_TEST_HISTORY", "1")
    monkeypatch.setenv("THE_ONE_TEST_ENGINES", "chromium")
    return w


def go(w, query: str | None = "the query", **kw):
    return stage.run(w.repo, cap=100, query=query, **kw)


# ---- AC1: the capped file and the JSON -------------------------------------------------------


def test_the_selection_is_floor_then_edited_then_ranked(world) -> None:
    out = go(world)
    picks = [(p.step, p.reason, p.item) for p in out.result.picks]
    assert picks[0] == ("floor", "floor:area:chats", f"{C}::test_one[chromium]")
    assert picks[1] == ("edited", f"edited:{A}", f"{A}::test_two[chromium]")
    ranked = [p for p in picks if p[0] == "ranked"]
    assert [r[1] for r in ranked] == ["ranked:1", "ranked:1", "ranked:2", "ranked:3"]
    assert ranked[0][2].startswith(B)  # doodlebug's best file first
    assert out.engines == ["chromium"] and out.engines_why == ""
    assert out.result.counts == {"floor": 1, "edited": 1, "ranked": 4}
    seen = {p[2] for p in picks}
    assert len(seen) == len(picks) == 6  # nothing picked twice


def test_the_capped_file_has_the_header_and_three_children(world) -> None:
    out = go(world)
    text = render.capped_text(out)
    head = text.splitlines()[:5]
    assert head == [
        "# capped",
        "# engines: chromium",
        "# cap: 100",
        "# query: the query",
        "# candidates: floor=1 edited=1 ranked=6",
    ]
    assert [ln for ln in text.splitlines() if ln.startswith("# child")] == [
        "# child 1",
        "# child 2",
        "# child 3",
    ]
    listed = [ln for ln in text.splitlines() if not ln.startswith("#")]
    assert sorted(listed) == sorted(out.result.items)
    by_file = {}
    for n, group in enumerate(out.children):
        for item in group:
            by_file.setdefault(item.split("::")[0], set()).add(n)
    assert all(len(v) == 1 for v in by_file.values())  # a file stays in one child


def test_the_json_keys_and_the_lines(world) -> None:
    out = go(world)
    data = json.loads(render.as_json(out))
    assert data["error"] is None and data["count"] == len(data["picks"]) == 6
    assert data["counts"] == {"floor": 1, "edited": 1, "ranked": 4}
    assert data["engines"] == ["chromium"]
    assert set(data["picks"][0]) == {"item", "step", "reason"}
    assert set(data["picker"]) >= {"name", "version", "mode", "ranked", "without_vectors", "reason"}
    assert data["lines"] == [
        "capped: 6 item(s) of at most 100 (floor 1, edited 1, ranked 4)",
        "engines: chromium",
        "query: the query",
        "ranked: doodlebug 0.5.0 (fused), 3 files ranked, 0 without vectors",
    ]
    explain = json.loads(render.as_json(out, explain=True))["lines"]
    assert explain[4:] == [f"{p.step} {p.reason} {p.item}" for p in out.result.picks]


def test_left_out_lines_name_only_the_nonzero_parts(world) -> None:
    out = go(world)
    assert render.left_out_line(out) is None
    out.result.edited_left_out = ["f"]
    out.result.ranked_not_reached = ["p", "q"]
    assert render.left_out_line(out) == (
        "left out: edited 1 function(s) over the 20 limit, ranked 2 file(s) not reached of 3"
    )
    out.result.edited_left_out = []
    assert render.left_out_line(out) == "left out: ranked 2 file(s) not reached of 3"


def test_a_deleted_browser_test_gives_no_edited_picks(world) -> None:
    world.change.files = [diff.FileChange("the_one/x.py", "M"), diff.FileChange(A, "D")]
    assert go(world, query=None).result.counts["edited"] == 0


def test_a_new_browser_test_file_edits_every_function(world) -> None:
    world.change.files = [diff.FileChange(A, "A")]
    out = go(world, query=None)
    assert out.result.counts["edited"] == 2
    assert out.result.counts["floor"] == 0  # a test file alone does not trigger the floor


# ---- AC5: nothing browser-relevant -----------------------------------------------------------


def _explode(*a, **k):
    raise AssertionError("must not be called")


@pytest.mark.parametrize("changed", [["docs/x.md"], ["tests/test_x.py", "squawks/x.md"], []])
def test_no_browser_relevant_change_picks_nothing_and_never_syncs(
    world, monkeypatch: pytest.MonkeyPatch, changed: list[str]
) -> None:
    monkeypatch.setattr(stage.catalog, "sync", _explode)
    monkeypatch.setattr(stage.picker, "rank_files", _explode)
    world.change.files = [diff.FileChange(p, "M") for p in changed]
    out = go(world, query="a query")
    assert out.result.items == [] and out.result.picks == []
    data = json.loads(render.as_json(out))
    assert data["count"] == 0 and data["picks"] == [] and data["error"] is None
    assert "ranked: none (no browser-relevant change)" in data["lines"]
    assert data["picker"]["name"] == "none"
    assert render.capped_text(out).count("# child") == 3


# ---- AC6: the ranked line --------------------------------------------------------------------


def test_ranked_line_when_it_ran(world) -> None:
    assert go(world).ranked_line == "doodlebug 0.5.0 (fused), 3 files ranked, 0 without vectors"


def test_ranked_line_without_vectors_counts(world) -> None:
    world.answer = picker.Ranking(version="0.5.0", mode="keyword", paths=(A,), without_vectors=4)
    assert go(world).ranked_line == "doodlebug 0.5.0 (keyword), 1 files ranked, 4 without vectors"


def test_ranked_line_no_query(world) -> None:
    for query in (None, "", "  \t\n "):
        out = go(world, query=query)
        assert out.ranked_line == "none (no query)"
        assert out.picker["name"] == "none" and out.picker["reason"] == "no query"
    assert not [c for c in world.calls if c[0] == "rank"]


def test_ranked_line_no_browser_relevant_change_beats_no_query(world) -> None:
    world.change.files = [diff.FileChange("docs/x.md", "M")]
    assert go(world, query=None).ranked_line == "none (no browser-relevant change)"


def test_ranked_line_doodlebug_not_installed(world) -> None:
    world.answer = picker.none("dbug not found")
    assert go(world).ranked_line == "none (doodlebug not installed)"


@pytest.mark.parametrize("reason", ["exit 2", "timed out after 60s"])
def test_ranked_line_doodlebug_failed(world, reason: str) -> None:
    world.answer = picker.none(reason)
    out = go(world)
    assert out.ranked_line == f"none (doodlebug failed: {reason})"
    assert out.result.counts["ranked"] == 0 and out.result.counts["floor"] == 1


# ---- AC7: engines ----------------------------------------------------------------------------


def test_chromium_alone_by_default(world) -> None:
    out = go(world)
    assert out.engines == ["chromium"]
    assert "engines: chromium" in render.lines(out)
    assert all(p.item.endswith("[chromium]") for p in out.result.picks)


def test_an_engine_harness_change_asks_for_both_with_the_reason(world) -> None:
    world.change.files.append(diff.FileChange("tests/browser/conftest.py", "M"))
    out = go(world)
    assert out.engines == ["chromium", "webkit"]
    assert out.engines_why == "engine harness changed: tests/browser/conftest.py"
    assert (
        "engines: chromium,webkit (engine harness changed: tests/browser/conftest.py)"
        in render.lines(out)
    )
    assert any(p.item.endswith("[webkit]") for p in out.result.picks)


def test_the_callers_engines_apply_when_the_selection_does_not_ask(
    world, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("THE_ONE_TEST_ENGINES", "webkit")
    assert go(world).engines == ["webkit"]
    monkeypatch.setenv("THE_ONE_TEST_ENGINES", "nonsense")
    assert go(world).engines == ["chromium", "webkit"]
    monkeypatch.delenv("THE_ONE_TEST_ENGINES")
    assert go(world).engines == ["chromium", "webkit"]


def test_a_both_engines_selection_wins_over_the_callers(
    world, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("THE_ONE_TEST_ENGINES", "chromium")
    world.change.files.append(diff.FileChange("scripts/run-tests.sh", "M"))
    assert go(world).engines == ["chromium", "webkit"]


# ---- AC8: change not computable --------------------------------------------------------------


def test_a_change_that_cannot_be_computed_runs_the_floor_on_both_engines(world) -> None:
    world.change = diff.Change(full_reason="no main or origin/main to take the merge-base with")
    out = go(world)
    why = "no main or origin/main to take the merge-base with"
    assert out.engines == ["chromium", "webkit"]
    assert out.result.counts["floor"] == 2 and out.result.counts["edited"] == 0
    assert f"change not computable ({why}): floor and both engines" in out.warnings
    assert f"engines: chromium,webkit (change not computable: {why})" in render.lines(out)
    assert out.result.counts["ranked"] > 0
    rank = [c for c in world.calls if c[0] == "rank"]
    assert rank and rank[0][2] is None  # ranked at the working tree


def test_a_change_that_cannot_be_computed_without_a_query_skips_ranked(world) -> None:
    world.change = diff.Change(full_reason="x")
    out = go(world, query=None)
    assert out.result.counts["ranked"] == 0 and out.ranked_line == "none (no query)"


def test_a_range_ranks_at_its_new_revision(world) -> None:
    world.change.new_rev = "c" * 40
    go(world, range_spec="a..b")
    assert [c for c in world.calls if c[0] == "rank"][0][2] == "c" * 40


# ---- AC8b: errors and warnings ---------------------------------------------------------------


def test_a_malformed_range_gives_error_json_and_a_nonzero_exit(capsys) -> None:
    rc = gate_main.main(["select", "--cap", "100", "--json", "--range", "not-a-range"])
    data = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert "--range wants A..B" in data["error"] and data["count"] == 0 and data["lines"] == []


def test_any_exception_in_select_gives_error_json(monkeypatch, capsys, tmp_path: Path) -> None:
    def boom(*a, **k):
        raise RuntimeError("the catalog is gone")

    monkeypatch.setattr(stage, "run", boom)
    out_file = tmp_path / "sel.txt"
    rc = gate_main.main(["select", "--cap", "100", "--json", "--output", str(out_file)])
    assert rc == 1 and not out_file.exists()
    assert json.loads(capsys.readouterr().out)["error"] == "RuntimeError: the catalog is gone"


def test_a_collect_error_raises(world) -> None:
    world.result.collect_error = "collect exploded"
    with pytest.raises(RuntimeError, match="collect exploded"):
        go(world)


def test_select_writes_the_file_and_prints_json(world, monkeypatch, capsys, tmp_path) -> None:
    monkeypatch.setattr(gate_main, "REPO", world.repo)
    out_file = tmp_path / "sel.txt"
    rc = gate_main.main(
        ["select", "--cap", "100", "--output", str(out_file), "--json", "--query=the query"]
    )
    data = json.loads(capsys.readouterr().out)
    assert rc == 0 and data["error"] is None and data["count"] == 6
    assert out_file.read_text(encoding="utf-8").startswith("# capped\n")
    rc = gate_main.main(["select", "--cap", "100", "--query=the query", "--explain"])
    text = capsys.readouterr().out
    assert rc == 0 and text.splitlines()[0].startswith("capped: 6 item(s)")
    assert "floor floor:area:chats" in text


def test_the_collected_count_warning_is_kept(world) -> None:
    world.result.items_before, world.result.items_after = 12, 9
    out = go(world)
    assert any("collected browser items fell from 12 to 9" in w for w in out.warnings)
    world.result.items_after = 12
    assert not any("fell" in w for w in go(world).warnings)


def test_the_history_off_warning_is_kept(world, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("THE_ONE_TEST_HISTORY", "0")
    assert stage.HISTORY_OFF_WARNING in go(world).warnings


def test_there_is_no_freshness_warning(world) -> None:
    assert not [w for w in go(world).warnings if "fresh" in w or "per-test" in w]


def test_the_query_is_sanitized() -> None:
    assert stage.sanitize_query("  a\r\nb\tc  ") == "a  b c"
    assert stage.sanitize_query(None) == "" and stage.sanitize_query("\n\t") == ""
    assert len(stage.sanitize_query("x" * 900)) == 500


def test_a_query_of_whitespace_is_empty_for_the_ranked_trigger(world) -> None:
    assert go(world, query=" \n ").ranked_line == "none (no query)"


# ---- a whole selection ------------------------------------------------------------------------
# (that no map module is ever loaded is guarded in a fresh interpreter by
# ``tests/test_gate_isolation.py``)


def test_a_whole_selection_has_all_three_steps(world) -> None:
    out = go(world)
    steps = {p.step for p in out.result.picks}
    assert steps == {"floor", "edited", "ranked"}  # all three non-empty
    assert json.loads(render.as_json(out))["error"] is None


# ---- the floor fallback (its facts are checked in tests/test_gate_floor.py) --------------------


def test_the_gate_floor_prints_to_stdout_without_an_output_file(capsys) -> None:
    assert gate_main.main(["floor"]) == 0
    assert capsys.readouterr().out == floor.capped_text(REPO)
