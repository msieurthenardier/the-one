"""Unit tests for the selector's precision rules (Mission 39 / Flight 1 / Leg 5).

New files handled the same with or without the map, the version line, import-only hunks and
``scripts/run-tests.sh`` lane definitions. Each test builds a throwaway git repo (the fixtures of
``test_test_map_select``). No browser.
"""

# ruff: noqa: F811
# (the ``repo`` fixture is imported from test_test_map_select and taken as a parameter)

from __future__ import annotations

from test_test_map_select import (  # noqa: F401 - repo is a fixture
    MOD,
    MOD_SRC,
    STATIC,
    VIS,
    Repo,
    build_map,
    insert_after,
    make_map,
    map_ids,
    names,
    pick,
    replace_line,
    repo,
)

from scripts.test_map import diff, imports, select, shell_lanes, tuning

INIT = "the_one/__init__.py"
ALL3 = {"test_a", "test_b", "test_m"}  # every test that ran MOD at module level
CONTRACTS_AND_LAYOUT = {"test_ctr1", "test_ctr2", "test_drawer", "test_wc", "test_wl", "test_lay"}


def js_over(extra: dict[str, list]) -> dict:
    """A ``js_scripts`` override: the fixture's scripts plus ``extra`` (test names, not ids)."""
    scripts = dict(make_map("x")["js_scripts"])
    for path, entries in extra.items():
        scripts[path] = [[s, e, map_ids(*who)] for s, e, who in entries]
    return {"js_scripts": scripts}


def smoke_only(sel: select.Selection) -> bool:
    return names(sel) == set() and bool(sel.smoke_reasons) and not sel.full


# -- criterion 1: new files ---------------------------------------------------------------


def test_a_new_ui_script_selects_the_contracts_lanes_layout_and_its_directorys_top_levels(
    repo,
    tmp_path,  # noqa: F811
) -> None:
    sel = pick(repo, {f"{STATIC}/js/ui/new.js": "var a;\n"}, tmp_path)
    # the ui scripts of the fixture ran their top level for test_js1/2 (a.js) and test_wf/c
    assert names(sel) == CONTRACTS_AND_LAYOUT | {"test_js1", "test_js2", "test_wf", "test_c"}
    assert sel.smoke_reasons and not sel.full


def test_a_new_areas_script_selects_the_functions_of_its_area(repo, tmp_path) -> None:  # noqa: F811
    sel = pick(repo, {f"{STATIC}/js/areas/chat/new.js": "var a;\n"}, tmp_path)
    assert names(sel) == {"test_chat"} and sel.smoke_reasons  # the top level (test_c) is out


def test_a_new_drawer_script_selects_the_functions_of_the_drawer(repo, tmp_path) -> None:  # noqa: F811
    sel = pick(repo, {f"{STATIC}/js/gleepglorp-drawer/new.js": "var a;\n"}, tmp_path)
    assert names(sel) == {"test_drawer"} and sel.smoke_reasons


def test_another_new_script_selects_the_top_level_users_of_its_directory(repo, tmp_path) -> None:  # noqa: F811
    over = js_over(
        {
            f"{STATIC}/js/lib/x.js": [(1, 5, ["test_a"]), (2, 3, ["test_b"])],
            f"{STATIC}/js/top.js": [(1, 5, ["test_m"]), (2, 3, ["test_b"])],
        }
    )
    sel = pick(repo, {f"{STATIC}/js/lib/new.js": "var a;\n"}, tmp_path, **over)
    assert names(sel) == {"test_a"} and sel.smoke_reasons


def test_a_new_script_directly_under_js_selects_the_top_levels_there(repo, tmp_path) -> None:
    over = js_over({f"{STATIC}/js/top.js": [(1, 5, ["test_m"]), (2, 3, ["test_b"])]})
    sel = pick(repo, {f"{STATIC}/js/new_top.js": "var a;\n"}, tmp_path, **over)
    assert names(sel) == {"test_m"} and sel.smoke_reasons


def test_a_new_python_module_selects_smoke_only(repo, tmp_path) -> None:  # noqa: F811
    sel = pick(repo, {"the_one/new_mod.py": "x = 1\n"}, tmp_path)
    assert smoke_only(sel) and any("is a new file" in r for r in sel.smoke_reasons)


def test_live_and_backtest_modes_select_the_same_files_for_new_files(repo, tmp_path) -> None:  # noqa: F811
    edits = {
        "the_one/new_mod.py": "x = 1\n",
        f"{STATIC}/js/ui/new.js": "var a;\n",
        f"{STATIC}/js/areas/chat/n2.js": "var b;\n",
    }
    new = repo.commit(edits)
    live = select.select(repo.root, f"{repo.base}..{new}", build_map(repo, tmp_path))
    # The backtest's map is built on the change, so it knows the new files as measured.
    known = make_map("x")
    python = {k: dict(v) for k, v in known["python"].items()}
    python[str(map_ids("test_a")[0])]["2"] = [[1, 1]]
    over = {"python_files": [MOD, VIS, "the_one/new_mod.py"], "python": python}
    over |= js_over(
        {
            f"{STATIC}/js/ui/new.js": [(1, 3, ["test_a", "test_b"])],
            f"{STATIC}/js/areas/chat/n2.js": [(1, 3, ["test_a"]), (2, 3, ["test_m"])],
        }
    )
    back = select.select(repo.root, f"{repo.base}..{new}", build_map(repo, tmp_path, new, **over))
    assert live.files == back.files and live.files  # the same files for the same reasons
    assert bool(live.smoke_reasons) == bool(back.smoke_reasons) is True


# -- criterion 2: the version line ----------------------------------------------------------

INIT_SRC = '"""Doc."""\n\n__version__ = "1"\n'


def init_over() -> dict:
    """A map that measured ``the_one/__init__.py`` (lines 1-3) for test_a."""
    python = {k: dict(v) for k, v in make_map("x")["python"].items()}
    python[str(map_ids("test_a")[0])]["2"] = [[1, 3]]
    return {"python_files": [MOD, VIS, INIT], "python": python}


def test_a_version_only_change_selects_nothing(repo, tmp_path) -> None:  # noqa: F811
    repo.base = repo.commit({INIT: INIT_SRC})
    sel = pick(repo, {INIT: INIT_SRC.replace('"1"', '"2"')}, tmp_path, **init_over())
    assert sel.files == {} and sel.smoke_reasons == [] and not sel.floor_trigger and not sel.full


def test_a_version_change_beside_other_files_only_ignores_the_version(repo, tmp_path) -> None:  # noqa: F811
    repo.base = repo.commit({INIT: INIT_SRC})
    edits = {INIT: INIT_SRC.replace('"1"', '"2"'), MOD: replace_line(MOD_SRC, 10, "    return 3")}
    sel = pick(repo, edits, tmp_path, **init_over())
    assert names(sel) == {"test_b"}


def test_another_change_to_the_package_file_resolves_normally(repo, tmp_path) -> None:  # noqa: F811
    repo.base = repo.commit({INIT: INIT_SRC})
    sel = pick(repo, {INIT: INIT_SRC.replace("Doc.", "Docs.")}, tmp_path, **init_over())
    assert names(sel) == {"test_a"}
    both = INIT_SRC.replace("Doc.", "Docs.").replace('"1"', '"2"')
    sel = pick(repo, {INIT: both}, tmp_path, **init_over())
    assert names(sel) == {"test_a"}  # the docstring line is not the version line


def test_version_only_reads_both_sides_of_the_hunk() -> None:
    def hunk(added, removed):
        return diff.Hunk(3, len(removed), 3, len(added), tuple(added), tuple(removed))

    assert tuning.version_only([hunk(['__version__ = "2"'], ['__version__ = "1"'])])
    assert tuning.version_only([hunk(["", '__version__ = "2"'], ['__version__ = "1"'])])
    assert not tuning.version_only([hunk(['__version__ = "2"'], ["x = 1"])])  # old side differs
    assert not tuning.version_only([hunk(['__version__ = "2" + evil()'], ['__version__ = "1"'])])
    assert not tuning.version_only([hunk([""], [""])])  # no version line at all


# -- criterion 3: import lines ---------------------------------------------------------------


def with_src(repo: Repo, src: str) -> None:
    repo.base = repo.commit({MOD: src})


def test_an_added_import_selects_smoke_only(repo, tmp_path) -> None:  # noqa: F811
    sel = pick(repo, {MOD: insert_after(MOD_SRC, 1, "import sys")}, tmp_path)
    assert smoke_only(sel) and any("import bindings only" in r for r in sel.smoke_reasons)


def test_a_removed_import_selects_smoke_only(repo, tmp_path) -> None:  # noqa: F811
    sel = pick(repo, {MOD: "\n".join(MOD_SRC.splitlines()[1:]) + "\n"}, tmp_path)
    assert smoke_only(sel)


def test_a_reordered_import_selects_smoke_only(repo, tmp_path) -> None:  # noqa: F811
    with_src(repo, "import os\nimport sys\n" + "\n".join(MOD_SRC.splitlines()[1:]) + "\n")
    swapped = "import sys\nimport os\n" + "\n".join(MOD_SRC.splitlines()[1:]) + "\n"
    assert smoke_only(pick(repo, {MOD: swapped}, tmp_path))


def test_a_multiline_import_gaining_a_name_selects_smoke_only(repo, tmp_path) -> None:  # noqa: F811
    rest = "\n".join(MOD_SRC.splitlines()[1:]) + "\n"
    with_src(repo, "from os import (\n    path,\n)\n" + rest)
    sel = pick(repo, {MOD: "from os import (\n    path,\n    sep,\n)\n" + rest}, tmp_path)
    assert smoke_only(sel)


def test_a_type_checking_import_selects_smoke_only(repo, tmp_path) -> None:  # noqa: F811
    rest = "\n".join(MOD_SRC.splitlines()[1:]) + "\n"
    head = "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n    from x import Y\n\n"
    with_src(repo, head + rest)
    new = head.replace("Y\n", "Y\n    from z import W\n")
    assert smoke_only(pick(repo, {MOD: new + rest}, tmp_path))


def test_a_name_bound_from_a_different_source_stays_module_level(repo, tmp_path) -> None:  # noqa: F811
    # exclusion (a): ``from a import x`` -> ``from b import x``
    with_src(repo, "from a import x\n" + MOD_SRC)
    sel = pick(repo, {MOD: "from b import x\n" + MOD_SRC}, tmp_path)
    assert names(sel) == ALL3


def test_a_removed_noqa_reexport_stays_module_level(repo, tmp_path) -> None:  # noqa: F811
    # exclusion (b): a re-export read from other files (the api.py ``httpx2`` pattern)
    with_src(repo, "import httpx2  # noqa: F401\n" + MOD_SRC)
    assert names(pick(repo, {MOD: MOD_SRC}, tmp_path)) == ALL3


def test_a_removed_import_without_noqa_is_smoke_only_control(repo, tmp_path) -> None:  # noqa: F811
    with_src(repo, "import httpx2\n" + MOD_SRC)
    assert smoke_only(pick(repo, {MOD: MOD_SRC}, tmp_path))


def test_an_import_change_in_an_init_module_stays_module_level(repo, tmp_path) -> None:  # noqa: F811
    # exclusion (c): the package's attributes are its API
    src = '"""Doc."""\n\nimport os\n\n__version__ = "1"\n'
    repo.base = repo.commit({INIT: src})
    sel = pick(
        repo, {INIT: src.replace("import os\n", "import os\nimport sys\n")}, tmp_path, **init_over()
    )
    assert names(sel) == {"test_a"}


def test_a_try_block_import_stays_module_level(repo, tmp_path) -> None:  # noqa: F811
    rest = "\n".join(MOD_SRC.splitlines()[1:]) + "\n"
    head = "try:\n    import fast\nexcept ImportError:\n    fast = None\n\n"
    with_src(repo, head + rest)
    sel = pick(repo, {MOD: (head + rest).replace("import fast\n", "import fast2\n")}, tmp_path)
    assert names(sel) == ALL3


def test_an_import_inside_a_function_resolves_to_the_function(repo, tmp_path) -> None:  # noqa: F811
    sel = pick(repo, {MOD: insert_after(MOD_SRC, 4, "    import json")}, tmp_path)
    assert names(sel) == {"test_a"}


def test_import_only_replaced_by_other_code_is_not_import_only() -> None:
    h = diff.Hunk(1, 1, 1, 1, ("os = None",), ("import os",))
    assert not imports.import_only(MOD, "import os\n", "os = None\n", h)


# -- criterion 4: run-tests.sh lane definitions ----------------------------------------------


def rt_script(
    alpha_budget: int = 100,
    beta: str = "'test_b*'",
    logic: str = ":",
    comment: str = "# lanes",
    gamma: bool = False,
    beta_arm: str = '"${beta_pat[@]}"',
) -> str:
    canon = "alpha beta" + (" gamma" if gamma else "")
    lines = [
        "#!/usr/bin/env bash",
        comment,
        f'LANE_LIST="{canon.replace(" ", "|")}"',
        f"CANON_LANES=({canon})",
        "declare -A BUDGET=(",
        f"  [alpha]={alpha_budget}",
        "  [beta]=200",
        *(["  [gamma]=300"] if gamma else []),
        ")",
        f"logic_line() {{ {logic}; }}",
        "alpha_pat=('test_a*')",
        f"beta_pat=({beta})",
        *(["gamma_pat=('test_c.py')"] if gamma else []),
        "resolve_lane() {",
        '  case "$1" in',
        '    alpha) lane_files=("${alpha_pat[@]}") ;;',
        f"    beta)  lane_files=({beta_arm}) ;;",
        *(['    gamma) lane_files=("${gamma_pat[@]}") ;;'] if gamma else []),
        "    *) return 1 ;;",
        "  esac",
        "}",
        "shopt -s nullglob",
        'resolve_lane "$2" || exit 2',
        'for p in "${lane_files[@]}"; do for f in tests/browser/$p; do echo "$f"; done; done',
        "",
    ]
    return "\n".join(lines)


RT = "scripts/run-tests.sh"


def lane_pick(repo, tmp_path, new_script: str, base_script: str | None = None):  # noqa: F811
    repo.base = repo.commit({RT: base_script or rt_script()})
    return pick(repo, {RT: new_script}, tmp_path)


def test_a_glob_added_to_a_lane_selects_the_file_that_moved(repo, tmp_path) -> None:  # noqa: F811
    sel = lane_pick(repo, tmp_path, rt_script(beta="'test_b*' 'test_c.py'"))
    assert names(sel) == {"test_c"} and not sel.full and not sel.floor_trigger


def test_a_budget_only_change_selects_nothing(repo, tmp_path) -> None:  # noqa: F811
    sel = lane_pick(repo, tmp_path, rt_script(alpha_budget=150))
    assert sel.files == {} and not sel.floor_trigger and not sel.full


def test_a_comment_only_change_selects_nothing(repo, tmp_path) -> None:  # noqa: F811
    sel = lane_pick(repo, tmp_path, rt_script(comment="# lanes, reworded"))
    assert sel.files == {} and not sel.full


def test_a_case_arm_change_selects_the_files_it_moves(repo, tmp_path) -> None:  # noqa: F811
    arm = '"${beta_pat[@]}" "${alpha_pat[@]}"'
    sel = lane_pick(repo, tmp_path, rt_script(beta_arm=arm))
    assert names(sel) == {"test_a"} and not sel.full


def test_a_new_lane_counts_as_empty_on_the_old_revision(repo, tmp_path) -> None:  # noqa: F811
    sel = lane_pick(repo, tmp_path, rt_script(gamma=True))
    assert names(sel) == {"test_c"} and not sel.full


def test_a_logic_change_outside_the_lane_definitions_is_full(repo, tmp_path) -> None:  # noqa: F811
    sel = lane_pick(repo, tmp_path, rt_script(logic="echo changed"))
    assert sel.full and "run-tests.sh" in sel.reason


def test_a_lane_that_fails_to_list_is_full(repo, tmp_path) -> None:  # noqa: F811
    sel = lane_pick(repo, tmp_path, rt_script(beta_arm='"x"; return 1'))
    assert sel.full


def test_regions_cover_the_definitions_not_the_logic() -> None:
    text = rt_script()
    lines = text.splitlines()
    spans = shell_lanes.regions(text)
    covered = {n for a, b in spans for n in range(a, b + 1)}
    assert all(
        i + 1 in covered for i, ln in enumerate(lines) if ln.startswith(("alpha_pat", "  [beta]"))
    )
    assert not any(
        i + 1 in covered for i, ln in enumerate(lines) if ln.startswith(("logic_line", "shopt"))
    )
