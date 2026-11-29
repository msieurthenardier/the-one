# Squawk 0456: Taking over through the add box announces on two live regions with different messages

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
On an agent's Connectors section, picking a channel in the add box that another agent owns stages a Take over. A screen reader then hears two different polite announcements at once. One comes from the add box's status ("Take over of X staged; save to apply"). The other comes from the row's take-over note (`role=status`). Expected: one announcement per action. The sortie 23 accessibility reviewer flagged this and accepted it as non-blocking.

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/agent-connectors.js:438` — the add-box message. Also `:255`, `className: 'agent-connector-take-note', role: 'status'`.
- `sorties/23-connectors-per-agent/flight-log.md` — flight review, "Accepted non-blocking".

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:
