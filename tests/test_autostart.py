"""Start at sign-in module (sortie 27 leg 1): the three backends against fake roots.

Every environment input is passed explicitly; nothing here reads the host's real platform,
``$APPIMAGE``, config folder, home or registry.
"""

from __future__ import annotations

import importlib.util
import os
import plistlib
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from the_one.platform import autostart
from the_one.platform.autostart import (
    AutostartError,
    AutostartUnsupported,
    disable,
    enable,
    launch_command,
    registered_target,
    status,
)

REPO = Path(__file__).resolve().parents[1]
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
WIN_EXE = r"C:\Program Files\GleepGlorp AI\the-one.exe"
WIN_GUI = r"C:\Program Files\GleepGlorp AI\the-one-app.exe"


class FakeRegistry:
    """An in-memory registry: ``{(key, name): (value, type)}``."""

    def __init__(self) -> None:
        self.values: dict[tuple[str, str], tuple[object, int]] = {}

    def get(self, key, name):
        return self.values.get((key, name))

    def set_string(self, key, name, value):
        self.values[(key, name)] = (value, 1)

    def delete(self, key, name):
        self.values.pop((key, name), None)


def win(reg: FakeRegistry, **extra):
    return dict(
        platform="win32", frozen=True, executable=WIN_EXE, registry=reg, home="/nowhere", **extra
    )


# --- AC6: the literals equal packaging/product.toml ---------------------------------------


def test_literals_match_product_toml():
    p = tomllib.loads((REPO / "packaging" / "product.toml").read_text(encoding="utf-8"))
    assert autostart.DISPLAY_NAME == p["display_name"]
    assert autostart.DESKTOP_ID == p["linux"]["desktop_id"]
    assert autostart.APPIMAGE_DESKTOP_ID == p["linux"]["appimage_desktop_id"]
    assert autostart.APP_ID == p["app_id"]
    assert autostart.GUI_EXECUTABLE == p["windows"]["gui_executable"]
    assert autostart.CLI_EXECUTABLE == p["linux"]["executable"]
    assert autostart.LINUX_INSTALL_DIR == p["linux"]["install_dir"]


# --- AC1: unsupported ---------------------------------------------------------------------


@pytest.mark.parametrize("platform", ["win32", "linux", "darwin"])
def test_source_run_is_unsupported_and_refuses_to_write(platform, tmp_path):
    kw = dict(platform=platform, frozen=False, executable="/venv/bin/python", home=tmp_path)
    assert status(**kw) == autostart.AutostartStatus(False, False, "source")
    for fn in (enable, disable):
        with pytest.raises(AutostartUnsupported) as e:
            fn(**kw)
        assert e.value.reason == "source"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "exe",
    [
        "/Volumes/GleepGlorp AI/GleepGlorp AI.app/Contents/MacOS/the-one",
        "/private/var/folders/x/AppTranslocation/ABC/d/GleepGlorp AI.app/Contents/MacOS/the-one",
        "/opt/the-one",
    ],
)
def test_macos_not_installed(exe, tmp_path):
    kw = dict(platform="darwin", frozen=True, executable=exe, home=tmp_path)
    assert status(**kw) == autostart.AutostartStatus(False, False, "not_installed")
    with pytest.raises(AutostartUnsupported):
        enable(**kw)
    assert list(tmp_path.iterdir()) == []


def test_linux_frozen_outside_install_dir_without_appimage(tmp_path):
    kw = dict(
        platform="linux",
        frozen=True,
        executable="/home/u/dist/the-one",
        appimage=None,
        xdg_config_home=str(tmp_path),
        home=tmp_path,
    )
    assert status(**kw).reason == "not_installed"
    with pytest.raises(AutostartUnsupported):
        enable(**kw)
    assert list(tmp_path.iterdir()) == []


# --- AC2: Windows -------------------------------------------------------------------------


def test_windows_enable_writes_run_value_and_clears_approved():
    reg = FakeRegistry()
    reg.values[(APPROVED, "GleepGlorp AI")] = (bytes([3, 0, 0, 0]), 3)
    st = enable(**win(reg))
    assert reg.values[(RUN, "GleepGlorp AI")] == (f'"{WIN_GUI}" --hidden', 1)
    assert (APPROVED, "GleepGlorp AI") not in reg.values
    assert st == autostart.AutostartStatus(True, True, None)
    assert launch_command(**win(reg)) == [WIN_GUI, "--hidden"]
    assert registered_target(**win(reg)) == WIN_GUI


def test_windows_disable_deletes_both_and_missing_is_fine():
    reg = FakeRegistry()
    assert disable(**win(reg)).enabled is False  # nothing there: no error
    enable(**win(reg))
    reg.values[(APPROVED, "GleepGlorp AI")] = (bytes([2]), 3)
    assert disable(**win(reg)).enabled is False
    assert reg.values == {}


@pytest.mark.parametrize(
    "approved, expected",
    [
        (bytes([2, 0, 0, 0]), True),  # Windows' "enabled"
        (bytes([6, 0, 0, 0]), True),  # "enabled by the user"
        (bytes([3, 0, 0, 0]), False),  # "disabled" (StartupApproved first-byte rule)
        (bytes([1]), False),
        (b"", True),
        (None, True),
    ],
)
def test_windows_startup_approved_first_byte(approved, expected):
    reg = FakeRegistry()
    reg.values[(RUN, "GleepGlorp AI")] = (f'"{WIN_GUI}" --hidden', 1)
    if approved is not None:
        reg.values[(APPROVED, "GleepGlorp AI")] = (approved, 3)
    assert status(**win(reg)).enabled is expected


def test_windows_non_binary_approved_value_is_ignored():
    reg = FakeRegistry()
    reg.values[(RUN, "GleepGlorp AI")] = (f'"{WIN_GUI}" --hidden', 1)
    reg.values[(APPROVED, "GleepGlorp AI")] = ("3", 1)
    assert status(**win(reg)).enabled is True


def test_windows_no_run_value_is_off_even_with_approved():
    reg = FakeRegistry()
    reg.values[(APPROVED, "GleepGlorp AI")] = (bytes([2]), 3)
    assert status(**win(reg)).enabled is False
    assert registered_target(**win(reg)) is None


def test_windows_os_error_becomes_autostart_error():
    class Broken(FakeRegistry):
        def set_string(self, key, name, value):
            raise PermissionError("access denied")

    with pytest.raises(AutostartError, match="access denied"):
        enable(**win(Broken()))


def test_module_imports_without_winreg():
    assert "winreg" not in sys.modules or sys.platform == "win32"
    src = (REPO / "the_one" / "platform" / "autostart.py").read_text(encoding="utf-8")
    top = [ln for ln in src.splitlines() if ln.startswith(("import winreg", "from winreg"))]
    assert top == []


# --- AC3: Linux ---------------------------------------------------------------------------


def lin(tmp_path, appimage=None, executable="/opt/gleepglorp-ai/the-one", xdg="default"):
    return dict(
        platform="linux",
        frozen=True,
        executable=executable,
        appimage=appimage,
        xdg_config_home=str(tmp_path / "cfg") if xdg == "default" else xdg,
        home=tmp_path / "home",
    )


def test_linux_deb_entry(tmp_path):
    kw = lin(tmp_path)
    st = enable(**kw)
    f = tmp_path / "cfg" / "autostart" / "gleepglorp-ai.desktop"
    assert st.enabled is True
    text = f.read_text()
    assert text.splitlines()[0] == "[Desktop Entry]"
    for line in (
        "Type=Application",
        "Name=GleepGlorp AI",
        "Icon=gleepglorp-ai",
        "Exec=/usr/bin/the-one app --hidden",
        "TryExec=/usr/bin/the-one",
        "X-GNOME-Autostart-enabled=true",
    ):
        assert line in text.splitlines()
    assert launch_command(**kw) == ["/usr/bin/the-one", "app", "--hidden"]
    assert registered_target(**kw) == "/usr/bin/the-one"
    assert not list(f.parent.glob(".autostart.*"))  # the temp file was renamed away


def test_linux_appimage_entry_and_variants_are_separate(tmp_path):
    img = "/home/u/Apps/GleepGlorp_AI-1.0-x86_64.AppImage"
    kw = lin(tmp_path, appimage=img, executable="/tmp/.mount_abc/usr/lib/x/the-one")
    assert enable(**kw).enabled is True
    f = tmp_path / "cfg" / "autostart" / "gleepglorp-ai-appimage.desktop"
    lines = f.read_text().splitlines()
    assert f'Exec="{img}" app --hidden' in lines
    assert f"TryExec={img}" in lines
    assert "Icon=gleepglorp-ai-appimage" in lines
    assert registered_target(**kw) == img
    # the .deb variant reads and writes only its own file
    deb = lin(tmp_path)
    assert status(**deb).enabled is False
    enable(**deb)
    assert disable(**kw).enabled is False
    assert not f.exists()
    assert (tmp_path / "cfg" / "autostart" / "gleepglorp-ai.desktop").exists()


def test_linux_disable_removes_file_and_never_writes_hidden(tmp_path):
    kw = lin(tmp_path)
    enable(**kw)
    disable(**kw)
    assert list((tmp_path / "cfg" / "autostart").iterdir()) == []
    assert disable(**kw).enabled is False  # again: no error


@pytest.mark.parametrize("line", ["Hidden=true", "X-GNOME-Autostart-enabled=false"])
def test_linux_hand_disabled_file_reads_as_off(tmp_path, line):
    kw = lin(tmp_path)
    enable(**kw)
    f = tmp_path / "cfg" / "autostart" / "gleepglorp-ai.desktop"
    f.write_text(f.read_text().replace("X-GNOME-Autostart-enabled=true", "") + line + "\n")
    assert status(**kw).enabled is False


def test_linux_xdg_config_home_rules(tmp_path):
    enable(**lin(tmp_path, xdg=str(tmp_path / "x")))
    assert (tmp_path / "x" / "autostart" / "gleepglorp-ai.desktop").exists()
    # relative or empty falls back to ~/.config
    enable(**lin(tmp_path, xdg="relative/dir"))
    enable(**lin(tmp_path, xdg=None))
    assert (tmp_path / "home" / ".config" / "autostart" / "gleepglorp-ai.desktop").exists()
    assert not (tmp_path / "relative").exists()


def test_linux_target_falls_back_to_exec_first_word(tmp_path):
    kw = lin(tmp_path)
    f = tmp_path / "cfg" / "autostart" / "gleepglorp-ai.desktop"
    f.parent.mkdir(parents=True)
    f.write_text("[Desktop Entry]\nType=Application\nExec=/bin/other app --hidden\n")
    assert registered_target(**kw) == "/bin/other"
    assert status(**kw).enabled is True


@pytest.mark.parametrize("bad", ["/x/new\nline.AppImage", "/x/tab\there.AppImage"])
def test_linux_control_character_path_is_refused_before_writing(tmp_path, bad):
    kw = lin(tmp_path, appimage=bad)
    with pytest.raises(AutostartError, match="control character"):
        enable(**kw)
    assert not (tmp_path / "cfg").exists()


def test_exec_quote_rules():
    assert autostart.exec_quote("/a b/c") == '"/a b/c"'
    assert autostart.exec_quote("/p%q") == '"/p%%q"'
    assert autostart.exec_quote('/q"d$`x\\y') == '"/q\\\\"d\\\\$\\\\`x\\\\\\\\y"'


def _apprun(tmp_path):
    """Render the real AppRun with its own render module and run it against a fake AppDir."""
    spec = importlib.util.spec_from_file_location("packaging_render", REPO / "packaging/render.py")
    render = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = render
    spec.loader.exec_module(render)
    linux = REPO / "packaging" / "linux"
    values = render.load(REPO)
    appdir = tmp_path / "appdir"
    stub = appdir / "usr" / "lib" / values["package"] / values["executable"]
    stub.parent.mkdir(parents=True)
    stub.write_text("#!/bin/sh\nexit 0\n")
    stub.chmod(0o755)
    share = appdir / "usr" / "share" / values["package"]
    share.mkdir(parents=True)
    (share / "integration.desktop.in").write_text(
        render.render((linux / "appimage.desktop.in").read_text(encoding="utf-8"), values),
        encoding="utf-8",
    )
    (appdir / f"{values['desktop_id']}.png").write_bytes(b"png")
    run = appdir / "AppRun"
    run.write_text(render.render((linux / "AppRun.in").read_text(encoding="utf-8"), values))
    run.chmod(0o755)
    return run, appdir, values


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX sh")
@pytest.mark.parametrize(
    "name", ["plain", "a b", "p%c", 'q"uote', "d$ollar", "back\\slash", 'all a b%c"d$e\\f`g']
)
def test_appimage_quoting_matches_apprun_awk(tmp_path, name):
    run, appdir, values = _apprun(tmp_path)
    img = tmp_path / "My Apps" / f"{name}.AppImage"
    img.parent.mkdir()
    img.write_bytes(b"x")
    data = tmp_path / "data"
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path / "h"),
        "XDG_DATA_HOME": str(data),
        "APPDIR": str(appdir),
        "APPIMAGE": str(img),
    }
    r = subprocess.run(["sh", str(run), "app"], env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stderr
    menu = (data / "applications" / f"{values['appimage_desktop_id']}.desktop").read_text()
    menu_exec = next(ln for ln in menu.splitlines() if ln.startswith("Exec=") and " app" in ln)
    menu_try = next(ln for ln in menu.splitlines() if ln.startswith("TryExec="))

    kw = lin(tmp_path, appimage=str(img))
    enable(**kw)
    mine = (tmp_path / "cfg" / "autostart" / "gleepglorp-ai-appimage.desktop").read_text()
    lines = mine.splitlines()
    assert lines.count(menu_exec + " --hidden") == 1
    assert menu_try in lines
    assert registered_target(**kw) == str(img)


# --- AC4: macOS ---------------------------------------------------------------------------

MAC_EXE = "/Applications/GleepGlorp AI.app/Contents/MacOS/the-one"


def mac(tmp_path, exe=MAC_EXE):
    return dict(platform="darwin", frozen=True, executable=exe, home=tmp_path)


def test_macos_plist(tmp_path):
    kw = mac(tmp_path)
    assert status(**kw) == autostart.AutostartStatus(True, False, None)
    assert enable(**kw).enabled is True
    f = tmp_path / "Library" / "LaunchAgents" / "ai.gleepglorp.GleepGlorpAI.login.plist"
    data = plistlib.loads(f.read_bytes())
    assert data == {
        "Label": "ai.gleepglorp.GleepGlorpAI.login",
        "ProgramArguments": [
            "/usr/bin/open",
            "-g",
            "-a",
            "/Applications/GleepGlorp AI.app",
            "--args",
            "app",
            "--hidden",
        ],
        "RunAtLoad": True,
        "LimitLoadToSessionType": "Aqua",
    }
    assert launch_command(**kw) == data["ProgramArguments"]
    assert registered_target(**kw) == "/Applications/GleepGlorp AI.app"
    assert not list(f.parent.glob(".autostart.*"))
    assert disable(**kw).enabled is False
    assert not f.exists()


def test_macos_enable_never_calls_launchctl(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("launchctl must not run")

    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "Popen", boom)
    enable(**mac(tmp_path))


# --- AC7 / defaults -----------------------------------------------------------------------


def test_registered_target_none_without_entry(tmp_path):
    assert registered_target(**lin(tmp_path)) is None
    assert registered_target(**mac(tmp_path)) is None


def test_platform_name():
    assert [autostart.platform_name(p) for p in ("win32", "darwin", "linux", "freebsd")] == [
        "windows",
        "macos",
        "linux",
        "linux",
    ]


# --- refresh at launch (sortie 27 leg 2, DD5) -----------------------------------------------


def _win_run(reg, target, flag=" --hidden"):
    reg.values[(RUN, autostart.DISPLAY_NAME)] = (f'"{target}"{flag}', 1)


def test_refresh_windows_rewrites_a_missing_target():
    reg = FakeRegistry()
    _win_run(reg, r"C:\gone\the-one-app.exe")
    assert autostart.refresh(**win(reg)) is True
    assert reg.values[(RUN, autostart.DISPLAY_NAME)][0] == f'"{WIN_GUI}" --hidden'


def test_refresh_windows_leaves_another_existing_target(tmp_path):
    other = tmp_path / "the-one-app.exe"
    other.write_bytes(b"")
    reg = FakeRegistry()
    _win_run(reg, str(other))
    before = dict(reg.values)
    assert autostart.refresh(**win(reg)) is False
    assert reg.values == before


def test_refresh_windows_creates_nothing_without_an_entry():
    reg = FakeRegistry()
    assert autostart.refresh(**win(reg)) is False
    assert reg.values == {}


def test_refresh_windows_leaves_an_entry_marked_off():
    reg = FakeRegistry()
    _win_run(reg, r"C:\gone\the-one-app.exe")
    reg.values[(APPROVED, autostart.DISPLAY_NAME)] = (bytes([3]) + bytes(11), 3)
    before = dict(reg.values)
    assert autostart.refresh(**win(reg)) is False
    assert reg.values == before


def test_refresh_swallows_a_raising_backend(caplog):
    class Boom(FakeRegistry):
        def get(self, key, name):
            raise OSError("registry is locked")

    with caplog.at_level("WARNING"):
        assert autostart.refresh(**win(Boom())) is False
    assert "refresh failed" in caplog.text


def test_refresh_linux_rewrites_a_missing_appimage(tmp_path):
    gone, now = tmp_path / "old.AppImage", tmp_path / "new.AppImage"
    now.write_bytes(b"")
    enable(**lin(tmp_path, appimage=str(gone), executable=str(gone)))
    kw = lin(tmp_path, appimage=str(now), executable=str(now))
    assert registered_target(**kw) == str(gone)
    assert autostart.refresh(**kw) is True
    assert registered_target(**kw) == str(now)


def test_refresh_linux_leaves_another_existing_target(tmp_path):
    first, second = tmp_path / "a.AppImage", tmp_path / "b.AppImage"
    first.write_bytes(b"")
    second.write_bytes(b"")
    enable(**lin(tmp_path, appimage=str(first), executable=str(first)))
    kw = lin(tmp_path, appimage=str(second), executable=str(second))
    assert autostart.refresh(**kw) is False
    assert registered_target(**kw) == str(first)


def test_refresh_linux_creates_nothing_without_an_entry(tmp_path):
    kw = lin(tmp_path)
    assert autostart.refresh(**kw) is False
    assert not (tmp_path / "cfg").exists()


def test_refresh_linux_leaves_a_hand_disabled_entry(tmp_path):
    gone = tmp_path / "old.AppImage"
    enable(**lin(tmp_path, appimage=str(gone), executable=str(gone)))
    entry = tmp_path / "cfg" / "autostart" / "gleepglorp-ai-appimage.desktop"
    entry.write_text(entry.read_text() + "Hidden=true\n")
    now = tmp_path / "new.AppImage"
    now.write_bytes(b"")
    before = entry.read_text()
    assert autostart.refresh(**lin(tmp_path, appimage=str(now), executable=str(now))) is False
    assert entry.read_text() == before


def test_refresh_linux_swallows_an_unwritable_folder(tmp_path):
    gone, now = tmp_path / "old.AppImage", tmp_path / "new.AppImage"
    now.write_bytes(b"")
    enable(**lin(tmp_path, appimage=str(gone), executable=str(gone)))
    folder = tmp_path / "cfg" / "autostart"
    folder.chmod(0o500)
    try:
        if os.access(folder, os.W_OK):
            pytest.skip("the folder is writable anyway (running as root)")
        assert autostart.refresh(**lin(tmp_path, appimage=str(now), executable=str(now))) is False
    finally:
        folder.chmod(0o700)


def _app(tmp_path, name):
    app = tmp_path / f"{name}.app"
    (app / "Contents" / "MacOS").mkdir(parents=True)
    return app, str(app / "Contents" / "MacOS" / "the-one")


def test_refresh_macos_rewrites_a_missing_bundle_and_leaves_an_existing_one(tmp_path):
    old, old_exe = _app(tmp_path, "Old")
    new, new_exe = _app(tmp_path, "New")
    enable(**mac(tmp_path, old_exe))
    assert autostart.refresh(**mac(tmp_path, new_exe)) is False  # Old still exists
    assert registered_target(**mac(tmp_path, new_exe)) == str(old)
    (old / "Contents" / "MacOS").rmdir()
    (old / "Contents").rmdir()
    old.rmdir()
    assert autostart.refresh(**mac(tmp_path, new_exe)) is True
    assert registered_target(**mac(tmp_path, new_exe)) == str(new)


def test_refresh_macos_creates_nothing_without_an_entry(tmp_path):
    _, exe = _app(tmp_path, "New")
    assert autostart.refresh(**mac(tmp_path, exe)) is False
    assert not (tmp_path / "Library").exists()


def test_refresh_unsupported_source_does_nothing(tmp_path):
    kw = dict(platform="linux", frozen=False, executable="/venv/bin/python", home=tmp_path)
    assert autostart.refresh(**kw) is False
