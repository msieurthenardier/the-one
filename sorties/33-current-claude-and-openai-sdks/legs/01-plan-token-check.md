# Leg: plan-token-check

**Status**: completed
**Flight**: [Current Claude and OpenAI SDKs](../flight.md)

## Objective
Find out whether the Claude API accepts a plan token on API version `2026-10-21`, with one live message.

## Context
- The operator approved exactly one short Haiku 4.5 message with the eval plan token (2026-12-23). No second attempt, no other live call.
- A throwaway environment with `anthropic` 2.23.0 exists outside the repo; the Flight Director names it in the spawn prompt.

## Acceptance Criteria
- [ ] One request is sent to `/v1/messages` on `anthropic` 2.23.0 with `anthropic-version: 2026-10-21`, and its outcome (status, and the reply or the error's type and message) is in the flight log — verify: the script's output
- [ ] The token appears in no output, file, command line or log — verify: the script reads it from its file and prints only the fields above
- [ ] No file outside this sortie directory changes — verify: `git status --short`

## Implementation Guidance
- Client: `AsyncAnthropic(auth_token=<token>, default_headers={"anthropic-beta": "oauth-2025-04-20"}, max_retries=0)`. Clear every `ANTHROPIC_*` environment variable first.
- Request: model `claude-haiku-4-5-20251001`, `max_tokens` 16, one user message "Reply with OK." No `temperature`.
- Token file: `~/.config/the-one-evals/plan-token`, read inside the script and stripped.
- Prove the script offline first with a fake `httpx2` transport and a dummy token.
- A 401, or a 400 that names the version or the beta header, means refused: signal `[BLOCKED:plan-token-refused]`. A 429, a 5xx or a connection error is inconclusive: report it and do not retry.

---

## Post-Completion
Completion steps are Flight Control protocol, driven by the execution workflow.
