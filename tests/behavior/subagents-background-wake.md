# Behavior Test: Sub-agents left running wake the agent

**Slug**: `subagents-background-wake`
**Status**: ready
**Created**: 2026-12-20
**Last Run**: never

## Intent

Verifies Mission 41 Flight 3 end to end against a real server, two real providers and a real
browser: an agent with sub-agents on replies while sub-agents it started run on; the composer is
free, the dock lists them with a Background badge and the Chats list in a second window says how
many run; when one returns the agent takes a turn on its own, marked "Sub-agent returned",
and its reply makes the chat unread in a window that is elsewhere; a sub-agent that returns while
the agent answers a new message from the operator is taken inside that same turn; the check-in
wakes the agent while one still runs; and the operator stops background sub-agents from the dock
without starting a turn. Unit and browser tests cover each piece on the mock provider; only real
models give the real ordering (a slow local sub-agent outliving the reply, a return landing in
the middle of another answer), which is what this flight changes.

Drafted at the flight design (DD16). The selectors and copy below were read from the shipped build when the `06-hat` leg was designed (2026-12-20). Run by the Flight Director in the `06-hat` leg.

## Selectors and copy

Read from `docs/ui-testid-registry.md` and the shipped code. Test ids are `data-testid` values; accessible names are what an accessibility-tree read shows. The Flight 2 selectors for the dock, the view and the tool line are in `subagents-watch-and-stop.md` "Selectors and copy" and still hold.

| Thing | Test id | Words |
|---|---|---|
| The Background badge | `subagent-dock-badge` | "Background", text beside the line's name button (not inside it), on a live line the agent left running after its reply |
| The dock header while every live line is background | `subagent-dock-header` | "Sub-agents · N running in the background" (a mixed set reads plain "· N running") |
| The cap line | `subagent-dock-cap` | "{agent} stopped continuing on its own. Sub-agents that return are handed over with your next message." |
| The returned line, one run | `chat-subagent-wake-line` (`data-kind="returned"`) | one left-aligned muted line, "Sub-agent returned: {name} · {time}". The name is drawn as inline text but is a button named "Open {name}" (`data-handle`) that opens the run's view. Re-authored after HAT fix 1, 2026-12-20: there is no chip and no "finished" |
| The returned line, several runs | `chat-subagent-wake-line` (`data-kind="returned"`) | "N sub-agents returned · {time}" |
| The check-in line | `chat-subagent-wake-line` (`data-kind="checkin"`) | "Check-in · N sub-agent(s) still running · {time}" |
| The Chats list row | the row's meta text | "{agent} · N sub-agent(s) running"; unread shows over it, working shows only while a turn runs |

The wake and check-in lines replace the stored message's bubble: the message's own text (for the model) is not drawn. Its first line is "Sub-agents you left running have returned." or the check-in's, and it names handles (`s1`), names, models, times and fixed words only. An http read of the chat's messages shows it, marked `subagent_wake`.

## Preconditions

- A dedicated dev instance per CLAUDE.md "Behavior-test credential convention": a port of 8490
  or higher, a scratch data directory under `$HOME`, `THE_ONE_DEV_MODE=true`, started from a
  scratch working directory with `exec`, PID recorded and confirmed with `ss -ltnp`. Never 8484,
  8485 or the default data directory.
- **`THE_ONE_SUBAGENT_CHECKIN_SECONDS=120`** in that instance's environment, so step 8's
  check-in arrives within the run.
- The credential file exists in the scratch data directory (`the-one rotate-api-credential`).
- Two providers set up **by the operator** on that instance (keys are secrets): provider A (a
  fast model the plan accepts, for example Claude Haiku 4.5 on a plan token) and provider B (a
  slower local model, for example Ollama with a tool-capable model). The Executor records names
  and models, not keys.
- An agent "Orchestrator" on provider A with read-only file tools on and the switch "Let this
  agent start sub-agents" on with "Running at once" 3, and a scratch workspace holding three
  small text files (`a.txt`, `b.txt`, `c.txt`, a few lines each), the file tools scoped to the
  workspace. Messages give files by **full path** (a bare name resolves against the server's
  working directory and is refused).
- `GET /api/live` answers on the instance's port.

## Observables Required

- browser (DOM state, accessible names, text; two browser contexts: window 1 on the chat,
  window 2 on another chat or the Chats list)
- http (the sub-agents list route and the chat's messages, with the bearer credential)

## Steps

`{provider B slow model}` is a slower local model on provider B, for example `qwen3:4b-thinking-2507-q4_K_M`. In the HAT the instruct model finished the step-8 task before the 120 s check-in. Sub-agent names are the agent's choice; find lines by provider and model. Steps 2 to 4 act on
the same background runs: the Executor performs them in one continuous turn (a report per step).

| # | Actions | Expected Results |
|---|---------|------------------|
| 1 | Mint a handoff and open the app in window 1; mint another and open window 2 on the Chats list. | Both windows load with no error message. |
| 2 | In window 1 start a new chat with Orchestrator. Send: "Start two sub-agents on {provider B model}: one reads {workspace}/a.txt then {workspace}/b.txt (full paths) and summarizes each in a paragraph; the other does the same for {workspace}/b.txt then {workspace}/c.txt. Do not wait for them: reply to me now with one line saying they are running, and continue when they return." | Within 60 s the agent's reply appears and the turn ends: the composer is enabled and the work header is not working. The dock above the composer still lists both sub-agents, each Running (or Waiting for the model) with a "Background" badge. [a11y] The badge is part of each line's text an accessibility-tree read shows. |
| 3 | Look at window 2's Chats list. | The chat's row reads "Orchestrator · 2 sub-agents running" (or 1, if one already returned); it does not show the working dots, since no turn runs (DD10). |
| 4 | Move window 1 to another chat (start a new one, send nothing). | (no judgment) |
| 5 | (Wait point) | Within 5 minutes, window 2's row for the chat turns unread after the agent's follow-up reply (unread shows even if a sub-agent still runs; the row then still reads "· 1 sub-agent running"); the "sub-agents running" text is gone once both have returned. |
| 6 | Return window 1 to the chat. | The transcript shows, after the step-2 reply, one or two "Sub-agent returned" lines (one line reading "2 sub-agents returned" if they came back together); after each, the agent's work shows a `wait_for_subagents` call collecting the named reports, then a reply that uses them. The returned line's text holds no report text. The dock is gone. No error message. |
| 7 | Send: "Start one sub-agent on {provider B model} that reads all three files by full path and summarizes each in a paragraph, and do not wait for it. Then tell me the line counts of {workspace}/a.txt and {workspace}/b.txt yourself, reading them one at a time." | The agent replies; the sub-agent's line shows the Background badge after the reply if it is still running. If the sub-agent returned while the agent was answering, that same turn shows a "Sub-agent returned" line and a follow-up after the answer, and the composer did not become usable in between (one turn). Either way, exactly one "Sub-agent returned" line appears for it before step 8 ends, and no second turn starts for a return already taken. |
| 8 | Send: "Start one sub-agent on {provider B slow model} that reads each of the three files five times, one read at a time, by full path, then summarizes them. Do not wait for it." Then wait up to 3 minutes. | The agent replies and the sub-agent runs on with the Background badge. Within 3 minutes (the check-in interval is 120 s) a check-in line ("Check-in · 1 sub-agent still running") appears followed by a short agent reply, unless the sub-agent returned first (then a "Sub-agent returned" line; record which). |
| 9 | Send: "Start two sub-agents on {provider B model}, each summarizing all three files one read at a time by full path. Do not wait." When the reply ends and both lines show Background, press **Stop all** in the dock. | Both lines read "Stopped by you" within 10 s; no "Sub-agent returned" line and no new agent turn appears in the next 30 s; the composer stays enabled throughout. |
| 10 | Read `GET /api/chat/sessions/{id}/subagents` with the bearer credential. | Every run's state is an ending (none `running` or `waiting`); the step-9 runs read `stopped_by_operator`; the others read `done` (or another ending, which the run log records). |

## Out of Scope

- A restart or quit while background sub-agents run (unit and browser tests cover the
  `interrupted` state and the sweep; the Flight 2 test covers a restart mid-turn).
- The switch turned off, a deleted chat and a reset while background sub-agents run (unit and
  browser tests).
- What a wake turn may write and how it is flagged (unit tests on the taint rule).

## Variants (optional)

- Provider A runs the sub-agents in steps 2 and 7 too (fast returns): step 7 then exercises the
  "returned during the answer" path more often.
