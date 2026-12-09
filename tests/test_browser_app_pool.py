"""The browser suite's warm app pool (M39 F3 L2). No browser, no server: fake start/wait/Popen.

Pins the pool's independence (no server or data dir handed out twice), its demand rules, its
fallbacks, the dying list, the off switches, the moved spawn names and the off-path source the
test-map's spawner finder reads.
"""

from __future__ import annotations

import ast
import inspect
import re
import signal
import subprocess
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest
from browser import _app_pool as pool_mod
from browser import _app_spawn
from browser import _test_map_recording as recording

from scripts.test_map import spawners

REPO = Path(__file__).resolve().parent.parent
BROWSER = REPO / "tests" / "browser"


class FakeProc:
    """Enough of ``subprocess.Popen``: alive until it is signalled (unless it ignores SIGTERM)."""

    def __init__(self, ignore_term: bool = False, dead: bool = False) -> None:
        self.returncode: int | None = 1 if dead else None
        self.ignore_term = ignore_term
        self.signals: list[int] = []
        self.killed = False

    def poll(self) -> int | None:
        return self.returncode

    def send_signal(self, sig: int) -> None:
        self.signals.append(sig)
        if sig == signal.SIGTERM and not self.ignore_term and self.returncode is None:
            self.returncode = 0

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9

    def wait(self, timeout: float | None = None) -> int:
        if self.returncode is None:
            raise subprocess.TimeoutExpired("fake", timeout or 0)
        return self.returncode


class Harness:
    """Fake start/wait/spawn that record what the pool did."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path = tmp_path
        self.n = 0
        self.procs: list[FakeProc] = []
        self.start_dirs: list[Path] = []
        self.waited: list[str] = []
        self.registered: list[str] = []
        self.unregistered: list[str] = []
        self.direct_dirs: list[Path] = []
        self.bad: set[int] = set()  # spare numbers that fail to become ready
        self.dead_on_start: set[int] = set()
        self.fail_start_at: set[int] = set()  # start() call numbers that raise
        self.now = 0.0
        self.logs: list[str] = []
        self.next_proc: FakeProc | None = None
        self.next_spawn_proc: FakeProc | None = None

    def start(self, spare_dir: Path, *a: object, **k: object) -> _app_spawn.AppHandle:
        n = self.n
        self.n += 1
        if n in self.fail_start_at:
            raise OSError(f"start {n} failed")
        self.start_dirs.append(spare_dir)
        proc = self.next_proc or FakeProc(dead=n in self.dead_on_start)
        self.next_proc = None
        self.procs.append(proc)
        data_dir = spare_dir / "the-one-data"
        return _app_spawn.AppHandle(
            base_url=f"http://127.0.0.1:{9000 + n}",
            proc=proc,  # type: ignore[arg-type]
            credential=f"cred-{n}",  # type: ignore[arg-type]
            data_dir=data_dir,
            ready_timeout=1.0,
        )

    def wait(self, handle: _app_spawn.AppHandle) -> None:
        self.waited.append(handle.base_url)
        if int(handle.base_url.rsplit(":", 1)[1]) - 9000 in self.bad:
            raise RuntimeError("did not become ready")

    def spawn(self, tmp_path: Path, *a: object, **k: object):
        self.direct_dirs.append(tmp_path)
        proc = self.next_spawn_proc or FakeProc()
        self.next_spawn_proc = None
        self.procs.append(proc)
        return "http://127.0.0.1:7000", proc, "direct-cred", tmp_path / "the-one-data"

    def make(self, depth: int = 2, demand: int = 5) -> pool_mod.Pool:
        root = self.tmp_path / "root"

        def make_root() -> Path:
            root.mkdir(exist_ok=True)
            return root

        return pool_mod.Pool(
            depth,
            demand,
            make_root,
            start=self.start,
            wait=self.wait,
            spawn=self.spawn,
            register=lambda url, cred: self.registered.append(url),
            unregister=lambda url: self.unregistered.append(url),
            clock=lambda: self.now,
            log=self.logs.append,
        )


@pytest.fixture
def h(tmp_path: Path) -> Harness:
    return Harness(tmp_path)


def _t(h: Harness) -> Path:
    return h.tmp_path / "test"


# ── independence ───────────────────────────────────────────────────────────


def test_no_server_is_handed_out_twice(h: Harness) -> None:
    pool = h.make(depth=2, demand=6)
    pool.fill()
    taken = [pool.take(_t(h)) for _ in range(6)]
    assert len({t[0] for t in taken}) == 6
    assert len({id(t[1]) for t in taken}) == 6
    assert pool.taken == 6 and pool.direct == 0


def test_no_data_dir_is_reused(h: Harness) -> None:
    pool = h.make(depth=2, demand=6)
    pool.fill()
    dirs = [pool.take(_t(h))[3] for _ in range(6)]
    assert len(set(dirs)) == 6
    assert len(set(h.start_dirs)) == len(h.start_dirs) == 6
    assert all(d.parent.parent.name == "root" for d in dirs)  # root/spare-N/the-one-data


def test_credential_is_registered_at_take_never_at_spawn(h: Harness) -> None:
    pool = h.make(depth=2, demand=4)
    pool.fill()
    assert h.registered == []
    url = pool.take(_t(h))[0]
    assert h.registered == [url]


# ── demand ─────────────────────────────────────────────────────────────────


def test_refill_is_capped_at_the_demand(h: Harness) -> None:
    pool = h.make(depth=2, demand=3)
    pool.fill()
    assert h.n == 2
    pool.take(_t(h))  # demand 2 -> two spares needed: refill to 2
    assert len(pool.spares) == 2 and h.n == 3
    pool.take(_t(h))  # demand 1 -> only one spare may stand
    assert len(pool.spares) == 1 and h.n == 3
    pool.take(_t(h))  # demand 0 -> none
    assert len(pool.spares) == 0 and h.n == 3


def test_no_spare_starts_when_nothing_requests_a_pooled_fixture(h: Harness) -> None:
    pool = h.make(depth=2, demand=0)
    pool.fill()
    assert h.n == 0 and not h.start_dirs


def test_zero_demand_take_is_direct_not_a_fallback_and_demand_stays_at_zero(h: Harness) -> None:
    pool = h.make(depth=2, demand=0)
    result = pool.take(_t(h))
    assert result[0] == "http://127.0.0.1:7000"
    assert (pool.direct, pool.fallbacks, pool.demand) == (1, 0, 0)
    assert h.direct_dirs == [_t(h)]
    assert h.n == 0  # a direct take over zero demand starts no spare


def test_an_emptied_pool_takes_direct(h: Harness) -> None:
    pool = h.make(depth=1, demand=1)
    pool.fill()
    pool.take(_t(h))
    pool.take(_t(h))  # an undercounted request: nothing left
    assert (pool.taken, pool.direct, pool.fallbacks, pool.demand) == (1, 1, 0, 0)


class _Item:
    def __init__(self, *names: str) -> None:
        self.fixturenames = list(names)


def test_demand_counts_items_whose_closure_includes_a_pooled_fixture() -> None:
    items = [
        _Item("page", "app_clean"),
        _Item("page", "app_with_data_dir"),
        _Item("page"),
        _Item("app_clean", "app_with_data_dir"),  # one item, one take
    ]
    assert pool_mod.count_demand(items) == 3  # type: ignore[arg-type]


def _session(items: list[_Item], *, collectonly: bool = False) -> SimpleNamespace:
    config = SimpleNamespace(
        option=SimpleNamespace(collectonly=collectonly), _tmp_path_factory=None
    )
    return SimpleNamespace(config=config, items=items)


def test_configure_starts_nothing_under_collect_only(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pool_mod, "_pool", None)
    monkeypatch.setattr(pool_mod, "start_app", h.start)
    pool_mod.configure(_session([_Item("app_clean")], collectonly=True), {})  # type: ignore[arg-type]
    assert not pool_mod.active() and h.n == 0


def test_configure_starts_nothing_without_demand(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pool_mod, "_pool", None)
    pool_mod.configure(_session([_Item("page")]), {})  # type: ignore[arg-type]
    assert not pool_mod.active()


def test_configure_builds_and_fills_a_pool_then_finish_is_a_no_op_after(
    h: Harness, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Factory:
        def mktemp(self, name: str, numbered: bool = True) -> Path:
            assert name == "app-pool" and numbered is False
            (h.tmp_path / name).mkdir()
            return h.tmp_path / name

    monkeypatch.setattr(pool_mod, "_pool", None)
    monkeypatch.setattr(pool_mod, "start_app", h.start)
    session = _session([_Item("app_clean")] * 3)
    session.config._tmp_path_factory = Factory()
    pool_mod.configure(session, {})  # type: ignore[arg-type]
    assert pool_mod.active() and h.n == 2
    pool_mod.finish()
    assert "[app-pool]" in capsys.readouterr().err
    assert not pool_mod.active()
    pool_mod.finish()  # nothing configured: silent
    assert capsys.readouterr().err == ""


# ── dead and unready spares ────────────────────────────────────────────────


def test_a_spare_that_has_exited_is_not_handed_out(h: Harness) -> None:
    pool = h.make(depth=2, demand=4)
    h.dead_on_start = {0}
    pool.fill()
    url, proc, _cred, _dir = pool.take(_t(h))
    assert url == "http://127.0.0.1:7000"  # the direct spawn, not the dead spare
    assert h.waited == []  # never waited on a dead process
    assert h.registered == []
    assert (pool.fallbacks, pool.direct, pool.taken) == (1, 0, 0)
    assert any("exited" in line for line in h.logs)


def test_an_unready_spare_falls_back_to_a_direct_spawn(h: Harness) -> None:
    pool = h.make(depth=2, demand=4)
    h.bad = {0}
    pool.fill()
    url = pool.take(_t(h))[0]
    assert url == "http://127.0.0.1:7000"
    assert pool.fallbacks == 1 and pool.taken == 0
    assert "http://127.0.0.1:9000" not in h.registered
    assert h.procs[0].signals == [signal.SIGTERM]  # the failed spare was terminated
    assert any("not ready" in line for line in h.logs)
    nxt = pool.take(_t(h))[0]  # the next spare is intact
    assert nxt == "http://127.0.0.1:9001"


# ── a raising refill gives the produced server back (squawk 0482) ──────────


def test_a_raising_refill_releases_the_claimed_server(h: Harness) -> None:
    pool = h.make(depth=1, demand=4)
    h.next_proc = FakeProc(ignore_term=True)  # stays alive, so it stays on the dying list
    pool.fill()  # start call 0
    h.fail_start_at = {1}  # the refill inside take
    with pytest.raises(OSError, match="start 1 failed"):
        pool.take(_t(h))
    assert h.registered == ["http://127.0.0.1:9000"]  # claimed, registered...
    assert h.unregistered == ["http://127.0.0.1:9000"]  # ...then given back
    assert [p for p, _ in pool.dying] == [h.procs[0]]
    assert h.procs[0].signals == [signal.SIGTERM]


def test_a_raising_refill_releases_the_fallback_server(h: Harness) -> None:
    pool = h.make(depth=1, demand=4)
    h.bad = {0}
    pool.fill()  # start call 0, which will not become ready
    h.fail_start_at = {1}
    direct = h.next_spawn_proc = FakeProc(ignore_term=True)
    with pytest.raises(OSError, match="start 1 failed"):
        pool.take(_t(h))
    assert pool.fallbacks == 1
    assert h.unregistered == ["http://127.0.0.1:7000"]  # the direct spawn handed back
    assert direct.signals == [signal.SIGTERM]
    assert direct in [p for p, _ in pool.dying]


def test_a_raising_refill_releases_the_direct_server(h: Harness) -> None:
    pool = h.make(depth=1, demand=4)  # no fill: take spawns directly
    h.fail_start_at = {0}
    direct = h.next_spawn_proc = FakeProc(ignore_term=True)
    with pytest.raises(OSError, match="start 0 failed"):
        pool.take(_t(h))
    assert pool.direct == 1
    assert h.unregistered == ["http://127.0.0.1:7000"]
    assert direct.signals == [signal.SIGTERM]
    assert direct in [p for p, _ in pool.dying]


# ── release and the dying list ─────────────────────────────────────────────


def test_release_unregisters_and_terminates_without_waiting(h: Harness) -> None:
    pool = h.make(depth=1, demand=2)
    pool.fill()
    url, proc, _c, _d = pool.take(_t(h))
    pool.release(proc, url)
    assert h.unregistered == [url]
    assert proc.signals == [signal.SIGTERM]


def test_the_dying_list_kills_after_ten_seconds_with_an_injected_clock(
    h: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    noted: list[int] = []
    monkeypatch.setattr(recording, "note_killed", lambda: noted.append(1))
    stubborn = FakeProc(ignore_term=True)
    h.next_proc = stubborn
    pool = h.make(depth=1, demand=2)
    pool.fill()
    url, proc, _c, _d = pool.take(_t(h))
    assert proc is stubborn
    pool.release(proc, url)
    assert not stubborn.killed and len(pool.dying) == 1
    h.now = 9.9
    pool.reap()
    assert not stubborn.killed
    h.now = 10.1
    pool.reap()
    assert stubborn.killed and pool.kills == 1 and noted == [1] and pool.dying == []


def test_a_polite_exit_is_forgotten_not_killed(h: Harness) -> None:
    pool = h.make(depth=1, demand=2)
    pool.fill()
    url, proc, _c, _d = pool.take(_t(h))
    pool.release(proc, url)
    pool.reap()
    assert pool.dying == [] and pool.kills == 0 and not proc.killed


def test_finish_drains_spares_and_the_dying_list(h: Harness) -> None:
    stubborn = FakeProc(ignore_term=True)
    h.next_proc = stubborn
    pool = h.make(depth=2, demand=5)
    pool.fill()
    url, proc, _c, _d = pool.take(_t(h))
    pool.release(proc, url)  # stubborn is dying
    standing = list(pool.spares)
    line = pool.finish()
    assert not pool.spares and pool.dying == []
    assert all(s.proc.signals == [signal.SIGTERM] for s in standing)
    assert stubborn.killed and pool.kills == 1
    assert (
        "kills=1" in line and "started=3" in line and "taken=1" in line and "peak_spares=2" in line
    )


# ── settings ───────────────────────────────────────────────────────────────


def test_depth_parsing() -> None:
    assert pool_mod.parse_depth(None) == 2
    assert pool_mod.parse_depth("") == 2
    assert pool_mod.parse_depth("0") == 0
    assert pool_mod.parse_depth(" 3 ") == 3
    for bad in ("-1", "two", "1.5"):
        with pytest.raises(ValueError, match=pool_mod.ENV):
            pool_mod.parse_depth(bad)


def test_the_pool_is_off_when_the_test_map_recording_is_on() -> None:
    assert pool_mod.depth_from_env({}) == 2
    assert pool_mod.depth_from_env({pool_mod.ENV: "3"}) == 3
    assert pool_mod.depth_from_env({recording.RAW_ENV: "/somewhere"}) == 0
    assert pool_mod.depth_from_env({recording.RAW_ENV: "/somewhere", pool_mod.ENV: "3"}) == 0
    assert pool_mod.depth_from_env({pool_mod.ENV: "0"}) == 0


def test_configure_with_depth_zero_starts_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pool_mod, "_pool", None)
    pool_mod.configure(_session([_Item("app_clean")]), {pool_mod.ENV: "0"})  # type: ignore[arg-type]
    assert not pool_mod.active()


def test_a_bad_depth_fails_at_configure_with_a_clear_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(pool_mod.ENV, "lots")
    with pytest.raises(pytest.UsageError, match=pool_mod.ENV):
        pool_mod.validate(None)  # type: ignore[arg-type]


# ── names, off path and the spawner finder ─────────────────────────────────


def _browser_conftest_imports() -> set[str]:
    names: set[str] = set()
    for path in BROWSER.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "browser.conftest":
                names.update(a.name for a in node.names)
    return names


def test_every_name_browser_tests_import_from_conftest_still_resolves() -> None:
    from browser import conftest

    names = _browser_conftest_imports()
    assert {"_spawn_app", "_teardown_proc", "credentialed_context", "RestartableApp"} <= names
    missing = sorted(n for n in names if not hasattr(conftest, n))
    assert missing == []
    assert conftest._spawn_app is _app_spawn._spawn_app
    assert conftest._teardown_proc is _app_spawn._teardown_proc


def test_spawn_app_keeps_its_signature() -> None:
    sig = inspect.signature(_app_spawn._spawn_app)
    assert list(sig.parameters) == [
        "tmp_path",
        "extra_env",
        "seed_db",
        "data_dir",
        "port",
        "credential",
    ]
    assert [p.kind.name for p in sig.parameters.values()][2:] == ["KEYWORD_ONLY"] * 4


def _fixture_src(name: str) -> str:
    src = (BROWSER / "conftest.py").read_text(encoding="utf-8")
    start = src.index(f"def {name}(")
    return src[start : src.index("\n@pytest.fixture", start)]


@pytest.mark.parametrize("name", ["app_clean", "app_with_data_dir"])
def test_the_pooled_fixtures_keep_the_literal_off_path(name: str) -> None:
    """``scripts/test_map/spawners.py`` finds spawners by a literal ``_spawn_app`` call."""
    src = _fixture_src(name)
    assert "_spawn_app(tmp_path)" in src
    assert "_teardown_proc(" in src
    assert "app_pool.take(" in src and "app_pool.release(" in src


def test_the_spawner_finder_still_includes_a_file_that_uses_only_app_clean(tmp_path: Path) -> None:
    base = tmp_path / "tests" / "browser"
    base.mkdir(parents=True)
    conftest = _fixture_src("app_clean")
    (base / "conftest.py").write_text(
        "import pytest\nfrom browser._app_spawn import _spawn_app, _teardown_proc\n"
        "from browser import _app_pool as app_pool\n"
        f"@pytest.fixture\n{conftest}\n"
    )
    (base / "test_only_clean.py").write_text(textwrap.dedent("def test_a(app_clean): ...\n"))
    (base / "test_none.py").write_text("def test_b(page): ...\n")
    inside, excluded = spawners.derive(tmp_path)
    assert inside == ["tests/browser/test_only_clean.py"]
    assert "tests/browser/test_none.py" in excluded


def test_the_real_spawner_finder_includes_files_through_the_pooled_conftest() -> None:
    inside, _excluded = spawners.derive(REPO)
    assert "tests/browser/test_flow_gleepglorp_fill.py" in inside
    assert len(inside) > 100


def test_no_threads_in_the_pool_module() -> None:
    src = (BROWSER / "_app_pool.py").read_text(encoding="utf-8")
    assert not re.search(r"^\s*(import|from)\s+(threading|concurrent|asyncio)\b", src, re.M)
