# Squawk 0573: The short sub-agent text may have made small local models worse at delegating

**Status**: open
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-30
**Completed**: —

## Report
Small local models scored much lower on several sub-agent evals with the short text (squawks 0567 and 0572) than with the long text before it. This is a comparison by hand, not a gated result: the scenario set changed (one scenario added) and Ollama went from 0.40.25 to 0.40.26 between the runs. Squawk 0567 shipped without an eval run, so nobody saw it then.

Passes of 20:

| cell | model | long text (before 0567) | 0567 text | 0572 text |
|---|---|---|---|---|
| `subagents-split` | qwen3-4b | 14 | 1 | 1 |
| `subagents-leave-running` | qwen3-4b | 13 | 1 | 0 |
| `subagents-use-reports` | qwen3-4b | 4 | 1 | 0 |
| `subagents-partial-split` | qwen3-4b | 3 | 0 | 0 |
| `subagents-named-provider` | lfm3 | 8 | 1 | 6 |

Haiku is not affected.

First step: run `subagents-split` on `qwen3-4b` with the long text on today's Ollama. If it still scores about 14, the text is the cause. Restoring part of the old text is then a wording choice for the operator.

## Evidence
- `evals/baselines/m41-subagents.json` at `6af542ca` (long text) and after squawk 0572 (new text)
- `squawks/0572-proactive-sub-agent-wording.md` "Verification"

Related gap: `subagents-unprompted` (0 of 20 on every model, on both short texts) uses four one-line pages, a job the text tells an agent to do itself. It cannot show whether an agent delegates a large job unprompted.

## Corrective Action

## Verification

## Sign-Off
