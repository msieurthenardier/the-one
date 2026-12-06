"""The chat search timing script's production-safety refusals (M38 F2 L2). No data is built."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "chat_search_timing", Path(__file__).parent.parent / "scripts" / "chat_search_timing.py"
)
timing = importlib.util.module_from_spec(_SPEC)
sys.modules["chat_search_timing"] = timing
_SPEC.loader.exec_module(timing)

HOME = Path.home()


def _default() -> Path:
    return timing._load_capture().default_data_dir()


def test_refuses_the_default_data_directory() -> None:
    with pytest.raises(SystemExit, match="refused"):
        timing.check_safe_dir(_default(), environ={})


def test_refuses_a_path_inside_the_default() -> None:
    with pytest.raises(SystemExit, match="refused"):
        timing.check_safe_dir(_default() / "scratch", environ={})


def test_refuses_a_path_containing_the_default() -> None:
    with pytest.raises(SystemExit, match="refused"):
        timing.check_safe_dir(_default().parent, environ={})


def test_refuses_a_data_directory_named_in_the_environment(tmp_path: Path) -> None:
    named = tmp_path / "named"
    with pytest.raises(SystemExit, match="refused"):
        timing.check_safe_dir(named, environ={"THE_ONE_DATA_DIR": str(named)})


def test_refuses_a_directory_inside_the_repo() -> None:
    with pytest.raises(SystemExit, match="refused"):
        timing.check_safe_dir(timing.REPO_ROOT / "scratch-timing", environ={})


def test_accepts_a_fresh_scratch_directory(tmp_path: Path) -> None:
    assert timing.check_safe_dir(tmp_path / "scratch", environ={}) == (tmp_path / "scratch")


_IMPORT_FIRST = """
import sys
from the_one.config import settings  # first access: resolved from THE_ONE_DATA_DIR here
settings.data_dir
sys.path.insert(0, {scripts!r})
import chat_search_timing
sys.argv = ["chat_search_timing.py", "--dir", {target!r}]
chat_search_timing.main()
"""


def test_refuses_when_settings_resolved_elsewhere_and_creates_nothing_there(
    tmp_path: Path,
) -> None:
    """The 2026-12-06 incident: ``the_one`` imported before the script set its directory."""
    import os
    import subprocess

    elsewhere = tmp_path / "elsewhere"
    target = tmp_path / "target"
    env = {**os.environ, "THE_ONE_DATA_DIR": str(elsewhere)}
    code = _IMPORT_FIRST.format(scripts=str(timing.REPO_ROOT / "scripts"), target=str(target))
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode != 0
    assert "refused" in result.stderr and "outside" in result.stderr, result.stderr
    assert not elsewhere.exists() or not any(elsewhere.rglob("*.db")), "a database was created"
    assert not target.exists(), "the scratch directory was created before the check"


def test_verify_resolved_settings_accepts_the_directory_it_resolved(tmp_path: Path) -> None:
    from the_one.config import settings

    timing.verify_resolved_settings(settings.data_dir)  # inside itself
    with pytest.raises(SystemExit, match="outside"):
        timing.verify_resolved_settings(tmp_path / "other-dir")
