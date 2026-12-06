# Flight Debrief: Unread that lasts

**Date**: 2026-12-06
**Flight**: [Unread that lasts](flight.md)
**Status**: completed
**Duration**: 2026-12-05 - 2026-12-06
**Legs Completed**: 4 of 4
**Plugin version**: 1.2.4
**PR**: #415 (draft; flight commit `17a6694e`)

## Outcome Assessment

### Objectives Achieved

A web chat that gets a reply while the operator is not looking at it now stays unread until
they read it, across reloads, server restarts and every open window. The server decides:
the turn-end hook records the reply as unread unless a connected window is viewing that chat
(checked under the write lock). Reading a chat in the Chats pane, in the GleepGlorp drawer, or
through `POST /api/chat/sessions/read` clears it everywhere by the existing `sessions_changed`
push, without touching `updated_at`. The Chats rail item shows the unread web-chat count on
every destination ("99+" cap, hidden at 0, part of the link's accessible name). The per-tab
in-memory baseline (`chat-activity.js`, `turn_seq`, `_turn_counts`, `_BOOT_ID`) is gone.

Verification:

- Flight review: Code Reviewer and Accessibility Reviewer both `[HANDOFF:confirmed]`; two
  non-blocking items fixed (`clear_unread` gained `platform IS NULL` with a falsified test;
  `.ui-rail-badge` joined `_FILL_SITES`).
- Behavior test `chats-unread-lasts`: 15/15 checkpoints pass
  ([run log](../../../../tests/behavior/chats-unread-lasts/runs/2026-12-06-03-44-12.md)), with
  two apparatus reruns (below). Clearing reached both windows 0.3-0.5 s after the read
  trigger; unread appeared about 0.3 s after `reply_seq` rose.
- Debrief test run at `17a6694e` (see Test Metrics): unit 12805 passed / 15 skipped / 0
  failed; browser `--parallel 3` 25 of 26 lanes green, the one failure an unrelated
  known-class flake that passed alone.

### Mission Criteria Advanced

- **A new reply stays unread until the operator reads it**: delivered (survives reload and
  restart; behavior-test checkpoints 3-6).
- **Reading a chat clears it everywhere**: delivered (checkpoints 7, 12, 14), including the
  drawer and the bulk route Flight 2's "Mark N read" will use.
- **Only web chats count**: delivered (`platform IS NULL` in every read-state statement; the
  inbound connector path passes `record_reply=False`).
- **The Chats rail item shows the unread count**: delivered.
- **Upgrading starts clean**: delivered (migration v60 starts every chat read).
- Not this flight: search, narrowing and sorting, "Mark N read" on shown chats (Flight 2);
  keyboard, contrast and smallest-window criteria advanced for the rail badge only.

## What Went Well

- **Design review caught the expensive bugs before code.** Two Architect cycles on the flight
  (auto-open as a read, the resume path outside `track_turn`, the viewed check under the lock,
  the degraded join as *shows*, `/reset` through `clear_unread`) and Leg 3's two design-review
  cycles (a `viewing on` during `joining` would have marked the previous chat; the coalesced
  `off` trailed the `join` on the wire). Both Leg 3 issues would have shipped as intermittent
  stuck reads.
- **Make room first (Leg 1).** A pure move verified block by block against its source, tiered
  low-risk correctly, gave Leg 2 the reserve it needed; the reserve was trimmed to actuals in
  Leg 4 (`schema.py` 3467, `app.py` 4057).
- **Counter-with-clamp.** `read_seq = MAX(read_seq, MIN(seen, reply_seq))` makes every read
  race-safe against a reply landing mid-click and keeps reads off `updated_at`; Flight 2's
  "Mark N read" inherits it.
- **Falsification.** Operator-approved breaks of the server (viewed branch, cancel rule,
  clamp), client (three viewing safeguards) and rail (accessible name, count source) tests all
  failed as they should; restored files were checked byte-identical by sha256.
- **The behavior test's apparatus.** One long-lived Playwright driver holding two Chromium
  processes, a restartable scratch instance, window markers for "without a reload", and
  REST-timestamped sampling made every time bound judgeable; the Validator's evidence asks at
  `[READY]` shaped the run.
- **Unit tier time held** at about 184 s (N=4) despite 418 more tests than Mission 37
  Flight 2, at a load of 7-12.

## What Could Be Improved

### Process

- **Probe environment premises at planning time.** DD4 rested on the webview reporting a
  minimized window as hidden; the probe ran in Leg 3 and showed iconify leaves
  `visibilityState` visible on x11 and wayland (only a tray hide reports hidden). It was a
  read-only `webkitgtk_probe.py` run that could have been done while writing DD4, turning the
  fallback into a decision made in advance. Windows (WebView2) is still unprobed.
- **Apply the shared-list rule when a boot-time load is added.** DD9's boot
  `App.store.get('sessions')` broke two pins (`test_store.py`, `test_flow_jump_to.py`) and
  pulled in four extra lanes; the squawk 0334 grep should have run when the design added it.
- **Behavior-spec rows that split an action from its wait point** (steps 10/11) let the
  Executor's two scripts leave a 12.6 s gap, so the 5 s bound went unsampled and needed a
  rerun. Step 13's send during `joining` also needed a rerun. Both are spec wording, not
  product faults; the Validator's seven notes are in the run log.

### Technical

- **No size headroom.** `db/schema.py` and `interfaces/web/app.py` sit at their ceilings, and
  `repositories.py` and `api.py` are close. Flight 2's migration (v61) and routes go in new
  modules from its first leg.
- **Module-level viewing registry** (`_viewing._state`, keyed by `id(ws)`) is safe only
  because `forget` runs in the socket handler's `finally`; a leaked entry counts as a viewer
  (a missed dot) and a reused `id` could match it. A keyed-object registry or a liveness check
  in `remove_socket` would remove the assumption.
- **Single turn-end hook slot.** Deliberate, to keep `_locks.py` DB-free; it cannot take a
  second consumer. If Flight 2's search index needs turn-end maintenance, make the slot a
  registry rather than stacking.
- **`mark_read` holds the global write lock for up to 5,000 updates** in one transaction;
  measure it at Flight 2's 1,000-chat scale and chunk or batch it if needed.
- **Three paths into `record_reply`** (the hook, `record_resume`, the routine timeout); a new
  turn path needs the same care.
- **Import-cycle proxies.** `chat_read_api.py` (`_ApiModule.__getattr__`) and
  `_sessions_push.py` (lazy `app` lookups) both work around helpers owned by `api.py`/`app.py`.
- **Eight `_viewing_reg.show(...)` call sites** in the websocket loop; a single binding
  function would keep the next frame from adding more, and a test enumerating bind paths would
  stop a new one silently skipping `show`.

### Documentation

- Promote to `the_one/agents.md` "Project Conventions": the injected turn-end hook seam and its
  single-consumer limit; the client presence rule ("leave synchronously, enter coalesced, gate
  on the post-ack state") with the `off`, `join`, `on` wire order as a protocol invariant; the
  restartable-app browser fixture; the sync-Playwright rule (wait with
  `page.wait_for_timeout`, never `time.sleep`, or socket events are not delivered), now only in
  the flight log; the persistent-navigation badge pattern (`aria-hidden` count, `aria-label`
  on the link while n > 0).
- List the accepted-loss edges in one place: shutdown cancel during the hook's write; a routine
  interrupted by quitting; fill-mode cover counts as viewing; a minimized desktop window keeps
  viewing.
- The app guide is at 593 of 600 words; any Flight 2 sentence needs a trim.

## Test Metrics

All from the debrief Developer's fresh run at `17a6694e` (2026-12-06). **The host was never
quiet** (another project's release self-test held the 1-minute load at 6-18), so every timing
here is loaded-host reference only; nothing is re-budgeted from it.

- **Unit tier** (`THE_ONE_TEST_NETNS=1 make test-unit`, N=4): 12805 passed, 15 skipped, 0
  failed, 0 flakes; 184 s (pytest). Mission 37 Flight 1's clean N=4 readings were 180.6 s and
  212.4 s at 12353 tests; Mission 37 Flight 2's 12387 tests took 761.7 s at load 14. The tier
  grew 3.4% in tests and did not slow. Squawk 0465 (5 failures in
  `test_self_configuration_surface.py`) hit Leg 1's run only.
- **Browser tier** (`make test-browser`, `--parallel 3`): `PARALLEL_RESULT rc=1 total=3059s
  lanes=26 failed=gleepglorp-kinds`. Mission 36 Flight 5's quiet gate was `rc=0 total=2736s
  lanes=23`. Per-lane deltas are within about 2-8% (routing 666 s vs 654 s, agents 665 s vs
  615 s, gleepglorp-chat 242 s vs 243 s), so the boot `get('sessions')` on every page shows no
  measurable cost; `chats` read 423 s (Leg 3 solo 361 s, Leg 4 solo 433 s). `layout` (692 s)
  is now the longest lane, 28% over its solo readings.
- **The one failure**:
  `test_flow_gleepglorp_fill_provider.py::test_a_change_across_key_taking_types_empties_the_key_and_save_stores_none`,
  `KeyError: 1` in `_fills(w)[fid]` (`test_flow_gleepglorp_fill.py:543`): the helper indexes
  the fill list before the fill exists, the squawk 0406 race class. It passed alone (4.6 s).
  Unrelated to this flight.
- **New `chats-list` lane**: 85 s (13 passed) under load, against a provisional 300 s budget
  (Leg 3 solo 65 s, Leg 4 solo 79 s). A quiet reading should support about 120-150 s; keep 300 s
  until one exists.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| `_viewing.show()` called after the reply frame, not at every `session =` assignment (Leg 2) | The mark must follow the frame anyway; the only exposure is a missed dot. Reviewer confirmed every bind path calls it. | No: add a test that enumerates bind paths |
| Viewing gate on `joined`, synchronous `off` before `join`, coalesce only false-to-true (Leg 3) | Design review found `viewing on` during `joining` marked the previous chat, and the coalesced `off` trailed the `join` | Yes: document as a protocol invariant |
| Rail link carries an `aria-label` while n > 0 (Leg 4) | The hidden run alone computed "Chats , 1 unread" (the tabs-indicator lesson) | Yes: the badge pattern |
| `test_schema_frozen_imports.py` allow-list and parametrize for the new module (Leg 1) | The guard was not in the leg's consumer list | No |
| Two pins adjusted for the boot `get('sessions')` (Leg 4) | DD9 made the `'sessions'` cache warm on every page | Yes: new store consumers assume it warm |
| Behavior-test checkpoints 11 and 13 rerun | Apparatus timing (an unsampled bound; Enter during `joining`, which `send.js` drops by design) | Fold into the spec wording |
| Behavior-test checkpoints batched per Executor turn (4-5, 7-8, 9-11, 13-14) | Saved round trips; each step's evidence captured before the next action | Yes, when no live re-observation is needed |

## Key Learnings

- **Record state where the event finishes, under the lock, and have clients read it.** It
  replaced a per-tab heuristic with one durable fact and removed a whole class of "seen value"
  bugs; reads became idempotent and race-safe through the clamp.
- **Client-reported presence needs an asymmetric rule.** A wrong "on" marks something read and
  cannot be undone; a wrong "off" only costs a missed dot. Gate "on" on the acknowledged state
  and send "off" first.
- **A minimized desktop window is still "visible" to the webview** on Linux. The missed-dot
  case is reachable by ordinary use (open a chat, minimize, a reply lands). Flight 3 should
  walk it with the operator on each platform.
- **Enter pressed right after opening a chat is silently dropped** (`send.js` drops sends during
  `joining` and keeps the text). It pre-dates this flight; the behavior test exposed it.
- **One resumed turn can bump `reply_seq` twice** (sign-in pause, then resume), and DD4a means
  the newest chat is read at app start. Both are operator-model questions for Flight 3.

## Methodology Observations

Installed mission-control plugin 1.2.4 throughout.

1. **agentic-workflow, Phase 2b (falsification) and Phase 2d (PR).** The session's auto-mode
   permission classifier refused two actions the workflow expects: Leg 3's falsification edit
   (deliberately breaking a safeguard) and `git push` before the draft PR. Expected: the
   operator's flight-level approval of falsification, and the workflow's "open a draft PR",
   to be actionable. Cost: two round trips to the operator (the push waited about two hours of
   wall time, through the behavior test), and Phase 2d's "open a draft PR" ran after the
   behavior test instead of before it. Not routed around in either case.
2. **behavior-test, Phase 4 (live mode).** In live mode every Executor and Validator turn
   ended with a hand-back saying the run had ended and asking to be resumed by SendMessage,
   despite the crew prompt's "you are resumed by SendMessage" rule; SendMessage did resume
   them, and the run completed. Cost: noise in every message and one lost Validator closing
   summary that had to be requested again.
3. **behavior-test, spec rows with a wait point after an action-only row.** The skill's "issue
   the trigger and begin polling from one script" rule covers "within N s of <an action>" in
   the same row, but not a wait-point row whose trigger is the previous row's action. Checkpoint
   11's bound went unsampled (a 12.6 s gap between the Executor's scripts) and needed a rerun;
   the Orchestrator worked around it elsewhere by sampling wait points from the same script as
   the preceding action.
4. **flight-debrief, Phase 3 (test metrics) with the project's quiet-host rule.** The crew rule
   requires a 1-minute load below about 1.0 before the browser run; another project on the host
   kept it at 6-18 for the whole debrief, so the run counts only as reference. The rule has no
   path for a host that never settles other than "run anyway and say so".
5. **flight, Phase 4 (premise audit).** DD4's empirical premise (the webview reports a
   minimized window hidden) was recorded as unverified and scheduled as Leg 3 work rather than
   verified before the DD was locked, as the skill asks. The probe was cheap and read-only;
   verified at planning, the fallback would have been a decision rather than a discovery.

## Recommendations

1. **Flight 2 starts in new modules.** Put the v61 migration, the search route and any socket
   change in new modules from leg 1; no ceiling has room. Decide up front whether search-index
   maintenance needs the turn-end hook (if so, make the slot a registry).
2. **Flight 2's "Mark N read" reuses `POST /api/chat/sessions/read`** with the `reply_seq` of
   each shown row, never "all unread now"; derive N and the rail count from the same
   `'sessions'` store rows so they cannot disagree; measure and, if needed, chunk the bulk
   write at 1,000 chats.
3. **Filter titles, agents and unread client-side from the pushed list; ask the server only
   for message-text hits** (ids intersected client-side), keeping one list shape and the
   store as the source of the count. Measure the blob scan against the 1-second target before
   reaching for FTS5.
4. **Flight 3 walks the minimized-window case** on each platform (Linux x11/wayland, Windows
   unprobed), and decides between accepting it, a desktop-shell window-state signal into
   `chat-viewing.js`, or an idle heuristic. Also walk Enter-during-open and the
   newest-chat-read-at-start behavior.
5. **Probe environment premises at planning time**, and run the shared-list grep when a design
   adds a boot-time load.

## Action Items

- [ ] Squawk 0467: fix the `gleepglorp-fill` test helper race (`_fills(w)[fid]` read before
  the fill exists; squawk 0406 class).
- [ ] Squawk 0468: apply the Validator's seven notes to `tests/behavior/chats-unread-lasts.md`
  (and address the probe chat by id).
- [ ] Squawk 0469: promote the patterns and the accepted-loss list above to
  `the_one/agents.md`.
- [ ] Squawk 0470: re-budget the `chats-list` lane from a quiet `--parallel 3` reading.
- [ ] Flight 2 design: recommendations 1-3.
- [ ] Flight 3 (HAT): recommendation 4.
