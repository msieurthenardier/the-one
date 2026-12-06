# Leg: unread-server

**Status**: completed
**Flight**: [Unread that lasts](../flight.md)

## Objective

Make unread a stored, server-decided fact: migration v60 adds `reply_seq` and `read_seq` to
`chat_sessions`; every finished web reply is recorded at turn end (read at once when a viewing
socket shows the chat); the WS `viewing` action and `POST /api/chat/sessions/read` mark chats
read; `/reset` and purge clear unread; and both list projections carry `unread` and `reply_seq`
(with `turn_seq` kept). Server only: no JS changes.

## Context

- Flight DD1, DD2, DD3, DD5, DD7, DD8 (server half) and DD10 (new code in new modules). Read
  them in `../flight.md` before starting; this leg implements them as written. Where this
  artifact is more specific, it wins.
- Leg 1 (`make-room`) landed: `schema.py` is 3453 lines (ceiling 3573), `app.py` 4023 (ceiling
  4123). `_SessionsPushListener` now lives in `interfaces/web/_sessions_push.py`; the window
  routes in `interfaces/web/window_api.py`. `repositories.py` is 4100 of 4170; `api.py` 5019 of
  5040. New code goes in new modules; the big modules get only thin calls.
- Operator decisions (2026-12-05) this leg implements: an error marks unread and a cancel does
  not; a routine run that times out after it started records; the MCP sign-in prompt and the
  resumed reply each record; connector chats never record or count.
- The client still reads `turn_seq` (`chat-activity.js`); Leg 3 moves it to `unread`. This leg
  must leave every browser lane green with the client unchanged.

## Inputs

- Branch `flight/01-unread-that-lasts` with Leg 1's uncommitted changes in the tree.
- `CURRENT_VERSION = 59`.

## Outputs

- `the_one/db/schema.py`: migration v60; `CURRENT_VERSION = 60`.
- `the_one/db/_read_state.py` (new): `record_reply`, `mark_viewed`, `mark_read`, `clear_unread`.
- `the_one/db/models.py`: `ChatSession.reply_seq`, `ChatSession.read_seq`.
- `the_one/db/repositories.py`: no new methods;
  `list_summaries` reads the two columns; `purge_messages` clears unread.
- `the_one/sessions/_locks.py`: the turn-end hook, `record_reply=` keyword, `TurnHandle.record`.
- `the_one/sessions/_viewing.py` (new): the per-socket *shows*/*viewing* registry.
- `the_one/interfaces/web/app.py`: hook registration, *shows* calls, the `viewing` action, the
  `/reset` clears, the sign-in resume record, the two payload keys.
- `the_one/interfaces/web/chat_read_api.py` (new): `POST /api/chat/sessions/read`.
- `the_one/interfaces/web/api.py`: `_session_summary` keys; the create/PUT strip; the router
  include.
- `the_one/connectors/inbound.py`: `track_turn(..., record_reply=False)`.
- `the_one/routines/runner.py`: the timeout record.
- Tests and `the_one/agents.md` as listed below.

## Acceptance Criteria

### Storage (DD1)

- [ ] Migration v60 (`if version < 60:` after the v59 block, the guarded `PRAGMA table_info`
  idiom v59 uses) adds `reply_seq INTEGER NOT NULL DEFAULT 0` and
  `read_seq INTEGER NOT NULL DEFAULT 0` to `chat_sessions`, records version 60, commits.
  Idempotent; `SCHEMA_V1` is untouched (append-only history). `CURRENT_VERSION = 60`.
- [ ] Every `== 59` / `CURRENT_VERSION` pin in `tests/` is moved to 60 (`grep -rn "59"` in
  `tests/test_db_migration.py` and `tests/test_gleepglorp_fill_store.py`, and any other file the
  grep `grep -rln "CURRENT_VERSION\|schema_version" tests/` turns up). A new migration test: a
  v59 database with chats upgrades to v60 with both columns 0 on every row (every existing chat
  starts read), and re-running `ensure_schema` is a no-op.
- [ ] `ChatSession` gains `reply_seq: int = 0` and `read_seq: int = 0`. `create` and `update`
  never write them. `POST /api/chat/sessions` and `PUT /api/chat/sessions/{id}` drop
  `reply_seq` and `read_seq` from the request data before validation; the PUT keeps the stored
  values. Unit tests: a create with `reply_seq: 5` stores 0; a PUT with `read_seq: 9` leaves the
  stored value and the response shows it.
- [ ] No write in this leg changes `updated_at`, `title` or `messages` (except `purge_messages`,
  which already did). A unit test reads `updated_at` before and after `record_reply`,
  `mark_viewed`, `mark_read` and `clear_unread` and finds it unchanged.

### Recording (DD2)

- [ ] `the_one/db/_read_state.py::record_reply(conn, session_id, viewed_fn) -> bool`: inside one
  `write_transaction(conn)`, calls `viewed_fn(session_id)` after the lock is held, then runs the
  DD2 `UPDATE ... WHERE id = :id AND platform IS NULL`; returns whether a row changed and calls
  `notify_sessions_changed()` (after the transaction) only then.
- [ ] `track_turn(session_id, *, record_reply: bool = True)`. `TurnHandle` gains `record`
  (`__slots__` updated, default `True`). In the `finally`: when `turn.ran and turn.record and
  record_reply` and the body did NOT end in `asyncio.CancelledError` and a hook is registered,
  `try: await hook(session_id)` / `except Exception: logger.warning(..., exc_info=True)` /
  `finally:` the existing end notify (when `entered`). A `CancelledError` raised during the hook
  propagates and the end notify still runs. `_turn_counts` behavior is unchanged (Leg 3 deletes
  it).
- [ ] The hook registry lives in `_locks.py` (or a stdlib-only sibling) as
  `set_turn_end_hook(fn | None)`; `_locks.py` imports nothing from `the_one.db` at module level.
  `the_one.sessions.clear_for_test` resets it, and the autouse clears in `tests/conftest.py`
  (around line 452, where the other registry clears live) call it, so no test leaks a hook.
- [ ] The hook is built by a factory, `_read_state.make_turn_end_hook(get_conn)`, whose hook
  awaits `get_conn()` (the app's `get_connection`) at call time, never a connection captured at
  build time, so tests can patch it. A test helper registers it (tests that need recording
  register it explicitly; `TestClient` without `with` never runs the lifespan).
- [ ] The web lifespan registers the hook next to the `_sessions_push` listener registration,
  and unregisters it right after the `_inflight_resume_tasks` gather (the turn drain, around
  app.py:588-600), after the `viewing` mark tasks are cancelled and gathered (below), and before
  the watch-manager and indexing drains and `close_connection()`. Record the exact spot in the
  flight log. (`_sessions_push` is removed earlier, so a turn that records during the drain does
  not push; accepted.)
- [ ] `connectors/inbound.py` passes `record_reply=False`.
- [ ] The proposal `approved_no_turn` branch of `_locked_message_processing` sets
  `turn.record = False`.
- [ ] The MCP sign-in resume (`_resume_paused_session`) initialises `settled = False` BEFORE its
  `try`, sets it `True` in the non-re-paused success branch and in the `except Exception` branch,
  and at the tail, after `_save_session_to_db` and after `_persist_last_usage`, calls a helper
  (`record_resume`, in a new module, not inline) once when `settled and session.platform is
  None`, in its own `try`/`except Exception` (logged). A re-paused resume and a `CancelledError`
  (a `BaseException`, so it skips `except Exception`) do not record.
- [ ] `routines/runner.py`: after the post-timeout wait, when `timed_out and
  turn_info.get("started")`, records the run's chat once (guarded `try`/`except Exception`,
  logged), through the same `_read_state.record_reply` with the viewing registry's `is_viewed`.
  A not-started timeout and an interrupted run record nothing.
- [ ] Unit tests (`tests/test_read_state.py` new, `tests/test_track_turn.py` extended):
  - a normal turn records (`reply_seq` 1, `read_seq` 0 → unread);
  - a turn whose body raises records; a turn cancelled with `CancelledError` does not;
  - `turn.ran` False records nothing; `turn.record = False` records nothing;
  - `record_reply=False` never calls the hook;
  - a connector chat (`platform` set) never changes, even through `record_reply` directly;
  - viewed at record time → `read_seq == reply_seq` (stays read);
  - the hook raising still sends the end notify and does not raise out of `track_turn`;
  - a cancel during the hook propagates and the end notify still runs;
  - unread survives closing the connection and opening a new one on the same database file
    (the restart criterion at unit level);
  - the runner timeout records only when started (a `tests/test_routine_runner*.py`-style test
    with the existing fakes);
  - the resume records once on success and once on error, never when re-paused.

### Viewing (DD3, DD5)

- [ ] `the_one/sessions/_viewing.py`: `set_shows(ws, session_id | None)`, `set_viewing(ws, on)
  -> bool` (returns whether it changed), `shows(ws)`, `is_viewing(ws)`, `forget(ws)`,
  `is_viewed(session_id)` (any viewing socket shows it), `clear_for_test()`. Synchronous, no
  awaits. `the_one.sessions.clear_for_test` clears it too.
- [ ] `_websocket_loop` calls `set_shows` at every assignment to `session` and on every degraded
  `session_joined` id: `join` (ok, degraded, no-id rebind, no-id auto-create),
  `start_session` (success, degraded), the regular-message path's auto-create; clears on
  `leave`, `join_failed`, and `delete_session` when `shows(ws) == sid` (compare against the
  registry, not `session`: a degraded socket has `session = None` but a *shows* id).
  `start_failed` does NOT clear: every `start_failed` path leaves `session` unchanged, and
  *shows* mirrors `session`. `websocket_endpoint`'s `finally` calls `forget(ws)` beside
  `remove_socket(ws)`.
- [ ] WS `{"action": "viewing", "on": bool}` (no reply frame; a non-bool `on` is ignored; a
  `viewing` before any join, *shows* `None`, marks nothing and raises nothing). The registry
  updates before any await. When the socket is (now) viewing and shows a chat — on `on: true`,
  and on any *shows* change while viewing — a mark task runs `mark_viewed` after the reply frame
  (`session_joined` etc.) is sent. `_websocket_loop` has no task set of its own, so the tasks go
  in a module-level set in `_viewing.py` (or beside `_inflight_tasks`) with a done-callback
  discard; the lifespan cancels and gathers them right after the `_inflight_resume_tasks` gather
  and before the turn-end hook is unregistered.
- [ ] `mark_viewed(conn, session_id) -> bool`: DD5's `UPDATE ... SET read_seq = reply_seq WHERE id
  = ? AND platform IS NULL AND read_seq < reply_seq` inside `write_transaction`; notifies only
  when a row changed.
- [ ] Unit tests (`tests/test_viewing.py` new, using the existing WS test client patterns):
  registry semantics; `viewing on` clears an unread chat; a reply that finishes while a viewing
  socket shows the chat stays read; one that finishes while the socket shows it but is not
  viewing becomes unread; a degraded join counts as *shows*; disconnect forgets; a repeated
  `viewing on` with nothing unread sends no push; `viewing` before any join is a no-op; a reply
  recorded while a mark task is queued on the write lock still ends up read.

### REST read (DD5)

- [ ] `the_one/interfaces/web/chat_read_api.py`: a prefix-less router included at the bottom of
  `api.py` (after the existing `include_router` calls, following the "Web route modules"
  convention and the `_api` proxy rule if it needs `api.py` names) with
  `POST /api/chat/sessions/read`, body `{"sessions": [{"id": str, "reply_seq": int}]}` (no
  pydantic body parameter: read through the same hand-validation pattern `secrets_api.py`
  uses, so a 422 never echoes input), returns `{"marked": n}`.
  - Over 5,000 entries → 422 with a fixed sentence; a `reply_seq` that is not an `int`, is a
    `bool` (an `int` subclass in Python: reject it explicitly) or is negative, an `id` that is
    missing or not a `str`, or a non-list `sessions` → 422.
  - `mark_read(conn, pairs) -> int`: one `write_transaction`, one `UPDATE` per pair: `SET
    read_seq = MAX(read_seq, MIN(:seen, reply_seq)) WHERE id = ? AND platform IS NULL AND
    MIN(:seen, reply_seq) > read_seq`, so `rowcount` counts moves only; unknown ids skipped
    (5,000 per call is the cap, no `IN` paging needed); notifies once when n > 0.
- [ ] Unit tests: marks 1 then 0 on repeat; a `reply_seq` above the stored one clamps to it; a
  lower one never moves `read_seq` back; a reply recorded after the caller's snapshot stays
  unread; unknown ids and connector chats count 0; 5,001 entries → 422; the route needs the
  credential (401 without); `tests/test_api_name_rule.py` still passes without a new entry (the
  path is outside its prefixes — confirm, else classify it).

### Clearing (DD7)

- [ ] `clear_unread(conn, session_id)` (`read_seq = reply_seq`, notify only on change) is called
  after `_save_session_to_db` on the three `/reset` paths: the WS message path, `POST
  /api/chat/reset`, and the `/reset` branch of `POST /api/chat`. Never inside
  `ChatSessionRepository.update`.
- [ ] `purge_messages` adds `read_seq = reply_seq` to its existing `UPDATE` in the same
  transaction.
- [ ] Unit tests for both.

### Projections (DD8, server half)

- [ ] `_session_to_list_payload` (app.py) and `_session_summary` (api.py) each add
  `"unread": s.platform is None and s.reply_seq > s.read_seq` and `"reply_seq": s.reply_seq`,
  keeping `turn_seq`. The REST summary stays a subset of the WS shape.
- [ ] `list_summaries` (and any other summary read the projections use) selects `reply_seq` and
  `read_seq`; `_row_to_model` maps them.
- [ ] Pins, exactly:
  - `tests/test_web_list_sessions_projection.py`: `L10B_FIELDS` (line 49) gains a new field
    group for `unread`/`reply_seq`, and `test_projection_shape_is_exactly_thirteen_keys`
    (line 143) is renamed for 15 keys (rename, not delete-and-re-add).
  - `tests/test_db_api.py:3952`, the REST summary key set: add the two keys.
  - `tests/browser/test_seeders.py:82-90` (a REST dict pin): pop `unread` and `reply_seq` as it
    pops `turn_seq`'s neighbours, or add them to the expectation.
  - `tests/browser/test_store.py`: the key-set pin at line 334 is the CLIENT row shape
    (`toSessionSummary` maps seven fields) and does NOT change this leg. Lines 336-337
    (`fetched == primed`) compare REST rows with client rows and would now differ: compare
    `fetched` restricted to the primed keys.
  - Do not touch this leg: `tests/test_store_static.py:121` (client-side, Leg 3),
    `tests/test_inbound_session_updated.py` (reads `turn_seq`, kept), `tests/test_track_turn_guard.py`
    (an AST scan, unaffected).
  - Then grep every lane for any other exact-dict or key-set pin of either shape
    (`grep -rn "turn_seq\|last_inbound_at" tests/`) and handle it the same way.

### Docs and gates

- [ ] `the_one/agents.md`: the WS protocol table gains `viewing`; the REST route is documented
  beside the Chats list contract; the coalescing-listener / session-list sections mention
  `unread` and `reply_seq`; a short "Read state (M38 F1)" paragraph states DD1's rule, where
  replies are recorded, and that a read never moves `updated_at`. Keep it compact.
- [ ] Size: `schema.py` ≤ 3573, `app.py` ≤ 4123, `repositories.py` ≤ 4170, `api.py` ≤ 5040,
  every new module under 800 lines. No ceiling raised. `app.py` gets one-line calls only, with a
  target of at most 60 added lines: the turn-end hook factory, an `after_reset(session_id)`
  helper (the three `/reset` clears), `record_resume`, and a
  `viewing_action(ws, payload)` that updates the registry and returns the mark to spawn all
  live in new modules. `api.py` (5019 of 5040) gets the two summary keys, a one-line call to a
  strip helper (defined in `chat_read_api.py`) in each of create and PUT, and a one-line
  include. `repositories.py` gets no wrapper methods: callers use `_read_state` with the
  connection; `purge_messages` gets only the `read_seq = reply_seq` edit and `list_summaries`
  the two columns.
- [ ] `ruff check` / `ruff format --check` clean; `THE_ONE_TEST_NETNS=1 make test-unit` green
  (squawk 0465's five `test_self_configuration_surface.py` failures accepted only if they pass in
  isolation); browser lanes `chats`, `gleepglorp-chat` and `routing` green with
  `THE_ONE_TEST_NETNS=1` (the client still runs on `turn_seq`; the payload grew).

## Verification Steps

- `grep -n "CURRENT_VERSION" the_one/db/schema.py` → 60; the new migration test passes.
- The new and extended unit files pass: `tests/test_read_state.py`, `tests/test_viewing.py`,
  `tests/test_track_turn.py`, the routine-runner and resume tests, the REST route tests,
  `tests/test_web_list_sessions_projection.py`, `tests/test_db_api.py`,
  `tests/test_db_migration.py`, `tests/test_session_changes.py`.
- `THE_ONE_TEST_NETNS=1 make test-unit` (background; report pass/skip/fail counts).
- `THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane chats`, then
  `--lane gleepglorp-chat`, then `--lane routing` (one at a time, background).
- `wc -l` on the four big modules against the ceilings above.
- Falsification: for `record_reply`'s viewed branch, the cancel rule and `mark_read`'s clamp,
  remove the guard by editing, see the test fail, restore by editing; report yes/no per test.

## Implementation Guidance

1. **Schema and model.** v60 block; `CURRENT_VERSION`; `ChatSession` fields; `_row_to_model` and
   `list_summaries`; move the version pins.
2. **`db/_read_state.py`.** The four functions, each a single `write_transaction`, each returning
   the changed-row count/bool and notifying after commit only when something changed. Use
   `cursor.rowcount` (SQLite reports it for `UPDATE`). No `ChatSessionRepository` wrappers
   (`repositories.py` headroom); callers use `_read_state` with the connection. Also
   `make_turn_end_hook(get_conn)` (see Recording).
3. **`track_turn`.** Track cancellation with `except asyncio.CancelledError: cancelled = True;
   raise` around the `yield`. Keep the existing "a cancel while waiting for the lock neither
   bumps nor notifies" behavior. Keep `_locks.py` DB-free: the hook is injected.
4. **Viewing registry and WS.** `_viewing.py` keyed by socket object identity (a dict
   `ws -> [shows, viewing]`); add the `set_shows` calls next to each `session = ...` in
   `_websocket_loop` (the `grep -n "session = "` list in the Citation Audit), the degraded-join
   ids, and the `viewing` action; spawn the mark after the reply frame. Keep the WS loop edits
   to one-line calls; put any helper in `_viewing.py` or a small new module.
5. **Hook registration and direct records.** Lifespan registration/unregistration; the resume's
   `settled` flag; the runner's timeout record; `inbound.py`'s keyword; `approved_no_turn`.
6. **REST route** in `chat_read_api.py`; include it at the bottom of `api.py`.
7. **Projections and pins.** Add the two keys; update every pin the grep finds.
8. **Docs**, then the gates.

## Edge Cases

- **The REST `/api/chat` `/reset` branch** clears unread like the other two (DD7), even though
  that route records nothing: a reset chat has nothing left to read.
- **No deadlock at turn end** (checked at design review): `track_turn`'s `finally` runs after the
  session lock is released and after the body's save, so the hook takes the global write lock
  holding no session lock.
- **Write-lock waits on the WS join.** The `viewing` mark never runs before the join reply frame
  is sent (tracked task after the send).
- **Hook during shutdown.** The hook is unregistered after the drain and before the connection
  closes; a turn finishing after unregistration simply does not record (accepted: a missed dot).
- **A socket that shows a deleted chat.** `delete_session` of the bound chat clears *shows*; a
  delete from another socket leaves a stale *shows* id whose `UPDATE` matches nothing.
- **Two sockets, one viewing.** `is_viewed` is any-of: one viewing socket is enough.
- **Connector turn.** `record_reply=False` and `platform IS NULL` in every SQL; a connector chat
  never shows `unread: true`.
- **REST `/api/chat`** (no `track_turn`): unchanged, records nothing (DD2).
- **The test template database** (`tests/_schema_template.py`) builds at v60 automatically; no
  test calls `ensure_schema(` directly (`tests/test_schema_template.py` enforces it; migration
  replay files are allowlisted).

## Files Affected

- `the_one/db/schema.py`, `the_one/db/models.py`, `the_one/db/repositories.py`
- `the_one/db/_read_state.py` (new)
- `the_one/sessions/_locks.py`, `the_one/sessions/__init__.py`, `the_one/sessions/_viewing.py`
  (new)
- `the_one/interfaces/web/app.py`, `the_one/interfaces/web/api.py`,
  `the_one/interfaces/web/chat_read_api.py` (new)
- `the_one/connectors/inbound.py`, `the_one/routines/runner.py`
- `tests/test_read_state.py` (new), `tests/test_viewing.py` (new), `tests/test_track_turn.py`,
  `tests/test_db_migration.py`, `tests/test_gleepglorp_fill_store.py`,
  `tests/test_web_list_sessions_projection.py`, `tests/test_db_api.py`, the routine-runner and
  resume test files, `tests/browser/test_store.py` / `test_seeders.py` if they pin the key set
- `the_one/agents.md`
- The flight log (leg progress)

## Citation Audit

Checked against the working tree after Leg 1 landed (uncommitted), 2026-12-05. Line numbers
below are post-Leg-1 and will drift as this leg edits; prefer the quoted symbol.

- `the_one/sessions/_locks.py:74-98` `track_turn(session_id)` — `TurnHandle()` (`__slots__ =
  ("ran",)`, line 62), `async with session_locks[session_id]`, start notify, `yield turn`;
  `finally:` bumps `_turn_counts` when `turn.ran`, end notify when `entered` - verified.
- `_locks.py:68-72` `_notify_sessions_changed` imports `the_one.db._session_changes` lazily -
  verified (the module stays DB-free at import).
- `the_one/db/_session_changes.py` — `add_listener` / `remove_listener` /
  `notify_sessions_changed` / `clear_for_test`, stdlib-only - verified.
- `the_one/db/_write_lock.py:51-52` `write_transaction(conn)` async context manager - verified.
- `app.py:1270-1279` `_locked_message_processing` → `async with track_turn(session.id) as turn:
  turn.ran = True` - verified. `approved_no_turn` at 1314; `unavailable_sentence` refusal at
  1296-1326 - verified.
- `app.py:250` `lifespan`; `:534` `_db_session_changes.add_listener(_sessions_push.notify)`;
  `:567` `remove_listener` - verified.
- `app.py:2217` `_save_session_to_db`; `:2277-2303` `_session_to_list_payload` (13 keys, ends
  `"busy"`, `"turn_seq"`) - verified.
- `app.py:3183` `_resume_paused_session` - verified (branch structure to be read by the
  Developer; the design review confirms the `settled` placement).
- `app.py:3607` `/reset` branch of `POST /api/chat`; `:3626` `POST /api/chat/reset`; `:4001` WS
  message-path `/reset` - verified.
- `app.py:3643-3649` `websocket_endpoint` (`add_socket` / `remove_socket` in `finally`); `:3652`
  `_websocket_loop`; `session = ...` assignments at 3676, 3691, 3706, 3727, 3756, 3830, 3864,
  3900, 3942, 3985; actions `join` 3662, `leave` 3752, `start_session` 3766, `list_sessions`
  3917, `delete_session` 3933, `cancel` 3961 - verified.
- `api.py:3572` `GET /chat/sessions`; `:3599` `POST /chat/sessions` (201); `:3614` `PUT
  /chat/sessions/{session_id}`; `:3747` `_session_summary` (8 keys incl. `busy`, `turn_seq`) -
  verified. No `POST /chat/sessions/{session_id}` exists, so `/chat/sessions/read` collides with
  nothing (`GET`/`PUT`/`DELETE /{id}` differ by method; `POST /{id}/purge` by path) - verified.
- `api.py:4983-5019` the `router.include_router(...)` block at the bottom - verified.
- `the_one/db/models.py:398` `class ChatSession(BaseModel)` - verified.
- `the_one/db/repositories.py:3332` `ChatSessionRepository`; `:3348` `list_summaries` (explicit
  column list); `:3440` `update`; `:3568` `purge_messages` (`UPDATE chat_sessions SET
  messages='[]', updated_at=?` inside `write_transaction`); `:3588` `existing_ids` (the paging
  pattern); `:3602` `update_last_inbound` - verified.
- `the_one/db/schema.py:3437-3453` the v59 block (guarded `PRAGMA table_info` + `ALTER TABLE ADD
  COLUMN`, `INSERT OR IGNORE INTO schema_version`, `commit`) - verified.
- `the_one/connectors/inbound.py:458` `async with track_turn(session_row.id) as turn:` - verified.
- `the_one/routines/runner.py:306-313` `timed_out`, `task.cancel()` when `turn_info.get("started")`,
  else `host.mark_silent_and_cancel(task)`; then `await asyncio.wait({task},
  timeout=_CANCEL_WAIT_SECONDS)`; `:339-347` the interrupted path - verified.
- `the_one/sessions/__init__.py:51` `clear_for_test`; `_broadcast.py:110`
  `clear_subscribers_for_test` - verified.
- `tests/test_api_name_rule.py:24` `PREFIXES`, `:191` `path.startswith(PREFIXES)`; `/api/chat`
  is not among them, so the read route needs no classification - verified (design review).
- Design review (Developer, Sonnet, 2026-12-05): approve with changes. Additionally verified:
  `_websocket_loop` has no `finally` and no task set (turn tasks live in module-level
  `_inflight_tasks`); the lifespan's local `conn` (app.py:273) and `get_connection()`
  elsewhere; `_resume_paused_session` assigns `re_paused` inside its `try`;
  `approved_no_turn` at app.py:1303-1326; `routines/runner.py` has `conn` (line 222), `sid` and
  `turn_info` in scope at the timeout; `tests/test_routines_runner.py` uses a real DB
  (`test_long_run_times_out_as_failed_with_partial`, line 210); create and PUT read the body
  through `_read_json` (a dict); `repo.create` inserts an explicit column list and `repo.update`
  sets only `title, messages, updated_at`; the `CURRENT_VERSION` pins are about 35 lines of
  `tests/test_db_migration.py` (5039 through 7844) plus `tests/test_gleepglorp_fill_store.py:58`.
