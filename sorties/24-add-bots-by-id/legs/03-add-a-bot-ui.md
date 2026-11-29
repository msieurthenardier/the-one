# Leg: add-a-bot-ui

**Status**: completed
**Flight**: [Add bots by id](../flight.md)

## Objective
Build the operator-facing half: the **Add a bot** box and Bot chips on the Library connector page, bot rows on the agent's Tools → Connectors, the Telegram (and Discord own-agent) setup copy, the GleepGlorp view and guide, the live-check precondition, and the behavior-spec bot steps with one run.

## Context
- Flight design decisions DD7 (UI, per the approved mockup), DD9 (docs, guide, live check) and DD10 (behavior spec). The approved mockup is version 2 at https://claude.ai/artifact/JAfn9MJUtoeisz8PfJXBXW (version 3 adds two copy changes only); a local copy is at `/tmp/claude-1000/-home-cprch-projects-the-one/284bb2b1-01d7-4ab5-a948-fccac0c1d113/scratchpad/bots-by-id.html`. It is a layout and copy reference: build with the existing `App.ui` factories.
- Legs 1 and 2 landed uncommitted in the same tree. Leg 1 added `is_bot` on every peer in `GET /api/connectors` and `GET /api/connectors/{id}`. Leg 2 added `POST /api/connectors/{id}/peers` with body `{"peer_id", "agent"}`: 201 returns the `list_peers` row; 409 and 422 carry `detail` messages written for the operator. Read both legs' flight-log entries first.
- The add box in Channels (`connector-add-box.js`) is a combobox for picking channels; the bot box is simpler (one id input), so it is built inline from `App.ui` factories, not by reusing the combobox.

## Inputs
- `the_one/interfaces/web/static/js/areas/studio/connector-entries.js` (281 lines): the Paired people and Channels lists, apply-at-once actions, `reload()`, `showError()`.
- `connector-editor.js` (659 lines): builds the Pairing section with **Pair with** from its `agents` list (reserved names filtered) and creates `connectorEntries`; the per-platform setup copy at `SETUP_STEPS`-style arrays (Telegram at about :102).
- `agent-connectors.js` (693 lines, area ceiling 800): `rowTexts(t, kind, row)` and `buildRow` for peer and channel rows.
- `the_one/gleepglorp/view_library.py` (`peer_count` at about :123); `the_one/gleepglorp/guide/connectors.md` (596/600 words) and `agent-tools.md` (593/600), at the word cap `tests/test_gleepglorp_guide.py` enforces.
- `tests/behavior/connectors-per-agent-fake-platforms.md` and its last run log; the fakes now support bot authors, replies, commands and `GET /users/{id}`.

## Outputs
- Library: **Add a bot** box under Paired people; Bot chips; bot-specific trash wording and warning chip; empty-state text.
- Agent page: Bot chip and bot descriptions on peer rows.
- Setup copy (editor and `docs/connector-setup.md`): Telegram mode step, the admin and privacy rule, own-agent setup on both platforms.
- GleepGlorp: `peer_count` counts people only; the guide mentions **Add a bot** and the Bot chip, within the word cap.
- `tests/behavior/discord-live-round-trip.md` Preconditions use **Add a bot**; `tests/behavior/discord-markdown-links.md` (about :29) updated.
- Behavior spec bot steps and one run log.
- Registries: `docs/ui-testid-registry.md` (and `docs/ui-control-inventory.md` only if a new factory is added; none is expected).

## Acceptance Criteria
- [ ] **AC1 Add a bot box.** Under the Paired people list on a connector's Library page there is an **Add a bot** box with:
  - a hint line per platform (Discord: turn on Developer Mode, right-click the bot and choose **Copy User ID**; Telegram: for your own bot, the number before the colon in its token; for someone else's bot, ask its owner);
  - an id input (label "Bot id");
  - a **Switch on for** select with "No agent yet" first, then the same agents as **Pair with** (reserved names filtered);
  - an **Add bot** button;
  - a polite status line.
  Submitting posts to `POST /api/connectors/{id}/peers`. On 201 the status reads "Added <name> (@<username>), on for <agent>." with unknown parts left out (for example "Added 7311458820." when nothing is known), the input clears, and the lists re-render through `reload()`. On an error the API's `detail` message shows verbatim in the status line and the input keeps its value. The input and select carry no `data-field` and never mark the page dirty. Enter in the input submits.
- [ ] **AC2 Bot rows in Library.** A peer with `is_bot` shows a **Bot** chip beside its owner chip; its trash reads "Remove <name>" with confirm "Confirm remove?" (people keep "Unpair"); an unowned bot shows the warning chip "No agent, ignored" (people keep "No agent, DMs dropped"). The peers empty state reads "No paired people yet. Generate a pairing code above, or add a bot below."
- [ ] **AC3 Agent rows.** On Tools → Connectors, a peer row with `is_bot` carries a **Bot** chip. Its sub-line keeps the username or id and adds the description: when on for this agent, "answered in <agent>'s channels" (Discord) or "answered in <agent>'s channels and direct messages" (Telegram); when on for no agent, "no agent yet". Rows owned by another agent keep their existing owner chip and Take over. Switch, Take over, Undo and the master switch behave as before for bot rows.
- [ ] **AC4 Setup copy.** The connector editor's Telegram setup steps and `docs/connector-setup.md` say: to hear other bots, turn on **Bot-to-Bot Communication Mode** in @BotFather; in a group, without a reply to the bot or a `/command@bot`, the bot hears another bot only if it is an admin there and has privacy mode off; bot-to-bot direct messages need the mode on both bots; for two of your own agents in one group, make both bots admins with privacy off and turn on Always listen. The Discord steps say: for two of your own agents in one channel, turn on Always listen there; Discord bots cannot message each other directly. (Reconcile with whatever leg 1 already wrote in `docs/connector-setup.md`; do not duplicate.)
- [ ] **AC5 GleepGlorp.** `gleepglorp/view_library.py` keeps the `peer_count` key and counts people only (`WHERE is_bot = 0`); its tests pass unchanged or with the count fixture updated. The guide (`guide/connectors.md`, and `guide/agent-tools.md` if it describes peer rows) mentions **Add a bot** (where it is, what id to enter, that the bot is then switched on for an agent like a person) and the Bot chip, trimming existing text so both files stay at or under 600 words; no new guide topic file. `tests/test_gleepglorp_guide.py` passes.
- [ ] **AC6 Behavior docs.** `tests/behavior/discord-live-round-trip.md` Preconditions add the driver bot with **Add a bot** (or `POST /api/connectors/{id}/peers`) instead of the SQL insert. `tests/behavior/discord-markdown-links.md` (about :29) no longer says a bot cannot be added.
- [ ] **AC7 Behavior spec run.** `tests/behavior/connectors-per-agent-fake-platforms.md` gains bot steps (DD10): add a bot by id on each platform through the UI box; the bot's message in an Always-listen channel owned by its agent is answered; an unlisted bot is ignored; a listed bot in a channel owned by a different agent is ignored; the cap stops at 5 and a person's message resets it. Act through the UI and the fakes' inject route; observe through the rendered page, `GET /api/chat/sessions/{id}` transcripts, the fakes' received log and the server log line. The Flight Director runs it once via `/mission-control:behavior-test connectors-per-agent-fake-platforms` after the Developer lands the leg; the Developer only edits the spec (and dry-reads every new step against the fakes' actual routes and fields).
- [ ] **AC8 Registries and guards.** New test ids (for example `connector-add-bot-section`, `connector-add-bot-input`, `connector-add-bot-agent`, `connector-add-bot-btn`, `connector-add-bot-status`, `connector-entry-bot-chip`, `agent-connector-bot-chip`) are in `docs/ui-testid-registry.md`. `tests/test_ui_guards.py`, `tests/test_token_definitions.py`, `tests/test_design_tokens_a11y.py`, `tests/test_ui_control_inventory.py`, `tests/test_ui_ownership.py` and `tests/test_area_module_size.py` pass. No HTML-string sinks.
- [ ] **AC9 Browser tests.** New flow tests in `tests/browser/test_flow_connectors_library.py` and `tests/browser/test_flow_connectors_agent_section.py` (the `connectors` lane) cover: adding a bot on a stub or fake connector (success line, row with Bot chip, input cleared); a 409 and a 422 message shown in the status line; the bot trash wording; the agent row's Bot chip and description, and switching a bot on and saving. Tests navigate through `tests/browser/_nav.py`.
- [ ] **AC10 Suite.** `THE_ONE_TEST_NETNS=1 make test-unit` passes (15 skips); ruff clean; browser lanes `connectors`, `library` and `agent-tabs` pass, one at a time with `THE_ONE_TEST_NETNS=1` (squawk 0334: grep `tests/browser/` for "Paired people", "No paired people yet" and "Unpair" to find any other lane that asserts on the changed text, and run it too).

## Verification Steps
- AC1-AC3, AC9: `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane connectors`.
- AC4, AC6: read the diffs; the editor copy is asserted by an existing or new test if one pins setup text (grep `tests/` for "BotFather").
- AC5: `.venv/bin/python -m pytest tests/test_gleepglorp_guide.py tests/test_gleepglorp_views.py -x --timeout 60` plus the view_library tests.
- AC7: the Flight Director's behavior-test run log.
- AC8: the static guards above.
- AC10: the commands above.

## Implementation Guidance
1. **Read** the leg 1 and leg 2 flight-log entries, the approved mockup (local copy above), `connector-entries.js`, the Pairing section in `connector-editor.js`, and `rowTexts`/`buildRow` in `agent-connectors.js`.
2. **Agents for the select.** `connector-editor.js` already has `agents` for **Pair with**. Pass the filtered list into `connectorEntries.create({..., agents})` and build the select from it there (do not refetch). Keep reserved names out (the same filter as Pair with).
3. **The box** (`connector-entries.js`). Build with `ui.section`/`ui.field`/`ui.input` (or the text-input factory the app uses)/`ui.select`/`ui.button`/`ui.status`, appended to `peersSection.el` after the list. Submit: trim; an empty id gives a local status "Enter the bot's numeric id." without a request; otherwise POST, then `reload()`, then the success line. Disable the button while a request is in flight. On error, `App.api.fetchJson` flattens a 422 `detail` array into `"loc: msg | …"` in `err.message`, and keeps the raw value in `err.detail`. Show only the `msg` text. For a 409 or 404 `detail` string, show it verbatim. So the operator reads "Enter the bot's numeric id.", not "peer_id: Enter…". Keep focus in the input after an error; after success, focus stays in the input (cleared) so another id can be typed.
4. **Rows.** `buildRow('peer', row)`: a Bot chip (`ui.chip({label: 'Bot', testid: 'connector-entry-bot-chip'})`) before the owner chip when `row.is_bot`; the bot trash label and confirm; the bot warning chip text.
5. **Agent rows** (`agent-connectors.js`). Extend `rowTexts` for peers with the bot description (it knows `t.rec.type` and the effective owner; mind that a staged switch-on changes "no agent yet" to this agent's name the same way the existing sub-line logic updates on `sync`). Add the Bot chip in `buildRow`. Keep the file under 800 lines; if it would exceed, move the bot text helper into a small sibling file registered like the others (and its test-ownership rows), rather than raising a ceiling.
6. **Setup copy** in `connector-editor.js` (Telegram and Discord arrays) and `docs/connector-setup.md` per AC4.
7. **GleepGlorp** view and guide per AC5. Trim before adding; count with the test's own `words()`.
8. **Behavior docs** per AC6; spec steps per AC7 (rows in the spec's existing table format; preconditions name the fakes' bot ids).
9. **Registries, guards, browser tests** per AC8-AC9; then AC10.
10. Update the flight log and set this leg `landed`.

## Edge Cases
- **A connector that is down** (Discord): the route stores the id as given; the success line is "Added <id>." and the row shows the id until a name is learned.
- **Telegram**: always "Added <id>." at first; the name appears after the bot's first message (on a later reload).
- **Rapid double submit**: the button is disabled while in flight; a second Enter is ignored.
- **The select's chosen agent deleted meanwhile**: the API returns 422 "Agent '<x>' not found."; the status shows it.
- **A narrow window** (layout lane): the box's controls wrap; run `layout` if the box changes the connector page's narrow layout assertions (grep `tests/browser/test_flow_narrow_*.py` for the connector page).
- **Screen readers**: the status line is polite; the error is not a second live region (squawk 0456/0457 patterns: one announcement per action; a repeated identical status is re-announced).

## Files Affected
- `the_one/interfaces/web/static/js/areas/studio/connector-entries.js`, `connector-editor.js`, `agent-connectors.js` (and CSS in the studio area stylesheet if the box needs layout rules; tokens only)
- `the_one/gleepglorp/view_library.py`, `the_one/gleepglorp/guide/connectors.md`, `guide/agent-tools.md`
- `docs/connector-setup.md`, `docs/ui-testid-registry.md`
- `tests/behavior/connectors-per-agent-fake-platforms.md`, `tests/behavior/discord-live-round-trip.md`, `tests/behavior/discord-markdown-links.md`
- `tests/browser/test_flow_connectors_library.py`, `tests/browser/test_flow_connectors_agent_section.py`, GleepGlorp view tests

## Citation Audit
- `connector-entries.js::buildRow` — peer rows: `removeName = 'Unpair ' + shown`, `confirmLabel = 'Confirm unpair?'`, warning chip "No agent, DMs dropped"; `renderLists` empty text "No paired people yet. Generate a pairing code above."; `reload()` GETs the record and re-renders only the list hosts; actions never touch dirty state — verified 2026-11-29.
- `connector-editor.js` Pairing — `pairOptions` starts `{value: '', label: 'No agent yet'}` and filters `default`/`GleepGlorp`; `App.ui.select({id: 'conn-pair-agent', ...})`; no `data-field` — verified. Telegram setup copy array near :102 mentions `/setprivacy` — verified.
- `agent-connectors.js::rowTexts(t, kind, row)` and `buildRow(t, kind, row)` — peer sub-line from username or id; owner slot; Take over button — verified. File is 693 lines.
- `view_library.py:123` counts every `connector_peers` row — verified at flight design (cycle 2).
- Guide word counts 596 and 593 against the cap 600 — verified at flight design (cycle 2).
- Legs 1 and 2 edit `docs/connector-setup.md`, `SECURITY-MODEL.md` and the connectors README: re-read them before editing (step 1).
