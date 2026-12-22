"""Id helpers, the tests-changed fact and authoring (M40 F1 L1; scoring retired in sortie 32)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from scripts.test_history import classify


def test_the_scoring_is_gone():
    for name in ("classify", "classify_changes", "score", "SCORES", "VERSION", "Usage"):
        assert not hasattr(classify, name), name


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
