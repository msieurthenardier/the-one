# Flight Debrief: One-click MCP reconnect

**Date**: 2026-12-24
**Flight**: [One-click MCP reconnect](flight.md)
**Status**: landed (debriefed on the branch, PR #464)
**Duration**: 2026-12-23 to 2026-12-24 (charter to landing)
**Legs Completed**: 3 of 3 (`library-and-connect`, `one-reconnect-button`, `hat-reconnect`)
**Plugin version**: mission-control 2.0.0

Sources: the flight log and spec; a Developer interview and an Architect design review (both Sonnet, read-only, neither built it); the operator's hands-on check. No extra operator interview: the log holds every ruling.

## Outcome

| Charter criterion | Result | Note |
|---|---|---|
| One button | Met | More fully than planned: the Sign in buttons went too, at the operator's request. |
| Saving connects | Met | Remote servers, local programs, and approved changes on an open page. |
| Current library | Met | `mcp` 2.4.0. A renewal after a restart was tested on a stand-in server, not with a real service. |
| MCP logo | Met | The Library list was the only place that showed the generic icon. |

Also fixed: a changed address used to send the old server's access token to the new one; a slow server or a short outage signed the user out; connecting to a stopped server could answer with a bare server error.

Not tried: the desktop app window, and a sign-in with a real service. Closing the sign-in window was accepted by the operator as "a little awkward".

**Was a sortie the right vehicle?** It worked, but it was two. The library with the sign-in safety rules (DD1 to DD5, DD7) is one cluster of decisions; the page (DD6, DD8 to DD10) is another. The first review's three high findings were all about the first, and both hands-on passes were about the second. The sign-out on a changed address fixed an existing leak and could have shipped alone. The operator joined the two on purpose, because the update already touched the page; the Flight Director should have named the split and its price then.

## Findings

**What worked**
- **A trial of the update before the plan.** It named all four failures and their causes, so the library part had no surprises.
- **The design review.** It found that a late sign-in could undo the new sign-out rule, and that a check on every save would make a slow server sign the user out.
- **Forced order in the race tests**, each shown to fail without its fix.
- **The hands-on check.** One look at a cancelled sign-in found what three reviews had not.

**What did not**
- **The approved mockup showed only the status line.** The sign-in block below it, with its own button and its own error, was not in the picture. The Sign in button was approved and then removed, and a cancel looked like a failure.
- **Nobody listed how a sign-in can end.** Success, cancel, closed window, refusal, timeout and a failed request, each with and without a window to watch. The desktop app signs in through the system browser; that was knowable at planning, and it came up only in the last review.
- **One error was trusted to mean one thing.** DD4 took `MCPAuthRequired` as "the sign-in is dead". An outage of the sign-in service raises it too, and the plan deleted the sign-in on it. Found by the leg 1 Developer.
- **The Flight Director logged squawk 0555 against the wrong file.** Corrected.

**Technical debt**
- **The outage check reads the library's requests.** `the_one/mcp/oauth/provider.py` overrides a private method of `mcp` and tells discovery from renewal by the shape of the request. A rename would turn it off without an error, and outages would sign users out again. The exact version pin and the outage tests are the only alarm.
- **The late-write guard can be left out.** It is one idea (write only if what I started from still holds) with three markers: the sign-in number, the settings, the access token. A caller that passes none is not refused. One does so: the agent's own Test (squawk 0553).
- **The page's sign-in state is spread over two files**, with four ways to learn an outcome (message, token poll, cancelled id, closed window). The next change there should start from a table of states and endings.
- **Overlapping browser tests**, judged mostly by name: `test_flow_studio_mcp_editor_signin_lifecycle.py:156`, `_status.py:521` and `:543`, `_reconnect.py:159`, `:180` and `:197`. `test_mcp_test_connection_button.py` no longer tests a button.
- **Two sign-ins can wait at once** after a second Reconnect. Both are for the same address and the last one wins. By reading only; not tested.

**Test metrics** (reused from the last standard gate, on the tree committed as `d37f4781`)
- Unit: 14,946 passed, 17 skipped, 329 s. Sortie 35: 14,910 and 17, 294 s.
- Browser: 100 items in Chromium and WebKit, `PARALLEL_RESULT rc=0 total=99s lanes=3 engines=chromium,webkit failed=-`. Lane budgets: not measured.
- The host was busy (load about 5), so the times are for reference. Unit runs in this flight took 208 to 358 s, and 190 to 294 s in the two sorties before. One reading on a quiet host would show whether it is growing.
- Flakes: one setup error in `test_destroy_is_idempotent` (cause not proven; its handler has since been changed), and the midnight failure (squawk 0555).

## Methodology Observations
Plugin version 2.0.0 throughout.

1. **A mockup can leave out the part that goes wrong.** (Skill: sortie and flight design; the crew file's mockup rule.)
   - What happened: the approved mockup and its table covered one line of the page. The neighbouring block and the cancel state were not shown.
   - Expected: a mockup shows the whole region that changes, with its failure and cancel states, and names each place the page runs in (browser, desktop app).
   - Cost: two hands-on passes, one more gate, two more review rounds.
2. **Joining requests during planning is not checked against "one cluster".** (Skill: sortie, steps 1 and 5.)
   - What happened: the operator widened the request after qualification. The charter was redrawn, but the criteria were not checked again out loud, and step 5 did not catch it.
   - Expected: a widened charter is qualified again, and the operator hears the price of joining.
   - Cost: a diff of about 90 files with stored sign-ins and page layout in one review.
3. **The Developer ran on Opus**, against the crew file's Sonnet. (Skill: agentic-workflow, model selection.) The Flight Director chose it for the sign-in work and logged it only later. A deviation should be recorded when it is made.

## Action Items
- [ ] Squawk 0553: an agent's MCP Test can save the old server's tools; with it, make the guard's arguments required (defect, routine)
- [ ] Squawk 0555: a reconnect test fails across midnight; with it, the stale comment at `_reconnect.py:188` (defect, routine)
- [ ] Squawk 0556: a chat shows a cancelled sign-in as "OAuth failed: access_denied" (defect, routine)
- [ ] Squawk 0557: overlapping MCP page tests (servicing, routine)
- [ ] After the update: cancel one MCP sign-in in the desktop app, and let one real sign-in renew
- [ ] A later sortie: replace the deprecated `OAuthClientProvider` with `mcp.client.oauth`. Start with a trial, because only names and docstrings were read: its outage error and compare-and-set store could replace the outage check and part of the guard. Do it before the next `mcp` update that changes `client/auth`
- [ ] Every `mcp` update until then: read `the_one/mcp/oauth/provider.py` against the new library source
- [ ] Before the next release tag: the full browser run in both engines, still owed since `playwright` 1.66.1, with one unit-tier time on a quiet host
