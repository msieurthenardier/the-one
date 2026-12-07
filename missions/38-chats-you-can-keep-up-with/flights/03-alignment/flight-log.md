# Flight Log: Alignment

**Flight**: [Alignment](flight.md)

## Summary

The operator walked Flights 1 and 2 in a throwaway instance with 200 made-up chats, in the
Windows browser and the Linux desktop window (WSLg). Every step passed.

**The operator's decisions:**
- **Newest chat at start:** keep it counting as read.
- **Minimized desktop window:** accept that a reply landing there counts as read.
- **Enter while a chat is opening:** accept as is.
- **Double `reply_seq` raise:** accept.
- **Partly failed agent delete:** reword the error.

**Two HAT fixes, both reviewed:**
- The empty-list Clear button is now primary, with a gap above it.
- The partial-delete message now says "Some chats were deleted. Try again to finish.".

**Usage answer:** routine runs, and later triggered events, are the main use, and routine runs
worked as expected.

---

## Planning Notes

- **2026-12-06.** Designed at `e6e57c49` after Flight 2 merged (#417), when the operator said
  "merged, plan and implement the next flight".
  - Sources:
    - the mission's optional Flight 3;
    - the Flight 2 debrief's HAT action item: the narrow-window list, the Agent menu with
      counts, Mark read, search with accents, delete followed by a search, and the partly
      failed agent delete;
    - the Flight 1 debrief's Recommendation 4 and Key Learnings: the minimized window, Enter
      while a chat is opening, the newest chat read at start, and the double `reply_seq` raise.
- **Reconnaissance.** Each carried item was checked against the code at `e6e57c49`; all four are
  live.
  - Viewing still needs only `visibilityState` (`chat-viewing.js` line 49).
  - `send.js` line 122 still returns in `joining`.
  - The agent delete dialog still shows a generic error toast.
  - `reply_seq` behavior is unchanged.
  - None is retired.
- **Operator answers (2026-12-06).**
  - Check the minimized window on the Linux desktop window and in the Windows browser only. The
    Windows desktop app is recorded as not checked, and nothing writes to the Windows drive.
  - Focus: "Nothing specific"; walk everything.

---

- **Design review (Architect, Opus, 2026-12-06): approve with changes.** All 16 DD4 testids and
  7 citations checked out. Every fix below was applied to the flight plan and the leg.
  - **Four high-severity issues:**
    - `the-one quit`/`app` without `THE_ONE_PORT` contact 8484. Every command now sets the port,
      the data directory and dev mode through the helper scripts.
    - Welcome seeded before the unread turns would not be newest. Welcome is now seeded last.
    - The default 30-day retention would purge the older seeded chats after 24 h. Agents are
      now created with 365 days.
    - Step 4's second window would read the newest chat on arrival. Windows now enter by the
      Welcome deep link.
  - **Medium-severity issues:**
    - Closing the desktop window only hides it. The restart is now `quit-app` + `start-app`.
    - Step 8 cannot be reproduced by hand. It is now explained, not walked.
    - The desktop recipe now sets dev mode, waits for the port to be free and confirms the PID.
    - Each step now says which server runs it.
    - At least two unread chats are now seeded on Analyst, so step 12 has an N.
  - **Low-severity items:**
    - Step 7(b) is phrased as an expectation to record.
    - Connector chats are explained, not seeded.
    - Seeding details are pinned (an ISO offset, "marmalade" in the Long chat, unique Planner
      titles).
    - The 640x360 desktop minimum is checked at 7(c).
    - "Looks unavailable" replaces "disabled".
    - Five citations were added.
  - No second review cycle: the changes are corrections to the walk's setup and wording, not
    new design.

## Leg Progress

### hat

- **Environment ready (2026-12-06).** The self-check passed, and the Flight Director re-checked
  it.
  - `serve` is PID 3586363 on 8490, with data in `$HOME/the-one-hat-m38/data`.
  - There are 201 chats (200 seeded plus Welcome `f2eccdaa4a89`, which is newest and read).
  - Five are unread, each made unread by a real turn:
    - Analyst: Holiday cards #16, Team lunch #19;
    - Writer: Backup policy #17, Release notes #20;
    - Café Bot: Podcast outline #18.
  - Searches for quokka and marmalade each return their one chat.
  - The rail reads "Chats, 5 unread".
  - Helper scripts are in `$HOME/the-one-hat-m38/bin`.
  - Deviation: 201 rows, not "about 200". The five unread turns entered by Planner risk
    register, which stays read, because Welcome did not exist yet.
- **Step 0 [setup]: pass.** The operator, in the Windows browser, saw the app open on Welcome
  with no errors. The first handoff link expired before use; a second was minted.
- **Step 1 [count everywhere]: pass.** Five dots; the rail shows 5 on Chats, Agents, Library
  and Settings; the panel is collapsed; the look is right.
- **Step 2 [reply while away]: pass.** The operator saw the ring, then the dot, and the count
  rose to 6. REST agrees: the Slow chat `641c5438…` ("hi") has `unread=True`, with 6 unread.
- **Step 3 [reload → server restart]: pass.** After the reload: still unread, count 6. After
  `stop-serve`/`start-serve` (new PID 3624884 owns 8490): the page reconnected by itself, still
  unread at 6, with no errors.
- **Step 4 [two windows]: pass.** Window B (Ctrl+N, Welcome deep link) arrived showing the Slow
  chat unread at 6. When A read it, B's dot cleared and the count dropped to 5 with no reload.
- **Step 5 [GleepGlorp drawer]: pass.** With the drawer closed, the GleepGlorp chat got a dot
  and the count rose to 6 in both windows. Reopening the drawer cleared it in both.
- **Step 6 [app restart → newest chat at start], part 1: pass.**
  - Setup: `turn-and-leave` on Analyst "Roadmap review #1" (`37da539385e4`), which became
    newest and unread. Then `stop-serve` and `start-app` (PID 3625574 owns 8490).
  - The desktop window (WSLg) opened on Chats with Roadmap review #1 open and read, the other
    five still unread, and a count of 5. REST agrees.
  - `quit-app`, then `start-app` again (PID 3626062): REST shows 5 unread after the restart.
- **Step 6, part 2: pass.** After the real restart: the same five unread, count 5.
- **Step 7 (a) [browser minimized, desktop app serving]: pass.** The desktop window showed the
  dot and a count of 6 while the browser was minimized. On restore, the dot cleared in both
  windows.
  - The operator closed the desktop window by accident before (a). The app kept running, hidden
    (PID 3626062 still owned 8490). Relaunching `the-one app` with the same environment
    focused it (takeover, exit 0).
- **Step 7 (b), first try: a hidden window, not a minimized one.**
  - Under WSLg the desktop window's title bar has only a close (X) button, so the operator
    closed it. That hides the window while the app keeps running.
  - The browser got the dot: REST shows the Slow chat `12532bd0…` `unread=True`, with 6
    unread. So a hidden desktop window correctly does not count as viewing.
  - Relaunching `the-one app` showed the window on that chat, which read it (5 unread).
  - A minimize was not tried yet; retried with Win+Down or the taskbar icon.
- **Step 7 (b), second try (a real minimize from the taskbar or Win+Down): as expected.** No dot
  appeared in the browser. This is the known WebKitGTK behavior, now confirmed with a person's
  minimize under WSLg. The operator accepts it ("thats fine").
- **Step 7 (c) [smallest desktop window, 640x360]: pass.** The Chats list, the panel header,
  the icon bar and the rail count fit.
- **Back to `serve`.** `quit-app`, then `start-serve` (PID 3627472 owns 8490): 207 rows, 5
  unread.
- **Step 8 [Enter while opening]: explained; the operator accepts it as is.**
- **Step 9 [search titles and agents]: pass.** "cafe", "resume" and "zurich" matched accented
  and unaccented titles, plus Café Bot's chats, as the operator typed. The collapsed header
  showed the "N of M shown" note.
- **Step 10 [search message text]: pass, with one look fix requested.**
  - "zebra crossing" found its chat with the matching line, "naive bayes" found "naïve", and
    "marmalade" found the Long chat. With message text off, "marmalade" showed nothing.
  - **HAT fix 1 (the empty-state Clear button).** The operator says "Clear search and filters"
    sits flush under "No chats match." with no gap, and should be a primary button.
  - FD call, out loud: a look-and-feel FIX on one surface, the list pane's `emptyAction` plus
    the chats-list caller. It is not a feature and has no design review.
    - Scope is kept off the shared `emptyState` spacing used across the app.
  - A Developer (Sonnet) was spawned with the Fix prompt. It adds an `emptyAction` variant
    pass-through and a list-pane-scoped gap, with contract tests.
- **Step 11 [filters, sort, keyboard]: pass.** Unread with its count, the Agent multi-select
  count, A–Z, the combination, the collapsed note and keyboard use of the Agent menu all
  behaved, and everything reset on a return visit.
- **Step 12 [Mark read]: pass.**
  - "Mark 2 read" with Analyst selected took the count from 5 to 3 in both windows.
  - "Mark all read" cleared the rest, and the button then looked unavailable.
  - REST shows 0 unread.
- **Step 13 [delete → search, agent delete]: pass.**
  - After deleting Wildlife notes, "quokka" finds nothing.
  - After deleting the agent Planner, its six chats left both windows, it left the Agent menu,
    and "Planner offsite agenda" finds nothing.
  - REST shows 200 rows (207 − 1 − 6), with no Planner rows.
  - The partial-failure decision is recorded under Decisions as HAT fix 2.
- **Step 14 [narrow, themes]: pass.**
  - Second rail click: the narrowest browser window, from Agents, showed the chat, then the
    list.
  - Header, icon bar, Agent count and rail count fit.
  - Dots, pills, pressed toggles and checkboxes are clear in Light and Dark.
- **Step 15 [close].**
  - The double `reply_seq` raise is accepted ("fine").
  - The connector-chat rule is agreed.
  - **Usage answer:** "the primary use case is actually routines that run (and eventually
    triggered events) which i just tested explicitly and it worked as expected."
    - The operator ran a routine on the HAT instance; its run chat behaved as expected.
    - Follow-up for future planning: event-triggered runs, when they exist, should create web
      chats that go through the same turn-end read-state path as routine runs, so they count
      as unread the same way.
- **HAT fix 1 landed in the working tree (Developer, Sonnet).**
  - `emptyAction.variant` is passed through to `App.ui.button` (`list-pane.js`), and
    chats-list passes `'primary'`.
  - A list-pane-scoped gap rule: `.ui-list-pane-empty .ui-empty-title ~ button` gets
    `margin-top: var(--space-3)` (`components.css`).
  - The inventory row is updated.
  - New contract test `test_empty_action_variant_and_gap`, falsified (yes) for both the variant
    and the gap.
  - Results: unit 12942 passed / 15 skipped; `contracts-controls` (WebKit required) 1392
    passed / 4 skipped; `chats-list` 41 passed; ruff clean.
  - HAT fix 2 Developer (Sonnet) spawned.
  - **Operator re-check at step 10: pass.** After a reload: a gap under "No chats match.", a
    primary button, and Clear restores the list.
- **HAT fix 2 landed in the working tree (Developer, Sonnet).**
  - `agent-delete-dialog.js` `commit` catch: it re-reads `countChats(name)`. When both counts
    are numbers and the new one is lower, it flashes "Some chats were deleted. Try again to
    finish." and rewrites the message with `messageText(newCount)` while the dialog is open.
    Otherwise the old text stays.
  - Known side effect: the flash waits for the re-read.
  - Tests in `test_flow_agents_delete_dialog.py`, both using `page.route`:
    - `test_partial_failure_says_some_chats_were_deleted` (falsified: yes);
    - `test_plain_failure_with_no_chats_removed_says_delete_failed` (guards the unchanged path;
      not falsifiable by that change).
  - Results: unit 12942 passed / 15 skipped; `agents` lane 198 passed; ruff clean.
  - The operator does not re-check it: the failure cannot be produced in the app. The browser
    test is its evidence (agreed when the fix was chosen).
- **Flight review.** The diff is HAT fixes 1 and 2 only (UI, not security-sensitive), so the
  Reviewer runs on Haiku per the crew tier, with the Accessibility Reviewer (Sonnet) in
  parallel.
- **Walk complete.** Every step passed. Two HAT fixes followed (fix 1, the empty-state button;
  fix 2, the partial-delete message), both landed and recorded above.
- **Flight review: both confirmed.**
  - **Reviewer (Haiku, non-security tier).**
    - Static guards: 429 passed.
    - `ruff check` and `ruff format --check` are clean across the CI paths. Frozen testids
      are unchanged.
    - Non-blocking notes, all accepted:
      1. "Partial" compares against the count at open, so a concurrent delete in another
         window followed by a plain failure would say "Some chats were deleted". This is
         unlikely, and true in effect.
      2. The flash waits on an untimed forced sessions re-read. This is close to the earlier
         behavior.
      3. Stale wording here and the leg status. Fixed by this entry and the leg's close.
      4. The route handler asserts inside a Playwright callback. Minor.
  - **Accessibility Reviewer (Sonnet): no issues.**
    - The primary button is acceptable in the empty list region, and its pinned focus
      outline is unchanged.
    - The contrast token pair is already pinned (364 passed).
    - The flash is `role="alert"` inside the modal.
    - The rewritten description is silent under focus, which is acceptable: the alert
      carries the meaning.
- **Closing gate.**
  - The HAT `serve` was stopped first (PID 3627472, exited, 8490 free); no test process was
    running, and load was 0.46.
  - Then `make gate` ran with `THE_ONE_TEST_NETNS=1`, `TEST_TIMEOUT=5400` and
    `THE_ONE_REQUIRE_WEBKIT=1`. The flight's Technical Approach calls for the full gate
    because there were fixes, one of them in the shared `components.css`.
- **Closing gate cut short (operator: "an hour for a full test suite is too long").**
  - The FD sent TERM to the gate's parallel runner, the PID recorded from this gate, after the
    `chats` and `library` lanes finished. The runner's cleanup ended the in-flight lanes:
    `PARALLEL_RESULT rc=143 total=1147s`. Its `failed=` list names lanes cut off, not
    failures.
  - Results at the working tree:
    - Unit: 12942 passed, 15 skipped, 154.6 s.
    - Browser lanes: `routing` 688 s, `agents` 692 s, `layout` 715 s, `library` 398 s and
      `chats` 424 s, all rc=0.
    - With the Developers' runs of `contracts-controls` (1392 passed, 4 skipped) and
      `chats-list` (41 passed), this covers every lane that owns a touched file:
      - list-pane: contracts-controls, library, layout;
      - chats-list: chats, chats-list;
      - agent-delete-dialog: agents.
  - The other lanes did not run. The code they cover is unchanged from `e6e57c49`, which passed
    the full gate.
  - Load rose from 0.36 to about 6 during the run (another workload), so these walls are not
    budget readings.
- **Leg `hat` completed.**
- **Flight landed.**
  - Commit `185a2548` was pushed, and PR #418 opened, ready for review.
  - The lint and format checks ran before the commit (squawk 0476's lesson) and were clean.
  - Docs check: no new command, route, setting or label. `docs/ui-control-inventory.md` covers
    `emptyAction.variant`.
  - The HAT scratch instance is stopped. `$HOME/the-one-hat-m38` is kept until the debrief.
- **Debrief (2026-12-07).**
  - `flight-debrief.md` is written. Test metrics reuse the flight's gate under the crew rule:
    the diff since `185a2548` is log-only, and the operator had called the full suite too long.
  - Developer and Architect interviews ran on Sonnet.
  - Operator answers: plan the full-suite speed-up after Mission 38; the walk had no friction.
  - Squawks logged: 0477 (delete-flash timeout) and 0478 (HAT fixes close on owning lanes). The
    test-gap and HAT-notes squawks were offered and declined, and are kept as notes in the
    debrief. Squawk 0473 now cites 839 lines.
  - Flight marked completed (operator).

---

## Flight Director Notes

- Risk tier for `hat`: interactive leg, with no autonomous implementation. Fixes are tiered at
  the time they come up (flight DD3).
- **2026-12-06.** The flight is in flight with design `a3282f29`. Phase file `leg-execution.md`
  is loaded.
  - The environment Developer (Sonnet) was spawned to build the leg's Environment and
    self-check. It works only under `$HOME/the-one-hat-m38/` and does not start the desktop
    app.
  - Pre-spawn check: port 8490 is free, `DISPLAY` and `WAYLAND_DISPLAY` are set, and load is
    0.09.

---

## Decisions

- **Newest chat at start (step 6, 2026-12-07): keep.** Chats opening the newest chat at start
  counts as reading it (DD4a unchanged). Operator: "keep".
- **Minimized Linux desktop window (step 7, 2026-12-07): accept.**
  - A reply landing while the desktop window is minimized counts as read, with no window-state
    signal and no idle rule. Operator: "no dot on minimize, thats fine".
  - A hidden (closed-to-background) window does get the dot.
  - The Windows desktop app is not checked (flight Open Questions).
- **Partly failed agent delete (step 13, 2026-12-07): reword the message.** When some chats
  were already deleted, the error reads "Some chats were deleted. Try again to finish." instead
  of "Delete failed". Behavior is unchanged.
  - FD call, out loud: a FIX on one surface (`agent-delete-dialog.js`). It is client-only: on a
    failed DELETE, re-read the agent's chat count with the dialog's existing `countChats`. If it
    is lower than at open, show the new text and update the dialog's count. No API change. The
    fix is queued until HAT fix 1's Developer finishes, so the test runs do not overlap.
- **Double `reply_seq` raise on a resumed sign-in (step 15, 2026-12-07): accept.** It has no
  visible effect.
- **Enter while a chat is opening (step 8, 2026-12-07): accept as is.** It was explained, not
  walked. A send during `joining` keeps the text and does not send. Operator: "accept as is".

---

## Anomalies

*(none yet)*
