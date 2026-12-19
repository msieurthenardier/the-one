"""The test catalog and its incremental sync (M40 F2 Leg 1), on synthetic scratch repos.

Every collect goes through the one seam ``catalog.COLLECT`` (a fake here), and lanes through
``catalog.FILE_LANES``; no test runs a real pytest collect.
"""

from __future__ import annotations

import gzip
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.test_history import bodies, catalog, catalog_cli, common, report, store
from tests._history_fixtures import TEST_FILE, commit, git, make_repo

SECOND = "tests/browser/test_b.py"
ENGINES = ("chromium", "webkit")


class FakeCollect:
    """Stands in for ``report.collect_items``: one item per engine for every AST function."""

    def __init__(self, repo: Path):
        self.repo = repo
        self.calls = 0
        self.errored: set[str] = set()
        self.fail: str | None = None
        self.hook = None

    def __call__(self, repo, timeout=300):
        self.calls += 1
        if self.hook:
            self.hook()
        if self.fail:
            return None, set(), self.fail
        ids = []
        for path in sorted((self.repo / "tests" / "browser").glob("test_*.py")):
            rel = path.relative_to(self.repo).as_posix()
            if rel in self.errored:
                continue
            try:
                found = bodies.functions(path.read_text(), rel)
            except SyntaxError:
                continue
            ids += [f"{ident}[{e}]" for ident in found for e in ENGINES]
        return ids, set(self.errored), None


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.delenv("THE_ONE_TEST_HISTORY", raising=False)
    return make_repo(tmp_path)


@pytest.fixture
def fake(repo, monkeypatch):
    collect = FakeCollect(repo)
    monkeypatch.setattr(catalog, "COLLECT", collect)
    return collect


@pytest.fixture
def parses(monkeypatch):
    """The paths ``catalog._parse`` was asked to parse."""
    seen: list[str] = []
    real = catalog._parse

    def counting(path, data):
        seen.append(path)
        return real(path, data)

    monkeypatch.setattr(catalog, "_parse", counting)
    return seen


@pytest.fixture
def hist(tmp_path):
    return tmp_path / "hist"


def write(repo: Path, rel: str, text: str) -> None:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text)


def cat_file(hist: Path, repo: Path) -> Path:
    return catalog.catalog_path(hist, catalog.worktree_of(repo))


def test_first_sync_builds_one_record_per_function(repo, fake, hist):
    res = catalog.sync(repo, hist)
    rec = res.catalog.records[f"{TEST_FILE}::test_x"]
    assert set(res.catalog.records) == {f"{TEST_FILE}::test_x", f"{TEST_FILE}::test_y"}
    assert rec["test"] == f"{TEST_FILE}::test_x"
    assert (rec["file"], rec["class"], rec["name"]) == (TEST_FILE, None, "test_x")
    assert rec["collected"] is True
    assert rec["items"] == [f"{TEST_FILE}::test_x[chromium]", f"{TEST_FILE}::test_x[webkit]"]
    assert rec["engines"] == ["chromium", "webkit"]
    assert rec["lane"] is None
    assert rec["marks"] == []
    assert len(rec["body_sha"]) == 32 and len(rec["minhash"]) == 64
    assert "code" not in rec and "first_seen" not in rec
    assert res.collected and res.parsed == 1 and res.wrote
    assert any("scripts/run-tests.sh" in n for n in res.notes)


def test_header_and_files(repo, fake, hist):
    res = catalog.sync(repo, hist)
    path = cat_file(hist, repo)
    header = json.loads(gzip.decompress(path.read_bytes()))["header"]
    worktree = catalog.worktree_of(repo)
    assert header["schema"] == catalog.SCHEMA and header["scheme"] == bodies.SCHEME_VERSION
    assert header["python"] == f"{sys.version_info.major}.{sys.version_info.minor}"
    assert header["worktree"] == worktree and header["key"] == path.name.split(".")[0]
    assert len(header["key"]) == 12
    assert header["head"] == git(repo, "rev-parse", "HEAD") and header["dirty"] is False
    assert header["collect_pending"] is False and header["tombstones"] == []
    assert set(header["inputs"]) == {TEST_FILE, "tests/conftest.py"}
    assert set(header["skeletons"]) == {TEST_FILE}
    assert (header["parsed"], header["collected"]) == (1, True)
    assert header["synced_at"] and "seconds" in header
    assert path.with_name(path.name.split(".")[0] + ".worktree").read_text() == worktree
    assert not [p for p in path.parent.iterdir() if p.name.endswith(".tmp")]
    assert res.catalog.header["inputs"] == header["inputs"]


def test_inputs_are_hashed_like_git_and_cover_the_helpers(repo, fake, hist):
    write(repo, "tests/browser/conftest.py", "# c\n")
    write(repo, "tests/browser/_helper.py", "X = 1\n")
    write(repo, "tests/_shared.py", "Y = 1\n")
    write(repo, "pyproject.toml", "[tool]\n")
    write(repo, "scripts/run-tests.sh", "#!/bin/sh\n")
    write(repo, "tests/browser/not_a_test.py", "Z = 1\n")
    res = catalog.sync(repo, hist)
    inputs = res.catalog.header["inputs"]
    assert set(inputs) == {
        TEST_FILE,
        "tests/conftest.py",
        "tests/browser/conftest.py",
        "tests/browser/_helper.py",
        "tests/_shared.py",
        "pyproject.toml",
        "scripts/run-tests.sh",
    }
    for rel, sha in inputs.items():
        assert sha == git(repo, "hash-object", rel)


def test_nothing_changed_parses_nothing_collects_nothing_and_does_not_rewrite(
    repo, fake, hist, parses
):
    catalog.sync(repo, hist)
    path = cat_file(hist, repo)
    stamp = path.stat().st_mtime_ns
    parses.clear()
    fake.calls = 0
    res = catalog.sync(repo, hist)
    assert (parses, fake.calls, res.parsed, res.collected, res.wrote) == ([], 0, 0, False, False)
    assert path.stat().st_mtime_ns == stamp
    assert len(res.catalog.records) == 2


def test_a_body_only_edit_parses_one_file_and_needs_no_collect(repo, fake, hist, parses):
    catalog.sync(repo, hist)
    write(repo, SECOND, "def test_z():\n    pass\n")
    catalog.sync(repo, hist)
    before = catalog.load(cat_file(hist, repo)).records
    parses.clear()
    fake.calls = 0
    write(repo, TEST_FILE, "def test_x():\n    assert 1\n\n\ndef test_y():\n    pass\n")
    res = catalog.sync(repo, hist)
    assert parses == [TEST_FILE] and fake.calls == 0 and not res.collected and res.wrote
    after = res.catalog.records
    x = f"{TEST_FILE}::test_x"
    assert after[x]["body_sha"] != before[x]["body_sha"]
    assert after[x]["items"] == before[x]["items"] and after[x]["collected"]
    assert after[f"{TEST_FILE}::test_y"]["body_sha"] == before[f"{TEST_FILE}::test_y"]["body_sha"]
    assert res.catalog.header["collect_pending"] is False


@pytest.mark.parametrize(
    "new_text",
    [
        "def test_x():\n    pass\n\n\ndef test_y():\n    pass\n\n\ndef test_w():\n    pass\n",
        "import pytest\n\n\n@pytest.mark.smoke\ndef test_x():\n    pass\n\n\ndef test_y(): ...\n",
        "LIMIT = 3\n\n\ndef test_x():\n    pass\n\n\ndef test_y():\n    pass\n",
        "def test_x(page):\n    pass\n\n\ndef test_y():\n    pass\n",
    ],
    ids=["new function", "decorator", "module constant", "signature"],
)
def test_a_skeleton_change_collects(repo, fake, hist, new_text):
    catalog.sync(repo, hist)
    fake.calls = 0
    write(repo, TEST_FILE, new_text)
    res = catalog.sync(repo, hist)
    assert fake.calls == 1 and res.collected


def test_added_and_removed_files_collect(repo, fake, hist):
    catalog.sync(repo, hist)
    fake.calls = 0
    write(repo, SECOND, "def test_z():\n    pass\n")
    res = catalog.sync(repo, hist)
    assert fake.calls == 1
    assert f"{SECOND}::test_z" in res.catalog.records
    assert res.catalog.records[f"{SECOND}::test_z"]["items"]
    (repo / SECOND).unlink()
    res = catalog.sync(repo, hist)
    assert fake.calls == 2
    assert set(res.catalog.records) == {f"{TEST_FILE}::test_x", f"{TEST_FILE}::test_y"}
    assert SECOND not in res.catalog.header["inputs"]
    assert SECOND not in res.catalog.header["skeletons"]


def test_a_collection_input_change_collects(repo, fake, hist, parses):
    catalog.sync(repo, hist)
    fake.calls = 0
    parses.clear()
    write(repo, "tests/conftest.py", "# changed\n")
    res = catalog.sync(repo, hist)
    assert fake.calls == 1 and parses == [] and res.collected


def test_a_file_with_no_tests_is_tracked_with_no_records(repo, fake, hist):
    write(repo, SECOND, "VALUE = 1\n")
    res = catalog.sync(repo, hist)
    assert SECOND in res.catalog.header["inputs"]
    assert not [r for r in res.catalog.records.values() if r["file"] == SECOND]


def test_an_untracked_and_a_dirty_file_count(repo, fake, hist):
    write(repo, SECOND, "def test_z():\n    pass\n")
    write(repo, TEST_FILE, "def test_x():\n    pass\n")
    res = catalog.sync(repo, hist)
    assert set(res.catalog.records) == {f"{TEST_FILE}::test_x", f"{SECOND}::test_z"}


def test_collect_free_with_a_needed_collect_sets_pending_and_the_next_sync_clears_it(
    repo, fake, hist
):
    catalog.sync(repo, hist)
    fake.calls = 0
    write(
        repo,
        TEST_FILE,
        "def test_x():\n    pass\n\n\ndef test_y():\n    pass\n\n\ndef test_n():\n    pass\n",
    )
    res = catalog.sync(repo, hist, collect=False)
    assert fake.calls == 0 and not res.collected and res.wrote
    assert res.catalog.header["collect_pending"] is True
    new = res.catalog.records[f"{TEST_FILE}::test_n"]
    assert new["collected"] is False and new["items"] == []
    assert res.catalog.records[f"{TEST_FILE}::test_x"]["items"]
    # advanced: the parsed file's hash moved on, so only the pending flag asks for a collect
    assert res.catalog.header["inputs"][TEST_FILE] == git(repo, "hash-object", TEST_FILE)
    res = catalog.sync(repo, hist)
    assert fake.calls == 1 and res.collected
    assert res.catalog.header["collect_pending"] is False
    assert res.catalog.records[f"{TEST_FILE}::test_n"]["collected"] is True


def test_collect_free_with_no_catalog_writes_nothing(repo, fake, hist):
    res = catalog.sync(repo, hist, collect=False)
    assert res.catalog.records == {} and not res.wrote and fake.calls == 0
    assert not hist.exists()


def test_a_budget_overrun_leaves_the_skipped_files_unadvanced(repo, fake, hist):
    write(repo, SECOND, "def test_z():\n    pass\n")
    catalog.sync(repo, hist)
    old = catalog.load(cat_file(hist, repo)).header
    fake.calls = 0
    write(repo, TEST_FILE, "def test_x():\n    assert 1\n")
    write(repo, SECOND, "def test_z():\n    assert 2\n")
    res = catalog.sync(repo, hist, collect=False, budget=-1)
    h = res.catalog.header
    assert res.parsed == 0 and fake.calls == 0 and h["collect_pending"] is True
    assert h["inputs"][TEST_FILE] == old["inputs"][TEST_FILE]
    assert h["inputs"][SECOND] == old["inputs"][SECOND]
    assert h["skeletons"] == old["skeletons"]
    assert set(res.catalog.records) == {
        f"{TEST_FILE}::test_x",
        f"{TEST_FILE}::test_y",
        f"{SECOND}::test_z",
    }
    res = catalog.sync(repo, hist)
    assert res.parsed == 2 and res.collected


def test_a_parse_failure_keeps_the_records_and_the_hash(repo, fake, hist):
    first = catalog.sync(repo, hist)
    old_hash = first.catalog.header["inputs"][TEST_FILE]
    write(repo, TEST_FILE, "def test_x(:\n")
    res = catalog.sync(repo, hist)
    assert any("could not parse" in n for n in res.notes)
    assert set(res.catalog.records) == set(first.catalog.records)
    assert res.catalog.header["inputs"][TEST_FILE] == old_hash
    write(repo, TEST_FILE, "def test_x():\n    pass\n")
    res = catalog.sync(repo, hist)
    assert set(res.catalog.records) == {f"{TEST_FILE}::test_x"}
    assert res.catalog.header["inputs"][TEST_FILE] != old_hash


def test_a_new_file_that_fails_to_parse_is_retried_and_does_not_collect_each_time(repo, fake, hist):
    catalog.sync(repo, hist)
    write(repo, SECOND, "def test_z(:\n")
    fake.calls = 0
    res = catalog.sync(repo, hist)
    assert SECOND not in res.catalog.header["inputs"] and fake.calls == 0
    write(repo, SECOND, "def test_z():\n    pass\n")
    res = catalog.sync(repo, hist)
    assert fake.calls == 1 and f"{SECOND}::test_z" in res.catalog.records


def test_a_collect_error_file_keeps_its_items_and_refreshes_once_fixed(repo, fake, hist):
    first = catalog.sync(repo, hist)
    old = first.catalog.header
    old_items = first.catalog.records[f"{TEST_FILE}::test_x"]["items"]
    write(repo, TEST_FILE, "def test_x():\n    pass\n\n\ndef test_q():\n    pass\n")
    fake.errored = {TEST_FILE}
    res = catalog.sync(repo, hist)
    h = res.catalog.header
    assert h["collect_pending"] is True
    assert h["inputs"][TEST_FILE] == old["inputs"][TEST_FILE]
    assert h["skeletons"][TEST_FILE] == old["skeletons"][TEST_FILE]
    assert res.catalog.records[f"{TEST_FILE}::test_x"]["items"] == old_items
    fake.errored = set()
    res = catalog.sync(repo, hist)
    assert res.collected and res.catalog.header["collect_pending"] is False
    assert res.catalog.records[f"{TEST_FILE}::test_q"]["items"]
    assert res.catalog.header["inputs"][TEST_FILE] == git(repo, "hash-object", TEST_FILE)


def test_a_whole_collect_failure_keeps_the_items_and_says_why(repo, fake, hist, capsys):
    first = catalog.sync(repo, hist)
    write(repo, SECOND, "def test_z():\n    pass\n")
    fake.fail = "collect-only failed: TimeoutExpired"
    res = catalog.sync(repo, hist)
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "TimeoutExpired" in err
    assert not res.collected and res.catalog.header["collect_pending"] is True
    x = f"{TEST_FILE}::test_x"
    assert res.catalog.records[x]["items"] == first.catalog.records[x]["items"]
    assert res.catalog.records[f"{SECOND}::test_z"]["items"] == []
    fake.fail = None
    res = catalog.sync(repo, hist)
    assert res.collected and res.catalog.records[f"{SECOND}::test_z"]["items"]


def test_a_file_edited_during_the_collect_is_not_advanced(repo, fake, hist):
    first = catalog.sync(repo, hist)
    old = first.catalog.header["inputs"][TEST_FILE]
    write(repo, TEST_FILE, "def test_x():\n    pass\n\n\ndef test_n():\n    pass\n")
    fake.hook = lambda: write(
        repo, TEST_FILE, "def test_x():\n    assert 3\n\n\ndef test_n():\n    pass\n"
    )
    res = catalog.sync(repo, hist)
    assert res.catalog.header["inputs"][TEST_FILE] == old
    assert res.catalog.header["collect_pending"] is True
    fake.hook = None
    fake.calls = 0
    res = catalog.sync(repo, hist)
    assert fake.calls == 1 and res.catalog.header["collect_pending"] is False
    assert res.catalog.header["inputs"][TEST_FILE] == git(repo, "hash-object", TEST_FILE)


def test_force_collect(repo, fake, hist):
    catalog.sync(repo, hist)
    fake.calls = 0
    res = catalog.sync(repo, hist, force_collect=True)
    assert fake.calls == 1 and res.collected


def test_lanes_refresh_when_the_file_set_or_the_script_changes(repo, hist, monkeypatch):
    write(repo, "scripts/run-tests.sh", "#!/bin/sh\n")
    commit(repo, "script")
    monkeypatch.setattr(catalog, "COLLECT", FakeCollect(repo))
    calls = []

    def lanes(_repo):
        calls.append(1)
        return {TEST_FILE: "alpha", SECOND: "beta"}

    monkeypatch.setattr(catalog, "FILE_LANES", lanes)
    res = catalog.sync(repo, hist)
    assert res.catalog.records[f"{TEST_FILE}::test_x"]["lane"] == "alpha" and len(calls) == 1
    catalog.sync(repo, hist)
    assert len(calls) == 1
    write(repo, TEST_FILE, "def test_x():\n    assert 1\n\n\ndef test_y():\n    pass\n")
    catalog.sync(repo, hist)
    assert len(calls) == 1  # a body edit does not refresh lanes
    write(repo, SECOND, "def test_z():\n    pass\n")
    res = catalog.sync(repo, hist)
    assert len(calls) == 2 and res.catalog.records[f"{SECOND}::test_z"]["lane"] == "beta"
    write(repo, "scripts/run-tests.sh", "#!/bin/sh\n# edited\n")
    catalog.sync(repo, hist)
    assert len(calls) == 3


def test_a_lanes_failure_is_a_note_not_an_exception(repo, hist, monkeypatch):
    write(repo, "scripts/run-tests.sh", "#!/bin/sh\n")
    monkeypatch.setattr(catalog, "COLLECT", FakeCollect(repo))

    def boom(_repo):
        raise FileNotFoundError("x")

    monkeypatch.setattr(catalog, "FILE_LANES", boom)
    res = catalog.sync(repo, hist)
    assert any("lanes unavailable" in n for n in res.notes)
    assert all(r["lane"] is None for r in res.catalog.records.values())


def test_the_version_guard_refingerprints_from_head_and_rereads_dirty_files(
    repo, fake, hist, parses
):
    write(repo, SECOND, "def test_gone():\n    pass\n")
    head_x = bodies.functions((repo / TEST_FILE).read_text(), TEST_FILE)[f"{TEST_FILE}::test_x"]
    # dirty at the last sync: a body edit, a new function, and a file that head never had
    write(
        repo,
        TEST_FILE,
        "def test_x():\n    assert 7\n\n\ndef test_y():\n    pass\n\n\ndef test_z():\n    pass\n",
    )
    catalog.sync(repo, hist)
    path = cat_file(hist, repo)
    data = json.loads(gzip.decompress(path.read_bytes()))
    data["header"]["scheme"] = 0
    data["header"]["tombstones"] = [{"id": "stale"}]
    path.write_bytes(gzip.compress(json.dumps(data).encode()))
    parses.clear()
    fake.calls = 0
    res = catalog.sync(repo, hist)
    assert any("another scheme" in n for n in res.notes)
    worktree_x = bodies.functions((repo / TEST_FILE).read_text(), TEST_FILE)[f"{TEST_FILE}::test_x"]
    assert worktree_x.body_sha != head_x.body_sha
    assert res.catalog.records[f"{TEST_FILE}::test_x"]["body_sha"] == worktree_x.body_sha
    assert TEST_FILE in parses and SECOND in parses  # both re-read from the working tree
    assert fake.calls == 1  # the file absent at head comes back as an added file
    h = res.catalog.header
    assert h["scheme"] == bodies.SCHEME_VERSION and h["tombstones"] == []
    assert h["inputs"][TEST_FILE] == git(repo, "hash-object", TEST_FILE)
    assert f"{SECOND}::test_gone" in res.catalog.records


def test_the_version_guard_alone_rewrites_a_clean_catalog(repo, fake, hist, parses):
    catalog.sync(repo, hist)
    path = cat_file(hist, repo)
    data = json.loads(gzip.decompress(path.read_bytes()))
    data["header"]["python"] = "0.0"
    path.write_bytes(gzip.compress(json.dumps(data).encode()))
    parses.clear()
    res = catalog.sync(repo, hist)
    assert res.wrote and res.parsed == 0  # the guard's own parse is of the head blob
    assert catalog.load(path).header["python"] != "0.0"


def test_an_unreadable_head_rebuilds_as_a_first_sync(repo, fake, hist):
    catalog.sync(repo, hist)
    path = cat_file(hist, repo)
    data = json.loads(gzip.decompress(path.read_bytes()))
    data["header"]["scheme"] = 0
    data["header"]["head"] = "0" * 40
    path.write_bytes(gzip.compress(json.dumps(data).encode()))
    fake.calls = 0
    res = catalog.sync(repo, hist)
    assert fake.calls == 1 and res.collected and len(res.catalog.records) == 2
    free = catalog.sync(repo, hist, collect=False)  # now healthy again: nothing to do
    assert len(free.catalog.records) == 2


def test_a_broken_or_other_schema_catalog_is_treated_as_absent(repo, fake, hist):
    path = cat_file(hist, repo)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"not gzip")
    res = catalog.sync(repo, hist)
    assert res.collected and any("rebuilding" in n for n in res.notes)
    data = json.loads(gzip.decompress(path.read_bytes()))
    data["header"]["schema"] = 99
    path.write_bytes(gzip.compress(json.dumps(data).encode()))
    fake.calls = 0
    assert catalog.sync(repo, hist).collected and fake.calls == 1


def test_history_off_syncs_in_memory_and_writes_nothing(repo, fake, hist, monkeypatch):
    monkeypatch.setenv("THE_ONE_TEST_HISTORY", "0")
    res = catalog.sync(repo, hist)
    assert len(res.catalog.records) == 2 and res.collected and not res.wrote
    assert not hist.exists()


def test_dead_worktree_catalogs_are_pruned_on_write(repo, fake, hist, tmp_path):
    folder = hist / "catalog"
    folder.mkdir(parents=True)
    alive = tmp_path / "alive"
    alive.mkdir()
    for key, target in (("aaaaaaaaaaaa", tmp_path / "gone"), ("bbbbbbbbbbbb", alive)):
        (folder / f"{key}.json.gz").write_bytes(b"x")
        (folder / f"{key}.worktree").write_text(str(target))
    (folder / "cccccccccccc.json.gz").write_bytes(b"x")  # no .worktree file: left alone
    catalog.sync(repo, hist)
    names = {p.name for p in folder.iterdir()}
    assert "aaaaaaaaaaaa.json.gz" not in names and "aaaaaaaaaaaa.worktree" not in names
    assert {"bbbbbbbbbbbb.json.gz", "bbbbbbbbbbbb.worktree", "cccccccccccc.json.gz"} <= names


def test_tests_browser_missing_gives_an_empty_catalog(tmp_path, monkeypatch, hist):
    monkeypatch.delenv("THE_ONE_TEST_HISTORY", raising=False)
    bare = tmp_path / "bare"
    bare.mkdir()
    subprocess.run(["git", "-C", str(bare), "init", "-q"], check=True)
    monkeypatch.setattr(catalog, "COLLECT", lambda repo, timeout=300: (None, set(), "none"))
    res = catalog.sync(bare, hist)
    assert res.catalog.records == {}


def test_collected_items_outside_the_ast_set_are_ignored_with_a_note(repo, hist, monkeypatch):
    def collect(_repo, timeout=300):
        return [f"{TEST_FILE}::test_x[chromium]", f"{TEST_FILE}::test_ghost[webkit]"], set(), None

    monkeypatch.setattr(catalog, "COLLECT", collect)
    res = catalog.sync(repo, hist)
    assert any("not in the AST set" in n for n in res.notes)
    assert res.catalog.records[f"{TEST_FILE}::test_y"]["collected"] is False
    assert [r["test"] for r in catalog.collected_records(res.catalog)] == [f"{TEST_FILE}::test_x"]
    assert catalog.universe_of(res.catalog) == [f"{TEST_FILE}::test_x[chromium]"]


def test_an_item_with_no_engine_adds_no_engine(repo, hist, monkeypatch):
    monkeypatch.setattr(
        catalog,
        "COLLECT",
        lambda r, timeout=300: (
            [f"{TEST_FILE}::test_x", f"{TEST_FILE}::test_y[webkit]"],
            set(),
            None,
        ),
    )
    res = catalog.sync(repo, hist)
    assert res.catalog.records[f"{TEST_FILE}::test_x"]["engines"] == []
    assert res.catalog.records[f"{TEST_FILE}::test_y"]["engines"] == ["webkit"]


# the commands


def test_the_unknown_id_exits_2(repo, fake, hist):
    code, text = catalog_cli.run(repo, hist, "show", "tests/browser/test_a.py::nope", force=False)
    assert code == 2 and "unknown test id" in text
    assert catalog_cli.run(repo, hist, "show", None, force=False)[0] == 2


def test_summary_sync_and_show_render(repo, fake, hist, monkeypatch):
    monkeypatch.setattr(report, "first_def_times", lambda r: {})
    monkeypatch.setattr(report, "churn_index", lambda r, days=90: {})
    code, text = catalog_cli.run(repo, hist, "sync", None, force=True)
    assert code == 0 and "collect ran" in text
    code, text = catalog_cli.run(repo, hist, "summary", None, force=False)
    assert "functions: 2 collected, 0 not collected" in text
    assert "items: 4" in text and "engines: chromium 2, webkit 2" in text
    assert "collect skipped" in text
    ident = f"{TEST_FILE}::test_x"
    (hist).mkdir(exist_ok=True)
    (hist / "durations.json").write_text(
        json.dumps({f"{ident}[chromium]": 1.5, f"{ident}[webkit]": 2.0})
    )
    usage = report.classify.Usage.load(Path("/nonexistent-a"), Path("/nonexistent-b"))
    monkeypatch.setattr(common, "usage_for", lambda r: usage)
    code, text = catalog_cli.run(repo, hist, "show", ident, force=False)
    assert code == 0
    assert "seconds: chromium 1.5s, webkit 2.0s" in text
    assert "report: score 0, catches 0, flakes 0, full runs passed 0" in text
    assert "lane: None" in text


def test_the_cli_is_wired(monkeypatch, capsys):
    from scripts.test_history import __main__ as cli

    seen = {}

    def run(repo, directory, action, ident, *, force):
        seen.update(action=action, ident=ident, force=force)
        return 0, "ok\n"

    monkeypatch.setattr(catalog_cli, "run", run)
    assert cli.main(["catalog"]) == 0
    assert seen == {"action": "summary", "ident": None, "force": False}
    assert cli.main(["catalog", "sync", "--collect"]) == 0 and seen["force"] is True
    assert cli.main(["catalog", "show", "x::y"]) == 0 and seen["ident"] == "x::y"
    assert capsys.readouterr().out == "ok\n" * 3


def test_every_command_in_the_usage_text_is_in_the_agents_md_section():
    import re

    from scripts.test_history import __main__ as cli

    root = Path(__file__).resolve().parents[1]
    text = (root / "the_one" / "agents.md").read_text(encoding="utf-8")
    section = text.split("## Test catalog (M40 F2)", 1)[1].split("\n## ", 1)[0]
    names = re.findall(r"^([a-z][a-z-]+)\s", cli.__doc__, flags=re.M)
    assert {"catalog", "report", "replay", "survey"} <= set(names)
    assert not {"search", "search-check"} & set(names)  # removed in sortie 31
    for name in names:
        assert name in section, name
    for sub in ("catalog show", "catalog sync [--collect]"):
        assert sub in section, sub
    assert "search-check" not in section and "vectors.py" not in section
    claude = (root / "CLAUDE.md").read_text(encoding="utf-8")
    assert '"Test catalog (M40 F2)"' in claude and "`search-check`" not in claude


# common and report helpers


def test_blob_sha_equals_git_hash_object(tmp_path):
    path = tmp_path / "f.txt"
    for data in (b"", b"hello\n", bytes(range(256))):
        path.write_bytes(data)
        git_sha = subprocess.run(
            ["git", "hash-object", str(path)], capture_output=True, text=True, check=True
        ).stdout.strip()
        assert common.blob_sha(data) == git_sha


def test_cat_files_reads_blobs_and_reports_missing(repo):
    out = common.cat_files(repo, "HEAD", [TEST_FILE, "nope.py", "tests/conftest.py"])
    assert out[TEST_FILE] == (repo / TEST_FILE).read_bytes()
    assert out["nope.py"] is None
    assert out["tests/conftest.py"] == b"# conftest\n"
    assert common.cat_files(repo, "HEAD", []) == {}
    assert common.cat_files(repo, "0" * 40, [TEST_FILE]) == {TEST_FILE: None}


def fake_pytest(monkeypatch, stdout: str, returncode: int = 2):
    def run(*_a, **_k):
        return subprocess.CompletedProcess([], returncode, stdout=stdout, stderr="")

    monkeypatch.setattr(report.subprocess, "run", run)


def test_collect_items_reports_the_errored_files_and_collect_universe_is_unchanged(
    tmp_path, monkeypatch
):
    out = (
        "tests/browser/test_a.py::test_x[chromium]\n"
        "tests/browser/test_a.py::test_x[webkit]\n"
        "noise line\n"
        "\n==== ERRORS ====\n"
        "ERROR tests/browser/test_bad.py - ImportError: x\n"
    )
    fake_pytest(monkeypatch, out)
    ids, errored, why = report.collect_items(tmp_path)
    assert ids == [
        "tests/browser/test_a.py::test_x[chromium]",
        "tests/browser/test_a.py::test_x[webkit]",
    ]
    assert errored == {"tests/browser/test_bad.py"} and why is None
    assert report.collect_universe(tmp_path) == (ids, None)
    fake_pytest(monkeypatch, "ERROR tests/browser/test_bad.py\n")
    ids, errored, why = report.collect_items(tmp_path)
    assert ids is None and errored == {"tests/browser/test_bad.py"} and "no tests" in why
    assert report.collect_universe(tmp_path) == (None, why)


# descriptions (Leg 5)


def _strip_descriptions(hist: Path, repo: Path) -> None:
    """Rewrite the catalog as Legs 1-4 wrote it: no description fields, no version."""
    path = cat_file(hist, repo)
    old = catalog.load(path)
    for rec in old.records.values():
        rec.pop("description")
        rec.pop("description_sha")
    old.header.pop("description_version")
    catalog.save(path, old)


def test_sync_sets_descriptions_and_the_version(repo, fake, hist):
    from scripts.test_history import describe

    res = catalog.sync(repo, hist)
    rec = res.catalog.records[f"{TEST_FILE}::test_x"]
    assert rec["description"] == "x"
    assert rec["description_sha"] == describe.description_sha(rec)
    assert res.catalog.header["description_version"] == describe.DESCRIPTION_VERSION
    write(
        repo, TEST_FILE, 'def test_x():\n    """Now documented."""\n\n\ndef test_y():\n    pass\n'
    )
    res = catalog.sync(repo, hist)
    assert res.catalog.records[f"{TEST_FILE}::test_x"]["description"] == "x. Now documented"


def test_a_lane_change_rehashes_without_a_reparse_and_covers_a_record_with_no_description(
    repo, hist, monkeypatch, parses
):
    from scripts.test_history import describe

    write(repo, "scripts/run-tests.sh", "#!/bin/sh\n")
    commit(repo, "script")
    monkeypatch.setattr(catalog, "COLLECT", FakeCollect(repo))
    mapping = {TEST_FILE: "alpha"}
    monkeypatch.setattr(catalog, "FILE_LANES", lambda _repo: mapping)
    res = catalog.sync(repo, hist)
    x = f"{TEST_FILE}::test_x"
    before = res.catalog.records[x]["description_sha"]
    assert before == describe.sha_of("x. lane: alpha")
    on_disk = catalog.load(cat_file(hist, repo))
    on_disk.records[f"{TEST_FILE}::test_y"]["description"] = None  # no description at all
    catalog.save(cat_file(hist, repo), on_disk)
    mapping[TEST_FILE] = "beta"
    write(repo, "scripts/run-tests.sh", "#!/bin/sh\n# edited\n")
    parses.clear()
    res = catalog.sync(repo, hist)
    assert parses == [] and res.parsed == 0
    recs = res.catalog.records
    assert recs[x]["lane"] == "beta" and recs[x]["description_sha"] == describe.sha_of(
        "x. lane: beta"
    )
    assert recs[x]["description"] == "x"  # the stored text never carries the lane
    assert recs[f"{TEST_FILE}::test_y"]["description_sha"] == describe.sha_of("y. lane: beta")
    again = catalog.sync(repo, hist)
    assert not again.wrote  # an unchanged lane re-hashes nothing and writes nothing


def test_a_catalog_without_descriptions_is_upgraded_in_place_then_takes_the_fast_path(
    repo, fake, hist, parses
):
    from scripts.test_history import describe

    catalog.sync(repo, hist)
    _strip_descriptions(hist, repo)
    path = cat_file(hist, repo)
    old = catalog.load(path)
    x_rec = old.records[f"{TEST_FILE}::test_x"]
    old.header["tombstones"] = [
        {
            "test": "tests/browser/test_gone.py::test_g",
            "file": "tests/browser/test_gone.py",
            "body_sha": "0" * 32,
            "minhash": x_rec["minhash"],
            "items": [],
            "gone": common.now_iso(),
        }
    ]
    old.header["minted"] = [{"old": "a", "new": "b", "how": "same-body", "similarity": 1.0}]
    old.records[f"{TEST_FILE}::test_x"]["code"] = "fresh"
    catalog.save(path, old)
    parses.clear()
    fake.calls = 0
    res = catalog.sync(repo, hist, collect=False)
    assert res.wrote and res.parsed == 0 and fake.calls == 0
    assert parses == [TEST_FILE]  # the one read of the working-tree file, not counted as parsed
    rec = res.catalog.records[f"{TEST_FILE}::test_x"]
    assert rec["description"] == "x" and rec["description_sha"] == describe.description_sha(rec)
    assert rec["code"] == "fresh"  # patched in place, not rebuilt through _record
    assert res.catalog.header["tombstones"] == old.header["tombstones"]
    assert res.catalog.header["minted"] == old.header["minted"]
    assert res.catalog.header["description_version"] == describe.DESCRIPTION_VERSION
    stamp = path.stat().st_mtime_ns
    parses.clear()
    again = catalog.sync(repo, hist)
    assert (not again.wrote, parses) == (True, []) and path.stat().st_mtime_ns == stamp


def test_a_newer_description_version_is_also_rewritten(repo, fake, hist):
    catalog.sync(repo, hist)
    path = cat_file(hist, repo)
    other = catalog.load(path)
    other.header["description_version"] = 99
    catalog.save(path, other)
    res = catalog.sync(repo, hist)
    assert res.wrote and res.catalog.header["description_version"] == 1


def test_the_upgrade_skips_a_file_left_unadvanced(repo, fake, hist):
    catalog.sync(repo, hist)
    write(repo, SECOND, "def test_z():\n    pass\n")
    catalog.sync(repo, hist)
    _strip_descriptions(hist, repo)
    write(repo, SECOND, "def test_z(:\n")  # a syntax error: the file stays unadvanced
    res = catalog.sync(repo, hist)
    recs = res.catalog.records
    assert recs[f"{TEST_FILE}::test_x"]["description"] == "x"
    assert recs[f"{SECOND}::test_z"]["description"] is None  # the readable-name fallback
    assert recs[f"{SECOND}::test_z"]["description_sha"]  # still hashed
    assert res.catalog.header["description_version"] == 1


# isolation


def test_the_history_store_in_a_test_process_is_not_the_real_one():
    real = common.common_dir(store.REPO) / store.STORE_DIRNAME
    got = store.store_dir().resolve()
    assert got != real.resolve() and real.resolve() not in got.parents
    assert "the-one-pytest-history-" in str(got)
