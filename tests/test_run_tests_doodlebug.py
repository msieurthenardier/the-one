"""The doodlebug results-record hook in ``scripts/run-tests.sh`` (flight DD9).

A fake ``dbug`` (set through ``DBUG``) logs its argv and writes a state file for ``begin``; a fake
pytest (``PYTHON``) logs its argv and writes the junit file. Nothing here calls a real ``dbug``.
Scratch ``TMPDIR`` directories are counted before and after to pin that the hook's temporary
directory never outlives a run. Fake scripts are written with ``Path.write_text`` (the
shell-write rule).
"""

from __future__ import annotations

import os
import signal
import stat
import subprocess
import time
from pathlib import Path

import pytest

from tests._runner_helpers import REPO, SCRIPT, _clean_env

pytestmark = pytest.mark.timeout(240)

FAKE_DBUG = r"""#!/usr/bin/env bash
if [[ "${1:-}" == "--version" ]]; then
  echo "${FAKE_DBUG_VERSION_LINE:-doodlebug 0.2.0}"
  exit 0
fi
printf '%s\n' "$*" >> "${FAKE_DBUG_LOG:?}"
if [[ "$1" == record ]]; then printf '%s\0' "$@" > "${FAKE_DBUG_LOG}.argv"; fi
if [[ "$1" == begin ]]; then
  while [[ $# -gt 0 ]]; do
    if [[ "$1" == --out-state ]]; then printf '{}' > "$2"; fi
    shift
  done
fi
if [[ -n "${FAKE_DBUG_HANG:-}" ]]; then sleep 30; fi
exit "${FAKE_DBUG_RC:-0}"
"""

FAKE_PYTEST = r"""#!/usr/bin/env bash
if [[ "${1:-}" == "-m" && "${2:-}" == "scripts.test_history" ]]; then exit 0; fi
out="${FAKE_OUT:?}"
printf '%s\n' "$@" > "$out/args.$$"
lane="$(basename "${RUN_TESTS_PGID_FILE:-none}" .pgids)"
prev=""
for a in "$@"; do
  path=""
  case "$a" in --junitxml=*|--junit-xml=*) path="${a#*=}" ;; esac
  if [[ "$prev" == "--junitxml" || "$prev" == "--junit-xml" ]]; then path="$a"; fi
  prev="$a"
  if [[ -n "$path" ]]; then
    if [[ "${FAKE_EMPTY_LANE:-}" == "$lane" ]]; then
      : > "$path"
    else
      printf '<testsuites><testsuite tests="1"/></testsuites>\n' > "$path"
    fi
  fi
done
echo "${FAKE_SUMMARY:-1 passed in 0.10s}"
if [[ -n "${FAKE_SLEEP:-}" ]]; then sleep "$FAKE_SLEEP"; fi
exit "${FAKE_RC:-0}"
"""


def _exe(path: Path, text: str) -> Path:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


class Rig:
    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.out = tmp_path / "out"
        self.out.mkdir()
        self.tmpdir = tmp_path / "tmp"
        self.tmpdir.mkdir()
        self.log = tmp_path / "dbug.log"
        self.dbug = _exe(tmp_path / "fake-dbug", FAKE_DBUG)
        self.python = _exe(tmp_path / "fake-python", FAKE_PYTEST)

    def env(self, **extra: str) -> dict[str, str]:
        drop = ("RUN_TESTS_PARENT_PID",)
        drop += ("THE_ONE_FLOOR_CASES", "DOODLEBUG_TIMEOUT", "DOODLEBUG_RUN_LABEL", "CI")
        base = {k: v for k, v in _clean_env().items() if k not in drop}
        return {
            **base,
            "PYTHON": str(self.python),
            "DBUG": str(self.dbug),
            "DOODLEBUG_RECORD": "1",
            "FAKE_OUT": str(self.out),
            "FAKE_DBUG_LOG": str(self.log),
            "TMPDIR": str(self.tmpdir),
            "TEST_LANE_DIR": str(self.root / "lanes"),
            "TEST_TIMEOUT": "60",
            **extra,
        }

    def run(self, *args: str, cwd: Path = REPO, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(SCRIPT), *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=120,
            env=self.env(**env),
        )

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines() if self.log.exists() else []

    def left(self) -> list[str]:
        return sorted(p.name for p in self.tmpdir.iterdir())

    def pytest_args(self) -> list[list[str]]:
        return [f.read_text().splitlines() for f in sorted(self.out.glob("args.*"))]


@pytest.fixture
def rig(tmp_path: Path) -> Rig:
    return Rig(tmp_path / "rig")


def _junits(args: list[str]) -> list[str]:
    found = [a.split("=", 1)[1] for a in args if a.startswith(("--junitxml=", "--junit-xml="))]
    found += [args[i + 1] for i, a in enumerate(args) if a in ("--junitxml", "--junit-xml")]
    return found


def _record(rig: Rig) -> str:
    recs = [c for c in rig.calls() if c.startswith("record ")]
    assert len(recs) == 1, rig.calls()
    return recs[0]


def _begin(rig: Rig) -> str:
    begins = [c for c in rig.calls() if c.startswith("begin ")]
    assert len(begins) == 1, rig.calls()
    return begins[0]


# --- what records --------------------------------------------------------------------------


def test_a_plain_run_begins_then_records_with_its_junit_and_state(rig: Rig) -> None:
    proc = rig.run("tests/test_x.py", "-q", FAKE_RC="1")
    assert proc.returncode == 1
    calls = rig.calls()
    assert calls[0].startswith("begin ") and calls[1].startswith("record ") and len(calls) == 2
    (args,) = rig.pytest_args()
    (junit,) = _junits(args)
    assert f"--junit {junit}" in calls[0]
    state = calls[0].split("--out-state ")[1].split()[0]
    assert calls[1].startswith(f"record {junit} ")
    assert f"--state {state}" in calls[1] and "--label runner" in calls[1]
    assert "--complete" not in calls[1] and "--selection" not in calls[1]
    assert str(Path(junit).parent).startswith(str(rig.tmpdir))
    assert rig.left() == []


def test_the_label_comes_from_doodlebug_run_label(rig: Rig) -> None:
    rig.run("tests/test_x.py", DOODLEBUG_RUN_LABEL="agent:developer")
    assert "--label agent:developer" in _record(rig)


def test_a_lane_run_records_complete_with_its_engines(rig: Rig) -> None:
    proc = rig.run("--lane", "routing")
    assert proc.returncode == 0
    begin, record = _begin(rig), _record(rig)
    (args,) = rig.pytest_args()
    (junit,) = _junits(args)
    assert f"--junit {junit}" in begin and record.startswith(f"record {junit} ")
    assert "--complete" in record and "--selection=--engines=chromium,webkit" in record
    assert rig.left() == []


def test_a_parallel_run_records_once_with_every_lane_junit(rig: Rig) -> None:
    proc = rig.run("--parallel", "3", "--tb=short")
    assert proc.returncode == 0, proc.stderr
    begin, record = _begin(rig), _record(rig)
    lanes = [t for t in begin.split() if t.endswith(".xml")]
    listed = [t for t in record.split() if t.endswith(".xml")]
    assert len(lanes) >= 20 and listed == lanes  # begin --junit and record agree, every lane
    assert "--complete" in record and "--selection=--engines=chromium,webkit" in record
    assert "--state " in record
    assert rig.calls().index(begin) < rig.calls().index(record)
    assert rig.left() == []


def test_a_lane_that_left_no_junit_is_not_listed_and_the_run_is_not_complete(rig: Rig) -> None:
    proc = rig.run("--parallel", "3", FAKE_EMPTY_LANE="shared")
    record = _record(rig)
    lanes = [t for t in _begin(rig).split() if t.endswith(".xml")]
    listed = [t for t in record.split() if t.endswith(".xml")]
    assert len(listed) == len(lanes) - 1 and not any(t.endswith("/shared.xml") for t in listed)
    assert "--complete" not in record
    assert "1 lane(s) left no junit file" in proc.stderr


def test_a_deselecting_lane_log_withholds_complete(rig: Rig) -> None:
    rig.run("--parallel", "3", FAKE_SUMMARY="3 passed, 1 deselected in 0.10s")
    assert "--complete" not in _record(rig)


def test_a_lane_rc_other_than_0_or_1_withholds_complete(rig: Rig) -> None:
    rig.run("--parallel", "3", FAKE_RC="2")
    assert "--complete" not in _record(rig)


def test_a_capped_run_is_never_complete(rig: Rig) -> None:
    sel = rig.root / "capped.txt"
    sel.write_text(
        "# capped\n# engines: chromium,webkit\n# query: q\n# child 1\n"
        "tests/browser/test_flow_picker.py::test_a\n"
    )
    proc = rig.run("--parallel", "3", "--select", str(sel))
    assert proc.returncode == 0, proc.stderr
    record = _record(rig)
    assert "capped-1.xml" in _begin(rig) and "--complete" not in record


def _a_routing_file(rig: Rig) -> str:
    proc = rig.run("--lane", "routing", "--list")
    return proc.stdout.splitlines()[0]


def test_a_capped_selection_is_never_complete(rig: Rig) -> None:
    f = _a_routing_file(rig)
    sel = rig.root / "capped.txt"
    sel.write_text(f"# capped\n# engines: chromium,webkit\n# child 1\n{f}::test_a\n")
    assert rig.run("--parallel", "3", "--select", str(sel)).returncode == 0
    assert "capped-1.xml" in _begin(rig) and "--complete" not in _record(rig)


@pytest.mark.parametrize(
    "extra",
    [
        ["-k", "x"],
        ["-kx"],
        ["-m", "slow"],
        ["--deselect=tests/a.py::t"],
        ["--lf"],
        ["--last-failed"],
        ["--ff"],
        ["--sw"],
        ["--maxfail=1"],
        ["-x"],
        ["-vx"],
        ["--exitfirst"],
        ["tests/browser/test_a.py::test_b"],
    ],
)
def test_deselecting_arguments_withhold_complete(rig: Rig, extra: list[str]) -> None:
    assert rig.run("--lane", "routing", *extra).returncode == 0
    assert "--complete" not in _record(rig)


@pytest.mark.parametrize("addopts", ["-k foo", "-x", "--lf", "--deselect a.py::t", "--maxfail=1"])
def test_pytest_addopts_withholds_complete(rig: Rig, addopts: str) -> None:
    assert rig.run("--lane", "routing", PYTEST_ADDOPTS=addopts).returncode == 0
    assert "--complete" not in _record(rig)
    rig.log.unlink()
    assert rig.run("--parallel", "3", PYTEST_ADDOPTS=addopts).returncode == 0
    assert "--complete" not in _record(rig)


@pytest.mark.parametrize(
    ("env", "needle"),
    [
        ({"THE_ONE_FLOOR_CASES": "1"}, "--selection=--engines=chromium,webkit"),
        ({"THE_ONE_TEST_ENGINES": "chromium"}, "--selection=--engines=chromium"),
        ({"FAKE_RC": "2"}, "--selection=--engines=chromium,webkit"),
    ],
)
def test_floor_cases_one_engine_and_a_bad_rc_withhold_complete(
    rig: Rig, env: dict[str, str], needle: str
) -> None:
    rig.run("--lane", "routing", **env)
    record = _record(rig)
    assert "--complete" not in record and needle in record


def test_the_runner_own_safe_args_keep_a_lane_run_complete(rig: Rig) -> None:
    rig.run("--lane", "routing", "-q", "--tb=short", "-p", "no:cacheprovider")
    assert "--complete" in _record(rig)


# --- when it does not record ----------------------------------------------------------------


def test_a_child_with_a_parent_pid_makes_no_call(rig: Rig) -> None:
    proc = rig.run("tests/test_x.py", RUN_TESTS_PARENT_PID=str(os.getpid()))
    assert proc.returncode == 0 and rig.calls() == [] and rig.left() == []


@pytest.mark.parametrize(
    ("args", "env"),
    [
        (["tests/test_x.py"], {"DOODLEBUG_RECORD": "0"}),
        (["tests/test_x.py"], {"FAKE_DBUG_VERSION_LINE": "doodlebug 0.1.1"}),
        (["tests/test_x.py"], {"FAKE_DBUG_VERSION_LINE": "garbage"}),
        (["--collect-only", "-q"], {}),
        (["--co"], {}),
        (["--fixtures"], {}),
        (["--markers"], {}),
        (["-p", "no:junitxml"], {}),
        (["--lane", "routing", "--list"], {}),
        (["--lane", "nosuchlane"], {}),
    ],
)
def test_no_call(rig: Rig, args: list[str], env: dict[str, str]) -> None:
    proc = rig.run(*args, FAKE_RC="4", **env)
    assert rig.calls() == [] and rig.left() == []
    # pytest's exit code and stdout pass through untouched when it ran at all
    assert proc.returncode in (0, 2, 4)
    if proc.returncode == 4:
        assert proc.stdout.strip() == "1 passed in 0.10s"


def test_a_missing_dbug_makes_no_call_and_no_noise(rig: Rig) -> None:
    proc = rig.run("tests/test_x.py", DBUG=str(rig.root / "no-such-dbug"))
    assert proc.returncode == 0 and rig.calls() == [] and rig.left() == []
    assert "doodlebug" not in proc.stderr.lower()


def test_an_old_dbug_is_off_but_a_newer_one_records(rig: Rig) -> None:
    rig.run("tests/test_x.py", FAKE_DBUG_VERSION_LINE="doodlebug 0.10.1")
    assert len(rig.calls()) == 2


def test_a_timed_out_run_begins_but_does_not_record(rig: Rig) -> None:
    proc = rig.run("tests/test_x.py", FAKE_SLEEP="30", TEST_TIMEOUT="2")
    assert proc.returncode == 137 and "TIMEOUT after 2s" in proc.stderr
    assert [c.split()[0] for c in rig.calls()] == ["begin"] and rig.left() == []


def test_help_documents_the_hook_and_every_knob() -> None:
    out = subprocess.run(
        ["bash", str(SCRIPT), "--help"], capture_output=True, text=True, timeout=30
    ).stdout
    knobs = ("DOODLEBUG_RECORD=0", "DOODLEBUG_TIMEOUT", "DOODLEBUG_RUN_LABEL", "DBUG")
    for needle in (*knobs, "THE_ONE_GATE_KIND"):
        assert needle in out


# --- a gate says so (sortie 31, DD6) --------------------------------------------------------


def _record_argv(rig: Rig) -> list[str]:
    """The one-argument-per-element argv of the `record` call (the fake writes it NUL-split)."""
    raw = Path(str(rig.log) + ".argv").read_bytes().decode()
    return raw.split("\0")[:-1]


def _selections(rig: Rig) -> list[str]:
    return [a for a in _record_argv(rig) if a.startswith("--selection=")]


def _capped_run(rig: Rig, header: list[str], **env: str) -> subprocess.CompletedProcess[str]:
    sel = rig.root / "gate-capped.txt"
    sel.write_text(
        "\n".join(["# capped", "# engines: chromium", *header, "# child 1"])
        + "\ntests/browser/test_flow_picker.py::test_a\n"
    )
    proc = rig.run("--parallel", "3", "--select", str(sel), **env)
    assert proc.returncode == 0, proc.stderr
    return proc


def test_a_standard_gate_record_carries_its_kind_cap_and_query(rig: Rig) -> None:
    _capped_run(rig, ["# cap: 100", "# query: the chat composer"], THE_ONE_GATE_KIND="standard")
    assert _selections(rig) == [
        "--selection=--engines=chromium",
        "--selection=gate=standard",
        "--selection=cap=100",
        "--selection=query=the chat composer",
    ]


def test_a_standard_gate_with_no_query_records_no_query(rig: Rig) -> None:
    _capped_run(rig, ["# cap: 100", "# query:"], THE_ONE_GATE_KIND="standard")
    assert _selections(rig)[1:] == ["--selection=gate=standard", "--selection=cap=100"]


def test_a_release_gate_record_carries_the_release_kind(rig: Rig) -> None:
    assert rig.run("--lane", "routing", THE_ONE_GATE_KIND="release").returncode == 0
    assert _selections(rig) == ["--selection=--engines=chromium,webkit", "--selection=gate=release"]


def test_with_the_kind_unset_the_record_arguments_are_exactly_the_old_ones(rig: Rig) -> None:
    _capped_run(rig, ["# cap: 100", "# query: the chat composer"])
    assert _selections(rig) == ["--selection=--engines=chromium"]
    args = _record_argv(rig)
    assert args[0] == "record" and "--label" in args and "--state" in args
    assert not [a for a in args if a.startswith(("--selection=gate", "--selection=cap"))]


def test_the_kind_is_passed_whatever_the_value_holds(rig: Rig) -> None:
    """The opposite of the unset case: a set variable always shows up, as its own argument."""
    _capped_run(rig, ["# cap: 7", "# query: q"], THE_ONE_GATE_KIND="anything at all")
    assert "--selection=gate=anything at all" in _selections(rig)


def test_a_query_with_spaces_quotes_and_a_leading_dash_is_one_argument_intact(rig: Rig) -> None:
    query = '-x it\'s "quoted" $HOME `ls` ; a   b'
    _capped_run(rig, ["# cap: 100", f"# query: {query}"], THE_ONE_GATE_KIND="standard")
    assert f"--selection=query={query}" in _record_argv(rig)


def test_a_query_over_200_characters_is_clipped_to_200(rig: Rig) -> None:
    query = "".join(str(n % 10) for n in range(300))
    _capped_run(rig, ["# cap: 100", f"# query: {query}"], THE_ONE_GATE_KIND="standard")
    [got] = [s for s in _selections(rig) if s.startswith("--selection=query=")]
    assert got == "--selection=query=" + query[:200] and len(got.split("=", 2)[2]) == 200


def test_a_capped_file_with_no_cap_line_records_no_cap(rig: Rig) -> None:
    _capped_run(rig, ["# query: q"], THE_ONE_GATE_KIND="standard")
    assert _selections(rig)[1:] == ["--selection=gate=standard", "--selection=query=q"]


def test_a_run_that_is_not_capped_records_the_kind_alone(rig: Rig) -> None:
    assert rig.run("--lane", "routing", THE_ONE_GATE_KIND="standard").returncode == 0
    assert _selections(rig)[1:] == ["--selection=gate=standard"]


# --- never changes the run ------------------------------------------------------------------


@pytest.mark.parametrize("fault", [{"FAKE_DBUG_RC": "1"}, {"FAKE_DBUG_HANG": "1"}])
def test_a_failing_or_hanging_dbug_changes_neither_exit_code_nor_stdout(
    rig: Rig, fault: dict[str, str]
) -> None:
    base = rig.run("tests/test_x.py", FAKE_RC="3", DOODLEBUG_RECORD="0")
    began = time.monotonic()
    proc = rig.run("tests/test_x.py", FAKE_RC="3", DOODLEBUG_TIMEOUT="1", **fault)
    assert time.monotonic() - began < 30
    assert proc.returncode == base.returncode == 3
    assert proc.stdout == base.stdout and rig.left() == []


def test_the_junit_the_caller_names_is_honoured_and_passed_once(rig: Rig) -> None:
    mine = rig.root / "mine.xml"
    rig.run("tests/test_x.py", f"--junitxml={mine}")
    (args,) = rig.pytest_args()
    assert _junits(args) == [str(mine)]
    assert _record(rig).startswith(f"record {mine} ") and mine.exists()


def test_a_relative_junit_is_made_absolute_for_dbug(rig: Rig) -> None:
    here = rig.root / "cwd"
    here.mkdir()
    rig.run("tests/test_x.py", "--junitxml", "rel.xml", cwd=here)
    assert _junits(rig.pytest_args()[0]) == ["rel.xml"]
    assert _record(rig).startswith(f"record {here}/rel.xml ")


def test_xdist_passes_the_junit_once(rig: Rig) -> None:
    rig.run("-n", "4", "--dist", "load", "tests/test_x.py")
    (args,) = rig.pytest_args()
    assert len(_junits(args)) == 1 and "-n" in args
    assert len(rig.calls()) == 2


def test_history_and_doodlebug_share_one_junit_path(rig: Rig) -> None:
    rig.run(
        "--lane",
        "routing",
        THE_ONE_TEST_HISTORY="1",
        THE_ONE_TEST_HISTORY_DIR=str(rig.root / "store"),
    )
    (args,) = [a for a in rig.pytest_args() if "-m" in a]
    (junit,) = _junits(args)
    assert junit.endswith("/lane.xml")  # history's path, reused
    assert _record(rig).startswith(f"record {junit} ")
    assert rig.left() == []


# --- the scratch directory never leaks -------------------------------------------------------


def test_term_mid_pytest_removes_the_scratch_directory(rig: Rig) -> None:
    proc = subprocess.Popen(
        ["bash", str(SCRIPT), "tests/test_x.py"],
        cwd=REPO,
        env=rig.env(FAKE_SLEEP="30"),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        for _ in range(100):
            if rig.calls() and any(rig.out.glob("args.*")):
                break
            time.sleep(0.1)
        assert [c.split()[0] for c in rig.calls()] == ["begin"]
        assert len(rig.left()) == 1
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert proc.returncode == 143 and rig.left() == []
    assert [c.split()[0] for c in rig.calls()] == ["begin"]


def _run_without_namespaces(rig: Rig, netns: str | None, *args: str, **extra: str):
    """Run with an ``unshare`` that fails; ``netns=None`` leaves THE_ONE_TEST_NETNS unset."""
    bin_dir = rig.root / "bin"
    bin_dir.mkdir()
    _exe(bin_dir / "unshare", "#!/usr/bin/env bash\nexit 1\n")
    env = rig.env(PATH=f"{bin_dir}:{os.environ['PATH']}", **extra)
    del env["THE_ONE_TEST_NETNS"]
    if netns is not None:
        env["THE_ONE_TEST_NETNS"] = netns
    proc = subprocess.run(
        ["bash", str(SCRIPT), *args], cwd=REPO, capture_output=True, text=True, timeout=120, env=env
    )
    assert "Set THE_ONE_TEST_NETNS=0" in proc.stderr
    return proc


NETNS_WANTED = pytest.mark.parametrize("netns", ["1", None], ids=["1", "unset"])


@NETNS_WANTED
def test_the_netns_exit_2_path_leaves_nothing_and_never_begins(rig: Rig, netns) -> None:
    proc = _run_without_namespaces(rig, netns, "tests/test_x.py")
    assert proc.returncode == 2 and rig.calls() == [] and rig.left() == []


@NETNS_WANTED
@pytest.mark.parametrize("args", [("--lane", "routing"), ("--parallel", "3")], ids=["lane", "par"])
def test_the_history_directory_no_longer_leaks_on_the_netns_exit(rig: Rig, netns, args) -> None:
    store = rig.root / "store"
    proc = _run_without_namespaces(
        rig,
        netns,
        *args,
        THE_ONE_TEST_HISTORY="1",
        THE_ONE_TEST_HISTORY_DIR=str(store),
    )
    assert proc.returncode == 2 and rig.calls() == [] and rig.left() == []
    assert not store.exists() and not (rig.root / "lanes").exists()


def test_an_aborted_parallel_run_records_nothing_and_leaves_nothing(rig: Rig) -> None:
    proc = subprocess.Popen(
        ["bash", str(SCRIPT), "--parallel", "3"],
        cwd=REPO,
        env=rig.env(FAKE_SLEEP="30"),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    try:
        for _ in range(100):
            if rig.calls():
                break
            time.sleep(0.1)
        time.sleep(1)
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=60)
    finally:
        if proc.poll() is None:
            proc.kill()
    assert [c.split()[0] for c in rig.calls()] == ["begin"] and rig.left() == []


# --- the script's own shape -------------------------------------------------------------------


def test_the_hook_helpers_sit_outside_the_lane_definition_region() -> None:
    from scripts.gate import shell_lanes

    text = SCRIPT.read_text()
    ranges = shell_lanes.regions(text)
    assert ranges
    for n, line in enumerate(text.splitlines(), 1):
        if "dbug" in line or "DOODLEBUG" in line or "run_junit" in line:
            assert not any(a <= n <= b for a, b in ranges), f"line {n} is inside a lane region"


def test_begin_runs_after_the_exit_traps_and_the_netns_check() -> None:
    text = SCRIPT.read_text()
    begin = text.index('dbug_begin "$run_junit"')
    assert text.index("trap cleanup EXIT") < begin
    assert text.index("unshare -rn sh -c 'ip link set lo up' >/dev/null") < begin
    assert text.index('dbug_cleanup_tmp\n    exit "$code"') > 0
