# Squawk 0567: The sub-agent instructions are too long and never say when to use one

**Status**: completed
**Type**: defect
**Severity**: routine
**Reported**: 2026-12-28
**Completed**: 2026-12-28

## Report
An agent with sub-agents on learns about them only from four tool descriptions. `start_subagent`'s is about 190 words, mixes several topics, and never says when a sub-agent is worth starting. The system prompt does not mention them at all. The operator asked for terse, exact directions with no examples (2026-12-28), and approved the wording below.

**System prompt**, only when the agent has the sub-agent tools:

> Sub-agents: use `start_subagent` for independent parts of a job that can run in parallel. Do small or sequential work yourself.

**`start_subagent`**

> Start a sub-agent on one task. It runs in parallel and sees only `task`, so include the goal, all needed details and what to report. Never give two sub-agents the same file. If your reply needs the reports, call `wait_for_subagents` first. Otherwise reply; you will be told when they finish. Verify important claims in reports.

**`wait_for_subagents`**

> Wait for sub-agents and collect their reports. Omit `ids` for those started this turn; pass handles for earlier ones. If any are still running when it returns, call it again or use `stop_subagent`.

**`stop_subagent`**

> Stop a sub-agent by handle. Its work so far is kept.

**`list_subagent_models`**

> List providers, or one provider's models. Choose a model only from what the operator has told you.

**No eval run (operator, 2026-12-28: "dont use the evals, just log this as a squawk and make the change").** This waives the CLAUDE.md rule that a change to platform prompt text lands with an eval run, for this change only. `evals/baselines/m41-subagents.json` was recorded on the old text and does not describe the new one.

## Evidence
- `the_one/subagents/tools.py::StartSubagentTool.description`, `ListSubagentModelsTool.description`
- `the_one/subagents/wait_tools.py::WaitForSubagentsTool.description`, `StopSubagentTool.description`
- `the_one/agent/platform_prompt.py::SECTIONS` has no sub-agent section
- `tests/test_evals_subagents.py::test_the_tool_descriptions_say_a_reply_may_leave_sub_agents_running` pins phrases of the old text

Known risk, accepted: the new text no longer says that a sub-agent still waiting for a slot is stopped when the agent replies.

## Corrective Action
- The four tool descriptions are the approved text. Parameter names, types, descriptions and behaviour are unchanged. Words: `start_subagent` 197 to 55, `wait_for_subagents` 115 to 33, `stop_subagent` 23 to 11, `list_subagent_models` 75 to 17 (410 to 116).
- New platform prompt section `subagents` ("Using sub-agents"), after "Turn semantics" and before "Formatting", on `tools and subagents`. `capabilities_from_registry` sets it when `start_subagent` is registered. `Capabilities.subagents` defaults to False, so `all_on()`, the pins and the evals' default fingerprint are unchanged; Settings › Prompts turns it on to list it. Passed through `build_system_prompts`, the factory and the self-configuration rebuild.
- The Sub-agents switch is now one of a chat record's `sources`. It is hashed as whether the agent gets the tools (never for a reserved name). A record made before has no such field: it is read from the record's tools (`chat_prefix._with_subagents_field`: `start_subagent` on offer, stored tool changes included, or refused) and compared as usual. So updating restarts nothing, and a switch flipped since the chat's last turn starts one new record. A kept record gets the field.
- `evals/tokens.py` attributes the new section; `evals/README.md` and `the_one/agents.md` say the text changed.

## Verification
- The five texts are exactly those above: `test_the_tool_descriptions_are_the_approved_text` and `test_subagents_sentence_follows_the_registered_tools` pin them.
- Only with the tools: the same platform test (registry with and without them, tool-free render); `test_the_built_sub_agent_has_the_parents_tools_less_four_families` (parent yes; sub-agent and the tool-free prompt no); `test_gleepglorp_web_access_and_memory_start_a_new_record` (GleepGlorp no); `test_settle_recompose_keeps_the_sub_agent_sentence` (the rebuild). A reserved name and a switch-off agent register no tools (`SubagentToolProvider`).
- Existing chats: `test_a_record_from_before_the_sub_agent_hash` (no flip with the switch on and off; flipped on and off before the first turn). Both flip cases fail when the record just takes the current value. An unreadable switch and `compare=False` rest on the code, not on a new test. A changed tool description reaching a chat without a restart is already proven by `test_a_changed_definition_replaces_the_old_one`.
- Settings › Prompts: `test_fragments_do_not_tile_and_ui_rows` and the Settings browser test.
- Each new or extended check was seen to fail with its change removed, except the GleepGlorp line, which cannot fail unless GleepGlorp's own prompt builder gains the sentence.
- No eval run and no baseline touched, by operator decision.

Not covered: on a model that keeps a chat record (the newest Claude models), updating alone does not add the sentence to a chat that already has one, that is, one used since v1.7.2; its tool descriptions do reach it. Every other chat gets both. A settings change reaches a chat when it is next opened (switched to, or the page reloaded) and counts once a message is sent; a window that stays on the chat keeps its agent until then. That is how every agent setting already behaves.

## Sign-Off
**Reviewer**: independent Reviewer (Sonnet), two rounds: the first found the missed switch change, the second confirmed the fix
**Verdict**: confirmed. The release note wording and one unit test it asked for were added afterwards and read by the Flight Director
**Commit**: branch `sortie/39-step-limit-stops-survive-a-reload` (operator: "same branch, include it")
