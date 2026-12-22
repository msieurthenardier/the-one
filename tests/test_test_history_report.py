"""The reduced report: run totals and each test's failures (scores retired, sortie 32)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scripts.test_history import catalog, episodes, reflog, report, store
from tests._history_fixtures import CODE_FILE, commit, git, make_repo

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
    return report.build(repo, d, universe=universe, **kw)


def row(data: dict, test: str) -> dict:
    (found,) = [r for r in [*data["tests"], *data["retired"]] if r["test"] == test]
    return found


# -- failures, open, last --------------------------------------------------------------------


def test_a_row_counts_its_episodes_open_ones_and_the_last_failure(scratch):
    repo, d = scratch
    write(
        d,
        fail("a1", A, "2026-12-01T00:00:00Z"),
        res("a1", A, "unknown", "2026-12-01T01:00:00Z"),
        fail("a2", A, "2026-12-02T00:00:00Z"),
        res("a2", A, "authoring", "2026-12-02T01:00:00Z"),
        fail("a3", A, "2026-12-03T00:00:00Z"),  # open
        fail("b1", B, "2026-12-01T00:00:00Z"),
        res("b1", B, "unknown", "2026-12-01T01:00:00Z"),
        fail("d1", D, "2026-12-02T00:00:00Z"),  # open
    )
    data = build(repo, d, [A + "[chromium]", B, C, D])
    a, b, c, dd = (row(data, t) for t in (A, B, C, D))
    assert (a["failures"], a["open"]) == (3, 1)
    assert (b["failures"], b["open"]) == (1, 0)
    assert (c["failures"], c["open"]) == (0, 0) and c["last_failure"] is None
    assert (dd["failures"], dd["open"]) == (1, 1)
    assert a["last_failure"] == {
        "ts": "2026-12-03T00:00:00Z",
        "commit": "c1" * 20,
        "fixing_commit": None,  # open: nothing fixed it yet
    }
    # by failures, then open first, then test id
    assert [r["test"] for r in data["tests"]] == [A, D, B, C]
    assert set(data["tests"][0]) == {"test", "open", "failures", "last_failure"}


def test_old_records_with_the_retired_classes_still_read(scratch):
    repo, d = scratch
    for i, cls in enumerate(("catch", "flake", "test-fix", "change", "infra")):
        write(
            d,
            fail(f"x{i}", A, f"2026-12-0{i + 1}T00:00:00Z"),
            res(f"x{i}", A, cls, f"2026-12-0{i + 1}T01:00:00Z"),
        )
    a = row(build(repo, d, [A]), A)
    assert (a["failures"], a["open"]) == (5, 0)


def test_a_recorded_pass_that_closes_two_failures_is_one_episode(scratch):
    repo, d = scratch
    write(
        d,
        fail("p1", A, "2026-12-01T00:00:00Z"),
        fail("p2", A, "2026-12-02T00:00:00Z"),
        res("p1", A, "unknown", "2026-12-03T00:00:00Z"),
        res("p2", A, "unknown", "2026-12-03T00:00:00Z"),
    )
    assert row(build(repo, d, [A]), A)["failures"] == 1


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
        res("o1", A, "unknown", "2020-01-01T01:00:00Z"),
    )
    assert row(build(repo, d, [A]), A)["failures"] == 1
    assert row(build(repo, d, [A], since_days=30), A)["failures"] == 0


def test_unit_tier_failures_are_not_in_the_browser_report(scratch):
    repo, d = scratch
    write(
        d,
        fail("u1", UNIT, "2026-12-01T00:00:00Z"),
        res("u1", UNIT, "unknown", "2026-12-01T01:00:00Z"),
    )
    data = build(repo, d, [A])
    assert [r["test"] for r in data["tests"]] == [A] and not data["retired"]


# -- totals, retired, the universe -----------------------------------------------------------


def run_rec(rid: str, started: str, mode: str) -> dict:
    return {
        "kind": "run",
        "id": rid,
        "started": started,
        "ts": started,
        "mode": mode,
        "origin": "gate",
        "worktree": W,
        "engines": ["chromium"],
        "lanes": {"chats": {"rc": 0, "status": "ok"}},
        "skipped_nodes": [],
    }


def test_the_totals_are_the_tests_the_runs_and_the_full_runs_only(scratch):
    repo, d = scratch
    write(
        d,
        run_rec("r1", "2026-12-05T00:00:00Z", "full"),
        run_rec("r2", "2026-12-05T01:00:00Z", "capped"),
        run_rec("r3", "2026-12-05T02:00:00Z", "lane"),
    )
    data = build(repo, d, [A, C])
    assert data["totals"] == {"tests": 2, "retired_with_history": 0, "runs": 3, "full_runs": 1}
    text = report.render(data)
    assert "tests: 2; recorded runs: 3 (1 full)" in text
    for gone in ("score", "catch", "flake", "churn", "fullruns", "deletion"):
        assert gone not in text, gone


def test_retired_tests_with_history_are_listed_apart(scratch):
    repo, d = scratch
    old = "tests/browser/test_gone.py::test_old"
    write(
        d,
        fail("g1", old, "2026-12-01T00:00:00Z"),
        res("g1", old, "unknown", "2026-12-01T01:00:00Z"),
    )
    data = build(repo, d, [A])
    assert [r["test"] for r in data["tests"]] == [A]
    assert [r["test"] for r in data["retired"]] == [old]
    assert "retired tests with history (1)" in report.render(data)


def test_no_universe_lists_the_tests_with_history_and_warns(scratch):
    repo, d = scratch
    write(d, fail("a1", A, "2026-12-01T00:00:00Z"), res("a1", A, "unknown", "2026-12-01T01:00:00Z"))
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
    data = json.loads(report.run_report(repo, d, since_days=None, as_json=True))
    assert data["universe_note"] == "collect-only broke"
    assert "totals" in data and "deletion_candidates" not in data


def test_render_shows_the_columns_and_the_last_failure(scratch):
    repo, d = scratch
    write(
        d,
        fail("a1", A, "2026-12-01T00:00:00Z"),
        res("a1", A, "unknown", "2026-12-01T01:00:00Z"),
        fail("a2", A, "2026-12-02T00:00:00Z"),
    )
    text = report.render(build(repo, d, [A, C]))
    assert "open failures  test  [last failure]" in text
    assert "   1        2  tests/browser/test_a.py::test_a  [2026-12-02 c1c1c1c1c->-]" in text
    assert "test_c  [-]" in text


def test_the_report_drops_the_git_history_passes():
    for name in ("first_def_times", "churn_index", "_full_runs", "scores", "CHURN_DAYS"):
        assert not hasattr(report, name), name


def test_a_dirty_pass_reads_its_fixing_commit_from_the_reflog_in_the_report(scratch):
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
            "unknown",
            "2025-01-02T00:00:00Z",
            dirty=True,
            fixing_commit=start,
            worktree=str(repo),
        ),
    )
    data = build(repo, d, [A])
    assert row(data, A)["last_failure"]["fixing_commit"] == later
    reflog.clear_cache()
