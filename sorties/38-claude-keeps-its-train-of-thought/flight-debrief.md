# Flight Debrief: Claude keeps its train of thought

**Date**: 2026-12-26
**Flight**: [Claude keeps its train of thought](flight.md)
**Status**: completed (debriefed on the branch, PR #469)
**Duration**: 2026-12-26 (charter to landing)
**Legs Completed**: 3 of 4 (`replay-and-recover`, `one-start-per-chat`, `updates-and-live-check`); `hat-and-alignment` was skipped by the operator
**Plugin version**: mission-control 2.0.0

Sources: the flight log and spec; a Developer interview and an Architect design review (both Sonnet, read-only, neither built it). No extra operator interview.

## Outcome

| Charter criterion | Result | Note |
|---|---|---|
| Tool search | Met | Live on Sonnet 5.6 and Opus 5.6, through the real factory, agent and provider. |
| Reopening | Met | Live with a later date and a new note, on both. Not tried by restarting the running app. |
| Edits still apply | Met | Live for instructions and a tool turned off (Sonnet 5.6). The rest are offline tests. |
| Stuck chats recover | Met, on constructed chats | The real API refused one with the operator's error, and the finished code recovered. No chat written by v1.7.1 was tried. |

The constraint on other providers and older models held, by comparing request bodies. The charter also expected a live check through a Claude plan. That did not happen, because the plan refused Sonnet 5.6.

**Was a sortie the right vehicle?** Just. It was one outcome and one cluster of decisions, but with eleven decisions, three high-risk legs and edits to the frozen loop it was at the limit.

## Findings

**What worked**
- **A live check before the design was locked.** It settled what the docs left open, for about $0.11, and made a more complicated recovery path unnecessary.
- **A test double that enforces the API's rule.** It was first shown to fail on the old code for each known cause, so every later leg had a real target.
- **The Developer checking each leg first.** In leg 2 it found that a reopened chat would send `search_tools` twice, which the API refuses.
- **The flight review.** It reproduced an endless retry that three gates had passed.

**What did not**
- **The plan was chosen for the first live check without reading the earlier logs.** Sorties 17 and 33 both recorded that it refuses this model.
- **The final live check ran before the review.** The review then changed the retry and re-sync code, so that code is proven offline only.
- **The only upgrade test on the same data was in the optional hands-on leg.** When that was skipped, the test went with it.
- **Two criteria were too loose.** None put a limit on retries. "If the 400 names no tool, drop all changes" would have let an unrelated error take a tool away for good.
- **The reviewer first skipped the new tests** (about 3,000 lines) and said so. Reading them found one that sent nothing and could not fail.

**Technical debt**
- **The list of settings that shape the prompt is kept by hand** (squawk 0563).
- **Recovery depends on the API's English error text,** and so does the test double. If the wording changes, every test passes and chats get stuck again.
- **Which models are supported is two hand-kept version rules.** A model with a new kind of name gets only recovery, which costs a failed request and the reasoning each time.
- **There is no way to send new built-in prompt text to existing chats.** The operator decided that it should not reach them, but a safety fix might have to.
- **Several files are close to the 800-line limit:** `factory.py` 798, `tests/test_chat_prefix.py` 794, `anthropic_provider.py` 777, `llm/base.py` 772.
- **No browser test chats on a model that keeps a record,** so the browser result only shows that nothing else broke.

**Test metrics** (reused from the last standard gate, on the tree committed as `e1139b86`)
- Unit: 15,214 passed, 17 skipped, 196 s. Sortie 37: 14,991 and 17, 208 s. Sortie 36: 14,946 and 17, 329 s. The sortie added 223 tests, and the tier did not get slower. The same tier took 289 to 613 s in earlier runs today, on a busier host.
- Browser: 100 items, Chromium, `PARALLEL_RESULT rc=0 total=77s lanes=3 engines=chromium failed=-`. Lane budgets: not measured.
- The release gate for v1.7.2 ran on this branch afterwards and passed: 15,215 unit passed, 17 skipped; 5,772 browser tests passed, 7 skipped; `PARALLEL_RESULT rc=0 total=3142s lanes=27 engines=chromium,webkit failed=-`. v1.7.1's took 2288 s. The host became busy during the run (15-minute load 20 at the end), and four lanes passed over budget (contracts-controls 950 of 540 s, chats 552 of 450, settings 493 of 480, gleepglorp-kinds 453 of 450), so this is not a budget reading.

## Methodology Observations
Plugin version 2.0.0 throughout.

1. **A check against an outside service is not placed relative to the review.** (Skill: agentic-workflow, 2b to 2d.)
   - What happened: the live check was the last step of the last leg, as designed. The review came next and changed the code it had proven.
   - Expected: outside checks that cost money run after the review, or the budget covers a second run.
   - Cost: the final retry and re-sync code was never run against the real API.
2. **An optional leg can hold the only proof of a criterion.** (Skill: sortie, flight design; and agentic-workflow, 2b.)
   - What happened: the upgrade from the old version on the same data was only in the hands-on leg, which the operator may skip.
   - Expected: a check at design that every criterion is proven without the optional leg.
   - Cost: "stuck chats recover" rests on constructed chats.
3. **Design does not ask whether an outside dependency is usable, or whether earlier logs say so.** (Skill: sortie, flight design, reconnaissance.)
   - What happened: the design assumed that the plan would serve the model.
   - Expected: search earlier flight logs for the model and the credential before planning a live check.
   - Cost: one refused request, a second round with the operator for a key, and a charter expectation not met.

## Action Items
- [ ] After updating, the operator opens the chat that was stuck and sends a message. This is the first use by hand
- [ ] Squawk 0563: tie the prompt's inputs to the chat record with a test (servicing, routine). Do it before the next change that adds a setting or a prompt layer
- [ ] Keep the live check as an opt-in developer command with a request cap, and run it for each new Claude model and SDK update. The script was a throwaway
- [ ] Decide how a safety fix to the built-in prompt text would reach existing chats
- [ ] Squawk 0564: a reset during a chat's re-sync is undone (defect, routine)
- [ ] Split `factory.py` before the next change there
- [ ] Try one chat through a Claude Plan sign-in, when a plan serves a supported model
