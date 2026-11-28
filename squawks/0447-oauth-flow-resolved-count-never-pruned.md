# Squawk 0447: The chat sign-in flow's resolved counter is never pruned

**Status**: deferred
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-28
**Completed**: —

## Report
`the_one/interfaces/web/mcp_oauth_flow.py` keeps a module-level `_resolved_count` keyed by (chat session id, source id), used to tell a superseded flow's failure from a live one. An entry is added when a flow for a key resolves and is never removed, so the dict grows by one small entry for every (chat session, source) that ever completes a sign-in, for the life of the process. `_flows`, the in-flight list, is cleaned up when a key's last flow ends; `_resolved_count` is not. Found in the sortie 22 debrief.

## Evidence
- `the_one/interfaces/web/mcp_oauth_flow.py:105` — `_resolved_count[key] = _resolved_count.get(key, 0) + 1`; no deletion anywhere in the module.
- `mcp_oauth_flow.py:209` — `del _flows[flow.key]` when a key's last flow ends (the in-flight list does get cleaned up).

Likely direction: drop the key's `_resolved_count` entry when its last flow ends (next to the `del _flows[...]` at :209); a flow started later reads 0 as its base, which keeps the superseded rule correct. Pin with a test that the dict is empty after a resolved flow and its siblings finish.

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:

## Disposition
**Deferred**: logged from the sortie 22 debrief; revisit at the next squawk turnaround.
