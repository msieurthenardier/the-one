"""Classification (M40 F1 L1, DD3), on synthetic stores and a scratch repo."""

from __future__ import annotations

import gzip
import json
import os
import subprocess
from pathlib import Path

import pytest

from scripts.test_history import classify

NODE = "tests/browser/test_a.py::test_x"


# -- the table ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("code", "tests", "cls", "score"),
    [
        (True, False, "catch", 1),
        (False, True, "test-fix", -1),
        (False, False, "flake", -1),
        (True, True, "change", 0),
        (None, False, "unknown", 0),
        (None, True, "unknown", 0),
    ],
)
def test_the_table(code, tests, cls, score):
    assert classify.classify(code, tests) == cls and classify.score(cls) == score


@pytest.mark.parametrize("cls", ["authoring", "unknown", "open", "infra", "change"])
def test_other_classes_score_zero(cls):
    assert classify.score(cls) == 0


def test_tests_changed_is_the_tests_own_fingerprint():
    f = "tests/browser/test_a.py"
    assert classify.tests_changed(f, {f})
    assert classify.tests_changed(f, {"tests/conftest.py"})
    assert classify.tests_changed(f, {"tests/browser/_nav.py"})  # a harness module
    assert classify.tests_changed(f, {"tests/browser/conftest.py"})
    assert not classify.tests_changed(f, {"tests/browser/test_b.py"})  # another test's file
    assert not classify.tests_changed(f, {"tests/test_unit.py", "the_one/x.py"})


def test_infra_is_a_lane_with_no_junit_or_every_item_errored():
    assert classify.infra_lane(items=0, errored=0, has_junit=False)
    assert classify.infra_lane(items=5, errored=5, has_junit=True)
    assert not classify.infra_lane(items=5, errored=4, has_junit=True)
    assert not classify.infra_lane(items=0, errored=0, has_junit=True)


def test_node_id_helpers_drop_the_parametrize_id():
    node = "tests/b/test_a.py::TestK::test_x[webkit-info]"
    assert classify.base_of(node) == "tests/b/test_a.py::TestK::test_x"
    assert (
        classify.function_name(node) == "test_x" and classify.file_of(node) == "tests/b/test_a.py"
    )


# -- T's exercised files from synthetic Mission 39 stores --------------------------------------


def write_gz_lines(path: Path, header: dict, tests: list[dict]) -> None:
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        fh.write(json.dumps(header) + "\n")
        for t in tests:
            fh.write(json.dumps(t) + "\n")


def per_test_store(tmp_path: Path) -> Path:
    """Three python files (ids 0-9, 10-19, 20-29) and two JS functions."""
    header = {
        "py_files": ["the_one/a.py", "the_one/b.py", "the_one/floor.py"],
        "py_base": [0, 10, 20],
        "js_ids": [["the_one/static/a.js", 1, 9], ["the_one/static/b.js", 1, 9]],
        "files": {"tests/browser/test_a.py": {"pytest_py": [5, 5]}},  # a.py, file-wide
        "floor": {"py": [20, 29], "js": []},
    }
    base = {"file": "tests/browser/test_a.py", "shared": False}
    tests = [
        {**base, "id": f"{NODE}[chromium]", "base": NODE, "py": [12, 14], "js": [1, 1]},
        {**base, "id": f"{NODE}[webkit]", "base": NODE, "py": [], "js": []},
        {
            **base,
            "id": "tests/browser/test_a.py::test_shared",
            "base": "tests/browser/test_a.py::test_shared",
            "py": [],
            "js": [],
            "shared": True,
        },
        {
            **base,
            "id": "tests/browser/test_a.py::test_none",
            "py": [],
            "js": [],
            "base": "tests/browser/test_a.py::test_none",
        },  # fmt: skip
    ]
    path = tmp_path / "per-test.json.gz"
    write_gz_lines(path, header, tests)
    return path


def map_store(tmp_path: Path) -> Path:
    data = {
        "tests": ["tests/browser/test_a.py", "tests/browser/test_m.py"],
        "python_files": ["the_one/a.py", "the_one/m.py"],
        "python": {"1": {"1": [[1, 9]]}},
        "js_scripts": {"the_one/static/m.js": [[1, 9, [1]], [10, 20, []]]},
    }
    path = tmp_path / "map.json.gz"
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(data, fh)
    return path


def test_exercised_files_come_from_the_per_test_store_without_the_floor(tmp_path):
    usage = classify.Usage.load(per_test_store(tmp_path), None)
    got = usage.exercised(f"{NODE}[chromium]")
    # b.py (python id 12-14), b.js (js index 1) and the file-wide pytest lines (a.py); not floor.py
    assert got == {"the_one/b.py", "the_one/static/b.js", "the_one/a.py"}
    assert usage.exercised(f"{NODE}[webkit]") == got  # one function, every parametrize item


def test_a_shared_or_missing_entry_falls_back_to_the_file_level_map(tmp_path):
    usage = classify.Usage.load(per_test_store(tmp_path), map_store(tmp_path))
    assert usage.exercised("tests/browser/test_m.py::test_q") == {
        "the_one/m.py",
        "the_one/static/m.js",
    }
    assert usage.exercised("tests/browser/test_a.py::test_shared") is not None  # file-level
    assert usage.exercised("tests/browser/test_zzz.py::test_q") is None


def test_with_neither_store_the_class_is_unknown(tmp_path):
    usage = classify.Usage.load(None, None)
    verdict = classify.classify_changes(usage, NODE, {"the_one/x.py"})
    assert verdict.cls == "unknown" and verdict.exercised_changed == ()


def test_classify_changes_intersects_the_changed_paths_with_what_t_exercises(tmp_path):
    usage = classify.Usage.load(per_test_store(tmp_path), None)
    catch = classify.classify_changes(usage, NODE, {"the_one/b.py", "docs/x.md"})
    assert (catch.cls, catch.exercised_changed, catch.tests_changed) == (
        "catch",
        ("the_one/b.py",),
        False,
    )
    # a shared-start-up file (in the floor) is not T's file: a flake, not a catch
    assert classify.classify_changes(usage, NODE, {"the_one/floor.py"}).cls == "flake"
    assert classify.classify_changes(usage, NODE, {"tests/browser/test_a.py"}).cls == "test-fix"
    both = {"the_one/static/b.js", "tests/browser/_nav.py"}
    assert classify.classify_changes(usage, NODE, both).cls == "change"  # JS joins via js_ids


# -- authoring, on a scratch repo --------------------------------------------------------------


def git(repo: Path, *args: str, at: int | None = None) -> None:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t"}
    env |= {"GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    if at is not None:
        env |= {"GIT_COMMITTER_DATE": f"{at} +0000", "GIT_AUTHOR_DATE": f"{at} +0000"}
    subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True, env=env)


def test_a_failure_before_the_function_was_first_committed_is_authoring(tmp_path):
    repo = tmp_path / "r"
    (repo / "tests").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "tests" / "test_a.py").write_text("def test_old():\n    pass\n")
    git(repo, "add", "-A")
    t = 1_700_000_000
    git(repo, "commit", "-q", "-m", "one", at=t + 1000)
    (repo / "tests" / "test_a.py").write_text(
        "def test_old():\n    pass\n\ndef test_new():\n    pass\n"
    )
    git(repo, "commit", "-qam", "two", at=t + 5000)
    old, new = "tests/test_a.py::test_old", "tests/test_a.py::test_new[x]"
    assert classify.first_commit_ts(repo, "tests/test_a.py", "test_old") == t + 1000
    assert not classify.is_authoring(repo, old, t + 2000)
    assert classify.is_authoring(repo, new, t + 2000)  # before test_new's commit
    assert not classify.is_authoring(repo, new, t + 6000)
    assert classify.is_authoring(repo, "tests/test_a.py::test_never", t + 9999)  # never committed
