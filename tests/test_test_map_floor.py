"""The floor marker's reader, the case filter and the crash fallback (M40 F3 L2, DD9, DD12)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from browser import _floor

from scripts.test_history import common
from scripts.test_map import floor, testfiles

REPO = Path(__file__).resolve().parent.parent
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


# --- The crash fallback ------------------------------------------------------------------


def test_the_fallback_writes_function_level_ids_round_robin_by_file() -> None:
    text = floor.capped_text(REPO)
    lines = text.splitlines()
    assert lines[:4] == ["# capped", "# engines: chromium,webkit", "# query:", "# floor-cases"]
    assert not any(ln.startswith("FULL") for ln in lines)
    groups: dict[str, list[str]] = {}
    cur = ""
    for ln in lines[4:]:
        if ln.startswith("# child "):
            cur = ln
            groups[cur] = []
        else:
            groups[cur].append(ln)
    assert list(groups) == ["# child 1", "# child 2", "# child 3"]
    ids = [i for g in groups.values() for i in g]
    assert all("[" not in i and "::" in i for i in ids)
    by_file = floor.floor_ids(REPO)
    assert set(ids) == {i for ids_ in by_file.values() for i in ids_} and len(ids) == len(set(ids))
    files = list(by_file)
    assert files == sorted(files)
    for n, path in enumerate(files):  # file n goes to child n % 3
        want = f"# child {n % 3 + 1}"
        assert all(i in groups[want] for i in by_file[path])


def test_the_fallback_runs_with_the_history_package_unimportable(tmp_path: Path) -> None:
    """A broken ``scripts.test_history`` cannot break ``test_map floor`` (DD12)."""
    out = tmp_path / "floor.capped"
    code = (
        "import sys\n"
        "sys.modules['scripts.test_history'] = None\n"
        "from scripts.test_map.__main__ import main\n"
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
    assert out.read_text() == floor.capped_text(REPO)
    assert "# floor-cases" in out.read_text()
