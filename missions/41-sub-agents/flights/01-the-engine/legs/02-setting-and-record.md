# Leg: setting-and-record

**Status**: completed
**Flight**: [The engine](../flight.md)

## Objective

The sub-agents switch and limit exist as operator-only agent settings with their own route, unreachable by the agent and by GleepGlorp, and the record's two tables, store and read routes exist; nothing runs yet and the Tools tab is unchanged.

## Context

- Flight decisions this leg implements: **DD2** (the two operator-owned fields, schema v64, the setter route), **DD12** (the two tables, the store module, the read routes, `purge_messages`), **DD14** (the `state` values, as constants only), and the backend parts of **DD16** (the pins, `agents.md`).
- Not in this leg: the Tools-tab section, its save wiring, the guide and the test-id registry (leg 3, `tools-tab-section`); any tool, the manager, the loop change, the sub-agent build, `TurnContext`, the refused names (leg 4); the turn wiring, `/reset` and the threat-model section of `SECURITY-MODEL.md` (leg 5); evals (leg 6). With this leg landed the switch can be set through the route, and an agent with it on behaves exactly as before.
- This leg was drafted as one leg with the Tools-tab section and split at the design review (2026-12-17): the backend carries the high-risk items (a migration, operator-only guards) and is verified by unit tests alone; the section's risk is a regression in the editor's Save flow. The flight's later legs are renumbered (flight log).
- **The pattern to copy is the Routines switches** (`routines_self_config_enabled`, `routines_require_approval`; Mission 33 Flight 2, DD5). Every place that handles them is listed under Implementation Guidance.
- **The store pattern to copy is `the_one/db/_chat_images.py`** (sortie 29): its own module holding the DDL, the migration function and every query; `schema.py` gains one import and one `if version < 64:` block.
- Design review answers (Flight Director):
  - **No extra WAL checkpoint** when runs are deleted. A step is text, like a chat's messages, which `purge_messages` clears without a checkpoint; the checkpoint there exists for image bytes.
  - **`/reset` is leg 5's.** This leg adds no delete to `ChatSessionRepository.update`.
  - **A step for a run that is gone returns `None`**, never an exception: the store's contract for DD12's quiet ending.
  - **The chunked chat delete does not count step text** when it sizes a chunk (`the_one/db/_chat_chunks.py`). Recorded in `agents.md` as a known gap, not changed here.
- Leg 1 learnings: see the flight log's "Leg 1: make-room" entry. Leg 1 set `interfaces/web/api.py`'s ceiling to its exact new line count, so this leg raises it by exactly the lines of the router attachment.

## Inputs

- Leg 1 landed (uncommitted) in the working tree on `flight/01-the-engine`, its gate green.
- Schema version 63 (`the_one/db/schema.py::CURRENT_VERSION`).
- `the_one/db/schema.py`, `the_one/db/repositories.py` and `the_one/interfaces/web/api.py` each sit exactly at their ceiling in `tests/test_python_module_size.py::ALLOWANCE`.

## Outputs

- Schema v64: two columns on `agents`, tables `subagent_runs` and `subagent_steps`.
- `the_one/db/_subagent_runs.py`: the migration, the setter's SQL, the state constants, the record's inserts and reads, the per-chat delete.
- `AgentConfig.subagents_enabled` and `AgentConfig.subagents_limit`, loaded from the row, never written by `save`, guarded on every write path.
- `the_one/interfaces/web/subagents_api.py`: `PUT /api/agents/{name}/subagents`, `GET /api/chat/sessions/{session_id}/subagents`, `GET /api/chat/sessions/{session_id}/subagents/{run_id}`.
- `the_one/agents.md` "Sub-agents (M41)" (the backend half) and the pins.

## Acceptance Criteria

**Schema and store**

- [ ] `CURRENT_VERSION == 64`. Migrating a version-63 database adds `agents.subagents_enabled INTEGER NOT NULL DEFAULT 0` and `agents.subagents_limit INTEGER NOT NULL DEFAULT 5` (each guarded by a `PRAGMA table_info` check, so a re-run is a no-op) and creates `subagent_runs` and `subagent_steps`; every existing agent reads `subagents_enabled = False`, `subagents_limit = 5`. A brand-new database gets the same through the same chain.
- [ ] `subagent_runs` has the columns DD12 lists: `id TEXT PRIMARY KEY`, `session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE`, `seq INTEGER NOT NULL`, `name`, `task`, `provider_name`, `provider_type`, `model`, `state`, `reason`, `report`, `tool_call_id`, `input_tokens`, `output_tokens`, `step_count`, `delivered_at`, `created_at`, `started_at`, `ended_at`, `last_activity_at`, with a unique index on `(session_id, seq)`.
- [ ] `subagent_steps` has `run_id TEXT NOT NULL REFERENCES subagent_runs(id) ON DELETE CASCADE`, `seq INTEGER NOT NULL`, `message TEXT NOT NULL`, `created_at TEXT NOT NULL`, primary key `(run_id, seq)`.
- [ ] Deleting a chat row deletes its runs and their steps by the cascade (single delete, agent delete, the chunked deletes), with foreign keys on as the app runs. `ChatSessionRepository.purge_messages` deletes the chat's runs inside its existing write transaction (the steps go by cascade); the chat row stays.
- [ ] The DDL, the migration function and every query for the two tables and for the two `agents` columns' targeted UPDATE live in `the_one/db/_subagent_runs.py`. `the_one/db/schema.py` gains only the import, the version constant and the `if version < 64:` block; `tests/test_schema_frozen_imports.py::ALLOWED` gains `the_one.db._subagent_runs` with its reason.
- [ ] `the_one/db/_subagent_runs.py` exports the state names as constants: `waiting`, `running`, and the nine endings of DD14 (`done`, `stopped_by_agent`, `stopped_by_operator`, `stopped_with_turn`, `error`, `needs_sign_in`, `step_limit`, `out_of_room`, `interrupted`), and a tuple of the two live states. Creating a run with an unknown state raises `ValueError`.
- [ ] The store's API in this leg is only what this leg and its tests use:
  - create a run, allocating the next `seq` for the chat inside one write transaction (two creates for one chat never share a `seq`); a run id is `sub_` followed by 16 lowercase hex characters;
  - append a step (an already-encoded message string): returns the step's `seq`, bumps the run's `step_count` and `last_activity_at`, and returns `None` without raising or writing when the run no longer exists;
  - list a chat's runs in `seq` order, get one run scoped to its chat, list a run's steps in `seq` order;
  - delete a chat's runs (a plain statement for use inside the caller's transaction);
  - the setter.
  No state-transition function yet (leg 4 adds them).

**The two fields and their guards**

- [ ] `AgentConfig.subagents_enabled: bool = False` and `AgentConfig.subagents_limit: int = 5`, validated 1 to 20 on the model. The row mapping reads both. `AgentStore.save` writes neither: a test asserts that neither column name appears in the SQL of `save`'s INSERT or UPDATE (a static check on the statement text), beside a behaviour test (set them with the setter, save the config with other values in memory, read back the stored ones).
- [ ] `agent_service.create_agent` pops both from the body; `_replace_agent_locked` overwrites both from the stored row; both are absent from `_COMPARE_FIELDS`; both are in `REFUSED_CHANGE_KEYS`.
- [ ] `POST /api/agents` with `subagents_enabled: true` and `subagents_limit: 9` creates an agent that reads `False` and `5`. `PUT /api/agents/{name}` with the same body leaves the stored values unchanged, and a stored `True` and `9` survive a PUT that omits them and a PUT that sends `False` and `5`. A rename keeps both values.
- [ ] `change_agent` refuses a change that carries either key, with the same error it gives for the Routines switches (the parametrized refusal pin in `tests/test_agent_service.py` gains both).
- [ ] Both names are in GleepGlorp's `OPERATOR_ONLY` (`the_one/gleepglorp/kinds/agent.py`), placed after `routines_require_approval`, appear in no kind's field spec, view or fill allowlist, and the pins include them: the exact tuple in `tests/test_gleepglorp_kinds.py` and the set and its "The agent's six" comment in `tests/test_gleepglorp_proposals_shape.py`.
- [ ] The self-configuration surface's projection does not expose either field: a test in `tests/test_self_configuration_projection.py` reads the projection for an agent with the switch on and finds neither key.
- [ ] The agent GET, list, create, update and rename responses carry both fields (they are part of `AgentConfig`); every exact-shape pin on those responses is updated.

**The setter route**

- [ ] `PUT /api/agents/{name}/subagents` with body `{"enabled"?: bool, "limit"?: int}`, parsed with `_api._rules_body` as the Routines switches route parses its body. Order: the body first, then the reserved name, then the agent lookup (so a bad body on a reserved name answers the body's 422).
- [ ] Bad values: `"true"` and `1` for `enabled`; `"5"`, `5.0` and `true` for `limit`; `limit` of `0` or `21`. Each is a 422 whose `detail` is a list, its first item's `loc` is `["enabled"]` or `["limit"]`, with pydantic's own `msg`, and the submitted value appears nowhere in the response.
- [ ] Other bodies: an unknown key is ignored; `null` counts as absent; a body with neither key (or only unknown keys, or only nulls) is a 422 with the string detail "Give enabled or limit."; a body that is not JSON is the 422 `_rules_body` gives; a JSON body that is not an object is a 422 (whatever shape `_rules_body` gives; pin it).
- [ ] A reserved agent name (`default`, `GleepGlorp`, any casing) is a 422; an unknown agent is a 404; success returns exactly `{"enabled": <bool>, "limit": <int>}` read back from the store, and sets only the fields given (a body with only `limit` leaves `enabled` as stored, and the reverse).
- [ ] The route is classified in `tests/test_api_name_rule.py` (it sets no name) and needs the credential like every other route (no middleware exemption is added).

**The read routes**

- [ ] `GET /api/chat/sessions/{session_id}/subagents` returns `{"subagents": [row, ...]}` in `seq` order, `[]` for a chat with none, and a fixed 404 sentence (no id echoed) for an unknown chat. A row has `id`, `handle` (`"s" + seq`), `seq`, `name`, `task`, `provider_name`, `provider_type`, `model`, `state`, `reason`, `report`, `tool_call_id`, `input_tokens`, `output_tokens`, `step_count`, `delivered_at`, `created_at`, `started_at`, `ended_at`, `last_activity_at`. In this list `task` and `report` are previews of at most 200 characters in all: a longer text is cut to 199 characters plus `…`; `report` is `null` when there is none.
- [ ] `GET /api/chat/sessions/{session_id}/subagents/{run_id}` returns the same row with `task` and `report` whole, plus `events` (the run's steps decoded and rendered by `the_one.db.codec.messages_to_ui_events`) and `last_seq` (the highest step `seq` of the run, `0` with no steps). A run of another chat, an unknown run and a malformed id are the same fixed 404 sentence.
- [ ] `?after=<n>` on the detail route returns only the events of steps with `seq > n`, rendered from the whole step list and then cut, so a tool result after `n` still carries the `tool_call_id` and `parent_message_id` of a call at or before `n`. A test asserts, for every `n` from 0 to `last_seq` over a run that has a user message, an assistant message with two tool calls, their results and a final reply, that the cut list equals the tail of the whole list. `after` is read from the query string by hand (not a typed `Query` parameter: the app has no `RequestValidationError` handler); a value that is not a non-negative integer is a 422 with a fixed sentence; `after` at or past `last_seq` returns `events: []`.
- [ ] A step row that does not decode is skipped, never a 500.
- [ ] Neither route returns a chat's messages, and neither is reachable without the credential.

**Docs and pins**

- [ ] `the_one/agents.md` gains a "Sub-agents (M41)" section covering what this leg lands (the fields and their guards, the setter route, the tables and the store module with its `None`-for-a-gone-run contract, the read routes' shapes), in the document's style, with a note that the Tools-tab section, the tools and the turn wiring follow in later legs. It records the chunk-sizing gap. The existing warning that a rebuild of the chats table with foreign keys on would cascade every image away (in `agents.md` and the `_chat_images.py` docstring's wording in `agents.md`) names the two new tables too.
- [ ] `SECURITY-MODEL.md` is changed only if it has a list that enumerates the Routines switches or their route among operator-only items (the design review found none; say what you found).
- [ ] Every schema-version pin moves from 63 to 64 (`tests/test_db_migration.py`, `tests/test_chat_search_index.py`, `tests/test_gleepglorp_fill_store.py`, and any other the grep finds).
- [ ] `tests/test_python_module_size.py::ALLOWANCE`: the ceilings of `db/schema.py`, `db/repositories.py` and `interfaces/web/api.py` each rise by exactly the lines this leg adds, each with a reason on the entry. No other ceiling rises.
- [ ] These pins do **not** change: `tests/_platform_prompt_pins.py`, `tests/test_evals_fingerprint.py::DEFAULT_MEASURE_PROMPT_FINGERPRINT`, the trusted-tools pin in `tests/test_notes_tools.py`, and `tests/test_evals_freeze.py`'s digests. If any of them fails, stop and report `[BLOCKED:...]`: this leg must not change the prompt, the trust list or the eval harness.
- [ ] No file under `the_one/interfaces/web/static/`, `the_one/gleepglorp/guide/` or `evals/` is changed.
- [ ] `ruff check` and `ruff format --check` pass.
- [ ] `THE_ONE_TEST_NETNS=1 make gate QUERY='...'` passes; its query, `capped:` and `left out:` lines are in the flight log.

## Verification Steps

- Unit tests, in new files unless an existing file is the obvious home (CI time is a cost: parametrize, do not repeat):
  - migration: a replay test in `tests/test_db_migration.py` beside v63's (that file is the allowlisted place for `ensure_schema` replays; v62's test shows how to drop added columns with `ALTER TABLE agents DROP COLUMN`): drop the two tables and the two columns, delete `schema_version` rows from 64, run the chain twice; an agent row present before the migration reads off and 5;
  - store: built on the session template (`tests/_schema_template.py`, never `ensure_schema(` or `init_db(` directly): `seq` allocation (1, 2, 3 per chat; independent per chat), unknown state refused, cascade on chat delete (assert `PRAGMA foreign_keys` is on in the test rather than assume), `purge_messages` clears runs and keeps the chat, steps in order, `append_step` on a deleted run returns `None`, a run scoped to another chat is not returned;
  - fields and guards: defaults; the static and behaviour checks on `save`; create, update and rename through the API (`tests/_api_app.py::shared_app()`); `change_agent` refusal; `OPERATOR_ONLY` and the shape pins; the projection;
  - setter route: every case in the criteria;
  - read routes: seeded rows (the store's create and append functions, messages encoded with `json.dumps(codec.message_to_dict(msg))`): list order and previews (199 characters plus `…`; exactly 200 is not cut), detail with events, `after` for every `n`, `last_seq`, each 404, the 422 for a bad `after`, a corrupt step skipped.
- Falsify each new guard test once (the create pop, the replace overwrite, the `REFUSED_CHANGE_KEYS` entries, the static `save` check, the reserved-name 422): remove the guard by editing, see the test fail, put it back by editing; report yes or no per test.
- `make test-unit`, then the standard gate.

## Implementation Guidance

1. **Read first.** `the_one/agents.md`: "Routines (M33)" (the switches and their guards) and "Test databases come from the session template"; `the_one/db/_chat_images.py`; `the_one/interfaces/web/routines_api.py` (the switches routes) and `chat_read_api.py`.

2. **`the_one/db/_subagent_runs.py`** (model: `_chat_images.py`).
   - `migrate_v64(conn)`: the two guarded `ALTER TABLE agents ADD COLUMN` statements, copying the idiom of the block that added `routines_self_config_enabled` (`if agent_cols and "x" not in agent_cols`), then `CREATE TABLE IF NOT EXISTS` for both tables and `CREATE UNIQUE INDEX IF NOT EXISTS idx_subagent_runs_session_seq ON subagent_runs(session_id, seq)`. Idempotent.
   - `schema.py`: `import the_one.db._subagent_runs as _subagent_runs`, `CURRENT_VERSION = 64`, and a block after v63's with the same shape.
   - `create_run(conn, *, session_id, name, task, provider_name, provider_type, model, tool_call_id, state=WAITING)`: one `write_transaction`, `seq = COALESCE(MAX(seq), 0) + 1` for the chat computed inside it. The write lock is not re-entrant: never call a function that opens `write_transaction` from inside another.
   - `append_step(conn, run_id, encoded: str) -> int | None`: in one transaction, first `UPDATE subagent_runs SET step_count = step_count + 1, last_activity_at = ? WHERE id = ?`; if no row changed, return `None` and insert nothing; else insert the step with `seq = step_count` after the bump (or `MAX(seq) + 1`; pick one and test it) and return it. This module does not import the codec; leg 4 decides what an encoded step holds.
   - `list_for_chat`, `get(conn, session_id, run_id)`, `steps(conn, run_id)`, `delete_for_chat(conn, session_id)` (a plain `conn.execute`, no transaction of its own), `set_agent_settings(conn, name, *, enabled=None, limit=None)` (one UPDATE of the given columns plus `updated_at` in a `write_transaction`; `KeyError` if no such agent; a no-op with neither given).
   - Rows come back as dicts or a small frozen dataclass; pick one and use it in both routes. Timestamps through `the_one.db.models.now_iso`.

3. **`AgentConfig` and the store.**
   - `the_one/agent/config.py`: the fields beside the Routines switches with a comment in the same style (operator-owned, written only by the setter route). `subagents_limit: int = Field(5, ge=1, le=20)`.
   - `the_one/db/repositories.py`: two lines in the row mapping beside `routines_require_approval=bool(row["routines_require_approval"])` (the load is `SELECT *`, so no query changes). Nothing in `save`. In `purge_messages`, one line inside its `write_transaction`: `await _subagent_runs.delete_for_chat(self.conn, session_id)`, plus the import. Raise the ceiling by exactly these lines.
   - The setter is not a method on the agent store (DD2); the route calls `_subagent_runs.set_agent_settings` with the shared connection.

4. **Guards**, each beside its Routines twin.
   - `the_one/agent/service.py`: `REFUSED_CHANGE_KEYS` (+2), `create_agent` (two `pop`s), `_replace_agent_locked` (two overwrites from `existing`), and the comments that name the Routines switches.
   - `the_one/gleepglorp/kinds/agent.py::OPERATOR_ONLY` (+2, after `routines_require_approval`: `OPERATOR_ONLY_FIELDS` is derived in `the_one/gleepglorp/kinds/__init__.py` from the registry in order, and `tests/test_gleepglorp_kinds.py` pins the exact tuple); the docstring of `the_one/gleepglorp/proposals/shape.py` that names the operator-only fields; `the_one/gleepglorp/build.py` sets `subagents_enabled=False` beside `routines_self_config_enabled=False`.
   - Grep once more and list every hit and what you did with it in the flight log: `grep -rn "routines_require_approval\|routines_self_config_enabled" the_one tests evals docs scripts`. Leave alone: `the_one/agent/factory.py`'s GleepGlorp assert (leg 4), `the_one/routines/*` (consumers of the Routines switch), `evals/` (leg 6).
   - Do not touch `the_one/secret_store/refused.py`, `the_one/agent/taint.py`, `the_one/agent/tool_names.py`, `the_one/agent/core.py` or `the_one/agent/factory.py` in this leg.

5. **`the_one/interfaces/web/subagents_api.py`** (same `_ApiModule` call-time lookup as `chat_read_api.py`, a router with no prefix, attached at the bottom of `api.py` beside the others with a one-line comment; raise `api.py`'s ceiling by exactly those lines).
   - Setter: body model `enabled: StrictBool | None = None`, `limit: StrictInt | None = Field(None, ge=1, le=20)`, no `model_config` (unknown keys ignored, as the Routines model). `_rules_body` returns `e.errors(include_context=False, include_input=False)` as the 422 detail, so nothing submitted is echoed. Then the reserved-name check (`is_reserved_agent_name`, 422 with a plain sentence), `_api._load_agent_or_404`, the neither-key 422, the store call, and the read-back.
   - Reads: check the chat exists (one `SELECT 1`), then the store. The list builds previews in Python. The detail route decodes each step with `codec.message_from_dict(json.loads(...))` (skipping one that fails), renders `messages_to_ui_events(all_messages)`, and for `after=n` drops the leading `len(messages_to_ui_events(messages_with_seq_at_most_n))` events. The renderer is one forward pass whose only carried state looks backwards, so the tail is exact (design review); a system-role step yields no event but still counts as a message of the prefix.
   - Log nothing that holds a task or a report.

6. **Docs and pins** as the acceptance criteria list.

7. **Gate.** Query suggestion: `'schema v64 with two sub-agent tables and two operator-only agent fields that the agent save never writes; a new setter route and two read routes; agent create, save, rename and delete, GleepGlorp agent proposals, chat purge and chat delete could break'`.

## Edge Cases

- **A PUT of the whole agent from a stale editor** must not reset the setting: `_replace_agent_locked` overwrites from the stored row.
- **`change_agent` with only `subagents_limit`** is refused like the switch.
- **A chat deleted while a read route runs**: 404 or an empty list, never a 500.
- **`purge_messages` on a GleepGlorp chat or a chat with no runs**: the extra DELETE is a no-op.
- **Two `create_run` calls for one chat at the same moment** (`asyncio.gather`): distinct `seq` values, no `IntegrityError` surfaced.
- **`limit: null` with `enabled: true`**: sets only the switch.
- **A run with no steps**: `events: []`, `last_seq: 0`.

## Files Affected

- `the_one/db/_subagent_runs.py` - new
- `the_one/db/schema.py` - import, `CURRENT_VERSION`, the v64 block
- `the_one/db/repositories.py` - two row reads; `purge_messages`' delete
- `the_one/agent/config.py` - two fields
- `the_one/agent/service.py` - `REFUSED_CHANGE_KEYS`, create pops, replace overwrites
- `the_one/gleepglorp/kinds/agent.py`, `the_one/gleepglorp/proposals/shape.py`, `the_one/gleepglorp/build.py` - operator-only lists, GleepGlorp's own config
- `the_one/interfaces/web/subagents_api.py` - new; three routes
- `the_one/interfaces/web/api.py` - router attachment
- `the_one/agents.md`
- `tests/` - new unit files for the store, the fields and guards, the routes; `tests/test_db_migration.py`; `tests/test_schema_frozen_imports.py`; `tests/test_api_name_rule.py`; `tests/test_python_module_size.py`; the pins named above

## Citation Audit

Checked by the Flight Director at base `8150cea1`, and by the design review (Developer, 2026-12-17) against the working tree with leg 1 in progress.

- `the_one/db/schema.py` - `CURRENT_VERSION = 63`; the v63 block (`await _chat_images.migrate_v63(conn)`, the `schema_version` insert, commit, `version = 63`); the guarded `ALTER TABLE agents ADD COLUMN` idiom for the Routines switches (`if agent_cols and "routines_self_config_enabled" not in agent_cols`); the only rebuilds of `chat_sessions` are in old version blocks behind `PRAGMA foreign_keys=OFF` - verified
- `tests/_schema_template.py::_build` - calls `ensure_schema`, so a new version block covers fresh databases and the template; the template and its copies set `PRAGMA foreign_keys=ON`, as `the_one/db/connection.py` does - verified (design review)
- `the_one/db/_chat_images.py::migrate_v63` - one idempotent `CREATE TABLE IF NOT EXISTS` with the cascading `session_id` and an index - verified
- `tests/test_schema_frozen_imports.py::ALLOWED` - lists `the_one.db._chat_images` with its reason; any other `the_one.*` import in `schema.py` fails - verified
- `the_one/db/repositories.py::ChatSessionRepository.purge_messages` - existence check, image delete outside the transaction, then one `write_transaction` holding the proposal, fill and search deletes and the `messages='[]'` update; the single delete, the agent delete and `_chat_chunks._delete_one` all delete `chat_sessions` rows on the app connection with foreign keys on - verified (design review)
- `the_one/db/repositories.py` - the row mapping holds `routines_self_config_enabled=bool(row[...])`; `save`'s INSERT lists `routines_require_approval` only and its UPDATE names neither switch; the agent load is `SELECT *`; `rename` is an `UPDATE agents SET name` - verified (design review)
- `the_one/agent/config.py:166-173` - the Routines switches with their comment - verified
- `the_one/agent/service.py` - `REFUSED_CHANGE_KEYS` (four entries); the create pops; the replace overwrites; the `_COMPARE_FIELDS` comment; `change_agent`'s only caller is the GleepGlorp agent kind - verified
- `the_one/gleepglorp/kinds/agent.py::OPERATOR_ONLY` (six names); `the_one/gleepglorp/kinds/__init__.py` derives `OPERATOR_ONLY_FIELDS` from the registry in order; `tests/test_gleepglorp_kinds.py:78-79` pins the exact tuple; `tests/test_gleepglorp_proposals_shape.py:63-95` pins the set - verified (design review)
- `the_one/self_configuration/projection.py::build_get_my_configuration` - an explicit field dict with neither Routines switch; `tests/test_self_configuration_projection.py` is the projection tests' home - verified (design review)
- `the_one/interfaces/web/api.py::_rules_body` - `request.json()`, a `ValueError` becomes the string 422 "Request body must be JSON", a `ValidationError` becomes `e.errors(include_context=False, include_input=False)`; with `StrictBool | None` and `StrictInt | None = Field(None, ge=1, le=20)`: `true`, `5.0` and `"5"` for `limit` are `int_type` with `loc ["limit"]`, `0` and `21` are range errors, `1` and `"true"` for `enabled` are `bool_type`, `null` is accepted as absent, unknown keys are ignored - verified (design review, with a throwaway snippet)
- `the_one/interfaces/web/routines_api.py` - body parsed first, then `_routines_switch_agent` (reserved 422, then `_load_agent_or_404`), then the string 422 "Give enabled or requires_approval." - verified
- `the_one/interfaces/web/chat_read_api.py` - a prefix-less router using `_ApiModule`; hand validation with fixed sentences; the image route's fixed 404 `"Image not found."` - verified
- `the_one/db/codec.py::messages_to_ui_events` - one forward pass in message order; the only carried state is the preceding assistant message's id; no event depends on a later message; `parent_message_id` is `replay-msg-{i}` by index in the list passed - verified (design review, read in full)
- `tests/test_api_name_rule.py` - the Routines switches PUT is classified as setting no name - verified
- Schema-version pins - about 20 in `tests/test_db_migration.py`, `tests/test_chat_search_index.py:69,115`, `tests/test_gleepglorp_fill_store.py:58`; v62's replay test drops added agent columns - verified (design review)
- `evals/scenario.py::_AGENT_KEYS` is a scenario-key allowlist, `evals/harness.py` builds `AgentConfig` by keyword, `tests/test_evals_freeze.py` digests scenario files: a new `AgentConfig` field moves none of the pins this leg must not move - verified (design review)
- `tests/test_python_module_size.py::ALLOWANCE` - `db/schema.py` 3500 and `db/repositories.py` 4116 equal `wc -l`; `interfaces/web/api.py` is 4846 lines with a ceiling of 4846 after leg 1 (re-checked 2026-12-17 with leg 1 landed); the sibling routers are still attached at the bottom of `api.py` with `router.include_router(...)` - verified

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
