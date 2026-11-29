# Leg: add-bot-route

**Status**: completed
**Flight**: [Add bots by id](../flight.md)

## Objective
Add `POST /api/connectors/{connector_id}/peers`. It adds a bot by its numeric id, optionally switched on for an agent. It refuses the connector's own bot, an id already on the list and, on Discord, a person or a missing user, through a best-effort lookup. It writes the row through a new `ConnectorEntryRepository.add_bot`.

## Context
- Flight design decision DD6 is the spec for this leg; DD2 (the bot-row rule that guards a row stored without a lookup) and DD9 (SECURITY-MODEL "Entry writes") apply too. Read `../flight.md` DD6 in full.
- Leg 1 (`bot-admission`) landed the schema-59 `is_bot` column, `PeerEntry.is_bot`, `list_peers`'s `"is_bot"`, the fakes' bot support and a fake Telegram `getMe` id of 123456. Read the leg 1 entry in `../flight-log.md` for what actually landed before starting; its files are uncommitted in the same tree.
- Leg 3 builds the UI on this route; nothing under `the_one/interfaces/web/static/` changes here.
- Pattern to mirror: `connectors_api.py::add_connector_channel` (validation, a lookup before the write transaction, a repository add that returns `False` on an existing row, the row read back from `list_*`).

## Inputs
- Leg 1 landed (uncommitted): `connector_peers.is_bot`, `PeerEntry.is_bot`, `list_peers` with `"is_bot"`.
- `the_one/connectors/channel_lookup.py` with `_hook`, `CHANNEL_LOOKUP_TIMEOUT_SECONDS`.
- `the_one/connectors/discord/_rest.py::DiscordRestError` with `.status`.

## Outputs
- `POST /api/connectors/{connector_id}/peers` in `the_one/interfaces/web/connectors_api.py`.
- `ConnectorEntryRepository.add_bot` in `the_one/db/connector_entries.py`.
- `PeerOption` and the optional `describe_user` client method in `the_one/connectors/base.py`; `UserLookup` and `describe_user` in `channel_lookup.py`.
- Discord: `_rest.py` `get_user(user_id)`, `DiscordClient.describe_user` and the public `own_user_id`.
- The fake Discord `GET /users/{id}` route.
- SECURITY-MODEL "Entry writes" line; the name-rule EXEMPT entry.

## Acceptance Criteria
- [ ] **AC1 Validation.** `POST /api/connectors/{id}/peers` with `{"peer_id": ..., "agent": ...}`:
  - 404 for an unknown connector.
  - 422 on `["peer_id"]` "Enter the bot's numeric id." unless `peer_id` is a string that, trimmed, is 1-20 ASCII digits. A valid id is then canonicalized with `str(int(...))`, which drops leading zeros. All later checks and the stored row use the canonical form.
  - `agent` goes through `_checked_owner`: 422 for unknown, 422 name-rule for reserved, and `null` or absent is allowed.
- [ ] **AC2 Already listed.** When any peer row with that id exists (person or bot), the response is 409 with detail "<name, else @username, else id> is already on this list." This is decided by reading the row **before** any lookup, and `add_bot`'s in-transaction check stays authoritative: a race returns the same 409.
- [ ] **AC3 Own bot.** 422 on `["peer_id"]`, "That's this connector's own bot.":
  - **Telegram:** when the id equals the connector token's prefix before `:`, whether the connector is connected or not.
  - **Discord:** when the live client's `own_user_id` equals the id.
  - A Discord connector with no live client skips the check.
  - The token is never logged or echoed. `_require_connector` (or a sibling helper) returns the decrypted `Connector` it already loads; its 4 existing callers ignore the return value.
  - A token that is not a `str`, or has no `:`, skips the check silently. The prefix is a local variable only. No log line carries the secrets, the token or an exception from reading them.
- [ ] **AC4 Lookup.** Before the write transaction, `channel_lookup.describe_user(connector_id, user_id) -> UserLookup` runs under `CHANNEL_LOOKUP_TIMEOUT_SECONDS`.
  - Its result has `status` `found`, `not_found` or `unknown`, with an optional `PeerOption(name, username, is_bot: bool | None)`.
  - A client hook returning a `PeerOption` is `found`; returning `None` is `not_found`.
  - No manager, no client, no hook, a timeout or any exception is `unknown`. The warning logs the connector id only.
  - Discord: `DiscordClient.describe_user` calls `_rest.get_user` (`GET /users/{id}`, with `max_retries=0`, so a 429 cannot sleep past the budget). A 200 returns `PeerOption(name=global_name or username, username=username, is_bot=bool(user.get("bot")))`. A `DiscordRestError` with status 404 returns `None`. Anything else raises.
  - Telegram implements no hook.
- [ ] **AC5 Outcomes.**
  - `found` with `is_bot` `False`: 422, "That id belongs to a person, not a bot. People pair with a code."
  - `not_found`: 422, "No Discord user has that id. Check it and try again."
  - `unknown`, or `found` with `is_bot` `True` or `None`: `add_bot` writes the row with `is_bot = 1`, and the response is 201 with the row exactly as `list_peers` returns it (`"is_bot": true`). `found` with `is_bot` `None` keeps the looked-up name; one test covers it.
  - The 409 display name and the 201 read-back use `next(..., None)` over `list_peers`. A row deleted in between falls back to the id, never a 500.
  - No platform error text reaches the response or the log. One test makes the lookup raise an exception that contains a sentinel string and asserts the sentinel is absent from the response body and from `caplog`.
  - When `found`, the name and username are stored in the directory, so the response's `name` is set.
- [ ] **AC6 Repository.** `ConnectorEntryRepository.add_bot(connector_id, peer_id, agent_name, *, name=None, username=None) -> bool` runs in one `write_transaction`. It returns `False` and writes nothing when a row exists. Otherwise it inserts `is_bot = 1`, with the owner only while the agent still exists (else `NULL`), and upserts the directory row when `name` is given, as `pair_peer` does.
- [ ] **AC7 Registries and docs.**
  - `tests/test_api_name_rule.py` EXEMPT gains `/api/connectors/{connector_id}/peers` with a reason, and `test_every_route_is_classified` passes.
  - `SECURITY-MODEL.md`'s "Entry writes (DD11)" paragraph lists the route.
  - `channel_lookup.py`'s module docstring and `base.py`'s optional-method comment cover user lookups.
  - `the_one/connectors/README.md` documents the route next to the channel add, and the "Size budget" figure is re-measured.
- [ ] **AC8 Fake.** `scripts/fake_platforms.py` serves Discord `GET /users/{id}`, declared **after** `/users/@me` so `@me` still matches first. `/users/@me/guilds` and `/users/@me/channels` have more path segments, so they do not collide.
  - Two fixed module constants define who is known: `FAKE_OTHER_BOT_ID`, a bot with `username` and `global_name` and `bot: true`, and `FAKE_PERSON_ID`, a person with no `bot` field. Neither equals `BOT_ID`, the connector's own id, which the route refuses before any lookup.
  - Any other id returns a Discord-shaped 404, `{"message": "Unknown User", "code": 10013}`.
  - Check that `tests/test_fake_platforms.py` does not pin the fake's route list. The fakes-backed test drives the route through a connected fake Discord connector for each of found-bot, found-person and not-found.
- [ ] **AC9 Falsification.** Each of these is removed by edit, its test run and seen to fail, then restored by edit, and reported:
  - (a) the 409-before-lookup read (an already-paired person must get 409, not "belongs to a person");
  - (b) the Telegram token-prefix own-bot check, tested with a connector that has **no live client**, so no other path can mask its removal;
  - (c) the person refusal;
  - (d) `add_bot` writing `is_bot = 1`.
- [ ] **AC10 Suite.** `THE_ONE_TEST_NETNS=1 make test-unit` passes with the expected 15 skips, and `ruff check` and `ruff format --check` are clean. No browser lane is needed: no static file changes.

## Verification Steps
- AC1-AC6: a new or extended API test file (alongside `tests/test_connector_routes.py`, which tests the channel add), using the shared app (`tests/_api_app.py::shared_app()`) and credential helpers. The lookup is driven with a fake client registered on the manager, or with the fake platforms for AC8. Run with `.venv/bin/python -m pytest <file> -x --timeout 60`.
- AC4: unit tests for `channel_lookup.describe_user` with a hook that returns, returns `None`, raises and sleeps past a patched timeout.
- AC7: `tests/test_api_name_rule.py`; read the doc diffs.
- AC8: `tests/test_fake_platforms.py` plus the fakes-backed route test.
- AC9: the Developer's report lists (a)-(d), each with "falsified: yes".
- AC10: the commands above.

## Implementation Guidance

1. **Read the leg 1 flight-log entry** and `git diff` for `the_one/db/connector_entries.py` and `the_one/connectors/base.py` to see what leg 1 left. Re-check this leg's citations against them.

2. **`base.py`.** Add `@dataclass(frozen=True, slots=True) class PeerOption: name: str | None; username: str | None; is_bot: bool | None`. Next to `list_channels` / `describe_channel`, document the optional `describe_user(user_id) -> PeerOption | None` (`None` means the platform says no such user; raise on any other failure) and the optional `own_user_id: str | None` attribute.

3. **Discord.**
   - `_rest.py`: `async def get_user(self, user_id: str) -> dict[str, Any]` → `self._request("GET", f"/users/{user_id}")`.
   - `discord/plugin.py`'s client:
     - `describe_user` catches `DiscordRestError` with `status == 404` and returns `None`; it re-raises everything else.
     - `own_user_id` is a read-only property returning the account state's `bot_user_id`.

4. **`channel_lookup.py`.** Add `UserLookup` (a small frozen dataclass or NamedTuple: `status: Literal["found", "not_found", "unknown"]`, `option: PeerOption | None`) and `async def describe_user(connector_id, user_id) -> UserLookup`, using `_hook(connector_id, "describe_user")` and the module timeout. It never raises. Add a sibling `own_user_id(connector_id) -> str | None` reading the live client's attribute through the same manager path (`getattr(client, "own_user_id", None)`). Update the module docstring.

5. **Repository.** `add_bot` as AC6, mirroring `pair_peer`'s owner check (`_agent_exists`) and `_upsert_directory`.

6. **Route** (`connectors_api.py`), in this order:
   1. `_require_connector`, extended to return the `Connector`, or a new `_load_connector` (existing callers ignore the return value);
   2. read the JSON body; validate `peer_id` (trim, `str.isdigit()` plus ASCII plus 1-20 characters) and `agent` (`_checked_owner(data.get("agent"), ["agent"])`);
   3. read the existing peer (`entries.peer(...)`) → 409 with the display name from `list_peers`' row (name, else `@username`, else id);
   4. own-bot check: Telegram reads `connector.secrets.get("token")`, splits on the first `:` and compares the prefix (never log it); Discord reads `channel_lookup.own_user_id(connector_id)`;
   5. `lookup = await channel_lookup.describe_user(connector_id, peer_id)`; map the outcomes per AC5;
   6. `add_bot(...)`; `False` → 409, the same message;
   7. return the `list_peers` row with status 201.

   Keep `connectors_api.py` (588 lines) under the 800-line module rule. If the route body is long, a small private helper in the same file is fine.

7. **Registries and docs** per AC7.

8. **Fake** per AC8, and the fakes-backed route test.

9. **Leg end.** Falsification (AC9), the unit tier, ruff. Update the flight log and set this leg `landed`.

## Edge Cases
- **`peer_id` as a JSON number**: refused with the same 422, since the API takes ids as strings, as `channel_id` does.
- **Leading or trailing spaces**: trimmed before validation and storage.
- **A Telegram token with no `:`** (a malformed token): the own-bot check is skipped; nothing is logged.
- **The lookup succeeds, but the agent is deleted before the write**: `add_bot` stores the row with no owner, as `pair_peer` does.
- **A Discord user with `global_name` null**: the name falls back to `username`.
- **Discord 429 or 5xx on the lookup**: `DiscordRestError` with another status raises inside the hook, which gives `unknown`, so the id is stored as given.
- **The stub connector type** (dev seam): no hook, so `unknown`; stores the row. Tests of the route on the stub use numeric ids.
- **Leading zeros**: `"0123456"` is canonicalized to `"123456"`, so the own-bot and 409 checks see the real id.
- **Telegram never looks up**: with no hook, `describe_user` returns `unknown` without a platform call.
- **The `not_found` message names Discord.** Only Discord implements the hook today; a platform that adds one later words its own message.

## Files Affected
- `the_one/interfaces/web/connectors_api.py` — the route; `_require_connector` returns the connector
- `the_one/db/connector_entries.py` — `add_bot`
- `the_one/connectors/base.py` — `PeerOption`, the optional-hook docs
- `the_one/connectors/channel_lookup.py` — `UserLookup`, `describe_user`, `own_user_id`
- `the_one/connectors/discord/_rest.py`, `the_one/connectors/discord/plugin.py` — `get_user`, `describe_user`, `own_user_id`
- `scripts/fake_platforms.py` — `GET /users/{id}`
- tests: a new route test file, `channel_lookup.describe_user` tests (in an existing channel-lookup test file if there is one, else a new file), `test_api_name_rule.py`, `test_fake_platforms.py`
- docs: `SECURITY-MODEL.md`, `the_one/connectors/README.md`

## Citation Audit
- `the_one/interfaces/web/connectors_api.py::add_connector_channel` — validation shape (`HTTPException(422, detail=[{"type": "value_error", "loc": [...], "msg": ...}])`), `_checked_owner(data.get("agent"), ["agent"])`, lookup before the write, `False` → 409, row read back from `list_channels` — verified 2026-11-29.
- `connectors_api.py::_require_connector` — loads the connector through `_api._connector_repo()` and discards it — verified.
- `connectors_api.py::_checked_owner(value, loc)` — `None` passes; non-string, reserved and unknown are 422 — verified.
- `the_one/connectors/channel_lookup.py::_hook(connector_id, name)` — `get_manager().client_for(connector_id)`, then `getattr` — verified. `CHANNEL_LOOKUP_TIMEOUT_SECONDS = 5.0`, read at call time — verified.
- `the_one/connectors/discord/_rest.py::DiscordRestError(message, *, status)`; `_request` raises it with `status=resp.status_code` for 4xx and 5xx — verified.
- `tests/test_api_name_rule.py` — `EXEMPT` dict (non-empty reasons required) and `test_every_route_is_classified` — verified.
- `scripts/fake_platforms.py` — `@app.get(f"{discord}/users/@me")` exists; no `/users/{id}` — verified.
- Leg 1 edits `connector_entries.py` and `base.py` in the same tree. Re-checked after leg 1 landed (leg design review, 2026-11-29):
  - `PeerEntry(peer_id, agent_name, is_bot)` exists, and `peer()` carries no name, so the 409 name comes from `list_peers`.
  - `list_peers` returns `is_bot`; `_agent_exists`, `_upsert_directory` and `pair_peer` are present.
  - `ConnectorRepository.get` decrypts the secrets, and the token key is `token`.
  - `manager.client_for` returns the plugin's `DiscordClient`, whose `_state.bot_user_id` the gateway writes.
  - All verified.

**Design review** (2026-11-29, Developer, Sonnet): approve with changes. All incorporated:
- the fake's fixed bot and person ids;
- `is_bot` `None` handling;
- id canonicalization;
- token guards and logging;
- the `next(..., None)` fallback;
- the no-live-client falsification and the sentinel test;
- `max_retries=0`.

Designer's answers:
- An `unknown` Discord lookup stores the id with no name, and leg 3's row shows the id in mono.
- The Discord-specific `not_found` message stays.

A second review was skipped: the fixes are precise and not structural.
