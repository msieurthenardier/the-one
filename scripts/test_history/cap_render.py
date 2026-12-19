"""Output of a capped selection: the capped file, ``--explain`` and ``--json`` (M40 F3 DD11, DD12).

The capped file (UTF-8, ``run-tests.sh --parallel N --select FILE`` reads it; its first line is
``# capped``)::

    # capped
    # engines: chromium            (the gate engines, a comma list)
    # cap: <N>                     (the cap the stage ran under)
    # query: <the sanitized query, or empty>
    # candidates: change=M in-file=M edited=M area=N/T   (only when the rule ranked)
    # full: <reason>               (only when the selector said FULL)
    # child 1
    <item id>                      (one per line, verbatim: brackets and spaces included)
    # child 2
    ...
    # child 3

It never holds a ``FULL`` line: a FULL selection is capped and its reason is a ``#`` line.
"""

from __future__ import annotations

import json

from scripts.test_history import cap_quota
from scripts.test_history.cap import CHILDREN, STEPS, Capped


def capped_text(capped: Capped) -> str:
    lines = [
        "# capped",
        f"# engines: {','.join(capped.engines)}",
        f"# cap: {capped.cap}",
        f"# query: {capped.query}",
    ]
    counts = candidate_counts(capped.ranked)
    if counts:
        lines.append(
            f"# candidates: change={counts['change']} in-file={counts['in-file']} "
            f"edited={counts['edited']} area={counts['area']}/{counts['area_total']}"
        )
    if capped.full:
        lines.append(f"# full: {capped.full_reason}")
    for n in range(CHILDREN):
        lines.append(f"# child {n + 1}")
        lines.extend(capped.children[n] if n < len(capped.children) else [])
    return "\n".join(lines) + "\n"


def candidate_counts(ranked) -> dict[str, int] | None:
    """What each step could have taken (M40 F4 DD8), in items; ``area`` is the areas run (the
    ranked ``candidates["area"]`` is the entries NOT run, a different count) of ``area_total``.
    ``None`` when the stage did not rank."""
    if ranked is None:
        return None
    cand = ranked.candidates
    return {
        "change": cand.get("change", 0),
        "in-file": cand.get("in-file", 0),
        "edited": cand.get("edited", 0),
        "area": ranked.areas_run,
        "area_total": ranked.areas_total,
    }


def left_out_line(ranked) -> str | None:  # ranked: a ``cap_rule.Ranked``
    """What the new rule left out (M40 F4 DD8), for the steps whose candidates exceeded their
    picks, in items: ``left out: change 2,170 of 2,244, edited 78 of 98, query short: 12 of
    reserve 30, area floor 6 of 13 not reached``. The query has no "of M" (the ranking covers
    every function) and prints only on a shortfall against its reserve (``<``: the give-back
    can raise it above). ``None`` when nothing was left out."""
    parts: list[str] = []
    for step in ("change", "edited", "in-file"):
        cand, got = ranked.candidates.get(step, 0), ranked.picked.get(step, 0)
        if cand > got:
            parts.append(f"{step} {cand - got:,} of {cand:,}")
    if ranked.counts.get("query", 0) < ranked.reserve:
        parts.append(f"query short: {ranked.counts.get('query', 0)} of reserve {ranked.reserve}")
    missed = ranked.areas_total - ranked.areas_run
    if missed > 0:
        parts.append(f"area floor {missed} of {ranked.areas_total} not reached")
    return "left out: " + ", ".join(parts) if parts else None


def picker_object(capped: Capped) -> dict:
    """The ``picker`` object of ``--json``: the same keys whether or not doodlebug ranked; the
    quota sequence in use (DD2) is in it when a ranking exists."""
    info = dict(capped.picker)
    ranked = info.get("name") != "none"
    info["quota"] = cap_quota.quota_list(tuple(capped.engines)) if ranked else []
    return info


def picker_line(capped: Capped) -> str:
    """``picker: doodlebug 0.2.0 (fused), 261 files ranked, 5 without vectors`` or
    ``picker: none (<reason>)``: the words the gate prints after ``standard gate: ``."""
    info = capped.picker
    if info.get("name") == "none":
        return f"picker: none ({info.get('reason', '')})"
    return (
        f"picker: {info['name']} {info['version']} ({info['mode']}), "
        f"{info['ranked']} files ranked, {info['without_vectors']} without vectors"
    )


def summary(capped: Capped) -> list[str]:
    """The lines ``--explain`` prints after the selection's own header."""
    counts = ", ".join(f"{step} {capped.counts.get(step, 0)}" for step in STEPS)
    out = [
        f"cap: {len(capped.picks)} item(s) of at most {capped.cap}  ({counts})",
        f"gate engines: {','.join(capped.engines)}",
        f"query: {capped.query}" if capped.query else "query: (none)",
        picker_line(capped),
        *(
            [f"query quota: {cap_quota.quota_text(tuple(capped.engines))}"]
            if capped.picker.get("name") != "none"
            else []
        ),
        f"measured hits: {capped.step2_functions} function-level, {capped.step2_files} "
        f"file-level; resolver fallback lines {capped.fallback_lines}, "
        f"added files {len(capped.added)}",
        f"cap stage time: {capped.seconds:.1f}s",
    ]
    left_out = left_out_line(capped.ranked) if capped.ranked is not None else None
    if left_out:
        out.insert(1, left_out)
    out.extend(f"warning: {w}" for w in capped.warnings)
    return out


def explain(selection_explain: str, capped: Capped) -> str:
    out = [selection_explain.rstrip("\n"), *summary(capped)]
    by_item = {p.item: p for p in capped.picks}
    for n, group in enumerate(capped.children):
        seconds = capped.child_seconds[n] if n < len(capped.child_seconds) else 0.0
        out.append(f"child {n + 1}: {len(group)} item(s), ~{seconds:.0f}s")
        out.extend(f"  {by_item[i].step} {by_item[i].reason} {i}" for i in group)
    return "\n".join(out) + "\n"


def as_json(capped: Capped, selection: dict) -> str:
    ranked = capped.ranked
    return json.dumps(
        {
            "selection": selection,
            "cap": capped.cap,
            "engines": capped.engines,
            "query": capped.query,
            "picker": picker_object(capped),
            "full": capped.full,
            "full_reason": capped.full_reason,
            "full_kind": capped.full_kind,
            "counts": capped.counts,
            "left_out": left_out_line(ranked) if ranked is not None else None,
            "candidates": candidate_counts(ranked),
            "reserve": ranked.reserve if ranked is not None else None,
            "warnings": capped.warnings,
            "seconds": capped.seconds,
            "step2": [{"item": i, "level": m, "hits": n} for i, m, n in capped.step2],
            "step2_functions": capped.step2_functions,
            "step2_files": capped.step2_files,
            "fallback_lines": capped.fallback_lines,
            "fallback_paths": capped.fallback_paths,
            "added": capped.added,
            "picks": [{"item": p.item, "step": p.step, "reason": p.reason} for p in capped.picks],
            "children": [
                {"items": g, "est_seconds": capped.child_seconds[n]}
                for n, g in enumerate(capped.children)
            ],
        },
        indent=2,
    )
