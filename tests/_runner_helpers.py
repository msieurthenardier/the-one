"""Shared helpers for the tests that drive ``scripts/run-tests.sh`` (moved out of
``tests/test_run_tests_lanes.py``, squawk 0486): the fake pytest, ``_run_parallel`` and the
history-hook environment, used by that file and by ``tests/test_run_tests_capped.py``."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

# The history hook tests run the real runner script. Limits nest: the runner's own TEST_TIMEOUT
# (60 s) fires first and aborts through its own watchdog, then the subprocess timeout (120 s),
# then this pytest cap (240 s, above the unit tier's 120 s default). The cap is applied only to
# the history hook tests (``@_HISTORY_TIMEOUT``); the older tests keep the unit default.
_HISTORY_TIMEOUT = pytest.mark.timeout(240)
_RUNNER_TIMEOUT = "60"
_SUBPROCESS_TIMEOUT = 120

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "run-tests.sh"


def _clean_env(**extra: str) -> dict[str, str]:
    """The caller's environment minus the engine variables (M39 F4 DD1): a shell that exports
    THE_ONE_TEST_ENGINES (or THE_ONE_REQUIRE_WEBKIT) must not change what these tests see.
    Engine-aware tests pass the value explicitly through ``extra``."""
    base = {
        k: v
        for k, v in os.environ.items()
        if k not in ("THE_ONE_TEST_ENGINES", "THE_ONE_REQUIRE_WEBKIT")
    }
    # THE_ONE_TEST_HISTORY=0 (M40 F1): no test run through this script records into the real
    # failure store (the hook tests below turn it on, with their own store directory).
    # DOODLEBUG_RECORD=0 (DD9): no test run through this script calls a real dbug or writes a
    # results record (tests/test_run_tests_doodlebug.py opts in, with a fake DBUG).
    # THE_ONE_TEST_NETNS=0 (sortie 34): these tests also run under a bare pytest where user
    # namespaces may be refused. A test of isolation passes its own value or deletes the key
    # (tests/test_run_tests_netns.py).
    quiet = {"THE_ONE_TEST_HISTORY": "0", "DOODLEBUG_RECORD": "0", "THE_ONE_TEST_NETNS": "0"}
    return {**base, **quiet, **extra}


FAKE_PYTHON = """#!/usr/bin/env bash
# Stands in for `python -m pytest`: records argv, writes the junit file, exits $FAKE_RC.
out="${FAKE_OUT:?}"
printf '%s\\n' "$@" > "$out/args.$$"
printf 'lane=%s\\nwebkit=%s\\nengines=%s\\nfloor=%s\\n' \\
  "$(basename "${RUN_TESTS_PGID_FILE:-none}" .pgids)" \\
  "${THE_ONE_REQUIRE_WEBKIT-unset}" "${THE_ONE_TEST_ENGINES-unset}" \\
  "${THE_ONE_FLOOR_CASES-unset}" > "$out/env.$$"
for a in "$@"; do
  case "$a" in
    --junitxml=*)
      if [[ "${FAKE_NO_XML:-}" != "1" ]]; then
        printf '<testsuites><testsuite tests="1"/></testsuites>\\n' > "${a#--junitxml=}"
      fi ;;
  esac
done
exit "${FAKE_RC:-0}"
"""


def _run_parallel(
    tmp_path: Path, *extra: str, **env: str
) -> tuple[subprocess.CompletedProcess[str], Path]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    fake = tmp_path / "fake-python"
    fake.write_text(FAKE_PYTHON)
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    out = tmp_path / "out"
    out.mkdir()
    lane_dir = tmp_path / "lanes"
    base = _clean_env()
    full_env = {
        **base,
        "PYTHON": str(fake),
        "FAKE_OUT": str(out),
        "TEST_LANE_DIR": str(lane_dir),
        "TEST_TIMEOUT": "120",
        **env,
    }
    proc = subprocess.run(
        ["bash", str(SCRIPT), "--parallel", "3", *extra, "--tb=short"],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=60,
        env=full_env,
    )
    return proc, out


def _selection(tmp_path: Path, *lines: str) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    f = tmp_path / "selection.txt"
    f.write_text("\n".join(lines) + "\n")
    return f


def _children(out: Path) -> dict[str, tuple[list[str], dict[str, str]]]:
    kids: dict[str, tuple[list[str], dict[str, str]]] = {}
    for f in out.glob("args.*"):
        env_file = out / f"env.{f.name.split('.', 1)[1]}"
        env = dict(line.split("=", 1) for line in env_file.read_text().splitlines())
        kids[env["lane"]] = (f.read_text().splitlines(), env)
    return kids


# --- Failure history hooks (M40 F1 L2, DD5) -----------------------------------------------
# The recorder is real (the fake PYTHON hands `-m scripts.test_history` to the venv Python) and
# writes into a scratch store; the fake pytest writes a chosen junit file and logs its argv.

FAKE_HISTORY_PYTHON = r"""#!/usr/bin/env bash
out="${FAKE_OUT:?}"
if [[ "${1:-}" == "-m" && "${2:-}" == "scripts.test_history" ]]; then
  printf '%s\n' "$*" >> "$out/history.calls"
  if [[ "${FAKE_HISTORY_FAIL:-}" == "1" ]]; then
    echo "recorder blew up"
    exit 3
  fi
  exec "${REAL_PYTHON:?}" "$@"
fi
printf '%s\n' "$@" > "$out/args.$$"
printf 'lane=%s\nwebkit=%s\nengines=%s\nfloor=%s\n' \
  "$(basename "${RUN_TESTS_PGID_FILE:-none}" .pgids)" \
  "${THE_ONE_REQUIRE_WEBKIT-unset}" "${THE_ONE_TEST_ENGINES-unset}" \
  "${THE_ONE_FLOOR_CASES-unset}" > "$out/env.$$"
prev=""; junit=""
for a in "$@"; do
  case "$a" in --junitxml=*|--junit-xml=*) junit="${a#*=}" ;; esac
  if [[ "$prev" == "--junitxml" || "$prev" == "--junit-xml" ]]; then junit="$a"; fi
  prev="$a"
done
if [[ -n "$junit" && "${FAKE_NO_XML:-}" != "1" ]]; then
  cp "${FAKE_JUNIT_FILE:?}" "$junit"
fi
if [[ -n "${FAKE_SLEEP:-}" ]]; then sleep "$FAKE_SLEEP"; fi
exit "${FAKE_RC:-0}"
"""
HIST_PICKER = "tests/browser/test_flow_picker.py"
PASS_XML = (
    '<testsuites><testsuite><testcase classname="tests.browser.test_flow_picker" '
    'name="test_a[chromium]" time="0.5"/></testsuite></testsuites>'
)
FAIL_XML = PASS_XML.replace(
    'time="0.5"/>', 'time="0.5"><failure message="boom">trace</failure></testcase>'
)


def _history_env(tmp_path: Path, xml: str = PASS_XML, **env: str) -> dict[str, str]:
    import sys

    tmp_path.mkdir(parents=True, exist_ok=True)
    fake = tmp_path / "fake-python"
    fake.write_text(FAKE_HISTORY_PYTHON)
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    (tmp_path / "out").mkdir(exist_ok=True)
    (tmp_path / "junit.xml").write_text(xml)
    base = _clean_env()
    return {
        **base,
        "PYTHON": str(fake),
        "REAL_PYTHON": sys.executable,
        "FAKE_OUT": str(tmp_path / "out"),
        "FAKE_JUNIT_FILE": str(tmp_path / "junit.xml"),
        "TEST_TIMEOUT": _RUNNER_TIMEOUT,
        "THE_ONE_TEST_HISTORY": "1",
        "THE_ONE_TEST_HISTORY_DIR": str(tmp_path / "store"),
        **env,
    }


def _text(data: str | bytes | None) -> str:
    if isinstance(data, bytes):
        return data.decode(errors="replace")
    return data or ""


def _history_run(tmp_path: Path, *args: str, xml: str = PASS_XML, **env: str):
    try:
        proc = subprocess.run(
            ["bash", str(SCRIPT), *args],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=_SUBPROCESS_TIMEOUT,
            env=_history_env(tmp_path, xml, **env),
        )
    except subprocess.TimeoutExpired as exc:
        pytest.fail(
            f"runner {args} still running after {_SUBPROCESS_TIMEOUT}s\n"
            f"stdout: {_text(exc.stdout)}\nstderr: {_text(exc.stderr)}"
        )
    return proc, tmp_path / "out", tmp_path / "store"


def _calls(out: Path) -> list[str]:
    f = out / "history.calls"
    return f.read_text().splitlines() if f.exists() else []


def _store(store_dir: Path, kind: str) -> list[dict]:
    from scripts.test_history import store

    return [r for r in store.read_all(store_dir) if r["kind"] == kind]
