# Squawk 0538: The gate docs do not say an uncomputable change has no edited step

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-22
**Completed**: —

## Report
When the gate cannot compute the change, `scripts/gate/stage.py` runs the floor in both engines and the ranked step (with a query), and no edited step: there is no list of changed files to find edited tests in. `the_one/agents.md` "Gate selection (sortie 32)" says when the floor and the engines apply to that case, but not that the edited step is skipped. Found by sortie 32's docs pass (flight log, pass C-1) and its debrief.

## Evidence
- `scripts/gate/stage.py:261`: `if not not_computable:` guards the edited step in `run()`.
- `the_one/agents.md` "Gate selection (sortie 32)", items 1 and 2 and the "Engines" bullet.

## Corrective Action
*(written at completion)*
Suggested: one clause in the "Gate selection (sortie 32)" section's edited-tests item.

## Verification
The section states it; `tests/test_test_history_catalog.py` and the other doc-pin tests pass.

## Sign-Off
*(written at completion)*
