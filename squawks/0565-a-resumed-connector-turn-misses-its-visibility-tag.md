# Squawk 0565: A resumed connector turn can miss its visibility tag

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-28
**Completed**: 2026-12-29

## Report
In a connector chat, a turn that resumes after a sign-in can leave its first new message without the operator-only mark, so the web app can show it as if the person on the platform saw it. Traced in the code, not reproduced.

## Evidence
`the_one/interfaces/web/app.py::_resume_paused_session` takes `pre_resume_len`, and then `the_one/agent/core.py::Agent.resume_after_auth` removes the sign-in placeholder before it adds the real result. `tag_post_step_visibility(session.agent.messages, pre_resume_len)` therefore starts one message too late. Sortie 39 Architect review, issue 1.

## Corrective Action
Sortie 40 leg 01. A resume now tags from the assistant message that made the deferred calls
(`turn_start` in `_resume_paused_session`, used by `_resume.settle`), an index the placeholder removal
cannot move. The resume's live frames carry the same visibility that is stored
(`_resume.broadcast_one`), and a wait ended by Stop or a failure tags its repaired results too
(`_resume.close_pause`).

## Verification
A test resumes a connector chat with one deferred call, and the real tool result is stored with the operator mark.

`tests/test_resume_is_a_turn.py::test_a_connector_chats_resume_is_tagged_from_the_first_result`
resumes a connector chat with a deferred sign-in call and a platform send, and reads the stored
marks: the assistant message, the first real result and the reply are operator-only, the successful
send is not. Seen to fail with tagging started at the first message the resume adds.

## Sign-Off
**Reviewer**: independent Reviewer (Sonnet), with sortie 40
**Verdict**: confirmed. The first review found a stopped resume could still leave an earlier result unmarked; fixed and re-checked
**Commit**: branch `sortie/40-chats-carry-on-after-a-sign-in`
