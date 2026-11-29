# Flight Debrief: Add bots by id

**Date**: 2026-11-29
**Flight**: [Add bots by id](flight.md) (sortie 24; no parent mission; the v1.2.1 patch)
**Status**: completed
**Duration**: 2026-11-29, one day (charter, mockups v1-v3, two Architect cycles, legs 1-3, flight review, behavior run, commit, PR #410, debrief)
**Legs Completed**: 3 of 3 (`bot-admission`, `add-bot-route`, `add-a-bot-ui`). No HAT leg; the fake-platforms behavior run stands in for it, as in sortie 23.
**Plugin version**: mission-control 1.2.4

## Outcome Assessment

### Objectives Achieved
An operator can now add another bot to a connector by its platform id and switch it on for an agent:
- **Admission** (DD1): bot admission moved out of the plugins into `dispatch_inbound`. Plugins translate foreign bots with `InboundEnvelope.is_bot`. `paired_peers` was removed, and Telegram drops its own messages explicitly. One bot-row rule is decided before any branch, and outcomes such as `dropped: unknown bot`, `dropped: bot not on for this channel's agent` and the ` (bot)` suffix go to the log.
- **Storage** (DD2): schema v59 adds `connector_peers.is_bot`. A bot row cannot be claimed by a pairing code (`pair_peer ... AND is_bot = 0`). A v58-carried bot row is healed by `mark_bot`.
- **Add route** (DD6): `POST /api/connectors/{id}/peers` canonicalizes a 1-20 digit id and answers 409 before any lookup. It refuses the connector's own bot (Telegram token prefix, Discord `own_user_id`) and looks the id up three ways (found, not found, unknown). It refuses people and stores bots with `add_bot`.
- **Reply cap** (DD5): `BotReplyCap` stops an agent after 5 bot messages in a row in one chat (connector, channel, thread). A person's message resets it, and so do 10 quiet minutes after the last answered bot message. Each stop is logged.
- **Mentions** (DD4): Telegram replies to the bot and `/command@bot` (with a forum-topic guard) and Discord `referenced_message` count as mentions.
- **UI** (DD7): Library **Paired people** gains an **Add a bot** box, a Bot chip and a "No agent, ignored" warning. The agent's Tools → Connectors rows show the Bot chip and a description.
- **Discord DMs** (DD8): Discord DM sends to bot rows are refused. The Telegram residual is documented.

The code landed in commit `9fb3ed00` (51 files, +3418/-234) on `sortie/24-add-bots-by-id`, as PR #410.

### Charter Criteria (sortie)
- **Met, criterion 1: add a bot by id.** **Paired people** has the Add a bot action, the added bot shows its id until the name is known, and it can be switched on from the agent's Tools → Connectors with no restart, because admission reads the database per message. Evidence: the `connectors` lane (5 new browser tests) and behavior steps 22-25 and 31.
- **Met on the fakes only, criterion 2: delivery on Discord and Telegram.** An added bot reaches its agent in a channel that agent has switched on. A bot that was not added is dropped. A Telegram DM goes through where the platform allows it; a Discord bot DM is refused by design (bots can't DM bots on Discord). Evidence: `test_connectors_inbound_bots.py` (29), `test_fake_platforms_bots.py` (4) and behavior steps 25-26, 31-32. **Still to do: the real-platform check** (operator only, needs tokens; Action Items).
- **Met on the fakes, criterion 3: the reply cap.** It stops at 5, resets on a person's message or after 10 quiet minutes, and logs each stop. Evidence: `test_bot_replies.py` (7), with the drop falsified (7 failed), and behavior steps 27-29.
- **Not yet, criterion 4: released as v1.2.1.** By design it is met by the release PR after this debrief (DD11).

### Value Delivered
Multi-bot setups work again after v1.2.0, whether the bots are the operator's own agents or outside bots. The live Discord check's driver bot no longer needs a SQL insert. The cap makes it safe to let two agents hear each other.

## What Went Well
- **Admission in one place** (DD1, Architect: held up). Moving bot handling out of both plugins into `dispatch_inbound` turned the bot rules into one table the tests can walk. Each rule was falsified by removing it and watching tests fail (leg 1 AC11 (a)-(f)).
- **Zero design deviations.** DD1, DD2, DD5, DD6, DD8 and DD10 held exactly as written (Architect). Legs 1 and 2 recorded "none to the design". Leg 3 had one small test-assertion deviation. The two Architect cycles and the leg 1 split paid for themselves.
- **A three-way lookup result.** `describe_user` answers `UserLookup` found / not_found / unknown, so a plugin without the hook, or a timeout, degrades to "can't verify" rather than to a wrong yes or no.
- **No-network own-bot check on Telegram.** The token prefix identifies the connector's own bot with no live client, and the check was falsified with no client running.
- **The fake-platforms world scaled.** Bots end to end through the real plugins into `dispatch_inbound` needed only new fake fields, and the behavior spec grew from 21 to 32 steps. It passed **25/25** on its first run.
- **The spec was dry-read against the fakes before the run** (sortie 23 Recommendation 6). The Developer caught a miscounted cap in step 28 before any Witnessed run, and the run produced no spec-caused failures.
- **The flight review needed no fix loop.** Reviewer and Accessibility Reviewer both confirmed, so the sortie 23 "gate twice" problem did not recur.

## What Could Be Improved

### Process
- **No full gate on the final commit, again.** The flight review ran while the behavior test held the host, so no unit tier or browser lanes ran then. The Developers' per-leg runs stand. The debrief's `--parallel 3` run was killed by `TEST_TIMEOUT` on a host loaded by other sessions (Test Metrics). This is the second sortie in a row to reach its debrief without a clean full gate on its head. The closing gate needs to be an explicit flight-level step with its own slot on the host, not something the legs can satisfy.
- **A baseline run started at leg start overlapped Developer edits** (leg 1). It showed two module-size failures that were not real. Leg briefs should say to run the baseline before any edit, or not at all.
- **Stale leg numbers after the leg split** (Architect). DD9 and DD10 still cite the pre-split leg numbers. A leg split needs a pass over DD text that names legs.
- **Docs inconsistent between legs.** The "Entry writes" line was deliberately deferred from leg 1 to leg 2. It was fine here, but it is a window where SECURITY-MODEL lags the code.
- **A stray `sed -i /dev/null`** (leg 3, harmless no-op). Leg briefs should cite the shell-write rule directly.

### Technical
- **The cap is in memory and per instance.** Counts reset on restart (documented), and `BotReplyCap._counts` is never pruned: one entry stays for each chat that ever had a bot message. It is bounded by chat count, so the leak is small. Pruning on `note_person`, or an LRU bound, is cheap.
- **The cap constants (5, 600 s) are fixed.** This was the operator's decision, recorded here as a deliberate limitation.
- **Untested edges** (Developer, from the diff): threaded and unthreaded messages in the same channel count separately, with no explicit test. A person's non-mention message in an always-listen channel resets the cap, with no pinning test. Restart loss is not tested. There is no concurrent-dispatch test for `try_count`'s atomicity claim.
- **`dispatch_inbound` grew by about 100 lines of admission branches.** It is still readable. It is the next candidate to split into a pure `decide_admission(envelope, peer_row, channel_row) -> Outcome` that the tests can drive as a table.
- **Size ceilings at or near their limits**:
  - `db/schema.py`: ceiling raised 3760 → 3778, at its ceiling.
  - Connectors README: 4,301 / 4,500.
  - `agent-connectors.js`: 713 / 800.
  - Both guide pages (`connectors.md`, `agent-tools.md`): at the 600-word cap.
- **Behavior change for the release notes.** A bot carried from v58 is now answered only by the agent that owns its row. It is healed to a bot row on its first message.
- **Telegram residual.** The Bot API reveals nothing about a bot id except your own, so add-by-id on Telegram cannot verify that an outside id is a bot. It is documented in SECURITY-MODEL.
- **The fake's Discord `GET /users/{id}` shape is load-bearing.** Only the fake verifies the lookup, so it must be re-checked against Discord's API whenever the real call changes.

### Documentation
- `the_one/agents.md` should gain:
  - the bot admission rule and its log outcomes, stated as the single place admission is decided;
  - the cap's semantics (key, reset rules, a dropped message does not move the count);
  - the optional plugin hook + lookup result contract (`describe_user` / `UserLookup`, "unknown" distinct from found and missing);
  - the Telegram residual.
- The connectors README should say that a new platform plugin must implement or explicitly skip `describe_user`, `own_user_id` and the `is_bot` envelope flag, and needs the same fake-world bot tests.

## Test Metrics
Fresh runs during the debrief, on branch head `9fb3ed00` (Developer debrief interview, 2026-11-29):
- **Unit tier** (`THE_ONE_TEST_NETNS=1 make test-unit`): **12667 passed, 15 skipped** (the expected netns count), 0 failed, no flakes. 218.9 s pytest, 220.9 s wall. Load was about 2 at start and 8-10 during the run. The count matches legs 2 and 3 exactly.
- **Browser** (`THE_ONE_REQUIRE_WEBKIT=1 THE_ONE_TEST_NETNS=1 TEST_TIMEOUT=3600 run-tests.sh --parallel 3`): **loaded and incomplete, not valid for budgets.** `PARALLEL_RESULT rc=137 total=3612s lanes=25`. rc=137 is the 3600 s `TEST_TIMEOUT` SIGKILL: 13 lanes were killed mid-run, none with a reported assertion failure. The host never got quiet. Load stayed at 2-4 through about 15 minutes of waiting, started at 8.4 and ran at 8-24 during the run, all from other sessions' work. The 12 lanes that finished all passed, with times inflated about 2-3× by load:

  | Lane | Passed | Time (loaded) |
  |---|---|---|
  | agent-tabs | 221 | 1063 s |
  | agents | 196 | 1055 s |
  | chats-transcript | 152 | 616 s |
  | chats | 178 | 802 s |
  | contracts-controls | 1342 (4 skipped) | 696 s |
  | gleepglorp-kinds | 102 | 500 s |
  | knowledge | 65 | 427 s |
  | layout | 127 | 1037 s |
  | library | 118 | 790 s |
  | mcp | 105 | 483 s |
  | routing | 193 | 1016 s |
  | settings | 126 | 484 s |

  `connectors`, the lane that owns this flight's UI, was among the killed lanes. Its standing result is the leg 3 Developer's solo run (48 passed, plus one fixed test re-run with 15 passed in its file) and the Flight Director's re-run after the last fix (49 passed).
- **Comparisons**:
  - Sortie 23's debrief: 12545 units in 152.4 s at load 1.6-4.3; browser 3379 s, rc=0, 25 lanes.
  - Sortie 22's debrief: 12445 units in 176.9 s.
  - Sortie 21's debrief: 12426 units in 182.9 s; browser 3392 s.

  Units grew by **+122** over sortie 23 (leg 1 +54, leg 2 +31, the rest DB, plugin and guard tests). Unit time rose 66 s (+43%), but the new tests are cheap DB and in-process tests, and this run's load was 8-10 against 1.6-4.3. Load is the likely cause, not a regression. No valid browser delta can be stated.
- **Behavior run**: `connectors-per-agent-fake-platforms` 2026-11-29-19-51-42, live mode: **pass 25/25**.
- **Eval**: none needed. The flight changes no platform prompt text (charter constraint, DD8).

## UI Oddities From the Behavior Run

| # | Oddity | Assessment | Disposition |
|---|---|---|---|
| 1 | In Library, a nameless peer's id renders in the normal face; the agent tile and the mockup use mono | Defect: `connector-entries.js` adds `connector-entry-mono` only for channels (`kind === 'channel' && !channelName(row)`). The agent tile does it right (`mono: !row.name && !uname`) | **Squawk 0460** |
| 2 | "@otherbot" showed as "@Other Bot" | Fake artifact: `scripts/fake_platforms.py` builds the Discord author with `username` and `global_name` both set to `author_name` | **Squawk 0461**: add an optional `author_username`, defaulting to `author_name` |
| 3 | Refusals in the Add a bot box are announced politely, not assertively; the added row isn't announced separately (Accessibility Reviewer) | Accepted, optional. The status line announces the add | None |
| 4 | The armed trash state is shown by a class only; "Confirm remove?" is not in the icon button's accessible name (leg 3) | Pre-existing pattern for the icon-only trash | None; noted for the control inventory |

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|-----------|--------|--------------|
| Leg 1 split into `bot-admission` and `add-bot-route` at design cycle 2 | One leg carried the admission rule and a new write route, two separate risks | Yes: split a leg where a new write route joins a rule change |
| Leg 3 asserts the trash's armed class, not a "Confirm remove?" accessible name | The icon-only button keeps "Remove <name>" | No (follows the existing control) |
| Flight review ran with no unit tier or lanes | The behavior test held the host | No: see Process, closing gate |
| Debrief browser run killed by timeout | Other sessions loaded the host | No: see Recommendations |

## Key Learnings
- **Decide admission once, before branching.** Putting every bot rule at the top of `dispatch_inbound`, with its own log outcomes, made the rules both falsifiable and easy to read in the server log.
- **"Unknown" is a third answer.** A lookup that can fail must not collapse into found or missing. `UserLookup("unknown")` kept a network blip from becoming a wrong refusal or a wrong add.
- **Dry-reading a spec against the fake works.** Sortie 23's spec needed post-run wording fixes; this one passed first time, after a dry read caught a miscounted step.
- **Host load now decides whether a debrief gets metrics at all.** Two debriefs in a row have lost their browser reading to load from other sessions.

## Methodology Observations
All observed under mission-control **1.2.4**.

1. **The closing gate has no owner or slot.**
   - *What happened:* in `/mission-control:agentic-workflow` Phase 2d, the flight review ran while the behavior test held the host, so no full gate ran on the reviewed commit. The skill does not name a closing gate. The project's AC style ("gate on a quiet host") cannot be met inside a leg. The debrief's metrics run in `/mission-control:flight-debrief` Phase 3 then hit a host loaded by other sessions and timed out.
   - *Expected:* Phase 2d or Phase 3 names a full-suite gate on the final commit as a Flight Director step, after the last review fix and before `landed`, with a note that it needs the host to itself.
   - *Cost:* the flight landed with only per-leg test evidence. About an hour of host time went to a killed run that produced no budget data. Same as sortie 23 observation 4 and its AC11.
2. **The debrief metrics run has no load guard.**
   - *What happened:* the flight-debrief skill (Phase 2, Developer instructions: "run the full test suite once") starts the run whatever the host state. The Developer waited about 15 minutes for quiet, then ran at load 8-24, and rc=137 killed 13 of 25 lanes.
   - *Expected:* guidance to skip or defer the browser run when the host is shared and loaded, and record it as owed, rather than spending an hour on a run that cannot count.
   - *Cost:* about 60 minutes of host time, and no browser metrics for this debrief.
3. **The leg split left stale leg numbers in DDs.**
   - *What happened:* in `/mission-control:sortie` step 4 (flight design, Architect cycle 2), leg 1 was split. DD9 and DD10 kept the old leg numbers. Nobody noticed until the debrief Architect.
   - *Expected:* a leg split triggers a re-read of the DDs that name legs (a Citation Audit line covers code, not the flight's own cross-references).
   - *Cost:* minor. Misleading references in the flight artifact.
4. **Was a sortie the right vehicle?**
   - *Decision cohesion:* yes. One cluster of decisions, all about how a bot is admitted. The charter was never reinterpreted; one criterion was clarified at design review (the 10-minute reset, operator ruling).
   - *Volume:* borderline (Architect). It had 11 DDs, three legs (one over the soft limit, ruled by the operator at the split), two Architect cycles and 51 files. Much smaller than sortie 23 (21 DDs, 122 files), and still within one planning conversation.
   - Sortie 23 observation 6's suggested size check at step 5 would have flagged this as "large sortie" but not a mission.

## Recommendations
1. **Make the closing gate a scheduled Flight Director step.** One full `make gate` on the final commit, after the last review fix, on a quiet host. If the host is shared, wait for it or record the gate as owed before `landed`. Do not fold it into a leg's acceptance criteria.
2. **Owed: a quiet-host `--parallel 3` browser re-measure on this branch or its merge.** Carry it as an operator-deferred timing item, as sortie 23 did. When other sessions share the host, do not start a full browser run above load about 4.
3. **Document the bot admission contract in `the_one/agents.md`.** That means the admission rule and its outcomes, the cap semantics, the `describe_user` / `UserLookup` hook contract and the Telegram residual. Add the new-plugin checklist (`describe_user`, `own_user_id`, `is_bot`, fake-world bot tests) to the connectors README.
4. **Candidate refactor before the next connector flight.** Extract the admission decision from `dispatch_inbound` into a pure function, and prune or bound `BotReplyCap._counts`. Add the missing tests at the same time: thread-keyed counts, a non-mention person resets, concurrent `try_count`.
5. **Budget headroom before the next connector or schema flight.** `schema.py` is at its ceiling, the connectors README has 199 lines left, and both guide pages are at 600 words. The next flight here starts by splitting or trimming.

## Action Items
- [x] **v1.2.1 release PR** (DD11, criterion 4). *(Operator, 2026-11-29: PR #411 merged as `f9911dcd`, tag `v1.2.1` pushed, release run 46316682971. The operator had the tag pushed before the quiet-host full gate ran; that gate is still owed, under the re-measure item below.)* Covers `docs/releases/v1.2.1.md`, `__version__` 1.2.1 and the changelog. The notes must call out: schema 58 → 59; the Telegram BotFather Bot-to-Bot step; the wider mentions (Telegram replies, `/command@bot`, Discord replies); v58-carried bots now answered only by their own agent; the reply cap; the Discord DM refusal to bots. The tag push happens after it merges.
- [ ] **Operator, post-merge, real-platform checks** (needs tokens, so operator only). These close criterion 2's fakes-only note:
  - **Discord**: `GET /users/{id}` on a real bot and a real person, real `author.bot`, `referenced_message` mentions, the Message Content intent, the bot DM refusal, the cap, and the heal of the v58 driver-bot row (`tests/behavior/discord-live-round-trip.md`).
  - **Telegram**: the delivery triggers with Bot-to-Bot mode, the reply and `/command@bot` entity shapes, the forum guard, `getMe` id equal to the token prefix, two own agents hearing each other, and **a bot-to-bot DM by numeric chat_id**. That last one is the largest unproven point: the docs say "via username".
- [ ] **Quiet-host browser re-measure** (Recommendation 2).
- [x] **Squawk candidates** (Phase 6), logged open 2026-11-29 (operator): the Library mono id for nameless peers (oddity 1, **squawk 0460**); the fake's `author_username` (oddity 2, **squawk 0461**). Also the Validator's spec-wording batch for `connectors-per-agent-fake-platforms.md` (**squawk 0462**):
  - a screenshot burst after Save at steps 5, 14, 17, 19, 27 and 28;
  - step 27's "answered in" timing;
  - steps 27 and 28 to read `@<handle>`;
  - step 30's "mono" wording;
  - scroll to Channels at steps 19 and 21;
  - keep timestamped polling.
- [ ] **Next connector flight**: Recommendations 3-5.
