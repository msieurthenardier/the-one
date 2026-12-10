"""Code freshness of the catalog's functions (M40 F2 Leg 4), on synthetic scratch repos.

The per-test store is written by hand in the store's format (a header line, then record lines);
no test runs a real collect (``catalog.COLLECT`` is a fake) or a real recording.
"""

from __future__ import annotations

import gzip
import json
from pathlib import Path

import pytest

from scripts.test_history import aliases, bodies, catalog, catalog_cli, common, freshness
from scripts.test_map import diff
from scripts.test_map import store as map_store
from tests._history_fixtures import commit, git, make_repo

T = "tests/browser/test_a.py"
MOD = "the_one/mod.py"
JS = "the_one/static/app.js"
MOD_SRC = "def f1():\n    return 1\n\n\ndef f2():\n    return 2\n\n\nX = 3\n"
JS_SRC = "function a() {\n  return 1;\n}\nfunction b() {\n  return 2;\n}\n"
LETTERS = "abcdefg"
TEST_SRC = "".join(f"def test_{c}():\n    assert {i} == {i}\n\n\n" for i, c in enumerate(LETTERS))


def fid(name: str) -> str:
    return f"{T}::test_{name}"


def rec(name: str, *, out="passed", shared=False, py=(), js=(), suffix="") -> dict:
    return {
        "id": fid(name) + suffix,
        "base": fid(name),
        "file": T,
        "out": out,
        "shared": shared,
        "py": list(py),
        "js": list(js),
    }


STORE_RECORDS = [
    rec("a", py=[1, 2]),  # runs f1
    rec("b", py=[5, 6]),  # runs f2
    rec("c", js=[0, 0]),  # runs JS entry 0
    rec("d", shared=True),  # a shared-server test that ran nothing recorded
    rec("f", out="failed", py=[1, 2]),  # failed: counts as missing
    rec("g", shared=True, js=[1, 1]),  # shared, with JS entry 1
]  # test_e has no record at all


def write_store(repo: Path, store_commit: str, records=None, **header) -> Path:
    path = map_store.per_test_path(common.common_dir(repo))
    path.parent.mkdir(parents=True, exist_ok=True)
    head = {
        "schema": 1,
        "kind": "per-test",
        "commit": store_commit,
        "py_files": [MOD],
        "py_base": [0],
        "py_size": 9,
        "js_ids": [[JS, 1, 3], [JS, 4, 6]],
        **header,
    }
    lines = [json.dumps(head)] + [json.dumps(r) for r in (records or STORE_RECORDS)]
    path.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode()))
    return path


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A repo whose HEAD is the store commit (``main`` is the only branch)."""
    monkeypatch.delenv("THE_ONE_TEST_HISTORY", raising=False)
    repo = make_repo(tmp_path)
    (repo / "tests" / "browser" / "test_a.py").write_text(TEST_SRC)
    (repo / MOD).write_text(MOD_SRC)
    (repo / JS).parent.mkdir(parents=True)
    (repo / JS).write_text(JS_SRC)
    sha = commit(repo, "store commit")
    write_store(repo, sha)
    return repo, sha


def edit(repo: Path, path: str, fn, message="change") -> str:
    p = repo / path
    p.write_text(fn(p.read_text()))
    return commit(repo, message)


def insert_after(n: int, line: str = "# note"):
    def apply(text: str) -> str:
        lines = text.split("\n")
        lines.insert(n, line)
        return "\n".join(lines)

    return apply


def records_of(repo: Path) -> dict[str, dict]:
    funcs = bodies.functions((repo / T).read_text(), T)
    return {i: {} for i in funcs}


def statuses(repo: Path, **kw) -> dict[str, str]:
    res = freshness.status(repo, records_of(repo), **kw)
    return {i.rsplit("test_", 1)[1]: s for i, s in res.statuses.items()}


# ── pure helpers ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("flat", "lo", "hi", "expected"),
    [
        ([10, 20, 30, 40], 20, 25, True),  # touches the end of a range
        ([10, 20, 30, 40], 5, 10, True),  # touches the start of a range
        ([10, 20, 30, 40], 21, 29, False),  # between ranges
        ([10, 20, 30, 40], 1, 9, False),  # before the first
        ([10, 20, 30, 40], 41, 50, False),  # after the last
        ([10, 20, 30, 40], 15, 15, True),  # a single point inside
        ([10, 20, 30, 40], 25, 25, False),  # a single point between
        ([10, 20, 30, 40], 5, 50, True),  # covers everything
        ([10, 20, 30, 40], 11, 19, True),  # inside one range
        ([7, 7], 7, 7, True),  # single-point range
        ([7, 7], 8, 9, False),
        ([7, 7], 5, 6, False),
        ([], 1, 9, False),
    ],
)
def test_touches_table(flat, lo, hi, expected):
    assert freshness.touches(flat, lo, hi) is expected


def hunk(old_start: int, old_count: int) -> diff.Hunk:
    return diff.Hunk(old_start, old_count, old_start, 1)


@pytest.mark.parametrize(
    ("hunks", "expected"),
    [
        ([hunk(1, 1)], True),  # the first line
        ([hunk(2, 1)], True),  # the last line
        ([hunk(3, 1)], False),  # the blank after
        ([hunk(2, 3)], True),  # a hunk that starts inside
        ([hunk(2, 0)], True),  # an insertion after the last line (a in span)
        ([hunk(0, 0)], True),  # an insertion before line 1 (a + 1 in span)
        ([hunk(3, 0)], False),  # after the blank: neither a nor a + 1 in 1..2
        ([hunk(4, 0)], False),
    ],
)
def test_span_touched_boundaries(hunks, expected):
    assert freshness.span_touched(1, 2, hunks) is expected


def test_pure_insertion_marks_both_neighbours():
    """DD6's wording, kept conservative: an insertion after ``a`` marks the span holding ``a``
    and the one holding ``a + 1`` (here two spans touch the same blank gap's edges)."""
    first, second = (1, 4), (5, 8)
    assert freshness.span_touched(*first, [hunk(4, 0)])  # a = 4 ends the first span
    assert freshness.span_touched(*second, [hunk(4, 0)])  # a + 1 = 5 starts the second
    assert not freshness.span_touched(*first, [hunk(8, 0)])


def test_js_touched_insertion_rule():
    assert freshness.js_touched(4, 6, [hunk(4, 0)])  # first <= a < last
    assert freshness.js_touched(4, 6, [hunk(5, 0)])
    assert not freshness.js_touched(4, 6, [hunk(6, 0)])  # a == last: after the entry
    assert not freshness.js_touched(4, 6, [hunk(3, 0)])  # a < first
    assert freshness.js_touched(4, 6, [hunk(6, 1)])  # an edit of the last line
    assert not freshness.js_touched(4, 6, [hunk(7, 1)])


def test_split_diff_per_file():
    text = (
        "diff --git a/the_one/a.py b/the_one/a.py\n--- a/the_one/a.py\n+++ b/the_one/a.py\n"
        "@@ -3,2 +3 @@\n-x\n-y\n+z\n"
        "diff --git a/the_one/b.js b/the_one/b.js\n--- a/the_one/b.js\n+++ b/the_one/b.js\n"
        "@@ -9,0 +10 @@\n+w\n"
    )
    parts = freshness.split_diff(text)
    assert sorted(parts) == ["the_one/a.py", "the_one/b.js"]
    assert [(h.old_start, h.old_count) for h in parts["the_one/a.py"]] == [(3, 2)]
    assert [(h.old_start, h.old_count) for h in parts["the_one/b.js"]] == [(9, 0)]


def test_warning_line_rules():
    ok = {"fresh": 90, "stale": 10, "shared": 0}  # exactly 10%: no warning
    assert freshness.warning_line(ok, 5) is None
    over = {"fresh": 89, "stale": 11}
    line = freshness.warning_line(over, 5)
    assert line and "11 of 100" in line and "make test-map-per-test" in line
    assert freshness.warning_line({"fresh": 5}, 200) is None
    far = freshness.warning_line({"fresh": 5}, 201)
    assert far and "201 commits" in far
    assert freshness.warning_line({"missing": 50}, 5) is None  # missing is not in the denominator
    assert "broken" in (freshness.warning_line({}, None, "broken") or "")


# ── status on a scratch repo ─────────────────────────────────────────────────


def test_nothing_changed(world):
    repo, _ = world
    assert statuses(repo) == {
        "a": "fresh",
        "b": "fresh",
        "c": "fresh",
        "d": "shared",
        "e": "missing",
        "f": "missing",
        "g": "shared",
    }
    res = freshness.status(repo, records_of(repo))
    assert res.counts == {"fresh": 3, "stale": 0, "shared": 2, "missing": 2, "unknown": 0}
    assert res.behind == 0 and res.warning is None and res.added == []


def test_python_edit_marks_only_the_function_it_touches(world):
    repo, _ = world
    edit(repo, MOD, lambda t: t.replace("return 1", "return 11"))
    s = statuses(repo)
    assert s["a"] == "stale" and s["b"] == "fresh"


def test_pure_insertion_boundaries_in_a_file(world):
    """Lines: f1 is 1-2, blanks 3-4, f2 is 5-6."""
    repo, sha = world
    after_three = edit(repo, MOD, insert_after(3))  # a = 3: neither a nor a + 1 is in a span
    s = statuses(repo)
    assert s["a"] == "fresh" and s["b"] == "fresh"
    git(repo, "reset", "-q", "--hard", sha)
    edit(repo, MOD, insert_after(4))  # a = 4, a + 1 = 5 starts f2
    s = statuses(repo)
    assert s["a"] == "fresh" and s["b"] == "stale"
    git(repo, "reset", "-q", "--hard", sha)
    edit(repo, MOD, insert_after(2))  # a = 2 ends f1
    s = statuses(repo)
    assert s["a"] == "stale" and s["b"] == "fresh"
    assert after_three != sha


def test_module_level_edit_marks_nothing(world):
    repo, _ = world
    edit(repo, MOD, lambda t: t.replace("X = 3", "X = 4"))
    s = statuses(repo)
    assert s["a"] == "fresh" and s["b"] == "fresh"


def test_deleted_app_file_marks_its_users(world):
    repo, _ = world
    git(repo, "rm", "-q", MOD)
    commit(repo, "remove mod")
    s = statuses(repo)
    assert s["a"] == "stale" and s["b"] == "stale" and s["c"] == "fresh"


def test_unparsable_store_source_counts_every_function(world, tmp_path):
    repo, _ = world
    (repo / MOD).write_text("def f1(:\n")
    broken = commit(repo, "broken at the store commit")
    write_store(repo, broken)
    edit(repo, MOD, lambda t: t + "\n")
    res = freshness.status(repo, records_of(repo))
    assert res.statuses[fid("a")] == "stale" and res.statuses[fid("b")] == "stale"
    assert any("unreadable at the store commit" in n for n in res.notes)


def test_js_edits(world):
    repo, sha = world
    edit(repo, JS, lambda t: t.replace("return 2", "return 22"))  # entry 1 (lines 4-6)
    s = statuses(repo)
    assert s["c"] == "fresh" and s["g"] == "stale" and s["d"] == "shared"
    git(repo, "reset", "-q", "--hard", sha)
    edit(repo, JS, insert_after(3, "// note"))  # a = 3: between entries 0 (1-3) and 1 (4-6)
    s = statuses(repo)
    assert s["c"] == "fresh" and s["g"] == "shared"
    git(repo, "reset", "-q", "--hard", sha)
    edit(repo, JS, insert_after(2, "// note"))  # inside entry 0
    s = statuses(repo)
    assert s["c"] == "stale" and s["g"] == "shared"


def test_deleted_js_marks_all_its_entries(world):
    repo, _ = world
    git(repo, "rm", "-q", JS)
    commit(repo, "remove js")
    s = statuses(repo)
    assert s["c"] == "stale" and s["g"] == "stale" and s["a"] == "fresh"


def test_test_body_change_marks_that_test(world):
    repo, _ = world
    edit(repo, T, lambda t: t.replace("assert 1 == 1", "assert 1 == 1\n    assert True"))
    s = statuses(repo)
    assert s["b"] == "stale" and s["c"] == "fresh" and s["a"] == "fresh"
    assert s["e"] == "missing"


def test_harness_change_is_listed_not_seen(world):
    repo, _ = world
    helper = repo / "tests" / "browser" / "_helpers.py"
    helper.write_text("X = 1\n")
    commit(repo, "helper")
    res = freshness.status(repo, records_of(repo))
    assert res.harness_changed == ["tests/browser/_helpers.py"]
    assert res.counts["stale"] == 0


def test_added_app_files_are_counted(world):
    repo, _ = world
    (repo / "the_one" / "new.py").write_text("Y = 1\n")
    (repo / "the_one" / "static" / "new.js").write_text("var y;\n")
    (repo / "the_one" / "notes.md").write_text("docs\n")
    commit(repo, "add files")
    res = freshness.status(repo, records_of(repo))
    assert res.added == ["the_one/new.py", "the_one/static/new.js"]
    assert res.counts["stale"] == 0


def test_dirty_working_tree_is_never_diffed(world):
    repo, _ = world
    (repo / MOD).write_text(MOD_SRC.replace("return 1", "return 11"))  # uncommitted
    (repo / T).write_text(TEST_SRC.replace("assert 1 == 1", "assert False"))
    s = statuses(repo)
    assert s["a"] == "fresh" and s["b"] == "fresh"


def test_several_store_records_for_one_function_are_unioned(world):
    repo, sha = world
    write_store(
        repo,
        sha,
        [rec("a", py=[5, 6], suffix="[chromium]"), rec("a", py=[1, 2], suffix="[webkit]")],
    )
    edit(repo, MOD, lambda t: t.replace("return 1", "return 11"))
    assert statuses(repo)["a"] == "stale"  # only the second record runs f1


def test_partly_shared_function_is_fresh_not_shared(world):
    repo, sha = world
    write_store(
        repo, sha, [rec("a", shared=True, suffix="[chromium]"), rec("a", py=[1, 2], suffix="[w]")]
    )
    assert statuses(repo)["a"] == "fresh"


def test_store_record_that_maps_to_no_function_is_ignored(world):
    repo, sha = world
    write_store(repo, sha, [rec("gone", py=[1, 2]), rec("a", py=[1, 2])])
    assert statuses(repo)["a"] == "fresh"


def rename_test_a(repo: Path, new_body: str | None = None) -> str:
    def apply(text: str) -> str:
        text = text.replace("def test_a():", "def test_a_new():")
        return text.replace("assert 0 == 0", new_body) if new_body else text

    return edit(repo, T, apply, "rename test_a")


def alias_index() -> aliases.Index:
    return aliases.build_index(
        [{"id": "x1", "old": fid("a"), "new": fid("a_new"), "ts": "2020-01-01T00:00:00Z"}]
    )


def test_a_renamed_test_keeps_its_record_through_an_alias(world):
    repo, _ = world
    rename_test_a(repo)
    res = freshness.status(repo, records_of(repo), index=alias_index())
    assert res.statuses[fid("a_new")] == "fresh"
    no_alias = freshness.status(repo, records_of(repo))
    assert no_alias.statuses[fid("a_new")] == "missing"


def test_a_renamed_and_edited_test_is_stale(world):
    repo, _ = world
    rename_test_a(repo, "assert 0 == 1")
    res = freshness.status(repo, records_of(repo), index=alias_index())
    assert res.statuses[fid("a_new")] == "stale"


def test_a_test_moved_to_another_file_keeps_its_record(world):
    repo, _ = world
    moved = "tests/browser/test_moved.py"
    (repo / moved).write_text("def test_a():\n    assert 0 == 0\n")
    edit(repo, T, lambda t: t.replace("def test_a():\n    assert 0 == 0\n\n\n", ""))
    index = aliases.build_index(
        [{"id": "m", "old": fid("a"), "new": f"{moved}::test_a", "ts": "2020-01-01T00:00:00Z"}]
    )
    funcs = {**records_of(repo), f"{moved}::test_a": {}}
    assert freshness.status(repo, funcs, index=index).statuses[f"{moved}::test_a"] == "fresh"


# ── unknown ──────────────────────────────────────────────────────────────────


def test_missing_store_is_unknown_with_a_warning(world):
    repo, _ = world
    map_store.per_test_path(common.common_dir(repo)).unlink()
    res = freshness.status(repo, records_of(repo))
    assert set(res.statuses.values()) == {"unknown"}
    assert res.warning and "make test-map-per-test" in res.warning


def test_unreadable_store_is_unknown(world, tmp_path):
    repo, _ = world
    bad = tmp_path / "bad.json.gz"
    bad.write_bytes(b"not gzip")
    res = freshness.status(repo, records_of(repo), store_path=bad)
    assert set(res.statuses.values()) == {"unknown"} and res.warning


def test_store_commit_not_in_repo_is_unknown(world):
    repo, _ = world
    write_store(repo, "0" * 40)
    res = freshness.status(repo, records_of(repo))
    assert set(res.statuses.values()) == {"unknown"} and res.warning


def test_store_commit_not_an_ancestor_is_unknown(world):
    repo, sha = world
    git(repo, "checkout", "-q", "-b", "side")
    side = edit(repo, MOD, lambda t: t + "Z = 1\n", "side")
    git(repo, "checkout", "-q", "main")
    edit(repo, MOD, lambda t: t + "W = 1\n", "main work")
    write_store(repo, side)
    res = freshness.status(repo, records_of(repo))
    assert set(res.statuses.values()) == {"unknown"}
    assert res.warning and "not an ancestor" in res.warning
    assert sha != side


def test_store_newer_than_the_base_is_unknown_and_says_so(world):
    repo, sha = world
    git(repo, "checkout", "-q", "-b", "flight")
    later = edit(repo, MOD, lambda t: t + "Z = 1\n", "later")
    write_store(repo, later)
    res = freshness.status(repo, records_of(repo), base=sha)
    assert set(res.statuses.values()) == {"unknown"}
    assert res.warning and "newer than the base" in res.warning
    assert res.store_newer is True and freshness.STORE_NEWER in res.notes
    assert freshness.Result.cached(
        res.block(), {i: {"code": "unknown"} for i in res.statuses}
    ).store_newer
    other = freshness.status(repo, records_of(repo), base=None)
    assert other.store_newer is False  # no base is unknown for another reason


def test_status_constants_build_the_tuple():
    assert freshness.STATUSES == (
        freshness.FRESH,
        freshness.STALE,
        freshness.SHARED,
        freshness.MISSING,
        freshness.UNKNOWN,
    )
    assert freshness.FRESHNESS_VERSION >= 2


def test_no_base_is_unknown_with_a_note_and_no_warning(world):
    repo, _ = world
    res = freshness.status(repo, records_of(repo), base=None)
    assert set(res.statuses.values()) == {"unknown"}
    assert res.warning is None and any("no base" in n for n in res.notes)


def test_no_main_ref_is_unknown(world):
    repo, _ = world
    git(repo, "branch", "-m", "main", "trunk")
    res = freshness.status(repo, records_of(repo))
    assert set(res.statuses.values()) == {"unknown"} and any("no base" in n for n in res.notes)


def test_the_base_is_the_merge_base_on_a_flight_branch(world):
    repo, sha = world
    git(repo, "checkout", "-q", "-b", "flight")
    edit(repo, MOD, lambda t: t.replace("return 1", "return 11"), "flight work")
    assert statuses(repo)["a"] == "fresh"  # the branch's own edit is not before the base
    git(repo, "checkout", "-q", "main")
    edit(repo, MOD, lambda t: t.replace("return 2", "return 22"), "main moved")
    git(repo, "checkout", "-q", "flight")
    s = statuses(repo)
    assert s["a"] == "fresh" and s["b"] == "fresh"  # main's change is not in the merge-base
    assert freshness.default_base(repo) == sha


def test_behind_count_and_far_warning(world, monkeypatch):
    repo, _ = world
    for n in range(3):
        edit(repo, MOD, lambda t, n=n: t + f"V{n} = 1\n", f"c{n}")
    res = freshness.status(repo, records_of(repo))
    assert res.behind == 3 and res.warning is None
    monkeypatch.setattr(freshness, "STALE_COMMITS", 2)
    far = freshness.status(repo, records_of(repo))
    assert far.warning and "3 commits ahead" in far.warning


def test_many_stale_functions_warn(world):
    repo, _ = world
    edit(repo, MOD, lambda t: t.replace("return 1", "return 11").replace("return 2", "return 22"))
    res = freshness.status(repo, records_of(repo))
    assert res.counts["stale"] == 2
    assert res.warning and "2 of 5 recorded" in res.warning


# ── the cache (annotate) ─────────────────────────────────────────────────────


class Collect:
    """Stands in for ``report.collect_items``: one item per AST function."""

    def __init__(self, repo: Path):
        self.repo = repo

    def __call__(self, repo, timeout=300):
        ids = []
        for path in sorted((self.repo / "tests" / "browser").glob("test_*.py")):
            rel = path.relative_to(self.repo).as_posix()
            ids += [f"{i}[chromium]" for i in bodies.functions(path.read_text(), rel)]
        return ids, set(), None


@pytest.fixture
def synced(world, tmp_path, monkeypatch):
    repo, sha = world
    monkeypatch.setattr(catalog, "COLLECT", Collect(repo))
    monkeypatch.setattr(catalog, "FILE_LANES", lambda repo: {})
    directory = tmp_path / "hist"
    return repo, sha, directory


def run_annotate(repo: Path, directory: Path):
    result = catalog.sync(repo, directory)
    return result, catalog_cli.annotate(repo, result, directory)


def on_disk(repo: Path, directory: Path) -> catalog.Catalog:
    cat = catalog.load(catalog.catalog_path(directory, catalog.worktree_of(repo)))
    assert cat is not None
    return cat


def test_annotate_writes_code_and_the_header_block(synced):
    repo, _, directory = synced
    result, res = run_annotate(repo, directory)
    assert res is not None and res.counts["fresh"] == 3
    disk = on_disk(repo, directory)
    assert {r[freshness.CODE_FIELD] for r in disk.records.values()} == {
        "fresh",
        "shared",
        "missing",
    }
    block = disk.header[freshness.HEADER_FIELD]
    assert set(block) == {
        "key",
        "store_commit",
        "base",
        "behind",
        "counts",
        "added",
        "harness_changed",
        "warning",
        "store_newer",
    }
    assert block["counts"]["shared"] == 2 and block["behind"] == 0


def test_a_matching_key_reuses_the_cache_without_git_or_parse(synced, monkeypatch):
    repo, _, directory = synced
    run_annotate(repo, directory)

    def boom(*args, **kw):
        raise AssertionError("recomputed")

    monkeypatch.setattr(freshness, "status", boom)
    monkeypatch.setattr(catalog, "_parse", boom)
    result, res = run_annotate(repo, directory)
    assert res is not None and res.counts["fresh"] == 3
    assert res.statuses == {i: r[freshness.CODE_FIELD] for i, r in result.catalog.records.items()}


def test_a_new_base_recomputes(synced):
    repo, _, directory = synced
    run_annotate(repo, directory)
    edit(repo, MOD, lambda t: t.replace("return 1", "return 11"))
    _, res = run_annotate(repo, directory)
    assert res is not None and res.counts["stale"] == 1
    assert on_disk(repo, directory).header[freshness.HEADER_FIELD]["counts"]["stale"] == 1


def test_a_new_alias_changes_the_key(synced):
    repo, _, directory = synced
    result, _ = run_annotate(repo, directory)
    index = aliases.build_index(
        [{"id": "x", "old": "tests/browser/test_zz.py::test_q", "new": fid("a"), "ts": "t"}]
    )
    plain = freshness.cache_key(repo, result.catalog.records, None)
    assert plain != freshness.cache_key(repo, result.catalog.records, index)


def test_sync_drops_the_cache_so_every_record_is_recomputed(synced):
    """A writing sync leaves the header without a block but keeps the records it did not re-parse
    (here all of them: a conftest edit re-collects without parsing a test file), old ``code``
    included. Annotate must recompute every record, not trust what it finds."""
    repo, _, directory = synced
    run_annotate(repo, directory)
    assert on_disk(repo, directory).records[fid("a")][freshness.CODE_FIELD] == "fresh"
    edit(repo, MOD, lambda t: t.replace("return 1", "return 11"))  # a's record is now stale
    edit(repo, "tests/conftest.py", lambda t: t + "# edit\n")  # a writing sync, no test parsed
    result = catalog.sync(repo, directory)
    assert result.parsed == 0 and result.wrote
    assert freshness.HEADER_FIELD not in result.catalog.header
    assert result.catalog.records[fid("a")][freshness.CODE_FIELD] == "fresh"  # the old code
    res = catalog_cli.annotate(repo, result, directory)
    assert res is not None
    disk = on_disk(repo, directory)
    assert all(freshness.CODE_FIELD in r for r in disk.records.values())
    assert disk.records[fid("a")][freshness.CODE_FIELD] == "stale"
    assert disk.header[freshness.HEADER_FIELD]["counts"]["stale"] == 1


def test_annotate_with_another_base_computes_in_memory_and_writes_nothing(synced):
    repo, sha, directory = synced
    result = catalog.sync(repo, directory)
    path = catalog.catalog_path(directory, catalog.worktree_of(repo))
    before = path.read_bytes()
    edit(repo, MOD, lambda t: t.replace("return 1", "return 11"))  # a's record is stale at HEAD
    res = freshness.annotate(repo, result, directory, base=sha)
    assert res is not None and res.base == sha and res.counts["fresh"] == 3
    assert all(freshness.CODE_FIELD not in r for r in result.catalog.records.values())
    assert freshness.HEADER_FIELD not in result.catalog.header
    assert path.read_bytes() == before
    later = freshness.annotate(repo, result, directory, base="HEAD")
    assert later is not None and later.counts["stale"] == 1
    assert path.read_bytes() == before  # an explicit HEAD is still not the default base


def test_catalog_cli_reexports_annotate():
    assert catalog_cli.annotate is freshness.annotate


def test_annotate_does_not_save_over_a_concurrent_sync(synced, monkeypatch):
    repo, _, directory = synced
    result = catalog.sync(repo, directory)
    real = freshness.status

    def racing(*args, **kw):
        out = real(*args, **kw)
        (repo / T).write_text(TEST_SRC + "def test_new():\n    assert 1\n")
        catalog.sync(repo, directory)  # a concurrent writer adds a record
        return out

    monkeypatch.setattr(freshness, "status", racing)
    res = catalog_cli.annotate(repo, result, directory)
    assert res is not None
    disk = on_disk(repo, directory)
    assert fid("new") in disk.records
    assert freshness.HEADER_FIELD not in disk.header  # not saved: the next reader recomputes


def test_no_history_means_nothing_is_saved(synced, monkeypatch):
    repo, _, directory = synced
    monkeypatch.setenv("THE_ONE_TEST_HISTORY", "0")
    result = catalog.sync(repo, directory)
    res = catalog_cli.annotate(repo, result, directory)
    assert res is not None and res.counts["fresh"] == 3
    assert not catalog.catalog_path(directory, catalog.worktree_of(repo)).exists()


def test_a_collect_free_sync_never_computes_freshness(synced, monkeypatch):
    repo, _, directory = synced
    catalog.sync(repo, directory)

    def boom(*args, **kw):
        raise AssertionError("freshness computed")

    monkeypatch.setattr(freshness, "status", boom)
    catalog.sync(repo, directory, collect=False)


def test_summary_prints_counts_and_warns_on_stderr(synced, capsys):
    repo, _, directory = synced
    map_store.per_test_path(common.common_dir(repo)).unlink()
    code, text = catalog_cli.run(repo, directory, "summary", None, force=False)
    err = capsys.readouterr().err
    assert code == 0 and "code: " in text and "unknown 7" in text
    assert "make test-map-per-test" in err


def test_show_prints_the_status(synced, capsys):
    repo, _, directory = synced
    code, text = catalog_cli.run(repo, directory, "show", fid("a"), force=False)
    assert code == 0 and "code: fresh" in text.splitlines()
    assert capsys.readouterr().err == ""
