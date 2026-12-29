# Flight Debrief: Step-limit stops survive a reload

**Date**: 2026-12-28
**Flight**: [Step-limit stops survive a reload](flight.md)
**Status**: completed (debriefed on the branch, before the release gate)
**Duration**: 2026-12-28 (charter to landing)
**Legs Completed**: 1 of 1 (`the-stop-is-stored`)
**Plugin version**: mission-control 2.1.0

Sources: the flight log and spec; a Developer interview and an Architect design review (both Sonnet, read-only, neither built it). No operator interview. Squawk 0567 shipped on the same branch and is covered where it taught something.

## Outcome

| Charter criterion | Result | Note |
|---|---|---|
| Notice and count survive a reload, a chat switch and a restart | Met | Browser tests for the first two. The restart is a unit test on a freshly restored session. |
| Continue on the latest turn only | Met | Browser tests, including a reload during the next turn. |
| Discord and Telegram chats show it in the web app | Met | On a stored connector chat, not a real Discord or Telegram account. |
| Never on a cancelled, failed or normal turn | Met | Unit tests on the stored record. |

**Was a sortie the right vehicle?** Yes. It reversed a recorded decision, had one cluster of decisions and fitted one leg.

## Findings

**What worked**
- **The Architect review before any code.** It found three high-severity problems: a resumed turn that could go unmarked, a notice lost during the next turn, and text already sent to a platform being hidden.
- **Following an existing pattern.** `cut_off` had already settled where such a record lives.

**What did not**
- **The search for old contracts looked for wording, not behavior.** It found every "not stored" statement and missed a test that expected `done` after reloading a step-limited turn. Searching the browser tests for `max_iterations=1` finds it.
- **Stub agents hide failures** (squawk 0569). The first gate failed because the leg moved code across a point where a stub already raised. Other tests with the same stub pass while the turn logs an error.
- **Squawk 0567 was too big for a squawk.** It added a prompt section and a field to each chat's stored record, with a rule for old records and one known gap. The operator chose a squawk for a wording change. When the work grew, the Flight Director should have told them.
- **0567 went ahead of squawk 0563,** which sortie 38 said to do before the next prompt layer. That condition was only in the debrief, so nobody saw it. Nothing was missed this time.

**Technical debt**
- **Each way a turn ends is becoming its own message field.** `stop_reason` describes one reply, while `step_limit` describes a whole turn. The Architect suggests one `turn_end` record before a third kind is added, and noted that changing it before v1.7.3 would avoid a compatibility reader. Kept as built: no third kind is planned, and the reader would be small.
- **Web, resume and connector turns each settle separately.** Squawks 0565, 0566 and 0568 all sit there.
- **`m41-subagents.json` describes the old sub-agent text,** by operator decision.

**Test metrics** (reused from the last standard gate, on the tree committed as `6886402a`)
- Unit: 15,245 passed, 17 skipped, 230 s at a start load of 4.14. Sortie 38: 15,214 and 17, 196 s. Sortie 37: 14,991 and 17, 208 s. The times are for reference only, because the host was busy.
- Browser: 100 items, Chromium, `PARALLEL_RESULT rc=0 total=81s lanes=3 engines=chromium failed=-`. Sortie 38: 77 s. Lane budgets: not measured.
- The release gate for v1.7.3 runs on this branch after this debrief. Its result is in the pull request.

## Methodology Observations
Plugin version 2.1.0 throughout.

1. **A squawk's scope gate does not reach the person who fixed its scope.** (Skill: squawk, Complete, step 3.)
   - What happened: the operator set the vehicle and the wording. The stored-record change came from the Flight Director's own brief, so the Developer had no breach to report.
   - Expected: the four criteria are checked again when the brief is written, and a failure is raised with the operator.
   - Cost: a stored-record change with no design review before the code.
2. **A debrief can order work without the order reaching the squawk.** (Skill: flight-debrief, Phase 6.)
   - What happened: "do 0563 before the next change that adds a prompt layer" was only in the debrief.
   - Expected: a condition like that is written in the squawk.
   - Cost: none this time.

## Action Items
- [ ] Squawk 0568: opening a chat while it resumes after a sign-in can lose the reply (defect, routine). First, because it loses work. Consider one sortie with 0565 and 0566 that gives all three paths one settle step
- [ ] Squawk 0569: stub-agent tests that pass on the failure path (defect, routine)
- [ ] Squawk 0563: do it before the next setting or prompt layer. The condition is now in the squawk
- [ ] Re-baseline the sub-agent evals before the next change to that text
- [ ] When a change reverses a behavior, search the tests for the setup that produces it, not only for its wording
- [ ] Check with a real screen reader whether reopening a chat reads the whole history aloud
