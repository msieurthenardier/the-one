# Squawk 0449: Another agent's channel row shows the default Always listen, not that agent's value

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
In the agent Connectors section, a channel row owned by another agent always shows Always listen as checked, even when that agent stored it as off. The checkbox is disabled, so it misleads rather than misacts. Seen in the sortie 23 fake-platforms behavior run: at step 18, before the click, writer's `#general` showed checked on the editor agent's page while writer's stored value was `false`. Expected: an other-owned row shows the stored `always_listen`. Only unowned rows and a staged Take over show the switch-on default `true` (DD2: a moved channel resets to checked).

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/agent-connectors.js:79` — `always: baseOn ? row.always_listen !== false : true` (`baseOn` is false for an other-owned row, so it takes the default).
- `tests/behavior/connectors-per-agent-fake-platforms/runs/2026-11-29-08-52-37.md` — Orchestrator Notes, UI observations.
- Verify with one `connectors`-lane browser test: seed another agent's channel with `always_listen` false and assert the disabled checkbox is unchecked.

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:
