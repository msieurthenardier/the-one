"""The floor marker's reader, the case filter and the crash fallback (M40 F3 L2, DD9, DD12).

Moved from the retired map's floor tests (sortie 32 leg 2 B7). The fallback's output
(``python -m scripts.gate floor``) is checked against facts read independently of
``scripts.gate.floor``: the header, an ``ast`` scan of the browser test files for ``floor``
marks, and the ``def`` of every id.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from browser import _floor

from scripts.gate import floor, testfiles
from scripts.test_history import common

REPO = Path(__file__).resolve().parent.parent
BROWSER = REPO / "tests" / "browser"
SRC = """
import pytest

pytestmark = [pytest.mark.browser, pytest.mark.floor("area", "chats")]


@pytest.mark.floor("security", "oauth-callback", cases=("a", "b"))
def test_one(): ...


@pytest.mark.floor(kind="area", name="agents", cases=["x"])
@pytest.mark.parametrize("v", [1, 2])
def test_two(v): ...


def helper(): ...


class TestGroup:
    pytestmark = pytest.mark.floor("area", "library")

    @pytest.mark.floor("security", "widget-links")
    def test_method(self): ...
"""


def _ids(marks: list) -> list[tuple]:
    return [(m.id, m.kind, m.name, m.cases) for m in marks]


def test_the_reader_finds_module_class_and_function_marks_by_ast() -> None:
    got = _ids(testfiles.floor_marks("tests/browser/test_a.py", SRC))
    f = "tests/browser/test_a.py"
    assert got == [
        (f"{f}::test_one", "area", "chats", None),
        (f"{f}::test_one", "security", "oauth-callback", ("a", "b")),
        (f"{f}::test_two", "area", "chats", None),
        (f"{f}::test_two", "area", "agents", ("x",)),
        (f"{f}::TestGroup::test_method", "area", "chats", None),
        (f"{f}::TestGroup::test_method", "area", "library", None),
        (f"{f}::TestGroup::test_method", "security", "widget-links", None),
    ]


@pytest.mark.parametrize(
    "mark",
    [
        'pytest.mark.floor(KIND, "chats")',
        'pytest.mark.floor("area", f"{NAME}")',
        'pytest.mark.floor("area", "chats", cases=CASES)',
        'pytest.mark.floor("area", "chats", cases=("a", 1))',
        'pytest.mark.floor("area", "chats", cases="a")',
        'pytest.mark.floor("area", "chats", why="x")',
        'pytest.mark.floor("area")',
        'pytest.mark.floor("area", "chats", None, 4)',
    ],
)
def test_a_mark_it_cannot_read_literally_is_reported_not_guessed(mark: str) -> None:
    src = f"import pytest\n\n@{mark}\ndef test_x(): ...\n"
    (got,) = testfiles.floor_marks("tests/browser/test_a.py", src)
    assert got.error and got.kind is None and got.name is None and got.cases is None


def test_the_entries_are_read_by_ast_in_order() -> None:
    entries = testfiles.floor_entries((REPO / testfiles.FLOOR_ENTRIES_PATH).read_text())
    assert entries == {"area": _floor.AREAS, "security": _floor.SECURITY}
    assert testfiles.floor_entries("AREAS = compute()") == {"area": (), "security": ()}


def test_case_of_strips_one_engine_prefix_and_keeps_the_rest() -> None:
    f = "tests/browser/test_a.py::test_x"
    assert testfiles.case_of(f"{f}[chromium-createElement]") == "createElement"
    assert testfiles.case_of(f"{f}[webkit-a-b]") == "a-b"
    assert testfiles.case_of(f"{f}[chromium]") == ""
    assert testfiles.case_of(f) == ""
    assert testfiles.case_of(f"{f}[after-5 times-want1]") == "after-5 times-want1"
    assert testfiles.case_of(f"{f}[[x](%6Aavascript:alert(1))]") == "[x](%6Aavascript:alert(1))"
    assert testfiles.function_of(f"{f}[chromium-a]") == f


def test_the_engine_rule_agrees_with_the_history_package() -> None:
    for item in ("a::b[chromium]", "a::b[webkit-c]", "a::b[x-chromium]", "a::b", "a::b[plain]"):
        assert testfiles.item_engine(item) == common.engine_of(item)


def test_the_default_is_the_sorted_first_item_under_each_engine() -> None:
    f = "t.py::test_x"
    items = [f"{f}[webkit-b]", f"{f}[chromium-b]", f"{f}[webkit-a]", f"{f}[chromium-a]"]
    assert testfiles.floor_items(items, None) == [f"{f}[chromium-a]", f"{f}[webkit-a]"]
    assert testfiles.floor_items(items, ("b",)) == [f"{f}[chromium-b]", f"{f}[webkit-b]"]
    assert testfiles.floor_items(items, ("zz",)) == []
    assert testfiles.floor_items([f"{f}[3]", f"{f}[1]", f"{f}[2]"], None) == [f"{f}[1]"]
    assert testfiles.floor_items([f], None) == [f]


class _Item:
    def __init__(self, nodeid: str, *marks: tuple[tuple, dict]):
        self.nodeid = nodeid
        self._marks = [SimpleNamespace(name="floor", args=a, kwargs=k) for a, k in marks]

    def iter_markers(self, name: str):
        return [m for m in self._marks if m.name == name]


def _fake_items() -> list[_Item]:
    f = "tests/browser/test_a.py"
    area = (("area", "chats"), {})
    cased = (("security", "widget-links"), {"cases": ("b",)})
    return [
        _Item(f"{f}::test_default[webkit-a]", area),
        _Item(f"{f}::test_default[chromium-a]", area),
        _Item(f"{f}::test_default[chromium-b]", area),
        _Item(f"{f}::test_cased[chromium-a]", cased),
        _Item(f"{f}::test_cased[chromium-b]", cased),
        _Item(f"{f}::test_cased[webkit-b]", cased),
        _Item(f"{f}::TestG::test_method[chromium]", area),
        _Item(f"{f}::TestG::test_method[webkit]", area),
        _Item(f"{f}::test_unmarked[chromium-a]"),
        _Item(f"{f}::test_unmarked[chromium-b]"),
    ]


def test_the_filter_keeps_the_floor_cases_and_leaves_unmarked_functions_alone() -> None:
    kept, removed = _floor.filter_items(_fake_items())
    f = "tests/browser/test_a.py"
    assert [i.nodeid for i in kept] == [
        f"{f}::test_default[webkit-a]",
        f"{f}::test_default[chromium-a]",
        f"{f}::test_cased[chromium-b]",
        f"{f}::test_cased[webkit-b]",
        f"{f}::TestG::test_method[chromium]",
        f"{f}::TestG::test_method[webkit]",
        f"{f}::test_unmarked[chromium-a]",
        f"{f}::test_unmarked[chromium-b]",
    ]
    assert len(removed) == 2 and {id(i) for i in kept}.isdisjoint({id(i) for i in removed})


def test_the_collection_hook_is_a_no_op_without_the_variable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from browser import conftest

    deselected: list = []
    config = SimpleNamespace(
        hook=SimpleNamespace(pytest_deselected=lambda items: deselected.extend(items))
    )
    monkeypatch.delenv("THE_ONE_FLOOR_CASES", raising=False)
    items = _fake_items()
    before = list(items)
    conftest.pytest_collection_modifyitems(config, items)
    assert items == before and not deselected
    monkeypatch.setenv("THE_ONE_FLOOR_CASES", "0")
    conftest.pytest_collection_modifyitems(config, items)
    assert items == before and not deselected
    monkeypatch.setenv("THE_ONE_FLOOR_CASES", "1")
    conftest.pytest_collection_modifyitems(config, items)
    assert len(items) == 8 and len(deselected) == 2


# --- The crash fallback: ``python -m scripts.gate floor`` ----------------------------------


def _is_floor_call(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and ast.unparse(node.func) == "pytest.mark.floor"


def _has_floor(nodes: list[ast.expr]) -> bool:
    return any(_is_floor_call(sub) for node in nodes for sub in ast.walk(node))


def _pytestmark_floor(body: list[ast.stmt]) -> bool:
    return any(
        isinstance(s, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in s.targets)
        and _has_floor([s.value])
        for s in body
    )


def _scan_marked_functions() -> set[str]:
    """Every ``file::[Class::]function`` of the browser test files that carries a floor mark (on
    the function, its class, or the module's ``pytestmark``), read by a scan of this test's own
    (not ``scripts.gate``'s)."""
    found: set[str] = set()
    for path in sorted(BROWSER.glob("test_*.py")):
        rel = path.relative_to(REPO).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module_marked = _pytestmark_floor(tree.body)
        for node in tree.body:
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                if node.name.startswith("test") and (
                    module_marked or _has_floor(node.decorator_list)
                ):
                    found.add(f"{rel}::{node.name}")
            elif isinstance(node, ast.ClassDef):
                class_marked = (
                    module_marked or _pytestmark_floor(node.body) or _has_floor(node.decorator_list)
                )
                for sub in node.body:
                    if (
                        isinstance(sub, ast.FunctionDef | ast.AsyncFunctionDef)
                        and sub.name.startswith("test")
                        and (class_marked or _has_floor(sub.decorator_list))
                    ):
                        found.add(f"{rel}::{node.name}::{sub.name}")
    return found


def _defined(function_id: str) -> bool:
    """True when the id's file defines the function (class path included) with a ``def``."""
    parts = function_id.split("::")
    path = REPO / parts[0]
    if not path.is_file():
        return False
    body = ast.parse(path.read_text(encoding="utf-8")).body
    for name in parts[1:-1]:
        classes = [n for n in body if isinstance(n, ast.ClassDef) and n.name == name]
        if not classes:
            return False
        body = classes[0].body
    return any(
        isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef) and n.name == parts[-1] for n in body
    )


def _gate_floor() -> str:
    proc = subprocess.run(
        [sys.executable, "-m", "scripts.gate", "floor"],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return proc.stdout


def _groups(text: str) -> tuple[list[str], dict[str, list[str]]]:
    lines = text.splitlines()
    groups: dict[str, list[str]] = {}
    cur = ""
    for ln in lines[4:]:
        if ln.startswith("# child "):
            cur = ln
            groups[cur] = []
        else:
            groups[cur].append(ln)
    return lines[:4], groups


def test_the_fallback_header_and_three_children() -> None:
    header, groups = _groups(_gate_floor())
    assert header == ["# capped", "# engines: chromium,webkit", "# query:", "# floor-cases"]
    assert list(groups) == ["# child 1", "# child 2", "# child 3"]
    assert all(groups.values()), "every child gets some floor ids"


def test_every_fallback_id_is_a_function_defined_in_an_existing_file() -> None:
    _header, groups = _groups(_gate_floor())
    ids = [i for g in groups.values() for i in g]
    assert ids
    for i in ids:
        assert "[" not in i and "::" in i, i  # function level: no parametrize suffix
        assert _defined(i), f"{i}: the file does not define that function"
    assert not any(i.startswith("FULL") for i in ids)


def test_the_fallback_has_one_id_per_marked_function_and_no_duplicates() -> None:
    """The ids are exactly the functions an independent scan finds floor marks on; the engines
    header makes the runner run each under both engines (the case filter keeps the default case
    of each, which ``tests/test_floor_set.py`` counts by collection)."""
    _header, groups = _groups(_gate_floor())
    ids = [i for g in groups.values() for i in g]
    assert len(ids) == len(set(ids)), "a function listed twice"
    expected = _scan_marked_functions()
    assert expected, "the scan found no floor marks"
    assert set(ids) == expected
    assert len(ids) == len(expected)


def test_the_fallback_fills_children_round_robin_by_file_in_path_order() -> None:
    _header, groups = _groups(_gate_floor())
    by_file: dict[str, list[str]] = {}
    for i in sorted({i for g in groups.values() for i in g}):
        by_file.setdefault(i.split("::", 1)[0], []).append(i)
    files = list(by_file)
    assert files == sorted(files)
    for n, path in enumerate(files):  # file n goes to child n % 3
        want = groups[f"# child {n % 3 + 1}"]
        assert all(i in want for i in by_file[path]), path


def test_the_fallback_runs_with_the_history_package_unimportable(tmp_path: Path) -> None:
    """A broken ``scripts.test_history`` cannot break ``scripts.gate floor`` (DD12)."""
    out = tmp_path / "floor.capped"
    code = (
        "import sys\n"
        "sys.modules['scripts.test_history'] = None\n"
        "from scripts.gate.__main__ import main\n"
        "sys.exit(main(['floor', '--output', sys.argv[1]]))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code, str(out)],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    assert out.read_text() == _gate_floor() == floor.capped_text(REPO)
    assert "# floor-cases" in out.read_text()
