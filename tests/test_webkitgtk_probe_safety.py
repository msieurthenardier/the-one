"""Unit tests for the WebKitGTK probe's production-safety refusals (M25 F1 L1) and
its key-injection CLI (M25 F4 L7: port 8485 is refused too; ``--press-keys``)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "webkitgtk_probe", Path(__file__).parent.parent / "scripts" / "webkitgtk_probe.py"
)
probe = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(probe)


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1:8484/", "http://localhost:8484/#admin", "https://x.test:8484"]
)
def test_refuses_production_port(url: str, tmp_path: Path) -> None:
    with pytest.raises(probe.ProbeError, match="8484"):
        probe.check_safety(url, tmp_path / "scratch", default_dir=tmp_path / "default")


@pytest.mark.parametrize("url", ["http://127.0.0.1:8485/", "http://localhost:8485/#chats"])
def test_refuses_the_preview_port(url: str, tmp_path: Path) -> None:
    with pytest.raises(probe.ProbeError, match="8485.*preview instance"):
        probe.check_safety(url, tmp_path / "scratch", default_dir=tmp_path / "default")


def test_refuses_default_data_dir(tmp_path: Path) -> None:
    default = tmp_path / "default"
    default.mkdir()
    with pytest.raises(probe.ProbeError, match="default data directory"):
        probe.check_safety("http://127.0.0.1:8486/", default / ".." / "default", default)


def test_accepts_dev_instance(tmp_path: Path) -> None:
    probe.check_safety("http://127.0.0.1:8486/", tmp_path / "scratch", tmp_path / "default")


def test_setup_script_is_repeatable_and_ordered(tmp_path: Path) -> None:
    a = tmp_path / "a.js"
    b = tmp_path / "b.js"
    a.write_text("var x = 1;")
    b.write_text("var y = 2;")
    args = probe.parse_args(
        [
            "--url",
            "http://127.0.0.1:8486/",
            "--data-dir",
            "/x",
            "--setup-script",
            str(a),
            "--setup-script",
            str(b),
        ]
    )
    assert args.setup_script == [a, b]
    wrapped = probe.load_setup_scripts(args.setup_script)
    assert len(wrapped) == 2 and "var x = 1;" in wrapped[0] and "var y = 2;" in wrapped[1]
    assert all(w.rstrip().endswith("return true;\n})()") for w in wrapped)  # ends in true


def test_backend_and_visibility_probe_flags_parse_and_default_to_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """M38 F1 L3: ``--backend`` pins GDK_BACKEND; ``--visibility-probe`` picks iconify or hide."""
    base = ["--url", "http://127.0.0.1:8490/", "--data-dir", "/x"]
    args = probe.parse_args(base)
    assert args.backend is None and args.visibility_probe is None
    args = probe.parse_args([*base, "--backend", "wayland", "--visibility-probe", "iconify"])
    assert (args.backend, args.visibility_probe) == ("wayland", "iconify")
    assert probe.parse_args([*base, "--visibility-probe", "hide"]).visibility_probe == "hide"
    for bad in (["--backend", "mir"], ["--visibility-probe", "minimise"]):
        with pytest.raises(SystemExit):
            probe.parse_args([*base, *bad])
    # The pin: an explicit backend wins over DISPLAY; none derives from DISPLAY as before.
    for name in ("GDK_BACKEND", "WEBKIT_DISABLE_DMABUF_RENDERER"):
        monkeypatch.setenv(name, "")  # pin_environment writes these; teardown unsets them
    monkeypatch.setenv("DISPLAY", ":0")
    assert probe.pin_environment("wayland")["GDK_BACKEND"] == "wayland"
    assert probe.pin_environment()["GDK_BACKEND"] == "x11"
    monkeypatch.delenv("DISPLAY")
    assert probe.pin_environment()["GDK_BACKEND"] == "wayland"


def test_setup_script_default_is_empty() -> None:
    args = probe.parse_args(["--url", "http://127.0.0.1:8486/", "--data-dir", "/x"])
    assert args.setup_script == []


def test_setup_script_missing_file_is_refused_before_any_webview(tmp_path: Path) -> None:
    with pytest.raises(probe.ProbeError, match="not an existing file"):
        probe.load_setup_scripts([tmp_path / "nope.js"])
    with pytest.raises(probe.ProbeError, match="not an existing file"):
        probe.load_setup_scripts([tmp_path])  # a directory is not a file


def test_main_refuses_missing_setup_script_without_gtk(
    tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Stub the data-dir derivation: it needs the checkout's own .venv (squawk 0358).
    monkeypatch.setattr(probe, "default_data_dir", lambda: tmp_path / "default")
    code = probe.main(
        [
            "--url",
            "http://127.0.0.1:8486/",
            "--data-dir",
            str(tmp_path / "scratch"),
            "--setup-script",
            str(tmp_path / "nope.js"),
        ]
    )
    assert code == 2
    assert "not an existing file" in capsys.readouterr().err


def test_key_flags_default_to_none() -> None:
    args = probe.parse_args(["--url", "http://127.0.0.1:8486/", "--data-dir", "/x"])
    assert args.press_keys == [] and args.assert_selector is None and args.focus_selector is None
    assert args.key_method == "event" and args.assert_timeout == 5.0


def test_key_flags_parse() -> None:
    args = probe.parse_args(
        [
            "--url",
            "http://127.0.0.1:8486/#agents",
            "--data-dir",
            "/x",
            "--press-keys",
            "ctrl+k",
            "--press-keys",
            "Escape",
            "--key-method",
            "gtk-test",
            "--focus-selector",
            "[data-testid=agents-filter]",
            "--assert-selector",
            "[data-testid=jump-to]",
        ]
    )
    assert args.press_keys == ["ctrl+k", "Escape"] and args.key_method == "gtk-test"
    assert args.focus_selector == "[data-testid=agents-filter]"
    assert args.assert_selector == "[data-testid=jump-to]"


@pytest.mark.parametrize(
    ("combo", "want"),
    [
        ("ctrl+k", (["CONTROL_MASK"], "k")),
        ("Control+Shift+K", (["CONTROL_MASK", "SHIFT_MASK"], "K")),
        ("alt+super+k", (["MOD1_MASK", "SUPER_MASK"], "k")),
        ("Escape", ([], "Escape")),
    ],
)
def test_parse_key_combo(combo: str, want: tuple) -> None:
    assert probe.parse_key_combo(combo) == want


@pytest.mark.parametrize("combo", ["", "ctrl+", "+k", "hyper+k", "ctrl++k"])
def test_parse_key_combo_rejects_a_bad_combo(combo: str) -> None:
    with pytest.raises(probe.ProbeError, match="--press-keys"):
        probe.parse_key_combo(combo)


def test_register_message_handler_flag_parses_and_defaults_empty() -> None:
    """M35 F2 L1: ``--register-message-handler NAME`` (repeatable) replicates pywebview's bridge
    registration so a probe can ask whether a sandboxed frame reaches it."""
    base = ["--url", "http://127.0.0.1:8486/", "--data-dir", "/x"]
    assert probe.parse_args(base).register_message_handler == []
    args = probe.parse_args(
        [*base, "--register-message-handler", "jsBridge", "--register-message-handler", "other_1"]
    )
    assert probe.validate_handler_names(args.register_message_handler) == ["jsBridge", "other_1"]


@pytest.mark.parametrize("names", [["1bad"], ["has space"], [""], ["a-b"], ["x", "x"]])
def test_register_message_handler_rejects_bad_names(names: list[str]) -> None:
    with pytest.raises(probe.ProbeError, match="--register-message-handler"):
        probe.validate_handler_names(names)


def test_main_refuses_a_bad_handler_name_before_any_gtk(
    tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(probe, "default_data_dir", lambda: tmp_path / "default")
    code = probe.main(
        [
            "--url",
            "http://127.0.0.1:8486/",
            "--data-dir",
            str(tmp_path / "scratch"),
            "--register-message-handler",
            "not valid",
        ]
    )
    assert code == 2
    assert "--register-message-handler" in capsys.readouterr().err


def test_main_refuses_a_bad_combo_before_any_gtk(
    tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(probe, "default_data_dir", lambda: tmp_path / "default")
    code = probe.main(
        [
            "--url",
            "http://127.0.0.1:8486/",
            "--data-dir",
            str(tmp_path / "scratch"),
            "--press-keys",
            "hyper+k",
        ]
    )
    assert code == 2
    assert "unknown modifier" in capsys.readouterr().err


# ── --window-size (sortie 21 leg 3, DD9) ─────────────────────────────────────


def test_window_size_defaults_to_the_old_hard_coded_size() -> None:
    args = probe.parse_args(["--url", "http://127.0.0.1:8486/", "--data-dir", "/x"])
    assert args.window_size == "1280x900"
    assert probe.parse_window_size(args.window_size) == (1280, 900)


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("640x360", (640, 360)),
        ("624x321", (624, 321)),
        (" 200x200 ", (200, 200)),
        ("8000x8000", (8000, 8000)),
    ],
)
def test_window_size_parses(text: str, want: tuple[int, int]) -> None:
    assert probe.parse_window_size(text) == want


@pytest.mark.parametrize(
    "text",
    [
        "",
        "640",
        "640x",
        "x360",
        "640X360",
        "640 360",
        "0x0",
        "-1x360",
        "640x-3",
        "6.5x360",
        "199x300",
        "300x199",
        "8001x300",
        "300x8001",
        "99999x300",
        "640x360x1",
        "abc",
    ],
)
def test_window_size_rejects_a_bad_size(text: str) -> None:
    with pytest.raises(probe.ProbeError, match="--window-size"):
        probe.parse_window_size(text)


def test_main_refuses_a_bad_window_size_before_any_gtk(
    tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(probe, "default_data_dir", lambda: tmp_path / "default")
    code = probe.main(
        [
            "--url",
            "http://127.0.0.1:8486/",
            "--data-dir",
            str(tmp_path / "scratch"),
            "--window-size",
            "640by360",
        ]
    )
    assert code == 2
    assert "--window-size" in capsys.readouterr().err
