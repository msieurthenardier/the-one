# Leg: search-panel

**Status**: completed
**Flight**: [Search and filter the Chats list](../flight.md)

## Objective

Put the "Search and filter" panel on the Chats list: search by title, agent name and message
text (with the matching line), filter by unread and agent, sort A–Z, a header note while
collapsed, Mark read on the chats shown, and a reset on every visit. Wire it with Leg 3's
controls and Leg 2's route, update the app guide, add the browser tests (with the 1,000-chat
timing), and finalize the behavior spec to `ready`.

## Context

- Flight DD10 (panel behaviour), DD11 (Mark read), DD1 (route and shape), DD7 (matching), DD8
  (browser under 1 s at 1,000 chats), DD12 (`areas/chat/chats-filter.js`), DD13 (tests and
  lanes). Approved mockup: https://claude.ai/artifact/BRJ683KE1Jg7sD11sg7b5P (look only; its
  accessible names are not used, see Leg 3).
- Legs 1-3 and 5 landed (uncommitted). Leg 3's controls and their exact APIs: read
  `docs/ui-control-inventory.md` rows for Button (`pressed`, `setPressed`,
  `setLabel(btn, text, ariaLabel)`), Menu (`multi`, `popupLabel` required, `setItems`,
  `setTriggerCount`, `setTriggerAriaLabel`), Disclosure (`note`, `setNote`), List pane
  (`filterBlock`, item `snippet`, `setViewFilter`, `emptyAction`) and the flight log's Leg 3
  deviations (count names read "Writer, 3"; multi-only methods; the plain-variant note floats
  right; `announce` dedupes only with a view filter).
- **Ownership rule** (Leg 3): `js/areas/` code and `chat.css` must not name any class Leg 3 added
  (`btn-toggle`, `ui-menu-item-count`, `ui-menu-trigger-count`, `ui-disclosure-note`,
  `ui-list-pane-snippet`, `ui-list-pane-filter-block`); `tests/test_ui_ownership.py` ratchets it.
  Layout tweaks for the panel go through the factories' options or a new library option, not
  area CSS on library classes.
- Search route (Leg 2): `GET /api/chat/search?q=` → `{available, indexing, results:[{id,
  snippet}]}`; a blank `q` returns no results; over 200 characters is a 422; under 3
  characters returns no results. Results are capped at 5,000, newest first.
- Rows (`instance-render.js::toSessionSummary`): `{id, agent_name, title, created_at,
  updated_at, platform, busy, unread, reply_seq}`; connector chats are never `unread`. The rail
  badge counts `unread` rows (Flight 1); the Unread count uses the same rows.
- Scale (operator, 2026-12-06): hundreds of chats, mostly short; the 1,000-chat target is the
  gate.
- **Crew safety**: no ad-hoc process imports `the_one` unless `THE_ONE_DATA_DIR` points at
  scratch before it starts; never 8484/8485, `~/.local/share/the-one` or `/mnt/c`.

## Inputs

- `the_one/interfaces/web/static/js/areas/chat/chats-list.js` (237 lines): `create(opts)` →
  `{el, newButton, render(rows, view), setNewDisabled, destroy}`; `groups(rows, view, onDelete,
  now)` (recency groups; the pending row first in Today); `sessionItem` (label = title, meta =
  agent or "Unknown agent", connector badge, activity).
- `areas/chat/instance-render.js::renderChatsList` (the one render: rows from
  `App.store.peek('sessions')`, activity, pending, selection) and `toSessionSummary`.
- `areas/chat/instance.js` (510 lines): builds `chatsList` (~205-231).
- `js/router.js::onCommit(fn)` (~447; `fn(destinationId)` on every commit, including routes
  inside Chats). `gleepglorp-drawer/shell.js` tracks the previous destination the same way.
- `js/api.js` (the authenticated fetch helper the areas use) and `App.ui.flash` for errors.
- `App.ui.clearableInput` (`ui/field.js` ~436), `App.ui.toggle` (`ui/choice.js` ~117).
- `static/index.html` script list (chats-list.js at ~line 103): the new module loads before
  `chats-list.js`'s consumers.
- `the_one/gleepglorp/guide/overview.md` "Chats" paragraph; `tests/test_gleepglorp_guide.py`.
- `tests/browser/_nav.py`, `_lists.py`, `_chats.py` (navigation helpers; raw hashes and retired
  selectors are banned by `tests/test_nav_helper.py`); `tests/browser/seeders.py` (direct
  sqlite writers); existing `tests/browser/test_flow_chats_list_*.py` (the `chats-list` lane
  glob) and `test_flow_narrow_*.py` (the `layout` lane).
- `tests/behavior/chats-search-filter.md` (draft, 18 steps).
- `docs/ui-testid-registry.md`; `tests/test_area_module_size.py` (800-line rule for
  `js/areas/`).

## Outputs

- **`areas/chat/chats-filter.js`** (new, ES5 like its neighbours, DOM APIs only):
  `App.chat.chatsFilter.create({onChange, fetchSearch, markRead})` → a controller holding the
  panel state and building the panel node, with:
  - the disclosure (plain variant, summary "Search and filter", `note`), collapsed at start;
  - the search field (`App.ui.clearableInput`, labelled "Search chats", Escape clears);
  - "Include message text" (`App.ui.toggle`, on);
  - the icon bar: a `group` named "Filter and sort" (not a toolbar) holding, in order, the
    Unread toggle (ghost `sm`, `dot` icon `aria-hidden`, visible label the bare count, name
    "Unread only, N"; updated with `App.ui.button.setLabel(btn, String(n), 'Unread only, ' +
    n)`), the A–Z toggle (icon-only `sort-az`, name "Sort by title"), the Agent menu (multi,
    `popupLabel: 'Agents'`, `bot` icon trigger with the count pill, name set with
    `setTriggerAriaLabel`: "Filter by agent: all agents" / "Filter by agent: A" / "Filter by
    agent: A, B"), and Mark read at the right (`check-check`, label "Mark all read" / "Mark N
    read", no `aria-label`, so its name is its label; updated with the two-argument
    `setLabel(btn, text)`);
  - the message-search notes (muted text in the panel, a polite live region): "Message text
    search isn't available right now." on a failed request or `available: false`; "Still
    indexing older chats. Some results may be missing." while `indexing`;
  - methods: `predicate(item)` (the view filter), `snippetFor(id)`, `sortAZ()`, `isNarrowing()`,
    `update(rows)` (recount Unread, rebuild the agent items with `setItems`, recompute Mark
    read and the note), `reset()`, `el`, `destroy()`.
- **Search** (DD7, DD10): the query is trimmed with inner whitespace collapsed. Title and agent
  name match at once, case- and accent-insensitive substring (fold with `normalize('NFD')`,
  combining marks stripped, lower-cased: the server's `_fold` approach, `_chat_search.py`
  ~439-446). Letters NFD does not decompose (ß, ø, ł, æ, ligatures) are not transliterated on
  either side, so "strasse" does not find "Straße"; the guide and tests promise no more. With
  "Include message text" on and a query of 3 or more code points (`Array.from(q).length`, as the
  server counts), the message search runs about 150 ms after the last keystroke; a response for
  an older query, or arriving after the toggle went off or the query changed, is dropped (a
  sequence number); a query over 200 characters is not sent (the field caps input at 200). A
  chat matches if its title or agent matches or it is in the hit set. A message-hit row shows
  its snippet (item `snippet`) unless its title or agent already matched. **The hit set**
  clears when the query changes (until the new response lands, so a row matching only the old
  query never shows), when the query drops under 3 code points, and when the toggle goes off;
  otherwise it survives `'sessions'` pushes (re-applied on every render). While a message
  search is pending and nothing else matches, the empty state reads "Searching message text…"
  with no action (not "No chats match.", which would flash and be announced), then settles.
- **Render cost**: a filter or query change calls only `pane.setViewFilter` (one pass, rows not
  rebuilt); a full `chatsList.render` (`setItems`) runs only when the rows change, A–Z flips,
  or a search response changes the hit set or snippets. `emptyText` is a function closing over
  the controller's state (the pane's own query is always `''` here).
- **Unread, Agent, A–Z** (DD10): Unread pressed shows only unread rows, by the same rule as the
  dot: `row.unread`, except the chat this instance has joined while viewing (its dot is
  already hidden and the server's mark is on its way, Flight 1 DD6). The Unread count and Mark
  read's N use that rule too; the rail badge keeps Flight 1's rule, so the two can differ by
  one for the moment before the server's mark lands (accepted, edge case below). The Agent menu lists
  "All agents" (checked when none chosen; choosing it clears the choice), then each agent in
  the current rows alphabetically with its chat count, "Unknown agent" for a chat with none; an
  agent whose chats are all gone leaves the choice. A–Z lists the chats by title (folded,
  ties newest first) in one group with no heading. Filters combine with search and each
  other. The pending row is exempt and stays first.
- **Header note** (DD10), set while the panel is collapsed (and kept current when expanded):
  "N of M shown" when search, Unread or Agent narrows, plus " · A–Z" when A–Z is on; "All
  chats · A–Z" when only A–Z is on; empty otherwise. M is the number of chats in the list
  (pending row excluded).
- **Mark read** (DD11): "Mark all read" with no search or filter, else "Mark N read" (N = shown
  unread rows by the rule above; A–Z alone is not a filter). It is never `disabled`: when N is
  0, and while its request runs, it is `aria-disabled="true"` (the existing
  `.btn-*[aria-disabled]` styles, `components.css` ~551-555) and its click handler ignores
  activation, so focus never drops to `body`. Activation sends the shown unread rows' `{id,
  reply_seq}` pairs to `POST /api/chat/sessions/read` (JSON body, `Content-Type:
  application/json`, through the same authenticated fetch helper the area uses; name it in the
  code) in sequential chunks of 5,000. On completion (success or failure) it re-derives its own
  state; on success it also asks the `'sessions'` store for a fresh list through its existing
  refresh path, because `mark_read` pushes only when it moved a row (`_read_state.py` ~76) and
  a closed socket pushes nothing. Nothing is cleared locally. A failure (any chunk) flashes the
  fixed sentence "Couldn't mark those chats read. Try again." (never the server's text);
  chunks already sent stand.
- **Empty state**: `emptyText` "No chats match." while narrowing (else the existing "No
  conversations yet."), `emptyAction` "Clear search and filters" (clears search, Unread, Agent;
  keeps A–Z and the toggle; focus to the search field if the panel is open, else the summary).
- **Reset per visit** (DD10): the controller subscribes to `App.router.onCommit` during the
  Chats mount, tracking the previous destination (starting at `chats`); a commit to `chats`
  after one to another destination resets: panel collapsed, search cleared (and any pending
  request dropped), toggle on, Unread, Agent and A–Z off. Opening a chat inside Chats changes
  nothing. Unsubscribed in `destroy()`.
- **`chats-list.js`**: `create` takes `filterBlock` (the panel node) and passes `emptyAction` and
  `emptyText`; `render(rows, view)` takes `view.filter` (the controller): with A–Z, one flat
  item list (pending first) instead of the recency groups; items carry `snippet` from
  `snippetFor`; `pane.setViewFilter(filter.predicate)` (pending exempt) on every render.
  `groups()` keeps its signature for existing callers and tests.
- **`instance.js` / `instance-render.js`**: create the controller beside `chatsList` (only with
  a sidebar), pass `fetchSearch` (the authenticated GET through `js/api.js`) and `markRead`
  (the authenticated POST), and call `filter.update(rows)` from `renderChatsList`. Destroy it
  with the instance. Each area module stays under 800 lines.
- **Test ids** (registered in `docs/ui-testid-registry.md`): `chats-filter` (the disclosure),
  `chats-filter-summary`, `chats-search`, `chats-search-message-text`, `chats-filter-bar`,
  `chats-filter-unread`, `chats-filter-az`, `chats-filter-agent` (trigger), `chats-filter-agent-
  menu` (popup), `chats-filter-agent-item` (items, with `data-value`), `chats-mark-read`,
  `chats-search-note`, `chats-filter-clear` (the empty action). Agent menu items share the
  `chats-filter-agent-item` test id and are told apart by accessible name
  (`get_by_role("menuitemcheckbox", name=...)`); the menu has no per-item `data-*` option and
  this leg does not add one.
- **App guide**: `the_one/gleepglorp/guide/overview.md`'s Chats paragraph gains one or two
  sentences on the panel (search by title, agent or message text; filter by unread or agent;
  A–Z; Mark read acts on the chats shown) with an equal trim elsewhere in that paragraph, no
  new topic. It is a `get_app_guide` tool result, not platform prompt text (CLAUDE.md's list),
  so no eval run; the binding limit is `validate_topic`'s `MAX_WORDS = 600` (the file is 593
  words now), plus its rules: second person, sentence case, no test ids, source file names,
  `/api/` paths or `App.` names. `tests/test_gleepglorp_guide.py` passes.
- **Browser tests** (`tests/browser/`, through `_nav.py` / `_lists.py` / `_chats.py`):
  - `test_flow_chats_list_search.py` (chats-list lane): title, agent, message text with
    snippet, accent folding, the toggle, 2-character query, tool output not found, the
    unavailable note (route stubbed to `available: false`), the indexing note, stale responses
    dropped (a delayed route stub), the empty state and its action.
  - `test_flow_chats_list_filters.py` (chats-list): Unread with its count, the Agent menu
    (checks, count pill, trigger name, "All agents", an agent whose chats are deleted leaves
    the choice), A–Z (one group, no headings), combinations, the pending row exempt and first,
    the header note strings, reset on a new visit (Chats → Settings → Chats, and Chats → rail
    → Chats) and no reset when opening a chat inside Chats, a `'sessions'` push while the Agent
    menu is open keeps focus in the menu, and an open chat whose row the filter hides keeps
    working (the pane's stop and `aria-current` stay sane).
  - `test_flow_chats_list_mark_read.py` (chats-list): "Mark all read" / "Mark N read", acts only
    on shown chats (a hidden unread chat stays unread), the rail badge updates,
    `aria-disabled` at 0 and during the request with focus kept on the button, the state
    recovers when the POST moves nothing (no push), failure flash with the fixed sentence
    (route stubbed to 500).
  - `test_flow_chats_list_search_timing.py` (chats-list, `requires_chat_search`): uses
    `app_restartable` (`tests/browser/conftest.py` ~604): stop the spawned server, write 1,000
    chats with `sqlite3` into `app.data_dir / "the-one.db"` (the real column set, messages
    through `the_one.db.codec.encode_messages`; importing `the_one` inside the test process is
    fine), `restart()` (the credential and cookie stay valid), then poll `GET
    /api/chat/search?q=<word>` with `auth_headers_for(base_url)` until `indexing` is false
    (the start-up backfill indexes them). Then at least 20 timed queries, from the last
    keystroke to the hit row visible; assert p95 under 1 s and record p50/p95 in the flight
    log.
  - Seeding elsewhere: small seeds through `seeders.seed_session(messages=...)` (REST, indexed by
    the save hook). Search, snippet and timing tests carry `requires_chat_search`; the
    "unavailable" test stubs the route and needs no marker.
  - Lane budget: four new `chats-list` files (one with a restart) will exceed its provisional
    300 s (`scripts/run-tests.sh` ~71); raise it provisionally (state the number and the reason
    in the table) and leave the quiet-host re-budget to the flight's gate (squawk 0470).
  - `test_flow_narrow_chats_filter.py` (layout lane): at the smallest window (624x321) the panel
    header, icon bar, note and "Mark N read" neither wrap nor overlap and nothing scrolls
    horizontally, in Chromium and WebKit.
  - A11y: `assert_controls_labelled_and_described` (or the project's axe helper) on the
    expanded panel.
- **Behavior spec** `tests/behavior/chats-search-filter.md`: selectors, copy, test ids and the
  seeding bodies finalized against the build; the database checks keep using the venv Python's
  read-only `sqlite3` (flight DD14); status `ready`. Not run in this leg (the Flight Director
  runs it at landing).
- **Docs**: `the_one/agents.md` "Chats list and agent picker" (the panel, its state, reset,
  the ownership rule) and "Chat search index (M38 F2)" (the client's use of the route).

## Acceptance Criteria

- [ ] **Panel.** Collapsed on arrival; summary "Search and filter"; the controls, names and
  test ids above; the icon bar is a `group` named "Filter and sort".
- [ ] **Search.** Titles and agent names match at once (case- and accent-insensitive); message
  hits arrive after the pause with a snippet; tool output and 2-character queries find nothing
  by message text; the toggle off removes message hits; stale responses never apply; the two
  notes show in their cases; hits and snippets survive a `'sessions'` push.
- [ ] **Filters and sort.** Unread (count from the same rows as the rail badge), Agent (multi,
  "All agents", counts, the trigger name and pill, a vanished agent leaves the choice) and A–Z
  (one group, no headings) work alone and combined with search; the pending row is exempt and
  first.
- [ ] **Header note.** The four DD10 cases, exactly.
- [ ] **Mark read.** Label and disabled rule per DD11; marks exactly the shown unread chats
  (chunks of 5,000), never a hidden one; the dots, Unread count and rail badge update from the
  push; focus never drops to `body`; failure flashes and re-enables.
- [ ] **Reset.** A new visit to Chats resets everything; opening a chat inside Chats does not.
- [ ] **Focus and announcements.** A `'sessions'` push while the menu or a row has focus keeps
  focus; the list announces result counts through the pane's status; no focus to `body`
  anywhere in the panel.
- [ ] **Timing.** The 1,000-chat browser test is under 1 s from the last keystroke to the hit
  row (p95), recorded in the flight log.
- [ ] **Layout.** The smallest window shows the panel without wrapping, overlap or horizontal
  scroll, in Chromium and WebKit.
- [ ] **Rules.** No Leg 3 class named in `js/areas/` or `chat.css`; no HTML-string sinks; area
  modules under 800 lines; `tests/test_ui_ownership.py`, `tests/test_ui_guards.py`,
  `tests/test_nav_helper.py`, `tests/test_ui_control_inventory.py`,
  `tests/test_gleepglorp_guide.py`, `tests/test_area_module_size.py` pass.
- [ ] **Gates.** `THE_ONE_TEST_NETNS=1 make test-unit` passes with the usual skip count; with
  `THE_ONE_TEST_NETNS=1`: `chats-list`, `chats`, `chats-transcript`, `layout`
  (`THE_ONE_REQUIRE_WEBKIT=1`) pass, plus the lanes of every file the grep for `chats-list`,
  `chat-row` and `chats-new-btn` matches (squawk 0334; the panel adds height and a tab stop
  above the rows), resolved with `scripts/run-tests.sh --list`: at least the lanes holding
  `test_flow_keyboard.py`, `test_flow_chat_list.py`, `test_flow_chat_picker.py`,
  `test_flow_new_chat.py`, `test_flow_chat_time_zone.py`, `test_flow_settings_date_time.py` and
  `test_flow_composer_library*`. At most 3 lanes at once, never with the unit tier.
- [ ] **Behavior spec** finalized to `ready`; **docs** and the guide updated.

## Verification Steps

- `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane chats-list`
  (and each new file alone first with `-m browser`).
- `THE_ONE_TEST_NETNS=1 THE_ONE_REQUIRE_WEBKIT=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane layout`.
- The grep's other lanes through `scripts/run-tests.sh` (`--parallel 3` at most).
- `THE_ONE_TEST_NETNS=1 make test-unit`; the static guards named in Rules.

## Implementation Guidance

1. **Controller without the network**: `chats-filter.js` state, `predicate`, folding, the note
   and labels, with a fake `fetchSearch`; wire into `chats-list.js` and `instance*.js`; the
   reset on `onCommit`.
2. **Message search**: debounce, sequence numbers, notes; then the real route through
   `js/api.js`.
3. **Mark read** with the focus rule.
4. **Tests** per file, then the 1,000-chat timing test and the layout test.
5. **Guide, docs, behavior spec**, then the gate lanes.

## Edge Cases

- A query that matches by title and by message: shown once, no snippet.
- A chat deleted while it is a hit: gone with the push; its hit is ignored.
- A new chat arriving while narrowing: shown only if it matches.
- The panel collapsed while a request is pending: the result still applies (state is
  independent of the disclosure); a reset drops it.
- `indexing` flips to false between queries: the note goes away on the next response.
- Search unavailable below SQLite 3.45 (CI image): title and agent search still work; the note
  shows; browser tests needing message hits carry `requires_chat_search`.
- Hundreds of agents: the menu scrolls within its popup (library behaviour).
- The chat being viewed is unread on the server for a moment: not counted by Unread or Mark
  read (same as its dot), still counted by the rail badge until the server's mark lands.
- An open chat whose row the filter hides (a deep link, or a filter applied while open): the
  chat stays open; its row is simply hidden.
- The pane's announced "N results" counts the pending row when it is shown (it is exempt and
  visible); the header note's N and M exclude it. Accepted.
- A leave-guard-blocked navigation fires no commit, so no reset; the next real commit decides.

## Design Review

Developer (Sonnet), 2026-12-06: approve with changes; three high, six medium, four low, all
applied. The highs: agent menu items have no `data-value` (tests select by role and name; no
library change); the 1,000-chat seed uses `app_restartable` (stop, write with `sqlite3`,
`restart()`, poll the route's `indexing`), since rows written after start-up are never
backfilled; Mark read uses `aria-disabled` (never `disabled`) at 0 and in flight, so focus never
drops. Also: re-derive Mark read's state on response and refresh the store (no push when nothing
moved); the hit set's lifecycle, code-point counting and a "Searching message text…" empty state;
filter changes only re-apply the view filter; the viewed chat follows the dot rule; the guide is
not platform prompt text (600-word cap); the full gate lane set; folding is not
transliteration; reset tests for rail navigation; a fixed failure sentence. No second cycle:
fixes specified, approach unchanged. The reviewer did not open the mockup; the Accessibility
Reviewer and Flight 3's HAT cover the look.

## Citation Audit

Checked against the working tree on `flight/02-search-and-filter` after Legs 1-3 and 5
(2026-12-06): `chats-list.js` (237 lines; `create`, `groups`, `sessionItem`, `pendingItem`,
the API comment); `instance-render.js` (301; `toSessionSummary` ~108-123, `renderChatsList`
~135-164); `instance.js` (510; list creation ~205-231); `router.js` `onCommit` (~447);
`ui/field.js` `clearableInput` (~436), `ui/choice.js` `toggle` (~117); `index.html` chats-list
script (~103); `overview.md` Chats paragraph (line 8); behavior spec steps 1-18;
`tests/test_area_module_size.py` (`LIMIT = 800`). All present as cited.
