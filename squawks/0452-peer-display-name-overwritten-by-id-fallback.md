# Squawk 0452: A peer's learned display name is overwritten by the raw-id fallback

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: 2026-11-29

## Report
Inbound messages refresh the directory row's display name with a fallback chain: name, then username, then id. A later message that carries no name therefore replaces a learned name ("Priya") with the raw platform id. On the agent and Library lists the person turns back into a number. Expected: a fallback equal to the id never overwrites a stored real name. In the sortie 23 behavior run the visible `user-4242` names came from the fake's `author_name` default (`scripts/fake_platforms.py:466`), not from this path. The overwrite itself is real code behaviour.

## Evidence
- `the_one/connectors/inbound.py:353` — `display_name=envelope.peer_name or envelope.peer_username or envelope.peer_id,`
- `the_one/db/connector_entries.py` directory upsert — `ON CONFLICT(...) DO UPDATE SET display_name = excluded.display_name, ...`
- Verify with one unit test: observe a peer with a name, then with none, and assert the name is kept.

## Corrective Action
The real upsert is `ConnectorDirectoryRepository.upsert` (`the_one/db/repositories.py`), not the `connector_entries` one. When the incoming `display_name` equals `platform_id` and a row with a name exists, it keeps the stored name. A new row with only the id still stores it, and a real new name still replaces. Other callers checked: the Discord and Telegram channel writers (pass real names or titles, never rely on an id overwrite) and `ConnectorEntryRepository._upsert_directory` (separate SQL, only writes when a name is given). The inbound call site is unchanged.

## Verification
- `tests/test_db_repositories.py::TestConnectorDirectoryRepository::test_id_fallback_name_never_overwrites_learned_name`.
- Falsified: yes (fix disabled by editing, test failed; fix restored).
- Targeted run 286 passed; `THE_ONE_TEST_NETNS=1 make test-unit`: 12573 passed, 15 skipped; ruff check and format clean.

## Sign-Off
**Reviewer**: Reviewer agent (Sonnet; the batch tier was set by 0453, which sits beside connector authorization), one batch review of the 2026-11-29 turnaround (0449-0458). Confirmed that the guard is in the single shared upsert (`ConnectorDirectoryRepository.upsert`, not the `connector_entries` path the report cited) and that no caller relied on overwriting a name with the id.
**Verdict**: confirmed
**Commit**: see PR (single commit on `squawk/turnaround-2026-11-29`)
