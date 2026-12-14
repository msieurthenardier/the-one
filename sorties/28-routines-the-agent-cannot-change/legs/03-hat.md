# Leg: hat

**Status**: completed
**Flight**: [Routines the agent can't change](../flight.md)

## Objective
A guided human acceptance session with the operator over routine locking. It covers the operator side (the form checkbox, the "Locked" chip, the operator's own actions on a locked routine) and the agent side (the agent's refusals with approval on and off, the locked line in its routine list, and a waiting change superseded by a lock). Issues are fixed inline until the operator is satisfied. Nothing merges before the operator's result.

## Context
- Legs 1 and 2 are committed (`28c08f78`, draft PR #436). The standard gate is green for both legs. The code review and the accessibility review both confirmed with no findings. The flight debrief is on the branch.
- Items left for a human to judge:
  - The wording: the checkbox label and hint, the chip, the agent's refusal sentence and its list line.
  - Where the checkbox sits in the form, and the chip next to "Made by the agent" (the approved mockup, Option A).
  - The accessibility advisory not taken: the chip is not part of a control's accessible description (the same as "Made by the agent").
- **Fix-vs-feature gate:** a look-and-feel fix rides inline. Anything that adds behaviour is promoted to a scoped design review first. A change spanning more than one surface gets a lightweight Developer design review before the implementing spawn.
- **Apparatus:**
  - A scratch dev instance on port 8490, with a scratch data directory under `$HOME` (`~/the-one-s28-hat/data`) and `THE_ONE_DEV_MODE=true`. It runs from a scratch working directory (`~/the-one-s28-hat/cwd`) and the repo's `.venv` on this branch.
  - The Flight Director starts it, records its PID and stops it by that PID. Ports 8484 and 8485 and the operator's default data directory are never used.
  - Seeded by the Flight Director through the API: a mock provider whose script calls, in order, `list_my_routines`, `change_routine` (routine "Daily digest", a new prompt), `cancel_routine` (routine "Daily digest"), then replies "Done."; an agent `hat-routines` on that provider with "Let this agent manage its routines" on and approval off; two operator routines, "Daily digest" and "Weekly review", both unlocked.
  - The operator opens the instance in their own browser through a one-time handoff link, which is written to a scratchpad file and not printed in chat. A fresh tab or browser needs a new link.

## Acceptance Criteria (verification steps; run one at a time with the operator)
- [x] H1. *(Operator: pass, 2026-12-14.)* **[unlocked] Routines tab** Agents → `hat-routines` → Routines.
  - Both routines are listed, with no "Locked" chip and no error line.
  - The ⋯ menu of each reads Run now, Edit, Delete.
- [x] H2. *(Operator: pass, 2026-12-14; wording and placement accepted.)* **[form]** Open Edit on "Weekly review".
  - After Repeat and before Save/Cancel, the box "Disallow agent self-configuration changes" is unticked, with the hint "The agent can still see this routine, but it can't change, pause or cancel it. You can still edit it."
  - Save is disabled. Ticking the box enables it; unticking disables it again. Tab reaches the box after Repeat, and Space toggles it.
  - Cancel the edit. The operator judges the wording and placement.
- [x] H3. *(Operator: pass, 2026-12-14.)* **[create locked]** Create a routine "Locked from the start" with the box ticked.
  - It saves, and its card shows "Locked". Reopening Edit shows the box ticked.
- [x] H4. *(Operator: pass on the second run, 2026-12-14. First run: the approval switch had not been turned on (the server log showed no PUT to the switch route; stored `requires_approval: False`), so the change and cancel applied as designed for approval off and "Daily digest" was deleted. The Flight Director recreated "Daily digest" through the API; the operator turned approval on, confirmed on the server, and re-ran. Not a defect.)* **[approval on] -> [a waiting change]** In the agent's Self-configuration, turn on "Require approval for routine changes". In a new chat with `hat-routines`, send any message.
  - The transcript shows the agent's routine list, then a change and a cancel held for approval.
  - Under "Waiting for approval" there is a change to "Daily digest".
- [x] H5. *(Operator: pass, 2026-12-14.)* **[waiting] -> [locked: superseded]** Edit "Daily digest", tick the box, Save.
  - The card shows "Locked".
  - The waiting change to "Daily digest" is gone from "Waiting for approval", with nothing left to approve or dismiss for it.
- [x] H6. *(Operator: pass, 2026-12-14.)* **[locked, approval on] agent refused** In the same chat, send another message.
  - The list shows "Daily digest" with "Locked by your operator: you can't change or cancel it." under it; the other routines have no such line.
  - The change and the cancel each answer "Your operator has locked routine {id}, so you can't change or cancel it." with the routine's id, not its name.
  - No new item appears under "Waiting for approval".
- [x] H7. *(Operator: pass, 2026-12-14. Server: `requires_approval: False`; the log has no applied agent write after H4 and shows the waiting delete `superseded` at H5's lock.)* **[locked, approval off] agent refused** Turn approval off, then send another message.
  - The change and the cancel are refused with the same sentence.
  - "Daily digest" is unchanged: same prompt, still listed, still on, still "Locked".
- [x] H8. *(Operator: pass, 2026-12-14.)* **[operator actions on a locked routine]** On "Daily digest":
  - Edit its prompt and Save: the change applies and the chip stays.
  - Switch it off and on: both apply.
  - Run now: it runs and its run shows in the details.
- [x] H9. *(Operator: pass, 2026-12-14.)* **[unlock] -> [agent allowed]** Edit "Daily digest", untick the box, Save. The chip goes. Send another message in the chat (approval off).
  - The list has no locked line for "Daily digest".
  - The change applies (the new prompt shows in the routine's details), and the cancel removes "Daily digest" from the Routines tab.
- [x] H10. *(Operator: pass, 2026-12-14.)* **[narrow window and theme]** At a narrow window, "Locked from the start" shows its chip without overflowing its card. In the other theme the chip and the box are readable.
- [x] H11. *(Operator: every step passed, 2026-12-14. No inline fixes were needed, so no gate ran in this leg. Instance stopped by its PID and `~/the-one-s28-hat/` removed.)* The operator is satisfied, and every inline fix is committed with the standard gate green.

## Implementation Guidance
1. Start the apparatus and seed it. Write the handoff link to a scratchpad file, and give the operator that file's path.
2. Present one step at a time, wait for the operator's report, and fix issues inline per the gate above.
3. After each fix: `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` (standard), then re-verify the step.
4. At the end: stop the instance by its recorded PID, remove `~/the-one-s28-hat/`, and commit the leg's fixes and artifacts.

## Citation Audit
- `the_one/agent/tool_names.py` — `list_my_routines`, `change_routine`, `cancel_routine`: verified.
- `the_one/routines/tools.py` — `change_routine` and `cancel_routine` take `routine` (name or id): verified.
- `the_one/routines/limits.py` — `MSG_LOCKED = "Your operator has locked routine {id}, so you can't change or cancel it."`: verified.
- `the_one/llm/mock.py` — `responses` scripts a sequence, indexed by the tool messages since the last user message: verified.
- `the_one/gleepglorp/guide/self-configuration.md` — "Waiting for approval", Approve and Dismiss: verified.
- `CLAUDE.md` "Behavior-test credential convention": followed for the apparatus.
