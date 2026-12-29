# UI Testid Registry

> **Guarded document — the test suite enforces sync.**
> `tests/test_ui_guards.py` extracts every `data-testid` definition from
> `the_one/interfaces/web/static/js/**/*.js` and diffs it against the tables
> below in both directions. Adding, renaming, or removing a testid in JS
> without updating this registry (or vice versa) fails the unit tier with an
> exact add/remove list. To update: edit the JS, then add/remove the matching
> row here. Keep each table sorted by id.
>
> Naming convention for NEW ids: `{area}-{element}` (existing ids are
> grandfathered as-is — see Flight 1 design decisions, mission 17).

Two id classes are registered:

- **Literal ids** — the full id appears as-is in the source (HTML-string
  attribute, `setAttribute('data-testid', '...')`, or an `App.ui` factory's
  `testid: '...'` option — including a `<lower>Testid` option such as
  `App.ui.searchList`'s `inputTestid` / `rowTestid`, M25 F4 L1).
- **Parametric prefix families** — the id is built by concatenation from a
  static prefix (e.g. `mcp-source-row-` + id). Registered by prefix; the guard
  matches families by prefix.

A third table lists **manual exceptions**: ids carried through variables or
parameters, invisible to regex extraction. The guard asserts each still
appears as a plain string literal somewhere in the JS sources, so deletion is
caught — but it cannot see where the attribute is emitted.

M38 F2 L3 added no id of its own: the new `App.ui.listPane` `emptyAction` option
(`{label, onClick, testid}`) places a caller-supplied id on its button, so the id is
registered by the caller that passes it (the Chats list panel, Leg 4), like every other
factory test id option.

## Literal testids

| Testid | Surface | Notes |
|--------|---------|-------|
| `admin-pf-pull-btn` | admin | The Ollama Pull button; label "Pull · {size}" with a known size, "Pull" for an unknown one, "Checking size…" during the re-check; disabled with nothing selected, during the re-check and during a pull (Ollama pull sizes, sortie 01) |
| `admin-pf-pull-cancel` | admin | The pull progress bar's Cancel button; focus lands here when a confirmed pull starts (Ollama pull sizes, sortie 01) |
| `admin-pf-pull-confirm` | admin | The pull confirmation `<dialog>` (`App.ui.modal`), opened on every Pull after the size re-check (Ollama pull sizes, sortie 01) |
| `admin-pf-pull-confirm-cancel` | admin | The confirmation's Cancel (autofocused; agrees with Esc and the backdrop) (Ollama pull sizes, sortie 01) |
| `admin-pf-pull-confirm-go` | admin | The confirmation's confirm action: "Pull {size}", or "Pull anyway" when the size is unknown (Ollama pull sizes, sortie 01) |
| `admin-pf-pull-error` | admin | The pull panel's error line (a failed size re-check or a failed pull) (Ollama pull sizes, sortie 01) |
| `admin-pf-pull-progress` | admin | The pull progress bar container (hidden until a pull starts) (Ollama pull sizes, sortie 01) |
| `admin-pf-pull-select` | admin | The Pull Model `<select>` of `name:tag (size)` entries; disabled with the loading copy while the catalog fills (Ollama pull sizes, sortie 01) |
| `admin-pf-pull-size` | admin | The `aria-live` status line under the Pull row: "Download: {size}, from the Ollama registry." or the size-unknown warning (Ollama pull sizes, sortie 01) |
| `agent-chat-btn` | studio | The agent editor header's **Chat** (`App.ui.button` secondary, the `chat` icon), DOM-inserted into `.form-actions` before Cancel on a SAVED agent only (absent in create mode); `App.chat.chatWith(name)`: the guarded go() to `#chats/~new/{name}` with the chat area's pick intent, so a dirty editor asks once (M25 F4 L6, DD8) |
| `agent-empty` | studio | Agents start page node with NO agents (the description plus the line "No agents yet."; M25 F3 L3, copy and structure changed in M25 F6 L4c) |
| `agent-empty-new` | studio | Agents start page action "New agent" (both variants) -> `#agents/~new` (M25 F3 L3) |
| `cancel-connector-btn` | studio | Connector-editor header Cancel, from `App.ui.editorShell` (`actions.cancel`); enabled from the first render on the create form, else once the form is dirty (M31 F3 L07a) |
| `cancel-knowledge-btn` | studio | Knowledge detail view header Cancel, disabled until dirty (`App.ui.editorShell` `cancel`; L6-D1, M24 F06 L06; M31 F3 L05a) |
| `chat-drawer-routine-flag` | chat | the warning-triangle on a flagged routine in the drawer's Routines group; "Check this routine: it was written after content that didn't come from you ({sources}). It may have been planted." (M33 F2 L5) |
| `connector-doctor-btn` | studio | Connector-editor Diagnostics "Run doctor" (`App.ui.button`) (M23 F02 L02; M31 F3 L07a) |
| `kb-create-cancel-btn` | studio | Knowledge-base create form Cancel: discards and replaces to `#library/knowledge`; enabled on a clean form, disabled while Create is in flight (`editorShell` `cancel`; M25 F3 L4a, DD8; M31 F3 L05a) |
| `kb-create-submit-btn` | studio | Knowledge-base create form Create (enabled on a clean form; busy from submit until the request fails; `editorShell` `save`; M24 F06 L01; M25 F3 L4a; M31 F3 L05a) |
| `root-heading` | studio | The page `h1` ("Agents" / "Library") at an Agents or Library root with no editor open, visible as the start page's title since M25 F6 L4c (DD15; it was visually hidden in L1a, DD11); absent with an item open |
| `provider-models-help` | admin | The provider editor's one line of help under "Available models" (M25 F6 L1a, DD10) |
| `provider-api-key-help` | admin | The provider editor's help line under the API-key / Token field (hidden when the selected type has none; sortie 03 DD6) |
| `provider-test-result` | admin | The provider editor's Test result line (`App.ui.status`, `data-state` success / warning / danger / pending; hidden until a test runs). On a `reauth_required` result its text span also carries `plan-test-reauth` (M31 F1 L7) |
| `provider-token-expiry` | admin | The Claude Plan (Token) editor's "Token added … · expires around …" line (edit mode, `data-state` ok/soon/past; absent otherwise; sortie 03 DD6) |
| `provider-models-agents-link` | admin | Its "Agents" link -> `#agents` (M25 F6 L1a) |
| `agent-item` | studio | Agents list row: an `App.ui.listPane` `<a href="#agents/{name}">` (M25 F3 L3; kept from the retired tile grid) |
| `agent-knowledge-empty-state` | studio | Agent editor Knowledge tab — no knowledge bases exist, marker still set (M24 F06 L03) |
| `agent-knowledge-list` | studio | Agent editor Knowledge tab — attach-row list container (M24 F06 L03) |
| `agent-knowledge-load-error` | studio | Agent editor Knowledge tab — the knowledge-base fetch failed; no `data-kb-list-loaded` marker (DD-4, L3-D1, M24 F06 L03) |
| `agent-knowledge-tab` | studio | Agent editor Knowledge tab root; carries `data-kb-list-loaded="true"` on a successful fetch (DD-4, M24 F06 L03) |
| `agent-load-error` | studio | Agent editor — on the header's error slot (`span.editor-error`), present only while the fresh `GET /api/agents/{name}` has failed; the editor renders the last-known copy, the slot reads why Save is off and Save is disabled (squawk 0090) |
| `agent-picker` | chat | The agent picker `<dialog>`: an `App.ui.modal` chooser ("Start a chat with…", 640 wide at top 72, dismissible), built fresh on every `App.chat.openPicker` (M25 F4 L4a) |
| `agent-picker-close` | chat | The agent picker's "Esc" close button (accessible name "Close (Esc)"; the modal's `closeButton`, M25 F4 L4a) |
| `agent-picker-row` | chat | One agent option in the picker (`role=option`, `data-agent`; the `searchList` `rowTestid`; an agent in both "Recently used" and "All agents" has two, M25 F4 L4a) |
| `agent-picker-search` | chat | The agent picker's search input ("Find an agent"; the `searchList` `inputTestid`, focused on open, M25 F4 L4a) |
| `agent-rich-visuals-toggle` | studio | Agent editor General tab, Behavior section — the native `input[role=switch]` of the "Rich visuals" `App.ui.toggle` (`data-field="rich_visuals"`; a form field saved by Save, collected as a boolean; M35 F1 L03) |
| `agent-approved-change-note` | studio | Agent editor General tab — a quiet caption under each control that holds a value from an approved GleepGlorp proposal ("Changed by a change you approved in a GleepGlorp chat · {time} · Open chat"); `data-field` is the stored field (`description`, `llm_model` for the provider and model pair, `system_prompt`, `max_iterations`, `chat_history_retention_days`, `rich_visuals`, and on the Tools tab `subagents_enabled` and `subagents_limit`, sortie 37). Drawn from `App.approvals` at every mount, patch and live apply; cleared by Save and Cancel (M36 F2 L7). L8: also on the Tools, MCP and Knowledge tabs under a changed item (`data-field` is `tools`, `mcp_source_ids` or `kb_ids`, `data-item` the tool name, MCP source id or KB id) and at the top of the Rules and Routines lists (`data-field` `rules` / `routines`, no `data-item`) |
| `agent-stored-value-changed` | studio | Agent editor General tab — a `App.ui.status` note (hidden unless set) shown when a self-configuration approval or restore changed the stored description or system prompt while the operator had typed over that field: "The stored description changed. Save will replace it with your text." (or "system prompt"). Cleared by Save, Cancel and a new editor identity, and hidden once the field is clean again (M31 F2 L10a) |
| `agent-select-empty` | studio | Agents start page node WITH agents (the description plus "Pick an agent from the list to edit it."; M25 F3 L3, copy changed in M25 F6 L4c) |
| `agents-filter` | studio | Agents list filter input ("Filter agents"; matches name, model id and provider type slug) (M25 F3 L3) |
| `agents-list` | studio | Agents list column root, the `App.ui.listPane` `<section>` in the aside (M25 F3 L3) |
| `approval-mode-error` | studio | Self-configuration tab approval-mode toggle (M21 F02 L02) |
| `approval-mode-status` | studio | Self-configuration tab approval-mode status line (M21 F02 L02) |
| `approval-mode-toggle-btn` | studio | Self-configuration tab approval-mode on/off (M21 F02 L02); rendered as an `App.ui.toggle` checkbox `<input>` (it was the legacy `.tool-enable-switch`, deleted in M31 F5 L07) as of the HAT UX pass (M21 F02 L04) — same testid, moved from the retired `<button>` |
| `platform-sections` | admin | The Prompts page's mount for the platform prompt blocks (Flight 2 leg 1c, DD8; it replaced `base-prompt-content`) |
| `routine-flag` | studio | the flag (`App.ui.noteFlag`, subject routine) on a flagged routine row (M33 F2 L5) |
| `routine-origin` | studio | "Made by the agent" on a routine row whose `created_by` is `agent` (M33 F2 L5) |
| `routine-locked` | studio | the "Locked" chip on a routine row whose `locked` is true, after `routine-origin` (sortie 28) |
| `gleepglorp-prompt-content` | admin | The Prompts page's read-only GleepGlorp prompt block, the first layer (M36 F1 L08; `/api/info` `gleepglorp_prompt`) |
| `subagent-prompt-content` | admin | The Prompts page's read-only sub-agent prompt block, the last layer (M41 F1 HAT; `/api/info` `subagent_prompt`) |
| `rules-prompt-content` | admin | The Prompts page's read-only rules-layer example (M27 F3 L3) |
| `notes-prompt-content` | admin | The Prompts page's read-only notes-layer example (M27 F3 L3) |
| `secrets-prompt-content` | admin | The Prompts page's read-only secrets-layer example (sortie 10 B4) |
| `notes-prompt-content-tool-free` | admin | The Prompts page's read-only notes-layer example for a model without tools (no saving instructions; Flight 2 leg 1c) |
| `date-prompt-content` | admin | The Prompts page's read-only date-layer wording for an agent with the `current_time` tool (M28 F1 L3) |
| `date-prompt-content-without-tool` | admin | The Prompts page's read-only date-layer wording for an agent without the tool (M28 F1 L3) |
| `date-time-chosen` | admin | The chosen-zone line under "Choose a time zone" on the Date and time page (M28 F2 L3) |
| `date-time-approved-change-note` | admin | Date and time page — the follow note ("Changed by a change you approved in a GleepGlorp chat · {time} · Open chat") after the zone radio group when an approved GleepGlorp change moved the zone; one note, `aria-describedby`-linked to the mode radios and the search input; cleared by the operator's next choice and on a re-mount (M36 F5 L4b) |
| `tool-filled-note` | admin | Built-in tool editor — the quiet caption ("Filled by GleepGlorp · {time}", bot icon) under the Enabled switch or each config field a GleepGlorp form fill wrote (`data-field`), `aria-describedby`-linked to its control; none for a field whose row is hidden by `show_if`; drawn only while the control still holds the written value; gone after Save and Cancel (M36 F5 L4b) |
| `tool-approved-change-note` | admin | Built-in tool editor — the follow note under each of Enabled and the config fields an approved GleepGlorp change for the open tool changed (`data-field`), `aria-describedby`-linked to its control; gone after Save and Cancel (M36 F5 L4b) |
| `tool-grid-approved-change-note` | admin | Built-in tools grid — the follow note at the foot of a tool's card when an approved GleepGlorp change flipped its `enabled` switch (`data-field` `enabled`), `aria-describedby`-linked to the tile's switch; cleared by the operator's next toggle of that tile, a newer approval or the tile leaving the list (M36 F5 L4b) |
| `knowledge-settings-filled-note` | admin | Knowledge indexing page — the quiet caption under each of Chunk size, Chunk overlap, the watch switch and Reconciliation interval a GleepGlorp form fill wrote (`data-field` the kind's names `chunk_size_chars`, `chunk_overlap_chars`, `watch_enabled`, `reconcile_interval_seconds`), `aria-describedby`-linked to its control; gone after Save and Cancel (M36 F5 L4b) |
| `knowledge-settings-approved-change-note` | admin | Knowledge indexing page — the follow note under each field an approved GleepGlorp change changed (same `data-field` names), `aria-describedby`-linked to its control; gone after Save and Cancel (M36 F5 L4b) |
| `date-time-error` | admin | A failed save's server message on the Date and time page (M28 F2 L3) |
| `date-time-mismatch` | admin | The browser-zone mismatch hint on the Date and time page (M28 F2 L3) |
| `date-time-mode` | admin | The system / chosen-zone radio group on the Date and time page (M28 F2 L3) |
| `date-time-mode-system` | admin | The "Use the system time zone" radio (M28 F2 L3) |
| `date-time-mode-zone` | admin | The "Choose a time zone" radio (M28 F2 L3) |
| `date-time-preview-clock` | admin | What agents see: the app clock line (M28 F2 L3) |
| `date-time-preview-prompt` | admin | What agents see: the new-chat date line (M28 F2 L3) |
| `date-time-preview-tool` | admin | What agents see: the time tool's first line (M28 F2 L3) |
| `date-time-search` | admin | The zone chooser's search input (M28 F2 L3) |
| `date-time-status` | admin | The "Saved." status on the Date and time page: a persistent `role=status` region that holds one status only while there is something to say, so it takes no height when empty (M28 F2 L3; M31 F4 L09) |
| `date-time-prompt-muted` | admin | The "time tool is turned off" line under "A new chat starts with" on the Date and time page (M31 F4 L09; was the `.date-time-muted` class) |
| `date-time-use-browser` | admin | The "Use {browser zone}" button in the mismatch hint (M28 F2 L3) |
| `date-time-zone-row` | admin | A zone row or alias item in the chooser; `data-zone` is the name it saves (M28 F2 L3) |
| `save-connector-btn` | studio | Connector-editor header Save / Create, from `App.ui.editorShell` (`actions.save`); busy (disabled) while its request is in flight (M31 F3 L07a) |
| `save-knowledge-btn` | studio | Knowledge detail view header Save, disabled until dirty (`App.ui.editorShell` `save`; L6-D1, M24 F06 L06; replaces `kb-edit-save-btn`; M31 F3 L05a) |
| `self-config-card-prompt` | studio | the Agent prompt item card on the Self-configuration tab: an `App.ui.groupTile` (`expand: false`) with the enable switch, title, "Require approval" switch, one-line description, status area and two bordered expanders; `data-item="prompt"` (M33 F4 L06) |
| `self-config-card-routines` | studio | the Routines item card (same shape; `data-item="routines"`); absent for the `default` agent (M33 F4 L06) |
| `self-config-prompt-waiting` | studio | the Agent prompt card's "Waiting for approval" `<details>` expander (collapsed on arrival; hidden while nothing waits; opened by an action that fails or goes stale); its summary is `self-config-prompt-waiting-summary` (M33 F4 L06) |
| `self-config-prompt-waiting-summary` | studio | that expander's `<summary>` ("Waiting for approval" plus the `pending-count` chip) (M33 F4 L06) |
| `self-config-routine-action` | studio | a waiting item's action word (Create, Change or Cancel) (M33 F2 L5) |
| `self-config-routine-approve` | studio | a waiting routine change's Approve (M33 F2 L5) |
| `self-config-routine-approve-override` | studio | a stale routine change's "Approve anyway" (posts `?override=true`) (M33 F2 L5) |
| `self-config-routine-dismiss` | studio | a waiting routine change's Dismiss (M33 F2 L5) |
| `self-config-routine-error` | studio | a waiting item's error line (a 422 sentence or a failure) (M33 F2 L5) |
| `self-config-routine-flag` | studio | the routine flag on a waiting item or history row (M33 F2 L5) |
| `self-config-routine-history` | studio | the "Changes by the agent" list (`<ul>`), in the Routines card's History expander (M33 F2 L5; M33 F4 L06) |
| `self-config-routine-history-empty` | studio | the history's "No changes yet." line (M33 F2 L5) |
| `self-config-routine-history-older` | studio | history "Show older" (pages with `before`); hidden when a page is short (M33 F2 L5) |
| `self-config-routine-history-row` | studio | one resolved change (`<li>`, `data-id`, `data-status`) (M33 F2 L5) |
| `self-config-routine-history-status` | studio | a history row's status word (Applied, Dismissed or Withdrawn) (M33 F2 L5) |
| `self-config-routine-name` | studio | the routine's name on a waiting item or history row (textContent) (M33 F2 L5) |
| `self-config-routine-pending-count` | studio | the Routines card's waiting-changes count: a number chip in the "Waiting for approval" expander's summary (was a sentence line, M33 F4 L06; hidden with the expander at zero) (M33 F2 L5) |
| `self-config-routine-prompt-now` | studio | a changed routine's current prompt (`App.ui.codeBlock`) (M33 F2 L5) |
| `self-config-routine-prompt-proposed` | studio | a proposed routine prompt (`App.ui.codeBlock`) (M33 F2 L5) |
| `self-config-routine-proposal` | studio | one waiting routine change (`<li>`, `data-id`, `data-action`) (M33 F2 L5) |
| `self-config-routine-proposals` | studio | the "Waiting for approval" list (`<ul>`) (M33 F2 L5) |
| `self-config-routine-proposals-empty` | studio | the plain "Waiting for approval (0)" line that replaces the expander while nothing waits ("Nothing waiting." before M33 F4 L06); takes focus when the queue empties (M33 F2 L5) |
| `self-config-routine-stale-current` | studio | the stale panel's current prompt (`App.ui.codeBlock`) (M33 F2 L5) |
| `self-config-routine-stale-proposed` | studio | the stale panel's proposed prompt (`App.ui.codeBlock`) (M33 F2 L5) |
| `self-config-routine-when` | studio | a waiting item or history row's time (full ISO in `title`) (M33 F2 L5) |
| `self-config-routines-approval-status` | studio | the Routines item's approval status line (M33 F2 L5) |
| `self-config-routines-approval-toggle` | studio | "Require approval for routine changes" switch (immediate PUT) (M33 F2 L5) |
| `self-config-routines-history-details` | studio | the Routines card's "History" `<details>` expander ("Changes by the agent", 20 a page); its summary is `self-config-routines-history-details-summary` (M33 F4 L06) |
| `self-config-routines-history-details-summary` | studio | that expander's `<summary>` ("History") (M33 F4 L06) |
| `self-config-routines-error` | studio | the Routines item's switch error line (M33 F2 L5) |
| `self-config-routines-live` | studio | the Routines item's polite live line ("Approved Change of {name}.", "Pending changes were withdrawn.") (M33 F2 L5) |
| `self-config-routines-status` | studio | the Routines item's enable status line (M33 F2 L5) |
| `self-config-routines-toggle` | studio | "Let this agent manage its routines" switch (immediate PUT); the card's `App.ui.groupTile` master (M33 F2 L5; M33 F4 L06) |
| `self-config-routines-waiting` | studio | the Routines card's "Waiting for approval" `<details>` expander (collapsed on arrival; hidden while nothing waits); its summary is `self-config-routines-waiting-summary` (M33 F4 L06) |
| `self-config-routines-waiting-summary` | studio | that expander's `<summary>` ("Waiting for approval" plus the count chip) (M33 F4 L06) |
| `time-tool-note` | studio | The agent Tools tab's note on the `current_time` tool row: always available, even with a limited tool list (M28 F1 L3) |
| `cancel-agent-btn` | studio | |
| `editor-more-btn` | studio | The editor header's "More actions" menu trigger (`App.ui.editorShell` `actions.secondary`, sortie 21 HAT feature): below 768px it replaces the secondary header buttons (the agent editor's Chat); its items are `{secondary testid}-menu-item` (`agent-chat-btn-menu-item`), `role="menuitem"` |
| `cancel-mcp-source-btn` | studio | |
| `cancel-provider-btn` | admin | |
| `cancel-tool-btn` | admin | |
| `chat-agent-line` | chat | The chat header's "with {agent}" line (12px, `--fg-muted`; "Default agent" for a null agent; blank while a cold `#chats/~new/{agent}` validates the agent) (M25 F4 L4b) |
| `chat-agent-error` | chat | An agent error in the log (M31 F6 L05c, A4): an `App.ui.notice` danger line, "The agent couldn't finish this reply.", for a `system` frame whose content starts "Agent error: "; holds `chat-agent-error-details` |
| `chat-agent-error-details` | chat | The agent error's collapsed "Technical details" (`App.ui.disclosure`, plain variant); its body is the raw text after the "Agent error: " prefix (M31 F6 L05c) |
| `chat-approval-line` | chat | The muted line for an approved proposal in place of the marked user message (M36 F2 L6, DD8, board option B): "You approved this change. GleepGlorp is continuing." (`approved`) or "You approved this change." (`approved_no_turn`), an `App.ui.notice`, drawn live and on replay; a dismissal draws nothing; it is a boundary for card placement |
| `chat-attach-btn` | chat | The composer's Attach images (`btn-ghost btn-sm btn-icon`, the paperclip icon, `aria-label="Attach images"`); opens the hidden `chat-image-input` (M25 F4 L5; a plus-icon `btn-outlined-primary` "Attach image" before) |
| `chat-attachment` | chat | one per staged-image chicklet (chat-attachments row) |
| `chat-attachment-remove` | chat | one per chicklet — removes just that image |
| `chat-consent-link-url` | chat | The sign-in link block's read-only URL field in a chat's login-required group, shown once the consent URL is known (`App.ui.consentLink.build(url, {surface: 'chat'})`, `consent-link.js`; sortie 04 DD1) |
| `chat-consent-link-open` | chat | The block's "Open sign-in page" `<a target="_blank" rel="noopener noreferrer">` styled as a button (sortie 04 DD1) |
| `chat-consent-link-copy` | chat | The block's Copy button (clipboard, `execCommand` fallback; sortie 04 DD1) |
| `chat-widget` | chat | A widget card drawn from a `widget` fenced block in an assistant reply (`App.ui.widget`, `testid: 'chat-widget'`; M35 F2 L6, DD1). The `figure` carries `data-widget-key` (`{session id}:{source hash}:{n}`). Derived from it (see "Widget card family"): `chat-widget-frame` (the iframe), `chat-widget-pause`, `chat-widget-restart`, `chat-widget-paused` (the header chip), `chat-widget-start`, `chat-widget-stopped`, `chat-widget-status`, `chat-widget-source-details` (View source) + `chat-widget-source`, and, for a too-large or cut-off block, `chat-widget-notice` (+ `chat-widget-notice-details`) |
| `chat-copy-status` | chat | The one visually hidden `role=status` node (in the chat chrome, outside the `role=log` message list) every "Copy reply" confirmation announces in (M31 F6 L05c) |
| `chat-chart` | chat | A chart drawn from a `chart` fenced block in an assistant reply (`App.ui.chart.block`, `testid: 'chat-chart'`; M35 F1 L2, DD15). Derived from it: `chat-chart-plot`, `chat-chart-tooltip`, `chat-chart-live` (the keyboard-reading live node), `chat-chart-data` (the "Show data" disclosure) and, for a broken or cut-off block, `chat-chart-error` (+ `chat-chart-error-details`); the root carries the stable `data-chart-type` |
| `chat-attachments` | chat | chicklet row above the composer box, inside the composer wrapper (`.ui-composer`; above the old `.input-area` row before M25 F4 L5) |
| `chat-attachments-status` | chat | visually-hidden aria-live="polite" status; announces a stage/remove delta, separate from the chicklet row (M18 F03 L01) |
| `chat-drawer` | chat | The agent drawer: the static shell slot `<aside id="chat-drawer" aria-label="This chat's agent">` after `<main>` in `index.html` (also set by `App.ui.drawer`'s test id option in `areas/chat/agent-drawer.js`), filled by the chat area and toggled with `hidden`: shown only on Chats with a chat open and its mode's state open; push (a 320px flex sibling, open by default) at 1280px and wider, overlay (closed by default) below; `data-mode` mirrors the mode (M25 F4 L6, DD7) |
| `chat-drawer-notices` | chat | Sortie 07 L05 (DD12) — the drawer's read-only "Needs attention" group (an agent's tool-override notices), between the facts and "What it can use"; present only when the agent has notices |
| `chat-drawer-notices-link` | chat | Sortie 07 L05 — "Open the agent's Tools tab", a link to `#agents/{name}/tools` inside `chat-drawer-notices` |
| `chat-drawer-facts` | chat | The drawer's facts `<dl>`: Model (mono), Provider (the provider's display name), Chats (the `sessions` count, connector sessions included); Chats only for the default or a deleted agent (M25 F4 L6) |
| `chat-drawer-note` | chat | The drawer's state line for a non-agent view: "The default agent", "This agent no longer exists" or "Loading…" (M25 F4 L6) |
| `chat-drawer-notes` | chat | the drawer Notes group's `<ul>` of notes (M27 F2 L3) |
| `chat-drawer-notes-flag` | chat | the warning-triangle (`alert-triangle`, `role=img`) on an untrusted note in the drawer; its `title` and accessible name are "Check this note: it was written after content that didn't come from you ({sources}). It may have been planted." (M27 F3 L2; replaces `chat-drawer-notes-check`) |
| `chat-drawer-notes-pending` | chat | the drawer Notes group's `<ul>` of pending notes (the open chat's prompt does not carry them yet), muted, under the Pending subheading (M27 F3 L2) |
| `chat-drawer-notes-pending-head` | chat | the "Pending · used from the next chat" subheading above the pending list (M27 F3 L2) |
| `chat-drawer-notes-empty` | chat | the Notes group's "No notes yet" (M27 F2 L3) |
| `chat-drawer-notes-item` | chat | one note in the drawer (`<li>`, `data-id`, `data-number`, full text in `title`) (M27 F2 L3) |
| `chat-drawer-notes-kept` | chat | the Notes group's "{n} kept" line, shown only while notes are off and some are stored (M27 F2 L3) |
| `chat-drawer-notes-off` | chat | the Notes group's "Off" (M27 F2 L3) |
| `chat-drawer-rule` | chat | one enabled rule in the drawer's Rules group (`<li>`, full text in `title`, text clamped to two lines) (M27 F1 L2) |
| `chat-drawer-routine` | chat | the drawer's Routine fact value (`<dd>`: "{name} · last ran {day} {time}"), present only when the open chat's join metadata carries a routine (M33 F1 L7) |
| `chat-drawer-routines` | chat | the drawer Routines group's `<ul>` (M33 F1 L7) |
| `chat-drawer-routine-item` | chat | one routine in the drawer's Routines group (`<li>`, name + "Next …"/"Off"/"Done" meta, full name in `title`) (M33 F1 L7) |
| `chat-drawer-rules` | chat | the drawer Rules group's bulleted `<ul>` of enabled rules (M27 F1 L2) |
| `chat-drawer-rules-off` | chat | the Rules group's "{n} off" line, present only when some rules are disabled (M27 F1 L2) |
| `chat-drawer-settings-link` | chat | The drawer footer's **Open agent settings** (`App.ui.button` secondary, the `settings` gear): `go(#agents/{name})`, then `App.studio.clearAgentFilter()` on a commit; its footer is hidden for a deleted or a loading agent (M25 F4 L6); for GleepGlorp (M36 F1 L04) the label is "Open GleepGlorp settings" and it goes to `#settings/gleepglorp` |
| `chat-drawer-close` | chat | The agent panel header's Close button (sortie 21 L2; `App.ui.button` ghost, icon-only `x`, `aria-label="Close agent panel"`, `aria-keyshortcuts="Escape"`): shown only below 768px, while the panel fills the pane (CSS on the drawer's `data-mode="fill"`); it closes the panel and focus returns to the chat-header toggle |
| `chat-drawer-toggle` | chat | The chat header's drawer toggle at its end (`btn-ghost btn-icon`, the `panel-right` icon, `aria-label="Show this chat's agent"`, `aria-pressed` = open, `aria-controls="chat-drawer"`); hidden while idle (M25 F4 L6) |
| `chat-drawer-uses` | chat | The drawer's "What it can use" (A13): an `h3`, then `.chat-drawer-group[data-group=rules|notes|routines|knowledge|mcp|secrets|tools|rich-visuals|self-configuration|subagents]` (Rules first, Sub-agents last (M41), Secrets between MCP servers and Built-in tools in sortie 10, M27 F1 L2), each an `h4` over a list, "None", "Loading…" or "Couldn't load" (M25 F4 L6) |
| `chat-discarded` | chat | The muted "Queued message discarded." line after "Stopped." when the Stop discarded a held message; never stored (M31 F6 L05c, B9) |
| `chat-empty-new-btn` | chat | The empty state's New chat (`App.ui.button` primary, square-pen icon), inside `chat-welcome` when setup is complete and no chat is open; opens the agent picker. Absent in the setup-guidance state (M25 F4 L4b) |
| `chat-header` | chat | The chat header (`<header>`, 48px, hairline; reference spec 5.2): an `h1` with the chat's title (read from the `sessions` store by id, so it follows the auto-title) or "New chat", and `chat-agent-line`. Hidden while idle (M25 F4 L4b) |
| `chat-image` | chat | A tool image card drawn from an `image` fenced block in an assistant reply (`App.ui.toolImage`, `testid: 'chat-image'`; sortie 29 L3, DD11). The `figure` carries `data-image-id` (the stored image id). Derived from it (see "Tool image card family"): `chat-image-view` (the View button) and `chat-image-missing` (the not-available note) |
| `chat-image-input` | chat | The composer's hidden `<input type=file accept=image/* multiple>`, named "Attach images" by `aria-label` since M25 F4 L5 (squawk 0110) |
| `chat-input` | chat | The composer's `<textarea rows=2>` (an `<input>` before M25 F4 L5), labelled by a visually hidden `<label for>` "Message" (no `aria-label`); placeholder "Message {agent}…"; Enter sends, Shift+Enter is a newline, an IME-composing Enter does nothing |
| `chat-model` | chat | The composer toolbar's model id: the open or pending chat's agent's `llm_model` from the `agents` store, 11px `--font-family-mono` in `--fg-muted`; empty when unknown (M25 F4 L5) |
| `chat-new-state` | chat | The new-chat state (reference spec 5.4), shown only while a chat is pending: a `badge badge--{providerType}` whose text is the model (A20), the agent name (`h2`), the description, and `chat-pick-different-btn` (M25 F4 L4b) |
| `chat-new-state-model` | chat | The new-chat state's model line for GleepGlorp (M36 F1 L04): the badge reads "Built in" (`badge--builtin`), this line carries the model; hidden for any other agent and with no model |
| `chat-new-gleepglorp-setup` | chat | The new-chat state's GleepGlorp setup block (M36 F1 L04, board screen 3): the "quiet next step" (option A: a plain wrapper, no banner or warning tone; a muted line with an info icon, then the action), shown only while GleepGlorp is off ("GleepGlorp is turned off. Turn it on to chat with it."), needs a model ("Choose a model to start chatting with GleepGlorp.") or has no model provider at all ("Add a model provider to start chatting with GleepGlorp."); holds the action below |
| `chat-new-gleepglorp-setup-live` | chat | A persistent visually hidden `role="status"` region in the new-chat state (built once, not a second banner): holds the setup sentence while the block above shows and is empty otherwise, so a screen reader announces it (WCAG 4.1.3) |
| `chat-new-gleepglorp-setup-action` | chat | The setup block's one primary button (M36 F1 L04): "Open GleepGlorp settings" (off), "Choose a model" (needs a model; both go to `#settings/gleepglorp`) or "Add a model provider" (no providers; `#library/providers/~new`) |
| `chat-health-banner-action` | chat | The chat health banner's button (M36 F1 L04), present only for a stored GleepGlorp chat in a `gleepglorp_off`, `gleepglorp_needs_model` or `gleepglorp_provider_missing` status: "Open GleepGlorp settings" (`#settings/gleepglorp`); the banner text is the state's sentence (off adds "Turn it on to continue this chat.") |
| `chat-pick-different-btn` | chat | The new-chat state's "Pick a different agent" (`btn-ghost btn-sm`); opens the agent picker, and a pick replaces the pending chat (M25 F4 L4b) |
| `chat-row` | chat | A Chats list row: an `App.ui.listPane` `<a href="#chats/{id}">` with `data-id` (rowStyle `chats`: title, time, agent, a connector's platform badge), or the pending chat's row (`data-pending="true"`, no `data-id`, href `#chats/~new/{agent}`) (M25 F4 L4a) |
| `chat-row-delete` | chat | A Chats list row's delete action ("Delete chat: {title}"; arm, then confirm through `App.ui.confirm`); never on the pending row (M25 F4 L4a) |
| `chat-stopped` | chat | The muted "Stopped." line after a `cancelled` frame; never stored, so a re-join shows none (M31 F6 L05c, B9) |
| `chat-wait-ended` | chat | The muted line for a sign-in that finished after the chat had moved past its wait (`done` with `wait_ended`): the paused step was not run; never stored, so a re-join shows none (sortie 40) |
| `chat-step-limit` | chat | The muted step-limit line: drawn live from the `step_limit` frame, and on replay from the stored `step_limit` event after the turn's work group (M31 F6 L06, DD8; sortie 39, DD4) |
| `chat-cut-off` | chat | The framed notice after a reply that ran out of room (output limit or context window): drawn at `done` from the `cut_off` frame, and on replay from the stored `cut_off` event; sits directly after the reply, or after the turn's work group when the reply has no text (sortie 30, DD5) |
| `chat-cut-off-continue` | chat | The cut-off notice's Continue button: sends `continue` through `send.sendText`; only the chat's latest turn carries one, a new user message or log wipe removes it (sortie 30, DD5) |
| `chat-step-limit-link` | chat | Its "max iterations" link to `#agents/{name}`; absent for the default or a deleted agent (M31 F6 L06) |
| `proposal-card` | chat | The GleepGlorp proposal card, a `<section>` with `data-proposal-id`, `data-state` (`pending`, `applying`, `applied`, `dismissed`, `failed`, `stale`, `withdrawn`) and `aria-label` "Proposed change: {title}"; `aria-busy` on its `.chat-proposal-body` (never the root, which holds the status node) while applying. Placed after the turn that made it (M36 F2 L6, DD6). Part of the behavior tests' contract (DD14): a change here re-authors `tests/behavior/gleepglorp-proposal-*.md` |
| `proposal-title` | chat | The card's title `h3` ("Create agent “X”", "Change rule N of “X”", ...) |
| `proposal-table` | chat | The card's `App.ui.changeTable` (the fields; two columns for a change; or the stale panel's Current and Proposed); a long value's Show all button is `proposal-table-more` (one column) or `proposal-table-more-now` / `proposal-table-more-proposed` (two columns, `data-column`, named "Show all {label} (now|proposed)") |
| `proposal-announce` | chat | The card's one polite `role=status` node (visually hidden), which speaks "GleepGlorp proposed a change: {title}." on a live arrival and then each resolved state once; the card root is `aria-live="off"` |
| `proposal-approve` | chat | Approve (primary); `aria-disabled="true"` (focusable, never the native attribute) while a turn runs or the request is out ("Approving…") |
| `proposal-dismiss` | chat | Dismiss (secondary) |
| `proposal-approve-anyway` | chat | Approve anyway (primary), shown in the stale state; approves with `?override=true` |
| `proposal-try-again` | chat | Try again (primary), shown in the failed state; approves again |
| `proposal-error` | chat | The failed state's `App.ui.status` (danger, `role=alert`, no LED): "Couldn't apply this change." then each error with its field label |
| `proposal-notice` | chat | A neutral status line in an open card: "GleepGlorp is still working. Try again when it finishes." (a 409 busy) or "Couldn't reach the app. Try again." (holds `proposal-notice-details`, the raw message) |
| `proposal-notice-details` | chat | The "Technical details" disclosure under an unreachable-app notice |
| `proposal-stale` | chat | The stale state's warning `App.ui.banner` (`role=alert`): "{Fields} changed after GleepGlorp proposed this. Approving anyway replaces the current value below." |
| `proposal-flag` | chat | The "Check this proposal" `App.ui.noteFlag` (warning triangle) on a proposal made after untrusted content |
| `proposal-source-hint` | chat | "Proposed after GleepGlorp read content not from you: {sources}. Read every field before you approve." under the head, with `proposal-flag` |
| `proposal-details` | chat | The folded (applied or dismissed) card's "Details" `App.ui.disclosure` (plain), holding the table |
| `proposal-open-agent` | chat | The applied line's "Open agent" link to `#agents/{name}` (`/rules-and-notes` or `/routines` for a rule or routine) |
| `proposal-open-item` | chat | The applied line's "Open MCP server" link to `#library/mcp/{id}`, for a create as well as a change (the applied `target_id`); the id-targeted kinds' counterpart of `proposal-open-agent` (M36 F4 L4b) |
| `proposal-warning` | chat | One line of an open card's footer saying what to know before approving (an MCP server's Sensitive values meeting a new address or command, a first package download); the server's `warnings` (M36 F4 L4b) |
| `proposal-status-line` | chat | The folded line of an applied, dismissed or withdrawn card |
| `fill-receipt` | chat | The GleepGlorp form-fill receipt, a `div[role=group]` (not a region landmark) with `data-fill-id` and `data-status` (`sent`, `applying`, `filled`, `partly_filled`, `not_filled`, `replaced`) and `aria-label` "Form fill: {title}"; `aria-busy` on its `.chat-proposal-body` (never the root, which holds the status node) while `sent` or `applying`; also carries `data-card-kind="fill"`, `data-card-id`, `data-card-created` and `data-card-call` (the order shared with the proposal cards). Drawn in every chat instance showing the conversation, literal and unprefixed (tell the drawer's apart by `#gleepglorp-drawer`); held while a turn runs, then placed after the turn that made it (M36 F3 L6) |
| `fill-receipt-headline` | chat | The receipt's status words: "Filling the form…", "Form filled", "Form partly filled", "Form not filled", "Replaced by a newer fill." |
| `fill-receipt-title` | chat | The fill's title `h3` ("Change agent “X”", "Create agent “X”"); not drawn on a replaced receipt |
| `fill-receipt-detail` | chat | "{n} fields · Not saved" on a filled or partly filled receipt |
| `fill-receipt-kept` | chat | A partly filled receipt's "You had changed {labels} and not saved them, so I left them." |
| `fill-receipt-reason` | chat | A not-filled receipt's reason line (in Chats, stayed on the page, editor could not open, agent gone) |
| `fill-receipt-stale` | chat | "Changed since GleepGlorp filled it: {labels}." on a receipt that offers Fill now and has changed fields |
| `fill-receipt-flag` | chat | The "Check this form fill" `App.ui.noteFlag` (subject `fill`) on a fill made after untrusted content |
| `fill-receipt-fill-now` | chat | Fill now (primary), drawer only: on a not-filled receipt (not "agent gone"), on a sent fill this window is not applying, and on an applying fill whose claim is over 120 s old; calls the instance's `fillHooks.fillNow(view)` |
| `fill-receipt-notice` | chat | "Still being applied in another window." on an applying receipt after a Fill now whose claim was refused (M36 F3 L6 Part B); gone when the fill's status next changes |
| `mcp-filled-note` | studio | MCP server editor — the quiet caption ("Filled by GleepGlorp · {time}", bot icon) under each control a GleepGlorp form fill wrote (`data-field` `name`, `type`, `url` or `command` for the command and its arguments), and one note under the env or headers table (`data-field` `env` or `headers`: "Filled by GleepGlorp: A, B." plus "Enter the value for X." for each empty Sensitive row). Each is `aria-describedby`-linked to its control (the table note to the table); drawn by `mcp-editor-fill.js` only for a control that still holds the written value; gone after Save, Cancel and a remount (M36 F4 L4b) |
| `mcp-approved-change-note` | studio | MCP server editor — the follow note under the header after an approved GleepGlorp change for the open server landed in it ("Changed by a change you approved in a GleepGlorp chat · {time} · Open chat"; the link is a native `<a>`); gone after Save, Cancel and a remount (M36 F4 L4b) |
| `provider-filled-note` | studio | Model provider editor — the quiet caption ("Filled by GleepGlorp · {time}", bot icon) under each control a GleepGlorp form fill wrote (`data-field` `name`, `type`, `base_url`, `num_ctx`, `thinking_enabled` or `reasoning_effort`), and under the key row (`data-field` `api_key`) when the key was cleared or must be entered: "Enter the key for this type." ("Enter the token from claude setup-token." for the token type; "Check the key for this type." when the operator typed one). Each is `aria-describedby`-linked to its control (the key note to the key input); drawn by `provider-editor-fill.js` only for a control that still holds the written value; gone after Save, Cancel and a remount (M36 F4 L5b) |
| `kb-filled-note` | studio | Knowledge-base create and edit forms — the quiet caption ("Filled by GleepGlorp · {time}", bot icon) under the Name or Description field a GleepGlorp form fill wrote (`data-field` `name` or `description`), `aria-describedby`-linked to its input; drawn by `knowledge-editor-fill.js` only for a control that still holds the written value; gone after Save, Cancel and a remount (M36 F5 L3b) |
| `kb-approved-change-note` | studio | Knowledge-base edit form — the follow note ("Changed by a change you approved in a GleepGlorp chat · {time} · Open chat") under each of Name and Description an approved GleepGlorp change for the open base changed (`data-field`), `aria-describedby`-linked to its input; gone after Save and Cancel (M36 F5 L3b) |
| `secret-filled-note` | studio | Secret editor — the quiet caption ("Filled by GleepGlorp · {time}", bot icon) under the Name or Description field a GleepGlorp form fill wrote (`data-field` `name` or `description`); one under the Allowed tools chips (`data-field` `allowed_tools`: "Filled by GleepGlorp: added X, Y.", the tools added against the saved list); and, on a create fill, one under the Values table (`data-field` `values`: "Enter the value for {key}, then Create.", or "Enter a key and value, then Create." with no key) while row 0's value is empty. Each is `aria-describedby`-linked to its control (the table note to row 0's value input); a fill never writes a value; drawn by `secret-editor-fill.js` only for a control that still holds the written value; gone after Save, Cancel and a remount (M36 F5 L3b) |
| `secret-approved-change-note` | studio | Secret editor — the follow note under each of Name, Description and Allowed tools an approved GleepGlorp change for the open secret changed (`data-field`), `aria-describedby`-linked to its control; the Values table is never touched; gone after Save and Cancel (M36 F5 L3b) |
| `provider-approved-change-note` | studio | Model provider editor — the follow note under the header after an approved GleepGlorp change for the open provider landed in it ("Changed by a change you approved in a GleepGlorp chat · {time} · Open chat"), or, when the approval changed the provider's type while the editor holds unsaved edits, "This provider's type changed; Cancel to see it"; gone after Save, Cancel and a remount (M36 F4 L5b) |
| `agent-filled-note` | studio | Agent editor — a quiet caption ("Filled by GleepGlorp · {time}", bot icon) under each control a GleepGlorp form fill wrote, in create and edit mode; `data-field` is the stored key (`name`, `description`, `llm_model` for the provider and model pair, `system_prompt`, `max_iterations`, `chat_history_retention_days`, `rich_visuals`, `subagents_enabled`, `subagents_limit`, or `tools` / `mcp_source_ids` / `kb_ids` with `data-item`). Coexists with `agent-approved-change-note`; drawn by `agent-editor-fill.js` at every mount and after a fill, only for a control that still holds the written value; gone after Save, Cancel, a patch and closing the editor (M36 F3 L6 Part B), except that the two sub-agents notes (Tools tab) survive a patch and a refused sub-agents save while the value is staged (sortie 37) |
| `fill-receipt-announce` | chat | The receipt's one polite `role=status` node (visually hidden): it says the headline, title, field count and (partly filled) the kept sentence once per status change, and "Still being applied in another window." once per Fill now press that produces it; silent on a reload or replay draw |
| `chat-step-limit-continue` | chat | The step-limit notice's Continue button: sends `continue` through `send.sendText`; only the latest notice carries one (on replay, only the chat's latest turn), a new user message or log wipe removes it (M31 F6 L10d; sortie 39) |
| `chat-telemetry` | chat | The context-usage readout (`App.ui.telemetry`) in the composer's telemetry row; `role=status`, `tabindex=0`, shown only while a chat is joined; the chat area's `_telemetry()` is its handle (M31 F6 L05c) |
| `chat-send-btn` | chat | The composer's Send (`btn-filled-primary`, the send icon and label, `aria-keyshortcuts="Enter"`), at the toolbar's end |
| `chat-stop-btn` | chat | The composer's Stop (`btn-muted-destructive`), hidden unless the open chat has a turn in flight; just before Send when shown |
| `subagent-dock` | chat | The sub-agents dock (`App.ui.subagentDock`, Mission 41 F2 L2): a `<section>` landmark named "Sub-agents" between the health banner and the composer in the Chats profile; hidden while no run of the chat is waiting or running and wakes are not paused |
| `subagent-dock-badge` | chat | A live line's "Background" badge (M41 F3 L4, `ui-subagent-dock-badge`): text beside the name button, never inside it, on a run the agent left running after its reply; the header then reads "· N running in the background" when every live line has one |
| `subagent-dock-cap` | chat | The dock's muted cap line under the header (M41 F3 L4): "{agent} stopped continuing on its own. Sub-agents that return are handed over with your next message."; shown while the read's `wakes_paused` is true (the dock stays shown for it); announced once through `subagent-dock-status` |
| `chat-subagent-wake-line` | chat | The muted line that replaces a sub-agent wake or check-in message's bubble (M41 F3 L4, an `App.ui.notice`, `data-kind="returned"` or `"checkin"`): one left-aligned muted line: "Sub-agent returned: {name} · {time}" (the name an inline-text button, "Open {name}", opens the run's view) or "{N} sub-agents returned · {time}", or "Check-in · {N} sub-agents still running · {time}"; drawn live and on replay (keyed on the mark); a boundary for card placement |
| `subagent-dock-header` | chat | The dock's heading: the title "Sub-agents" then the counts ("· 2 running · 1 waiting · 1 done"); Stop all sits beside it |
| `subagent-dock-title` | chat | The dock's title span, the landmark's `aria-labelledby` target |
| `subagent-dock-stop-all` | chat | The dock's Stop all (named "Stop all sub-agents"); shown only while a run is waiting or running; stops the chat's sub-agents, not the turn |
| `subagent-dock-list` | chat | The dock's scrolling list of lines (max height about a third of the pane) |
| `subagent-dock-line` | chat | One run's `<li>` (`data-run-id`, `data-state`) |
| `subagent-dock-name` | chat | A line's name button (opens the sub-agent's view, `subagent-view`) |
| `subagent-dock-state` | chat | A line's state words ("Running · read_file · 0:12", "Waiting for the model · 0:03", "Done · 2 tool calls · 0:09", "Stopped by you") |
| `subagent-dock-stop` | chat | A line's Stop (named "Stop {name}"); on waiting and running lines only |
| `subagent-dock-status` | chat | The persistent polite status node beside the copy-status node, outside the dock: announces each ending seen live ("{name}: Done") |
| `subagent-view` | chat | The read-only sub-agent view (Mission 41 F2 L3, `areas/chat/subagent-view.js`): a `.chat-chrome` child after the dock and before the composer; empty and `hidden` until a dock line opens it, then it takes over the pane (`chat-chrome--subagent` on the chrome hides the log, the banner, the dock and the composer). Everything inside it carries `subagent-view-*` ids; the shared ids inside it (`message`, `turn-work`, ...) are scoped by this ancestor, as the drawer's are |
| `subagent-view-back` | chat | The view's "Back to chat" button, at its top |
| `subagent-view-heading` | chat | The view's `h2` (the sub-agent's name, `tabindex="-1"`): focus lands here on open and when Stop leaves while focused; the `aria-labelledby` target of its section |
| `subagent-view-subtitle` | chat | "Sub-agent of {agent}" |
| `subagent-view-model` | chat | `model · Provider` |
| `subagent-view-state` | chat | The state line (the dock's words: "Running · thinking · 0:12", "Done · 2 tool calls · 0:09", the ending words); its own 1 s tick patches the elapsed time while the run is live; Stop sits beside it (`subagent-view-stop`, named "Stop {name}", waiting and running only) |
| `subagent-view-stop` | chat | The view's Stop (named "Stop {name}"); present only while the run is waiting or running |
| `subagent-view-reason` | chat | The reason text of a run that ended without a report (`error`, `needs_sign_in`, `step_limit`, `out_of_room`); hidden when there is none |
| `subagent-view-unavailable` | chat | "This sub-agent is no longer available." (a 404 on open, or on a later live read under the state line) |
| `subagent-view-log` | chat | The view's own scroll container (not `role=log`, not `.messages`): the task bubble, the work group and the report, drawn by the view's own transcript |
| `subagent-view-footer` | chat | "A sub-agent takes its task from {agent} and cannot be messaged." in the composer's place |
| `subagent-tool-open` | chat | Mission 41 F2 L4 (DD8): the sub-agent's name as a button on its `start_subagent` result line in a turn's work (the call line has none; a refused start has none); `data-handle` is `s{seq}`, named "Open sub-agent {name}"; opens the run matched by that handle, never by tool-call id. Absent from the sub-agent view's own transcript |
| `turn-work-subagents` | chat | Mission 41 F2 L4 (DD6): the work header's sub-agent node after the tool count ("· 2 sub-agents · 1 running · 1 waiting" while working; "· 2 sub-agents · 1 ended with an error · 1 stopped" after); `hidden` and empty when the turn started none; `aria-hidden` (the summary's `aria-label` carries the counts) |
| `chat-welcome` | chat | The pane's empty and setup-guidance state (idle with no chat to auto-join): the mascot, the "Hello." `h1`, the idle notice, then the prompt and `chat-empty-new-btn` (setup complete) or the guidance links (setup incomplete). Since M25 F4 L4b it no longer holds an agent list |
| `chat-welcome-mascot` | chat | |
| `chats-filter` | chat | The Chats list's "Search and filter" panel: a plain-variant `App.ui.disclosure` in the pane's filter block, collapsed on arrival (M38 F2 L4) |
| `chats-filter-agent` | chat | The panel's Agent menu trigger (a multi `App.ui.menu`, icon-only `bot`, a count pill; named "Filter by agent: all agents" / "Filter by agent: A, B") (M38 F2 L4) |
| `chats-filter-agent-item` | chat | An Agent menu item (`menuitemcheckbox`): "All agents" and one per agent with its chat count. All share this id and are told apart by accessible name; there is no per-item `data-value` (M38 F2 L4) |
| `chats-filter-agent-menu` | chat | The Agent menu's popup (`role=menu`, named "Agents") (M38 F2 L4) |
| `chats-filter-az` | chat | The A-Z toggle (icon-only, "Sort by title", `aria-pressed`) (M38 F2 L4) |
| `chats-filter-bar` | chat | The panel's icon bar, a `role=group` named "Filter and sort" (not a toolbar) holding Unread, A-Z, Agent and Mark read (M38 F2 L4) |
| `chats-filter-clear` | chat | The empty state's "Clear search and filters" button (the list pane's `emptyAction`); hidden while a message search is pending (M38 F2 L4) |
| `chats-filter-summary` | chat | The panel's `<summary>` ("Search and filter" with the header note: "N of M shown", " · A–Z", "All chats · A–Z") (M38 F2 L4) |
| `chats-filter-unread` | chat | The Unread toggle (ghost, `dot` icon, the bare count as its label, named "Unread only, N", `aria-pressed`) (M38 F2 L4) |
| `chats-list` | chat | Chats list column root, the `App.ui.listPane` `<section>` in the aside (title "Chats", 300px; M25 F4 L4a) |
| `chats-mark-read` | chat | "Mark all read" / "Mark N read" on the unread chats shown; `aria-disabled` (never `disabled`) at zero and while its request runs (M38 F2 L4) |
| `chats-new-btn` | chat | The Chats list's full-width New chat button (the pane's header block); opens the agent picker; natively disabled while setup is incomplete (M25 F4 L4a) |
| `chats-search` | chat | The panel's search input (`App.ui.clearableInput`, named "Search chats"; Escape clears) (M38 F2 L4) |
| `chats-search-message-text` | chat | The "Include message text" switch (on by default; on the native input) (M38 F2 L4) |
| `chats-search-note` | chat | The panel's polite live note for message search: unavailable, or still indexing (M38 F2 L4); always rendered, zero height when empty |
| `confirm-dialog-overlay` | shell | |
| `connector-card` | studio | Library list connector row (an `<a href="#library/connectors/{id}">`, M25 F3 L4a; was the Connectors grid tile, M23 F02 L02) |
| `connector-delete-error` | studio | Connector-editor Danger Zone failed-DELETE notice (`App.ui.dangerZone` `notice`, role=alert) (M31 F3 L07b) |
| `connector-doctor-result` | studio | Connector-editor doctor probe result, an `App.ui.status` line (hidden until a run; danger with the response's error text on a non-OK response) (M23 F02 L02; M31 F3 L07a) |
| `connector-pairing-btn` | studio | Connector-editor "Generate pairing code" (`App.ui.button`) (M23 F02 L02; M31 F3 L07b) |
| `connector-pairing-code` | studio | Connector-editor pairing-code result — the code itself, a read-only input named "Pairing code" (`App.ui.copyField`) (Squawk 0043; M31 F3 L07b) |
| `connector-pairing-copy-btn` | studio | Connector-editor pairing-code copy button, named "Copy pairing code" (`copyField` `copyTestid`) (Squawk 0043; M31 F3 L07b) |
| `connector-pairing-result` | studio | Connector-editor pairing result region: a status line (Generating…/failure), then the copy field and the expiry line (M23 F02 L02; M31 F3 L07b) |
| `connector-setup-steps` | studio | Connector-editor inline setup-steps section container, both create and edit (Squawk 0046) |
| `connector-setup-steps-doc-ref` | studio | Connector-editor inline setup-steps plain-text reference naming `docs/connector-setup.md` — not a link; only `/static` is mounted, so an anchor would 404 (renamed from `connector-setup-steps-link` in the squawk 0046 review fix) (Squawk 0046) |
| `connector-status-label` | studio | Connector-editor header connection-status line: the root `p.ui-status` of an `App.ui.status` (its `data-state` carries the outcome; "Connection check failed" when the automatic probe gets a non-OK response), edit mode only (Squawk 0045; M31 F3 L07a) |
| `connector-status-led` | studio | The `status`-owned LED span inside the header status line (decorative, `aria-hidden`; its class carries the state), edit mode only (Squawk 0045; M31 F3 L07a) |
| `delete-agent-ack-checkbox` | studio | Agent delete dialog acknowledgement checkbox ("I understand this will delete all of this agent's chat history"); Delete stays disabled until it is ticked (sortie 20) |
| `delete-agent-btn` | studio | General-tab Danger-zone Delete agent button; one click opens `delete-agent-dialog` (it never arms) |
| `delete-agent-cancel-btn` | studio | Agent delete dialog Cancel button (initial focus) |
| `delete-agent-confirm-btn` | studio | Agent delete dialog Delete button (danger variant, disabled until the acknowledgement is ticked) |
| `delete-agent-dialog` | studio | The agent delete confirmation modal: title `Delete "{name}"?`, the chat count message, the checkbox, Cancel and Delete (sortie 20) |
| `delete-blocked-message` | studio | Provider-editor explanation in the neutral Danger-zone box shown when Delete is clicked on a provider in use (never on open): "This provider is used by ..." with each user a `delete-user-link` (agents to their page, GleepGlorp to its Settings page), then what deleting does (HAT, M36 F1) |
| `delete-user-link` | studio | A link to a user (agent or GleepGlorp) inside `delete-blocked-message` |
| `delete-force-checkbox` | studio | Provider-editor "Delete anyway and clear their model" checkbox; Delete stays disabled until it is ticked, and the commit sends `?force=true` |
| `delete-connector-btn` | studio | Connector-editor Danger Zone (M23 F02 L02) |
| `cancel-secret-btn` | studio | Secret-editor header Cancel (`App.ui.editorShell`); enabled from the first render on the create form, else once the form is dirty (sortie 10) |
| `save-secret-btn` | studio | Secret-editor header Save / Create (sortie 10) |
| `delete-secret-btn` | studio | Secret-editor Danger zone "Delete secret"; armed with `App.ui.confirm`, and the arm text names the granting agents' count (sortie 10) |
| `secret-delete-error` | studio | Secret-editor Danger zone error notice (sortie 10) |
| `library-add-secret` | studio | Library Add menu item "Secret" -> `#library/secrets/~new` (sortie 10) |
| `secret-card` | studio | Library list secret row (an `<a href="#library/secrets/{id}">`; meta "N values · N agents", sortie 10) |
| `secret-name` | studio | Secret editor Name input (sortie 10) |
| `secret-name-error` | studio | Secret editor Name field error line (422 on `["name"]`, a 409) |
| `secret-description` | studio | Secret editor Description input |
| `secret-description-error` | studio | Secret editor Description field error line |
| `secret-kv-table` | studio | Secret editor Values table (`App.ui.keyValueTable`) |
| `secret-kv-row` | studio | One row of the Values table |
| `secret-kv-remove-btn` | studio | A Values row's remove button |
| `secret-add-pair-btn` | studio | The Values table's "+ Add pair" button |
| `secret-key-input` | studio | A Values row's Key input |
| `secret-value-input` | studio | A Values row's Value input (a masked `secretInput`; never carries the value in an attribute) |
| `secret-values-error` | studio | Section-level error under the Values table (422 on `["values"]`) |
| `secret-allowed-tools` | studio | The Allowed tools `App.ui.chipList` (with `suggest` search-ahead) |
| `secret-tools-hint` | studio | The Allowed tools field hint (also says when suggestions are unavailable) |
| `secret-tools-error` | studio | The Allowed tools field error line (422 on `["allowed_tools"]` and `["allowed_tools", i]`) |
| `secret-used-by` | studio | The Used by sentence (granting agents as links, or the empty sentence) |
| `secret-used-by-link` | studio | One granting agent's link, to `#agents/{name}/tools` |
| `agent-tools-secrets-section` | studio | Agent Tools tab "Secrets" section (`h2`), before MCP servers (sortie 10 B1) |
| `agent-tools-secrets-host` | studio | The div the Secrets section module fills inside that section |
| `agent-secrets-root` | studio | Secrets section content root; carries `data-secret-list-loaded="true"` only after a successful load (the `secret_ids` save gate, like `data-kb-list-loaded`) |
| `agent-secrets-intro` | studio | The Secrets section's intro line |
| `agent-secrets-list` | studio | The list of secret rows |
| `agent-secrets-empty-state` | studio | "No secrets yet." with a Library link |
| `agent-secrets-load-error` | studio | Danger status when the secrets list failed to load (no loaded marker; Save omits `secret_ids`) |
| `agent-secrets-error` | studio | Section error line for a 422 on `["secret_ids", i]` (hidden until shown) |
| `agent-tools-subagents-section` | studio | Agent Tools tab "Sub-agents" section (`h2`), after Secrets and before MCP servers (M41 F1 L3, DD15) |
| `agent-tools-subagents-host` | studio | The div the Sub-agents section module fills inside that section |
| `agent-subagents-toggle` | studio | The "Let this agent start sub-agents" switch (on the native input); staged, saved with the editor's Save |
| `agent-subagents-limit` | studio | The "Running at once" number input (1 to 20); disabled, keeping its value, while the switch is off |
| `agent-subagents-stored-changed` | studio | The Sub-agents section's `App.ui.status` line (hidden unless set) shown when an approved change moved a stored value under an unsaved change to the switch or the limit: "The stored sub-agents switch changed. Save will replace it with your choice." / "The stored sub-agents limit changed. Save will replace it with your number."; gone when the control is clean again (sortie 37) |
| `agent-tools-connectors-section` | studio | Agent Tools tab "Connectors" section (`h2`), after MCP servers and before Built-in tools (sortie 23 leg 3, DD15) |
| `agent-tools-connectors-host` | studio | The div the Connectors section module fills inside that section |
| `agent-connectors-root` | studio | Connectors section content root |
| `agent-connectors-list` | studio | The group of connector tiles (one `App.ui.groupTile` per Library connector) |
| `agent-connectors-empty-state` | studio | "No connectors yet. Set one up in Library." with a Library link |
| `agent-connectors-load-error` | studio | Danger status when the connectors list failed to load (Save sends no connector change) |
| `agent-connector-tile` | studio | One connector's tile (`data-connector-id`); disabled connectors included, subtitle "Discord · Disabled" |
| `agent-connector-master` | studio | The tile's tristate master switch: on switches on every unowned row, off switches off this agent's rows; disabled when every row is another agent's |
| `agent-connector-expand` | studio | The tile's expand button, named "3 peers, 4 channels for {connector}" |
| `agent-connector-body` | studio | The tile's body (Peers, Channels, add box) |
| `agent-connector-peers` | studio | The Peers list of this agent's and unowned rows (role=list); other agents' rows follow the hint, in their own list |
| `agent-connector-channels` | studio | The Channels list (same layout) |
| `agent-connector-other-hint` | studio | "On for other agents. Switch them off on that agent first, or take them over here." |
| `agent-connector-row` | studio | One peer or channel row (`data-kind`, `data-entry-id`) |
| `agent-connector-switch` | studio | A row's switch, named "{name} on {connector}" |
| `agent-connector-always-listen` | studio | A channel row's Always listen checkbox, named "Always listen in {channel} on {connector}"; enabled only while the row is on |
| `agent-connector-owner` | studio | The owning agent's chip on a row that is on another agent |
| `agent-connector-take-over` | studio | A row's Take over button; the same element reads Undo while the take over is staged |
| `agent-connector-take-note` | studio | "Moves from {agent} when you save. {agent} stops answering here." (staged take over; role=status, always rendered, empty when none; the Take over / Undo button is described by it) |
| `agent-connector-row-error` | studio | A refused Save's message on its row (role=alert, always rendered, empty until shown; the row's switch is `aria-invalid` and described by it meanwhile) |
| `agent-connector-tile-error` | studio | A refused Save's message that names no row, on the tile (role=alert, always rendered) |
| `connector-add-box` | studio | The channel add box (an inline `App.ui.searchList`), on the Library page and in each agent tile |
| `connector-add-input` | studio | The add box's search input (combobox) |
| `connector-add-option` | studio | One add-box option (row `rowTestid`); meta shows the owner or "Already added" |
| `connector-add-status` | studio | The add box's status line ("Already added", a failed paste) |
| `connector-add-paste-btn` | studio | **Paste an id** link button below the add box (`aria-expanded`) |
| `connector-add-paste-input` | studio | The pasted channel id input |
| `connector-add-paste-go` | studio | The pasted id's Add button |
| `connector-pair-agent` | studio | Library connector page, Pairing: the **Pair with** select ("No agent yet" and each non-reserved agent); no `data-field` |
| `connector-pairing-agent` | studio | The pairing code line naming the agent whoever pairs is switched on for |
| `connector-peers-section` | studio | Library connector page "Paired people" section (`h2`) |
| `connector-peers-list` | studio | The paired people rows (role=list) |
| `connector-peers-error` | studio | A failed Library unpair (role=alert, hidden until shown) |
| `connector-channels-section` | studio | Library connector page "Channels" section (`h2`) |
| `connector-channels-list` | studio | The channel rows (role=list) |
| `connector-channels-error` | studio | A failed Library channel delete (role=alert, hidden until shown) |
| `connector-entry-row` | studio | A Library paired person or channel row (`data-entry-kind`, `data-entry-id`) |
| `connector-entry-owner` | studio | The owner chip on a Library row |
| `connector-entry-warning` | studio | The warning chip "No agent, DMs dropped" / "No agent, messages dropped" / (a bot) "No agent, ignored" |
| `connector-entry-bot-chip` | studio | The **Bot** chip on a Library paired-people row for a bot (sortie 24) |
| `connector-add-bot-section` | studio | The **Add a bot** box under Paired people (`App.ui.section`, `h3`; hint, id input, agent select, button, status) |
| `connector-add-bot-input` | studio | The **Bot id** input (no `data-field`; Enter submits) |
| `connector-add-bot-agent` | studio | The **Switch on for** select ("No agent yet" and each non-reserved agent); no `data-field` |
| `connector-add-bot-btn` | studio | The **Add bot** button |
| `connector-add-bot-status` | studio | The box's polite status line ("Added ... on for ...", or the API's refusal verbatim) |
| `agent-connector-bot-chip` | studio | The **Bot** chip on an agent Tools → Connectors peer row for a bot (sortie 24) |
| `connector-entry-remove-btn` | studio | The row's icon-only trash, named "Unpair {person}" / "Delete {channel}", two-step `App.ui.confirm` |
| `connector-entries-empty` | studio | A Library list's empty line ("No paired people yet. Generate a pairing code above, or add a bot below." / "No channels yet.") |
| `delete-knowledge-base-btn` | studio | Knowledge detail view Danger Zone (M24 F06 L01) |
| `kb-delete-error` | studio | Knowledge detail view Danger Zone notice, role=alert, shows why a Delete failed (M31 F3 L05b) |
| `delete-mcp-source-btn` | studio | The MCP editor's Danger zone Delete (`App.ui.dangerZone`, label "Delete MCP server", armed "Confirm delete?", `data-name`); a failed Delete shows in the header's editor error (`role=alert`), reverts the button and returns focus to it (M31 F5 L10, row 29) |
| `delete-provider-btn` | studio | the provider editor's Delete provider button (Library › Model providers) |
| `editor-breadcrumb-link` | studio, admin | Item header breadcrumb's link to its root: "Agents" -> `#agents` (agent editor); on a Library editor (knowledge-base detail and `~new` form, MCP server, connector) the header reads `Library / {Group}` and "Library" is the link, to `#library` (the group is plain text; model providers: `Library / Model providers`, sortie 02, DD3); studio routes a plain activation through the router (guarded) and focuses the closed item's row (M25 F3 DD2 refinement, L4b). Settings: "Settings / Built-in tools" -> `#settings/tools` (tool editor; admin routes it the same way, focus: the closed tool's name link). Settings has no provider editor since sortie 02 leg 2 |
| `editor-unsaved` | studio, admin | Item header "Unsaved changes" caption, a stable `role=status` span at the start of `.form-actions` whose text the editor's dirty report sets or clears: the agent editor (`checkDirty`, M25 F3 DD2, L3), the knowledge-base detail and `~new` form, the MCP and connector editors (L4b), the provider and tool editors (L5b; the tool editor's Cancel re-mount keeps the same span node) |
| `image-viewer` | chat | The image viewer's `<dialog>` (`App.ui.imageViewer`, a chooser-layout `App.ui.modal`, opened by the tool image card's View; sortie 29 L3, DD11) |
| `image-viewer-actual` | chat | The viewer's 100% toggle (`aria-pressed`): one stored pixel per CSS pixel |
| `image-viewer-close` | chat | The viewer's Close button (the modal's `closeButton`) |
| `image-viewer-fit` | chat | The viewer's Fit toggle (`aria-pressed`): the whole image, never upscaled |
| `image-viewer-level` | chat | The viewer's zoom level `<output>` (named "Zoom level"; silent, `aria-live="off"`, until the first user action), a percent of the stored pixels |
| `image-viewer-viewport` | chat | The viewer's focusable `role="group"` viewport holding the image: drag and the keys `+ - 0 1` and the arrows act here |
| `image-viewer-zoom-in` | chat | The viewer's zoom in button (1.25x steps, up to 400%) |
| `image-viewer-zoom-out` | chat | The viewer's zoom out button (disabled at Fit) |
| `jump-to` | shell | The jump-to palette `<dialog>` (`js/jump-to.js`, `App.jumpTo`): an `App.ui.modal` chooser named by `ariaLabel` "Jump to" (no title, no header row), 600 wide at top 96, dismissible, built fresh on every open from Ctrl K (Meta K on macOS) or the rail's `rail-jump-to` (M25 F4 L7, DD9, DD10) |
| `jump-to-close` | shell | The palette's "Esc" button at the end of its input bar (accessible name "Close (Esc)"; built by the palette in its body, it calls the modal's `close()`; focus returns to the opener) (M25 F4 L7) |
| `jump-to-input` | shell | The palette's search input (visually hidden label "Jump to", placeholder "Jump to an agent, chat, library item or setting"; the `searchList` `inputTestid`, focused on open) (M25 F4 L7) |
| `jump-to-result` | shell | One palette result (`role=option`, `data-kind` = `agent`, `chat`, `action`, `provider`, `knowledge-base`, `mcp-server`, `connector` or `settings`, `data-id` = the agent name, session id, `new-chat`, item id or Settings route section; the `searchList` `rowTestid`); at most 8 (M25 F4 L7) |
| `kb-chunk-count` | studio | Knowledge detail view status summary — chunk count (M24 F06 L01) |
| `kb-chunk-list` | studio | Knowledge detail view chunks panel — the one box around the chunk rows (surface, border, `--radius-sm`, `--space-3` padding, max-height 400px with scroll), the same box as `kb-source-text`; the loading, error and empty lines sit outside it (M31 F3 HAT) |
| `kb-chunk-row` | studio | Knowledge detail view chunks panel — one row per chunk, `seq` order (DD-8, M24 F06 L01) |
| `kb-chunks-panel` | studio | Knowledge detail view — an item's chunks, opened on demand (DD-8, M24 F06 L01) |
| `kb-create-description-input` | studio | Knowledge-base create form description field (AC-4, M24 F06 L05; the form moved to `#library/knowledge/~new` in M25 F3 L4a) |
| `kb-create-error` | studio | Knowledge-base create form submission error line: the server's or the network's message only (M24 F06 L01; M25 F3 L4a; the empty-name error moved to `kb-create-name-error` in M31 F3) |
| `kb-create-name-error` | studio | Knowledge-base create form Name field error ("Name is required.", an `App.ui.field` error: the input gets `aria-invalid` and is focused; cleared on edit and on the next submit) (M31 F3 HAT) |
| `kb-create-name-hint` | studio | Knowledge-base create form advisory name-length hint, shown over 43 code points (DD-16, M24 F06 L01; M25 F3 L4a) |
| `kb-create-name-input` | studio | Knowledge-base create form name field (M24 F06 L01; M25 F3 L4a) |
| `kb-description-input` | studio | Knowledge detail view always-live description field, header region (L6-D1, M24 F06 L06) |
| `kb-folder-add-error` | studio | Knowledge detail view Folders section "Add folder" submission error, renders the route's `detail` message (DD-10, M24 F06 L01; renamed from `kb-folder-register-error` in M24 F06 L06) |
| `kb-folder-delete-btn` | studio | Knowledge detail view folder panel — library ghost icon button in the disclosure's `actions` (outside the summary's accessible name), trash-icon delete behind the canonical two-step `App.ui.confirm` (armed on the `<summary>`, the disclosure text as `[data-confirm-title]`; M31 F3 L06a). Takes only its VISUAL form from the Custom Headers row; that row's bare click does not carry, because this one is an irreversible server-side cascading DELETE (amended L6-D3, M24 F06 L06; replaces the labelled two-step `kb-folder-remove-btn`) |
| `kb-folder-panel` | studio | Knowledge detail view Folders section — one native `<details>` panel per registered folder, carrying path/status/watch in its summary and that folder's files in its body (L6-D2, M24 F06 L06; renamed from `kb-folder-row`) |
| `kb-folder-path-input` | studio | Knowledge detail view Folders section "Add folder" path field (M24 F06 L01) |
| `kb-folder-status` | studio | Knowledge detail view folder panel summary — the "status: X" chip (M31 F3 L06a) |
| `kb-folder-summary` | studio | Knowledge detail view folder panel — the `<summary>` element (the disclosure's `summaryTestid`); the armed two-step confirm's `.confirm-delete`/`.confirm-lapsed` state lives here (M31 F3 L06a) |
| `kb-folder-watch` | studio | Knowledge detail view folder panel summary — the "watch: X" chip (M31 F3 L06a) |
| `kb-folders-cascade-hint` | studio | Knowledge detail view Folders section — persistent helper text naming the removal's cascade, section-level rather than per-row (L6-D3, M24 F06 L06; replaces the per-row `kb-folder-remove-caption`) |
| `kb-folders-list` | studio | Knowledge detail view Folders section — folder-panel + "Individual files" panel container (M24 F06 L01; moved out of Status in M24 F06 L06; "Other items" renamed at the M31 F3 HAT) |
| `kb-individual-files-hint` | studio | Knowledge detail view "Individual files" panel — the description, the body's first child: "Added one at a time through the API. These files aren’t watched for changes; use Re-index all files to pick up edits." (M31 F3 HAT) |
| `kb-individual-files-panel` | studio | Knowledge detail view Folders section — trailing bordered `App.ui.disclosure` for file items with no `parent_id`, summary "Individual files ({n})", no summary chips; an item whose `parent_id` names a folder the client does not know is held out of every panel (M31 F3 HAT; replaces `kb-other-items-panel`) |
| `kb-indexer-state` | studio | Knowledge detail view status summary — indexer state word (M24 F06 L01) |
| `kb-item-error` | studio | Knowledge detail view item row — a `failed` item's error text (M24 F06 L01) |
| `kb-item-full-path` | studio | Knowledge detail view "Individual files" row — the item's full path on one small ellipsised line under the basename, the path as `title` (M31 F3 HAT) |
| `kb-item-indexed-at` | studio | Knowledge detail view item row — the item's content-freshness signal, rendered from `indexed_at` (only when the item has ever indexed — never a fabricated timestamp) as "Indexed {date}, {time}" for an indexed item, "Last indexed {date}, {time}" for a pending, indexing or failed one (M31 F3 HAT); the precise value is `data-indexed-at` and leads the hover title, with `content_hash`, when present, after it (DD-6, Flight 7 Leg 2; date and time since the M31 F3 HAT) |
| `kb-folder-indexed-at` | studio | Knowledge detail view folder panel body — "Last checked {date}, {time}" from the folder's own `indexed_at` (every completed walk), the precise value in `title` and `data-indexed-at` (M31 F3 HAT) |
| `kb-item-menu` | studio | Knowledge detail view item row — the overflow menu (`role="menu"`, an `App.ui.menu` popup since M31 F3 L06b), carries "View chunks"/"View source" (L5-D4, M24 F06 L05) |
| `kb-item-menu-btn` | studio | Knowledge detail view item row — the overflow menu's trigger (`aria-haspopup="menu"`) (L5-D4, M24 F06 L05) |
| `kb-item-remove-btn` | studio | Knowledge detail view "Individual files" row — ghost icon-only trash button ("Remove file {path} (press twice to confirm)", title "Remove file"), `App.ui.confirm` armed on the button itself ("Confirm remove?"), one DELETE of the item; only on parentless rows, never on walked files (M31 F3 HAT) |
| `kb-item-row` | studio | Knowledge detail view — one row per file item, nested inside a folder panel or the "Individual files" panel (M24 F06 L01) |
| `kb-item-standalone-badge` | studio | Knowledge detail view item row — warning chip "Also in folder {folder basename}", the full folder path as `title`, for an individual file whose path lies inside a registered folder; only rendered inside the "Individual files" panel (DD-9, M24 F06 L01; text since the M31 F3 HAT) |
| `kb-item-status` | studio | Knowledge detail view item row — the item's `status` word; absent when the item is indexed and has an `indexed_at` (the stamp says "Indexed …") (M24 F06 L01; rule since the M31 F3 HAT) |
| `kb-name-hint` | studio | Knowledge detail view always-live name field's advisory hint, shown over 43 code points, reuses the create form's DD-16 hint text (L6-D1, M24 F06 L06; renamed from `kb-edit-name-hint`) |
| `kb-name-input` | studio | Knowledge detail view always-live name field, header region — no edit-button toggle (L6-D1, M24 F06 L06; renamed from `kb-edit-name-input`) |
| `kb-panel-close-btn` | studio | Knowledge detail view chunks/source panel — ghost icon-only x ("Close chunks"/"Close source", title "Close"): hides the panel, drops a late response, and returns focus to the opener (else the summary of the panel holding the item, else the Add-folder input); Escape does not close (M31 F3 HAT) |
| `kb-panel-announce` | studio | Knowledge detail view chunks/source panel — visually hidden persistent polite `role=status` region; holds "{n} chunks"/"No chunks yet"/"Source loaded" once a load finishes, empty while pending or hidden (squawk 0239) |
| `kb-panel-file-name` | studio | Knowledge detail view chunks/source panel — the open file's basename under the heading; part of the heading's accessible name ("Chunks runbook-01.md") (M31 F3 HAT) |
| `kb-panel-file-path` | studio | Knowledge detail view chunks/source panel — the open file's full path on one ellipsised line, the path as `title` (M31 F3 HAT) |
| `kb-panel-title` | studio | Knowledge detail view chunks/source panel — the panel's one stable `h3` heading (`tabindex=-1`, built once; focus lands on it when a panel opens), the static text "Chunks"/"Source", named by itself plus `kb-panel-file-name` (kb-studio-round-trip remediation FIX 4, M24 F06; an `h3` since M31 F3 L06b; static since the M31 F3 HAT, the file is named by `kb-panel-file-name`/`kb-panel-file-path`) |
| `kb-reindex-all-btn` | studio | Knowledge detail view Status section re-index control (`scope=all`) (M24 F06 L01; label "Re-index all files"; an `App.ui.button` since M31 F3 L05b) |
| `kb-reindex-changed-btn` | studio | Knowledge detail view Status section re-index control (`scope=changed`) (M24 F06 L01; an `App.ui.button` since M31 F3 L05b) |
| `kb-reindex-scope-hint` | studio | Knowledge detail view Status section — helper text stating that re-indexing covers every registered folder (there is no per-folder re-index) and what each scope does (M24 F06 L06 HAT polish pass) |
| `kb-search-btn` | studio | Knowledge detail view search submit (M24 F06 L01; an `App.ui.button` since M31 F3 L05b) |
| `kb-search-clear-btn` | studio | Knowledge detail view search field's x button, empties the query, results and degraded line (squawk 0100, M31 F3 L05b) |
| `kb-search-degraded` | studio | Knowledge detail view search degrade line, shown alongside the response's own `indexer` word (AC-12, M24 F06 L01) |
| `kb-search-announcer` | studio | Knowledge detail view search: visually hidden polite status announcing the result count ("N results", "1 result", "No results."); empty on clear (WCAG 4.1.3, M31 F3 review fix) |
| `kb-search-hit` | studio | Knowledge detail view — one search result row (an `li` since the M31 F3 HAT): the file name, a meta line with the full path and "score 0.016", and the snippet (M24 F06 L01) |
| `kb-search-input` | studio | Knowledge detail view search query field (DD-6, M24 F06 L01) |
| `kb-search-results` | studio | Knowledge detail view search results container (M24 F06 L01) |
| `kb-source-panel` | studio | Knowledge detail view — an item's source text, opened on demand (DD-8, M24 F06 L01) |
| `kb-source-text` | studio | Knowledge detail view — the fetched source text itself (M24 F06 L01) |
| `kb-status-count` | studio | Knowledge detail view status summary — one per-status file count chip (M24 F06 L01) |
| `kb-status-summary` | studio | Knowledge detail view status summary container (M24 F06 L01) |
| `knowledge-base-card` | studio | Library list knowledge-base row (an `<a href="#library/knowledge/{id}">`, M25 F3 L4a; was the Knowledge grid tile, M24 F06 L01) |
| `knowledge-chunking-note` | admin | Knowledge settings panel — states chunking applies to future indexing only (L4-D2, M24 F06 L04) |
| `knowledge-embedding-backend` | admin | Knowledge settings panel — read-only embedding backend value (DD-7, M24 F06 L04) |
| `knowledge-embedding-dim` | admin | Knowledge settings panel — read-only embedding dimensions value (DD-7, M24 F06 L04) |
| `knowledge-embedding-model` | admin | Knowledge settings panel — read-only embedding model id value (DD-7, M24 F06 L04) |
| `knowledge-embedding-readonly-reason` | admin | Knowledge settings panel — states why embedding is read-only, not a disabled input (L4-D1, M24 F06 L04) |
| `knowledge-monitoring-note` | admin | Knowledge settings panel — states monitoring changes apply live (L4-D2, M24 F06 L04) |
| `knowledge-overlap-chars-error` | admin | Knowledge settings panel — `overlap_chars` inline validation message, cross-field re-evaluated on `size_chars` change (L4-D3, M24 F06 L04) |
| `knowledge-overlap-chars-input` | admin | Knowledge settings panel — `chunking.overlap_chars` field (M24 F06 L04) |
| `knowledge-overlap-hint` | admin | Knowledge settings panel — static hint under the overlap field (M24 F06 L04) |
| `knowledge-reconcile-interval-error` | admin | Knowledge settings panel — `reconcile_interval_seconds` inline validation message (L4-D3, M24 F06 L04) |
| `knowledge-reconcile-interval-input` | admin | Knowledge settings panel — `monitoring.reconcile_interval_seconds` field (M24 F06 L04) |
| `knowledge-settings-cancel-btn` | admin | Knowledge settings panel — Cancel in the page header; patches the fields back to the baseline (M31 F4 L10) |
| `knowledge-settings-intro` | admin | Knowledge settings panel — the intro line under the page title (B15, M31 F4 L10) |
| `knowledge-settings-error` | admin | Knowledge settings panel — the shell's error span after a save failure with no field of its own (M31 F4 L10) |
| `knowledge-reconcile-interval-echo` | admin | Knowledge settings panel — the interval echoed in words beside the field, empty when invalid (A22, M31 F4 L10) |
| `knowledge-settings-chunking-section` | admin | Knowledge settings panel — Chunking section container (M24 F06 L04) |
| `knowledge-settings-embedding-section` | admin | Knowledge settings panel — Embedding (read-only) section container (M24 F06 L04) |
| `gg-corner-button` | shell | The GleepGlorp corner button "Ask GleepGlorp" (`App.ui.cornerButton`, `id="gleepglorp-corner-button"`), last child of `.app-shell-row`; `aria-expanded`/`aria-controls="gleepglorp-drawer"`; hidden on Chats, while GleepGlorp is off and until its state is known (M36 F3 L2) |
| `gg-drawer` | shell | The GleepGlorp drawer `<aside id="gleepglorp-drawer" aria-label="GleepGlorp">` after `#chat-drawer` (also set by `App.ui.drawer`'s test id option in `gleepglorp-drawer/shell.js`): 360px, push at 1280px and wider, overlay below; closed by default (M36 F3 L2) |
| `gg-drawer-actions` | shell | The header slot holding New chat and Open in Chats, before Close (M36 F3 L2, L3) |
| `gg-drawer-body` | shell | The body slot the drawer chat mounts into (`App.gleepglorpDrawer.bodySlot()`; carries `.chat-instance`; M36 F3 L3) |
| `gg-drawer-close` | shell | The header's labelled Close button (`aria-keyshortcuts="Escape"`) |
| `gg-drawer-context` | shell | The "Looking at" line under the header: the current page from `App.router.onRouteChange` parts, joined by " › " |
| `gg-drawer-setup` | shell | The setup block shown while GleepGlorp needs a model or lost its provider: the chat banner's sentence and the link below |
| `gg-drawer-setup-action` | shell | The setup block's primary "Choose a model" link to `#settings/gleepglorp` |
| `gg-drawer-title` | shell | The drawer's `h2` "GleepGlorp" (`tabindex="-1"`): the open focus fallback (the setup link while the setup block shows, else the composer, else this; M36 F3 L3) |
| `gg-drawer-new-chat` | shell | The header's icon-only "New chat" button: a fresh pending GleepGlorp chat, the stored id cleared, focus to the composer (M36 F3 L3) |
| `gg-drawer-open-in-chats` | shell | The header's icon-only "Open in Chats" button, shown only while a conversation is joined: a guarded go to `#chats/{id}` (M36 F3 L3) |
| `gg-drawer-empty` | shell | The drawer chat's empty state (a pending chat): the lead, the quiet "Nothing is saved until you click." line and the suggestion (M36 F3 L3) |
| `gg-drawer-suggestion` | shell | The empty state's "What does this page do?" button; sends that text, disabled while the composer is blocked (M36 F3 L3) |
| `gg-new-state` | shell | The drawer chat pane's new-chat state container (holds the empty state; `chat-pane.js` drawer mode, M36 F3 L3) |
| `gg-chat-input` | shell | The drawer chat's message box (`App.ui.composer`, the `chat-input` of the drawer profile; M36 F3 L3) |
| `gg-chat-attach-btn` | shell | The drawer composer's Attach images button (M36 F3 L3) |
| `gg-chat-image-input` | shell | The drawer composer's hidden image file input (M36 F3 L3) |
| `gg-chat-model` | shell | The drawer composer's model id (M36 F3 L3) |
| `gg-chat-stop-btn` | shell | The drawer composer's Stop button (M36 F3 L3) |
| `gg-chat-send-btn` | shell | The drawer composer's Send button (M36 F3 L3) |
| `gg-chat-attachments` | shell | The drawer composer's staged-image row (M36 F3 L3) |
| `gg-chat-attachments-status` | shell | The drawer composer's staged-image live status (M36 F3 L3) |
| `gg-pending-queued-region` | shell | The drawer composer's queued-message region (M36 F3 L3) |
| `gg-chat-telemetry` | shell | The drawer chat's telemetry readout, shown only while joined (M36 F3 L3) |
| `gg-chat-copy-status` | shell | The drawer chat's visually hidden "Copy reply" status node (M36 F3 L3) |
| `gleepglorp-behavior-section` | admin | GleepGlorp page — the Behavior `App.ui.section` (the three switches and "Keep chats for"; M36 F1 L03) |
| `gleepglorp-cancel-btn` | admin | GleepGlorp page — Cancel in the page header; patches the fields back to the baseline (M36 F1 L03) |
| `gleepglorp-enabled` | admin | GleepGlorp page — the "GleepGlorp" switch (on the native input; M36 F1 L03) |
| `gleepglorp-error` | admin | GleepGlorp page — the shell's error span after a save failure with no field of its own (M36 F1 L03) |
| `gleepglorp-flash` | admin | GleepGlorp page — region holding the "Saved." `App.ui.status` (cleared by the next attempt or after 3 s; M36 F1 L03) |
| `gleepglorp-intro` | admin | GleepGlorp page — the header subtitle (M36 F1 L03) |
| `gleepglorp-load-error` | admin | GleepGlorp page — the shell's error span when the settings did not load (M36 F1 L03) |
| `gleepglorp-memory` | admin | GleepGlorp page — the "Let GleepGlorp keep notes" switch in the Notes section (turns GleepGlorp's own notes on or off; saves at once from the last saved settings; the setting key stays `memory`; M36 F1 L03, live in L06, moved at HAT) |
| `gleepglorp-memory-clear` | admin | GleepGlorp page — Notes section's Clear all, on the title line (through `App.confirmDialog`; acts at once, hidden with no notes; M36 F1 L06) |
| `gleepglorp-memory-delete` | admin | GleepGlorp page — one note row's icon-only armed Delete (the two-step `App.ui.confirm`; acts at once; M36 F1 L06) |
| `gleepglorp-memory-empty` | admin | GleepGlorp page — "No saved notes yet." inside the Notes list (M36 F1 L06) |
| `gleepglorp-memory-error` | admin | GleepGlorp page — the Notes section's `role=alert` error line (load or change failure; M36 F1 L06) |
| `gleepglorp-memory-list` | admin | GleepGlorp page — wrapper of the Notes rows (the shared `notes-row*` rows of `App.studio.noteRow`, or the empty line; M36 F1 L06) |
| `gleepglorp-memory-off` | admin | GleepGlorp page — "Notes are off. GleepGlorp keeps no new notes; these stay until you delete them." (shown while the saved setting is off; M36 F1 L06) |
| `gleepglorp-memory-section` | admin | GleepGlorp page — the Notes `App.ui.section` (M36 F1 L06) |
| `gleepglorp-memory-usage` | admin | GleepGlorp page — the "{used} of 4,000 characters" line on the Notes title line (same words as the agent tab's `notes-usage`; M36 F1 HAT) |
| `gleepglorp-model` | admin | GleepGlorp page — the model `<select>` (placeholder first, refilled from the chosen provider's model list; M36 F1 L03) |
| `gleepglorp-model-error` | admin | GleepGlorp page — the model field's error element (M36 F1 L03) |
| `gleepglorp-model-hint` | admin | GleepGlorp page — the model field's hint ("Small local models may struggle."; M36 F1 L03) |
| `gleepglorp-model-section` | admin | GleepGlorp page — the Model `App.ui.section` (M36 F1 L03) |
| `gleepglorp-provider` | admin | GleepGlorp page — the provider `<select>` (placeholder first; a stored provider that no longer exists shows as "Removed provider"; M36 F1 L03) |
| `gleepglorp-provider-error` | admin | GleepGlorp page — the provider field's error element (M36 F1 L03) |
| `gleepglorp-retention` | admin | GleepGlorp page — the "Keep chats for" number input (1 to 365 days; M36 F1 L03) |
| `gleepglorp-retention-error` | admin | GleepGlorp page — the retention field's error element (M36 F1 L03) |
| `gleepglorp-save-btn` | admin | GleepGlorp page — Save in the page header; PUT /api/gleepglorp (M36 F1 L03) |
| `gleepglorp-settings` | admin | GleepGlorp page — the page body wrapper (M36 F1 L03) |
| `gleepglorp-web` | admin | GleepGlorp page — the "Web access" switch (gives GleepGlorp `fetch_url` and `web_search`; M36 F1 L03, live in L06) |
| `gleepglorp-web-hint` | admin | GleepGlorp page — under the Web access switch: "Web search isn't set up, so GleepGlorp can only read pages you give it." A persistent `role="status"` paragraph (always in the DOM): its text and link are present while the switch is on and `web_search_available` is false (a keyed engine with a field empty, or the tool switched off app-wide), empty otherwise (M36 F1 L06) |
| `gleepglorp-web-hint-link` | admin | GleepGlorp page — the hint's "Set up web search" link to `#settings/tools/web_search` (M36 F1 L06) |
| `knowledge-settings-flash` | admin | Knowledge settings panel — region holding the "Saved." `App.ui.status` (inserted on success, cleared by the next attempt or after 3 s; M31 F4 L10) |
| `knowledge-settings-load-error` | admin | Knowledge settings panel — `GET /api/knowledge-settings` failure text, set on the shell's error span (`errorRole: 'alert'`); the fields are disabled and Save never enables (M24 F06 L04, M31 F4 L10) |
| `knowledge-settings-monitoring-section` | admin | Knowledge settings panel — Monitoring section container (M24 F06 L04) |
| `knowledge-settings-panel` | admin | Knowledge settings panel — the `.admin-form` body under the page header, holding the sections (M24 F06 L04) |
| `knowledge-settings-save-btn` | admin | Knowledge settings panel — the one explicit Save for chunking + monitoring together (L4-D4, M24 F06 L04) |
| `knowledge-settings-vector-store-section` | admin | Knowledge settings panel — Vector Store (read-only) section container (M24 F06 L04) |
| `knowledge-size-chars-error` | admin | Knowledge settings panel — `size_chars` inline validation message (L4-D3, M24 F06 L04) |
| `knowledge-size-chars-input` | admin | Knowledge settings panel — `chunking.size_chars` field (M24 F06 L04) |
| `knowledge-vector-store-backend` | admin | Knowledge settings panel — read-only vector-store backend value (DD-7, M24 F06 L04) |
| `knowledge-vector-store-dtype` | admin | Knowledge settings panel — read-only vector-store dtype value (DD-7, M24 F06 L04) |
| `knowledge-vector-store-readonly-reason` | admin | Knowledge settings panel — states why vector store is read-only, not a disabled input (L4-D1, M24 F06 L04) |
| `knowledge-watch-enabled-toggle` | admin | Knowledge settings panel — `monitoring.watch_enabled` toggle (M24 F06 L04) |
| `kv-add-row-btn` | studio | The MCP environment variables / headers table's Add row button (`addTestid`, M31 F5 L07) |
| `library-add-btn` | studio | Library list title-row "Add" (`App.ui.menu` trigger, small outlined, plus icon; the menu opens with `align: 'end'`) (M25 F3 L4a, DD5) |
| `library-add-connector` | studio | Library Add menu item "Connector" -> `#library/connectors/~new` (M25 F3 L4a) |
| `library-add-provider` | studio | Library Add menu item "Model provider" (the first item) -> `#library/providers/~new` (sortie 02, DD6) |
| `library-add-knowledge` | studio | Library Add menu item "Knowledge base" -> `#library/knowledge/~new` (M25 F3 L4a) |
| `library-add-mcp` | studio | Library Add menu item "MCP server" -> `#library/mcp/~new` (M25 F3 L4a) |
| `library-start` | studio | The Library start page (`#library`, the one Library root: a card per group, each with a `library-start-{group}-add` button) (model-providers sortie, DD6; it replaced `library-empty-{group}`) |
| `library-list` | studio | Library list column root, the grouped `App.ui.listPane` `<section>` in the aside (M25 F3 L4a, DD5) |
| `mcp-consent-link-url` | studio | The sign-in link block's read-only URL field in the MCP editor's status panel (`App.ui.consentLink.build(url, {surface: 'mcp'})`; sortie 04 DD1) |
| `mcp-consent-link-open` | studio | The block's "Open sign-in page" anchor (`target="_blank"`; sortie 04 DD1) |
| `mcp-consent-link-copy` | studio | The block's Copy button (sortie 04 DD1) |
| `mcp-command-custom` | studio | |
| `mcp-command-hint` | studio | |
| `mcp-command-runtime` | studio | |
| `mcp-args-field` | studio | The MCP editor's Arguments block (`App.ui.field` group mode, `data-field="args"`, `role=group` named "Arguments"; sortie 18 L02) |
| `mcp-args-hint` | studio | The block's hint, "One argument per row, in order." (sortie 18 L02) |
| `mcp-args-table` | studio | The Arguments one-column `App.ui.keyValueTable` (`movable`, no visible header; sortie 18 L02) |
| `mcp-args-row` | studio | One Arguments row (one argument) (sortie 18 L02) |
| `mcp-args-input` | studio | A row's monospace text input, named "Argument, row {n}" (sortie 18 L02) |
| `mcp-args-move-up` | studio | A row's Move up button, "Move argument {n} up" (sortie 18 L02) |
| `mcp-args-move-down` | studio | A row's Move down button, "Move argument {n} down" (sortie 18 L02) |
| `mcp-args-remove` | studio | A row's Remove button, "Remove argument {n}" (sortie 18 L02) |
| `mcp-args-add-row-btn` | studio | The Arguments table's "+ Add row" button (sortie 18 L02) |
| `mcp-connection-error` | studio | The connection check's error block (plain headline, raw text under Technical details) in the result area; its headline follows the transport (M31 F5 L08b, A18). Also a failed or late sign-in's (sortie 36) |
| `mcp-connection-led` | studio | The status line's LED, decorative (`aria-hidden`); the line's words carry the state (M31 F5 L08b) |
| `mcp-connection-status` | studio | The Connection section's status line (`App.ui.status`; `data-state` is the LED state, `data-mcp-state` is `App.usage.mcpState`'s state), with the words from `App.usage.mcpStateLabel`: "Connected · checked 3:42 PM", "Not connected", "Couldn't connect" (plus " · last connected …"), "Sign-in needed" (M31 F5 L08b, A6, A9); "Connecting…" (`data-mcp-state="connecting"`) while a check runs; the page's one live region for the connection (sortie 36) |
| `mcp-connection-result` | studio | The area directly after the status line, in the Connection section: the reason of a failure, the sign-in block, or "Sign-in was cancelled."; empty and hidden at rest and after a success (M31 F5 L08b, A8; `mcp-test-status` before sortie 36) |
| `mcp-error-raw` | studio | |
| `mcp-empty-state` | studio | |
| `mcp-env-headers-section` | studio | The "Environment variables" / "Headers" `App.ui.section`; hidden while a create form has no type (M31 F5 L06, L07) |
| `mcp-env-headers-hint` | studio | The section's one hint line, "Optionally override headers in agent settings." (streamable-http) or "Optionally override environment variables in agent settings." (stdio) (sortie 09 leg 3, DD3) |
| `mcp-kv-table` | studio | The environment variables / headers `App.ui.keyValueTable` (`<table>`, named like its section); its thead hides while it has no rows (M31 F5 L07) |
| `mcp-sandbox-section` | studio | |
| `mcp-server-facts` | studio | The Server section's `App.ui.facts` (Version, Protocol, Offers, Website; only rows with a value) (M31 F5 L09, A16) |
| `mcp-server-header` | studio | The Server section's identity row (icon, title, name); hidden when there is neither a title nor an icon (M31 F5 L09) |
| `mcp-server-icon` | studio | The server's icon `<img>` (decorative, `alt=""`); absent when the URL fails `App.safeUrl` (squawk 0010) (M31 F5 L09) |
| `mcp-server-info-section` | studio | The "Server" `App.ui.section`; always mounted in edit mode, hidden while the cache has nothing to show (M31 F5 L09) |
| `mcp-server-instructions` | studio | The Instructions plain `App.ui.disclosure` (hidden without instructions) (M31 F5 L09, A15) |
| `mcp-server-instructions-text` | studio | The instructions body, text only, line breaks kept (M31 F5 L09) |
| `mcp-server-meta` | studio | The Metadata plain disclosure (hidden without `_meta`) (M31 F5 L09) |
| `mcp-server-meta-content` | studio | The Metadata JSON `App.ui.codeBlock` (M31 F5 L09) |
| `mcp-server-offers` | studio | The "Offers" facts row: the announced capabilities capitalised, or "Nothing announced" (M31 F5 L09, A16) |
| `mcp-server-protocol-fallback` | studio | The Server section's warning `App.ui.banner` (role `note`) after the facts: this connection fell back to an older protocol because the server did not answer in time; shown only with a stored Protocol and `protocol_fallback: "no_answer"` (sortie 19) |
| `mcp-server-protocol` | studio | The "Protocol" facts row (monospace), kept per B10 (M31 F5 L09) |
| `mcp-server-subtitle` | studio | The server's name under its title, only when it differs (M31 F5 L09) |
| `mcp-server-title` | studio | The server's title (or name) (M31 F5 L09) |
| `mcp-server-version` | studio | The "Version" facts row (M31 F5 L09) |
| `mcp-server-website` | studio | The "Website" facts row: a link (`target=_blank`, `rel="noopener noreferrer"`) through `App.safeUrl`, inert text when rejected (squawk 0010) (M31 F5 L09) |
| `mcp-source-card` | studio | Library list MCP-server row (an `<a href="#library/mcp/{id}">`, M25 F3 L4a; was the MCP Servers grid tile) |
| `mcp-sources-list` | studio | |
| `agent-tools-builtin-section` | studio | the Tools tab's "Built-in tools" `App.ui.section` (M33 F1 L06) |
| `agent-tools-builtin-host` | studio | the host div `renderToolsTab` fills inside it |
| `agent-tools-mcp-section` | studio | the Tools tab's "MCP servers" `App.ui.section` |
| `agent-tools-mcp-host` | studio | the host div `renderMcpsTab` fills inside it |
| `mcp-editor-subtitle` | studio | The MCP editor header's subtitle (`editorShell` `subtitleTestid`): "{type label} · {command or URL}", the type label alone without a detail, the raw type for a legacy row; absent on the create form; follows an edit Save (M31 F5 L10, A4, defect 12) |
| `mcp-reconnect-btn` | studio | "Reconnect", on the status line of a saved stdio or streamable-HTTP server; the only control that starts a sign-in; `aria-disabled`, still focusable, while a check or a save runs or the form has unsaved changes, not while a sign-in waits (sortie 36) |
| `mcp-reconnect-note` | studio | "Save to reconnect", beside Reconnect and its accessible description while the form has unsaved changes (sortie 36) |
| `mcp-sign-out-btn` | studio | "Sign out" (armed "Sign out?"), on the status line, only while signed in (`has_access_token`); patches in place, disabled while a save runs (sortie 36) |
| `mcp-tool-description` | studio | A tool's full description in its body; shown only when it is longer than the summary's cut (or has line breaks, or is empty: "No description provided.") (M31 F5 L09, A15) |
| `mcp-tool-item` | studio | One tool's bordered `App.ui.disclosure` in the Tools list (on the `<details>`) (M31 F5 L09, A15) |
| `mcp-tool-schema` | studio | A tool's input schema `App.ui.codeBlock`; absent for an empty schema (the body says "No input schema.") (M31 F5 L09) |
| `mcp-tools-empty` | studio | "Press Reconnect to load this server's tools." while no tools are loaded (M31 F5 L09) |
| `mcp-tools-list` | studio | The tool disclosures, reconciled by name in place; hidden until tools are loaded (M31 F5 L09) |
| `mcp-tools-section` | studio | The "Tools" `App.ui.section` (M31 F5 L09) |
| `message` | chat | A transcript bubble (`App.ui.message`, roles `ui-message--user|assistant|tool|system`); browser tests name it through `tests/browser/_chats.py` `message_sel` / `messages` (M31 F6 L05c) |
| `message-context` | chat | The quiet page line above a user bubble, "Library › MCP servers › New MCP server" (`App.ui.message.context`, M36 F3 L4): a sibling of the bubble, never counted as a message; drawn from the server's `page_line` frame (the sender), the live `user` event's `page.line` and a history replay's UI event, in both chat instances (the testid is not drawer-prefixed) |
| `message-copy` | chat | The icon-only "Copy reply" in a finished agent reply's attribution row (`App.ui.message.attribution`'s `copyTestid`); copies the reply's stored markdown (M31 F6 L05c, F1) |
| `modal-cancel-btn` | shell | |
| `modal-confirm-btn` | shell | |
| `model-capabilities` | studio | |
| `model-loading` | chat | The "Loading model…" line (`App.ui.thinking`, system tone); the same node settles in place to "Model loaded." (M31 F6 L05c) |
| `model-ctx-chip` | studio | |
| `new-agent-btn` | studio | Unified create CTA (M17 F3 L3); since M25 F3 L3 the Agents list's title-row "New" (`App.ui.button`, small outlined, plus icon) -> `#agents/~new` |
| `notes-applies-note` | studio | the Notes section's "Changes apply…" line (M27 F2 L3) |
| `notes-clear-all` | studio | Notes **Clear all** (opens the confirm dialog; hidden when there are no notes) (M27 F2 L3) |
| `notes-create-mode` | studio | create-mode notice "Save the agent first to let it keep notes." (M27 F2 L3) |
| `notes-empty` | studio | the Notes list's "No notes yet." (M27 F2 L3) |
| `notes-enabled-toggle` | studio | the "Let this agent keep notes" `App.ui.toggle` input (`role=switch`); saves immediately (M27 F2 L3) |
| `notes-error` | studio | the Notes section's inline error area (`role=alert`, hidden when empty) (M27 F2 L3) |
| `notes-list` | studio | the notes list (`<ul>`) (M27 F2 L3) |
| `notes-off-message` | studio | "Notes are off. This agent can't see or write notes. Saved notes are kept." (hidden while on) (M27 F2 L3) |
| `notes-row` | studio | one note row (`<li>`, `data-id`, `data-number`) (M27 F2 L3) |
| `notes-row-delete` | studio | note Delete, a 32px icon-only ghost button (aria-label "Delete note {n}"), two-step through `App.ui.confirm` (M27 F2 L3; icon only since M36 F1 HAT, where Edit went) |
| `notes-row-edited` | studio | "Edited by you" on an operator-edited note (M27 F2 L3) |
| `notes-row-flag` | studio | the warning-triangle (`App.ui.noteFlag`, `role=img`) on an untrusted note in the Rules and notes tab; `title` and accessible name are "Check this note: it was written after content that didn't come from you ({sources}). It may have been planted." (M27 F3 L2; replaces `notes-row-check`) |
| `notes-row-meta` | studio | a note's meta line (time, origin, badges) (M27 F2 L3) |
| `notes-row-origin` | studio | the note's origin: chat link, "(chat deleted)", platform and peer, or "Outside a chat" (M27 F2 L3) |
| `notes-row-origin-link` | studio | the origin `<a>` to `#chats/{id}` when the chat still exists (M27 F2 L3) |
| `notes-row-platform` | studio | a connector origin's platform badge (M27 F2 L3) |
| `notes-row-text` | studio | the note's text paragraph (M27 F2 L3) |
| `notes-row-time` | studio | the note's time ("Updated …" when edited) (M27 F2 L3) |
| `notes-section` | studio | the Notes section of the Rules and notes tab (M27 F2 L3) |
| `notes-status` | studio | the Notes section's visually hidden polite status line (the limit; the delete arm moved to `ui-confirm-live`) (M27 F2 L3, M31 F2 L5) |
| `notes-usage` | studio | the "{used} of {total} characters" line (M27 F2 L3) |
| `pending-count` | studio | Self-configuration tab Agent prompt card's pending-revision count: a number chip in the "Waiting for approval" expander's summary (was a sentence line, M33 F4 L06; M21 F02 L02) |
| `pending-queue` | studio | Self-configuration tab pending-revision queue container, the body of the Agent prompt card's "Waiting for approval" expander (M21 F02 L02; M33 F4 L06) |
| `pending-queue-empty` | studio | Self-configuration tab Agent prompt card: the plain "Waiting for approval (0)" line that replaces the expander while nothing waits ("No revisions are awaiting approval." before M33 F4 L06) (M21 F02 L02) |
| `pending-queued` | chat | |
| `pending-queued-cancel` | chat | |
| `pending-queued-full` | chat | |
| `pending-queued-status` | chat | |
| `pending-queued-region` | chat | |
| `plan-code-input` | admin | anthropic-plan sign-in: consent-code paste field (no `data-field` — deliberately outside the dirty snapshot) |
| `plan-code-submit-btn` | admin | anthropic-plan sign-in: submit pasted code → POST /oauth/code |
| `plan-connected-indicator` | admin | anthropic-plan sign-in: connected-state status line (`App.ui.status`) |
| `plan-reauth-btn` | admin | anthropic-plan sign-in: standing re-auth affordance (connected state) |
| `plan-reset-btn` | admin | anthropic-plan sign-in: reset connection (two-step confirm) → DELETE /oauth |
| `plan-signin-btn` | admin | anthropic-plan sign-in: sign-in affordance (create mode auto-saves the provider first, then starts the OAuth flow) |
| `plan-signin-consent` | admin | anthropic-plan sign-in: consent block wrapper (URL + code paste) |
| `plan-signin-copy-btn` | admin | anthropic-plan sign-in: copy authorize URL |
| `plan-signin-error` | admin | anthropic-plan sign-in: inline error area |
| `plan-signin-open-btn` | admin | anthropic-plan sign-in: the "Open sign-in page" link (`<a target="_blank">`, from `App.ui.consentLink`) |
| `plan-signin-url` | admin | anthropic-plan sign-in: copyable authorize URL (readonly input) |
| `plan-test-reauth` | admin | provider /test result: distinct reauth_required message span |
| `provider-card` | studio | A Library list row in the first group, "Model providers" (`<a href="#library/providers/{id}">` with the name, a type badge and "{n} agents" meta; the list pane marks the open one selected). Sortie 02: the Settings tile's name link (an `admin` row) retired with the Providers page |
| `purge-history-btn` | studio | |
| `rail-jump-to` | shell | The rail footer's **Jump to** control (`App.ui.button` ghost icon-only, the `search` icon, 44px, `aria-label="Jump to (Ctrl K)"` with `aria-keyshortcuts="Control+K"`, or "Jump to (⌘ K)" / `Meta+K` on macOS), set by `js/app.js` through `App.ui.rail`'s `footer`; a click opens the palette (`jump-to`) with it as the opener (M25 F4 L7, DD9). A literal beside the `rail-` destination family |
| `revision-approve-btn` | studio | Self-configuration pending-revision card approve (M21 F02 L02) |
| `revision-base` | studio | Self-configuration pending-revision card current/base value (M21 F02 L02) |
| `revision-card` | studio | Self-configuration pending-revision card (M21 F02 L02) |
| `revision-current` | studio | Self-configuration staleness panel current value (M21 F02 L02) |
| `revision-dismiss-btn` | studio | Self-configuration pending-revision card dismiss (M21 F02 L02) |
| `revision-error` | studio | Self-configuration pending-revision card action error (M21 F02 L02) |
| `revision-field` | studio | Self-configuration pending-revision card field label (M21 F02 L02) |
| `revision-history` | studio | Self-configuration revision-history timeline container (M21 F02 L03); lives inside the collapsible `revision-history-details` as of the HAT UX pass (M21 F02 L04) |
| `revision-history-details` | studio | the Agent prompt card's "History" `<details>` expander (`App.ui.disclosure`, bordered; collapsed on arrival): its body holds the restore list and the chronological log (M21 F02 L04 HAT; since M33 F4 L06 the card's expander, no longer a nested plain disclosure) |
| `revision-history-details-summary` | studio | that expander's `<summary>`, text "History" (M33 F4 L06; replaces `revision-history-summary`) |
| `revision-history-empty` | studio | Self-configuration revision-history empty notice (M21 F02 L03) |
| `revision-history-entry` | studio | Self-configuration revision-history entry (M21 F02 L03) |
| `revision-override-btn` | studio | Self-configuration staleness override/confirm (M21 F02 L02) |
| `revision-proposed` | studio | Self-configuration pending-revision card proposed value (M21 F02 L02) |
| `revision-restore-btn` | studio | Self-configuration revision-history restore control (M21 F02 L03) |
| `revision-restore-controls` | studio | Self-configuration revision-history restore-controls group (M21 F02 L03) |
| `revision-restore-empty` | studio | Self-configuration revision-history no-earlier-values notice (M21 F02 L03) |
| `revision-restore-error` | studio | Self-configuration revision-history restore action error (M21 F02 L03) |
| `revision-restore-node` | studio | Self-configuration revision-history distinct value-node row (M21 F02 L03) |
| `revision-stale` | studio | Self-configuration staleness (409) panel (M21 F02 L02) |
| `revision-stale-proposed` | studio | Self-configuration staleness panel proposed value (M21 F02 L02) |
| `theme-picker` | admin | The Appearance page's theme radio group (the fieldset; M31 F4 L08a) |
| `theme-option-light` | admin | The Appearance page's Light radio (M31 F4 L08a) |
| `theme-option-dark` | admin | The Appearance page's Dark radio (M31 F4 L08a) |
| `theme-option-auto` | admin | The Appearance page's Auto radio (M31 F4 L08a) |
| `rotate-result` | admin | The Encryption page's rotation result: a polite live region holding one status, with `data-state` `success` (clears after 3 s), `warning` (a staged rotation; stays until the next attempt) or `danger` (stays until the next attempt) (M31 F4 L08b) |
| `encryption-facts` | admin | The Encryption page's key facts list (M31 F4 L08b) |
| `encryption-last-rotated` | admin | The facts value for when the key was last rotated: "Never", or the date and time with the ISO value in `title` and `data-rotated-at` (M31 F4 L08b) |
| `encryption-credential-count` | admin | The facts value for how many stored items hold a secret (M31 F4 L08b) |
| `encryption-facts-error` | admin | The status shown instead of the facts when `GET /api/encryption/status` fails (M31 F4 L08b) |
| `startup-page` | admin | The Startup page's body; `aria-busy` until `GET /api/window/autostart` answers |
| `startup-toggle` | admin | The "Start GleepGlorp when I sign in" switch (an `App.ui.toggle` input; disabled until the GET answers and while a save is pending; saves on choice) |
| `startup-help` | admin | The platform help line under the switch (tray, Dock or no-tray wording) |
| `startup-foot` | admin | The foot line ("Saves as soon as you choose.", with the Windows Settings hint on Windows) |
| `startup-error` | admin | The `role=alert` region for a failed save: the sentence and, under a collapsed "Technical details" (`startup-error-details`), the server's detail; empty otherwise |
| `startup-error-details` | admin | The collapsed "Technical details" disclosure inside `startup-error` |
| `startup-unavailable` | admin | The sentence shown in place of the switch when start at sign-in is unsupported (by reason) or the GET failed |
| `about-page` | admin | The About page's body (`#settings/about`; the four fact sections inside it; sortie 26) |
| `about-copy` | admin | The About page's Copy details button (in the page header's actions; disabled until the facts load, hidden when they fail; its text reads "Copied" after a press) |
| `about-error` | admin | The status shown (with the version alone) when `GET /api/about` fails: "The app details are unavailable." |
| `about-section-version` | admin | The About page's Version section |
| `about-section-runtime` | admin | The About page's Runtime section |
| `about-section-data` | admin | The About page's Data section |
| `about-section-project` | admin | The About page's Project section |
| `about-version` | admin | The About facts value for the running version (also the lone value in the failure state) |
| `about-build` | admin | The About facts value for the build ("Packaged" or "From source") |
| `about-started` | admin | The About facts value for when the app started, in the operator's zone with the zone name after it |
| `about-address` | admin | The About facts value for the host and port the page was reached on |
| `about-dev-mode` | admin | The About facts value for dev mode ("On" or "Off") |
| `about-python` | admin | The About facts value for the Python version |
| `about-os` | admin | The About facts value for the operating system |
| `about-sqlite` | admin | The About facts value for the SQLite version |
| `about-data-dir` | admin | The About facts value for the data folder |
| `about-schema-version` | admin | The About facts value for the database schema version ("Unavailable" when unread) |
| `about-link-release-notes` | admin | The About release notes link (`target=_blank`, `rel` noopener noreferrer) |
| `about-link-repository` | admin | The About repository link |
| `about-link-license` | admin | The About license link |
| `prompts-load-error` | admin | The Prompts page's load-error host (an error status when `GET /api/info` fails) (M31 F4 L08b) |
| `rotate-key-btn` | admin | The Encryption page's rotate control (`#settings/encryption`; on the single General page until M25 F3 L5a) |
| `route-announcer` | shell | Visually-hidden polite live region (`role=status`) written by `js/router.js` on a commit that changes destination/section/item (flight 02 review, WCAG 4.1.3) |
| `save-agent-btn` | studio | |
| `save-mcp-source-btn` | studio | |
| `save-provider-btn` | studio | the provider editor's Create/Save button (Library › Model providers) |
| `save-tool-btn` | admin | |
| `self-configuration-action-status` | studio | Self-configuration tab post-action `aria-live` summary + focus target (flight-end a11y fix) |
| `self-configuration-error` | studio | Self-configuration tab (M21 F01 L02) |
| `self-configuration-external-credential-row` | studio | Self-configuration External access — one active-grant row (M21 F03 L03) |
| `self-configuration-external-empty` | studio | Self-configuration External access — empty active-grants notice (M21 F03 L03) |
| `self-configuration-external-error` | studio | Self-configuration External access — section-level error (M21 F03 L03) |
| `self-configuration-external-grant-btn` | studio | Self-configuration External access — Grant access button (M21 F03 L03) |
| `self-configuration-external-grant-hint` | studio | Self-configuration External access — disabled-surface hint (M21 F03 L03) |
| `self-configuration-external-grant-label` | studio | Self-configuration External access — grant label input (M21 F03 L03) |
| `self-configuration-external-list` | studio | Self-configuration External access — active-grants list container (M21 F03 L03) |
| `self-configuration-external-revoke-btn` | studio | Self-configuration External access — revoke control, two-step confirm (M21 F03 L03) |
| `self-configuration-external-rotate-btn` | studio | Self-configuration External access — rotate control (M21 F03 L03) |
| `self-configuration-external-status` | studio | Self-configuration External access — `aria-live` status/announcement line (M21 F03 L03) |
| `self-configuration-external-token-copy-btn` | studio | Self-configuration External access — copy-once token copy button (M21 F03 L03) |
| `self-configuration-external-token-dismiss-btn` | studio | Self-configuration External access — copy-once reveal dismiss (M21 F03 L03) |
| `self-configuration-external-token-reveal` | studio | Self-configuration External access — copy-once secret reveal region (M21 F03 L03) |
| `self-configuration-external-token-url` | studio | Self-configuration External access — surface URL in the reveal (M21 F03 L03) |
| `self-configuration-external-token-value` | studio | Self-configuration External access — copy-once token readonly field (M21 F03 L03) |
| `rules-add-btn` | studio | Rules and notes tab, Add rule button; disabled while the text is empty after trimming (M27 F1 L2) |
| `rules-add-count` | studio | the Add textarea's live "{n} / 500" count (M27 F1 L2) |
| `rules-add-input` | studio | the Add rule textarea, with a visible label "Add a rule" (M27 F1 L2) |
| `rules-applies-note` | studio | "Changes apply to new and reopened chats, and to the next message in connector channels." (M27 F1 L2) |
| `rules-create-mode` | studio | create-mode notice "Save the agent first to add rules." (M27 F1 L2) |
| `rules-empty` | studio | the Rules list's "No rules yet." empty state (M27 F1 L2) |
| `rules-error` | studio | the Rules section's inline error area (`role=alert`, hidden when empty); shows a 422's `detail` (M27 F1 L2) |
| `rules-status` | studio | the Rules section's visually hidden polite status line: announces crossing the per-rule limit; the delete arm moved to `ui-confirm-live` (M27 F1 review, M31 F2 L5) |
| `rules-list` | studio | the ordered rule list (`<ol>`) (M27 F1 L2) |
| `rules-row` | studio | one rule row (`<li>`, `data-id`, `data-enabled`); `.rules-row--off` when disabled (M27 F1 L2) |
| `rules-row-cancel` | studio | inline edit Cancel; restores the text (M27 F1 L2) |
| `rules-row-delete` | studio | rule Delete, two-step through `App.ui.confirm` (M27 F1 L2) |
| `rules-row-down` | studio | rule Move down; disabled on the last row (M27 F1 L2) |
| `rules-row-edit` | studio | rule Edit (opens the inline textarea); `data-rule-id` (M27 F1 L2) |
| `rules-row-edit-input` | studio | the inline edit textarea (M27 F1 L2) |
| `rules-row-changed-note` | studio | the caption under an open inline edit whose stored rule changed after an approval: "This rule changed. Save will replace it with your text." (M36 F2 L8) |
| `rules-row-save` | studio | inline edit Save (M27 F1 L2) |
| `rules-row-text` | studio | the rule's text paragraph (M27 F1 L2) |
| `rules-row-toggle` | studio | the rule's on/off `App.ui.toggle` input (`role=switch`, name "Rule N enabled") (M27 F1 L2) |
| `rules-row-up` | studio | rule Move up; disabled on the first row (M27 F1 L2) |
| `rules-section` | studio | the Rules section of the Rules and notes tab (M27 F1 L2) |
| `routine-actions` | studio | a routine row's "⋯" actions button (`App.ui.menu` trigger, icon only, name "Actions for {name}"); opens the menu with Run now, Edit and Delete (M33 F4 L03) |
| `routine-delete` | studio | the actions menu's Delete item (danger, last); it asks through `App.confirmDialog` ("Delete {name}?", Delete / Cancel) (M33 F1 L8; menu and dialog M33 F4 L03) |
| `routine-details` | studio | a routine card's details body (the `App.ui.groupTile` body: the prompt and the recent runs; hidden until "Details" is opened; its `id` is what the expand button controls) (M33 F4 L03; the card, HAT fix pass 1) |
| `routine-details-prompt` | studio | the routine's prompt in the details region (textContent, `white-space: pre-wrap`) (M33 F4 L03) |
| `routine-details-toggle` | studio | a routine card's "Details" expander at the bottom of the card (`aria-expanded`, `aria-controls` the details body, named "Details for {name}") (M33 F4 L03; HAT fix pass 1) |
| `routine-menu` | studio | the actions menu popup (`role=menu`) (M33 F4 L03) |
| `routine-recent-run` | studio | one line in a row's recent runs (when, how it started, outcome with its stored reason, the chat link) (M33 F4 L03) |
| `routine-recent-run-chat` | studio | a recent run's "Open chat" link (`#chats/{session_id}`), only when the run's chat still exists (M33 F4 L03) |
| `routine-recent-runs` | studio | a row's recent runs list (`<ul>`; the first page is 5) (M33 F4 L03) |
| `routine-recent-runs-more` | studio | "Show more runs" (appends the next 20 through the cursor); hidden when a page is short (M33 F4 L03) |
| `routine-custom` | studio | the Custom recurrence `App.ui.modal` opened by the form's Repeat > Custom… (M33 F3 L7) |
| `routine-custom-cancel` | studio | Custom recurrence Cancel (discards, focus returns to the Repeat select) (M33 F3 L7) |
| `routine-custom-days` | studio | Custom recurrence "Repeat on" day toggles (`App.ui.checkboxGroup` variant `days`, weeks only; values 0 = Monday ... 6 = Sunday, shown Sunday first) (M33 F3 L7) |
| `routine-custom-days-error` | studio | the day toggles' error line ("Pick at least one day.") (M33 F3 L7) |
| `routine-custom-done` | studio | Custom recurrence Done (validates, applies to the form, closes) (M33 F3 L7) |
| `routine-custom-ends` | studio | Custom recurrence "Ends" radio group (Never / On / After) (M33 F3 L7) |
| `routine-custom-ends-count` | studio | the "After" occurrences number (1-1000) (M33 F3 L7) |
| `routine-custom-ends-date` | studio | the "On" end-date `App.ui.datePicker` (inner parts `-input`, `-button`, `-calendar`, `-day`, `-prev`, `-next`) (M33 F3 L7) |
| `routine-custom-ends-error` | studio | the Ends error line (a bad end date or occurrence count) (M33 F3 L7) |
| `routine-custom-every` | studio | Custom recurrence "Repeat every" number (the unit's range in the DD1 table) (M33 F3 L7) |
| `routine-custom-every-error` | studio | the "Repeat every" field's error (M33 F3 L7) |
| `routine-custom-month-by` | studio | Custom recurrence month choice radio group (On day {d} / On the {nth} {weekday} / On the last {weekday}; months only) (M33 F3 L7) |
| `routine-custom-unit` | studio | Custom recurrence unit select (minutes, hours, days, weeks, months, years) (M33 F3 L7) |
| `routine-error` | studio | a routine row's error line (`App.ui.status` danger, `role=alert`; the 409 "This routine is already running.") (M33 F1 L8) |
| `routine-edit` | studio | the actions menu's Edit item; opens the form pre-filled (M33 F1 L8; form L9; menu M33 F4 L03) |
| `routine-form` | studio | the inline create/edit form (`<form>`, above the list) (M33 F1 L9) |
| `routine-form-cancel` | studio | form Cancel (discards unsaved text, focus returns to the opener) (M33 F1 L9) |
| `routine-form-error` | studio | the form's general error line (errors with no field) (M33 F1 L9) |
| `routine-form-in-amount` | studio | the "In" start option: amount (number, disabled unless In is chosen); typing a whole number sets the start date and time from now plus the amount (M33 F1 L9, M33 F3 L7, M33 F4 L4) |
| `routine-form-in-result` | studio | the "In" option's muted resulting time ("Today at 9:52 PM"); empty for a blank amount (M33 F4 L4) |
| `routine-form-in-unit` | studio | the "In" start option: unit select (minutes, hours, days) (M33 F1 L9, M33 F3 L7, M33 F4 L4) |
| `routine-form-starts` | studio | the Starts `App.ui.radioGroup` fieldset (On / In / Immediately) (M33 F4 L4) |
| `routine-form-start-on` | studio | the "On" radio (a date and time); inputs `routine-form-start-date` and `-start-time` (M33 F4 L4) |
| `routine-form-start-in` | studio | the "In" radio (an amount and unit) (M33 F4 L4) |
| `routine-form-start-now` | studio | the "Immediately" radio: the first run starts when the routine is saved (M33 F4 L4) |
| `routine-form-name` | studio | form Name input (limit 64) (M33 F1 L9) |
| `routine-form-prompt` | studio | form Prompt textarea (M33 F1 L9) |
| `routine-form-preview` | studio | the polite preview line under Repeat: the server's sentence, "Next: …" and, when the series ends, "Last: …" (M33 F3 L7) |
| `routine-form-repeat` | studio | the Repeat `App.ui.select` (presets computed from the start date, an extra option for a recurrence matching no preset, Custom…) (M33 F3 L7) |
| `routine-form-locked` | studio | the "Disallow agent self-configuration changes" `App.ui.checkbox` after Repeat in the routine form; create sends `locked: true` only when ticked, edit sends it only when changed (sortie 28) |
| `routine-form-save` | studio | form Save; in edit mode disabled until a field differs from the stored routine (a flagged routine's Save is always enabled) (M33 F1 L9; M33 F4 L03) |
| `routine-form-schedule-error` | studio | the schedule error line: a missing start, the preview's refusal ("This schedule has no runs left.") or the server's 422 sentence (M33 F1 L9, M33 F3 L7) |
| `routine-form-schedule-hint` | studio | the Repeat field's hint: the preview's warnings (a month without the start day is skipped), linked to the select by `aria-describedby` (M33 F3 L7) |
| `routine-form-start-date` | studio | the Starts `App.ui.datePicker` (inner parts `-input`, `-button`, `-calendar`, `-day`, `-prev`, `-next`) (M33 F3 L7) |
| `routine-form-start-time` | studio | the Starts `App.ui.timeField` (the input is `-input`) (M33 F3 L7) |
| `routine-last` | studio | the last-run cell's `App.ui.status` ("Ran Thu 9:00 AM", "Failed Oct 23", "Not run yet", "Running…"; `data-state` pending/success/danger/warning/idle; the stored reason is in the details' run list, not a `title`) (M33 F1 L8; M33 F4 L03) |
| `routine-name` | studio | the routine's name (textContent), the card's title (`.ui-group-tile-name`) (M33 F1 L8; M33 F4 L03) |
| `routine-next` | studio | the next-run cell: Done, Off, Not scheduled, or "Today / Tomorrow / {weekday} {h:mm AM/PM}" ("Mon D, h:mm AM/PM" beyond a week) (M33 F1 L8; M33 F4 L03) |
| `routine-row` | studio | one routine card (an `App.ui.groupTile` root, `role=listitem`, `data-routine-id`), sorted by name (M33 F1 L8; HAT fix pass 1) |
| `routine-run-now` | studio | the actions menu's Run now item; `aria-disabled` while the routine is running and for a Done routine (M33 F1 L8; menu M33 F4 L03) |
| `routine-schedule` | studio | the schedule sentence ("Daily at 9:00 AM", "Every 2 hours", …) (M33 F1 L8) |
| `routine-toggle` | studio | a routine's on/off `App.ui.toggle` input (`role=switch`, name "Enable {name}"; the switch is hidden on a Done row) (M33 F1 L8; M33 F4 L03) |
| `routines-empty` | studio | Routines tab empty state (M33 F1 L8) |
| `routines-error` | studio | the Routines tab's list-level error line (M33 F1 L8) |
| `routines-live` | studio | the Routines tab's visually hidden polite status line (Run now start and finish) |
| `routines-new-btn` | studio | Routines tab New routine (M33 F1 L8) |
| `routines-save-first` | studio | Routines tab create-mode notice (M33 F1 L8) |
| `routines-section` | studio | the Routines section of the Routines tab (M33 F1 L8) |
| `self-configuration-save-first` | studio | Self-configuration tab, create-mode notice (M21 F01 L02) |
| `self-configuration-status` | studio | Self-configuration tab (M21 F01 L02) |
| `self-configuration-toggle-btn` | studio | Self-configuration tab enable/disable (M21 F01 L02); rendered as an `App.ui.toggle` checkbox `<input>` (it was the legacy `.tool-enable-switch`, deleted in M31 F5 L07) as of the HAT UX pass (M21 F02 L04) — same testid, moved from the retired `<button>` |
| `settings-nav` | admin | The Settings nav (`<nav aria-label="Settings">`, an `App.ui.navGroups` in the Settings column, reference spec section 8.1); its items are `settings-nav-{section}` links (M25 F3 L5a, DD6) |
| `studio-knowledge-inventory` | studio | Knowledge-base detail view root (L1-D5, M24 F06 L01; retires the F5 placeholder testid). Since M25 F3 L4a it marks the detail view only: the grid is retired, and the create form at `#library/knowledge/~new` does not carry it |
| `test-connection-btn` | studio | the provider editor's Test button (Library › Model providers; saved providers only; `areas/studio/provider-editor.js`) |
| `test-provider-btn` | studio | the agent editor General tab's provider Test button (`areas/studio/general-tab.js`); not the provider editor's, which is `test-connection-btn` |
| `test-provider-result` | studio | |
| `test-result` | admin | M31 F4 L07d — the Built-in tools editor's Test result: a polite live region (`aria-live=polite`, `data-state` pending / success / warning / danger) holding one `App.ui.status` with the fixed headline ("Returned a result ({N} ms)", "Blocked by this tool's settings ({N} ms)", "Request failed"); empty until a Test runs |
| `test-saved-hint` | admin | M31 F4 L07d — "Tests the saved settings.", visible only while the editor is dirty |
| `test-tool-btn` | admin | |
| `tool-card` | admin | The Built-in tools tile (kept since M25 F3 L5b: no longer a click target; its tool name is the item link `a.tool-tile-link` -> `#settings/tools/{name}`, `aria-current="page"` on the open tool's, the tile carries the selected wash) |
| `tool-editor-header` | admin | The open Built-in tool editor's header (`editorShell` `testid`); the page reveals and focuses it on an intent open (M31 F4 L11, replaces class queries) |
| `tool-impact-list` | admin | Sortie 07 L05 (DD8) — the list in the "Saving narrows N agents" dialog: one item per agent, with the fields it would lose values on |
| `tool-override-notice-flag` | studio | Sortie 07 L05 (DD11) — the warning chip "{n} notice(s)" in a tool row's label face on the agent Tools tab (`toolRow.setFlag`), present while the tool has override notices |
| `tool-override-clipped` | studio | Sortie 07 L04 — the agent Tools tab's clipped-field line (`App.ui.status`, warning): the stored value was narrowed by the app-wide setting; shown only while the field holds its loaded stored value |
| `tool-override-clipped-reset` | studio | Sortie 07 L04 — "Reset to inherited" in the clipped-field line |
| `tool-override-live` | studio | Sortie 07 review fix pass — the one visually hidden polite status node (page-wide, reused) that announces "Using the narrowed value" and "Reset to inherited" |
| `tool-override-note` | studio | Sortie 07 L04 — the note on an Allowed/Denied paths field that Shell, Python and downloads aren't limited by the agent's paths (shown only for a known `execution_sandbox` posture) |
| `tool-override-reset` | studio | Sortie 07 L04 — a field's Reset button (shown while the field is the agent's own; named "Reset {title} to inherited") |
| `tool-override-state` | studio | Sortie 07 L04 — the field's "Inherited from Settings" / "This agent's own" text (the `App.ui.field` hint; a status line under a checkbox) |
| `tool-override-use-narrowed` | studio | Sortie 07 L04 — "Use narrowed value" in the clipped-field line (absent when the effective value is empty or "no hosts") |
| `tool-test-details` | admin | M31 F4 L07d — the collapsed "Technical details" `App.ui.disclosure` under the Test result (absent when the output is empty) |
| `tool-test-output` | admin | M31 F4 L07d — the code block inside `tool-test-details`: the first 2 KB of the tool's output, with an ellipsis at the cut |
| `tool-toggle` | admin | The tile's enable switch (`role=switch`, named "Enable {name} for all agents", M31 F4 L06); it never navigates (M25 F3 L5b) |
| `tools-load-error` | admin | M31 F4 L06 — the Built-in tools list's load failure (`App.ui.status`, `role=alert`: "Couldn't load the built-in tools." and the server's reason); cleared by the next render |
| `tools-load-retry` | admin | M31 F4 L06 — the Retry button beside `tools-load-error` |
| `tools-loading` | admin | M31 F4 L06 — the "Loading tools…" status shown until the first list response |
| `turn-work` | chat | Sortie 16 L02 — a chat turn's work group (`App.ui.turnWork`: one collapsed `<details>` for the turn's narration, thinking and tool calls); `data-state` is `working`, `done`, `stopped`, `error`, `step-limit` or `sign-in`; a plain reply has none |
| `turn-work-preview` | chat | Sortie 16 L02 — the group's muted preview under the work line (the pending text's tail, or "Drawing a chart" / "Building a widget" / "Adding an image"); `aria-hidden`, visible only while the group is working |
| `ui-confirm-live` | shared | M31 F2 L5 (squawk 0220) — the one shared polite live region `App.ui.confirm` appends to `document.body` on the first arm; announces arm, lapse and commit |

### Widget card family (`App.ui.widget`, M35 F2 L4)

The prefix is the caller's `testid` option; chat uses `chat-widget` (leg 6, the rows above). The card emits, under its prefix `{t}`: `{t}` (the
`figure`), `{t}-frame` (the iframe), `{t}-pause`, `{t}-restart`, `{t}-paused` (the header chip),
`{t}-start` (Start anyway), `{t}-stopped` (the stopped message), `{t}-source-details` (the View
source disclosure), `{t}-source` (its code block) and `{t}-notice` (+ `{t}-notice-details`) for a
too-large or cut-off source.

### Tool image card family (`App.ui.toolImage`, sortie 29 L3)

The prefix is the caller's `testid` option; chat uses `chat-image` (the row above). The card emits,
under its prefix `{t}`: `{t}` (the `figure`, with `data-image-id`), `{t}-view` (the View button,
`aria-disabled` until the image loads) and `{t}-missing` (the not-available note, `role="note"`, which
replaces the card's content when the image cannot load). The viewer's ids are the fixed
`image-viewer*` literals above; inside the viewer the not-available note has no testid.

## Parametric prefix families

| Prefix | Surface | Notes |
|--------|---------|-------|
| `routine-custom-day-` | studio | The Custom recurrence dialog's day toggles: `routine-custom-day-{0..6}`, Monday = 0 (M33 F3 L7) |
| `platform-section-` | admin | The Prompts page's platform prompt blocks: `platform-section-{variant}-{id}` (`variant` `tools` or `tool_free`; one list, in assembly order, the tool-free Identity beside the tools Identity; the tool-free Formatting block is absent while its text equals the tools Formatting text, so only the tools block shows; a retired id cannot sit under a live family prefix, so it is not in the retired table, and `platform-variant-` is the retired entry) is a block, with `-applies-when` (its "Applies when" line) and `-text` (its `<pre>`) suffixes (Flight 2 leg 1c, DD8) |
| `agent-secret-row-` | studio | Agent Tools tab Secrets section — one row per secret, suffixed with the secret id (sortie 10) |
| `agent-secret-toggle-` | studio | A secret's grant switch (`data-secret-toggle`, `data-secret-id`), suffixed with the secret id (sortie 10) |
| `agent-secret-meta-` | studio | A row's "{description} · N tool(s)" text, the switch's accessible description, suffixed with the secret id (sortie 10) |
| `agent-knowledge-row-` | studio | Agent editor Knowledge tab — one row per knowledge base, suffixed with the knowledge base id (M24 F06 L03) |
| `agent-knowledge-toggle-` | studio | Agent editor Knowledge tab — a row's attach checkbox, suffixed with the knowledge base id (DD-3, M24 F06 L03) |
| `agent-knowledge-tool-name-` | studio | Agent editor Knowledge tab — a row's server-derived tool name slot, suffixed with the knowledge base id (L3-D2, M24 F06 L03) |
| `connector-setup-steps-list-` | studio | Connector-editor inline setup-steps `<ul>`, suffixed with the selected connector type (e.g. `-discord`) (Squawk 0046) |
| `library-start-` | studio | The Library start page's per-group Add button, suffixed with the group and `-add` (`library-start-providers-add` (first), `library-start-knowledge-add`, `library-start-mcp-add`, `library-start-connectors-add`); each opens the group's `~new` form (model-providers sortie, DD6; it replaced the `library-empty-{group}` family) |
| `mcp-agent-cred-add-` | studio | The "+ Add row" button of the tile's unlocked table (the table's `addTestid`), suffixed with the source id (sortie 09 leg 6, DD12; `App.studio.mcpAgentCredentials`; every `mcp-agent-cred-` id is suffixed with the source id; rows are addressed by `data-rid`, server rows also `data-name`, inside the table) |
| `mcp-agent-cred-cancel-` | studio | The unlocked tile's Cancel button (discards the edits and locks), suffixed with the source id |
| `mcp-agent-cred-create-note-` | studio | The "Save the agent first to set its own headers." note shown while the table is unlocked on an agent that has never been saved, suffixed with the source id |
| `mcp-agent-cred-error-` | studio | The section-level error line (a refusal with no row), suffixed with the source id |
| `mcp-agent-cred-live-` | studio | The section's visually hidden polite live region for announcements ("Saved", "Changes discarded"), suffixed with the source id |
| `mcp-agent-cred-oauth-note-` | studio | The "Authorization is supplied by this server's sign-in." note under the table of a source with sign-in, suffixed with the source id |
| `mcp-agent-cred-override-` | studio | The locked tile's "Override headers" / "Override environment variables" button, suffixed with the source id |
| `mcp-agent-cred-save-` | studio | The unlocked tile's Save button (writes through the targeted credentials route at once), suffixed with the source id |
| `mcp-agent-cred-section-` | studio | The "Headers" / "Environment variables" `App.ui.section` (the Library's own titles), suffixed with the source id |
| `mcp-agent-cred-table-` | studio | The tile's `App.ui.keyValueTable` (read-only while locked, the editable Library table while unlocked), suffixed with the source id |
| `mcp-agent-cred-status-` | studio | The connection status line (`App.ui.status`, polite; on a failed test it drops its live role, because the tile's `role=alert` block is the one announcement): "Testing…", "Connected with this agent's values · N tools", "Connected · N tools", "Needs a value for X", "Not listed with this agent's values yet", …; suffixed with the source id |
| `mcp-agent-cred-test-` | studio | The status line's Test button ("Test connection for {server}"), suffixed with the source id (Refresh was removed in sortie 09 leg 6: Test does what it did) |
| `mcp-auth-required-link-` | studio | |
| `mcp-auth-required-notice-` | studio | |
| `mcp-no-tools-msg-` | studio | |
| `mcp-source-details-body-` | studio | |
| `mcp-source-expand-` | studio | |
| `mcp-source-row-` | studio | |
| `mcp-source-subtitle-` | studio | |
| `mcp-source-toggle-` | studio | |
| `mcp-tool-toggle-` | studio | |
| `mcp-tools-checkbox-group-` | studio | |
| `mcp-tools-error-` | studio | |
| `rail-` | shell | Workbench rail destination links, suffixed with the destination id (`rail-chats`, `rail-agents`, `rail-library`, `rail-settings`) — set by `js/app.js` through `App.ui.rail`'s per-item test id option (M25 F2 L6) |
| `settings-nav-` | admin | Settings nav links, suffixed with the page's route section (`settings-nav-gleepglorp`, `settings-nav-appearance`, `-startup`, `-prompts`, `-encryption`, `-about`, `-tools`, `-knowledge-indexing`); plain `<a href="#settings/{section}">`, the selected one `aria-current="page"` (M25 F3 L5a, DD6) |
| `tab-` | admin, studio | `tab-{id}` from `App.ui.tabs` items (ids `tools-tab-{id}` / `tools-panel-{id}` on the Built-in tools page, `idPrefix: 'tools'`, M31 F4 L06): the Built-in tools page's tabs and (M31 F2 L06a, now built from the item id) the agent editor's six: `tab-general`, `tab-rules-and-notes` (label "Rules and notes", route `#agents/{name}/rules-and-notes`, M27 F1 L2), `tab-knowledge`, `tab-tools` (label "Tools"), `tab-routines` (label "Routines", route `#agents/{name}/routines`, M33 F1 L8), `tab-self-configuration` |

## Manual exceptions (variable-carried literals)

| Testid | Surface | Notes |
|--------|---------|-------|
| `kb-add-folder-btn` | studio | Knowledge detail view Folders section "Add folder" submit, same `_btn` indirection (M24 F06 L01; renamed from `kb-register-folder-btn`, and the button's own text from "Register folder", in M24 F06 L06) |
| `kb-folder-path` | studio | Knowledge detail view folder panel summary — the folder path text (the disclosure's `summaryTextTestid`; `[data-confirm-title]`, so it reads "Confirm delete?" while armed; M31 F3 L06a) |
| `kb-folder-skip-counts` | studio | Knowledge detail view folder panel body — the last completed walk's persisted `skipped_dirs`/`skipped_entries`, as " · Skipped 2 folders, 1 file" after the Last checked text, naming only non-zero counts; absent until a walk has completed and when both counts are zero (DD-7, Flight 7 Leg 2; wording since the M31 F3 HAT) |
| `kb-folder-status-error` | studio | Knowledge detail view folder panel body — the folder's own walk `error`, when set (M24 F06 L01) |
| `kb-folder-watch-error` | studio | Knowledge detail view folder panel body — `watch_error`, when set (M24 F06 L01) |
| `-tabs-menu-btn` | admin, studio | `{idPrefix}-tabs-menu-btn` from `App.ui.tabs` below 768px: the menu button that replaces the tablist and names the current tab (`agent-tabs-menu-btn` on the agent editor, `tools-tabs-menu-btn` on Built-in tools; sortie 21 HAT feature). Its menu items are `{tab testid}-menu-item` (`tab-general-menu-item`, `tab-tools-menu-item`, ...), `role="menuitemradio"` |
| `kb-item-chunks-btn` | studio | Knowledge detail view item row overflow menu — "View chunks" menuitem, same `_btn` indirection (M24 F06 L01; moved behind the overflow menu in L5-D4) |
| `kb-item-source-btn` | studio | Knowledge detail view item row overflow menu — "View source" menuitem, same `_btn` indirection (M24 F06 L01; moved behind the overflow menu in L5-D4) |

## Retired testids (not extracted; kept for the record)

The registry guard ignores this table. Ids here no longer exist in the UI. The
retired-selector guard (`tests/test_nav_helper.py` `RETIRED_SELECTORS`) fails if
any browser test or helper module names one, with no per-file exemption (M25 F3
L6), and `test_retired_selectors_cover_the_registry_retired_table` fails if an
id here is missing from `RETIRED_SELECTORS` or is registered in a live table
again. A retired id cannot come back.

| Retired id | Surface | Retired by |
|------------|---------|------------|
| `fill-receipt-show-form` | chat | M36 F3 HAT step 7 (operator decision) — the fill receipt's "Show the form" button had no use case: a fill from another page already navigates to the editor, and the drawer shows only on those pages; receipts carry Fill now only |
| `mcp-agent-cred-state-` | studio | Sortie 09 L06 (DD12) — the per-row state text of the leg 3 credential layout; the tile is now the Library headers table (locked or unlocked) and a row's state is its value and the "overridden" pill |
| `mcp-agent-cred-set-` | studio | Sortie 09 L06 — the per-row "Set for this agent" button; **Override headers** (`mcp-agent-cred-override-`) unlocks the whole table |
| `mcp-agent-cred-replace-` | studio | Sortie 09 L06 — the per-row "Replace" button; type into the row's value |
| `mcp-agent-cred-reset-` | studio | Sortie 09 L06 — the per-row "Use server value" / "Remove" button; the row's trash |
| `mcp-agent-cred-undo-` | studio | Sortie 09 L06 — the per-row "Undo" button; the tile's Cancel |
| `mcp-agent-cred-reveal-` | studio | Sortie 09 L06 — a row's own eye; the table's secret cells have their own |
| `mcp-agent-cred-name-` | studio | Sortie 09 L06 — the name input of an added row; the table's Key input |
| `mcp-agent-cred-input-` | studio | Sortie 09 L06 — a row's secret value input; the table's Value input |
| `mcp-agent-cred-row-` | studio | Sortie 09 L06 — a `role=group` row (also covers the retired `-row-error-`); rows are `tr[data-rid]` in `mcp-agent-cred-table-{id}` |
| `mcp-agent-cred-empty-` | studio | Sortie 09 L06 — the "This server sets no headers." note |
| `mcp-test-connection` | studio | Sortie 36 — the MCP editor's header Test button; `mcp-reconnect-btn` on the status line |
| `mcp-test-status` | studio | Sortie 36 — renamed `mcp-connection-result` |
| `mcp-test-live` | studio | Sortie 36 — the hidden live region; the status line itself announces |
| `reset-mcp-connection-btn` | studio | Sortie 36 — "Reset connection"; Reconnect starts fresh, and `mcp-sign-out-btn` signs out |
| `forget-mcp-connection-btn` | studio | Sortie 36 — "Forget tools list"; a successful Reconnect replaces the list |
| `mcp-refresh-tools-btn-` | studio | Sortie 09 L06 — the tile's Refresh button; Test (`mcp-agent-cred-test-`) does a fresh per-agent listing |
| `routines-default-agent` | studio | Mission 36 F1 L02 — the Routines tab's "Routines need a named agent." note for an agent named `default`; the name is reserved and no such agent can exist |
| `self-config-routines-default-agent` | studio | Mission 36 F1 L02 — the Routines item's same note on the Self-configuration tab |
| `revision-history-summary` | studio | M33 F4 L06 — the Self-configuration tab's nested "History (N)" disclosure is the Agent prompt card's "History" expander; its summary is `revision-history-details-summary` |
| `routine-form-schedule` | studio | M33 F3 L7 — the five-kind routine form is replaced by the calendar recurrence (start date and time, Repeat select, Custom recurrence dialog) — the Schedule radio group (Once, Daily, Weekdays, Weekly, Every N hours); fenced EXACTLY (`RETIRED_EXACT`): the live `routine-form-schedule-error` and `-hint` are unaffected |
| `routine-form-schedule-readonly` | studio | M33 F3 L7 — the five-kind routine form is replaced by the calendar recurrence (start date and time, Repeat select, Custom recurrence dialog) — the read-only note over a schedule the old form could not express; every stored recurrence now opens in the form (M33 F3 L4 interim, removed in L7) |
| `routine-form-hour` | studio | M33 F3 L7 — the five-kind routine form is replaced by the calendar recurrence (start date and time, Repeat select, Custom recurrence dialog) — the shared daily / weekdays / weekly hour select; the start time is the `routine-form-start-time` field |
| `routine-form-minute` | studio | M33 F3 L7 — the five-kind routine form is replaced by the calendar recurrence (start date and time, Repeat select, Custom recurrence dialog) — the shared minute select |
| `routine-form-ampm` | studio | M33 F3 L7 — the five-kind routine form is replaced by the calendar recurrence (start date and time, Repeat select, Custom recurrence dialog) — the shared AM or PM select |
| `routine-form-at-` | studio | M33 F3 L7 — the five-kind routine form is replaced by the calendar recurrence (start date and time, Repeat select, Custom recurrence dialog) — the Once / At day, hour, minute and AM or PM selects (a prefix); the start is `routine-form-start-date` and `-start-time` |
| `routine-form-once-mode` | studio | M33 F3 L7 — the five-kind routine form is replaced by the calendar recurrence (start date and time, Repeat select, Custom recurrence dialog) — the Once In / At radio group |
| `routine-form-interval` | studio | M33 F3 L7 — the five-kind routine form is replaced by the calendar recurrence (start date and time, Repeat select, Custom recurrence dialog) — the Every N hours input; use the Custom recurrence dialog (`routine-custom-every`, `routine-custom-unit`) |
| `routine-form-days` | studio | M33 F3 L7 — the five-kind routine form is replaced by the calendar recurrence (start date and time, Repeat select, Custom recurrence dialog) — the Weekly Days checkbox group; use `routine-custom-days` |
| `routine-form-day-` | studio | M33 F3 L7 — the five-kind routine form is replaced by the calendar recurrence (start date and time, Repeat select, Custom recurrence dialog) — the Weekly day checkboxes `routine-form-day-{0..6}` (a prefix); use `routine-custom-day-{0..6}` |
| `routines-empty-new-btn` | studio | M33 F4 HAT: duplicate of `routines-new-btn` — the empty state's New routine button is removed; the toolbar's `routines-new-btn` is the one control |
| `mcp-source-self-configuration-hint-` | studio | Sortie 08 — the Tools tab no longer shows the agent's own self-configuration row (the locked attach switch and its "managed on the Self-configuration tab" hint); the Self-configuration tab is the only control (a prefix; the live `mcp-source-` rows are unaffected) |
| `agent-tab-mcps` | studio | M33 F1 L06 — the MCPs tab (its `tab-mcps` testid is covered by the live `tab-` prefix row, so it is fenced in `RETIRED_SELECTORS` only), with its panel `agent-tab-panel-mcps`; folded into the Tools tab |
| `admin-theme-toggle-mount` | admin | M31 F4 L08a (DD6, DD8-19) — the Appearance page's segmented theme toggle (`App.theme.renderToggle`, an element id rather than a testid) is replaced by the `theme-picker` radio group (`theme-option-light`, `-dark` and `-auto`) |
| `platform-variant-` | admin | HAT step 9 (M31 F4, ledger 52) — the Platform prompt's "With tools" / "Without tools" sub-headings are removed; each block's "Applies when" line says it |
| `trace-shell` | chat | Sortie 16 L02 — the per-pass "Tool activity" trace is replaced by one work group per turn (`turn-work`) |
| `thinking-disclosure` | chat | Sortie 16 L02 — the per-pass "Thinking" disclosure is a thinking item inside the turn's work group (`turn-work`) |
| `thinking-indicator` | chat | Sortie 16 L02 — the "Thinking" line is the work group's own "Working" line (`turn-work`, `data-state="working"`) |
| `mcp-kv-tbody` | studio | M31 F5 L07 — the MCP key-value table is `App.ui.keyValueTable`; reach rows through `[data-testid="mcp-kv-table"] tbody tr` |
| `mcp-kv-thead` | studio | M31 F5 L07 — use `[data-testid="mcp-kv-table"] thead` (hidden while the table has no rows) |
| `mcp-kv-sensitive-info` | studio | M31 F5 L07 — the Sensitive column's info button is `App.ui.infoButton` (named "More information about Sensitive") |
| `base-prompt-content` | admin | Flight 2 leg 1c (DD8) — the Prompts page's single base-prompt block is replaced by one block per platform prompt section (`platform-section-{variant}-{id}`) |
| `kb-other-items-panel` | studio | M31 F3 HAT — the "Other items" panel is renamed "Individual files" (`kb-individual-files-panel`), with a description and a per-row remove |
| `agent-select` | chat | M25 F4 L4a (DD3, DD5) — the chat sidebar's "Select Agent" dropdown is retired; the Chats list's New chat (`chats-new-btn`) opens the agent picker (`agent-picker`). Fenced EXACTLY (`RETIRED_EXACT`): the live `agent-select-empty` (studio) is unaffected |
| `agent-tile-mcp-tool-count` | studio | M25 F3 L3 — the agents tile grid (its per-tile MCP tool count) is replaced by the Agents list |
| `agent-tile-tool-count` | studio | M25 F3 L3 — the agents tile grid (its per-tile built-in tool count) is replaced by the Agents list |
| `back-agent-btn` | studio | M25 F3 L3 (DD2) — the agent editor is hosted beside the Agents list; the "Agents" breadcrumb replaces Back |
| `back-connector-btn` | studio | M25 F3 L4b (DD2) — the connector editor is hosted beside the Library list; the breadcrumb's "Connectors" link (`editor-breadcrumb-link`) replaces Back |
| `back-knowledge-btn` | studio | M25 F3 L4b (DD2) — the knowledge-base detail is hosted beside the Library list; the breadcrumb's "Knowledge bases" link (`editor-breadcrumb-link`) replaces Back |
| `back-mcp-source-btn` | studio | M25 F3 L4b (DD2) — the MCP server editor is hosted beside the Library list; the breadcrumb's "MCP servers" link (`editor-breadcrumb-link`) replaces Back |
| `back-provider-btn` | admin | M25 F3 L5b (DD2, DD7) — the provider editor opens below the Providers tiles; the breadcrumb's "Providers" link (`editor-breadcrumb-link`) replaces Back |
| `back-tool-btn` | admin | M25 F3 L5b (DD2, DD7) — the tool editor opens below the tool list; the breadcrumb's "Built-in tools" link (`editor-breadcrumb-link`) replaces Back |
| `chat-drawer-notes-check` | chat | M27 F3 L2 (HAT decision, overrides #230) — renamed `chat-drawer-notes-flag`; the "Check this" chip is a warning triangle |
| `chat-drawer-notes-clear` | chat | M27 F3 L2 (HAT decision, overrides #230) — the drawer's Notes group is read-only; notes are managed in the Rules and notes tab |
| `chat-drawer-notes-delete` | chat | M27 F3 L2 (HAT decision, overrides #230) — the drawer's Notes group is read-only; notes are managed in the Rules and notes tab |
| `chat-drawer-notes-edit-link` | chat | M27 F3 L2 (HAT decision, overrides #230) — Open agent settings (`chat-drawer-settings-link`) is the way to the editor |
| `chat-drawer-notes-failed` | chat | M27 F3 L2 (HAT decision, overrides #230) — no delete in the drawer, so no delete failure |
| `chat-drawer-notes-status` | chat | M27 F3 L2 (HAT decision, overrides #230) — no delete arm to announce |
| `chat-drawer-rules-edit-link` | chat | M27 F3 L2 (HAT decision, overrides #230) — Open agent settings (`chat-drawer-settings-link`) is the way to the editor |
| `notes-row-check` | studio | M27 F3 L2 — the "Check this" badge is the warning-triangle flag `notes-row-flag` |
| `mcp-tools-last-updated` | studio | M31 F5 L08b (A6, DD9-13) — the "Last updated: 2 minutes ago" line is replaced by the status line's clock time (`mcp-connection-status`: "Connected · checked 3:42 PM") |
| `entity-tile` | studio, admin | M25 F3 (the tile grids are replaced by the list panes). The testid is retired, but the `entity-tile*` CSS classes are deliberately kept: they are live on the Built-in tools tiles (`areas/admin/tools-grid.js`), so the classes' presence is not a sign the testid still exists |
| `library-empty-` | studio | Model-providers sortie (DD6, DD8) — the Library start page's testids were renamed with `#library` becoming the one root: the page is `library-start` and each card's Add button `library-start-{group}-add`. A prefix, fenced as such: every `library-empty-*` id is gone |
| `new-chat-btn` | chat | M25 F4 L4b (DD3, DD6) — the chat header's hover-expanding "New Chat" (a new chat with the current agent) is retired with `h2.session-agent-badge`; the Chats list's New chat (`chats-new-btn`) and the new-chat state's "Pick a different agent" (`chat-pick-different-btn`) open the agent picker |
| `new-connector-btn` | studio | M25 F3 L4a (DD5) — the Connectors grid is retired; the Library list's Add menu (`library-add-connector`) replaces it |
| `new-knowledge-base-btn` | studio | M25 F3 L4a (DD5) — the Knowledge grid and its inline create form are retired; the Library list's Add menu (`library-add-knowledge`) opens the `~new` form |
| `new-mcp-source-btn` | studio | M25 F3 L4a (DD5) — the MCP Servers grid is retired; the Library list's Add menu (`library-add-mcp`) replaces it |
| `new-provider-btn` | admin | Model-providers sortie (DD8) — the Settings Providers page is gone; providers are created from the Library Add menu (`library-add-provider`) and the start-page card (`library-start-providers-add`) |
| `providers-empty` | admin | Model-providers sortie (DD8) — the Settings Providers page and its empty state are gone. A prefix, so it also covers `providers-empty-add`; the Library start page's Model providers card replaces it |
| `ui-demo-chooser` | admin | M31 F1 L1 (DD7) — the Design language reference page is retired; the library's contract tests run from the disk harness |
| `ui-demo-chooser-close` | admin | M31 F1 L1 (DD7) — the Design language reference page is retired; the library's contract tests run from the disk harness |
| `ui-demo-chooser-row` | admin | M31 F1 L1 (DD7) — the Design language reference page is retired; the library's contract tests run from the disk harness |
| `ui-demo-chooser-search` | admin | M31 F1 L1 (DD7) — the Design language reference page is retired; the library's contract tests run from the disk harness |
| `ui-demo-drawer-` | admin | M31 F1 L1 (DD7) — the Design language reference page is retired; the library's contract tests run from the disk harness |
| `ui-demo-drawer-toggle-` | admin | M31 F1 L1 (DD7) — the Design language reference page is retired; the library's contract tests run from the disk harness |
| `ui-demo-modal` | admin | M31 F1 L1 (DD7) — the Design language reference page is retired; the library's contract tests run from the disk harness |
| `routine-chat-chooser` | studio | M33 F4 L03 — every routine run starts a new chat, so the routine form has no target and no chat chooser |
| `routine-chat-chooser-close` | studio | M33 F4 L03 — every routine run starts a new chat, so the routine form has no target and no chat chooser |
| `routine-chat-option` | studio | M33 F4 L03 — every routine run starts a new chat, so the routine form has no target and no chat chooser |
| `routine-chat-search` | studio | M33 F4 L03 — every routine run starts a new chat, so the routine form has no target and no chat chooser |
| `routine-form-chat` | studio | M33 F4 L03 — every routine run starts a new chat, so the routine form has no target and no chat chooser |
| `routine-form-target` | studio | M33 F4 L03 — every routine run starts a new chat, so the routine form has no "Run in" group |
| `routine-form-target-error` | studio | M33 F4 L03 — every routine run starts a new chat, so the routine form has no "Run in" group |
| `routine-target-picker` | studio | M33 F4 L03 — every routine run starts a new chat, so the routine form has no Choose chat button |
| `routine-target` | studio | M33 F4 L03 — every routine run starts a new chat, so a routine row shows no target line |
| `routine-history` | studio | M33 F4 L03 — the row's History disclosure is the row's details region (`routine-details`, `routine-recent-runs`) |
| `routine-history-empty` | studio | M33 F4 L03 — the row's History disclosure is the row's details region (`routine-details`, `routine-recent-runs`) |
| `routine-history-list` | studio | M33 F4 L03 — the row's History disclosure is the row's details region (`routine-details`, `routine-recent-runs`) |
| `routine-history-more` | studio | M33 F4 L03 — "Show older" is "Show more runs" (`routine-recent-runs-more`) |
| `routine-run` | studio | M33 F4 L03 — a History entry is a recent-run line (`routine-recent-run`); fenced EXACTLY (`RETIRED_EXACT`): the live `routine-run-now` extends its name |
| `routine-done-hint` | studio | M33 F4 L03 — a Done routine says "Done" in its next-run cell (the hint is that cell's tooltip) |
| `chat-chart-placeholder` | chat | Sortie 16 L04 (DD3, DD10) — the glimmering "Rendering chart" card held while a chart block streamed; the chat no longer streams into a bubble, so a chart is drawn when the reply lands |
| `chat-chart-placeholder-source` | chat | Sortie 16 L04 — the placeholder's "Show source" disclosure; went with `chat-chart-placeholder` |
| `chat-widget-placeholder` | chat | Sortie 16 L04 (DD3, DD10) — the "Rendering widget" card held while a widget block streamed; a widget is mounted when the reply lands |
| `chat-widget-placeholder-source` | chat | Sortie 16 L04 — the placeholder's "Show source" disclosure; went with `chat-widget-placeholder` |
| `notes-row-edit` | studio | M36 F1 HAT (operator) — notes are deleted, never edited, in the UI: the row's Edit button went (the `PUT /api/agents/{name}/notes/{id}` route stays) |
| `notes-row-edit-count` | studio | M36 F1 HAT — the inline note editor's count; went with `notes-row-edit` |
| `notes-row-edit-input` | studio | M36 F1 HAT — the inline note editor's textarea; went with `notes-row-edit` |
| `notes-row-save` | studio | M36 F1 HAT — the inline note editor's Save; went with `notes-row-edit` |
| `notes-row-cancel` | studio | M36 F1 HAT — the inline note editor's Cancel; went with `notes-row-edit` |
