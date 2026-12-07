# Mission: Chats You Can Keep Up With

**Status**: completed

## Outcome

The operator can always tell which chats have a reply they haven't read, and can
find any chat quickly.

- **Unread that lasts.** A chat that gets a reply while the operator is looking
  elsewhere shows a dot in the Chats list. The dot stays until the operator reads
  the chat, through a page reload, a server restart and an app restart, and every
  open window agrees. The Chats item on the rail shows how many chats are unread,
  on every page.
- **Search and filter.** A "Search and filter" panel at the top of the Chats list
  (collapsed by default) searches chat titles, agent names and message text. It
  narrows the list to unread chats or to chosen agents, sorts by title, and marks
  the chats shown as read in one click.

The approved mockup is the design reference for both:
<https://claude.ai/artifact/BRJ683KE1Jg7sD11sg7b5P> (approved by the operator on
2026-12-05; its "Decisions" note lists the choices below).

## Context

The operator reported (2026-12-05) that the Chats list's new-reply dots vanish on
every restart, that nothing outside the list says a reply is waiting, and that a
long history has no way to find a chat. This started as a sortie and was escalated
at qualification: it is two dependent outcomes (the Unread filter and Mark read
need lasting read state) with two independent clusters of design decisions
(lasting read state, and searching message text).

Facts about the codebase that shape the design. They come from a survey at
`aefe859a`; each flight design re-verifies them.

- **Unread is not stored anywhere.** The server's only record of a finished turn
  is `turn_seq` (`the_one/sessions/_locks.py`): an in-memory counter tagged with a
  random per-process boot id, bumped in `track_turn`'s `finally` when `turn.ran`.
  The browser keeps its "seen" counts per tab
  (`static/js/areas/chat/chat-activity.js`), re-baselines silently on every page
  load and on a changed boot id, and saves nothing.
- **No durable "a reply finished" time exists.** `chat_sessions.updated_at` is
  the nearest, but it also moves on renames, `/reset`, purge and a connector's
  inbound message at turn start (`ChatSessionRepository.update`,
  `update_last_inbound`, `purge_messages` in `the_one/db/repositories.py`).
- **Every chat is one `chat_sessions` row.** Web, GleepGlorp (`agent_name =
  'GleepGlorp'`), routine and connector chats share the table and the list. A
  connector chat has a non-null `platform`; a web chat has `platform` null.
- **Messages are a JSON blob.** A chat's whole history is the
  `chat_sessions.messages` JSON array (`the_one/db/codec.py`), not rows. There is
  no search over chats today; the only FTS5 table is `kb_chunks_fts` (knowledge
  bases).
- **The list reaches the browser three ways, each with a pinned shape.** REST
  `GET /api/chat/sessions` (`_session_summary`, `interfaces/web/api.py`), the WS
  `session_list` reply and the `sessions_changed` push
  (`_session_to_list_payload`, `interfaces/web/app.py`, pinned to exactly 13 keys
  by `tests/test_web_list_sessions_projection.py`). The client store maps rows
  through `toSessionSummary` (`areas/chat/instance-render.js`).
- **The controls need extending.** `App.ui.rail` has no badge option;
  `App.ui.menu` has single-check `menuitemradio` but no multi-select;
  `App.ui.listPane` takes one `block` node and only a client-side filter.
- **Two touched modules are at their size ceilings.** `db/schema.py` (3778 of
  3778, schema at v59) and `interfaces/web/app.py` (4171 of 4171)
  (`tests/test_python_module_size.py`). The sortie 24 debrief asked that the next
  schema flight start by splitting or trimming. `tests/test_gleepglorp_fill_store.py`
  pins `CURRENT_VERSION == 59`.
- **One hook sees every finished turn.** `track_turn`'s `finally`
  (`sessions/_locks.py`) runs for web, GleepGlorp, routine and proposal turns
  (through `_locked_message_processing`, `interfaces/web/app.py`) and for connector
  turns (`connectors/inbound.py`). A turn that errors or is cancelled before
  `turn.ran` is set does not count today.
- **Routine runs each start a new chat** (`routines/runner.py`,
  `create_web_session`), so a frequent routine adds a new unread chat per run.
- **Retention keys off `updated_at`** (`the_one/retention.py`), so marking a chat
  read must not bump it. `ChatSessionRepository.update` rewrites title, messages
  and `updated_at` only; read state needs its own narrow write, as
  `update_last_inbound` is, and that write must notify `sessions_changed` so other
  windows update.
- **Read state in a column dies with its row,** so the agent-delete cascade and
  the retention purge need no extra cleanup.
- **FTS5 is available in every build,** including the packaged ones (the
  `the-one doctor` FTS5 probe, `the_one/diagnostics.py`). External-content FTS
  (the `kb_chunks_fts` pattern) does not fit a JSON blob that is rewritten whole
  on every save.

## Success Criteria

- [x] **A new reply stays unread until the operator reads it.**
  - A web chat that finishes a reply while the operator is not viewing it shows
    as unread in the Chats list.
  - It is still unread after a page reload, a server restart and an app restart.
    "Unread" lasts until the operator has the chat on screen. Chats opens the newest chat when
    the operator arrives with nothing open (the app starts on Chats), and that counts as reading
    it (operator decision, 2026-12-05).
  - A chat the operator is viewing when its reply finishes does not become unread.
  - A turn that ends in an error marks its chat unread; a turn the operator
    cancels does not (operator decision, 2026-12-05).
  - The "working" indicator for a running turn is unchanged.
  - *(Behavior-test-backed: a reply lands, then the server restarts.)*
- [x] **Reading a chat clears it everywhere.**
  - Opening a chat in Chats, or reading it in the GleepGlorp drawer, marks it read.
  - Every open window shows the change without a reload.
  - *(Behavior-test-backed: two windows.)*
- [x] **Only web chats count.** Replies in GleepGlorp chats and routine runs mark
  their chat unread. Connector chats (Discord, Telegram, Slack) never show as
  unread and never count. Each routine run is its own chat, so a frequent routine
  raises the count by one per run; the operator accepts that (2026-12-05).
- [x] **The Chats rail item shows the unread count.**
  - It shows the number of unread chats (not messages) on every destination,
    Chats included.
  - It is hidden at 0 and shows "99+" above 99.
  - Screen readers hear it as part of the item's name, e.g. "Chats, 4 unread".
- [x] **Upgrading starts clean.** After upgrading, every existing chat starts read.
- [x] **The operator can find a chat by what was said in it.**
  - The search box matches chat titles and agent names. With "Include message
    text" on (the default), it also matches the text of the chat's messages.
  - The list updates as the operator types, with results within one second on a
    history of 1,000 chats (operator target, 2026-12-05).
  - A chat found only by its message text shows the matching line.
- [x] **The operator can narrow and sort the list.**
  - **Unread** (showing the unread count) narrows the list to unread chats.
  - **Agent** narrows it to one or more chosen agents.
  - **A–Z** lists the chats by title instead of in recency groups.
  - These combine with search.
  - The panel is collapsed when the operator arrives. When collapsed while
    anything narrows or re-sorts the list, its header says so ("3 of 12 shown ·
    A–Z").
  - Search, filters and sort reset on each visit.
- [x] **Mark read acts on what is shown.**
  - With nothing set it reads "Mark all read" and marks every unread chat read.
  - With a search or filter on it reads "Mark N read" and marks only the unread
    chats shown.
  - It is disabled when nothing shown is unread.
- [x] **Every new control works by keyboard and screen reader.** The panel, the
  icon bar, the agent menu and the rail count.
- [x] **Every new control meets the project's contrast gates in both themes.**
- [x] **Everything fits the smallest supported window** as well as desktop widths,
  with no wrapping or crowding in the panel header, the icon bar or the rail item.

## Stakeholders

- **The operator** (the app's single user): wants to know at a glance where
  replies are waiting and to find an old conversation without scrolling.
- **Future flights touching chats**: inherit the read-state contract and the
  list's new shape.

## Constraints

- **No notifications.** No browser or OS notifications of any kind, no unread
  count in the tab title and no tray or taskbar badge (operator decision,
  2026-12-05).
- **Out of scope:** "Mark as unread" (parked by the operator), and remembering
  search, filters or sort across visits.
- **Size ceilings:** `db/schema.py` and `interfaces/web/app.py` are at their
  ceilings. Make room by splitting or trimming, or raise a ceiling with a one-line
  reason as `tests/test_python_module_size.py` requires.
- **Pinned shapes change deliberately.** The list projections, the store's
  summary key set and the WS protocol table in `the_one/agents.md` are updated in
  the same flight as the code.
- **The UI follows the project's conventions:** controls are `App.ui` factories
  with inventory rows and contract tests; the app guide (`the_one/gleepglorp/guide/`)
  is updated with the change.
- **Safety rules hold:** never test against the operator's instance (8484, 8485,
  or the default data directory).

## Environment Requirements

- Host-native dev (`make up` / a scratch instance on port 8490 or higher with a
  scratch data directory under `$HOME`).
- Browser lanes through `scripts/run-tests.sh` with `THE_ONE_TEST_NETNS=1` (WSL2).
  The `layout` and contracts lanes run with `THE_ONE_REQUIRE_WEBKIT=1`.
- SQLite with FTS5 and JSON1, as the app already requires.

## Open Questions

- What durable record defines "unread": a per-chat count of finished replies
  against a read marker, timestamps, or another shape? (Flight 1)
- Exactly when the open chat counts as read, and who is "viewing" when a reply
  lands: any window with the chat open, or only a visible one? The GleepGlorp
  drawer is a docked pane, not a route, so it needs its own viewing signal.
  (Flight 1)
- How a read reaches the server and every window: a WS action, a REST call, or
  both; and how a window that reconnects after a gap catches up. (Flight 1)
- Whether a cleared chat (`/reset`, purge) also clears unread. (Flight 1; the
  expected answer is yes.)
- Whether search results come from a separate endpoint or from the list
  projections (which would widen their pinned shapes). (Flight 2)
- How message text is searched: a full-text index kept up to date on save, or a
  scan of the stored history. What counts as "message text" (user and assistant
  text only, or tool output too)? Which approach meets the one-second target on
  1,000 chats, measured rather than assumed? (Flight 2)
- Whether search runs only on the server, or titles and agent names match
  instantly in the browser while message text comes from the server. (Flight 2)

## Known Issues

*(none yet)*

## Flights

> **Note:** These are tentative suggestions, not commitments. Flights are planned
> and created one at a time as work progresses. This list will evolve based on
> discoveries during implementation.

- [x] Flight 1: **Unread that lasts.** Lasting per-chat read state (schema
  migration, set read on open and in the GleepGlorp drawer, a "mark these chats
  read" action), unread in the list projections and every window, web chats only,
  existing chats start read, the Chats rail badge, and the per-tab baseline
  retired. Its first leg makes room in `db/schema.py` and `interfaces/web/app.py`
  with no change in behavior (real scope, not housekeeping).
- [x] Flight 2: **Search and filter the Chats list.** Server search over titles,
  agent names and message text; the collapsed "Search and filter" panel; the icon
  bar (Unread, A–Z, the multi-select Agent menu, Mark read on the chats shown).
- [x] Flight 3 *(optional)*: **Alignment.** A hands-on session with the operator
  across both flights' surfaces, making adjustments that benefit from real-time
  judgment.
