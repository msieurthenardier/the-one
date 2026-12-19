"""The gate's doodlebug call (sortie 31 DD1, DD4): ``scripts/test_history/picker.py``.

A fake ``dbug`` (a Python script named by ``DBUG``, the pattern of ``test_run_tests_doodlebug.py``)
records its arguments and environment and prints a canned answer. Nothing here starts the real
doodlebug. The fake is written with ``Path.write_text`` at run time (the shell-write rule).
"""

from __future__ import annotations

import json
import os
import stat
import sys
import time
from pathlib import Path

import pytest

from scripts.test_history import picker

pytestmark = pytest.mark.timeout(60)

FAKE = """#!{python}
import json, os, subprocess, sys, time

cfg = json.load(open(os.environ["FAKE_CFG"]))
args = sys.argv[1:]
if args == ["--version"]:
    if cfg.get("version_hang"):
        time.sleep(60)
    print(cfg.get("version_line", "doodlebug 0.2.0"))
    sys.exit(cfg.get("version_rc", 0))
with open(cfg["log"], "a") as log:
    log.write(json.dumps({{
        "argv": args,
        "env": {{k: os.environ.get(k) for k in cfg.get("env_keys", [])}},
        "stdin": os.readlink("/proc/self/fd/0"),
    }}) + "\\n")
if cfg.get("hang"):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
    with open(cfg["pids"], "w") as f:
        f.write(f"{{os.getpid()}} {{child.pid}}")
    time.sleep(120)
if cfg.get("raw") is not None:
    print(cfg["raw"])
else:
    print(json.dumps(cfg["answer"]))
sys.exit(cfg.get("rc", 0))
"""

FILES = {"tests/browser/test_a.py", "tests/browser/test_b.py", "tests/browser/test_c.py"}


def entry(path: str, rank: int, passage: dict | None = None) -> dict:
    return {"id": {"path": path, "case": None}, "rank": rank, "score": 0.5, "passage": passage}


def answer(*tests: dict, mode: str = "fused", missing: int = 0) -> dict:
    return {
        "schema": "doodlebug.query/1",
        "query": {"mode": mode},
        "index": {"without_vectors": missing},
        "tests": list(tests),
    }


class Rig:
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.root = tmp_path
        self.log = tmp_path / "log.jsonl"
        self.pids = tmp_path / "pids"
        self.cfg: dict = {
            "log": str(self.log),
            "pids": str(self.pids),
            "answer": answer(entry("tests/browser/test_a.py", 1)),
            "env_keys": [
                "HF_HUB_OFFLINE",
                "DOODLEBUG_AUTO_INDEX",
                "DOODLEBUG_CONFIG",
                "DOODLEBUG_CACHE",
            ],
        }
        self.script = tmp_path / "fake-dbug"
        self.script.write_text(FAKE.format(python=sys.executable))
        self.script.chmod(self.script.stat().st_mode | stat.S_IXUSR)
        self.cfg_path = tmp_path / "cfg.json"
        monkeypatch.setenv("DBUG", str(self.script))
        monkeypatch.setenv("FAKE_CFG", str(self.cfg_path))
        for name in (picker.TIMEOUT_ENV, picker.REFRESH_ENV, "DOODLEBUG_CONFIG"):
            monkeypatch.delenv(name, raising=False)
        picker.clear_cache()
        self.repo = tmp_path / "repo"
        self.repo.mkdir()

    def ask(self, query: str = "q", rev: str | None = None, files=FILES, **cfg) -> picker.Ranking:
        self.cfg.update(cfg)
        self.cfg_path.write_text(json.dumps(self.cfg))
        return picker.rank_files(self.repo, query, rev, set(files))

    def calls(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]


@pytest.fixture
def rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    yield Rig(tmp_path, monkeypatch)
    picker.clear_cache()


def test_the_argument_list_is_pinned_with_the_text_last_after_a_double_dash(rig: Rig) -> None:
    got = rig.ask("the composer")
    assert got.ok
    (call,) = rig.calls()
    assert call["argv"] == [
        "query",
        "--repo",
        str(rig.repo),
        "--config",
        str(rig.repo / "doodlebug.toml"),
        "--budget",
        "100%",
        "--shape",
        "a",
        "--refresh-budget",
        "20",
        "--",
        "the composer",
    ]


def test_a_revision_is_passed_as_rev_before_the_double_dash_and_only_then(rig: Rig) -> None:
    rig.ask("q", rev="abc123")
    (call,) = rig.calls()
    argv = call["argv"]
    assert argv[argv.index("--rev") + 1] == "abc123"
    assert argv.index("--rev") < argv.index("--") and argv[-2:] == ["--", "q"]


@pytest.mark.parametrize("text", ["-", "--help", "-x y", "--budget 5%"])
def test_a_text_that_looks_like_an_option_is_one_argument_after_the_double_dash(
    rig: Rig, text: str
) -> None:
    rig.ask(text)
    (call,) = rig.calls()
    assert call["argv"][-2:] == ["--", text]
    assert call["argv"].count("--") == 1


def test_the_refresh_budget_and_the_time_limit_come_from_their_variables(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(picker.REFRESH_ENV, "7.5")
    rig.ask("q")
    argv = rig.calls()[0]["argv"]
    assert argv[argv.index("--refresh-budget") + 1] == "7.5"
    monkeypatch.setenv(picker.REFRESH_ENV, "junk")
    picker.clear_cache()
    rig.ask("q2")
    argv = rig.calls()[1]["argv"]
    assert argv[argv.index("--refresh-budget") + 1] == "20"
    assert picker.DEFAULT_TIMEOUT == 60 and picker.DEFAULT_REFRESH == 20


def test_the_child_environment_is_pinned_and_standard_input_is_closed(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOODLEBUG_CONFIG", "/elsewhere/other.toml")
    monkeypatch.setenv("DOODLEBUG_CACHE", "/host/cache")
    monkeypatch.setenv("HF_HUB_OFFLINE", "0")
    monkeypatch.setenv("DOODLEBUG_AUTO_INDEX", "1")
    rig.ask("q")
    (call,) = rig.calls()
    assert call["env"] == {
        "HF_HUB_OFFLINE": "1",
        "DOODLEBUG_AUTO_INDEX": "0",
        "DOODLEBUG_CONFIG": None,  # removed even when the caller's environment has it
        "DOODLEBUG_CACHE": "/host/cache",  # inherited on purpose: the host's index
    }
    assert call["stdin"] == "/dev/null"


def test_the_version_comes_from_its_own_call_and_must_be_0_2_0_or_later(rig: Rig) -> None:
    got = rig.ask("q", version_line="doodlebug 0.2.1")
    assert got.ok and got.version == "0.2.1"
    old = rig.ask("older", version_line="doodlebug 0.1.9")
    assert old.reason == "dbug 0.1.9 is older than 0.2.0" and len(rig.calls()) == 1
    assert rig.ask("newer", version_line="doodlebug 1.0.0").ok


@pytest.mark.parametrize(
    ("cfg", "reason"),
    [
        ({"version_line": "no digits here"}, "dbug version unreadable"),
        ({"version_rc": 3}, "dbug version unreadable"),
        ({"rc": 2}, "exit 2"),
        ({"raw": "not json {"}, "answer is not JSON"),
        ({"raw": "[1, 2]"}, "malformed answer"),
        ({"answer": {**answer(), "schema": "doodlebug.query/2"}}, "schema doodlebug.query/2"),
        ({"answer": {"schema": "doodlebug.query/1"}}, "malformed answer"),
        ({"answer": {"schema": "doodlebug.query/1", "tests": {}}}, "malformed answer"),
        (
            {"answer": answer({"id": {"case": None}, "rank": 1})},
            "malformed answer",
        ),
        ({"answer": answer({"id": {"path": "tests/browser/test_a.py"}})}, "malformed answer"),
        (
            {"answer": answer({"id": {"path": "tests/browser/test_a.py"}, "rank": "1"})},
            "malformed answer",
        ),
        ({"answer": answer("nope")}, "malformed answer"),
    ],
)
def test_each_failure_is_no_ranking_with_its_own_short_reason(
    rig: Rig, cfg: dict, reason: str
) -> None:
    got = rig.ask("q", **cfg)
    assert not got.ok and got.reason == reason and got.paths == ()
    assert got.info()["name"] == "none" and got.info()["reason"] == reason


def test_a_missing_executable_is_no_ranking_not_an_exception(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DBUG", "/nonexistent/dbug")
    assert picker.rank_files(rig.repo, "q", None, FILES).reason == "dbug not found"
    picker.clear_cache()
    monkeypatch.setenv("DBUG", str(rig.root))  # a directory: not executable
    assert picker.rank_files(rig.repo, "q", None, FILES).reason == "dbug not found"


def _gone(pid: int) -> bool:
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] == "Z"
    except OSError:
        return True


def test_a_timeout_kills_the_whole_process_group_of_the_child(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(picker.TIMEOUT_ENV, "1")
    pids: list[int] = []
    try:
        started = time.monotonic()
        got = rig.ask("q", hang=True)
        assert time.monotonic() - started < 20
        assert got.reason == "timed out after 1s" and not got.ok
        pids = [int(p) for p in rig.pids.read_text().split()]
        assert len(pids) == 2  # the fake and the child it started
        for _ in range(50):
            if all(_gone(p) for p in pids):
                break
            time.sleep(0.1)
        assert [p for p in pids if not _gone(p)] == []
    finally:
        for pid in pids:  # hygiene: only the PIDs the fake wrote
            if not _gone(pid):
                os.kill(pid, 9)


@pytest.mark.parametrize("value", ["inf", "-inf", "nan", "1e999", "-1", "junk", ""])
def test_a_time_limit_that_is_not_finite_and_non_negative_falls_back_to_the_default(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv(picker.TIMEOUT_ENV, value)
    assert picker._seconds(picker.TIMEOUT_ENV, picker.DEFAULT_TIMEOUT) == picker.DEFAULT_TIMEOUT
    monkeypatch.setenv(picker.TIMEOUT_ENV, "2.5")
    assert picker._seconds(picker.TIMEOUT_ENV, picker.DEFAULT_TIMEOUT) == 2.5


def test_any_failure_while_waiting_kills_the_child_not_only_a_timeout(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig.cfg["hang"] = True
    rig.cfg_path.write_text(json.dumps(rig.cfg))
    pids: list[int] = []
    real = picker.subprocess.Popen

    class Recording(real):  # the child may be killed before it writes its own PID file
        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            pids.append(self.pid)

    monkeypatch.setattr(picker.subprocess, "Popen", Recording)
    try:
        with pytest.raises(OverflowError):  # communicate(timeout=inf): not the timeout we catch
            picker._run([str(rig.script), "q"], dict(os.environ), float("inf"))
        assert len(pids) == 1
        for _ in range(50):
            if all(_gone(p) for p in pids):
                break
            time.sleep(0.1)
        assert [p for p in pids if not _gone(p)] == []
    finally:
        for pid in pids:  # hygiene: only the PIDs the fake wrote
            if not _gone(pid):
                os.kill(pid, 9)


def test_a_version_call_that_times_out_names_its_own_limit(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(picker, "VERSION_TIMEOUT", 1)
    monkeypatch.setenv(picker.TIMEOUT_ENV, "300")
    got = rig.ask("q", version_hang=True)
    assert not got.ok and got.reason == "timed out after 1s"


def test_the_version_call_has_a_short_limit_of_its_own(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    limits: list[float] = []
    real = picker._run

    def spy(argv, env, timeout):
        limits.append(timeout)
        return real(argv, env, timeout)

    monkeypatch.setattr(picker, "_run", spy)
    monkeypatch.setenv(picker.TIMEOUT_ENV, "300")
    assert rig.ask("q").ok
    assert limits == [picker.VERSION_TIMEOUT, 300.0] and picker.VERSION_TIMEOUT == 10
    limits.clear()
    picker.clear_cache()
    monkeypatch.setenv(picker.TIMEOUT_ENV, "3")
    assert rig.ask("q2").ok
    assert limits == [3.0, 3.0]  # the smaller of the limit and ten seconds


def test_the_answer_is_read_by_rank_filtered_to_the_collected_files_and_renumbered(
    rig: Rig,
) -> None:
    a, b, c = sorted(FILES)
    got = rig.ask(
        "q",
        answer=answer(
            entry(c, 3),
            entry("tests/browser/test_gone.py", 1),  # not collected: dropped
            entry(a, 2, {"path": a, "start_line": 10, "end_line": 20, "text": "x"}),
            entry(a, 5),  # the same file twice: the best rank is kept
            entry(b, 4),
            mode="fused",
            missing=5,
        ),
    )
    assert got.paths == (a, c, b) and got.file_rank == {a: 1, c: 2, b: 3}
    assert got.spans == {a: (10, 20)} and got.without_vectors == 5 and got.mode == "fused"
    assert got.version == "0.2.0"
    assert got.info() == {
        "name": "doodlebug",
        "version": "0.2.0",
        "mode": "fused",
        "ranked": 3,
        "without_vectors": 5,
        "reason": "",
        "quota": [],
    }


def test_a_keyword_only_answer_is_used_and_said_so(rig: Rig) -> None:
    got = rig.ask("q", answer=answer(entry("tests/browser/test_a.py", 1), mode="keyword"))
    assert got.ok and got.mode == "keyword" and got.info()["mode"] == "keyword"


def test_a_passage_without_both_lines_gives_no_span(rig: Rig) -> None:
    a = "tests/browser/test_a.py"
    got = rig.ask(
        "q",
        answer=answer(entry(a, 1, {"start_line": 3}), entry("tests/browser/test_b.py", 2, None)),
    )
    assert got.spans == {} and got.paths == (a, "tests/browser/test_b.py")


def test_the_passage_text_is_never_read_stored_or_printed(
    rig: Rig, capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    marker = "PASSAGE-TEXT-MARKER-7f3a"
    a = "tests/browser/test_a.py"
    got = rig.ask(
        "q",
        answer=answer(entry(a, 1, {"path": a, "start_line": 1, "end_line": 4, "text": marker})),
    )
    seen = [repr(got), repr(got.info()), repr(vars(got)), *capsys.readouterr()]
    assert got.ok and not any(marker in str(s) for s in seen) and marker not in caplog.text
    for reason_cfg in (
        {"raw": marker},
        {"raw": None, "answer": {"schema": marker}},
        {"raw": None, "answer": answer({"id": {"path": marker}})},
    ):
        picker.clear_cache()
        bad = rig.ask("q2", **reason_cfg)
        assert not bad.ok and marker not in repr(bad) and marker not in bad.reason


def test_one_call_per_query_and_revision_per_process(rig: Rig) -> None:
    rig.ask("q", rev=None)
    rig.ask("q", rev=None)
    assert len(rig.calls()) == 1  # the second request starts no process
    rig.ask("q", rev="abc")
    rig.ask("other", rev=None)
    assert len(rig.calls()) == 3
    # the cache holds the whole answer: a different set of collected files filters it afresh
    narrow = rig.ask("q", rev=None, files={"tests/browser/test_b.py"})
    assert narrow.paths == () and len(rig.calls()) == 3


def test_a_failed_call_is_remembered_too(rig: Rig) -> None:
    assert rig.ask("q", rc=2).reason == "exit 2"
    assert rig.ask("q", rc=0).reason == "exit 2" and len(rig.calls()) == 1


def test_anything_unexpected_inside_the_module_is_no_ranking_never_an_exception(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*args, **kwargs):
        raise ValueError("secret detail")

    monkeypatch.setattr(picker, "_ask", boom)
    got = picker.rank_files(rig.repo, "q", None, FILES)
    assert got.reason == "unexpected ValueError" and "secret detail" not in got.reason


def test_the_ranking_object_has_the_same_keys_with_or_without_a_ranking() -> None:
    assert picker.none("x").info().keys() == picker.Ranking(paths=("a",)).info().keys()
    assert picker.none("no query").info() == {
        "name": "none",
        "version": "",
        "mode": "",
        "ranked": 0,
        "without_vectors": 0,
        "reason": "no query",
        "quota": [],
    }
