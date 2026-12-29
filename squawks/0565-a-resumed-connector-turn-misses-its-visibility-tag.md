# Squawk 0565: A resumed connector turn can miss its visibility tag

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-28

## Report
In a connector chat, a turn that resumes after a sign-in can leave its first new message without the operator-only mark, so the web app can show it as if the person on the platform saw it. Traced in the code, not reproduced.

## Evidence
`the_one/interfaces/web/app.py::_resume_paused_session` takes `pre_resume_len`, and then `the_one/agent/core.py::Agent.resume_after_auth` removes the sign-in placeholder before it adds the real result. `tag_post_step_visibility(session.agent.messages, pre_resume_len)` therefore starts one message too late. Sortie 39 Architect review, issue 1.

## Corrective Action

## Verification
A test resumes a connector chat with one deferred call, and the real tool result is stored with the operator mark.
