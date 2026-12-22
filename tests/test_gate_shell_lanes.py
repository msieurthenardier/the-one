"""The lane-definition regions of ``scripts/run-tests.sh`` (``scripts/gate/shell_lanes.py``).

Moved from the retired selector's tuning tests (sortie 32): ``regions`` marks the lane
definitions, which the runner's own tests use to keep the history and doodlebug hooks outside
them. A throwaway script stands in for the real one.
"""

from __future__ import annotations

from scripts.gate import shell_lanes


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


def test_regions_cover_the_definitions_not_the_logic() -> None:
    text = rt_script()
    lines = text.splitlines()
    spans = shell_lanes.regions(text)
    covered = {n for a, b in spans for n in range(a, b + 1)}
    assert all(
        i + 1 in covered
        for i, ln in enumerate(lines)
        if ln.startswith(("alpha_pat", "  [beta]", "CANON_LANES", "LANE_LIST", "    beta)"))
    )
    assert not any(
        i + 1 in covered for i, ln in enumerate(lines) if ln.startswith(("logic_line", "shopt"))
    )


def test_a_script_without_lane_definitions_has_no_regions() -> None:
    assert shell_lanes.regions("#!/usr/bin/env bash\necho hi\n") == []
