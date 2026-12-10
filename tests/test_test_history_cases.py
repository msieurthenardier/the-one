"""The frozen replay set (M40 F3 L1, DD14): refs for the fixing commits, the snapshot and its
freeze, the ``cases --snapshot`` command. Scratch repos and scratch directories only."""

from __future__ import annotations

import json

import pytest

from scripts.test_history import __main__ as cli
from scripts.test_history import cases, classify, lanes
from tests._history_fixtures import commit, git, make_repo

TEST = "tests/browser/test_flow_chat.py"
OTHER = "tests/browser/test_flow_misc.py"


def case(fixing: str, node: str, paths: list[str], **kw) -> dict:
    return {
        "node": node,
        "failure": "f" + node[-3:],
        "commit": "1" * 40,
        "fixing_commit": fixing,
        "fix_paths": paths,
        "subject": "fix it",
        "body": "",
        "failure_ts": "2026-01-01T00:00:00Z",
        "fixed_ts": "2026-01-02T00:00:00Z",
        "cutoff": "2026-01-01T00:00:00Z",
        "origin": "backfill",
        "worktree": "/w",
        "branch": "b",
        **kw,
    }


@pytest.fixture
def repo(tmp_path):
    root = make_repo(tmp_path)
    (root / "the_one" / "mod.py").write_text("X = 2\n")
    return root


@pytest.fixture
def fixing(repo):
    return commit(repo, "the fix")


def refs(repo) -> list[str]:
    namespace = cases.REF_PREFIX.rsplit("/", 1)[0] + "/"
    return git(repo, "for-each-ref", "--format=%(refname) %(objectname)", namespace).split("\n")


def test_a_missing_ref_is_created_pointing_at_the_commit(repo, fixing) -> None:
    out = cases.ensure_refs(repo, [case(fixing, f"{TEST}::test_a", ["x.js"])])
    assert out == [
        {"commit": fixing, "ref": f"{cases.REF_PREFIX}{fixing[:8]}", "status": "created"}
    ]
    assert refs(repo) == [f"{cases.REF_PREFIX}{fixing[:8]} {fixing}"]
    assert cases.REF_PREFIX.startswith("refs/the-one-test-history/")


def test_a_correct_ref_is_left_alone_and_each_commit_gets_one(repo, fixing) -> None:
    two = [case(fixing, f"{TEST}::test_a", ["x.js"]), case(fixing, f"{TEST}::test_b", ["y.js"])]
    assert [r["status"] for r in cases.ensure_refs(repo, two)] == ["created"]
    assert [r["status"] for r in cases.ensure_refs(repo, two)] == ["exists"]
    assert len(refs(repo)) == 1


def test_a_commit_that_no_longer_resolves_is_reported_not_raised(repo) -> None:
    gone = "9" * 40
    out = cases.ensure_refs(repo, [case(gone, f"{TEST}::test_a", [])])
    assert out[0]["status"] == "unresolved" and refs(repo) == [""]


def test_a_ref_at_another_commit_is_reported_and_never_moved(repo, fixing) -> None:
    other = git(repo, "rev-parse", "HEAD~1")
    git(repo, "update-ref", f"{cases.REF_PREFIX}{fixing[:8]}", other)  # an 8-hex collision
    out = cases.ensure_refs(repo, [case(fixing, f"{TEST}::test_a", [])])
    assert out[0]["status"] == "conflict"
    assert refs(repo) == [f"{cases.REF_PREFIX}{fixing[:8]} {other}"]


def test_a_fix_event_is_the_fixing_commit_and_its_sorted_paths() -> None:
    a = case("a" * 40, f"{TEST}::test_a", ["b.js", "a.js"])
    b = case("a" * 40, f"{TEST}::test_b", ["a.js", "b.js"])
    c = case("a" * 40, f"{TEST}::test_c", ["c.js"])
    d = case("d" * 40, f"{TEST}::test_d", ["a.js", "b.js"])
    assert cases.fix_event(a) == cases.fix_event(b)
    assert len({cases.fix_event(x) for x in (a, c, d)}) == 3


def test_the_snapshot_carries_every_case_field_and_is_frozen(tmp_path) -> None:
    items = [
        case("a" * 40, f"{TEST}::test_a", ["x.js"], current=f"{TEST}::test_a_new"),
        case("a" * 40, f"{TEST}::test_b", ["x.js"]),
        case("a" * 40, f"{TEST}::test_c", ["y.js"]),
    ]
    directory = tmp_path / "hist"
    assert cases.load_snapshot(directory) is None
    assert cases.write_snapshot(None, directory, items) is True
    data = json.loads((directory / cases.SNAPSHOT_NAME).read_text())
    assert cases.SNAPSHOT_NAME == "replay-cases.json"
    assert data["version"] == 1 and data["classifier_version"] == classify.VERSION == 1
    assert data["written_at"]
    got = cases.load_snapshot(directory)
    assert got is not None and len(got) == 3
    for original, saved in zip(items, got, strict=True):
        assert {k: v for k, v in saved.items() if k != "fix_event"} == original
    assert len({c["fix_event"] for c in got}) == 2
    assert cases.write_snapshot(None, directory, items[:1]) is False  # frozen
    assert len(cases.load_snapshot(directory) or []) == 3
    assert cases.write_snapshot(None, directory, items[:1], force=True) is True
    assert len(cases.load_snapshot(directory) or []) == 1


def test_an_unreadable_snapshot_loads_as_none_and_can_be_rewritten(tmp_path) -> None:
    (tmp_path / cases.SNAPSHOT_NAME).write_text("{not json")
    assert cases.load_snapshot(tmp_path) is None
    assert cases.write_snapshot(None, tmp_path, [case("a" * 40, f"{TEST}::test_a", [])])
    assert len(cases.load_snapshot(tmp_path) or []) == 1


def test_the_command_writes_the_snapshot_keeps_the_refs_and_reports(
    repo, fixing, tmp_path, monkeypatch, capsys
) -> None:
    items = [
        case(fixing, f"{TEST}::test_a", ["x.js"]),
        case(fixing, f"{TEST}::test_b", ["x.js"]),
        case(fixing, f"{OTHER}::test_c", ["y.js"]),
    ]
    monkeypatch.setattr(cases, "build_all", lambda repo, directory, **kw: items)
    monkeypatch.setattr(lanes, "file_lanes", lambda repo: {TEST: "chats"})
    hist = tmp_path / "hist"
    monkeypatch.setenv("THE_ONE_TEST_HISTORY_DIR", str(hist))
    monkeypatch.setattr("scripts.test_history.store.REPO", repo)
    assert cli.main(["cases", "--snapshot"]) == 0
    out = capsys.readouterr().out
    assert "wrote 3 case(s)" in out and "fixing commits: 1" in out and "fix events: 2" in out
    assert "areas: chats, test_flow_misc" in out  # a lane, else the file stem
    assert f"{cases.REF_PREFIX}{fixing[:8]}: created" in out
    monkeypatch.setattr(cases, "build_all", lambda *a, **k: [])  # frozen: not rebuilt
    assert cli.main(["cases", "--snapshot"]) == 0
    again = capsys.readouterr().out
    assert "frozen: 3 case(s)" in again and f"{cases.REF_PREFIX}{fixing[:8]}: exists" in again
    assert cli.main(["cases", "--snapshot", "--force"]) == 0
    assert "wrote 0 case(s)" in capsys.readouterr().out


def test_force_without_snapshot_is_refused(capsys) -> None:
    assert cli.main(["cases", "--force"]) == 2
    assert "--snapshot" in capsys.readouterr().err
