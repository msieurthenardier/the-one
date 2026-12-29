# Squawk 0568: Opening a chat while it resumes after a sign-in can lose the resumed work

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-28
**Completed**: 2026-12-29

## Report
When a chat pauses for a sign-in and then carries on, opening or reloading that chat before the resumed turn finishes can lose what the agent did after the sign-in. Traced in the code by the sortie 39 reviewer, not reproduced. The window is the length of the resumed turn, and finishing a sign-in is a likely moment to return to the chat.

## Evidence
- `the_one/interfaces/web/mcp_oauth_flow.py` starts `_resume_paused_session(session)` with a bare `asyncio.create_task`.
- `the_one/interfaces/web/app.py::_restore_session` keeps the cached session only while `is_session_processing` or `_session_inflight` says a turn is running. The resume task is not registered in `_session_inflight`.
- Otherwise the join rebuilds the agent from the database and replaces `session.agent`. The resume keeps running on the old agent, and its settle code and `_save_session_to_db(session)` then read the new one.

- The resume does not take the chat's lock either (checked 2026-12-28): `_schedule_resume` tracks it only in its own `_resuming` set, which `_restore_session` does not read.

## Corrective Action
`_restore_session` now treats a resuming chat as busy at both of its checks (before the factory call, and the re-check under `_sessions_lock`), through one helper, `_turn_running` (turn lock, `_session_inflight` or `mcp_oauth_flow._resuming`). The resume still takes no lock and is not registered in `_session_inflight`, so Stop, busy state, sub-agent holds and turn-end records are unchanged.

Files:
- `the_one/interfaces/web/app.py` (helper, both checks, comment, `_get_or_restore_session` docstring; 4114 lines, ceiling 4115)
- `the_one/agents.md` (the `_restore_session` skip rule and the re-check pattern's citation)
- `tests/test_join_during_resume.py` (new)

## Verification
A test joins the chat while a resumed turn is still running, and the resumed messages are saved and shown. If the fix needs a design choice about locks, escalate this to a sortie.

Done (no design choice was needed for this fix):
- Reproduced before the fix: the stored row after the resume was `['sys', 'go', '<auth required>']` (`assert 'all done' in ...` failed), so the whole resumed turn was lost. The race test failed too.
- Three tests in `tests/test_join_during_resume.py`, each falsified on its own: without the first check the join test fails (a rebuild was started); without the second the race test fails; with the chat always treated as busy the rebuild-after-resume test fails.
- ruff check and format check clean. `make gate` passed: unit tier 15252 passed, 17 skipped; `standard gate: ran 100 browser test item(s) (floor 27, edited 0, ranked 73); nothing more to run`; `PARALLEL_RESULT rc=0 total=78s lanes=3 engines=chromium failed=-`. Tree fingerprint `1f3e857e851c29b3ecc60fa52cf9f283edd72deedea93175c0cc4e14f3507b27` before and after.

- Gate query: "opening or reloading a chat while it resumes after an MCP sign-in now keeps the cached session and agent in _restore_session, so joining, rejoining, chat history, config rebinding on join or the sign-in pause and resume could break". Ranked: doodlebug 0.7.0 (fused), 269 files, 0 without vectors.

**Neighbours found and not fixed.** Together they need a design (how a resume counts as a turn), so they are recommended as one sortie, not logged as squawks. 1 to 4 were seen with temporary probes; 5 was read in the code.
1. A join while the chat is still paused drops the pause: the rebuilt agent has no `_deferred_tool_calls`, so `_schedule_resume` returns early and the chat never carries on.
2. A message sent during a resume runs a second turn on the same agent. The waiting call is recorded as interrupted, and its real result is added later, out of place.
3. A join during a resume reports `is_processing: false`, so the chat looks finished and Send is enabled, which makes 2 easy to do.
4. The idle reaper can evict a resuming chat and close its agent.
5. A join while a resume is still loading an Ollama model shows the Sign in card again, although the sign-in is done.

Squawk 0565 (a resumed connector turn misses its visibility tag) sits in the same code.

## Sign-Off
**Reviewer**: independent Reviewer (Sonnet)
**Verdict**: confirmed, nothing blocking. Accepted: `test_the_join_after_a_resume_rebuilds_the_agent` partly repeats the end of the first test
**Commit**: branch `squawk/0568-opening-a-chat-while-it-resumes`
