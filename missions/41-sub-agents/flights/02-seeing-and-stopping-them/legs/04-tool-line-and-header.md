# Leg: tool-line-and-header

**Status**: completed
**Flight**: [Seeing and stopping them](../flight.md)

## Objective

Any sub-agent can be opened later from its `start_subagent` result line in the turn's work, where its name becomes a button matched to the run by the handle in the result text; the turn's work header counts the turn's sub-agents ("· N sub-agents", "N running · N waiting" while working, "N ended with an error · N stopped" after); and the guide's `agents.md` and `overview.md` describe the Sub-agents section, the dock, the view and Stop.

## Context

- Flight decisions: **DD6** (the work header words), **DD8** (the tool-line entry, matched by handle), **DD13** (the guide rows), **DD10**, **DD14**, **DD15** (the result's leading `Started s{seq} "{name}"` is a pinned contract).
- Operator (2026-12-19): the tool line's look has no board; it is approved by **screenshot in both themes before the flight review**. Board 1A's name-as-button is the starting point.
- Leg 2 provides the per-chat handle-to-run map in `areas/chat/subagents.js` and the current-set reads; leg 3 provides the view (`open(run)` from the area module) and Back's fallback chain, to which this leg adds "the run's tool-line button". **Re-check both against their landed code before `ready`.**
- Tool-call ids repeat (Ollama `f"{name}_{i}"`; scripted mock ids), even within one turn: the match is by the handle in the result text only. The call and the result are separate `tool` items in the turn's work; the button goes on the **result** item.
- The guide pages are at their limits (`agents.md` 600 of 600 words, `overview.md` 593 of 600; `tests/test_gleepglorp_guide.py` `MAX_WORDS`): the words come from tightening each page's own sentences. No new guide topic (it would change `guide_tool`'s description, platform prompt text).

## Inputs

- Legs 1 to 3 landed (uncommitted).
- `areas/chat/turn-work.js` (tool items for call and result), `areas/chat/transcript.js::buildToolMsg` → `App.ui.message({role: 'tool', text})`, `ui/turn-work.js` (`setActivity` trailing slot, summary `aria-label`, `aria-relevant=additions` log), `ui/message.js`.

## Outputs

- The result line's name button (through a backward-compatible option on `App.ui.message` for a tool message's action, or on the turn-work tool item; the leg picks the narrower seam and records it); inventory row and `tests/browser/test_ui_message_contract.py` (or `test_ui_turn_work_contract.py`) coverage.
- `ui/turn-work.js`: a new header node for the sub-agent counts and the summary's accessible name; `tests/browser/test_ui_turn_work_contract.py` coverage.
- `areas/chat/turn-work.js` / `subagents.js`: counting per turn, live updates from the map.
- `the_one/gleepglorp/guide/agents.md`, `overview.md`.
- Screenshots (dark and light) of a turn's work open with a `start_subagent` result line's name button, and of the work header with counts, for the operator.
- Tests (below).

## Acceptance Criteria

**The tool line**
- [ ] A `start_subagent` result whose text begins `Started s{seq} "{name}"` shows `{name}` as a real `<button>` (named "Open sub-agent {name}" or the leg's equivalent that contains the visible text) on the result line, in history replay and live. A refused start (an error result, no handle) shows no button. The rest of the line's text is unchanged.
- [ ] Pressing it opens the view for the run with that handle: from the area module's map, or, if the map lacks the handle, after one list read (no `current`) that refreshes the map. A handle with no run (deleted) opens the view's "no longer available" state.
- [ ] Back from a view opened here returns focus to this button (leg 3's fallback chain gains it).
- [ ] A browser test repeats one tool-call id across two `start_subagent` calls **in one turn** and across two turns (scripted mock ids) and opens the right run from each button.
- [ ] A unit test pins the start result's leading `Started s{seq} "{name}"` (`the_one/subagents/tools.py`).
- [ ] On a chat open whose history holds a `start_subagent` result, one list read builds the map; a chat with none makes no request.

**The work header (DD6)**
- [ ] A new node in `ui/turn-work.js`'s summary after the tool count: "· N sub-agents" (N = the turn's result lines with a handle). While the group is `working`: "N running · N waiting" (from the current set; parts that are 0 omitted), not in the existing trailing activity slot. Once the turn has ended: "N ended with an error", "N stopped" (stopped by you, by the agent, with the turn, or when the app closed), joined with " · ", error first, each only when non-zero; nothing when all are done.
- [ ] The summary's `aria-label` carries the counts; only existing nodes change in place (the log is `aria-relevant=additions`).
- [ ] The counts update live from the area module's reads; a reload shows the ended-turn notice from the map.
- [ ] `start_subagent` calls still count among "N tool calls". `tests/browser/test_ui_turn_work_contract.py`'s existing pins (kinds, activity cleared on leaving `working`) pass; the `test_flow_chat_turn_work*.py` exact `turn_line` strings for turns **without** sub-agents are unchanged.

**The guide**
- [ ] `agents.md`'s Tools tab line names the Sub-agents section; `overview.md`'s Chats section names the dock (live sub-agents, Stop, Stop all), opening one to read its work, and Back. Both stay at or under 600 words; `tests/test_gleepglorp_guide.py` passes; `_app_routes.py` links still resolve. No guide topic added.

**Gates**
- [ ] Static guards, inventory, ownership, area module size, `make test-unit` and the leg's gate pass.

## Verification Steps

- Browser: new tests in `tests/browser/test_flow_chats_subagent_view.py` (or a new `test_flow_chats_subagent_tool_line.py`) for the button, repeated ids, Back focus, refused start, the header counts live and after reload, and an error plus a stop in one turn.
- Contract: `tests/browser/test_ui_message_contract.py` or `test_ui_turn_work_contract.py` for the new option and header node.
- The enumerating tests: `tests/browser/test_ui_turn_work_contract.py`, `tests/browser/test_ui_message_contract.py`, the `tests/browser/test_flow_chat_turn_work*.py` files, `tests/browser/_chats.py` helpers (`turn_items`, `turn_line`, `turn_texts`), `tests/test_gleepglorp_guide.py`, `tests/test_area_module_size.py`.
- Gate query suggestion: "the start_subagent result line in a turn's work gets a button that opens the sub-agent, matched by its handle; the turn work header counts sub-agents; guide pages on the dock and view; what could break: turn work lines and header text, tool messages, the app guide's word limits".

## Implementation Guidance

1. Re-read legs 2 and 3 as landed: the map's API, the view's `open`, Back's fallback.
2. Parse the handle and name with one anchored pattern on the result text (`^Started (s\d+) "(.*?)"`), in one helper used by replay and live.
3. Header node first in the factory with its contract test, then the counting in the area modules.
4. Guide words last; count with the test.
5. Screenshots for the operator before reporting.

## Edge Cases

- **A result truncated for the event** (`truncate_for_event` keeps the start): the handle survives.
- **The name contains a quote**: the label is clipped server-side; the pattern takes the shortest match up to `"` followed by ` on `; the leg checks the label rules in `tools.py` and pins one awkward name.
- **`/reset`**: history and runs go together; buttons go with the history.
- **A connector chat**: no sub-agents; nothing to show.

## Files Affected

- `static/js/ui/message.js` or `static/js/areas/chat/turn-work.js` (the button seam), `static/js/ui/turn-work.js` (header node), `static/js/areas/chat/turn-work.js`, `subagents.js`, `subagent-view.js` (Back fallback)
- CSS
- `the_one/gleepglorp/guide/agents.md`, `overview.md`
- `docs/ui-control-inventory.md`, `docs/ui-testid-registry.md`
- Tests as above

## Citation Audit

Flight Director, 2026-12-20, from the flight's Citation Audit and the Architect's cycle 2 (`turn-work.js` call and result items tagged only `data-tool-call-id`; `tools.py:337` result text; `truncate_for_event` keeps the start). Re-checked after legs 2 and 3 landed (2026-12-20): `areas/chat/subagents.js` keeps `byHandle`, **rebuilt from each `?current=1` read** (it holds only the latest turn's runs) and exposed as `runForHandle(handle)`, with `stop`, `onJoined`, `onChanged`, `clear`; the view's `open(run)` in `areas/chat/subagent-view.js`; the tool items are built in `areas/chat/turn-work.js` (live: `buildToolMsg(data.content, data.is_error, data.tool_call_id)` for the result; replay: the same for `ev`), through `transcript.buildToolMsg`. **So this leg needs a history map that the current reads do not overwrite** (merge a full list read's rows into it, or keep a second map), and `runForHandle` must consult both.
