# Leg: default-and-approval

**Status**: completed
**Flight**: [Sub-agents on for new agents](../flight.md)

## Objective
Agents are created with sub-agents on, an approved GleepGlorp proposal can set the switch and the limit, and the live off mark always follows the stored switch (DD1 to DD5, server side).

## Context
Read DD1 to DD5 and the sibling table in the flight. The page still shows "off" on a new form until leg 2; that is expected, and the two legs ship together.

## Acceptance Criteria
- [x] **AC1 Default.** `POST /api/agents` without the fields stores on and 5. `AgentConfig()` still says off, a direct `store.save(AgentConfig(...))` of a new row stores what the config says, and an agent from the legacy JSON import is off. — verify: unit tests
- [x] **AC2 Existing rows.** `save` on an existing row, `PUT /api/agents/{name}` (with or without the fields in the body), a rename and the v64 migration leave both stored values as they were. — verify: unit tests
- [x] **AC3 Create values.** `POST /api/agents` stores `false` and a limit when given. `null`, `"yes"`, `1` for the switch and `null`, `"9"`, `0`, `21`, `5.5`, `true` for the limit are a 422 on the field's `loc`, nothing stored. — verify: unit tests
- [x] **AC4 Proposals.** `propose_change` accepts `subagents_enabled` and `subagents_limit` for an agent, on create and change. Approve stores exactly the named fields, in one transaction with the status mark: a rolled-back mark leaves the stored values unchanged. A change to one field does not touch the other, even when the setter route wrote the other one meanwhile. — verify: unit tests
- [x] **AC5 Stale.** When a named field's stored value moved since the proposal, approve answers stale with current and proposed, writes nothing, and `override` applies it. A moved field that is not named causes neither a stale answer nor a retry. — verify: unit tests
- [x] **AC6 The card shows it.** A create proposal that names no switch records `subagents_enabled: true` and its view has the row; one that says `false` keeps `false`; a fill gets nothing added. — verify: unit tests
- [x] **AC7 The mark.** One helper in `_subagents_wiring.py` syncs the mark as DD4 says (lock, committed read inside `write_transaction`, mark changed after the block, no such agent = no mark, never raises). It runs after create, the setter route, rename (the new name only), delete, and in the approve route's `finally` for every agent proposal. An approved "off" stops the agent's background runs as `stopped_by_operator`. Tests cover: re-create under a name that was off; rename onto such a name; delete then re-create as off before the delete route finishes; an approval that rolls back while the helper waits; a frame that raises after an approval. — verify: unit tests with forced ordering, no sleeps
- [x] **AC8 Still out of reach.** No agent tool or self-configuration tool shows or sets either field; `default` and `GleepGlorp` still get no sub-agent tools. — verify: the existing projection and tool-provider tests pass unchanged
- [x] **AC9 No prompt text moved.** `tests/_platform_prompt_pins.py` and the tool-description caps pass unchanged, and `evals/` is untouched. — verify: `git diff --stat -- evals tests/_platform_prompt_pins.py` is empty; unit tier
- [x] **AC10 Documents.** `SECURITY-MODEL.md`, `the_one/agents.md` and the comments in `config.py`, `service.py`, `shape.py` and `_subagent_runs.py` state the new rules (DD7), including that GleepGlorp may propose the switch after reading outside content and that the flagged card and the approval are the control. — verify: read

## Implementation Guidance
- `create_agent` must stay strict where `AgentConfig` coerces: check the two values before `model_validate`. `setdefault` must not hide an explicit `null`. Keep one source for the limits (`_subagent_runs.LIMIT_MIN`, `LIMIT_MAX`) where layering allows it.
- `change_agent`: wrap `on_commit` so the targeted `UPDATE` runs before the caller's hook, on the hook's `conn`. Add an in-transaction helper beside `set_agent_settings` and let `set_agent_settings` use it. Do not add the fields to `_COMPARE_FIELDS`; add them to both `_view`s only for the keys in `changes`. The returned config must carry the new values.
- The approve route: read the proposal before `apply_proposal`, then `try` / `finally`, calling the helper when it exists and its kind is `agent`. The helper catches `Exception` only, so it cannot mask the original.
- The helper takes `conn` as a parameter. API tests patch only `api.get_connection`, so a helper that fetched its own would read another database.
- The helper's lock needs a `reset_for_test()`, called beside `_write_lock.reset_for_test()` in `tests/conftest.py`: a lock binds to a loop on first contention, and the helper would swallow the resulting error.
- Rename syncs only the new name. Clearing the old one would let a running turn's sub-agents, which still carry the old name, outlive a switch-off. Whoever takes the old name later is synced then.
- The setter route's present calls to `stop_background` and `allow_agent` become the one helper.
- **Consumers**: grep `REFUSED_CHANGE_KEYS`, `OPERATOR_ONLY`, `OPERATOR_ONLY_FIELDS`, `subagents_enabled`, `subagents_limit` in `the_one`, `tests`, `evals`, `scripts`. The pins listed in the flight's Technical Approach change on purpose; rename a test whose meaning flips. Any other failing pin: understand it before changing it. Also expected: the `client` fixture in `test_subagents_api.py`, and `test_every_agent_field_maps_to_an_agent_config_field_of_a_compatible_type`.
- **Browser tests this leg breaks**: `test_flow_studio_tools_subagents.py` and `test_flow_chat_drawer.py` seed agents by POST and expect off. Update them here: seed off through the setter route where the test is about off. Leave the create form's expectations to leg 2, as long as they still pass.
- Text that becomes false, beyond AC10's list: the module docstring of `interfaces/web/subagents_api.py`, the `_COMPARE_FIELDS` comment in `service.py`, the count in the shape test's comment.
- Ceilings in `tests/test_python_module_size.py`: `db/repositories.py` is at 4133 of 4133 and `interfaces/web/api.py` at 4864 of 4866. Raise each by the lines needed, with a reason.
- Leave all JavaScript, `docs/ui-testid-registry.md` and the app guide to leg 2. If the fill tool now accepts the two fields, the browser ignores unknown keys with a console warning until then.
- Falsify the tests of AC4 (transaction, other field), AC5 and AC7.

## Citation Audit
Checked at `14cb937f`.

- `the_one/interfaces/web/api.py::rename_agent` - `store.rename` commits, then awaits the surface cascade and evictions; no sub-agents call - verified
- `the_one/gleepglorp/proposals/apply.py::apply_proposal` - after the commit it awaits `_frame`, `broadcast_to_all` and `continuation.on_approved` before returning; a rolled-back mark raises `_AlreadyResolved` - verified
- `the_one/db/_subagent_runs.py::agent_settings` - returns `(enabled, limit)` or `None` - verified
- `the_one/interfaces/web/_subagents_wiring.py::stop_background`, `allow_agent` - synchronous, never raise - verified
- `the_one/agent/service.py::_change_agent_locked` - `_view` uses `_COMPARE_FIELDS`; the stale list needs `f in stored` - verified

---

## Post-Completion
Completion steps are Flight Control protocol, driven by the execution workflow.
