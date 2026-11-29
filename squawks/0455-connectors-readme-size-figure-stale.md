# Squawk 0455: The connectors README size figure is stale (says 2,970 of 3,000; actual 4,073)

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
`the_one/connectors/README.md` "Size budget" says the subsystem is at 2,970 of its 3,000-line cap. Running the README's own command now gives 4,073. It gave 3,736 at the sortie 23 base commit `1aeec56d`, so the cap was already exceeded before that flight, and sortie 23 added 337 lines. No test enforces it. The next connector flight will plan against a wrong figure.

This squawk corrects the figure and records the history. **Whether to raise the cap or retire it is an operator/ATC ruling** (sortie 23 debrief, Action Items). Make that ruling before this squawk is completed, and write it into the same README paragraph.

## Evidence
- `the_one/connectors/README.md` "Size budget" — "Figure at the time of writing: **2,970 / 3,000**".
- `find the_one/connectors -name '*.py' | xargs cat the_one/tools/connector_*.py | wc -l` → 4073 (3736 at `1aeec56d`).

## Corrective Action
Ruling (ATC, operator authority, 2026-11-29): raise the cap to a figure with headroom; the Flight Director set **4,500 Python lines**. Rewrote the "Size budget" paragraph of `the_one/connectors/README.md`: new cap, the history (3,736 at `1aeec56d`, 4,073 after sortie 23), the current figure 4,100 (package 3,656 + tools 444), and the rule that a new platform still needs a trim-or-raise decision before it is planned. The cap stays a planning check; no enforcement test was added. `the_one/agents.md` does not restate the cap or figure (grep for `3,000` and `2,970` found nothing).

## Verification
- `find the_one/connectors -name '*.py' | xargs cat the_one/tools/connector_*.py | wc -l` gave 4100 (package alone 3656, tools alone 444), measured from the repo root after the group 3 changes.
- `grep -n "3,000\|2,970" the_one/agents.md CLAUDE.md`: no connector-cap restatement to update.
- `THE_ONE_TEST_NETNS=1 make test-unit`: 12573 passed, 15 skipped.

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet), one batch review of the 2026-11-29 turnaround (0449-0458). Re-ran the README's command: 4,100 lines, matching the figure (package 3,656 + tools 444).

**Source of the cap ruling** (asked for by the Reviewer):
- ATC, acting with the operator's authority (CLAUDE.md, "ATC has the operator's authority"), ruled on 2026-11-29, after PR #406 merged, to raise the cap to a figure with headroom over the actual size.
- The Flight Director set that figure at 4,500.
- The ruling is recorded in the sortie 23 debrief's Action Items (`sorties/23-connectors-per-agent/flight-debrief.md`).
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
