# Squawk 0553: An agent's MCP Test can save the old server's tools on a changed server

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23

## Report
If an agent's own Test (agent Tools tab) is running while the server's address changes, its answer can put the old server's tools list on the changed server. No sign-in is sent or stored. Older than sortie 36, which guards the same writes for the server page's own check.

## Evidence
Found by the sortie 36 code review, by reading; not reproduced.
- `the_one/interfaces/web/mcp_agent_test.py`: `cache_write = "shared_no_posture"` writes the server's shared `_cache`, with no comparison against the row it connected with (`check=None`).
- `the_one/interfaces/web/mcp_connection_check.py` holds the guarded writes to reuse.
- The same route passes no sign-in number (`mcp_connection_flow.py`, `check is not None`), so the storage takes the number after the row was read, against the rule in `the_one/mcp/oauth/sign_ins.py`. Once this route passes both, make `check` and `number` required, so no caller can leave the guard out.
- The review also names `auth_posture`; the module's docstring says that key is never written here. Check it when fixing.

## Corrective Action

## Verification

## Sign-off
