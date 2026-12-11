"""The failure store and the change maps (M40 F1 L1, DD1)."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import pytest

from scripts.test_history import changes, store


def failure(fid: str, node: str = "tests/browser/test_a.py::test_x", **kw) -> dict:
    rec = {
        "kind": "failure",
        "id": fid,
        "node": node,
        "outcome": "failed",
        "commit": "abc",
        "dirty": False,
        "ts": "2026-12-01T10:00:00Z",
        "origin": "lane",
        "worktree": "/w",
        "branch": "b",
    }
    rec.update(kw)
    return rec


def resolution(fid: str, cls: str = "catch") -> dict:
    return {"kind": "resolution", "failure": fid, "node": "n", "class": cls, "ts": "t"}


def run_rec(rid: str = "r1") -> dict:
    return {"kind": "run", "id": rid, "started": "s", "mode": "full", "skipped_nodes": ["a"] * 3}


def alias_rec(**kw) -> dict:
    rec = {
        "kind": "alias",
        "id": "a1",
        "ts": "2026-12-01T10:00:00Z",
        "gone": "2026-12-01T10:00:00Z",
        "old": "tests/browser/test_a.py::test_x",
        "new": "tests/browser/test_b.py::test_x",
        "how": "same-body",
        "similarity": 1.0,
        "worktree": "/w",
        "branch": None,
        "commit": "abc",
    }
    return {**rec, **kw}


def test_the_alias_kind_is_written_and_read_back(tmp_path):
    store.append(alias_rec(), directory=tmp_path)
    store.append(alias_rec(id="a2", how="similar", similarity=0.84), directory=tmp_path)
    got = store.read_all(tmp_path)
    assert [r["kind"] for r in got] == ["alias", "alias"]
    assert got[0]["branch"] is None and got[1]["similarity"] == 0.84
    assert store.FIELDS["alias"] == store.ALIAS_FIELDS


@pytest.mark.parametrize(
    "kw",
    [
        {"how": "guess"},
        {"how": None},
        {"new": "tests/browser/test_a.py::test_x"},
        {"old": "tests/browser/test_a.py::test_x[chromium]"},
        {"new": "tests/browser/test_b.py::test_x[webkit]"},
        {"extra": 1},
    ],
    ids=["how", "no how", "old is new", "old is an item", "new is an item", "extra field"],
)
def test_an_invalid_alias_is_refused(tmp_path, kw):
    with pytest.raises(ValueError):
        store.append(alias_rec(**kw), directory=tmp_path)
    assert not (tmp_path / store.FAILURES_NAME).exists()


def test_each_kind_appends_a_whole_json_line(tmp_path):
    for rec in (failure("f1"), resolution("f1"), run_rec()):
        store.append(rec, directory=tmp_path)
    lines = (tmp_path / store.FAILURES_NAME).read_text().splitlines()
    assert [json.loads(ln)["kind"] for ln in lines] == ["failure", "resolution", "run"]


def test_append_does_one_checked_write_on_an_append_descriptor(tmp_path, monkeypatch):
    calls, flags = [], []
    real_open, real_write = os.open, os.write

    def spy_open(path, fl, *a, **k):
        flags.append(fl)
        return real_open(path, fl, *a, **k)

    def spy_write(fd, data):
        calls.append(len(data))
        return real_write(fd, data)

    monkeypatch.setattr(store.os, "open", spy_open)
    monkeypatch.setattr(store.os, "write", spy_write)
    store.append(failure("f1"), directory=tmp_path)
    assert len(calls) == 1 and flags[0] & os.O_APPEND


def test_a_short_write_is_an_error(tmp_path, monkeypatch):
    monkeypatch.setattr(store.os, "write", lambda fd, data: len(data) - 1)
    with pytest.raises(OSError, match="short write"):
        store.append(failure("f1"), directory=tmp_path)


def test_a_large_run_line_is_written_whole(tmp_path):
    big = run_rec()
    big["skipped_nodes"] = [f"tests/browser/test_{i}.py::test_skipped" for i in range(3000)]
    store.append(big, directory=tmp_path)
    (rec,) = store.read_all(tmp_path)
    assert len(rec["skipped_nodes"]) == 3000


def test_the_writer_rejects_unknown_fields_and_kinds(tmp_path):
    with pytest.raises(ValueError, match="outside the store schema"):
        store.append(failure("f1", output="leaked text"), directory=tmp_path)
    with pytest.raises(ValueError, match="unknown record kind"):
        store.append({"kind": "note", "id": "x"}, directory=tmp_path)
    with pytest.raises(ValueError, match="outcome"):
        store.append(failure("f1", outcome="passed"), directory=tmp_path)
    assert not (tmp_path / store.FAILURES_NAME).exists()


def test_the_writer_accepts_a_capped_runs_query_items_and_candidates_only(tmp_path):
    cands = {"change": 5, "in-file": 1, "edited": 2, "area": 3, "area_total": 4}
    ok = {
        **run_rec("r2"),
        "mode": "capped",
        "query": "chat composer",
        "items": ["a::b[x y]"],
        "candidates": cands,
    }
    store.append(ok, directory=tmp_path)
    assert store.read_all(tmp_path)[0]["items"] == ["a::b[x y]"]
    assert store.read_all(tmp_path)[0]["candidates"] == cands
    with pytest.raises(ValueError, match="outside the store schema"):
        store.append({**run_rec("r3"), "prompt": "leaked"}, directory=tmp_path)
    assert len(store.read_all(tmp_path)) == 1


def test_no_history_module_reads_transcripts() -> None:
    """The one-time transcript backfill is gone: no code (docstrings aside) names a transcript
    location."""
    import ast

    package = Path(store.__file__).parent
    offenders = []
    for path in sorted(package.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                body = node.body
                if (
                    body
                    and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                ):
                    docstrings.add(id(body[0].value))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in docstrings
            ):
                low = node.value.lower()
                if ".claude" in low or "projects/" in low or "transcript" in low:
                    offenders.append(f"{path.name}:{node.lineno}: {node.value[:40]!r}")
    assert not offenders, offenders


def _write_backfill(directory: Path, records: list[dict]) -> None:
    """A ``backfill.jsonl`` as the retired one-time import left it (readers still read it)."""
    (directory / store.BACKFILL_NAME).write_bytes(b"".join(store.encode(r) for r in records))


def test_readers_read_both_files_in_order(tmp_path):
    store.append(failure("live"), directory=tmp_path)
    _write_backfill(tmp_path, [failure("old", origin="backfill")])
    assert [r["id"] for r in store.read_all(tmp_path)] == ["live", "old"]


def test_the_first_resolution_per_failure_id_wins(tmp_path):
    store.append(resolution("f1", "catch"), directory=tmp_path)
    store.append(resolution("f1", "flake"), directory=tmp_path)
    _write_backfill(tmp_path, [resolution("f1", "authoring")])
    won = store.first_resolutions(store.read_all(tmp_path))
    assert won["f1"]["class"] == "catch"


def test_unresolved_lists_a_node_and_worktrees_failures_ordered_by_started(tmp_path):
    store.append(failure("f2", started="2026-12-01T10:05:00Z"), directory=tmp_path)
    store.append(failure("f1", started="2026-12-01T10:01:00Z"), directory=tmp_path)
    store.append(failure("other_tree", worktree="/elsewhere"), directory=tmp_path)
    store.append(failure("other_node", node="tests/browser/test_a.py::test_y"), directory=tmp_path)
    store.append(failure("done"), directory=tmp_path)
    store.append(resolution("done"), directory=tmp_path)
    found = store.unresolved("tests/browser/test_a.py::test_x", "/w", directory=tmp_path)
    assert [f["id"] for f in found] == ["f1", "f2"]


def test_a_torn_line_never_blocks_a_reader(tmp_path):
    store.append(failure("f1"), directory=tmp_path)
    with open(tmp_path / store.FAILURES_NAME, "a") as fh:
        fh.write('{"kind": "fail')  # a torn tail
    assert [r["id"] for r in store.read_all(tmp_path)] == ["f1"]


def test_the_directory_override_wins(tmp_path, monkeypatch):
    monkeypatch.setenv(store.ENV_DIR, str(tmp_path / "scratch"))
    assert store.store_dir() == tmp_path / "scratch"
    store.append(failure("f1"))
    assert (tmp_path / "scratch" / store.FAILURES_NAME).exists()


def test_the_default_directory_is_beside_the_test_map_store(monkeypatch):
    monkeypatch.delenv(store.ENV_DIR, raising=False)
    path = store.store_dir()
    assert path.name == store.STORE_DIRNAME and path.parent.is_dir()
    assert path.parent == store.store_dir(repo=store.REPO).parent


# -- change maps, on a scratch repo ---------------------------------------------------------


def git(repo: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t"}
    env |= {"GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True, env=env
    ).stdout


def put(repo: Path, rel: str, text: str) -> None:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text, encoding="utf-8")


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "scratch"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    put(path, "the_one/a.py", "a = 1\n")
    put(path, "the_one/b.py", "b = 1\n")
    put(path, "tests/test_a.py", "def test_a(): pass\n")
    put(path, "docs/readme.md", "x\n")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "one")
    return path


def blob(repo: Path, rel: str) -> str:
    return git(repo, "hash-object", rel).strip()


def test_a_clean_tree_has_an_empty_change_map(repo):
    assert changes.change_map(repo) == {}


def test_the_change_map_holds_modified_untracked_and_deleted_paths_with_blob_shas(repo):
    put(repo, "the_one/a.py", "a = 2\n")
    put(repo, "the_one/new.py", "n = 1\n")  # untracked
    put(repo, "tests/sub/test_new.py", "x\n")  # untracked, in a new folder
    put(repo, "docs/readme.md", "y\n")  # outside the tracked dirs
    (repo / "the_one" / "b.py").unlink()
    got = changes.change_map(repo)
    assert got == {
        "the_one/a.py": blob(repo, "the_one/a.py"),
        "the_one/new.py": blob(repo, "the_one/new.py"),
        "tests/sub/test_new.py": blob(repo, "tests/sub/test_new.py"),
        "the_one/b.py": None,
    }


def test_a_staged_rename_marks_the_old_path_deleted(repo):
    git(repo, "mv", "the_one/a.py", "the_one/c.py")
    got = changes.change_map(repo)
    assert got["the_one/a.py"] is None and got["the_one/c.py"] == blob(repo, "the_one/c.py")


def test_changed_paths_between_two_states_on_one_commit_uses_the_dirty_maps(repo):
    head = git(repo, "rev-parse", "HEAD").strip()
    put(repo, "the_one/a.py", "a = 2\n")
    first = (head, changes.change_map(repo))
    put(repo, "the_one/a.py", "a = 3\n")
    put(repo, "the_one/new.py", "n\n")
    second = (head, changes.change_map(repo))
    assert changes.changed_paths(repo, first, second) == {"the_one/a.py", "the_one/new.py"}
    assert changes.changed_paths(repo, first, first) == set()


def test_a_path_reverted_to_head_is_not_a_change(repo):
    head = git(repo, "rev-parse", "HEAD").strip()
    put(repo, "the_one/a.py", "a = 2\n")
    dirty = (head, changes.change_map(repo))
    put(repo, "the_one/a.py", "a = 1\n")
    clean = (head, changes.change_map(repo))
    assert changes.changed_paths(repo, dirty, clean) == {"the_one/a.py"}
    assert changes.changed_paths(repo, clean, (head, {})) == set()


def test_changed_paths_across_commits_is_corrected_by_the_dirty_maps(repo):
    c1 = git(repo, "rev-parse", "HEAD").strip()
    put(repo, "the_one/a.py", "a = 2\n")
    git(repo, "commit", "-qam", "two")
    c2 = git(repo, "rev-parse", "HEAD").strip()
    put(repo, "the_one/b.py", "b = 9\n")  # dirty on top of c2
    state2 = (c2, changes.change_map(repo))
    got = changes.changed_paths(repo, (c1, {}), state2)
    assert got == {"the_one/a.py", "the_one/b.py"}
    # the same content committed on a branch of c1 is the same blob: no change
    put(repo, "the_one/a.py", "a = 1\n")  # c1's content, dirty over c2
    state3 = (c2, changes.change_map(repo))
    assert "the_one/a.py" not in changes.changed_paths(repo, (c1, {}), state3)
