"""Test history still records after the test map is gone (sortie 32, DD7), through subprocesses.

Two guards on the recording path itself: every kept ``scripts.test_history`` module imports in a
fresh interpreter without loading the map (``run-tests.sh``'s ``history_py`` swallows an import
error, so a broken module would stop recording without a sound), and a ``--parallel`` call
shape (``fingerprint --run-out``, then ``record --dir --rc lane=rc``) records a failure and then
a resolution of class ``unknown``.

Nothing from ``scripts.test_history`` is imported here, so a broken module fails the subprocess
under test and not this file's collection.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "scripts" / "test_history"
TEST_FILE = "tests/browser/test_a.py"
NODE = f"{TEST_FILE}::test_x[chromium]"


def _env(**extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "THE_ONE_TEST_HISTORY"}
    env.update(extra)
    return env


def test_every_kept_history_module_imports_in_a_fresh_interpreter_without_the_map():
    modules = sorted(
        f"scripts.test_history.{p.stem}" if p.stem != "__init__" else "scripts.test_history"
        for p in HISTORY.glob("*.py")
    )
    assert "scripts.test_history.record" in modules and "scripts.test_history.catalog" in modules
    code = (
        "import importlib, sys\n"
        f"mods = {modules!r}\n"
        "for m in mods:\n"
        "    importlib.import_module(m)\n"
        "loaded = sorted(m for m in sys.modules if m.startswith('scripts.test_map'))\n"
        "print('MAP:' + ','.join(loaded))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, env=_env()
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip().splitlines()[-1] == "MAP:", done.stdout


# -- a --parallel run, recorded by the real command line -------------------------------------

# The real ``main`` with ``store.REPO`` pointed at the scratch repo (it is the repo holding the
# package, otherwise).
DRIVER = (
    "import sys\n"
    "from pathlib import Path\n"
    "from scripts.test_history import store\n"
    "store.REPO = Path(sys.argv[1])\n"
    "from scripts.test_history.__main__ import main\n"
    "raise SystemExit(main(sys.argv[2:]))\n"
)
# A catalog file for the scratch repo: a sync whose collect is replaced by a fixed id list.
SYNC_DRIVER = (
    "import sys\n"
    "from pathlib import Path\n"
    "from scripts.test_history import catalog\n"
    f"ids = [{NODE!r}, {TEST_FILE + '::test_y[chromium]'!r}]\n"
    "catalog.COLLECT = lambda repo, timeout=300: (ids, set(), None)\n"
    "catalog.sync(Path(sys.argv[1]), Path(sys.argv[2]))\n"
)


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


def _scratch_repo(tmp: Path) -> Path:
    """A repo whose committed ``test_a.py`` already holds ``test_x``."""
    repo = tmp / "repo"
    (repo / "tests" / "browser").mkdir(parents=True)
    (repo / TEST_FILE).write_text("def test_x():\n    pass\n\n\ndef test_y():\n    pass\n")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    _git(repo, "add", "-A")
    env = {**os.environ, "GIT_AUTHOR_DATE": "2020-01-01T00:00:00Z"}
    env["GIT_COMMITTER_DATE"] = "2020-01-01T00:00:00Z"
    subprocess.run(
        ["git", "-C", str(repo), "commit", "-q", "-m", "initial"],
        check=True,
        capture_output=True,
        env=env,
    )
    return repo


def _junit(path: Path, outcome: str) -> None:
    inner = "<failure message='boom'>trace</failure>" if outcome == "failed" else ""
    path.write_text(
        "<testsuites><testsuite>"
        f'<testcase classname="tests.browser.test_a" name="test_x[chromium]" time="1.5">{inner}'
        "</testcase></testsuite></testsuites>"
    )


def _history(repo: Path, store_dir: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", DRIVER, str(repo), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=_env(THE_ONE_TEST_HISTORY_DIR=str(store_dir)),
    )


def _run(
    repo: Path, store_dir: Path, lane_dir: Path, outcome: str, rc: int, started: str | None = None
) -> None:
    """One ``--parallel`` run's two calls, with the junit the lane wrote in between."""
    lane_dir.mkdir()
    done = _history(
        repo,
        store_dir,
        *("fingerprint", "--out", str(lane_dir / "fingerprint.json")),
        *("--run-out", str(lane_dir / "run.json"), "--mode", "capped"),
        *("--engines", "chromium", "--lanes", "chats"),
    )
    assert done.returncode == 0, done.stderr
    for name in ("fingerprint.json", "run.json"):  # an earlier start than the next run's
        if started:
            data = json.loads((lane_dir / name).read_text())
            data["started"] = started
            (lane_dir / name).write_text(json.dumps(data))
    _junit(lane_dir / "chats.xml", outcome)
    done = _history(repo, store_dir, "record", "--dir", str(lane_dir), "--rc", f"chats={rc}")
    assert done.returncode == 0, done.stderr


def _records(store_dir: Path) -> list[dict]:
    lines = (store_dir / "failures.jsonl").read_text().splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def test_a_parallel_call_shape_records_a_failure_then_an_unknown_resolution(tmp_path):
    repo = _scratch_repo(tmp_path)  # test_x is committed, long before the failing run
    store_dir = tmp_path / "store"
    done = subprocess.run(
        [sys.executable, "-c", SYNC_DRIVER, str(repo), str(store_dir)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        env=_env(),
    )
    assert done.returncode == 0, done.stderr
    assert list((store_dir / "catalog").glob("*.json.gz")), "a catalog file is present"

    _run(repo, store_dir, tmp_path / "lanes-1", "failed", 1, started="2026-12-09T10:00:01Z")
    records = _records(store_dir)
    (failure,) = [r for r in records if r["kind"] == "failure"]
    assert failure["node"] == NODE and failure["origin"] == "gate"
    assert not [r for r in records if r["kind"] == "resolution"]

    _run(repo, store_dir, tmp_path / "lanes-2", "passed", 0)
    records = _records(store_dir)
    (resolution,) = [r for r in records if r["kind"] == "resolution"]
    assert resolution["failure"] == failure["id"] and resolution["class"] == "unknown"
    assert resolution["exercised_changed"] == [] and resolution["tests_changed"] is False
    assert [r["mode"] for r in records if r["kind"] == "run"] == ["capped", "capped"]
