"""The capped gate's new ranking rule, pure and parameterized (M40 F4 DD3, DD4, DD5, DD7).

``cap.run`` ranks with this rule under ``cap.PARAMS``; ``cap.rank(inp)`` with no params is Flight
3's legacy rule. ``rank(inp, params)`` works over the same ``cap.Inputs`` (plus the breadth
fields the resolver carries), with nothing global and nothing read but *inp* and *params*, so
the survey can re-rank one ``Inputs`` under many parameter sets.

The order (``RULE_STEPS``): floors, edited, change, in-file, query, score.

1. **floors**: the area entries whose floor test is *reached* (a store item with a breadth at or
   below ``broad_line``), or all of them when ``Inputs.all_areas`` says the gate cannot tell;
   the security entries always (DD7).
2. **edited**: the functions a changed test file edits, up to ``edited_max`` items (DD4).
3. **change**: step 2, ordered by specificity (``step2_order``, DD3), up to what the reserve
   leaves.
4. **in-file** (3a) and **query** (3b): the query's reserved slots are filled in the forward
   pass, then what is left goes back to step 2, then 3a, then 3b (DD5).
5. **score**, FULL only.

``cap`` constants (``INFILE_PER_FILE``, ``QUERY_MAX_ITEMS``) are read from
the ``cap`` module at call time, never copied, so a test or a later tuning moves both rules.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import NamedTuple

from scripts.test_history import cap, cap_quota, cap_types, classify
from scripts.test_map import testfiles

# ``cap`` imports this module at its top, so nothing here reads ``cap`` at import time: the shared
# types come from ``cap_types``; the tunables and helpers are read from ``cap`` at call time.
Params = cap_types.Params  # canonical in ``cap_types``; re-exported here
STEP_EDITED = cap_types.STEP_EDITED
RULE_STEPS = cap_types.STEPS
EDITED = "edited:"
INF = float("inf")
_LEVEL_RANK = {"f": 0, "F": 1}


class Step2(NamedTuple):
    item: str
    level: str  # "f" or "F"
    hits: int  # at the item's own level
    tier: int  # 0 narrow, 1 broad
    narrowest: float  # least breadth, INF when unknown
    narrow_hits: int  # breadths at or below the line, over both levels


@dataclass
class Ranked:
    picks: list[cap.Pick] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)  # by RULE_STEPS, items
    # step -> items the step could have taken ("area": entries not run); see ``picked``
    candidates: dict[str, int] = field(default_factory=dict)
    # step -> items it picked, a leftover edited function (picked as ``in-file:edited``) counted
    # as edited; "area": entries run
    picked: dict[str, int] = field(default_factory=dict)
    reserve: int = 0
    free: int = 0  # slots after the floors
    areas_run: int = 0
    areas_total: int = 0
    step2: list[Step2] = field(default_factory=list)  # step 2's whole order


def _breadths(inp: cap.Inputs, item: str) -> list[int]:
    return inp.breadths.get(item) or []


def step2_order(inp: cap.Inputs, params: Params, *, use_rank: bool = True) -> list[Step2]:
    """Step 2's whole order under *params* (DD3): (tier, level, pass, *tail), narrow tier before
    broad, ``f`` before ``F`` in a tier, a pass being ``ceil(k / change_per_file)`` for the k-th
    item of a (tier, level, file) group under the tail key. An item with no breadths (an upstream
    defect) is broad.

    The tail is ``(rank, narrowest, -narrow hits, -hits, -score, -churn, seconds, id)`` in the
    broad tier and ``(narrowest, rank, ...)`` in the narrow tier (sortie 31 DD3), the rank being
    the item's file's doodlebug rank (infinity when unranked, so with no ranking the tail is the
    old one). The rank is the same for every item of a group, so passes do not change. *use_rank*
    ``False`` leaves the rank out (the survey's order-only measure; the gate never passes it)."""
    line = params.broad_line
    candidates = {i for items in inp.functions.values() for i in items}
    fn = {i: n for i, n in inp.function_hits.items() if i in candidates}
    fl = {i: n for i, n in inp.file_hits.items() if i in candidates and i not in fn}
    rows: list[tuple[Step2, tuple]] = []
    for level, mark in ((fn, "f"), (fl, "F")):
        for item, hits in level.items():
            base = classify.base_of(item)
            widths = _breadths(inp, item)
            narrowest = min(widths) if widths else INF
            narrow_hits = sum(1 for b in widths if b <= line)
            tier = 0 if narrowest <= line else 1
            rest = (
                -narrow_hits,
                -hits,
                -inp.scores.get(base, 0),
                -inp.churn.get(base, 0),
                inp.seconds.get(item, inp.default_seconds),
                item,
            )
            rank = cap_quota.rank_of(inp, classify.file_of(item)) if use_rank else INF
            tail = (narrowest, rank, *rest) if tier == 0 else (rank, narrowest, *rest)
            rows.append((Step2(item, mark, hits, tier, narrowest, narrow_hits), tail))
    groups: dict[tuple, list[tuple[Step2, tuple]]] = {}
    for row in rows:
        s = row[0]
        groups.setdefault((s.tier, s.level, classify.file_of(s.item)), []).append(row)
    keyed: list[tuple[tuple, Step2]] = []
    for group in groups.values():
        group.sort(key=lambda r: r[1])
        for k, (s, tail) in enumerate(group, 1):
            passes = math.ceil(k / max(params.change_per_file, 1))
            keyed.append(((s.tier, _LEVEL_RANK[s.level], passes, *tail), s))
    keyed.sort(key=lambda t: t[0])
    return [s for _key, s in keyed]


def _reached(inp: cap.Inputs, name: str, line: int) -> bool:
    return any(inp.reached.get(f, INF) <= line for f in inp.area_functions.get(name, ()))


def _floor_picks(inp: cap.Inputs, fill: cap._Filler, params: Params) -> set[str]:
    """Floors in ``inp.floors`` order, the area entries filtered by DD7. Returns the distinct
    area names that ran."""
    ran: set[str] = set()
    if not inp.run_floors:
        return ran
    for kind, name, items in inp.floors:
        if kind != "area":
            fill.add(cap.STEP_FLOOR, cap.FLOOR_SECURITY + name, items)
            continue
        why = inp.all_areas
        if not why and not _reached(inp, name, params.broad_line):
            continue
        reason = f"{cap.FLOOR_AREA}{name}" + (f":{why}" if why else "")
        if fill.add(cap.STEP_FLOOR, reason, items) or all(i in fill.seen for i in items):
            ran.add(name)
    return ran


def _edited_picks(inp: cap.Inputs, fill: cap._Filler, params: Params) -> None:
    """The functions a changed test file edits, right after the floors (DD4); none on FULL."""
    if inp.by_score:
        return
    for function in inp.edited:
        if function in inp.functions and cap._unpicked(inp, fill, function):
            items = testfiles.floor_items(inp.functions[function], None)
            fill.add(
                STEP_EDITED,
                f"{EDITED}{classify.file_of(function)}",
                items,
                limit=params.edited_max,
            )


def _reason(inp: cap.Inputs, s: Step2) -> str:
    base = classify.base_of(s.item)
    narrowest = "-" if s.narrowest == INF else str(int(s.narrowest))
    tier = "n" if s.tier == 0 else "b"
    return f"{cap.CHANGE}{inp.scores.get(base, 0)}/{s.hits}{s.level}/{tier}{narrowest}"


def _change_picks(
    inp: cap.Inputs, fill: cap._Filler, order: list[Step2], start: int, stop: int | None
) -> int:
    """Pick from *order* one item at a time, from index *start*, until the step holds *stop*
    items (``None``: no limit) or the cap is full. Returns the index to continue from."""
    k = start
    while k < len(order) and not fill.full:
        if stop is not None and fill.counts[cap.STEP_CHANGE] >= stop:
            break
        s = order[k]
        k += 1
        fill.add(cap.STEP_CHANGE, _reason(inp, s), [s.item])
    return k


def _candidates(inp: cap.Inputs, order: list[Step2], total: int, ran: int) -> dict[str, int]:
    edited = {f for f in inp.edited if f in inp.functions} if not inp.by_score else set()

    def cost(function: str) -> int:
        return len(testfiles.floor_items(inp.functions[function], None))

    picked_files = set(inp.files)
    infile = [f for f in inp.functions if classify.file_of(f) in picked_files and f not in edited]
    return {
        cap.STEP_CHANGE: len(order),
        STEP_EDITED: sum(cost(f) for f in edited),
        cap.STEP_INFILE: sum(cost(f) for f in infile),
        "area": max(0, total - ran),
    }


def rank(
    inp: cap.Inputs,
    params: Params,
    warnings: list[str] | None = None,
    *,
    use_rank: bool = True,
) -> Ranked:
    """The picks under *params* (DD3-DD5, DD7); a group skipped for want of slots is appended
    to *warnings*. With ``inp.file_rank`` set the query slots and the in-file step follow the
    doodlebug ranking (``cap_quota``, Rule B); with none they are the legacy ``cap`` functions,
    exactly as before. *use_rank* ``False`` leaves the rank out of ``step2_order``'s tail only
    (the survey's order-only measure)."""
    fill = cap._Filler(inp.cap, RULE_STEPS)
    ran = _floor_picks(inp, fill, params)
    free = fill.cap - len(fill.picks)
    _edited_picks(inp, fill, params)
    edited = fill.counts[STEP_EDITED]
    reserve = 0
    if inp.file_rank and inp.triggered:
        reserve = max(0, min(params.query_reserve, free - edited))
    order = step2_order(inp, params, use_rank=use_rank)
    ledger = cap_quota.Ledger(inp, order) if inp.file_rank and inp.triggered else None
    cursor = _change_picks(inp, fill, order, 0, free - edited - reserve)
    if reserve > 0 and ledger is not None:
        ledger.run(fill, min(reserve, cap.QUERY_MAX_ITEMS))
    _change_picks(inp, fill, order, cursor, None)  # the give-back: step 2, then 3a, then 3b
    if inp.file_rank:
        cap_quota.infile_picks(inp, fill)
    else:
        cap._infile_picks(inp, fill)
    if ledger is not None:
        ledger.run(fill, cap.QUERY_MAX_ITEMS)
    cap._score_picks(inp, fill)
    if warnings is not None:
        warnings.extend(fill.skipped)
    picks = sorted(fill.picks, key=lambda p: RULE_STEPS.index(p.step))  # stable
    total = len(inp.area_names)
    leftover = sum(1 for p in picks if p.reason == f"{cap.IN_FILE}edited")
    picked = dict(fill.counts)
    picked[STEP_EDITED] += leftover
    picked[cap.STEP_INFILE] -= leftover
    picked["area"] = len(ran)
    return Ranked(
        picks=picks,
        counts=fill.counts,
        candidates=_candidates(inp, order, total, len(ran)),
        picked=picked,
        reserve=reserve,
        free=free,
        areas_run=len(ran),
        areas_total=total,
        step2=order,
    )
