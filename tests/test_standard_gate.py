"""The standard gate's browser half runs a capped set and fails safe (M39 F1 L6; M40 F3 L4).

`scripts/standard_gate.sh` asks the selector for a capped selection (`select --cap 100`), prints
what it picked, then calls the runner. A selector crash runs the floor alone, never the full
browser suite and never an empty file read as "nothing selected". A stub python stands in for the
selector (it branches on `select`, `floor` and `-c`) and a stub runner records its arguments.
`make gate QUERY='...'` is tested through real `make` on a scratch copy of the Makefile.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "standard_gate.sh"

COUNTS = {"floor": 30, "change": 5, "in-file": 0, "query": 0, "score": 0}
CAPPED = {
    "selection": {"engines_reason": ""},
    "cap": 100,
    "engines": ["chromium"],
    "query": "",
    "full": False,
    "full_reason": "",
    "counts": COUNTS,
    "warnings": [],
    "picks": [{"item": f"tests/browser/test_a.py::test_{n}", "step": "floor"} for n in range(35)],
    "children": [],
}


def _exe(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def _stubs(
    tmp_path: Path,
    payload: dict | None,
    *,
    select_exit: int = 0,
    floor_exit: int = 0,
    runner_exit: int = 0,
) -> dict[str, str]:
    """Write the stub python and runner under *tmp_path*; return the env that wires them in.

    The stub python logs the ``select`` and ``floor`` argv NUL-separated (``select-argv.bin``,
    ``floor-argv.bin``), writes ``--output`` files and prints the payload for ``select``; ``-c``
    runs the real interpreter. The runner records its argv, ``THE_ONE_TEST_ENGINES`` and
    ``THE_ONE_FLOOR_CASES`` (``unset`` when absent), and exits as told."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    payload_file = tmp_path / "payload.json"
    payload_file.write_text(json.dumps(payload or {}), encoding="utf-8")
    fake_python = _exe(
        tmp_path / "fakepython",
        f"""#!/usr/bin/env bash
if [[ "$1" == "-m" ]]; then
  sub="$3"
  shift 3
  printf '%s\\0' "$@" > {tmp_path}/"$sub"-argv.bin
  while [[ $# -gt 0 ]]; do
    if [[ "$1" == "--output" ]]; then echo "# capped" > "$2"; fi
    shift
  done
  if [[ "$sub" == select ]]; then
    if [[ {select_exit} -eq 0 ]]; then cat {payload_file}; fi
    exit {select_exit}
  fi
  exit {floor_exit}
fi
exec {sys.executable} "$@"
""",
    )
    runner = _exe(
        tmp_path / "fake-run-tests.sh",
        f'#!/usr/bin/env bash\necho "$@" > {tmp_path / "runner-args.txt"}\n'
        f'echo "${{THE_ONE_TEST_ENGINES-unset}}" > {tmp_path / "runner-env.txt"}\n'
        f'echo "${{THE_ONE_FLOOR_CASES-unset}}" > {tmp_path / "runner-cases.txt"}\n'
        f"echo runner output\nexit {runner_exit}\n",
    )
    return {
        "PYTHON": str(fake_python),
        "RUN_TESTS": str(runner),
        "GATE_SELECT_ARGS": "",
    }


def _clean_env() -> dict[str, str]:
    drop = ("THE_ONE_TEST_ENGINES", "QUERY", "MAKEFLAGS", "MFLAGS", "MAKELEVEL")
    base = {k: v for k, v in os.environ.items() if k not in drop}
    return {**base, "DOODLEBUG_RECORD": "0"}  # never a real dbug (DD9)


def _run(
    tmp_path: Path,
    payload: dict | None = None,
    *,
    select_exit: int = 0,
    floor_exit: int = 0,
    runner_exit: int = 0,
    query: str | None = None,
    engines_env: str | None = None,
):
    env = {
        **_clean_env(),
        **_stubs(
            tmp_path,
            payload,
            select_exit=select_exit,
            floor_exit=floor_exit,
            runner_exit=runner_exit,
        ),
    }
    if query is not None:
        env["QUERY"] = query
    if engines_env is not None:
        env["THE_ONE_TEST_ENGINES"] = engines_env
    done = subprocess.run(
        ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60, check=False
    )
    return done


def _args(tmp_path: Path) -> list[str]:
    return (tmp_path / "runner-args.txt").read_text(encoding="utf-8").split()


def _runner(tmp_path: Path, name: str) -> str:
    return (tmp_path / f"runner-{name}.txt").read_text(encoding="utf-8").strip()


def _argv(tmp_path: Path, sub: str) -> list[str]:
    raw = (tmp_path / f"{sub}-argv.bin").read_bytes().decode("utf-8")
    return raw.split("\0")[:-1]


def test_selector_crash_runs_the_floor_alone(tmp_path: Path) -> None:
    done = _run(tmp_path, select_exit=3, engines_env="chromium")
    assert done.returncode == 0
    assert "standard gate: the selector failed (exit 3); running the floor alone" in done.stdout
    # the gate's last line, after the runner: it cannot know the change was not FULL
    last = done.stdout.strip().splitlines()[-1]
    assert last.startswith("standard gate: the selector failed, so this gate ran the floor alone")
    assert "make gate-full" in last
    assert _runner(tmp_path, "env") == "chromium,webkit"  # both engines, whatever the caller set
    args = _args(tmp_path)
    assert args[:2] == ["--parallel", "3"] and args[args.index("--select") + 1].endswith(
        "selection.txt"
    )
    assert "--cap" not in args  # never the full suite, never a second capped call
    assert _runner(tmp_path, "cases") == "1"
    assert _argv(tmp_path, "floor")[0] == "--output"


def test_a_selection_json_the_gate_cannot_read_runs_the_floor_alone(tmp_path: Path) -> None:
    done = _run(tmp_path, {"picks": []})  # no "counts", "cap" or "engines"
    assert "the selector failed" in done.stdout and "running the floor alone" in done.stdout
    assert _runner(tmp_path, "cases") == "1"


def test_the_floor_fallback_failing_fails_the_gate_and_calls_no_runner(tmp_path: Path) -> None:
    done = _run(tmp_path, select_exit=3, floor_exit=4)
    assert done.returncode == 4
    assert "standard gate: the floor fallback failed (exit 4)" in done.stdout
    assert not (tmp_path / "runner-args.txt").exists()


def test_the_selector_is_asked_for_the_cap_and_the_file_goes_to_the_runner(
    tmp_path: Path,
) -> None:
    done = _run(tmp_path, CAPPED)
    assert done.returncode == 0
    argv = _argv(tmp_path, "select")
    assert argv[:2] == ["--cap", "100"] and "--json" in argv
    assert not [a for a in argv if a.startswith("--query")]  # no query, no argument
    args = _args(tmp_path)
    assert "--select" in args and args[args.index("--select") + 1].endswith("selection.txt")


def test_the_per_step_line_names_edited_second_and_prints_the_engines_and_the_query(
    tmp_path: Path,
) -> None:
    payload = {**CAPPED, "query": "the chat composer", "warnings": ["map is stale"]}
    done = _run(tmp_path, payload, query="the chat composer")
    # COUNTS is the older JSON form (no "edited" key): it prints "edited 0"
    assert (
        "standard gate: capped: 35 item(s) of at most 100 "
        "(floor 30, edited 0, change 5, in-file 0, query 0, score 0)" in done.stdout
    )
    assert "standard gate: warning: map is stale" in done.stdout
    assert "standard gate: engines: chromium\n" in done.stdout
    assert "standard gate: query: the chat composer" in done.stdout
    assert "FULL" not in done.stdout


def test_the_per_step_line_carries_the_edited_count_of_the_new_json_form(tmp_path: Path) -> None:
    counts = {"floor": 26, "edited": 7, "change": 30, "in-file": 0, "query": 30, "score": 0}
    done = _run(tmp_path, {**CAPPED, "counts": counts})
    assert "(floor 26, edited 7, change 30, in-file 0, query 30, score 0)" in done.stdout


def test_no_query_prints_no_query_line(tmp_path: Path) -> None:
    done = _run(tmp_path, CAPPED)
    assert "standard gate: query:" not in done.stdout


def test_the_exported_engines_equal_the_selections(tmp_path: Path) -> None:
    payload = {
        **CAPPED,
        "engines": ["chromium", "webkit"],
        "selection": {"engines_reason": "engine harness changed: tests/browser/_ui_engines.py"},
    }
    done = _run(tmp_path, payload, engines_env="chromium")
    assert (
        "standard gate: engines: chromium,webkit (engine harness changed: "
        "tests/browser/_ui_engines.py)" in done.stdout
    )
    assert _runner(tmp_path, "env") == "chromium,webkit"
    _run(tmp_path / "b", CAPPED, engines_env="chromium,webkit")  # the JSON wins over the caller
    assert _runner(tmp_path / "b", "env") == "chromium"


def test_a_full_change_says_so_before_and_last_after_a_failing_runner(tmp_path: Path) -> None:
    payload = {**CAPPED, "full": True, "full_reason": "harness: scripts/run-tests.sh"}
    done = _run(tmp_path, payload, runner_exit=5)
    assert done.returncode == 5  # the runner's own exit code
    message = (
        "standard gate: FULL change (harness: scripts/run-tests.sh): this gate ran a capped "
        "set; run `make gate-full` before merge"
    )
    lines = done.stdout.splitlines()
    assert lines[-1] == message
    assert lines.index(message) < lines.index("runner output")  # also printed before the run
    assert lines.count(message) == 2


LEFT_OUT = "left out: change 2,170 of 2,244, query short: 12 of reserve 30"


def test_left_out_prints_right_after_capped_and_full_stays_last(tmp_path: Path) -> None:
    payload = {
        **CAPPED,
        "query": "q",
        "left_out": LEFT_OUT,
        "full": True,
        "full_reason": "harness: scripts/run-tests.sh",
    }
    done = _run(tmp_path, payload, query="q")
    lines = done.stdout.splitlines()
    at = next(n for n, ln in enumerate(lines) if ln.startswith("standard gate: capped:"))
    assert lines[at + 1] == f"standard gate: {LEFT_OUT}"
    assert lines[at + 2].startswith("standard gate: engines:")
    assert lines[-1].startswith("standard gate: FULL change (")
    assert lines.index(f"standard gate: {LEFT_OUT}") < lines.index("runner output")


def test_no_left_out_line_when_the_json_has_none(tmp_path: Path) -> None:
    for payload in (CAPPED, {**CAPPED, "left_out": None}):
        assert "left out:" not in _run(tmp_path, payload).stdout


def test_zero_picks_calls_no_runner_and_exits_zero(tmp_path: Path) -> None:
    payload = {**CAPPED, "picks": [], "counts": dict.fromkeys(COUNTS, 0)}
    done = _run(tmp_path, payload)
    assert done.returncode == 0
    assert "standard gate: no browser tests selected" in done.stdout
    assert not (tmp_path / "runner-args.txt").exists()


def test_zero_picks_on_a_full_change_fails_and_calls_no_runner(tmp_path: Path) -> None:
    payload = {
        **CAPPED,
        "picks": [],
        "counts": dict.fromkeys(COUNTS, 0),
        "full": True,
        "full_reason": "no usage map",
    }
    done = _run(tmp_path, payload)
    assert done.returncode == 1
    assert "standard gate: FULL change (no usage map)" in done.stdout
    assert "a FULL change selected no browser tests (the floor is missing)" in done.stdout
    assert not (tmp_path / "runner-args.txt").exists()


QUERIES = [
    'it\'s "quoted" and costs $PATH',
    "--not-an-option",
    "line one\nline two\t- tab",
    "back`tick` $(echo hi) ; rm -rf",
]


def test_the_query_reaches_the_selector_as_one_argument_intact(tmp_path: Path) -> None:
    for n, query in enumerate(QUERIES):
        done = _run(tmp_path / str(n), CAPPED, query=query)
        assert done.returncode == 0
        argv = _argv(tmp_path / str(n), "select")
        assert [a for a in argv if a.startswith("--query")] == ["--query=" + query]


def test_an_empty_query_adds_no_argument(tmp_path: Path) -> None:
    _run(tmp_path, CAPPED, query="")
    assert not [a for a in _argv(tmp_path, "select") if a.startswith("--query")]


def test_gate_select_args_pass_through_beside_the_query(tmp_path: Path) -> None:
    env = {**_clean_env(), **_stubs(tmp_path, CAPPED), "QUERY": "q"}
    env["GATE_SELECT_ARGS"] = "--range A..B --source-only"
    subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, timeout=60, check=True)
    argv = _argv(tmp_path, "select")
    assert "--query=q" in argv and argv[-3:] == ["--range", "A..B", "--source-only"]


# --- `make gate QUERY='...'` (DD12) and the full-suite pin (mission criterion) ------------------


def _make_dir(tmp_path: Path) -> Path:
    """A scratch dir with the real Makefile, `scripts` symlinked to the repo's, and the unit and
    playwright prerequisites made no-ops (the "overriding recipe" warnings are expected)."""
    scratch = tmp_path / "make"
    scratch.mkdir(parents=True)
    makefile = (REPO / "Makefile").read_text(encoding="utf-8")
    (scratch / "Makefile").write_text(
        makefile + "\ntest-unit: ; @true\n_ensure-playwright: ; @true\n", encoding="utf-8"
    )
    (scratch / "scripts").symlink_to(REPO / "scripts")
    return scratch


def _make_gate(tmp_path: Path, *make_args: str):
    scratch = _make_dir(tmp_path)
    env = {**_clean_env(), **_stubs(tmp_path, CAPPED)}
    env.pop("GATE_SELECT_ARGS")
    return subprocess.run(
        ["make", "-C", str(scratch), "gate", f"PY={env['PYTHON']}", *make_args],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_make_gate_hands_the_query_through_byte_for_byte(tmp_path: Path) -> None:
    query = 'it\'s "a" $PATH -x'
    done = _make_gate(tmp_path, f"QUERY={query}")
    assert done.returncode == 0, done.stdout + done.stderr
    argv = _argv(tmp_path, "select")
    assert [a for a in argv if a.startswith("--query")] == ["--query=" + query]
    assert "standard gate: capped:" in done.stdout


def test_make_gate_with_an_empty_query_adds_no_query_argument(tmp_path: Path) -> None:
    done = _make_gate(tmp_path, "QUERY=")
    assert done.returncode == 0, done.stdout + done.stderr
    assert not [a for a in _argv(tmp_path, "select") if a.startswith("--query")]
    done = _make_gate(tmp_path / "unset")
    assert done.returncode == 0, done.stdout + done.stderr
    assert not [a for a in _argv(tmp_path / "unset", "select") if a.startswith("--query")]


def test_gate_help_text_describes_the_capped_gate() -> None:
    text = (REPO / "Makefile").read_text(encoding="utf-8")
    line = next(ln for ln in text.splitlines() if ln.startswith("gate: ##"))
    assert "at most 100 browser tests" in line and "QUERY=" in line and "gate-full" in line


def _dry_run(target: str) -> str:
    done = subprocess.run(
        ["make", "-n", target],
        cwd=REPO,
        env=_clean_env(),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_the_full_and_release_gates_run_every_browser_lane() -> None:
    """`make -n` dry-runs the recursive `$(MAKE)` lines too. The browser line is the one calling
    the runner with `--parallel`; the unit recipe is not inspected (its `default-deselect`
    comment says "select"). The `--parallel 3 --plan` listing of every lane is pinned by
    `tests/test_run_tests_lanes.py::test_plan_lists_every_canonical_lane_once_with_a_numeric_budget`."""
    for target in ("gate-full", "gate-release"):
        out = _dry_run(target)
        browser = [ln for ln in out.splitlines() if "run-tests.sh" in ln and "--parallel" in ln]
        assert len(browser) == 1, out
        line = browser[0]
        assert "--parallel 3" in line and "THE_ONE_TEST_ENGINES=chromium,webkit" in line
        for banned in ("--select", "--cap", "standard_gate"):
            assert banned not in line, f"{target}: {banned!r} in {line!r}"
        assert "GATE_SELECT_ARGS" not in out and "standard_gate" not in out
