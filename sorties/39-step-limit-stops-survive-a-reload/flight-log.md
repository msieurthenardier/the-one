# Flight Log: Step-limit stops survive a reload

**Sortie**: [flight.md](flight.md)

## Leg Progress

### Leg 01: the-stop-is-stored (Developer, 2026-12-28)

**Design check**: no high-severity finding. Lower findings:
- Low (first gate, fixed): the resume mark was first placed before the pending-revision hook. A revision changes only the system prompt, so that gained nothing, and it failed `test_self_configuration_write.py::...::test_resume_that_settles_applies_the_revision`, whose stub agent has no `stopped_at_step_limit`. The mark now sits after the hook, where the old frame read the flag.
- Low: `guide/agents.md` is at its 600-word limit (`tests/test_gleepglorp_guide.py`), so the guide sentence had to be rewritten at the same length.
- Low: a new `test_flow_chat_*` file lands in the `chats` lane by glob, so `scripts/run-tests.sh` was not touched.

**How each criterion was verified**
- AC1: `tests/test_step_limit_record.py` (round trip, unchanged encoding, non-int and boolean decode to None).
- AC2: web and resume (no steps left, one deferred call) read the saved row in `test_step_limit_record.py`; connector in `test_connectors_inbound.py::test_step_limit_turn_stores_the_count_on_its_last_message`.
- AC3: cancelled, failed, re-paused, normal (web) and normal (connector) cases; two stopped turns around a normal one keep separate marks. The first pause is asserted inside the resume test.
- AC4: `test_a_web_turn_stores_the_count_and_replays_the_live_frame` (web and Discord session), and the existing order test in `test_step_limit_web.py`.
- AC5: the Anthropic `_build_kwargs`, OpenAI and Ollama (both shapes) converter tests.
- AC6: `test_a_restart_replays_the_record`.
- AC7 to AC11: `tests/browser/test_flow_chat_step_limit_replay.py` (9 tests) and the re-authored `test_..._is_redrawn_after_a_reload` in `test_flow_chat_transcript_library.py`. The other step-limit counts in that file are from live flows with no re-join, so their meaning is unchanged.
- AC12: searched `never stored`, `not stored`, `stores no reason`, `broadcast-only`. What is left near these words is the connector lines (not stored, still true) and `cut_off` (broadcast-only, still true).

**Falsification**: every new test was shown to fail once, by editing the code and restoring by editing (no `FALSIFY` marker left): the codec emit, decode and replay; the history add; the system-message guard; unconditional marks on the web, cancel, resume and connector paths; the four converters; the replayed notice; the working-turn guard; the connector bubble rule; the sentence settle; the late agents read.

**Deviations**: none from DD1 to DD5. The behavior spec was re-authored and not run.

**Gate** (`make gate`, query: "A turn that stops at its step limit is now stored with the chat, so the step-limit notice, its Continue button, the max iterations link and the Paused at the step limit work group are redrawn after a reload, a chat switch or a re-join; replayed chat turns, the cut-off notice, connector chats, sign-in resumes and stored messages could break.")
- Run 1 (load 1.44): failed in the unit tier, 1 failed and 15240 passed (the resume-mark ordering above). Fixed.
- Run 2 (load 3.18): unit 15241 passed, 17 skipped; browser failed 1: `test_flow_chat_thinking_disclosure.py` expected `done` after reloading a turn that had stopped at `max_iterations=1`. That pin of the old behavior was missed by the design check and the AC12 word search; re-authored to `step-limit` (DD4). All 27 browser files that script a tool call or a step limit were then run in Chromium: 385 passed.
- Run 3 (load 4.43): passed, unit 15241 passed, 17 skipped.
  - `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 11, ranked 62)`
  - `standard gate: left out: ranked 226 file(s) not reached of 269`
  - `standard gate: engines: chromium`
  - `standard gate: query:` the sentence above
  - `standard gate: ranked: doodlebug 0.7.0 (fused), 269 files ranked, 0 without vectors`
  - `PARALLEL_RESULT rc=0 total=86s lanes=3 engines=chromium failed=-`
  - `standard gate: ran 100 browser test item(s) (floor 27, edited 11, ranked 62); nothing more to run`
- Tree fingerprint before and after run 3: `a7965ba97b115e5792dc1a1426a1e327752a2d5298d139855d9c5c42feb0325f` (equal). Squawk 0567's file appeared during the leg (not this Developer's work, outside the fingerprint). Any later change to prompt text or code needs a new gate.

**Records**: the doodlebug records from the falsification runs have their failures tagged `infra`; the three real failures (guide word limit, resume-mark ordering, the old `done` expectation) are tagged `real`.

**Files**: `tests/browser/test_flow_chat_thinking_disclosure.py`, `the_one/llm/base.py`, `the_one/llm/_stop_reason.py`, `the_one/db/codec.py`, `the_one/interfaces/web/_cut_off.py`, `the_one/interfaces/web/app.py` (still 4112 lines), `the_one/connectors/inbound.py`, `static/js/areas/chat/{transcript,turn-work,turn-frames}.js`, `the_one/gleepglorp/guide/agents.md`, `the_one/agents.md`, `docs/ui-testid-registry.md`, `tests/test_step_limit_record.py` (new), `tests/test_step_limit_web.py`, `tests/test_connectors_inbound.py`, `tests/browser/test_flow_chat_step_limit_replay.py` (new), `tests/browser/test_flow_chat_transcript_library.py`, `tests/behavior/agent-step-limit-notice.md`, this log and the leg file.

### Squawk 0567: terse sub-agent instructions (Developer, 2026-12-28)

Carried on this branch for v1.7.3, outside the sortie's legs. The record is `squawks/0567-sub-agent-instructions-are-long-and-never-say-when.md`; it shares the gate below with the review cleanups.

### Review cleanups (Developer, 2026-12-28)

From the leg 01 code and accessibility reviews, after commit 4347fdc9:
- `turn-work.js`: the `opts` comment says `noContinue` covers the step-limit notice too.
- `tests/test_step_limit_web.py`: the record test is now `test_the_notice_is_never_message_text`; the asserts `test_step_limit_record.py` already makes are gone.
- `tests/browser/test_flow_chat_step_limit_replay.py`: the link assertion moved into `test_the_notice_survives_a_reload_and_a_chat_switch`; `test_the_link_is_there_after_a_reload` and `test_a_cancelled_turn_shows_no_notice_after_a_reload` are deleted. AC11's cancelled half is now proven by `test_a_cancelled_turn_stores_nothing` (`tests/test_step_limit_record.py`) plus the replay drawing only stored events.

**Gate for squawk 0567 and these cleanups** (`make gate`, one run, start load 4.14, on the tree committed as `6886402a`)
- Passed: unit 15245 passed, 17 skipped; 100 browser items passed (floor 27, edited 10, ranked 63), Chromium only.
- Tree fingerprint before, after and at commit: `887298632997ea43374f62e1b00740be7c9cc7dd50fe208a9e47a194e512507b` (equal).
- Records: `.doodlebug/results/...20261229t052959z-2d7bd750.json` (unit) and `...20261229t053135z-68eb4b4e.json` (browser).

## Decisions

### Flight Director Notes
- 2026-12-28, code review of `4347fdc9` (Sonnet): confirmed, nothing blocking. Its redundant-test and comment findings were fixed (see Review cleanups).
- 2026-12-28, accessibility review of `4347fdc9` (Sonnet, source read only, no screen reader): confirmed, nothing blocking. Accepted: the notice's sentence change is not announced, and a late settings link may be read alone.
- The code review also found an existing defect: a chat opened while it resumes after a sign-in can lose the resumed work. Logged as squawk 0568, outside the charter.
- 2026-12-28: the operator put squawk 0567 on this branch for v1.7.3 and waived its eval run.
- 2026-12-28, code review of `6886402a` (Sonnet): confirmed, nothing blocking. One finding is fixed before the release gate: a switch change between a pre-update chat's last turn and its first turn after the update was never seen.
- 2026-12-28: the version bump and that fix have no standard gate of their own. `make gate-release` runs on the final commit and includes everything the standard gate would run.
- 2026-12-28, debrief: squawk 0569 logged, squawk 0563 given its condition, sortie marked completed (Flight Director's own decisions, as the project rules allow).
- 2026-12-28: logging this as a squawk was refused. It reverses a recorded operator decision (Mission 31 Flight 6 DD8) and needs a design call, so it became a sortie.
- 2026-12-28: the operator agreed the charter, then asked for the work to be taken through to a patch release. That is taken as approval for the design, the merge and the release. A new product choice still goes to the operator.
- 2026-12-28, Architect (Opus), cycle 1: approve with changes. Every issue was taken except 7 (a dismissed proposal), which DD4 accepts. DD2 lost its start index, DD3 now adds the event to the in-memory history, and DD4 keeps text delivered to a platform visible. No second cycle: each change is the reviewer's own fix.
- Two existing defects from that review are outside the charter: squawks 0565 (visibility after a resume) and 0566 (the cut-off notice's mid-turn gap).
- 2026-12-28, gate re-check: one cluster of decisions, one leg. Still a sortie.
- Leg 01 risk tier: high (it reverses a stored contract). The Developer checks the leg design first and stops only for a high-severity finding, since the Architect already covered the leg's criteria.

## Deviations

## Anomalies
