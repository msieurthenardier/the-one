"""The per-test store adapter and the per-test resolver (M40 F3 L1, DD3).

A small synthetic store written in the store's real format (gzip, JSON lines) over a scratch git
repo; no browser, no real store. Plus the guard that ``scripts/test_map`` never imports
``scripts.test_history`` at module level.
"""

from __future__ import annotations

import ast
import gzip
import json
from pathlib import Path

import pytest

from scripts.test_map import diff, per_test_resolve
from tests._history_fixtures import commit, git, make_repo

MOD = "the_one/mod.py"
OTHER = "the_one/other.py"
JS = "the_one/interfaces/web/static/js/a.js"
MOD_SRC = (
    "def f1():\n    return 1\n\n\ndef f2():\n    return 2\n\n\nX = 3\n\n\ndef f3():\n    return 4\n"
)
# 1 def f1 / 2 body / 5 def f2 / 6 body / 9 X / 12 def f3 / 13 body
OTHER_SRC = "def g():\n    return 0\n"
JS_SRC = "function a() {\n  return 1;\n}\nfunction b() {\n  return 2;\n}\n"
PY_BASE = [0, 20]  # MOD ids 1..13, OTHER ids 21..22
JS_IDS = [[JS, 1, 6], [JS, 1, 3], [JS, 4, 6]]  # the top-level span, a, b


def rec(name: str, *, out: str = "passed", py=(), js=(), suffix: str = "") -> dict:
    node = f"tests/browser/test_a.py::test_{name}"
    return {
        "id": node + suffix,
        "base": node,
        "file": "tests/browser/test_a.py",
        "out": out,
        "shared": False,
        "py": list(py),
        "js": list(js),
    }


RECORDS = [
    rec("a", py=[1, 2], suffix="[chromium]"),  # runs f1
    rec("b", py=[5, 6]),  # runs f2
    rec("c", py=[1, 2, 5, 6, 21, 22]),  # runs f1, f2 and g
    rec("d", out="failed", py=[1, 2]),  # failed: not counted
    rec("e", js=[1, 1]),  # runs JS function a
    rec("f", js=[2, 2]),  # runs JS function b
]


def write_store(path: Path, commit_sha: str, records=None, **header) -> Path:
    head = {
        "schema": 1,
        "kind": "per-test",
        "commit": commit_sha,
        "py_files": [MOD, OTHER],
        "py_base": PY_BASE,
        "py_size": 40,
        "js_ids": JS_IDS,
        **header,
    }
    lines = [json.dumps(head)] + [json.dumps(r) for r in (records or RECORDS)]
    path.write_bytes(gzip.compress(("\n".join(lines) + "\n").encode()))
    return path


def item(name: str, suffix: str = "") -> str:
    return f"tests/browser/test_a.py::test_{name}{suffix}"


def ids_of(usage, indexes) -> set[str]:
    return {usage.tests[i] for i in indexes}


# ── the adapter ──────────────────────────────────────────────────────────────


def test_the_adapter_builds_the_usage_the_resolver_reads(tmp_path) -> None:
    usage, header = per_test_resolve.store_usage(write_store(tmp_path / "s.gz", "x" * 40))
    assert header["commit"] == "x" * 40
    # the failed record is not a test; the rest keep their file order and full item ids
    assert usage.tests == [
        item("a", "[chromium]"),
        item("b"),
        item("c"),
        item("e"),
        item("f"),
    ]
    assert usage.py_fid == {MOD: 0, OTHER: 1}
    assert ids_of(usage, usage.py_all(MOD)) == {item("a", "[chromium]"), item("b"), item("c")}
    assert ids_of(usage, usage.py_all(OTHER)) == {item("c")}
    assert ids_of(usage, usage.py_range(MOD, 1, 2)) == {item("a", "[chromium]"), item("c")}
    assert ids_of(usage, usage.py_range(MOD, 6, 6)) == {item("b"), item("c")}
    assert usage.py_range(MOD, 12, 13) == set()
    assert ids_of(usage, usage.py_range(OTHER, 1, 1)) == {item("c")}  # id 21 is OTHER line 1
    assert usage.data["python"][2] == {0: [[1, 2], [5, 6]], 1: [[1, 2]]}  # line pairs, per file


def test_the_adapter_keeps_the_empty_top_level_entry_of_a_script(tmp_path) -> None:
    usage, _ = per_test_resolve.store_usage(write_store(tmp_path / "s.gz", "x" * 40))
    entries = usage.js_entries(JS)
    assert [(e[0], e[1]) for e in entries] == [(1, 6), (1, 3), (4, 6)]
    assert entries[0][2] == []  # the floor stripped the top span from every record: still there
    assert usage.js_top_index(JS) == 0  # so the top level is not mistaken for a function
    assert ids_of(usage, usage.js_functions(JS)) == {item("e"), item("f")}
    assert ids_of(usage, usage.js_everything(JS)) == {item("e"), item("f")}
    assert ids_of(usage, entries[1][2]) == {item("e")}


def test_a_script_path_repeated_for_nested_spans_groups_in_js_ids_order(tmp_path) -> None:
    ids = [[JS, 1, 9], ["the_one/interfaces/web/static/js/b.js", 1, 2], [JS, 2, 4]]
    path = write_store(tmp_path / "s.gz", "x" * 40, [rec("e", js=[2, 2])], js_ids=ids)
    usage, _ = per_test_resolve.store_usage(path)
    assert [(e[0], e[1]) for e in usage.js_entries(JS)] == [(1, 9), (2, 4)]
    assert usage.js_entries(JS)[1][2] == [0]  # js id 2 is a.js's second span
    assert usage.js_entries("the_one/interfaces/web/static/js/b.js")[0][2] == []


# ── the resolver ─────────────────────────────────────────────────────────────


@pytest.fixture
def world(tmp_path):
    """A repo (``base``) holding MOD, OTHER and JS; the helper makes a store at any commit."""
    repo = make_repo(tmp_path)
    (repo / MOD).write_text(MOD_SRC)
    (repo / OTHER).write_text(OTHER_SRC)
    (repo / JS).parent.mkdir(parents=True)
    (repo / JS).write_text(JS_SRC)
    base = commit(repo, "base")

    def store_at(sha: str, **kw) -> Path:
        return write_store(tmp_path / "per-test.json.gz", sha, **kw)

    return repo, base, store_at


def change_of(repo: Path, base: str, edits: dict[str, str | None], msg="change") -> diff.Change:
    for path, text in edits.items():
        target = repo / path
        if text is None:
            target.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
    tip = commit(repo, msg)
    return diff.compute_change(repo, f"{base}..{tip}")


def test_a_function_level_change_hits_the_tests_that_ran_it(world) -> None:
    repo, base, store_at = world
    change = change_of(repo, base, {MOD: MOD_SRC.replace("return 1", "return 11")})
    hits = per_test_resolve.resolve(repo, change, store_path=store_at(base))
    assert hits.error is None and hits.store_commit == base and hits.new_rev is None
    assert hits.function == {item("a", "[chromium]"): 1, item("c"): 1}  # item ids, parametrized
    assert hits.file == {} and hits.fallback_paths == []
    assert [(lvl, n) for _label, lvl, n in hits.units] == [("function", 2)]
    assert hits.measured_lines == 1 and hits.fallback_lines == 0


def test_an_item_hit_through_two_changed_functions_counts_twice(world) -> None:
    repo, base, store_at = world
    src = MOD_SRC.replace("return 1", "return 11").replace("return 2", "return 22")
    hits = per_test_resolve.resolve(
        repo, change_of(repo, base, {MOD: src}), store_path=store_at(base)
    )
    assert hits.function == {item("a", "[chromium]"): 1, item("b"): 1, item("c"): 2}


def test_a_change_the_store_commit_descends_from_translates_from_the_new_revision(world) -> None:
    repo, base, store_at = world
    change = change_of(repo, base, {MOD: MOD_SRC.replace("return 1", "return 11")})
    hits = per_test_resolve.resolve(repo, change, store_path=store_at(change.new_rev))
    assert hits.new_rev == change.new_rev and hits.error is None
    assert set(hits.function) == {item("a", "[chromium]"), item("c")}


def test_an_explicit_new_revision_bypasses_the_descent_check(world) -> None:
    repo, base, store_at = world
    change = change_of(repo, base, {MOD: MOD_SRC.replace("return 1", "return 11")})
    assert per_test_resolve.resolve(repo, change, store_path=store_at(base)).new_rev is None
    hits = per_test_resolve.resolve(repo, change, store_path=store_at(base), new_rev=change.new_rev)
    assert hits.new_rev == change.new_rev and hits.error is None  # the replay's case (DD14)


def test_a_store_commit_outside_history_falls_back_to_file_level(world) -> None:
    repo, base, store_at = world
    change = change_of(repo, base, {MOD: MOD_SRC.replace("return 1", "return 11")})
    hits = per_test_resolve.resolve(repo, change, store_path=store_at("d" * 40))
    assert hits.function == {}
    assert hits.file == {item("a", "[chromium]"): 1, item("b"): 1, item("c"): 1}
    assert hits.fallback_paths == [MOD] and hits.fallback_lines == hits.measured_lines == 1
    assert [lvl for _l, lvl, _n in hits.units] == ["file"]


def test_level_is_decided_per_resolution_entry_not_per_path(world) -> None:
    repo, base, store_at = world
    # the store commit edits line 2, so an insertion after line 2 cannot be placed in it (file
    # level), while the f2 edit in the same file still resolves to its function
    stored = change_of(repo, base, {MOD: MOD_SRC.replace("return 1", "return 11")}, "store")
    sha = stored.new_rev
    edited = MOD_SRC.replace("    return 1\n", "    return 1\n    # note\n").replace(
        "return 2", "return 22"
    )
    change = change_of(repo, base, {MOD: edited}, "tip")
    change = diff.Change(base=base, new_rev=change.new_rev, files=change.files)
    hits = per_test_resolve.resolve(repo, change, store_path=store_at(sha))
    assert hits.error is None
    assert hits.file == {item("a", "[chromium]"): 1, item("b"): 1, item("c"): 1}
    assert hits.function == {item("b"): 1, item("c"): 1}
    assert sorted(lvl for _l, lvl, _n in hits.units) == ["file", "function"]


def test_a_change_to_code_no_test_ran_hits_nothing_and_says_why(world) -> None:
    repo, base, store_at = world
    change = change_of(repo, base, {MOD: MOD_SRC.replace("return 4", "return 44")})
    hits = per_test_resolve.resolve(repo, change, store_path=store_at(base))
    assert hits.error is None and hits.function == {} and hits.file == {}
    assert any("0 tests" in n for n in hits.notes)


def test_floor_ids_are_gone_from_the_records_so_a_floor_only_change_has_no_hits(world) -> None:
    repo, base, store_at = world
    # every record's usage of f1 was stripped as floor: the function is in the header, not here
    stripped = [rec("a", py=[5, 6]), rec("b", py=[5, 6])]
    change = change_of(repo, base, {MOD: MOD_SRC.replace("return 1", "return 11")})
    hits = per_test_resolve.resolve(repo, change, store_path=store_at(base, records=stripped))
    assert hits.error is None and hits.function == {} and hits.file == {}


def test_added_unmeasured_deleted_and_non_app_paths(world) -> None:
    repo, base, store_at = world
    change = change_of(
        repo,
        base,
        {
            "the_one/new.py": "x = 1\n",  # added: no hit, listed
            "the_one/stray.py": "y = 1\n",
            OTHER: None,  # deleted: every test that ran it
            "docs/a.md": "doc\n",  # not an app path: skipped
        },
    )
    hits = per_test_resolve.resolve(repo, change, store_path=store_at(base))
    assert sorted(hits.added) == ["the_one/new.py", "the_one/stray.py"]
    assert hits.file == {item("c"): 1} and hits.function == {}
    assert hits.unmeasured == []
    change2 = change_of(repo, change.new_rev, {"the_one/stray.py": "y = 2\n"}, "edit")
    again = per_test_resolve.resolve(repo, change2, store_path=store_at(base))
    assert again.unmeasured == ["the_one/stray.py"] and again.function == again.file == {}


def test_leak_added_resolves_a_measured_added_file_at_file_level_and_lists_the_rest(
    world,
) -> None:
    repo, base, store_at = world
    change = change_of(repo, base, {MOD: MOD_SRC.replace("return 1", "return 11")})
    added = [diff.FileChange(OTHER, "A"), diff.FileChange("the_one/unmeasured.py", "A")]
    off = per_test_resolve.resolve(repo, change, store_path=store_at(base), files=added)
    assert off.added == [OTHER, "the_one/unmeasured.py"] and off.file == {}  # the gate's rule
    on = per_test_resolve.resolve(
        repo, change, store_path=store_at(base), files=added, leak_added=True
    )
    assert on.file == {item("c"): 1} and on.function == {}  # the store ran it after the failure
    assert on.added == ["the_one/unmeasured.py"]  # the store does not measure this one
    assert len(on.units) == 1 and on.units[0][0].startswith(f"{OTHER} -> added file (leaks)")
    assert on.units[0][1:] == ("file", 1)


def test_a_caller_chooses_the_files(world) -> None:
    repo, base, store_at = world
    src = MOD_SRC.replace("return 1", "return 11")
    change = change_of(repo, base, {MOD: src, OTHER: OTHER_SRC.replace("0", "9")})
    only = [f for f in change.files if f.path == OTHER]
    hits = per_test_resolve.resolve(repo, change, store_path=store_at(base), files=only)
    assert hits.function == {item("c"): 1}


def test_a_static_js_function_hits_its_tests(world) -> None:
    repo, base, store_at = world
    change = change_of(repo, base, {JS: JS_SRC.replace("return 2", "return 22")})
    hits = per_test_resolve.resolve(repo, change, store_path=store_at(base))
    assert hits.function == {item("f"): 1} and hits.error is None


def test_failures_come_back_as_an_error_never_raised(world, tmp_path) -> None:
    repo, base, store_at = world
    change = change_of(repo, base, {MOD: MOD_SRC.replace("return 1", "return 11")})
    missing = per_test_resolve.resolve(repo, change, store_path=tmp_path / "none.gz")
    assert missing.error and missing.function == {} and missing.file == {}
    broken = tmp_path / "broken.gz"
    broken.write_bytes(b"this is not a gzip store")
    bad = per_test_resolve.resolve(repo, change, store_path=broken)
    assert bad.error and bad.function == {} and bad.file == {}
    git(repo, "status")  # the repo is untouched and usable


def test_a_change_with_no_base_resolves_to_a_note(world) -> None:
    repo, base, store_at = world
    hits = per_test_resolve.resolve(
        repo, diff.Change(full_reason="no main"), store_path=store_at(base)
    )
    assert hits.error is None and hits.function == {} and any("no main" in n for n in hits.notes)


# ── breadths (M40 F4) ────────────────────────────────────────────────────────


def test_breadths_list_the_user_count_of_every_unit_an_item_hits(world) -> None:
    repo, base, store_at = world
    # f1 is run by a and c (2 users), g by c alone (1 user)
    edits = {MOD: MOD_SRC.replace("return 1", "return 11"), OTHER: OTHER_SRC.replace("0", "5")}
    hits = per_test_resolve.resolve(repo, change_of(repo, base, edits), store_path=store_at(base))
    assert hits.error is None
    assert hits.breadths == {item("a", "[chromium]"): [2], item("c"): [2, 1]}
    # one entry per hit, so the lists are as long as the hit counts
    assert {i: len(b) for i, b in hits.breadths.items()} == hits.function


def test_breadths_cover_both_levels_of_one_item(world) -> None:
    repo, base, store_at = world
    stored = change_of(repo, base, {MOD: MOD_SRC.replace("return 1", "return 11")}, "store")
    edited = MOD_SRC.replace("    return 1\n", "    return 1\n    # note\n").replace(
        "return 2", "return 22"
    )
    change = change_of(repo, base, {MOD: edited}, "tip")
    change = diff.Change(base=base, new_rev=change.new_rev, files=change.files)
    hits = per_test_resolve.resolve(repo, change, store_path=store_at(stored.new_rev))
    assert hits.function == {item("b"): 1, item("c"): 1}
    assert hits.file == {item("a", "[chromium]"): 1, item("b"): 1, item("c"): 1}
    # b hits f2 (b and c run it) and the file-level unit (a, b and c); a only the file unit
    assert sorted(hits.breadths[item("b")]) == [2, 3]
    assert hits.breadths[item("a", "[chromium]")] == [3]
    assert {i: len(b) for i, b in hits.breadths.items()} == {
        i: hits.function.get(i, 0) + hits.file.get(i, 0) for i in hits.breadths
    }


def test_breadths_are_emptied_with_the_hits_on_an_error(world, tmp_path) -> None:
    repo, base, _store_at = world
    change = change_of(repo, base, {MOD: MOD_SRC.replace("return 1", "return 11")})
    hits = per_test_resolve.resolve(repo, change, store_path=tmp_path / "none.gz")
    assert hits.error and hits.breadths == {}


# ── the package guard ────────────────────────────────────────────────────────


def test_no_test_map_module_imports_test_history_at_module_level() -> None:
    root = Path(per_test_resolve.__file__).parent
    offenders = []
    for path in sorted(root.glob("*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:  # top level only
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            offenders += [
                f"{path.name}: {n}" for n in names if n.startswith("scripts.test_history")
            ]
    assert offenders == []


def test_crash_fallback_modules_import_nothing_from_test_history_anywhere() -> None:
    """DD12: floor.py and testfiles.py must not import ``scripts.test_history``, even lazily."""
    root = Path(per_test_resolve.__file__).parent
    offenders = []
    for name in ("floor.py", "testfiles.py"):
        for node in ast.walk(ast.parse((root / name).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                names = [base] + [f"{base}.{a.name}" for a in node.names]
                if node.level:  # a relative import: resolve against the package
                    names = [f"scripts.test_map.{n}".rstrip(".") for n in names]
            else:
                continue
            offenders += [f"{name}: {n}" for n in names if "test_history" in n.split(".")]
    assert offenders == []
