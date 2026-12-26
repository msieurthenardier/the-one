# Flight Debrief: Sub-agents on for new agents

**Date**: 2026-12-25
**Flight**: [Sub-agents on for new agents](flight.md)
**Status**: completed (debriefed on the branch, PR #468)
**Duration**: 2026-12-24 to 2026-12-25 (charter to landing)
**Legs Completed**: 3 of 3 (`default-and-approval`, `editor-and-docs`, `hat-and-alignment`)
**Plugin version**: mission-control 2.0.0

Sources: the flight log and spec; a Developer interview and an Architect design review (both Sonnet, read-only, neither built it); the operator's look at a running copy. No extra operator interview.

## Outcome

| Charter criterion | Result | Note |
|---|---|---|
| On for new agents | Met | From the form, the API and an approved proposal. The form and the card show it first. |
| Existing agents keep theirs | Met | A legacy import could have carried the switch in; the code review caught it. |
| GleepGlorp can adjust it | Met | By card and by form fill, with scripted replies. No real model was tried. |
| Agents still cannot | Met | Agents got no new way to read or change it. |

**Was a sortie the right vehicle?** Yes: one cluster of decisions and two sensible legs. The older race in the editor's save came up on the way and was bounded to one guard, with the rest in squawk 0560.

## Findings

**What worked**
- **The first design review** stopped the default from being changed on `AgentConfig`, which would have turned sub-agents on in the evals and in imports.
- **The accessibility review** found a warning that a screen reader might never announce. The two code reviews had different blind spots, so both were worth having.

**What did not**
- **The gate left out every browser test this sortie added.** A new test in an existing file has no lane in the test catalog, and the gate drops it without a word (squawk 0561). The tests ran only because the Developers also ran files and lanes by hand. Earlier sorties that added tests to existing files were probably hit too; not checked.
- **A gate passed on 28 browser tests** when doodlebug took longer than its 60 seconds. The lanes were run by hand to cover it.
- **The first draft missed who else writes the setting.** A search for direct `AgentConfig(` constructors, `save` callers and rename and delete routes would have found the evals, the import and the off mark's gaps before the review did.
- **A late answer was planned for create only.** The edit save had the same fault.

**Technical debt**
- **The Sub-agents section keeps its own state beside the form.** It is sound for two fields, but fill, follow, save and refusals each have a branch for it, and the key list is declared three times. A second such section would copy all of it.
- **`agent-editor-controller.js` is at 791 of 800 lines.**
- **Nothing makes a new route update the off mark.** `sync_mark` is called by hand at five places.
- **The evals still measure agents with sub-agents off**, which is no longer what a new agent is. The tools' text adds about 780 tokens (last recorded eval report); how often a model uses them unasked, and how small local models cope with them, are unmeasured.

**Test metrics** (reused from the last standard gate, on the tree committed as `894c5401`)
- Unit: 14,991 passed, 17 skipped, 208 s. Sortie 36: 14,946 and 17, 329 s. Sortie 35: 14,910 and 17, 294 s. No sign of the growth sortie 36 wondered about.
- Browser: 100 items, Chromium, `PARALLEL_RESULT rc=0 total=77s lanes=3 engines=chromium failed=-`. Lane budgets: not measured.
- The host was busy, so the times are for reference.
- The release gate for v1.7.1 ran on this branch afterwards and passed: 14,992 unit, 207 s; `PARALLEL_RESULT rc=0 total=2288s lanes=27 engines=chromium,webkit failed=-`. It is the full two-engine run owed since sortie 36.

## Methodology Observations
Plugin version 2.0.0 throughout.

1. **A changed default is not traced to everyone who builds or writes the object.** (Skill: sortie, flight design; and the risk checks of agentic-workflow 2a.)
   - What happened: DD1 put the default on the model. The interface-change check asks for consumers of a changed symbol; a default changes no symbol.
   - Expected: a check that lists every constructor and every insert when a default changes.
   - Cost: a redesign in review 1, and one more hole found after implementation.
2. **A hands-on step was optional and unanswered, so the sortie waited.** (Skill: agentic-workflow, 2d.)
   - What happened: the PR stayed a draft until the operator asked for a link. The look took one message.
   - Expected: offer a ready link with the draft PR.
   - Cost: the PR waited overnight, no rework.

## Action Items
- [ ] Squawk 0561: the standard gate leaves out new browser tests (defect, grounding). Do this one before the next flight that adds browser tests
- [ ] Squawk 0562: show that three review-fix tests can fail (servicing, routine)
- [ ] Squawk 0559: a renamed agent's background work ignores its switch (defect, routine)
- [ ] Squawk 0560: a late save answer lands on another agent's page (defect, routine)
- [ ] An eval baseline with sub-agents on: token cost, and small local models. It uses plan quota, so the operator approves it first
- [ ] The next flight that touches the agent editor's save: split `save()` out of `agent-editor-controller.js` first, and give staged sections one shared contract before adding a second
- [ ] Decide whether the gate should retry, or fail, when doodlebug runs out of time
