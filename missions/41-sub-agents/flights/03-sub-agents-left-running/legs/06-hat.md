# Leg: hat

**Status**: completed
**Flight**: [Sub-agents left running](../flight.md)

## Objective

The operator walks the flight's surfaces with real providers and makes a keep-or-change call on each, including the pieces with no board. The behavior test `subagents-background-wake` passes on the same instance.

## Environment

- **Scratch instance:**
  - port 8491;
  - data directory `$HOME/the-one-m41f3-hat/data`;
  - `THE_ONE_DEV_MODE=true` and `THE_ONE_SUBAGENT_CHECKIN_SECONDS=120`;
  - started from `$HOME/the-one-m41f3-hat/cwd` with `exec`. The PID is recorded in `cwd/serve.pid` and confirmed with `ss -ltnp` and `/proc/<pid>/environ`.
  - Never 8484, 8485 or the default data directory.
- **Credential:** created in that directory only (`the-one rotate-api-credential`). The Flight Director never prints it.
- **Providers:** set up by the operator on this instance, since keys are secrets:
  - **Claude Oauth** (`anthropic-plan`, Claude Haiku 4.5; the plan refuses Haiku 5.5);
  - **Ollama** (a tool-capable local model such as `qwen3:4b-instruct-2507-q4_K_M`).
  - Re-checked when the walk starts: sign-ins can expire.
- **Agent:** **Orchestrator** on Claude Oauth Haiku 4.5.
  - Tools: `read_file`, `list_dir`, `glob` and `grep`, each scoped to `$HOME/the-one-m41f3-hat/workspace` (`a.txt`, `b.txt`, `c.txt`).
  - Sub-agents on, "Running at once" 3.
  - Messages give files by full path.

## Acceptance Criteria

**Operator walk.** One step at a time. Each step is a state transition with several checks and one negative check.
- [x] **[idle] → [left running].** Ask the Orchestrator for two slow sub-agents on Ollama and a reply now.
  - The reply ends and the composer is free.
  - The dock stays, each line with a **Background** badge, and the header reads "· 2 running in the background".
  - No error message.
- [x] **[left running] → [woken].** Wait.
  - A "Sub-agent returned" line appears (one per return, or "2 sub-agents returned").
  - The agent's work then calls `wait_for_subagents` and replies using the reports.
  - The dock leaves once nothing runs. The line's name button opens the run's view.
  - No error message.
- [x] **[check-in].** Start one long sub-agent and do not wait for it.
  - Within about 2 minutes a "Check-in · 1 sub-agent still running" line and a short reply appear.
- [x] **[Chats list].** With a sub-agent left running, look at the chat's row in the Chats list, from another chat or a second window.
  - It reads "Orchestrator · N sub-agent(s) running".
  - When the wake's reply lands while you are elsewhere, the row turns unread.
- [x] **[Stop all].** Leave two running, then press Stop all in the dock.
  - Both read "Stopped by you".
  - No "Sub-agent returned" line and no new turn.
  - The composer stays free.
- [x] **Pieces with no board,** reviewed on screen in both themes and in the smallest window:
  - the check-in line;
  - the dock header's background wording;
  - the Background badge, its border and text contrast, and how the line wraps at the smallest width (the Accessibility Reviewer's notes);
  - the cap line.
    - Reaching it needs 20 self-started turns in a row, so it is shown on the dev instance with the mock provider, or through the dock's contract test's screenshot, whichever the operator prefers.
    - Its wording is "{agent} stopped continuing on its own. Sub-agents that return are handed over with your next message."
- [x] A keep-or-change call is recorded for each surface:
  - the returned line;
  - the check-in line;
  - the badge;
  - the header;
  - the cap line;
  - the list text.

**Behavior test**
- [x] `/mission-control:behavior-test subagents-background-wake` passes, with its run log under `tests/behavior/subagents-background-wake/runs/`. Alternatively, the operator accepts a failure as a known issue, and the disposition is recorded.

## Fixes

- Look-and-feel fixes ride the inline protocol: a Developer spawn, then the standard gate.
- A request that adds behavior goes through the fix-vs-feature gate first.
- A fix that spans more than one surface gets a light Developer design review before its implementing spawn.
- A change to a selector or wording in the behavior spec's "Selectors and copy" means re-authoring the spec, not an inline fix.
- A change to platform prompt text (the wake or check-in sentences, the tool text) needs an eval run against the new baseline, so it is a feature, not a fix.

## Walk record

- 2026-12-20, setup:
  - The operator set up the providers **Claude OAuth** (`anthropic-plan`) and **Ollama**.
  - The Flight Director created **Orchestrator** through the API:
    - `claude-haiku-4-5-20251001`;
    - `read_file`, `list_dir`, `glob` and `grep`, each with `path_allowlist` = the workspace;
    - sub-agents on, limit 3.
- Steps 1 and 2 (**[idle] → [left running] → [woken]**): **pass**, per the operator ("that was pass").
  - Stored record, chat `17a40cff…`:
    - two `start_subagent` calls on Ollama `qwen3:4b-instruct-2507-q4_K_M`;
    - the reply "Both sub-agents are running (s1 and s2)."
  - Both runs ended `done` in about 9 s and returned together.
  - One wake message followed, marked `{"kind":"returned","handles":["s1","s2"]}`, holding only handles and names.
  - Then one `wait_for_subagents` call collected both reports, and a reply used them.
- Step 3 (check-in): **not exposed**. The one sub-agent returned before the 120 s check-in, so a "Sub-agent returned" line appeared instead. To be retried with a slower sub-agent.
- Step 3 retry (check-in): **pass** (operator, with a screenshot).
  - The sub-agent ran on `qwen3:4b-thinking-2507-q4_K_M`.
  - The operator also sent "whats 2+2" while it ran. That turn answered normally, with no wake inside it.
  - At 10:30 the line "Check-in · 1 sub-agent still running · 10:30 PM" appeared, followed by a short agent reply ("I'll carry on for now…").
  - The dock read "Sub-agents · 1 running in the background", with the **Background** badge, "Running · thinking · 2:49" and Stop all.
  - The check-in line is still centered in the screenshot; HAT fix 1 applies to it as well.
- Step 4 (Chats list): **pass** (operator: "row showed 1 sub-agent running then unread"). The list text is kept.
  - In the first run, the unread dot came from the check-in's reply before the return; the operator calls that fine.
  - A second run, watched to the end, worked as expected: the row read "1 sub-agent running" and then turned unread after the return.
- Step 5 (Stop all): **pass** (operator).
- Cap line: **kept on its wording alone**. The operator chose "Wording only" and did not view it on screen.
- Dock header and Background badge: kept, as seen in the step-3 screenshot (dark theme).
- **Keep-or-change, the returned line: CHANGE** (operator: "it kinda looks like a button with 3 different text shapes. Should be left justified and more consistently formatted as a subtle message").
  - The screenshot shows a centered line in three styles: the "Sub-agent returned" chip, then the name as a ghost button, then muted "finished · 10:24 PM".
  - Flight Director call: a **look-and-feel fix**, on one surface (the transcript's wake and check-in line), so it takes the inline protocol.
  - The line becomes one left-aligned muted text run in a single style:
    - "Sub-agent returned: {name} · {time}", where the name is still the control that opens the view but is styled as inline text, with no button chrome;
    - "N sub-agents returned · {time}";
    - "Check-in · N sub-agent(s) still running · {time}".
  - The behavior spec's copy is re-authored to match.
- The `continue` observation, checked by the Flight Director: `continue` is the agent loop's existing signal tool for keeping a turn (`agent/core.py::CONTINUE_SCHEMA`). Haiku called it after its "running" line, as if it meant "wait", and then ended the turn with an empty message. That cost one extra model call. It is existing behaviour and not a flight defect. Noted for the debrief.
- HAT fix 1 (the wake line): landed, and the gate passed. The operator reloaded: "looks good", so the new line is **kept**.
  - The behavior spec's copy was re-authored by the Flight Director: the returned line's words, and a slow model for step 8.
  - Code Reviewer (Haiku, UI-only) and Accessibility Reviewer (Sonnet) spawned. The name is now a button styled as inline text.
- HAT fix 1 reviews: code (Haiku) **[HANDOFF:confirmed]**, accessibility (Sonnet) **[HANDOFF:confirmed]**.
  - The accessibility review found no non-hover cue that the name is a control. That is not an AA failure.
  - The operator was asked ("wait...its a button?"), had the choice explained, and chose **"Keep as is"**: clickable, plain-looking, underlined on hover.
  - Nits accepted: the inventory row's class column does not list `ui-notice--wake`; one `.chip` count assertion is duplicated between the two flow files.
- HAT fix 1 commit: the tree minus `tests/behavior/` hashes to the gate's `8326c4e6…`, so the post-gate difference is the Flight Director's spec edit alone. The commit is checked against the full value `e9442bc2…`.
- HAT fix 1 committed as `2a304cf3` and pushed.
- Badge in the light theme and a narrow window: **kept** (operator: "badge looks fine in light and narrow"). Every surface now has a call: the returned line changed then kept; the check-in line, badge, header and list text kept; the cap line kept on its wording.
- Behavior test `subagents-background-wake` started, 2026-12-21.
- Behavior test `subagents-background-wake`: **pass**, 9 of 9 checkpoints (run log `tests/behavior/subagents-background-wake/runs/2026-12-21-14-04-12.md`; live mode, Executor and Validator Sonnet).
  - Steps 2 to 6 ran twice. In attempt 1 the slow model outlasted the 120 s check-in, and the check-in turn collected both reports, so step 6 had no returned wake to judge. Attempt 2 used the instruct model with a task of about 30 s and passed steps 2, 3, 5 and 6.
  - Step 8 reached the check-in; in its turn the agent stopped the run itself (`stopped_by_agent`), which the check-in text offers.
  - Not exercised: a return landing during the agent's answer (step 7 returned after it), and the merged "N sub-agents returned" line (the runs returned 5 s apart). Both are covered by the flight's browser and unit tests.
  - The Executor breached the no-pattern-kill rule once (`pkill` on its own script's name; no other process touched), the second behavior run in a row to do so. A debrief item.
  - The Validator's spec-quality notes are in the run log, for the debrief.
- HAT instance stopped (PID 2853509) after the run, at the operator's request.
- Observation to check after the walk (original note): the step-1 turn's last assistant message calls a tool named `continue`. Its result is "Waiting for sub-agents s1 and s2…", and an empty assistant message follows. Not a flight surface.
