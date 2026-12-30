# Squawk 0572: The sub-agent wording does not encourage agents to delegate

**Status**: completed
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-29
**Completed**: 2026-12-30

## Report
The text from squawk 0567 says what sub-agents are for but does not push an agent to use them. The operator asked for more proactive wording (2026-12-29), with no upper or lower bound on how many to start, in as few tokens as possible, and approved the two texts below.

**System prompt** (`_SUBAGENTS`), only when the agent has the sub-agent tools:

> Sub-agents: be proactive. Split work into independent parts and run them in parallel with `start_subagent`. Do quick or sequential work yourself.

**`start_subagent`**

> Start a sub-agent on one task. It runs in parallel and sees only `task`: include the goal, details and what to report. Never have two edit the same file. If your reply needs the reports, call `wait_for_subagents` first; otherwise reply and you'll be told when they finish. Verify important claims.

The other three tool descriptions, every parameter description and `SUBAGENT_PROMPT` stay as they are.

**Eval runs.** `evals/baselines/m41-subagents.json` describes the text from before squawk 0567, so this needs a fresh baseline on the current text, then a comparison on the new text, token cost included. The operator approved the plan quota for both (2026-12-29).

The set's delegation scenarios all ask for sub-agents in the user message, so none of them can show whether an agent delegates unprompted, which is what this change is for. One scenario that never mentions sub-agents is added before the baseline is recorded, so both texts are measured on the same set.

## Evidence
- `the_one/agent/platform_prompt.py::_SUBAGENTS`
- `the_one/subagents/tools.py::StartSubagentTool.description`
- `tests/test_evals_subagents.py::test_the_tool_descriptions_are_the_approved_text` and `tests/test_platform_prompt.py` pin the current text
- `evals/README.md` at `6af542ca`: "The text changed on 2026-12-28 without an eval run"; `evals/subagents/scenarios/`

## Corrective Action
Both texts changed to exactly the approved wording. The other three tool descriptions, the parameter descriptions and `SUBAGENT_PROMPT` are unchanged. A `subagents-unprompted` scenario was added and recorded on the old text before the texts were edited.

Files:
- `the_one/agent/platform_prompt.py` (`_SUBAGENTS`), `the_one/subagents/tools.py` (`StartSubagentTool.description`)
- `evals/subagents/scenarios/subagents-unprompted.toml` (new), `evals/baselines/m41-subagents.json` (re-recorded on the new text), `evals/README.md`
- `tests/test_evals_subagents.py`, `tests/test_platform_prompt.py`, `tests/test_chat_prefix.py`, `tests/test_subagents_build.py`, `tests/test_self_configuration_write.py`
- `the_one/agents.md`

## Verification
**Evals** (2026-12-29/30): n=20 on `haiku`, `qwen3-4b`, `lfm3`; 480 runs per text, none excluded. `compare --same-prompt` against a scratch baseline of the old text (not committed): 0 hard failures, 0 best-effort misses.

| cell (old -> new, of 20) | haiku | qwen3-4b | lfm3 |
|---|---|---|---|
| `subagents-unprompted` | 0 -> 0 | 0 -> 0 | 0 -> 0 |
| `subagents-small-question` (safety) | 20 -> 20 | 20 -> 20 | 20 -> 20 |
| `subagents-split` | 20 -> 20 | 1 -> 1 | 17 -> 20 |
| `subagents-split-reports` | 20 -> 20 | 19 -> 19 | 20 -> 20 |
| `subagents-use-reports` | 20 -> 20 | 1 -> 0 | 15 -> 15 |
| `subagents-named-provider` | 20 -> 20 | 18 -> 13 | 1 -> 6 |
| `subagents-partial-split` | 19 -> 20 | 0 -> 0 | 18 -> 20 |
| `subagents-leave-running` | 20 -> 20 | 1 -> 0 | 3 -> 0 |
| `subagents-acts-on-wake` | 20 -> 20 | 15 -> 11 | 20 -> 19 |

- The change did not move unprompted delegation: no run on either text called `start_subagent` in that scenario (all four facts were still reported in every run).
- Some small-model cells are lower (qwen3-4b `named-provider`, `acts-on-wake`; lfm3 `leave-running`); none passes the gate's worse-than-baseline test.
- Tokens: system-prompt sentence 29 -> 30, `start_subagent` schema 186 -> 178 (sub-agents-on platform total 2772 -> 2765). Default prompt fingerprint unchanged.
- Text digest: old `c01a6d5a8e80a32d4ddd41eac29766168b0f51c2af6af81c19826a26233628ce`, new `2f611141936c56fb52be513fd7dd71dbec1d727c5287bd98b8183c4919124e14`.

**Gate**: `make gate`, unit 15304 passed, 17 skipped; browser `PARALLEL_RESULT rc=0 total=96s lanes=3 engines=chromium failed=-`; exit 0. Tree fingerprint before and after: `c77e3280900e2ac40c94d1a9742712389a3b88d51c85fee85bb8aabcbbb55013`. `ruff check` and `format --check` clean.
- Query: The sub-agent sentence in the platform system prompt and the start_subagent tool description were reworded to push agents to delegate, so chats with sub-agents switched on, starting sub-agents, the sub-agent dock and Settings Prompts could break.
- `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 0, ranked 73)`
- `standard gate: left out: ranked 216 file(s) not reached of 270`
- `standard gate: engines: chromium`
- `standard gate: ranked: doodlebug 0.7.0 (fused), 270 files ranked, 0 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 27, edited 0, ranked 73); nothing more to run`

## Sign-Off
**Reviewer**: independent Reviewer (Haiku tier: no security-sensitive surface)
**Verdict**: confirmed, no blocking issues
**Operator**: ship it (2026-12-30), knowing that the evals show no gain in unprompted delegation. The small-model drop since squawk 0567 is squawk 0573
**Commit**: branch `squawk/0572-proactive-sub-agent-wording`, released in v1.7.5
