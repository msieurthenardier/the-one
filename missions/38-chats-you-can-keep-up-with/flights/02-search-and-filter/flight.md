# Flight: Search and filter the Chats list

**Status**: in-flight
**Mission**: [Chats You Can Keep Up With](../../mission.md)

## Contributing to Criteria

- [ ] **The operator can find a chat by what was said in it** (titles and agent names; message
  text behind "Include message text", on by default; results within one second on 1,000 chats;
  the matching line on a chat found only by its text).
- [ ] **The operator can narrow and sort the list** (Unread with its count, Agent multi-select,
  A–Z; they combine with search; collapsed on arrival with the "3 of 12 shown · A–Z" header;
  reset on each visit).
- [ ] **Mark read acts on what is shown** ("Mark all read" / "Mark N read"; disabled when nothing
  shown is unread).
- [ ] **Every new control works by keyboard and screen reader** (this flight's share: the panel,
  the icon bar, the agent menu).
- [ ] **Every new control meets the project's contrast gates in both themes** (this flight's
  share: the panel and the icon bar).
- [ ] **Everything fits the smallest supported window** (this flight's share: the panel header
  and the icon bar).

Flight 1 shipped the rail count, the unread state and the `POST /api/chat/sessions/read` route
this flight's Mark read button calls. Flight 3 (Alignment) walks both flights with the operator.

---

## Pre-Flight

### Objective

Let the operator find any chat quickly. A collapsed "Search and filter" panel at the top of the
Chats list searches titles and agent names instantly in the browser, and the text of the
operator's messages and the agents' replies through a server-side search index. An icon bar
narrows the list to unread chats or chosen agents, sorts it by title, and marks the chats shown
as read. The search index stays exactly in step with the chats it describes: a chat that is
deleted, expires or is cleared leaves the index in the same write, and its text is erased from
the index, not just unlinked (operator requirement, 2026-12-06).

### Open Questions

- [x] A separate search endpoint, or widen the list projections? → DD1 (a separate endpoint;
  the projections do not change).
- [x] A full-text index kept up to date on save, or a scan of the stored history? → DD3, DD8
  (an index; measured, not assumed: see the Planning Notes in the flight log).
- [x] What counts as message text? → DD2 (the operator's messages and the agents' replies only;
  operator decision, 2026-12-06).
- [x] Are connector chats searchable? → DD2 (yes; operator decision, 2026-12-06).
- [x] Do titles and agent names match in the browser or on the server? → DD1 (the browser).
- [x] Does a deleted or expired chat leave the index? → DD5 (always, in the same transaction,
  with its text erased; operator requirement, 2026-12-06).
- [x] Is the extra disk space acceptable? → Yes (operator, 2026-12-06). The index holds about
  four to five times the size of the indexed text (DD3).
- [x] What does a SQLite too old for the index do? → DD3a (no index; message-text search
  reports unavailable).
- [x] Per-flight HAT leg? → No. Flight 3 (Alignment) covers both flights (operator, 2026-12-06).

### Design Decisions

**DD1. Titles, agents, unread and sort run in the browser; only message text goes to the
server, through its own endpoint.**
- The browser already holds every chat's `title`, `agent_name`, `unread` and `reply_seq` in the
  `App.store` `'sessions'` rows (Flight 1). Title and agent matching, the Unread and Agent
  filters, A–Z and the Mark read count all come from those rows. They update on every keystroke
  with no request, and they count from the same rows as the rail badge.
- Message text comes from a new route, `GET /api/chat/search?q=<text>`, in a new router module
  `interfaces/web/chat_search_api.py`, attached in `api.py` beside `chat_read_api` (about 3
  lines). The answer is `{"available": bool, "indexing": bool, "results": [{"id": str,
  "snippet": str}]}` (DD7). The browser keeps the ids that are in its list and drops the rest.
- The path is `/api/chat/search`, not `/api/chat/sessions/search`: `GET
  /api/chat/sessions/{session_id}` (`api.py`) would capture `search` as an id.
- The list projections (`_session_summary`, `_session_to_list_payload`, `list_summaries`) and the
  store's row shape do not change, so their pins stay as they are.
- Rationale: the list is already pushed to every window; widening it with message text would
  send history the operator is not searching for. The endpoint sets no name, so
  `tests/test_api_name_rule.py` does not classify it.

**DD2. What is indexed: the operator's messages and the agents' replies, as the transcript
shows them.**
- Indexed: the user and assistant text the transcript shows, that is, the text events
  `messages_to_ui_events` (`db/codec.py`) emits for `user` messages (a string, or the `text`
  blocks of a block list; image blocks skipped) and `assistant` messages (the `content` string).
  Leg 1 checks routine prompts and `proposal_event` messages against that rule: a message the
  transcript does not show as a text bubble is not indexed.
- Not indexed: `system` and `tool` messages, `tool_calls` (names and arguments),
  `tool_result` content, `thinking`, image data, and every metadata key. Tool output is most of
  the stored bytes (the probe: user and assistant text is about 30% of the blobs) and most of the
  noise.
- Every chat in the list is indexed: web, GleepGlorp, routine and connector chats (operator
  decision, 2026-12-06). Connector chats still never count as unread (Flight 1).
- Extracted text has its whitespace runs collapsed to one space, so the index, the snippet and
  the browser all follow DD7's matching rule ("quimbleton ferry" finds "quimbleton\nferry").
  Empty text is not indexed.
- Extraction never raises: malformed `messages` JSON (REST create does not validate it) counts
  as no text.

**DD3. The index: one FTS5 row per message, trigram with folded accents, secure-delete on.**
- Migration v61 creates one plain table, on every SQLite:
  - `chat_search_docs (doc_id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL
    UNIQUE, indexed_count INTEGER NOT NULL, digest TEXT NOT NULL)`: one row per chat whose index
    rows are current. `doc_id` is this table's own key, never `chat_sessions`' implicit rowid
    (which `VACUUM` may renumber), and `AUTOINCREMENT` means a freed id is never reused, so a
    stray row can never be attributed to a different chat. A chat with no docs row is not
    searchable and is (re)indexed by its next save or by the backfill; there is no `stale` flag.
- `_chat_search.ensure_index(conn)` creates the FTS table when it is missing and SQLite is
  capable (DD3a). It runs at startup from the backfill helper (DD6), before the sweep, so a data
  directory first used on an older SQLite gets its index once a capable one opens it, at no
  `schema.py` cost:
  - `chat_search_fts USING fts5(text, tokenize='trigram remove_diacritics 1')`, a normal
    content table (its own copy of the text, for snippets; external content cannot point at a
    JSON blob). A message's rowid is `(doc_id << 20) | position`, where `position` is the
    message's index in the chat's `messages` array, so a chat's rows are one rowid range.
    Messages past position 2^20 - 1 are not indexed.
  - FTS5's own `secure-delete` option, set once at creation (`INSERT INTO
    chat_search_fts(chat_search_fts, rank) VALUES('secure-delete', 1)`; it persists in
    `chat_search_fts_config`). Without it a deleted row's trigrams stay in the index's segment
    blobs, which are live pages that `PRAGMA secure_delete=ON` (`db/connection.py`) does not
    zero (both design reviews reproduced this on 3.45.1). With it they are gone at the delete.
    After its first write the table's format is one a pre-3.42 SQLite reports as "invalid fts5
    file format", which DD4's unusable state covers.
- The tokenizer gives case- and accent-insensitive substring matching ("cafe" finds "café").
- No triggers: a dangling FTS trigger makes `ALTER TABLE … RENAME` fail on any table (the
  comment at the `kb_chunks_fts` block in `schema.py`). The repository writes the index
  explicitly (DD4, DD5).
- Size, measured on 1,000 realistic chats (flight log): about 140 MB for 30 MB of indexed text,
  roughly doubling a database like the probe's. Accepted by the operator (2026-12-06). Leg 1
  measures what `secure-delete` adds to deletes and full re-indexes.

**DD3a. The index needs SQLite 3.45 or later; below that there is no index.**
- `remove_diacritics` for trigram needs 3.45 and FTS5 `secure-delete` needs 3.42. A single rule:
  the index exists only on 3.45+. There is no plain-trigram fallback, so the delete guarantee
  (DD5) never depends on the build.
- Below 3.45 `ensure_index` creates no FTS table; saves skip the index; deletes remove only
  docs rows; `GET /api/chat/search` answers `available: false`; the panel shows "Message text
  search isn't available right now." and titles and agents still match.
- **Where SQLite comes from** (verified at planning, 2026-12-06):
  - dev venv: 3.45.1;
  - Linux package: uv's Python 3.12.12 inside `packaging/linux/build.Dockerfile`
    (python-build-standalone; the same distribution's 3.11.14 and 3.13.12 on this host ship
    3.50.4);
  - Windows (`windows-2022`) and macOS (`macos-15`) packages: setup-python's Python 3.12;
    the versions are not yet observed (the last runs' doctor artifacts have expired);
  - Concourse CI image `ghcr.io/astral-sh/uv:0.9.30-python3.12-bookworm` (`ci/tasks/test.yml`,
    `browser.yml`, `bwrap.yml`): 3.40.1, below the floor.
- **Doctor.** A new, separate gate `chat search: OK|FAIL` checks the three capabilities
  (`trigram`, `remove_diacritics 1`, `secure-delete`). It is a hard gate only in a frozen build
  (`is_frozen()`) and informational otherwise, so Concourse (3.40.1) and an older dev host still
  pass `doctor`. `_probe_fts5` is unchanged: `tests/test_doctor.py` pins its `fts5: OK` line and
  forbids `is_frozen` in it. The packaged checks fail a build whose gate fails: the gate's name is
  added to `packaging/windows/build.ps1` (`Get-DoctorNeedles` and its loop) with
  `tests/test_windows_build_recipe.py::test_build_ps1_doctor_needles_are_by_name`, and to the
  macOS `checks.sh` if it greps gates by name; the Linux scorer
  (`packaging/linux/checks/score.py::score_doctor`) already fails on any FAIL gate. Leg 1 records
  the Windows and macOS versions from a packaging run's doctor output, or the first release
  candidate's.
- **Tests.** Every unit and browser test that needs the index carries a `requires_chat_search`
  marker that skips below 3.45 (the browser test process shares the server's Python, so
  `sqlite3.sqlite_version` decides). Concourse runs the unit tier and every browser lane on each
  push to `main` (`ci/README.md`) on 3.40.1, so there they skip; the host gate (3.45.1) runs
  them. Title, agent, filter, A–Z and Mark read tests are not marked. The skip-count changes
  (unit and browser, CI only) get a note in `CLAUDE.md`. Moving the CI image to a newer Debian is
  logged as a squawk, not done in this flight.
- A data directory whose index was created by a newer SQLite and then opened by one that
  cannot open it: the index is treated as unusable for that process (DD4).

**DD4. The index is written in the same transaction as the save, and it never fails a save.**
- `ChatSessionRepository.update` and `create` (`db/repositories.py`), which every message write
  goes through (`app.py::_save_session_to_db`, `connectors/inbound.py`, the session PUT and
  create routes), call `index_chat` in `db/_chat_search.py` inside their write transaction.
- **Order and race rules.**
  - Text extraction and the digest are computed before the write lock is taken (a 12 MB blob's
    decode must not hold the lock or stall the loop longer than it already does); the stored
    digest is compared under the lock.
  - The index write comes after the chat's own `INSERT` or `UPDATE`, and only when that
    statement changed exactly one row. `update` checks existence before its transaction, so a
    delete in between leaves the `UPDATE` at 0 rows; indexing then would recreate rows for a
    deleted chat.
  - A full index first clears the doc's rowid range.
- **Append fast path.** Saves usually add messages at the end. `indexed_count` is how many
  messages were indexed and `digest` a hash of their extracted text. When the chat has a docs
  row, the new array is at least `indexed_count` long and its first `indexed_count` messages hash
  to `digest`, only the new messages are inserted. Anything else (no docs row, an edit, `/reset`,
  which saves `[system]`, a purge, a shorter array) is a full index. A cheaper fingerprint is an
  acceptable variation if it detects every non-append change.
- **Isolation.** The index write runs in a `SAVEPOINT` opened after the chat statement (a
  savepoint opened first would start the transaction itself, and its `RELEASE` would commit; both
  reviews probed this under the project's aiosqlite setup). On an error, `conn.in_transaction`
  is checked first: if the outer transaction is gone (`SQLITE_FULL`, `IOERR`, `NOMEM`, `BUSY`
  roll it back), the error is re-raised, so a save is never silently lost. Otherwise the
  savepoint is rolled back, the chat's `chat_search_docs` row is deleted (a plain table, outside
  the savepoint) and the save commits. With no docs row the chat's old rows can never surface
  (DD7's join), the sweep erases them, and the next save or the backfill re-indexes it.
- **An unusable index.** An error is classed as unusable when it is `SQLITE_CORRUPT`, "no such
  tokenizer", "invalid fts5 file format" or "no such table"; any other error is per-chat. An
  unusable index, found at startup or on an error, is turned off for the process: saves skip it
  and delete the chat's docs row (so text a `/reset` or edit cleared never comes back through a
  stale docs row when a capable SQLite returns), the backfill stops, and the route answers
  `available: false`.
- **Cost**, measured at 1,000 chats at planning (flight log): about 21 ms to fully re-index a
  typical chat, about 0.5 s for one with 1 MB of text; the append path inserts only new messages.
  Leg 1 measures again on a connection opened by `get_connection` (its PRAGMAs, including
  `secure_delete`, which the probe did not set) and records the save's added time.

**DD5. A chat that leaves the database leaves the index in the same transaction (operator
requirement, 2026-12-06).**
- Every path that deletes a chat or clears its messages removes that chat's index rows (its
  `chat_search_fts` rowid range and its `chat_search_docs` row) in the same transaction, before
  the chat statement (while the selecting condition still matches, as these methods already
  clear `gleepglorp_proposals` and `gleepglorp_fills` first), through one helper,
  `forget_chats(conn, where_sql, params)`. A per-chat failure to clear the index fails the delete,
  so nothing is half-done. An unusable-class error (DD4) while the transaction is still open
  turns the index off, deletes the docs rows and lets the delete commit; it is re-raised only if
  the transaction ended or the plain docs-row delete fails. The paths:
  - `ChatSessionRepository.delete` (`DELETE /api/chat/sessions/{id}` and the WS delete);
  - `ChatSessionRepository.delete_all_for_agent`;
  - `ChatSessionRepository.delete_older_than`, which the retention sweep
    (`retention.py::run_purge_sweep`) calls for every agent and for GleepGlorp. It clears the
    index by the same condition inside its transaction (the helper's `where_sql` is the chat
    statement's own condition), not by ids captured before it;
  - `SQLiteAgentStore.delete` (`repositories.py`, deletes the agent's chats directly);
  - `ChatSessionRepository.purge_messages` (`messages='[]'`; `POST
    /api/chat/sessions/{id}/purge`);
  - `/reset`, through `update` (DD4).
- When the index is unusable (DD4), the delete proceeds and removes only the plain
  `chat_search_docs` rows; with `AUTOINCREMENT` the leftover FTS rows can never match another
  chat, and the startup sweep removes them the next time a usable SQLite opens the database.
- **Text is erased, not unlinked:** FTS5 `secure-delete` (DD3) removes the trigrams at the
  delete, and `PRAGMA secure_delete=ON` zeroes freed pages. FTS5 prefix-compresses terms in its
  segments, so a raw byte search is not a sound check (cycle-2 review probe). The checks are:
  - logical, on every delete-path test: no row in `fts5vocab(main, chat_search_fts, instance)`
    within the doc's rowid range (and none at all for a word that appears nowhere else), no
    `chat_search_fts_content` row containing the chat's word, and `chat_search_fts_config` holds
    `secure-delete` = 1;
  - physical, one controlled unit test: a word whose trigrams share no first letter with any
    other term in the corpus (so compression cannot hide them) is present in the
    `chat_search_fts_data` bytes before the delete and absent after, with a control run on a
    table without `secure-delete` that keeps them.
- **Guard test.** A unit test scans `the_one/` for every SQL statement that removes or rewrites
  `chat_sessions` rows or their `messages` (`DELETE FROM`, an `UPDATE` with `messages\s*=`
  anywhere in its `SET` list, `INSERT OR REPLACE` / `REPLACE INTO`, `ON CONFLICT … DO UPDATE`
  setting `messages`, `DROP TABLE chat_sessions`) and fails unless each is in a function on a
  short list whose tests prove the index is cleared. The pre-v61 migration deletes (`schema.py`'s v53 and v57 blocks, and the
  table rebuilds in the v48/v49 helpers) are listed as pre-index. A new path fails until it
  clears the index and joins the list.
- **A test per path:** index a chat, run the path, then assert the logical erasure checks above
  and no result from `_chat_search.search` (the query function, which lands in Leg 1; Leg 2 adds
  the route assertion to the same tests).
- **Startup sweep, the safety net.** Before the backfill (DD6), the server deletes
  `chat_search_docs` rows whose `session_id` is not in `chat_sessions` and FTS rows whose
  `rowid >> 20` has no `chat_search_docs` row. No `optimize`: with `secure-delete` it adds
  nothing, and it would rewrite the whole index under the write lock.
- **The query joins FTS rows to `chat_search_docs` and then to `chat_sessions`,** so a row
  without a current docs row, or for a chat that no longer exists, never surfaces in a search.
- `SECURITY-MODEL.md`'s statement that deleted chat content is scrubbed from the database files
  is extended to the search index, with the same scope as today: only the agent-delete route runs
  `wal_checkpoint(TRUNCATE)`, so after a single-chat delete or the retention sweep the
  pre-delete index pages can remain in the `-wal` file until the next checkpoint, as the chat
  blob's already do.

**DD6. After the upgrade, the index is built in the background.**
- v61 creates empty tables, so upgrading is instant. A background task, started and stopped
  through a helper module (as `start_periodic_sweep` is) so `app.py` gains only the two guarded
  calls, first runs `ensure_index` (DD3) and the startup sweep (DD5), then indexes every chat
  with no `chat_search_docs` row, newest first.
- Batches are sized by text bytes, not chat count, each its own short write transaction, so one
  huge chat never holds the write lock for long and a turn's save waits at most one batch. Text
  is extracted outside the lock (DD4); under the lock each chat is re-checked by a cheap
  fingerprint (it still exists with the same `updated_at` and `length(messages)`, and still has
  no docs row), and skipped if it changed, so a chat deleted or saved meanwhile is never indexed
  from stale text. A chat saved during the backfill is indexed by its save (DD4).
- The route's `indexing` is true while the backfill has chats left; the panel then says results
  may be incomplete (DD10). A backfill cut short by a quit resumes at the next start.

**DD7. What a search matches, and what it returns.**
- The query is trimmed and its inner whitespace collapsed, then matched as one phrase: a
  case-insensitive substring anywhere in a title, an agent name, or one message's text, with
  accents folded. The browser applies the same folding to titles and agent names (Unicode NFD,
  combining marks removed, lower case).
- Message text is searched from 3 characters on; a shorter query matches titles and agent names
  only. A trigram index cannot answer a 1- or 2-character query (it falls back to a scan), and a
  2-character query matched 96% of chats in the probe.
- The server quotes the query as an FTS5 phrase (`"…"`, inner `"` doubled), so nothing the
  operator types is FTS5 syntax. A query over 200 characters is a 422.
- **Results.** One entry per chat, from the chat's newest matching message (its highest
  position). The snippet is plain text, one line, at most 120 characters, containing the match,
  with "…" where it was cut; no markup, shown as text. Results are ordered by the chat's
  `updated_at`, newest first, and capped at 5,000 chats (the read route's cap).
- The browser shows the snippet only on a chat its title and agent did not already match (the
  approved mockup).

**DD8. The one-second target, measured.**
- Planning measured the options on 1,000 realistic chats (99 MB of history; flight log): the
  trigram index answered every query shape in 65 ms or less at p95 on a heavily loaded host. The
  whole-history scan reached 293 ms, could not find accented words (the codec stores them as
  `\u` escapes), and matched tool output and JSON keys.
- Leg 2 adds a server timing test that builds the same 1,000-chat shape through the real codec
  and repository on a `get_connection` connection and asserts `GET /api/chat/search` p95 under
  300 ms over the probe's query set, warm. It runs in the unit tier if it takes under 10 s;
  otherwise it is a marked test the leg runs and records.
- Leg 2 also measures `mark_read` for 1,000 chats (the Flight 1 debrief's carry-forward: it
  holds the global write lock for the whole batch) and records it.
- Leg 4 adds a browser test on 1,000 chats: from the last keystroke to the message-text results
  shown, under one second, including the debounce.

**DD9. The controls: `App.ui` extensions and new icons.**
- **`App.ui.button`:** a `pressed` option (`aria-pressed`) with `App.ui.button.setPressed(btn,
  on)`, and `App.ui.button.setLabel(btn, text)` for the Unread count and the Mark read label.
  When the button has an `aria-label`, `setLabel` updates it too, keeping the visible text inside
  the accessible name (label-in-name).
- **`App.ui.menu`:** `multi: true` makes items `menuitemcheckbox` with `aria-checked`;
  activating one toggles it and keeps the menu open; Escape closes it and returns focus to the
  trigger; a click outside closes it without moving focus (the existing `close(false)`, so a
  click into the search field keeps focus there). A `setItems(items)` controller method updates
  the items by a per-item `value` key: labels, counts and checked states change in place, new
  items are added and gone ones removed, and focus stays on the same key (falling back to the
  first item). A `'sessions'` push can arrive while the menu is open during a streaming reply;
  rebuilding the nodes would drop focus to `body` and leave the open menu with no keyboard way
  out. The trigger can show a count (the mockup's pill). Single-select menus are unchanged.
- **`App.ui.disclosure`:** the panel's header shows the note at the right ("3 of 12 shown ·
  A–Z"), which the plain variant rejects today; the leg extends it or uses the bordered variant
  within the mockup's look.
- **`App.ui.listPane`** (720 lines; `js/ui/` has no line limit):
  - a second block slot under the New chat button, for the panel;
  - an item `snippet` (item data, since every `'sessions'` push rebuilds rows through
    `setItems`) drawn as a line between the title and the agent in rowStyle `chats`, with an
    in-place patch like `patchActivity`; the snippet is the row's accessible description, not
    part of its name;
  - an external view predicate applied by `applyView()`'s single pass (toggling `hidden`), with
    the existing polite status announcing the result count when it changes;
  - an empty state with an action button and text that does not depend on the built-in filter
    ("No chats match." / "Clear search and filters").
  A–Z changes grouping, so it rebuilds through `setItems`.
- **Icons** in `icons.js`: A–Z sort, double check (Mark read), and the agent (bot) icon if the
  rail's is not already in the set.
- The search field is `App.ui.clearableInput` (Escape clears it); "Include message text" is
  `App.ui.toggle`.
- Each extension gets its inventory row in `docs/ui-control-inventory.md`, test ids in
  `docs/ui-testid-registry.md`, and contract tests. `js/ui/` stays ES5
  (`tests/test_ui_library_source.py`).
- The icon bar is a `group` labelled "Filter and sort" with every control in the Tab order, not
  a `toolbar`: the toolbar role promises arrow-key roving the bar does not need.

**DD10. How the panel behaves.**
- **Reset per visit.** The Chats instance is never destroyed (`instance.js`), and
  `App.router.onCommit` fires for routes inside Chats too, passing only the new destination id
  (`router.js`). The list's `onCommit` handler tracks the previous destination itself (as
  `gleepglorp-drawer/shell.js` does with `onChats`), starting at `chats` because it subscribes
  during the Chats mount, after the arrival commit. It resets when a commit to `chats` follows
  one to another destination; the first mount starts reset. The reset collapses
  the panel and clears the search, turns "Include message text" on, and turns Unread, Agent and
  A–Z off. Opening a chat inside Chats changes nothing.
- **Search.** Title and agent matches show at once. Message hits are requested after the
  operator pauses typing (about 150 ms) and added when they arrive; a response for an older
  query is dropped. A failed request, or `available: false`, keeps the title and agent matches
  and shows "Message text search isn't available right now." While `indexing` is true it shows
  "Still indexing older chats. Some results may be missing."
- **Unread** shows the unread count from the `'sessions'` rows; pressed, only unread chats show.
- **Agent** lists "All agents" first, checked when no agent is chosen (choosing it clears the
  choice), then each agent in the list alphabetically with its chat count ("Unknown agent" for
  a chat with none). Choosing agents shows only their chats; the trigger shows how many are
  chosen, and its name says which ("Filter by agent: Search Probe", or "Filter by agent: all
  agents", as in the mockup). An agent whose chats are all gone leaves the choice.
- **A–Z** lists the chats by title in one group with no recency headings.
- The pending "New chat" row is exempt from search and filters and stays first.
- These combine with search and with each other.
- **Header note** while collapsed: "N of M shown" when search, Unread or Agent narrows the list,
  with "· A–Z" appended when A–Z is on; "All chats · A–Z" when only A–Z is on; no note otherwise.
- The working ring, the unread dot and the open-chat highlight are unchanged.

**DD11. Mark read acts on the chats shown.**
- With no search and no filter it reads "Mark all read"; otherwise "Mark N read", where N is
  the number of shown rows with `unread`. It is disabled when N is 0. A–Z alone is not a filter.
- Activating it sends the shown unread rows' `{id, reply_seq}` pairs to `POST
  /api/chat/sessions/read` (`chat_read_api.py`), in chunks of 5,000. Its clamp keeps a reply
  that finished after the click unread. The dots, the Unread count and the rail update from the
  push that follows; nothing is cleared locally. The button is disabled while the request runs;
  a failure shows the project's standard error notice.

**DD12. Modules and sizes.**
- New modules: `db/_chat_search.py` (the v61 tables, extraction, `index_chat`, the forget
  helpers, the sweep, the backfill batch, the query); a backfill task helper beside the other
  lifespan task helpers; `interfaces/web/chat_search_api.py`;
  `static/js/areas/chat/chats-filter.js` (the panel, matching, the server request, Mark read),
  keeping `chats-list.js` (237 lines) small.
- At their ceilings, each raised by exactly the lines added, with the one-line reason the size
  test requires naming this flight (or room made first): `db/schema.py` (3467; the v61 call, at
  most 8 lines), `interfaces/web/app.py` (4057; two guarded lifespan calls) and `diagnostics.py`
  (1364; the capability probe).
- `db/repositories.py` (67 lines of headroom) gains one call per write and delete path;
  `interfaces/web/api.py` (11 lines) gains the router attachment.
- `CURRENT_VERSION` becomes 61; every `== 60` pin moves (the leg greps for the full set). Test
  databases come from the session template (`tests/_schema_template.py`), which picks up v61.

**DD13. Tests and lanes.**
- Unit: v61 on an existing database (the docs table, chats untouched); `ensure_index` creating
  the FTS table on a capable SQLite and not below 3.45, and creating it later on a data
  directory first opened below 3.45; extraction (DD2, including malformed JSON and whitespace);
  the append path and every full-index trigger; the race rules (0-row update, changed during
  backfill, doc range cleared); savepoint isolation, the docs-row delete on failure and the
  re-raise when the outer transaction is gone; the error classification and the unusable state
  on saves and on deletes; every delete path, the logical and physical erasure checks and the
  guard test (DD5); the sweep; the backfill; the query rules and snippet; the route's shape,
  `available`, the 422 and the credential gate; the timings (DD8). Index tests carry
  `requires_chat_search` (DD3a) and call `ensure_index` on their template database (the session
  template is built by `ensure_schema`, which does not create the FTS table).
- Browser tests are `tests/browser/test_flow_chats_list_*.py` and join the `chats-list` lane
  without an edit (Flight 1 DD11). Control contract tests join `contracts-controls` or
  `contracts-overlay` by their names (`test_ui_*`); the smallest-window check joins `layout`
  (`test_flow_narrow_*.py`). Every lane that asserts on the Chats list, the menu, the button or
  the list pane is in the gate (squawk 0334); the leg greps for them.
- Seeding 1,000 chats for the browser timing test writes the chats with sqlite3 before the
  server starts (as `seeders.py`'s direct writers do), then waits for `indexing: false`; that is
  fast and also exercises the backfill. Small seeds use REST with one reused client.
- The `chats-list` budget is re-timed at this flight's quiet-host gate (squawk 0470).

**DD14. Behavior test apparatus: Playwright Chromium on a scratch instance, the purge-sweep
seam for expiry, and the scratch database read directly.**
- Spec `tests/behavior/chats-search-filter.md`. Act: headless Chromium over CDP with real input,
  at 1440x900 and at the smallest window (624x321), against a scratch instance on port 8490 or
  higher with a scratch data directory under `$HOME` and `THE_ONE_DEV_MODE=true`. Chats are
  seeded over REST (`POST /api/chat/sessions`; `messages` is a JSON-encoded string in the
  codec's format, stored as sent). Two chats become unread through real delayed mock replies, as
  in `chats-unread-lasts`.
- Expiry: a chat whose `updated_at` is 60 days old (past the default 30-day agent retention,
  `agent/config.py`) is removed by `POST /api/_test/purge-sweep` (needs
  `THE_ONE_PURGE_SWEEP_TEST_ENDPOINT=1`; it runs the real `run_purge_sweep` and reports a
  `deleted` count).
- Observe: the rows, the snippet line, the panel header and the controls' names and states in
  the browser; `GET /api/chat/search` and `GET /api/chat/sessions` with the bearer credential;
  and, for the operator's requirement, a read-only connection from the repo venv's Python
  (`sqlite3.connect('file:<db>?mode=ro', uri=True)`, with FTS5) to the scratch database: the
  chat's `chat_search_docs` row, its FTS rowid range, and the shadow tables. The `sqlite3` CLI on
  this host is the Android SDK's, without FTS5, so it is not used.
- Premise audit (design review, 2026-12-06): REST create stores `messages` unvalidated; the
  purge-sweep seam runs the real sweep; the startup purge catch-up runs before seeding, so the
  old chat survives until the seam is called; WAL allows the concurrent read-only reader.

### Citation Audit

Verified against `main` at `af60ecfa` (2026-12-06); rows marked † were corrected after the
first Architect review.

| Citation | Status |
|---|---|
| `static/js/areas/chat/chats-list.js` — `App.ui.listPane` (`rowStyle:'chats'`, `block`: New chat), no `filter`; `GROUPS`/`bucketOf`; 237 lines | verified |
| `static/js/areas/chat/instance.js` — the Chats instance is never destroyed † | verified |
| `static/js/ui/list-pane.js` — `applyView()` one pass toggling `hidden`; `setItems` rebuilds every row; `setQuery` is a no-op without `filter`; one `block` slot; 720 lines † | verified |
| `static/js/ui/menu.js` — `menuitem`/`menuitemradio` only; every activation closes the menu; items fixed at creation † | verified |
| `static/js/ui/button.js` — `App.ui.button` options; `setIcon`; no `pressed` | verified |
| `static/js/ui/disclosure.js` — the plain variant rejects `meta`, `actions`, `chevron` | verified |
| `static/js/ui/field.js::clearableInput`; `static/js/ui/choice.js::toggle` | verified |
| `static/js/icons.js` — no sort, double-check or filter icon | verified |
| `static/js/app.js` — rail count from `unread === true` rows of `'sessions'` | verified |
| `the_one/interfaces/web/api.py` — `GET /chat/sessions/{session_id}`; create route validates `ChatSession` (`messages: str`); `trigger_purge_sweep` behind `THE_ONE_PURGE_SWEEP_TEST_ENDPOINT`; `chat_read_api` attached near the end † | verified |
| `the_one/interfaces/web/chat_read_api.py` — `POST /api/chat/sessions/read`, 5,000-entry cap, `{"marked": n}` | verified |
| `the_one/db/repositories.py` — `ChatSessionRepository.create`/`update` (existence check before its transaction)/`delete`/`delete_all_for_agent`/`delete_older_than`/`purge_messages`; `SQLiteAgentStore.delete` deletes `chat_sessions` by agent † | verified |
| `the_one/db/schema.py` — `CURRENT_VERSION = 60`; `kb_chunks_fts` comment against FTS triggers; pre-v61 chat deletes in the v53 and v57 blocks; no FK cascade onto `chat_sessions` † | verified |
| `the_one/db/connection.py` — `PRAGMA secure_delete=ON` | verified |
| `the_one/db/codec.py` — `encode_messages` uses `json.dumps` (`\u` escapes); `messages_to_ui_events` emits user and assistant text | verified |
| `the_one/retention.py::run_purge_sweep` — `delete_older_than` per agent and for GleepGlorp; `agent/config.py` retention default 30 days | verified |
| `the_one/diagnostics.py::_probe_fts5` — probes `porter unicode61` only; module at its 1364 ceiling † | verified |
| `the_one/gleepglorp/guide_tool.py` — the `get_app_guide` description lists the topics (a new topic is platform prompt text) † | verified |
| `tests/test_python_module_size.py` — `schema.py` 3467/3467, `app.py` 4057/4057, `repositories.py` 4103/4170, `api.py` 5029/5040, `diagnostics.py` 1364/1364 † | verified |
| `tests/browser/seeders.py` — `seed_session`, `seed_mock_agents` (one reused client), direct sqlite3 writers | verified |
| `scripts/run-tests.sh` — `chats_list_pat=('test_flow_chats_list_*.py')`, budget 300 provisional; `layout_pat=('test_flow_narrow_*')` | verified |
| `packaging/linux/build.Dockerfile` — uv's Python 3.12.12 † | verified |
| `ci/tasks/{test,browser,bwrap}.yml` — `ghcr.io/astral-sh/uv:0.9.30-python3.12-bookworm` (SQLite 3.40.1) † | verified |
| `SECURITY-MODEL.md` — deleted chat content is scrubbed from the database files; only the agent-delete route runs `wal_checkpoint(TRUNCATE)` † | verified |
| `tests/test_doctor.py` — pins `fts5: OK` and forbids `is_frozen` in `_probe_fts5` ‡ | verified |
| `packaging/windows/build.ps1::Get-DoctorNeedles`; `tests/test_windows_build_recipe.py::test_build_ps1_doctor_needles_are_by_name`; `packaging/linux/checks/score.py::score_doctor` fails on any FAIL gate ‡ | verified |
| `static/js/router.js` — `onCommit` passes only the new destination id; `gleepglorp-drawer/shell.js` tracks its previous destination itself ‡ | verified |
| `ci/README.md` — Concourse runs every browser lane on each push to `main` ‡ | verified |
| `the_one/db/_write_lock.py` — `isolation_level=""`, no explicit `BEGIN`; a savepoint opened first starts and, on `RELEASE`, commits the transaction (probed) ‡ | verified |

‡ added after the second Architect review.
| `the_one/gleepglorp/guide/overview.md` — the Chats section; 593 of 600 words | verified |

### Prerequisites

- [x] Mission 38 Flight 1 merged (#415, `af60ecfa`): `unread`, `reply_seq` and the read route
  exist.
- [x] Approved mockup recorded: <https://claude.ai/artifact/BRJ683KE1Jg7sD11sg7b5P> (Main
  board, interactive; its "Decisions" note).
- [x] The operator's answers (2026-12-06): an index is acceptable; deletions must leave it;
  message text means messages and replies; connector chats are searchable; no per-flight HAT.
- [x] The search approach measured on 1,000 chats at planning (flight log).
- [x] Dev and Linux-package SQLite at or above 3.45; CI's 3.40.1 handled by DD3a.
- [ ] Windows and macOS package SQLite versions recorded (DD3a), re-checked at Leg 1.
- [ ] Behavior-test apparatus probed at the leg that runs it: Playwright Chromium under
  `THE_ONE_TEST_NETNS=1`, a free port 8490+ (`ss -ltn` first), the purge-sweep seam, the venv
  Python's read-only FTS5 connection.

### Pre-Flight Checklist

- [x] All open questions resolved
- [x] Design decisions documented
- [x] Citation Audit complete — every code-asserting design decision verified
- [ ] Prerequisites verified
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach

1. **Index core** (Leg 1, server): v61 and `db/_chat_search.py`; `ensure_index`; indexing on
   save with the order and race rules, the append path and the savepoint; every delete and clear
   path clears the index, with the erasure checks and the guard test; the query function; the
   3.45 floor and the doctor gate; `SECURITY-MODEL.md`; the packaged SQLite versions.
2. **Search and backfill** (Leg 2, server): the startup sweep and the background backfill; `GET
   /api/chat/search`; the timing tests and the `mark_read` measurement.
3. **Controls** (Leg 3, `App.ui`): DD9's extensions with inventory rows and contract tests in
   both themes. It depends on nothing in Legs 1 and 2 and may run before them.
4. **The panel** (Leg 4, Chats): `chats-filter.js`; DD10 and DD11; the app guide; browser tests
   including the 1,000-chat timing and the smallest window; the behavior spec finalized.
5. **Prove it**: the behavior test at landing, then the flight debrief in the same PR.

### Checkpoints

- [ ] Leg 1 landed: every delete and clear path leaves no index row and no indexed text (the
  logical and physical erasure checks); the guard test passes; a save never fails on an index error.
- [ ] Leg 2 landed: the backfill indexes an upgraded database; search p95 under 300 ms at 1,000
  chats; `mark_read` at 1,000 recorded.
- [ ] Leg 3 landed: each extended control passes its contract tests in both themes; existing
  menu, button and list-pane consumers unchanged.
- [ ] Leg 4 landed: the panel matches the approved mockup; message hits within one second on
  1,000 chats; Mark read clears only the shown chats.
- [ ] Behavior test `chats-search-filter` passes.

### Adaptation Criteria

**Divert if**:
- Indexing on save adds more than about 50 ms at p95 to a typical turn's save, or makes turns
  wait on the write lock.
- `secure-delete` makes deleting a large chat or an agent's chats take seconds.
- A packaged build's SQLite is below 3.45.
- Rebuilding 1,000 rows on each `'sessions'` push makes the list visibly lag while a reply
  streams.

**Acceptable variations**:
- A cheaper append fingerprint than the digest, if every non-append change still re-indexes.
- A smaller FTS5 layout, if DD8's timings, DD7's matching and DD5's erasure hold.
- Exact module, function and test-id names, if the agents.md entries and the behavior spec match
  what ships.
- The disclosure extension's form (DD9), within the mockup's look.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [x] `index-core` - v61 (the `AUTOINCREMENT` docs table) and `db/_chat_search.py`:
  `ensure_index` (3.45 floor, `secure-delete`); index on save (extraction before the lock, after
  the chat statement, only on one changed row, append path, savepoint, docs-row delete on
  failure, re-raise); `forget_chats` on every delete and clear path, before the chat statement;
  the error classification and unusable state; the query function `search` (DD7's matching,
  snippet, ordering, joins); the erasure checks and the guard test; the `chat search` doctor
  gate and the packaging needles; `requires_chat_search` (unit and browser); the packaged SQLite
  versions; `SECURITY-MODEL.md` and `agents.md` (the index contract and its delete rule).
- [x] `search-route` - `ensure_index`, the startup sweep and the byte-sized background backfill
  in a helper module (two guarded lifespan calls); `GET /api/chat/search` (`available`,
  `indexing`, the 422) over Leg 1's `search`, with route assertions added to Leg 1's delete-path
  tests; the 1,000-chat timing test and the `mark_read`
  measurement; `agents.md` (the route).
- [x] `list-controls` - `App.ui.button` `pressed`/`setPressed`/`setLabel`; `App.ui.menu`
  `multi` and `setItems`; the disclosure header note; `App.ui.listPane`'s second block, snippet
  line and patch, external predicate with its announcement, and empty-state action; the new
  icons; inventory rows, test-id registry, contract tests in both themes.
- [x] `search-panel` - `chats-filter.js` and the Chats list wiring (DD10, DD11); the app guide
  (one or two sentences in `overview.md`'s Chats section with an equal trim; no new topic, which
  would be platform prompt text); browser tests in `chats-list` (search, filters, A–Z, header
  note, reset, Mark read, the 1,000-chat timing) and `layout` (the smallest window); the
  behavior spec finalized to `ready`.
- [x] `erasure-cost` - the erasure cost of the index (see the leg file).

No HAT leg: the mission's Flight 3 (Alignment) walks both flights with the operator.

---

## Post-Flight

### Completion Checklist

- [ ] All legs completed
- [ ] Code merged
- [ ] Tests passing: the unit tier, and the `chats-list`, `chats`, `contracts-controls`,
  `contracts-overlay`, `layout` and `shared` lanes, plus every other lane that asserts on the
  Chats list, the menu, the button or the list pane (squawk 0334)
- [ ] Documentation updated (`the_one/agents.md`: the search route, the index contract and its
  delete rule, the new control options; `SECURITY-MODEL.md`; `docs/ui-control-inventory.md`;
  `docs/ui-testid-registry.md`; the app guide; the expected skip count note in `CLAUDE.md`)
- [x] Squawk logged: move the Concourse CI image to a SQLite 3.45+ base (DD3a) → squawk 0472
- [ ] Flight debrief included in the flight's PR before merge

### Verification

- `tests/behavior/chats-search-filter.md` passes on a scratch instance: titles, agents and
  message text match; the matching line shows; the switch turns message text off; accents fold;
  tool output is not found; Unread, Agent and A–Z combine; the collapsed header says what is
  narrowed; Mark N read clears only the shown chats; everything resets on a new visit; a deleted
  chat and an expired chat leave the index with no text left in it; the panel fits the smallest
  window.
- Unit tests: DD13's list, including every delete path, the erased-text check and the guard
  test.
- The 1,000-chat timings and the `mark_read` measurement (DD8), recorded in the flight log.
