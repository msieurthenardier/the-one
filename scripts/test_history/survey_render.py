"""The survey's output: markdown, JSON and the one-screen summary (M40 F4 DD6). Pure: it prints
what ``survey`` computed and ranks nothing."""

from __future__ import annotations

import json

from scripts.test_history import survey as sv
from scripts.test_history import survey_displace as dis

SETTINGS = (
    "Chromium only (forced, even where the selector asks for both engines); a scratch copy of "
    "the frozen history snapshot; the per-test store pinned by its hash; the query is "
    "`strip_title` of the merge subject, ranked by doodlebug at the merge's own revision (the "
    "picker's refresh budget and time limit are the caller's `THE_ONE_GATE_PICKER_*`); each "
    "range is `<merge>^1..<merge>` with its cutoff at "
    "the merge's committer date; the base and `new_rev` are the selection's own and automatic. "
    "The store is newer than every survey base, so freshness is ignored and every mapped hit "
    "counts (DD1's stated bias: the survey usually overstates pools slightly, and can "
    "understate them where the line translation drops a changed hunk)."
)


def _n(value: float | int | None, digits: int = 0) -> str:
    if value is None:
        return "-"
    return f"{value:,.{digits}f}" if digits else f"{value:,.0f}"


def _pct(n: float | int | None, passed: int) -> str:
    return "-" if n is None or not passed else f"{100 * n / passed:.1f}%"


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    return [_row(head), _row(["---"] * len(head)), *(_row(r) for r in rows), ""]


def _short(text: str, n: int = 44) -> str:
    text = text.replace("|", "/")
    return text if len(text) <= n else text[: n - 1] + "~"


def summary_text(s: sv.Summary) -> str:
    """The rules' results, as the command prints them on stderr."""
    lines = [
        f"survey summary: passed records {s.passed_records:,}; full floor {s.full_floor} items "
        f"(Chromium); EDITED_MAX {s.edited_max} "
        f"(ranges admitted at 10/15/20: "
        f"{'/'.join(str(s.edited_table.get(e, 0)) for e in sv.EDITED_CANDIDATES)} "
        f"of {s.edited_ranges} with edits)",
    ]
    for r in sv.RESERVES:
        medians = ", ".join(f"{line}: {_n(m, 1)}" for line, m in s.narrow_medians[r].items())
        lines.append(
            f"  QUERY_RESERVE {r}: step-2 budget {s.budgets[r]}, BROAD_LINE "
            f"{s.broad_lines[r]} (median narrow tier over {s.overflow_ranges} overflowing "
            f"ranges: {medians})"
        )
    if s.query_unavailable:
        lines.append(
            f"  WARNING: the doodlebug ranking was unavailable on {s.query_unavailable} ranges"
        )
    lines.extend(f"  {line}" for line in displacement_lines(s))
    return "\n".join(lines)


def _spread(values: list[int]) -> str:
    if not values:
        return "-"
    mid = _n(sv.median([float(v) for v in values]), 1)
    return f"min {min(values)}, median {mid}, max {max(values)}"


def displacement_lines(s: sv.Summary) -> list[str]:
    """The threshold line the leg reads, the literal figure beside it, the cap-bound count, the
    picker's mode and "without vectors" over the ranked ranges, and the unranked ranges."""
    modes = ", ".join(f"{m} {n}" for m, n in sorted(s.modes.items())) or "none"
    lines = [
        dis.threshold_line(s.order_displaced, s.order_picked),
        f"displacement (literal, rank fields empty against ranked; for information): "
        f"{dis.share(s.literal_displaced, s.literal_picked)}",
        f"displacement (broad tier, order only; for information): "
        f"{dis.share(s.broad_displaced, s.broad_picked)}",
        f"ranges with a cap-bound change step: {s.cap_bound_ranges} of {s.ranked_ranges} ranked",
        f"picker mode over the ranked ranges: {modes}; without vectors per range: "
        f"{_spread(s.without_vectors)}",
    ]
    if s.unranked:
        lines.append(
            f"ranges the picker did not rank ({len(s.unranked)}; in neither sum): "
            + "; ".join(f"{commit} ({reason})" for commit, reason in s.unranked)
        )
    else:
        lines.append("ranges the picker did not rank: none")
    return lines


def _displacement_section(results: list[sv.RangeResult], s: sv.Summary) -> list[str]:
    out = ["## Displacement by the doodlebug rank (sortie 31 DD3)", ""]
    out += [
        "Function-level narrow-tier change picks (the change step, Chromium, `cap.PARAMS`). "
        "**Order only** (the figure the divert threshold reads): the picks with the ranking "
        "present but the rank key left out of the order's tail, that the ranked order no longer "
        "picks. **Literal**: the same against the rank fields empty (it also counts the query "
        "reserve's own squeeze of the change step). The query step shares the two sides only "
        "approximately.",
        "",
    ]
    out += [f"- {line}" for line in displacement_lines(s)]
    out.append("")
    rows = []
    for r in results:
        d = r.displacement
        if d is None:
            rows.append([r.rng.commit, "-", "-", "-", "-", "not ranked", "-"])
            continue
        rows.append(
            [
                r.rng.commit,
                str(r.picker.get("mode") or "-"),
                str(r.picker.get("ranked", "-")),
                str(r.picker.get("without_vectors", "-")),
                "yes" if d.cap_bound else "",
                dis.share(d.displaced, d.picked),
                dis.share(d.literal_displaced, d.literal_picked),
            ]
        )
    head = [
        "commit",
        "mode",
        "files ranked",
        "without vectors",
        "cap-bound",
        "order only",
        "literal",
    ]
    return [*out, *_table(head, rows)]


def _header(meta: dict, s: sv.Summary, command: str) -> list[str]:
    return [
        "# Survey: step 2 across the survey ranges (Mission 40, Flight 4, Leg 1b)",
        "",
        f"- **Per-test store:** `{meta['store']}`, sha256 `{meta['store_sha256']}`, "
        f"{s.passed_records:,} passed records (every percentage below is of this).",
        f"- **Ranges:** {meta['ranges']} first-parent merges, `{sv.BOTTOM}` up to `{meta['top']}`, "
        f"minus `{'`, `'.join(sv.EXCLUDED)}`; `{sv.NEVER}` is never in the set.",
        f"- **Command:** `{command}`",
        f"- **Settings:** {SETTINGS}",
        "",
    ]


def _summary_section(s: sv.Summary) -> list[str]:
    out = ["## Summary (DD6's rules, computed)", ""]
    out.append(
        f"- **Full floor:** {s.full_floor} items under Chromium (the most over ranges where "
        "the floors trigger)."
    )
    admitted = ", ".join(f"{e}: {s.edited_table.get(e, 0)}" for e in sv.EDITED_CANDIDATES)
    out.append(
        f"- **EDITED_MAX = {s.edited_max}**: ranges admitting every edited function, out of "
        f"{s.edited_ranges} ranges with edits ({admitted}); the rule wants at least 4/5."
    )
    for r in sv.RESERVES:
        out.append(
            f"- **BROAD_LINE = {s.broad_lines[r]} at QUERY_RESERVE {r}** "
            f"({_pct(s.broad_lines[r], s.passed_records)} of passed records): step-2 budget "
            f"100 - {s.full_floor} - {s.edited_max} - {r} = {s.budgets[r]} items."
        )
    out += [
        "",
        f"Median narrow-tier size over the {s.overflow_ranges} ranges that overflow under "
        "the old rule, with each line as a share of the store:",
        "",
    ]
    rows = [
        [str(line), _pct(line, s.passed_records), _n(m, 1)]
        for line, m in s.narrow_medians[sv.RESERVES[0]].items()
    ]
    out += _table(["line (store items)", "of passed records", "median narrow tier"], rows)
    out += ["### For the operator's choices", ""]
    out.append(
        "- **QUERY_RESERVE 25 against 30** (median step-2 picks over overflowing ranges with a "
        f"query, at EDITED_MAX {s.edited_max}, each reserve's own BROAD_LINE, CHANGE_PER_FILE 1): "
        f"the old rule {_n(s.old_change, 1)}; reserve 25: {_n(s.gives_up.get(25), 1)}; reserve "
        f"30: {_n(s.gives_up.get(30), 1)}."
    )
    for c, (files, share) in s.spread.items():
        out.append(
            f"- **CHANGE_PER_FILE {c}** (reserve 30): median {_n(files, 1)} distinct files "
            f"among the step-2 picks; the largest file's median share "
            f"{_n(None if share is None else 100 * share, 1)}%."
        )
    out.append("")
    return out


def _range_tables(results: list[sv.RangeResult], s: sv.Summary) -> list[str]:
    e = s.edited_max
    r_lo, r_hi = sv.RESERVES
    out = [
        "## Per range",
        "",
        "Cap-stage seconds are warm, timed around `inputs` plus the rank.",
        "",
    ]
    head = ["commit", "subject", "FULL", "s", "step 2 f/F", "overflow"] + [
        f"narrow@{line} ({_pct(line, s.passed_records)})" for line in sv.LINES
    ]
    rows = [
        [
            r.rng.commit,
            _short(r.rng.subject),
            "yes" if r.full else "",
            _n(r.seconds, 1),
            f"{r.f_candidates}/{r.file_candidates}",
            "yes" if r.overflow else "",
            *(_n(r.narrow.get(line)) for line in sv.LINES),
        ]
        for r in results
    ]
    out += _table(head, rows)
    out += [
        "### Edited functions and the reserve",
        "",
        f"Change and query picks at EDITED_MAX {e}, each reserve's BROAD_LINE, "
        "CHANGE_PER_FILE 1. `old` is the old rule (no query / with the query).",
        "",
    ]
    head = [
        "commit",
        "edited fn",
        "edited items",
        "admitted by",
        "change old",
        "change R25",
        "change R30",
        "3b R25",
        "3b R30",
    ]
    rows = []
    for r in results:
        c25 = r.grid[e, r_lo, s.broad_lines[r_lo], 1]
        c30 = r.grid[e, r_hi, s.broad_lines[r_hi], 1]
        rows.append(
            [
                r.rng.commit,
                str(r.edited_functions),
                str(r.edited_items),
                _n(r.admitted_by()) if r.edited_functions else "-",
                str(r.old_no_query.change),
                str(c25.change),
                str(c30.change),
                str(c25.query),
                str(c30.query),
            ]
        )
    out += _table(head, rows)
    out += [
        "### Areas, specificity and spread",
        "",
        f"Areas run at each line (of the 13), at EDITED_MAX {e}, reserve 30, CHANGE_PER_FILE "
        "1; the median narrowest breadth of the picked step-2 items (old rule with the query "
        "/ new rule, reserve 30); the distinct files and the largest file's share of the "
        "step-2 picks at CHANGE_PER_FILE 1 and 2.",
        "",
    ]
    head = [
        "commit",
        *(f"areas@{line}" for line in sv.LINES),
        "all-areas",
        "narrowest old",
        "narrowest new",
        "files C1",
        "share C1",
        "files C2",
        "share C2",
    ]
    rows = []
    for r in results:
        line30 = s.broad_lines[r_hi]
        cells = {line: r.grid[e, r_hi, line, 1] for line in sv.LINES}
        c1, c2 = r.grid[e, r_hi, line30, 1], r.grid[e, r_hi, line30, 2]
        rows.append(
            [
                r.rng.commit,
                *(
                    (f"{cells[line].areas_run}/{cells[line].areas_total}" if r.run_floors else "-")
                    for line in sv.LINES
                ),
                r.all_areas or "",
                _n(r.old_no_query.median_narrowest, 1),
                _n(c1.median_narrowest, 1),
                str(c1.files),
                _n(None if c1.top_share is None else 100 * c1.top_share)
                + ("%" if c1.top_share else ""),
                str(c2.files),
                _n(None if c2.top_share is None else 100 * c2.top_share)
                + ("%" if c2.top_share else ""),
            ]
        )
    out += _table(head, rows)
    out += ["### Top 5 changed units by breadth (store items)", ""]
    for r in results:
        units = "; ".join(f"{_short(label, 60)} ({level}) {n:,}" for label, level, n in r.units)
        err = f" [resolver error: {r.hits_error}]" if r.hits_error else ""
        out.append(f"- `{r.rng.commit}`: {units or 'none'}{err}")
    out.append("")
    return out


def _samples(samples: list[sv.Sample]) -> list[str]:
    out = ["## Samples", ""]
    for smp in samples:
        out.append(f"### {smp.label}")
        out.append("")
        if not smp.commit:
            out += ["none", ""]
            continue
        e, r, line, c = smp.params or (0, 0, 0, 0)
        out.append(
            f"`{smp.commit}` {smp.subject}; params EDITED_MAX {e}, QUERY_RESERVE {r}, "
            f"BROAD_LINE {line}, CHANGE_PER_FILE {c}"
        )
        out += ["", f"- `{smp.left_out or 'left out: nothing'}`"]
        out.append("- area reasons: " + (", ".join(f"`{x}`" for x in smp.area_reasons) or "none"))
        out += ["", "```"]
        out.extend(f"{step} {reason} {item}" for step, reason, item in smp.picks)
        out += ["```", ""]
    return out


def markdown(
    results: list[sv.RangeResult],
    summary: sv.Summary,
    samples: list[sv.Sample],
    meta: dict,
    command: str = "python -m scripts.test_history survey",
) -> str:
    slow = [r for r in results if r.seconds > sv.DIVERT_SECONDS]
    out = _header(meta, summary, command)
    out += _summary_section(summary)
    out += _displacement_section(results, summary)
    out += ["## Timing", ""]
    out.append(
        "Over 15 s warm: "
        + (", ".join(f"{r.rng.commit} {r.seconds:.1f}s" for r in slow) or "none")
        + f". Slowest {max((r.seconds for r in results), default=0):.1f}s; median "
        f"{_n(sv.median([r.seconds for r in results]), 1)}s."
    )
    out.append("")
    out += _range_tables(results, summary)
    out += _samples(samples)
    return "\n".join(out) + "\n"


def checks_text(checks: list[sv.Check], ranges: int, digest: str) -> str:
    """The blind checks (DD9): one PASS or FAIL line each, then the numbers it used."""
    out = [f"survey --checks: {ranges} ranges; per-test store sha256 {digest}", ""]
    for n, check in enumerate(checks, 1):
        verdict = "NO RANGES" if check.passed is None else ("PASS" if check.passed else "FAIL")
        out.append(f"{n}. {check.name}: {verdict}")
        out.extend(f"   {line}" for line in check.lines)
    return "\n".join(out) + "\n"


def as_json(
    results: list[sv.RangeResult], summary: sv.Summary, samples: list[sv.Sample], meta: dict
) -> str:
    return json.dumps(
        {
            "meta": meta,
            "summary": sv.to_json_dict(summary),
            "ranges": [sv.to_json_dict(r) for r in results],
            "samples": sv.to_json_dict(samples),
        },
        indent=2,
    )
