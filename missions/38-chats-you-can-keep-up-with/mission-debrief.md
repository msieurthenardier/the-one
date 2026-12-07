# Mission Debrief: Chats You Can Keep Up With

**Date**: 2026-12-07
**Mission**: [Chats You Can Keep Up With](mission.md)
**Status**: completed
**Duration**: 2026-12-05 - 2026-12-07
**Flights Completed**: 3 of 3 (Flight 3 optional, flown)
**Plugin version**: 1.2.4 (1.2.5 available, not installed)

## Outcome Assessment

### Success Criteria Results

| Criterion | Status | Notes |
|-----------|--------|-------|
| A new reply stays unread until the operator reads it | met | F1 (v60 `reply_seq`/`read_seq`, the turn-end hook, the viewed check under the write lock). Behavior test `chats-unread-lasts` 15/15. Walked in F3 through reload, server restart and app restart. An error ends unread; a cancel does not. The working ring is unchanged. Known limit, accepted: a minimized Linux desktop window counts as viewing (confirmed by a person's minimize in F3). |
| Reading a chat clears it everywhere | met | Chats pane, GleepGlorp drawer, `POST /api/chat/sessions/read`. Two windows update without a reload (behavior test and F3 steps 4-5). |
| Only web chats count | met | `platform IS NULL` in every read-state statement, unit-tested. Routine and GleepGlorp chats count; the operator ran a routine in F3 and it worked as expected. |
| The Chats rail item shows the unread count | met | On every destination, hidden at 0, 99+ cap, "Chats, N unread" accessible name (F1). Walked in F3 step 1. |
| Upgrading starts clean | met | Migration v60 starts every chat read (F1). |
| The operator can find a chat by what was said in it | met | Titles and agents client-side; message text through the FTS5 trigram index, accents folded, the matching line shown. 1,000-chat p95 232 ms against the 1 s target (F2). At 10,000 chats p95 is 1.5 s; the operator accepted that, with real use at hundreds of chats. Walked in F3 steps 9-10. |
| The operator can narrow and sort the list | met | Unread with count, multi-select Agent, A–Z, combinable, collapsed note, reset per visit (F2; F3 step 11). |
| Mark read acts on what is shown | met | "Mark all read" / "Mark N read", looks unavailable when nothing shown is unread; reuses the F1 route and clamp (F2; F3 step 12). |
| Every new control works by keyboard and screen reader | met | Keyboard walked in F3 (Agent menu). Screen-reader semantics come from the Accessibility Reviewer in each flight and contract tests. No live screen-reader session was run. |
| Every new control meets the contrast gates in both themes | met | Pinned tokens (a new 3:1 border for unchecked menu checkboxes, F2). Both themes looked at in F3 step 14. |
| Everything fits the smallest supported window | met | F2 behavior test checkpoint 17 found the Agent button clipping its icon, and it was fixed. F3 walked the desktop window at 640x360 and the narrowest browser window, including the second rail click. |

The operator's added requirement (F2 planning): "expired chats are deleted from the index when
they are deleted from the db". **Met** on every delete path, in the same transaction, with the
text physically erased (`secure-delete`). An AST guard test fails if a new delete path skips
`forget_chats`. Behavior test checkpoints 15-16 confirmed a deleted chat and an expired chat.

### Overall Outcome

**Achieved.** The operator can tell which chats have an unread reply, everywhere and through
restarts, and can find any chat by title, agent or what was said in it. The scope stayed inside
the mission's constraints: no notifications, no "Mark as unread", and nothing remembered across
visits.

The goal was still right at the end, though the operator's answer at the F3 close reframes who
it is for: "the primary use case is actually routines that run (and eventually triggered
events)". Unread was designed around interactive replies that land while the operator looks
elsewhere. It works for routine runs today: the operator tested that explicitly in F3. But three
interactive-era decisions bear most on unattended runs (Lessons Learned).

## Flight Summary

| Flight | Status | Key Outcome |
|--------|--------|-------------|
| 1. Unread that lasts (#415) | completed | Durable server-owned read state (v60), the turn-end hook, viewing presence, the rail badge, and the per-tab baseline retired. It made room in `schema.py` and `app.py` first. Behavior test 15/15. |
| 2. Search and filter (#417) | completed | FTS5 trigram index (v61) with erasure on every delete path and an AST guard. Chunked bulk deletes and a background merge, in a leg added mid-flight after a measured cost premise failed. The panel and icon bar. Reusable `App.ui` extensions. Behavior test 18/18 after a mid-run fix. |
| 3. Alignment (#418) | completed | The operator walked both flights in 16 steps, all passed. Two single-surface fixes: the empty-state Clear button, and the partial-delete message. All four carried questions decided. |

**Flight patterns.**
- **Flight 1** went smoothly once its design review caught a presence-ordering bug (a `viewing
  on` during `joining`).
- **Flight 2** carried the mission's one real struggle. The erasure cost premise had been
  measured without the commit and flush. That tripped the flight's own divert criterion and
  added Leg 5, and the operator accepted 10x limits.
- **Flight 3** was smooth because its design review moved four setup defects out of the walk.

Common to all three: every high-risk leg's design review found real issues, and none needed a
second cycle.

## What Went Well

- **Structural guarantees instead of conventions.**
  - Read state is one server-owned fact decided under the lock. A clamp makes reads idempotent
    and race-safe.
  - Erasure is enforced by an AST guard test that enumerates every SQL site that deletes or
    rewrites chats. It caught `DELETE FROM agents` (a cascade) in review.
  - These turn the mission's two riskiest promises into test failures if a future change breaks
    them.
- **Make room, then build.**
  - F1 Leg 1 moved code out of `schema.py` and `app.py` with no behavior change.
  - F2 put every new piece in new modules from its first leg: `_chat_search.py` 564 lines,
    `_chat_chunks.py` 154, `_chat_search_backfill.py` 240, `chats-filter.js` 565.
  - The big files did not grow beyond ceilings already raised with reasons.
- **Measure, then decide with the operator.** When the erasure cost came in far above plan,
  F2 stopped and put the numbers and options to the operator (instant erasure kept, chunked
  deletes, a background merge, measure at 10x). It added a leg rather than quietly weakening
  the requirement.
- **Design review on every high-risk leg and every flight**, including the HAT. Each found two
  to five high-severity issues before any code or operator time was spent.
- **The Witnessed behavior tests found what automation missed.** F2's checkpoint 17 found a
  clipped Agent button that every geometry check passed. The Validator caught the Orchestrator's
  vacuous `find` check.
- **Status was always clear to the operator** (operator, mission debrief). Decisions came as
  self-contained questions, and PRs merged flight by flight.
- **Reusable UI library work.** The next filterable list (Library, Agents) needs no new `App.ui`
  work.

## What Could Be Improved

- **Too many check-ins** (operator, mission debrief).
  - The operator named two kinds as unnecessary:
    - debrief bookkeeping ("Log these squawks?", "Mark the flight completed?");
    - test and setup details (where and how to test, the scratch environment).
  - Design choices and HAT keep-or-change calls were right to ask.
  - Both unnecessary kinds are prompts the flight-debrief skill mandates (Phases 6 and 7). The
    Flight Director also added setup questions during F3 planning.
  - A `CLAUDE.md` rule delegating them to ATC was drafted at this debrief. The permission check
    blocked it as a change to oversight, so it waits for the operator (Action Items).
- **Cost premises for write paths were measured without the durable write** (F2). The plan
  measured "21 ms to re-index"; with the commit and flush it was about 113 ms per median chat
  and 4.2 s for a 1,956-message chat. Measure write-path costs with the commit on, at 1x and
  10x, before locking a decision. Treat 10x as "measure and report", not a hard bar.
- **The full test gate is about 53 minutes and the operator finds that too long.**
  - F3's closing gate was cut short at about 19 minutes.
  - F1 and F2's gates were each disturbed by another project's load. F2 needed
    `TEST_TIMEOUT=5400` and a background wait for a quiet host.
  - The operator chose to plan a speed-up after this mission.
- **Lint escaped into a pushed commit** (F2). The pre-commit hook was not installed on this
  host and the commit step ran no lint (squawk 0476).
- **Consumer lists were recalled, not grepped** (F2, four times: the frozen-import allowlists, an
  `aria-labelledby` pin, the "no `input` in the pane" pin, and Sortie 20's atomicity test). Each
  was handled in its leg, but a grep at design time would have found them all.
- **One environment incident** (F2). A crew profiling wrapper imported `the_one` before setting
  `THE_ONE_DATA_DIR` and wrote to the Linux default data directory, a disposable dev instance.
  Since then, the timing script refuses to run unless the resolved `settings.data_dir` is under
  its scratch directory, and every crew prompt forbids the import.
- **Each HAT rebuilds its scratch environment** (F3: a 472-line helper kit in scratch, deleted
  after).

## Lessons Learned

- **Ask who the user really is before designing the default behavior.** The operator's main use,
  unattended routine runs and later triggered events, surfaced only at the last step of the last
  flight. Three decisions made for interactive use are where unattended runs are weakest:
  1. **The newest chat opened at start counts as read** (DD4a, kept twice). A routine's run chat
     is often the newest one, so it can be marked read unseen.
  2. **A minimized desktop window counts as viewing** (accepted). That is exactly the state the
     operator is in while away.
  3. **Retention ignores unread state.** The default 30-day retention can purge an unread run
     chat, and its index entry, silently.

  None needs action now: the operator kept (1) and (2) after seeing them. Any mission touching
  routines or triggers should re-ask all three.
- **Record state where the event finishes, under the lock, and have clients read it** (F1). It
  removed a whole class of per-tab "seen value" bugs.
- **Client presence needs an asymmetric rule** (F1). A wrong "on" marks a chat read and cannot be
  undone; a wrong "off" only costs a missed dot. Gate "on" on the acknowledged state and send
  "off" first.
- **Derived data lives at the repository seam, in the same transaction, with a guard test that
  enumerates every site and a synthetic proof it can fail** (F2).
- **A destructive bulk path runs in bounded chunks of whole units, never one transaction** (F2).
  The price is honest: partial progress, a retry that finishes it, and the UI saying so (F3).
- **A negative check needs a positive control** (F2: the `find -newermt` check that could not
  fail).
- **Layout tests should assert that content fits its box, not only outer-box overlap** (F2).
- **A HAT's risk is in its environment** (F3). With almost no code, all four high-severity
  issues were in the setup.

## Methodology Feedback

Plugin 1.2.4 throughout. These restate observations already in the flight debriefs; the flight
numbers say where each came from, so a sweep counts each occurrence once.

1. **flight-debrief, Phases 6 and 7: the operator is asked to confirm bookkeeping.**
   *Methodology observation.* Recurrence: 3 of 3 flights.
   - Phase 6 says to offer each squawk candidate and Phase 7 says to ask before marking a
     flight completed. Each flight's debrief asked both, and F3 also asked about test setup
     during planning.
   - At the mission debrief the operator said there were "too many check-ins" and named exactly
     these, together with test and setup details.
   - The project's own rule already delegates operator authority to ATC except for secrets, but
     the skills still mandate asking.
   - Cost: operator interruptions the operator judged unnecessary, at least six across the
     mission.
   - A local fix is pending (Action Items).
2. **flight, Phase 4 (premise audit): measuring empirical premises.** *Methodology
   observation.* Recurrence: 2 of 3 flights (F1 observation 5, F2 observation 1).
   - F1 recorded DD4's webview-visibility premise as unverified and moved it to a leg instead of
     probing at planning.
   - F2 measured its cost premise without the commit and flush. The skill asks that premises be
     verified, not how.
   - Cost: F1 turned a decision into a mid-leg discovery; F2 had a mid-flight divert, an added
     leg, an operator decision round and an accepted scale limit.
3. **flight-debrief, Phase 3 (run the full suite once).** *Methodology observation*, partly a
   local fix. Recurrence: 3 of 3 flights (F1 observation 4, F2 observations 5 and 6, F3
   observation 3).
   - F1: the host was loaded for the whole debrief.
   - F2: a crew spawn cannot hold a 30-minute wait for a quiet host and was ended by hand-back
     enforcement.
   - F3: the operator had just called the full suite too long. The project's "reuse the
     flight's gate" crew rule covered it.
   - Cost: split metric sources, one wasted spawn, and a skill instruction that conflicts with
     the operator's stated preference.
4. **behavior-test, Phase 4 (live mode) hand-back noise.** *Methodology observation.*
   Recurrence: 2 of 2 flights that ran a behavior test (F1 observation 2, F2 observation 3).
   - Live agents end turns asking to be resumed, and one stopped mid-burst.
   - Cost: a lost Validator closing summary (F1) and an extra round trip (F2).
5. **agentic-workflow, Phase 2d (commit) with no lint step.** *Methodology observation.*
   Recurrence: 1 flight (F2 observation 2).
   - Cost: a pushed commit that would fail CI lint, and a follow-up commit.
   - Local fix: squawk 0476. F3 ran the lint by hand before committing.
6. **agentic-workflow, Phase 2b (interactive legs): no rule for what closes a HAT's fixes.**
   *Methodology observation.* Recurrence: 1 flight (F3 observation 2).
   - Cost: a 53-minute gate cut short by the operator at about 19 minutes, and an aborted
     `PARALLEL_RESULT`.
   - Local fix: squawk 0478.
7. **behavior-test, wait-point rows that follow an action-only row.** *Methodology
   observation.* Recurrence: 1 flight (F1 observation 3).
   - Cost: a checkpoint rerun.
8. **flight, Phase 5b (design review) aimed at code for a HAT flight.** *Local lesson.*
   Recurrence: 1 flight (F3 observation 1).
   - The Flight Director added environment-feasibility questions, and the review found four
     setup defects.
   - No cost was incurred, so this is recorded as a practice to keep.
9. **The auto-mode permission check refused workflow steps.** *Local lesson.*
   - F1: a falsification edit and `git push` before the draft PR, costing two round trips.
   - This debrief: the `CLAUDE.md` delegation edit.
   - These are the harness's checks working as intended, not a methodology defect.
10. **behavior-test, fail then rerun-checkpoint.** *Local lesson*, positive. Recurrence: 1
    flight (F2 observation 4). Worked as designed.

## Action Items

**Operator:**
- [ ] Approve or reject adding the check-in delegation to `CLAUDE.md`, under Flight Operations,
  after the ATC paragraph. The proposed text:
  - The Flight Director decides two kinds of thing itself and reports them in its summary:
    debrief bookkeeping (which follow-ups to log as squawks, marking a flight completed), and
    test and setup details (where and how to test, the scratch environment).
  - Only these go to the operator: design choices, keep-or-change calls during a HAT, scope and
    merges.
  - The permission check blocked the edit at this debrief.
- [ ] Merge PR #418 (F3 and both debriefs).
- [ ] `pre-commit install` on this host (F2).

**Next mission (operator decision):**
- [ ] Plan the full-suite speed-up. Candidates by payoff:
  1. a touched-file to lane selector (squawk 0334's rule, automated);
  2. split the eight longest lanes (about 46% of the budget);
  3. tiered gating;
  4. less per-test boot cost.

  Also fold in squawk 0470 (the `chats-list` budget) and squawk 0467 (the recurring flake), and
  consider moving the HAT scratch kit into `scripts/`.

**Open squawks from this mission, in the Architect's order:**
1. A documentation batch:
   - [ ] 0469: Flight 1 patterns to `the_one/agents.md`;
   - [ ] 0475: Flight 2 patterns to `the_one/agents.md`. Before closing either, check both
     against the full pattern list in this debrief's Lessons Learned, plus the accepted-loss
     edges in one place.
   - [ ] 0474: `SECURITY-MODEL.md`, the search route.
   - [ ] 0478: the HAT closing rule.
   - [ ] 0476: lint in the commit step.
2. Defects:
   - [ ] 0477: the delete-flash timeout;
   - [ ] 0467: the fill-view flake.
3. Guards and coverage:
   - [ ] 0472: the CI image's SQLite is 3.40, so CI silently skips the search-index tests;
   - [ ] 0473: a `static/js/ui/` size guard, with `list-pane.js` at 839 lines.
4. With the gate work:
   - [ ] 0470;
   - [ ] 0468 (spec wording, low).

**Forward design notes (not action now):**
- [ ] When routines or triggered runs are next touched, re-ask:
  - newest-at-start counts as read;
  - a minimized window counts as viewing;
  - unread survival under retention;
  - a filter by run origin.

  Pin "a triggered run creates a web chat through the turn-end read-state path" as a tested
  contract, with a test that enumerates turn paths, as the erasure guard does for deletes.
  Make the turn-end hook a registry at its second consumer.
- [ ] Measure `mark_read`'s bulk write under the global lock at 1,000 chats (deferred since F1).
- [ ] At high routine cadence, revisit the 10x search and erasure limits. Deferred, bounded
  erasure is the sketched fix.
- [ ] The five Python modules at their ceilings (`repositories.py` 4,098, `api.py`, `app.py`
  4,067, `schema.py` 3,479, `diagnostics.py` 1,385): the next feature that touches them starts
  with a make-room leg.
- [ ] Packaging: read `the-one doctor`'s `chat search` line on the first Windows and macOS
  release candidates (SQLite 3.45 floor).
