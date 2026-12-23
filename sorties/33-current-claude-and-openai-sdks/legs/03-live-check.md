# Leg: live-check

**Status**: planning
**Flight**: [Current Claude and OpenAI SDKs](../flight.md)

## Objective
Confirm with the operator that real accounts work on the new SDKs, on a scratch instance.

## Context
- Interactive leg: the Flight Director guides, the operator acts. No crew runs it.
- Accounts (operator, 2026-12-23): Claude plan (OAuth), Claude API key, OpenRouter with free models (`:free` ids) only.
- The operator signs in and enters keys in the app. No credential passes through the chat, a command line or a log.
- The instance uses a port of 8490 or higher and a scratch data directory under `$HOME`, started from a scratch working directory. Never 8484, 8485 or the default data directory. It is stopped by its recorded PID, and its data directory, which holds the credentials, is deleted at the end with the operator's agreement.

## Acceptance Criteria
- [ ] Claude plan (OAuth): sign-in completes, the test connection passes, the model list loads
- [ ] Claude API key: the test connection passes, the model list loads
- [ ] OpenRouter: the test connection passes, the model list loads, a free model can be chosen
- [ ] Each of the three: a streamed reply appears, a second message continues the chat, and one tool call completes
- [ ] Claude: a model with adaptive thinking shows thinking and then answers, including after a tool call
- [ ] Claude Haiku 4.5, which used to receive `temperature`, answers normally
- [ ] A wrong Claude API key gives a readable error that does not show the key
- [ ] The instance's log shows no traceback, no "retrying without" line for `temperature`, and no credential

## Verification Steps
Batch 1 is setup and test connection for all three; batch 2 is the chats; batch 3 is the wrong key. The Flight Director reads the log after each batch.

- A free OpenRouter model may be rate limited (429) or lack tool support. That is the model, not the SDK: switch to another free model that lists tools.
- Direct OpenAI is not covered here (see the flight's Open Questions).

---

## Post-Completion
Completion steps are Flight Control protocol, driven by the execution workflow.
