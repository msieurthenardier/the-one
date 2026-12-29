# Leg: the-wait-survives-a-join

**Status**: landed
**Flight**: [Chats carry on after a sign-in](../flight.md)

## Objective
Opening a chat that waits for a sign-in, from any window and any number of times, keeps its place, shows the Sign in card, and lets it carry on.

## Context
Flight DD3 and DD6. It builds on leg 1: the resume holds the lock and re-syncs first. Risk: high (it changes what a join keeps).

## Acceptance Criteria
- [x] AC1: After a join while the chat waits, `_deferred_tool_calls`, the remaining steps and the loaded tools are the same objects, the new window gets the Sign in card, and the finished sign-in resumes the chat with nothing lost.
- [x] AC2: The same with two windows. Both show the resumed work.
- [x] AC3: The joined history shows the chat as it did before this leg, thinking included, except that the sign-in placeholder is not shown as a result. After the resume, no window shows two results for one call.
- [x] AC4: If another writer changed the chat's messages during the wait, the join rebuilds from the stored row and shows no Sign in card; a sign-in that finishes later draws leg 1's `wait_ended` line. A rename of the chat or its agent keeps the wait and shows the new name.
- [x] AC4b: Only the WebSocket `join` and the `start_session` lookup keep the wait. A routine, a REST message and a proposal rebuild the agent as today.
- [x] AC5: A turn that starts and pauses while a join awaits the factory keeps its agent.
- [x] AC6: After the wait ends, by a resume or a new message, the next join rebuilds the agent, so settings edits apply.
- [x] AC7: The reaper keeps a paused chat with no window open for 24 hours, then closes it. Other chats keep their limit.
- [x] AC8: A paused chat deleted while it waits is gone, and a sign-in that finishes later does nothing.
- [x] AC9: In the browser: reload while waiting, sign in, and the reply arrives. The same after a chat switch.
- [x] AC10: The documents are true.

## Verification Steps
- `tests/test_join_during_resume.py::test_a_resume_that_starts_while_the_join_builds_keeps_its_agent` needs a new setup: a join of a paused chat no longer calls the factory. A changed stored row still does. Keep what it proves.
- Unit and browser as in leg 1. Each new test is seen to fail once.
- `make gate` closes the leg.

## Edge Cases
- The provider or agent became unusable during the wait: the join shows the chat. The resume runs with the settings the turn began with, so it may still succeed; if it fails, its sentence and `done` follow. Deleting the agent closes its chats.
- A sign-in that fails or is cancelled leaves the wait in place, and a join still shows the card.
- A routine's chat that paused, opened later by the operator.

## Files Affected
- `the_one/interfaces/web/app.py` (`_restore_session`, the reaper), `_resume.py`
- `the_one/agents.md`
- The leg 1 test files
