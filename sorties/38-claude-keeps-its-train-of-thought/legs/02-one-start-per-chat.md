# Leg: one-start-per-chat

**Status**: completed
**Sortie**: [Claude keeps its train of thought](../flight.md)

## Objective
On Claude models that take changes mid-chat, every request in a chat starts with the same system prompt and tools, and tool changes are added at the end. A change to the agent's settings starts the chat's record fresh.

## Context
- Design decisions: DD1 to DD4 and DD9. Leg 3 adds the date and notes updates, the "pending" mark, a deleted note, the connector sender name, the rebuild when a connector changed a web chat, the session JSON filter and the live check. This leg must not ship without leg 3: a reopened chat would keep its old date and miss new notes.
- The operator approved edits to the frozen `the_one/agent/core.py`, limited to one call before each request (this leg) and the `peer_name` argument of `step` (leg 3).
- Operator's ruling: new built-in prompt text from an app update does not reach existing chats.
- From leg 1: `tests/_prefix_api.py::PrefixAPI` enforces the API's rule; `tests/test_prefix_findings.py` holds the strict `xfail` tests; `the_one/llm/_anthropic_append.py` holds `checks_prefix`, `Attempt` and `withhold_thinking`.

## Acceptance Criteria

**The rule holds**
- [ ] `PrefixAPI` knows mid-chat system messages: it accepts a tool addition or removal, refuses one in a place the real API refuses, refuses an addition or removal by reference of an unknown tool and a scripted new reply that calls a tool not on offer, and treats changing or moving an earlier one as a changed message. It never refuses a `tool_use` already in history for a tool no longer offered. Its own tests cover each.
- [ ] The tests for findings 1, 2, 3 and 4 pass with their `xfail` marks removed. Finding 4 passes because the old thinking is withheld, with no recovery warning.
- [ ] A multi-step tool search, then a save and a reopen with a new agent, and a reopen with an MCP server down and then back, run with no mismatch, no recovery warning and nothing marked `thinking_withheld`, for web and connector chats.
- [ ] Tool names are unique in every request, after any number of reopens.

**Edits still apply.** After each edit and a reopen, the next request has the new state and not the old one:
- [ ] Each field in the `sources` table below starts a new record: fresh prompt, no `tool_changes` left on earlier messages, found tools that are still available kept. Earlier thinking is withheld on `checks_prefix` models only.
- [ ] A tool turned off, including one found by search, is removed. A changed definition replaces the old one. A tool that comes back is offered again. `continue` and `search_tools` are never removed.
- [ ] A field that cannot be read now is skipped. A field missing from the record but readable now counts as changed. A changed platform text, a changed exposure decision and an MCP outage do not start a record. The model and provider are not in `sources`.
- [ ] An agent's change to its own instructions applies at the next turn in the open chat, with one new record: the next reopen does not start a second.
- [ ] A stored chat with no record (older version, other model, or written through `PUT`) keeps the agent's own prompt and starts one.

**Requests**
- [ ] `appends_changes` is true for Opus ≥ 4.8, Sonnet ≥ 5.5, Haiku ≥ 5.5, Fable and Mythos ≥ 5, false for every other model, provider and unparsable id.
- [ ] A tool change message is sent only after a user turn and before a reply or at the end: tested with several tool calls in one reply, a repaired unanswered call, a cancelled turn, an empty reply that is left out, and a sign-in pause.
- [ ] Between two replies there is at most one such message, holding the net change per tool against what was really sent. A tool toggled off and on again sends nothing. A tool the converter dropped as unsanitizable is never removed by reference.
- [ ] If the endpoint refuses `inline-tools-2026-09-15`, the full current tool list is sent instead, remembered for that provider and model until the process ends. The binding beta is unaffected, and the plan's sign-in header is kept.
- [ ] A definition the API rejects, in the first list or added later, is dropped, the request is sent again, and the tool is not offered until its definition changes. If the 400 does not say which one, all changes since the last reply are dropped the same way. The chat works on its next message after a save and load.
- [ ] For OpenAI, Ollama, OpenRouter, Sonnet 5 and Haiku 4.5, request bodies equal literal expected bodies captured before the converters were edited, from a history with a page line, a sender name and tool calls, and also for a chat moved there from a supported model.
- [ ] The system prompt and tool list of a new chat's first request are unchanged. `tests/_platform_prompt_pins.py` is not edited.

**Safety and upkeep**
- [ ] A tool no longer in the live registry cannot run, and a revoked secret cannot be used, even when it was offered earlier in the chat.
- [ ] Chats stored before this change open and continue. The previous version's decoder ignores the new keys.
- [ ] `the_one/agents.md`, and `SECURITY-MODEL.md` where it says when a revoked tool or secret takes effect, match. No module passes its size limit.
- [ ] `make gate` passes.

## Implementation Guidance
- **`sources`:** one hash per field, over stored values and never rendered text, read by one function in `the_one/agent/chat_prefix.py`:

  | Field | Stored source |
  |---|---|
  | Instructions, Rich visuals, notes on or off, knowledge base attached | `agents`: `system_prompt`, `rich_visuals`, `notes_enabled`, `kb_ids` |
  | Execution tools | `enabled_tools` and `disabled_tools`, with the `tool_configs` enabled flag, for `shell` and `python_exec` |
  | Rules | enabled `agent_rules` rows |
  | Secrets | granted secrets' key, name, description and allowed tools |
  | GleepGlorp | settings `web_access` and `memory` |

  Sub-agents never adopt a stored history, so they need none.
- **One hook.** A single call in `_run_iterations`, before the stream call, creates the record at the first request, works out tool changes, puts them on the last message, and returns the tools to send (`prefix.tools`). `Agent.system_prompt` stays the fresh prompt, so `reset` works as now. Leave room for leg 3's update on a user message.
- **Tools are compared before every request, `sources` only on adoption,** which is when edits take effect today.
- **Adoption** loads every tool ever offered here that is available into `_loaded_schemas` and `_loaded_tool_names`, in place, with the registry's current definition, but never `search_tools` or `continue`: `_compute_visible_schemas` adds those itself, and a duplicate name is a 400.
- **`apply_pending_revision`** also refreshes the agent's `sources` and then forces the new record. On its fallback composition the unread fields are unknown.
- **A rejected definition is found inside the provider's retry loop,** where the agent cannot act. The provider handles it like `withhold_thinking`: on the stored messages it removes the tool from `prefix.tools` or `tool_changes`, adds it to `rejected`, withholds earlier thinking when the first list changed, and rebuilds. The system prompt stays. The hook skips rejected tools. Map `messages.N.content.M` as well as `tools.N` through the request as sent.
- **The provider owns the shape.** Store tool changes in our own schema format. The converter nets them per gap and turns them into system messages, or into a plain full list when the beta is refused. Insert them after `drop_earlier_thinking` and the empty-assistant filter.
- **Two betas now.** Leg 1's thinking strip, `_refuse_binding` and the thinking `TypeError` path drop the whole `betas` list. They must remove only the binding beta. Build the list through `provider._betas`. The refusal of `inline-tools` is handled in `Attempt.after_bad_request`, before the "thinking … not supported" rule.
- **Sizes after leg 1** (limit 800): `factory.py` 793, `base.py` 763, `anthropic_provider.py` 763, `core.py` 752; `app.py` (4115) and `api.py` (4868) are at their ceilings. New code goes in `chat_prefix.py` and `_anthropic_append.py`; split the latter if it nears the limit.
- No live calls in this leg.

## Citation Audit
Checked against `98e6c2a5`, and re-checked after leg 1 landed: it changed none of the first five.
- `the_one/agent/core.py::_run_iterations` - one place computes visible tools and calls `_stream_response`; `step` appends the user message first - verified
- `the_one/agent/core.py::__init__` - seeds are copies, `_loaded_*` are shared with the search tool - verified
- `the_one/interfaces/web/app.py::_restore_session` - builds an agent, then splices stored messages; a racing turn keeps the old one - verified
- `the_one/connectors/inbound.py::dispatch_inbound` - builds an agent per message, then does the same splice - verified
- `the_one/self_configuration/pending.py::apply_pending_revision` - sets both prompts and `messages[0]`; has a fallback composition when rules cannot be read - verified
- `the_one/llm/_anthropic_append.py::Attempt` (leg 1) - one retry loop for `complete` and `stream`; `_build` rebuilds from the stored messages - verified

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
