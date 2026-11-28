# Leg: 03-hat

**Status**: completed
**Flight**: [MCP sign-in never leaves a chat waiting](../flight.md)

## Objective
The operator confirms, against the real Cloudflare MCP on a dev instance, that a routine run needing a sign-in ends "Needs a sign-in" with no 30 s gap, that Test connection goes straight to its sign-in, and that a chat shows **Sign in** at once and continues exactly once after signing in.

## Context
- Interactive HAT leg: the Flight Director guides one step at a time; fixes go through the fix-vs-feature gate.
- Flight DD5 HAT apparatus and order. Operator decisions (2026-11-28): revoke the grant at Cloudflare and accept a production re-sign-in afterwards; the dev instance uses the dev-mode `mock` provider; run now.
- Criterion 2 (failed exchange) and the connector half of criterion 3 are by test (legs 1-2), not live.
- Legs 1-2 committed as `2d018fce` (draft PR #405).

## Inputs
- Dev instance from the sortie worktree's venv (`/home/cprch/projects/the-one-sortie-22/.venv/bin/the-one serve`). It runs on port 8490 with `THE_ONE_DATA_DIR=$HOME/the-one-hat-s22/data` and `THE_ONE_DEV_MODE=true`, started from the scratch cwd `$HOME/the-one-hat-s22/cwd`. Its PID is recorded, and its credential is minted with `rotate-api-credential` and never printed.
- The operator's browser reaches the instance through a one-time handoff URL written to a scratchpad file, which is not printed in chat.
- Never port 8484/8485 and never the default data directory.

## Steps (state transitions)
1. **[setup] → [signed-in]** (operator): open the instance, Library → Cloudflare MCP → **Test connection**, sign in at Cloudflare.
   - The popup shows "Login successful" with the neutral detail line ("Return to the app to continue…"), and no "securely persisted".
   - Test connection lists the Cloudflare tools; no error messages.
2. **[signed-in] → [baseline]** (Flight Director scripts the mock to call one no-argument Cloudflare tool; operator sends a chat message to the HAT agent):
   - one tool result, no **Sign in** prompt, no error messages.
3. **[baseline] → [revoked]** (operator): revoke the app's grant at Cloudflare.
   - Report whether Cloudflare shows one or two `the-one` clients, and whether the revoke deleted the client or only the grant.
4. **[revoked] → routine** (Flight Director runs the HAT routine via `POST /api/agents/{name}/routines/{id}/run`):
   - outcome "Needs a sign-in to Cloudflare MCP…";
   - the gap from tool-call dispatch to run end in the instance log is a few seconds, not about 30 s;
   - no "OAuth flow error" traceback in the log.
5. **[revoked] → Test connection, not finished** (operator): **Test connection** again, and close the sign-in window without finishing it.
   - Test connection goes straight to the sign-in (no 30 s wait).
   - This clears the client registration, so next: sign in through Library (finish it), then revoke at Cloudflare again.
6. **[revoked again] → chat sign-in** (operator): send a chat message to the HAT agent.
   - **Sign in** appears at once (well under 30 s), with no error messages.
   - Click **Sign in** and complete consent: the popup shows the neutral wording; the chat shows "Resuming…", then exactly one tool result and the final reply.
   - There is no second **Sign in** prompt and no "OAuth failed".
7. **[done]** The Flight Director stops the instance by its recorded PID. The operator signs the production Cloudflare MCP in again (Library → Test connection on the production app), since the revoke may have hit its grant.

## Acceptance Criteria
- [ ] Steps 1-6 pass as written, or each deviation is fixed (fix-vs-feature gate) and re-verified, or accepted by the operator with the disposition recorded in the flight log.
- [ ] Observations (step 3's Cloudflare answers, step 4's timings and log, step 6's transcript) are recorded in the flight log.

## Verification Steps
- The operator's report per step; the instance log (`$HOME/the-one-hat-s22/cwd/serve.log`) and API reads on port 8490 by the Flight Director.

## Citation Audit
- `routines_api.py` — `POST /agents/{name}/routines/{routine_id}/run` (202) - verified
- `the_one/llm/mock.py::MockProvider` — `config["responses"]` list selected by the count of tool messages since the last user message; entries carry `content` and `tool_calls` - verified
- Cloudflare MCP URL `https://mcp.cloudflare.com/mcp` (Mission 29 HAT records) - verified in repo docs

---

## Post-Completion
