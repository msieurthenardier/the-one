# Sortie: Add bots by id

**Status**: completed

## Charter

### Outcome
The operator adds another bot (Discord or Telegram) to a connector by its id and switches it on for an agent, which then answers it like a paired person; a reply cap stops two agents from answering each other forever.

### Why Now
v1.2.0 (sortie 23) removed the allowlist, and a bot cannot send a pairing code, so a new bot cannot be added at all (sortie 23 DD18 (e), accepted; debrief Recommendation 4). Both the operator's own agents talking to each other and outside bots depend on it, and so does the post-merge real-Discord check, whose driver bot is today inserted with SQL (`tests/behavior/discord-live-round-trip.md` Preconditions). Planned as the v1.2.1 patch (operator, 2026-11-29).

### Success Criteria
- [x] On a connector's Library page, **Paired people** has an "Add a bot by id" action; the added bot appears in the list (its id until the name is known) and can be switched on for an agent from that agent's **Tools → Connectors**, with no connector restart needed.
- [x] An added bot's messages reach the agent it is switched on for, on both Discord and Telegram: in a channel that agent has switched on, and in a direct message where the platform allows it. A bot that has not been added is still dropped. *(Met on the fake platforms; the real Discord and Telegram check is an operator step after release, per the debrief.)*
- [x] In one chat, an agent stops answering bots after a set number of bot messages in a row with no person in between; the next message from a person, or 10 minutes after the last bot message it answered there, resets the count, and the server log records each stop. *(The 10-minute reset was added at design review, operator ruling 2026-11-29.)*
- [x] Released as v1.2.1. *(Release PR #411; tag `v1.2.1` on `f9911dcd`, release run 46316682971.)*

### Constraints
- The pairing code stays for people. A bot gets in only when the operator adds it.
- Verification uses the existing fake Discord and Telegram platforms. A real-bot check is a post-merge operator step (it needs tokens; ATC never handles secrets).
- A patch release: avoid a schema change if possible; if one is needed, it is a recorded design decision (it is: DD2, operator-approved 2026-11-29).
- A change to a tool description is platform prompt text and needs an eval run the operator approves. This flight changes none (DD8).

### Approved mockup
Operator-approved mockup, version 1 (2026-11-29): https://claude.ai/artifact/JAfn9MJUtoeisz8PfJXBXW (private to the operator). The operator approved it with its three open points settled as proposed: a fixed cap of 5, bots stricter than people in channels, and the schema 58 → 59 column. It is a layout and copy reference drawn in the app's tokens; the build uses the existing `App.ui` factories.

**Version 2 (same URL) is the approved reference** (operator, 2026-11-29). It folds in the superseded text below; its layout is unchanged from version 1. Version 3 (same URL) adds only the two copy changes from design review cycle 2 listed last below.

Superseded mockup text (design review, operator rulings 2026-11-29):
- The Telegram card's "If a person's id is entered here by mistake, their messages are still ignored" becomes: such a person cannot message the agent directly or pair through that row; in a channel they are treated like anyone else (DD2).
- The reply cap section also resets after 10 quiet minutes (DD5).
- The Telegram setup card's "an admin there **or** has privacy mode turned off" becomes **and** (DD7).
- Cycle 2: the routing table's "A direct message only on Telegram" for sends to a bot is unverified (DD8), and on Discord a DM send to a bot row is refused.
- Cycle 2: the platform cards state what two of the operator's own agents need in one place (DD7).

---

## Pre-Flight

### Objective
Let a bot into a connector by operator action only. A peer row gains an `is_bot` flag; the Library **Paired people** list gets an **Add a bot** box that looks the id up where the platform can; bot admission moves out of the platform plugins into `dispatch_inbound`, which reads the database per message (so an add or remove takes effect at once); a bot is answered only by the agent it is switched on for; Telegram counts a reply to the bot and `/command@bot` as a mention; and an in-memory cap stops an agent answering bots after 5 in a row in one chat until a person speaks there or 10 minutes pass.

### Open Questions
- [x] Which bots? → both the operator's own agents' bots and outside bots, same rules (operator, 2026-11-29)
- [x] Where are bots added? → the Library **Paired people** list (operator, 2026-11-29; DD6)
- [x] Reply cap in scope? → yes (operator, 2026-11-29; DD5)
- [x] Cap value → fixed 5, no setting (operator, 2026-11-29)
- [x] In a channel, who answers a bot? → only the agent the bot is switched on for, which must also own the channel; stricter than people (operator, 2026-11-29; DD3)
- [x] Record bot-ness in the database? → yes, `connector_peers.is_bot`, schema 59 (operator, 2026-11-29; DD2)
- [x] HAT? → none. The operator tests the installed v1.2.1 after release (operator preference, 2026-11-29: "way easier to test with my installed version"); the real-platform checks stay a post-merge operator step.
- [x] The cap in a chat where no person speaks (a bot-to-bot DM, an alerts channel)? → it also resets after 10 quiet minutes (operator, 2026-11-29, design review cycle 1; DD5)
- [x] A person whose id was entered in **Add a bot**? → treated like anyone: no DM, no pairing through that row, answered in an owned channel like any person; the fix is trash, then pair (operator, 2026-11-29; DD2)
- [x] Telegram replies to the bot and `/command@bot` as mentions? → yes, in this sortie, for people and bots (operator, 2026-11-29; DD4)
- [x] Does the lookup write the directory? → no, only `add_bot` writes (Flight Director, design review cycle 1; DD6)
- [x] Idle reset: from the last *answered* bot message, or from any bot message? → the last answered one (Flight Director, cycle 2): a loop that has gone quiet stays quiet, and an alerts bot gets 5 answers per 10 minutes (DD5)
- [x] Two of the operator's own agents in one place → document the setup (Always listen; on Telegram also admin and privacy off on both bots); no threaded replies (operator, 2026-11-29; DD7)
- [x] Leg 1 too large? → split; three legs, stays a sortie (operator, 2026-11-29)
- [x] Mockup version 2 → approved (operator, 2026-11-29)
- [x] Discord DM sends to a bot row → refused (Flight Director, cycle 2; DD8)
- [x] A Discord reply to our bot as a mention → yes, for parity with DD4's Telegram ruling (Flight Director, cycle 2; DD4)

### Design Decisions

**DD1. Bot admission moves from the plugins into `dispatch_inbound`.** Today each plugin drops a bot-authored message unless its author id is in a `paired_peers` snapshot read once at connect (`discord/plugin.py::_translate_message_create`, `telegram/plugin.py::_translate_message`, `manager.py::ConnectorManager._connect_once`). After this flight:
- `InboundEnvelope` (`connectors/base.py`) gains `is_bot: bool = False`, an additive defaulted field like `peer_username`. Discord fills it from `author.bot` (absent means `False`), Telegram from `from.is_bot`; the stub test seam passes an optional body field.
- The plugins stop filtering foreign bots. Discord keeps its unconditional self/webhook drop (`author_id == state.bot_user_id or d.get("webhook_id")`). **Telegram gains an explicit self drop** (`frm_id == state.bot_id`): today none exists; the bot filter covered it by accident.
- The `paired_peers` keyword is removed from `ConnectorPlugin.connect` (`base.py`), the three plugins (`discord/plugin.py`, `telegram/plugin.py`, `stub.py`), both `_AccountState.paired_peers` fields, and the manager's `connector_peers` read in `_connect_once` (pattern `removing-dead-code`). Nothing else uses it (design review cycle 1).
- Tests to invert or rename in leg 1: `tests/test_discord_plugin.py` cases (a) and (b) (they build `_AccountState(paired_peers=...)`), (c) and (d) (a foreign bot is now translated with `is_bot=True`), the docstring at the top of the bot cases, the empty-`paired_peers` case and `test_connect_threads_paired_peers_into_account_state`; `tests/test_telegram_plugin.py`'s bot case. Add a Telegram self-drop test.
- Docstrings: the Discord plugin module docstring (the DD-4 amendment) and `_resolve_channel_type`'s docstring, which assumes the old drop.
- Rationale: the database becomes the only source of truth, read per message, so there is no cache to keep fresh and an add or remove takes effect on the next message (criterion 1's "no restart"). It also puts every admission rule in one function.
- Trade-off: a foreign bot's message in any channel the bot can read now reaches `dispatch_inbound` (one indexed peer lookup) and writes one squawk-0459 log line. On Discord, a channel seen only through bot traffic now costs one `GET /channels/{id}` on a cache miss in `_resolve_channel_type`, and Telegram's `_upsert_channel_directory` runs for bot-only groups. Both are deliberately not admission-gated (sortie 23 cycle-2 DD-4), so neither is a hole.
- Dispatch is serial per connector: the Discord read loop awaits `on_dispatch` inline (`discord/_gateway.py`), and the Telegram poll loop awaits `on_inbound`. DD5 relies on this.

**DD2. Schema 59: `connector_peers.is_bot`.** `ALTER TABLE connector_peers ADD COLUMN is_bot INTEGER NOT NULL DEFAULT 0`, under `if version < 59:` in `the_one/db/schema.py` (`CURRENT_VERSION` 58 → 59), following the v58 block's table-exists and column-exists guards. Existing rows become people (`0`).
- `schema.py` sits at its `ALLOWANCE` ceiling (3760/3760), so leg 1 raises the ceiling in `tests/test_python_module_size.py` with a reason. Leg 1 also bumps the `== 58` version pins: about 33 in `tests/test_db_migration.py` and one in `tests/test_gleepglorp_fill_store.py`. It adds `TestSchemaV59`.
- **A bot row is for bots, where the row is the admission key: DMs and pairing.** The check runs in `dispatch_inbound` right after the peer row is read, **before** the DM pairing branch.
  - A person (`is_bot=False`) DMs from an id with a bot row: dropped with outcome `dropped: not a bot`. The pairing code is not consumed and `pair_peer` never runs, so the row cannot be claimed.
  - In a channel, the bot row plays no part for a person: they are admitted by the channel's owner like any person, as in sortie 23 DD4.
  - Recovery after a mistaken add: trash the row in Library, then pair the person.
  - Together these mean **Add a bot** never lets a person in without pairing, even on Telegram, where the id cannot be checked when added (Constraint 1).
  - Outbound: a mistaken bot row switched on for an agent would otherwise let that agent DM the unpaired person. DD8 refuses DM sends to bot rows on Discord, where bots cannot DM bots anyway. On Telegram the residual is accepted and recorded in SECURITY-MODEL: Telegram only delivers a bot's DM to a person who has started that bot, and the person still cannot reply through the row.
  - The bot-row rule covers the bot side too: a bot whose row has no owner (or a healed v58 row with none) that DMs the live pairing code gets `dropped: no owner`, and the code is not consumed. Today's no-owner branch calls `consume_pairing_code` unconditionally, so the `is_bot` check must come first.
  - `pair_peer`'s claim branch gains `AND is_bot = 0`. That closes a harmless race: a person is mid-pairing while the operator adds the same id as an unowned bot.
  - `PeerEntry` and `ConnectorEntryRepository.peer()` select `is_bot`.
- **A person row that turns out to be a bot is marked.** A message with `is_bot=True` from a row with `is_bot=0` (a bot carried over by the v58 upgrade, such as the live check's driver bot) calls a new `ConnectorEntryRepository.mark_bot(connector_id, peer_id)`. It runs `UPDATE connector_peers SET is_bot = 1 WHERE connector_id = ? AND peer_id = ? AND is_bot = 0` inside `write_transaction`, so it is idempotent. The message then follows the bot rules, using the healed value. A platform id never changes between person and bot, so this cannot admit anyone new.
  - Behavior change: in v1.2.0 a v58-migrated bot was answered by any channel's owner; after this flight only its own owner answers it (DD3). The v1.2.1 notes say so.
- **The peer directory upsert** runs only when the envelope matches the row after any heal: a person on a person row, or a bot on a bot row. A person on a mistaken bot row records nothing, keeping the rule that an unadmitted sender can cause nothing but a pairing.
- Rationale: the flag is the rule's input and the UI's chip; nothing else stores it (the directory is a name cache).
- Trade-off: a schema change in a patch release (operator-approved). Downgrading to v1.2.0 after upgrading is not supported, as for every schema bump.

**DD3. Routing for a bot's message.** In `dispatch_inbound`, when `envelope.is_bot`:
- **No peer row**: dropped with outcome `dropped: unknown bot`. The pairing-code check never runs for a bot, so a bot can never pair.
- **Direct message** (Telegram only in practice; Discord bots cannot DM bots): routes to the row's owner, as for a person. No owner is `dropped: no owner`.
- **Channel message**: admitted only when the channel row has an owner **and** the bot row's owner is that same agent. Otherwise `dropped: bot not on for this channel's agent`. A person in an owned channel is still answered whether or not paired (unchanged); only bots need the switch.
- `/new` from a bot is ordinary text and is not intercepted. Only a person can reset a chat.
- `should_reply` is unchanged (a mention, or the channel's Always listen), with DD4's wider Telegram mention.
- Log outcomes for bot envelopes carry a marker: `routed to <agent> (bot)`, `not mentioned (no reply) (bot)`.
- Rationale: an outside bot posting in a busy channel must not wake an agent unless the operator chose it for that agent. One owner per peer per connector (sortie 23 DD1) keeps this a single comparison.

**DD4. Telegram: a reply to the bot and `/command@bot` count as mentions.** `telegram/plugin.py::_mentions_bot` today checks `mention` and `text_mention` entities only. It also returns true when:
- `reply_to_message.from.id` equals `state.bot_id`, or
- a `bot_command` entity's text ends in `@<bot username>`, compared case-insensitively.

This applies to people and bots. For bots it is required: in a Telegram group a bot without admin rights and privacy off receives another bot's message only when it is such a reply or command (https://core.telegram.org/api/bots/bot-to-bot). Without this change, a bot is never answered in a group unless Always listen is on. For people it is a small improvement: replying to the bot's message gets an answer without an @-mention.
- **Implementation traps.**
  - The reply check comes before the `if not entities: return False` early return, because a plain reply has no entities.
  - In a forum supergroup every topic message carries `reply_to_message`, pointing at the topic's creation message. A reply target with `forum_topic_created` (or `message_id == message_thread_id`) is not a mention. Otherwise a topic our bot created would count as one long mention.
  - The bot's username is `state.bot_username`, set from `getMe` before the poll loop.
- **Discord parity.** `discord/plugin.py`'s mention check also counts `referenced_message.author.id == state.bot_user_id`. For a bot posting through the API, `allowed_mentions.replied_user` defaults to false, so a bot's reply does not put our id in `mentions`. For people this changes nothing visible: the official client pings the author on reply by default.
- **Limit.** Our own outbound never threads or pings anyone. So two of the operator's own agents in one group do not hear each other through this rule. They rely on Always listen, plus admin rights and privacy off on Telegram (DD7, operator ruling).

**DD5. The bot reply cap.** A new module `the_one/connectors/bot_replies.py` (keeps `inbound.py`, 487 lines, small) defines `BOT_REPLY_CAP = 5`, `BOT_REPLY_IDLE_RESET_SECONDS = 600` and a `BotReplyCap` class with an injectable clock. `ConnectorManager` holds one instance, as it holds the pairing store, and `dispatch_inbound` reaches it through `manager`. Tests get isolation and a fake clock without a module-global dict under xdist. The instance keeps an in-memory dict. The key is the chat key, `(connector_id, channel_id, thread_id)`, the same key as the session: a Discord thread is (parent, thread) and a Telegram topic is (chat, `message_thread_id`). The value is `(count, last_counted_at)`, with time from `time.monotonic()`.
- **Counting.** After `should_reply` passes for a bot envelope:
  - If the last counted message is older than 10 minutes, the count is treated as 0.
  - If the count is 5, the message is dropped with outcome `dropped: bot reply cap (5)`. The agent stays silent and posts nothing.
  - Otherwise the count goes up by one and `last_counted_at` is set **before** the turn starts. The check and the increment are one synchronous call, which makes them atomic under asyncio. The stub seam dispatches concurrently, and this still holds there.
  - Only counted (answered) messages move `last_counted_at`. A message dropped by the cap does not refresh it. So a loop that has gone quiet stays quiet, and a bot that posts every minute gets 5 answers per 10 minutes.
- **Resetting.** Any admitted person envelope in that chat resets the count to 0. That is after owner resolution and before `/new` and `should_reply`, so an unmentioned person in a channel with Always listen off still resets it.
- **Scope.** The count is per chat, whichever bot sent the message. It is not persisted: it starts at 0 after a restart. A deleted connector's keys are never read again. Growth is one small entry per chat a bot was answered in, so there is no pruning.
- Messages an agent sends first (the send tool, routines) are not inbound and do not count.
- Rationale: it ends any bot-to-bot loop within 5 replies per agent, needs no schema and no UI, and still serves bot-only chats such as alerts and bot-to-bot DMs. Telegram's guidance asks for depth limits and timeouts (https://core.telegram.org/api/bots/bot-to-bot).
- Trade-off: a restart re-allows 5 replies, and so does a bot that posts again more than 10 minutes after the last answer. Accepted.

**DD6. Adding a bot: route and lookup.** `POST /api/connectors/{connector_id}/peers` with `{"peer_id": "<id>", "agent": "<name>"|null}`, mirroring `add_connector_channel` (`interfaces/web/connectors_api.py`).
- **Validation.**
  - 404 for an unknown connector (`_require_connector`).
  - `agent` goes through `_checked_owner`: an unknown agent is a 422, a reserved name the name-rule 422.
  - `peer_id` is trimmed and must be 1-20 digits, else a 422 on `["peer_id"]`: "Enter the bot's numeric id."
  - 409 when a peer row with that id already exists, person or bot: "<name or id> is already on this list." It is checked by reading the row **before** the lookup, so an already-paired person gets the 409, not "belongs to a person". The in-transaction check in `add_bot` stays authoritative.
- **Own bot.** Before any lookup, the route refuses the connector's own bot id with a 422: "That's this connector's own bot."
  - `_require_connector` returns the decrypted `Connector` it already loads through `_api._connector_repo()`. Decryption stays in-process, as on every GET and in the doctor. The token never goes into a log line or an error message.
  - **Telegram** always uses the token's prefix before `:`, online or offline. `state.bot_id` does not survive a restart.
  - **Discord** uses the live client's new public `own_user_id` attribute (the gateway's `bot_user_id`), found through `channel_lookup._hook`, never through a private `_state`. A Discord connector that is down skips the check, and the plugin's self drop still covers that bot.
- **Lookup, best effort, before the write transaction.** `channel_lookup.py` gains `describe_user(connector_id, user_id) -> UserLookup`, reusing its `_hook` and `CHANNEL_LOOKUP_TIMEOUT_SECONDS`. Its module docstring and the optional-method comment in `base.py` widen from "channel lookups".
  - The optional client method is `ConnectorClient.describe_user(user_id) -> PeerOption | None`. `None` means the platform said the user does not exist; any other failure raises.
  - `PeerOption` (new, `base.py`) has `name`, `username` and `is_bot: bool | None`.
  - `channel_lookup.describe_user` maps the client's answer to `UserLookup(status, option)`: a `PeerOption` is `found`; `None` is `not_found`; no live client, no hook, a timeout or any exception is `unknown`.
  - Discord implements the hook with a new `_rest.py` call, `GET /users/{id}`: a 200 returns `PeerOption(is_bot=bool(user.get("bot")))` (a missing field means a person); a 404 returns `None`.
  - Telegram does not implement the hook, because the Bot API has no user lookup, so its result is always `unknown`.
- **Outcomes.**
  - `found` with `is_bot` False: 422, "That id belongs to a person, not a bot. People pair with a code."
  - `not_found`: 422, "No Discord user has that id. Check it and try again."
  - `unknown`: the id is stored as given. DD2's rule still guards the row.
- **Write.** A new `ConnectorEntryRepository.add_bot(connector_id, peer_id, agent_name, *, name, username) -> bool`, in one transaction:
  - the `connector_peers` row with `is_bot = 1`;
  - the owner applied only while the agent still exists;
  - the directory row when a name is known, as `pair_peer` does.

  The lookup itself writes nothing; only `add_bot` does.
- **Response.** 201 with the row as `list_peers` returns it. `list_peers`, and so `GET /api/connectors` and `GET /api/connectors/{id}`, gain `"is_bot": bool` on every peer.
- **Name rule.** The route gets an EXEMPT entry in `tests/test_api_name_rule.py` (it sets no name).
- **Unchanged.** Switching on, Take over and the Library trash use the existing routes and `apply_agent_changes`. The pairing-code route and its consumption are unchanged.

**DD7. UI, per the approved mockup.**
- **Library, Paired people** (`areas/studio/connector-entries.js`): an **Add a bot** box under the list, built from `App.ui` factories.
  - It has a hint, an id input, a **Switch on for** select, an **Add bot** button and a status line.
  - The hint for Discord: turn on Developer Mode, then Copy User ID. For Telegram: the number before the colon in your own bot's token, or ask the bot's owner.
  - The select uses the same agent list and "No agent yet" default as **Pair with**.
  - Like the channel paste box, the box never marks the editor dirty.
  - On success the status reads "Added <name> (@<username>), on for <agent>.", following the mockup, with the parts that aren't known left out. The list re-renders through the existing apply-at-once path: one GET, then only the list hosts.
  - The 422 and 409 messages show in the status line verbatim from the API.
  - Bot rows carry a **Bot** chip beside the owner chip. The trash confirm reads "Remove <name>" for a bot ("Unpair" stays for people). A bot with no owner shows the warning chip "No agent, ignored".
  - The list's empty-state text adds the bot route.
- **Agent, Tools → Connectors** (`areas/studio/agent-connectors.js`): bot peer rows carry the **Bot** chip.
  - When on, the description reads "answered in <agent>'s channels" on Discord and "answered in <agent>'s channels and direct messages" on Telegram. When off, it reads "no agent yet".
  - Switch, Take over and the master switch are unchanged.
- **Telegram setup copy.** The connector editor's Telegram setup copy and `docs/connector-setup.md` say:
  - hearing other bots needs **Bot-to-Bot Communication Mode** turned on in @BotFather;
  - in a group, without a reply to the bot or a `/command@bot`, the bot hears another bot only if it is an admin there **and** has privacy mode off;
  - bot-to-bot direct messages need the mode on both bots;
  - **two of your own agents in one place** need the place's Always listen on (channels added in Library start with it on). On Telegram, both bots also need to be admins there with privacy mode off. The Discord setup copy and the mockup's platform cards say the Discord half.
- **Registries.** New test ids are registered in `docs/ui-testid-registry.md`. No new control factory is needed; if one is, it gets a `docs/ui-control-inventory.md` row.

**DD8. Outbound is unchanged.** Send, history and lookup stay authorized by the agent's own switched-on peers and channels (sortie 23 DD7).
- A send to a bot works where the platform allows it: in a channel.
- On Telegram, a DM to a bot is unverified. The Bot API 10.0 changelog says bots message each other "via username", and the app sends DMs by numeric `chat_id`. It goes on the post-merge checklist.
- On Discord, `delivery.authorized_agent_for` refuses a DM target (`PeerTarget`) whose row has `is_bot = 1`, with the existing not-authorized result. Discord bots cannot DM bots, so nothing is lost. It also stops a mistaken bot row from letting an agent DM an unpaired person. `find_platform_destination` leaves Discord bot rows out of DM destinations.
- No tool description or schema changes, so no eval run (Constraint 4). The connector tool descriptions say "person"; that wording gap is accepted.

**DD9. Docs, guide and the live check.**
- `the_one/connectors/README.md`:
  - replace the DD-4 "paired bot peer" amendment and the passages at about :165-166 and :409-411 with DD1-DD5 here;
  - the README's "Size budget" is **4,500 Python lines** for `the_one/connectors/` plus `the_one/tools/connector_*.py` (`wc -l`; 4,119 today). Leg 1's code (about +150-250 lines) fits. Each leg that adds lines there re-measures with the README's command and updates its "Figure at the time of writing" line.
- `SECURITY-MODEL.md` "Connector Channel Contract" covers:
  - bots get in by operator action only;
  - a bot row is for bots in DMs and pairing;
  - no bot can pair;
  - the Discord DM refusal and the accepted Telegram residual (DD2, DD8);
  - the cap.

  Its "Entry writes (DD11)" paragraph adds `POST /api/connectors/{id}/peers`.
- `docs/connector-setup.md`:
  - rewrite the Discord "Known limitation" paragraph, the v58 note ("a new bot cannot be paired") and :83 ("Telegram bots cannot see other bots' messages");
  - add the Telegram mode step.
- `the_one/agents.md` (about :1138, "new bots cannot be paired") and `tests/behavior/discord-markdown-links.md` (about :29).
- GleepGlorp:
  - `gleepglorp/view_library.py` keeps its `peer_count` key and counts people only (`WHERE is_bot = 0`; today `:123` counts every row). No new key, so the view registries stay as they are: `view_core.py` ALLOWED and its provenance paths, `tests/test_gleepglorp_views_provenance.py` REVIEWED_ALLOWED, and `tests/test_gleepglorp_views.py`;
  - the app guide mentions **Add a bot** and the Bot chip.
  - `guide/connectors.md` (596/600 words) and `guide/agent-tools.md` (593/600) are at the word cap that `tests/test_gleepglorp_guide.py` enforces, so leg 2 trims existing text to make room. No new guide topic: `get_app_guide`'s description lists the topic ids, which is platform prompt text.
- `tests/behavior/discord-live-round-trip.md` Preconditions: the driver bot is added with **Add a bot** (or the new route), not a SQL insert.

**DD10. Verification apparatus.**
- **Unit and API tests** carry DD1-DD6.
- **The fakes move into leg 1**, so the high-risk leg tests the whole path from gateway through plugin and dispatch to the cap with a real `author.bot` or `from.is_bot` (design review cycle 1). The fake platforms world (`tests/_fake_platforms_world.py`, `scripts/fake_platforms.py`) gains:
  - a second bot user;
  - a Discord `GET /users/{id}` route, declared after `/users/@me`, answering for a bot id, a person id and a missing id;
  - bot authors on both injects: Discord `author.bot`, and Telegram `is_bot`, which is hardcoded `False` today;
  - a Telegram reply-to-bot and a `/command@bot` message, and a Discord message with `referenced_message` pointing at our bot;
  - **a consistent Telegram identity**: the fake `getMe` id (`TELEGRAM_BOT_ID = 111`, `scripts/fake_platforms.py`) and the tokens' prefix (`123456:` in `tests/_fake_platforms_world.py` and the behavior spec) disagree today. That would make the own-bot check refuse different ids online and offline. Leg 1 makes them agree.

  Tests use numeric ids: the stub's `peer-1` ids cannot exercise **Add a bot**.
- **Browser lanes:** the lane is `connectors` (globs `test_flow_connectors_*.py`).
- **Behavior spec:** the existing `tests/behavior/connectors-per-agent-fake-platforms.md` gains steps in leg 2:
  - add a bot by id on each platform;
  - the bot's channel message routed to its agent;
  - an unlisted bot ignored;
  - a bot answered only by its own agent;
  - the cap stopping at 5, then resetting after a person's message.

  The bot steps use channels with Always listen on, the configuration DD7 documents for agent-to-agent setups.

  Acting is through the fakes' inject route. Observing is through the transcript in `GET /api/chat/sessions/{id}`, the fakes' sent-message log and the server log line. It runs once in leg 2. The 10-minute idle reset is covered by unit tests with an injected clock, not by the spec.

**DD11. Release.** v1.2.1 is cut after the debrief, as a separate release PR like #408: `docs/releases/v1.2.1.md` and `__version__` in `the_one/__init__.py`, then a tag push as its own command after a head check.
- The notes call out:
  - schema 58 → 59;
  - the Telegram BotFather step;
  - the wider Telegram mention (DD4);
  - that a v58-carried bot is now answered only by its own agent (DD2).
- Nothing in the v1.2.0 notes becomes false: their "in this version" wording is scoped.
- Criterion 4 is met at release, not at landing.

### Prerequisites
- [x] Sortie 23 landed and released (v1.2.0, 2026-11-29); squawk 0459's log line is on main (#409).
- [x] No open sortie or active mission overlaps (checked 2026-11-29).
- [x] Fake platforms world and seam exist (`tests/_fake_platforms_world.py`, `the_one/connectors/fake_platforms_seam.py`).
- [ ] Re-verify per leg: `make test-unit` baseline 12582 passed, 15 skipped under `THE_ONE_TEST_NETNS=1` (squawk 0459 run).

### Technical Approach
- **Leg 1** is inbound admission:
  - the schema, the envelope field and the move of bot admission into `dispatch_inbound`;
  - the self drops and both mention changes;
  - the cap;
  - the `is_bot` read path and the Discord DM refusal;
  - the fakes' bot support.

  Tests seed bot rows directly, through the repository.
- **Leg 2** is the add route: DD6's route, lookup, REST call, own-bot check and name-rule entry. It needs only the schema from leg 1.
- **Leg 3** builds the UI on that API, plus the setup copy, the guide trims, the GleepGlorp view and the behavior run.
- Each leg stays green alone. Each updates the docs for its own surface (DD9).
- Legs must stage files explicitly: the working tree has untracked `env.sh` and a literal `ev*ls/` directory, so never `git add -A`.

### Risks
- **The plugin filter removal is security-adjacent.** A foreign bot's message now reaches routing. DD3's "no row, drop" and DD2's "bot row is for bots in DMs and pairing" are the whole guard, so leg 1 falsifies both by edit, including the order of the bot-row check before the pairing branch.
- **Two app instances, two caps.** Each instance counts its own replies, so a loop between two installs ends after at most 5 replies each in any 10-minute window.
- **The Telegram premise is from the docs, not tested.** The fakes encode the doc's group rules. The real check is the operator's, including a bot-to-bot DM by numeric id (DD8).

---

## Legs

- [x] `bot-admission` — **high risk** (schema, shared plugin interface, admission surface). It covers:
  - schema 59, with the ceiling raise and version pins;
  - `InboundEnvelope.is_bot`;
  - bot admission moved into `dispatch_inbound`, the Telegram self drop, `mark_bot`, the `pair_peer` guard and the test inversions (DD1-DD3);
  - replies and `/command@bot` as mentions on Telegram, and the Discord `referenced_message` (DD4);
  - the reply cap on `ConnectorManager`, with the idle reset (DD5);
  - `is_bot` on peer reads (`list_peers`, the record GETs);
  - the Discord DM refusal (DD8);
  - the fakes' bot support and the Telegram identity fix (DD10);
  - the doc sweep for these: README with the size figure, SECURITY-MODEL, connector-setup, agents.md and the plugin docstrings (DD9);
  - tests with falsification.
- [x] `add-bot-route` — **medium risk** (a new write route on the admission surface). It covers:
  - `POST /connectors/{id}/peers`: 409 first, the own-bot check from the token prefix or `own_user_id`, the three-way `describe_user` lookup and Discord `GET /users/{id}`;
  - `add_bot`;
  - the name-rule EXEMPT entry;
  - the SECURITY-MODEL "Entry writes" line (DD6, DD9);
  - tests for every status, and for both own-bot sources against the fakes.
- [x] `add-a-bot-ui` — **low risk**, inside established patterns. It covers:
  - the Library **Add a bot** box and the Bot chip;
  - the agent Connectors bot rows;
  - the Telegram setup copy (DD7);
  - the GleepGlorp view, and the guide with trims (DD9);
  - the live-check precondition and `discord-markdown-links.md`;
  - the behavior-spec steps, with one run (DD10).

---

## Verification
- **Leg 1.** Unit tests cover:
  - every DD3 outcome and DD2 rule:
    - a person with a valid code DMing from a bot-row id: the code is not consumed and the row is unchanged;
    - a bot on an unowned (or healed) row DMing the live code: the code is not consumed, `dropped: no owner`;
  - DD4's mention forms: a reply, `/command@bot`, a non-matching `/command@otherbot`, a forum topic's creation reply that is not a mention, and the Discord `referenced_message`;
  - the cap's stop, its reset on a person, and its idle reset, with an injected clock, including that a capped message does not refresh the timer;
  - the Discord DM refusal to a bot row;
  - `TestSchemaV59`;
  - a fakes-backed gateway-to-dispatch test for a Discord bot and a Telegram bot.

  Falsification by edit for "no row, drop", the bot-row check order (both sides of pairing), the channel owner match and the cap. `make test-unit` under `THE_ONE_TEST_NETNS=1`.
- **Leg 2.** The route's 201, 404, 409-before-lookup and 422 cases: each lookup status and both own-bot sources. `make test-unit`.
- **Leg 3.**
  - The `connectors` lane, plus the lanes that assert on the Library connector page and the agent Tools tab (squawk 0334 grep: `library`, `agent-tabs`).
  - The behavior spec run.
  - `tests/test_gleepglorp_guide.py`.
- **Post-merge, operator only.**
  - `tests/behavior/discord-live-round-trip.md`, with the driver bot added through **Add a bot**.
  - The Telegram checklist in `docs/connector-setup.md`, with Bot-to-Bot Communication Mode on, including a bot-to-bot DM.

## Design Review
- **Cycle 1** (2026-11-29, Architect): approve with changes. One high finding: the cap never reset where no person speaks. Fixed by the operator's 10-minute idle reset (DD5).
  - Medium findings:
    - Telegram had no self drop (DD1).
    - The bot-row check needed an order and a scope (DD2, operator ruling).
    - The lookup had to tell "not found" apart from "unknown" (DD6).
    - The guide is at its word cap (DD9).
    - The Telegram group premise is admin **and** privacy off, and replies and commands were not mentions (DD4, DD7, operator ruling).
    - `schema.py`'s ceiling and the version pins (DD2).
  - Low findings: the name-rule entry, the fakes moved to leg 1, the full test-inversion list, the doc sweep, the heal transaction and the v58 behavior note, the GleepGlorp people count, and the id length bound.

  All are incorporated.
- **Cycle 2** (2026-11-29, Architect): approve with changes. It confirmed that DD2's ordering against `dispatch_inbound` leaves no path from a bot row to pairing or a directory write.
  - Medium findings:
    - The "never worse than no add" claim was false outbound. Fixed with the Discord DM refusal plus a recorded Telegram residual (DD2, DD8).
    - The size budget is lines of code, not README words (DD9).
    - Own-agent pairs need Always listen, and admin rights plus privacy off on Telegram. Documented by operator ruling (DD4, DD7).
    - The idle-reset wording differed between the criterion and DD5. It now reads "since the last answered bot message" everywhere (DD5, criterion 3).
  - Low findings: the fake Telegram id and token disagreed; the mockup pointer was stale; the GleepGlorp registries; a bot-side pairing test; SECURITY-MODEL's entry-writes line; the client and route contracts (DD6).
  - Suggestions adopted: the cap state lives on `ConnectorManager`; 409 before lookup; the `pair_peer` guard; leg 1 split in two (operator ruling).

  Max review cycles reached; no open issues. Operator approved the spec 2026-11-29.

## Citation Audit (2026-11-29)
| Citation | Checked |
|---|---|
| `connectors/discord/plugin.py::_translate_message_create`: the self/webhook drop and `author.get("bot") and author_id not in state.paired_peers` | verified (Architect re-checked) |
| `connectors/telegram/plugin.py::_translate_message`: `frm.get("is_bot") and frm_id not in state.paired_peers`; no self drop | verified (Architect re-checked) |
| `connectors/manager.py::ConnectorManager._connect_once`: reads `connector_peers`, passes `paired_peers=` | verified (Architect re-checked) |
| `connectors/base.py`: `ConnectorPlugin.connect(..., paired_peers: frozenset[str])`; `InboundEnvelope` has `peer_username: str \| None = None` | verified (Architect re-checked) |
| `connectors/inbound.py::dispatch_inbound`: peer-row directory upsert, DM pairing branch, channel owner branch, `/new`, `should_reply`, `_log_outcome` | verified |
| `connectors/telegram/plugin.py::_mentions_bot`: `mention` and `text_mention` only | Architect |
| `db/schema.py`: `CURRENT_VERSION = 58`, `if version < 58:` guarded block; at its size ceiling | verified (Architect re-checked) |
| `db/connector_entries.py::ConnectorEntryRepository.pair_peer`, `list_peers`, `apply_agent_changes` | verified |
| `interfaces/web/connectors_api.py::add_connector_channel`, `delete_connector_peer`, `generate_connector_pairing_code`, `_checked_owner`, `_require_connector` | verified |
| `connectors/channel_lookup.py`: `_hook` and `CHANNEL_LOOKUP_TIMEOUT_SECONDS` (5.0) used by `describe_pasted` | verified (cycle 2) |
| `connectors/delivery.py::authorized_agent_for`: a DM target authorizes by the peer row's owner | Architect (cycle 2) |
| `scripts/fake_platforms.py`: `TELEGRAM_BOT_ID = 111`; `tests/_fake_platforms_world.py` token `123456:...` | Architect (cycle 2) |
| `connectors/discord/_rest.py`: has `get_current_user` (`/users/@me`), no `GET /users/{id}` yet | verified (Architect re-checked) |
| `connectors/telegram/plugin.py::_AccountState.bot_id` | verified (Architect re-checked) |
| `gleepglorp/view_library.py:123`: counts every `connector_peers` row | Architect |
| `gleepglorp/guide/connectors.md` 596/600, `agent-tools.md` 593/600 words | Architect |
| Connector tool descriptions: no change planned (DD8) | to confirm in leg 1 |
| `tests/behavior/discord-live-round-trip.md` Preconditions insert the driver bot with SQL | verified (Architect re-checked) |
