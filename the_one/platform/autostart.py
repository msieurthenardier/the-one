"""Start at sign-in: the packaged app's own operating-system entry (sortie 27, DD1-DD3).

The OS entry is the one source of truth; nothing is stored by the app. One small backend per OS
reads, writes and removes it:

* Windows: the ``GleepGlorp AI`` value under ``HKCU\\...\\Run``, plus a read of
  ``...\\Explorer\\StartupApproved\\Run`` (where Windows records a person's switch-off).
* Linux: ``<XDG config>/autostart/<desktop id>.desktop``, one file per variant (.deb, AppImage).
* macOS: a launch agent plist in ``~/Library/LaunchAgents``.

Supported only in a packaged build: from source the module refuses (``reason="source"``), so a
checkout's venv path is never registered. Every input that comes from the environment is a
keyword parameter whose default is the real value, so tests pin them and never touch the host's
real registry, config folder or home. ``winreg`` is imported only inside the real-registry class,
so the module imports everywhere.
"""

from __future__ import annotations

import logging
import ntpath
import os
import plistlib
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger(__name__)

# Names held once here and pinned equal to ``packaging/product.toml`` by
# ``tests/test_autostart.py`` (nothing in the running app reads that file).
DISPLAY_NAME = "GleepGlorp AI"  # display_name; also the Windows Run value name
DESKTOP_ID = "gleepglorp-ai"  # [linux] desktop_id (the .deb entry and icon)
APPIMAGE_DESKTOP_ID = "gleepglorp-ai-appimage"  # [linux] appimage_desktop_id
APP_ID = "ai.gleepglorp.GleepGlorpAI"  # app_id; the macOS launch agent label is APP_ID + ".login"
GUI_EXECUTABLE = "the-one-app"  # [windows] gui_executable (no .exe)
CLI_EXECUTABLE = "the-one"  # [linux] executable (the /usr/bin symlink name)
LINUX_INSTALL_DIR = "/opt/gleepglorp-ai"  # [linux] install_dir

HIDDEN_FLAG = "--hidden"
_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
_APPROVED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"
_REG_BINARY = 3  # winreg.REG_BINARY, held here so the module imports without winreg


class AutostartError(Exception):
    """Writing or reading the entry failed; the message is the OS's."""


class AutostartUnsupported(AutostartError):  # noqa: N818 (the name the leg's contract fixes)
    """This build or session cannot register an entry; ``reason`` says why."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"unsupported ({reason})")
        self.reason = reason


@dataclass(frozen=True)
class AutostartStatus:
    supported: bool
    enabled: bool
    reason: str | None = None


class _Registry(Protocol):
    def get(self, key: str, name: str) -> tuple[object, int] | None: ...
    def set_string(self, key: str, name: str, value: str) -> None: ...
    def delete(self, key: str, name: str) -> None: ...


class _WinReg:
    """The real per-user registry. ``winreg`` is imported inside each method."""

    def get(self, key: str, name: str) -> tuple[object, int] | None:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_READ) as k:
                return winreg.QueryValueEx(k, name)
        except FileNotFoundError:
            return None

    def set_string(self, key: str, name: str, value: str) -> None:
        import winreg

        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_WRITE) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)

    def delete(self, key: str, name: str) -> None:
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, name)
        except FileNotFoundError:
            return


@dataclass(frozen=True)
class _Env:
    platform: str
    frozen: bool
    executable: str
    appimage: str | None
    xdg_config_home: str | None
    home: str
    registry: _Registry


_UNSET: Any = object()


def _env(
    platform: str | None = None,
    frozen: bool | None = None,
    executable: str | None = None,
    appimage: Any = _UNSET,
    xdg_config_home: Any = _UNSET,
    home: str | os.PathLike[str] | None = None,
    registry: _Registry | None = None,
) -> _Env:
    from the_one.platform.env import is_frozen

    return _Env(
        platform=sys.platform if platform is None else platform,
        frozen=is_frozen() if frozen is None else frozen,
        executable=sys.executable if executable is None else executable,
        appimage=(os.environ.get("APPIMAGE") or None) if appimage is _UNSET else appimage,
        xdg_config_home=(
            os.environ.get("XDG_CONFIG_HOME") if xdg_config_home is _UNSET else xdg_config_home
        ),
        home=str(Path.home()) if home is None else str(home),
        registry=_WinReg() if registry is None else registry,
    )


def platform_name(platform: str | None = None) -> str:
    """``windows``, ``macos`` or ``linux`` for a ``sys.platform`` value."""
    p = sys.platform if platform is None else platform
    return {"win32": "windows", "darwin": "macos"}.get(p, "linux")


# --- atomic write ------------------------------------------------------------------------


def _write_atomic(path: Path, data: bytes) -> None:
    """Write ``data`` to a temporary file beside ``path``, then rename it into place."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".autostart.")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.chmod(tmp, 0o644)
            os.replace(tmp, path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise AutostartError(str(exc)) from exc


def _remove(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError as exc:
        raise AutostartError(str(exc)) from exc


# --- Windows -----------------------------------------------------------------------------


def _first_word(command: str) -> str | None:
    """The program of a Run-style command line: a quoted path, or the text up to a space."""
    command = command.strip()
    if not command:
        return None
    if command.startswith('"'):
        end = command.find('"', 1)
        return command[1:end] if end > 0 else command[1:]
    return command.split(" ", 1)[0]


class _WindowsBackend:
    def __init__(self, env: _Env) -> None:
        self.reg = env.registry
        self.exe = ntpath.join(ntpath.dirname(env.executable), GUI_EXECUTABLE + ".exe")

    def command(self) -> list[str]:
        return [self.exe, HIDDEN_FLAG]

    def _run_value(self) -> str | None:
        got = self.reg.get(_RUN_KEY, DISPLAY_NAME)
        if got is None or not isinstance(got[0], str):
            return None
        return got[0]

    def read(self) -> bool | None:
        if self._run_value() is None:
            return None
        approved = self.reg.get(_APPROVED_KEY, DISPLAY_NAME)
        if approved is not None:
            data, kind = approved
            # Windows writes 0x02 or 0x06 for on and 0x03 for off: an odd first byte is off.
            if kind == _REG_BINARY and isinstance(data, bytes | bytearray) and len(data) > 0:
                return data[0] % 2 == 0
        return True

    def write(self, command: list[str]) -> None:
        value = f'"{command[0]}" ' + " ".join(command[1:])
        try:
            self.reg.set_string(_RUN_KEY, DISPLAY_NAME, value.rstrip())
            self.reg.delete(_APPROVED_KEY, DISPLAY_NAME)
        except OSError as exc:
            raise AutostartError(str(exc)) from exc

    def remove(self) -> None:
        try:
            self.reg.delete(_RUN_KEY, DISPLAY_NAME)
            self.reg.delete(_APPROVED_KEY, DISPLAY_NAME)
        except OSError as exc:
            raise AutostartError(str(exc)) from exc

    def target(self) -> str | None:
        value = self._run_value()
        return _first_word(value) if value else None


# --- Linux -------------------------------------------------------------------------------


def _string_layer(s: str) -> str:
    """The Desktop Entry string layer: every backslash doubled."""
    return s.replace("\\", "\\\\")


def exec_quote(path: str) -> str:
    """An ``Exec`` argument for ``path``, by the rules of ``packaging/linux/AppRun.in``.

    Exec layer (backslash before ``"`` `` ` `` ``$`` ``\\``), then the string layer (backslashes
    doubled), then ``%`` becomes ``%%``, all wrapped in double quotes.
    """
    out = "".join("\\" + c if c in '"`$\\' else c for c in path)
    return '"' + _string_layer(out).replace("%", "%%") + '"'


def _has_control(s: str) -> bool:
    return any(ord(c) < 0x20 or ord(c) == 0x7F for c in s)


def _unstring(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s) and s[i + 1] == "\\":
            i += 1
        out.append(s[i])
        i += 1
    return "".join(out)


def _desktop_entry(path: Path) -> dict[str, str] | None:
    """The ``[Desktop Entry]`` keys of ``path``, or None when the file is missing or unreadable."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    keys: dict[str, str] = {}
    in_entry = False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            in_entry = line == "[Desktop Entry]"
        elif in_entry and "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            keys.setdefault(k.strip(), v.strip())
    return keys


class _LinuxBackend:
    def __init__(self, env: _Env) -> None:
        xdg = env.xdg_config_home
        config = Path(xdg) if xdg and os.path.isabs(xdg) else Path(env.home) / ".config"
        self.appimage = env.appimage
        self.desktop_id = APPIMAGE_DESKTOP_ID if env.appimage else DESKTOP_ID
        self.path = config / "autostart" / f"{self.desktop_id}.desktop"

    def command(self) -> list[str]:
        program = self.appimage or f"/usr/bin/{CLI_EXECUTABLE}"
        return [program, "app", HIDDEN_FLAG]

    def read(self) -> bool | None:
        keys = _desktop_entry(self.path)
        if keys is None:
            return None
        if keys.get("Hidden", "").lower() == "true":
            return False
        return keys.get("X-GNOME-Autostart-enabled", "true").lower() != "false"

    def write(self, command: list[str]) -> None:
        program = command[0]
        if _has_control(program):
            # a newline would inject a key into the .desktop file; AppRun.in refuses it too
            raise AutostartError("the program path contains a control character")
        if self.appimage:
            exec_line = " ".join([exec_quote(program), *command[1:]])
            try_exec = _string_layer(program)
        else:
            exec_line = " ".join(command)
            try_exec = program
        lines = [
            "[Desktop Entry]",
            "Type=Application",
            f"Name={DISPLAY_NAME}",
            f"Icon={self.desktop_id}",
            f"Exec={exec_line}",
            f"TryExec={try_exec}",
            "Terminal=false",
            "X-GNOME-Autostart-enabled=true",
            "",
        ]
        _write_atomic(self.path, "\n".join(lines).encode("utf-8"))

    def remove(self) -> None:
        _remove(self.path)

    def target(self) -> str | None:
        keys = _desktop_entry(self.path)
        if keys is None:
            return None
        if keys.get("TryExec"):
            return _unstring(keys["TryExec"])
        first = keys.get("Exec", "")
        if first.startswith('"'):
            # undo the string layer, then the Exec layer, up to the closing quote
            body, out, i = _unstring(first[1:]), [], 0
            while i < len(body) and body[i] != '"':
                if body[i] == "\\" and i + 1 < len(body):
                    i += 1
                out.append(body[i])
                i += 1
            return "".join(out) or None
        return first.split(" ", 1)[0] or None


# --- macOS -------------------------------------------------------------------------------


def _app_bundle(executable: str) -> str | None:
    """``…/X.app`` from ``…/X.app/Contents/MacOS/the-one``, or None."""
    parts = executable.split("/")
    for i, part in enumerate(parts):
        if part.endswith(".app") and i > 0:
            return "/".join(parts[: i + 1])
    return None


class _MacBackend:
    label = APP_ID + ".login"

    def __init__(self, env: _Env) -> None:
        self.app = _app_bundle(env.executable)
        self.path = Path(env.home) / "Library" / "LaunchAgents" / f"{self.label}.plist"

    def command(self) -> list[str]:
        return ["/usr/bin/open", "-g", "-a", self.app or "", "--args", "app", HIDDEN_FLAG]

    def _plist(self) -> dict[str, Any] | None:
        try:
            with open(self.path, "rb") as fh:
                data = plistlib.load(fh)
        except (OSError, plistlib.InvalidFileException, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def read(self) -> bool | None:
        return None if self._plist() is None else True

    def write(self, command: list[str]) -> None:
        data = {
            "Label": self.label,
            "ProgramArguments": command,
            "RunAtLoad": True,
            "LimitLoadToSessionType": "Aqua",
        }
        _write_atomic(self.path, plistlib.dumps(data))

    def remove(self) -> None:
        _remove(self.path)

    def target(self) -> str | None:
        args = (self._plist() or {}).get("ProgramArguments")
        if isinstance(args, list) and "-a" in args and args.index("-a") + 1 < len(args):
            return str(args[args.index("-a") + 1])
        return None


# --- public surface ----------------------------------------------------------------------


def _unsupported_reason(env: _Env) -> str | None:
    if not env.frozen:
        return "source"
    if platform_name(env.platform) == "macos":
        app = _app_bundle(env.executable)
        if app is None or app.startswith("/Volumes/") or "/AppTranslocation/" in env.executable:
            return "not_installed"
    elif platform_name(env.platform) == "linux":
        if not env.appimage and not env.executable.startswith(LINUX_INSTALL_DIR + "/"):
            return "not_installed"
    return None


def _backend(env: _Env) -> _WindowsBackend | _LinuxBackend | _MacBackend:
    name = platform_name(env.platform)
    if name == "windows":
        return _WindowsBackend(env)
    if name == "macos":
        return _MacBackend(env)
    return _LinuxBackend(env)


def status(**overrides: Any) -> AutostartStatus:
    """Whether the entry can be written here and whether it is on."""
    env = _env(**overrides)
    reason = _unsupported_reason(env)
    if reason is not None:
        return AutostartStatus(supported=False, enabled=False, reason=reason)
    try:
        enabled = bool(_backend(env).read())
    except OSError as exc:
        raise AutostartError(str(exc)) from exc
    return AutostartStatus(supported=True, enabled=enabled, reason=None)


def enable(**overrides: Any) -> AutostartStatus:
    env = _env(**overrides)
    reason = _unsupported_reason(env)
    if reason is not None:
        raise AutostartUnsupported(reason)
    backend = _backend(env)
    backend.write(backend.command())
    logger.info("autostart: entry written")
    return status(**overrides)


def disable(**overrides: Any) -> AutostartStatus:
    env = _env(**overrides)
    reason = _unsupported_reason(env)
    if reason is not None:
        raise AutostartUnsupported(reason)
    _backend(env).remove()
    logger.info("autostart: entry removed")
    return status(**overrides)


def launch_command(**overrides: Any) -> list[str]:
    """The argv the entry runs."""
    return _backend(_env(**overrides)).command()


def registered_target(**overrides: Any) -> str | None:
    """The program path the current entry points at, or None when there is no entry."""
    try:
        return _backend(_env(**overrides)).target()
    except OSError:
        return None


def refresh(**overrides: Any) -> bool:
    """Repair an entry whose target has gone (DD5). Returns True when it rewrote the entry.

    Rewrites only when the entry exists and is on and the program it names no longer exists.
    An entry that points at another existing copy, a missing entry and a Windows entry a person
    switched off are left alone. Never raises: every error is logged and swallowed.
    """
    try:
        if not status(**overrides).enabled:
            return False
        target = registered_target(**overrides)
        if not target or os.path.exists(target):
            return False
        enable(**overrides)
        logger.info("autostart: entry pointed at a missing program (%s); rewritten", target)
        return True
    except Exception:
        logger.warning("autostart: refresh failed", exc_info=True)
        return False


def cli(argv: list[str]) -> int:
    """``the-one autostart on|off|status``. Exit 0, 1 on an error, 2 on bad usage."""
    if len(argv) != 1 or argv[0] not in ("on", "off", "status"):
        print("Usage: the-one autostart on|off|status", file=sys.stderr)
        return 2
    try:
        if argv[0] == "on":
            st = enable()
        elif argv[0] == "off":
            st = disable()
        else:
            st = status()
    except AutostartUnsupported as exc:
        print(f"unsupported ({exc.reason})", file=sys.stderr)
        return 1
    except AutostartError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(("on" if st.enabled else "off") if st.supported else f"unsupported ({st.reason})")
    return 0


__all__ = [
    "AutostartError",
    "AutostartStatus",
    "AutostartUnsupported",
    "cli",
    "disable",
    "enable",
    "exec_quote",
    "launch_command",
    "platform_name",
    "refresh",
    "registered_target",
    "status",
]
