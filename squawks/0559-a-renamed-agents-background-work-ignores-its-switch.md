# Squawk 0559: A renamed agent's background work ignores its switch

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-24
**Completed**: —

## Report
An agent has sub-agents working in the background. The operator renames the agent, then switches its sub-agents off. The background work keeps running: the switch stops only work started under the agent's current name. Found by reading the code during sortie 37, not reproduced.

## Evidence
- `the_one/subagents/manager.py::SubagentManager.stop_background_nowait` picks runs by `r.agent_name == agent_name`, and a live run keeps the name it started with.
- `the_one/interfaces/web/api.py::rename_agent` syncs the off mark for the new name only, on purpose (sortie 37, DD4), and tells the manager nothing about its live runs.
- Related: a new agent that takes the old name and is created with the switch off would stop those runs.

## Corrective Action

## Verification
A unit test: a live background run, a rename, then the switch off; the run ends as `stopped_by_operator`.
