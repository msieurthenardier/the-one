# Flight: Unread that lasts

**Status**: completed
**Mission**: [Chats You Can Keep Up With](../../mission.md)

## Contributing to Criteria

- [ ] **A new reply stays unread until the operator reads it** (all of it: reload, server
  restart, app restart, viewed-at-finish, error marks, cancel does not, working ring unchanged;
  behavior-test-backed).
- [ ] **Reading a chat clears it everywhere** (Chats and the GleepGlorp drawer; every window
  without a reload; behavior-test-backed, two windows).
- [ ] **Only web chats count.**
- [ ] **The Chats rail item shows the unread count.**
- [ ] **Upgrading starts clean.**
- [ ] **Every new control works by keyboard and screen reader** (this flight's share: the rail
  count and the row's unread state).
- [ ] **Every new control meets the project's contrast gates in both themes** (this flight's
  share: the rail count and the unread row).
- [ ] **Everything fits the smallest supported window** (this flight's share: the rail item).

Flight 2 owns search, the panel, the icon bar and the Mark read button. This flight supplies
the "mark these chats read" action that button calls.

---

## Pre-Flight

### Objective

Make unread a fact the server stores and every window reads. A web chat whose reply finishes
while nobody is looking at it becomes unread in the database. It stays unread through a reload,
a server restart and an app restart, until the operator has it on screen in Chats or in the
GleepGlorp drawer, at which point every open window clears it without a reload. The Chats rail
item shows the number of unread chats on every page. The per-tab "seen" baseline and the
in-memory boot-epoch counter it read are retired. The flight starts by making room in the two
modules that are at their size ceilings.

### Open Questions

- [x] What durable record defines unread? → DD1
- [x] Who counts as viewing, and how does the GleepGlorp drawer say so? → DD3, DD4
- [x] What rule sets unread at turn end, and how do error and cancel differ? → DD2
- [x] Which reply paths finish outside `track_turn`? → DD2 (the MCP sign-in resume, routine
  timeouts)
- [x] How does a read reach the server and every window, and how does a reconnecting window
  catch up? → DD5, DD6
- [x] Does a read bump `updated_at`? → DD1 (no)
- [x] Do `/reset` and purge clear unread? → DD7 (yes)
- [x] Where does the code go, given the size ceilings? → DD10, Leg 1
- [x] Per-flight HAT leg? → No. The operator chose one Alignment flight (Flight 3) across both
  flights (2026-12-05). This flight is verified by tests and the behavior test.
- [x] Chats opens the newest chat by itself when it arrives with nothing open, and that counts
  as reading it → DD4a. Operator decision, 2026-12-05.
- [x] A routine run that times out marks its chat unread; a run interrupted by quitting the app
  does not (DD2). Operator accepted, 2026-12-05.
- [x] The MCP sign-in prompt that pauses a turn counts as a reply, and so does the reply that
  finishes after sign-in (DD2). Operator accepted, 2026-12-05.

### Design Decisions

**DD1. Two counters per chat: `reply_seq` and `read_seq`.**
- Migration v60 adds `reply_seq INTEGER NOT NULL DEFAULT 0` and
  `read_seq INTEGER NOT NULL DEFAULT 0` to `chat_sessions`. Both start at 0, so every existing
  chat starts read ("Upgrading starts clean").
- `reply_seq` counts the finished replies in a web chat (DD2). `read_seq` is the highest
  `reply_seq` the operator has read.
- A chat is **unread** when `platform IS NULL AND reply_seq > read_seq`.
- No write in this flight touches `updated_at`, `title` or `messages`. Retention keys off
  `updated_at` (`the_one/retention.py`), and the list's recency order must not jump when a chat
  is read.
- The columns live on the row, so the agent-delete cascade and the retention purge need no extra
  cleanup.
- `ChatSession` gains `reply_seq` and `read_seq` (default 0) for reads. `POST
  /api/chat/sessions` validates `ChatSession` directly, and the session PUT validates
  `existing.model_dump() | data` (`api.py`). Both routes drop `reply_seq` and `read_seq` from
  the request data before validation, and the PUT keeps the stored values, so a response never
  echoes a client value. Each route gets a unit test. `create` and `update` never write the
  columns.
- Rationale: one boolean cannot tell "read up to here" from "read, then another reply landed",
  which is exactly the race between "Mark all read" (Flight 2) and a finishing routine run.
- Trade-off: two columns instead of one; a bulk read has to carry the `reply_seq` it saw (DD5).

**DD2. The server records a finished reply where the reply finishes.**
- **The record function** (`db/_read_state.py`, `record_reply(conn, session_id, viewed_fn)`):
  inside one `write_transaction`, it evaluates `viewed_fn(session_id)` (DD3) after the write lock
  is held, then runs `UPDATE chat_sessions SET reply_seq = reply_seq + 1, read_seq = CASE WHEN
  :viewed THEN reply_seq + 1 ELSE read_seq END WHERE id = :id AND platform IS NULL`. SQLite
  evaluates every right-hand side against the old row, so both `reply_seq + 1` terms agree. It
  notifies `sessions_changed` only when a row changed. Evaluating `viewed` under the lock closes
  the race with a `viewing` mark (DD5), which takes the same lock.
- **In `track_turn`** (`the_one/sessions/_locks.py`), which web, GleepGlorp, routine and
  proposal turns (`_locked_message_processing`) and connector turns (`connectors/inbound.py`)
  pass through: when the body set `turn.ran` and did NOT end in `asyncio.CancelledError`, the
  `finally` awaits a registered **turn-end hook**. The hook is registered by the web app's
  lifespan (the `the_one/db/_session_changes.py` listener pattern) and unregistered after the
  in-flight turns drain and before the connection closes. With none registered (unit tests, the
  CLI) it is a no-op, so `_locks.py` stays DB-free.
  - The `finally` is: `try: await hook(session_id)` / `except Exception: log` / `finally:` the
    existing end notify. A `CancelledError` that lands during the hook (an operator Stop while
    the write is in flight) propagates, its write rolls back, and the end notify still runs, so
    the busy ring always clears.
  - `track_turn` gains a keyword `record_reply: bool = True`; `connectors/inbound.py` passes
    `False`, so a connector turn never takes the write lock for an `UPDATE` that cannot match.
    `platform IS NULL` stays in the SQL as the guarantee.
- **Error marks, cancel does not** (operator decision, 2026-12-05):
  - An error inside a web turn is caught in `_locked_message_processing` (it sends the "An
    error occurred" system frame), so `track_turn` sees a normal exit and records a reply. An
    exception that escapes the body is also recorded.
  - The GleepGlorp "unavailable" refusal returns normally after `turn.ran` is set (`app.py`
    `_locked_message_processing`), so it records a reply. That matches "error marks": the
    operator has something to read.
  - The proposal `approved_no_turn` path also returns normally, but it stores only the
    operator's own approval, with no reply. `TurnHandle` gains `record` (default true); that
    branch sets it false, and the hook skips a turn whose `record` is false.
  - Operator cancel and a lifespan-shutdown cancel propagate `CancelledError` through
    `track_turn` (`_process_and_broadcast` re-raises it after saving partial text), so neither
    records. A routine turn cancelled before it started (`_mark_silent_and_cancel`) never set
    `turn.ran`.
- **Paths outside `track_turn`, recorded directly:**
  - **The MCP sign-in resume** (`_resume_paused_session`, `app.py`, started from
    `mcp_oauth_flow.py`) finishes a reply with no lock and no `track_turn`. The paused turn
    already recorded a reply when it exited `track_turn` normally (the sign-in prompt, which
    asks the operator to act). The resume records itself. The non-re-paused success branch and
    its `except Exception` error branch each set a `settled` flag. After `_save_session_to_db`,
    the resume calls `record_reply` once when `settled`, in its own `try`/`except Exception`, so
    a failed record never reads as a failed resume and the push follows the save.
    `CancelledError` propagates before that point. Moving the resume under `track_turn` (which
    would add the working ring) is out of scope.
  - **A routine run that times out** (`routines/runner.py`: a started turn gets `task.cancel()`
    and the run is classified failed, "The run took longer than N minutes"). `track_turn` cannot
    tell this cancel from the operator's, so the runner calls `record_reply` when `timed_out and
    turn_info.get("started")`, after the wait, where the session id is in scope. A turn that
    timed out before it started took `_mark_silent_and_cancel` and records nothing. A run
    interrupted by quitting the app does not record.
  - A shutdown cancel that lands while the hook's write is in flight loses that reply's dot.
    That is accepted (a missed dot, never a stuck one); the write is not shielded.
  - `POST /api/chat` (the REST chat route) runs `_process_and_broadcast` without `track_turn`
    today, so it neither shows busy nor records. It is unchanged; no UI path uses it.
- The order in `track_turn`'s `finally` is record, then end notify. Both land in one coalesced
  push (`_SessionsPushListener.WINDOW`, 0.25 s), so a window sees "not busy" and "unread"
  together.
- `_turn_counts`, `_BOOT_ID` and `turn_seq` are deleted in Leg 3 (DD8).
- Rationale: the server decides at the moment the reply finishes, so a chat someone was watching
  never gets a dot, and a reply that lands while every window is closed is still recorded.
- Trade-off: one primary-key `UPDATE` per finished web turn under the write lock.

**DD3. A viewer is a connected socket that shows the chat AND says it is viewing.**
- Server: a new registry `the_one/sessions/_viewing.py`, beside `_broadcast.py`, holds per
  socket the chat it **shows** and whether it is **viewing**.
  - *Shows* mirrors every assignment to `_websocket_loop`'s `session` variable, plus the id of
    every degraded `session_joined`. A degraded result sets `session = None` and never
    subscribes, yet the client shows that chat's history. The paths:
    - `join`: ok, degraded, the no-id rebind, and the no-id auto-create.
    - `start_session`: success and degraded; a failure (`start_failed`) clears it.
    - The regular-message path's auto-create.
    - It is cleared by `leave`, `join_failed`, `delete_session` of the bound chat, and
      disconnect (`remove_socket`).
  - *Viewing* changes only by the client's `viewing` action (DD5). A socket starts not viewing.
  - `is_viewed(session_id)` is true when any viewing socket shows that chat.
  - `the_one.sessions` test-clear helpers also clear this registry, so fixtures do not leak
    socket state.
- Rationale: binding alone is not viewing. The window's sockets stay bound on every page (the
  Chats instance keeps its chat when the operator goes to Settings; the drawer instance keeps
  its conversation while the drawer is closed, `gleepglorp-drawer/chat.js`). Using *shows*
  rather than the subscriber set covers a degraded chat, whose history the operator reads
  although its socket is not subscribed.

**DD4. When each chat instance says it is viewing.**
- The **Chats profile** is viewing when all of these hold: Chats is the current destination;
  the conversation pane is on screen (below 768 px, where the list and the pane take turns, the
  pane is the one showing); a chat is bound; and `document.visibilityState` is `visible`.
- The **drawer profile** is viewing when the drawer is open (`App.gleepglorpDrawer.isOpen()`),
  a conversation is bound and the document is visible. The drawer is hidden on Chats, so the two
  profiles in one window never both view.
- Each instance re-evaluates on route commit, drawer open and close, `visibilitychange`, a new
  binding (`session_joined`), the narrow shell's list/pane intent change, and the 768 px
  `matchMedia` change. It sends `viewing` only when the value changes, and again after a
  reconnect (DD6).
- A fill-mode cover over the pane still counts as viewing; that errs toward read and is accepted.
- **DD4a. The chat Chats opens by itself is read (operator decision, 2026-12-05).** With
  nothing open, Chats' idle rule opens `list[0]`, the newest chat (`session-state.js`
  `idleRules`, `session-flow.js` `runIdleRules`).
  - When it happens: on every app start (an empty hash routes to `#chats`, `router.js`; the
    desktop window loads `/`, `interfaces/desktop/shell.py`), on the bare address, and after
    the open chat is deleted.
  - The idle rule is unchanged. At 768 px and wider the chat it opens is on screen, so it is
    read under DD4 with no exception for an automatic open.
  - The operator's reading of the mission: a chat is unread until the operator arrives at
    Chats. A single unread chat shows "1" on the Chats rail item on every other page until
    Chats is opened. The app itself starts on Chats, so on an app start the newest chat is read
    at once; any other unread chats keep their dots and the count. The mission criterion is
    annotated to say so.
  - Below 768 px the list shows first, so nothing is read until the operator opens a chat.
  - Rejected: skipping unread chats in the automatic open (offered, declined by the operator),
    and not counting an automatic open until the operator interacts (a hidden state).
- **Empirical premise, environment-derived, pinned before it is trusted:** whether a desktop
  webview reports `hidden` when its window is minimized or hidden to the tray. It depends on the
  GDK backend and compositor (WebKitGTK; Wayland has no reliable minimized state) and on whether
  the host sets WebView2's controller `IsVisible`. The desktop app does not pin `GDK_BACKEND`
  today, and `scripts/webkitgtk_probe.py` picks x11 or wayland from `DISPLAY`. Leg 3 runs the
  probe with the backend set explicitly, under both x11 and wayland, records which backend the
  shipped app gets, and records what Windows does if a Windows host is available (else the
  Alignment flight does). If a webview never reports hidden, that window keeps counting as
  viewing while hidden: a chat left open in a minimized window is marked read when its reply
  lands. That is the accepted fallback (a missed dot, never a stuck one); the Alignment flight
  walks it with the operator.
- Window focus is not required: a chat visible on a second monitor is being read.

**DD5. The read transport: a WS `viewing` action for what is on screen, a REST call for a set.**
- **WS `{"action": "viewing", "on": true|false}`** (no reply frame). On `on: true`, and on any
  *shows* change (DD3) while the socket is viewing, the server marks the shown chat read with
  `mark_viewed(conn, session_id)`: `UPDATE chat_sessions SET read_seq = reply_seq WHERE id = ?
  AND platform IS NULL AND read_seq < reply_seq`. No "seen" value is needed: the socket shows
  the chat, so it has every reply up to now. The client never sends a read for the open chat.
  - The registry is updated before any await. The mark then runs as a tracked task after the
    `session_joined` frame is sent, so a join reply never waits on the global write lock (a long
    KB index write can hold it). The race argument in DD2 needs only that the registry update
    comes first: a reply recorded after that sees the viewer, and one recorded before it is
    covered by the mark.
- **REST `POST /api/chat/sessions/read`**, body `{"sessions": [{"id": str, "reply_seq": int}]}`,
  answers `{"marked": n}` (the number of chats whose `read_seq` moved). It runs
  `mark_read(conn, pairs)`: `read_seq = MAX(read_seq, MIN(:seen, reply_seq))` per pair, so a
  reply that finished after the caller's snapshot stays unread, and a stale or forged value can
  move `read_seq` neither backwards nor past `reply_seq`. Unknown ids are skipped. The body is
  capped at 5,000 entries (422 above) and the `UPDATE`s are paged inside one transaction, as
  `existing_ids` pages its `IN` query. This is the action Flight 2's Mark read button calls (it
  chunks above the cap) and the behavior test's shell observable.
- Both writes notify `sessions_changed` only when a row changed, so a window toggling visibility
  does not cause a push storm.
- The route lives outside `api.py` (DD10). It is outside `tests/test_api_name_rule.py`'s
  prefixes and needs no classification. The WS protocol table in `the_one/agents.md` gains
  `viewing`, and the REST route is documented beside the Chats list contract.

**DD6. Every window learns of a read, and catches up after a gap, through the list it already
receives.**
- Every read and every recorded reply notifies `sessions_changed`; the push goes to every
  socket in every window (`broadcast_to_all`) and primes `App.store` `'sessions'`.
- At boot, the rail count loads `'sessions'` through `App.store` on every destination.
- After a reconnect, each instance re-binds and re-sends its `viewing` state. The Chats profile
  already re-primes `'sessions'` through `list_sessions` on every socket open. The drawer
  profile (the only socket in a window that never visited Chats: the Chats instance connects on
  first activation, `areas/chat.js`) refetches with `App.store.get('sessions', {force: true})`
  on a reconnect and on its first open. The first-open refetch closes the gap between the boot
  REST load and the socket opening.
- The client also hides the `new` state on the row that this window is viewing, as a cosmetic
  layer over the up-to-0.3 s push delay; the server stays the authority, and the rail count is
  never adjusted client-side.
- Rationale: no new frame type and no server-sent snapshot on connect (many unit tests read a
  socket's first frame).

**DD7. Clearing a chat clears its unread.**
- `clear_unread(conn, session_id)` sets `read_seq = reply_seq`. The `/reset` paths (the WS
  message path, `POST /api/chat/reset` and the `/reset` branch of `POST /api/chat`) call it
  after `_save_session_to_db`. It is never part of `ChatSessionRepository.update`, which every
  turn's save goes through.
- `purge_messages` sets `read_seq = reply_seq` inside its own transaction. A deleted chat takes
  its counters with it.

**DD8. The projections carry `unread` and `reply_seq`; `turn_seq` is retired after the client
moves.**
- Leg 2 adds `unread` (bool) and `reply_seq` (int) to `_session_to_list_payload` (WS
  `session_list` and `sessions_changed`) and to `_session_summary` (REST
  `GET /api/chat/sessions`, still a subset of the WS shape), keeping `turn_seq`, so every leg
  stays green. `list_summaries` reads the two columns.
- Leg 3 removes `turn_seq` with its last reader: 13 keys become 14 in the WS shape.
  `toSessionSummary` (`areas/chat/instance-render.js`) maps `unread` and `reply_seq`; the
  `'sessions'` row shape in `store.js`'s header follows.
- Tests that change deliberately: `tests/test_web_list_sessions_projection.py`,
  `tests/test_db_api.py` (summary keys and `turn_seq` assertions), `tests/test_track_turn.py`,
  `tests/test_track_turn_guard.py` (docstring), `tests/test_inbound_session_updated.py`
  (connector turn counts), `tests/test_store_static.py` (`turn_seq` regex),
  `tests/browser/test_store.py` (key set), `tests/browser/test_seeders.py` (pops `turn_seq`),
  `tests/browser/test_flow_chat_row_status.py` (the `App.chat.activity` state-machine test is
  deleted; the connector "new reply dot" test flips: connector chats never get a dot),
  `tests/browser/test_ui_list_pane_activity.py` (", New reply" → ", Unread"), and every `== 59`
  version pin (26 in `tests/test_db_migration.py`, one in `tests/test_gleepglorp_fill_store.py`;
  the leg greps for the full set).

**DD9. The Chats list and the rail read `unread` from the store.**
- **Row**: `activity` is `'working'` when `busy`, else `'new'` when `unread` (and not the row
  this window is viewing, DD6), else none. `chat-activity.js`, its `<script>` tag in
  `static/index.html` and its baseline are deleted. `App.ui.listPane`'s `new` state renders the
  approved mockup's unread row: the filled `--accent` dot (unchanged) plus a semibold title. The
  visually hidden run becomes ", Unread" (was ", New reply"). The working ring is unchanged.
- **Rail**: `App.ui.rail` gains a per-item count: an item option `badge` (a number) and a
  controller method `setBadge(id, n)`. The badge is hidden at 0, shows "99+" above 99, and is the
  approved mockup's pill (18 px, `--accent-fill` with white text, a 2 px `--surface` ring, at the
  icon's top-right). The visible count is `aria-hidden`; the link's accessible name gains a
  visually hidden run, giving "Chats, 4 unread". It shows on every destination, Chats included,
  and in the smallest window's rail layout. `docs/ui-control-inventory.md` (and
  `docs/ui-testid-registry.md` if the badge gets a testid) and the rail's contract tests are
  updated.
- **Source**: `js/app.js` subscribes the rail to `App.store` `'sessions'` and sets the Chats
  count to the number of rows with `unread`.
- Approved mockup: <https://claude.ai/artifact/BRJ683KE1Jg7sD11sg7b5P>, approved by the
  operator 2026-12-05 (the States board: rail badge at 0, 3, 27, 99+ and on another page, in
  both themes; the read, unread, working, open and connector rows).

**DD10. Make room first, and put new code in new modules.**
- Leg 1, no behavior change:
  - `db/schema.py`: move the v48 and v49 migration helpers (`_v48_*`, `_v49_*`, about 320
    lines) to a new private module that `schema.py` imports. Nothing outside `schema.py` imports
    them, so no re-exports.
  - `interfaces/web/app.py`: move the desktop window routes (`/api/window/*` and their body
    models, about 90 lines; only lazy desktop imports, `logger` and `os`) to a router module.
    `tests/test_window_routes.py` reads `window_state_get`, `window_quit` and `window_focus`
    from the app module: re-export them, or repoint the test. Move `_SessionsPushListener` to
    `interfaces/web/_sessions_push.py`. The listener reads `_chat_repo` and
    `_session_to_list_payload` through the app module at call time (a function-local import),
    never by name at import, so there is no import cycle and `tests/test_session_changes.py`'s
    patch of `app_module._chat_repo` still applies; `app.py` re-exports the class for that test.
  - Target: at least 250 lines out of `schema.py` and 120 out of `app.py`.
  - Ceilings: Leg 1 lowers each `ALLOWANCE` ceiling to its new count plus this flight's
    reserve, stated in the reason line: 120 for `schema.py` (the v60 block) and 100 for
    `app.py` (the `viewing` branch, the *shows* calls, the `/reset` clears, the resume record,
    the hook registration and the payload keys). A ceiling above the count is accepted practice
    (`api.py` sits at 5019 of 5040). The last leg lowers both ceilings to their final counts.
- Later legs: the read-state SQL in `db/_read_state.py` with thin `ChatSessionRepository`
  methods (`repositories.py` has 70 lines of headroom); the viewing registry in
  `sessions/_viewing.py`; the REST route in a new router module (`api.py` has 21 lines of
  headroom). A ceiling raise is allowed only with the one-line reason the size test asks for.

**DD11. Browser tests for the Chats list get a lane now.**
- New browser tests are named `tests/browser/test_flow_chats_list_*.py` and run in a new glob
  lane `chats-list`, which Flight 2's tests join without an edit (`chats` ran 511 s against a
  540 s budget in sortie 21).
  - The glob also matches `chats`' `'test_flow_chat*'` pattern (`scripts/run-tests.sh`), so
    `chats_files()` subtracts the new lane, or `test_lanes_are_pairwise_disjoint` fails.
  - Updated with it: `LANE_LIST`, `CANON_LANES`, `BUDGET` (provisional, re-budgeted from a
    quiet-host run), the help text, the `chat` alias and its assertion in
    `tests/test_run_tests_lanes.py`, and the lane tables in `CLAUDE.md` and `the_one/agents.md`.
- Rail contract tests run in `contracts-overlay` (`'test_ui_rail*'` and
  `'test_ui_list_pane_chats*'` are in its pattern); a narrow-window rail check joins `layout`
  (`test_flow_narrow_*.py`).

**DD12. Behavior test apparatus: Playwright Chromium, two contexts, a scratch instance, the mock
provider.**
- Spec `tests/behavior/chats-unread-lasts.md`. Act: headless Chromium over CDP with real input
  (the project apparatus, M25 F3 DD12), two browser contexts as two windows, against a scratch
  instance on port 8490 or higher with a scratch data directory under `$HOME`, dev mode, and the
  `mock` provider with `delay_ms` set so a reply is still running when the operator navigates
  away. A server restart is a kill by the recorded PID and a fresh `the-one serve` on the same
  port and data directory.
- Windows enter Chats through a deep link to an already-read chat ("Bystander", seeded first)
  so a window can see an unread row without reading it. One step loads the bare address `/`, as
  an app start does, to show DD4a: Chats opens the newest chat, the unread one, and every
  window's count clears.
- Observe: the rail item's accessible name and visible badge text, the row's
  `ui-list-pane-activity--new` class and ", Unread" run, and `GET /api/chat/sessions` (`unread`,
  `reply_seq`) with the bearer credential.
- Premise audit: act — the mock provider's `delay_ms` (`the_one/llm/mock.py`) gives a reply long
  enough to navigate away; restart is the documented recipe in `CLAUDE.md`. Observe — the REST
  list carries `unread` from Leg 2; the rail name and row class are DOM reads.
- Error, cancel, timeout and the sign-in resume are not in the behavior test (the viewer is
  present when the operator cancels; the others need fault injection). Unit tests cover each.

### Citation Audit

Verified against the working tree at `aefe859a`; rows marked † were corrected after the first
Architect review.

| Citation | Status |
|---|---|
| `the_one/sessions/_locks.py::track_turn` — one `finally` outside the lock; bumps `_turn_counts` when `turn.ran`; end notify only when the lock was entered | verified |
| `the_one/sessions/_locks.py::turn_seq` / `_BOOT_ID` — production readers: `app.py::_session_to_list_payload`, `api.py::_session_summary`, `instance-render.js` → `chat-activity.js`; test readers listed in DD8 † | verified |
| `the_one/interfaces/web/app.py::_locked_message_processing` — sets `turn.ran = True` first; the GleepGlorp refusal and `approved_no_turn` return normally after it; catches `Exception` from `_process_and_broadcast`; re-raises `CancelledError` | verified |
| `the_one/interfaces/web/app.py::_process_and_broadcast` — `except asyncio.CancelledError` saves partial text and re-raises | verified |
| `the_one/interfaces/web/app.py::_resume_paused_session` — finishes a reply with no lock and no `track_turn`, sends `done` itself; started from `mcp_oauth_flow.py` † | verified |
| `the_one/routines/runner.py` — `_mark_silent_and_cancel` only for a turn not yet started; a started turn that times out gets `task.cancel()` and a "failed" outcome † | verified |
| `the_one/connectors/inbound.py` — connector turns use `track_turn` and set `turn.ran` | verified |
| `the_one/sessions/_broadcast.py::subscribers_for` / `remove_socket` — per-session subscriber sets and the all-sockets set | verified |
| `the_one/interfaces/web/app.py::_websocket_loop` — one bound `session` per socket; ok `join` subscribes; a degraded `join` sets `session = None` and does not subscribe †; `leave` unsubscribes | verified |
| `static/js/areas/chat/session-state.js::idleRules` / `session-flow.js::runIdleRules` — idle Chats opens `list[0]` on `session_list` † | verified |
| `static/js/router.js` — an empty hash routes to `#chats`; `interfaces/desktop/shell.py` loads `/` with no hash, so every app start lands on idle Chats † | verified |
| `static/js/gleepglorp-drawer/chat.js` — the drawer instance's socket connects at page load on every page and keeps its conversation | verified |
| `static/js/areas/chat/socket.js` — `sessions_changed` primes `App.store` `'sessions'` (deduplicated via `App.chat.windowFrames`) | verified |
| `the_one/interfaces/web/app.py::_SessionsPushListener` — 0.25 s coalescing; reads `_chat_repo` and `_session_to_list_payload` from `app.py` † | verified |
| `the_one/db/repositories.py::ChatSessionRepository` — `list_summaries` has an explicit column list; `update` is every turn's save †; `purge_messages` writes `messages='[]'` and `updated_at` | verified |
| `the_one/db/_session_changes.py` — leaf listener registry, no-op with no listener | verified |
| `the_one/db/schema.py` — v59 is the last block; `_v48_*` / `_v49_*` helpers at lines 117-433, imported nowhere else † | verified |
| `tests/test_python_module_size.py::ALLOWANCE` — `schema.py` 3778, `app.py` 4171, `repositories.py` 4170, `api.py` 5040 | verified |
| `tests/test_api_name_rule.py` — classifies only routes under its `PREFIXES`; `/api/chat/...` is outside † | verified |
| `scripts/run-tests.sh` — `chats_pat` includes `'test_flow_chat*'`; `'test_ui_rail*'` is in `contracts_overlay_pat` † | verified |
| `the_one/gleepglorp/guide/overview.md` — the Chats section; 594 of 600 words † | verified |
| `the_one/llm/mock.py` — `delay_ms` delays chunks and completion | verified |
| `static/js/ui/rail.js` — `App.ui.rail(opts)` validates `{id, label, icon}` items; no badge today | verified |
| `static/js/store.js` — `get(name, {force})`, `prime`, `subscribe`; `'sessions'` from `GET /api/chat/sessions` | verified |

### Prerequisites

- [x] Mission 38 approved and active (2026-12-05).
- [x] Approved mockup recorded (DD9).
- [x] Operator answered the three product questions (2026-12-05): DD4a, and DD2's routine
  timeout and sign-in records.
- [ ] Leg 1 lands first: the ceiling headroom in DD10 exists before Leg 2's schema and WS code.
- [ ] Behavior-test apparatus probed at the leg that runs it, not once here: Playwright Chromium
  runs on this host under `THE_ONE_TEST_NETNS=1`; a scratch instance starts on a free port 8490+
  (check `ss -ltn` first: other sessions run scratch instances); the mock provider and GleepGlorp
  settings seed through REST.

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

1. **Make room** (Leg 1): two mechanical module splits, ceilings lowered, unit tier green, no
   route, schema or behavior change.
2. **Store and record** (Leg 2, server): migration v60; `db/_read_state.py` (`record_reply`,
   `mark_viewed`, `mark_read`, `clear_unread`); the turn-end hook with the cancel rule and
   `record_reply=False` for connectors; the direct records in the sign-in resume and the routine
   timeout; `sessions/_viewing.py` and the WS `viewing` action; the REST read route; `unread` and
   `reply_seq` added to both projections alongside `turn_seq`.
3. **Show it** (Leg 3, client): both chat profiles report viewing (DD4); reconnect re-sends and
   refetches (DD6); the Chats row reads `unread`; `chat-activity.js`, `turn_seq`,
   `_turn_counts` and `_BOOT_ID` deleted; the desktop-webview visibility probe; `chats-list`
   lane and its browser tests (two contexts, restart).
4. **Count it** (Leg 4): the rail badge control, its wiring on every destination, the guide, the
   inventory row and contract tests, the narrow-window check.
5. **Prove it**: the behavior test at landing, then the flight debrief in the same PR.

### Checkpoints

- [ ] Leg 1 landed: ceilings lowered, unit tier green.
- [ ] Leg 2 landed: a unit test shows unread surviving a fresh connection to the same database;
  error records, cancel does not; reads clamp; connector chats never record.
- [ ] Leg 3 landed: two browser contexts agree; a restart keeps the dot; the baseline is gone.
- [ ] Leg 4 landed: the rail count is right on every destination, in both themes and at the
  smallest window.
- [ ] Behavior test `chats-unread-lasts` passes.

### Adaptation Criteria

**Divert if**:
- A desktop webview cannot report hidden at all AND the operator rejects DD4's fallback.
- The turn-end write measurably slows turns or contends with the write lock (a turn waits on it).
- Another path that finishes replies outside `track_turn` turns up (beyond the sign-in resume,
  the routine timeout and REST `/api/chat`, all handled in DD2).

**Acceptable variations**:
- A different Leg 1 cut in `app.py` with the same headroom.
- Exact names of the new modules, functions and REST body keys, if the agents.md protocol entry
  and the behavior spec match what ships.
- The badge's pixel placement within the mockup's intent, for the narrow rail.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one at a time as the flight progresses. This list will evolve based on discoveries during implementation.

- [ ] `make-room` - Split `db/schema.py` (v48/v49 helpers) and `interfaces/web/app.py` (window
  routes, push listener with lazy lookups); lower both ceilings. No behavior change.
- [ ] `unread-server` - Migration v60, `db/_read_state.py`, the turn-end hook (error marks,
  cancel does not, connectors skip), the sign-in resume and routine-timeout records, the viewing
  registry and WS `viewing` action, the REST read route, `unread` and `reply_seq` in both
  projections (with `turn_seq` kept), reset and purge clear. Unit tests; `agents.md` protocol
  and REST docs.
- [ ] `unread-client` - Both chat profiles report viewing; reconnect catch-up; the Chats row from `unread` (semibold, ", Unread"); `chat-activity.js`, `turn_seq`, `_turn_counts` and
  `_BOOT_ID` retired with every test in DD8; the desktop-webview visibility probe (DD4); the
  `chats-list` lane and its browser tests (two contexts, restart).
- [ ] `rail-count` - `App.ui.rail` badge option and `setBadge`, wired to `'sessions'` on every
  destination; inventory row, contract tests (`contracts-overlay`), contrast in both themes,
  the smallest window (`layout`); the app guide: one or two sentences in `overview.md`'s Chats
  section with an equal trim elsewhere in that topic (it is at 594 of 600 words).

No HAT leg: the mission's Flight 3 (Alignment) walks both flights with the operator.

---

## Post-Flight

### Completion Checklist

- [ ] All legs completed
- [ ] Code merged
- [ ] Tests passing: the unit tier, and the `chats-list`, `chats`, `gleepglorp-chat`,
  `contracts-overlay`, `contracts-controls` (`test_ui_list_pane_activity.py`), `layout`, `routing` (`test_store.py`) and `shared` (`test_seeders.py`,
  `test_shell_rail.py`) lanes, plus every other lane that asserts on the list projection or
  the rail (squawk 0334)
- [ ] Documentation updated (`the_one/agents.md`: WS `viewing`, the read route, the Chats list
  contract, `turn_seq` retired; `store.js` header; `docs/ui-control-inventory.md`; the app guide;
  the lane tables in `CLAUDE.md` and `agents.md`)
- [ ] Flight debrief included in the flight's PR before merge

### Verification

- `tests/behavior/chats-unread-lasts.md` passes on a scratch instance: a reply that lands while
  the operator is elsewhere shows on the rail and the row; it survives a reload and a server
  restart; opening it in one window clears it in the other without a reload; a reply that lands
  while the chat is open stays read; a GleepGlorp drawer conversation read in the drawer clears;
  the REST read clamps and is idempotent.
- Unit tests: v60 migration on an existing database leaves every chat read; no read or record
  moves `updated_at`; the clamped bulk read; the viewed-under-lock record; error, refusal,
  timeout and sign-in resume record; operator and shutdown cancel do not; a Stop during the hook
  still clears busy; connector chats never record; reset and purge clear; a degraded join that
  is viewing marks read.
- App restart (the desktop app) uses the same database as a server restart; the Alignment flight
  confirms it on the desktop build.
