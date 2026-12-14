# Flight Debrief: Routines the agent can't change

**Date**: 2026-12-13
**Flight**: [Routines the agent can't change](flight.md)
**Status**: in-flight at this debrief (legs 1 and 2 committed, `28c08f78`, draft PR #436; the HAT had not run). **Addendum 2026-12-14:** the operator's HAT passed all ten steps with no inline fixes (H4 re-run once: the approval switch had not been turned on, not a defect), and the flight was marked `completed`.
**Duration**: 2026-12-13 (planning, both legs, review and commit in one day)
**Legs Completed**: 3 of 3 (`routine-lock-backend`, `routine-lock-ui`, `hat`)
**Plugin version**: mission-control 1.2.6

## Outcome Assessment

### Objectives Achieved
An operator can lock a single routine. The routine form has a "Disallow agent self-configuration changes" checkbox with a hint, and a locked routine's card shows a "Locked" chip. With routine self-configuration on, the agent's `change_routine` and `cancel_routine` refuse a locked routine with "Your operator has locked routine {id}, so you can't change or cancel it." The refusal holds with approval on and off, and is checked again inside the write transaction. The agent still sees the routine in `list_my_routines`, under a "Locked by your operator" line. Locking supersedes the agent's waiting changes to that routine.

Delivered:
- one commit, `28c08f78` (36 files, +1,472/-68), schema v62;
- no review fix pass: the code review and the accessibility review both confirmed on the first cycle;
- no change to platform prompt text, so no eval run.

### Charter Criteria (sortie)
Assessed before the HAT. Each "met" rests on automated tests; the HAT is the operator's confirmation.

| Criterion | Status | Note |
|---|---|---|
| The operator can lock and unlock any routine, including an agent-made one, through "Disallow agent self-configuration changes"; it is saved and the card shows "Locked" | Met (tests), HAT H2-H5, H9 | Browser tests cover the create body, edit Save gating, lock and unlock, and the chip next to "Made by the agent". |
| With approval on or off, `change_routine` and `cancel_routine` refuse a locked routine with a plain sentence and no proposal; `list_my_routines` marks it | Met (tests), HAT H6-H7 | Race tests for both approval modes were falsified. The sentence names the id only (the trusted-tool echo rule). |
| Locking supersedes pending proposals; the operator's own edits, Run now, on/off, delete and GleepGlorp-approved changes still work | Met (tests), HAT H4-H5, H8 | The supersede-on-lock test was **not** falsified (see Testing). `approve_proposal` deliberately has no lock check: the supersede is what stops a stale approval, so the two decisions depend on each other. |
| Only the operator can set or clear the lock; no agent tool or agent path can change it | Met for every agent routine tool path | `locked` is a keyword-only service argument that only the operator REST routes pass. The charter's "no agent path" is stronger than the security model: an agent with execution tools that reads the local-API credential could call the REST route. `SECURITY-MODEL.md` records that gap honestly; the charter wording overstates it. |

### Was a sortie the right vehicle?
Yes. It was one outcome with one cluster of decisions (what a lock forbids, its visibility, its default, what happens to waiting changes), settled in one planning conversation. Two legs plus a HAT fitted the soft limit. Nothing escalated, and no second decision cluster surfaced. The work did touch a schema and a security-sensitive surface, which is why it was a sortie and not a squawk.

## What Went Well
- **Front-loaded review paid off.** One Architect cycle plus one Developer design review on the high-risk leg caught the real hazards before any code:
  - `MSG_LOCKED` echoing the stored routine name (a trusted-tool rule violation);
  - `App.ui.field` throwing for a checkbox;
  - a race test that contradicted DD4;
  - the repository → service import cycle for the log emitter;
  - `_INSERT_COLS` being derived, so the new column needed an explicit rewrite.

  The flight-end review then found nothing to fix.
- **The authority boundary is a signature, not a convention** (DD2). Every agent write path lacks any way to pass `locked`, and a test pins that the tool rejects an extra `locked` argument.
- **The UI stayed inside existing factories.** No new CSS, no new factory, no inventory row; the accessibility review found nothing.
- **The two-leg split** (risky backend, then low-risk UI) gave the reviewers a coherent diff and let the UI leg land in under ten minutes.

## What Could Be Improved

### Process
- **The sortie was numbered on a stale local `main`.** Planning chose 27, but sortie 27 ("Start at sign-in") had merged on origin. The Flight Director renumbered to 28 mid-planning. The cost was a renumbering pass and a mockup artifact whose title still says "Sortie 27". Fetch before numbering (Methodology Observation 1).
- **The debrief ran before the HAT.** The operator, through ATC, asked for the debrief in the same PR and a stop at the HAT. So the charter assessment above is test-based, and the flight's `completed` transition waits for the HAT result.

### Technical
- **Lock semantics live in three places:** the early check in `service.agent_change`, the approval-off `precheck`, and an inline `SELECT locked` in `proposals.insert_pending`. Each has a reason (fast refusal, then the two binding in-transaction checks). But nothing enforces that a future agent write path (a fifth routine tool, a bulk operation) adds its own check. `insert_pending` is also the first place the proposals repository reads a column of the routines table.
- **Module ceilings rose again:** `routines/service.py` 805 → 824 and `db/schema.py` → 3492. `service.py` now holds validators, views, agent-change logic and CRUD; it is the real split candidate. `schema.py` grew 15 lines on a long migration chain.
- **The leaf-module log emitter** (`routines/limits.py::log_proposal`) is sound, but it leaves `service._log_proposal` as a one-line delegate.

### Documentation
- `CLAUDE.md` says 16 unit skips under `THE_ONE_TEST_NETNS=1`. The observed figure has been 17 for at least two flights (this gate, and sortie 27's debrief).
- There is no recorded list of every place the schema version is pinned. Leg 1 had to chase about 28 version pins across `test_db_migration.py`, `test_chat_search_index.py` and `test_gleepglorp_fill_store.py`, plus REST and view key sets. The leg listed them in advance, which worked, but each schema flight rediscovers them.

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|---|---|---|
| Renumbered 27 → 28 during planning | Local `main` was one commit behind origin | Yes: fetch before numbering |
| Log emitter moved to `routines/limits.py` | The repository can't import the service | Yes, as a named pattern (see Recommendations) |
| Supersede log lines emitted after commit | A rolled-back lock must not log supersedes that didn't happen | Yes: collect in the transaction, log after commit |
| Leg 2's build-once chip test repaints through the enable switch | The 3 s poll runs only while a run is in progress | No; test-local |
| Debrief before the HAT | Operator instruction via ATC | No; operator's call for this sortie |

## Key Learnings
- For an operator-owned flag on an agent-writable record, the design is a checklist:
  - a keyword-only service argument that only operator routes pass;
  - an in-transaction recheck on every agent write path (approval on and off);
  - an id-only refusal message;
  - a test that the agent tool's signature lacks the flag.

  Self-configuration surfaces will want more of these.
- When a rule depends on another rule to stay safe, write the dependency down. Here `approve_proposal` skips the lock only because locking supersedes waiting proposals; a future "restore a superseded proposal" feature would reopen the hole.

## Test Metrics
Sources named for each number. No lane-budget reading this flight (no `make gate-release`, no quiet-host run); budgets not measured. Both gates are reused per the crew file: they ran on the tree that became `28c08f78`, and only sortie Markdown changed after the leg 2 gate.

| Run | Numbers | Source |
|---|---|---|
| Leg 1 `make test-unit` (no netns) | 14,144 passed, 12 skipped | flight log, leg 1 |
| Leg 1 standard gate, unit tier (`THE_ONE_TEST_NETNS=1`) | 14,141 passed, 17 skipped; browser capped `floor 11, edited 0, change 59, in-file 0, query 30`; rc=0 | flight log, leg 1 |
| Leg 2 new browser tests | 10 passed, first run | flight log, leg 2 |
| Leg 2 static guards, inventory, ownership, size, guide | 514 passed | flight log, leg 2 |
| Leg 2 standard gate | rc=0; capped `floor 26, edited 1, change 43, in-file 0, query 30` | flight log, leg 2 |
| Code reviewer's targeted run | 914 passed (12 files) | review report |

- **Comparison:** sortie 27's debrief recorded 14,107 passed, 17 skipped (gate-full unit tier). This flight's 14,141 adds about 34, consistent with the new routine unit tests. The skip counts (12 without netns, 17 with) match sortie 27's; the 17 is the netns count, not drift.
- **Flakes:** none observed.
- **Redundancy:** no test made redundant; the code review found none.
- **Not falsified:** the supersede-on-lock test, `test_change_routine_has_no_locked_argument` and the keyword-only test, the REST tests, `TestSchemaV62`, the list-line test, the GleepGlorp view and apply tests, leg 2's label/position and narrow tests, and the build-once test (which by design passes either way). The supersede test and the signature tests guard security-relevant behaviour and should be falsified.

## Methodology Observations
Plugin version 1.2.6 for all of these.

1. **sortie, Plan step 3 (assign the sequence number): scanned a stale working tree.**
   - What happened: the skill says to scan existing sorties for the next number. The Flight Director scanned the local checkout, one commit behind origin, and chose 27, which origin had already used.
   - Expected: a step to fetch and compare against the default branch's remote before numbering (or a check for an open branch or PR with that number).
   - Cost: a renumbering pass (new files written, old drafts removed), a citation re-check against the new base, and an external artifact (the mockup) left with the wrong number.
2. **flight-debrief, Prerequisites and Phase 7: debrief before a pending HAT leg.**
   - What happened: the operator asked for the debrief in the PR before their HAT. The skill requires a `landed` flight and assumes every leg ran. The Flight Director debriefed with the flight `in-flight`, assessed the charter on tests, and deferred the `completed` transition until the HAT result.
   - Expected: guidance for a debrief run while an operator-run HAT leg is still pending (what to assess, and when the status transition happens).
   - Cost: none beyond judgement; recorded as a data point.
3. **agentic-workflow, Phase 2a (risk-tiering): high tier plus design review worked.**
   - One Developer design review on the high-risk leg, after one Architect cycle, led to zero fix passes at flight review. The low-risk UI leg skipped its review with no cost. A data point for the tiering rule, not a difficulty.
4. **agentic-workflow, Phase 2b: falsification is reported but not required per security-relevant test.**
   - What happened: the Developer's prompt asked to falsify named tests; it did, and reported others as not falsified. Two security-relevant tests (supersede-on-lock, the tool signature) were among those not falsified, and the flight review accepted that.
   - Expected: the leg design names which tests must be falsified, and the Reviewer checks that list.
   - Cost: a residual gap, logged as squawk 0506.

## Recommendations
1. **Split `routines/service.py` before the next routines feature.** Move the agent-change half (`agent_change` and the proposal helpers) into `routines/agent_change.py`, or move the validators and views out. It is 24 lines over the rule.
2. **Add one structural test that every agent-facing routine write goes through a lock check**, by enumerating the agent write entry points. This turns the three-place check from "each known path is tested" into "a new path can't skip it". Needs a design call on how to enumerate; next routines flight.
3. **Record the operator-owned-flag pattern** (Key Learnings) in `the_one/agents.md` "Project Conventions", alongside the leaf-module pattern for cross-layer routine text and logging. Also state in the "Locked routines (sortie 28)" bullet that `approve_proposal`'s missing lock check depends on supersede-on-lock.
4. **Follow-up sortie candidates:**
   - GleepGlorp proposing a lock. This changes the routine kind's fields, which are platform prompt text, so it needs an eval run against `m36f3-gleepglorp.json`. First decide whether a lock should be proposable at all, since the point of the lock is that it comes from the operator.
   - Telling the agent when a lock dropped its waiting change (currently silent, by design).
5. **Keep a schema-version pin checklist** in `the_one/agents.md` (every file that pins `CURRENT_VERSION` or a row-key set), so the next schema flight starts from it.

## Action Items
- [x] HAT (leg 3): passed 2026-12-14; flight marked `completed`.
- [ ] Sortie candidate (operator, during the HAT): a notification dot on the agent's page and the Self-configuration tab when self-configuration changes are waiting for approval.
- [ ] Squawk 0505: `CLAUDE.md` unit skip count under `THE_ONE_TEST_NETNS=1` is 17, not 16.
- [ ] Squawk 0506: falsify the supersede-on-lock test and the `locked`-argument signature tests.
- [ ] Recommendations 1-3 and 5 for the next routines flight or maintenance; recommendation 4 as sortie candidates.
