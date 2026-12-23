# Flight Debrief: Current Claude and OpenAI SDKs

**Date**: 2026-12-23
**Flight**: [Current Claude and OpenAI SDKs](flight.md)
**Status**: landed (debriefed on the branch, PR #459)
**Duration**: 2026-12-23 (one day, charter to landing)
**Legs Completed**: 3 of 3 (`plan-token-check`, `move-both-sdks`, `live-check`)
**Plugin version**: mission-control 2.0.0

Sources: the flight log and spec; a Developer interview and an Architect design review (both Sonnet, read-only); the Flight Director's checks of the code. No operator interview: the log holds every ruling.

## Outcome
The objective was met. The app runs on `anthropic` 2.23.0 and `openai` 3.74.1, and the operator's three accounts work on them.

| Charter criterion | Result | Note |
|---|---|---|
| Current versions | Met | Both locked, with `<3` and `<4` ceilings. Only `jiter`, `truststore` and `distro` (removed) moved with them. |
| Clean Claude requests | Met | No `temperature` on any Claude type, checked at the transport. The live log shows no retry. |
| Providers still work | Met | Wire tests cover every type. Live: Claude plan, Claude API key and OpenRouter. Not checked live: OpenAI directly, and an OAuth token refresh. |
| Soak rule written down | Met | `CLAUDE.md`, Conventions, with the operator's waiver. |

**Was a sortie the right vehicle?** Yes. It had one outcome and one cluster of decisions: how our code meets the two SDKs. The three legs passed the soft limit of two, but one was a single message and one was the operator's check.

## Findings

**What worked**
- **The plan-token check as its own first leg.** One approved message settled the only premise that could have reversed the version choice, before any edit.
- **Two design reviews, each finding a serious problem before any code.**
  - The Architect found that the new SDKs let `*_CUSTOM_HEADERS` override our credential.
  - The leg 2 review found that openai 3.x drops the response body from its error text. An OpenRouter context-length error would then have been read as "this model can't take images".
- **The live check confirmed the second fix with real traffic.** The 429 and 402 errors kept OpenRouter's full cause.

**What did not**
- **Two isolation breaches, one cause.** No run was required to be cut off from the network except browser runs and gates.
  - Falsifying the port guard sent four requests towards 8484 and 8485, one kind being "quit the window". All timed out and none carried a credential.
  - The first run after the SDK move sent four dummy-key requests to `openrouter.ai`, because the fakes still patched only `httpx`.
  - The spec foresaw the second risk (DD6) and still set no isolation rule. A dependency move changes which library carries traffic, so existing fakes and guards can silently stop applying.
- **DD12 first claimed "our matchers still work" on Claude's error text alone.** It had no Citation Audit row. Running the same error bodies through the old and new versions of each SDK would have caught it at design.
- **The SDK audit checked that names exist, not what they hold.** `MODEL_NONSTREAMING_TOKENS` is still there but lost its Opus 4.1 entry, which changed a limit for non-streamed replies.
- **The design missed a frozen file.** `tests/test_evals_freeze.py` pins the digest of `evals/judge.py`, which DD1 changes.
- **The live check's first step was wrong.** The Flight Director suggested Sonnet 5.6 for the Claude plan account, which the plan refused. The app's own message says older Haiku models are the most likely to work.

**Technical debt**
- **Private SDK state.** `llm/_sdk_clients.py` assigns `client._custom_headers`. The wire test catches a rename when we re-lock, but an install resolved from the version ranges would set a dead attribute in silence. Neither catches a new environment variable.
- **New OpenAI-SDK call paths must remember the restored error text** (`llm/_openai_errors.py`). Nothing enforces it.
- **Not falsified:** the no-`temperature` wire test, the strip and plan-translation tests, the image-refusal test and the `doctor` probe tests.
- **The Haiku eval baselines are not comparable** until they are re-run (needs quota approval).

**Test metrics** (reused from the last standard gate, on the tree committed as `0383ec3c`; only `sorties/` Markdown changed before this debrief)
- Unit tier: 14,806 passed, 17 skipped. Sortie 32 had 14,709 passed and 42 skipped, 25 of them from its worktree; adjusted for those, this flight adds 72.
- Browser: 100 items (floor 38, ranked 62) in both engines, `PARALLEL_RESULT rc=0 total=67s lanes=3`. Sortie 32: 71 s for the same count.
- Unit and whole-gate wall time: not recorded. Lane budgets: not measured (no release gate). No flakes seen.

## Methodology Observations
Plugin version 2.0.0 throughout.

1. **Flight design has no check for an upgraded dependency's behaviour, only for its interface.** (Skill: flight, code interrogation and Citation Audit, used by sortie step 4.)
   - What happened: the audit verified signatures, credentials and symbols on the new SDK versions. A claim about error text was written as a design decision without evidence.
   - Expected: every "still works" claim about a dependency has a row, backed by the same input run through both versions.
   - Cost: a high-severity finding at leg review and one rewritten decision. No code rework.
2. **The gate-tier wording left iteration and falsification runs without an environment rule.** (Skill: agentic-workflow 2b, with the project's crew file.)
   - What happened: the crew prompt names isolation only for browser runs and gates, and the leg spec repeated that.
   - Expected: the environment rule covers every test run.
   - Cost: two breaches of charter constraints, reported to the operator. No harm found. First seen in this project.

## Action Items
- [ ] Squawk 0541: a factory unit test calls the real OpenRouter (defect, routine)
- [ ] Squawk 0542: the port guard's own tests can reach the operator's app (defect, routine)
- [ ] Squawk 0543: the crew prompts isolate only browser runs and gates (servicing, routine)
- [ ] Next sortie (other packages), before any version moves:
  - Decide how test runs are cut off by default: `run-tests.sh` isolating unless told otherwise, or a `conftest.py` guard that refuses non-loopback connections. This needs design, so it is not a squawk.
  - Make `build_client` fail when `_custom_headers` does not exist. It touches credentials, so it is not a squawk.
- [ ] Next sortie, design:
  - One sortie for the runtime packages, with legs grouped by what could fail: web stack, `mcp`, `cryptography` (stored secrets still decrypt), the rest. A package that needs real code changes drops out.
  - `ruff` and `playwright` as separate squawks. Both are exact pins with side effects: `ruff` is also pinned in `.pre-commit-config.yaml` and two workflows, and `playwright` moves the browser binaries.
  - Inventory exact pins, private imports, packaging pins and digest-freezing tests before the design.
  - Compare the generated tool schemas before and after. A `pydantic` or `mcp` change there would trigger the prompt-eval rule.
  - Ask the operator whether to run `make gate-release` once for it. The standard gate leaves most browser files unrun, and the web stack touches all of them.
  - Plan for `uv sync --frozen` removing packages that are not in the lock.
- [ ] Every later bump of either SDK, minor ones included: compare which environment variables it reads, and re-run `tests/test_sdk_credentials.py`
- [ ] Before the next platform prompt change: re-run the Haiku eval baselines (operator approves the quota)
- [ ] Next release: carry the DD13 release notes, and check the Windows and macOS packages' `doctor`
