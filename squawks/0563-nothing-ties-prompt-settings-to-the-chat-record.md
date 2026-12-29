# Squawk 0563: A new setting that shapes the prompt can miss existing chats, and no test says so

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-12-26

## Report
On the newest Claude models a chat keeps the system prompt it started with until one of the settings in `read_sources` changes. That list is kept by hand. A new setting or prompt layer left out of it would never reach existing chats, and every test would pass.

## Evidence
`the_one/agent/chat_prefix.py::read_sources` repeats what `prompt_layers.py::build_system_prompts` and `gleepglorp/prompt.py::build_prompts` read. The edit tests in `tests/test_chat_prefix.py` walk a hand-kept `EDITS` table. Found by both sortie 38 debrief interviews.

**Do this before the next change that adds a setting or a prompt layer** (sortie 38 and 39 debriefs). Squawk 0567 added the Sub-agents switch by hand without it. It also showed a second way to go wrong: a field added to `sources` with no rule for records that lack it makes every existing chat look edited and restarts its record.

## Corrective Action

## Verification
A test lists every input of both prompt builders, and every `Capabilities` flag, as either in `sources` or left out for a stated reason. Adding an input without classifying it makes the test fail. So does adding a `sources` field without saying how a record that lacks it is treated.
