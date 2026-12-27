# Flight Log: Claude keeps its train of thought

**Sortie**: [flight.md](flight.md)

## Leg Progress

### Leg 01 `replay-and-recover` (Developer, 2026-12-26)

**What changed**
- New `the_one/llm/_anthropic_append.py`: `checks_prefix(model)`, the binding request shape (`add_binding`, `messages_api`), reply order (`block_order_of`, `ordered_content`), recovery (`withhold_thinking`, the `Attempt` retry loop) and the refused-binding memory.
- `AnthropicProvider`: `checks_prefix` property, `_betas()` (the plan provider adds the OAuth beta), `complete`/`stream` run `Attempt`, `_to_api_message` leaves out withheld thinking and uses the stored order.
- `Message.thinking_withheld`, `Message.block_order` (codec emits them only when set); `LLMProvider.checks_prefix` (false).
- `the-one doctor` probe: a third Anthropic exercise, `claude-sonnet-5-5` with thinking on and a signed thinking block in the reply.
- `the_one/agents.md` describes it all. CLAUDE.md unchanged. `agent/core.py` unchanged.

**How each criterion was verified**
- The rule as a test double: `tests/_prefix_api.py::PrefixAPI`; `tests/test_prefix_api.py` (one test per break, one per allowed omission).
- Findings shown: `tests/test_prefix_findings.py`. 1, 2, 3, 4, 6 are strict xfail (`raises=AssertionError`); each was run with `--runxfail` and failed at `assert self.violations == []`, after `require` had accepted only the expected kind (tools, tools, system, system, messages). 5 passes, and failed with the ordering disabled.
- Recovery, retry, strips, binding refusal, plan headers across a token refresh, reply order, stored fields, older models and other providers, doctor, transcript: `tests/test_anthropic_append.py`.
- `agents.md`: edited. `make gate`: below.

**Falsification** (break by edit, list every failing test, restore by edit)
- Falsified (seen to fail): finding 5; the in-order-after-save, empty-text, mismatch-fallback, uses-the-order and earlier-turn order tests; recovery (all four variants), saved-chat, retry-fails, second-mismatch, cancelled-retry, nothing-to-withhold and nothing-after-a-chunk tests; cache, thinking, image and unknown-argument strips; binding sent, refused (four variants), recovery-without-binding; both plan header tests; the doctor probe test; the withheld, wrong-type, round-trip and transcript tests; the Opus 5 / Sonnet 5 "same request" rows and the Opus 5 no-binding row; `models_that_run_the_check` (the sonnet rows); order stored (parts0, 1, 3, 4, 5); every break case and allowed-omission case of `PrefixAPI` except those below.
- Findings 1-4 and 6: falsification is the `--runxfail` run above.
- Not falsified (guards of unchanged behaviour or of the helper): the False rows of `models_that_run_the_check` and its non-sonnet True rows; the thinking-off no-binding row; the Haiku 4.5 same-request row; `other_providers_ignore_both_fields` (4); order stored parts2; `test_the_unchanged_request_is_answered`, `test_thinking_is_returned_only_when_asked_for_and_streams_are_sse`, `test_a_model_is_looked_up_by_id`, `test_require_fails_without_an_assertion_error`.
- One test was found not to test its subject (the earlier-turn order test: the turn was left unclosed, so no thinking was sent). It was fixed and then seen to fail.

**Deviations**
- An image turn that drops earlier thinking keeps the usual order for those replies (`first_ordered_index`), as the guidance's "only when that message's thinking is being sent" requires.
- The first test run was recorded by doodlebug (a collection error in the new test file); later iteration and falsification runs used `DOODLEBUG_RECORD=0`.
- No existing test was changed or moved to the beta client.

**Files touched**
- `the_one/llm/_anthropic_append.py` (new), `anthropic_provider.py`, `anthropic_plan_provider.py`, `base.py`, `_stop_reason.py`, `_sdk_probe.py`; `the_one/db/codec.py`; `the_one/agents.md`
- `tests/_prefix_api.py`, `tests/test_prefix_api.py`, `tests/test_prefix_findings.py`, `tests/test_anthropic_append.py` (all new)
- The leg file (status) and this log

**Gate** (`make gate`, exit 0; 1-minute load 13.9 before, from another project's run on the host)
- Query: `Claude requests now recover from the bound to a different conversation error, replies keep their thinking and text order and new stored message fields are saved, so web chat replies, thinking display, saved or reopened chats, connector chats and the Claude provider settings could break.`
- Unit tier: 15091 passed, 17 skipped, 5 xfailed
- `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 0, ranked 73)`
- `standard gate: left out: ranked 214 file(s) not reached of 268`
- `standard gate: engines: chromium`
- `standard gate: query: ` (as above)
- `standard gate: ranked: doodlebug 0.7.0 (fused), 268 files ranked, 0 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 27, edited 0, ranked 73); nothing more to run`
- `PARALLEL_RESULT rc=0 total=89s lanes=3 engines=chromium failed=-`
- Tree fingerprint before and after: `e835c0ea0ae312bb0c7386d4f33ea6df56a02f8be41e4b3933f0bc545aa65880` (equal)
- Also: `ruff check` and `ruff format --check` clean

**Doodlebug records** (new, not committed): `.doodlebug/results/branch-sortie-38-claude-keeps-its-train-of-thought-225cccfc-20261226t220344z-97063394.json` (the collection error, tagged `broken_base`), `...-20261226t223903z-d5a9e6d9.json`, `...-20261226t224046z-9ae783e2.json` (the gate), `changes/8f87c9ae...diff`, `changes/c663299c...json`

**Not proven**: nothing was sent to the live API. The wording of a refused beta or field is assumed (matched on `thinking-binding-controls` or `block_binding`). The Claude Plan route is tested offline only. `the-one doctor` was not run in a packaged build.

### Leg 02 `one-start-per-chat` (Developer, 2026-12-26)

**What changed**
- New `the_one/agent/chat_prefix.py`: the record on `messages[0].prefix`, `read_sources`, `before_request`, `adopt_history`, `replace_prompt`.
- New `the_one/llm/_anthropic_tools.py`: offered state, one system message per gap, refused beta, refused definition.
- `_anthropic_append.py`: `appends_changes`, two-beta handling, the refusals in `Attempt`. `anthropic_provider.py`: the `appends_changes` property and the weave call. `base.py`: `Message.prefix`, `Message.tool_changes`, `LLMProvider.appends_changes`. `db/codec.py`: both fields, validated.
- `agent/core.py`: an import and the one `before_request` call. `factory.py`: `agent.sources`. `pending.py`, `interfaces/web/app.py`, `connectors/inbound.py`: use `replace_prompt` / `adopt_history` (the resync with `compare=False`).
- `the_one/agents.md` ("One start per chat") and `SECURITY-MODEL.md` ("Kept chat records"). CLAUDE.md unchanged.

**How each criterion was verified**
- The rule: `tests/_prefix_api.py` and the new cases in `tests/test_prefix_api.py`.
- Findings 1-4: marks removed, all pass; 4 asserts no recovery and no thinking sent. 6 stays xfail.
- Search, reopen, outage, connector, unique names, edits per `sources` field on both model kinds, tool off / changed / back, reset, own change, no record, first request, model table, placement cases, toggle, unsendable, refused beta (plan header too), refused definitions, moved chat, revoked secret, codec, resync: `tests/test_chat_prefix.py`.
- Other providers and older models: `tests/test_prefix_other_providers.py`. The literal bodies were captured and passed (5) before any converter edit.
- "The previous decoder ignores the new keys": by reading (`message_from_dict` reads only the keys it names) and the unknown-key case of the round-trip test. The old build was not run.
- Pins: `tests/_platform_prompt_pins.py` not edited. Docs: edited. Module sizes: `test_python_module_size.py` passes. `make gate`: below.

**Falsification** (break by edit, rerun deselecting each failure, restore by edit; the tree diff plus untracked contents was identical afterwards)
- Falsified (seen to fail): findings 1-4; every test in `test_chat_prefix.py` except those below; the moved-chat rows of `test_prefix_other_providers.py`; in `test_prefix_api.py` the new refused, beta/names, call, changed/moved and allowed (0, 1, 2, 4) cases.
- Not falsified: the True rows of `test_which_models_take_changes`; `test_a_revoked_secret_cannot_be_used_in_a_chat_that_listed_it` (guards unchanged dispatch behaviour); the five `the_request_is_the_one_captured_before_leg_2` rows (pins of unchanged bodies); `test_allowed_tool_changes[messages3]` (guards that history is never refused).

**Deviations**
- A refused `inline-tools` beta costs one thinking recovery in a chat that had already added a tool: the full list is not what that reply's thinking was made with. The test asserts five requests and one `tools` violation.
- Falsification stopped one break short of a full pass in one round (45-iteration cap of the loop script); the tests it did not reach were run separately.

**Files touched**
- New: `the_one/agent/chat_prefix.py`, `the_one/llm/_anthropic_tools.py`, `tests/test_chat_prefix.py`, `tests/test_prefix_other_providers.py`
- Edited: `the_one/agent/core.py`, `agent/factory.py`, `agents.md`, `connectors/inbound.py`, `db/codec.py`, `interfaces/web/app.py`, `llm/_anthropic_append.py`, `llm/anthropic_provider.py`, `llm/base.py`, `self_configuration/pending.py`, `SECURITY-MODEL.md`, `tests/_prefix_api.py`, `tests/test_prefix_api.py`, `tests/test_prefix_findings.py`
- The leg file (status) and this log

**Gate** (`make gate`, exit 0; 1-minute load 21.0 before, from other projects' runs on the host)
- Query: `Claude chats now keep their first system prompt and tool list and send later tool changes as mid-chat messages, so reopening, resync, connector and saved chats, tool search, MCP tools, self-configuration changes and provider requests could break.`
- Unit tier: 15179 passed, 17 skipped, 1 xfailed
- `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 0, ranked 73)`
- `standard gate: left out: ranked 214 file(s) not reached of 268`
- `standard gate: engines: chromium`
- `standard gate: query: ` (as above)
- `standard gate: ranked: doodlebug 0.7.0 (fused), 268 files ranked, 0 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 27, edited 0, ranked 73); nothing more to run`
- `PARALLEL_RESULT rc=0 total=160s lanes=3 engines=chromium failed=-`
- Tree fingerprint before and after: `6b37574fb4c4a79a343726a0ed75a9586d4d09f73750559e30824bd0ce1ccc6e` (equal)
- Also: `ruff check` and `ruff format --check` clean

**Doodlebug records** (new in this leg, not committed): `.doodlebug/results/branch-sortie-38-claude-keeps-its-train-of-thought-225cccfc-20261226t235446z-5a4e3280.json`, `...-20261226t235802z-178acc10.json`

**Not proven**: nothing was sent to the live API. The wording of the 400 for a refused beta and for a refused definition (`tools.N`, `messages.N.content.M`) is assumed. Top-level `cache_control` with a trailing system message is untested live. The Claude Plan route is tested offline only.

### Leg 03 `updates-and-live-check` (Developer, 2026-12-26)

**Check of the leg text**: no high-severity problem. One medium point, taken as a deviation below.

**What changed**
- Date and notes: `Message.context_update` (`llm/base.py`, `db/codec.py`); the record gains `notes` and `date`; `chat_prefix.py` works out the update on adoption and attaches it in `before_request`; `_anthropic_append.py` and `anthropic_provider.py` send it as its own text block; `prompt_layers.py`, `gleepglorp/prompt.py`, `factory.py` and `pending.py` supply the block, the date line and the unread layers.
- `GET /api/chat/sessions/{id}` uses `public_messages`; the notes "pending" mark uses `notes_given`.
- Connectors: `Agent.step(peer_name=...)`, passed by `inbound.py` on models that take appended changes.
- Web resync: `refresh_agent` rebuilds with a time limit, then `adopt_history` compares.
- `the_one/agents.md` updated; `SECURITY-MODEL.md` "Kept chat records" corrected.

**How each criterion was verified**
- Date, notes, connector, rebuild and no-rebuild cases, GET/transcript/search: `tests/test_chat_updates.py`. Finding 6: mark removed, passes; no `xfail` from this sortie is left.
- Other providers and older models: the moved-chat rows of `tests/test_prefix_other_providers.py`, now holding a `context_update`; the literal bodies still match.
- Module sizes: `test_python_module_size.py` passes. Lint and format clean.
- Live: the table below.

**Falsification** (break by edit, rerun deselecting each failure, restore by edit; the tree matched the snapshot afterwards apart from the test edits made on purpose)
- Every new test in `test_chat_updates.py` was seen to fail, as were finding 6 and the moved-chat rows.
- Two tests passed under their first break and were strengthened: the failed or slow rebuild (the other writer's record now differs) and the no-rebuild cases (they now count the calls to `refresh_agent`; the marked-message case writes between the restore and the lock).
- Not falsified: the one-line `rebuild=False` change to the resync test in `test_chat_prefix.py`.

**Deviations**
- The rebuild happens only on models that take appended changes. The criterion does not say so; without the limit, other providers would have changed behaviour.
- `append_marked_message`: its re-sync does not rebuild. The restore before it already rebinds the agent, as before this sortie.
- The record stores the rendered notes block and parses it when needed, not a separate number-to-line map. No messages-only hash on `Session`: the fingerprint is taken with the current title, which finds a rename alone.
- GleepGlorp's notes route has no "pending" mark, so that part of the criterion has nothing to clear. Its update delivery is tested.

**Gate** (`make gate`, run three times with the same query)
- Run 1 passed (fingerprint `4dcf1a78...`, equal before and after). The tree then changed (`SECURITY-MODEL.md`, one test assertion).
- Run 2 failed one unit test, `test_no_rebuild[marked message]`: the assertion just added was wrong. Product code unchanged. Tagged `real` in its record.
- Run 3 passed on the final tree:
  - Unit tier: 15203 passed, 17 skipped
  - `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 0, ranked 73)`
  - `standard gate: left out: ranked 214 file(s) not reached of 268`
  - `standard gate: engines: chromium`
  - `standard gate: query: Claude chats keep their first system prompt and tools, add tool, date and note changes at the end, recover from the bound to a different conversation error, and replay replies in order; web chat replies, thinking display, reopening and resyncing chats, tool search, MCP tools, sign-in resume, notes page pending mark, connector chats, GleepGlorp and self-configuration could break`
  - `standard gate: ranked: doodlebug 0.7.0 (fused), 268 files ranked, 0 without vectors`
  - `standard gate: ran 100 browser test item(s) (floor 27, edited 0, ranked 73); nothing more to run`
  - `PARALLEL_RESULT rc=0 total=96s lanes=3 engines=chromium failed=-`
  - Tree fingerprint before and after: `c82b9ade373ddca656baaaa37a0fa8df5f776e8cc7c43e12c8b91496b795d79e` (equal)

**Live check, second run** (DD10; API key; real factory, agent and provider; scratch database, removed afterwards; rehearsed offline first). 24 requests of 35, about $0.08, no 429, 46 of 46 checks passed. The script and its logs hold no key.

| Item | Requests | Result | Request ids |
|---|---|---|---|
| Tool search, found tool added and called, thinking kept (Sonnet 5.6) | 1-3 | pass | `req_011CiRJJvqaTvnYEkT6yaDA3`, `req_011CiRJK5x1MD6YcjgWnqgkr`, `req_011CiRJK9EhVMtNDfYAhVWBj` |
| Reopen with a later date and a new note | 4-5 | pass | `req_011CiRJKJdVzYqpdw2ZUajdh`, `req_011CiRJKUCDzd8F1wKaQawbo` |
| Tool turned off without telling Claude; request ends with the tool change, caching on | 6-8 | pass | `req_011CiRJKYmJj7ZMc4KRDVUwZ`, `req_011CiRJKeYKo7PP9zPZ6Mc9T`, `req_011CiRJKnEvYsqgfXh26SB6k` |
| Changed persona (new record, then thinking kept) | 9-10 | pass | `req_011CiRJKtxVTCvq441UsNXXj`, `req_011CiRJL5BekS8UQvXhArzCk` |
| Stuck chat: refused, recovered, next turn clean | 11-14 | pass | `req_011CiRJLGNrLUKTHXDxV7N9K` (400), `req_011CiRJLHCxFwJ6oTnA1VuLQ`, `req_011CiRJLNHJUhpntcUCmuaud` |
| Rejected definition in the first list | 15-16 | pass | `req_011CiRJLU35HsFeMfQ7cWkoe` (400, `tools.7.custom.input_schema`), `req_011CiRJLUfn6YQb6f1g3YKYa` |
| Rejected definition added mid-chat, thinking kept | 17-19 | pass | `req_011CiRJLgPUVtFVYraQRaDMV` (400, `messages.3.content.0.tool.definition.input_schema`), `req_011CiRJLgxCoUKp66h7fErRr` |
| Unknown beta refusal, recognised by the code | 20 | pass | `req_011CiRJLnkTkbn4RShmZ73rC` |
| Opus 5.6: tool search, then later date and new note | 21-24 | pass | `req_011CiRJLopCxq3rMaYRniatD`, `req_011CiRJLv1X91363EX8sesTp`, `req_011CiRJLydJwDfp7SGmC2gre`, `req_011CiRJM7WaU9J6EtuiDbM7y` |

No code changed after the live run. The only recovery warning was the stuck chat's.

**Files touched**
- New: `tests/test_chat_updates.py`
- Edited: `the_one/agent/chat_prefix.py`, `agent/core.py`, `agent/factory.py`, `agent/prompt_layers.py`, `agents.md`, `connectors/inbound.py`, `db/codec.py`, `gleepglorp/prompt.py`, `interfaces/web/api.py`, `interfaces/web/app.py`, `llm/_anthropic_append.py`, `llm/anthropic_provider.py`, `llm/base.py`, `self_configuration/pending.py`, `SECURITY-MODEL.md`, `tests/test_chat_prefix.py`, `tests/test_prefix_findings.py`, `tests/test_prefix_other_providers.py`
- The leg file (status) and this log

**Doodlebug records** (new in this leg, not committed): results `...-20261227t002931z-24a20db9.json`, `...t003417z-aba5b941.json`, `...t005052z-f68dd5a4.json`, `...t005803z-8e3ccc03.json`, `...t005949z-03c3f3e0.json`; changes `32c73c9e...c0b.json`, `54bc6191...6fe.diff`

**Not proven**
- Live: the Claude Plan route; a time zone change and connector chats (offline only); the web resync rebuild (offline only).
- Sonnet 5.6 called `current_time` before answering with the new date, so only the Opus reply (no tool call) shows the date taken from the update alone.

### Review fixes (Developer, 2026-12-26)

No live calls. `core.py` not edited in this pass.

**Fixes**
1. **Endless retry.** The binding-refusal branch now acts only while the binding beta is on the request. The other branches of `after_bad_request` and `after_type_error` each remove something that cannot come back (the thinking marks, the inline beta, a definition, `thinking`, the cache markers, image blocks, a named argument). A backstop, `MAX_RETRIES = 50` per request, raises the API's error.
2. **Empty agent on re-sync.** `chat_prefix.resync_history` gives the cached agent the whole stored chat first (`adopt_stored`, with a plain assignment if adoption raises). `refresh_agent` then builds the new agent, has it adopt the same chat, puts it on the session and closes the old one last. The close is shielded from a cancel. An unused new agent is closed.
3. **A tool taken away by an unrelated 400.** An error naming no definition acts only when it mentions `input_schema` or `definition`, drops only additions and records no removal. Any other 400 is raised.

`the_one/agents.md` ("Refusals", "Web cache") updated.

**Test changes**
- New in `test_anthropic_append.py`: a persistent binding refusal (`complete` and `stream`, key and plan token, a checking and a non-checking appending model, with a tool change on the request); the backstop for both retry paths; three unrelated 400s; unnamed definition errors with and without an addition; recovery on `claude-sonnet-5`.
- New in `test_chat_updates.py`: adoption raising (stored chat intact, unused agent closed) and a cancel during the build and during the close.
- Strengthened: the plan-header test now goes through `PrefixAPI` with inline tools refused; `EDITS` gains the global execution switch; `test_no_rebuild` asserts the adopted history; the `clock` fixture fixes the zone to UTC and the changed-note test uses it.
- Removed: `test_the_request_is_the_one_captured_before_leg_2` (the moved-chat test compares the same literal bodies); the second model in `test_an_edit_starts_a_new_record` now runs for one field.
- **Kept**, against the suggestion: `test_other_providers_ignore_both_fields`. It is the only test that puts `block_order` and `thinking_withheld` through the other providers' converters; the moved chat holds neither.

**Falsification** (break by edit, run, restore by edit; the tree matched the snapshot afterwards)
- Seen to fail: every new test case; the plan-header test (header dropped); the global-switch edit; `test_no_rebuild` pause, resume and other model (history not adopted); the unused agent's close; under `TZ=Pacific/Kiritimati` without the fixed zone, five date tests (they pass with it).
- Not falsified: the changed-note test's use of the clock (a midnight crossing was not reproduced); the reduced parametrization.

**Gate** (`make gate`, exit 0, on the final tree)
- Unit tier: 15214 passed, 17 skipped
- `standard gate: capped: 100 item(s) of at most 100 (floor 27, edited 0, ranked 73)`
- `standard gate: left out: ranked 214 file(s) not reached of 268`
- `standard gate: engines: chromium`
- `standard gate: query: Claude chats keep their first system prompt and tools, add tool, date and note changes at the end, and recover from refused requests with a bounded retry; re-syncing a web chat after a connector turn swaps the agent without losing history; web chat replies, thinking display, reopening chats, stop and cancel, tool search, MCP tools, sign-in resume, notes pending mark, connector chats, GleepGlorp and self-configuration could break`
- `standard gate: ranked: doodlebug 0.7.0 (fused), 268 files ranked, 0 without vectors`
- `standard gate: ran 100 browser test item(s) (floor 27, edited 0, ranked 73); nothing more to run`
- `PARALLEL_RESULT rc=0 total=77s lanes=3 engines=chromium failed=-`
- Tree fingerprint before and after: `4f24a314775fe6bb246cd240d0609b63ce45a39f28646c6a4a992d03dfad35d7` (equal)
- Also: `ruff check` and `ruff format --check` clean; `app.py` 4112 lines

**Doodlebug records** (new, not committed): `...-20261227t012036z-f01992ad.json`, `...-20261227t012201z-5fb11609.json`

**Not proven**: the API's wording for these refusals is modelled, not live. A request with more than 50 separately refused definitions would fail that turn.

---

## Flight Director Notes

- 2026-12-26: Charter agreed by the operator as written. They chose the sortie over a separate quick-fix squawk first.
- 2026-12-26: Reading the code found two causes beyond the two in the request: replies stored out of order, and the connector sender name added after the turn (findings 5 and 6).
- 2026-12-26: Checked offline that the SDK replaces, not merges, the `anthropic-beta` header. This would have broken Claude Plan sign-in (DD8).
- 2026-12-26: Design review, first round: approve with changes (4 high, 8 medium, 2 low). All were taken. The main changes:
  - an agent's change to its own instructions is a cause too (finding 4);
  - tools are withdrawn and replaced with the API's own messages, so an MCP outage no longer costs reasoning (DD3);
  - a new record clears old additions and marks old thinking (DD4);
  - recovery catches the error and retries once, instead of always sending `drop_block` (DD5, replaced);
  - the connector sender name changes only for supported Claude models, as the charter requires (DD7).
- DD3, DD4 and DD5 changed in substance, so they go back to the Architect for a second, limited round.
- 2026-12-26: Design review, second and last round: approve with changes (2 high, 5 medium, 2 low), no third round needed. All were taken: the exact rule for available tools (DD3), the operator's switches in `sources` (DD2), a guarded rebuild (DD9), `checks_prefix` so Opus 4.8, Opus 5 and Fable 5 keep their thinking (DD4, DD5), rejected tools remembered (DD3), one converter for the retry (DD5), and the conditions for leg 1.
- 2026-12-26: The operator agreed to every recommendation: the `core.py` edits, the live check on plan quota, the HAT leg, no new platform text in existing chats, and a fresh record when a note is deleted.
- 2026-12-26: First live check, attempt 1: stopped after one request, nothing answered. Sonnet 5.6 on the eval plan token gave a bare `429 rate_limit_error` (`req_011CiR4kzhLvvHLH1XoSB1Qs`).
  - Sortie 33's log records the same refusal of Sonnet 5.6 on a Claude plan, and Haiku 5.5 and Opus 5.6 working with an API key. Sortie 17 met it too.
  - **Flight Director's mistake:** the plan was chosen for this check without reading those logs. Sortie 17's debrief had asked for one real request per model at design.
  - The check needs an API key. Waiting for the operator, because it is a credential and costs API credit.
- 2026-12-26: The operator saved an API key for the check, after being told the 35-request cap and the estimate of under $1.
- 2026-12-26: First live check, attempt 2: **passed**. 26 requests, about $0.11. The Flight Director compared the recorded responses with the Developer's report: they match, and neither the script nor its log holds a key.
  - Control: changing `tools` gave "The block is bound to a different conversation … The `tools` list differs" on Sonnet 5.6 (`req_011CiR5A8HPfaZEHu3zxaKZU`) and Opus 5.6 (`req_011CiR5DWkaYfAuCcqVELozu`).
  - Tool added mid-chat, thinking kept: Sonnet 5.6 (`req_011CiR5Bez8FY4i2SZ8VmLgf`), Opus 5.6 (`req_011CiR5DPx46Bx5BL8BWBkZ7`).
  - Tools removed, added back and redefined, thinking kept: Sonnet 5.6 (`req_011CiR5Bow8weZVFrdWg5T7f`, `req_011CiR5BuaxiedgQrByk57zE`, `req_011CiR5C2USnrgyDz4WyABCZ`).
  - Recovery at an open tool call: Sonnet 5.6 (`req_011CiR5A92Y7pVSvuQKJzK3D`), Opus 5.6 (`req_011CiR5DXQWwKHizEocb7wSg`).
  - Not settled: the Claude Plan route, and three cases left to the second run (DD10).
- 2026-12-26: Leg 1 `replay-and-recover`: **high-risk** (changes the stored message shape, every Claude request, and the plan sign-in header), so the Developer reviews the design first.
- 2026-12-26: Leg 1 narrows DD6: the original order is sent back only on models that run the check, because the charter says older Claude models behave as they do now.
- 2026-12-26: Leg 2 `one-start-per-chat`: **high-risk** (chat lifecycle, stored shape, frozen `core.py`, when a revoked tool or secret takes effect), so the Developer reviews the design first.
- 2026-12-26: The operator approved the second live check with the saved API key: one run, at most 35 requests and $2.
- 2026-12-26: Leg 2 design review: 2 high (a reopen would send `search_tools` twice; a rejected first-list tool cannot be handled by the agent), 8 medium, 2 low. All taken.
- 2026-12-26: Leg 2 split in two (`one-start-per-chat`, `updates-and-live-check`), above the two-leg soft limit. Same charter and the same decisions, so it is still a sortie; the split adds a gate between two risky halves. They ship together.
- 2026-12-26: Leg 3 `updates-and-live-check`: **high-risk** (stale-data rules, session lifecycle). Its content was reviewed in leg 2's design review, before the split, and all points were taken. The Developer checks the final text for high-severity problems before editing, instead of a separate round.
- 2026-12-26: Second live check: **passed**, 24 requests, about $0.08. The Flight Director read the run's output: it matches the Developer's table. No product code changed between the run and the final gate (compared with a diff saved before the run, and file times for the new files).
- 2026-12-26: Flight review: Reviewer on Sonnet (the diff touches the plan sign-in header, when a revoked secret or tool takes effect, and self-configuration). No UI file changed, so no Accessibility Reviewer. The leg 3 gate covers the whole sortie and its fingerprint still matches, so the suite is not run again beside the review.
- 2026-12-26: Flight review, cycle 1: confirmed, nothing blocking. Three code findings were fixed before the commit anyway: an endless retry (reproduced), a re-synced web chat that could run on an empty agent, and an unrelated 400 that could take a tool away for good. The last one narrows leg 2's criterion: when the 400 names no tool, additions are dropped only if the error is about a definition, because both real refusals seen live named theirs. The Reviewer had skipped the new test files, so they were sent back to read them; several tests were strengthened.
- 2026-12-26: Flight review, cycle 2: confirmed. Accepted as they are, all traced and none reproduced:
  - a `tool_removal` the API refused in an unknown way would be sent again every turn;
  - `/reset` during a re-sync's rebuild (up to 10 s) would be undone;
  - the re-sync sets the fingerprint before the history, which matters only if copying the messages raised;
  - the re-sync copies the chat even on models that never rebuild.
- 2026-12-26: Legs 1 to 3 committed, with the final gate's fingerprint unchanged. The live run came before the review fixes, so those are proven offline only. The HAT runs the final code.
- 2026-12-26: Draft PR #469 opened. The operator approved the HAT: a scratch copy, up to 40 requests and about $1 of API credit. They enter the key themselves.
- 2026-12-26: The operator skipped the HAT after the scratch copy was opened and before any step: "I trust you were able to recreate and fix the issue". No model request was made. The scratch copy was stopped by its PID and removed, with its worktree.
- 2026-12-26: Sortie landed on the unit and wire tests, the second live check, the gate and the review. What that leaves:
  - The error was reproduced against the real API by the first live check's script and by the finished code on a stuck chat (400, then recovered). It was never reproduced by clicking through v1.7.1.
  - Nobody has used the fix in the running app with a real model.
  - Offline only: the review fixes, the Claude Plan route, connector chats, a time zone change, the web re-sync.
- 2026-12-26: Debriefed and marked `completed`. Squawks 0563 and 0564 logged. The operator asked for the debrief, a patch bump, the merge and the release.
- 2026-12-26: Release gate for v1.7.2: passed in both engines, fingerprint `4b85734a…f146` before and after. Only the release notes' wording changed after it (a sentence about turning off tools was wrong for the shell and Python tools).
- 2026-12-26: Gate re-check: still one cluster of decisions, and two legs plus the HAT. Status set to `ready`, as agreed with the operator if the check passed.
