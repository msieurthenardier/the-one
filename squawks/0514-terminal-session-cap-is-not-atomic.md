# Squawk 0514: The terminal-session cap can be overshot by concurrent starts

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-17
**Completed**: —

## Report
An agent's cap on open terminal sessions (`ExecutionConfig.max_concurrent_sessions`, default 5) is checked and then enforced in two separate steps. Two `start` calls under one agent name that run at the same time can both pass the check and both open a session, so the agent ends up over its cap. One agent calls its tools one at a time, so this could not happen in practice. Sub-agents (Mission 41) run side by side under the parent's name and share its cap, so it can. Found during Mission 41 Flight 1 design; out of that flight's scope (recorded in its DD10 and its threat-model section).

## Evidence
- `the_one/tools/sessions.py` — the `start` path: `count = await _session_registry.count_for_agent(agent_name)`, then `if count >= exec_cfg.max_concurrent_sessions: raise ConstraintError(...)`, then the scratch directory, `create_pty_session(...)` and the register, with awaits between. The comment above the check already says so: "the (cap, register) sequence is NOT atomic under one lock acquisition ... Accepted for F4 (small-model agents do not pipeline tool calls)".
- `missions/41-sub-agents/flights/01-the-engine/flight.md` DD10 — sub-agents share the parent's terminal sessions and cap.

## Corrective Action
*(written at completion)*

Suggested direction: reserve the slot when the cap is checked (one registry call that counts and reserves under the registry's own lock, released if the start fails), so the check and the claim are one step.

## Verification
A unit test that starts more sessions than the cap at once (`asyncio.gather`) under one agent name and asserts that exactly the cap succeed and the rest get the cap's refusal; a failed start releases its slot.

## Sign-Off
*(written at completion)*
**Reviewer**: —
**Verdict**: —
**Commit**: —
