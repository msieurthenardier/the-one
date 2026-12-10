"""The replay (M40 F3 L3, DD14): judging a case, the run through the gate's own code path, the
bar with and without the floor, the backtest column and the report. A scratch repo and a
synthetic snapshot; no test reads the real history directory."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.test_history import cap, cases, catalog, common, replay, replay_render
from tests._history_fixtures import commit, make_repo

F = "tests/browser/test_a.py"
HIT = f"{F}::test_hit"
FLOORED = f"{F}::test_floored"
GONE = f"{F}::test_gone"


def pick(item: str, step: str = "change") -> cap.Pick:
    return cap.Pick(item, step, "r")


def capped(*picks: cap.Pick, step2: list | None = None, **kw) -> cap.Capped:
    got = cap.Capped(picks=list(picks), counts={p.step: 1 for p in picks}, **kw)
    got.step2 = step2 if step2 is not None else [(p.item, "f", 1) for p in picks]
    got.step2_functions = sum(1 for _i, m, _n in got.step2 if m == "f")
    got.step2_files = len(got.step2) - got.step2_functions
    return got


# --- judging one case -------------------------------------------------------------------------


def test_a_function_target_is_caught_by_any_of_its_items_and_credits_the_first_step() -> None:
    got = capped(
        pick(f"{HIT}[chromium]", "floor"), pick(f"{HIT}[webkit]"), step2=[("x[a]", "f", 1)]
    )
    row = replay.judge(HIT, got, {HIT})
    assert row["caught"] and row["step"] == "floor" and row["floor_target"] is True
    assert row["rank"] is None  # not in step 2's order


def test_a_bracketed_target_is_one_exact_item_and_its_rank_is_read_from_step_two() -> None:
    got = capped(pick(f"{HIT}[webkit]"), step2=[("z", "f", 1), (f"{HIT}[webkit]", "F", 2)])
    assert replay.judge(f"{HIT}[chromium]", got, {HIT})["caught"] is False
    row = replay.judge(f"{HIT}[webkit]", got, {HIT})
    assert row["caught"] and row["rank"] == 2 and row["step"] == "change"
    assert row["floor_target"] is False and row["step2_functions"] == 1 and row["step2_files"] == 1


def test_a_target_that_is_not_in_the_catalog_is_a_miss_with_its_reason() -> None:
    got = capped(pick(f"{GONE}[chromium]"))  # even a pick of it is not credited
    row = replay.judge(GONE, got, {HIT})
    assert row["caught"] is False and row["error"] == "target is not in the catalog"


def test_a_replay_that_raised_is_a_miss_never_dropped() -> None:
    row = replay.judge(HIT, "CapError: collect failed", {HIT})
    assert row["caught"] is False and "collect failed" in row["error"] and row["step"] is None


def test_a_target_the_selection_does_not_pick_is_a_miss_without_an_error() -> None:
    row = replay.judge(HIT, capped(pick(f"{F}::test_other")), {HIT, f"{F}::test_other"})
    assert row["caught"] is False and "error" not in row and row["picked"] == 1


# --- the run through the gate's own code path -------------------------------------------------


@pytest.fixture
def wired(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A scratch repo, a frozen snapshot of three cases and a fake cap stage that records its
    calls and picks what the table says."""
    repo = make_repo(tmp_path)
    (repo / "the_one" / "mod.py").write_text("X = 2\n")
    fix = commit(repo, "flight/3: batch A - the chat factory")
    base = common.git(repo, "rev-parse", "HEAD~1")
    history = tmp_path / "history"
    monkeypatch.setenv("THE_ONE_TEST_HISTORY_DIR", str(history))
    rows = []
    for node, ts in ((HIT, "2026-11-20T09:40:48Z"), (FLOORED, "2026-11-20T09:47:22Z")):
        rows.append(case(node, base, fix, ts))
    rows.append(case(GONE, base, fix, "2026-11-20T09:47:22Z"))
    cases.write_snapshot(repo, history, rows)
    records = {
        t: {"test": t, "file": F, "collected": True, "items": [t], "lane": "chats", "marks": []}
        for t in (HIT, FLOORED)
    }
    monkeypatch.setattr(
        replay.catalog,
        "sync",
        lambda repo, directory=None: catalog.SyncResult(catalog.Catalog({}, records)),
    )
    monkeypatch.setattr(replay.freshness, "default_base", lambda repo: "today-base")
    monkeypatch.setattr(replay.cases, "case_areas", lambda repo, found: ["chats"])
    state = SimpleNamespace(repo=repo, fix=fix, base=base, calls=[], selects=[], changes=[])
    sel = SimpleNamespace(engines=None)

    def change_and_files(repo, range_spec, *, source_only=False, only=()):
        state.changes.append((range_spec, source_only, tuple(only)))
        return SimpleNamespace(), ["files"]

    def fake_select(repo, range_spec=None, *, source_only=False, only=()):
        state.selects.append((range_spec, source_only, tuple(only)))
        return sel

    def fake_run(repo, sel, change, **kw):
        state.calls.append(kw)
        picks = [pick(HIT)]
        if kw["floors"]:
            picks.append(pick(FLOORED, "floor"))
        return capped(*picks, step2=[(HIT, "f", 1)])

    monkeypatch.setattr(replay.cap, "change_and_files", change_and_files)
    monkeypatch.setattr(replay.select, "select", fake_select)
    monkeypatch.setattr(replay.cap, "run", fake_run)
    return state


def case(node: str, base: str, fix: str, ts: str) -> dict:
    return {
        "node": node,
        "commit": base,
        "fixing_commit": fix,
        "fix_paths": ["the_one/mod.py"],
        "subject": "flight/3: batch A - the chat factory",
        "failure_ts": ts,
        "cutoff": ts,
    }


def test_the_replay_passes_the_frozen_rules_to_the_gates_own_code_path(wired) -> None:
    data = replay.run_replay(wired.repo)
    assert isinstance(data, dict) and data["groups"] == 2  # two cutoffs, so two shared inputs
    rng = f"{wired.base}..{wired.fix}"
    assert set(wired.changes) == {(rng, True, ()), (rng, False, ())}  # source-only, and without
    assert (rng, True, ()) in wired.selects
    first = wired.calls[0]
    assert first["cap"] == 100 and first["engines"] == ["chromium"]
    assert first["base"] == "today-base" and first["new_rev"] == wired.fix
    assert first["query"] == "batch A - the chat factory"  # the label stripped
    assert first["files"] == ["files"] and first["step2_order"] in replay.ORDERS
    assert {c["cutoff"] for c in wired.calls} == {"2026-11-20T09:40:48Z", "2026-11-20T09:47:22Z"}


def test_cases_that_share_every_input_are_replayed_once_per_order_and_variant(wired) -> None:
    replay.run_replay(wired.repo)
    # 2 distinct inputs x 2 orders x 4 variants; the 2 cases with one cutoff share their runs
    assert len(wired.calls) == 2 * len(replay.ORDERS) * len(replay.VARIANTS)
    assert {(c["floors"], c["leak_added"]) for c in wired.calls} == {
        (True, False),
        (False, False),
        (True, True),
    }


def test_the_result_counts_a_missing_target_as_a_miss_and_credits_the_floor(wired) -> None:
    data = replay.run_replay(wired.repo)
    main = data["orders"]["hits"]["main"]
    assert [r["caught"] for r in main] == [True, True, False]
    assert main[2]["error"] == "target is not in the catalog"  # counted, not dropped
    assert main[1]["floor_target"] is True and main[0]["floor_target"] is False
    no_floor = data["orders"]["hits"]["without the floor"]
    assert [r["caught"] for r in no_floor] == [True, False, False]
    assert data["breadth"] == {"fixing_commits": 1, "fix_events": 1, "areas": ["chats"]}
    assert data["bar"] == 7 and data["search_unavailable"] is False


def test_a_pass_that_holds_only_with_the_floor_is_printed_as_not_earned(
    wired, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(replay, "BAR", 2)
    data = replay.run_replay(wired.repo)
    text = replay_render.render(data)
    assert "step 2 order hits: caught 2 of 3 (bar 2): PASS" in text  # of the cases replayed
    assert "PASS NOT EARNED" in text and "without the floor 1 of 3" in text
    monkeypatch.setattr(replay, "BAR", 3)
    assert "FAIL" in replay_render.render(replay.run_replay(wired.repo))
    assert "NOT EARNED" not in replay_render.render(replay.run_replay(wired.repo))


def test_a_search_failure_is_said_at_the_top_of_the_report(
    wired, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(repo, sel, change, **kw):
        return capped(pick(HIT), warnings=["query ranking unavailable: boom; using the no-query"])

    monkeypatch.setattr(replay.cap, "run", down)
    text = replay_render.render(replay.run_replay(wired.repo))
    assert text.splitlines()[1].startswith("WARNING: the query ranking was unavailable")


def test_the_report_has_every_table_and_the_json_the_same_data(wired) -> None:
    data = replay.run_replay(wired.repo)
    text = replay_render.render(data)
    for part in (
        "RESULT",
        "PER CASE",
        "PER-STEP COUNTS",
        "CONTRIBUTIONS",
        "SENSITIVITY",
        "BACKTEST",
        "WARNINGS",
        "frozen rules (DD14)",
        "classifier version",
        "host load",
    ):
        assert part in text
    code, out, err = replay_render.run_command(wired.repo, as_json=True, write_capped=None)
    assert code == 0 and err == "" and json.loads(out)["orders"].keys() == data["orders"].keys()


def test_write_capped_writes_each_distinct_replay_per_order(wired, tmp_path: Path) -> None:
    out = tmp_path / "capped"
    data = replay.run_replay(wired.repo, write_capped=out)
    files = sorted(Path(p).name for p in data["capped_files"])
    assert len(files) == 4 and all(f.endswith(("-hits.capped", "-query.capped")) for f in files)
    assert (out / files[0]).read_text().startswith("# capped\n")


def test_no_snapshot_and_an_unresolved_fixing_commit_say_why(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = make_repo(tmp_path)
    history = tmp_path / "history"
    monkeypatch.setenv("THE_ONE_TEST_HISTORY_DIR", str(history))
    assert "no replay snapshot" in replay.run_replay(repo)
    gone = case(HIT, "a" * 40, "f" * 40, "2026-11-20T09:40:48Z")
    cases.write_snapshot(repo, history, [gone])
    assert "no longer resolves" in replay.run_replay(repo)
    code, out, err = replay_render.run_command(repo, as_json=False, write_capped=None)
    assert code == 1 and out == "" and "no longer resolves" in err


def test_a_catalog_sync_failure_is_a_one_line_error_not_a_traceback(
    wired, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(repo, directory=None):
        raise RuntimeError("catalog is locked")

    monkeypatch.setattr(replay.catalog, "sync", boom)
    code, out, err = replay_render.run_command(wired.repo, as_json=False, write_capped=None)
    assert code == 1 and out == ""
    assert err == "replay: the catalog sync failed: RuntimeError: catalog is locked\n"


# --- the backtest column ----------------------------------------------------------------------


class _Replayer:
    def __init__(self, items: list[str]):
        self.items = items

    def capped(self, unit, order, variant):
        return capped(*(pick(i) for i in self.items))


def test_the_backtest_column_marks_hit_miss_and_test_gone_per_order() -> None:
    case_ = {
        "id": "c1",
        "commit": "a" * 40,
        "title": "Mission 1: x",
        "failing": [
            {"file": "tests/browser/test_old.py", "now": None, "into": None},
            {"file": "tests/browser/test_in.py", "now": "tests/browser/test_in.py"},
            {"file": "tests/browser/test_out.py", "now": "tests/browser/test_out.py"},
        ],
    }
    unit = replay.Unit("r", "x", None, "q")
    known = {"tests/browser/test_in.py", "tests/browser/test_out.py"}
    row = replay._backtest_row(
        case_, unit, _Replayer(["tests/browser/test_in.py::t[chromium]"]), known
    )
    states = [f["state"]["hits"] for f in row["files"]]
    assert states == ["test gone", "hit", "MISS"]
    assert row["files"][0]["state"]["query"] == "test gone"


def test_backtest_units_use_the_replays_rules(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    (repo / "the_one" / "mod.py").write_text("X = 3\n")
    sha = commit(repo, "second", date="2026-03-04T05:06:07Z")
    path = repo / replay.BACKTEST
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": "a",
                        "kind": "recorded",
                        "commit": sha,
                        "title": "Sortie 3 leg 1: the thing",
                        "breaking_paths": ["the_one/*.py"],
                        "failing": [],
                    },
                    {"id": "b", "kind": "excluded", "commit": sha, "title": "x"},
                ]
            }
        )
    )
    ((_case, unit),) = replay.backtest_units(repo)
    assert unit.range_spec == f"{sha}^1..{sha}" and unit.new_rev == sha
    assert unit.cutoff == "2026-03-04T05:06:07Z" and unit.query == "the thing"
    assert unit.only == ("the_one/*.py",)
