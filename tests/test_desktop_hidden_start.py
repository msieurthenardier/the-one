"""The hidden start (sortie 27 leg 2): ``the-one app --hidden`` and the tray wiring it moved.

pywebview and pystray are faked (``webview`` through ``sys.modules``, the tray through the
``tray.build_tray`` and ``desktop_host.detect_tray`` seams), as ``test_desktop_shell.py`` does.
"""

from __future__ import annotations

import dataclasses
import json
import logging
import sys
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from the_one.interfaces.desktop import (
    boot_policy,
    chrome,
    hidden_start,
    macos_dock,
    takeover,
    window_control,
)
from the_one.interfaces.desktop import host as desktop_host
from the_one.interfaces.desktop.session_state import state

_RealThread = threading.Thread


class _Event:
    """A pywebview event stand-in: ``+=`` records, ``fire`` calls every handler."""

    def __init__(self) -> None:
        self.handlers: list = []

    def __iadd__(self, handler):
        self.handlers.append(handler)
        return self

    def is_set(self) -> bool:
        return False

    def fire(self) -> None:
        for h in list(self.handlers):
            h()


@pytest.fixture()
def webview_mock(monkeypatch):
    mock = MagicMock()
    monkeypatch.setitem(sys.modules, "webview", mock)
    return mock


@pytest.fixture(autouse=True)
def _fast_retry(monkeypatch):
    monkeypatch.setattr(hidden_start, "RETRY_INTERVAL", 0.01)
    monkeypatch.setattr(hidden_start, "RETRY_BOUND", 0.05)
    monkeypatch.setattr(hidden_start, "POLL", 0.001)


def _policy(base, **changes):
    # The macOS dock install and path-S exit (``os._exit``) are never exercised here.
    if base is boot_policy.MACOS:
        changes = {"installs_dock": False, "runs_path_s": False, **changes}
    return dataclasses.replace(base, **changes) if changes else base


class Run:
    """One ``run_desktop(start_hidden=…)`` plus ``_boot()`` against fakes."""

    def __init__(self, webview_mock, tmp_path, monkeypatch, caplog) -> None:
        self.webview = webview_mock
        self.tmp = tmp_path
        self.mp = monkeypatch
        self.caplog = caplog
        self.splash = MagicMock()
        self.splash.events.before_show = _Event()
        self.splash.events.loaded = _Event()
        self.main = MagicMock()
        self.main.events.loaded = _Event()
        self.main.width, self.main.height, self.main.x, self.main.y = 900, 700, 10, 20
        self.icon = MagicMock()
        self.built: list[dict] = []
        self.shown_visible: list = []
        self.main.show.side_effect = lambda: self.shown_visible.append(
            window_control.window_visible()
        )

    @property
    def session(self):
        """The DesktopSession: the tray callbacks are its bound methods."""
        return self.built[0]["on_show"].__self__

    def go(self, *, policy, detect=("indicator", "ok"), build=None, hidden=True, shell=None):
        import the_one.interfaces.desktop.shell as shell_mod

        mp = self.mp
        mp.setattr(shell_mod.settings, "data_dir", self.tmp)
        mp.setattr(shell_mod, "MAIN_LOADED_BOUND", 0.05)  # the macOS page wait, if it runs
        mp.setattr(boot_policy, "current", lambda: policy)
        mp.setattr(chrome, "os_theme", lambda: "dark")
        mp.setattr(chrome, "register", lambda w, t: None)
        mp.setattr(chrome, "apply_splash_border", lambda w, t: None)
        mp.setattr(chrome, "native_show", lambda w: None)
        mp.setattr(macos_dock, "install", lambda session: None)
        if callable(detect):
            mp.setattr(desktop_host, "detect_tray", detect)
        else:
            mp.setattr(desktop_host, "detect_tray", lambda backend: detect)
        mp.setattr(desktop_host, "choose_pystray_backend", lambda: "appindicator")

        def _build(**kw):
            self.built.append(kw)
            if build is not None:
                return build(**kw)
            return self.icon

        self.webview.create_window.side_effect = [self.splash, self.main]
        self.refreshes: list = []
        mp.setattr(hidden_start, "start_refresh", lambda: self.refreshes.append(1))
        self.shell = shell_mod
        with self.caplog.at_level(logging.INFO):
            with patch.object(takeover, "_select_port", return_value=(8484, False)):
                with patch.object(shell_mod, "_webview_available", return_value=True):
                    with patch.object(shell_mod, "_graceful_shutdown"):
                        with patch.object(shell_mod, "_wait_until_serving"):
                            with patch("the_one.interfaces.web.app.app", MagicMock()):
                                with patch("uvicorn.Server", return_value=MagicMock()):
                                    with patch("threading.Thread", return_value=MagicMock()):
                                        with patch.object(hidden_start.tray, "build_tray", _build):
                                            shell_mod.run_desktop(start_hidden=hidden)
                                            self.start_call = self.webview.start.call_args
                                            self.splash_kwargs = (
                                                self.webview.create_window.call_args_list[0].kwargs
                                            )
                                            boot = self.start_call.args[0]
                                            self.webview.create_window.side_effect = [self.main]
                                            if shell is not None:
                                                shell(self)
                                            boot()
        return self


@pytest.fixture()
def run(webview_mock, tmp_path, monkeypatch, caplog):
    yield Run(webview_mock, tmp_path, monkeypatch, caplog)
    state.reset()


# ── AC1: the flag reaches the session ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (["app"], False),
        (["app", "--hidden"], True),
        (["app", "--bogus"], False),
        (["app", "x", "--hidden"], True),
        (["--hidden"], None),  # not after `app`: the usage text, no app
        (["version", "--hidden"], None),
    ],
)
def test_cli_entry_passes_hidden_only_after_app(monkeypatch, argv, expected) -> None:
    import the_one.interfaces.app as app_mod
    from the_one import main

    calls: list = []
    monkeypatch.setattr(app_mod, "run", lambda **kw: calls.append(kw))
    monkeypatch.setattr(sys, "argv", ["the-one", *argv])
    try:
        main.cli_entry()
    except SystemExit:  # the usage text exits 1
        pass
    assert calls == ([] if expected is None else [{"start_hidden": expected}])


def test_session_receives_the_flag() -> None:
    from the_one.interfaces.desktop import shell

    assert shell.DesktopSession().start_hidden is False
    assert shell.DesktopSession(start_hidden=True).start_hidden is True


# ── AC2/AC3: the hidden start on each platform ───────────────────────────────────────────────


def test_hidden_with_a_tray_keeps_the_window_hidden(run) -> None:
    run.go(policy=boot_policy.LINUX)
    assert run.main.show.call_count == 0
    assert state.tray_running is True and state.tray_mode == "indicator"
    assert state.window_never_shown is True
    assert window_control.window_state()["visible"] is False
    assert run.session._icon is run.icon
    run.icon.run_detached.assert_called_once()
    # the splash: hidden, never shown, no wait on it, and the main window's page load closes it
    assert run.splash_kwargs["hidden"] is True
    run.splash.events.shown.wait.assert_not_called()
    run.splash.show.assert_not_called()
    run.main.events.loaded.fire()
    run.splash.destroy.assert_called_once()
    assert run.refreshes == [1]


def test_hidden_windows_with_a_tray_keeps_the_window_hidden(run) -> None:
    run.go(policy=boot_policy.WINDOWS)
    assert run.main.show.call_count == 0
    assert state.tray_running is True and state.tray_mode is None
    assert run.splash_kwargs["hidden"] is True
    assert window_control.window_state()["visible"] is False


def test_normal_launch_shows_then_wires_the_tray(run) -> None:
    order: list[str] = []
    run.main.show.side_effect = lambda: order.append("show")
    run.go(
        policy=boot_policy.LINUX,
        hidden=False,
        build=lambda **kw: order.append("tray") or run.icon,
    )
    assert order == ["show", "tray"]
    assert run.splash_kwargs["hidden"] is False
    run.splash.events.shown.wait.assert_called_once()
    assert state.tray_running is True and state.window_never_shown is False


def test_failed_tray_shows_the_window_and_wires_once(run) -> None:
    def boom(**kw):
        raise RuntimeError("no tray lib")

    run.go(policy=boot_policy.LINUX, build=boom)
    assert run.main.show.call_count == 1
    assert state.tray_mode == "failed" and state.tray_running is False
    assert len(run.built) == 1  # the tray callable is not run a second time
    assert run.session._icon is None
    assert state.window_never_shown is False
    assert window_control.window_state()["visible"] is True
    run.main.events.loaded.fire()
    run.splash.destroy.assert_called_once()  # a shown hidden start still closes the splash


def test_run_detached_raising_clears_the_icon(run) -> None:
    run.icon.run_detached.side_effect = RuntimeError("thread died")
    run.go(policy=boot_policy.WINDOWS)
    assert run.session._icon is None
    assert state.tray_running is False
    assert run.main.show.call_count == 1  # shown, and closing it now exits instead of hiding


def test_hidden_no_tray_on_linux_retries_then_shows(run) -> None:
    probes: list = []
    run.go(policy=boot_policy.LINUX, detect=lambda b: probes.append(1) or ("none", "no host"))
    assert len(probes) == 6  # 1 + 0.05 / 0.01 retries
    assert run.main.show.call_count == 1
    assert state.tray_mode == "none" and state.tray_running is False
    assert run.built == []


def test_normal_launch_probes_once(run) -> None:
    probes: list = []
    run.go(
        policy=boot_policy.LINUX,
        hidden=False,
        detect=lambda b: probes.append(1) or ("none", "no host"),
    )
    assert len(probes) == 1 and run.main.show.call_count == 1


def test_tray_appearing_on_the_third_probe_keeps_it_hidden(run) -> None:
    probes: list = []

    def detect(backend):
        probes.append(1)
        return ("indicator", "ok") if len(probes) == 3 else ("unavailable", "not yet")

    run.go(policy=boot_policy.LINUX, detect=detect)
    assert len(probes) == 3
    assert run.main.show.call_count == 0 and state.tray_running is True


def test_a_quit_during_the_retry_stops_it_at_once(run) -> None:
    probes: list = []

    def detect(backend):
        probes.append(1)
        if len(probes) == 2:
            state.quit_requested = True
        return "none", "no host"

    run.go(policy=boot_policy.LINUX, detect=detect)
    assert len(probes) == 2
    assert run.main.show.call_count == 0  # no flash of a window that is about to quit


def test_hidden_macos_never_shows_and_skips_the_page_wait(run, caplog) -> None:
    run.splash.events.loaded = _Event()
    run.go(policy=_policy(boot_policy.MACOS))
    assert run.main.show.call_count == 0
    assert state.tray_mode == "dock" and state.tray_running is False
    assert state.window_never_shown is True
    assert "main window shown after" not in caplog.text  # the wait loop did not run
    assert run.splash_kwargs["hidden"] is True
    assert run.splash.events.loaded.handlers == []  # its own `loaded` never shows the splash
    run.splash.show.assert_not_called()
    run.main.events.loaded.fire()
    run.splash.destroy.assert_called_once()


def test_normal_macos_launch_subscribes_the_splash(run) -> None:
    run.go(policy=_policy(boot_policy.MACOS), hidden=False)
    assert len(run.splash.events.loaded.handlers) == 1
    assert run.main.show.call_count == 1


def test_browser_fallback_ignores_the_flag(monkeypatch) -> None:
    import signal as signal_mod
    import webbrowser

    import the_one.interfaces.desktop.shell as shell_mod

    thread = MagicMock()
    with patch.object(takeover, "_select_port", return_value=(8484, False)):
        with patch.object(shell_mod, "_webview_available", return_value=False):
            with patch.object(shell_mod, "_graceful_shutdown"):
                with patch.object(shell_mod, "_wait_until_serving"):
                    with patch("the_one.interfaces.web.app.app", MagicMock()):
                        with patch("uvicorn.Server", return_value=MagicMock()):
                            with patch("threading.Thread", return_value=thread):
                                with patch.object(webbrowser, "open") as opened:
                                    with patch.object(signal_mod, "signal"):
                                        shell_mod.run_desktop(start_hidden=True)
    opened.assert_called_once()


# ── AC5: bringing it back ────────────────────────────────────────────────────────────────────


def test_tray_open_shows_the_never_shown_window(run) -> None:
    run.go(policy=boot_policy.LINUX)
    assert window_control.window_state()["visible"] is False
    run.session._on_show(run.icon)
    run.main.show.assert_called_once()
    assert window_control.window_state()["visible"] is True
    assert state.window_never_shown is False


def test_dock_reopen_shows_it_and_logs_once(run, monkeypatch, caplog) -> None:
    run.go(policy=_policy(boot_policy.MACOS))
    jobs: list = []
    monkeypatch.setattr(macos_dock, "_call_after", lambda fn: jobs.append(fn))
    with caplog.at_level(logging.INFO):
        macos_dock.handle_reopen(None, False)  # the decision reads ``state``, not the session
    assert caplog.text.count("ended the hidden start") == 1
    assert state.window_never_shown is False and len(jobs) == 1


def _geometry_session(monkeypatch, tmp_path):
    import the_one.interfaces.desktop.shell as shell_mod

    monkeypatch.setattr(shell_mod.settings, "data_dir", tmp_path)
    monkeypatch.setattr(window_control, "_is_gtk_backend", lambda: False)
    state.reset()
    window = MagicMock()
    window.width, window.height, window.x, window.y = 900, 700, 10, 20
    window.events.shown.is_set.return_value = True
    return shell_mod.DesktopSession(), window, tmp_path / "window-state.json"


def test_never_shown_geometry_is_not_saved(monkeypatch, tmp_path) -> None:
    session, window, path = _geometry_session(monkeypatch, tmp_path)
    state.window_never_shown = True
    session._save_current_geometry(window)
    assert not path.exists()
    state.window_never_shown = False
    session._save_current_geometry(window)
    assert json.loads(path.read_text())["width"] == 900


def test_quit_from_the_tray_before_the_first_show_leaves_the_state_alone(
    monkeypatch, tmp_path
) -> None:
    session, window, path = _geometry_session(monkeypatch, tmp_path)
    path.write_text('{"width": 1, "height": 2}')
    monkeypatch.setattr(state, "desktop_window", window)
    state.window_never_shown = True
    session._on_closing()  # what the destroy would run
    session._on_quit(None)
    assert path.read_text() == '{"width": 1, "height": 2}'


def test_geometry_saves_again_after_each_way_of_showing_it(monkeypatch, tmp_path) -> None:
    session, window, path = _geometry_session(monkeypatch, tmp_path)
    monkeypatch.setattr(state, "desktop_window", window)

    def saved() -> bool:
        path.unlink(missing_ok=True)
        session._save_current_geometry(window)
        return path.exists()

    state.window_never_shown = True
    session._on_show(None)
    assert saved()

    state.window_never_shown = True
    assert window_control.focus_window() is True
    assert saved()

    state.window_never_shown = True
    monkeypatch.setattr(state, "policy", dataclasses.replace(state.policy, focus_via_dock=True))
    monkeypatch.setattr(macos_dock, "_call_after", lambda fn: None)
    assert window_control.focus_window() is True  # macOS: activate clears it
    assert saved()


def test_gtk_activation_path_marks_it_visible(monkeypatch) -> None:
    state.reset()
    monkeypatch.setattr(state, "desktop_window", MagicMock())
    monkeypatch.setattr(window_control, "_is_gtk_backend", lambda: True)
    monkeypatch.setattr(window_control, "_gtk_activate", lambda w, t: None)
    state.window_never_shown = True
    assert window_control.focus_window("tokentoken") is True
    assert state.window_never_shown is False


# ── tray callable unit cases ─────────────────────────────────────────────────────────────────


def _session():
    return SimpleNamespace(_icon=None, _on_show=lambda i: None, _on_quit=lambda i: None)


def test_wire_tray_records_false_in_dock_mode(monkeypatch) -> None:
    state.reset()
    sess = _session()
    assert hidden_start.wire_tray(sess, boot_policy.MACOS) is False
    assert state.tray_running is False and sess._icon is None


def test_wire_tray_assigns_the_icon_before_run_detached(monkeypatch) -> None:
    state.reset()
    sess = _session()
    seen: list = []
    icon = MagicMock()
    icon.run_detached.side_effect = lambda: seen.append(sess._icon)
    monkeypatch.setattr(hidden_start.tray, "build_tray", lambda **kw: icon)
    assert hidden_start.wire_tray(sess, boot_policy.WINDOWS) is True
    assert seen == [icon] and state.tray_running is True


# ── AC8: refresh at launch ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("frozen", [True, False])
def test_start_refresh_runs_on_a_thread_only_when_frozen(monkeypatch, frozen) -> None:
    from the_one.platform import autostart, env

    started: list = []
    monkeypatch.setattr(env, "is_frozen", lambda: frozen)
    monkeypatch.setattr(
        hidden_start,
        "_RealThread",
        lambda target, daemon, name: SimpleNamespace(
            start=lambda: started.append((target, daemon))
        ),
    )
    hidden_start.start_refresh()
    assert started == ([(autostart.refresh, True)] if frozen else [])


def test_run_starts_the_refresh_after_publishing(run) -> None:
    order: list = []
    real_publish = state.publish_window
    run.mp.setattr(state, "publish_window", lambda w: order.append("publish") or real_publish(w))
    run.go(policy=boot_policy.LINUX)
    assert run.refreshes == [1] and order == ["publish"]
