# Squawk 0558: An agent build can save the old server's tools on a changed server

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-24

## Report
An agent with its own MCP credentials lists a server's tools while it is built, if it has no saved list. If the server's address changes during that listing, the old server's tools can be saved as the agent's list and stay there. Squawk 0553 fixed the same thing for the agent's own Test.

## Evidence
Found by reading in the 0553 fix and its review; not reproduced.
- `the_one/mcp/_tool_provider.py`: `AgentMcpToolCacheRepository(conn).put_if_unchanged(` compares only the agent's `updated_at`, not the server's row. A save drops the agents' lists, but a listing that ends after the save writes its own afterwards.
- `the_one/interfaces/web/mcp_agent_test.py` has the pattern to follow: check the server after the write and take the write back if it changed. `ConnectionCheck` is in the web layer, so the MCP layer cannot import it as it is.

## Corrective Action

## Verification

## Sign-off
