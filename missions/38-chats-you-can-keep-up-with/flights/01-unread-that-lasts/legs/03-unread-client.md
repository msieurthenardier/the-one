# Leg: unread-client

**Status**: completed
**Flight**: [Unread that lasts](../flight.md)

## Objective

Move the browser onto the server's read state: each chat instance (Chats and the GleepGlorp
drawer) tells the server when it is viewing; the Chats row shows unread from `unread`
(semibold title, ", Unread"); reconnects catch up; `chat-activity.js` and the server's
`turn_seq` / `_turn_counts` / `_BOOT_ID` are retired; the `chats-list` browser lane exists with
two-context tests; and the desktop-webview visibility premise (DD4) is probed and recorded.

## Context

- Flight DD3 (client half), DD4, DD4a, DD6, DD8 (client half and the `turn_seq` retirement), DD9
  (the row only; the rail badge is Leg 4), DD11. Read them in `../flight.md` first.
- Legs 1-2 landed uncommitted. The server already accepts `{"action":"viewing","on":bool}`
  (`the_one/sessions/_viewing.py::viewing_action`; an `on: true` re-send re-marks, and a socket
  that shows a chat while viewing gets it marked after each reply frame), records replies at
  turn end, and sends `unread` and `reply_seq` on every list row (WS `session_list`,
  `sessions_changed`, REST `GET /api/chat/sessions`) with `turn_seq` still present.
- Leg 2 note carried forward: `tests/browser/test_store.py`'s client key-set pin (line ~334)
  and its `fetched == primed` comparison (restricted to the primed keys in Leg 2) change
  together in this leg.
- The server forgets a socket's viewing state on disconnect, so after every socket open the
  instance re-sends its current `viewing` value if true (order relative to the re-join does not
  matter: the server marks on whichever of `viewing on` / *shows* comes second).

## Inputs

- Server side of Legs 1-2 in the tree.
- Client facts (survey 2026-12-05; paths under `the_one/interfaces/web/static/js/`):
  - `areas/chat/chat-activity.js` (`App.chat.activity`), loaded by `static/index.html:102`, used
    only by `areas/chat/instance-render.js:123,151,154`.
  - `instance-render.js:109-121` `toSessionSummary` maps `id, agent_name, title, created_at,
    updated_at, platform, busy, turn_seq`.
  - Chats instance `areas/chat.js:45`; drawer instance `gleepglorp-drawer/chat.js:163` (connects
    at mount, :229); factory `areas/chat/instance.js:80` (`profile` at :346,
    `currentSessionId` at :499 → `session-state.js:118-120` `boundId()`).
  - `socket.js:64-69` open, `:139` reconnect after 2 s, `:75-116` on-open (drawer re-joins via
    `drawerOnOpen`; Chats lists sessions), `:244-395` `session_joined`.
  - Signals: `router.js:449` `onCommit(fn)`, `:985` `current()`, `:502`/`:1001`
    `onPaneIntentChange`, `:1000` `paneIntent()`; `shell-pane.js:20,24` `NARROW_QUERY =
    '(max-width: 767.98px)'`, `:37-43,210` `App.shellPane.visiblePane()` (null when not narrow);
    `gleepglorp-drawer/shell.js:268` `isOpen()`, `:256-262` `onOpenChange(fn)` (fires false on
    entering Chats); no chat-code `visibilitychange` listener today.
  - `store.js:16-19` the `'sessions'` row-shape comment; `:91` `get(name,{force})`.
  - `ui/list-pane.js:282` `ACTIVITY_TEXT = { working: ', Working', 'new': ', New reply' }`,
    `:283-291` `patchActivity`, `:316-323` the slot and hidden run; `static/css/components.css`
    `:835-864` the activity slot, dot, ring; no title-weight rule for a `new` row.
- Module sizes (800-line JS limit, `tests/test_area_module_size.py`, no allowances): `instance.js`
  507, `socket.js` 468, `session-flow.js` 503, `instance-render.js` 299, drawer `chat.js` 242,
  `list-pane.js` 720.

## Outputs

- `areas/chat/chat-viewing.js` (new): the viewing controller.
- Edits to `instance.js`, `instance-render.js`, `socket.js`, drawer `chat.js`, `ui/list-pane.js`,
  `components.css`, `store.js` (header), `static/index.html` (script tags).
- `chat-activity.js` deleted.
- Server: `turn_seq` removed from both projections; `_turn_counts`, `_BOOT_ID`, `turn_seq()`
  deleted from `sessions/_locks.py` and its exports.
- `scripts/run-tests.sh` lane `chats-list`; `tests/browser/test_flow_chats_list_unread.py`
  (new); updated tests; docs.
- `scripts/webkitgtk_probe.py` gains the backend pin and the visibility probe; results in the
  flight log.

## Acceptance Criteria

### Viewing (DD4, DD4a, DD6)

- [ ] `areas/chat/chat-viewing.js` exports `App.chat.viewing.create(opts)` (loaded before
  `instance.js` in `static/index.html`), returning a controller the factory owns. It computes
  `viewing` per profile. **A chat counts only when the instance's state is `joined`**
  (`state().name === 'joined'`), never `joining`: the server's *shows* for the socket moves to
  the new chat only after it sends `session_joined`, so a `viewing on` sent while joining would
  mark the PREVIOUS chat read (a stuck read, which DD4 forbids). Switching chats inside Chats
  therefore sends `off` then `on`; that is accepted.
  - **chats**: `App.router.current()` is truthy and `.destination === 'chats'` (it returns
    `{route, destination, area, sub}`; the area id is `'chat'`) AND the pane is on screen (`var
    vp = App.shellPane.visiblePane(); vp === null || vp === document.getElementById('main-content')`;
    `null` means wide, or narrow before the first stamp, which the destination check covers) AND
    joined AND `document.visibilityState === 'visible'`. Focus is not required.
  - **drawer**: `App.gleepglorpDrawer.isOpen()` AND joined AND visible.
  - It re-evaluates on: `App.router.onRouteChange` (NOT `onCommit`: that fires in `applyShell`
    before the area mounts and before the final restamp), `onPaneIntentChange`, a `change` on its
    own `matchMedia('(max-width: 767.98px)')` (the shell's listener emits no event), the drawer's
    `onOpenChange`, `visibilitychange`, and every state change of the instance (a new
    `onEnter(fn)` hook added at `session-state.js`'s single choke point `enter()`, line ~91;
    `sessionChanged` reaches only the drawer's `onSessionChange` and is not enough).
  - **Leaving sends `off` at once; entering waits.** A true → false edge is sent SYNCHRONOUSLY
    inside the handler that detects it (notably the `onEnter('joining')` call, which runs inside
    `openConversation` (`session-state.js:158-163`) before `session-flow.js:121`/`:162` send the
    `join`), so `viewing off` precedes the `join` on the wire. Otherwise the server would still
    see viewing true when it handles `join Y` and mark Y from `show(Y)`, wrong when Y is never
    displayed (X → Y → quickly Z). Only the false → true edge is coalesced into one microtask, so
    a transient `true` during a commit (`setPaneIntent` runs provisionally before the mount and
    again at the end) is never sent: a mark cannot be undone, and an early `off` is always safe.
    The controller evaluates once when created (the Chats instance is created lazily, after the
    first commit). Its header comment states the rule.
  - It sends `{"action":"viewing","on":v}` on its instance's socket only when `v` differs from
    the last value sent; "last sent" is not updated while the socket is closed. A hook in
    `sock.onopen` placed AFTER the supersede guard (`socket.js:63`, `if (sock !== ws) {
    sock.close(); return; }`: a superseded socket must not send through the shared send) and
    BEFORE the drawer's early `drawerOnOpen()` return at `socket.js:98` and the Chats branch's
    early paths, resets "last sent" and re-sends `on: true` when `v` is true (the server forgot the socket; a fresh socket
    has *shows* None, so a re-send before the re-join marks nothing and the post-join mark covers
    it). Nothing is sent on a closed socket.
  - When `v` flips, the controller calls back into the instance's list render
    (`ctx.renderChatsList()`) so the cosmetic layer (below) updates at once; `instance-render.js`
    reads `ctx.viewing.isViewing()` at render time (the controller is created before the first
    render; no circular dependency). For the drawer profile the render callback is a no-op.
- [ ] DD4a holds unchanged: the idle rule (`session-state.js:294-311`, `session-flow.js:207-215`)
  is not edited. At 768 px and wider, arriving at Chats with nothing open opens `list[0]` and
  that chat is read (server marks it after `session_joined`). Below 768 px nothing is read until
  a chat's pane shows.
- [ ] Drawer catch-up (DD6): on every socket open after the first (an open counter: the drawer's
  first open is at mount, even on Chats), and on the drawer's first open, the drawer instance
  calls `App.store.get('sessions', {force: true})`. (Chats already re-lists on every open.) The
  extra REST call is accepted: update the `store.js:42` comment that says there are no extra
  REST fetches, and grep the browser tests for assertions counting `/api/chat/sessions`
  requests (`tests/browser/test_store.py`'s `seen == []` runs without a reconnect or drawer open;
  confirm any other).

### Row from `unread` (DD8, DD9 row)

- [ ] `toSessionSummary` maps `unread: !!s.unread` and `reply_seq: s.reply_seq || 0` and no
  longer maps `turn_seq` (9 mapped fields: `id, agent_name, title, created_at, updated_at,
  platform, busy, unread, reply_seq`). `store.js`'s header documents that row shape.
- [ ] `instance-render.js` computes each row's `activity`: `'working'` when `busy`; else `'new'`
  when `unread` and NOT (this row is the chat the instance has `joined` — `state().id` while the
  state is `joined`, never `boundId()`, which also returns the `joining` id — and the instance is
  viewing: the DD6 cosmetic layer); else none. `chat-activity.js` and its `static/index.html` script tag are
  deleted; nothing references `App.chat.activity`.
- [ ] `App.ui.listPane`: `ACTIVITY_TEXT['new']` is `', Unread'`; a `new` row's title is semibold
  (a CSS rule keyed on the row's `new` state, e.g. `.ui-list-pane-row:has(.ui-list-pane-activity--new)
  .ui-list-pane-title { font-weight: 600 }` or a row class set by `patchActivity`; it must
  update on `setItems` patches). The chats row's title element is `.ui-list-pane-label` (not
  `-title`), so the rule is e.g. `.ui-list-pane-row:has(.ui-list-pane-activity--new)
  .ui-list-pane-label { font-weight: 600 }`, placed with the activity rules (`:has()` is already
  used in `components.css`); the comment at `components.css:~830` ("New reply") follows. The dot
  and ring are unchanged. `docs/ui-control-inventory.md`
  rows for the list pane and the Chats history row say ", Unread" and the semibold title
  (M38 F1). Static guards pass (`tests/test_ui_guards.py`, `tests/test_token_definitions.py`,
  `tests/test_design_tokens_a11y.py`).

### Retire `turn_seq` (DD8)

- [ ] `_session_to_list_payload` (app.py) and `_session_summary` (api.py) drop `turn_seq` (WS 15
  → 14 keys); `the_one/sessions/_locks.py` deletes `_BOOT_ID`, `_turn_counts`, `turn_seq()` and
  the counter bump (the `finally` keeps the hook and the end notify); `the_one/sessions/__init__.py`
  drops the export; unused imports go (`secrets` etc.). `grep -rn "turn_seq\|_turn_counts\|_BOOT_ID" the_one/`
  is empty except history notes in `agents.md` that say it was retired.
- [ ] `the_one/agents.md`: lines ~1843-1846 (the `_turn_counts` seam, "kept until Leg 3", the
  client bullet) are rewritten to describe the `unread`-based client and the viewing controller;
  the store row shape follows.

### Tests (DD8 list, DD11)

- [ ] Updated deliberately:
  - `tests/test_web_list_sessions_projection.py` (15 → 14 keys; rename the shape test again,
    drop `turn_seq` from its field group);
  - `tests/test_db_api.py:3952,3957` (REST keys);
  - `tests/test_track_turn.py:21,39,45,255-256` (no counter; keep the hook tests);
  - `tests/test_track_turn_guard.py:3` (docstring);
  - `tests/test_inbound_session_updated.py:211-293` (it asserted connector turn counts: assert
    instead that a connector turn leaves `reply_seq` 0 / `unread` false);
  - `tests/test_store_static.py:118-121` (replace the `turn_seq` regex with `unread`/`reply_seq`
    ones; `count(": s.") == 7` STAYS 7: `busy` and `unread` are written `!!s.x` and do not match
    `: s.`; the seven are the six plain fields plus `reply_seq`);
  - `tests/browser/test_flow_gleepglorp_drawer_chat.py:368-369` (`acts == ["start_session"]`
    after the drawer joins now also sees `"viewing"`: filter it or extend the expectation; the
    `[]` assertions at 154, 221, 359, 363, 397 and `["join"]` at 402 hold);
  - `tests/browser/test_store.py:334-338` (client key set gains `unread`, `reply_seq`, loses
    `turn_seq`; `fetched == primed` compares the primed keys, now including the two);
  - `tests/browser/test_seeders.py:82` (pops only what the REST row still has);
  - `tests/browser/test_flow_chat_row_status.py`: delete the `App.chat.activity` state-machine
    test (:182-215). The tests at :75 and :100 drive turns through connector DMs (`_dm`,
    `_two_chats`), and connector chats never get `unread`: invert the new-reply assertions
    there (a connector chat never shows the dot; the working ring still shows), and move the
    positive web-chat new-reply coverage to the new `chats-list` file. Any remaining ", New reply"
    expectation (:92, :159) becomes ", Unread" only where the chat is a web chat. Rename over
    delete-and-re-add where the intent survives;
  - `tests/browser/test_ui_list_pane_activity.py:76,103` (", Unread"; add the semibold
    assertion);
  - `tests/browser/test_ui_list_pane_chats_contract.py:126,130` and
    `tests/test_design_tokens_a11y.py:1143-1151,1201-1202` only if the slot classes or activity
    CSS they pin change.
- [ ] New lane `chats-list` (DD11): glob `test_flow_chats_list_*.py` in `scripts/run-tests.sh`;
  `chats_files()` subtracts it; `LANE_LIST`, `CANON_LANES`, `BUDGET` (provisional 300 s, noted
  as provisional), the help text, the `chat` alias (`:332`, and the alias list in the error text
  `:573`) include it, as do the header comments (~:23-31) and the help text (~:100);
  `tests/test_run_tests_lanes.py` (`LANES` :24-50; the chats-split assertion :203, where
  `_lane_files("chat")` is the `chats_pat` expansion and so must now equal `chats` ∪ transcript ∪
  widgets ∪ gg_chat ∪ the `chats-list` set; the unknown-lane string :321-322; plan/budget tests
  :348-358) updated; no other lane's glob overlaps (`shared` subtracts all of `chats_pat`); the
  lane named in
  `CLAUDE.md`'s "Per-area browser test lanes" paragraph and `the_one/agents.md`'s lane bullet
  (~:3100) and budget-history note (~:3098).
- [ ] `tests/browser/test_flow_chats_list_unread.py` (new; through `_nav.py`, `_chats.py`, never
  raw hashes), using the mock provider with a reply delay, covers:
  1. a reply that finishes while window A is on Settings marks the row unread (dot, semibold,
     ", Unread") in window B, a separate credentialed context (`credentialed_context`), which
     entered Chats by deep link to another chat;
  2. window A opening the chat clears the row in B without a reload;
  3. a reply that finishes while the chat is on screen in A never shows the dot in A or B
     (first wait positively for the row's store `reply_seq` to advance, then assert no dot;
     otherwise the assertion passes before the reply lands);
  4. a reload of B keeps the unread row (same positive-wait rule);
  5. a server restart on the same data directory and port keeps the unread row in B after it
     reconnects. Seam: `_spawn_app` (`tests/browser/conftest.py:220-311`) gains keyword-only
     reuse arguments (`data_dir=`, `port=`, `credential=`) that skip the `mkdir`, the seed and the
     credential write/registration (a new credential would invalidate the session cookie, which
     is an HMAC over the credential's secret); a function-scoped fixture `app_restartable` yields
     a handle with `base_url`, `data_dir` and `restart()` (SIGTERM, wait, respawn with the same
     stored env, ready-poll) and its teardown kills the handle's CURRENT process. The cookie and
     credential stay valid across the restart, so no re-handoff. Assert on the row after the
     socket's 2 s reconnect, never a fixed sleep;
  6. the drawer: a GleepGlorp reply that finishes with the drawer closed is unread (observe the
     store row, `App.store.peek('sessions')`, or REST: GleepGlorp chats are ordinary list rows);
     opening the drawer clears it. Window A must not enter Chats in between (the idle rule would
     open and read `list[0]`, DD4a);
  7. at 767 px wide, arriving at Chats does not read the newest chat until its pane shows; at
     768 px and 1440 px it does (DD4a); and crossing 767 → 768 with a chat bound and the list
     showing marks it (the controller's own `matchMedia` listener). Resize with
     `page.set_viewport_size` (as `test_flow_narrow_panels.py:108`);
  8. visibility: emulate the page hidden and back (the pattern in
     `tests/browser/_widget_harness.py:146-156`): `viewing off` is sent, a reply that lands while
     hidden is unread, and `viewing on` on return marks it read; a visible but unfocused page
     still counts as viewing;
  9. the frames: `_chats.chat_frames` shows `viewing` sent on change only; on a chat switch
     inside Chats the order is `viewing off`, then `join`, then (after `session_joined`)
     `viewing on`, with no `on` between the `join` and its `session_joined`; a rapid X → Y → Z
     switch where Y and Z were unread ends with only Z read; and `on` is re-sent after a socket
     reconnect.
  Each test asserts no error banner. If a case is already covered by a unit test and is slow in
  the browser, say so and drop it with the reason.

### Visibility probe (DD4 premise)

- [ ] `scripts/webkitgtk_probe.py` gains `--backend {x11,wayland}` (when given, it sets
  `GDK_BACKEND` to it in `pin_environment()` (line ~129) instead of deriving from `DISPLAY`; the
  default stays as today) and a `--visibility-probe {iconify,hide}` mode that runs after
  `run_setup` and before the key phase, driven by `GLib.timeout_add`: it reads
  `document.visibilityState` with `run_js`, iconifies (`Gtk.Window.iconify()`) or hides
  (`hide()`) the window, waits up to 3 s, reads it again, restores, reads it a third time, and
  writes the three values plus a `visibilitychange` count (a counter installed by a document-start
  `UserScript`) into `out["visibility"]` (not `__probeReport`, which is read once at the end).
  The report also records the GDK display class (`type(Gdk.Display.get_default()).__name__`), so
  the backend is measured, not assumed. A `parse_args` test covers the new flags
  (`tests/test_webkitgtk_probe_safety.py` only parses explicit argv; no test pins
  `GDK_BACKEND`). The safety refusals (8484/8485, default data dir) stay.
- [ ] The probe is run against a scratch instance (port 8490+, checked free with `ss -ltn`,
  scratch data dir under `$HOME`, credential minted, stopped by recorded PID) for each of
  {x11, wayland} × {iconify, hide}, and the four results are recorded in the flight log, with
  which backend the desktop app gets when unpinned on this host (`WAYLAND_DISPLAY` and
  `DISPLAY` both set; GTK prefers wayland; measured by an unpinned run's display class). A
  wayland iconify that leaves `visibilityState` visible is the expected DD4 outcome (Wayland has
  no minimized state); record it as such. No app code changes on the result: DD4's fallback
  (a webview that never reports hidden keeps viewing; a missed dot, never a stuck one) is the
  accepted outcome; the Alignment flight walks it. Windows is not available on this host:
  record "not probed; Alignment flight".

### Gates

- [ ] `ruff check` / `ruff format --check` clean; static guards; `THE_ONE_TEST_NETNS=1 make
  test-unit` green (squawk 0465 accepted only if it passes in isolation); browser lanes with
  `THE_ONE_TEST_NETNS=1`, one at a time: `chats-list`, `chats`, `gleepglorp-chat`, `routing`,
  `shared`, and `THE_ONE_REQUIRE_WEBKIT=1` for `contracts-overlay`, `contracts-controls` and
  `layout`. Report each lane's wall time. No JS module over 800 lines.

## Verification Steps

- `grep -rn "turn_seq\|_turn_counts\|_BOOT_ID\|App.chat.activity\|chat-activity\|New reply" the_one/ tests/ scripts/ docs/`
  returns only deliberate history notes.
- The new browser file and every updated file pass; the lanes above pass; times recorded.
- `PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane chats-list --list` lists the new
  file and `--lane chats --list` does not.
- The probe's four JSON results are pasted (trimmed) into the flight log.
- Falsification: make the Chats profile ignore `visibilityState` → test 8 fails; let `joining`
  count as viewing → test 9 fails; drop the 767/768 media listener → test 7 fails; report yes/no
  per new test.
- The verification grep also covers `docs/ui-control-inventory.md:95,97` and the
  `components.css` comment.

## Implementation Guidance

1. **Server retirement first** (`turn_seq`, `_turn_counts`, `_BOOT_ID`), with the unit pins,
   while keeping the client compiling: `toSessionSummary` switches in the same step.
2. **Row**: `toSessionSummary`, `instance-render.js` activity, delete `chat-activity.js` and its
   tag, `list-pane.js` text, CSS semibold, inventory, store header. Run the list-pane and row
   tests.
3. **Viewing controller** in `chat-viewing.js` (script tag where `chat-activity.js` was,
   `index.html:102`; it needs `App.router`, `App.shellPane`, `App.gleepglorpDrawer` only at call
   time); add `onEnter(fn)` to `session-state.js` (341 lines); the factory creates the controller
   with its profile, socket send function, state getter and render callback, before the first
   render; `socket.js` calls it at the top of `onopen`; `instance.js` keeps only wiring lines.
4. **Drawer catch-up.**
5. **Lane** and the new browser file (with the restart seam).
6. **Probe** changes and the four runs.
7. **Docs**, then the gates.

## Edge Cases

- **A window with both instances**: the drawer is hidden on Chats (`canShow`), so at most one
  instance per window views. Entering Chats fires the drawer's `onOpenChange(false)`.
- **Joining state**: `boundId()` returns the id while `joining`, but the controller gates on
  `joined`. Sending `on` while joining would make the server mark the chat its *shows* still
  names (the previous one): e.g. on Settings with X bound and unread, Jump to Y → `joining(Y)` →
  an early `on` marks X. Gated on `joined`, `on` arrives after the server's `show(Y)`.
- **A degraded chat** is shown and counts as viewing (the server tracks degraded *shows*). A
  degraded join uses the same `enter('joined')` (`session-state.js:235,243`), so the gate
  covers it. The one exception, a degraded empty join arriving while `starting`, goes to
  `pending`: the server calls `show` but the client stays not viewing (harmless).
- **Fill mode** covering the pane still counts as viewing (DD4; accepted).
- **Hidden tab**: `visibilitychange` to hidden sends `on: false`; back to visible sends `on: true`
  and the server marks the chat.
- **Narrow window resize**: crossing 768 px re-evaluates (list-only view → not viewing).
- **Connector rows** never have `unread` true (server), so they never show the dot.
- **Store rows from REST** (`jump-to.js:333`, `studio/agent-delete-dialog.js:43`) are unmapped
  server rows; they ignore the new keys.

## Files Affected

- `the_one/interfaces/web/static/js/areas/chat/chat-viewing.js` (new), `instance.js`,
  `instance-render.js`, `socket.js`, `chat-activity.js` (deleted)
- `the_one/interfaces/web/static/js/gleepglorp-drawer/chat.js`, `ui/list-pane.js`, `store.js`
- `the_one/interfaces/web/static/css/components.css`, `the_one/interfaces/web/static/index.html`
- `the_one/sessions/_locks.py`, `the_one/sessions/__init__.py`, `the_one/interfaces/web/app.py`,
  `the_one/interfaces/web/api.py`
- `scripts/run-tests.sh`, `scripts/webkitgtk_probe.py`
- Tests listed above; `tests/browser/test_flow_chats_list_unread.py` (new);
  `tests/browser/conftest.py` (restart seam)
- `docs/ui-control-inventory.md`, `the_one/agents.md`, `CLAUDE.md` (lane paragraph)
- The flight log

## Citation Audit

From a read-only survey of the working tree (Legs 1-2 applied, uncommitted), 2026-12-05; every
line above was cited by that survey with its snippet. Spot-checked by the Flight Director:
module sizes (`wc -l`), `docs/ui-control-inventory.md:95,97` (", New reply", "new-reply dot"),
system `python3` with `gi`/Gtk 3.0 importable, `DISPLAY=:0` and `WAYLAND_DISPLAY=wayland-0` set
(WSLg) - verified. The Leg 2 server facts (`_viewing.viewing_action` re-marks on a repeated
`on: true`; `show()` marks after the reply frame when viewing; `forget` on disconnect) were read
in `the_one/sessions/_viewing.py` - verified.

Design review (Developer, Sonnet, 2026-12-05): approve with changes, all applied. Additionally
verified: `App.router.current()` returns `{route, destination, area, sub}`; `onCommit` fires in
`applyShell` before the mount; `setPaneIntent` (`router.js:514`) is the only pane-intent writer
and is de-duplicated; `visiblePane()` returns `#app-sidebar`, `#main-content` or `null`;
`session-state.js` `enter()` (~:91) is the single state choke point with no listener today;
`sessionChanged` (`session-flow.js:412`) reaches only the drawer's `onSessionChange`; the session
cookie is an HMAC over the credential secret (`middleware._verify_session_cookie_value`); no test
pins the script list or `chat-activity.js` (`tests/test_index_asset_cache_busting.py` checks only
`chat.js`/`send.js`); the chats row title is `.ui-list-pane-label`; `tests/behavior/` has no pins
on the retired names; no JS file near 800 lines.
