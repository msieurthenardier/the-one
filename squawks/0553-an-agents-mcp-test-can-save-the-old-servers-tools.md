# Squawk 0553: An agent's MCP Test can save the old server's tools on a changed server

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-23
**Completed**: 2026-12-24

## Report
If an agent's own Test (agent Tools tab) is running while the server's address changes, its answer can put the old server's tools list on the changed server. No sign-in is sent or stored. Older than sortie 36, which guards the same writes for the server page's own check.

## Evidence
Found by the sortie 36 code review, by reading; not reproduced.
- `the_one/interfaces/web/mcp_agent_test.py`: `cache_write = "shared_no_posture"` writes the server's shared `_cache`, with no comparison against the row it connected with (`check=None`).
- `the_one/interfaces/web/mcp_connection_check.py` holds the guarded writes to reuse.
- The same route passes no sign-in number (`mcp_connection_flow.py`, `check is not None`), so the storage takes the number after the row was read, against the rule in `the_one/mcp/oauth/sign_ins.py`. Once this route passes both, make `check` and `number` required, so no caller can leave the guard out.
- The review also names `auth_posture`; the module's docstring says that key is never written here. Check it when fixing.

## Corrective Action
**Cause**: the agent route read the row without a sign-in number and connected with no check, so the shared write compared nothing; the per-agent row was guarded only on the agent's `updated_at`.

**Fix**:
- The route reads the row through `ConnectionCheck.start` (sign-in number first) and passes the check to every helper. A server saved, signed out or deleted meanwhile answers `superseded`. The agent's Tools tab shows it as its ordinary error: the headline "Couldn't load this server's tools.", with the explanation under Technical details.
- The per-agent row is checked after its write and deleted if superseded. A check before the write would leave a gap; this needs no repository change.
- `ConnectionCheck(remember_protocol=False)` keeps the old rule that an agent's test leaves no protocol memory.
- `check` is now required in `save_cache`, `list_and_store`, the two builders and `_connect_with_tokens`; the number is required in `MCPSourceTokenStorage(number=)` and `build_oauth_provider_for_source(sign_in_number=)`.
- `auth_posture`: the route cannot write it (it never passes `cache_write="shared"`, and the saved-tokens phase never writes it). Which credentials may write what is unchanged.

**Files**: `the_one/interfaces/web/mcp_agent_test.py`, `mcp_connection_check.py`, `mcp_connection_flow.py`, `mcp_connection_api.py`; `the_one/mcp/oauth/storage.py`, `provider_factory.py`; `the_one/agents.md`; `tests/test_mcp_agent_test_route.py`, `test_agent_context.py`, `test_oauth_provider_factory.py`, `test_oauth_storage.py`, `test_mcp_fresh_check_and_late_sign_ins.py`, `test_mcp_service.py`, `test_mcp_signin_detection.py`, `test_mcp_oauth_chat_sign_in_completion.py`, `test_mcp_library_test_missing_values.py`, `test_mcp_last_check.py`.

## Verification
Four new tests in `tests/test_mcp_agent_test_route.py` (address changed during the listing, for the shared list and the agent's row; address changed as the agent's row is written; sign-out between the read and the connection) all failed before the fix (`'ok' == 'superseded'`). After it, the MCP, OAuth, connector, agent-context and module-size unit files: 1107 passed.

Batch standard gate passed (unit 14952 passed, 17 skipped; 100 browser items), fingerprint `8807b94b0c1a04deab8d93bb06b21eff992bcf6d82ca213ffab0201711876476` (the run after the review fixes).

## Sign-off
Code review (Sonnet, sign-in code): confirmed 2026-12-24. Known and accepted: taking a list back can drop a newer valid one, which costs one more listing; and an old list stays if the database fails at that moment. The same gap in an agent's build is squawk 0558. Branch `squawk/turnaround-2026-12-24`.
