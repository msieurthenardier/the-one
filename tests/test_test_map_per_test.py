"""The per-test usage recording and store (Mission 39 / Flight 2 / Leg 1). No browser.

Covers the recorder's per-test grain (keys, scope stack, take-time keys, outcomes, marks, the
grain header), the real pytest plugin path (a scratch pytest run with the hooks registered, and
inert without the env), the in-scope AST rule, the baseline node ids and the store builder.
"""

from __future__ import annotations

import gzip
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote

import coverage
import pytest
from browser import _test_map_recording as rec

from scripts.test_map import baseline, build, grain, per_test, spawners

REPO = Path(__file__).resolve().parent.parent
FILE = "tests/browser/test_flow_x.py"
FKEY = quote(FILE, safe="")


@pytest.fixture
def raw(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "raw"
    monkeypatch.setenv(rec.RAW_ENV, str(root))
    monkeypatch.setenv(rec.GRAIN_ENV, "test")
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    return root


def _kinds(root: Path, key: str) -> list[str]:
    return sorted(
        json.loads(p.read_text())["kind"]
        for p in (root / "marks" / key).glob("*.json")
        if p.name != rec.NODE_FILE
    )


# ── keys ───────────────────────────────────────────────────────────────────


def test_node_key_is_a_hash_in_its_own_namespace() -> None:
    long_id = f"{FILE}::test_a[" + "p" * 300 + "]"
    key = rec.node_key(long_id)
    assert len(key) == 18 and key.startswith("t-")
    assert key != rec.file_key(long_id) and rec.node_key(long_id) == key
    assert rec.node_key(long_id + "x") != key
    assert len(quote(long_id, safe="")) > 255  # the per-file style key would not fit a name


def test_item_setup_writes_node_json_for_a_300_char_id(raw: Path) -> None:
    nodeid = f"{FILE}::TestK::test_a[" + "p" * 300 + "]"
    rec.on_item_setup(SimpleNamespace(nodeid=nodeid, fixturenames=["b", "a"]))
    node = json.loads((raw / "marks" / rec.node_key(nodeid) / rec.NODE_FILE).read_text())
    assert node == {"nodeid": nodeid, "file": FILE, "fixtures": ["a", "b"]}


def test_current_nodeid_strips_the_phase_suffix_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    assert rec.current_nodeid() is None
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{FILE}::t[a (b)] (setup)")
    assert rec.current_nodeid() == f"{FILE}::t[a (b)]"
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{FILE}::t (call)")
    assert rec.current_nodeid() == f"{FILE}::t"


def test_key_is_the_test_in_per_test_grain_and_the_file_otherwise(
    raw: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{FILE}::t (call)")
    assert rec._key() == rec.node_key(f"{FILE}::t")
    monkeypatch.setenv(rec.GRAIN_ENV, "file")
    assert rec._key() == FKEY == rec.file_key()
    monkeypatch.delenv(rec.GRAIN_ENV)
    assert not rec.per_test() and rec._key() == FKEY


# ── the scope stack ────────────────────────────────────────────────────────


def test_empty_stack_is_function_scope_keyed_to_the_test(
    raw: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{FILE}::t (call)")  # a restart in a test body
    cmd, _env = rec.wrap_server(["python", "-m", "uvicorn"], {})
    data = Path(cmd[5].removeprefix("--data-file="))
    assert data.parent == raw / "py" / rec.node_key(f"{FILE}::t")
    assert not (raw / "marks" / FKEY).exists()


def test_function_scoped_fixture_keys_the_server_to_the_test(
    raw: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{FILE}::t (setup)")
    with rec.fixture_scope("function", "app_clean"):
        cmd, _ = rec.wrap_server(["python"], {})
    assert Path(cmd[5].removeprefix("--data-file=")).parent.name == rec.node_key(f"{FILE}::t")


def test_module_scoped_spawn_is_keyed_by_file_with_a_shared_server_mark(
    raw: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{FILE}::t (setup)")
    with rec.fixture_scope("module", "app_clean_module"):
        cmd, _ = rec.wrap_server(["python"], {})
    assert Path(cmd[5].removeprefix("--data-file=")).parent == raw / "py" / FKEY
    marks = list((raw / "marks" / FKEY).glob("shared-server-*.json"))
    assert [json.loads(m.read_text())["fixture"] for m in marks] == ["app_clean_module"]


def test_scopes_nest_and_pop(raw: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{FILE}::t (setup)")
    with rec.fixture_scope("function", "outer"):
        with rec.fixture_scope("module", "inner"):  # getfixturevalue of a module fixture
            assert rec._spawn_key() == FKEY
        assert rec._spawn_key() == rec.node_key(f"{FILE}::t")
    assert rec._scopes == []


def test_the_fixture_setup_hook_pushes_the_scope_and_pops_it(raw: Path) -> None:
    plugin = rec.PerTestPlugin()
    gen = plugin.pytest_fixture_setup(SimpleNamespace(scope="session", argname="shared"), None)
    next(gen)
    assert rec._scopes == [("session", "shared")]
    with pytest.raises(StopIteration):
        gen.send(None)
    assert rec._scopes == []


# ── take-time keys ─────────────────────────────────────────────────────────


class _Cdp:
    def __init__(self, *results: list[dict[str, Any]]) -> None:
        self.results = list(results)

    def send(self, method: str) -> dict[str, Any]:
        assert method == "Profiler.takePreciseCoverage"
        return {"result": self.results.pop(0)}


def _script(count: int) -> list[dict[str, Any]]:
    return [
        {
            "scriptId": "1",
            "url": "http://127.0.0.1:9/static/js/m.js",
            "functions": [
                {
                    "functionName": "f",
                    "ranges": [{"startOffset": 0, "endOffset": 5, "count": count}],
                }
            ],
        }
    ]


def _page(cdp: _Cdp, key: str) -> rec._PageState:
    page = SimpleNamespace(context=SimpleNamespace(browser=None))
    state = rec._PageState(page, cdp, key)
    rec._pages[id(page)] = state
    return state


@pytest.fixture(autouse=True)
def _clean_pages():
    yield
    rec._pages.clear()
    rec._webkit_pages.clear()


def test_logfinish_take_uses_the_hook_nodeid_when_the_env_var_is_unset(
    raw: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)  # pytest sets it for this phase
    assert os.environ.get("PYTEST_CURRENT_TEST") is None
    _page(_Cdp(_script(1)), key="stale-key")
    rec.on_test_finish(f"{FILE}::t_one")
    key = rec.node_key(f"{FILE}::t_one")
    assert len(list((raw / "js" / key).glob("*.json"))) == 1
    assert not (raw / "js" / rec.UNATTRIBUTED).exists()
    assert not (raw / "js" / "stale-key").exists()
    assert "chromium" in _kinds(raw, key)


def test_page_coverage_splits_across_two_tests_on_one_page(
    raw: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    state = _page(_Cdp(_script(3), _script(0)), key="ignored")
    rec.on_test_finish(f"{FILE}::t_one")
    rec.on_test_finish(f"{FILE}::t_two")
    assert id(state.page) in rec._pages  # the page stays live between tests
    one = json.loads(next((raw / "js" / rec.node_key(f"{FILE}::t_one")).glob("*.json")).read_text())
    two = json.loads(next((raw / "js" / rec.node_key(f"{FILE}::t_two")).glob("*.json")).read_text())
    assert one["scripts"][0]["functions"][0][3] == 3
    assert two["scripts"][0]["functions"][0][3] == 0


def test_a_take_inside_a_phase_resolves_the_key_at_take_time(
    raw: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state = _page(_Cdp(_script(1)), key="made-in-another-test")
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{FILE}::t_later (teardown)")
    rec._take(state)
    assert (raw / "js" / rec.node_key(f"{FILE}::t_later")).is_dir()


def test_per_file_take_keeps_the_page_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(rec.RAW_ENV, str(tmp_path))
    monkeypatch.delenv(rec.GRAIN_ENV, raising=False)
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{FILE}::t_later (call)")
    state = _page(_Cdp(_script(1)), key="the-file-key")
    rec._take(state)
    rec.on_test_finish(f"{FILE}::t_later")  # a no-op in the per-file grain
    assert [p.name for p in (tmp_path / "js").iterdir()] == ["the-file-key"]


# ── outcomes and marks ─────────────────────────────────────────────────────


def _report(nodeid: str, when: str, outcome: str, **extra: Any) -> SimpleNamespace:
    return SimpleNamespace(nodeid=nodeid, when=when, outcome=outcome, **extra)


def _outcome(raw: Path, nodeid: str) -> tuple[str, dict[str, str]]:
    _kinds_, records = per_test._marks_of(raw, rec.node_key(nodeid))
    return per_test.outcome_of(records)


def test_logreport_writes_an_outcome_per_phase(raw: Path) -> None:
    nid = f"{FILE}::t"
    for when, outcome in (("setup", "passed"), ("call", "passed"), ("teardown", "passed")):
        rec.on_report(_report(nid, when, outcome))
    assert _outcome(raw, nid) == (
        "passed",
        {"setup": "passed", "call": "passed", "teardown": "passed"},
    )


@pytest.mark.parametrize(
    ("reports", "expected"),
    [
        ([("setup", "passed"), ("call", "failed"), ("teardown", "passed")], "failed"),
        ([("setup", "failed")], "error"),
        ([("setup", "passed"), ("call", "passed"), ("teardown", "failed")], "error"),
        ([("setup", "skipped")], "skipped"),
        ([("setup", "passed"), ("call", "skipped")], "skipped"),
        ([("setup", "passed")], "no-call"),
    ],
)
def test_outcome_flags_failed_error_skipped_and_killed(
    raw: Path, reports: list[tuple[str, str]], expected: str
) -> None:
    nid = f"{FILE}::t"
    for when, outcome in reports:
        rec.on_report(_report(nid, when, outcome))
    assert _outcome(raw, nid)[0] == expected


def test_xfail_and_xpass_are_told_apart(raw: Path) -> None:
    rec.on_report(_report(f"{FILE}::a", "call", "skipped", wasxfail="why"))
    rec.on_report(_report(f"{FILE}::b", "call", "passed", wasxfail="why"))
    assert _outcome(raw, f"{FILE}::a")[0] == "xfailed"
    assert _outcome(raw, f"{FILE}::b")[0] == "xpassed"


def test_per_test_marks_and_per_file_marks_land_under_their_own_keys(
    raw: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYTEST_CURRENT_TEST", f"{FILE}::t (call)")
    rec.mark("popup")
    rec.mark("incomplete", key=FKEY, reason="killed shared server")
    rec.mark("webkit", nodeid=f"{FILE}::other")
    assert _kinds(raw, rec.node_key(f"{FILE}::t")) == ["popup"]
    assert _kinds(raw, FKEY) == ["incomplete"]
    assert _kinds(raw, rec.node_key(f"{FILE}::other")) == ["webkit"]


def test_a_live_webkit_page_marks_each_test_it_serves(raw: Path) -> None:
    page = SimpleNamespace(is_closed=lambda: False)
    rec._webkit_pages[id(page)] = page
    rec.on_test_finish(f"{FILE}::a")
    rec.on_test_finish(f"{FILE}::b")
    assert _kinds(raw, rec.node_key(f"{FILE}::a")) == ["webkit"]
    assert _kinds(raw, rec.node_key(f"{FILE}::b")) == ["webkit"]
    page.is_closed = lambda: True
    rec.on_test_finish(f"{FILE}::c")
    assert not (raw / "marks" / rec.node_key(f"{FILE}::c")).exists()


# ── the grain header ───────────────────────────────────────────────────────


def test_configure_registers_the_plugin_and_writes_the_grain_only_per_test(
    raw: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registered: list[Any] = []
    config = SimpleNamespace(
        pluginmanager=SimpleNamespace(register=lambda p, n: registered.append(n))
    )
    rec.configure(config)
    assert registered == ["the-one-test-map-per-test"]
    assert json.loads((raw / rec.GRAIN_FILE).read_text()) == {"grain": "test"}
    assert grain.read_grain(raw) == "test"
    monkeypatch.delenv(rec.GRAIN_ENV)
    registered.clear()
    rec.configure(config)
    assert registered == []


def test_each_builder_refuses_the_other_grain(tmp_path: Path) -> None:
    per_test_raw, per_file_raw = tmp_path / "a", tmp_path / "b"
    per_test_raw.mkdir()
    per_file_raw.mkdir()
    (per_test_raw / grain.GRAIN_FILE).write_text(json.dumps({"grain": "test"}))
    with pytest.raises(grain.GrainError, match="test-grain"):
        build.build_map(per_test_raw, REPO, commit="x")
    with pytest.raises(grain.GrainError, match="file-grain"):
        per_test.build_per_test(
            per_file_raw, REPO, tmp_path / "o.gz", commit="x", lane_of={}, in_scope=[], excluded={}
        )
    assert not (tmp_path / "o.gz").exists()


# ── per-file mode unchanged, the plugin path real ──────────────────────────

CONFTEST = """
import sys
sys.path.insert(0, {tests!r})
from browser import _test_map_recording as rec

def pytest_configure(config):
    rec.configure(config)
"""

SCRATCH_TEST = """
import pytest
from browser import _test_map_recording as rec

@pytest.fixture(scope="module")
def shared():
    return rec.wrap_server(["python", "-m", "uvicorn"], {{}})[0]

@pytest.fixture
def own():
    return rec.wrap_server(["python", "-m", "uvicorn"], {{}})[0]

def test_shared(shared):
    assert shared[1] == "-m"

def test_own(own):
    assert own[1] == "-m"

@pytest.mark.skip(reason="x")
def test_skipped():
    pass
"""


def _scratch_run(tmp_path: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    proj = tmp_path / "proj"
    proj.mkdir(exist_ok=True)
    (proj / "conftest.py").write_text(CONFTEST.format(tests=str(REPO / "tests")))
    (proj / "test_scratch.py").write_text(SCRATCH_TEST.format())
    base = {k: v for k, v in os.environ.items() if not k.startswith("THE_ONE_TEST_MAP")}
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "-o",
            "addopts=",
            "-p",
            "no:playwright",
            "test_scratch.py",
        ],
        cwd=proj,
        env={**base, **env},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_the_hooks_work_through_a_real_pytest_run(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    done = _scratch_run(tmp_path, {rec.RAW_ENV: str(raw), rec.GRAIN_ENV: "test"})
    assert "2 passed, 1 skipped" in done.stdout, done.stdout + done.stderr
    nodes = {
        json.loads(p.read_text())["nodeid"]: p.parent.name
        for p in (raw / "marks").glob("t-*/node.json")
    }
    assert sorted(nodes) == [
        "test_scratch.py::test_own",
        "test_scratch.py::test_shared",
        "test_scratch.py::test_skipped",
    ]
    assert (raw / grain.GRAIN_FILE).is_file()
    own_key = nodes["test_scratch.py::test_own"]
    assert (raw / "py" / own_key).is_dir()  # a function-scoped spawn: the test's key
    assert not (raw / "py" / nodes["test_scratch.py::test_shared"]).exists()
    file_key = quote("test_scratch.py", safe="")
    assert (raw / "py" / file_key).is_dir()  # the module-scoped spawn: the file's key
    assert _kinds(raw, file_key) == ["shared-server"]
    fixtures = json.loads(
        (raw / "marks" / nodes["test_scratch.py::test_shared"] / "node.json").read_text()
    )["fixtures"]
    assert "shared" in fixtures
    _k, records = per_test._marks_of(raw, nodes["test_scratch.py::test_skipped"])
    assert per_test.outcome_of(records)[0] == "skipped"


def test_the_hooks_are_inert_without_the_env(tmp_path: Path) -> None:
    done = _scratch_run(tmp_path, {})
    assert "2 passed, 1 skipped" in done.stdout, done.stdout + done.stderr
    assert not list(tmp_path.glob("raw*"))


def test_per_file_grain_run_records_no_per_test_keys(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    done = _scratch_run(tmp_path, {rec.RAW_ENV: str(raw)})
    assert "2 passed, 1 skipped" in done.stdout, done.stdout + done.stderr
    assert not (raw / grain.GRAIN_FILE).exists()
    assert not list((raw / "marks").glob("t-*"))
    keys = {p.name for p in (raw / "py").iterdir()}
    assert keys == {quote("test_scratch.py", safe="")}  # every spawn under the file's key


# ── the in-scope rule ──────────────────────────────────────────────────────


def _derive(tmp_path: Path, files: dict[str, str]) -> tuple[list[str], dict[str, str]]:
    base = tmp_path / "tests" / "browser"
    base.mkdir(parents=True)
    for name, text in files.items():
        (base / name).write_text(textwrap.dedent(text))
    return spawners.derive(tmp_path)


def test_in_scope_is_derived_from_spawner_fixtures(tmp_path: Path) -> None:
    inside, excluded = _derive(
        tmp_path,
        {
            "conftest.py": """
                import pytest
                def _spawn_app(p): ...
                @pytest.fixture
                def app_clean(tmp_path): return _spawn_app(tmp_path)
                @pytest.fixture
                def app_x(app_clean): return app_clean
                @pytest.fixture
                def page(browser): ...
            """,
            "test_a.py": "def test_a(app_clean, page): ...\n",
            "test_b.py": "def test_b(page): ...\n",
            "test_c.py": "def test_c(local):\n    pass\n"
            "import pytest\n@pytest.fixture\ndef local(app_x): ...\n",
            "test_d.py": "from b import _spawn_app\ndef test_d(tmp_path): _spawn_app(tmp_path)\n",
            "test_e.py": "import pytest\n@pytest.mark.usefixtures('app_clean')\ndef test_e(): 1\n",
            "test_f.py": "def test_f(request):\n    request.getfixturevalue('app_x')\n",
            "test_g.py": "def helper(app_clean): ...\ndef test_g(page): helper(1)\n",
        },
    )
    assert inside == [f"tests/browser/test_{c}.py" for c in "acdef"]
    assert sorted(excluded) == ["tests/browser/test_b.py", "tests/browser/test_g.py"]


# ── the baseline ───────────────────────────────────────────────────────────


def test_baseline_node_ids_for_plain_class_and_parametrized_tests(tmp_path: Path) -> None:
    repo = tmp_path
    (repo / "tests" / "browser").mkdir(parents=True)
    (repo / "tests" / "browser" / "test_flow_x.py").write_text("")
    junit = tmp_path / "junit"
    junit.mkdir()
    (junit / "lane.xml").write_text(
        "<testsuites><testsuite>"
        '<testcase classname="tests.browser.test_flow_x" name="test_plain" time="1.5"/>'
        '<testcase classname="tests.browser.test_flow_x.TestK" name="test_in_class" time="2"/>'
        '<testcase classname="tests.browser.test_flow_x" name="test_p[webkit-a b]" time="0.25"/>'
        '<testcase classname="tests.browser.test_gone" name="test_z" time="9"/>'
        "</testsuite></testsuites>"
    )
    rows = baseline.rows_from_junit(junit, repo, {"tests/browser/test_flow_x.py": "chats"})
    assert [(r["id"], r["lane"], r["seconds"]) for r in rows] == [
        ("tests/browser/test_flow_x.py::test_plain", "chats", 1.5),
        ("tests/browser/test_flow_x.py::TestK::test_in_class", "chats", 2.0),
        ("tests/browser/test_flow_x.py::test_p[webkit-a b]", "chats", 0.25),
    ]
    assert baseline.sums({"rows": rows})["lane"] == {"chats": (3, 3.8)}


# ── the store builder ──────────────────────────────────────────────────────


def _cov(path: Path, lines: dict[str, list[int]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = coverage.CoverageData(basename=str(path))
    data.add_lines(lines)
    data.write()


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    (repo / "the_one").mkdir(parents=True)
    (repo / "the_one" / "a.py").write_text("\n".join(f"x{i} = 1" for i in range(1, 41)) + "\n")
    js = repo / "the_one/interfaces/web/static/js"
    js.mkdir(parents=True)
    (js / "m.js").write_text("function a() {\n}\nfunction b() {\n}\n")
    (repo / "tests" / "browser").mkdir(parents=True)
    (repo / "tests" / "browser" / "test_flow_x.py").write_text("")
    return repo


def _add_test(
    raw: Path,
    name: str,
    lines: list[int],
    *,
    outcome: str = "passed",
    fixtures: tuple[str, ...] = (),
    js: bool = True,
    marks: tuple[str, ...] = (),
) -> str:
    nodeid = f"tests/browser/test_flow_x.py::{name}"
    key = rec.node_key(nodeid)
    (raw / "marks" / key).mkdir(parents=True, exist_ok=True)
    (raw / "marks" / key / "node.json").write_text(
        json.dumps({"nodeid": nodeid, "file": FILE, "fixtures": list(fixtures)})
    )
    for when in ("setup", "call", "teardown"):
        o = outcome if when == "call" else "passed"
        (raw / "marks" / key / f"outcome-{when}.json").write_text(
            json.dumps({"kind": "outcome", "phase": when, "outcome": o})
        )
    for m in marks:
        (raw / "marks" / key / f"{m}-1.json").write_text("{}")
    if lines:
        _cov(raw / "py" / key / "server-1.cov", {"the_one/a.py": lines})
    if js:
        (raw / "js" / key).mkdir(parents=True, exist_ok=True)
        (raw / "js" / key / "1.json").write_text(
            json.dumps(
                {
                    "scripts": [
                        {
                            "url": "http://127.0.0.1:9/static/js/m.js",
                            "parsed_url": "",
                            "functions": [["a", 0, 17, 1], ["b", 17, 34, int(name == "t_b")]],
                        }
                    ]
                }
            )
        )
    return nodeid


def _store(tmp_path: Path, raw: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]], dict]:
    repo = _repo(tmp_path)
    (raw / grain.GRAIN_FILE).write_text(json.dumps({"grain": "test"}))
    out = tmp_path / "store.json.gz"
    stats = per_test.build_per_test(
        raw, repo, out, commit="c", lane_of={FILE: "chats"}, in_scope=[FILE], excluded={}
    )
    header = per_test.read_header(out)
    tests = {t["id"].split("::")[-1]: t for t in per_test.iter_tests(out)}
    return header, tests, stats


def test_store_floor_drops_ids_90_percent_of_tests_ran_and_ignores_shared_and_failed(
    tmp_path: Path,
) -> None:
    raw = tmp_path / "raw"
    for i in range(1, 10):  # nine passing tests share lines 1-5; each adds its own line
        _add_test(raw, f"t{i}", [1, 2, 3, 4, 5, 10 + i])
    _add_test(raw, "t_b", [1, 2, 3, 4, 5, 30])
    # a failed test and a shared-server test run line 40 and never count toward the floor
    _add_test(raw, "t_fail", [40], outcome="failed")
    _add_test(raw, "t_shared", [40], fixtures=("shared",))
    (raw / "marks" / FKEY).mkdir(parents=True)
    (raw / "marks" / FKEY / "shared-server-1.json").write_text(
        json.dumps({"kind": "shared-server", "fixture": "shared"})
    )
    header, tests, stats = _store(tmp_path, raw)
    base = header["py_base"][header["py_files"].index("the_one/a.py")]
    floor = per_test.from_flat_ranges(header["floor"]["py"])
    assert floor == {base + n for n in range(1, 6)}  # 10 of 10 eligible tests ran lines 1-5
    assert per_test.from_flat_ranges(tests["t1"]["py"]) == {base + 11}
    assert tests["t1"]["pyn"] == 6  # the raw count survives the floor
    assert tests["t_fail"]["out"] == "failed" and tests["t_fail"]["py"] == [base + 40] * 2
    assert tests["t_shared"]["shared"] is True and tests["t_shared"]["py"] == []
    assert stats["shared_server"] == 1 and stats["eligible"]["py"] == 10
    assert stats["not_passed"] == ["tests/browser/test_flow_x.py::t_fail"]


def test_store_js_ids_are_interned_and_zero_count_functions_dropped(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    _add_test(raw, "t1", [1])
    _add_test(raw, "t_b", [1])
    header, tests, _ = _store(tmp_path, raw)
    spans = {tuple(s) for s in header["js_ids"]}
    assert ("the_one/interfaces/web/static/js/m.js", 1, 2) in spans
    # function ``b`` ran in only one of two tests; ``a`` ran in both (the floor)
    assert tests["t1"]["jsn"] == 1 and tests["t_b"]["jsn"] == 2
    assert tests["t_b"]["js"] != [] and tests["t1"]["js"] == []


def test_a_file_level_incomplete_mark_flags_every_test_in_the_file(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    _add_test(raw, "t1", [1])
    _add_test(raw, "t2", [1], marks=("popup",))
    (raw / "marks" / FKEY).mkdir(parents=True)
    (raw / "marks" / FKEY / "incomplete-1.json").write_text("{}")
    _header, tests, stats = _store(tmp_path, raw)
    assert "incomplete" in tests["t1"]["marks"] and "incomplete" in tests["t2"]["marks"]
    assert "popup" in tests["t2"]["marks"] and "popup" not in tests["t1"]["marks"]
    assert len(stats["incomplete"]) == 2


def test_the_store_is_gzip_json_lines_with_a_header_first(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    _add_test(raw, "t1", [1])
    _store(tmp_path, raw)
    with gzip.open(tmp_path / "store.json.gz", "rt") as fh:
        lines = fh.read().splitlines()
    assert json.loads(lines[0])["kind"] == "per-test" and len(lines) == 2


def test_base_id_drops_only_the_last_segments_parameters() -> None:
    assert per_test.base_id("a.py::TestK::test_x[p::q-1]") == "a.py::TestK::test_x"
    assert per_test.base_id("a.py::test_x") == "a.py::test_x"
    assert per_test.to_flat_ranges([3, 1, 2, 7]) == [1, 3, 7, 7]
    assert per_test.from_flat_ranges([1, 3, 7, 7]) == {1, 2, 3, 7}
