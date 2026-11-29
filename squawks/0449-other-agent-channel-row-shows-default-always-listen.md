# Squawk 0449: Another agent's channel row shows the default Always listen, not that agent's value

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
In the agent Connectors section, a channel row owned by another agent always shows Always listen as checked, even when that agent stored it as off. The checkbox is disabled, so it misleads rather than misacts. Seen in the sortie 23 fake-platforms behavior run: at step 18, before the click, writer's `#general` showed checked on the editor agent's page while writer's stored value was `false`. Expected: an other-owned row shows the stored `always_listen`. Only unowned rows and a staged Take over show the switch-on default `true` (DD2: a moved channel resets to checked).

## Evidence
- `the_one/interfaces/web/static/js/areas/studio/agent-connectors.js:79` — `always: baseOn ? row.always_listen !== false : true` (`baseOn` is false for an other-owned row, so it takes the default).
- `tests/behavior/connectors-per-agent-fake-platforms/runs/2026-11-29-08-52-37.md` — Orchestrator Notes, UI observations.
- Verify with one `connectors`-lane browser test: seed another agent's channel with `always_listen` false and assert the disabled checkbox is unchecked.

## Corrective Action
`effective()` in `agent-connectors.js` now reads the stored `always_listen` for any owned row (this agent's or another's) and uses the default `true` only for an unowned row; a staged Take over still carries `always: true` (DD2). Confined to the one expression the report cited. `docs/ui-control-inventory.md` (Group tile row) now states what an other-owned row shows.

## Verification
- New `test_another_agents_channel_row_shows_that_agents_stored_always_listen` (editor's `ops` set to `always_listen` false via the connectors PUT; disabled checkbox unchecked, checked while Take over is staged, unchecked after Undo).
- `run-tests.sh -m browser tests/browser/test_flow_connectors_agent_section.py -k ...`: 4 passed. Lane `connectors`: 41 passed. Guards (`test_ui_guards`, `test_token_definitions`, `test_design_tokens_a11y`): 396 passed. `make test-unit`: 12545 passed, 15 skipped.
- Falsified: yes (fix reverted by editing, the test failed; fix restored).

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet) and Accessibility Reviewer agent (Sonnet), one batch review of the 2026-11-29 turnaround (0449-0458). Both confirmed on pass 1. Their non-blocking notes on 0451, 0456 and 0457 were fixed in one fix pass, and pass 2 (Reviewer) re-confirmed how 0449, 0450 and 0451 work together.
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
