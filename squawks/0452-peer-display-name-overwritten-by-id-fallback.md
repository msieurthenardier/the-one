# Squawk 0452: A peer's learned display name is overwritten by the raw-id fallback

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
Inbound messages refresh the directory row's display name with a fallback chain: name, then username, then id. A later message that carries no name therefore replaces a learned name ("Priya") with the raw platform id. On the agent and Library lists the person turns back into a number. Expected: a fallback equal to the id never overwrites a stored real name. In the sortie 23 behavior run the visible `user-4242` names came from the fake's `author_name` default (`scripts/fake_platforms.py:466`), not from this path. The overwrite itself is real code behaviour.

## Evidence
- `the_one/connectors/inbound.py:353` — `display_name=envelope.peer_name or envelope.peer_username or envelope.peer_id,`
- `the_one/db/connector_entries.py` directory upsert — `ON CONFLICT(...) DO UPDATE SET display_name = excluded.display_name, ...`
- Verify with one unit test: observe a peer with a name, then with none, and assert the name is kept.

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:
