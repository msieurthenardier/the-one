"""The standard gate's browser half fails safe (M39 F1 L6, DD2).

`scripts/standard_gate.sh` runs the selector, prints which tier runs, then calls the runner. A
selector crash (non-zero exit) must run the full browser suite (no `--select`), never read the
empty `--output` file as "nothing selected". A stub python stands in for the selector and a stub
runner records its arguments.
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


def _exe(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def _run(tmp_path: Path, select_exit: int, payload: dict | None = None):
    payload_file = tmp_path / "payload.json"
    payload_file.write_text(json.dumps(payload or {}), encoding="utf-8")
    # `-m scripts.test_map select ...`: write the selection file, print JSON, exit as told.
    # `-c ...`: the summary one-liner, run by the real interpreter.
    fake_python = _exe(
        tmp_path / "fakepython",
        f"""#!/usr/bin/env bash
if [[ "$1" == "-m" ]]; then
  while [[ $# -gt 0 ]]; do
    if [[ "$1" == "--output" ]]; then : > "$2"; fi
    shift
  done
  if [[ {select_exit} -eq 0 ]]; then cat {payload_file}; fi
  exit {select_exit}
fi
exec {sys.executable} "$@"
""",
    )
    args_log = tmp_path / "runner-args.txt"
    runner = _exe(
        tmp_path / "fake-run-tests.sh",
        f'#!/usr/bin/env bash\necho "$@" > {args_log}\nexit 0\n',
    )
    env = {
        **os.environ,
        "PYTHON": str(fake_python),
        "RUN_TESTS": str(runner),
        "GATE_SELECT_ARGS": "",
    }
    done = subprocess.run(
        ["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60, check=False
    )
    return done, args_log.read_text(encoding="utf-8").split()


def test_selector_crash_runs_the_full_browser_suite(tmp_path: Path) -> None:
    done, args = _run(tmp_path, select_exit=3)
    assert done.returncode == 0
    assert "standard gate: selector failed (exit 3); running the full suite" in done.stdout
    assert "--select" not in args
    assert args[:2] == ["--parallel", "3"]


def test_selector_success_passes_the_selection_file(tmp_path: Path) -> None:
    payload = {
        "full": False,
        "reason": "",
        "files": {"tests/browser/test_a.py": [], "tests/browser/test_b.py": []},
        "smoke": ["tests/browser/test_s.py::test_x"],
        "lanes": {"chats": {}},
        "warnings": ["map is stale"],
    }
    done, args = _run(tmp_path, select_exit=0, payload=payload)
    assert done.returncode == 0
    assert "standard gate: 2 files in 1 lanes + 1 smoke" in done.stdout
    assert "standard gate: warning: map is stale" in done.stdout
    assert "--select" in args
    assert args[args.index("--select") + 1].endswith("selection.txt")


def test_full_and_empty_selections_are_named(tmp_path: Path) -> None:
    base = {"files": {}, "smoke": [], "lanes": {}, "warnings": []}
    done, _ = _run(tmp_path, 0, {**base, "full": True, "reason": "no usage map"})
    assert "standard gate: FULL (no usage map)" in done.stdout
    done, _ = _run(tmp_path, 0, {**base, "full": False, "reason": ""})
    assert "standard gate: no browser tests selected" in done.stdout
