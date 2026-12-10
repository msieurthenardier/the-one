"""The report, the replay cases and the squawk labels (M40 F1 L2, DD6, DD8, DD9)."""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import pytest

from scripts.test_history import (
    cases,
    catalog,
    classify,
    common,
    episodes,
    reflog,
    report,
    squawks,
    store,
)
from tests._history_fixtures import CODE_FILE, TEST_FILE, commit, git, make_repo

W = "/work/tree"
A = "tests/browser/test_a.py::test_a"
B = "tests/browser/test_a.py::test_b"
C = "tests/browser/test_a.py::test_c"
D = "tests/browser/test_a.py::test_d"
UNIT = "tests/test_unit.py::test_u"


def fail(fid: str, node: str, ts: str, *, origin: str = "lane", **extra) -> dict:
    return {
        "kind": "failure",
        "id": fid,
        "node": node,
        "outcome": "failed",
        "commit": "c1" * 20,
        "ts": ts,
        "started": ts,
        "origin": origin,
        "worktree": W,
        "branch": "main",
        **extra,
    }


def res(fid: str, node: str, cls: str, ts: str, *, origin: str = "lane", **extra) -> dict:
    return {
        "kind": "resolution",
        "failure": fid,
        "node": node,
        "fixing_commit": "f1" * 20,
        "dirty": False,
        "class": cls,
        "fix_paths": ["the_one/x.py"],
        "ts": ts,
        "origin": origin,
        "worktree": W,
        "branch": "main",
        **extra,
    }


def write(d: Path, *recs: dict) -> None:
    for r in recs:
        store.append(r, directory=d)


@pytest.fixture
def scratch(tmp_path: Path):
    return make_repo(tmp_path), tmp_path / "store"


def build(repo: Path, d: Path, universe=None, **kw) -> dict:
    return report.build(
        repo,
        d,
        universe=universe,
        usage=classify.Usage(),
        use_git_history=kw.pop("use_git_history", False),
        **kw,
    )


def row(data: dict, test: str) -> dict:
    (found,) = [r for r in [*data["tests"], *data["retired"]] if r["test"] == test]
    return found


# -- scores ----------------------------------------------------------------------------------


def test_score_is_catches_minus_flakes_minus_test_fixes(scratch):
    repo, d = scratch
    write(
        d,
        fail("a1", A, "2026-12-01T00:00:00Z"),
        res("a1", A, "catch", "2026-12-01T01:00:00Z"),
        fail("a2", A, "2026-12-02T00:00:00Z"),
        res("a2", A, "catch", "2026-12-02T01:00:00Z"),
        fail("a3", A, "2026-12-03T00:00:00Z"),
        res("a3", A, "flake", "2026-12-03T01:00:00Z"),
        fail("b1", B, "2026-12-01T00:00:00Z"),
        res("b1", B, "flake", "2026-12-01T01:00:00Z"),
        fail("b2", B, "2026-12-02T00:00:00Z"),
        res("b2", B, "test-fix", "2026-12-02T01:00:00Z"),
        fail("d1", D, "2026-12-02T00:00:00Z"),
        res("d1", D, "change", "2026-12-02T01:00:00Z"),
        fail("d2", D, "2026-12-04T00:00:00Z"),  # open
    )
    data = build(repo, d, [A + "[chromium]", B, C, D])
    a, b, c, dd = (row(data, t) for t in (A, B, C, D))
    assert (a["score"], a["catches"], a["flakes"]) == (1, 2, 1)
    assert (b["score"], b["flakes"], b["test_fixes"]) == (-2, 1, 1)
    assert c["score"] == 0 and c["last_failure"] is None  # never failed
    assert (dd["score"], dd["changes"], dd["open"]) == (0, 1, 1)
    assert [r["test"] for r in data["tests"]] == [A, C, D, B]  # by score, then catches
    assert data["totals"]["tests"] == 4 and data["totals"]["nonzero_score"] == 2


def test_authoring_unknown_infra_and_open_count_zero(scratch):
    repo, d = scratch
    for i, cls in enumerate(("authoring", "unknown", "infra")):
        write(
            d,
            fail(f"x{i}", A, f"2026-12-0{i + 1}T00:00:00Z"),
            res(f"x{i}", A, cls, f"2026-12-0{i + 1}T01:00:00Z"),
        )
    a = row(build(repo, d, [A]), A)
    assert a["score"] == 0 and a["catches"] == a["flakes"] == a["test_fixes"] == 0


def test_a_recorded_pass_that_closes_two_failures_scores_one_episode(scratch):
    repo, d = scratch
    write(
        d,
        fail("p1", A, "2026-12-01T00:00:00Z"),
        fail("p2", A, "2026-12-02T00:00:00Z"),
        res("p1", A, "catch", "2026-12-03T00:00:00Z"),
        res("p2", A, "catch", "2026-12-03T00:00:00Z"),
    )
    assert row(build(repo, d, [A]), A)["catches"] == 1


def test_a_backfill_episodes_later_failures_do_not_read_as_open(scratch):
    repo, d = scratch
    write(
        d,
        fail("k1", A, "2026-11-01T00:00:00Z", origin="backfill"),
        fail("k2", A, "2026-11-01T00:10:00Z", origin="backfill"),
        res("k1", A, "catch", "2026-11-01T00:20:00Z", origin="backfill"),
        fail("k3", A, "2026-11-02T00:00:00Z", origin="backfill"),  # a real open one, later
    )
    eps = [e for e in episodes.episodes(store.read_all(d)) if e.node == A]
    assert sorted((e.cls, len(e.failures)) for e in eps) == [("catch", 2), ("open", 1)]


def test_the_since_window_drops_older_episodes(scratch):
    repo, d = scratch
    write(
        d,
        fail("o1", A, "2020-01-01T00:00:00Z"),
        res("o1", A, "catch", "2020-01-01T01:00:00Z"),
    )
    assert row(build(repo, d, [A]), A)["catches"] == 1
    assert row(build(repo, d, [A], since_days=30), A)["catches"] == 0


def test_unit_tier_failures_are_not_in_the_browser_report(scratch):
    repo, d = scratch
    write(
        d,
        fail("u1", UNIT, "2026-12-01T00:00:00Z"),
        res("u1", UNIT, "catch", "2026-12-01T01:00:00Z"),
    )
    data = build(repo, d, [A])
    assert [r["test"] for r in data["tests"]] == [A] and not data["retired"]


# -- candidates, retired, the universe --------------------------------------------------------


def test_deletion_candidates_are_tests_with_no_catch_sorted_by_full_runs(scratch, monkeypatch):
    repo, d = scratch
    write(d, fail("a1", A, "2026-12-01T00:00:00Z"), res("a1", A, "catch", "2026-12-01T01:00:00Z"))
    for i in range(3):
        write(
            d,
            {
                "kind": "run",
                "id": f"r{i}",
                "started": f"2026-12-0{i + 2}T00:00:00Z",
                "ts": f"2026-12-0{i + 2}T01:00:00Z",
                "mode": "full",
                "origin": "gate",
                "worktree": W,
                "engines": ["chromium", "webkit"],
                "lanes": {"chats": {"rc": 0, "status": "ok"}},
                "skipped_nodes": [],
            },
        )
    write(
        d,
        fail("b9", B, "2026-12-03T00:00:00Z"),  # B fails in run r1 (started 12-03)
        res("b9", B, "flake", "2026-12-04T00:00:00Z"),
    )
    monkeypatch.setattr(report.lanes, "file_lanes", lambda repo: {TEST_FILE: "chats"})
    monkeypatch.setattr(report, "first_def_times", lambda repo: {})
    data = report.build(repo, d, universe=[A, B, C], usage=classify.Usage(), use_git_history=True)
    assert {r["test"]: r["full_runs"] for r in data["tests"]} == {A: 3, B: 2, C: 3}
    assert [c["test"] for c in data["deletion_candidates"]] == [C, B]  # A has a catch
    assert data["totals"]["deletion_candidates"] == 2


def test_full_runs_passed_leave_out_killed_lanes_other_engines_and_older_runs(scratch, monkeypatch):
    repo, d = scratch

    def run(rid: str, started: str, mode="full", status="ok", engines=("chromium", "webkit"), **kw):
        return {
            "kind": "run",
            "id": rid,
            "started": started,
            "ts": started,
            "mode": mode,
            "origin": "gate",
            "worktree": W,
            "engines": list(engines),
            "lanes": {"chats": {"rc": 0, "status": status}},
            "skipped_nodes": kw.get("skipped", []),
        }

    write(
        d,
        run("ok", "2026-12-05T00:00:00Z"),
        run("select", "2026-12-05T01:00:00Z", mode="select"),
        run("killed", "2026-12-05T02:00:00Z", status="killed"),
        run("nojunit", "2026-12-05T02:30:00Z", status="no-junit"),
        run("chromium", "2026-12-05T03:00:00Z", engines=("chromium",)),
        run("skip", "2026-12-05T04:00:00Z", skipped=[A + "[webkit]"]),
        run("early", "2026-11-01T00:00:00Z"),
    )
    monkeypatch.setattr(report.lanes, "file_lanes", lambda repo: {TEST_FILE: "chats"})
    born = int(common.epoch("2026-12-01T00:00:00Z"))
    monkeypatch.setattr(report, "first_def_times", lambda repo: {(TEST_FILE, "test_a"): born})
    data = report.build(
        repo,
        d,
        universe=[A + "[chromium]", A + "[webkit]"],
        usage=classify.Usage(),
        use_git_history=True,
    )
    # only "ok": the select run, killed and no-junit lanes, a run without WebKit, a run that
    # skipped one item and a run before the def's first commit do not count
    assert row(data, A)["full_runs"] == 1


def test_retired_tests_with_history_are_listed_apart(scratch):
    repo, d = scratch
    old = "tests/browser/test_gone.py::test_old"
    write(
        d, fail("g1", old, "2026-12-01T00:00:00Z"), res("g1", old, "flake", "2026-12-01T01:00:00Z")
    )
    data = build(repo, d, [A])
    assert [r["test"] for r in data["tests"]] == [A]
    assert [r["test"] for r in data["retired"]] == [old]
    assert "retired tests with history (1)" in report.render(data)
    assert old not in [c["test"] for c in data["deletion_candidates"]]


def test_no_universe_lists_the_tests_with_history_and_warns(scratch):
    repo, d = scratch
    write(d, fail("a1", A, "2026-12-01T00:00:00Z"), res("a1", A, "flake", "2026-12-01T01:00:00Z"))
    data = build(repo, d, None, note="collect-only failed: TimeoutExpired")
    assert [r["test"] for r in data["tests"]] == [A] and not data["retired"]
    text = report.render(data)
    assert "warning: collect-only failed: TimeoutExpired" in text


def test_a_collect_only_failure_is_reported_and_does_not_crash_the_report(scratch, monkeypatch):
    repo, d = scratch

    def boom(*a, **k):
        raise subprocess.TimeoutExpired("pytest", 1)

    monkeypatch.setattr(report.subprocess, "run", boom)
    assert report.collect_universe(repo, timeout=1) == (None, "collect-only failed: TimeoutExpired")
    monkeypatch.undo()
    monkeypatch.setattr(
        catalog, "COLLECT", lambda repo, timeout=300: (None, set(), "collect-only broke")
    )
    monkeypatch.setattr(common, "usage_for", lambda repo: classify.Usage())
    data = json.loads(report.run_report(repo, d, since_days=None, as_json=True))
    assert data["universe_note"] == "collect-only broke"
    assert "deletion_candidates" in data and "totals" in data


def test_render_shows_the_columns_and_the_last_failure(scratch):
    repo, d = scratch
    write(
        d,
        fail("a1", A, "2026-12-01T00:00:00Z"),
        res("a1", A, "catch", "2026-12-01T01:00:00Z"),
    )
    text = report.render(build(repo, d, [A, C]))
    assert "score catch flake fix open churn fullruns  test" in text
    assert "2026-12-01 catch c1c1c1c1c->f1f1f1f1f" in text
    assert "deletion candidates (1)" in text  # C; A has a catch


def test_a_dirty_pass_reads_its_fixing_commit_from_the_reflog_in_report_and_cases(scratch):
    repo, d = scratch
    reflog.clear_cache()
    (repo / CODE_FILE).write_text("X = 7\n")
    later = commit(repo, "Fix the thing\n\nThe long body.", date="2030-01-01T00:00:00Z")
    start = git(repo, "rev-list", "--max-parents=0", "HEAD")
    write(
        d,
        fail("a1", A, "2025-01-01T00:00:00Z", commit=start, worktree=str(repo)),
        res(
            "a1",
            A,
            "catch",
            "2025-01-02T00:00:00Z",
            dirty=True,
            fixing_commit=start,
            worktree=str(repo),
        ),
    )
    data = build(repo, d, [A])
    assert row(data, A)["last_failure"]["fixing_commit"] == later
    (case,) = cases.build(repo, d)
    assert case["fixing_commit"] == later and case["commit"] == start
    reflog.clear_cache()


# -- cases (DD9) -----------------------------------------------------------------------------


def test_cases_export_catches_with_both_commits_and_copy_the_message(scratch, monkeypatch):
    monkeypatch.setattr(catalog, "COLLECT", lambda repo, timeout=300: (None, set(), "no collect"))
    repo, d = scratch
    (repo / CODE_FILE).write_text("X = 9\n")
    fix = commit(repo, "Fix subject\n\nFix body line.")
    start = git(repo, "rev-parse", "HEAD~1")
    write(
        d,
        fail("c1", A, "2026-12-01T00:00:00Z", commit=start),
        res("c1", A, "catch", "2026-12-01T01:00:00Z", fixing_commit=fix, fix_paths=[CODE_FILE]),
        # not exported: a flake, a catch without a fixing commit, a catch without a commit
        fail("c2", B, "2026-12-01T00:00:00Z", commit=start),
        res("c2", B, "flake", "2026-12-01T01:00:00Z", fixing_commit=fix),
        fail("c3", C, "2026-12-01T00:00:00Z", commit=start),
        res("c3", C, "catch", "2026-12-01T01:00:00Z", fixing_commit=None),
        fail("c4", D, "2026-12-01T00:00:00Z", commit=None),
        res("c4", D, "catch", "2026-12-01T01:00:00Z", fixing_commit=fix),
        # a unit-tier catch is exported only with --all
        fail("c5", UNIT, "2026-12-01T00:00:00Z", commit=start),
        res("c5", UNIT, "catch", "2026-12-01T01:00:00Z", fixing_commit=fix),
    )
    (case,) = cases.build(repo, d)
    assert case["node"] == A and case["commit"] == start and case["fixing_commit"] == fix
    assert case["fix_paths"] == [CODE_FILE]
    assert case["subject"] == "Fix subject" and case["body"] == "Fix body line."
    assert case["cutoff"] == "2026-12-01T00:00:00Z" == case["failure_ts"]
    assert case["fixed_ts"] == "2026-12-01T01:00:00Z" and case["origin"] == "lane"
    assert len(cases.build(repo, d, browser_only=False)) == 2
    assert json.loads(cases.run_cases(repo, d, as_json=True))[0]["node"] == A
    assert "replay cases: 1" in cases.run_cases(repo, d, as_json=False)


def test_a_recorded_two_failure_episode_exports_one_case(scratch):
    repo, d = scratch
    fix = git(repo, "rev-parse", "HEAD")
    write(
        d,
        fail("e1", A, "2026-12-01T00:00:00Z", commit=fix),
        fail("e2", A, "2026-12-02T00:00:00Z", commit=fix),
        res("e1", A, "catch", "2026-12-03T00:00:00Z", fixing_commit=fix),
        res("e2", A, "catch", "2026-12-03T00:00:00Z", fixing_commit=fix),
    )
    (case,) = cases.build(repo, d)
    assert case["failure"] == "e1" and case["failure_ts"] == "2026-12-01T00:00:00Z"


# -- git-derived inputs ----------------------------------------------------------------------


def test_first_def_times_and_churn_come_from_one_git_log_each(scratch):
    repo, _ = scratch
    (repo / TEST_FILE).write_text(
        (repo / TEST_FILE).read_text() + "\n\nasync def test_later():\n    pass\n"
    )
    later = commit(repo, "add test_later", date="2026-12-01T00:00:00Z")
    first = report.first_def_times(repo)
    assert first[(TEST_FILE, "test_x")] < first[(TEST_FILE, "test_later")]
    assert first[(TEST_FILE, "test_later")] == int(common.epoch("2026-12-01T00:00:00Z"))
    assert git(repo, "rev-parse", "HEAD") == later
    (repo / CODE_FILE).write_text("X = 3\n")
    commit(repo, "touch code", date=common.iso(time.time() - 86400))
    index = report.churn_index(repo, days=6000)
    assert len(index[CODE_FILE]) == 2 and len(index[TEST_FILE]) == 2
    assert len(report.churn_index(repo, days=30)[CODE_FILE]) == 1  # the 2020 commit is out


# -- squawk flake labels (DD8) ---------------------------------------------------------------

FLAKY = """# Squawk 0123: `test_x` flakes under load

**Status**: completed
**Reported**: 2026-10-27

## Report
`tests/browser/test_a.py::test_x[webkit]` failed once; the bare name test_y also flaked here.
It also mentions test_nowhere, which is not a browser test, and test_helper_unit.

## Evidence
test_z is only named in the evidence, which is not read.
"""
QUIET = """# Squawk 0124: a CVE bump

**Reported**: 2026-10-28

## Report
`test_x` is mentioned, but nothing is wrong with it.
"""


def test_import_squawks_labels_named_tests_and_is_idempotent(scratch):
    repo, d = scratch
    (repo / "squawks").mkdir()
    (repo / "squawks" / "0123-flaky.md").write_text(FLAKY)
    (repo / "squawks" / "0124-quiet.md").write_text(QUIET)
    assert squawks.import_squawks(repo, d) == (1, 2, 0)
    fails = [r for r in store.read_all(d) if r["kind"] == "failure"]
    assert sorted(f["node"] for f in fails) == [f"{TEST_FILE}::test_x", f"{TEST_FILE}::test_y"]
    assert {f["origin"] for f in fails} == {"squawk"} and fails[0]["ts"] == "2026-10-27T00:00:00Z"
    resolutions = [r for r in store.read_all(d) if r["kind"] == "resolution"]
    assert {r["class"] for r in resolutions} == {"flake"}
    assert {r["failure"] for r in resolutions} == {f["id"] for f in fails}
    assert squawks.import_squawks(repo, d) == (1, 0, 2)  # keyed by squawk id: nothing added
    assert len(store.read_all(d)) == 4
    data = build(repo, d, [f"{TEST_FILE}::test_x[chromium]", f"{TEST_FILE}::test_y"])
    assert row(data, f"{TEST_FILE}::test_x")["flakes"] == 1


def test_a_node_id_in_a_squawk_picks_its_file_when_the_name_is_ambiguous(scratch):
    repo, d = scratch
    (repo / "tests" / "browser" / "test_b.py").write_text("def test_x():\n    pass\n")
    (repo / "squawks").mkdir()
    (repo / "squawks" / "0125-flaky.md").write_text(
        "# Squawk 0125: flaky\n\n## Report\n`tests/browser/test_b.py::test_x` flakes.\n"
    )
    squawks.import_squawks(repo, d)
    (fail_rec,) = [r for r in store.read_all(d) if r["kind"] == "failure"]
    assert fail_rec["node"] == "tests/browser/test_b.py::test_x"
