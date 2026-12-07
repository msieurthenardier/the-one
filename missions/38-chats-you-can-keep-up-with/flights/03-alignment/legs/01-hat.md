# Leg: hat

**Status**: completed (walk passed 2026-12-07; two HAT fixes reviewed; carried questions decided)
**Flight**: [Alignment](../flight.md)

## Objective

The operator walks Flight 1 (unread that lasts, the rail count) and Flight 2 (Search and filter)
in a real app, step by step, and confirms they behave and look as approved. The approved mockup
is <https://claude.ai/artifact/BRJ683KE1Jg7sD11sg7b5P>. Fixes are made inline. The operator
decides each carried question. The walk ends with the usage question.

## Context

- **This is an interactive leg.**
  - The Flight Director guides one step at a time. The operator performs the step and reports.
  - Look-and-feel fixes are made inline. Anything that adds behavior goes through the
    fix-vs-feature gate (flight DD3).
  - A change that touches more than one surface gets a lightweight Developer design review
    first.
  - Every fix pass runs `THE_ONE_TEST_NETNS=1 make test-unit` and the owning browser lane before
    the step is re-verified.
  - A Python fix also needs a restart of whichever process is serving.
- **The frozen contract (flight DD4).** The behavior specs' testids are frozen, along with the
  rail link's accessible name, the row fields `unread` and `reply_seq`, and the two routes. A HAT
  change to any of these re-writes the affected spec deliberately. It is not an inline fix.
- **What is already proven.** The walk is about feel and real use, not re-measuring.
  - The behavior tests `chats-unread-lasts` (15/15) and `chats-search-filter` (18/18) passed,
    including index erasure on delete and expiry.
  - Search took p95 232 ms on 1,000 chats.
  - The contract tests pass in Chromium and WebKit.
  - Connector chats never count: `record_reply` and `mark_viewed` skip chats whose `platform`
    is set, and unit tests cover it. A seeded connector chat would show nothing, so it is
    explained, not walked.
- **Known behavior, not a defect.**
  - With nothing open, Chats opens the newest chat, and that counts as reading it (DD4a,
    2026-12-05).
    - So a browser window that must *not* read the newest chat enters by a deep link to
      Welcome: `#chats/<Welcome id>`.
    - A handoff URL with that fragment appended works, because Chromium keeps the fragment
      across the redirect.
    - So does a new window in the same browser profile (Ctrl+N) typed as
      `http://127.0.0.1:8490/#chats/<Welcome id>`. The session cookie is shared, so it needs no
      handoff.
  - On Linux, closing the desktop window hides it rather than quitting. The app keeps running,
    and a one-time "still running" notice appears.
  - In the Linux desktop window, a minimized window still counts as viewing (Flight 1, Leg 3).

## Inputs

- `main` at `e6e57c49`, with Flights 1 and 2 merged; branch `flight/03-alignment`.
- The untracked `env.sh` and `ev*ls/` stay untouched.
- The operator at the Windows desktop with a browser.
- No plan token and no real model: every agent is a mock.

## Environment

A Developer spawn prepares the environment.

- **Never touch:**
  - the operator's production app;
  - port 8484 or 8485, or the default data directory;
  - `/mnt/c`.
- **Scratch paths.**
  - Data directory: `$HOME/the-one-hat-m38/data`.
  - Working directory: `$HOME/the-one-hat-m38/cwd`.
  - Helper scripts: `$HOME/the-one-hat-m38/bin`.
- **Before anything imports `the_one`**, every process sets all three:
  - `THE_ONE_DATA_DIR=$HOME/the-one-hat-m38/data`;
  - `THE_ONE_PORT=8490`;
  - `THE_ONE_DEV_MODE=true`.

  Confirm that `settings.data_dir` and `settings.port` resolve to these values.
  - This applies to `serve`, `app`, `quit` and `rotate-api-credential` alike.
  - `the-one quit` and `the-one app` without `THE_ONE_PORT` would contact 8484.
- **Helper scripts** in `bin/`. Each sets the three variables itself, so the Flight Director
  never improvises a command.
  - `start-serve`: `the-one serve` with `exec` from the working directory.
    - Wait until 8490 is free, then confirm the new PID owns 8490 with `ss -ltnp`.
    - Write the PID to `cwd/serve.pid`.
  - `stop-serve`: stop by the recorded PID, then wait until 8490 is free.
  - `start-app`: `the-one app` with `exec` from the working directory.
    - It refuses to start while `serve.pid` is alive: one server per database.
    - Before starting, wait until 8490 is free. If 8490 is held, the app would quietly bind a
      random port.
    - Confirm the app's PID owns 8490, and write it to `cwd/app.pid`.
  - `quit-app`: `the-one quit --wait`, then confirm 8490 is free.
  - `handoff [fragment]`: mint `POST /api/session/handoff` and print the URL with the optional
    fragment appended. It never prints the credential.
  - `turn-and-leave <chat id> <text>`: a headless Playwright context that does three things.
    - It enters by the Welcome deep link, opens the chat, sends, and switches back to Welcome
      at once.
    - It waits for the reply to finish, then closes the context.
    - It confirms through REST that the chat now has `unread: true`.

    Allow one retry on `ERR_NETWORK_CHANGED`.
  - `sessions`: summarizes `GET /api/chat/sessions` as id, title, agent, `unread` and
    newest-first order.
- **Credential.** Create it with `the-one rotate-api-credential`. Never print it.
- **Seeding order matters.** Use REST with the bearer credential. The shapes are as in the
  Preconditions of `tests/behavior/chats-unread-lasts.md` and
  `tests/behavior/chats-search-filter.md`; the second gives the `messages` JSON-string format.
  1. **Providers.**
     - "hat-mock": a mock with `delay_ms` 1500 and a short reply.
     - "hat-slow": a mock with `delay_ms` 12000 (one sleep before the reply).
  2. **Agents.**
     - "Analyst", "Writer", "Café Bot" and "Planner" on hat-mock, and "Slow" on hat-slow.
     - Every `POST /api/agents` sends `"chat_history_retention_days": 365`. The default of 30
       would purge the older seeded chats 24 hours after start.
  3. **GleepGlorp** enabled on hat-slow.
  4. **About 200 chats** spread across the four hat-mock agents.
     - Each is a `POST /api/chat/sessions` with `messages`, `created_at` and `updated_at`.
     - `updated_at` values are spread over days 1-90 in the past, so every recency group
       shows. Write them as ISO UTC with an offset, as `now_iso()` does.
     - Titles include accented and unaccented pairs: "Café crème budget", "cafe opening
       hours", "Résumé review", "resume draft", "Zürich trip", "São Paulo notes".
     - Most chats have 1 or 2 replies.
     - One **Long chat** has 300 messages, with the word "marmalade" only near message 150.
     - Three chats hold words that appear only in their message text: "zebra crossing",
       "naïve Bayes" and "quokka". Analyst owns the "quokka" chat.
     - Planner has 6 chats with unique titles, one of them "Planner offsite agenda".
  5. **Five unread chats.** Run `turn-and-leave` on five existing seeded chats: at least two of
     Analyst's and at least one of Writer's.
     - Confirm with `sessions` that exactly those five are unread.
  6. **Welcome, last.** `POST` a chat titled **Welcome** on Writer, with the default
     `updated_at` (now, never a future time).
     - It must be the newest chat and read: real turns rewrite `updated_at`, so it is created
       after them.
- **Self-check, reported before the operator starts.**
  - `ss -ltnp` shows exactly the recorded PID on 8490.
  - `sessions` shows about 200 rows, five unread, and Welcome the newest.
  - `GET /api/chat/search?q=quokka` and `?q=marmalade` each return their one seeded chat.
  - A scripted Playwright pass opens the app once by the Welcome deep link and reads the rail
    link's name, "Chats, 5 unread". Then it closes, and `sessions` still shows five unread.
  - `DISPLAY` and `WAYLAND_DISPLAY` are set.
  - Report the PIDs, the Welcome id, the other seeded ids and a handoff URL ending
    `#chats/<Welcome id>`.

## Acceptance Criteria (the walk)

**Servers.**
- Steps 0-5 use `serve`.
- Steps 6-7 use the desktop app (`serve` stopped), with the Windows browser as the second
  window.
- Steps 8-15 use `serve` again, with two browser windows, each entered by the Welcome deep link.

**Before each step**, the Flight Director re-checks that 8490 is owned by the expected PID.

0. **[setup].** The Flight Director shows the environment report. The operator opens the handoff
   URL (ending `#chats/<Welcome id>`) in their Windows browser.
   - The app opens on Chats with Welcome open.
   - No error messages.
1. **[arrive] → [count everywhere].** Look at the Chats list and the rail, then visit Agents,
   Library and Settings.
   - Five chats show a dot, and the Chats rail item shows 5 on every page.
   - The "Search and filter" panel is collapsed.
   - The dots and the count look right in the current theme.
2. **[reply while away].** Open a new chat with Slow, send "hi", and switch to Welcome before
   the reply finishes (about 12 s).
   - While the reply runs, the working ring shows as before.
   - When it finishes, the Slow chat shows a dot and the count is 6.
   - No error messages.
3. **[reload] → [server restart].** Reload the page. Then the Flight Director runs `stop-serve`
   and `start-serve`. The restart uses the same port, data directory and environment, and
   confirms the new PID owns 8490.
   - After the reload, the Slow chat is still unread and the count is 6.
   - After the restart, the page reconnects by itself, and the chat is still unread at 6.
4. **[two windows].** Open a second window with Ctrl+N and go to
   `http://127.0.0.1:8490/#chats/<Welcome id>`. Put the two windows side by side, then read the
   Slow chat in window A.
   - Window B arrives showing the Slow chat unread.
   - When A reads it, B's dot and count clear without a reload, and the count drops to 5.
5. **[GleepGlorp drawer].** Open the GleepGlorp drawer, ask anything, and close the drawer
   before the reply (about 12 s). Then reopen it.
   - With the drawer closed, the GleepGlorp chat shows a dot in the list and the count rises.
   - Reopening the drawer on that chat clears the dot in both windows.
6. **[app restart] → [newest chat at start].**
   - **Setup.** Close both browser windows. The Flight Director then:
     - runs `turn-and-leave` on an Analyst chat;
     - confirms with `sessions` that it is unread and now the newest;
     - runs `stop-serve`, then `start-app`.
   - **Expected.**
     - The desktop window opens on Chats with that newest chat open, so that chat is read.
     - Every other unread chat is still unread.
     - Closing the window only hides it; the notice says so. This is expected.
   - **Then.** The Flight Director runs `quit-app` and `start-app`: a real restart. Unread
     state is unchanged.
   - **Decision.** The operator re-confirms DD4a, or changes it: "Should the newest chat,
     opened at start, count as read?"
7. **[minimized], with the desktop app serving.** Open the browser with `handoff
   #chats/<Welcome id>`.
   - **(a) Browser control.**
     - In the browser, open a Slow chat, send, and minimize the browser at once.
     - In the desktop window, on another chat, watch the list: the dot and count appear.
     - Restore the browser: the chat is on screen, and its dot clears.
   - **(b) Desktop.**
     - In the desktop window, open a Slow chat, send, and minimize the window from its title
       bar at once.
     - Watch from the browser. Expected: no dot, the known WebKitGTK gap. It was probed by a
       programmatic minimize, never by a person; record what is seen.
   - **(c) Smallest window.** Resize the desktop window to its minimum, 640x360. The Chats
     list, the panel header, the icon bar and the rail count fit, including the short-height
     rules.
   - **Decision.** The operator decides on (b): accept it, add a desktop window-state signal (a
     feature, with design review), or add an idle rule (a feature).
   - **Afterwards.** The Flight Director runs `quit-app` and `start-serve`. The browser
     reconnects or is reopened by the Welcome deep link. Open window B again with Ctrl+N and
     the same link.
8. **[Enter while a chat is opening]: explained, not walked.**
   - Switching chats keeps the typed text with the old chat as its draft, so it cannot be
     reproduced by hand. Text typed into the new chat's composer in the milliseconds before it
     finishes joining is kept, not sent (`send.js` returns in `joining`).
   - The operator decides: accept it, or queue the send until the chat has joined (a feature,
     though a small one).
9. **[search titles and agents].** Expand "Search and filter" and type "cafe", then "resume",
   then "zurich".
   - Matches update as you type, with no noticeable delay.
   - Accented and unaccented titles both match, and "cafe" also matches the agent Café Bot's
     chats.
   - Collapsed while a search is on, the header reads "N of M shown".
10. **[search message text].** Search "zebra crossing", then "naive bayes", then "marmalade".
    Then turn off "Include message text".
    - Each search finds its chat, which shows the matching line from its messages.
    - "naive" finds "naïve".
    - "marmalade" finds the Long chat by a word from its middle.
    - With message text off, those chats disappear and any title matches remain.
11. **[filters, sort, keyboard].**
    - **Do this.**
      - Clear the search, press Unread, pick Analyst and Writer in the Agent menu, then press
        A–Z.
      - Use the keyboard only for the Agent menu: Tab to it, open it with Enter, move with the
        arrows, toggle with Space, and close it with Escape.
      - Collapse the panel, then leave Chats and come back.
    - **Expected.**
      - Unread narrows the list to unread chats and shows its count.
      - The Agent icon shows how many agents are picked.
      - A–Z gives one flat list by title.
      - All three combine.
      - Collapsed, the header reads like "3 of 200 shown · A–Z".
      - Focus is always visible, and returns to the Agent button after Escape.
      - After coming back, everything is reset and the panel is collapsed.
12. **[Mark read].** With Agent set to Analyst only, the button reads "Mark N read" (N is at
    least 1). Press it. Then clear the filters: the button reads "Mark all read". Press it.
    - Only Analyst's unread chats are marked read, and the rail count drops by N in both
      windows.
    - Afterwards nothing is unread, and the button looks unavailable (`aria-disabled`).
13. **[delete, then search] → [agent delete].**
    - **Chat delete.** Delete the chat holding "quokka", then search "quokka": nothing is found.
    - **Agent delete.** Delete the agent Planner: Agents → Planner → General → Delete agent,
      tick the box, then Delete.
      - Its six chats leave the list in both windows.
      - The Agent menu no longer lists Planner.
      - A search for "Planner offsite agenda" finds nothing.
    - **Decision.** The Flight Director explains a partly failed agent delete (flight DD5). The
      operator picks one:
      - accept it as is;
      - reword the toast to "Some chats were deleted. Try again to finish.";
      - retry once automatically (a feature).
14. **[narrow, themes].** Starting from Agents, where step 13 left off:
    - **Do this.**
      - Narrow the browser window to the smallest size it allows, below 768 px wide.
      - Click Chats on the rail twice. The first click shows the chat, the second the list.
      - Shrink the height too.
      - Switch between Light and Dark.
    - **Expected.**
      - The panel header, the icon bar, the Agent count and the rail count fit, with no
        wrapping, clipping or crowding.
      - The dots, count pills, pressed toggles and checkboxes are clearly visible in both
        themes.
15. **[close].**
    - **`reply_seq`.** The Flight Director explains the double `reply_seq` raise on a resumed
      sign-in (flight DD6) and recommends accepting it. The operator accepts or not.
    - **Connector chats.** The Flight Director states why they never count, which is
      explained, not walked.
    - **The usage question.** "Day to day, what would you want from the unread state or the
      Chats list that this does not do?" Answers are recorded in the flight log as follow-ups.
      They are not built here unless they are fixes.

## Verification Steps

The operator's report at each step. The Flight Director records each step's result, each
decision and each fix in the flight log.

## Implementation Guidance

- **Environment Developer.** Prepares the environment above, leaves the helper scripts, runs the
  self-check and reports. It never imports `the_one` before `THE_ONE_DATA_DIR` points at the
  scratch directory.
- **Shutdown.** At the end, the Flight Director stops every process by its recorded PID, before
  any closing test run (quiet-host rule). The scratch directory is removed after the debrief.
- **Fixes.** A Developer spawn with the "Fix Review Issues" prompt, re-verified at that step.
  The app guide (`the_one/gleepglorp/guide/`) changes if a label changes.
- **After the walk.**
  - The Reviewer (Sonnet) and the Accessibility Reviewer cover any fixes, then the closing gate
    runs, per the flight's Technical Approach.
  - With no fixes, the code is unchanged from `e6e57c49`, which already passed the full gate,
    so the gate is skipped and the log says so.

## Edge Cases

- **The desktop window will not start under WSLg.** Steps 6, 7(b) and 7(c) then run in the
  browser only, with a `serve` restart standing in for the app restart. They are recorded as not
  walked on the desktop.
- **The operator wants a feature now.** It becomes leg 2 after a scoped design review (flight
  DD3), or a follow-up sortie.

## Files Affected

Only what inline fixes need; recorded in the flight log.

## Citation Audit

There are no new code citations: the walk exercises the merged Flights 1 and 2. The flight's
Citation Audit (`e6e57c49`) verifies everything the steps rely on.
