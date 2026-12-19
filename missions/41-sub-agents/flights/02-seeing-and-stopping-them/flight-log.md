# Flight Log: Seeing and stopping them

**Flight**: [Seeing and stopping them](flight.md)

## Summary

Planning. Branch `flight/02-seeing-and-stopping-them` cut from `main` at `6bb6e16b`.

### Flight Director Notes

- 2026-12-19: design started after squawk 0518 (PR #450, not yet merged) added the "sibling surfaces" and "enumerating tests" checks to the design crew prompts. The Architect is given those checks in its spawn prompt either way.
- Code survey at `6bb6e16b` (read-only Explore crew): findings feed the Reconnaissance Report below and the flight's Citation Audit.
- Operator, 2026-12-19: accepted the Flight Director's leanings on the seven design questions (frame then re-read; tool-line entry; Stop all stops sub-agents only; "Waiting for the model"; running tokens, no error kind; work-header counts; HAT and behavior test).
- Architect cycle 1 (Opus): approve with changes. Two high (tool-call ids repeat, so match by the result's handle; the dock's set of runs undefined), nine medium (file names, header slot, `?after=` decode rule, frame sending off the slot path, focus and announcements, the view's lifecycle and leg split, guide word limits, dock height, a restart mid-run in the behavior test) and smaller corrections. All applied; legs split 3 → `03-subagent-view` and `04-tool-line-and-header`.
- Operator, 2026-12-19, on the Architect's questions: the view hides the dock; a reply arriving while the view is open does not mark the chat unread; the view does not persist across navigation; the pieces with no board are approved by screenshot in both themes before leg 4's review.
- Architect cycle 2 (Opus): approve with changes. One high: the manager forgets a run at `_release`, so `?current=1` needs a per-chat turn record that survives `end_turn` (cleared by the next turn's first start, stop-all, reset, delete). Medium: the view needs its own renderer over a view-only context (the chat's turn-work instance would take over the parent's live turn); the name button belongs on the result line, with a click-time lookup. Low: orphan endings need their chat id; the `?after=` rule moved into DD4; behavior-test timing. All applied. Flight Director decisions: a sign-in resume turn replaces the chat's set; leg 1 verifies that a clean SIGTERM with open sockets drains (DD12). Two cycles used; no third.

## Reconnaissance Report

Source: [Flight 1 debrief](../01-the-engine/flight-debrief.md), Technical observations and Recommendations 1, 2, 3 and 6, plus the mission's open questions marked Flight 2. Walked against `6bb6e16b`.

| Item | Classification | Evidence | Recommendation |
|---|---|---|---|
| R1. GleepGlorp's agent view lacks the sub-agents setting | confirmed-live | `the_one/gleepglorp/view_agents.py` detail returns `rich_visuals`, `self_configuration`, nothing for `subagents_*`; guide `agents.md` names neither | In scope (sibling-surfaces table) |
| R1b. Other sibling surfaces | partially-satisfied | Agent drawer shows it (`agent-drawer-parts.js::subagentsGroup`); Tools tab section; guide `agent-tools.md` `## Sub-agents`; Settings › Prompts shows the prompt. Agents list shows no sibling setting | Decide each surface in the flight's table |
| R2. Make-room leg for `app.py` / `api.py` | partially-satisfied | Both still at ceiling (4041 / 4856 = ALLOWANCE). But a per-run stop route fits in `interfaces/web/subagents_api.py` (router included at the end of `api.py`), and a push can use `the_one.sessions.broadcast_to_session` from the manager without touching `app.py` | Make-room only if a design choice needs a line in either module (e.g. a WS action); otherwise none |
| R3a. Error `reason` is free text with no kind | confirmed-live | `subagents/driver.py` writes the exception text, clipped to 500 | Design decision |
| R3b. Detail route uncapped; `?after=` re-renders every step | confirmed-live | `subagents_api.py::get_chat_subagent` renders all steps, then drops seq ≤ N | Fix in flight (the view polls or refetches it) |
| R3c. Tokens only at the ending | confirmed-live | `manager._finish` → `driver.summarize` → `end_run`; running rows show 0 | Design decision |
| R3d. "Started, nothing yet" | confirmed-live (derivable) | No first-output time; `state == 'running' and step_count == 0` reads it. Steps stored per whole message, not per chunk | Design decision (dock wording) |
| R3e. `stopped_with_turn` vs `interrupted` wording | confirmed-live | Clean stop: `shutdown_drain` → `stopped_with_turn`; crash: startup sweep → `interrupted` (`manager.py` `SWEPT_REASON`) | Word both in the dock's states |
| R3f. `stopped_by_operator` is never written | confirmed-live (new) | Only in `manager.py` STOP_STATES and `results.py`; no route stops one run | The per-run stop writes it |
| R6. Behavior test for the round trip | confirmed-live | No spec under `tests/behavior/` for sub-agents | Author at design |
| OQ. "Working" in the Chats list: live or stored | already-satisfied for Flight 2 | `busy` = `is_session_busy` (`sessions/_locks.py`); `end_turn` runs in the turn's `finally`, so no sub-agent outlives its turn in Flight 2 | Read live; Flight 3 revisits when runs outlive the turn |
| OQ. Live and after-reload reading | confirmed-live | No sub-agent WS frame exists; the browser sees only the parent's tool frames | Design decision |
| Squawk 0515 | out of scope | Flight 1 already stops a deleted chat's sub-agents; the turn cancel is engine-side | Leave for Flight 3's deleted-chat question |
| Squawk 0516 | conditional | Touched only if the dock or view is built from `App.ui.section` | Note in leg design |
