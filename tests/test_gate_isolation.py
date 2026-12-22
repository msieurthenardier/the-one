"""The gate package's import rules (sortie 32 AC10, leg 2 B7, B8), read from the source.

(b) the floor chain (the package marker, the entry point's module top level, ``floor``,
``testfiles``, ``diff``, ``harness`` and ``paths``) imports nothing from ``scripts.test_history``
and not the rule, stage or render modules: the crash fallback must run with history unimportable
(``select`` imports the stage inside its function).
(c) ``scripts/test_history`` never imports ``scripts.gate``, and in ``scripts/gate`` only
``stage.py`` imports ``scripts.test_history`` (not even in a docstring: the text check below
mirrors ``rg -n "scripts\\.test_history" scripts/gate``).
(d) a fresh interpreter that imports the stage, the catalog and the recorder loads no
``scripts.test_map`` module (the map is retired; this guards a revival).
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
GATE = REPO / "scripts" / "gate"
HISTORY = REPO / "scripts" / "test_history"
FORBIDDEN_TOP = (
    "scripts.test_history",
    "scripts.gate.rule",
    "scripts.gate.stage",
    "scripts.gate.render",
)
# Whole-file chain: no import anywhere in these files (function bodies included).
FLOOR_CHAIN_FILES = ("floor.py", "testfiles.py", "diff.py", "harness.py", "paths.py")


def _imports(nodes) -> list[str]:
    names: list[str] = []
    for node in nodes:
        for sub in ast.walk(node):
            if isinstance(sub, ast.Import):
                names += [a.name for a in sub.names]
            elif isinstance(sub, ast.ImportFrom):
                base = sub.module or ""
                if sub.level:  # relative: resolve against scripts.gate
                    base = f"scripts.gate.{base}" if base else "scripts.gate"
                names.append(base)
                names += [f"{base}.{a.name}" for a in sub.names]
    return names


def top_level_imports(path: Path) -> list[str]:
    """Every module a top-level import (not inside a function) names, fully qualified."""
    if not path.is_file():
        return []
    body = ast.parse(path.read_text(encoding="utf-8")).body
    return _imports(n for n in body if not isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef))


def all_imports(path: Path) -> list[str]:
    """Every module any import in the file names, function bodies included."""
    return _imports([ast.parse(path.read_text(encoding="utf-8"))])


def bad(names: list[str]) -> list[str]:
    return [n for n in names if n.startswith(FORBIDDEN_TOP)]


def test_package_marker_imports_nothing_from_history_rule_stage_or_render() -> None:
    assert (GATE / "__init__.py").is_file()
    assert bad(top_level_imports(GATE / "__init__.py")) == []


def test_entry_point_top_level_imports_nothing_from_history_rule_stage_or_render() -> None:
    assert (GATE / "__main__.py").is_file()
    assert top_level_imports(GATE / "__main__.py"), "expected the argparse imports"
    assert bad(top_level_imports(GATE / "__main__.py")) == []


def test_the_floor_chain_imports_nothing_from_history_rule_stage_or_render() -> None:
    for name in FLOOR_CHAIN_FILES:
        names = all_imports(GATE / name)
        assert names, f"{name}: expected imports"
        assert bad(names) == [], name


def test_the_floor_command_loads_no_history_rule_stage_or_render_module() -> None:
    """The floor command run in a fresh interpreter: nothing forbidden ends up in sys.modules."""
    code = (
        "import sys\n"
        "from scripts.gate.__main__ import main\n"
        "main(['floor'])\n"
        "print('LOADED:' + ','.join(sorted(m for m in sys.modules "
        "if m == 'scripts.test_history' or m.startswith('scripts.test_history.') "
        "or m in ('scripts.gate.rule', 'scripts.gate.stage', 'scripts.gate.render'))))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, timeout=60
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines()[-1] == "LOADED:", proc.stdout.splitlines()[-1]


def test_only_the_stage_imports_the_history_package() -> None:
    for path in sorted(GATE.glob("*.py")):
        history = [n for n in all_imports(path) if n.startswith("scripts.test_history")]
        if path.name == "stage.py":
            assert history, "stage.py takes the catalog and the recorder from history"
        else:
            assert history == [], path.name


def test_no_gate_file_but_the_stage_names_the_history_package() -> None:
    for path in sorted(GATE.glob("*.py")):
        named = "scripts.test_history" in path.read_text(encoding="utf-8")
        assert named == (path.name == "stage.py"), path.name


def test_history_never_imports_the_gate() -> None:
    files = sorted(HISTORY.glob("*.py"))
    assert files
    for path in files:
        assert [n for n in all_imports(path) if n.startswith("scripts.gate")] == [], path.name


def test_the_gate_stage_and_history_load_no_map_module() -> None:
    """B8: a revival of ``scripts.test_map`` (an import of any of its modules) fails here."""
    code = (
        "import sys\n"
        "import scripts.gate.stage, scripts.test_history.catalog, scripts.test_history.record\n"
        "print('MAP:' + ','.join(sorted(m for m in sys.modules "
        "if m == 'scripts.test_map' or m.startswith('scripts.test_map.'))))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, timeout=60
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.splitlines()[-1] == "MAP:", proc.stdout.splitlines()[-1]
    assert not (REPO / "scripts" / "test_map" / "__init__.py").exists()


def test_the_checker_sees_a_bad_import(tmp_path: Path) -> None:
    f = tmp_path / "m.py"
    f.write_text(
        "from scripts.test_history import catalog\nimport scripts.gate.stage\n"
        "def f():\n    import scripts.test_history.picker\n",
        encoding="utf-8",
    )
    assert bad(top_level_imports(f)) == [
        "scripts.test_history",
        "scripts.test_history.catalog",
        "scripts.gate.stage",
    ]
    # the whole-file reader also sees the import inside the function
    assert "scripts.test_history.picker" in all_imports(f)
