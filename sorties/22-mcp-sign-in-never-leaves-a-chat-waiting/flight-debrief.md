# Flight Debrief: MCP sign-in never leaves a chat waiting

**Date**: 2026-11-28
**Flight**: [MCP sign-in never leaves a chat waiting](flight.md)
**Status**: landed
**Duration**: 2026-11-27 (production investigation and planning) - 2026-11-28 (execution, HAT, debrief)
**Legs Completed**: 3 of 3
**Plugin version**: mission-control 1.2.4

## Outcome Assessment

### Objectives Achieved
An MCP connection nobody can sign in through now refuses the interactive step at once. That covers every pool connection, and Test connection's saved-tokens phase (Phase A). The chat's **Sign in** flow is the one place a chat sign-in runs: it resumes the paused turn exactly once, after the tokens are saved, and is the only sender of `auth_failed`.

The production symptoms are gone:
- **The hang, then a second sign-in prompt, after an in-chat sign-in.** The HAT shows one `POST /api/oauth/start` and one resumed `whoami` result.
- **About 40 s per failed routine run.** The HAT routine ended "Needs a sign-in" in 1.27 s.

Squawk 0444 (stored tokens refreshed, PR #404) landed first. It removes most sign-ins in the first place.

### Charter Criteria (sortie)
| Criterion | Result | Evidence |
|---|---|---|
| 1. Sign-in from a chat resumes the paused turn exactly once with the new tokens; no second prompt | **Met** | HAT step 6 (saved transcript: one `whoami` call, one result, "Done"); `test_resume_waits_for_the_token_save_then_happens_once`, `test_two_flows_for_one_session_resume_once` |
| 2. A failed code exchange shows the failure instead of resuming or asking again | **Met (by test)** | Leg 2's token-400, non-2xx-no-save and IdP-denial tests (one `auth_failed`, no resume). Not forced live; the HAT plan said so from the start. |
| 3. A routine run ends "Needs a sign-in", and a connector turn ends paused, in under 5 s | **Met** | HAT step 4 (routine run 1.27 s); leg 1's routine and connector tests, both stale-token shapes, falsified (about the pinned timeout without the fix). The connector half is by test only. |
| 4. An open chat still shows the sign-in prompt and can sign in | **Met** | HAT steps 5 (Test connection straight to sign-in) and 6 (chat **Sign in** at once); leg 1 pause-at-once tests |

## What Went Well
- **Reading the production log first.** The app log (read only, the instance untouched) gave the routine failure cadence, the 18:02 `oauth/start` → cross-task error → callback sequence, and the second `oauth/start` at 18:03. Each became a design input or a HAT check.
- **A standalone reproduction before the root-cause claim.** `expiry_probe.py` showed the SDK treating an expired stored token as valid before squawk 0444 was written. The 0444 review pass then caught the coarse-clock edge (`expires_in=0` seeded as "now"), which matters on the Windows desktop app.
- **Splitting by the squawk gate.** The obvious fix (0444) shipped as a squawk the same day. The two parts needing design calls (resume sequencing, which sessions may sign in) became one sortie.
- **A conditional design decision with a reproduction gate (DD2).** Its premise had been traced, not reproduced. The flight said "reproduce first, land only if reproduced". Leg 1 ran the reproduction before any DD1 edit and dropped DD2 on evidence. The tests stay as pins of the observed behaviour.
- **Code interrogation changed the design for the better.** Finding that the chat ignores the pool's in-band consent URL (sortie 04 DD2 amendment) let the operator widen "refuse by session kind" to "refuse for every pool connection": one rule, no session-kind checks. It also fixed a quiet misroute of in-band frames from warm workers.
- **Real-fixture tests, discriminating timing.**
  - Real `Agent` plus `FakeLLM`, the real pool and real `OAuthASStub`.
  - The connect timeout pinned at 10 s or more, so "under 2 s / 5 s" proves there was no wait.
  - 11 timing tests failed with the fix removed.
- **`api.py` shrank** (5126 → 5040, ceiling lowered) by moving completion into `mcp_oauth_flow.py`.
- **The HAT adapted without losing rigour.** When the operator found the Cloudflare revoke a hassle, the stale state was made locally: the dev instance's stored tokens were scrambled through the app's own repository, with the registration kept. That needed no provider-side change and no production re-sign-in, and the dev-instance safety checks stayed in place.

## What Could Be Improved

### Process
- **Reproduce premises at planning when it is cheap.** DD2's mechanism was traced through `_teardown_entry` → `entry.failure` → `_execute_tool`, and missed `MCPClient._connect_once`'s CancelledError arm. The Architect caught it in cycle 1. A 20-minute reproduction at planning would have saved most of that cycle and a conditional design decision.
- **Ask early whether the test state can be forced locally.** The HAT carried three Cloudflare revoke questions (production grant, client deletion, revoke UI) through two review cycles and a pre-HAT question round. Scrambling the dev instance's stored tokens, available all along, made all three moot. A HAT that needs a third-party state should first ask: can we produce it in the scratch instance?
- **Most design-review cycles were about test buildability, not design.** Two leg-1 cycles and one leg-2 cycle, on the same themes:
  - the scripted `_Agent` stub fakes the pause, so a test built on it passes without the fix;
  - a real csid must be bound, or the agent-build refusal masks the change;
  - pool DB patch targets, and the factory patched on the package, not its module;
  - an incomplete pins list (a missed `test_mcp_httpx_guard.py`).
  A standing fixture checklist for MCP and OAuth tests would front-load these (Recommendations).

### Technical
- **A fast refusal's side effect on the calling task was not foreseen.** DD1 makes `MCPClient.connect` fail fast, which abandons the transport stack and leaves a cancelled anyio scope on the connecting task.
  - Leg 1 found it in Test connection Phase A (its next await raised `CancelledError`) and moved Phase A onto its own task.
  - The HAT found the same abandoned stack logging "Task exception was never retrieved … cancel scope in a different task" once per refusal: **squawk 0446**. In production this now repeats per stale-token pause. It is harmless to the user but noisy.
  - The flight predicted and filtered the SDK's "OAuth flow error" line, but not this one.
- **Debt introduced, all minor:**
  - `mcp_oauth_flow.py`'s `_resolved_count` is never pruned: one small entry per (session, source) that ever resolved, for the process lifetime.
  - `_wrap_redirect_handler` patches `provider.context.redirect_handler` after construction, which couples to SDK internals (guarded with `getattr`).
  - `import httpx2  # noqa: F401` is kept in `api.py` for `mcp_connection_flow` and test patches.
  - The log filter is installed as an import side effect on a third-party logger (idempotent, keyed on one exception class).
  - The `agent_build_csid` substitution in `_entry_worker` is now only a label.
- **A known limitation is pinned, not fixed.** A refusal that `initialize` cannot reproduce (a 403 step-up, or a per-method 401) resolves the start flow, and the resumed call re-pauses. The pinning test uses a test tool, not a real MCP tool. `_drive_flow` replaying `initialize` is not an adequate probe for those cases.
- **Some leg-2 tests were not falsified.** The flight log says so: the main race, exactly-once and superseded checks were; the rest were not. The accepted caveat "a late-resolving flow after a resume that re-paused resumes the new pause" has no test.

### Documentation
- **No written rule for refusing connects.** "Never await a `MCPClient.connect` that can refuse on a long-lived task; run it on its own task" exists only in agents.md's Synthetic csid paragraph and the Phase A docstring. It deserves a line in agents.md "Project Conventions" until squawk 0446 removes the hazard.
- **The sign-in ownership rule is in agents.md and the module docstring** ("the flow that saved the tokens owns the resume; the callback only renders"). Good. The app guide needed no change: it does not quote the popup text.

## Test Metrics
- **Unit tier, fresh at the debrief (HEAD `64b1b307`):** `THE_ONE_TEST_NETNS=1 make test-unit` gave 12,445 passed, 40 skipped, 0 failed, 176.9 s pytest time. No flakes; squawk 0431's pool flake did not appear.
  - **The host was loaded:** 1/5/15-minute load 3.92/7.21/8.74 at start. Timing is reference only (squawk 0259); counts are valid.
  - **Against sortie 21's debrief** (12,426 passed, 15 skipped, 182.9 s): +19 net tests (this flight added 34 test functions and rewrote some), with no measurable unit-tier cost.
  - **The 40 skips** match sortie 20's 40 and are expected in a fresh worktree venv (token-budget tests skip without a tiktoken cache, squawk 0432). The breakdown was not confirmed per test.
  - Source: the debrief Developer's run.
- **Browser gate: operator-deferred, not run at the debrief** (operator: "skip the browser gate").
  - Reference only: the flight's solo lane runs, `chats` 178, `chats-transcript` 152, `shared` 365 passed (leg 2 Developer).
  - The flight changed no JS or CSS (only server-rendered popup text) and added no browser tests, so the gate's numbers are expected to be close to sortie 21's closing `PARALLEL_RESULT rc=0 total=3153s`. A budget-quality reading waits for the next quiet-host `--parallel 3` run.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|---|---|---|
| Squawk 0444 split out before the sortie | The root cause had an obvious fix; the rest needed design calls | Yes: fix the obvious part as a squawk first, plan the rest |
| DD1 widened from "unattended by kind" to "every pool connection" | The chat ignores the pool's in-band consent URL, so the wait serves no one | Yes: check what a UI actually consumes before deciding who may receive a frame |
| DD2 dropped | Reproduction showed no raw cancel reaches the turn | Yes: conditional DDs gated on a reproduction |
| Test Phase A moved onto its own task | A refusal leaves a cancelled scope on the connecting task | As a rule until squawk 0446 is fixed |
| HAT stale state made by scrambling the dev instance's tokens, not by a Cloudflare revoke | The operator found the revoke a hassle; local is repeatable and keeps production untouched | Yes: prefer forcing state in the scratch instance |
| The operator asked for a link; the one-time handoff was opened in a Goldfinch tab instead of printed | The project rule never prints tokens | Yes |
| Browser gate skipped at the debrief | Operator decision | No (operator call) |

## Key Learnings
- **A refused or failed MCP connect is not free for its caller's task** in this codebase (anyio scope plus an abandoned transport stack). Any change that makes connects fail fast must check what it leaves behind on the calling task.
- **Production logs from an incident are design material.** The routine timings, the second `oauth/start` and the cross-task error each mapped to a finding, a DD or a HAT check.
- **"Who consumes this frame?" changed the design.** A code read of the chat's sign-in state machine turned a session-kind policy into one simple rule.
- **HAT setup for third-party state should start from the scratch instance,** not from the third party.

## Methodology Observations
Plugin version mission-control 1.2.4.

1. **Design review spent its cycles on test construction.**
   - **What happened:** `/mission-control:agentic-workflow` Phase 2a leg design reviews (two cycles on leg 1, one on leg 2) and the sortie's two Architect cycles mostly found test-buildability gaps: a stub that fakes the behaviour under test, unbound context masking the change, wrong patch targets, missing pins. The design itself was sound.
   - **Expected:** the leg design step to carry a project fixture checklist for the area, so the first review starts from buildable tests.
   - **Cost:** about one extra review cycle per high-risk leg, roughly 90k subagent tokens each.
   - **Where:** agentic-workflow, Phase 2a steps 3-4.
2. **The flight skill had no prompt to reproduce a premise.**
   - **What happened:** the Pre-Flight Rigor guidance ("a DD that rests on an empirical premise should have that premise verified before it's locked") was honoured by making DD2 conditional. The premise could have been reproduced at planning instead, in about 20 minutes.
   - **Expected:** a nudge in Phase 4 / Phase 5b to reproduce a cheap empirical premise rather than carry it as conditional.
   - **Cost:** most of one Architect cycle (cycle 1 found the missed CancelledError arm), plus a conditional DD and checkpoint carried through execution.
   - **Where:** flight skill Phase 4 "Design decisions"; sortie skill step 4.
3. **The HAT apparatus question came late.**
   - **What happened:** the flight skill's HAT guidance and the Architect review vetted "revoke at Cloudflare" over two cycles, raising production-grant and client-deletion questions. The operator's first execution-time question ("can't I just reset?") led to a simpler local apparatus that dissolved them.
   - **Expected:** HAT apparatus vetting to ask early whether the required state can be produced in the scratch instance instead of in a third-party system.
   - **Cost:** three open questions carried through planning and a pre-HAT question round. No rework.
   - **Where:** flight skill Phase 4 (apparatus as a design decision) and the "For HAT and alignment" guidance.
4. **The debrief's "run the full suite" was overridden by the operator.**
   - **What happened:** the project crew file's reuse rule could not reuse the flight's gate, because the browser lanes had run solo, so it called for a fresh `--parallel 3` run. The operator skipped the browser gate.
   - **Not judged:** recorded for a sweep only. The project rule plus the operator override worked as designed.
   - **Where:** flight-debrief Phase 3 "Test Metrics Capture".

## Recommendations
1. **Fix squawk 0446 next** (the abandoned transport stack in `MCPClient._connect_once`). Until then production logs one ERROR traceback per stale-token pause, and any new caller that awaits a refusing connect on a long-lived task will hit the cancelled-scope trap. `client.py` is at its size ceiling, so plan a small module split or a ceiling raise with a reason.
2. **Add an MCP/OAuth test fixture checklist to `the_one/agents.md`** (near "Test databases come from the session template"):
   - a real `Agent` plus `FakeLLM` through the real pool (never the scripted `_Agent` stub for pause behaviour);
   - bind a real hex `current_chat_session_id`;
   - patch `the_one.mcp.oauth.build_oauth_provider_for_source` on the package;
   - patch `the_one.mcp._pool.get_connection` / `get_encryptor` and the resolver's own DB imports;
   - pin `the_one.mcp.MCP_DEFAULT_TIMEOUT_SECONDS` at 10 s or more for timing tests;
   - the `tests/_mcp_pool_helpers.py` helpers;
   - grep for pins of the old behaviour before the leg is `ready`.
3. **Fix squawk 0445** (the shell-write hook misses sibling worktrees) before the next flight that runs its crew in a worktree, since worktree flights are now routine here.
4. **Write the "never await a refusing connect on a long-lived task" rule** into agents.md "Project Conventions" until 0446 lands.
5. **For the next OAuth HAT, reuse the scratch-instance stale-token technique** (scramble stored tokens, keep the registration) and consider promoting it to a documented dev helper, so no HAT depends on a provider-side revoke.

## Action Items
- [ ] Squawk 0445: the shell-write hook misses sibling worktrees (logged, deferred)
- [ ] Squawk 0446: a refused MCP connect logs a cross-task cancel-scope traceback (logged, deferred)
- [ ] Squawk 0447: `_resolved_count` in `mcp_oauth_flow.py` is never pruned (logged, deferred)
- [ ] Squawk 0448: agents.md MCP/OAuth test fixture checklist and the refusing-connect rule (logged, deferred)
- [ ] Next quiet-host `--parallel 3` run: record browser lane budgets (deferred at this debrief)
- [ ] Follow-up design, not a squawk: the start flow cannot reproduce a step-up or per-method refusal (the known limitation); handle when a step-up flow is planned
