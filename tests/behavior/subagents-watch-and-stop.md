# Behavior Test: Watch, stop and read sub-agents on real models

**Slug**: `subagents-watch-and-stop`
**Status**: active
**Created**: 2026-12-19
**Last Run**: 2026-12-20-13-14-07 (pass, 12 / 12; steps 2 to 5 rerun once)

## Intent

Verifies Mission 41 Flight 2 end to end against a real server, two real providers and a real
browser: an agent with sub-agents on splits a task across two providers; the dock above the
composer shows each sub-agent live, in two windows of the same chat; one is stopped by the
operator while the others run on and the agent carries on with what it has; a sub-agent's whole
work is read in the view, live and after a reload; and after a server restart every ending reads
plainly and none shows as running. It walks the round trip the Flight 1 HAT walked by hand. Unit
and browser tests cover each piece on the mock provider; only real models give real timing
(a local model's slow start, streaming, tool calls that take seconds), which is where the Flight 1
HAT found what the lanes did not.

Drafted at the flight design (DD15); finalized by legs 2 to 4 against the shipped build (the
selectors and copy are in "Selectors and copy" below, read from `docs/ui-testid-registry.md` and
the code). Run by the Flight Director at landing.

## Selectors and copy

Test ids are `data-testid` values; accessible names are what an accessibility-tree read shows.

**The dock** (leg 2; a landmark region named "Sub-agents" above the composer, shown only while a
run is waiting or running):

| Thing | Test id | Words |
|---|---|---|
| The dock | `subagent-dock` | region "Sub-agents" |
| Header and its counts | `subagent-dock-header`, `subagent-dock-title` | "Sub-agents · N running", then "· N waiting" and "· N done" as they apply |
| Stop all | `subagent-dock-stop-all` | button "Stop all sub-agents" (shown while any can be stopped) |
| One line | `subagent-dock-line` (`data-run-id`, `data-state`) | name button (`subagent-dock-name`, opens the view), `model · Provider`, state (`subagent-dock-state`), Stop (`subagent-dock-stop`, named "Stop {name}", on waiting and running lines only) |
| Line states | `subagent-dock-state` | Waiting ("N of N running"), Running (+ tool name or "thinking", elapsed), Waiting for the model, Done ("N tool calls · duration"), Stopped by you, Stopped by the agent, Stopped with the turn, Ended with an error, Needs a sign-in, Reached its step limit, Ran out of room, Stopped when the app closed |
| Ending announcements | `subagent-dock-status` | "{name}: Done", "{name}: Stopped by you" (a polite status node, one per ending seen live) |

**The tool line and the work header** (leg 4):

| Thing | Test id | Words |
|---|---|---|
| A turn's work group | `turn-work` (open its `summary`) | the line reads, for example, "Work · 4 tool calls · 3 sub-agents · 1 stopped" |
| The sub-agent node in the work header | `turn-work-subagents` | While working: "· N sub-agents · N running · N waiting" (a zero part is left out). After the turn: "· N sub-agents" then "· N ended with an error" then "· N stopped" (each only when above zero). The summary's accessible name carries the same counts |
| The sub-agent's name on its result line | `subagent-tool-open` (`data-handle` is `s{seq}`) | a button named "Open sub-agent {name}", inside the `start_subagent` **result** line `Started s{seq} "{name}" on {Provider} / {model}: running.`; the call line `> start_subagent(...)` has no button; a refused start has none |

**The view** (leg 3; replaces the transcript, dock and composer while open; the chat's header,
list row and URL stay):

| Thing | Test id | Words |
|---|---|---|
| The view | `subagent-view` | takes over the chat pane |
| Back | `subagent-view-back` | button "Back to chat" |
| Heading (focus lands here) | `subagent-view-heading` | an `h2` with the sub-agent's name |
| Sub-title and model | `subagent-view-subtitle`, `subagent-view-model` | "Sub-agent of {agent}"; "{model} · {Provider}" |
| State line | `subagent-view-state` | the dock's state words, e.g. "Done · 2 tool calls · 0:09", "Stopped by you" |
| Stop | `subagent-view-stop` | button "Stop {name}", present only while waiting or running |
| Reason | `subagent-view-reason` | the reason text of a run that ended without a report |
| No longer available | `subagent-view-unavailable` | "This sub-agent is no longer available." |
| The work and report | `subagent-view-log` | the task bubble ("Task from {agent} · time"), the work group (`turn-work`), the report bubble ("Report to {agent} · time · duration · N in · N out") |
| Footer | `subagent-view-footer` | "A sub-agent takes its task from {agent} and cannot be messaged." |

Focus after Back: the control that opened the view (the dock line's name button, or the tool
line's `subagent-tool-open` button), else the other of the two, else the composer's input.

## Preconditions

- A dedicated dev instance per CLAUDE.md "Behavior-test credential convention": port **8491**,
  data directory `$HOME/the-one-m41f2-hat`, `THE_ONE_DEV_MODE=true`, started from
  `$HOME/the-one-m41f2-hat/cwd` with `exec`, PID recorded and confirmed with `ss -ltnp`. Never
  8484, 8485 or the default data directory.
- The credential file exists in the scratch data directory (`the-one rotate-api-credential`).
- Two providers set up **by the operator** on that instance (keys are secrets): provider A (for
  example Anthropic, a Claude Haiku model) and provider B (for example a local Ollama server
  with a tool-capable model). The Executor records their names and models, not their keys.
- An agent "Orchestrator" on provider A with read-only file tools on, and a scratch workspace
  holding three small text files (`a.txt`, `b.txt`, `c.txt`, a few lines each). The file
  tools are scoped to the workspace, and the messages in steps 2 and 9 give the files' **full
  paths**: a bare name resolves against the server's working directory, not the workspace, and
  is refused as outside the allowlist (HAT, 2026-12-20).
- A plan-token Claude provider takes only the models the plan allows to third-party apps (an
  older Haiku): pick provider A's model from what the plan accepts.
- `GET /api/live` answers on 8491.

## Observables Required

- browser (DOM state, accessible names, text; two browser contexts on the same chat)
- http (the sub-agents list and detail routes, with the bearer credential)
- shell (the server's process: stop and restart by its recorded PID)

## Steps

Steps 2 to 5 act on the same live runs and 9 to 10 on the same restart: the Executor performs
each group in one continuous turn (a report per step), window 2 joins the chat as soon as its
id is in window 1's URL, and the step-5 wait is watched read-only by the Executor (run
2026-12-20-13-14-07: a light task let the provider-B run end in about 30 s, before window 2 and
Stop could act). Sub-agent names are the agent's choice; find lines by provider and model, not
by name.

| # | Actions | Expected Results |
|---|---------|------------------|
| 1 | Mint a handoff and open the app in window 1. Open agent Orchestrator, Tools tab. Turn on "Let this agent start sub-agents", set "Running at once" to 2, Save. | The section shows the switch on and the limit 2 after Save; no error message. |
| 2 | In window 1 start a new chat with Orchestrator. Send: "Start three sub-agents in parallel, one per file {workspace}/a.txt, {workspace}/b.txt and {workspace}/c.txt (give each the full path as its main file). Each sub-agent reads its main file, then reads the other two files one at a time by full path, summarizes each of the three files in its own paragraph, compares them in a fourth paragraph, and counts the lines of its main file. Run the a.txt one on {provider B model}, the others on {provider A model}. Then wait for all three and give me a table." | Within 60 s the dock appears above the composer with the header "Sub-agents" and its lines; each line shows its name and `model · Provider`; never more than 2 lines read Running or Waiting for the model at once; a line not yet started reads Waiting with "2 of 2 running". [a11y] The dock is a labelled region "Sub-agents"; each Stop is named "Stop {name}". |
| 3 | Mint a second handoff and open the same chat in window 2 (a second browser context). | Window 2 shows the same dock lines in the same states as window 1 (allowing one tick of elapsed time). The Chats list in both windows shows the chat as working. |
| 4 | In window 1, press Stop on the line that is running on provider B (or, if it already ended, on any line still running or waiting). | Within 10 s that line reads "Stopped by you" in both windows; its Stop is gone; the other lines run on; the composer is still in its working state (the turn did not end). |
| 5 | (Wait point) | Within 5 minutes the dock goes away in both windows and the agent's reply appears, with results for the files whose sub-agents finished. The reply's wording is the model's; it is not judged beyond covering those files. The work header reads "· N sub-agents" with N at least 3 (the agent may start a replacement for the stopped one) and notes "1 stopped". |
| 6 | In window 1, open the turn's work and press the name of a finished sub-agent on its `start_subagent` line. | The chat pane shows the sub-agent's view: its name as the heading, "Sub-agent of Orchestrator", its model and provider, the task bubble "Task from Orchestrator", its tool calls, and the report with time, duration and tokens in and out (both above 0). The composer's place says it cannot be messaged. The chat's list row and URL are unchanged. [a11y] Focus is on the view's heading. |
| 7 | Press "Back to chat". | The transcript and composer are back where they were; focus is on the name button that opened the view. No error message. |
| 8 | Open the stopped sub-agent's view from its tool line. | It reads "Stopped by you" and shows the work it did before the stop (at least its task; any tool calls it made). |
| 9 | In window 1 send: "Start two sub-agents on {provider B model}: each reads {workspace}/a.txt, {workspace}/b.txt and {workspace}/c.txt one at a time (full paths) and summarizes each file in a paragraph. Wait for both." | Within 60 s the dock shows two lines, Running or Waiting for the model. |
| 10 | While both lines still show in the dock (the last dock capture is taken before the kill), stop the server by its recorded PID (a clean stop: SIGTERM, wait for exit). Start it again the same way, and confirm the new PID owns port 8491. Mint a handoff and reload window 1; mint another and reload window 2. | Both windows load the chat with no dock and no line reading Running or Waiting. The Chats list does not show the chat as working. No error message. |
| 11 | Read `GET /api/chat/sessions/{id}/subagents` with the bearer credential. | Five runs unless the agent started a replacement in step 5: the step-2 runs as left in step 5 (one `stopped_by_operator`, the rest `done`, with tokens above 0 on the done ones) plus the two step-9 runs, which read `stopped_with_turn` (or `interrupted` if leg 1 found that a clean stop does not drain; DD12). None reads `running` or `waiting`. |
| 12 | In window 1, open one step-9 sub-agent's view from its tool line, then press Back, then open the step-4 stopped one. | The step-9 one reads "Stopped with the turn" and shows the work it did before the restart (at least its task). The step-4 one reads as in step 8, after the restart. Back returns to the chat each time with no error message. |

## Out of Scope

- Sub-agents left running after the reply and the wake turn (Flight 3; its own behavior test).
- An unclean stop's "Stopped when the app closed" wording (browser tests cover it with a swept row).
- The reach of a sub-agent (Flight 1, unit tests and the threat model).

## Variants (optional)

- Provider B is a cold local model (unloaded before step 2): the a.txt line reads "Waiting for the model" with a ticking time until its first reply lands.
