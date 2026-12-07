# Flight: Alignment

**Status**: completed
**Mission**: [Chats You Can Keep Up With](../../mission.md)

## Contributing to Criteria

This flight does not add new features. It is where the operator confirms, in real use, every
criterion Flights 1 and 2 delivered. It also settles the questions those flights left for a
person to decide. Any fixes made along the way are its only code.

- [x] A new reply stays unread until the operator reads it (reload, server restart, app restart)
- [x] Reading a chat clears it everywhere (two windows, the GleepGlorp drawer)
- [x] Only web chats count (explained, unit-tested; routine runs walked by the operator)
- [x] The Chats rail item shows the unread count
- [x] The operator can find a chat by what was said in it
- [x] The operator can narrow and sort the list
- [x] Mark read acts on what is shown
- [x] Every new control works by keyboard and screen reader (keyboard walked; screen reader by
  review)
- [x] Every new control meets the contrast gates in both themes
- [x] Everything fits the smallest supported window (desktop 640x360 and narrowest browser)

---

## Pre-Flight

### Objective

The operator uses the unread state, the rail count and the Search and filter panel in a real
app, one step at a time. They do it in their Windows browser and in the Linux desktop window,
against a throwaway instance with about 200 made-up chats. The flight is done when the
operator is satisfied with every step and has decided each open question the two flights
carried. Small look-and-feel fixes are made as they come up. Anything that adds behavior goes
through the fix-vs-feature gate.

### Open Questions

- [x] One broader session at the end, or a HAT per flight? → one session at the end
  (operator, 2026-12-06: "no per-flight HAT").
- [x] Where to check a reply landing while the window is minimized? → the Linux desktop window
  and the Windows browser only. The Windows desktop app is recorded as not checked, and
  nothing writes to the Windows drive (operator, 2026-12-06).
- [x] Anything the operator wants to try first? → "Nothing specific": walk everything, fix as
  we go (operator, 2026-12-06).
- [x] What should the operator see after an agent delete that only partly succeeded? → decided
  at walk step 13 (DD5): reword the error to "Some chats were deleted. Try again to finish."
- [x] When a reply lands in a minimized Linux desktop window, should the chat be marked unread?
  Accept, or add a signal? → decided at walk step 7: accept.
- [x] Should Enter, pressed while a chat is still opening, send or keep the text? → decided at
  walk step 8: accept as is.
- [x] Should the newest chat, opened automatically when the app starts, count as read? →
  re-confirmed at walk step 6: keep. The operator chose this on 2026-12-05 (DD4a); the walk
  showed it in practice.

### Design Decisions

**DD1. One interactive leg (`hat`), guided one step at a time.** The Flight Director presents a
single step and waits for the operator's report before the next.
- Rationale: the agentic workflow's interactive-leg protocol. This is the Mission 35 HAT
  shape, which worked.
- Trade-off: none worth naming. A second leg is added only if a fix becomes a feature (DD3).

**DD2. Environment: a throwaway instance, made-up data, no real data.**
- The instance is `the-one serve`.
  - Port 8490; check it is free with `ss -ltnp` first.
  - `THE_ONE_DEV_MODE=true`.
  - A scratch data directory under `$HOME`.
  - Started with `exec` from a scratch working directory, with its PID recorded and
    confirmed to own the port.
  - The credential is created with `the-one rotate-api-credential`.
  - The operator's Windows browser reaches it at `127.0.0.1:8490` through a handoff URL, minted
    fresh for each navigation that starts signed out.
- The Linux desktop window is `the-one app`. It shows on the operator's screen through WSLg
  (`DISPLAY=:0`, `WAYLAND_DISPLAY=wayland-0` present at planning; re-checked at walk start).
- Every process (`serve`, `app`, `quit`, `rotate-api-credential`) sets all three of
  `THE_ONE_DATA_DIR`, `THE_ONE_PORT=8490` and `THE_ONE_DEV_MODE=true`. `the-one quit` and
  `the-one app` without the port would contact 8484 (`main.py::_quit_command`;
  `interfaces/desktop/takeover.py::_select_port`). The leg's helper scripts carry this.
- One server per database: `app` runs only while `serve` is stopped. With `serve` up on the
  same credential, the app would only focus it and exit (`takeover._takeover`).
- Every agent is created with `chat_history_retention_days: 365`. The default of 30
  (`agent/config.py`) would purge the older seeded chats 24 hours after start.
- A browser window that must not read the newest chat enters by the Welcome deep link
  (`session-state.js` idle rules open `list[0]`).
- Never port 8484 or 8485, never the default data directory, and never `/mnt/c`.
- A Developer prepares the environment. No crew process imports `the_one` before
  `THE_ONE_DATA_DIR` points at the scratch directory; that was Flight 2's incident.
- Rationale: the safety rules, and the operator's choice above.
- Trade-off: the Windows desktop app (WebView2) is not walked.

**DD3. Fixes during the walk follow the agentic-workflow gate.**
- A look-and-feel fix is made inline by a Developer spawn, then re-verified at the same step.
- A change that adds or alters behavior is a feature. It is named as one out loud, gets a
  scoped design review, and becomes its own leg if the operator wants it now.
- A fix that touches more than one surface gets a lightweight Developer design review before
  the implementing spawn.
- Every fix pass runs `THE_ONE_TEST_NETNS=1 make test-unit` and the owning browser lane
  before it is re-verified.

**DD4. The contract the behavior specs depend on is frozen.** `tests/behavior/chats-unread-lasts.md`
and `tests/behavior/chats-search-filter.md` read:
- the testids `rail-chats`, `chat-row` (with `data-id`), `gg-corner-button`, `chats-search`,
  `chats-search-message-text`, `chats-search-note`, `chats-filter`, `chats-filter-bar`,
  `chats-filter-unread`, `chats-filter-az`, `chats-filter-agent`, `chats-filter-agent-menu`,
  `chats-filter-agent-item`, `chats-filter-clear`, `chats-filter-summary` and
  `chats-mark-read`;
- the rail link's accessible name "Chats, N unread";
- the row fields `unread` and `reply_seq` from `GET /api/chat/sessions`;
- the routes `GET /api/chat/search` and `POST /api/chat/sessions/read`.

A change to any of these during the walk re-writes the affected spec deliberately. It is not
an inline fix. Visible label text can change, with the spec updated in the same fix.

**DD5. The partly failed agent delete is decided by explanation, not reproduction.** No test
seam injects a failure partway through, and adding one is not worth it for one decision.
- What happens today:
  - The chats in the chunks that committed are gone from every window (`sessions_changed`).
  - The agent and its other chats stay.
  - The dialog stays open with Delete still enabled, and an error toast appears. A plain 500
    has no JSON detail, so it reads "Delete failed"
    (`static/js/areas/studio/agent-delete-dialog.js` `commit`).
  - Retrying finishes the delete (`SQLiteAgentStore.delete`; `_evict_partial_chats` in
    `interfaces/web/api.py`).
- The walk shows the operator a real agent delete that succeeds, then lays out the options:
  1. Accept as is.
  2. Change the toast to say some chats were deleted and that trying again will finish.
  3. Retry automatically once.

  The operator picks one. Option 2 is a text change on one surface. Option 3 changes behavior
  and goes through the feature gate.

**DD6. Carried questions are walked where they can be reproduced, and explained where they
cannot.**
- **Minimized window, Linux desktop (walk step 7).** Reproducible: open a chat, minimize the
  window, have a reply land, restore it. The chat is not marked unread, because WebKitGTK
  reports a minimized window as visible (Flight 1, Leg 3). The options are:
  1. Accept it.
  2. Send a window-state signal from the desktop shell into `chat-viewing.js`. This is a
     feature with a design review.
  3. Use an idle heuristic. Also a feature.
- **Windows browser.** The same steps are a control: Chromium reports a minimized tab as
  hidden, so the dot appears.
- **Enter while a chat is opening (walk step 8).** Explained, not walked.
  - `static/js/areas/chat/send.js` returns early in `joining` and keeps the text.
  - It cannot be hit by hand. Switching chats moves the typed text into the old chat's draft
    (`session-flow.js::switchDraft`), focus is on the list row, and `joining` lasts only
    milliseconds on a local instance. The options are
  to accept it, or to queue the send until the chat has joined. Queueing changes behavior, so
  it is a feature, though a small one.
- **The newest chat is opened, and so read, at start (walk step 6).** Reproducible, by making
  the newest chat unread and then reopening the app.
- **One resumed turn can raise `reply_seq` twice (end of walk).** This happens only when a
  Claude plan provider pauses to sign in and then resumes; it cannot be reproduced with the
  mock provider. It is explained, not walked. Unread is a yes/no per chat and the rail counts
  chats, so the operator sees no difference. The recommendation is to accept it.

### Citation Audit

Verified against the working tree at `e6e57c49`.

| Citation | Status |
|---|---|
| `static/js/areas/chat/chat-viewing.js` — viewing needs `document.visibilityState === 'visible'`, not focus (line 49) | verified |
| `static/js/areas/chat/send.js` — `if (st === 'idle' \|\| st === 'joining') return;` drops the send and keeps the text (line 122) | verified |
| `static/js/areas/studio/agent-delete-dialog.js::commit` — on `!r.ok` throws `e.detail` or "Delete failed", keeps the dialog open with Delete enabled, and calls `App.ui.flash(..., {error: true})` | verified |
| `interfaces/web/api.py::delete_agent` / `_evict_partial_chats` — evicts `partial_chat_ids` then re-raises | verified |
| `the_one/main.py::cli_entry` — `the-one app` opens the desktop window; `the-one serve` binds `settings.host:settings.port` | verified |
| `interfaces/desktop/shell.py` — the window's server uses `settings.port` (line 600), so `THE_ONE_PORT` and `THE_ONE_DATA_DIR` keep it on scratch | verified |
| `static/js/areas/chat/session-state.js` idle rules — Chats with nothing open opens `list[0]` (steps 0, 4, 6, 7) | verified (Architect) |
| `db/repositories.py::ChatSessionRepository.update` — every save writes `updated_at=now_iso()`, so a turn moves its chat to newest | verified (Architect) |
| `interfaces/desktop/shell.py::_on_closing` — closing the window on Linux hides it (tray, or `window_control._no_tray_hide`) | verified (Architect) |
| `agent/config.py::AgentConfig.chat_history_retention_days` — default 30; the purge loop runs again after 24 h | verified (Architect) |
| `static/js/areas/chat/session-flow.js::switchDraft` — the typed text stays with the old chat as its draft | verified (Architect) |
| `tests/behavior/chats-unread-lasts.md` Preconditions — seeding through `POST /api/providers` (mock), `POST /api/agents`, `PUT /api/gleepglorp`, `POST /api/chat/sessions` | verified |

### Prerequisites

- [x] PR #417 merged (`e6e57c49`); branch `flight/03-alignment` from it.
- [x] WSLg display present (`DISPLAY=:0`, `WAYLAND_DISPLAY=wayland-0`).
- [x] Port 8490 free and no `the-one` instance running (`ss -ltnp`, checked at planning).
- [x] The environment Developer's self-check passes (leg `hat`, Environment).
- [x] The operator is at the Windows desktop with a browser.

### Pre-Flight Checklist

- [x] All open questions resolved, or scheduled to a named walk step
- [x] Design decisions documented
- [x] Citation Audit complete
- [x] Prerequisites verified
- [x] Validation approach defined
- [x] Legs defined

---

## In-Flight

### Technical Approach

1. A Developer builds the environment (DD2) and runs a self-check. It reports the handoff URL,
   the PIDs and the seeded ids.
2. The Flight Director walks the operator through the `hat` leg's steps one at a time,
   recording each result in the flight log.
3. Fixes follow DD3. Decisions on the carried questions are recorded in the flight log as
   operator decisions.
4. After the walk, the Reviewer (Sonnet) and the Accessibility Reviewer cover any fixes. Then
   the closing gate runs:
   - `make gate` with `THE_ONE_TEST_NETNS=1`, `TEST_TIMEOUT=5400` and
     `THE_ONE_REQUIRE_WEBKIT=1`, on a quiet host;
   - or, if there were no fixes, only the owning lanes `chats-list`, `layout` and `chats`.
5. Commit, PR, land, debrief, then the mission debrief.

### Checkpoints

- [x] Environment ready and self-checked
- [x] Flight 1 surfaces walked (steps 1-8)
- [x] Flight 2 surfaces walked (steps 9-14)
- [x] Carried questions decided
- [x] Fixes reviewed and the closing gate green on every lane owning a touched file (the full
  gate was cut short at the operator's request; see the flight log)

### Adaptation Criteria

**Divert if**:
- The operator wants a feature that needs a schema, route or contract change (DD4). It becomes
  its own leg or a follow-up sortie, by the operator's choice.
- The WSLg desktop window cannot start. The desktop steps then run in the browser only and are
  recorded as not walked.

**Acceptable variations**:
- Steps reordered or merged at the operator's pace.
- A step accepted with a recorded residual.

### Legs

> **Note:** These are tentative suggestions, not commitments. Legs are planned and created one
> at a time as the flight progresses. This list will evolve based on discoveries during
> implementation.

- [x] `hat` - Guided walk of Flights 1 and 2 with the operator, fixing inline, deciding the
  carried questions

---

## Post-Flight

### Completion Checklist

- [x] All legs completed
- [ ] Code merged
- [x] Tests passing (owning lanes; see the flight log)
- [x] Documentation updated (no label changed; `docs/ui-control-inventory.md` documents
  `emptyAction.variant`)

### Verification

The operator's report at each walk step, recorded in the flight log. Operator decisions on the
carried questions are recorded there too, and any fix has a passing owning lane and review.
