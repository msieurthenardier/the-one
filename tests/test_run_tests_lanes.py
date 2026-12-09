"""The browser test lanes partition the browser suite (M25 F4 L1, squawk 0117).

`scripts/run-tests.sh --lane <lane> --list` prints a lane's files and exits
without running pytest. This test lists every lane and asserts the lanes are
pairwise disjoint and that their union is every `tests/browser/test_*.py`
except the pixel-only `test_visual_snapshots.py`. `shared` is computed as the
complement of the named lanes, so a new file always lands somewhere; the
disjointness check is what catches a glob that claims a file twice.
"""

from __future__ import annotations

import itertools
import os
import re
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
LANES = (
    "chats",
    "chats-transcript",
    "chats-widgets",
    "chats-list",
    "gleepglorp-chat",
    "gleepglorp-fill",
    "gleepglorp-kinds",
    "agents",
    "agent-tabs",
    "agent-routines",
    "library",
    "connectors",
    "knowledge",
    "mcp",
    "mcp-connection",
    "routing",
    "settings",
    "settings-tools",
    "providers",
    "contracts-overlay",
    "contracts-chat",
    "contracts-widget",
    "contracts-widget-lifecycle",
    "contracts-controls",
    "layout",
    "shared",
)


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
    return {**base, "THE_ONE_TEST_HISTORY": "0", **extra}


def _list(*args: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=30,
        env=_clean_env(**env),
    )


def _lane_files(lane: str) -> set[str]:
    proc = _list("--lane", lane, "--list")
    assert proc.returncode == 0, f"--lane {lane} --list exited {proc.returncode}: {proc.stderr}"
    files = [line for line in proc.stdout.splitlines() if line.strip()]
    assert files, f"lane {lane!r} listed no files"
    assert len(files) == len(set(files)), f"lane {lane!r} lists a file twice"
    return set(files)


@pytest.fixture(scope="module")
def lanes() -> dict[str, set[str]]:
    return {lane: _lane_files(lane) for lane in LANES}


def test_lanes_are_pairwise_disjoint(lanes: dict[str, set[str]]) -> None:
    for a, b in itertools.combinations(LANES, 2):
        both = lanes[a] & lanes[b]
        assert not both, f"lanes {a!r} and {b!r} both claim {sorted(both)}"


def test_lanes_union_is_the_browser_suite(lanes: dict[str, set[str]]) -> None:
    every = {
        f"tests/browser/{p.name}"
        for p in (REPO / "tests" / "browser").glob("test_*.py")
        if p.name != "test_visual_snapshots.py"
    }
    union = set().union(*lanes.values())
    assert union == every, (
        f"missing from every lane: {sorted(every - union)}; "
        f"listed but not a browser test file: {sorted(union - every)}"
    )


def test_contracts_lanes_are_exactly_the_ui_contract_files(lanes: dict[str, set[str]]) -> None:
    ui = {f"tests/browser/{p.name}" for p in (REPO / "tests" / "browser").glob("test_ui_*.py")}
    assert (
        lanes["contracts-overlay"]
        | lanes["contracts-chat"]
        | lanes["contracts-widget"]
        | lanes["contracts-widget-lifecycle"]
        | lanes["contracts-controls"]
        == ui
    )
    # `contracts` stays an alias for the union (not a canonical lane).
    assert _lane_files("contracts") == ui
    assert "tests/browser/test_ui_listener_cleanup.py" in lanes["contracts-controls"]
    assert not (lanes["shared"] & ui)


def test_contracts_chat_lane_is_the_chat_control_files(lanes: dict[str, set[str]]) -> None:
    """M31 F6 L04 (DD15): the six chat-control contract files are their own lane, so
    `contracts-controls` no longer lists them and the `contracts` alias still does. M35 F1 L1
    adds the two chart files (`test_ui_chart*`); M35 F2 L2 adds the visual notice contract
    (`test_ui_visual_notice*`). The widget frame contract files moved out to `contracts-widget`
    in M35 F2 L3."""
    chat = {
        f"tests/browser/test_ui_{n}_contract.py"
        for n in (
            "composer",
            "message",
            "thinking",
            "telemetry",
            "notice",
            "chart",
            "visual_notice",
            "turn_work",
            "change_table",
        )
    }
    assert lanes["contracts-chat"] == chat
    assert not (lanes["contracts-controls"] & chat)
    assert not (lanes["contracts-overlay"] & chat)
    assert chat <= _lane_files("contracts")


def test_contracts_widget_lanes_are_every_widget_contract_file(lanes: dict[str, set[str]]) -> None:
    """M35 F2 L3 and L5 (AC6): every `test_ui_widget*` file is in `contracts-widget` (the frame
    and card files) or `contracts-widget-lifecycle` (the lifecycle and hang files) and nowhere
    else, and the `contracts` alias still covers them."""
    browser = REPO / "tests" / "browser"
    widget = {f"tests/browser/{p.name}" for p in browser.glob("test_ui_widget_frame*.py")} | {
        f"tests/browser/{p.name}" for p in browser.glob("test_ui_widget_card*.py")
    }
    life = {f"tests/browser/{p.name}" for p in browser.glob("test_ui_widget_lifecycle*.py")} | {
        f"tests/browser/{p.name}" for p in browser.glob("test_ui_widget_hang*.py")
    }
    assert widget and life, "no widget contract file"
    assert "tests/browser/test_ui_widget_frame_contract.py" in widget
    assert "tests/browser/test_ui_widget_lifecycle_contract.py" in life
    assert "tests/browser/test_ui_widget_hang_contract.py" in life
    assert lanes["contracts-widget"] == widget
    assert lanes["contracts-widget-lifecycle"] == life
    every = {f"tests/browser/{p.name}" for p in browser.glob("test_ui_widget*.py")}
    assert widget | life == every
    for other in ("contracts-chat", "contracts-controls", "contracts-overlay", "shared"):
        assert not (lanes[other] & (widget | life)), other
    assert not (lanes["contracts-widget"] & lanes["contracts-widget-lifecycle"])
    assert (widget | life) <= _lane_files("contracts")


def test_settings_tools_lane_is_the_built_in_tools_files(lanes: dict[str, set[str]]) -> None:
    """M31 F4 L11: `settings` was split; the tools files go to `settings-tools`, and the
    `system` alias is still the union of both settings lanes and `providers`."""
    tools = lanes["settings-tools"]
    assert "tests/browser/test_flow_admin_tools_editor.py" in tools
    assert "tests/browser/test_flow_admin_tool_config_fields.py" in tools
    assert "tests/browser/test_flow_admin_encryption_page.py" in lanes["settings"]
    assert not (tools & lanes["settings"])
    assert _lane_files("system") == lanes["settings"] | tools | lanes["providers"]


def test_chats_lanes_are_the_transcript_files_and_the_rest(lanes: dict[str, set[str]]) -> None:
    """M31 F6 L01 (squawk 0259): `chats` was split; the transcript, composer and streaming files
    are `chats-transcript`, a new `test_flow_chat_*` file lands in `chats`, and the `chat` alias
    is the union of both."""
    transcript = lanes["chats-transcript"]
    assert "tests/browser/test_flow_chat_composer.py" in transcript
    assert "tests/browser/test_flow_streaming.py" in transcript
    # Sortie 16 L02: the work-group-per-turn flow tests.
    assert "tests/browser/test_flow_chat_turn_work.py" in transcript
    assert "tests/browser/test_flow_chat_turn_work_states.py" in transcript
    assert "tests/browser/test_flow_chat_pane.py" in lanes["chats"]
    assert "tests/browser/test_chats_helper.py" in lanes["chats"]
    assert not (transcript & lanes["chats"])
    # M35 F2 L6: the widgets-in-chat flow tests are their own lane, kept out of both others.
    widgets = lanes["chats-widgets"]
    assert widgets == {
        "tests/browser/test_flow_chat_widgets.py",
        "tests/browser/test_flow_chat_widgets_scroll.py",
        "tests/browser/test_flow_chat_widgets_canvas.py",
        "tests/browser/test_flow_chat_widgets_isolated.py",
    }
    assert not (widgets & lanes["chats"]) and not (widgets & transcript)
    # M38 F1 L3 (DD11): the unread / viewing flow tests are `chats-list`, a glob, kept out of
    # `chats` and every other lane; the `chat` alias still runs them.
    chats_list = lanes["chats-list"]
    assert "tests/browser/test_flow_chats_list_unread.py" in chats_list
    assert all(f.startswith("tests/browser/test_flow_chats_list_") for f in chats_list)
    assert not (chats_list & (lanes["chats"] | transcript | widgets | lanes["shared"]))
    # M36 F4 L1b: the two GleepGlorp chat files left `chats-transcript` for `gleepglorp`, but
    # the `chat` alias keeps the `chats_pat` pattern, so it still expands them.
    gg_chat = {
        "tests/browser/test_flow_chat_gleepglorp.py",
        "tests/browser/test_flow_chat_proposals.py",
    }
    assert gg_chat <= lanes["gleepglorp-chat"] and not (gg_chat & (transcript | lanes["chats"]))
    assert _lane_files("chat") == lanes["chats"] | transcript | widgets | gg_chat | chats_list


def test_gleepglorp_lanes_are_chat_fill_and_kinds(lanes: dict[str, set[str]]) -> None:
    """M36 F5 L1b (DD13): the GleepGlorp browser tests are three lanes; `gleepglorp` is an
    alias of their union."""
    chat = {
        "tests/browser/test_flow_gleepglorp_drawer_chat.py",
        "tests/browser/test_flow_gleepglorp_drawer_shell.py",
        "tests/browser/test_flow_chat_gleepglorp.py",
        "tests/browser/test_flow_chat_proposals.py",
    }
    fill = {
        "tests/browser/test_flow_gleepglorp_fill.py",
        "tests/browser/test_flow_gleepglorp_kinds.py",
    }
    kinds = {
        "tests/browser/test_flow_gleepglorp_fill_mcp.py",
        "tests/browser/test_flow_gleepglorp_follow_mcp.py",
        "tests/browser/test_flow_gleepglorp_fill_provider.py",
        "tests/browser/test_flow_gleepglorp_follow_provider.py",
        "tests/browser/test_flow_gleepglorp_fill_knowledge.py",
        "tests/browser/test_flow_gleepglorp_follow_knowledge.py",
        "tests/browser/test_flow_gleepglorp_fill_secret.py",
        "tests/browser/test_flow_gleepglorp_follow_secret.py",
        "tests/browser/test_flow_gleepglorp_fill_tool_config.py",
        "tests/browser/test_flow_gleepglorp_follow_tool_config.py",
        "tests/browser/test_flow_gleepglorp_fill_app_settings.py",
        "tests/browser/test_flow_gleepglorp_follow_app_settings.py",
    }
    assert lanes["gleepglorp-chat"] == chat
    assert lanes["gleepglorp-fill"] == fill
    assert lanes["gleepglorp-kinds"] == kinds
    union = chat | fill | kinds
    assert _lane_files("gleepglorp") == union
    for other in ("chats", "chats-transcript", "shared"):
        assert not (lanes[other] & union), other


def test_gleepglorp_alias_is_not_scheduled_in_parallel() -> None:
    plan = _list("--parallel", "3", "--plan").stdout
    assert "gleepglorp-chat" in plan and "gleepglorp-kinds" in plan
    assert "gleepglorp " not in plan and "gleepglorp\n" not in plan


def test_a_new_kinds_file_joins_without_a_pattern_edit() -> None:
    """AC6: `gleepglorp-kinds` is two globs; a new fill or follow file matches them, and the
    `fill` lane's two files do not."""
    import fnmatch
    import re

    text = SCRIPT.read_text()
    m = re.search(r"^gleepglorp_kinds_pat=\((.*?)\)", text, re.M)
    assert m, "gleepglorp_kinds_pat not found"
    globs = re.findall(r"'([^']+)'", m.group(1))
    assert globs

    def matches(name: str) -> bool:
        return any(fnmatch.fnmatch(name, g) for g in globs)

    assert matches("test_flow_gleepglorp_fill_secret.py")
    assert matches("test_flow_gleepglorp_follow_x.py")
    assert not matches("test_flow_gleepglorp_fill.py")
    assert not matches("test_flow_gleepglorp_kinds.py")


def test_mcp_lanes_are_the_split_editor_files(lanes: dict[str, set[str]]) -> None:
    """M31 F6 L01 (squawk 0271): the MCP editor test file was split by concern. `mcp` is create,
    fields, chip lists and key/value; `mcp-connection` is sign-in and lifecycle, status, the
    Server section and the controller tests. None of them falls into `agents`, and the
    `studio` alias still covers every one."""
    editor = {
        f"tests/browser/{p.name}"
        for p in (REPO / "tests" / "browser").glob("test_flow_studio_mcp_editor_*.py")
    }
    assert len(editor) == 7
    assert lanes["mcp"] | lanes["mcp-connection"] == editor
    assert not (lanes["mcp"] & lanes["mcp-connection"])
    assert "tests/browser/test_flow_studio_mcp_editor_create.py" in lanes["mcp"]
    assert "tests/browser/test_flow_studio_mcp_editor_status.py" in lanes["mcp-connection"]
    assert not (editor & lanes["agents"])
    assert not (REPO / "tests" / "browser" / "test_flow_studio_mcp_editor.py").exists()
    assert editor <= _lane_files("studio")


def test_connectors_lane_is_the_connector_flow_files_and_no_other_lane_claims_them(
    lanes: dict[str, set[str]],
) -> None:
    """Sortie 23 L3 (DD20): `connectors` is every `test_flow_connectors_*.py`; the narrow-window
    connector file belongs to `layout`, and `library` / `agent-tabs` keep their budgets."""
    flows = {
        f"tests/browser/{p.name}"
        for p in (REPO / "tests" / "browser").glob("test_flow_connectors_*.py")
    }
    assert flows
    assert lanes["connectors"] == flows
    for other in lanes:
        if other != "connectors":
            assert not (lanes[other] & flows), other
    narrow = {
        f"tests/browser/{p.name}"
        for p in (REPO / "tests" / "browser").glob("test_flow_narrow_connectors*.py")
    }
    assert narrow and narrow <= lanes["layout"]
    assert not (narrow & lanes["connectors"])


def test_list_without_lane_exits_2() -> None:
    proc = _list("--list")
    assert proc.returncode == 2
    assert "--list needs --lane" in proc.stderr
    assert proc.stdout == ""


def test_list_with_unknown_lane_exits_2_naming_every_lane() -> None:
    proc = _list("--lane", "no-such-lane", "--list")
    assert proc.returncode == 2
    lanes = (
        "chats|chats-transcript|chats-widgets|chats-list|gleepglorp-chat|gleepglorp-fill|gleepglorp-kinds|agents|agent-tabs|agent-routines|library|connectors|knowledge|mcp|mcp-connection|routing|"
        "settings|settings-tools|providers|contracts-overlay|contracts-chat|contracts-widget|contracts-widget-lifecycle|contracts-controls|layout|shared"
    )
    assert lanes in proc.stderr
    assert proc.stdout == ""


# --- Parallel mode (M26 F1 L4) ---


def test_parallel_argument_errors_exit_2() -> None:
    for args in (
        ["--parallel", "3", "--lane", "chats"],
        ["--parallel", "0"],
        ["--parallel", "many"],
        ["--parallel"],
        ["--parallel", "--plan"],
        ["--plan"],
        ["--plan", "--lane", "chats"],
    ):
        proc = _list(*args)
        assert proc.returncode == 2, f"{args} exited {proc.returncode}"


def _plan(*args: str) -> list[tuple[str, int]]:
    proc = _list("--parallel", "3", "--plan", *args)
    assert proc.returncode == 0, proc.stderr
    rows = re.findall(r"^\s*\d+\.\s+(\S+)\s+budget=(\d+)s", proc.stdout, re.M)
    return [(name, int(sec)) for name, sec in rows]


def test_plan_lists_every_canonical_lane_once_with_a_numeric_budget() -> None:
    rows = _plan()
    names = [n for n, _ in rows]
    assert sorted(names) == sorted(LANES)
    assert all(sec > 0 for _, sec in rows)
    budgets = [sec for _, sec in rows]
    assert budgets == sorted(budgets, reverse=True), "longest budget first"


def _plan_timeout(**env: str) -> str:
    base = {k: v for k, v in _clean_env().items() if k != "TEST_TIMEOUT"}
    proc = subprocess.run(
        ["bash", str(SCRIPT), "--parallel", "3", "--plan"],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=60,
        env={**base, **env},
    )
    assert proc.returncode == 0, proc.stderr
    m = re.search(r"effective TEST_TIMEOUT=(\d+)s", proc.stdout)
    assert m, proc.stdout
    return m.group(1)


def test_parallel_default_timeout_is_2400_and_caller_value_wins() -> None:
    assert _plan_timeout() == "2400"
    assert _plan_timeout(TEST_TIMEOUT="3600") == "3600"
    assert _plan_timeout(TEST_TIMEOUT="90") == "90"


def test_help_names_every_lane_and_the_host_policy() -> None:
    proc = _list("--help")
    assert proc.returncode == 0
    for lane in LANES:
        assert re.search(rf"^\s+{lane}\s+\d+s", proc.stdout, re.M), lane
    assert "Host policy" in proc.stdout


FAKE_PYTHON = """#!/usr/bin/env bash
# Stands in for `python -m pytest`: records argv, writes the junit file, exits $FAKE_RC.
out="${FAKE_OUT:?}"
printf '%s\\n' "$@" > "$out/args.$$"
printf 'lane=%s\\nselect=%s\\nwebkit=%s\\nengines=%s\\n' \\
  "$(basename "${RUN_TESTS_PGID_FILE:-none}" .pgids)" "${RUN_TESTS_SELECT_FILE-unset}" \\
  "${THE_ONE_REQUIRE_WEBKIT-unset}" "${THE_ONE_TEST_ENGINES-unset}" > "$out/env.$$"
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
    base = {k: v for k, v in _clean_env().items() if k != "RUN_TESTS_SELECT_FILE"}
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


def test_parallel_children_get_only_their_lane_and_the_passthrough_args(tmp_path: Path) -> None:
    proc, out = _run_parallel(tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PARALLEL_RESULT rc=0" in proc.stdout
    assert "failed=-" in proc.stdout
    arg_files = list(out.glob("args.*"))
    assert len(arg_files) == len(LANES)
    seen: set[str] = set()
    for f in arg_files:
        args = f.read_text().splitlines()
        for banned in ("--parallel", "--plan", "--lane"):
            assert banned not in args
        assert "--tb=short" in args
        assert "no:cacheprovider" in args
        assert any(a.startswith("--junitxml=") for a in args)
        seen |= {a for a in args if a.startswith("tests/browser/")}
    assert seen == set().union(*(_lane_files(lane) for lane in LANES))


def test_parallel_exit_codes(tmp_path: Path) -> None:
    proc, _ = _run_parallel(tmp_path / "fail", FAKE_RC="1")
    assert proc.returncode == 1
    assert "PARALLEL_RESULT rc=1" in proc.stdout

    proc, _ = _run_parallel(tmp_path / "killed", FAKE_RC="137")
    assert proc.returncode == 137
    assert "timeout or killed" in proc.stdout

    proc, _ = _run_parallel(tmp_path / "noxml", FAKE_NO_XML="1")
    assert proc.returncode == 1
    assert "junit xml missing or empty" in proc.stdout


# --- Selection mode and per-lane WebKit (M39 F1 L3) -------------------------------
# `--select FILE` runs a selection (the selector's file format); a lane child learns it through
# RUN_TESTS_SELECT_FILE, its argv stays `--lane <lane> ...`.

RAIL = "tests/browser/test_flow_chats_list_rail.py"  # chats-list
NOTICE = "tests/browser/test_ui_notice_contract.py"  # contracts-chat
BADGE = "tests/browser/test_flow_narrow_rail_badge.py"  # layout
PICKER = "tests/browser/test_flow_picker.py"  # shared
WEBKIT_LANES = {
    "contracts-overlay",
    "contracts-chat",
    "contracts-widget",
    "contracts-widget-lifecycle",
    "contracts-controls",
    "layout",
}


def _selection(tmp_path: Path, *lines: str) -> Path:
    tmp_path.mkdir(parents=True, exist_ok=True)
    f = tmp_path / "selection.txt"
    f.write_text("\n".join(lines) + "\n")
    return f


def test_select_argument_errors_exit_2(tmp_path: Path) -> None:
    sel = _selection(tmp_path, RAIL)
    for args in (
        ["--select", str(sel)],  # needs --parallel
        ["--select", str(sel), "--lane", "chats"],
        ["--select", str(sel), "--lane", "chats", "--list"],
        ["--parallel", "3", "--select", str(tmp_path / "missing.txt")],
        ["--parallel", "3", "--select", str(tmp_path)],  # a directory is not a file
        ["--parallel", "3", "--select"],
    ):
        proc = _list(*args)
        assert proc.returncode == 2, f"{args} exited {proc.returncode}"
        assert "--select" in proc.stderr, args


def _plan_rows(stdout: str) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in re.finditer(r"^\s+\d+\.\s+(\S+)\s+(.*)$", stdout, re.M)}


def test_plan_select_lists_only_selected_lanes_counts_and_smoke_nodes(tmp_path: Path) -> None:
    sel = _selection(
        tmp_path,
        "# base: abc",
        RAIL,
        NOTICE,
        f"{BADGE}::test_x",
        f"{PICKER}::test_skip_link_first_tab",
    )
    proc = _list("--parallel", "3", "--plan", "--select", str(sel))
    assert proc.returncode == 0, proc.stderr
    rows = _plan_rows(proc.stdout)
    assert list(rows) == ["chats-list", "contracts-chat", "selected-smoke"]
    assert "files=1" in rows["chats-list"] and "webkit" not in rows["chats-list"]
    assert "files=1" in rows["contracts-chat"] and "webkit=required" in rows["contracts-chat"]
    assert "nodes=2" in rows["selected-smoke"] and "webkit=required" in rows["selected-smoke"]


def test_plan_select_smoke_only_needs_webkit_only_for_webkit_lane_nodes(tmp_path: Path) -> None:
    sel = _selection(tmp_path, f"{PICKER}::test_skip_link_first_tab")
    rows = _plan_rows(_list("--parallel", "3", "--plan", "--select", str(sel)).stdout)
    assert list(rows) == ["selected-smoke"]
    assert "nodes=1" in rows["selected-smoke"] and "webkit" not in rows["selected-smoke"]


def test_plan_marks_webkit_required_on_exactly_the_contracts_lanes_and_layout() -> None:
    proc = _list("--parallel", "3", "--plan")
    assert proc.returncode == 0, proc.stderr
    rows = _plan_rows(proc.stdout)
    assert list(rows) == [n for n, _ in _plan()]  # same lanes, same order as `_plan`
    assert {lane for lane, rest in rows.items() if "webkit=required" in rest} == WEBKIT_LANES
    assert len(rows) == len(LANES)


def test_plan_select_full_and_empty(tmp_path: Path) -> None:
    full = _selection(tmp_path / "full", "# c", "FULL harness or build file changed: Makefile")
    proc = _list("--parallel", "3", "--plan", "--select", str(full))
    assert proc.returncode == 0, proc.stderr
    assert sorted(_plan_rows(proc.stdout)) == sorted(LANES)

    empty = _selection(tmp_path / "empty", "# base: abc", "# warning: nothing")
    proc = _list("--parallel", "3", "--plan", "--select", str(empty))
    assert proc.returncode == 0
    assert "no browser tests selected" in proc.stdout
    assert _plan_rows(proc.stdout) == {}


def _children(out: Path) -> dict[str, tuple[list[str], dict[str, str]]]:
    kids: dict[str, tuple[list[str], dict[str, str]]] = {}
    for f in out.glob("args.*"):
        env_file = out / f"env.{f.name.split('.', 1)[1]}"
        env = dict(line.split("=", 1) for line in env_file.read_text().splitlines())
        kids[env["lane"]] = (f.read_text().splitlines(), env)
    return kids


def test_select_run_starts_only_selected_lanes_then_smoke_without_budget_warnings(
    tmp_path: Path,
) -> None:
    sel = _selection(tmp_path / "s", RAIL, NOTICE, f"{PICKER}::test_skip_link_first_tab")
    proc, out = _run_parallel(tmp_path / "r", "--select", str(sel))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "PARALLEL_RESULT rc=0" in proc.stdout and "lanes=3" in proc.stdout
    assert "OVER BUDGET" not in proc.stdout and "budget=" not in proc.stdout.split("summary")[1]
    started = re.findall(r"started (\S+) ", proc.stdout)
    assert started[-1] == "selected-smoke"
    assert sorted(started[:-1]) == ["chats-list", "contracts-chat"]
    kids = _children(out)
    assert set(kids) == {"chats-list", "contracts-chat", "selected-smoke"}
    lane_args, lane_env = kids["chats-list"]
    assert [a for a in lane_args if a.startswith("tests/")] == [RAIL]
    assert lane_env["select"] == str(sel) and lane_env["webkit"] == "unset"
    assert kids["contracts-chat"][1]["webkit"] == "1"
    smoke_args, smoke_env = kids["selected-smoke"]
    assert smoke_args[:4] == ["-m", "pytest", "-m", "browser"]
    assert f"{PICKER}::test_skip_link_first_tab" in smoke_args
    assert "no:cacheprovider" in smoke_args and "--tb=short" in smoke_args
    assert any(a.startswith("--junitxml=") and a.endswith("selected-smoke.xml") for a in smoke_args)
    assert smoke_env["select"] == "unset" and smoke_env["webkit"] == "unset"
    for banned in ("--parallel", "--plan", "--lane", "--select"):
        assert all(banned not in a for _, (args, _e) in kids.items() for a in args)


def test_select_run_gives_the_smoke_child_webkit_for_a_layout_node(tmp_path: Path) -> None:
    sel = _selection(tmp_path / "s", f"{BADGE}::test_x")
    proc, out = _run_parallel(tmp_path / "r", "--select", str(sel))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    kids = _children(out)
    assert set(kids) == {"selected-smoke"}
    assert kids["selected-smoke"][1]["webkit"] == "1"


def test_select_run_with_a_failing_lane_fails_the_run(tmp_path: Path) -> None:
    sel = _selection(tmp_path / "s", RAIL, f"{PICKER}::test_skip_link_first_tab")
    proc, _ = _run_parallel(tmp_path / "r", "--select", str(sel), FAKE_RC="1")
    assert proc.returncode == 1
    assert "failed=chats-list,selected-smoke" in proc.stdout


def test_select_full_and_empty_runs(tmp_path: Path) -> None:
    full = _selection(tmp_path / "f", "FULL a rule fired")
    proc, out = _run_parallel(tmp_path / "fr", "--select", str(full))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    kids = _children(out)
    assert set(kids) == set(LANES)  # exactly the normal full run, no selected-smoke
    assert all(env["select"] == "unset" for _, env in kids.values())

    empty = _selection(tmp_path / "e", "# base: abc")
    proc, out = _run_parallel(tmp_path / "er", "--select", str(empty))
    assert proc.returncode == 0
    assert "no browser tests selected" in proc.stdout
    assert list(out.glob("args.*")) == []


def test_select_unknown_files_are_warned_and_ignored(tmp_path: Path) -> None:
    sel = _selection(tmp_path / "s", "tests/browser/test_visual_snapshots.py", RAIL)
    proc, out = _run_parallel(tmp_path / "r", "--select", str(sel))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "test_visual_snapshots.py' is in no canonical lane" in proc.stderr
    assert set(_children(out)) == {"chats-list"}


def test_webkit_is_required_per_lane_in_every_parallel_run_and_a_callers_value_wins(
    tmp_path: Path,
) -> None:
    proc, out = _run_parallel(tmp_path / "a")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    kids = _children(out)
    for lane, (_, env) in kids.items():
        assert env["webkit"] == ("1" if lane in WEBKIT_LANES else "unset"), lane

    proc, out = _run_parallel(tmp_path / "b", THE_ONE_REQUIRE_WEBKIT="0")
    assert proc.returncode == 0
    assert {env["webkit"] for _, env in _children(out).values()} == {"0"}


# --- Engines (M39 F4 L1, DD1) -----------------------------------------------------
# THE_ONE_TEST_ENGINES picks the engines; unset means both. run-tests.sh and
# tests/browser/_ui_engines.py::engines_from_env parse it separately and must agree.

_ENGINE_ROWS: list[tuple[str | None, str]] = [
    (None, "ok"),
    ("chromium", "ok"),
    ("webkit,chromium", "ok"),
    (" webkit , chromium ", "ok"),
    ("chromium,webkit,chromium", "ok"),
    ("", "bad"),
    ("chromium,,webkit", "bad"),
    ("Chromium", "bad"),
    ("firefox", "bad"),
]


def test_the_bash_and_python_engine_parsers_agree() -> None:
    from browser._ui_engines import engines_from_env

    for value, kind in _ENGINE_ROWS:
        env = {} if value is None else {"THE_ONE_TEST_ENGINES": value}
        try:
            want = engines_from_env(env)
            py_ok = True
        except ValueError:
            want, py_ok = [], False
        assert py_ok == (kind == "ok"), value
        proc = _list("--lane", "chats", "--list", **env)
        assert (proc.returncode == 0) == py_ok, (value, proc.returncode, proc.stderr)
        if not py_ok:
            assert proc.returncode == 2 and "THE_ONE_TEST_ENGINES" in proc.stderr, value
            continue
        plan = _list("--parallel", "3", "--plan", **env)
        assert plan.returncode == 0, (value, plan.stderr)
        assert f"engines: {','.join(want)}\n" in plan.stdout, value


def test_help_exits_before_the_engines_are_validated() -> None:
    proc = _list("--help", THE_ONE_TEST_ENGINES="firefox")
    assert proc.returncode == 0
    assert "THE_ONE_TEST_ENGINES" in proc.stdout


def test_every_mode_validates_the_engines_before_running_anything(tmp_path: Path) -> None:
    bad = {"THE_ONE_TEST_ENGINES": "firefox"}
    for args in (["--lane", "chats", "--list"], ["--parallel", "3", "--plan"], ["--parallel", "3"]):
        proc = _list(*args, **bad)
        assert proc.returncode == 2, args
        assert "firefox" in proc.stderr, args
    # A plain pytest-passthrough run too: the fake runner must never start.
    fake = tmp_path / "fake-python"
    fake.write_text('#!/usr/bin/env bash\ntouch "$(dirname "$0")/ran"\n')
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    proc = _list("tests/x.py", PYTHON=str(fake), **bad)
    assert proc.returncode == 2 and not (tmp_path / "ran").exists()


def test_a_chromium_only_plan_has_no_webkit_marks_and_names_the_engine(tmp_path: Path) -> None:
    proc = _list("--parallel", "3", "--plan", THE_ONE_TEST_ENGINES="chromium")
    assert proc.returncode == 0, proc.stderr
    assert "webkit=required" not in proc.stdout
    assert "engines: chromium\n" in proc.stdout
    assert len(_plan_rows(proc.stdout)) == len(LANES)
    # The selection's smoke row drops its mark too (a layout node would otherwise ask for it).
    sel = _selection(tmp_path / "x", f"{BADGE}::test_x")
    proc = _list("--parallel", "3", "--plan", "--select", str(sel), THE_ONE_TEST_ENGINES="chromium")
    assert proc.returncode == 0 and "webkit" not in proc.stdout.replace("engines: chromium", "")
    # With both engines the same selection keeps the mark.
    proc = _list("--parallel", "3", "--plan", "--select", str(sel))
    assert "webkit=required" in proc.stdout


def test_both_engines_plan_is_unchanged_when_the_variable_is_stripped() -> None:
    proc = _list("--parallel", "3", "--plan")
    rows = _plan_rows(proc.stdout)
    assert {lane for lane, rest in rows.items() if "webkit=required" in rest} == WEBKIT_LANES
    assert "engines: chromium,webkit\n" in proc.stdout


def test_a_chromium_only_parallel_run_gives_children_no_require_webkit(tmp_path: Path) -> None:
    proc, out = _run_parallel(tmp_path / "c", THE_ONE_TEST_ENGINES="chromium")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "engines: chromium;" in proc.stdout
    assert re.search(
        r"PARALLEL_RESULT rc=0 total=\d+s lanes=\d+ engines=chromium failed=-", proc.stdout
    )
    kids = _children(out)
    assert len(kids) == len(LANES)
    for lane, (_, env) in kids.items():
        assert env["webkit"] == "unset", lane
        assert env["engines"] == "chromium", lane  # inherited unchanged

    proc, out = _run_parallel(tmp_path / "b")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert re.search(r"lanes=\d+ engines=chromium,webkit failed=-", proc.stdout)
    for lane, (_, env) in _children(out).items():
        assert env["webkit"] == ("1" if lane in WEBKIT_LANES else "unset"), lane
        assert env["engines"] == "unset", lane  # an unset variable stays unset

    # A failing run keeps `failed=` last, so ci/tasks/browser.yml's sed still extracts it.
    proc, _ = _run_parallel(tmp_path / "f", FAKE_RC="1")
    assert re.search(r"engines=chromium,webkit failed=\S+\s*$", proc.stdout)


def test_a_lane_child_reads_the_selection_only_through_the_env_var(tmp_path: Path) -> None:
    sel = _selection(tmp_path / "s", RAIL)
    for name, env, want in (
        ("plain", {}, None),
        ("selected", {"RUN_TESTS_SELECT_FILE": str(sel)}, [RAIL]),
    ):
        tmp = tmp_path / name
        tmp.mkdir()
        fake = tmp / "fake-python"
        fake.write_text(FAKE_PYTHON)
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        (tmp / "out").mkdir()
        proc = subprocess.run(
            ["bash", str(SCRIPT), "--lane", "chats-list"],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=60,
            env=_clean_env(PYTHON=str(fake), FAKE_OUT=str(tmp / "out"), TEST_TIMEOUT="60", **env),
        )
        assert proc.returncode == 0, proc.stderr
        (args_file,) = (tmp / "out").glob("args.*")
        files = [a for a in args_file.read_text().splitlines() if a.startswith("tests/")]
        assert files == (want or sorted(_lane_files("chats-list")))


# --- CI browser task (M26 F1 L5) ------------------------------------------------
# ci/the-one.pipeline.yml runs ONE browser task, ci/tasks/browser.yml, which runs
# `run-tests.sh --parallel 1`: every canonical lane in sequence, by construction.


def _browser_script() -> str:
    import yaml

    task = yaml.safe_load((REPO / "ci" / "tasks" / "browser.yml").read_text())
    return task["run"]["args"][-1]


def test_ci_browser_task_runs_every_lane_through_parallel_1() -> None:
    import yaml

    pipeline = yaml.safe_load((REPO / "ci" / "the-one.pipeline.yml").read_text())
    job = next(j for j in pipeline["jobs"] if j["name"] == "ci")
    steps = next(s for s in job["plan"] if "in_parallel" in s)["in_parallel"]["steps"]
    browser = [s for s in steps if s.get("file") == "repo/ci/tasks/browser.yml"]
    assert len(browser) == 1, "the ci job runs exactly one browser task"
    assert "params" not in browser[0], "no per-task lane list in the pipeline"

    script = _browser_script()
    assert "scripts/run-tests.sh --parallel 1" in script
    # No hand-listed lane: the lane set comes from run-tests.sh, so it cannot drift.
    for lane in LANES:
        assert not re.search(rf"\b{lane}\b", script.replace("tests/browser", "")), lane
    assert "--lane" not in script
    # WebKit is required in this one task: the contracts lanes are engine-parametrized.
    assert "THE_ONE_REQUIRE_WEBKIT=1" in script
    assert "chromium webkit" in script
    # Both engines are named explicitly (M39 F4 DD1), not left to the default.
    assert "THE_ONE_TEST_ENGINES=chromium,webkit" in script


def test_no_ci_task_sets_container_limits() -> None:
    # The local Concourse workers reject container_limits (cgroup v2 threaded mode:
    # runc "cannot enter cgroupv2 /sys/fs/cgroup/garden with domain controllers"),
    # so the task fails at container creation. None may carry them until the
    # workers are fixed. See the header of ci/tasks/browser.yml.
    for path in sorted((REPO / "ci" / "tasks").glob("*.yml")):
        for line in path.read_text().splitlines():
            assert not line.startswith("container_limits"), path.name


def test_ci_tasks_install_from_the_lockfile() -> None:
    for name in ("test", "lint", "bwrap", "browser", "windows-tests"):
        text = (REPO / "ci" / "tasks" / f"{name}.yml").read_text()
        assert "uv sync --locked" in text, name
        # windows-tests has no uv image: it pip-installs the pinned uv itself, nothing else.
        assert "pip install" not in text.replace("pip install uv==0.9.30", ""), name
        if name == "windows-tests":
            assert "pip install uv==0.9.30" in text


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
printf 'lane=%s\nselect=%s\nwebkit=%s\nengines=%s\n' \
  "$(basename "${RUN_TESTS_PGID_FILE:-none}" .pgids)" "${RUN_TESTS_SELECT_FILE-unset}" \
  "${THE_ONE_REQUIRE_WEBKIT-unset}" "${THE_ONE_TEST_ENGINES-unset}" > "$out/env.$$"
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
    base = {k: v for k, v in _clean_env().items() if k != "RUN_TESTS_SELECT_FILE"}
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


@_HISTORY_TIMEOUT
def test_a_top_level_lane_run_records_a_run_and_its_failures(tmp_path: Path) -> None:
    proc, out, store_dir = _history_run(tmp_path, "--lane", "chats-list", xml=FAIL_XML, FAKE_RC="1")
    assert proc.returncode == 1  # pytest's own exit code stands
    assert proc.stdout == ""  # the recorder writes nothing to stdout
    (args_file,) = out.glob("args.*")
    args = args_file.read_text().splitlines()
    assert sum(a.startswith("--junitxml=") for a in args) == 1  # the hook added exactly one
    (run,) = _store(store_dir, "run")
    assert run["mode"] == "lane" and run["origin"] == "lane"
    assert run["lanes"] == {"chats-list": {"rc": 1, "status": "failed"}}
    (failure,) = _store(store_dir, "failure")
    assert failure["node"] == f"{HIST_PICKER}::test_a[chromium]" and failure["origin"] == "lane"
    assert len(_calls(out)) == 2  # one fingerprint, one record
    assert not list(tmp_path.glob("**/fingerprint.json"))  # the temp dir is gone


@pytest.mark.parametrize(
    "form", ["--junitxml={p}", "--junit-xml={p}", "--junitxml {p}", "--junit-xml {p}"]
)
@_HISTORY_TIMEOUT
def test_a_callers_junit_path_is_honored_in_every_form(tmp_path: Path, form: str) -> None:
    target = tmp_path / "caller.xml"
    flags = form.format(p=target).split(" ")
    proc, out, store_dir = _history_run(
        tmp_path, "--lane", "chats-list", *flags, xml=FAIL_XML, FAKE_RC="1"
    )
    assert proc.returncode == 1
    (args_file,) = out.glob("args.*")
    args = args_file.read_text().splitlines()
    assert sum(a.startswith("--junit") for a in args) == 1  # no second flag was added
    assert target.exists()
    assert [f["node"] for f in _store(store_dir, "failure")] == [f"{HIST_PICKER}::test_a[chromium]"]


@_HISTORY_TIMEOUT
def test_a_parallel_child_neither_records_nor_adds_a_junit_flag(tmp_path: Path) -> None:
    proc, out, store_dir = _history_run(
        tmp_path, "--lane", "chats-list", RUN_TESTS_PARENT_PID=str(os.getpid())
    )
    assert proc.returncode == 0
    (args_file,) = out.glob("args.*")
    assert not any(a.startswith("--junit") for a in args_file.read_text().splitlines())
    assert _calls(out) == [] and not store_dir.exists()


@_HISTORY_TIMEOUT
def test_plain_pytest_list_and_unknown_lane_never_record(tmp_path: Path) -> None:
    for args in (("tests/test_x.py",), ("--lane", "chats-list", "--list"), ("--lane", "nope")):
        _, out, store_dir = _history_run(tmp_path / "_".join(args).replace("/", "-"), *args)
        assert _calls(out) == [] and not store_dir.exists(), args


@_HISTORY_TIMEOUT
def test_a_lane_run_with_an_exported_selection_records_as_mode_lane(tmp_path: Path) -> None:
    sel = _selection(tmp_path / "s", f"{RAIL}")
    proc, out, store_dir = _history_run(
        tmp_path / "r", "--lane", "chats-list", RUN_TESTS_SELECT_FILE=str(sel)
    )
    assert proc.returncode == 0, proc.stderr
    (run,) = _store(store_dir, "run")
    assert run["mode"] == "lane" and run["origin"] == "lane"


@pytest.mark.parametrize(
    "env", [{"THE_ONE_TEST_HISTORY": "0"}, {"THE_ONE_TEST_MAP_RAW": "1"}], ids=["off", "map-raw"]
)
@_HISTORY_TIMEOUT
def test_the_opt_outs_skip_the_recorder_before_python_is_called(tmp_path: Path, env) -> None:
    proc, out, store_dir = _history_run(tmp_path / "lane", "--lane", "chats-list", **env)
    assert proc.returncode == 0 and _calls(out) == [] and not store_dir.exists()
    proc, out, store_dir = _history_run(tmp_path / "par", "--parallel", "3", **env)
    assert proc.returncode == 0 and _calls(out) == [] and not store_dir.exists()
    assert not list((tmp_path / "par").glob("**/run.json"))


@_HISTORY_TIMEOUT
def test_the_recorder_failing_never_changes_the_exit_code(tmp_path: Path) -> None:
    for rc in ("0", "1"):
        proc, out, _ = _history_run(
            tmp_path / f"lane{rc}", "--lane", "chats-list", FAKE_RC=rc, FAKE_HISTORY_FAIL="1"
        )
        assert proc.returncode == int(rc), proc.stderr
        assert proc.stdout == "" and "recorder blew up" in proc.stderr
        proc, out, _ = _history_run(
            tmp_path / f"par{rc}", "--parallel", "3", FAKE_RC=rc, FAKE_HISTORY_FAIL="1"
        )
        assert proc.returncode == int(rc), proc.stderr
        assert f"PARALLEL_RESULT rc={rc}" in proc.stdout
        assert "recorder blew up" not in proc.stdout
        assert len(_calls(out)) == 1  # the fingerprint failed, so no record was attempted


@_HISTORY_TIMEOUT
def test_a_parallel_run_records_one_run_with_the_raw_lane_rcs(tmp_path: Path) -> None:
    proc, out, store_dir = _history_run(tmp_path, "--parallel", "3", "--tb=short")
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.count("PARALLEL_RESULT") == 1
    (run,) = _store(store_dir, "run")  # the lane children recorded nothing of their own
    assert run["mode"] == "full" and run["origin"] == "gate"
    assert set(run["lanes"]) == set(LANES) and run["engines"] == ["chromium", "webkit"]
    assert all(v == {"rc": 0, "status": "ok"} for v in run["lanes"].values())
    assert [c.split()[2] for c in _calls(out)] == ["fingerprint", "record"]
    for args_file in out.glob("args.*"):  # one junit flag per child, the parent's
        assert sum(a.startswith("--junit") for a in args_file.read_text().splitlines()) == 1


@_HISTORY_TIMEOUT
def test_a_lane_with_rc_zero_and_no_junit_is_recorded_no_junit_with_its_raw_rc(
    tmp_path: Path,
) -> None:
    proc, _, store_dir = _history_run(tmp_path, "--parallel", "3", FAKE_NO_XML="1")
    assert proc.returncode == 1  # the summary rewrote every rc to 1
    (run,) = _store(store_dir, "run")
    assert all(v == {"rc": 0, "status": "no-junit"} for v in run["lanes"].values())


@_HISTORY_TIMEOUT
def test_a_killed_lane_in_a_finished_summary_is_recorded_killed(tmp_path: Path) -> None:
    proc, _, store_dir = _history_run(tmp_path, "--parallel", "3", FAKE_RC="137")
    assert proc.returncode == 137
    (run,) = _store(store_dir, "run")
    assert all(v == {"rc": 137, "status": "killed"} for v in run["lanes"].values())
    assert run["mode"] == "full"


@_HISTORY_TIMEOUT
def test_a_select_run_is_mode_select_and_a_full_selection_is_mode_full(tmp_path: Path) -> None:
    sel = _selection(tmp_path / "s", RAIL)
    _, _, store_dir = _history_run(tmp_path / "a", "--parallel", "3", "--select", str(sel))
    (run,) = _store(store_dir, "run")
    assert run["mode"] == "select" and set(run["lanes"]) == {"chats-list"}
    node_sel = _selection(tmp_path / "n", RAIL, f"{PICKER}::test_skip_link_first_tab")
    _, _, store_dir = _history_run(tmp_path / "c", "--parallel", "3", "--select", str(node_sel))
    (run,) = _store(store_dir, "run")  # the smoke child is a lane like any other
    assert set(run["lanes"]) == {"chats-list", "selected-smoke"}
    assert run["lanes"]["selected-smoke"]["status"] == "ok"
    full = _selection(tmp_path / "f", "FULL because a test says so")
    _, _, store_dir = _history_run(tmp_path / "b", "--parallel", "3", "--select", str(full))
    (run,) = _store(store_dir, "run")
    assert run["mode"] == "full" and set(run["lanes"]) == set(LANES)


@_HISTORY_TIMEOUT
def test_an_aborted_parallel_run_records_nothing(tmp_path: Path) -> None:
    import signal
    import time

    env = _history_env(tmp_path, FAKE_SLEEP="30")
    out = tmp_path / "out"
    proc = subprocess.Popen(
        ["bash", str(SCRIPT), "--parallel", "3"],
        cwd=REPO,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.time() + 60
        while time.time() < deadline and len(list(out.glob("args.*"))) < 1:
            time.sleep(0.2)
        assert list(out.glob("args.*")), "no lane child started"
        proc.send_signal(signal.SIGTERM)
        try:
            stdout, _ = proc.communicate(timeout=_SUBPROCESS_TIMEOUT)
        except subprocess.TimeoutExpired as exc:
            pytest.fail(
                f"aborted runner still running after {_SUBPROCESS_TIMEOUT}s\n"
                f"stdout: {_text(exc.stdout)}\nstderr: {_text(exc.stderr)}"
            )
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.communicate()
    assert proc.returncode == 143
    assert "parallel run aborted" in stdout
    assert [c.split()[2] for c in _calls(out)] == ["fingerprint"]  # no record
    assert not (tmp_path / "store" / "failures.jsonl").exists()


@_HISTORY_TIMEOUT
def test_a_timed_out_lane_run_is_not_recorded(tmp_path: Path) -> None:
    proc, out, store_dir = _history_run(
        tmp_path, "--lane", "chats-list", TEST_TIMEOUT="2", FAKE_SLEEP="30"
    )
    assert proc.returncode == 137 and "TIMEOUT after 2s" in proc.stderr
    assert [c.split()[2] for c in _calls(out)] == ["fingerprint"]
    assert not store_dir.exists()


def _script_text() -> str:
    return SCRIPT.read_text()


def test_summary_done_is_set_before_the_recorder_and_the_signals_are_ignored_for_it() -> None:
    text = _script_text()
    result = text.index('echo "PARALLEL_RESULT rc=$final')
    done = text.index("summary_done=1\n", result)
    ignore = text.index("trap '' TERM INT USR1", done)
    recorder = text.index("history_py record --dir", done)
    final = text.index('exit "$final"', done)
    assert result < done < ignore < recorder < final
    # the raw rcs come from lane_rc, not the summary loop's rewritten rc
    assert '"$l=${lane_rc[$l]:-}"' in text


def test_the_single_lane_recorder_runs_with_the_signals_ignored() -> None:
    text = _script_text()
    start = text.index('if [[ -n "$hist_tmp" ]]; then\n  if [[ "$timed_out"')
    ignore = text.index("trap '' TERM INT USR1", start)
    recorder = text.index("history_py record --mode lane", start)
    assert start < ignore < recorder
    # the exit traps that would turn a signal into 143/130 are set earlier and still active
    assert text.index("trap 'exit 143' TERM", text.index("trap cleanup EXIT")) < start


def test_the_recorder_gets_absolute_paths_because_it_runs_from_the_repo_root() -> None:
    text = _script_text()
    assert '( cd "$repo_root" && timeout -k 5 60 "$hist_python"' in text
    assert 'hist_python="$PWD/$hist_python"' in text
    assert 'lane_dir="$PWD/$lane_dir"' in text
    assert 'hist_junit="$PWD/$hist_junit"' in text


def test_the_history_hooks_sit_outside_the_lane_definition_region() -> None:
    from scripts.test_map import shell_lanes

    text = _script_text()
    ranges = shell_lanes.regions(text)
    assert ranges
    for n, line in enumerate(text.splitlines(), 1):
        if "history_" in line or "hist_" in line or "THE_ONE_TEST_HISTORY" in line:
            assert not any(a <= n <= b for a, b in ranges), f"line {n} is inside a lane region"


def test_history_is_opted_out_in_ci_and_documented_in_help() -> None:
    assert "THE_ONE_TEST_HISTORY=0" in _browser_script()
    proc = _list("--help")
    assert "THE_ONE_TEST_HISTORY=0" in proc.stdout and "scripts.test_history report" in proc.stdout
    assert _clean_env()["THE_ONE_TEST_HISTORY"] == "0"
