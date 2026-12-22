"""Recording a run (M40 F1 L2, DD2, DD3, DD5, DD7), on synthetic junit and a scratch repo."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.test_history import classify, record, reflog, store
from tests._history_fixtures import (
    CODE_FILE,
    NODE,
    TEST_FILE,
    commit,
    fingerprint,
    git,
    junit,
    make_repo,
)
from tests._history_fixtures import run as do_run

T1, T2, T3, T4 = (f"2026-12-09T10:00:0{i}Z" for i in (1, 2, 3, 4))
FAIL = [(TEST_FILE, "test_x[chromium]", "failed")]
PASS = [(TEST_FILE, "test_x[chromium]", "passed")]


@pytest.fixture
def env(tmp_path: Path):
    repo = make_repo(tmp_path)
    store_dir = tmp_path / "store"
    return repo, tmp_path, store_dir


def records(store_dir: Path, kind: str) -> list[dict]:
    return [r for r in store.read_all(store_dir) if r["kind"] == kind]


# -- the fingerprint -------------------------------------------------------------------------


def test_fingerprint_hashes_each_test_file_with_the_harness(env):
    repo, tmp, _ = env
    first = record.take_fingerprint(repo)["test_fp"][TEST_FILE]
    (repo / "tests" / "browser" / "_nav.py").write_text("# harness\n")
    second = record.take_fingerprint(repo)["test_fp"][TEST_FILE]
    assert first != second  # a harness change counts as a test change
    (repo / TEST_FILE).write_text("def test_x():\n    assert True\n")
    third = record.take_fingerprint(repo)["test_fp"][TEST_FILE]
    assert third != second
    (repo / "tests" / "conftest.py").write_text("# changed\n")
    assert record.take_fingerprint(repo)["test_fp"][TEST_FILE] != third


def test_fingerprint_holds_the_change_map_and_marks_a_dirty_tree(env):
    repo, tmp, _ = env
    clean = record.take_fingerprint(repo)
    assert clean["dirty"] is False and clean["changed"] == {}
    assert clean["commit"] == git(repo, "rev-parse", "HEAD") and clean["branch"] == "main"
    (repo / CODE_FILE).write_text("X = 2\n")
    (repo / "tests" / "new.py").write_text("# untracked\n")
    dirty = record.take_fingerprint(repo)
    assert dirty["dirty"] is True
    assert set(dirty["changed"]) == {CODE_FILE, "tests/new.py"}
    assert all(dirty["changed"].values())


def test_fingerprint_writes_run_json_for_a_parallel_run(env):
    repo, tmp, _ = env
    record.fingerprint(
        repo,
        tmp / "fingerprint.json",
        run_out=tmp / "run.json",
        mode="select",
        engines=["chromium"],
        lanes=["chats", "layout"],
    )
    run_json = json.loads((tmp / "run.json").read_text())
    assert run_json["mode"] == "select" and run_json["lanes"] == ["chats", "layout"]
    assert run_json["engines"] == ["chromium"] and run_json["lane_rc"] == {}
    assert json.loads((tmp / "fingerprint.json").read_text())["started"] == run_json["started"]


# -- failures and the run line ---------------------------------------------------------------


def test_a_failed_item_appends_a_failure_and_a_run_line(env):
    repo, tmp, store_dir = env
    cases = [*FAIL, (TEST_FILE, "test_y[chromium]", "passed"), (TEST_FILE, "test_z", "skipped")]
    do_run(repo, tmp, store_dir, T1, cases, rc=1, lane="chats")
    (fail,) = records(store_dir, "failure")
    assert fail["node"] == NODE and fail["outcome"] == "failed" and fail["origin"] == "lane"
    assert fail["engine"] == "chromium" and fail["lane"] == "chats" and fail["mode"] == "lane"
    assert fail["started"] == T1 and fail["worktree"] == str(repo) and fail["branch"] == "main"
    assert fail["changed"] == {} and fail["test_fp"]
    (run,) = records(store_dir, "run")
    assert (run["collected"], run["passed"], run["failed"], run["errors"]) == (3, 1, 1, 0)
    assert run["skipped_nodes"] == [f"{TEST_FILE}::test_z"]
    assert run["lanes"] == {"chats": {"rc": 1, "status": "failed"}}
    assert run["engines"] == ["chromium"] and run["started"] == T1 and run["origin"] == "lane"


def test_an_errored_item_is_a_failure_with_the_error_outcome(env):
    repo, tmp, store_dir = env
    do_run(
        repo,
        tmp,
        store_dir,
        T1,
        [(TEST_FILE, "test_x[chromium]", "error"), (TEST_FILE, "test_y", "passed")],
        rc=1,
    )
    (fail,) = records(store_dir, "failure")
    assert fail["outcome"] == "error"
    assert not records(store_dir, "resolution")  # one item of two errored: not infra


def test_the_engine_comes_from_the_id_or_the_single_run_engine(env):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, [(TEST_FILE, "test_y", "failed")], rc=1)
    (fail,) = records(store_dir, "failure")
    assert fail["engine"] == "chromium"  # no suffix: the run's only engine


@pytest.mark.parametrize(
    ("rc", "xml", "status"),
    [
        (0, "ok", "ok"),
        (1, "ok", "failed"),
        (137, "ok", "killed"),
        (143, "ok", "killed"),
        (None, "ok", "unknown"),  # an unparsable rc is never "ok"
        (0, "missing", "no-junit"),  # rc 0 with no junit: the status is derived from the xml
        (0, "empty", "no-junit"),
        (1, "garbage", "no-junit"),
    ],
)
def test_lane_status_is_derived_from_the_raw_rc_and_the_xml(env, rc, xml, status):
    repo, tmp, store_dir = env
    path = tmp / "lane.xml"
    if xml == "ok":
        junit(path, PASS)
    elif xml == "empty":
        path.write_text("")
    elif xml == "garbage":
        path.write_text("<testsuites><unclosed")
    fp = fingerprint(repo, tmp / "fp.json", T1)
    record.record(
        repo,
        fingerprint_path=fp,
        lanes=[("chats", path, rc)],
        mode="lane",
        engines=["chromium"],
        directory=store_dir,
    )
    (run,) = records(store_dir, "run")
    assert run["lanes"]["chats"] == {"rc": rc, "status": status}


def test_a_lane_with_no_junit_is_infra_and_records_no_failures(env):
    repo, tmp, store_dir = env
    fp = fingerprint(repo, tmp / "fp.json", T1)
    summary = record.record(
        repo,
        fingerprint_path=fp,
        lanes=[("chats", None, 1)],
        mode="full",
        engines=["chromium"],
        directory=store_dir,
    )
    assert summary["failures"] == 0
    assert classify.infra_lane(items=0, errored=0, has_junit=False)
    (run,) = records(store_dir, "run")
    assert run["lanes"]["chats"]["status"] == "no-junit" and run["origin"] == "gate"


def test_a_lane_where_every_item_errors_is_closed_as_infra(env):
    repo, tmp, store_dir = env
    cases = [(TEST_FILE, "test_x[chromium]", "error"), (TEST_FILE, "test_y[chromium]", "error")]
    do_run(repo, tmp, store_dir, T1, cases, rc=1)
    fails, res = records(store_dir, "failure"), records(store_dir, "resolution")
    assert len(fails) == 2 and {r["class"] for r in res} == {"infra"}
    assert {r["failure"] for r in res} == {f["id"] for f in fails}
    # An infra failure is closed already: a later pass resolves nothing more.
    do_run(repo, tmp, store_dir, T2, PASS, tag="r2")
    assert len(records(store_dir, "resolution")) == 2


# -- resolving episodes (DD3) ----------------------------------------------------------------


def test_a_code_change_between_a_failure_and_a_pass_resolves_as_unknown(env):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    (repo / CODE_FILE).write_text("X = 2\n")  # the fix, still uncommitted
    do_run(repo, tmp, store_dir, T2, PASS, tag="r2")
    (res,) = records(store_dir, "resolution")
    fail = records(store_dir, "failure")[0]
    assert res["failure"] == fail["id"] and res["class"] == "unknown"
    assert res["fix_paths"] == [CODE_FILE] and res["exercised_changed"] == []
    assert res["dirty"] is True and res["origin"] == "lane" and res["tests_changed"] is False
    assert res["fixing_commit"] == git(repo, "rev-parse", "HEAD")  # HEAD at the pass


def test_a_committed_fix_resolves_as_unknown_with_its_commit(env):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    (repo / CODE_FILE).write_text("X = 2\n")
    fix = commit(repo, "fix")
    do_run(repo, tmp, store_dir, T2, PASS, tag="r2")
    (res,) = records(store_dir, "resolution")
    assert res["class"] == "unknown" and res["fixing_commit"] == fix and res["dirty"] is False


def test_nothing_changed_resolves_as_unknown_with_no_fix_paths(env):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    do_run(repo, tmp, store_dir, T2, PASS, tag="r2")
    (res,) = records(store_dir, "resolution")
    assert res["class"] == "unknown" and res["fix_paths"] == []
    assert res["exercised_changed"] == [] and res["tests_changed"] is False


def test_a_changed_test_file_is_recorded_as_tests_changed(env):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    (repo / TEST_FILE).write_text("def test_x():\n    assert True\n\n\ndef test_y():\n    pass\n")
    do_run(repo, tmp, store_dir, T2, PASS, tag="r2")
    res = records(store_dir, "resolution")[0]
    assert res["class"] == "unknown" and res["tests_changed"] is True


def test_a_failure_before_the_function_was_committed_is_authoring(env):
    repo, tmp, store_dir = env
    (repo / TEST_FILE).write_text(
        (repo / TEST_FILE).read_text() + "\n\ndef test_new():\n    pass\n"
    )  # never committed
    new = [(TEST_FILE, "test_new", "failed")]
    do_run(repo, tmp, store_dir, T1, new, rc=1)
    do_run(repo, tmp, store_dir, T2, [(TEST_FILE, "test_new", "passed")], tag="r2")
    assert records(store_dir, "resolution")[0]["class"] == "authoring"


def test_one_pass_closes_every_earlier_failure_with_the_earliest_failures_delta(env):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    (repo / CODE_FILE).write_text("X = 2\n")  # changes after the first failure
    do_run(repo, tmp, store_dir, T2, FAIL, rc=1, tag="r2")  # the second failure: no delta
    do_run(repo, tmp, store_dir, T3, PASS, tag="r3")
    fails = records(store_dir, "failure")
    res = records(store_dir, "resolution")
    assert {r["failure"] for r in res} == {f["id"] for f in fails} and len(res) == 2
    assert {r["class"] for r in res} == {"unknown"}
    assert {tuple(r["fix_paths"]) for r in res} == {(CODE_FILE,)}  # the earliest delta decides


def test_a_pass_resolves_only_failures_from_runs_that_started_earlier(env):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T3, FAIL, rc=1)  # a failing run that started at T3
    do_run(repo, tmp, store_dir, T1, PASS, tag="r2")  # a pass appended later, started at T1
    assert not records(store_dir, "resolution")
    do_run(repo, tmp, store_dir, T4, PASS, tag="r3")
    assert len(records(store_dir, "resolution")) == 1


def test_only_tests_that_passed_in_this_run_are_resolved(env):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    do_run(repo, tmp, store_dir, T2, [(TEST_FILE, "test_y[chromium]", "passed")], tag="r2")
    assert not records(store_dir, "resolution")  # test_x did not run in the second run
    do_run(repo, tmp, store_dir, T3, [(TEST_FILE, "test_x[chromium]", "skipped")], tag="r3")
    assert not records(store_dir, "resolution")  # a skip is not a pass
    do_run(repo, tmp, store_dir, T4, PASS, tag="r4")
    assert len(records(store_dir, "resolution")) == 1


def test_engines_resolve_separately(env):
    repo, tmp, store_dir = env
    both = [(TEST_FILE, "test_x[chromium]", "failed"), (TEST_FILE, "test_x[webkit]", "failed")]
    do_run(repo, tmp, store_dir, T1, both, rc=1)
    do_run(repo, tmp, store_dir, T2, PASS, tag="r2")
    (res,) = records(store_dir, "resolution")
    assert res["node"].endswith("[chromium]")


def test_backfill_failures_are_never_resolved(env):
    repo, tmp, store_dir = env
    store.append(
        {
            "kind": "failure",
            "id": "bf1",
            "node": NODE,
            "outcome": "failed",
            "ts": "2026-11-20T00:00:00Z",
            "started": "2026-11-20T00:00:00Z",
            "origin": "backfill",
            "worktree": str(repo),
            "commit": git(repo, "rev-parse", "HEAD"),
            "changed": {},
        },
        directory=store_dir,
    )
    do_run(repo, tmp, store_dir, T1, PASS)
    assert not records(store_dir, "resolution")


def test_a_failure_from_another_worktree_is_not_resolved(env):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    other = tmp / "repo-2"
    git(repo, "worktree", "add", "-q", "-b", "side", str(other))
    do_run(other, tmp, store_dir, T2, PASS, tag="r2")
    assert not records(store_dir, "resolution")
    assert records(store_dir, "run")[-1]["worktree"] == str(other)


def test_a_failure_with_an_unreachable_commit_resolves_as_unknown(env):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    lines = (store_dir / store.FAILURES_NAME).read_text().splitlines()
    rewritten = []
    for line in lines:
        rec = json.loads(line)
        if rec["kind"] == "failure":
            rec["commit"] = "0" * 40
        rewritten.append(json.dumps(rec))
    (store_dir / store.FAILURES_NAME).write_text("\n".join(rewritten) + "\n")
    do_run(repo, tmp, store_dir, T2, PASS, tag="r2")
    assert records(store_dir, "resolution")[0]["class"] == "unknown"


def test_the_first_resolution_wins_and_a_second_pass_adds_none(env):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    do_run(repo, tmp, store_dir, T2, PASS, tag="r2")
    do_run(repo, tmp, store_dir, T3, PASS, tag="r3")
    assert len(records(store_dir, "resolution")) == 1


# -- durations (DD7) -------------------------------------------------------------------------


def test_durations_are_replaced_whole_after_the_junit_parses(env):
    repo, tmp, store_dir = env
    store_dir.mkdir()
    (store_dir / record.DURATIONS_NAME).write_text(json.dumps({"old::id": 9.0, NODE: 99.0}))
    do_run(repo, tmp, store_dir, T1, [*PASS, (TEST_FILE, "test_z", "skipped")])
    durations = json.loads((store_dir / record.DURATIONS_NAME).read_text())
    assert durations[NODE] == 1.5 and durations["old::id"] == 9.0
    assert f"{TEST_FILE}::test_z" not in durations  # a skip has no seconds
    assert not list(store_dir.glob(".*tmp"))  # temp file renamed away


def test_an_unparsable_junit_leaves_the_old_durations(env):
    repo, tmp, store_dir = env
    store_dir.mkdir()
    old = json.dumps({NODE: 99.0})
    (store_dir / record.DURATIONS_NAME).write_text(old)
    fp = fingerprint(repo, tmp / "fp.json", T1)
    bad = junit(tmp / "bad.xml", [], raw="<testsuites><testcase")
    record.record(
        repo,
        fingerprint_path=fp,
        lanes=[("chats", bad, 1)],
        mode="lane",
        engines=["chromium"],
        directory=store_dir,
    )
    assert (store_dir / record.DURATIONS_NAME).read_text() == old


def test_the_recorder_holds_its_own_node_id_helpers_and_no_usage_or_seed(tmp_path):
    assert record.classname_parts("tests.browser.test_a.TestK", Path("/nowhere")) is None
    repo = make_repo(tmp_path)
    assert record.classname_parts("tests.browser.test_a.TestK", repo) == (TEST_FILE, ["TestK"])
    assert record.node_id("tests.browser.test_a.TestK", "test_x[chromium]", repo) == (
        f"{TEST_FILE}::TestK::test_x[chromium]",
        TEST_FILE,
    )
    assert record.node_id("tests.browser.test_gone", "test_x", repo) is None
    assert not hasattr(record, "seed_durations")


# -- a --parallel lane dir -------------------------------------------------------------------


def test_record_parallel_reads_only_the_lanes_in_run_json_and_writes_the_raw_rcs(env):
    repo, tmp, store_dir = env
    lane_dir = tmp / "lanes"
    lane_dir.mkdir()
    record.fingerprint(
        repo,
        lane_dir / "fingerprint.json",
        run_out=lane_dir / "run.json",
        mode="full",
        engines=["chromium"],
        lanes=["chats", "layout", "selected-smoke"],
    )
    junit(lane_dir / "chats.xml", FAIL)
    junit(lane_dir / "selected-smoke.xml", PASS)
    junit(lane_dir / "library.xml", [(TEST_FILE, "test_y", "failed")])  # a stale, unscheduled lane
    record.record_parallel(
        repo,
        lane_dir,
        {"chats": 1, "layout": 0, "selected-smoke": 0},
        store_directory=store_dir,
    )
    run_json = json.loads((lane_dir / "run.json").read_text())
    assert run_json["lane_rc"] == {"chats": 1, "layout": 0, "selected-smoke": 0}
    (run,) = records(store_dir, "run")
    assert run["mode"] == "full" and run["origin"] == "gate"
    assert set(run["lanes"]) == {"chats", "layout", "selected-smoke"}
    assert run["lanes"]["layout"] == {"rc": 0, "status": "no-junit"}  # rc 0, no xml: derived
    assert run["lanes"]["chats"]["status"] == "failed"
    assert [f["node"] for f in records(store_dir, "failure")] == [NODE]  # not library.xml's


# -- a dirty pass's fixing commit is read from the reflog (DD1) ------------------------------


def test_a_dirty_resolutions_fixing_commit_is_the_next_commit_on_its_branch(env):
    repo, tmp, store_dir = env
    reflog.clear_cache()
    (repo / CODE_FILE).write_text("X = 5\n")
    later = commit(repo, "the fix", date="2030-01-01T00:00:00Z")
    res = {"dirty": True, "branch": "main", "ts": "2025-01-01T00:00:00Z", "fixing_commit": "abc"}
    assert record.fixing_commit({**res, "worktree": str(repo)}, repo) == later
    assert record.fixing_commit({**res, "dirty": False}, repo) == "abc"
    assert (
        record.fixing_commit({**res, "ts": "2999-01-01T00:00:00Z", "worktree": str(repo)}, repo)
        is None
    )
    reflog.clear_cache()


# -- the gate's candidates line (sortie 32): floor, edited, ranked ----------------------------


def test_the_gate_candidates_line_parses_into_floor_edited_ranked(tmp_path):
    f = tmp_path / "sel.txt"
    f.write_text(
        "# capped\n# query: q\n# candidates: floor=27 edited=3 ranked=4145\n# child 1\nt::a\n",
        encoding="utf-8",
    )
    got = record.read_capped(f)
    assert got["candidates"] == {"floor": 27, "edited": 3, "ranked": 4145}
    assert got["items"] == ["t::a"]


def test_an_old_candidates_line_keeps_only_the_tokens_still_known(tmp_path):
    f = tmp_path / "sel.txt"
    f.write_text(
        "# capped\n# candidates: change=5 in-file=2 edited=9 area=7/13\n# child 1\n",
        encoding="utf-8",
    )
    # the old keys are unknown tokens now and are skipped (old stored records are not rewritten)
    assert record.read_capped(f)["candidates"] == {"edited": 9, "area": 7, "area_total": 13}
