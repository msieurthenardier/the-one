# Sortie: Sub-agents on for new agents

**Status**: completed

## Charter

### Outcome
An agent you create can start sub-agents right away, and GleepGlorp can propose or fill the sub-agent settings like an agent's other settings.

### Why Now
Operator request (2026-12-24). It reverses Mission 41's criterion "off until the operator turns it on, per agent" for new agents, and its rule that GleepGlorp cannot touch the setting.

### Success Criteria
- [x] **On for new agents.** An agent created from the form, the API or an approved GleepGlorp proposal has sub-agents on, limit 5, unless the creator chose otherwise. The form and the proposal card show the choice before anything is created.
- [x] **Existing agents keep theirs.** No upgrade, ordinary edit or rename changes a stored setting.
- [x] **GleepGlorp can adjust it.** It can propose the switch and the limit on a card, and fill them in the open agent editor. Nothing changes until the operator approves or saves.
- [x] **Agents still cannot.** No agent tool or self-configuration tool can read or change either setting.

### Constraints
- The limit stays 1 to 20, default 5. No app-wide setting.
- GleepGlorp itself, the `default` agent and sub-agents still cannot start sub-agents.
- No plan quota is used without approval.

---

## Pre-Flight

### Objective
Change the default at creation only, move the two fields from GleepGlorp's operator-only list to its agent fields, and make the Tools-tab section take part in fills and approved changes.

### Open Questions
- [x] Do GleepGlorp-created agents get the new default? Yes: "new agent" means the same everywhere (charter, 2026-12-24).
- [x] Is an eval run needed? No. No prompt or tool description changes: field lists reach the model as `read_app_config` results, and `fill_form` already says "Fields as propose_change, except notes_enabled and time settings". If a description must change, stop and ask before spending quota.
- [x] Layout of the fill and approval notes (Mockup below): approved by the operator, 2026-12-24.
- [x] HAT leg: stays optional. The operator approved the spec without answering this; ask again after leg 2, before any plan quota is used.

### Mockup (approved by the operator, 2026-12-24)
Agent editor, Tools tab, after a GleepGlorp fill (not saved yet):
```
Sub-agents
  Let this agent start sub-agents                        [ on ]
  A sub-agent is a short-lived worker the agent starts ...
  (bot) Filled by GleepGlorp · 3:42 PM

  Running at once  [ 8  ]
  More than this wait their turn. 1 to 20.
  (bot) Filled by GleepGlorp · 3:42 PM
```
Approval card for a new agent (GleepGlorp did not mention sub-agents):
```
Create agent “Researcher”
  Name         Researcher
  Model        ...
  Sub-agents   On
                                  [Dismiss] [Approve]
```

| When | The section shows |
|---|---|
| New agent form opens | switch on, limit 5, nothing staged |
| A fill sets a value | the value, unsaved, with the "Filled by" note under that control |
| A fill meets a value the operator changed and has not saved | the operator's value stays; the fill reports it as kept |
| A proposal is approved with the editor open | the new value, with the existing "Changed by a change you approved" note |
| The same, with an unsaved change to that control | the operator's value stays, with "The stored sub-agents switch changed. Save will replace it with your choice." (or "... limit changed ... with your number.") |
| The operator typed a limit that is not valid | their text and its error stay; a fill reports it as kept, an approval shows the line above |
| A fill turns the switch off | the limit is disabled and keeps its value, and its note if it has one |
| One of two filled values is kept | the drawer's fill card lists it as kept, as for other fields |
| Save works but the sub-agents part is refused | the value stays unsaved with its note, and the existing error |

Approval card for a change, and the same card when the value moved meanwhile:
```
Change agent “Researcher”
  Sub-agents                    Off → On
  Sub-agents running at once    5 → 8
                                  [Dismiss] [Approve]
```
The stale answer is the existing one: it shows the current value and offers "Approve anyway".

### Design Decisions

**DD1. The default is applied where agents are created, not in the model or the schema.** `agent/service.py::create_agent` sets `subagents_enabled` to true when the body does not name it. The form, the API and an approved proposal all go through it. `AgentConfig.subagents_enabled` stays `False` and the DDL default stays 0. `SQLiteAgentStore.save` names both columns in the `INSERT` and leaves them out of `ON CONFLICT DO UPDATE`, as it does for `routines_require_approval`. No migration.
- Why not the model's default (review finding): the eval harness and the legacy JSON import build an `AgentConfig` and save it directly. Evals would drift from their baselines, and imported old agents would arrive with sub-agents on.
- An agent from before v64 still upgrades to off. `default` and `GleepGlorp` stay blocked by name in `SubagentToolProvider`.
- Trade-off: every new agent carries four more tool descriptions, about 780 tokens in the last recorded eval report.

**DD2. A create may carry both fields; an ordinary edit still may not.** `create_agent` stops dropping them, so `POST /api/agents` accepts them, as strictly as the setter route does (a real boolean, a whole number 1 to 20; null, a string, 0 and 21 are a 422).
- The form sends both values on every create, so what it showed is what is stored. They are merged into the POST body only, never into `collectFormData` (it feeds the dirty baseline and the PUT). No sub-agents PUT follows, and the section is reconciled after the create so the leave guard stays quiet. Two calls in `agent-editor-extra-save.js` do this.
- Why: a separate PUT after the POST could fail and leave sub-agents on for an operator who had switched them off.
- `PUT /api/agents/{name}` still ignores both and keeps the stored values, so a stale editor cannot undo a change. `PUT /api/agents/{name}/subagents` is unchanged.
- The route is behind the operator's credential, so this gives no caller new authority.

**DD3. An approved change writes them in the agent's own transaction.** `change_agent` accepts both (they leave `REFUSED_CHANGE_KEYS`). Since `save` never updates them on an existing row, `change_agent` runs a targeted `UPDATE` through the connection inside the same transaction as the save and the proposal's status mark.
- It updates only the keys named in `changes`: the setter route does not take `agent_write_lock`, so writing both could undo it.
- The stale check covers them, in both the stored and the proposed view, only when they are in `changes`. Today `_view` only holds `_COMPARE_FIELDS`, so without this a card would silently write over a newer value. They do not join `_COMPARE_FIELDS`: unrelated changes would then retry.
- The helper must not open its own `write_transaction` (not re-entrant); `set_agent_settings` does.

**DD4. The live off mark follows the stored switch.** The sub-agent manager keeps an in-memory set of agents that are off, by name, and only the setter route clears it. A new or renamed agent that takes over an old name would inherit the mark: its background runs would be stopped although its switch is on. The rename case exists today.
- One helper in `_subagents_wiring.py` re-reads the stored switch after the commit and calls `allow_agent` or `stop_background`. Reading it again, instead of passing the value along, keeps two writes that cross from leaving the wrong mark.
- It holds one `asyncio.Lock` across the read and the update. It reads inside `write_transaction`, so it sees committed data only (all tasks share one connection), and updates the mark after that block exits. An agent that does not exist counts as no mark.
- Callers: create, approve, the setter route, rename (the new name only: a running turn's sub-agents still carry the old one) and delete, each after its commit.
- The approve route calls it in a `finally` for every agent proposal, whatever the outcome: `apply_proposal` sends frames and broadcasts before it returns, and a failure there must not skip it. Running it twice is harmless.
- Never inside a transaction (`no-manager-call-inside-a-write-transaction`). A restart starts with an empty set and no live runs.

**DD5. GleepGlorp gets two agent fields.** `subagents_enabled` (boolean, "Sub-agents") and `subagents_limit` (integer 1 to 20, "Sub-agents running at once") join `AGENT_FIELDS` and leave `OPERATOR_ONLY`. They can be proposed and filled, on create and change.
- A create proposal that does not name the switch gets `subagents_enabled: true` added when it is recorded, so the card always shows it. Only for `mode == "propose"`: in a fill, the form shows it itself.
- A proposal recorded before the upgrade has no such row, and creates the agent with the new default. Accepted.
- The operator's approval is the control, as for the agent's built-in tools and MCP servers. After reading outside content GleepGlorp can still propose turning the switch on; the card is flagged as today. `SECURITY-MODEL.md` says so.

**DD6. The Sub-agents section takes part in fill and follow.** It stays outside the form's value walk (no `data-field`) and keeps its own staged state. Fill and follow reach it as `currentData().handle.subagents`, in a branch of their own, because their other groups compare form snapshots that do not hold these fields.
- The section gains methods per key (the switch, the limit): current value, stored value, set value, re-base the stored value, place a note. `setAgent` treats both as one, so it cannot serve here.
- The fill allowlist grows from twelve keys to fourteen. A filled value is staged, so Save sends it by the existing route (edit) or in the POST (create).
- The switch and the limit are separate: one can be kept while the other is written. Text in the limit field that is not a valid number counts as the operator's.
- An approved value that meets an unsaved change shows the line in the mockup table, like the General tab's. It stays until that control is clean again, through a patch too, because the staged value does.
- Fill records for these two keys live as long as the filled value is staged. A patch or a Save whose sub-agents half was refused keeps the note, and a later fill may still replace the value. In `agent-editor-fill.js`, `clear()` keeps the two keys only while they are staged and hold the filled value; `afterMount()` drops a kept key that is no longer staged (Cancel reverts the section after `clear()`), and the whole record when the mount key differs.
- Accepted: a rename whose sub-agents part is refused remounts the editor under a new key, so the note is lost and the value counts as the operator's.
- `storedOf` gives the new default for a null agent only; a stored agent that lacks the key reads off.
- `agent-editor-controller.js` is at 779 lines of 800: new code goes in the section, extra-save, fill and follow modules.

**DD7. The record follows the rule.** With the default on, creating the agent is the operator's authorization for sub-agents, and `SECURITY-MODEL.md` (Sub-agents, GleepGlorp proposals) is reworded to say that. `agents.md` (Sub-agents, the GleepGlorp sections), the comments in `config.py`, `service.py` and `shape.py`, `docs/ui-testid-registry.md` (the two note rows, and one for the kept-value line) and the app guide change in the same flight. Mission 41's artifacts stay as history.

### Sibling surfaces (nearest sibling: `rich_visuals`)

| Surface | In this flight |
|---|---|
| Agent POST | yes (DD2) |
| Agent PUT | no: keeps the stored value (DD2) |
| Agent editor, create and edit | yes |
| Fill, follow, proposal card | yes (DD5, DD6) |
| Chat agent drawer | no change: already shows On or Off and follows the agents list |
| GleepGlorp's agent view | no change: already has both fields |
| `get_my_configuration` | no: stays hidden from agents |
| App guide | yes: `agent-tools.md`, `agents.md` |
| Agent rename | keeps the stored value; the live mark is synced (DD4) |
| Legacy JSON import | no change: imported agents stay off (DD1) |
| Eval harness | no change: it saves an `AgentConfig` directly, so it stays off (DD1) |

### Citation Audit
Checked at `9f660ec0`. `origin/main` is `14cb937f`; re-check any file it changed when the branch is made.

| Citation | Status |
|---|---|
| `the_one/agent/config.py::AgentConfig` — `subagents_enabled: bool = False`, `subagents_limit: int = Field(5, ge=1, le=20)` | verified |
| `the_one/db/repositories.py::SQLiteAgentStore.save` — an upsert that names neither column; `routines_require_approval` is insert-only; `on_commit(conn)` runs in the same transaction | verified |
| `the_one/agent/service.py::create_agent` — pops both keys | verified |
| `the_one/agent/service.py::_replace_agent_locked` — overwrites both from the stored row | verified |
| `the_one/agent/service.py::change_agent` — refuses both; stale check reads `_view`, limited to `_COMPARE_FIELDS`; its only caller is `gleepglorp/kinds/agent.py::apply` | verified |
| `the_one/db/_subagent_runs.py::set_agent_settings` — opens its own `write_transaction` | verified |
| `the_one/interfaces/web/_subagents_wiring.py::allow_agent`, `stop_background` — set and clear the manager's `_agents_off`; besides them only the test reset clears it | verified |
| `the_one/gleepglorp/kinds/agent.py` — `AGENT_FIELDS`, `OPERATOR_ONLY`, `normalize(..., mode="propose")` | verified |
| `static/js/areas/studio/subagents-section.js::storedOf` — a null agent reads off and 5 | verified |
| `static/js/areas/studio/agent-editor-extra-save.js` — a create sends the sub-agents PUT after the POST | verified |
| `static/js/areas/studio/agent-editor-fill.js` — `ALLOWED` has twelve keys; `rich_visuals` is a General field | verified |
| `tests/test_python_module_size.py` — `repositories.py` is at its ceiling (4133); `api.py` is 4864 of 4866 | verified |

### Prerequisites
- [x] No open sortie or mission covers this (Mission 41 and sorties 30 to 36 are completed).
- [x] The 2026-12-24 turnaround is merged (PR #466).
- [x] The sortie branch is made from current `origin/main` (`14cb937f`; it differs from the audited commit only in `CLAUDE.md` and `doodlebug.toml`).
- [x] For a HAT only: a dev instance on a port of 8490 or higher with a scratch data directory.

---

## In-Flight

### Technical Approach
Server first, then the page. Leg 1 is complete on its own: the default, the create, the approval path and the live mark. Leg 2 makes the editor agree with it. The two ship together, because after leg 1 alone the New agent form would show "off" for an agent created on.

Existing pins that change on purpose: `test_subagent_runs_store.py::test_save_names_neither_column_in_its_sql` and the new-row check after it, the POST cases in `test_subagents_api.py`, the refused keys in `test_agent_service.py`, `test_gleepglorp_kinds.py`, `test_gleepglorp_proposals_shape.py`, and `test_flow_studio_tools_subagents.py::test_create_with_the_switch_on_and_rename_with_a_staged_change`. Tests that create agents by POST now get four more tools; expect some fallout there.

`repositories.py` needs a few more lines than its ceiling allows. `api.py` has two lines left and needs about three calls. Raise both ceilings by what is needed, with a reason, as the module-size test permits.

### Legs

> **Note:** These are tentative suggestions, not commitments.

- [x] `default-and-approval` - DD1 to DD5 with their tests: a new row is on and an existing one is untouched by save, edit, rename and upgrade; POST with and without the fields; propose, approve, stale and override for both; the off mark after a create, an approval, a rename and a delete, with crossing writes, with a re-create before the delete route finishes, and with an approval that rolls back; a legacy import stays off; pins updated in the shape, kinds, service and projection tests
- [x] `editor-and-docs` - DD6 and DD7: the create form shows on and sends its choice in the POST; fill and follow with notes and kept values, Cancel after a fill included; browser tests in the `agent-tabs` and `gleepglorp-fill` lanes; guide and documents
- [x] `hat-and-alignment` *(optional)* - The operator's look at a running copy, with scripted GleepGlorp replies (no real model)

---

## Post-Flight

### Verification
- `make gate QUERY='New agents have sub-agents on by default, and GleepGlorp can propose and fill the sub-agents switch and limit; agent creation, the agent editor save, fills and approval cards could break'`, run by a Developer.
- No behavior test: unit, API and browser tests reach every criterion with scripted replies. What they cannot show is that a real model picks the field when asked; the optional HAT covers that (it uses a little plan quota).

State walk for the tests and the HAT:
1. [new form]: switch on, limit 5, Save not yet enabled by the section; no error messages.
2. [new form] -> [created off]: switch off, Create. The stored agent is off after a reload; one request created it.
3. [created off] -> [proposed]: ask GleepGlorp in Chats to turn sub-agents on. The card shows "Sub-agents: Off to On"; the agent is still off.
4. [proposed] -> [approved]: Approve with the agent's editor open in another window. The switch turns on with its note; the drawer reads "On · up to 5 at once"; no error messages.
5. [approved] -> [filled]: from the drawer on the agent's page, ask for 8 at once. The limit shows 8 with its note, Save is enabled, the stored limit is still 5.
6. [filled] -> [saved]: Save. The limit is 8 after a reload and the note is gone.
7. [existing agent]: an agent that was off before the upgrade is still off after an ordinary edit.
