# Behavior Test: Search, filter and mark read in the Chats list

**Slug**: `chats-search-filter`
**Status**: ready
**Created**: 2026-12-06
**Last Run**: 2026-12-07-00-11-08 (pass, 18/18, after a fix and a rerun of step 17; run log
`chats-search-filter/runs/2026-12-07-00-11-08.md`)

## Intent

Verifies Mission 38 Flight 2 end to end against a real server and a real browser: the
"Search and filter" panel finds chats by title, agent name and the text of their messages
(showing the matching line), leaves tool output out, folds accents, narrows by unread and agent,
sorts by title, reports what is narrowed while collapsed, marks only the shown chats read, and
resets on a new visit. It also verifies the operator's requirement on the search index: a chat
that is deleted, or that expires under the retention sweep, leaves the index, observed in the
scratch database itself. Unit and browser tests cover each piece; only a real instance shows
that the index, the retention sweep and the panel agree.

Drafted from the flight design (DD14); finalized by Leg 4 (`search-panel`) against the shipped
build: the selectors, copy and test ids below are the build's. Not run by Leg 4; the Flight
Director runs it at landing.

## Selectors and copy (as built)

Test ids (`docs/ui-testid-registry.md`): the panel `chats-filter`, its summary
`chats-filter-summary` (the header note is the text after "Search and filter"), the search field
`chats-search` (named "Search chats"), the switch `chats-search-message-text` ("Include message
text"; click its label), the icon bar `chats-filter-bar` (a group named "Filter and sort"),
`chats-filter-unread` (named "Unread only, N"), `chats-filter-az` ("Sort by title"),
`chats-filter-agent` (named "Filter by agent: all agents" / "Filter by agent: Search Probe"),
the menu `chats-filter-agent-menu` (named "Agents") whose items (`chats-filter-agent-item`,
role `menuitemcheckbox`) are told apart by name ("All agents", "Search Probe, 12"),
`chats-mark-read` ("Mark all read" / "Mark N read"), the message-search note
`chats-search-note`, the empty state's button `chats-filter-clear` ("Clear search and
filters"), a row `chat-row` (its snippet is the muted second line). Mark read is never
`disabled`: at zero, or while its request runs, it carries `aria-disabled="true"`. The rail
badge is the Chats icon's name, "Chats, N unread". The empty text is "No chats match."; while a
message search is pending it reads "Searching message text…" for a moment.

## Preconditions

- A scratch instance per `CLAUDE.md` "Behavior-test credential convention": port 8490 or higher
  (check it is free with `ss -ltn`), a scratch data directory under `$HOME` (never the operator's
  default data directory, never 8484 or 8485), started with `exec` from a scratch working
  directory, PID recorded and confirmed to own the port. Environment: `THE_ONE_DEV_MODE=true`
  and `THE_ONE_PURGE_SWEEP_TEST_ENDPOINT=1`.
- The API credential exists in the scratch data directory (`the-one rotate-api-credential` with
  `THE_ONE_DATA_DIR` set); every REST call carries it as a bearer token, never printed.
- Seeded through REST (bearer credential):
  - A mock provider with `delay_ms` 1500 (as in `chats-unread-lasts`) and two agents using it,
    "Search Probe" and "Other Probe" (default 30-day chat retention).
  - Chats, each created with `POST /api/chat/sessions` with a title, an agent, timestamps and
    messages; record every id:
    - "Trip ideas" (Search Probe): an assistant reply containing "the quimbleton ferry leaves at
      nine".
    - "Budget notes" (Other Probe): a user message containing "the café receipts".
    - "Tool run" (Search Probe): a user message "run it", an assistant tool call, and a tool
      result containing "xyzzyplugh". No user or assistant text contains "xyzzyplugh".
    - "Delete me" (Other Probe): an assistant reply containing "zorblax".
    - "Old thread" (Search Probe): an assistant reply containing "frobnicate", with
      `created_at` and `updated_at` 60 days ago.
    - "Bystander" (Other Probe), created one hour ago, no messages.
    - 20 filler chats split between the two agents, titled "Filler 01" to "Filler 20", with
      ordinary text containing none of the words above, nor "trip" or "qu".
  - `messages` is a JSON-encoded string in the codec's stored format (`db/codec.py`), as
    `tests/browser/seeders.py::seed_session` sends it; REST create stores it as sent.
- Two chats are made unread before step 1, as in `chats-unread-lasts`: from
  `#chats/<Bystander id>`, start a new Search Probe chat and send "first unread", leave for
  Settings while it runs, then do the same with Other Probe ("second unread"). `GET
  /api/chat/sessions` then shows exactly those two with `unread: true`.
- One browser context at 1440x900, signed in with a handoff mint. Windows enter Chats by
  `#chats/<Bystander id>` so no unread chat is opened by the idle rule (Flight 1 DD4a).
- Read the index with the repo venv's Python on a read-only connection
  (`sqlite3.connect('file:<scratch data dir>/<database file>?mode=ro', uri=True)`; it has FTS5).
  The `sqlite3` CLI on this host is the Android SDK's, without FTS5: do not use it. Checks
  (logical; FTS5 prefix-compresses its segments, so raw bytes are not searched):
  `SELECT doc_id FROM chat_search_docs WHERE session_id = ?`; the FTS rows in that doc's rowid
  range (`rowid >> 20 = doc_id`); the instances of the chat's unique word in
  `fts5vocab(main, chat_search_fts, instance)` (created as `temp.v`, which a read-only
  connection allows), which must be none after the delete since the word appears in no other
  chat; any `chat_search_fts_content` row containing the word; and `secure-delete` = 1 in
  `chat_search_fts_config`. The index is a trigram index, so its vocabulary holds 3-grams: "no
  instance of the word" means every 3-gram of the word has 0 instances (the words are chosen so
  that each 3-gram appears in that chat only). After a delete the chat has no docs row, so query
  the FTS rows by the doc id noted before (`rowid >> 20 = <old doc id>` in
  `chat_search_fts_content` and `chat_search_fts_docsize`). The content table's columns are `id`
  and `c0`.
- Timestamps given to `find -newermt` on this host must be ISO form (`2026-12-07T00:11:00Z`); the
  host's `find` (bfs) rejects "2026-12-07 00:11:00 UTC". Never discard its stderr, and pair the
  check with a positive control (an earlier cutoff that lists something), so an error cannot read
  as "nothing changed".

## Observables Required

- **browser**: headless Chromium over CDP with real key and pointer input (Playwright). Reads:
  the panel's header text and expanded state; each Chats row's title, snippet line and unread
  state; the controls' accessible names, `aria-pressed` and `aria-checked`; the menu's open
  state; the Mark read button's label and `aria-disabled` state; the Chats rail badge; whether any
  control in the panel header or icon bar wraps to a second line.
- **http**: `GET /api/chat/search?q=…` and `GET /api/chat/sessions` with the bearer credential;
  `POST /api/_test/purge-sweep`; `DELETE /api/chat/sessions/{id}`; via `curl`.
- **shell**: read-only queries on the scratch database from the venv's Python; stopping the
  instance by its recorded PID.

## Steps

| # | Actions | Expected Results |
|---|---------|------------------|
| 1 | Navigate to `#chats/<Bystander id>`. | The Chats list shows every seeded chat in recency groups. The "Search and filter" panel is collapsed and its header shows no note. The rail badge reads "2". No error messages. [a11y] |
| 2 | Expand the panel. Type "trip" in the search field. | "Trip ideas" is shown with no snippet line (its title matched). Every other chat is hidden. The Unread button's name includes "2". The "Include message text" switch is on. |
| 3 | Clear the field and type "quimbleton". | Within 1 s of the last keystroke "Trip ideas" is the only chat shown, with a snippet line containing "quimbleton ferry". |
| 4 | Turn "Include message text" off. | "No chats match." and a "Clear search and filters" button are shown. Turn it back on: "Trip ideas" returns with its snippet. |
| 5 | Replace the query with "cafe" (no accent). | "Budget notes" is shown with a snippet containing "café". |
| 6 | Replace the query with "xyzzyplugh". | "No chats match." `GET /api/chat/search?q=xyzzyplugh` returns no results (tool output is not indexed). |
| 7 | Replace the query with "qu" (two characters). | "No chats match." (no seeded title or agent contains "qu", and message text is not searched below 3 characters, although "quimbleton" contains it). |
| 8 | Clear the search. Press Unread. | Unread is pressed (`aria-pressed="true"`). Only the two unread chats are shown. Mark read reads "Mark 2 read" and has no `aria-disabled` attribute. |
| 9 | Open the Agent menu and check "Search Probe". | The menu stays open, "Search Probe" is checked (`aria-checked="true"`). Only the Search Probe unread chat is shown. Mark read reads "Mark 1 read". |
| 10 | Press Escape. | The menu closes and focus returns to the Agent button, which shows a count of 1; its name is "Filter by agent: Search Probe". |
| 11 | Press A–Z, then collapse the panel. | The header note reads "1 of N shown · A–Z", where N is the number of chats in the list. |
| 12 | Expand the panel. Press Mark 1 read. | Within 3 s the Search Probe chat's unread dot is gone and the rail badge reads "1". Because Unread and the agent are still chosen, no chat matches: "No chats match.", the header "0 of N shown · A–Z", and Mark read reads "Mark 0 read" with `aria-disabled="true"` and keeps focus. `GET /api/chat/sessions` shows the Other Probe unread chat still `unread: true`. |
| 13 | Release Unread and the Agent filter (choose "All agents"). | With A–Z still on, the chats are listed by title in one group with no recency headings. Mark read reads "Mark all read" and has no `aria-disabled` (the Other Probe chat is still unread). |
| 14 | Go to Settings, then back to Chats by `#chats/<Bystander id>`. | The panel is collapsed with no header note; on expanding it, the search is empty, "Include message text" is on, and Unread, Agent and A–Z are all off. The list is in recency groups. |
| 15 | Note the "Delete me" doc id (read-only query). Delete the chat with its row's delete control in the browser: the control arms ("Delete chat: Delete me" becomes "Confirm delete: Delete me") and the armed state lapses after a few seconds, so click it and confirm in one driver invocation. Search "zorblax". | Before the delete the chat has a `chat_search_docs` row, FTS rows, and instances of "zorblax" in the vocabulary. After it: "No chats match."; `GET /api/chat/search?q=zorblax` returns no results; the database has no `chat_search_docs` row for the id, no FTS row in its rowid range, no instance of "zorblax" in the vocabulary, no `chat_search_fts_content` row containing it, and `secure-delete` = 1 in the config. |
| 16 | Search "frobnicate" (shows "Old thread"). Note its doc id. `POST /api/_test/purge-sweep`. Search "frobnicate" again. | Before the sweep "Old thread" is found with a snippet. The sweep reports `deleted` of at least 1. After it: "Old thread" is gone from the list, the search shows "No chats match.", the REST search returns nothing, and the database has no `chat_search_docs` row, no FTS row, no instance of "frobnicate" in the vocabulary and no content row containing it. |
| 17 | Resize the viewport to 624x321. Open Chats by the rail from Settings; below 768 px that opens the last chat, so choose the rail's Chats item once more to show the list (the guide's way back to a list). Expand the panel, press Unread and A–Z, and check an agent ("Other Probe", which still has an unread chat), then press Escape. | No control in the panel header or the icon bar wraps, overlaps or is clipped, judged from the screenshot and an enlarged crop of the icon bar (each control's content fits its box: `scrollWidth` ≤ `clientWidth`; the Agent button holds its whole icon and count); the header note and "Mark N read" are fully visible. [rendered] |
| 18 | Stop the instance by its recorded PID. List the default data directory's files changed since the run began (`find <default data dir> -newermt <run start, ISO>`, with a positive control; see Preconditions). | The port is free and the scratch data directory is intact; nothing touched the operator's instance or default data directory (the `find` lists nothing; its control lists something). |

## Out of Scope

- The one-second target on 1,000 chats: Leg 4's browser timing test and Leg 2's server timing
  test (DD8); this spec uses about 30 chats.
- Every other path that clears the index (`purge_messages`, `/reset`, deleting an agent,
  `delete_all_for_agent`) and the physical erasure check: Leg 1's unit tests and guard test
  (DD5). The startup sweep: Leg 2's unit tests.
- A SQLite below 3.45 (no index, flight DD3a): Leg 1's unit tests; this spec needs 3.45+ on the
  scratch instance's Python, which the repo venv has.
- Screen-reader announcements beyond accessible names and states: the contract tests and the
  Alignment flight.
