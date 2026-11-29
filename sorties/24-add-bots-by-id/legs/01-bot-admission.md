# Leg: bot-admission

**Status**: completed
**Flight**: [Add bots by id](../flight.md)

## Objective
Move bot admission out of the platform plugins into `dispatch_inbound`, backed by a new `connector_peers.is_bot` column (schema 59). Add the bot routing rules, the wider reply mentions, the per-chat bot reply cap and the Discord bot-DM refusal, and teach the fake platforms to send bot-authored messages.

## Context
- Flight design decisions DD1 (plugins stop filtering; `paired_peers` removed), DD2 (schema 59, the bot-row rule and its order, `mark_bot`, the directory-upsert condition, the `pair_peer` guard), DD3 (bot routing and log outcomes), DD4 (Telegram reply and `/command@bot` mentions; Discord `referenced_message`), DD5 (`BotReplyCap` on `ConnectorManager`), DD8 (Discord DM refusal to bot rows), DD9 (doc sweep for this leg's surface) and DD10 (fakes). Read `../flight.md` in full: it is the spec. This leg restates only what the Developer needs to sequence the work.
- Leg 2 (`add-bot-route`) adds the `POST /connectors/{id}/peers` route, the lookup and `add_bot`. **This leg does not**: tests seed bot rows directly (SQL through the session template database, or a small repository helper used only by tests if one is cleaner; no API route).
- Leg 3 builds the UI. Nothing under `the_one/interfaces/web/static/` changes here.
- Prior flight: sortie 23 established the entry tables, `dispatch_inbound`'s admission order, and the squawk-0459 `_log_outcome` line this leg extends.

## Inputs
- Main at `06b86f61` (v1.2.0 + squawk 0459). Schema `CURRENT_VERSION = 58`.
- `make test-unit` baseline under `THE_ONE_TEST_NETNS=1`: 12582 passed, 15 skipped. Re-verify at leg start (Prerequisites).
- Untracked `env.sh` and a literal `ev*ls/` directory in the working tree: never stage them; never `git add -A`.

## Outputs
- Schema 59 with `connector_peers.is_bot INTEGER NOT NULL DEFAULT 0`, migrated on startup.
- `InboundEnvelope.is_bot`; plugins translate foreign bots instead of dropping them; `paired_peers` is gone from the plugin interface and the manager.
- `dispatch_inbound` applies DD2/DD3/DD5; new log outcomes.
- `the_one/connectors/bot_replies.py` with `BotReplyCap`, held by `ConnectorManager`.
- `is_bot` on every peer from `list_peers` (and so on `GET /api/connectors` and `GET /api/connectors/{id}`).
- Discord DM sends to a bot row refused; `find_platform_destination` omits Discord bot rows from DM destinations.
- Fakes can deliver bot-authored messages, replies and commands; Telegram identity consistent.
- Docs updated for this surface.

## Acceptance Criteria
- [ ] **AC1 Schema.** `CURRENT_VERSION` is 59; a v58 database upgrades with every existing `connector_peers` row at `is_bot = 0`; the v59 block is guarded like v58's (table exists, column exists) and re-running it is a no-op. `TestSchemaV59` covers both. The version pins in `tests/test_db_migration.py` and `tests/test_gleepglorp_fill_store.py` are bumped (grep for `== 58`, `(58,)` and `version 58`; do not trust a count). So is the exact column-list pin in `TestSchemaV58.test_fresh_database_has_the_tables_keys_and_columns`, `list(peers) == ["connector_id", "peer_id", "agent_name", "paired_at"]`, which gains `"is_bot"`. `tests/test_python_module_size.py`'s `schema.py` ceiling is raised with a reason.
- [ ] **AC2 Envelope and plugins.** `InboundEnvelope.is_bot: bool = False` exists. Discord sets it from `author.bot` (absent → `False`) and still drops self and webhook messages unconditionally. Telegram sets it from `from.is_bot` and **drops a message whose sender id is its own `state.bot_id`** (new). The stub test seam accepts an optional `is_bot` body field. A foreign bot's message is translated (not dropped) by both plugins. No `paired_peers` remains in `the_one/` (`grep -rn paired_peers the_one/` is empty).
- [ ] **AC3 Bot-row rule (DD2).** In `dispatch_inbound`, right after the peer row is read and before any branch:
  - a bot envelope on a person row heals it (`mark_bot`, idempotent `UPDATE ... AND is_bot = 0` in `write_transaction`) and continues as a bot;
  - a person envelope that is a **DM** from a bot-row id is dropped `dropped: not a bot`, with the pairing code not consumed and the row unchanged;
  - a person envelope in a **channel** ignores the bot row and is admitted by the channel owner as before;
  - the peer directory upsert runs only when envelope and row (after any heal) match.
  `pair_peer`'s claim branch has `AND is_bot = 0`. When that `UPDATE` touches no row (`cur.rowcount == 0`), the outcome is `UNCHANGED` and no directory row is written. A unit test covers it.
- [ ] **AC4 Bot routing (DD3).** For a bot envelope: no peer row → `dropped: unknown bot` and no pairing; DM → the row owner, or `dropped: no owner` with the pairing code **not** consumed even when the text is the live code; channel → admitted only when the channel owner equals the bot row owner, else `dropped: bot not on for this channel's agent`; `/new` from a bot is routed as ordinary text; routed and not-mentioned outcomes for bots end in ` (bot)`.
- [ ] **AC5 Mentions (DD4).** Telegram `_mentions_bot` also returns true for a reply whose `reply_to_message.from.id` is the bot (checked before the no-entities early return) and for a `bot_command` entity ending `@<state.bot_username>` (case-insensitive); a reply is not a mention when its `reply_to_message` object has `forum_topic_created` set, or when that object's `message_id` equals the outer message's `message_thread_id` (a test for each form); `/cmd@otherbot` is not. Discord `mentions_bot` is also true when `referenced_message.author.id == state.bot_user_id`.
- [ ] **AC6 Cap (DD5).** `BotReplyCap` (in `the_one/connectors/bot_replies.py`, `BOT_REPLY_CAP = 5`, `BOT_REPLY_IDLE_RESET_SECONDS = 600`, injectable clock) is held by `ConnectorManager` and used by `dispatch_inbound` through `manager`:
  - keyed by `(connector_id, channel_id, thread_id)`;
  - after `should_reply` passes for a bot, one synchronous check-and-increment: the 6th answered-in-a-row bot message is dropped `dropped: bot reply cap (5)` and no turn runs;
  - a counted message older than 600 s on the clock resets the count; a capped (dropped) message does not refresh the timer;
  - any admitted person envelope in that chat resets it (after owner resolution, before `/new` and `should_reply`).
- [ ] **AC7 Outbound (DD8).** On a Discord connector, `authorized_agent_for` returns `None` for a peer target whose row has `is_bot = 1`; on Telegram it is unchanged. `find_platform_destination` does not offer a Discord bot row as a DM destination. Its scoping lives in `the_one/db/repositories.py::ConnectorDirectoryRepository.search`: the `scope_sql` peer `EXISTS` on `connector_peers` gains `AND NOT (c.type = 'discord' AND p.is_bot = 1)`, using the `connectors c` join that is already there. Channel sends and history are unchanged. No connector tool description or parameter schema changes (`git diff` on `the_one/tools/connector_*.py` shows no description/schema text change; the eval fingerprint pin is unchanged).
- [ ] **AC8 Read path.** `list_peers` returns `"is_bot": bool` for every row. `GET /api/connectors` and `GET /api/connectors/{id}` carry it. Existing exact-shape assertions are updated, including `tests/test_connector_routes.py` (about :265, `set(peers["p1"]) == {...}`). Grep `tests/` and `tests/browser/` for `paired_at` and `"peers"` to find any others.
- [ ] **AC9 Fakes (DD10).** `scripts/fake_platforms.py` and `tests/_fake_platforms_world.py`:
  - Discord inject accepts `author_bot` (→ `author.bot`) and an optional `referenced_message` author id.
  - Telegram inject accepts `is_bot` and `from_username`. It also accepts `reply_to`, a sender id that the fake emits as `reply_to_message: {message_id, from: {id, is_bot, username}}`. A text starting `/cmd@<name>` gets a synthesized `bot_command` entity, with UTF-16 offset and length. The fake `getMe` username is `FakeBot`, so tests use `/cmd@FakeBot`.
  - **Telegram identity:** the fake `getMe` returns id **123456**, the prefix of every fake token (`tests/_fake_platforms_world.py`, `tests/behavior/connectors-per-agent-fake-platforms.md`, `tests/behavior/charts-reach-platforms.md`). It replaces `TELEGRAM_BOT_ID = 111`. Grep `tests/` for `111` pins on the fake first. A fakes-backed test drives a Discord bot and a Telegram bot from gateway/poll through plugin and `dispatch_inbound` to a routed turn and to the cap. (Discord `GET /users/{id}` is leg 2.)
- [ ] **AC10 Docs.** `the_one/connectors/README.md` (DD-4 amendment and the passages around the old paired-bot exception replaced; "Size budget" figure re-measured with its own command), `SECURITY-MODEL.md` "Connector Channel Contract" (DD2/DD3/DD5/DD8 rules and the Telegram residual), `docs/connector-setup.md` (Known limitation, the v58 note, the "Telegram bots cannot see other bots' messages" line, the Telegram mode step and the own-agent setup), `the_one/agents.md` (the "new bots cannot be paired" line), the Discord plugin module docstring and `_resolve_channel_type`'s docstring.
- [ ] **AC11 Falsification.** Each of these is removed by edit, its test run and seen to fail, then restored by edit, and reported: (a) "no row, drop" for bots; (b) the bot-row check before the DM pairing branch (person side); (c) the `is_bot` check before `consume_pairing_code` (bot side); (d) the channel owner match; (e) the cap's drop; (f) the Discord DM refusal.
- [ ] **AC12 Suite.** `THE_ONE_TEST_NETNS=1 make test-unit` passes with the expected 15 skips; `ruff check` and `ruff format --check` clean on `the_one/ tests/ scripts/ evals/`; the `connectors` and `routing` browser lanes pass (`THE_ONE_TEST_NETNS=1 PYTHON=.venv/bin/python bash scripts/run-tests.sh --lane connectors` then `--lane routing`, never concurrently with the unit tier).

## Verification Steps
- AC1: `.venv/bin/python -m pytest tests/test_db_migration.py -k "V59 or V58" -x --timeout 60`; `tests/test_python_module_size.py`.
- AC2: `grep -rn paired_peers the_one/` empty; `tests/test_discord_plugin.py`, `tests/test_telegram_plugin.py` pass with the inverted cases and the new Telegram self-drop test.
- AC3-AC6: `tests/test_connectors_inbound.py` (and a new `tests/test_bot_replies.py` for the cap with a fake clock), run with `-x --timeout 60`.
- AC7: `tests/test_connector_send_tool.py` (or the file covering `authorized_agent_for`) plus the lookup tool's tests; `tests/test_evals_fingerprint.py` unchanged and passing.
- AC8: the connectors API tests (`grep -rln "list_peers\|\"peers\"" tests/` for exact-shape pins).
- AC9: `tests/test_fake_platforms.py` and the new fakes-backed test.
- AC10: read the diffs; `tests/test_gleepglorp_guide.py` unaffected (no guide change in this leg).
- AC11: the Developer's report lists each (a)-(f) with "falsified: yes".
- AC12: the commands above.

## Implementation Guidance

1. **Re-verify the baseline** (`THE_ONE_TEST_NETNS=1 make test-unit`, in the background) before editing, and note the counts.

2. **Schema 59** (`the_one/db/schema.py`). Add `if version < 59:` after the v58 block: check `connector_peers` exists, read its columns with `PRAGMA table_info`, `ALTER TABLE connector_peers ADD COLUMN is_bot INTEGER NOT NULL DEFAULT 0` if missing. Set `CURRENT_VERSION = 59`. Also make sure a fresh database (the CREATE TABLE path, if `connector_peers` is created by a CREATE statement elsewhere in the file) gets the column, so the session template (`tests/_schema_template.py`) builds v59 rows with it. Raise the `schema.py` ceiling in `tests/test_python_module_size.py` with a reason ("sortie 24: v59 connector_peers.is_bot"). Bump the `== 58` pins. Add `TestSchemaV59` next to `TestSchemaV58` in `tests/test_db_migration.py`.

3. **Repository** (`the_one/db/connector_entries.py`). `PeerEntry` gains `is_bot: bool`; `peer()` selects it; `list_peers` returns `"is_bot"`. Add `mark_bot(connector_id, peer_id) -> bool` (idempotent update in `write_transaction`). Add `AND is_bot = 0` to `pair_peer`'s claim `UPDATE`. Add a `peer_is_bot` read if `authorized_agent_for` needs it (or read it through `peer()`).

4. **Envelope and plugins.**
   - `the_one/connectors/base.py`: `is_bot: bool = False` on `InboundEnvelope` (docstring like `peer_username`'s); drop `paired_peers` from `ConnectorPlugin.connect`.
   - `discord/plugin.py`: remove the foreign-bot drop and `_AccountState.paired_peers`; set `is_bot=bool(author.get("bot"))`; extend `mentions_bot` with `referenced_message`; update the module docstring and `_resolve_channel_type`'s docstring; drop the `paired_peers` keyword and assignment in `connect`.
   - `telegram/plugin.py`: replace the bot filter with an explicit self drop (`frm_id == state.bot_id` → `None`); set `is_bot=bool(frm.get("is_bot"))`; widen `_mentions_bot` per AC5; drop `paired_peers`.
   - `stub.py`: drop `paired_peers`; pass an optional `is_bot` through the stub seam body (find where the seam builds its envelope, likely `the_one/interfaces/web/api.py` near the `THE_ONE_STUB_TEST_ENDPOINT` routes).
   - `manager.py`: remove the `connector_peers` read in `_connect_once` and the `paired_peers=` argument; construct and hold one `BotReplyCap`.
   - Invert or rename the pinned tests (DD1 list: `tests/test_discord_plugin.py` cases (a)-(d), the module docstring near the bot cases, the empty-`paired_peers` case, `test_connect_threads_paired_peers_into_account_state`; `tests/test_telegram_plugin.py`'s bot case). Prefer renaming with the intent change in the name and docstring over delete-and-re-add.

5. **`bot_replies.py`.** `BotReplyCap(clock=time.monotonic)` with `note_person(key)` (reset) and `try_count(key) -> bool` (synchronous: apply the idle reset, return `False` at the cap without touching `last_counted_at`, else increment and stamp). Constants as named in AC6.

6. **`dispatch_inbound`** (`the_one/connectors/inbound.py`), in this order:
   1. read `peer_row` (as now);
   2. **heal / bot-row rule**: if `envelope.is_bot` and `peer_row` and not `peer_row.is_bot` → call `mark_bot`, then treat the row as a bot through a local `row_is_bot` flag (or `dataclasses.replace`), set because the heal was called, not from `mark_bot`'s return value; if not `envelope.is_bot` and `peer_row` and `peer_row.is_bot` and `envelope.is_dm` → `_log_outcome(... "dropped: not a bot")`, return;
   3. **bot with no row** → `dropped: unknown bot`, return;
   4. directory upsert only when `peer_row` exists and `peer_row.is_bot == envelope.is_bot` (after heal);
   5. DM branch: for a bot, the owner or `dropped: no owner` with **no** `consume_pairing_code` call; for a person, unchanged;
   6. channel branch: as now, plus for a bot the owner match (else `dropped: bot not on for this channel's agent`);
   7. person envelope → `manager.bot_replies.note_person(key)` (key = `(connector_id, envelope.channel_id, envelope.thread_id)`);
   8. `/new` interception only for a person;
   9. `should_reply` as now; the not-mentioned outcome gets ` (bot)` for bots;
   10. for a bot, `if not manager.bot_replies.try_count(key)` → `dropped: bot reply cap (5)`, return;
   11. `routed to <agent>` (+ ` (bot)`), then the turn as now.
   Keep `_log_outcome` metadata-only (squawk 0459). Build the ` (bot)` suffix in one small helper, not at each call site. If `inbound.py` approaches its module-size allowance, move the bot-specific checks into a helper in `bot_replies.py` rather than raising a ceiling.

7. **Outbound** (`the_one/connectors/delivery.py::authorized_agent_for`). In the `peer_id` branch, read the row once through `entries.peer()`. Read `connectors.type` only when the row is a bot, so an ordinary DM costs no extra query. Return `None` for a bot row on a Discord connector. In `the_one/db/repositories.py::ConnectorDirectoryRepository.search`, add the Discord-bot exclusion to the `scope_sql` peer `EXISTS` (AC7). `the_one/tools/connector_lookup.py` itself does not change. No description or schema text changes.

8. **Fakes.** Extend the Discord and Telegram inject routes in `scripts/fake_platforms.py` and the helpers in `tests/_fake_platforms_world.py` per AC9, including the synthesized `bot_command` entity and the `reply_to_message` object. Change the fake `getMe` id to 123456. Add the fakes-backed end-to-end test.

**Staging order** (if context gets tight): steps 1-7 with the falsifications that need no fakes come first; steps 8-9, the end-to-end test and the browser lanes follow. Report a context squeeze rather than skipping steps.

9. **Docs** per AC10. Keep wording plain; SECURITY-MODEL states the Telegram outbound residual (a mistaken bot row on Telegram lets the owning agent DM that person only if the person has started the bot; the person cannot reply through the row).

10. **Leg end.** Falsification (AC11), full unit tier, ruff, then the `connectors` and `routing` lanes one after the other. Update the flight log's Leg Progress with outcomes, set this leg `landed`.

## Edge Cases
- **A v58-migrated bot row with an owner** in a channel owned by a different agent: before this leg it was answered; after, it is dropped `bot not on for this channel's agent`. Expected (DD2 behavior change); cover it with a test.
- **The cap key for a DM**: `channel_id` is the DM chat id; `thread_id` is `None`.
- **A bot sends the live pairing code to an unknown-row id**: `dropped: unknown bot`; the code stays valid.
- **Concurrent dispatch through the stub seam**: the check-and-increment is synchronous, so no overshoot; one test fires several bot envelopes with `asyncio.gather`.
- **Telegram `bot_username` unknown** (getMe not yet done): `/cmd@x` is not a mention; a reply-to-bot still needs `bot_id`, so with neither known nothing new matches.
- **Discord `referenced_message` is `null`** (a reply to a deleted message): not a mention.
- **Telegram `GroupAnonymousBot` or a channel's `sender_chat` post** arrives with `from.is_bot` and no row, so it is `dropped: unknown bot`. One test.
- **Two Discord threads in one parent channel** have independent cap counts: same `channel_id`, different `thread_id`. One test.
- **The pairing spy**: for the "code not consumed" checks, spy on `manager.consume_pairing_code` itself, not only on the row's state.

## Files Affected
- `the_one/db/schema.py`, `the_one/db/connector_entries.py`
- `the_one/connectors/base.py`, `inbound.py`, `manager.py`, `stub.py`, `delivery.py`, new `bot_replies.py`
- `the_one/connectors/discord/plugin.py`, `the_one/connectors/telegram/plugin.py`
- `the_one/db/repositories.py` (`ConnectorDirectoryRepository.search` scope filter only)
- the stub seam route (`the_one/interfaces/web/api.py` or wherever it builds envelopes)
- `scripts/fake_platforms.py`, `tests/_fake_platforms_world.py`, possibly `tests/behavior/connectors-per-agent-fake-platforms.md` (token only)
- tests: `test_db_migration.py`, `test_gleepglorp_fill_store.py`, `test_python_module_size.py`, `test_discord_plugin.py`, `test_telegram_plugin.py`, `test_connectors_inbound.py`, new `test_bot_replies.py`, the send and lookup tool tests, `test_connector_routes.py`, `test_fake_platforms*.py`
- `tests/behavior/charts-reach-platforms.md` (only if a fake-identity pin there changes)
- docs: `the_one/connectors/README.md`, `SECURITY-MODEL.md`, `docs/connector-setup.md`, `the_one/agents.md`

## Citation Audit
- `the_one/connectors/inbound.py::dispatch_inbound` — peer read at the top, unconditional; directory upsert gated on `peer_row is not None`; DM branch calls `manager.consume_pairing_code` whenever the owner is missing; channel branch reads `entries.channel`; `/new` then `should_reply` then `_log_outcome("routed to ...")` — verified 2026-11-29.
- `the_one/connectors/discord/plugin.py::_translate_message_create` — self/webhook drop, then `author.get("bot") and author_id not in state.paired_peers`; `mentions_bot=any(m.get("id") == state.bot_user_id for m in mentions)` — verified.
- `the_one/connectors/telegram/plugin.py::_translate_message` — `frm.get("is_bot") and frm_id not in state.paired_peers`; no self drop; `_mentions_bot(msg, state)` checks `mention`/`text_mention` with an early return when there are no entities (cycle-2 Architect) — verified.
- `the_one/connectors/manager.py::ConnectorManager._connect_once` — reads `connector_peers` and passes `paired_peers=` — verified.
- `the_one/connectors/base.py::ConnectorPlugin.connect` — `paired_peers: frozenset[str] = frozenset()` keyword; `InboundEnvelope.peer_username: str | None = None` — verified.
- `the_one/connectors/delivery.py::authorized_agent_for` — `peer_id` branch returns `entries.peer_owner(...)`; channel branch already reads `connectors.type` — verified.
- `the_one/db/schema.py` — `CURRENT_VERSION = 58`, `if version < 58:` guarded block — verified.
- `the_one/db/connector_entries.py::pair_peer` — claim branch `UPDATE ... WHERE ... AND agent_name IS NULL` — verified.
- `scripts/fake_platforms.py` — `inject_discord` builds `author` without `bot`; `inject_telegram` hardcodes `"is_bot": False`; `TELEGRAM_BOT_ID` returned by `getMe` — verified.
- `the_one/tools/connector_lookup.py` defines `find_platform_destination`, and the tool calls `ConnectorDirectoryRepository.search`. The scoping SQL (`scope_sql`, a peer `EXISTS` on `connector_peers` joined to `connectors c`) is in `the_one/db/repositories.py::search` — verified (leg design review).
- `the_one/db/schema.py`: the only `CREATE TABLE IF NOT EXISTS connector_peers` is inside the v58 block. A fresh database gets `is_bot` from v59's ALTER, and `tests/_schema_template.py` uses the real `ensure_schema` — verified (leg design review).
- `tests/test_db_migration.py::TestSchemaV58.test_fresh_database_has_the_tables_keys_and_columns` exact column list; `tests/test_connector_routes.py` (about :265) exact peer-key set — verified (leg design review).
- `scripts/fake_platforms.py`: `getMe` returns `TELEGRAM_BOT_ID` (111), username `FakeBot`; `inject_telegram` emits no `entities`, no `reply_to_message` and no `from.username` — verified (leg design review).

**Design review** (2026-11-29, Developer, Sonnet): approve with changes. All issues incorporated: the lookup filter moved to `repositories.py::search`; the column-list and peer-shape pins; the fake Telegram work; the `pair_peer` outcome; the AC1 command; the forum-topic wording; and the heal flag. Designer's answers: `authorized_agent_for` reads the row once and the connector type only for bots; the fake `getMe` returns 123456. A second review was skipped because the fixes were precise and not structural.
