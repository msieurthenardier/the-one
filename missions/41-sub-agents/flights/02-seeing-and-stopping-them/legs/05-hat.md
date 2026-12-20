# Leg: hat

**Status**: completed
**Flight**: [Seeing and stopping them](../flight.md)

## Objective

The operator walks the flight's surfaces with real providers and decides keep-or-change for each; the behavior test `subagents-watch-and-stop` passes on the same instance.

## Environment

- Scratch instance: port 8491, data directory `$HOME/the-one-m41f2-hat/data`, `THE_ONE_DEV_MODE=true`, started from `$HOME/the-one-m41f2-hat/cwd` with `exec` (PID recorded in `cwd/serve.pid`, confirmed by `ss -ltnp` and `/proc/<pid>/environ`). Credential created in that directory only.
- Providers set up by the operator (2026-12-20): **Claude Oauth** (`anthropic-plan`) and **Ollama** (local; tool-capable models such as `qwen3:4b-instruct-2507-q4_K_M`).
- Agent **Orchestrator** on Claude Oauth, `claude-haiku-5-5`, tools `read_file`, `list_dir`, `glob`, `grep`, each scoped to `$HOME/the-one-m41f2-hat/workspace` (`a.txt`, `b.txt`, `c.txt`); sub-agents on, limit 5.

## Acceptance Criteria

**Operator walk** (one step at a time; each a state transition with several checks and a negative check)
- [x] Ask the Orchestrator for three sub-agents, one per file, on different providers: the dock appears above the composer with three lines (name, `model · provider`, "Waiting for the model" then a state with what it is doing, elapsed time, Stop); header counts and Stop all; no errors.
- [x] A second browser window on the same chat shows the same dock live. (Operator skipped this step; the behavior test's step 3 covers it.)
- [x] Stop one sub-agent from the dock: it reads "Stopped by you" and leaves the dock; the others go on; the parent's turn goes on. (Behavior test step 4.)
- [x] Open a sub-agent from the dock: the view takes over the pane (Back to chat, heading, state line, the task, the work live); the chat's row and URL do not change. Back returns to the chat at the same place, focus on the opener. (The operator opened the error run's view in run 1; behavior test steps 6 to 8 and 12 from the tool line.)
- [x] After the turn: the turn's work header counts the sub-agents and their endings; each `Started s{n}` line's name opens its view, including a finished run's report. (Behavior test steps 5 and 6.)
- [x] Keep-or-change call recorded for each surface (dock, view, tool line, header). All **kept**: the operator approved the view, the tool line and the header by screenshot (2026-12-20) and called the live UX, including error handling, "quite good"; no change requested.

**Behavior test**
- [x] `/mission-control:behavior-test subagents-watch-and-stop` passes (run log under `tests/behavior/subagents-watch-and-stop/runs/`), or the operator accepts a failure as a known issue with the disposition recorded.

## Walk record

- 2026-12-20, run 1: the operator moved the Orchestrator to `claude-haiku-4-5-20251001` (the plan token allows no Haiku 5.5 through OAuth). The a.txt sub-agent, sent to `claude-haiku-5-5` by the Flight Director's prompt, ended `error` with the plan-refusal reason: the first real error ending on a real provider (covers leg 3's untested gap). The b.txt and c.txt sub-agents passed bare names; `read_file` resolved them against the server's working directory and refused them as outside the allowlist (correct: sub-agents keep the parent's scope; a test-prompt fault, not a flight defect). Operator: "the UX was quite good on the first run including the error handling."
- Run 2 (full paths, Haiku 4.5 and Ollama): "ran perfectly" (operator). Dock, endings and reports **kept**.
- Step 2 (two windows, Stop one): **skipped by the operator**. The behavior test covers both (its steps on a second browser context and on Stop).
- Behavior test `subagents-watch-and-stop`, run 2026-12-20-13-14-07: **pass, 12 / 12** (`tests/behavior/subagents-watch-and-stop/runs/2026-12-20-13-14-07.md`). Steps 2 to 5 were rerun once after the Executor's timing error (a light task let the Ollama run end in about 30 s); the rerun used a heavier task with window 2 joining on the chat id. The spec now says so. Real-provider confirmations: the 2-at-once limit, Stop reaching two windows in under a second, a clean restart draining to `stopped_with_turn` (DD12), Back focus every time.
- Seen in passing, not this flight: the constraint refusal's tool result is stored with `is_error: false` though its text starts `[error] [constraint]`; the provider's model list offers Haiku 5.5 that the plan token then refuses. Debrief squawk candidates.

## Fixes

Look-and-feel fixes ride the inline protocol (a Developer spawn, the standard gate). A request that adds behavior goes through the fix-vs-feature gate first; a fix that spans more than one surface gets a light Developer design review before its implementing spawn. A change to a pinned id, route or shape in the behavior spec (DD15) is a spec re-author, not an inline fix.
