"""Unit tests for the change selector (Mission 39 / Flight 1 / Leg 2).

Each test builds a small throwaway git repo under ``tmp_path`` with a hand-built usage map, makes
a change (a commit, or a working-tree edit) and checks what ``scripts.test_map.select`` picks.
No browser.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from scripts.test_map import __main__ as cli
from scripts.test_map import diff, render, rules, select, store
from scripts.test_map.usage import Usage, py_spans

STATIC = "the_one/interfaces/web/static"
MOD = "the_one/mod.py"
VIS = "the_one/visuals/v.py"
AJS = f"{STATIC}/js/ui/a.js"
CHATJS = f"{STATIC}/js/areas/chat/c.js"
DRAWERJS = f"{STATIC}/js/gleepglorp-drawer/d.js"
WIDGETJS = f"{STATIC}/js/ui/widget-frame.js"

MOD_SRC = """import os


def f1(x):
    y = x + 1
    return y


def f2(x):
    return x * 2


class K:
    def m(self):
        return 1


def f_unused():
    return 0


VALUE = f1(1)
"""
# 1 import os / 4 def f1 / 5-6 f1 body / 9 def f2 / 10 f2 body / 13 class K / 14 def m /
# 15 m body / 18 def f_unused / 19 body / 22 VALUE

AJS_SRC = """(function () {
  function one() {
    return 1;
  }
  function two() {
    return 2;
  }
  one(); two();
})();
"""
# top 1-9 / one 2-4 / two 5-7

TESTS = {
    "tests/browser/test_a.py": "def test_a():\n    pass\n",
    "tests/browser/test_b.py": "def test_b():\n    pass\n",
    "tests/browser/test_m.py": "def test_m():\n    pass\n",
    "tests/browser/test_c.py": "def test_c():\n    pass\n",
    "tests/browser/test_js1.py": "def test_js1():\n    pass\n",
    "tests/browser/test_js2.py": "def test_js2():\n    pass\n",
    "tests/browser/test_ctr1.py": "def test_ctr1():\n    pass\n",
    "tests/browser/test_ctr2.py": "def test_ctr2():\n    pass\n",
    "tests/browser/test_lay.py": "def test_lay():\n    pass\n",
    "tests/browser/test_route.py": "def test_route():\n    pass\n",
    "tests/browser/test_wf.py": "def test_wf():\n    pass\n",
    "tests/browser/test_wc.py": "def test_wc():\n    pass\n",
    "tests/browser/test_wl.py": "def test_wl():\n    pass\n",
    "tests/browser/test_know.py": "def test_know():\n    pass\n",
    "tests/browser/test_prov.py": "def test_prov():\n    pass\n",
    "tests/browser/test_vis.py": "def test_vis():\n    pass\n",
    "tests/browser/test_chat.py": "def test_chat():\n    pass\n",
    "tests/browser/test_drawer.py": "def test_drawer():\n    pass\n",
    "tests/browser/test_imp.py": "from _h2 import thing\n\n\ndef test_imp():\n    pass\n",
    "tests/browser/test_imp_direct.py": "import _h1\n\n\ndef test_imp_direct():\n    pass\n",
    "tests/browser/test_fix.py": "def test_fix():\n    return 'charts/a.json'\n",
    "tests/browser/test_js_asset.py": "def test_x():\n    return '_probe.js'\n",
    "tests/browser/_h1.py": "thing = 1\n",
    "tests/browser/_h2.py": "from _h1 import thing\n",
    "tests/browser/_probe.js": "// probe\n",
    "tests/fixtures/charts/a.json": "{}\n",
}

LANES = {
    "alpha": ["test_a", "test_b", "test_imp", "test_imp_direct", "test_fix", "test_js_asset"],
    "beta": ["test_m", "test_c", "test_js1", "test_js2", "test_chat"],
    "contracts-one": ["test_ctr1", "test_drawer"],
    "contracts-two": ["test_ctr2"],
    "layout": ["test_lay"],
    "routing": ["test_route"],
    "chats-widgets": ["test_wf"],
    "contracts-widget": ["test_wc"],
    "contracts-widget-lifecycle": ["test_wl"],
    "knowledge": ["test_know"],
    "providers": ["test_prov"],
    "shared": ["test_vis"],
}

RUN_TESTS = """#!/usr/bin/env bash
CANON_LANES=({lanes})
cat "lanes/$2.txt"
"""

# test file -> {source file: executed ranges}
PY_USE = {
    "tests/browser/test_a.py": {MOD: [[1, 1], [4, 6], [9, 9], [13, 14], [18, 18], [22, 22]]},
    "tests/browser/test_b.py": {MOD: [[1, 1], [4, 4], [9, 10], [13, 14], [18, 18], [22, 22]]},
    "tests/browser/test_m.py": {MOD: [[1, 1], [4, 4], [9, 9], [13, 15], [18, 18], [22, 22]]},
    "tests/browser/test_vis.py": {VIS: [[1, 3]]},
}
JS_USE = {
    AJS: [
        [1, 9, ["test_js1", "test_js2"]],
        [2, 4, ["test_js1"]],
        [5, 7, []],
    ],
    CHATJS: [[1, 10, ["test_chat", "test_c"]], [3, 5, ["test_chat"]]],
    DRAWERJS: [[1, 10, ["test_drawer", "test_c"]], [3, 5, ["test_drawer"]]],
    WIDGETJS: [[1, 10, ["test_wf", "test_c"]], [3, 5, ["test_wf"]]],
}


def run(cwd: Path, *args: str, check: bool = True) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )
    if check and done.returncode != 0:
        raise AssertionError(done.stderr)
    return done.stdout.strip()


class Repo:
    def __init__(self, root: Path):
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        run(root, "init", "-q", "-b", "main")

    def write(self, path: str, text: str) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def commit(self, edits: dict[str, str | None], msg: str = "c") -> str:
        for path, text in edits.items():
            if text is None:
                (self.root / path).unlink()
            else:
                self.write(path, text)
        run(self.root, "add", "-A")
        run(self.root, "commit", "-q", "--allow-empty", "-m", msg)
        return run(self.root, "rev-parse", "HEAD")


def make_map(commit: str, **over) -> dict:
    tests = sorted(TESTS_IN_MAP)
    ids = {t: i for i, t in enumerate(tests)}
    python_files = [MOD, VIS]
    python = {
        str(ids[t]): {str(python_files.index(f)): r for f, r in files.items()}
        for t, files in PY_USE.items()
    }
    js_scripts = {
        p: [[s, e, [ids[f"tests/browser/{t}.py"] for t in who]] for s, e, who in ents]
        for p, ents in JS_USE.items()
    }
    data = {
        "schema": 1,
        "commit": commit,
        "harness_dirty": [],
        "durations": {
            "source": "recording",
            "inflated": False,
            "seconds": {str(i): 10.0 for i in range(len(tests))},
        },
        "tests": tests,
        "python_files": python_files,
        "python": python,
        "js_files": list(JS_USE),
        "js_scripts": js_scripts,
        "incomplete": [],
        "not_instrumented": [],
        "unattributed": {},
        "stats": {},
    }
    data.update(over)
    return data


def map_ids(*names: str) -> list[int]:
    tests = sorted(TESTS_IN_MAP)
    return [tests.index(f"tests/browser/{n}.py") for n in names]


TESTS_IN_MAP = [p for p in TESTS if p.startswith("tests/browser/test_") and "unmapped" not in p]


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    r = Repo(tmp_path / "repo")
    lanes = " ".join(LANES)
    r.write("scripts/run-tests.sh", RUN_TESTS.format(lanes=lanes))
    for lane, names in LANES.items():
        r.write(f"lanes/{lane}.txt", "".join(f"tests/browser/{n}.py\n" for n in names))
    for path, text in TESTS.items():
        r.write(path, text)
    r.write(MOD, MOD_SRC)
    r.write(VIS, "x = 1\n")
    r.write(AJS, AJS_SRC)
    for p in (CHATJS, DRAWERJS, WIDGETJS):
        r.write(p, "// js\n" * 10)
    r.write("docs/a.md", "doc\n")
    r.base = r.commit({})
    return r


def build_map(repo: Repo, tmp_path: Path, commit: str | None = None, **over) -> str:
    path = tmp_path / "map.json.gz"
    store.write_map_atomic(path, make_map(commit or repo.base, **over))
    return str(path)


def pick(repo: Repo, edits: dict, tmp_path: Path, **over) -> select.Selection:
    mp = build_map(repo, tmp_path, **over)
    new = repo.commit(edits)
    return select.select(repo.root, f"{repo.base}..{new}", mp)


def names(sel: select.Selection) -> set[str]:
    return {p.removeprefix("tests/browser/").removesuffix(".py") for p in sel.files}


def replace_line(src: str, lineno: int, text: str) -> str:
    lines = src.splitlines()
    lines[lineno - 1] = text
    return "\n".join(lines) + "\n"


def insert_after(src: str, lineno: int, text: str) -> str:
    lines = src.splitlines()
    lines[lineno:lineno] = text.splitlines()
    return "\n".join(lines) + "\n"


def test_fixture_line_numbers() -> None:
    lines = MOD_SRC.splitlines()
    assert lines[3].startswith("def f1") and lines[4] == "    y = x + 1"
    assert lines[8].startswith("def f2") and lines[9] == "    return x * 2"
    assert lines[13].startswith("    def m") and lines[14] == "        return 1"
    assert lines[17].startswith("def f_unused") and lines[21].startswith("VALUE")


# -- line resolution: Python ----------------------------------------------------------


def test_modified_line_in_a_function_selects_that_functions_users(repo, tmp_path) -> None:
    sel = pick(repo, {MOD: replace_line(MOD_SRC, 5, "    y = x + 2")}, tmp_path)
    assert names(sel) == {"test_a"}
    assert sel.files["tests/browser/test_a.py"] == [f"{MOD}:5 -> f1 (1 tests)"]


def test_a_method_resolves_to_its_qualified_name(repo, tmp_path) -> None:
    sel = pick(repo, {MOD: replace_line(MOD_SRC, 15, "        return 2")}, tmp_path)
    assert names(sel) == {"test_m"}
    assert "K.m" in sel.files["tests/browser/test_m.py"][0]


def test_decorator_and_signature_lines_use_the_bodys_users(repo, tmp_path) -> None:
    sel = pick(repo, {MOD: replace_line(MOD_SRC, 9, "def f2(x, y=0):")}, tmp_path)
    assert names(sel) == {"test_b"}


def test_a_module_level_line_selects_every_test_that_ran_the_file(repo, tmp_path) -> None:
    sel = pick(repo, {MOD: replace_line(MOD_SRC, 22, "VALUE = f1(2)")}, tmp_path)
    assert names(sel) == {"test_a", "test_b", "test_m"}
    assert "module level" in sel.files["tests/browser/test_a.py"][0]


def test_a_function_no_test_ran_triggers_the_floor_only(repo, tmp_path) -> None:
    sel = pick(repo, {MOD: replace_line(MOD_SRC, 19, "    return 1")}, tmp_path)
    assert sel.files == {} and sel.floor_trigger
    assert any("f_unused" in r and "0 tests" in r for r in sel.smoke_reasons)
    assert not sel.full


def test_insertion_inside_a_function_resolves_to_it(repo, tmp_path) -> None:
    sel = pick(repo, {MOD: insert_after(MOD_SRC, 5, "    z = 1")}, tmp_path)  # case (i)
    assert names(sel) == {"test_a"}


def test_insertion_of_only_definitions_at_a_boundary_triggers_the_floor_only(
    repo, tmp_path
) -> None:
    new = insert_after(MOD_SRC, 7, "\ndef added():\n    return 1\n")  # case (ii)
    sel = pick(repo, {MOD: new}, tmp_path)
    assert sel.files == {} and sel.floor_trigger
    assert any("adds only new definitions" in r for r in sel.smoke_reasons)


def test_insertion_of_a_class_with_decorators_and_comments_is_still_definitions(
    repo, tmp_path
) -> None:
    text = "# note\n@staticmethod\ndef g():\n    return 1\n\n\nclass N:\n    pass\n"
    sel = pick(repo, {MOD: insert_after(MOD_SRC, 7, text)}, tmp_path)
    assert sel.files == {}


def test_insertion_of_other_code_at_a_boundary_is_module_level(repo, tmp_path) -> None:
    sel = pick(repo, {MOD: insert_after(MOD_SRC, 7, "\nCONST = 5\n")}, tmp_path)  # case (iii)
    assert names(sel) == {"test_a", "test_b", "test_m"}


def test_insertion_that_does_not_parse_alone_is_module_level(repo, tmp_path) -> None:
    sel = pick(repo, {MOD: insert_after(MOD_SRC, 7, "\n    stray = (\n")}, tmp_path)
    assert names(sel) == {"test_a", "test_b", "test_m"}


def test_import_change_is_module_level(repo, tmp_path) -> None:
    # a swapped source for one name stays module level (M39 F1 L5 narrowed the pure add/remove
    # of an import to smoke only; see tests/test_test_map_tuning.py)
    sel = pick(repo, {MOD: replace_line(MOD_SRC, 1, "from sys import os")}, tmp_path)
    assert names(sel) == {"test_a", "test_b", "test_m"}


def test_deleting_a_measured_file_selects_every_test_that_ran_it(repo, tmp_path) -> None:
    sel = pick(repo, {MOD: None}, tmp_path)
    assert names(sel) == {"test_a", "test_b", "test_m"}
    assert "deleted file" in sel.files["tests/browser/test_a.py"][0]


def test_a_new_python_file_not_in_the_map_triggers_the_floor(repo, tmp_path) -> None:
    sel = pick(repo, {"the_one/new_mod.py": "x = 1\n"}, tmp_path)
    assert sel.files == {} and not sel.full and sel.floor_trigger
    assert any("new_mod.py" in r for r in sel.smoke_reasons)


def test_py_spans_cover_decorators_nesting_and_async() -> None:
    src = (
        "@d\nasync def a():\n    def b():\n        return 1\n    return b\n\n"
        "class C:\n    def m(self): ...\n"
    )
    spans = {s.name: s for s in py_spans(src)}
    assert (spans["a"].start, spans["a"].body, spans["a"].end) == (1, 3, 5)
    assert spans["a.b"].start == 3 and spans["C.m"].start == 8
    assert py_spans("def (") is None


# -- translation to the map commit ----------------------------------------------------


def _map_then_two_commits(repo, tmp_path, first: dict, second: dict):
    mp = build_map(repo, tmp_path)
    c1 = repo.commit(first)
    c2 = repo.commit(second)
    return mp, c1, c2


def test_an_edited_file_the_map_never_measured_is_warned_about(repo, tmp_path) -> None:
    late = "the_one/late.py"
    mp, c1, c2 = _map_then_two_commits(repo, tmp_path, {late: "x = 1\n"}, {late: "x = 2\n"})
    sel = select.select(repo.root, f"{c1}..{c2}", mp)
    assert sel.smoke_reasons  # smoke only
    assert any(
        "not in the map (created after the map commit?)" in w and late in w and "make test-map" in w
        for w in sel.warnings
    )


def test_a_brand_new_unmeasured_file_is_not_warned_about(repo, tmp_path) -> None:
    sel = pick(repo, {"the_one/late.py": "x = 1\n"}, tmp_path)
    assert not any("created after the map commit" in w for w in sel.warnings)


def test_old_side_lines_translate_to_the_map_commit(repo, tmp_path) -> None:
    shifted = insert_after(MOD_SRC, 1, "import re\nimport sys")  # two lines at the top
    f2_line = 10 + 2
    mp, c1, c2 = _map_then_two_commits(
        repo, tmp_path, {MOD: shifted}, {MOD: replace_line(shifted, f2_line, "    return x * 3")}
    )
    sel = select.select(repo.root, f"{c1}..{c2}", mp)
    assert names(sel) == {"test_b"}


def test_a_line_inside_a_hunk_changed_since_the_map_goes_file_level(repo, tmp_path) -> None:
    edited = replace_line(MOD_SRC, 10, "    return x * 5")
    mp, c1, c2 = _map_then_two_commits(
        repo, tmp_path, {MOD: edited}, {MOD: replace_line(edited, 10, "    return x * 6")}
    )
    sel = select.select(repo.root, f"{c1}..{c2}", mp)
    assert names(sel) == {"test_a", "test_b", "test_m"}
    assert "file level" in sel.files["tests/browser/test_a.py"][0]


def test_a_map_commit_missing_from_history_falls_back_to_file_level(repo, tmp_path) -> None:
    mp = build_map(repo, tmp_path, commit="0" * 40)
    new = repo.commit({MOD: replace_line(MOD_SRC, 5, "    y = x + 2")})
    sel = select.select(repo.root, f"{repo.base}..{new}", mp)
    assert names(sel) == {"test_a", "test_b", "test_m"}
    assert any("not in local history" in w for w in sel.warnings)


def test_shift_translate_cases() -> None:
    hunks = [diff.Hunk(5, 0, 6, 2), diff.Hunk(10, 2, 12, 1)]
    shift = diff.Shift(hunks)
    assert shift.translate(4) == 4 and shift.translate(5) == 5
    assert shift.translate(6) == 8  # after the 2-line insertion
    assert shift.translate(10) is None and shift.translate(11) is None
    assert shift.translate(12) == 13  # 12 + 2 - 1
    assert diff.Shift().translate(7) == 7


# -- line resolution: JavaScript --------------------------------------------------------


def test_js_line_in_a_function_selects_its_users(repo, tmp_path) -> None:
    sel = pick(repo, {AJS: replace_line(AJS_SRC, 3, "    return 11;")}, tmp_path)
    assert names(sel) == {"test_js1"}
    assert "function at lines 2-4" in sel.files["tests/browser/test_js1.py"][0]


def test_js_top_level_line_selects_the_top_entrys_users(repo, tmp_path) -> None:
    sel = pick(repo, {AJS: replace_line(AJS_SRC, 8, "  two(); one();")}, tmp_path)
    assert names(sel) == {"test_js1", "test_js2"}


def test_js_function_no_test_ran_triggers_the_floor_only(repo, tmp_path) -> None:
    sel = pick(repo, {AJS: replace_line(AJS_SRC, 6, "    return 22;")}, tmp_path)
    assert sel.files == {} and sel.floor_trigger
    assert any("0 tests" in r for r in sel.smoke_reasons)


def test_js_insertion_inside_a_function_resolves_to_it(repo, tmp_path) -> None:
    sel = pick(repo, {AJS: insert_after(AJS_SRC, 3, "    var q = 1;")}, tmp_path)
    assert names(sel) == {"test_js1"}


def test_js_boundary_insertion_of_a_function_declaration_triggers_the_floor_only(
    repo, tmp_path
) -> None:
    sel = pick(repo, {AJS: insert_after(AJS_SRC, 4, "  function three() { return 3; }")}, tmp_path)
    assert sel.files == {} and sel.floor_trigger
    assert any("adds only new definitions" in r for r in sel.smoke_reasons)


def test_js_boundary_insertion_of_other_code_is_module_level(repo, tmp_path) -> None:
    sel = pick(repo, {AJS: insert_after(AJS_SRC, 4, "  var shared = 1;")}, tmp_path)
    assert names(sel) == {"test_js1", "test_js2"}


def test_js_boundary_insertion_that_does_not_parse_is_module_level(repo, tmp_path) -> None:
    sel = pick(repo, {AJS: insert_after(AJS_SRC, 4, "  var broken = (;")}, tmp_path)
    assert names(sel) == {"test_js1", "test_js2"}


def test_js_new_script_not_in_the_map_triggers_the_floor(repo, tmp_path) -> None:
    # (a new ui/ script has its own rule since M39 F1 L5; a directory no script ran has no users)
    sel = pick(repo, {f"{STATIC}/js/lib/new.js": "var a;\n"}, tmp_path)
    assert sel.files == {} and not sel.full


# -- hand rules (one test per rule) -----------------------------------------------------

RULE_PATHS = {
    "full-suite-harness": [
        "tests/browser/conftest.py",
        "scripts/test_map/select.py",
        "uv.lock",
        "doodlebug.toml",
        "scripts/test_history/cap_rule.py",
    ],
    "css-global": [f"{STATIC}/css/components.css", f"{STATIC}/css/tokens.css"],
    "css-chat": [f"{STATIC}/css/chat.css"],
    "css-studio": [f"{STATIC}/css/studio.css"],
    "css-admin": [f"{STATIC}/css/admin.css"],
    "css-gleepglorp-drawer": [f"{STATIC}/css/gleepglorp-drawer.css"],
    "shell-index-html": [f"{STATIC}/index.html"],
    "assets-brand-fonts": [f"{STATIC}/brand/logo.svg", f"{STATIC}/fonts/a.woff2"],
    "widget-frame": [WIDGETJS],
    "data-guide": ["the_one/gleepglorp/guide/x.md"],
    "data-visual-fonts": ["the_one/visuals/fonts/a.ttf"],
    "data-embeddings": ["the_one/embeddings/data/potion/m.bin"],
    "data-model-catalog": ["the_one/llm/data/model_catalog.json"],
    "no-browser-docs": ["the_one/agents.md", "docs/x.md", "README.md", "evals/a.py", "ci/x.yml"],
    "test-history": ["scripts/test_history/replay.py"],
    "doodlebug-records": [
        ".doodlebug/results/branch-x-1.json",
        ".doodlebug/results/changes/a.diff",
    ],
    "test-file": ["tests/browser/test_x.py"],
    "helper-browser": ["tests/browser/_nav.py", "tests/browser/seeders.py"],
    "helper-browser-asset": ["tests/browser/_probe.js"],
    "helper-tests": ["tests/_helpers.py"],
    "fixtures": ["tests/fixtures/charts/a.json"],
    "no-browser-unit-tier": ["tests/test_api.py", "tests/unit/x.py"],
}


@pytest.mark.parametrize(("name", "path"), [(n, p) for n, ps in RULE_PATHS.items() for p in ps])
def test_rule_matching_and_precedence(name: str, path: str) -> None:
    rule = rules.match(path)
    assert rule is not None and rule.name == name, path


def test_unclaimed_paths_have_no_rule() -> None:
    # (scripts/*.py was unclaimed until M39 F1 L4, which gave it the dev-scripts rule)
    for path in ("somefile.txt", "tools/other.py", "tests/browser/data.bin", "the_one/a.py"):
        assert rules.match(path) is None, path


def test_glob_semantics() -> None:
    assert rules.glob_match("a/**/b.py", "a/b.py") and rules.glob_match("a/**/b.py", "a/x/y/b.py")
    assert not rules.glob_match("a/*.py", "a/x/b.py") and rules.glob_match("*.md", "R.md")
    assert not rules.glob_match("*.md", "docs/R.md")


OFFLINE_HISTORY_TOOLS = [
    "scripts/test_history/replay.py",
    "scripts/test_history/replay_render.py",
    "scripts/test_history/survey.py",
    "scripts/test_history/survey_displace.py",
    "scripts/test_history/survey_render.py",
    "scripts/test_history/squawks.py",
    "scripts/test_history/catalog_cli.py",
    "scripts/test_history/__main__.py",
]
GATE_HISTORY_MODULES = [
    "scripts/test_history/cap.py",
    "scripts/test_history/cap_rule.py",
    "scripts/test_history/cap_quota.py",
    "scripts/test_history/picker.py",
    "scripts/test_history/catalog.py",
    "scripts/test_history/cap_render.py",
    "scripts/test_history/cap_types.py",
    "scripts/test_history/classify.py",
    "scripts/test_history/code_match.py",
    "scripts/test_history/common.py",
    "scripts/test_history/freshness.py",
    "scripts/test_history/record.py",
    "scripts/test_history/report.py",
]


@pytest.mark.parametrize("path", OFFLINE_HISTORY_TOOLS)
def test_a_test_history_offline_tool_change_runs_no_browser_test(repo, tmp_path, path) -> None:
    assert rules.match(path).name == "test-history"
    sel = pick(repo, {path: "x = 1\n"}, tmp_path)
    assert not sel.full and sel.files == {} and not sel.floor_trigger
    assert sel.smoke_reasons == []


@pytest.mark.parametrize("path", GATE_HISTORY_MODULES)
def test_a_change_to_a_module_the_gate_imports_is_harness(repo, tmp_path, path) -> None:
    assert rules.match(path).name == "full-suite-harness"
    sel = pick(repo, {path: "x = 1\n"}, tmp_path)
    assert sel.full and path in sel.reason


def test_doodlebug_toml_is_harness(repo, tmp_path) -> None:
    sel = pick(repo, {"doodlebug.toml": "# edit\n"}, tmp_path)
    assert sel.full and "doodlebug.toml" in sel.reason


@pytest.mark.parametrize(
    "path", [".doodlebug/results/branch-x-1.json", ".doodlebug/results/changes/a.diff"]
)
def test_a_doodlebug_record_change_runs_no_browser_test(repo, tmp_path, path) -> None:
    sel = pick(repo, {path: "{}\n"}, tmp_path)
    assert not sel.full and sel.files == {} and not sel.floor_trigger
    assert sel.smoke_reasons == []


def test_a_test_history_change_with_a_harness_file_is_still_full(repo, tmp_path) -> None:
    edits = {"scripts/test_history/x.py": "x = 1\n", "tests/conftest.py": "y = 1\n"}
    assert pick(repo, edits, tmp_path).full


@pytest.mark.parametrize(
    "path", ["scripts/standard_gate.sh", "scripts/run-tests.sh", "scripts/test_map/x.py"]
)
def test_the_gate_and_runner_scripts_are_harness(repo, tmp_path, path) -> None:
    sel = pick(repo, {path: "# edit\n"}, tmp_path)
    assert sel.full and path in sel.reason


@pytest.mark.parametrize(
    ("edits", "expected"),
    [
        ({MOD: replace_line(MOD_SRC, 5, "    y = x + 2")}, True),  # a measured change
        ({f"{STATIC}/brand/logo.svg": "<svg/>\n"}, True),  # a static-asset rule (floor)
        ({"docs/a.md": "changed\n"}, False),  # docs only
    ],
)
def test_floor_trigger_follows_the_floor_decision(repo, tmp_path, edits, expected) -> None:
    sel = pick(repo, edits, tmp_path)
    assert not sel.full and sel.floor_trigger is expected
    assert json.loads(render.as_json(sel))["floor_trigger"] is expected


@pytest.mark.parametrize(
    ("edits", "expected"),
    [
        ({MOD: replace_line(MOD_SRC, 5, "    y = x + 2")}, False),  # a measured change
        ({MOD: replace_line(MOD_SRC, 20, "    return 1")}, False),  # measured, no test ran it
        ({f"{STATIC}/brand/logo.svg": "<svg/>\n"}, True),  # a rule's ("smoke",) action
        ({"the_one/brand_new.py": "x = 1\n"}, True),  # a new file
        ({"docs/a.md": "changed\n"}, False),  # nothing triggers
    ],
)
def test_unmeasured_trigger_is_set_by_smoke_rules_and_new_files_only(
    repo, tmp_path, edits, expected
) -> None:
    sel = pick(repo, edits, tmp_path)
    assert not sel.full and sel.unmeasured_trigger is expected
    assert "unmeasured_trigger" not in json.loads(render.as_json(sel))  # in no output
    assert "unmeasured_trigger" not in render.explain(sel)


def test_an_edited_file_the_map_never_measured_sets_the_unmeasured_trigger(repo, tmp_path) -> None:
    late = "the_one/late.py"
    mp, c1, c2 = _map_then_two_commits(repo, tmp_path, {late: "x = 1\n"}, {late: "x = 2\n"})
    sel = select.select(repo.root, f"{c1}..{c2}", mp)
    assert sel.floor_trigger and sel.unmeasured_trigger


def test_set_full_clears_the_unmeasured_trigger() -> None:
    sel = select.Selection(floor_trigger=True, unmeasured_trigger=True)
    sel.set_full("because", "harness")
    assert sel.unmeasured_trigger is False


def test_a_full_selection_never_has_floor_trigger(repo, tmp_path) -> None:
    sel = pick(repo, {"tests/browser/conftest.py": "x = 1\n", MOD: MOD_SRC + "# e\n"}, tmp_path)
    assert sel.full and sel.floor_trigger is False
    sel = select.Selection(floor_trigger=True)
    sel.set_full("because", "harness")
    assert sel.floor_trigger is False


def test_harness_change_selects_the_full_suite(repo, tmp_path) -> None:
    sel = pick(repo, {"tests/browser/conftest.py": "x = 1\n"}, tmp_path)
    assert sel.full and "conftest.py" in sel.reason
    assert sel.full_kind == "harness"
    assert json.loads(render.as_json(sel))["full_kind"] == "harness"
    assert render.selection_text(sel).splitlines()[-1].startswith("FULL ")


def test_css_global_selects_contracts_and_layout_and_triggers_the_floor(repo, tmp_path) -> None:
    sel = pick(repo, {f"{STATIC}/css/components.css": "a {}\n"}, tmp_path)
    assert names(sel) == {"test_ctr1", "test_ctr2", "test_drawer", "test_wc", "test_wl", "test_lay"}
    assert sel.smoke_reasons


def test_area_css_selects_users_of_the_areas_functions(repo, tmp_path) -> None:
    sel = pick(repo, {f"{STATIC}/css/chat.css": "a {}\n"}, tmp_path)
    # the area's script users (functions only: the top level, test_c, is excluded) plus the
    # layout lane; not the contracts lanes
    assert names(sel) == {"test_chat", "test_lay"}


def test_drawer_css_selects_users_of_the_drawer_scripts(repo, tmp_path) -> None:
    sel = pick(repo, {f"{STATIC}/css/gleepglorp-drawer.css": "a {}\n"}, tmp_path)
    assert names(sel) == {"test_drawer"}


def test_index_html_selects_routing_and_layout(repo, tmp_path) -> None:
    sel = pick(repo, {f"{STATIC}/index.html": "<html>\n"}, tmp_path)
    assert names(sel) == {"test_route", "test_lay"} and sel.smoke_reasons


def test_brand_assets_select_layout(repo, tmp_path) -> None:
    sel = pick(repo, {f"{STATIC}/brand/logo.svg": "<svg/>\n"}, tmp_path)
    assert names(sel) == {"test_lay"}


def test_widget_frame_selects_users_plus_the_widget_lanes(repo, tmp_path) -> None:
    new = "// js\n" * 3 + "// changed\n" + "// js\n" * 6
    sel = pick(repo, {WIDGETJS: new}, tmp_path)
    assert names(sel) == {"test_wf", "test_wc", "test_wl"}


def test_guides_trigger_the_floor_only(repo, tmp_path) -> None:
    sel = pick(repo, {"the_one/gleepglorp/guide/x.md": "g\n"}, tmp_path)
    assert sel.files == {} and sel.smoke_reasons and not sel.full


def test_visual_fonts_select_users_of_the_visuals_package(repo, tmp_path) -> None:
    sel = pick(repo, {"the_one/visuals/fonts/a.ttf": "f\n"}, tmp_path)
    assert names(sel) == {"test_vis"}


def test_embedding_data_selects_knowledge(repo, tmp_path) -> None:
    sel = pick(repo, {"the_one/embeddings/data/p/m.bin": "b\n"}, tmp_path)
    assert names(sel) == {"test_know"}


def test_model_catalog_selects_providers(repo, tmp_path) -> None:
    sel = pick(repo, {"the_one/llm/data/model_catalog.json": "{}\n"}, tmp_path)
    assert names(sel) == {"test_prov"}


def test_docs_only_change_selects_nothing(repo, tmp_path) -> None:
    sel = pick(
        repo, {"docs/a.md": "new\n", "the_one/agents.md": "x\n", "tests/test_x.py": ""}, tmp_path
    )
    assert sel.files == {} and sel.smoke_reasons == [] and not sel.floor_trigger and not sel.full


def test_a_changed_test_file_selects_itself_and_a_deleted_one_does_not(repo, tmp_path) -> None:
    new = {
        "tests/browser/test_a.py": "def test_a():\n    assert 1\n",
        "tests/browser/test_b.py": None,
    }
    sel = pick(repo, new, tmp_path)
    assert names(sel) == {"test_a"}


def test_a_helper_selects_direct_and_transitive_importers(repo, tmp_path) -> None:
    sel = pick(repo, {"tests/browser/_h1.py": "thing = 2\n"}, tmp_path)
    assert names(sel) == {"test_imp", "test_imp_direct"}
    assert "imports" in sel.files["tests/browser/test_imp.py"][0]


def test_a_leaf_helper_selects_only_its_importers(repo, tmp_path) -> None:
    sel = pick(repo, {"tests/browser/_h2.py": "from _h1 import thing\nx = 1\n"}, tmp_path)
    assert names(sel) == {"test_imp"}


def _add_conftest(repo: Repo) -> None:
    """A browser conftest importing a top-level helper and a browser helper (base commit)."""
    repo.base = repo.commit(
        {
            "tests/_st.py": "def copy_template():\n    pass\n",
            "tests/browser/conftest.py": "from _st import copy_template\nfrom _h2 import thing\n",
        }
    )


def test_a_helper_used_by_conftest_selects_every_browser_test_under_it(repo, tmp_path) -> None:
    _add_conftest(repo)
    sel = pick(repo, {"tests/_st.py": "def copy_template():\n    return 1\n"}, tmp_path)
    assert names(sel) == {Path(p).stem for p in TESTS_IN_MAP}  # none of them imports _st
    assert "fixtures in tests/browser/conftest.py" in sel.files["tests/browser/test_a.py"][0]


def test_a_helper_reaching_conftest_transitively_selects_every_browser_test(repo, tmp_path) -> None:
    _add_conftest(repo)
    # _h1 <- _h2 <- conftest.py: _h1 is two hops from the conftest
    sel = pick(repo, {"tests/browser/_h1.py": "thing = 2\n"}, tmp_path)
    assert names(sel) == {Path(p).stem for p in TESTS_IN_MAP}


def test_a_helper_conftest_does_not_import_stays_narrow(repo, tmp_path) -> None:
    _add_conftest(repo)
    repo.base = repo.commit({"tests/_other.py": "z = 1\n"})
    sel = pick(repo, {"tests/_other.py": "z = 2\n"}, tmp_path)
    assert names(sel) == set()


def test_a_fixture_selects_the_tests_that_name_it(repo, tmp_path) -> None:
    sel = pick(repo, {"tests/fixtures/charts/a.json": '{"a": 1}\n'}, tmp_path)
    assert names(sel) == {"test_fix"}


def test_a_browser_asset_selects_the_tests_that_name_it(repo, tmp_path) -> None:
    sel = pick(repo, {"tests/browser/_probe.js": "// changed\n"}, tmp_path)
    assert names(sel) == {"test_js_asset"}


def test_an_unclaimed_path_selects_the_full_suite(repo, tmp_path) -> None:
    sel = pick(repo, {"tools/odd.txt": "x\n"}, tmp_path)
    assert sel.full and "tools/odd.txt" in sel.reason
    assert sel.full_kind == "unmapped"
    assert json.loads(render.as_json(sel))["full_kind"] == "unmapped"


# -- always selected, fail-safes, warnings ----------------------------------------------


def _add_unmapped_test(repo: Repo) -> None:
    """A laned test file that the map (built at the next commit) does not know."""
    lane = "".join(f"tests/browser/{n}.py\n" for n in [*LANES["beta"], "test_unmapped"])
    repo.base = repo.commit(
        {
            "tests/browser/test_unmapped.py": "def test_unmapped():\n    pass\n",
            "lanes/beta.txt": lane,
        }
    )


def test_a_test_file_absent_from_the_map_is_always_selected(repo, tmp_path) -> None:
    _add_unmapped_test(repo)
    sel = pick(repo, {MOD: replace_line(MOD_SRC, 5, "    y = x + 2")}, tmp_path)
    assert "test_unmapped" in names(sel)  # in lane beta, not in the map's tests
    assert "not in the usage map" in sel.files["tests/browser/test_unmapped.py"][0]


def test_incomplete_files_are_always_selected(repo, tmp_path) -> None:
    sel = pick(
        repo,
        {MOD: replace_line(MOD_SRC, 10, "    return x * 4")},
        tmp_path,
        incomplete=map_ids("test_c"),
    )
    assert {"test_b", "test_c"} <= names(sel)


def test_not_instrumented_files_are_selected_when_js_changes_only(repo, tmp_path) -> None:
    over = {"not_instrumented": map_ids("test_c")}
    js = pick(repo, {AJS: replace_line(AJS_SRC, 3, "    return 11;")}, tmp_path, **over)
    assert "test_c" in names(js)
    run(repo.root, "checkout", "-q", "--detach", repo.base)
    repo2_edit = {MOD: replace_line(MOD_SRC, 10, "    return x * 4")}
    py = pick(repo, repo2_edit, tmp_path, **over)
    assert "test_c" not in names(py)


def test_a_missing_map_is_full(repo, tmp_path) -> None:
    sel = select.select(repo.root, f"{repo.base}..{repo.base}", str(tmp_path / "none.json.gz"))
    assert sel.full and "no usage map" in sel.reason
    assert sel.full_kind == "map"


def test_an_unreadable_map_is_full(repo, tmp_path) -> None:
    bad = tmp_path / "bad.json.gz"
    bad.write_bytes(b"not gzip")
    sel = select.select(repo.root, f"{repo.base}..{repo.base}", str(bad))
    assert sel.full and "unreadable" in sel.reason
    assert sel.full_kind == "map"


def test_an_unknown_schema_is_full(repo, tmp_path) -> None:
    mp = build_map(repo, tmp_path, schema=2)
    sel = select.select(repo.root, f"{repo.base}..{repo.base}", mp)
    assert sel.full and "schema 2" in sel.reason
    assert sel.full_kind == "map"


def test_an_exception_inside_the_selector_is_full(repo, tmp_path, monkeypatch) -> None:
    mp = build_map(repo, tmp_path)

    def boom(*_a, **_k):
        raise RuntimeError("kaput")

    monkeypatch.setattr(select, "Usage", boom)
    sel = select.select(repo.root, f"{repo.base}..{repo.base}", mp)
    assert sel.full and sel.reason == "selector error: RuntimeError: kaput"
    assert sel.full_kind == "error"


def test_a_change_with_no_base_is_full_of_kind_change(repo, tmp_path) -> None:
    mp = build_map(repo, tmp_path)
    run(repo.root, "branch", "-m", "other")  # no main or origin/main to take the merge-base with
    sel = select.select(repo.root, None, mp)
    assert sel.full and sel.full_kind == "change"
    assert sel.reason == diff.compute_change(repo.root, None).full_reason


def test_every_full_kind_is_one_of_the_five_and_a_selection_that_is_not_full_has_none(
    repo, tmp_path
) -> None:
    assert select.FULL_KINDS == ("harness", "unmapped", "change", "map", "error")
    assert select.Selection().full_kind is None
    with pytest.raises(ValueError):
        select.Selection().set_full("because", "whatever")
    sel = pick(repo, {"docs/a.md": "x\n"}, tmp_path)
    assert not sel.full and sel.full_kind is None
    assert json.loads(render.as_json(sel))["full_kind"] is None


def test_no_main_branch_is_full(tmp_path) -> None:
    r = Repo(tmp_path / "r2")
    r.write("a.txt", "x\n")
    r.commit({})
    run(r.root, "branch", "-m", "other")
    sel = select.select(r.root, None, str(tmp_path / "none"))
    assert sel.full  # no map either; the map check comes first
    assert diff.compute_change(r.root, None).full_reason == (
        "no main or origin/main to take the merge-base with"
    )


def test_warnings_for_stale_unrelated_and_dirty_maps(repo, tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(select, "STALE_COMMITS", 0)
    mp = build_map(repo, tmp_path, harness_dirty=["Makefile"])
    c1 = repo.commit({"docs/a.md": "1\n"})
    c2 = repo.commit({"docs/a.md": "2\n"})
    sel = select.select(repo.root, f"{c1}..{c2}", mp)
    joined = " | ".join(sel.warnings)
    assert "commits ahead" in joined and "harness file(s) modified" in joined
    run(repo.root, "checkout", "-q", "--detach", repo.base)
    side = repo.commit({"docs/a.md": "side\n"})
    mp2 = build_map(repo, tmp_path, commit=side)
    sel2 = select.select(repo.root, f"{c1}..{c2}", mp2)
    assert any("not an ancestor" in w for w in sel2.warnings)


# -- working-tree mode ------------------------------------------------------------------


def test_working_tree_mode_sees_staged_unstaged_and_untracked_files(repo, tmp_path) -> None:
    mp = build_map(repo, tmp_path)
    repo.write(MOD, replace_line(MOD_SRC, 5, "    y = x + 2"))
    repo.write("tests/browser/test_new.py", "def test_new():\n    pass\n")
    repo.write("stray.txt", "x\n")
    repo.write("scripts/extra/unit_only.py", "x = 1\n")
    sel = select.select(repo.root, None, mp)
    assert sel.full and "unit_only.py" in sel.reason  # an unclaimed untracked script
    (repo.root / "scripts/extra/unit_only.py").unlink()
    sel = select.select(repo.root, None, mp)
    assert not sel.full
    assert {"test_a", "test_new"} <= names(sel)
    assert any("stray.txt" in w for w in sel.warnings)
    run(repo.root, "add", MOD)
    assert "test_a" in names(select.select(repo.root, None, mp))


def test_origin_main_is_the_base_when_main_is_its_ancestor(repo) -> None:
    assert diff.main_ref(repo.root) == "main"
    newer = repo.commit({"docs/a.md": "n\n"})
    run(repo.root, "update-ref", "refs/remotes/origin/main", newer)
    assert diff.main_ref(repo.root) == "origin/main"
    run(repo.root, "update-ref", "refs/remotes/origin/main", repo.base)
    assert diff.main_ref(repo.root) == "main"  # origin is behind: main is the newer
    run(repo.root, "update-ref", "-d", "refs/heads/main")
    assert diff.main_ref(repo.root) == "origin/main"


def test_range_mode_ignores_the_working_tree(repo, tmp_path) -> None:
    mp = build_map(repo, tmp_path)
    new = repo.commit({"docs/a.md": "x\n"})
    repo.write(MOD, replace_line(MOD_SRC, 5, "    y = x + 2"))
    assert select.select(repo.root, f"{repo.base}..{new}", mp).files == {}


def test_a_bad_range_is_full(repo, tmp_path) -> None:
    mp = build_map(repo, tmp_path)
    assert select.select(repo.root, "nope", mp).full
    assert select.select(repo.root, "a...b", mp).full


def test_the_explain_output_names_the_floor_reasons(repo, tmp_path) -> None:
    sel = pick(repo, {MOD: replace_line(MOD_SRC, 19, "    return 1")}, tmp_path)
    text = render.explain(sel)
    assert sel.floor_trigger and "smoke:" not in text and "smoke reasons" not in text
    assert "floor reasons:" in text


# -- output formats and estimates -------------------------------------------------------


def test_selection_file_format(repo, tmp_path) -> None:
    _add_unmapped_test(repo)
    sel = pick(repo, {MOD: replace_line(MOD_SRC, 10, "    return x * 4")}, tmp_path)
    lines = render.selection_text(sel).splitlines()
    assert lines[0].startswith("# test-map select")
    body = [ln for ln in lines if not ln.startswith("#")]
    assert body == ["tests/browser/test_b.py", "tests/browser/test_unmapped.py"]
    run(repo.root, "checkout", "-q", "--detach", repo.base)
    empty = render.selection_text(pick(repo, {"docs/a.md": "z\n"}, tmp_path))
    assert all(ln.startswith("#") for ln in empty.splitlines())


def test_json_shape_and_estimates(repo, tmp_path) -> None:
    sel = pick(
        repo,
        {f"{STATIC}/css/components.css": "a {}\n"},
        tmp_path,
        durations={
            "source": "recording",
            "inflated": True,
            "seconds": {str(i): 11.3 for i in range(len(TESTS_IN_MAP))},
        },
    )
    j = json.loads(render.as_json(sel))
    assert set(j) >= {
        "full",
        "reason",
        "files",
        "floor_reasons",
        "floor_trigger",
        "lanes",
        "est_browser_seconds",
        "warnings",
        "map",
    }
    assert not {"smoke", "smoke_reasons"} & set(j)  # renamed: floor_reasons, floor_trigger
    assert j["map"] == {"commit": repo.base, "inflated": True}
    assert j["lanes"]["contracts-one"] == {"files": 2, "est_seconds": 20.0}  # 2 * 11.3 / 1.13
    assert j["lanes"]["layout"]["files"] == 1
    assert j["est_browser_seconds"] == 20.0  # longest lane first over 3 workers


def test_makespan_is_longest_first_over_three_workers() -> None:
    assert select.makespan([]) == 0.0
    assert select.makespan([5.0, 4.0, 3.0, 3.0, 3.0]) == 7.0  # 5 | 4+3 | 3+3 -> 5 | 7 | 6
    assert select.makespan([10.0, 1.0]) == 10.0


def test_a_full_selection_reports_no_estimate(repo, tmp_path) -> None:
    sel = pick(repo, {"Makefile": "x:\n"}, tmp_path)
    assert json.loads(render.as_json(sel))["est_browser_seconds"] is None


def test_explain_lists_every_reason(repo, tmp_path) -> None:
    sel = pick(repo, {MOD: replace_line(MOD_SRC, 5, "    y = x + 2")}, tmp_path)
    text = render.explain(sel)
    assert f"{MOD}:5 -> f1 (1 tests)" in text and "tests/browser/test_a.py" in text


def test_cli_select_writes_the_file_and_prints_json(repo, tmp_path, monkeypatch, capsys) -> None:
    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: replace_line(MOD_SRC, 5, "    y = x + 2")})
    monkeypatch.setattr(cli, "REPO", repo.root)
    out = tmp_path / "sel.txt"
    rc = cli.main(
        ["select", "--range", f"{repo.base}..{new}", "--map", mp, "--output", str(out), "--json"]
    )
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["files"]
    assert "tests/browser/test_a.py" in out.read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("flag", ["--json", "--explain"])
def test_a_rendering_failure_in_the_cap_stage_is_a_clean_exit_one(
    repo, tmp_path, monkeypatch, capsys, flag
) -> None:
    from scripts.test_history import cap, cap_render

    mp = build_map(repo, tmp_path)
    new = repo.commit({MOD: replace_line(MOD_SRC, 5, "    y = x + 2")})
    monkeypatch.setattr(cli, "REPO", repo.root)
    monkeypatch.setattr(cap, "change_and_files", lambda *a, **k: (None, []))
    monkeypatch.setattr(cap, "run", lambda *a, **k: object())

    def boom(*args, **kwargs):
        raise ValueError("renderer broke")

    for name in ("capped_text", "as_json", "explain"):
        monkeypatch.setattr(cap_render, name, boom)
    out = tmp_path / "sel.txt"
    rc = cli.main(
        [
            "select",
            "--range",
            f"{repo.base}..{new}",
            "--map",
            mp,
            "--cap",
            "100",
            "--output",
            str(out),
            flag,
        ]
    )
    captured = capsys.readouterr()
    assert rc == 1 and captured.out == ""
    assert "test-map: the cap stage failed: ValueError: renderer broke" in captured.err
    assert not out.exists()  # nothing half-written


def test_usage_index_basics(repo, tmp_path) -> None:
    usage = Usage(make_map(repo.base))
    assert usage.measured(MOD) and usage.measured(AJS) and not usage.measured("x.py")
    assert usage.py_range(MOD, 5, 5) == set(map_ids("test_a"))
    assert usage.js_top_index(AJS) == 0
