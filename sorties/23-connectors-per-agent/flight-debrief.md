# Flight Debrief: Connectors per agent

**Date**: 2026-11-29
**Flight**: [Connectors per agent](flight.md) (sortie 23; no parent mission)
**Status**: landed
**Duration**: 2026-11-28 (charter, mockups v1-v4, flight design, leg 1 and leg 2) - 2026-11-29 (leg 3, flight review, behavior runs, commit, PR #406, debrief)
**Legs Completed**: 3 of 3 (`routing-on-the-agent`, `channel-options`, `connectors-on-library-and-agents`). No HAT leg (operator, 2026-11-28).
**Plugin version**: mission-control 1.2.4

## Outcome Assessment

### Objectives Achieved
Connector routing moved from the connector's config onto agents:
- **Storage**: schema v58 adds `connector_peers` and `connector_channels`, each entry owned by at most one agent. FK cascades handle agent delete, agent rename and connector delete. `Connector.config` is closed over `{enabled}`.
- **Admission**: inbound admission, chat keying and send/history/lookup authorization all go through one helper, `authorized_agent_for`.
- **Library page**: keeps the account (identity, token, setup, pairing with an optional **Pair with** agent, diagnostics) and gains the **Paired people** and **Channels** lists. Each row has an agent pill and a two-step trash.
- **Agent Tools tab**: gains a **Connectors** section, one tile per connector. Every entry is a switch, channels carry **Always listen** (checked by default), and other agents' entries sit at the bottom with a hint and **Take over**. It is staged into the agent editor's Save.
- **Adding channels**: by name. Discord lists the bot's guild channels; Telegram offers observed groups, with a paste-id fallback. An id shows until the name is learned.
- **Migration**: a one-time conversion of `default_agent` / `channel_map` / allowlist / `always_listen`. Accepted breakage DD18 (a)-(e).

The work landed in commit `c56953d8` (122 files, +9016/-2164) and `0c3b5203` on `sortie/23-connectors-per-agent`, as PR #406.

### Charter Criteria (sortie)
- **Met, criterion 1: Library page.** It has no Binding, Admission or Channel → agent map, and shows Pairing with an optional Pair with agent, plus the Paired people and Channels lists with pills and trash. Evidence: `connectors` lane (`test_flow_connectors_library.py`) and the fake-platforms behavior run, steps 1-2.
- **Met, criterion 2: agent Connectors section.** It has tiles, switches, Always listen checked by default, and other-agent rows at the bottom with Take over that moves on Save. Evidence: `test_flow_connectors_agent_section.py` and behavior steps 3-5 and 17-19. Three display defects in this surface were logged as squawks 0449, 0450 and 0451. None breaks the criterion.
- **Met (fakes and stub only), criterion 3: delivery and authorization.** A message reaches only the owning agent and is dropped when no agent owns the entry. Only the owner can send, read history and look up. Evidence: unit tests on inbound and delivery, the review's `thread_id` fix with its falsification, fake-platforms steps 6-16 and 20-21, and the stub round trip 7/7. **Still to do: the real-platform check.** It is operator-only and needs a token (`tests/behavior/discord-live-round-trip.md` and the Telegram checklist in `docs/connector-setup.md`).
- **Met, as reworded, criterion 4: adding channels and the upgrade.** A Discord channel never needs an id, a seen Telegram group is added by name, and the upgrade converts each connector's allowlisted peers and channels with their old agent. The criterion was reworded during design under the operator's "accept and break, just clean up" ruling, and DD18 lists what is not carried. Evidence: 32 channel-options tests and the v58 migration tests (one per conversion bullet).

### Value Delivered
One bot can now serve several agents cleanly: each owns its own people and channels. The operator never types a Discord channel id. The redesign also fixed two latent bugs:
- **Chat keying**: chats were keyed without the agent, so after a move a new owner could load the old owner's chat (DD5).
- **Thread authorization**: the send tool never authorized `thread_id`, so on Discord an agent could post into a thread of a channel it did not own. The hole predates the flight and was found by its review.

## What Went Well
- **DD2, ownership in tables with database cascades**, was the strongest call (Architect). Agent delete, agent rename and connector delete needed no application code, and the v58 tests pin each path.
- **One authorization helper.** Inbound, send, history and lookup all ask `authorized_agent_for`. That made the flight review's `thread_id` finding a single-site fix with one shared rule. The fix was falsified by removing it and watching the test fail.
- **Network lookups outside the write lock.** `channel_lookup.py` runs Discord and Telegram lookups in a pre-pass, with a degradation contract that falls back to `observed`. No network call runs inside `write_transaction` (DD11).
- **Fake-platforms world in place of a HAT.** The behavior spec, the shared `tests/_fake_platforms_world.py` fixture and `scripts/fake_platforms.py` exercised the real plugins end to end without a token. 15/16 passed; the one gap was capture timing.
- **Mockups before design.** Four mockup rounds settled the look, the greyed-row hint, Take over and Always listen before DD14-DD17 were written. Leg 3 had no look-and-feel rework.
- **Risk tiering held.** All three legs were tiered high, and each design review caught real gaps:
  - leg 1: the stored thread parent, rename with a refused PUT, stranger-DM directory writes;
  - leg 2: the degradation contract details.

## What Could Be Improved

### Process
- **Authorization reviews must list every id parameter an agent supplies** (Architect). DD3 (threads) was the weakest decision: the first draft missed how Discord identifies threads, and the send tool's `thread_id` was never authorized. The flight review caught it, not the design review. A design review of an authorization surface should inventory every model-supplied id (`channel_id`, `thread_id`, `peer_id`, message ids), not just the main ones.
- **The behavior spec was not dry-run before its first run.** Both runs produced spec-wording fixes:
  - the fake-platforms spec: the path prefix, "greyed", step 9's second session, step 21's W1 contents;
  - the stub spec: the "Stub" badge, the `ui-message--tool` class, a counted outbound baseline.

  Peer names drifted to `user-<id>` because the spec's injects omitted `author_name`. A read-through against the fake before the first run would have caught most of these.
- **AC11 (the closing gate on a quiet host) was not verifiable inside the leg.** It went back to the Flight Director as "partial". Acceptance criteria that depend on host load belong to the Flight Director's closing gate, not to a Developer's leg.
- **Gate, then review, meant two gates.** The closing gate ran before the flight review, and the review fixes needed a re-gate.

### Technical
- **`agent-editor-controller.js` is at 771/800.** The next agent-editor section must split it first. Candidate: pull the staged-section reconcile (`checkDirty` OR, `adopt` before `renderEditor`, `pendingStaged_` re-staging) into its own module.
- **Two persistence styles in one editor.** The MCP credentials tile self-saves; the Connectors section is staged into Save. Both are deliberate and documented, but the next section needs an explicit choice.
- **Platform-type logic in delivery.** The Discord-vs-Telegram thread rule (Telegram topics on channel ownership; Discord/stub need a stored thread with `parent_id == channel_id`) sits in `connectors/delivery.py`, not in the plugins.
- **`db/schema.py` is exactly at its raised ceiling** (3760/3760 after v58). The next migration raises it again, or the module splits.
- **The connectors size cap is silently broken.** The README still says 2,970/3,000. The real figure is 4,073, and it was already 3,736 before this flight. Nothing enforces it. Squawk 0455 fixes the figure; the cap itself needs a ruling (Action Items).
- **New bots can no longer be paired** by a bot account (DD18 (e), accepted). Adding bots by id needs design. Recommendation 4.
- **Accepted non-blocking gaps**:
  - non-string ids give an error, not a refusal (squawk 0453);
  - a Discord thread the bot has not yet observed is refused, the no-network trade-off;
  - the lock is in-process, so two server processes saving the same entry are not serialized (single-process app; noted, not logged).

### Documentation
- `the_one/agents.md` "Project Conventions" should gain two entries:
  - the **staged section** pattern (reconcile-before-patch, a connector-only save skips the agent PUT, re-stage after rename or a refused PUT);
  - **lookups outside the write lock**, with the degradation contract.
- `docs/ui-control-inventory.md` should state what an other-owned row displays: the stored Always listen, after squawk 0449.
- `the_one/connectors/README.md` should note that the server does not log inbound platform messages. A behavior run needs the fake's logs to see traffic.

## Test Metrics
Fresh runs during the debrief, on branch head `0c3b5203` (Developer debrief interview, 2026-11-29):
- **Unit tier** (`THE_ONE_TEST_NETNS=1 make test-unit`): **12545 passed, 15 skipped** (the expected netns count), 0 failed, 152.4 s pytest (165 s wall). Load was 1.6 at start and 4.3 at end. No PTY or pool flake.
- **Browser** (`THE_ONE_REQUIRE_WEBKIT=1 THE_ONE_TEST_NETNS=1 TEST_TIMEOUT=3600 run-tests.sh --parallel 3`): `PARALLEL_RESULT rc=0 total=3379s lanes=25 failed=-`. No failures, no flakes. The 1-minute load was **1.01** at start (a quiet-host start; the host does not idle lower), peaked at about 7-10, and ended at 3.75.
- **Lanes over budget**: `layout` 611 vs 240 (2.5×, the standing outlier: 599 in sortie 21, now 127 tests vs 119); `shared` 436 vs 420; `providers` 430 vs 420; `contracts-controls` 545 vs 540. The new `connectors` lane ran 150 against a provisional 300. All are logged as squawk 0454.
- **Comparisons**:
  - Sortie 21's debrief run: 3392 s, rc=1, 24 lanes, 12426 units in 182.9 s.
  - Sortie 22's debrief: 12445 units, 176.9 s, no browser run.
  - This flight's closing gate (loaded host, start load 1.8): 3492 s.

  Units grew by about 100 tests over sortie 22 and got faster, because the new DB tests are cheap. The browser total is 13 s under sortie 21 despite the 25th lane. `library` fell 499 → 453 after its connector files moved to `connectors`.
- **Behavior runs**:
  - `connectors-per-agent-fake-platforms` 2026-11-29-08-52-37: **partial 15/16**. Step 5 was INCONCLUSIVE because the "Agent saved" flash was screenshotted before it rendered; the save itself was proven, and the flash was captured at steps 14, 17 and 19. Operator accepted.
  - `stub-connector-round-trip` 2026-11-29-09-16-37: **pass 7/7**.
- **Eval**: one approved run in leg 1. Compare hard-failed only on `lfm3 no-secrets` 19/20, which equals the baseline. Operator accepted ("no regression") and the pin moved.

## UI Oddities From the Behavior Runs
Each was assessed by the debrief Developer against the code.

| # | Oddity (run) | Assessment | Disposition |
|---|---|---|---|
| 1 | Add-box option list is always rendered open (fake-platforms) | By design: `ui.searchList` with `inline: true` (`connector-add-box.js`, variant in `ui/search-list.js:44-83`) | None. Revisit only if the operator dislikes its length |
| 2 | A staged Take over leaves the row's switch on but disabled; Undo is the only way back (fake-platforms step 18) | Defect, minor UX: `agent-connectors.js:319` | **Squawk 0451** |
| 3 | Another agent's row shows Always listen checked while that agent stored it off (fake-platforms step 18) | Defect: `agent-connectors.js:79` takes the default for other-owned rows | **Squawk 0449** |
| 4 | "… save to apply" add-box status stays after Save (fake-platforms) | Defect: nothing on the agent page calls `setStatus` after reconcile | **Squawk 0450** |
| 5 | Hidden "Loading channels…" / "No channels to offer yet" headings in the DOM (fake-platforms) | By design: `search-list.js` keeps a hidden empty node and a persistent `role=status` region for screen readers | None. An artifact of reading the DOM |
| 6 | Server logs nothing for inbound platform messages (fake-platforms) | By design, privacy-leaning: `inbound.py` logs warnings and errors only | Recommendation 5 (needs a decision on metadata-only logging) |
| 7 | Peer names became `user-4242` / `user-4343` mid-run (fake-platforms) | Mostly a fake artifact (`scripts/fake_platforms.py:466` defaults `author_name`; spec fixed). The real edge: an unnamed message overwrites a learned name with the id | **Squawk 0452** |
| 8 | The send-ok bubble's attribution row has no time (stub step 7) | Pre-existing and cosmetic: `chat/transcript.js` `fmtTs` returns '' for a replayed tool row with no stored time | None. Needs a decision to store tool-row timestamps |
| 9 | The agent's trailing text after a send renders as its own operator-only bubble, outside the work group (stub steps 6-7) | By design. The spec wording was wrong and has been fixed | None |
| 10 | Two live regions on Take over; a repeated add-box status may not re-announce; the Library feedback alert appears pre-filled (accessibility reviewer, flight review) | Defects, accepted non-blocking | **Squawks 0456, 0457, 0458** |

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| Renumbered sortie 22 → 23 mid-planning | Sortie 22 (#405) was claimed on `main` while this one was being designed; the stale `sorties/22-connectors-per-agent/` stays untracked for the operator to delete | Yes: pick the sortie number from `origin/main` at create time, and re-check before the first commit |
| Entry write routes moved from leg 3 into leg 1; leg 2 became `channel-options` | Design review cycle 2: leg 1 could not stay green without them | No (flight-specific) |
| DD20's test placement varied in leg 3: Library connector tests went to the new `connectors` lane, not `library` | `library`'s budget had no room | Yes: a new feature area with a dozen or more browser tests gets its own glob lane |
| Leg 1 finished by a second Developer | The first ran out of context mid-leg | See Methodology Observations |
| Flight review fixed a pre-existing security hole (send `thread_id`) inside the flight | It sat on this flight's authorization surface; out-of-scope rules allow fixing a defect directly in the flight's path | Yes, as done |
| Behavior specs edited after their runs | Wording mismatched the built UI and the fake | No: dry-run specs before their first run (Process) |

## Key Learnings
- **Ownership in the database beats ownership in config.** Once each entry had one row with FK cascades, every lifecycle edge (delete, rename, connector removal) came free and testable. Future routing or ownership designs should start from a table.
- **An authorization helper is only as good as its parameter list.** Centralising on `authorized_agent_for` made the fix cheap, but no one listed `thread_id` as an input to authorize until the flight review.
- **Fakes can replace a HAT for platform work** when the fake world is a shared fixture used by both the browser lanes and the behavior spec. Real-platform checks stay as a short post-merge operator step, not a leg.
- **Look-and-feel decided in mockups stays decided.** Four mockup rounds cost a planning hour and saved any HAT-style rework in leg 3.

## Methodology Observations
All observed under mission-control **1.2.4**.

1. **Sortie numbering raced a parallel sortie.**
   - *What happened:* `/mission-control:sortie` (Plan step 3, "assign the next sequence number") picked 22 from the local tree. Another session merged its own sortie 22 to `main` (#405) during planning, so this sortie was renumbered to 23 by hand. The Write-only hook rule then left a stale, untracked `sorties/22-connectors-per-agent/` copy.
   - *Expected:* the number would be taken from the default branch's remote state, and re-checked before the branch was created.
   - *Cost:* one renumber pass across the artifacts, and a stray folder the operator must delete.
2. **No standard handover when a Developer runs out of context mid-leg.**
   - *What happened:* in `/mission-control:agentic-workflow` Phase 2b (leg 1), the Developer stopped with the leg half implemented. The skill's error table says to "spawn new Developer with context of what failed", but the crew file has no handover-note format, so the Flight Director had to reconstruct state from the diff and the flight log.
   - *Expected:* a short handover block the Developer writes to the flight log before stopping (done, in progress, next, open questions), or a resume prompt in the crew file.
   - *Cost:* a slower second spawn, and the risk of redoing work.
3. **Eval gate hard-fails on a result equal to baseline.**
   - *What happened:* in leg 1 (the project's eval rule, run under agentic-workflow), `compare` failed `lfm3 no-secrets` at 19/20, the same as the baseline. The flight stopped for an operator ruling.
   - *Expected:* a result equal to baseline passes, or is reported as "at baseline" without blocking.
   - *Cost:* one operator round trip.
   - This is project tooling (`evals/`), not plugin behaviour. It is recorded here because it interrupted the plugin's flow.
4. **Gate before review means gating twice.**
   - *What happened:* Phase 2d says "review, fix, commit". The project's closing gate (a full `make gate`, about 1 hour) was run before the flight review, so the review's fixes forced a second gate.
   - *Expected:* the methodology would say the full gate runs once, after the last review fix, with only targeted lanes run during the leg.
   - *Cost:* about one extra hour of host time. A loaded host also made the first gate's lane readings unusable for budgets (AC11 went back to the Flight Director).
5. **One commit for a mission-sized diff.**
   - *What happened:* Phase 2d's single commit per flight produced one commit of 122 files (+9016/-2164).
   - *Expected:* for a flight this size, the option of one commit per leg after the flight review, still one review, to keep `git blame` and bisect usable.
   - *Cost:* none yet. It is a forward risk for bisecting regressions in this area.
6. **Was a sortie the right vehicle?**
   - *Decision cohesion:* yes. It was one cluster of decisions, all about who owns an entry, and the charter was never reinterpreted.
   - *Volume:* the flight behaved like a mission. It had 21 design decisions, three legs (one over the soft limit, ruled by the operator), two Architect cycles plus three leg reviews at the cycle cap, and 122 files.
   - The sortie qualification (`/mission-control:sortie` step 1, criterion 3, "fits one flight") passed on decisions but gave no signal on volume.
   - *Possible refinement:* a soft size check at step 5 ("re-check the gate") that names files or DD count, not just legs.

## Recommendations
1. **Inventory every model-supplied id in authorization design reviews.** Add a line to the flight-design Architect prompt (`.flightops/agent-crews/flight-design.md`): "For any authorization surface, list every id parameter a model can supply and say how each is authorized." This is the one gap that reached code review.
2. **Split `agent-editor-controller.js` before the next agent-editor section.** Extract the staged-section reconcile into its own module, and document the staged-section pattern in `the_one/agents.md` "Project Conventions" at the same time.
3. **Rule on the connectors size cap before the next connector flight.** Raise it to a real number or retire it. Squawk 0455 then writes the ruling and the corrected figure into the README.
4. **Design adding bots by id** (a sortie or a flight). New bot accounts can no longer be paired (DD18 (e)), and multi-bot setups now depend on it. It needs a design call on how a bot peer is admitted.
5. **Decide whether inbound messages get a metadata-only log line** (connector, kind, owner found or dropped, never the text). It would make platform traffic diagnosable without the fake's logs. It needs a privacy call, so it is not a squawk.
6. **Dry-run every new behavior spec against its fake or stub before the first Witnessed run.** Add this to the spec-authoring step of flight design.

## Action Items
- [ ] **Operator, post-merge**: run `tests/behavior/discord-live-round-trip.md` and the Telegram checklist in `docs/connector-setup.md` against real bots (needs tokens, so operator only). This closes criterion 3's real-platform note.
- [x] **Operator**: delete the stale untracked `sorties/22-connectors-per-agent/`. *(Done 2026-11-29 by the Flight Director at ATC's request, after confirming it was the untracked pre-renumber copy. It was never in git.)*
- [x] **Operator/ATC**: rule on the connectors size cap (raise or retire). Recommendation 3, squawk 0455. *(ATC, 2026-11-29: raise it, with headroom. The Flight Director set 4,500 lines, which leaves no room for a new platform without another decision. Written into the README by squawk 0455.)*
- [x] **Next squawk turnaround** *(2026-11-29, `squawk/turnaround-2026-11-29`. 0458 closed with no defect found and a guard test. 0454 re-budgeted `layout` and `connectors` only, because `shared`, `contracts-controls` and `providers` have no second quiet reading yet)*: 0449 (other-agent Always listen display), 0450 (stale add-box status), 0451 (staged Take over switch), 0452 (peer name overwritten by id), 0453 (non-string ids), 0454 (lane re-budget), 0455 (connectors size figure), 0456 (two live regions on Take over), 0457 (repeated status re-announce), 0458 (Library feedback alert pre-filled).
- [ ] **Next planning conversation**: a sortie for adding bots by id (Recommendation 4) and the inbound-logging decision (Recommendation 5).
- [ ] **Before the next agent-editor feature**: the controller split (Recommendation 2).
