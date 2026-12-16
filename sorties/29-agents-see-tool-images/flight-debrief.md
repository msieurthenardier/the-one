# Flight Debrief: Agents see tool images

**Date**: 2026-12-15
**Flight**: [Agents see tool images](flight.md)
**Status**: completed (landed 2026-12-15; debriefed on the branch, PR #437)
**Duration**: 2026-12-15 (planning, four legs, the HAT and the debrief in one day)
**Legs Completed**: 5 of 5 (`images-reach-the-model`, `stored-and-deleted`, `shown-in-the-transcript`, `hat`, and `look-again`, which was added during the HAT)
**Plugin version**: mission-control 1.2.6

## Outcome Assessment

### Objectives Achieved
An image a tool returns now goes the whole way:
- from the MCP content block, as a downscaled `ToolImage` on the `ToolResult`;
- to the model in each provider's native shape, or as an id-carrying placeholder for a model that can't see images or for an image from an earlier turn;
- into a `chat_images` table that every chat-deletion path empties;
- back to the operator as a 320 px preview card with an in-app viewer that has zoom and pan.

A model that can't see images keeps working: a rejected request is retried with the placeholder. In a later turn any agent, GleepGlorp included, can look again at an image from the same chat with `view_chat_image`.

Delivered:
- two commits:
  - `348e177d`: legs 1-3 and fix passes 1-2, 65 files, +6,201/-128;
  - `b55a56e6`: leg 5 and fix passes 3-4;
- schema v63;
- one approved `core.py` branch.

### Charter Criteria (sortie)

| Criterion | Status | Note |
|---|---|---|
| The model sees the image (Claude and one OpenAI-format vision model; try, then fall back and remember) | **Met for Claude; the local clause on tests only** | HAT steps 1-2: Claude described a goldfinch screenshot of example.com correctly. The operator skipped live steps 6-7 ("we know the functionality works"). The Ollama/OpenAI shapes, the 4-image window and the fall-back rest on `tests/test_image_providers.py` and `tests/test_image_wire.py`. No local vision model was exercised end to end: `qwen2.5vl:3b` reports vision but no tools capability, so it cannot drive goldfinch. |
| Images are stored downscaled, up to 50 a chat, survive a restart; only the current turn's go to the model | Met | HAT step 4: the card and View survive a reload and a server restart. Leg 2 covers the cap and the processing bounds. The current-turn window held, and its cost showed in the HAT (see below). Leg 5's `view_chat_image` is the way back to an older image. |
| The agent can show an image; no thumbnail in the tool card; still shows after reload | Met | HAT steps 2-4: the card, the "Adding an image" streaming phrase, the viewer (zoom, pan, keys, Esc returns focus), reload. |
| No orphaned images on any deletion path; "Image not available" with the id | Met | Tests cover every path plus an orphan check. HAT step 9: route 404, no `chat_images` rows, and the id string absent from the database file and its WAL. HAT step 5: a made-up id shows "Image not available" with the id. |

### Was a sortie the right vehicle?
Yes, with one stretch.
- **The core held as one cluster of decisions.** The image's path from tool to model, store and transcript was settled in one planning conversation.
- **Three legs plus a HAT was one past the soft limit.** The operator accepted that at planning, and the split held.
- **Leg 5 was the stretch.** It was not a second cluster: it closed a gap in the first one, the image's path to the model after the turn that produced it. The charter had listed `view_image` as an out-of-scope follow-up candidate.
- **Leg 5 did pull in what the charter had excluded:**
  - a new tool;
  - platform prompt text, for every agent and GleepGlorp;
  - an eval obligation, which the operator then waived.

  The operator chose to widen the scope during the HAT. That kept the outcome whole but cost the flight its eval evidence for the new text.

## What Went Well
- **The design reviews caught real errors before any code.** Two Architect cycles plus a Developer design review on each high-risk leg found:
  - OpenRouter returning 404 for image input to a text-only model;
  - the need for a forge-proof marker sentinel in the MCP rebuild;
  - a fall-back trigger broad enough to mark a vision model blind after a timeout;
  - two wrong module ceilings;
  - the leg-3 layout hook, so a log pinned to the bottom stays there.
- **The frozen `core.py` stayed frozen.** The one approved branch in `_execute_tool` was enough for leg 5 too. The window and the thinking rule (DD6) live in a pure request-build helper, `llm/_image_wire.py`, not in history mutation or the providers. That kept `anthropic_provider.py` under its ceiling.
- **`StoredImage(RawImage)` made look-again idempotent through its type.** A shown-again image keeps its id, adds no row, and doesn't count toward the cap twice (`stored_count` counts distinct ids).
- **Chat scoping is structural.** `view_chat_image` reads the chat id from `current_turn` / `current_chat_session_id` and looks up by `(session_id, image_id)`. The model never passes a chat id, so a cross-chat read is impossible by construction. The id is checked with `fullmatch` before any database access.
- **The deletion evidence is the strongest in the flight.** Raw-byte checks on the database file and the WAL after each path, then HAT step 9 on a live instance.
- **The HAT found what tests couldn't.** In a second turn, Claude called its own accurate screenshot description "invented". The fix-vs-feature gate promoted the fix to a scoped design review and a leg, and the step 2 re-run passed.

## What Could Be Improved

### Process
- **The second-turn failure was predictable at planning** (Important).
  - DD5 said in its own text that the agent "can show any stored image by id but cannot look at it again".
  - DD6 accepted that Claude loses its earlier reasoning in any chat that has had a tool image.
  - Each was accepted as a separate cost. Nobody asked what the agent does with a follow-up question in turn 2, and charter criterion 1 only covered the current turn.
  - The cost: a leg after the first commit, a second commit, a cancelled `gate-full`, and an eval obligation that was waived rather than met.
  - Rule for future flights: a decision that removes information from the model's context names its recovery path, and a later-turn scenario goes into the success criteria.
- **The Flight Director ran a full gate the rules didn't require** (Important).
  - `CLAUDE.md` requires `make gate-full` before merge only when the standard gate's last line says the change is FULL.
  - This branch's only harness edit was to the lane lists in `scripts/run-tests.sh`. The selector exempts exactly that case (`scripts/test_map/select.py::_lane_membership`, M39 F1 L5): it selects the files that moved lane and runs both engines, but does not go FULL.
  - None of the branch's standard gates printed the FULL line. The leg 3 and leg 5 reports said so, and the leg 3 entry noted it.
  - The Flight Director read "the lane lists changed" as "a harness edit" and treated the branch as FULL from the first commit.
  - Cost:
    - two partial `gate-full` runs, over an hour of host time: one stopped for leg 5, one cancelled by the operator;
    - an operator waiver that wasn't needed;
    - an hour of the operator waiting before the PR could be marked ready.
  - Lesson: the gate's own last line decides FULL. Read it; don't infer FULL from the diff.
- **The HAT started after the commit and the draft PR,** so a HAT-born leg made the flight a two-commit flight. When a flight's acceptance depends on a live multi-turn scenario, run that HAT step before the flight-end commit.
- **The DD6 strict probe never ran.** The plan was a live probe with `prefix_mismatch_behavior: "error"`, an unclosed tool loop and a mid-turn rejoin. In the event, the HAT confirmed only natural follow-up turns: two later turns with thinking on, no thinking error or 400 in the log. The unclosed-loop guard and the rejoin rely on unit tests, which were falsified, 11 failing with the rule disabled. This is the flight's largest unverified assumption about Anthropic's thinking replay.
- **The VoiceOver judgment call wasn't checked.** The cycle-2 reviewer flagged the viewer's zoom-level announcement timing on WebKit for the HAT. The HAT ran no screen reader, so the call stands on the reviewer's judgment.

### Technical
- **Platform-tool seeding is now hand-copied.**
  - `factory.py` registers and seeds `view_chat_image` outside `_TOOL_CLASSES`, `/api/tools` and the built-in filters, beside `current_time`, the notes tools and `search_tools`/`call_tool`.
  - `factory.py` rose to 846 lines (ceiling raised).
  - The next always-on tool, for image generation or computer use, will copy the block again.
- **Repeated `view_chat_image` of one id within a turn adds duplicate copies.** They count against the 20/4 window caps and the byte budget. This is documented but not prevented (squawk 0508).
- **Releasing image bytes depends on call sites.** `repair_and_release_images` runs at turn start in `app.py`. The connector inbound path deliberately does not release, because it rebuilds the agent from the database per message. That reason lives only in the flight log (squawk 0509).
- **Modules near their limits:** `llm/ollama_provider.py` is 797 lines, three under the rule. `mcp/client.py` (1167) and `factory.py` (846) sit on raised ceilings.
- **The fall-back wrapper parses a provider kind** from the key string `"<name>|<base url>"`. That is brittle; an explicit kind parameter would be sounder.

### Evals and gates (operator waivers)
- **Prompt evals waived for `view_chat_image`.** Its description and schema are platform prompt text, seen by every agent and GleepGlorp.
  - Recorded instead, from `measure-prompt` only:
    - platform text 3,176 → 3,231 tokens (+55);
    - GleepGlorp tools-web-on 1,560 → 1,615.
  - The fingerprint pin moved to `534eba71…` with a comment citing the waiver.
  - Both baselines were already stale before this flight:
    - `notes-platform.json` records prompt `1d02c156…` against the old pin `42dc8534…`;
    - `m36f3-gleepglorp.json` is 23 scenarios against today's 45, so `compare` refuses.
  - How often agents call `view_chat_image` unprompted is unmeasured (squawk 0507).
- **`make gate-full` waived, though not required** (see Process).
  - The standard gates for every leg and fix pass passed. Leg 5's and fix pass 3's ran in both engines with the 100-test cap. That meets the project's gate rule.
  - The cancelled `gate-full` on `b55a56e6` adds: the unit tier, plus 7 of 26 lanes in both engines.
  - Lanes no gate ran in full on the final tree include `contracts-widget`, `chats-widgets` and the GleepGlorp lanes. `contracts-chat` ran in full at leg 3 (404 passed, both engines).
  - Leg 5 changed no JS or CSS. The residual risk is the ordinary residual risk of the 100-test cap, not a skipped requirement.

### Documentation
- `flight.md`'s DD5/DD8 text still described the byte reload (`load_turn_bytes`) that leg 2 dropped. DD5 was annotated during leg 5. The two remaining mentions, in Technical Approach and the leg list, are annotated in this debrief.
- `CLAUDE.md` still says 16 unit skips under `THE_ONE_TEST_NETNS=1`. This flight shows 17 again (already squawk 0505).

## Deviations and Lessons Learned

| Deviation | Reason | Standardize? |
|---|---|---|
| No byte reload after a restore (leg 2; DD5/DD8 `load_turn_bytes` dropped) | No turn continues on a rebuilt agent, so the reload had nothing to feed | Yes: check that a reload has a consumer before designing it |
| Leg 5 `look-again` added mid-HAT | Turn-2 failure (Claude called its accurate description "invented") | Yes: the fix-vs-feature gate worked as designed |
| `view_chat_image` for every agent and GleepGlorp, not MCP-only | Operator: a generic tool, like `call_tool`, ready for image generation | Yes: a platform-tool category (see Recommendations) |
| Prompt evals waived | Operator: the plan was too large (~1,800 GleepGlorp runs on stale baselines) | No: a one-off; the baselines need fixing first (squawk 0507) |
| HAT steps 6-7 skipped | Operator: "we know the functionality works" | No |
| `make gate-full` run, then cancelled and waived | The Flight Director misread a lane-list edit as FULL; the operator cancelled the second run | No: FULL is decided by the standard gate's last line |

## Key Learnings
- **A decision that hides information from the model needs a recovery path and a later-turn test.** DD5 and DD6 were sound one at a time; together they made turn 2 worse than no images at all, because the model distrusted its own correct answer.
- **Placeholder text is the stable record and bytes are a window.** The image line stays in history with its id, bytes go only to the current turn, and a tool is the way back. This generalizes to any media kind (audio next).
- **An operator-ruled generic tool belongs to a platform-tool category,** not to one feature. Treat `view_chat_image`, `current_time` and `search_tools`/`call_tool` as one mechanism.
- **Local vision models need tools capability too.** A model that reports vision but not tools can't drive an MCP browser. Check both capabilities when choosing a HAT model.
- **Goldfinch refuses `enumerateWindows` and `captureWindow` for a key without admin scope.** The agent recovered with `openTab` and `captureScreenshot`. A computer-use flight needs that scope or must document the limit.

## Test Metrics
Sources are named for each number. Per the crew file's "reuse the flight's gate" rule, the numbers reuse the cancelled `make gate-full` on `b55a56e6`. The host was quiet at its start (load 0.4), and only sortie Markdown changed after it. No fresh run was made: the operator had just cancelled the gate. Lane budgets: not measured this flight, since there was no quiet-host `make gate-release`.

| Run | Numbers | Source |
|---|---|---|
| `make gate-full` on `b55a56e6`, unit tier | 14,368 passed, 17 skipped, 131 warnings, 182.09 s | gate log (cancelled run) |
| Same run, browser lanes rc=0 in both engines (wall s, `--parallel 3`) | routing 352, agents 354, layout 567, library 290, agent-tabs 389, chats 362, chats-transcript 321 | gate log; the other 19 lanes were cancelled, not failed; no `PARALLEL_RESULT` line |
| First `make gate-full` on `348e177d` (stopped for leg 5) | unit 14,350 passed, 17 skipped; the same 7 lanes rc=0 | flight log |
| Leg 5 standard gate | unit 14,366 passed, 17 skipped; `PARALLEL_RESULT rc=0`, both engines | flight log |
| Fix pass 3 standard gate | unit 14,368 passed, 17 skipped; `PARALLEL_RESULT rc=0`, both engines | flight log |
| Leg 1 `make test-unit` (no netns) | 14,296 passed, 12 skipped | flight log |

- **Comparison:**
  - Sortie 28: 14,141 passed, 17 skipped (netns standard gate).
  - Sortie 27: 14,107 passed, 17 skipped (gate-full unit tier, 157.6 s).
  - This flight adds about 227 unit tests over sortie 28: the image, wire, provider, storage, route and look-again tests.
  - Unit time, 182 s on a quiet host, is up from sortie 27's 157.6 s, in line with the larger suite.
  - The skip counts (12 without netns, 17 with) match sorties 27 and 28: the netns count, not drift (squawk 0505).
- **Flakes:** none observed.
- **Redundancy:**
  - Fix pass 1 removed 4 redundant provider tests.
  - Fix pass 4 removed a repeated case in `test_every_agent_has_it_registered_and_seeded`.
  - Leg 5 replaced the MCP-only test with the every-agent test.
  - No existing test became obsolete.
- **Not falsified (from the leg reports):**
  - the show-instruction wording;
  - the code-well fall-backs;
  - the window greedy-prefix tests;
  - the processing bounds;
  - the withheld rule;
  - the GleepGlorp cross-scope test (it reuses the session filter falsified in leg 5).

  The orphan check could not be isolated.
- **Suite size:** `tests/browser/` holds 258 files, about 3,350 test functions and about 4,400 collected items. This flight added three browser test files (46 tests in the two contract files). Neither `gate-full` finished on this branch, so the whole browser suite was never measured against the final tree.

## Methodology Observations
Plugin version 1.2.6 for all of these.

1. **agentic-workflow, Phase 2b (HAT legs): a HAT-born feature leg after the flight-end commit.**
   - What happened: the skill orders flight review, commit, draft PR, then the HAT. The HAT's turn-2 finding produced a new leg (`look-again`) after `348e177d`. A gate run on the first commit was discarded, and a second commit followed.
   - Expected: guidance that a HAT whose steps can produce a FEATURE runs those steps before the flight-end commit.
   - Cost: a second commit and a discarded gate run.
   - Note: that run was a `make gate-full` the project's rules didn't require. That was the Flight Director's misreading, a project-side error, not a skill difficulty. So the skill's share of the cost is small.
2. **sortie, Plan step 4 / flight design: no prompt to test the turn after.**
   - What happened: two design decisions each removed information from the model's context: the image window (DD5) and the earlier-thinking drop (DD6). Both were accepted as costs. The flight skill's risk checks (reachability, cache freshness) don't ask what the model can still do in the next turn.
   - Expected: a check like "for every decision that hides context from the model, name the recovery path and add a later-turn criterion".
   - Cost: a fifth leg, a fix pass, an eval obligation, then a waiver.
3. **agentic-workflow, fix-vs-feature gate: worked as designed.**
   - What happened: the Flight Director called the look-again fix a FEATURE out loud. A scoped design review followed, then a leg, review, two fix passes, and a re-run of the HAT step.
   - A data point for the gate, not a difficulty.
4. **flight-debrief, Phase 2 (test metrics) after a cancelled gate.**
   - What happened: the skill says to run the full suite once. The project crew file says to reuse the flight's gate. The flight's last gate had been cancelled by the operator minutes earlier and waived.
   - What the Flight Director did: reused the partial gate (unit tier plus 7 lanes) and named it as partial, rather than restarting a run the operator had just stopped.
   - Expected: guidance for an operator-waived or partial gate.
   - Cost: none beyond judgment; recorded as a data point.

## Recommendations
1. **Run squawk 0507 before any more platform prompt text lands** (Critical for eval discipline). Re-baseline both eval sets, then compare `view_chat_image`'s text against them. Until then, every platform-prompt change compares against stale baselines. It needs the operator's approval for plan quota.
2. **Extract a platform-tool mechanism in `agent/factory.py`** (Important; the next flight that adds an always-on tool). One table of tools every agent has, outside `_TOOL_CLASSES` and `/api/tools`, seeded into `loaded_schemas` in one place. Fold `current_time`, the notes tools, `search_tools`/`call_tool` and `view_chat_image` into it. This also reclaims `factory.py`'s raised ceiling.
3. **Before computer use** (the next flight in this area), revisit three things:
   - the DD5 caps (20 Anthropic, 4 OpenAI-format) and the 50-per-chat cap, which are tuned for a few images, not a screenshot loop. Define what happens at the cap (evict the oldest?) and record the downscale factor, so coordinates map back to real pixels;
   - the DD6 thinking drop: its cost (no earlier reasoning, a cache miss every turn) grows with long image loops. Re-test `thinking.block_binding.prefix_mismatch_behavior` as the alternative; the plan-provider header merge was the blocker;
   - the strict DD6 probe (`prefix_mismatch_behavior: "error"`, an unclosed loop, a rejoin), run live as that flight's first step.
4. **Split `llm/ollama_provider.py` (797 lines)** before any more image or voice work touches it.
5. **Browser suite pruning as a mission candidate** (operator's call). About 4,400 browser items, with no full gate finishing on this branch. Approaches:
   - prune by overlap, starting with flow tests that duplicate contract tests and both-engine runs that only need one;
   - use the test history store to find tests that have never caught anything;
   - take a quiet `make gate-release` reading for budgets.
6. **Record the flight's patterns in `the_one/agents.md` "Project Conventions":**
   - placeholder text as the stable record, bytes as a window, a tool as the way back;
   - bytes held in memory until the save, then released;
   - per-chat scoped stores looked up through the turn ContextVars, never with a model-supplied chat id;
   - the rule "a decision that hides context from the model needs a recovery path".

## Action Items
- [ ] Squawk 0507: re-baseline `notes-platform.json` and `m36f3-gleepglorp.json`, then run the `view_chat_image` eval comparison (needs plan-quota approval).
- [ ] Squawk 0508: de-duplicate a repeated `view_chat_image` of one id within a turn.
- [ ] Squawk 0509: document in `the_one/agents.md` why connector inbound turns don't release image bytes.
- [ ] Squawk 0505 (existing): `CLAUDE.md`'s netns skip count is 17.
- [ ] Sortie candidates from the charter's out-of-scope list:
  - Discord/Telegram image delivery as an attachment;
  - built-in tools returning images (`read_file` on a PNG);
  - showing the operator's own attachments in the transcript.
- [ ] Before computer use: recommendation 3. Next flight touching `factory.py` or Ollama: recommendations 2 and 4. Mission candidate: recommendation 5.
