"""Unit tests for the test usage map (Mission 39 / Flight 1 / Leg 1): the recording switch,
script identity, the builder, the clean-tree rule and replace-on-pass. No browser."""

from __future__ import annotations

import configparser
import gzip
import json
import os
import subprocess
import sys
from pathlib import Path

import coverage
import pytest
from browser import _test_map_recording as rec

from scripts.test_map import __main__ as cli
from scripts.test_map import build, store, tree_check
from scripts.test_map.identity import LineIndex, normalise_python_path, resolve_script
from scripts.test_map.static_js import function_ranges

REPO = Path(__file__).resolve().parent.parent
TEST_FILE = "tests/browser/test_flow_x.py"
KEY = "tests%2Fbrowser%2Ftest_flow_x.py"
STATIC = "the_one/interfaces/web/static"


# ── recording off by default ───────────────────────────────────────────────


def test_unset_env_spawn_command_is_the_original(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(rec.RAW_ENV, raising=False)
    cmd = rec.server_command(51234)
    assert cmd == [
        sys.executable,
        "-m",
        "uvicorn",
        "the_one.interfaces.web.app:app",
        "--host",
        "127.0.0.1",
        "--port",
        "51234",
        "--log-level",
        "warning",
    ]
    env = {"A": "1"}
    out_cmd, out_env = rec.wrap_server(cmd, env)
    assert out_cmd is cmd and out_env is env
    assert not rec.enabled()


def test_off_does_not_import_coverage_or_open_cdp() -> None:
    code = (
        "import sys; from browser import _test_map_recording as r; r.configure(); "
        "r.on_test_start('tests/browser/test_a.py::t'); r.finish(); r.note_killed(); "
        "assert 'coverage' not in sys.modules; assert not r._installed; assert not r._pages"
    )
    env = {k: v for k, v in os.environ.items() if k != rec.RAW_ENV}
    env["PYTHONPATH"] = str(REPO / "tests")
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=REPO, env=env, capture_output=True, text=True
    )
    assert done.returncode == 0, done.stderr


def test_conftest_wiring_is_behind_the_recording_module() -> None:
    # The spawn code moved from conftest.py to _app_spawn.py (M39 F3 L2).
    browser = REPO / "tests" / "browser"
    spawn_src = (browser / "_app_spawn.py").read_text()
    assert "recording.wrap_server(recording.server_command(port), env)" in spawn_src
    for name in ("conftest.py", "_app_spawn.py"):
        assert "import coverage" not in (browser / name).read_text()


# ── recording on ───────────────────────────────────────────────────────────


def test_wrap_server_runs_under_coverage_with_sysmon(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(rec.RAW_ENV, str(tmp_path))
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{TEST_FILE}::test_a (setup)")
    base = rec.server_command(51234)
    cmd, env = rec.wrap_server(base, {"A": "1"})
    assert cmd[:4] == [sys.executable, "-m", "coverage", "run"]
    assert cmd[4] == f"--rcfile={rec.RC_FILE}"
    data_file = Path(cmd[5].removeprefix("--data-file="))
    assert data_file.parent == tmp_path / "py" / KEY
    assert data_file.name.startswith("server-") and data_file.suffix == ".cov"
    assert cmd[6:] == base[1:]
    assert env == {"A": "1", "COVERAGE_CORE": "sysmon"}


def test_recording_rc_has_sigterm_and_source() -> None:
    parser = configparser.ConfigParser()
    parser.read(rec.RC_FILE)
    assert parser["run"].getboolean("sigterm") is True
    assert parser["run"]["source"] == "the_one"


def test_file_key_from_current_test(monkeypatch: pytest.MonkeyPatch) -> None:
    assert rec.file_key(f"{TEST_FILE}::test_a[x] (call)") == KEY
    assert rec.file_key(TEST_FILE) == KEY
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    assert rec.file_key() == rec.UNATTRIBUTED
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{TEST_FILE}::t (teardown)")
    assert rec.file_key() == KEY


def test_note_killed_marks_the_file_incomplete(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(rec.RAW_ENV, str(tmp_path))
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{TEST_FILE}::t (teardown)")
    rec.note_killed()
    assert [p.name.split("-")[0] for p in (tmp_path / "marks" / KEY).glob("*.json")] == [
        "incomplete"
    ]


# ── script identity and offsets ────────────────────────────────────────────


def test_resolve_script_strips_the_query() -> None:
    url = "http://127.0.0.1:8490/static/js/app.js?v=abc123"
    assert resolve_script(url) == f"{STATIC}/js/app.js"
    assert resolve_script("http://localhost:1/static/js/ui/core.js") == f"{STATIC}/js/ui/core.js"


def test_resolve_script_normalises_worktree_paths() -> None:
    wt = f"/home/u/projects/the-one/.worktrees/flight-2/{STATIC}/js/ui/button.js"
    assert resolve_script(wt) == f"{STATIC}/js/ui/button.js"
    assert resolve_script(f"/other/place/{STATIC}/js/icons.js") == f"{STATIC}/js/icons.js"


@pytest.mark.parametrize(
    "url",
    ["", "about:blank", "chrome-extension://abc/x.js", "http://example.com/static/js/a.js",
     "http://127.0.0.1:1/", "http://127.0.0.1:1/static/", "/tmp/inline.js", "evaluate.js"],
)  # fmt: skip
def test_resolve_script_drops_everything_else(url: str) -> None:
    assert resolve_script(url) is None


def test_normalise_python_path() -> None:
    assert normalise_python_path("the_one/a/b.py") == "the_one/a/b.py"
    assert normalise_python_path("/wt/the-one/the_one/a/b.py") == "the_one/a/b.py"
    assert normalise_python_path("/usr/lib/python3.12/os.py") is None


def test_line_index_counts_utf16_units() -> None:
    # "é" is 1 unit, "😀" is 2 units (a surrogate pair); one unit each in V8 offsets.
    text = "// é 😀 ü\nfunction f() {\n  return 1;\n}\n"
    idx = LineIndex(text)
    start = text.index("function")
    utf16_start = len(text[:start].encode("utf-16-le")) // 2
    assert utf16_start == start + 1  # the emoji adds one extra unit
    assert idx.line_of(utf16_start) == 2
    assert idx.line_of(utf16_start - 1) == 1
    end = len(text[: text.index("}") + 1].encode("utf-16-le")) // 2
    assert idx.end_line(end) == 4
    assert idx.line_of(10**6) == idx.line_count


def test_static_ranges_include_functions_inside_never_run_ones() -> None:
    src = "// é 😀\nfunction outer() {\n  function inner() { return 1; }\n  return () => 2;\n}\n"
    ranges = function_ranges(src.encode("utf-8"))
    idx = LineIndex(src)
    lines = sorted((idx.line_of(s), idx.end_line(e)) for s, e in ranges)
    assert lines == [(2, 5), (3, 3), (4, 4)]


# ── the builder ────────────────────────────────────────────────────────────


JS_SRC = (
    "// é 😀\nvar a = 1;\nfunction used() {\n  return 1;\n}\n"
    "function never() {\n  function inner() {}\n}\n"
)


def _cov(path: Path, lines: dict[str, list[int]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = coverage.CoverageData(basename=str(path))
    data.add_lines(lines)
    data.write()


def _utf16(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "the_one" / "sub").mkdir(parents=True)
    (repo / "the_one" / "a.py").write_text("x = 1\n")
    (repo / "the_one" / "sub" / "b.py").write_text("y = 1\n")
    (repo / "the_one" / "unused.py").write_text("z = 1\n")
    js = repo / STATIC / "js"
    js.mkdir(parents=True)
    (js / "m.js").write_text(JS_SRC, encoding="utf-8")
    (js / "other.js").write_text("function o() {}\n")
    (repo / "tests" / "browser").mkdir(parents=True)
    (repo / "tests" / "browser" / "test_flow_x.py").write_text("")
    (repo / "tests" / "browser" / "test_flow_y.py").write_text("")
    return repo


def _make_raw(tmp_path: Path) -> Path:
    raw = tmp_path / "raw"
    # test file x: server + pytest data merge; absolute path from another worktree.
    _cov(
        raw / "py" / KEY / "server-1.cov",
        {"/wt/the_one/a.py": [1, 2, 3], "/wt/the_one/sub/b.py": [1]},
    )
    _cov(raw / "py" / KEY / "pytest-1.cov", {"the_one/a.py": [3, 4, 9]})
    _cov(raw / "py" / "tests%2Fbrowser%2Ftest_flow_y.py" / "server-2.cov", {"the_one/a.py": [1]})
    _cov(raw / "py" / "__unattributed__" / "server-3.cov", {"the_one/a.py": [1]})
    used = JS_SRC.index("function used")
    used_end = JS_SRC.index("}\n", used) + 1
    rec_x = {
        "scripts": [
            {
                "url": f"/wt/{STATIC}/js/m.js",
                "parsed_url": "",
                "functions": [
                    ["", 0, _utf16(JS_SRC) + 40, 1],
                    ["used", _utf16(JS_SRC[:used]), _utf16(JS_SRC[:used_end]), 2],
                ],
            },
            {"url": "http://127.0.0.1:9/static/js/other.js?v=1", "parsed_url": "", "functions": []},
            {"url": "about:blank", "parsed_url": "", "functions": []},
        ]
    }
    (raw / "js" / KEY).mkdir(parents=True)
    (raw / "js" / KEY / "1.json").write_text(json.dumps(rec_x))
    (raw / "js" / "__unattributed__").mkdir(parents=True)
    (raw / "js" / "__unattributed__" / "1.json").write_text(json.dumps({"scripts": []}))
    for kind, key in [
        ("incomplete", KEY),
        ("popup", KEY),
        ("webkit", "tests%2Fbrowser%2Ftest_flow_y.py"),
    ]:
        (raw / "marks" / key).mkdir(parents=True, exist_ok=True)
        (raw / "marks" / key / f"{kind}-1.json").write_text("{}")
    (raw / "junit").mkdir()
    (raw / "junit" / "lane.xml").write_text(
        "<testsuites><testsuite>"
        '<testcase classname="tests.browser.test_flow_x" name="a" time="1.5"/>'
        '<testcase classname="tests.browser.test_flow_x" name="b" time="2.0"/>'
        '<testcase classname="tests.browser.test_flow_y.TestK" name="c" time="0.25"/>'
        "</testsuite></testsuites>"
    )
    return raw


def test_build_map_fields(tmp_path: Path) -> None:
    repo, raw = _make_repo(tmp_path), _make_raw(tmp_path)
    data = build.build_map(raw, repo, commit="abc123", harness_dirty=["tests/x.py"])

    assert data["schema"] == 1
    assert data["coverage_version"] == coverage.__version__
    assert data["coverage_core"] == "sysmon"
    assert data["commit"] == "abc123"
    assert data["harness_dirty"] == ["tests/x.py"]
    assert data["tests"] == [TEST_FILE, "tests/browser/test_flow_y.py"]
    # every measured file, including one no test ran
    assert data["python_files"] == ["the_one/a.py", "the_one/sub/b.py", "the_one/unused.py"]
    assert data["js_files"] == [f"{STATIC}/js/m.js", f"{STATIC}/js/other.js"]
    # lines merged across server and pytest data, as ranges; per test file
    assert data["python"] == {"0": {"0": [[1, 4], [9, 9]], "1": [[1, 1]]}, "1": {"0": [[1, 1]]}}
    assert store.python_lines(data, TEST_FILE) == {
        "the_one/a.py": {1, 2, 3, 4, 9},
        "the_one/sub/b.py": {1},
    }
    # JS: functions never run (and nested in one) are listed with no users
    funcs = {(s, e): ids for s, e, ids in data["js_scripts"][f"{STATIC}/js/m.js"]}
    assert funcs == {(1, 8): [0], (3, 5): [0], (6, 8): [], (7, 7): []}
    assert data["js_scripts"][f"{STATIC}/js/other.js"] == [[1, 1, []]]
    assert store.js_function_users(data, f"{STATIC}/js/m.js")[1] == (3, 5, [TEST_FILE])
    assert data["incomplete"] == [0]
    assert data["not_instrumented"] == [0, 1]  # a popup; only WebKit pages
    assert data["unattributed"] == {"python_files": 1, "js_records": 1, "marks": 0}
    assert data["durations"]["inflated"] is True and data["durations"]["source"] == "recording"
    assert data["durations"]["seconds"] == {"0": 3.5, "1": 0.25}
    assert data["stats"]["js_records_dropped"] == 1  # about:blank
    assert data["stats"]["python_files_used"] == 2
    assert data["stats"]["js_scripts_used"] == 1  # other.js was seen, nothing ran


def test_build_durations_from_a_plain_run(tmp_path: Path) -> None:
    repo, raw = _make_repo(tmp_path), _make_raw(tmp_path)
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "l.xml").write_text(
        "<testsuite>"
        '<testcase classname="tests.browser.test_flow_x" name="a" time="0.5"/>'
        "</testsuite>"
    )
    data = build.build_map(raw, repo, commit="c", durations_dir=plain)
    assert data["durations"]["inflated"] is False and data["durations"]["source"] == "plain"
    assert data["durations"]["seconds"] == {"0": 0.5}


def test_ranges() -> None:
    assert build.to_ranges({5, 1, 2, 3, 9, 10}) == [[1, 3], [5, 5], [9, 10]]
    assert store.expand_ranges([[1, 3], [5, 5]]) == {1, 2, 3, 5}


# ── the map store and replace-on-pass ──────────────────────────────────────


def test_write_map_atomic_replaces_whole_file(tmp_path: Path) -> None:
    path = tmp_path / "s" / store.MAP_NAME
    store.write_map_atomic(path, {"a": 1})
    store.write_map_atomic(path, {"a": 2, "t": "é"})
    assert store.read_map(path) == {"a": 2, "t": "é"}
    assert [p.name for p in path.parent.iterdir()] == [store.MAP_NAME]
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        assert json.load(fh)["a"] == 2


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
    )


def _git_repo(tmp_path: Path) -> Path:
    repo = _make_repo(tmp_path)
    for name in ("pyproject.toml", "Makefile", "uv.lock"):
        (repo / name).write_text("")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "s.sh").write_text("")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    return repo


def test_tracked_change_under_the_one_refuses(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path)
    assert tree_check.check_clean(repo) == ([], [])
    (repo / "the_one" / "a.py").write_text("x = 2\n")
    reasons, harness = tree_check.check_clean(repo)
    assert len(reasons) == 1 and "the_one/a.py" in reasons[0] and harness == []


def test_unmeasured_file_under_the_one_does_not_refuse(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path)
    (repo / "the_one" / "agents.md").write_text("docs are not measured")
    (repo / STATIC / "app.css").write_text("")
    assert tree_check.check_clean(repo)[0] == []
    (repo / STATIC / "js" / "m.js").write_text("// changed\n")
    assert tree_check.check_clean(repo)[0]


def test_untracked_file_under_the_one_refuses(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path)
    (repo / "the_one" / "new.py").write_text("")
    reasons, _ = tree_check.check_clean(repo)
    assert reasons and "the_one/new.py" in reasons[0]


def test_harness_change_passes_and_is_listed(tmp_path: Path) -> None:
    repo = _git_repo(tmp_path)
    (repo / "tests" / "browser" / "test_flow_x.py").write_text("# edit\n")
    (repo / "tests" / "browser" / "new_helper.py").write_text("")
    (repo / "pyproject.toml").write_text("# edit\n")
    (repo / "docs.md").write_text("not harness")
    reasons, harness = tree_check.check_clean(repo)
    assert reasons == []
    assert harness == [
        "pyproject.toml",
        "tests/browser/new_helper.py",
        "tests/browser/test_flow_x.py",
    ]


def test_no_git_checkout_refuses(tmp_path: Path) -> None:
    reasons, _ = tree_check.check_clean(tmp_path)
    assert reasons and "not a git checkout" in reasons[0]


def _run_record(monkeypatch: pytest.MonkeyPatch, repo: Path, returncode: int):
    monkeypatch.setattr(cli, "REPO", repo)
    seen: dict[str, str] = {}

    real_run = subprocess.run

    def fake_run(cmd, **kwargs):
        if cmd[0] == "git":  # tree_check shares the subprocess module: let git through
            return real_run(cmd, **kwargs)
        seen.update(kwargs["env"])
        seen["cmd"] = " ".join(cmd)
        return subprocess.CompletedProcess(cmd, returncode)

    monkeypatch.setattr(cli.subprocess, "run", fake_run)
    rc = cli.main(["record"])
    return rc, seen


def test_record_replaces_the_map_only_on_a_passing_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    repo = _git_repo(tmp_path)
    common = repo / ".git"
    target = store.map_path(common)

    rc, seen = _run_record(monkeypatch, repo, 1)
    assert rc == 1 and not target.exists()
    raws = list(store.store_dir(common).glob("raw-*"))
    assert len(raws) == 1  # kept for debugging
    assert seen["THE_ONE_TEST_MAP_RAW"] == str(raws[0])
    assert seen["cmd"] == "bash scripts/run-tests.sh --parallel 3 --tb=short"

    rc, _ = _run_record(monkeypatch, repo, 0)
    assert rc == 0 and target.is_file()
    assert store.read_map(target)["commit"] == tree_check.head_commit(repo)
    assert len(list(store.store_dir(common).glob("raw-*"))) == 1  # only the failed run's

    old = store.read_map(target)
    (repo / "the_one" / "a.py").write_text("x = 9\n")
    rc, _ = _run_record(monkeypatch, repo, 0)
    assert rc == 1 and store.read_map(target) == old  # refused: the map is untouched
