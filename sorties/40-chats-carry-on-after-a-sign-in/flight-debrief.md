# Flight Debrief: Chats carry on after a sign-in

**Date**: 2026-12-29
**Flight**: [Chats carry on after a sign-in](flight.md)
**Status**: completed (debriefed on the branch, before the release gate)
**Duration**: 2026-12-29 (charter to landing)
**Legs Completed**: 2 of 2
**Plugin version**: mission-control 2.1.0

Sources: the flight log and spec; a Developer interview and an Architect design review (both Sonnet, read-only, neither built it). No operator interview.

## Outcome

| Charter criterion | Result | Note |
|---|---|---|
| The wait survives a reload, a switch and a second window | Met | Browser tests for all three, with a stub sign-in service. |
| Shows as working, Stop works, the card stays away | Met | Browser and unit tests. A double Stop was reproduced as broken in review, then fixed. |
| Messages wait their turn, nothing lost | Met | A web message is tested through real parts. A Discord or Telegram message that comes **during** the resume is tested with a stand-in only. |
| First result marked operator-only in connector chats | Met | Unit tests on the stored and live values. Squawk 0565 closed. |

Not tried by hand, nor with a real sign-in service or a real Discord or Telegram account.

**Was a sortie the right vehicle?** Yes. One outcome, one cluster of decisions. Leg 1 was heavy (13 criteria); "Stop and settle" could have been its own leg.

## Findings

**What worked**
- **The Architect review before any code.** It found three high-severity problems: routines kept on old settings, a Stop that left the chat waiting, and a message the next redraw would wipe.
- **The Reviewer ran probes.** The double Stop was found by running it, not by reading.
- **Reviewing a frozen copy while the next leg was built.** The findings joined leg 2's pass, so one gate covered both.

**What did not**
- **Stop was designed as a list of task states.** Three later problems were Stops the list did not have: during a paused turn's save, a second Stop, and behind another turn's lock. A table of wait states against events would have shown them.
- **"Stop ends a wait" was added after the design review and not reviewed again.** Most later fixes were there.
- **Sortie 05 recorded these edges and logged no squawk.** They came back only through squawk 0568.

**Technical debt**
- **`_resume.py` holds a second copy of the ordinary turn's frames, settle order and Stop handling.** The uninterruptible Stop exists only there; squawk 0570 leaves the ordinary turn open. One shared step for web and resumed turns is worth a small sortie. Connector turns can stay out.
- **A wait has no single owner.** Its state is in the agent's deferred calls, the claim, the pending Stop, the answered mark and the cancel tokens. Gather it into one record before the next change here.
- **No test for a shutdown that cancels a resume in flight.**
- `app.py` is well under its ceiling now, so the ceiling can come down.

**Storing the wait, so it survives an app restart,** needs a stored marker, the deferred calls, remaining steps and loaded tools, putting them on a rebuilt agent, and a new sign-in flow after the restart. That is its own flight. Do it only if restarts during a sign-in are really a problem.

**Test metrics** (reused from leg 2's standard gate, on the tree committed as `266e537f`)
- Unit: 15,300 passed, 17 skipped. Sortie 39: 15,245 and 17.
- Browser: 100 items, Chromium, `PARALLEL_RESULT rc=0 total=88s lanes=3 engines=chromium failed=-`. Sortie 39: 81 s. The host was busy, so times are for reference only. Lane budgets: not measured.
- The accessibility fixes and the version came after that gate. The release gate runs on the final commit, and its result is in the pull request.

## Methodology Observations
Plugin version 2.1.0 throughout.

1. **Behavior added in answer to a design review is not itself reviewed.** (Skill: flight, design review.)
   - What happened: the Flight Director added "Stop on a waiting chat ends the wait" after cycle 1 and skipped cycle 2, because the other changes were the reviewer's own fixes.
   - Expected: a new behavior triggers a second look, limited to that behavior.
   - Cost: one blocking review finding and part of a fix pass.
2. **"Known edge, recorded" has no follow-up.** (Skill: flight, design decisions.)
   - What happened: sortie 05 wrote down two edges that lose work.
   - Expected: a recorded edge that can lose the operator's work also gets a squawk.
   - Cost: the edge stayed in the app until this sortie.

## Action Items
- [ ] Squawk 0569, then one small sortie for a shared settle and Stop step (squawks 0570 and 0566)
- [ ] For turn-lifecycle work, put a table of states against events in the design, double Stop included
- [ ] Squawk 0571: check a reload of a waiting chat with a real screen reader
- [ ] Still open from DD7, for the operator to weigh: a chat started from Discord or Telegram cannot wait for a sign-in; a resumed turn stops its sub-agents when it ends; REST messages take no lock
