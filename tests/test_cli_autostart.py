"""``the-one autostart on|off|status`` (sortie 27 leg 1, AC8)."""

from __future__ import annotations

import pytest

from the_one import main
from the_one.platform import autostart
from the_one.platform.autostart import AutostartError, AutostartStatus, AutostartUnsupported


def run_cli(monkeypatch, *args: str) -> int:
    monkeypatch.setattr("sys.argv", ["the-one", "autostart", *args])
    with pytest.raises(SystemExit) as e:
        main.cli_entry()
    return e.value.code


def test_status_from_source_is_unsupported_and_exits_zero(monkeypatch, capsys):
    # the test run is not frozen, so the real module reports the source reason
    assert run_cli(monkeypatch, "status") == 0
    assert capsys.readouterr().out.strip() == "unsupported (source)"


def test_on_from_source_is_unsupported_on_stderr_exit_one(monkeypatch, capsys):
    assert run_cli(monkeypatch, "on") == 1
    out = capsys.readouterr()
    assert out.out == "" and out.err.strip() == "unsupported (source)"


@pytest.mark.parametrize("enabled, word", [(True, "on"), (False, "off")])
def test_status_prints_on_or_off(monkeypatch, capsys, enabled, word):
    monkeypatch.setattr(autostart, "status", lambda: AutostartStatus(True, enabled, None))
    assert run_cli(monkeypatch, "status") == 0
    assert capsys.readouterr().out.strip() == word


def test_on_and_off_print_the_resulting_status(monkeypatch, capsys):
    monkeypatch.setattr(autostart, "enable", lambda: AutostartStatus(True, True, None))
    monkeypatch.setattr(autostart, "disable", lambda: AutostartStatus(True, False, None))
    assert run_cli(monkeypatch, "on") == 0
    assert capsys.readouterr().out.strip() == "on"
    assert run_cli(monkeypatch, "off") == 0
    assert capsys.readouterr().out.strip() == "off"


def test_error_message_goes_to_stderr_exit_one(monkeypatch, capsys):
    def boom():
        raise AutostartError("access denied")

    monkeypatch.setattr(autostart, "enable", boom)
    assert run_cli(monkeypatch, "on") == 1
    out = capsys.readouterr()
    assert out.out == "" and out.err.strip() == "access denied"


def test_unsupported_off_message(monkeypatch, capsys):
    def boom():
        raise AutostartUnsupported("not_installed")

    monkeypatch.setattr(autostart, "disable", boom)
    assert run_cli(monkeypatch, "off") == 1
    assert capsys.readouterr().err.strip() == "unsupported (not_installed)"


@pytest.mark.parametrize("args", [(), ("sideways",), ("on", "off")])
def test_bad_usage_exits_two(monkeypatch, capsys, args):
    assert run_cli(monkeypatch, *args) == 2
    assert "Usage: the-one autostart on|off|status" in capsys.readouterr().err


def test_main_usage_lists_autostart(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["the-one", "bogus"])
    try:
        main.cli_entry()
    except SystemExit:
        pass
    assert "autostart" in capsys.readouterr().out
