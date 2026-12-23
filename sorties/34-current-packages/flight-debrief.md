# Flight Debrief: Current packages

**Date**: 2026-12-23
**Flight**: [Current packages](flight.md)
**Status**: landed (debriefed on the branch, PR #461)
**Duration**: 2026-12-23 (one day, charter to landing)
**Legs Completed**: 2 of 2 (`isolated-by-default`, `move-the-packages`)
**Plugin version**: mission-control 2.0.0

Sources: the flight log and spec; a Developer interview and an Architect design review (both Sonnet, read-only); the Flight Director's own checks. No operator interview: the log holds every ruling.

## Outcome
The objective was met: 91 packages moved, one left the lock, and test runs are isolated by default.

| Charter criterion | Result | Note |
|---|---|---|
| Current versions | Met | `uv pip list --outdated` with the same cutoff shows only the holds in DD1, plus `mcp-types` and `pyee`, which follow held packages. |
| Isolated by default | Met | `run-tests.sh` isolates or fails on Linux; a `conftest.py` guard covers `httpx` and `httpx2` in a bare `pytest`. |
| Nothing broke | Met, with two notes | `make gate-release` passed in both engines and all three packages pass `doctor`. The move weakened one test guard, fixed after landing (below). Two quit bugs surfaced that predate it. |
| Existing data opens | Met | Written by the old set, read by the new: nine encrypted columns, three files, both searches, and an MCP sign-in refresh. |

**Was a sortie the right vehicle?** Yes. Isolation was a separate concern but a prerequisite: doing it first, on the old lock, gave a clean baseline and kept the move from sending test traffic out.

## Findings

**What worked**
- **A trial upgrade before the spec.** It showed that `mcp` 2.4 would sign users out of MCP servers, that `model2vec` 0.10 breaks embedding of longer text, and that `readability-lxml` 0.9 brings in an LGPL `chardet`. All three were held before anyone wrote a leg. A second round on the exact held set left two failures, both predicted.
- **The design check of leg 1.** It found that the proof of isolation would have passed without isolation, and that refusing `live` tests did not work under `pytest-xdist`.
- **Comparing with the published release.** Eight runs each of v1.6.0 and the new `.deb` settled whether the Linux quit hang was new. Without that, a package might have been held for nothing.
- **Real windows on three systems.** `lifecycle` mode and the GTK smoke check found both quit bugs. `doctor` alone would have found neither.

**What did not**
- **One guard went weak without failing.** `tests/_api_app.py` counted `app.router.routes`. On `fastapi` 0.168 an included router is one entry, so a route added to it no longer changes the count. DD5 looked for tests that list routes and missed one that only counts them. The full suite passed with the guard weakened; the debrief's Developer found it by reading, and a probe confirmed it. Fixed on this branch.
- **The Linux window was not in the plan.** `pygobject` moved, but AC10 asked only for `doctor` and a WebSocket. The Flight Director added the check after the leg.
- **Trial evidence lived in a scratchpad.** AC2 and AC8 relied on it, and the record of what an agent receives had to be rebuilt.
- **The spec first chose `full` mode for the platform builds**, which never opens a window. The Architect caught it.
- **`pip-audit` asks PyPI for advisories**, which the hand-off's list of approved outward steps did not name.

**Quit bugs** (both predate the move)
- 0545, Windows: the server waits forever for a connection that was reset. Cause read from Python 3.12's code and one log; seen in one of two builds. `the-one serve` has no bound on that wait either.
- 0546, Linux: the server finishes, then a leftover `pywebview` thread keeps the process alive.
- They need two fixes: a bound on the server's wait, and an exit that does not wait for leftover threads. One does not cure the other.

**Technical debt**
- No unit test embeds more than 512 characters with the real model, which is why the `model2vec` break is silent (squawk 0548).
- `build_client` still sets a private SDK attribute without checking that it exists (open since sortie 33).
- The guard does not cover raw sockets, `websockets`, `urllib` or `requests` in a bare `pytest`.

**Test metrics** (`make gate-release` on the tree committed as `2fa05515`, load 0.80 before)
- Unit: 14,873 passed, 17 skipped, 190 s. Sortie 31's release gate: 14,982 and 17 in 194 s.
- Browser: `PARALLEL_RESULT rc=0 total=2301s lanes=26 engines=chromium,webkit failed=-`; 5,692 passed, 7 skipped. Sortie 31: 2,036 s, 5,575 passed. That run's load reached about 10, so the comparison is indicative only.
- **`chats` is at 525 of its 540 s budget**, up from 323 s. Sub-agent tests from Mission 41 are 165 s of it. Seven other lanes rose 16 to 31%: `gleepglorp-kinds`, `settings`, `providers`, `mcp`, `chats-transcript`, `agents`, `contracts-chat`. Causes not known.
- No flakes. One intermittent `aiosqlite` "Event loop is closed" warning, also seen on the old packages.

## Methodology Observations
Plugin version 2.0.0 throughout.

1. **Flight design has no place for a trial of a dependency move.** (Skill: flight, reconnaissance and code interrogation, used by sortie step 4.)
   - What happened: the Flight Director added a trial upgrade in a scratch worktree before the spec. The skill does not suggest one, or say where its evidence is kept.
   - Expected: for a move of several packages or a major version, a trial first, with its evidence saved beside the flight.
   - Cost: none to the outcome; one record rebuilt. Sortie 33, without a trial, had a high-severity finding at leg review.
2. **A passing suite does not show that a guard still guards.** (Skill: agentic-workflow, 2a risk checks and 2d review.)
   - What happened: a dependency changed a structure that a test guard reads, and the guard kept passing. The Reviewer was asked about the new route helper, not about other readers of the same structure.
   - Expected: when a dependency changes the shape of something, search for every reader of it, those that only count or compare included.
   - Cost: one extra fix and gate after landing. Sortie 33 had the same kind of gap: fakes that patched only `httpx`.

## Action Items
- [ ] Next sortie, **a quit that finishes** (squawks 0545 and 0546 together):
  - Bound the server's shutdown wait, below the 60 s join, and decide the same for `the-one serve`. Check a reply still streaming at quit.
  - Exit after the drain and the log flush without waiting for leftover threads. Plan what a hard exit skips and how tests replace it.
  - Verify with `gtk-smoke.sh` 8 of 8 and the Windows lifecycle rows.
- [ ] Later sortie, **`mcp` 2.4** (use the newest soaked 2.4.x):
  - Store and return `bound_issuer` and `bound_client_id`; try a backfill from the stored client registration so nobody signs in again.
  - Recheck both error matchers in `the_one/mcp/client.py` and the one in `mcp_connection_flow.py`.
  - The self-configuration schemas and result text change: needs an eval run, so quota approval.
  - Keep two tests from this sortie's checks: a refresh through the stored shape, and a pin on what an agent receives.
  - Leave the move off `OAuthClientProvider` for its own change.
- [ ] Squawk 0547: the `chats` lane is almost at its time budget (servicing, routine)
- [ ] Squawk 0548: no test embeds long text with the real model (defect, routine); do it before lifting the `model2vec` hold
- [ ] Squawk 0549: update `ruff` (servicing, routine)
- [ ] Squawk 0550: update `playwright` (servicing, routine)
- [ ] Squawk 0544: remove the `pillow` audit exception when a fix ships (deferred)
- [ ] With the next SDK change: make `build_client` fail when `_custom_headers` does not exist. It touches credentials, so it is not a squawk.
- [ ] Before the next platform prompt change: re-run the Haiku eval baselines (operator approves the quota)
- [ ] Next release: carry the sortie 33 release notes
