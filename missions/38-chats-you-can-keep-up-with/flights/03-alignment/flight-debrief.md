# Flight Debrief: Alignment

**Date**: 2026-12-07
**Flight**: [Alignment](flight.md)
**Status**: completed
**Duration**: 2026-12-06 - 2026-12-07 (UTC)
**Legs Completed**: 1 of 1 (`hat`, interactive)
**Plugin version**: 1.2.4 (1.2.5 available, not installed)
**PR**: #418 (design `a3282f29`, walk and fixes `185a2548`, landing log `2da0b567`)

## Outcome Assessment

### Objectives Achieved

The operator walked every surface of Flights 1 and 2 in a real app, one step at a time.
- **Where:** their Windows browser and the Linux desktop window (WSLg).
- **Against:** a throwaway instance on port 8490 with 200 made-up chats.
- **Result:** all 16 steps passed.

The operator decided each question the two flights had carried:
- **Newest chat at start:** it keeps counting as read (DD4a unchanged).
- **Minimized Linux desktop window:** a reply that lands there counts as read. Accepted, and
  now confirmed with a real minimize by a person.
- **Hidden window:** a window closed to the background does get the dot. This was found by
  accident and is correct.
- **Enter during joining:** keeps the text. Accepted.
- **Double `reply_seq` raise on a resumed sign-in:** accepted, with no visible effect.
- **Partly failed agent delete:** reword the error.

Two HAT fixes shipped, both single-surface look-and-feel fixes. Each has a test shown to fail
without the fix, and both were confirmed by the Reviewer (Haiku) and the Accessibility Reviewer
(Sonnet):
1. **Chats list empty state.** "Clear search and filters" is now a primary button with a gap
   below "No chats match.". `App.ui.listPane`'s `emptyAction` takes an optional `variant`, and
   the gap rule is scoped to the list pane. The operator re-checked it at step 10.
2. **Agent delete dialog.** When a failed delete had already removed some chats, the error
   reads "Some chats were deleted. Try again to finish." and the dialog shows how many remain.
   - It is client-only: on failure the dialog re-reads its existing chat count, so there is no
     API change.
   - The failure cannot be produced in the app, so a browser test with a routed 500 is the
     evidence (agreed when the fix was chosen).

**Usage answer.** "the primary use case is actually routines that run (and eventually
triggered events)". The operator ran a routine on the instance and it worked as expected.

### Mission Criteria Advanced

The flight confirmed, in real use, every criterion Flights 1 and 2 delivered:
- unread through reload, server restart and app restart;
- two windows and the GleepGlorp drawer;
- the rail count on every page;
- search over titles, agents and message text, with accents;
- Unread, Agent and A–Z combined, and the collapsed note;
- Mark N read and Mark all read;
- delete, then search;
- keyboard use of the Agent menu;
- both themes;
- the desktop minimum of 640x360, and the narrowest browser window with the second rail click.

"Only web chats count" was explained and is unit-tested. Screen-reader use was covered by review
and earlier contract tests, not by a live screen-reader session.

Not exercised by hand:
- Step 8 (Enter during joining) was explained, by design, because it cannot be hit by hand.
- The partial-delete failure is evidenced by a browser test.
- The Windows desktop app (WebView2) was not checked, by the operator's choice.

## What Went Well

- **Design review on a flight with almost no code.** The Architect found four high-severity
  defects in the walk's setup before the operator spent any time:
  - `the-one quit` and `app` without `THE_ONE_PORT` would contact 8484;
  - Welcome seeded before the unread turns would not be newest;
  - the default 30-day retention would purge the seeded chats after 24 hours;
  - a second window would read the newest chat on arrival.

  Any of these would have made a step look like a defect or broken a safety rule. Each fix
  held in practice.
- **Helper scripts carried the safety rules.** The environment Developer left scripts in
  `$HOME/the-one-hat-m38/bin`:
  - `start-serve`, `stop-serve`, `start-app` and `quit-app`;
  - `handoff`, `turn-and-leave` and `sessions`;
  - a shared `_hat.py` that asserts port 8490 and the scratch data directory at import.

  `start-app` refuses while `serve` is alive. The Flight Director never improvised a command.
  The server switched four times (serve, app, app, serve) and the operator closed a window by
  accident, all without an incident.
- **Decide by explanation where there is no seam (DD5, DD6).** The partial-delete and
  Enter-during-joining questions were settled from an accurate description of the code. No
  failure-injection seam was built for one decision.
- **The fix-versus-feature call was made out loud, with scope stated.** Fix 1 was kept off the
  shared `emptyState` spacing used across the app. Fix 2 was kept off the API (DD4's frozen
  contract).
- **One step at a time, with REST cross-checks.** At steps 2, 3, 6, 7, 12 and 13 the Flight
  Director confirmed the server's view (`sessions`) alongside the operator's report. That
  caught nothing wrong, but made every pass two-witness.
- **The accidental close was useful.** It showed that a hidden desktop window correctly does
  not count as viewing. That fact was never probed before.

## What Could Be Improved

### Process

- **The closing gate was the wrong size for the change.** The flight's Technical Approach said
  "full `make gate` if there were fixes".
  - The fixes were two single-surface UI changes whose owning lanes had already passed.
  - The full gate takes about 53 minutes on a quiet host: about 50 minutes of browser lanes
    and about 3 minutes of unit tests.
  - After about 19 minutes the operator said "an hour for a full test suite is too long". The
    Flight Director then stopped it, after the `chats` and `library` lanes finished
    (`PARALLEL_RESULT rc=143 total=1147s`; the `failed=` list names lanes cut off, not
    failures).
  - The evidence that counted is every lane owning a touched file, plus unit:
    - `contracts-controls`, `library` and `layout` for list-pane;
    - `chats` and `chats-list` for chats-list;
    - `agents` for the delete dialog.
  - That was right from the start: the rule should be stated by touched file, not by "any
    fixes".
- **A walk step assumed a window control that WSLg does not have.** Step 7(b) said "minimize the
  window from its title bar". The WSLg window has only a close (X) button, and closing hides it.
  The first try tested a hidden window, not a minimized one. It needed a second try with Win+Down
  or the taskbar. The leg had noted "closing hides" for step 6 but not for step 7.
- **A sign-in link expired before use.** The first handoff link was minted at the end of
  environment setup. By the time the operator opened it, it had expired. Mint it when the
  operator is about to use it.
- **Each HAT rebuilds its environment.** The 472-line helper kit (375 lines of `_hat.py` plus
  9 wrappers) lives in scratch and goes with it. Most of it is generic: start, stop and switch
  servers safely, seed chats, make real unread turns, and mint handoffs.

### Technical

- **The partial-delete message rests on a client-side heuristic.** "Partial" means "the count
  now is lower than at open".
  - A concurrent delete in another window followed by a plain failure would also read "Some
    chats were deleted". This is unlikely, and true in effect. Accepted.
  - The flash also waits on an untimed forced re-read of the sessions list. If that read hangs,
    no error appears at all. This is the one real risk: squawk 0477 adds a timeout fallback.
  - The exact fix would be a `partial` signal in the 500 response; the server knows
    `partial_chat_ids`. That is an API change, and so a feature if ever wanted.
- **`js/ui/list-pane.js` is 839 lines** (837 before; +2), over the 800-line rule. No guard covers
  `static/js/ui/` yet (squawk 0473, which should now cite 839). Split it before the next feature
  touches it.
- **Test gaps** (offered as a squawk, not logged; see Action Items):
  - The Chats list's caller passing `'primary'` is pinned only through the factory's contract
    test, never in the real Chats list.
  - The delete dialog's null-count-at-open, failed or equal re-read, and Escape-then-partial
    cases are untested.
  - The partial-delete route handler asserts inside a Playwright route callback, so a failure
    there surfaces as a confusing route error.

### Documentation

- **HAT walk facts belong where the next HAT designer reads them.** These were offered as a
  squawk for `the_one/agents.md`, not logged; they are carried by Recommendation 2:
  - the WSLg desktop window (close-only title bar; close hides; minimize via the taskbar or
    Win+Down; accidental-close recovery by relaunching `the-one app` with the same
    environment);
  - handoff timing;
  - deep-link entry for any window that must not read the newest chat;
  - one server per database (the desktop app and `serve`);
  - marking steps "explained" or "evidenced by test" in the leg.

## Test Metrics

Per the project crew rule ("Test metrics: reuse the flight's gate"), nothing ran fresh for the
debrief. `git diff 185a2548..HEAD` touches only the flight log, and the operator had just called
the full suite too long. The timings are reference only: the gate was cut short and ran under
load. Each number below names its source.

- **Source A, the cut-short closing gate** (`make gate`, `THE_ONE_TEST_NETNS=1`,
  `TEST_TIMEOUT=5400`, `THE_ONE_REQUIRE_WEBKIT=1`, on the tree that became `185a2548`).
  - Load was 0.36 at the start and about 6 at the end, from another workload.
  - Unit: 12,942 passed, 15 skipped, 154.6 s.
  - Browser lanes, all rc=0:
    - `routing` 688 s
    - `agents` 692 s
    - `layout` 715 s
    - `library` 398 s
    - `chats` 424 s
  - The run was stopped at 1,147 s (rc=143).
- **Source B, the HAT-fix Developers' runs.**
  - Unit 12,942 / 15, run twice.
  - `contracts-controls` (WebKit required): 1,392 passed, 4 skipped.
  - `chats-list`: 41 passed.
  - `agents`: 198 passed.
- **Source C, the Reviewers' static runs.**
  - Static guards (`test_ui_guards`, `test_token_definitions`, `test_design_tokens_a11y`,
    `test_ui_control_inventory`, `test_ui_ownership`): 429 passed.
  - `test_design_tokens_a11y`: 364 passed.
  - `ruff check` and `ruff format --check` are clean on the CI paths.
- **Comparison with earlier flights.**
  - **Unit tier is flat:**
    - Flight 1: 12,805 passed, 184 s (loaded).
    - Flight 2: 12,942 passed, 148.1 s (quiet).
    - This flight: 12,942 passed, 154.6 s (load rising).
  - **Browser:** against Flight 2's quiet run (2,972 s, rc=0), this flight's loaded readings
    are:

    | Lane | Flight 2 (quiet) | This flight (loaded) | Change |
    |---|---|---|---|
    | `routing` | 597 s | 688 s | +15% |
    | `agents` | 591 s | 692 s | +17% |
    | `layout` | 637 s | 715 s | +12% |
    | `library` | 402 s | 398 s | -1% |
    | `chats` | 425 s | 424 s | 0% |

    The load inflated the three longest lanes; the shorter two did not move. These are not
    budget readings, and nothing is re-budgeted from them.
- **What makes the full gate long** (for the post-Mission 38 work the operator asked for):
  - Browser lanes are about 50 of the 53 minutes.
  - The 26 lane budgets sum to 11,370 s, about 3,790 s at three-wide. The quiet actual is
    2,972 s.
  - Eight lanes carry about 46% of the budget: `routing` 810, `layout` 780, `agents` 780,
    `agent-tabs` 750, `library` 570, and `chats-transcript`, `contracts-controls` and `chats` at
    540 each.
  - Three-wide is host policy. Each browser test spawns its own uvicorn, Playwright driver and
    Chromium.

## Deviations and Lessons Learned

| Deviation | Why | Standard practice? |
|---|---|---|
| Four setup fixes from the Architect review before the walk (port on every command, Welcome last, 365-day retention, deep-link entry) | Each would have broken a step or a safety rule | Yes: a design review on HAT flights, even with no code |
| Step 8 moved to "explained, not walked" | Switching chats moves the draft; `joining` lasts milliseconds | Yes: mark explained steps in the leg |
| Step 7(b) took two tries | The WSLg window has no minimize button; close hides | Record WSLg window facts (Recommendation 2) |
| A second handoff minted at step 0 | The first expired before use | Mint when the operator is ready |
| 201 chats, not about 200 | Welcome was created last on purpose | No |
| Closing gate cut short at about 19 min; owning lanes as the evidence | Operator: an hour is too long | Yes: a HAT-fix flight closes on owning lanes plus unit (squawk 0478) |

## Key Learnings

- **A HAT's environment is where its risk lives.** With almost no code, every high-severity
  issue in this flight was in the setup: ports, seeding order, retention and entry links. A
  design review aimed at the setup paid for itself before step 0.
- **The operator's real use differs from the design's mental model.** Unread was designed around
  interactive replies landing while the operator looks elsewhere. The operator's main use is
  routine runs, and later event-triggered runs: one new chat per run, often while away. Three
  decisions made for interactive use deserve a second look when routines or triggers are next
  touched:
  1. **Newest chat at start counts as read.** For routine use, the newest chat is often an
     unread run result that is opened, and so read, unseen.
  2. **A minimized desktop window counts as viewing.** Away while minimized is the common state
     for routine runs.
  3. **Retention purges unread chats.** The default 30-day retention can purge an unread run
     chat silently.

  The operator confirmed routine runs "worked as expected" and kept (1) and (2) after seeing
  them. This is a forward note, not a reversal.
- **A hidden desktop window is not viewing; a minimized one is.** The minimized case is the
  WebKitGTK fact Flight 1 probed. The hidden case is new and correct.
- **Size the closing test run by touched file.** A HAT's fixes are small and local, and their
  owning lanes are already known.

## Methodology Observations

Installed mission-control plugin 1.2.4 throughout.

1. **flight, Phase 5b (design review) on an interactive HAT flight.**
   - The skill frames the Architect review around design decisions, the leg breakdown and code
     state. For a HAT flight the real design is the walk's environment and step order.
   - The project's prompt did not ask about that, but the Flight Director added specific
     feasibility questions (desktop app and serve on one database, `quit` and its port,
     seeding, deep links). The review then found four high-severity setup defects.
   - Expected: HAT flight designs to get an environment-and-walk feasibility review by default.
   - Cost avoided: four defects before operator time. Without the added questions they would
     likely have surfaced mid-walk.
2. **agentic-workflow, Phase 2b (interactive legs) with the closing gate.**
   - The skill says to "commit when all steps pass" but does not say what test run closes a HAT
     leg's fixes.
   - The flight's own Technical Approach chose the full gate, about 53 minutes. The operator cut
     it short as too long after about 19 minutes.
   - Expected: guidance that a HAT's inline fixes close on the lanes owning the touched files,
     plus unit, with the full gate only for shared-surface changes.
   - Cost: about 19 minutes of an hour-long run, an aborted `PARALLEL_RESULT`, and an operator
     interruption.
3. **flight-debrief, Phase 3 (run the full suite) against the operator's stated preference.**
   - The skill instructs running the full suite once. The operator had just called it too long,
     and the flight's diff since its gate was log-only.
   - The project crew rule ("reuse the flight's gate") covered this. Without it, the skill's
     instruction would have conflicted with the operator.
   - Recorded so a sweep can see whether "run the full suite in every debrief" keeps colliding
     with long suites.
4. **agentic-workflow, Phase 2b (one step at a time) worked well with an auto-mode operator.**
   - Each step took one short message and one reply. The Flight Director recorded the result
     and cross-checked the server's state between steps.
   - No step was skipped or merged. 16 steps plus two fix re-checks ran without confusion.
   - Recorded as a positive data point.
5. **behavior-test vs HAT (no behavior test this flight).**
   - The flight's acceptance was the operator's walk, not a behavior spec. The two Mission 38
     behavior specs had already pinned the contract (DD4), and none was re-run.
   - Recorded so a later sweep sees a HAT flight that closed without a behavior-test run and
     needed none.

## Recommendations

1. **Plan the full-suite speed-up after Mission 38** (operator decision, 2026-12-07). The order
   by payoff:
   1. Change-based lane selection: a path-to-lane map so a change runs only the lanes that
      own its files (squawk 0334's rule, automated).
   2. Split or trim the eight longest lanes. They carry about 46% of the budget, and
      longest-first scheduling makes the longest lane the tail.
   3. Tiered gating: the full gate for shared-infrastructure changes and before releases;
      owning lanes for local changes.
   4. Less per-test overhead, such as one server and browser per file where isolation allows.
      This is the largest piece.

   This is its own work with design decisions, so it belongs in a mission or sortie, not a
   squawk.
2. **Keep the HAT environment kit in the repo, with the HAT walk facts** (Documentation, above). Generalize `$HOME/the-one-hat-m38/bin` into a
   scratch-instance tool under `scripts/`, with the same refusals as `scripts/ui_capture.py`:
   - port 8490 or higher;
   - a scratch data directory under `$HOME`;
   - never the default data directory or `/mnt/c`;
   - one server per database.

   It should take a seed spec, and needs a test like the other scratch tools. This needs design
   (shape, seed format, safety tests), so it is a recommendation for the speed-up mission or a
   sortie.
3. **Close HAT-fix flights on owning lanes plus unit** (squawk 0478 writes the rule into the
   crew file). Keep the full gate for shared-surface changes and the mission's end.
4. **When routines or event-triggered runs are next touched, revisit unread for unattended runs.**
   Re-ask:
   - newest-at-start;
   - minimized-counts-as-viewing;
   - unread survival under retention;
   - a per-routine filter.

   Pin "a triggered run creates a web chat through the turn-end read-state path" as a tested
   contract.
5. **Split `js/ui/list-pane.js` before its next feature** (839 lines; squawk 0473 adds the guard).

## Action Items

Squawks logged (operator-approved, 2026-12-07):

- [ ] Squawk 0477 (defect): the delete dialog's failure flash waits on an untimed sessions
  re-read. Add a short timeout that falls back to the plain error text.
- [ ] Squawk 0478 (servicing): state in `.flightops/agent-crews/leg-execution.md` that a HAT
  leg's inline fixes close on the lanes owning each touched file plus the unit tier, with the
  full gate only for shared-surface changes.

Offered but not logged (operator's choice, 2026-12-07). Kept here as notes:

- The test gaps: the Chats list Clear button's primary class pinned in a chats-list flow test;
  the delete dialog's null-count, equal-re-read and Escape-then-partial cases; the route
  callback's assert moved out of the handler.
- The HAT walk facts in `the_one/agents.md` (Documentation, above). These are also candidates
  for the HAT kit in Recommendation 2.

Existing squawks this debrief feeds:

- [ ] Squawk 0473: cite `list-pane.js` at 839 lines.

Other:

- [ ] After Mission 38: plan the full-suite speed-up (Recommendation 1, operator decision).
- [ ] The mission debrief for Mission 38 follows this flight's merge.
- [ ] Remove `$HOME/the-one-hat-m38` after this debrief (the instance is stopped).
