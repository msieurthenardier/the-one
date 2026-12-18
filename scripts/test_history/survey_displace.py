"""The survey's displacement figures (sortie 31 DD3): how many function-level narrow-tier change
picks doodlebug's file rank takes away from the order the measured evidence alone would give.

Two figures for one range, both over the function-level narrow-tier items (``Step2.level == "f"``,
``tier == 0``) the change step picks:

- **order only** (the divert figure): the picks with the ranking present but DD3's rank key left
  out of ``step2_order``'s tail (``use_rank=False``), that the full ranked order no longer picks.
  The reserve, the query step and the in-file step are the same on both sides, so the figure
  isolates the order. The two sides share the query step only approximately (the query step skips
  what the change step took).
- **literal** (for information): DD3's own wording, the rank fields empty against the ranked
  order. With no ranking the query reserve is also 0, so this figure includes the reserve's own
  squeeze of the change step, which today's gate already has with any query.

The divert threshold reads the order-only figure, summed over the ranges the picker ranked. Pure:
it ranks hand-built or surveyed ``Inputs`` and starts no process."""

from __future__ import annotations

from dataclasses import dataclass, replace

from scripts.test_history import cap, cap_rule

DIVERT_ONE_IN = 10  # more than one in ten, summed over the ranked ranges, stops the leg


@dataclass
class Displacement:
    picked: int = 0  # function-level narrow-tier change picks, the rank key left out (denominator)
    displaced: int = 0  # of those, not picked with the key in (the divert figure)
    literal_picked: int = 0  # the same, with the rank fields empty (DD3's literal wording)
    literal_displaced: int = 0
    cap_bound: bool = False  # the ranked change step left a candidate unpicked
    broad_picked: int = 0  # broad-tier change picks, the rank key left out (information only)
    broad_displaced: int = 0  # of those, not picked with the key in


def broad_picks(ranked: cap_rule.Ranked) -> set[str]:
    """The broad-tier items the change step picked (the tier the rank key leads)."""
    broad = {s.item for s in ranked.step2 if s.tier == 1}
    return {p.item for p in ranked.picks if p.step == cap.STEP_CHANGE and p.item in broad}


def narrow_function_picks(ranked: cap_rule.Ranked) -> set[str]:
    """The function-level narrow-tier items the change step picked."""
    narrow = {s.item for s in ranked.step2 if s.level == "f" and s.tier == 0}
    return {p.item for p in ranked.picks if p.step == cap.STEP_CHANGE and p.item in narrow}


def displacement(inp: cap.Inputs, params: cap_rule.Params | None = None) -> Displacement:
    """Both figures for one range whose picker ranked (``inp.file_rank`` set)."""
    params = params or cap.PARAMS
    ranked = cap_rule.rank(inp, params, [])
    without_key = cap_rule.rank(inp, params, [], use_rank=False)
    bare = cap_rule.rank(replace(inp, file_rank={}, passage_function={}), params, [])
    new = narrow_function_picks(ranked)
    order_only = narrow_function_picks(without_key)
    literal = narrow_function_picks(bare)
    taken = {p.item for p in ranked.picks}
    broad_out = broad_picks(without_key)
    return Displacement(
        broad_picked=len(broad_out),
        broad_displaced=len(broad_out - broad_picks(ranked)),
        picked=len(order_only),
        displaced=len(order_only - new),
        literal_picked=len(literal),
        literal_displaced=len(literal - new),
        cap_bound=any(s.item not in taken for s in ranked.step2),
    )


def share(displaced: int, picked: int) -> str:
    """``N of M (P%)``."""
    pct = f"{100 * displaced / picked:.1f}%" if picked else "-"
    return f"{displaced} of {picked} ({pct})"


def diverts(displaced: int, picked: int) -> bool:
    """More than one in ten (exact: no float)."""
    return displaced * DIVERT_ONE_IN > picked


def threshold_line(displaced: int, picked: int) -> str:
    """The order-only total and the verdict the leg reads."""
    verdict = "over 10%: DIVERT" if diverts(displaced, picked) else "at or under 10%: ok"
    return f"displacement (order only): {share(displaced, picked)} - {verdict}"
