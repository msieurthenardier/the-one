# Behavior Test: Watch, stop and read sub-agents on real models

**Slug**: `subagents-watch-and-stop`
**Status**: draft
**Created**: 2026-12-19
**Last Run**: never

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

Drafted at the flight design (DD15); finalized by legs 2 to 4 against the shipped build: the
selectors, copy and test ids below are placeholders until then. Run by the Flight Director at
landing.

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
  holding three small text files (`a.txt`, `b.txt`, `c.txt`, a few lines each).
- `GET /api/live` answers on 8491.

## Observables Required

- browser (DOM state, accessible names, text; two browser contexts on the same chat)
- http (the sub-agents list and detail routes, with the bearer credential)
- shell (the server's process: stop and restart by its recorded PID)

## Steps

| # | Actions | Expected Results |
|---|---------|------------------|
| 1 | Mint a handoff and open the app in window 1. Open agent Orchestrator, Tools tab. Turn on "Let this agent start sub-agents", set "Running at once" to 2, Save. | The section shows the switch on and the limit 2 after Save; no error message. |
| 2 | In window 1 start a new chat with Orchestrator. Send: "Start three sub-agents in parallel, one per file a.txt, b.txt and c.txt: each reads its file and summarizes it in a paragraph, then counts its lines. Run the a.txt one on {provider B model}, the others on {provider A model}. Then wait for all three and give me a table." | Within 60 s the dock appears above the composer with the header "Sub-agents" and its lines; each line shows its name and `model · Provider`; never more than 2 lines read Running or Waiting for the model at once; a line not yet started reads Waiting with "2 of 2 running". [a11y] The dock is a labelled region "Sub-agents"; each Stop is named "Stop {name}". |
| 3 | Mint a second handoff and open the same chat in window 2 (a second browser context). | Window 2 shows the same dock lines in the same states as window 1 (allowing one tick of elapsed time). The Chats list in both windows shows the chat as working. |
| 4 | In window 1, press Stop on the line that is running on provider B (or, if it already ended, on any line still running or waiting). | Within 10 s that line reads "Stopped by you" in both windows; its Stop is gone; the other lines run on; the composer is still in its working state (the turn did not end). |
| 5 | (Wait point) | Within 5 minutes the dock goes away in both windows and the agent's reply appears, with results for the files whose sub-agents finished. The reply's wording is the model's; it is not judged beyond covering those files. The work header reads "· N sub-agents" with N at least 3 (the agent may start a replacement for the stopped one) and notes "1 stopped". |
| 6 | In window 1, open the turn's work and press the name of a finished sub-agent on its `start_subagent` line. | The chat pane shows the sub-agent's view: its name as the heading, "Sub-agent of Orchestrator", its model and provider, the task bubble "Task from Orchestrator", its tool calls, and the report with time, duration and tokens in and out (both above 0). The composer's place says it cannot be messaged. The chat's list row and URL are unchanged. [a11y] Focus is on the view's heading. |
| 7 | Press "Back to chat". | The transcript and composer are back where they were; focus is on the name button that opened the view. No error message. |
| 8 | Open the stopped sub-agent's view from its tool line. | It reads "Stopped by you" and shows the work it did before the stop (at least its task; any tool calls it made). |
| 9 | In window 1 send: "Start two sub-agents on {provider B model}: each reads a.txt, b.txt and c.txt one at a time and summarizes each file in a paragraph. Wait for both." | Within 60 s the dock shows two lines, Running or Waiting for the model. |
| 10 | While both lines still show in the dock, stop the server by its recorded PID (a clean stop: SIGTERM, wait for exit). Start it again the same way, and confirm the new PID owns port 8491. Mint a handoff and reload window 1; mint another and reload window 2. | Both windows load the chat with no dock and no line reading Running or Waiting. The Chats list does not show the chat as working. No error message. |
| 11 | Read `GET /api/chat/sessions/{id}/subagents` with the bearer credential. | The step-2 runs as left in step 5 (one `stopped_by_operator`, the rest `done`, with tokens above 0 on the done ones) plus the two step-9 runs, which read `stopped_with_turn` (or `interrupted` if leg 1 found that a clean stop does not drain; DD12). None reads `running` or `waiting`. |
| 12 | In window 1, open one step-9 sub-agent's view from its tool line, then press Back, then open the step-4 stopped one. | The step-9 one reads "Stopped with the turn" and shows the work it did before the restart (at least its task). The step-4 one reads as in step 8, after the restart. Back returns to the chat each time with no error message. |

## Out of Scope

- Sub-agents left running after the reply and the wake turn (Flight 3; its own behavior test).
- An unclean stop's "Stopped when the app closed" wording (browser tests cover it with a swept row).
- The reach of a sub-agent (Flight 1, unit tests and the threat model).

## Variants (optional)

- Provider B is a cold local model (unloaded before step 2): the a.txt line reads "Waiting for the model" with a ticking time until its first reply lands.
