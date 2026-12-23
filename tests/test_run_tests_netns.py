"""``scripts/run-tests.sh`` network isolation (sortie 34, DD3): isolate by default,
``THE_ONE_TEST_NETNS=0`` to opt out, never a quiet fallback.

``unshare``, ``ip``, ``uname`` and the pytest interpreter are stubs, so nothing here needs user
namespaces. The exit-2 paths' side effects (no doodlebug record, no history directory) are in
``tests/test_run_tests_doodlebug.py``.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest
from _runner_helpers import REPO, SCRIPT, _clean_env

pytestmark = pytest.mark.timeout(240)

FAKE_UNSHARE = """#!/usr/bin/env bash
echo "$*" >> "${FAKE_OUT:?}/unshare.calls"
if [[ "${FAKE_UNSHARE_FAIL:-}" == "1" ]]; then exit 1; fi
shift
exec "$@"
"""

FAKE_PYTEST = """#!/usr/bin/env bash
if [[ "${1:-}" == "-m" && "${2:-}" == "scripts.test_history" ]]; then exit 0; fi
printf 'netns=%s inside=%s\\n' "${THE_ONE_TEST_NETNS-unset}" "${THE_ONE_TEST_IN_NETNS-unset}" \\
  > "${FAKE_OUT:?}/env.$$"
for a in "$@"; do
  case "$a" in --junitxml=*) printf '<testsuites/>\\n' > "${a#--junitxml=}" ;; esac
done
exit 0
"""


class Stubs:
    def __init__(self, root: Path) -> None:
        self.out = root / "out"
        self.bin = root / "bin"
        self.lanes = root / "lanes"
        self.out.mkdir()
        self.bin.mkdir()
        for name, text in (
            ("unshare", FAKE_UNSHARE),
            ("ip", "#!/usr/bin/env bash\nexit 0\n"),
            ("uname", '#!/usr/bin/env bash\necho "${FAKE_UNAME:-Linux}"\n'),
            ("python", FAKE_PYTEST),
        ):
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)

    def run(self, *args: str, netns: str | None, **env: str) -> subprocess.CompletedProcess[str]:
        """Run the script; ``netns=None`` leaves THE_ONE_TEST_NETNS unset."""
        full = _clean_env()
        del full["THE_ONE_TEST_NETNS"]
        full.pop("THE_ONE_TEST_IN_NETNS", None)
        if netns is not None:
            full["THE_ONE_TEST_NETNS"] = netns
        full.update(
            PATH=f"{self.bin}:{os.environ['PATH']}",
            PYTHON=str(self.bin / "python"),
            FAKE_OUT=str(self.out),
            TEST_LANE_DIR=str(self.lanes),
            TEST_TIMEOUT="120",
            **env,
        )
        return subprocess.run(
            ["bash", str(SCRIPT), *args],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=180,
            env=full,
        )

    def unshare_calls(self) -> list[str]:
        log = self.out / "unshare.calls"
        return log.read_text().splitlines() if log.exists() else []

    def child_envs(self) -> list[str]:
        return [f.read_text().strip() for f in self.out.glob("env.*")]


@pytest.fixture
def stubs(tmp_path: Path) -> Stubs:
    return Stubs(tmp_path)


@pytest.mark.parametrize("netns", [None, "1"], ids=["unset", "1"])
@pytest.mark.parametrize("args", [("tests/test_x.py",), ("--lane", "routing")], ids=["run", "lane"])
def test_unset_and_1_run_pytest_inside_a_namespace(stubs: Stubs, netns, args) -> None:
    done = stubs.run(*args, netns=netns)
    assert done.returncode == 0, done.stderr
    assert stubs.child_envs() == ["netns=1 inside=1"]
    probe, run = stubs.unshare_calls()
    assert probe.startswith("-rn ") and "-m pytest" not in probe
    assert run.startswith("-rn ") and "-m pytest" in run
    assert "isolated loopback-only network namespace" in done.stderr


def test_0_runs_with_the_hosts_network(stubs: Stubs) -> None:
    done = stubs.run("tests/test_x.py", netns="0")
    assert done.returncode == 0, done.stderr
    assert stubs.child_envs() == ["netns=0 inside=unset"] and stubs.unshare_calls() == []
    assert "network" not in done.stdout + done.stderr


@pytest.mark.parametrize("args", [("tests/test_x.py",), ("--lane", "routing")], ids=["run", "lane"])
def test_unset_on_another_system_runs_unisolated_and_says_so_once(stubs: Stubs, args) -> None:
    done = stubs.run(*args, netns=None, FAKE_UNAME="Darwin")
    assert done.returncode == 0, done.stderr
    assert stubs.child_envs() == ["netns=0 inside=unset"] and stubs.unshare_calls() == []
    said = [ln for ln in (done.stdout + done.stderr).splitlines() if "isolation" in ln]
    assert said == ["run-tests.sh: network isolation needs Linux; running with the host's network"]


@pytest.mark.parametrize(
    ("args", "value"),
    [
        *[(("tests/test_x.py",), value) for value in ("", "true", "yes", "2", " 1")],
        (("--lane", "routing", "--list"), "true"),
        (("--parallel", "3"), "true"),
        (("--parallel", "3", "--plan"), "true"),
    ],
    ids=["empty", "true", "yes", "2", "spaced", "list", "parallel", "plan"],
)
def test_any_other_value_exits_2_naming_the_accepted_ones(stubs: Stubs, args, value) -> None:
    done = stubs.run(*args, netns=value)
    assert done.returncode == 2
    assert "expected 1 (isolate), 0 (use the host's network) or unset" in done.stderr
    assert stubs.child_envs() == [] and stubs.unshare_calls() == [] and not stubs.lanes.exists()


def test_help_works_with_a_bad_value(stubs: Stubs) -> None:
    done = stubs.run("--help", netns="true")
    assert done.returncode == 0 and "THE_ONE_TEST_NETNS" in done.stdout


@pytest.mark.parametrize(
    "args",
    [("--help",), ("--lane", "routing", "--list"), ("--parallel", "3", "--plan")],
    ids=["help", "list", "plan"],
)
def test_modes_that_run_no_test_need_no_namespace(stubs: Stubs, args) -> None:
    done = stubs.run(*args, netns=None, FAKE_UNSHARE_FAIL="1")
    assert done.returncode == 0, done.stderr
    assert stubs.unshare_calls() == []


@pytest.mark.parametrize(
    ("netns", "system", "child", "said"),
    [
        (None, "Linux", "netns=1 inside=1", "network isolation on: each lane"),
        ("1", "Linux", "netns=1 inside=1", "network isolation on: each lane"),
        ("0", "Linux", "netns=0 inside=unset", "network isolation off (THE_ONE_TEST_NETNS=0)"),
        (None, "Darwin", "netns=0 inside=unset", "network isolation needs Linux"),
    ],
    ids=["unset", "1", "0", "unset-darwin"],
)
def test_parallel_decides_once_and_the_children_inherit_it(
    stubs: Stubs, netns, system, child, said
) -> None:
    done = stubs.run("--parallel", "3", netns=netns, FAKE_UNAME=system)
    assert done.returncode == 0, done.stdout + done.stderr
    envs = stubs.child_envs()
    assert len(envs) > 3 and set(envs) == {child}
    decisions = [ln for ln in done.stderr.splitlines() if "network isolation" in ln]
    assert len(decisions) == 1 and said in decisions[0], done.stderr
    logs = "".join(f.read_text() for f in stubs.lanes.glob("*.log"))
    assert "needs Linux" not in logs
