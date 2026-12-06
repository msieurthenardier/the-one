# Flight Log: Unread that lasts

**Flight**: [Unread that lasts](flight.md)

## Summary

*(Planning.)*

---

## Planning Notes

- **2026-12-05.** Designed at `aefe859a` on the operator's approval of Mission 38. The design
  questions came from ATC on the operator's behalf: what is stored, what counts as viewing (the
  Chats pane and the GleepGlorp drawer, with the server deciding at turn end), how reads sync
  across windows and reconnects, and that a read must not bump `updated_at`. Leg 1 makes room
  first.
- No per-flight HAT leg: the mission's Flight 3 (Alignment) covers both flights (operator,
  2026-12-05).
- Behavior spec drafted: `tests/behavior/chats-unread-lasts.md` (DD12).
- **Design review, cycle 1 (Architect, Opus): approve with changes.** Two high issues:
  - Chats' idle rule auto-opens the newest chat, so a window arriving at Chats reads it. Now
    DD4a, with "on screen is read" as the default for the operator to confirm; the behavior
    spec enters Chats by deep link.
  - `_resume_paused_session` (the MCP sign-in resume) finishes a reply outside `track_turn`. It
    now records directly (DD2).

  Medium issues, all applied:
  - routine timeouts record (DD2, operator to confirm);
  - the hook's cancel window (nested `finally`);
  - the viewed check moved under the write lock, and a seen-free `mark_viewed` (DD2, DD5);
  - a degraded join is tracked as *shows* (DD3);
  - `/reset` clears through `clear_unread`, never `update` (DD7);
  - the name-rule step dropped (DD5);
  - lane mechanics and the gate list (DD11);
  - the guide is at 594/600 words (Leg 4 trims);
  - DD10's re-export claim and the listener's import cycle;
  - Leg 2 split into server and client;
  - the visibility premise pinned per GDK backend (DD4);
  - the test consumer list (DD8).

  Low issues applied: the 768 px trigger, the refusal recorded as a reply, the REST cap raised
  to 5,000, and the counters kept out of input models.
- **Design review, cycle 2 (Architect, Opus): approve with changes.** Every cycle-1 issue was
  checked against the code and is resolved, except the auto-open.
  - **High issue.** The cycle-1 default ("on screen is read", newest chat auto-opened) clears
    the newest unread chat on every app start, because the desktop window loads `/` and idle
    Chats opens `list[0]`. That fails the mission's "still unread after an app restart". The
    default was reversed (DD4a): the automatic open skips unread chats. The behavior spec gained
    a bare-`/` step (step 7).
  - **Medium issues, applied:**
    - Ceilings get a stated reserve in Leg 1 and are lowered to final counts in the last leg
      (DD10).
    - *Shows* mirrors every assignment to the WS loop's `session` (DD3).
    - The counters are stripped from the create and PUT input (DD1).
  - **Low issues, applied:**
    - The resume records once, after its save (DD2).
    - The routine record is conditioned on `started` (DD2).
    - The `test_window_routes.py` consumer (DD10).
    - The `== 59` pin count (DD8).
    - The `contracts-controls` lane added to the gate.
    - The stale leg reference in the spec.
  - **Suggestions adopted:**
    - The `viewing` mark runs after `session_joined` as a tracked task (DD5).
    - The drawer refetches `'sessions'` on its first open (DD6).
    - `approved_no_turn` records nothing (`TurnHandle.record`, DD2).
    - The shutdown-cancel loss is stated as accepted (DD2).
  - Two cycles are the maximum; nothing is left unresolved except the operator's three
    confirmations.
- **Operator answers (2026-12-05).**
  - **Auto-open:** keep opening the newest chat and count it as read. The operator's reading:
    a chat is unread until Chats is opened, so one unread chat shows "1" on the Chats icon
    until the operator clicks it. This reverses cycle 2's default.
    - DD4a is rewritten to match.
    - The behavior spec's step 7 now expects the bare `/` load to read the newest chat in every
      window.
    - The mission's restart criterion is annotated.
  - **Routine timeout records:** accepted.
  - **Sign-in prompt and resumed reply records:** accepted.
- **Design approved (operator, 2026-12-05).** Flight marked `ready`. The operator handed the
  flight to ATC to run through landing; the operator joins at Mission 38's Flight 3 (Alignment).
  The two open prerequisites are sequenced inside the flight: Leg 1's headroom before Leg 2, and
  the behavior-test apparatus probed at the leg that runs it.

---

### Flight Director Notes

- Review fix pass: clear_unread gains platform IS NULL (+ test); .ui-rail-badge added to _FILL_SITES. Unit result: `THE_ONE_TEST_NETNS=1 make test-unit`: 12805 passed, 15 skipped, 0 failed.
- **2026-12-05, flight start.** Branch `flight/01-unread-that-lasts`, planning commit `144b7479`;
  flight set `in-flight`. Crew file `.flightops/agent-crews/leg-execution.md` loaded (Developer
  Sonnet; Reviewer Haiku unless the diff touches a security-sensitive surface; Accessibility
  Reviewer for the UI legs). Review and commit run once, after the last autonomous leg.
- **Leg 1 `make-room`: tiered low-risk.** A pure move of code into three new modules with no
  route, schema, SQL or behavior change; the shape of the cut (DD10) already passed two
  Architect reviews. The risks a per-leg review would catch are mechanical (an import cycle, a
  test patching a moved name on the old module) and the leg's criteria name each one, so no
  per-leg design review. The flight-end Reviewer covers the code.
- **Leg 1 landed (Developer, Sonnet); Flight Director check.** Diffed each new module against
  its source block at `144b7479`: pure moves apart from the module headers, the two lazy
  `_app.` lookups in `_push` and `@app.` → `@router.`. Accepted the unplanned
  `tests/test_schema_frozen_imports.py` change (the frozen-imports guard now also checks the new
  module; it would otherwise have rejected `schema.py`'s new import). The 5 unit-tier failures in
  `tests/test_self_configuration_surface.py` ("MCP pool is shutting down") pass in isolation
  and match open squawk 0465 exactly: recorded and accepted as the known flake, per gate-flake
  triage. ATC's messages carry no reply address, so the Leg 1 report went to the operator's
  session.
- **Leg 2 `unread-server`: tiered high-risk.** Schema migration v60, the turn lifecycle
  (`track_turn`'s `finally`), shared interfaces with existing consumers (both list
  projections, `ChatSession`, the WS protocol) and a new write route. Per-leg design review by
  a Developer (Sonnet) before implementation.
- **Leg 2 design review, cycle 1 (Developer, Sonnet): approve with changes.** Applied:
  - (high) `tests/browser/test_store.py`'s key pin is the client row shape and stays; its
    `fetched == primed` line compares restricted keys; `test_seeders.py` pops the new keys.
    **For Leg 3:** that key pin and the `fetched == primed` line change together.
  - (medium) `app.py` gets one-line calls only (target ≤ 60 added lines); helpers in new modules.
  - (medium) The `viewing` mark tasks live in a module-level set, cancelled and gathered in the
    lifespan before the hook is unregistered (the WS loop has no task set).
  - (medium) The hook is built by `make_turn_end_hook(get_conn)` with a test helper and an
    autouse reset, so unit tests can record.
  - (medium) `start_failed` does not clear *shows*; `delete_session` clears by the registry.
  - (medium) The resume's `settled` starts before the `try`; the record follows
    `_persist_last_usage` and skips connector chats.
  - (low) The lifespan spot, the `mark_read` SQL and validation (`bool` rejected), the exact pin
    list, no repository wrappers.
  - Its two questions were answered in the leg: the REST `/reset` clears (DD7); mark tasks are
    cancelled and gathered. All changes were specific and confined to the reviewer's own
    findings, so no second review cycle; leg marked `ready`.
- **Leg 2 landed (Developer, Sonnet); Flight Director ruling on its deviation 1.** *Shows* is
  set by `_viewing.show(...)` after the reply frame instead of at each `session = ...`
  assignment. Accepted: the mark always follows the *shows* update, so a reply in the new chat
  during the gap ends read, and the only exposure is a reply in the OLD chat finishing in the
  instant between the switch and the frame, which counts as viewed (a missed dot, never a stuck
  one: DD4's accepted fallback). The flight-end Reviewer should confirm every path that binds a
  chat (join ok/degraded/no-id rebind/auto-create, `start_session`, the message-path
  auto-create) calls `show`. Its unit tier ran 12801 passed / 15 skipped / 1 failed
  (`test_api_app_guard.py`, its own new test building an app; fixed, the file and the new tests
  re-ran green); the full tier is re-run at flight-end review.
- **Leg 3 `unread-client`: tiered high-risk.** Removes `turn_seq` from both projections (an
  interface with consumers), changes the row's state source and adds a client lifecycle
  (viewing) across two instances, plus test-infrastructure changes (a lane, a restart seam).
  Leg designed from a read-only Explore survey of the client code; per-leg design review
  before implementation.
- **Leg 3 design review, cycle 1 (Developer, Sonnet): approve with changes.** Two design bugs
  fixed:
  - (high) A `viewing on` sent while `joining` would make the server mark the PREVIOUS chat
    (its *shows* moves only after `session_joined`): a stuck read. Viewing now gates on the
    instance state `joined`; a chat switch inside Chats sends `off` then `on` (accepted).
  - (high) The falsification step could not fail (no test toggled visibility): a visibility
    test added, and each falsification now names the test it breaks.
  - (high) No binding-change signal existed: an `onEnter` hook at `session-state.js`'s
    `enter()`; a render callback for the cosmetic layer.
  - (medium) `onRouteChange` instead of `onCommit`, `current().destination`, microtask
    coalescing (a mark cannot be undone), `visiblePane()` semantics, 767/768 test widths, the
    re-send at the top of `sock.onopen`, the drawer open counter and the accepted extra REST
    call, the restart seam's real shape (reuse args that keep the credential; a restartable
    fixture), the exact pin corrections (`test_store_static.py` stays 7; the drawer test's
    `start_session` list; the connector-driven row-status tests inverted; the lane assertion).
  - (low) The `.ui-list-pane-label` selector, positive waits before "no dot" assertions, the
    drawer test's observable, probe mechanics (`GLib.timeout_add`, `out["visibility"]`, the
    measured display class).
  - Answers to its questions: the `joined` gate with off/on on a switch; keep the drawer refetch
    and update the store comment; yes, cover the 767 → 768 crossing.
  - The changes reshaped the viewing controller, so a focused second review cycle runs before
    implementation.
- **Leg 3 design review, cycle 2 (Developer, Sonnet, focused): approve with changes.** It walked
  every binding path (join ok/degraded, auto-create, `start_session`, `join_failed`, delete,
  `leave`, `rebinding`/reconnect) against the server's `show` order: the `joined` gate holds.
  One ordering hole fixed: the coalesced `off` trailed the `join` on the wire, so the server could
  mark Y in an X → Y → Z switch. Now a true → false edge is sent synchronously (inside
  `onEnter('joining')`, before the `join` frame) and only false → true is coalesced; test 9
  asserts `off`, `join`, `on` order and that X → Y → Z reads only Z. Also: the `onopen` hook sits
  after the supersede guard; the degraded-join edge settled (same `enter('joined')`); the
  cosmetic layer reads `state().id` while `joined`. Two cycles is the maximum and nothing high
  remains; leg `ready`.
- **Leg 3 landed (Developer, Sonnet); open items.**
  - **Falsification not done.** The session's auto-mode permission classifier refused the
    Developer's first falsification edit (removing the `visibilityState` check in
    `chat-viewing.js`); it did not retry or work around it, and confirmed the source is intact.
    The Flight Director does not route a refused action to another agent or do it itself:
    raised to the operator (2026-12-05). Until decided, tests 7, 8 and 9 in
    `test_flow_chats_list_unread.py` are recorded as not falsified.
  - **`chats` lane** had 2 failures on its first run (two pins: `onEnter` in
    `test_flow_chat_session_state.py`, a `viewing` frame in `test_flow_chat_start_reconnect.py`),
    fixed and re-run as files (59 passed); the whole lane is re-run at flight-end review.
  - **DD4 probe result:** iconify (minimise) leaves `visibilityState` visible on both x11 and
    wayland (0 `visibilitychange` events); hide (the tray) reports hidden on both. The unpinned
    app gets wayland on this host. So a minimised desktop window keeps viewing: a reply that
    lands in the open chat of a minimised window is marked read (DD4's accepted missed-dot
    fallback, no app change). Flight 3 (Alignment) walks it with the operator; Windows not
    probed.
- **Operator decision (2026-12-05): run the falsifications.** The operator approved breaking
  the three safeguards to confirm the tests catch them; a Developer runs it (results under
  `### unread-client`).
- **Leg 4 `rail-count`: tiered low-risk.** An additive option on `App.ui.rail` (one consumer,
  `app.js`), its CSS, a store subscription, the guide sentence, the behavior spec's final copy and
  the ceilings lowered: established patterns, one surface, nothing reversed. No per-leg design
  review; the flight-end Reviewer and the Accessibility Reviewer cover it.
- **Falsification results accepted.** All three Leg 3 breaks failed their tests and
  `chat-viewing.js` is byte-identical afterwards (sha256 checked by the Flight Director). The
  rapid X → Y → Z test did not run under the joining break (`-x` stopped at the order test,
  which caught it); accepted.
- **Leg 4 landed (Developer, Sonnet).** Deviations accepted: the rail link also gets an
  `aria-label` while n > 0 (the hidden run alone computed "Chats , 1 unread"); two existing pins
  adjusted for the boot `get('sessions')` (`test_flow_jump_to.py`'s cold-data hold registered
  before boot, `test_store.py` now expects exactly one boot REST list), neither weakened. Its
  unit run had one failure (its own two-line ceiling comment), fixed and re-run as a file.
- **Flight review (2026-12-05).** Reviewer model: **Sonnet**, not Haiku. The diff adds an
  authenticated write route and changes how the browser-test harness writes and reuses the API
  credential (`_spawn_app(credential=)`), which is next to the credential gate; it is also the
  largest diff of the flight (four legs). The Accessibility Reviewer (Sonnet) runs in parallel
  for the row, rail and viewing changes.
- **Accessibility review: `[HANDOFF:confirmed]`, no blocking issues** (read-only; names inferred
  from markup, contrast computed by hand: badge text ~5.5:1 dark / ~7:1 light, pill vs ring
  ~3.2:1 dark). Non-blocking, to fix: add `.ui-rail-badge` to `_FILL_SITES` in
  `tests/test_design_tokens_a11y.py` so a token swap is gated. Noted, no change: count changes
  are not announced (no live region on persistent navigation, the project's convention); the
  badge uses the rail's existing 10px label size.
- **Code review (Reviewer, Sonnet): `[HANDOFF:confirmed]`.** Full unit tier 12803 passed / 15
  skipped / 0 failed; every requested check confirmed. Two non-blocking items (from both
  reviewers) fixed in one pass (the "Review fix pass" note above: unit 12805 / 15 / 0). The Flight
  Director read both diffs; as reviewer-proposed, single-clause fixes, no further review cycle.
  All four legs set `completed`; one flight commit follows.
- **2026-12-06, flight commit `17a6694e`** (`flight/1: Unread that lasts`, 75 files; `env.sh`
  and `ev*ls/` left untracked). `git push` was refused by the session's auto-mode classifier;
  not retried or routed elsewhere. The draft PR waits for the operator's approval to push.
- **Behavior test `chats-unread-lasts`: PASS, 15/15 checkpoints** (run
  `tests/behavior/chats-unread-lasts/runs/2026-12-06-03-44-12.md`; live mode, Sonnet Executor
  and Validator, scratch instance on 8491 with a scratch data directory, removed afterwards).
  Checkpoint 11 was INCONCLUSIVE on its first run (the Executor sampled about 11 s after the
  reply finished) and passed on a rerun (0.31 s); checkpoint 13's first attempt pressed Enter
  during the join, which `send.js` drops by design (unchanged by this flight), and passed on a
  rerun that waited for the join. Both reruns were Flight Director decisions under the
  operator's delegation. The Validator's seven spec-quality notes are in the run log; carry
  them to the debrief. Product wrinkle for the Flight 3 walk: Enter right after opening a chat
  is silently ignored (the text stays in the composer).
- **Pushed and draft PR #415 opened** after the operator approved the push (2026-12-06).
- **Flight landed.** `flight.md` set `landed`; Flight 1 checked off in `mission.md`. Debrief
  next, on this branch.
- **Debrief written** (`flight-debrief.md`). Squawks 0467-0470 logged from its action items;
  flight set `completed` (both approved by the operator, 2026-12-06).

## Leg Progress

### make-room

- **Status**: completed
- **Started**: 2026-12-05
- **Completed**: 2026-12-05
- **Changes Made**: v48/v49 helpers moved to `the_one/db/_migrations_v48_v49.py`; the five
  `/api/window/*` routes and two body models to `the_one/interfaces/web/window_api.py` (router
  included in `app.py` after `POST /api/session/handoff`); `_SessionsPushListener` to
  `the_one/interfaces/web/_sessions_push.py` (lazy `app` lookups in `_push`). `schema.py`
  3778 -> 3453, `app.py` 4171 -> 4023. Ceilings: `db/schema.py` 3573, `interfaces/web/app.py`
  4123. Tests changed: `tests/test_window_routes.py` (reads handlers from `window_api`),
  `tests/test_python_module_size.py` (ceilings), `tests/test_schema_frozen_imports.py` (the new
  module is allowed in `schema.py` and is itself guarded). `the_one/agents.md` names the modules.
- **Notes**: Loggers keep their old names (`the_one.db.schema` for the helpers,
  `the_one.interfaces.web.app` for the push listener) so log records are unchanged; the window
  routes use `__name__` as the leg said (no test asserts on it). Unit tier: 12726 passed,
  15 skipped, 5 failed in `tests/test_self_configuration_surface.py` ("MCP pool is shutting
  down", known squawk 0465); all 13 pass in isolation. Browser run
  (`test_flow_chat_live_updates.py`, `test_flow_settings_window_chrome_signal.py`): 15 passed.
  `test_schema_frozen_imports.py` needed the allow-list entry, which the leg did not anticipate.

### unread-server

- **Status**: completed
- **Started**: 2026-12-05
- **Completed**: 2026-12-05
- **Changes Made**: Migration v60 (`reply_seq`, `read_seq` on `chat_sessions`;
  `CURRENT_VERSION = 60`); `ChatSession` fields; new `the_one/db/_read_state.py`
  (`record_reply`, `mark_viewed`, `mark_read`, `clear_unread`, `make_turn_end_hook`,
  `record_resume`, `*_via` helpers), `the_one/sessions/_viewing.py` (registry, `show`,
  `viewing_action`, mark-task set), `the_one/interfaces/web/chat_read_api.py` (`POST
  /api/chat/sessions/read`, `strip_read_state`); `track_turn(..., record_reply=)`,
  `TurnHandle.record`, `set_turn_end_hook`; `inbound.py` passes `record_reply=False`; runner
  records a started timeout; resume records via `settled`; three `/reset` paths and
  `purge_messages` clear unread; both projections carry `unread` and `reply_seq`.
  **Hook registration spot (`app.py` lifespan):** registered right after
  `_db_session_changes.add_listener(_sessions_push.notify)` (the line
  `set_turn_end_hook(_read_state.make_turn_end_hook(get_connection))`); unregistered right after
  the `_inflight_resume_tasks` gather, after `await _viewing_reg.drain_marks()`, and before the
  watch-manager and indexing drains and `close_connection()` (`set_turn_end_hook(None)`).
- **Notes**: Deviation: the *shows* update and the mark spawn are one call, `_viewing.show(ws,
  sid, get_connection)`, made right AFTER the reply frame is sent (not at the assignment); the
  mark must follow the frame anyway and a reply recorded in the gap is covered by the mark.
  `start_failed` does not clear. Migration guard also skips the ALTER when `chat_sessions` is
  absent (a hand-built partial DB in `TestSchemaV17` has none). `tests/test_api_app_guard.py`
  forbids building an app in a test, so the 401 test uses the real app. Falsified (edit, fail,
  restore): record_reply viewed branch (7 tests failed), the cancel rule (4 failed), mark_read
  clamp (2 failed). Unit tier: 12801 passed, 15 skipped, 1 failed
  (`test_api_app_guard`, fixed afterwards; re-run green). Squawk 0465 did not recur.

### unread-client

- **Status**: completed
- **Started**: 2026-12-05
- **Completed**: 2026-12-05
- **Changes Made**: `turn_seq`, `_turn_counts`, `_BOOT_ID` retired (both projections, WS now 14
  keys; `_locks.py`, `sessions/__init__.py`). New `areas/chat/chat-viewing.js`
  (`App.chat.viewing`, `ctx.viewing`); `session-state.js` gains `onEnter`; `socket.js` calls
  `onSocketOpen()` after the supersede guard and counts opens for the drawer's forced
  `sessions` refetch (also on the drawer's first open, `gleepglorp-drawer/chat.js`);
  `toSessionSummary` maps nine fields; `instance-render.js` derives `working` / `new` from
  `busy` / `unread` with the joined-and-viewing cosmetic exception; `chat-activity.js` deleted;
  list pane ", Unread" plus a semibold `:has()` rule; `store.js` header; inventory docs;
  `agents.md`, `CLAUDE.md`. Lane `chats-list` (budget 300 s, PROVISIONAL), `_spawn_app` reuse
  arguments and `app_restartable`/`RestartableApp`, `tests/browser/test_flow_chats_list_unread.py`
  (11 tests). Probe: `--backend` and `--visibility-probe` in `scripts/webkitgtk_probe.py`.
  Updated tests: track_turn (+guard), inbound_session_updated, projection, db_api,
  store_static, store, seeders, drawer chat, chat_row_status (state-machine test deleted,
  connector assertions inverted), list_pane_activity (+ semibold test), session_state (`onEnter`
  key), start_reconnect (ignores `viewing`), run_tests_lanes, webkitgtk_probe_safety.
  JS sizes: chat-viewing 144, instance 510, socket 478, session-state 359, instance-render 301,
  drawer chat 244, list-pane 720, store 252.
- **Probe results** (scratch instance :8497, DISPLAY=:0 and WAYLAND_DISPLAY=wayland-0; stopped
  and removed). `visibilityState` before / after hide / after restore, `visibilitychange` count:
  - x11 (X11Display) iconify: visible / visible / visible, 0 events.
  - x11 hide: visible / hidden / visible, 2 events.
  - wayland (GdkWaylandDisplay) iconify: visible / visible / visible, 0 events (the expected DD4
    outcome: no minimized state on Wayland).
  - wayland hide: visible / hidden / visible, 2 events.
  - Unpinned GTK on this host: `GdkWaylandDisplay` (the app sets no `GDK_BACKEND`; the probe's
    own unpinned default derives x11 from DISPLAY, so measure unpinned with a pin-free GTK).
    Notably x11 iconify also stays visible. So a minimised desktop window keeps viewing (a
    missed dot, never a stuck one); no app change. Windows: not probed; Alignment flight.
- **Verification**: unit tier `THE_ONE_TEST_NETNS=1 make test-unit`: 12803 passed, 15 skipped,
  0 failed (squawk 0465 did not recur). Browser lanes (wall): chats-list 65 s (11 passed);
  chats 361 s (first run 2 failed on pins I had not updated, `onEnter` key and a `viewing` frame
  in start_reconnect; fixed, both files re-run green, 59 passed); gleepglorp-chat 201 s (84);
  routing 518 s (193); shared 317 s (365); contracts-overlay 164 s (576, 1 skipped);
  contracts-controls 359 s (1344, 4 skipped); layout 537 s (127). The contracts and layout
  runs used `THE_ONE_REQUIRE_WEBKIT=1`. Static guards, ruff check and format clean.
- **Notes**: (1) DEVIATION: falsification was NOT performed. The three source edits that
  deliberately break the viewing rule (ignore `visibilityState`, let `joining` count, drop the
  media listener) were refused by the auto-mode permission classifier on the first attempt, and
  I did not work around it; the new tests were never shown to fail without the rule. The
  Flight Director should run those three falsifications (tests 8, 9 and the 767/768 test).
  (2) At 767 px, a boot or deep link onto a chat shows the detail pane (the join's route sync),
  so it reads; the list-showing case is arrival by the rail click, which is what the test does.
  (3) Test 5's reconnect proof counts `list_sessions` sent by window B. (4) No app-guide change:
  `overview.md` is at 594 of 600 words. (5) `chats-list` budget is a solo-run reading, not a
  quiet `--parallel 3` one. (6) Sync Playwright delivers socket events only inside Playwright
  calls: the test's wait loops use `page.wait_for_timeout`, not `time.sleep`.
- **Falsification (operator-approved 2026-12-05)**: all three broken safeguards made the
  matching test fail; each was restored by Edit and `chat-viewing.js` is byte-identical
  (sha256 0241c07a...383b). (1) `visibilityState` check disabled: `test_a_hidden_page_is_not_viewing_and_a_blurred_one_is`
  failed (`_wait_events([], 'viewing:off')` false). (2) `joining` counted as viewing:
  `test_viewing_is_sent_on_change_only_in_the_safe_order_and_re_sent_after_a_reconnect` failed
  (events `['join:..', 'viewing:on', 'joined:..']`, `on` before `joined`). (3) own matchMedia
  `change` listener dropped: `test_arriving_below_768_reads_nothing_until_the_pane_shows_and_crossing_marks`
  failed (`unread never became False` after the 767 to 768 crossing). The whole file then
  passed, 11 of 11.

### rail-count

- **Status**: completed
- **Started**: 2026-12-05
- **Completed**: 2026-12-05
- **Changes Made**: `App.ui.rail` gains the per-item `badge` / `badgeLabel` options and
  `setBadge(id, n)` (`rail.js` 121 -> 169 lines): an `aria-hidden` `span.ui-rail-badge` in the
  icon (hidden at 0, "99+" above 99), a `.visually-hidden` run after the label and, while the
  count is above 0, an `aria-label` "Chats, n unread" on the link. `app.js` (323 -> 338 lines)
  gives the Chats item `badge: 0, badgeLabel: 'unread'`, subscribes to the `'sessions'` store
  rows (counts `unread === true`) and calls `App.store.get('sessions')` once at boot. CSS in
  `components.css` (pill, forced colors). Inventory rail row and `agents.md` rail entry. Guide
  (`overview.md`): one sentence added ("A dot marks a chat with a reply you haven't read yet, and
  the Chats icon shows how many there are."); "Window size does not change what you can do, only
  what is on screen at once." and "grouped by how recent they are" trimmed; 594 -> 593 words.
  Behavior spec `chats-unread-lasts.md` finalized, status `ready`. Final ceilings:
  `db/schema.py` 3467, `interfaces/web/app.py` 4057 (equal to `wc -l`). New tests:
  `test_ui_rail_contract.py` (badge tests, both engines), `test_flow_chats_list_rail.py` (2),
  `test_flow_narrow_rail_badge.py` (1). Pins updated: `test_flow_jump_to.py` (the cold-data
  test now holds the sessions request from before the boot), `test_store.py` (AC21: exactly one
  REST list, the shell's boot load).
- **Verification**: ruff check and format clean; static guards, inventory, ownership, lanes and
  module-size tests pass. Unit tier `THE_ONE_TEST_NETNS=1 make test-unit`: 12802 passed, 15
  skipped, 1 failed (`test_every_allowance_entry_has_a_comment`: my two-line ceiling comments;
  fixed, the file passes 3 of 3). Browser lanes (wall, one at a time, `THE_ONE_REQUIRE_WEBKIT=1`
  `THE_ONE_TEST_NETNS=1`): chats-list 79 s (all passed); shared 320 s (364 passed, 1 failed:
  `test_cold_data_landing_never_moves_the_highlighted_row`, fixed, `test_flow_jump_to.py` then
  passed); contracts-overlay 159 s (all passed); layout 545 s (128 passed); and, because the
  boot `get` touches every page, chats 433 s, routing 528 s (includes `test_store.py`, after
  its pin was updated), agents 517 s and gleepglorp-chat 203 s (84), all green.
- **Falsification (operator-approved)**: (1) `paintBadge` leaving the hidden run empty and no
  `aria-label` for n > 0: the accessible-name and mount tests failed (8 failures over both
  engines) and the `chats-list` reply-while-away rail test failed too. (2) The count ignoring
  `unread` (every store row counted): both `test_flow_chats_list_rail.py` tests failed. Both
  restored by Edit; `rail.js` and `app.js` byte-identical (sha256 before and after equal). The
  other new tests (edge rules, look and contrast, never-touch, narrow geometry) were not
  falsified.
- **Notes**: (1) The absolutely positioned hidden run joins the label with a stray space in the
  computed name ("Chats , 1 unread"), the tabs indicator's lesson, so the link carries an
  `aria-label` while the count is above 0; the run stays as the leg required. (2) The boot get
  makes the `'sessions'` cache warm on every page; two pins that assumed it cold were updated.
  (3) Forced colors are not covered by an engine test (the contract file does not cover them).
