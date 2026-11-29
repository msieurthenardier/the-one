# Leg: channel-options

**Status**: completed
**Flight**: [Connectors per agent](../flight.md)

## Objective
Let the app list a connector's channels by name: two optional client methods (`list_channels`, `describe_channel`) for Discord and Telegram, a `GET /api/connectors/{id}/channel-options` route with a degradation contract, pasted-id handling on the routes that create channels, and the fake-platforms server extended so all of it runs end to end without real tokens.

## Context
- Implements flight DD13 (all of it, including the Fake platforms paragraph), DD12's `channel-options` route and pasted-id bullet, and DD11's "no network inside a lock" rule for the routes that create channels. Leg 3 builds the add box (DD17) on this route; this leg has no UI.
- Leg 1 (landed, uncommitted in the tree) built the entry tables, `the_one/db/connector_entries.py` (`ConnectorEntryRepository`: `list_channels`, `add_channel`, `apply_agent_changes`, `_upsert_directory`), the stored Discord thread `parent_id`, and the entry routes in `the_one/interfaces/web/connectors_api.py` (`POST /connectors/{id}/channels`, `PUT /agents/{name}/connectors`). Read the leg 1 entry in the flight log for what actually landed (e.g. the agent PUT returns `{connectors, skipped}`).
- The doctor's DD12 rewrite already landed in leg 1; this leg does not change it.
- Optional client methods follow the existing `getattr(client, "history", None)` discovery (README "Protocol"); plugins are leaves and never import `inbound`.
- No HAT; real-platform behavior is the operator's after merge (flight Verification). The fakes are the in-flight end-to-end apparatus.

## Inputs
- Leg 1's working-tree changes (entry tables with `connector_directory.group_name` and `.parent_id`, the entry repository, the entry routes).
- `the_one/connectors/discord/_rest.py::get_guild_channels` (exists, unused), `get_channel`; `the_one/connectors/telegram/_api.py` (no `getChat`); `scripts/fake_platforms.py` (FastAPI; `d_channel` returns a fixed type-0 channel; `inject_discord` always sends `mentions: []`).

## Outputs
- `ChannelOption` (in `the_one/connectors/base.py`, contract-level): `channel_id`, `name`, `group` (server name or `None`), `kind` (`"channel"`, `"thread"` or `"dm"`), `parent_id` (threads).
- Discord: `_rest.py::list_guilds()` (`GET /users/@me/guilds`); `DiscordClient.list_channels()` and `describe_channel(channel_id)`.
- Telegram: `_api.py::get_chat(chat_id)`; `TelegramClient.describe_channel(chat_id)` (no `list_channels`).
- `GET /api/connectors/{id}/channel-options`.
- Pasted-id handling in `POST /api/connectors/{id}/channels` and in the agent PUT's creation of unknown channels.
- `scripts/fake_platforms.py` extensions and their tests.
- Docs: connectors README, `the_one/agents.md`, `docs/connector-setup.md` (with the post-merge Telegram checklist), `tests/behavior/discord-live-round-trip.md` (guild-listing add and thread step, still "Last Run: never (post-merge, operator)").

## Acceptance Criteria
- [x] **AC1 Discord listing.** `DiscordClient.list_channels()` calls `GET /users/@me/guilds` then `get_guild_channels` per guild and returns text (type 0) and announcement (type 5) channels only, each with `group` = the guild name; it upserts each into `connector_directory` (kind channel, name, `group_name`). Pinned against recorded request/response fakes in `tests/test_discord_plugin.py` (types filtered, grouping, directory upsert).
- [x] **AC2 Discord describe.** `DiscordClient.describe_channel(id)` uses `get_channel`: a text/announcement channel → `kind="channel"` with its guild name (from the per-account guild-name cache in `_AccountState`, filled by `list_channels`; `None` if unknown; staleness accepted); a thread type → `kind="thread"` with `parent_id`; a DM type (1, 3) → `kind="dm"`. It populates `channel_type_cache` and the leg 1 parent cache, so a pasted thread then routes correctly inbound, and it upserts the directory for channels and threads (threads with `parent_id`). Pinned in `tests/test_discord_plugin.py`.
- [x] **AC3 Telegram describe.** `_api.py::get_chat(chat_id)` calls Bot API `getChat`; `TelegramClient.describe_channel(chat_id)` returns `kind="dm"` for `type == "private"`, else `kind="channel"` with `name` = the chat title and `group=None`, and upserts the directory for non-private chats. Telegram has no `list_channels`. Pinned in `tests/test_telegram_plugin.py`.
- [x] **AC4 Route.** `GET /api/connectors/{id}/channel-options` returns `{options: [{channel_id, name, group, agent}], source}`: `source="platform"` from `list_channels` when the connector has a live client that has it; otherwise `source="observed"` from the directory's rows for that connector with `kind='channel'` and `parent_id IS NULL` (no peers, no threads). Each option's `agent` is the current owner from `connector_channels` (or `null`); owned channels are included (leg 3 shows their owner chip and, on the Library page, disables options that already have a row). 404 for an unknown connector. Pinned in `tests/test_connector_entry_routes.py` (or a new `tests/test_connector_channel_options.py`).
- [x] **AC5 Degradation.** The route returns `source="observed"` with status 200, never an error, and logs one warning (connector id only) when `list_channels` raises `DiscordRestError` with status 401, 403 or 429, raises `DiscordTransportError`, raises a generic `Exception` (a fake client: the route catches broadly), or exceeds the timeout. One named, monkeypatchable timeout constant (e.g. `CHANNEL_LOOKUP_TIMEOUT_SECONDS = 5`) is shared by both routes and the tests; the timeout case is pinned with a slow fake client (not a real 429, whose retry can sleep up to 10 s). A test shows a `wait_for` cancellation mid-request leaves no rate-limiter lock held (a following call proceeds).
- [x] **AC6 Pasted ids.** Network lookups happen **before** any lock, best-effort under the shared timeout; the in-transaction checks stay authoritative.
  - `POST /api/connectors/{id}/channels`: if the live client has `describe_channel`, call it first. A thread with a `parent_id` → store the parent: call `describe_channel(parent_id)` once more (same budget) for the parent's name and group; if that fails the parent row is stored unnamed. A thread with no `parent_id` → stored as given. A DM → 422, `loc` naming the id, message "That's a direct message, not a channel". Failure, timeout or no live client → stored as given (name unknown). The thread's own name is never written under the parent's id.
  - `PUT /api/agents/{name}/connectors`: a pre-pass between body parsing and `agent_write_lock`: check the agent exists first (404 before any network I/O); for connector ids that exist, collect `(connector_id, channel_id)` pairs with `on: true`; a lock-free read finds which have no `connector_channels` row (best-effort; the transaction re-checks); `describe_channel` runs for those unknowns with a live client, in parallel with a small cap (e.g. 4) and one overall deadline. Then rewrite the body: a thread → its parent's key (merged with any existing entry for the parent in the same body; `take_over` keys and error `loc`s use the parent id); a DM → 422 with `loc` `["body", connector_id, "channels", channel_id]`, all-or-nothing (nothing written). The learned options go to `apply_agent_changes` through a new `learned: dict[(connector_id, channel_id), ChannelOption]` parameter, which writes their names.
  - Pinned for each case. "No network inside a lock" is asserted by a fake `describe_channel` that checks `not the_one.db._write_lock._lock.locked()` and `_write_lock._owner is None` (read through the module attribute at call time — `reset_for_test` replaces `_lock`) and that the agent's name is not in `the_one.agent.service._agent_locks`; plus the converse: `describe_channel` is called exactly once per unknown `on: true` channel and never for known or `on: false` ones.
- [x] **AC7 Fake platforms.** `scripts/fake_platforms.py` gains: `GET /users/@me/guilds`; `GET /guilds/{id}/channels`; a fixed fixture of at least two guilds with named text channels, one announcement channel, one voice channel (to prove filtering) and one thread (type 11 with `parent_id`) answered by `GET /channels/{id}` (unknown ids keep today's answer); Telegram `getChat` for fixture group ids (titles) and private chats; a `mentions` option on `/_control/discord/inject` (a list of user ids, default `[]`); the inject targets the thread by passing the thread id as `channel_id` (a thread message carries the thread's own id; `GET /channels/{thread_id}` answers type 11 with `parent_id`); the `dm_ids` branch of `d_channel` stays. The fixture is fully static (module constants, not per-`create_app` state) and its ids and names are documented in the module docstring (the leg 3 behavior spec cites them). Telegram `-100…` supergroup ids pass through unchanged. `tests/test_fake_platforms.py` pins every addition.
- [x] **AC8 End to end on the fakes (unit level).** In a new `tests/test_connector_channel_options.py`, with the fake-platforms start helper and the real-plugin builders (today `_start()` and `discord_client(...)` in `tests/test_fake_platforms.py`) moved into a shared `tests/_fake_platforms_world.py` (both test files import from it; no cross-test-module imports): the API app via `tests/_api_app.py::shared_app()` with `auth_headers()`, a seeded connector row, and the real client registered so `ConnectorManager.client_for(<id>)` returns it. One test: Discord `list_channels` → `channel-options` (`source="platform"`) → `POST .../channels` of a listed channel → its row and name. One test: Telegram `describe_channel` through a pasted group id to a stored name.
- [x] **AC9 Docs.** The connectors README (Protocol: the two optional methods and `ChannelOption`; a "Channel options" section with the degradation contract), `the_one/agents.md` connector sections, `docs/connector-setup.md` (how channels are added by name; the post-merge Telegram checklist from the flight Verification: add by id via `getChat`, add a seen group by name, a DM to the owning agent, the privacy-mode caveat) and `tests/behavior/discord-live-round-trip.md` (a guild-listing add step and a thread step) are updated.
- [x] **AC10 Gate.** `THE_ONE_TEST_NETNS=1 make test-unit` green (expected skips); `ruff check` and `ruff format --check` clean; module-size ceilings respected (`connectors_api.py` at 524 lines has room; check `tests/test_python_module_size.py` `ALLOWANCE` for `scripts/fake_platforms.py` and `the_one/connectors/discord/plugin.py`, which both grow); the `library` browser lane still green (no UI change expected; run it once).

## Verification Steps
- AC1-AC3: `tests/test_discord_plugin.py`, `tests/test_telegram_plugin.py`.
- AC4-AC6, AC8: the route test file(s).
- AC7: `tests/test_fake_platforms.py`.
- AC9: read-through; `tests/test_gleepglorp_guide.py` if the guide is touched (it should not be).
- AC10: as stated; results in the flight log.

## Implementation Guidance

1. **Contract.** Add `ChannelOption` (frozen dataclass) to `the_one/connectors/base.py`; document the two optional methods next to `history` in the module docstring (not on the Protocol, same as `history`).
2. **Discord.** `_rest.py::list_guilds()` → `GET /users/@me/guilds` through the existing `_request` (rate-limit buckets apply). In `plugin.py`, `DiscordClient.list_channels()` and `describe_channel()`; keep a per-account guild-name cache in the account state (refreshed by `list_channels`, used by `describe_channel`). Directory writes go through the path the plugin already uses (`_upsert_channel_directory`, plugin.py ~:121: the global `get_connection()` plus `ConnectorDirectoryRepository(conn).upsert(...)`, errors swallowed), which works from a route in the same process; only the plugin helper changes, to take a kind and pass `group_name` (`ConnectorDirectoryRepository.upsert` already accepts it). One commit per channel in `list_channels` is acceptable. Types: text 0, announcement 5; threads 10/11/12; DM 1/3.
3. **Telegram.** `_api.py::get_chat(chat_id)` via the existing `_post` / `_handle_response`; `TelegramClient.describe_channel`.
4. **Route and pasted ids.** `channel-options` per AC4/AC5: resolve the live client via `ConnectorManager.client_for(connector_id)`, `getattr(client, "list_channels", None)`, `asyncio.wait_for(..., timeout=<constant>)`, catch broadly (log, fall back). Observed rows via a new `ConnectorEntryRepository` (or directory repository) read. Pasted ids per AC6: one helper (e.g. `async _describe_before_write(connector_id, channel_id) -> ChannelOption | None`) used by both creating routes, called before any lock; pass the result (parent id, name) into the repository write.
5. **Fakes.** Extend `scripts/fake_platforms.py` per AC7, keeping its loopback-only rule; pin in `tests/test_fake_platforms.py`.
6. **End to end.** AC8 tests.
7. **Docs.** AC9.
8. **Gate.** AC10.

## Edge Cases
- **Bot in no guilds**: `list_channels` returns `[]` → `source="platform"`, empty options (not a fallback).
- **A guild whose channel list fails** (403 on one guild): skip that guild, keep the others, log once; only a failure of the guild list itself falls back to observed.
- **Many guilds**: sequential per-guild calls under the client's rate limiter; no concurrency fan-out. The route's overall timeout bounds it; a timeout falls back to observed.
- **Pasted thread whose parent already has a row**: the add is a 409 on the parent (existing-row rule), and the agent PUT treats it as that parent.
- **Pasted id on a connector with no live client** (disabled or disconnected): stored as given.
- **Telegram supergroup ids** (negative, `-100…`): passed through as strings unchanged.

## Files Affected
- `the_one/connectors/base.py`, `discord/_rest.py`, `discord/plugin.py`, `telegram/_api.py`, `telegram/plugin.py`, `README.md`
- `the_one/interfaces/web/connectors_api.py` (or a new sibling module), `the_one/db/connector_entries.py`
- `scripts/fake_platforms.py`
- `the_one/agents.md`, `docs/connector-setup.md`, `tests/behavior/discord-live-round-trip.md`
- Tests: `tests/test_discord_plugin.py`, `tests/test_telegram_plugin.py`, `tests/test_connector_entry_routes.py` (or new `tests/test_connector_channel_options.py`), `tests/test_fake_platforms.py`

## Citation Audit
Checked against the working tree (leg 1 applied, uncommitted) on 2026-11-28:
- `the_one/connectors/discord/_rest.py::get_guild_channels(guild_id)` (:210-211), `_request` - verified
- `scripts/fake_platforms.py::create_app` — `d_channel` returns `{"type": 0, "name": "channel-{id}"}` for non-DM ids (:232-236); `inject_discord` sends `"mentions": []` (:351-374) - verified
- `the_one/connectors/manager.py::ConnectorManager.client_for(connector_id)` (:108) - verified
- `the_one/interfaces/web/connectors_api.py` — 524 lines; `add_connector_channel` (:417), `update_agent_connectors` (:495) - verified
- `the_one/db/connector_entries.py::ConnectorEntryRepository` — `list_channels` (:152), `add_channel` (:248), `apply_agent_changes` (:278), `_upsert_directory` (:212) - verified (leg 1 output; re-check after leg 1's finishing pass lands)
- `the_one/connectors/telegram/_api.py` — `_post`, `_handle_response`; no `getChat` - verified

---

## Post-Completion
Completion steps — status transitions, flight-log update, checking off in the parent flight, and commit — are Flight Control protocol, driven by the execution workflow. Not repeated here.
