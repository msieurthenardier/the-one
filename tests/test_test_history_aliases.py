"""History follows a test through its aliases (M40 F2 Leg 3, DD5), on synthetic data and scratch
repos: the pure alias functions, ``classify`` with earlier names, ``record.resolve_passes`` and the
recorder's catalog sync, ``report.build``, ``cases.build`` and the durations fallback."""

from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import pytest

from scripts.test_history import (
    aliases,
    bodies,
    cases,
    catalog,
    classify,
    common,
    record,
    report,
    store,
)
from tests._history_fixtures import (
    BASE,
    CODE_FILE,
    NODE,
    TEST_FILE,
    commit,
    fingerprint,
    git,
    junit,
    make_repo,
    usage,
)
from tests._history_fixtures import run as do_run

W = "/work/tree"
T1, T2, T3 = (f"2026-12-09T10:00:0{i}Z" for i in (1, 2, 3))
FAIL = [(TEST_FILE, "test_x[chromium]", "failed")]
NEW = f"{TEST_FILE}::test_x2"
NEW_NODE = f"{NEW}[chromium]"
_ids = iter(range(10_000))


def al(old: str, new: str, ts: str = "2026-12-01T00:00:00Z", ident: str | None = None) -> dict:
    return {
        "kind": "alias",
        "id": ident or f"al{next(_ids)}",
        "ts": ts,
        "old": old,
        "new": new,
        "how": "same-body",
    }


def idx(*found: dict) -> aliases.Index:
    return aliases.build_index(found)


# -- canonical -------------------------------------------------------------------------------


def test_identity_wins_for_a_live_function_whatever_aliases_exist():
    index = idx(al("X", "Y"), al("Y", "X"))
    assert aliases.canonical("X", {"X"}, index) == "X"
    assert aliases.canonical("X", {"X", "Y"}, index) == "X"  # a copy: both stay themselves
    assert aliases.canonical("Y", {"X", "Y"}, index) == "Y"


def test_a_chain_maps_to_the_live_end():
    index = idx(al("X", "Y", "2026-12-01T00:00:00Z"), al("Y", "Z", "2026-12-02T00:00:00Z"))
    assert aliases.canonical("X", {"Z"}, index) == "Z"
    assert aliases.canonical("Y", {"Z"}, index) == "Z"


def test_ts_orders_the_choice_but_does_not_constrain_hops():
    # Worktree B minted X->Y at t5, after worktree A minted Y->Z at t3: X still reaches Z.
    index = idx(al("Y", "Z", "2026-12-03T00:00:00Z"), al("X", "Y", "2026-12-05T00:00:00Z"))
    assert aliases.canonical("X", {"Z"}, index) == "Z"


def test_an_alias_into_a_function_that_is_not_live_is_ignored():
    index = idx(al("X", "Q"))
    assert aliases.canonical("X", {"Z"}, index) == "X"  # an abandoned branch leads nowhere


def test_two_aliases_from_one_old_prefer_the_live_target_then_the_latest():
    live_older = idx(al("X", "Z", "2026-12-01T00:00:00Z"), al("X", "Q", "2026-12-09T00:00:00Z"))
    assert aliases.canonical("X", {"Z"}, live_older) == "Z"  # the dead, later one is skipped
    both = idx(al("X", "Y", "2026-12-01T00:00:00Z"), al("X", "Z", "2026-12-02T00:00:00Z"))
    assert aliases.canonical("X", {"Y", "Z"}, both) == "Z"  # two live: the latest (stated limit)


def test_an_undo_and_a_redo_settle_on_the_current_id():
    index = idx(
        al("X", "Y", "2026-12-01T00:00:00Z"),
        al("Y", "X", "2026-12-02T00:00:00Z"),
        al("X", "Y", "2026-12-03T00:00:00Z"),
    )
    assert aliases.canonical("X", {"Y"}, index) == "Y"
    assert aliases.canonical("Y", {"X"}, index) == "X"
    assert aliases.canonical("X", {"X"}, index) == "X"
    assert aliases.canonical("X", {"Q"}, index) == "X"  # both ids absent: unchanged
    assert aliases.canonical("Y", {"Q"}, index) == "Y"


def test_equal_ts_falls_back_to_file_order_later_first():
    index = idx(al("X", "Y", "2026-12-01T00:00:00Z"), al("X", "Z", "2026-12-01T00:00:00Z"))
    assert aliases.canonical("X", {"Y", "Z"}, index) == "Z"


def test_a_cycle_ends_that_path_only():
    index = idx(
        al("A", "B", "2026-12-01T00:00:00Z"),
        al("B", "A", "2026-12-02T00:00:00Z"),
        al("B", "L", "2026-12-01T00:00:00Z"),
    )
    assert aliases.canonical("A", {"L"}, index) == "L"
    assert aliases.canonical("B", {"L"}, index) == "L"


def test_no_universe_is_the_identity():
    index = idx(al("X", "Y"))
    assert aliases.canonical("X", None, index) == "X"
    assert aliases.canonical("X", set(), index) == "X"
    assert aliases.canonical_node("X[c]", None, index) == "X[c]"


def test_duplicate_aliases_of_one_id_count_once():
    one = al("X", "Y", ident="same")
    index = idx(one, dict(one), al("W", "Y", ident="other"))
    assert len(index.forward["X"]) == 1 and len(index.reverse["Y"]) == 2
    assert aliases.predecessors("Y", {"Y"}, index) == ["W", "X"]  # equal ts: later in file first


def test_a_dense_alias_graph_with_no_live_node_is_cheap():
    names = [f"N{i}" for i in range(12)]
    found = [
        al(a, b, f"2026-12-01T00:00:{(i + j) % 60:02d}Z")
        for i, a in enumerate(names)
        for j, b in enumerate(names)
        if a != b
    ]
    index = idx(*found)
    start = time.monotonic()
    for name in names:
        assert aliases.canonical(name, {"Z"}, index) == name
    assert time.monotonic() - start < 1.0
    # and with an exit from every node (tried last) the walk ends at once
    found += [al(n, "Z", "2020-01-01T00:00:00Z") for n in names]
    index = idx(*found)
    start = time.monotonic()
    assert all(aliases.canonical(n, {"Z"}, index) == "Z" for n in names)
    assert time.monotonic() - start < 1.0


def test_name_reuse_inherits_the_retired_names_history():
    # DD5's stated limit: identity wins, so a new unrelated test reusing X keeps X's history.
    index = idx(al("X", "Y"))
    assert aliases.canonical("X", {"X", "Y"}, index) == "X"


def test_canonical_node_keeps_the_parametrize_suffix():
    index = idx(al("f.py::old", "f.py::new"))
    assert (
        aliases.canonical_node("f.py::old[chromium]", {"f.py::new"}, index) == "f.py::new[chromium]"
    )
    assert aliases.canonical_node("f.py::new[x]", {"f.py::new"}, index) == "f.py::new[x]"
    assert aliases.canonical_node("f.py::old", {"f.py::new"}, index) == "f.py::new"


# -- predecessors ----------------------------------------------------------------------------


def test_predecessors_are_breadth_first_nearest_first_and_branching():
    index = idx(
        al("A", "B", "2026-12-01T00:00:00Z"),
        al("B", "Z", "2026-12-02T00:00:00Z"),
        al("C", "Z", "2026-12-03T00:00:00Z"),
        al("D", "C", "2026-12-04T00:00:00Z"),
    )
    assert aliases.predecessors("Z", {"Z"}, index) == ["C", "B", "D", "A"]
    assert aliases.predecessors("Q", {"Q"}, index) == []


def test_predecessors_exclude_the_input_and_every_live_id_and_survive_a_cycle():
    index = idx(al("X", "Y", "2026-12-01T00:00:00Z"), al("Y", "X", "2026-12-02T00:00:00Z"))
    assert aliases.predecessors("Y", {"Y"}, index) == ["X"]  # never Y itself
    assert aliases.predecessors("Y", {"X", "Y"}, index) == []  # a live copy lends nothing
    assert aliases.predecessors("Y", None, index) == ["X"]


# -- canonicalize ----------------------------------------------------------------------------


def _records() -> list[dict]:
    return [
        {"kind": "failure", "id": "f1", "node": "f.py::old[c]", "ts": "t"},
        {"kind": "failure", "id": "f2", "node": "f.py::kept[c]", "ts": "t"},
        {"kind": "resolution", "failure": "f1", "node": "f.py::old[c]", "class": "catch"},
        {
            "kind": "run",
            "id": "r",
            "skipped_nodes": ["f.py::old[c]", "f.py::kept[c]", "f.py::new[c]"],
        },
        {"kind": "alias", "id": "a", "old": "x", "new": "y"},
    ]


def test_canonicalize_copies_only_what_changes_and_never_mutates():
    recs = _records()
    snapshot = copy.deepcopy(recs)
    out = aliases.canonicalize(recs, {"f.py::new", "f.py::kept"}, idx(al("f.py::old", "f.py::new")))
    assert recs == snapshot and out is not recs
    assert out[0]["node"] == "f.py::new[c]" and out[0]["orig_node"] == "f.py::old[c]"
    assert out[1] is recs[1] and out[4] is recs[4]
    assert out[2]["node"] == "f.py::new[c]" and out[2]["orig_node"] == "f.py::old[c]"
    assert out[3]["skipped_nodes"] == ["f.py::new[c]", "f.py::kept[c]"]
    assert "orig_node" not in out[3]


def test_canonicalize_with_no_aliases_or_universe_returns_the_input_itself():
    recs = _records()
    assert aliases.canonicalize(recs, {"f.py::new"}, idx()) is recs
    assert aliases.canonicalize(recs, None, idx(al("a", "b"))) is recs


# -- classify with earlier names -------------------------------------------------------------


def test_exercised_prefers_own_then_predecessor_per_test_then_file_maps():
    use = classify.Usage(
        per_test={"a.py::old": frozenset({"p"}), "a.py::older": frozenset({"q"})},
        by_file={"a.py": frozenset({"fa"}), "b.py": frozenset({"fb"})},
    )
    assert use.exercised("a.py::new[c]") == {"fa"}  # today's behaviour, no earlier
    assert use.exercised("a.py::new[c]", ["a.py::old", "a.py::older"]) == {"p"}
    assert use.exercised("a.py::old[c]", ["a.py::older"]) == {"p"}  # own entry first
    assert use.exercised("c.py::new", ["a.py::older"]) == {"q"}
    assert use.exercised("c.py::new", ["b.py::gone"]) == {"fb"}  # a predecessor's file map
    assert use.exercised("c.py::new", ["d.py::gone"]) is None
    assert use.exercised("c.py::new") is None


def test_classify_changes_uses_earlier_names_but_the_nodes_own_test_file():
    use = classify.Usage(per_test={"a.py::old": frozenset({"the_one/m.py"})})
    changed = {"the_one/m.py", "tests/browser/b.py"}
    plain = classify.classify_changes(use, "tests/browser/b.py::new[c]", changed)
    assert plain.cls == "unknown"
    verdict = classify.classify_changes(use, "tests/browser/b.py::new[c]", changed, ["a.py::old"])
    assert verdict.exercised_changed == ("the_one/m.py",)
    assert verdict.tests_changed is True and verdict.cls == "change"  # a fix across a rename


def test_is_authoring_takes_the_earliest_first_commit_each_in_its_own_file(tmp_path):
    repo = make_repo(tmp_path)
    git(repo, "mv", TEST_FILE, "tests/browser/test_moved.py")
    commit(repo, "move")
    moved = "tests/browser/test_moved.py::test_x"
    classify._first_commit.clear()
    year = common.epoch("2022-01-01T00:00:00Z") or 0
    assert classify.is_authoring(repo, moved, year) is True  # first seen in the new file: today
    assert classify.is_authoring(repo, moved, year, [BASE]) is False  # born in test_a.py in 2020
    before = common.epoch("2019-01-01T00:00:00Z") or 0
    assert classify.is_authoring(repo, moved, before, [BASE]) is True
    assert classify.is_authoring(repo, "tests/browser/test_never.py::t", year, [BASE]) is False
    assert classify.is_authoring(repo, "tests/browser/test_never.py::t", year) is True


# -- resolve_passes --------------------------------------------------------------------------


@pytest.fixture
def env(tmp_path: Path):
    repo = make_repo(tmp_path)
    return repo, tmp_path, tmp_path / "store"


def _seed(env, cases_=FAIL):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, cases_, rc=1)
    (repo / CODE_FILE).write_text("X = 2\n")  # the fix, uncommitted
    return store.read_all(store_dir)


def _resolve(repo, recs, passed, universe=None, index=None, use=None):
    return record.resolve_passes(
        repo,
        records=recs,
        passed=set(passed),
        run={"started": T2},
        fp=record.take_fingerprint(repo),
        usage=use or usage(),
        origin="lane",
        ts=T3,
        universe=universe,
        index=index,
    )


def test_a_pass_under_the_new_id_closes_the_old_ids_failure_with_the_old_ids_class(env):
    repo = env[0]
    recs = _seed(env)
    out = _resolve(repo, recs, [NEW_NODE], {NEW}, idx(al(BASE, NEW)))
    (res,) = out
    assert res["node"] == NODE and res["passed_as"] == NEW_NODE
    assert res["class"] == "catch" and res["exercised_changed"] == [CODE_FILE]
    assert res["failure"] == recs[0]["id"]
    assert _resolve(repo, recs, [NEW_NODE]) == []  # no aliases: nothing closes (today)


def test_a_pass_under_the_old_id_still_closes_its_own_failure_without_passed_as(env):
    repo = env[0]
    recs = _seed(env)
    (res,) = _resolve(repo, recs, [NODE], {NEW}, idx(al(BASE, NEW)))
    assert res["node"] == NODE and "passed_as" not in res


def test_a_copy_does_not_close_the_other_ids_failure(env):
    repo = env[0]
    recs = _seed(env)
    assert _resolve(repo, recs, [NEW_NODE], {BASE, NEW}, idx(al(BASE, NEW))) == []


def test_a_run_passing_both_ids_resolves_each_failure_once(env):
    repo = env[0]
    recs = _seed(env)
    out = _resolve(repo, recs, [NODE, NEW_NODE], {NEW}, idx(al(BASE, NEW)))
    assert len(out) == 1 and out[0]["node"] == NODE and "passed_as" not in out[0]


def test_passed_as_is_the_sorted_first_passing_item_with_that_canonical_node(env):
    repo = env[0]
    recs = _seed(env)
    other = f"{TEST_FILE}::test_w"
    index = idx(al(BASE, NEW), al(other, NEW))
    out = _resolve(repo, recs, [NEW_NODE, f"{other}[chromium]"], {NEW}, index)
    assert [r["passed_as"] for r in out] == [f"{other}[chromium]"]  # test_w sorts before test_x2


def test_the_classification_uses_the_earlier_names_usage(env):
    repo, tmp, store_dir = env
    (repo / TEST_FILE).write_text("def test_x():\n    pass\n\n\ndef test_x2():\n    pass\n")
    commit(repo, "x2", date="2020-06-01T00:00:00Z")  # committed, so the failure is not authoring
    do_run(repo, tmp, store_dir, T1, [(TEST_FILE, "test_x2[chromium]", "failed")], rc=1)
    (repo / CODE_FILE).write_text("X = 2\n")
    recs = store.read_all(store_dir)
    only_old = classify.Usage(per_test={BASE: frozenset({CODE_FILE})})
    plain = _resolve(repo, recs, [NEW_NODE], {NEW}, idx(), only_old)
    followed = _resolve(repo, recs, [NEW_NODE], {NEW}, idx(al(BASE, NEW)), only_old)
    assert plain[0]["class"] == "unknown"
    assert followed[0]["class"] == "catch" and "passed_as" not in followed[0]


def test_a_written_passed_as_survives_a_later_alias(env):
    repo = env[0]
    recs = _seed(env)
    (res,) = _resolve(repo, recs, [NEW_NODE], {NEW}, idx(al(BASE, NEW)))
    stored = {**res}
    later = aliases.canonicalize([res], {"Z"}, idx(al(NEW, "Z"), al(BASE, NEW)))
    assert later[0]["passed_as"] == NEW_NODE and stored["passed_as"] == NEW_NODE
    assert "passed_as" in store.RESOLUTION_FIELDS


# -- the recorder's sync ---------------------------------------------------------------------


class Collect:
    def __init__(self, repo: Path) -> None:
        self.repo = repo

    def __call__(self, repo, timeout=300):
        ids: list[str] = []
        for path in sorted((self.repo / "tests" / "browser").glob("test_*.py")):
            rel = path.relative_to(self.repo).as_posix()
            ids += [f"{i}[chromium]" for i in bodies.functions(path.read_text(), rel)]
        return ids, set(), None


BODY = (
    "def test_x():\n    a = 1\n    b = a + 2\n    assert b == 3\n    assert [a, b] == [1, 3]\n"
    "    assert sorted([b, a]) == [1, 3]\n\n\ndef test_y():\n    pass\n"
)


def _with_catalog(env, monkeypatch):
    repo, tmp, store_dir = env
    monkeypatch.delenv("THE_ONE_TEST_HISTORY", raising=False)
    (repo / TEST_FILE).write_text(BODY)
    commit(repo, "bodies")
    monkeypatch.setattr(catalog, "COLLECT", Collect(repo))
    catalog.sync(repo, store_dir)
    return repo, tmp, store_dir


def test_a_rename_followed_by_a_lane_run_keeps_the_history(env, monkeypatch):
    repo, tmp, store_dir = _with_catalog(env, monkeypatch)
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    (repo / TEST_FILE).write_text(BODY.replace("def test_x()", "def test_x2()"))
    (repo / CODE_FILE).write_text("X = 2\n")
    do_run(repo, tmp, store_dir, T2, [(TEST_FILE, "test_x2[chromium]", "passed")], tag="r2")
    (alias,) = [r for r in store.read_all(store_dir) if r["kind"] == "alias"]
    assert (alias["old"], alias["new"]) == (BASE, NEW)
    (res,) = [r for r in store.read_all(store_dir) if r["kind"] == "resolution"]
    assert res["node"] == NODE and res["passed_as"] == NEW_NODE
    # a renamed test's file changed, so the class is `change` (DD5's stated limit)
    assert res["class"] == "change" and res["tests_changed"] is True
    assert res["exercised_changed"] == [CODE_FILE]
    data = report.build(repo, store_dir, universe=[NEW_NODE], usage=usage(), use_git_history=False)
    (row,) = [r for r in data["tests"] if r["test"] == NEW]
    assert row["changes"] == 1 and row["last_failure"]["node"] == NEW_NODE
    assert not data["retired"]


def test_failures_and_the_run_are_appended_before_the_sync_runs(env, monkeypatch):
    repo, tmp, store_dir = env
    fp = fingerprint(repo, tmp / "fp.json", T1)
    common.catalog_file(
        store_dir, str(common.git(repo, "rev-parse", "--show-toplevel"))
    ).parent.mkdir(parents=True)
    common.catalog_file(
        store_dir, str(common.git(repo, "rev-parse", "--show-toplevel"))
    ).write_bytes(b"x")
    seen: list[list[str]] = []

    def spy(repo_, directory, **kw):
        seen.append([r["kind"] for r in store.read_all(store_dir)])
        assert kw == {"collect": False, "budget": record.SYNC_BUDGET}
        raise RuntimeError("a slow sync the shell would kill")

    monkeypatch.setattr(catalog, "sync", spy)
    xml = junit(tmp / "r.xml", FAIL)
    summary = record.record(
        repo,
        fingerprint_path=fp,
        lanes=[("chats", xml, 1)],
        mode="lane",
        engines=["chromium"],
        directory=store_dir,
        usage=usage(),
    )
    assert seen == [["failure", "run"]]  # both were down before the sync was called
    assert summary["failures"] == 1
    assert sorted(r["kind"] for r in store.read_all(store_dir)) == ["failure", "run"]


def test_a_sync_that_raises_still_writes_failures_resolutions_and_the_run(env, monkeypatch, capsys):
    repo, tmp, store_dir = env
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    (repo / CODE_FILE).write_text("X = 2\n")
    where = str(common.git(repo, "rev-parse", "--show-toplevel"))
    path = common.catalog_file(store_dir, where)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"x")

    def boom(*a, **k):
        raise OSError("disk gone")

    monkeypatch.setattr(catalog, "sync", boom)
    do_run(
        repo,
        tmp,
        store_dir,
        T2,
        [(TEST_FILE, "test_x[chromium]", "passed"), (TEST_FILE, "test_y[chromium]", "failed")],
        rc=1,
        tag="r2",
    )
    kinds = [r["kind"] for r in store.read_all(store_dir)]
    assert kinds.count("failure") == 2 and kinds.count("run") == 2
    (res,) = [r for r in store.read_all(store_dir) if r["kind"] == "resolution"]
    assert res["node"] == NODE and res["class"] == "catch"  # identity: today's behaviour
    err = capsys.readouterr().err
    assert err.count("catalog sync skipped") == 1


def test_no_catalog_file_means_no_sync_and_no_import(env, monkeypatch):
    repo, tmp, store_dir = env

    def never(*a, **k):
        raise AssertionError("the recorder must not sync without a catalog")

    monkeypatch.setattr(catalog, "sync", never)
    do_run(repo, tmp, store_dir, T1, FAIL, rc=1)
    assert [r["kind"] for r in store.read_all(store_dir)] == ["failure", "run"]


# -- report.build ----------------------------------------------------------------------------


def fail(fid: str, node: str, ts: str, *, origin: str = "lane", worktree: str = W) -> dict:
    return {
        "kind": "failure",
        "id": fid,
        "node": node,
        "outcome": "failed",
        "commit": "c1" * 20,
        "ts": ts,
        "started": ts,
        "origin": origin,
        "worktree": worktree,
        "branch": "main",
    }


def res(fid: str, node: str, cls: str, ts: str) -> dict:
    return {
        "kind": "resolution",
        "failure": fid,
        "node": node,
        "fixing_commit": "f1" * 20,
        "dirty": False,
        "class": cls,
        "fix_paths": ["the_one/x.py"],
        "ts": ts,
        "origin": "lane",
        "worktree": W,
        "branch": "main",
    }


def build(repo, d, universe, **kw):
    kw.setdefault("use_git_history", False)
    return report.build(repo, d, universe=universe, usage=kw.pop("usage", classify.Usage()), **kw)


def write(d: Path, *recs: dict) -> None:
    for r in recs:
        store.append(r, directory=d)


OLD, CUR = "tests/browser/test_a.py::test_old", "tests/browser/test_a.py::test_cur"


def test_a_renamed_tests_history_lands_on_its_current_id_and_it_is_not_retired(env):
    repo, _, d = env
    write(
        d,
        fail("a1", OLD + "[chromium]", "2026-12-01T00:00:00Z"),
        res("a1", OLD + "[chromium]", "catch", "2026-12-01T01:00:00Z"),
        fail("a2", OLD + "[chromium]", "2026-12-02T00:00:00Z"),  # open
        al(OLD, CUR),
    )
    universe = [CUR + "[chromium]"]
    data = build(repo, d, universe)
    (row,) = data["tests"]
    assert row["test"] == CUR and (row["catches"], row["open"], row["score"]) == (1, 1, 1)
    assert row["last_failure"]["node"] == CUR + "[chromium]"
    assert data["retired"] == [] and data["totals"]["retired_with_history"] == 0
    plain = build(repo, d, universe, aliases=[])  # the same store, aliases from it: same result
    assert plain["tests"] == data["tests"]


def test_an_old_and_a_new_id_failure_of_one_worktree_merge_into_one_episode(env):
    repo, _, d = env
    write(
        d,
        fail("a1", OLD + "[chromium]", "2026-12-01T00:00:00Z"),
        fail("a2", CUR + "[chromium]", "2026-12-02T00:00:00Z"),
    )
    assert build(repo, d, [CUR + "[chromium]"])["tests"][0]["open"] == 1  # both open: no alias yet
    write(d, al(OLD, CUR))
    (row,) = build(repo, d, [CUR + "[chromium]"])["tests"]
    assert row["open"] == 1
    assert build(repo, d, [CUR + "[chromium]", OLD + "[chromium]"])["totals"]["tests"] == 2


def test_an_alias_whose_target_is_not_live_leaves_the_old_id_retired(env):
    repo, _, d = env
    write(d, fail("a1", OLD, "2026-12-01T00:00:00Z"), al(OLD, CUR))
    data = build(repo, d, ["tests/browser/test_a.py::test_other"])
    assert [r["test"] for r in data["retired"]] == [OLD]


def test_a_copy_keeps_both_histories_separate(env):
    repo, _, d = env
    write(
        d,
        fail("a1", OLD, "2026-12-01T00:00:00Z"),
        res("a1", OLD, "catch", "2026-12-01T01:00:00Z"),
        fail("b1", CUR, "2026-12-02T00:00:00Z"),
        res("b1", CUR, "flake", "2026-12-02T01:00:00Z"),
        al(OLD, CUR),
    )
    data = build(repo, d, [OLD, CUR])
    by = {r["test"]: r for r in data["tests"]}
    assert (by[OLD]["catches"], by[OLD]["flakes"]) == (1, 0)
    assert (by[CUR]["catches"], by[CUR]["flakes"]) == (0, 1)


def test_in_memory_aliases_are_deduplicated_against_the_stores(env):
    repo, _, d = env
    one = al(OLD, CUR, ident="mint1")
    write(d, fail("a1", OLD, "2026-12-01T00:00:00Z"), one)
    data = build(repo, d, [CUR], aliases=[dict(one)])
    assert data["tests"][0]["test"] == CUR and data["tests"][0]["open"] == 1
    in_memory_only = build(repo, d / "nowhere", [CUR], aliases=[one])
    assert in_memory_only["tests"][0]["open"] == 0


def test_full_runs_restart_at_a_rename_because_first_def_is_keyed_by_the_current_name():
    run = {
        "mode": "full",
        "engines": ["chromium"],
        "ts": "2026-12-01T00:00:00Z",
        "started": "s",
        "worktree": W,
        "lanes": {"chats": {"status": "ok"}},
    }
    born_later = {(classify.file_of(CUR), classify.function_name(CUR)): 2_000_000_000}
    counts = report._full_runs(
        [run], {}, {CUR: [CUR + "[chromium]"]}, {classify.file_of(CUR): "chats"}, born_later
    )
    assert counts == {CUR: 0}


def test_churn_falls_back_to_the_predecessors_usage(env):
    repo, _, d = env
    (repo / CODE_FILE).write_text("X = 3\n")
    commit(repo, "touch code")
    write(d, al(BASE, NEW))
    only_old = classify.Usage(per_test={BASE: frozenset({CODE_FILE})})
    with_alias = report.build(repo, d, universe=[NEW_NODE], usage=only_old)
    without = report.build(repo, d / "x", universe=[NEW_NODE], usage=only_old)
    assert with_alias["tests"][0]["churn"] >= 1 and without["tests"][0]["churn"] == 0


def test_no_aliases_leaves_the_report_unchanged(env):
    repo, _, d = env
    write(
        d,
        fail("a1", OLD, "2026-12-01T00:00:00Z"),
        res("a1", OLD, "catch", "2026-12-01T01:00:00Z"),
        fail("a2", CUR, "2026-12-02T00:00:00Z"),
    )
    a = build(repo, d, [OLD, CUR])
    b = build(repo, d, [OLD, CUR], aliases=())
    for data in (a, b):
        data.pop("generated")
    assert a == b


# -- run_report and cases --------------------------------------------------------------------


def test_run_report_takes_its_universe_from_the_catalog_sync_and_a_failed_collect_keeps_none(
    env, monkeypatch
):
    repo, tmp, d = env
    monkeypatch.delenv("THE_ONE_TEST_HISTORY", raising=False)
    monkeypatch.setattr(common, "usage_for", lambda r: classify.Usage())
    monkeypatch.setattr(catalog, "COLLECT", Collect(repo))
    write(d, fail("a1", BASE + "[chromium]", "2026-12-01T00:00:00Z"))
    data = json.loads(report.run_report(repo, d, since_days=None, as_json=True))
    assert data["universe_note"] is None and {r["test"] for r in data["tests"]} == {
        BASE,
        f"{TEST_FILE}::test_y",
    }
    monkeypatch.setattr(catalog, "COLLECT", lambda r, timeout=300: (None, set(), "boom"))
    (repo / TEST_FILE).write_text("def test_z():\n    pass\n")  # forces a collect
    failed = json.loads(report.run_report(repo, d, since_days=None, as_json=True))
    assert failed["universe_note"] == "boom" and [r["test"] for r in failed["tests"]] == [BASE]
    assert failed["retired"] == []


def test_a_catalog_universe_with_no_collected_function_is_no_universe(env, monkeypatch):
    repo, _, d = env
    monkeypatch.delenv("THE_ONE_TEST_HISTORY", raising=False)
    monkeypatch.setattr(catalog, "COLLECT", lambda r, timeout=300: (["x::y"], set(), None))
    items, note, found = report.catalog_universe(repo, d)
    assert items is None and note == "catalog has no collected tests" and found == []


def test_cases_keep_the_historical_node_and_show_the_current_one(env):
    repo, _, d = env
    start = git(repo, "rev-parse", "HEAD")
    (repo / CODE_FILE).write_text("X = 9\n")
    fix = commit(repo, "Fix")
    node = OLD + "[chromium]"
    write(
        d,
        {**fail("c1", node, "2026-12-01T00:00:00Z"), "commit": start},
        {**res("c1", node, "catch", "2026-12-01T01:00:00Z"), "fixing_commit": fix},
        al(OLD, CUR),
    )
    (plain,) = cases.build(repo, d)
    assert plain["node"] == node and "current" not in plain
    (case,) = cases.build(repo, d, universe=[CUR + "[chromium]"])
    assert case["node"] == node and case["current"] == CUR + "[chromium]"
    assert f"(now {CUR}[chromium])" in cases.render([case])
    assert cases.build(repo, d / "none", universe=[CUR]) == []


# -- durations -------------------------------------------------------------------------------


def test_durations_fall_back_to_the_nearest_predecessor_with_the_same_suffix():
    rec = {"test": CUR, "items": [CUR + "[chromium]", CUR + "[webkit]"]}
    secs = {OLD + "[chromium]": 2.0, CUR + "[webkit]": 3.0}
    assert catalog.durations_by_engine(rec, secs) == {"chromium": 0.0, "webkit": 3.0}
    got = catalog.durations_by_engine(rec, secs, idx(al(OLD, CUR)), {CUR})
    assert got == {"chromium": 2.0, "webkit": 3.0}
    assert catalog.durations_by_engine(rec, secs, idx(al(OLD, CUR)), {CUR, OLD}) == {
        "chromium": 0.0,
        "webkit": 3.0,
    }  # a live copy lends nothing
