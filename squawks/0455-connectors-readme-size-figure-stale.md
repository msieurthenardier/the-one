# Squawk 0455: The connectors README size figure is stale (says 2,970 of 3,000; actual 4,073)

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
`the_one/connectors/README.md` "Size budget" says the subsystem is at 2,970 of its 3,000-line cap. Running the README's own command now gives 4,073. It gave 3,736 at the sortie 23 base commit `1aeec56d`, so the cap was already exceeded before that flight, and sortie 23 added 337 lines. No test enforces it. The next connector flight will plan against a wrong figure.

This squawk corrects the figure and records the history. **Whether to raise the cap or retire it is an operator/ATC ruling** (sortie 23 debrief, Action Items). Make that ruling before this squawk is completed, and write it into the same README paragraph.

## Evidence
- `the_one/connectors/README.md` "Size budget" — "Figure at the time of writing: **2,970 / 3,000**".
- `find the_one/connectors -name '*.py' | xargs cat the_one/tools/connector_*.py | wc -l` → 4073 (3736 at `1aeec56d`).

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:
