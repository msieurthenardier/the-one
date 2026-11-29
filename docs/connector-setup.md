# Connector Setup

Operator walkthroughs for pairing a real chat platform to an agent, one
per platform below. A connector is the bot account (Library → Connectors, or
`POST /api/connectors`); who it talks to is chosen per agent:

| Field | Shape | Meaning |
|---|---|---|
| `secrets.token` | `str` | The platform credential (bot token). Encrypted at rest, masked on every API response. |
| `config.enabled` | `bool` | Pauses the connector without deleting it. The only config key. |

Routing is **per entry, on the agent**. A connector keeps two lists: **paired
people** and **channels**. Each entry is switched on for at most one agent, which
alone receives that person's DMs or that channel's messages (a message nobody has
switched on is silently dropped) and alone may send to it, read its history and look
it up. An agent's Tools tab → **Connectors** chooses its people and channels; a
channel is added by name where the platform lists channels, or by pasted id. Several
agents sharing one place is done with one bot per agent. Each channel has **Always
listen** (reply with no `@mention`, checked by default; it resets to checked when the
channel moves to another agent).

Pairing (both platforms): enrolling a person takes an explicit pairing step — it is
**required**, not an optional diagnostic. Have the person DM the connector first,
then in Library click **Generate pairing code** on the connector's page (with an
optional agent to pair them with) to produce a one-time code (10-minute TTL). The
person sends that code back as an ordinary DM from their own account; receiving it
within the TTL adds them to the connector's paired people, switched on for the chosen
agent (or for nobody yet). A person already paired keeps their agent; pairing never
takes a person from another agent. Pairing is the only way a person enters the list.
A paired person is answered only in their own DMs; a channel they post in answers
only if somebody switched that channel on.

**Upgrade from the earlier binding model** (schema v58, one time): each old
allowlisted peer and channel became an entry owned by the old default agent (a
channel's mapped agent where it had one). Setups the per-agent model does not express
were left for you to set up again: a channel that was only in the old channel map
converts with no agent; a paired person in a channel nobody listed is no longer
answered there; the old default agent can no longer send to a channel id it does not
own; existing Discord thread chats continue as new chats; and a bot that was on the
old peer allowlist stays as a paired peer, but a new bot cannot be paired.

**Verified against**: 2026-09-03 (Mission 23 Flights 3-4).

---

## Discord

1. **Create the application** — [discord.com/developers/applications](https://discord.com/developers/applications), in a real browser (the Discord developer portal actively resists headless/automated sessions). Sign in with the operator's Discord account.
2. **Add a Bot user** — "Bot" tab → "Add Bot". Copy the token immediately; Discord shows it once. A later token reset is **MFA-gated** on the operator's account — have an authenticator ready.
3. **Enable the Message Content intent** — "Bot" tab → "Privileged Gateway Intents" → toggle **Message Content Intent** ON. Without this, `content` arrives empty on every inbound message regardless of admission — the connector will look "connected but silent". **This applies to every bot token the connector reads messages with**, including a second bot used only for a driver/test account during a live check — not just the main bot.
4. **Invite the bot to a server** — "OAuth2" → "URL Generator" → scopes `bot`, permissions `Send Messages` + `Read Message History` (add more only as the deployment needs). Open the generated URL, pick the target server.
5. **Register the connector** — Library → Connectors → New → type `discord`, paste the bot token into `secrets.token`.
6. **Pair a DM person** — have the operator's Discord account DM the bot anything, then in Library click **Generate pairing code** on the connector's page (pick the agent to pair with, if you know it). This is a **required** step to enroll the first person, not a diagnostics-only action; it produces a one-time code good for 10 minutes. Send that code back as an ordinary DM message from the operator's own Discord account, in the same DM, within the TTL.
7. **Switch on a channel** — on the agent's Tools tab → Connectors, switch on the person and add the channel (by name from the server list, or by its id), checking **Always listen** for reply-with-no-mention. A Discord thread is answered as its parent channel; the agent posts and reads in the thread itself.
   - **By name**: the add box lists every text and announcement channel of every server the bot is in (`GET /api/connectors/{id}/channel-options`, grouped by server). The bot needs no extra permission to list them. A channel the bot cannot view may still appear in the list; picking it never receives messages, so run the connector's doctor if a chosen channel stays silent.
   - **By id**: paste a channel id (Discord: Developer Mode, right-click the channel, Copy Channel ID). The app looks the id up so the row has a name; if the lookup fails the id is kept and the name stays unknown. A pasted thread id is saved as its parent channel; a pasted direct-message id is refused.
   - **If listing fails** (a revoked token, a rate limit, a timeout) the list falls back to the channels the bot has already seen, and the add box still takes a pasted id.

**Known limitation**: a bot cannot see another bot's messages on Discord for two DIFFERENT bot accounts talking directly (each is invisible to the other's own gateway subscription unless paired) — see `the_one/connectors/README.md`'s DD-4 amendment for the paired-peer exception. A new bot cannot be paired (a bot never sends a pairing code), so this survives only for a bot carried over by the v58 upgrade.

---

## Telegram

1. **Create the bot** — DM `@BotFather` on Telegram, send `/newbot`, follow the prompts (display name, then a `_bot`-suffixed username). BotFather returns the bot token — treat it exactly like the Discord token (paste into `secrets.token`, never share it elsewhere).
2. **Set group privacy mode — REQUIRED for always-listen groups.** By default a Telegram bot in **privacy mode** only receives messages that are commands, `@mention`s, or replies to its own messages in a group — everything else is invisible to it, even with **Always listen** checked. To make a group fully readable: message `@BotFather`, send `/setprivacy`, pick the bot, choose **Disable**. This must be done BEFORE adding the bot to any group it should always-listen in; Telegram does not retroactively deliver messages the bot missed while privacy was on.
3. **Register the connector** — Library → Connectors → New → type `telegram`, paste the bot token into `secrets.token`.
4. **Pair a DM person** — DM the bot from the operator's own Telegram account, then in Library click **Generate pairing code** on the connector's page. Same as Discord above: this is a **required** step to enroll the first person, not a diagnostics-only action; it produces a one-time code good for 10 minutes, which must be sent back as an ordinary DM message from the operator's own Telegram account, in the same DM, within the TTL.
5. **Add the bot to a group** — invite it like any member; then switch the group on for an agent on that agent's Tools tab → Connectors (the connector's directory — populated passively as the bot observes traffic — surfaces the chat id/title pairing once the bot has seen at least one qualifying message).
   - **Web-client quirk**: on web.telegram.org, a bot account **cannot be added directly through the group-creation picker** — that picker only offers human contacts. Create the group empty (no members) first, then open **Group Info → Add Members** and type the bot's **full `@username`** (not its display name) to find and add it. This applies to the bot account only; human members can still be added during creation as usual.
   - **By id**: Telegram has no channel list (the Bot API cannot list a bot's chats), so paste the chat id (supergroup ids start `-100`); the app asks Telegram for the chat's title (`getChat`) and stores it. A seen group also appears by name in the add box once the bot has observed a message there.
6. **Forum topics** — a message inside a forum-topic thread carries a `thread_id` distinct from the parent group's channel id; addressing that thread specifically (rather than the group's general topic) needs the thread addressed with the directory lookup tool's `thread_id` field when sending (a topic's messages are answered by the group's owning agent).

**Formatted rendering**: outbound Telegram messages are run through a small, dependency-free markdown → Telegram-HTML converter and sent with `parse_mode="HTML"` (bold/italic/links/code/pre; tables and headings degrade to plain-ish text rather than erroring). This is on unconditionally — no config toggle. If the converter itself fails, or Telegram rejects the formatted send (any 4xx/5xx, including a message pushed over the 4096-char limit by HTML markup), the connector automatically retries once with the original plain text and no `parse_mode` — so a malformed or oversized formatted send degrades to plain delivery rather than failing outright. See `the_one/connectors/README.md`'s Telegram section for the full pass order and fallback contract.

**Post-merge Telegram checklist** (operator, real bot; the fakes cannot prove Telegram's side):
1. Add a group by id: paste its `-100...` id into the add box; the row takes the group's title (`getChat`).
2. Add a group the bot has already seen by name: send a message in the group, then pick it from the add box's observed list.
3. DM the bot from a paired person who owns an entry on an agent; the agent answers in the DM.
4. Privacy mode: with `/setprivacy` left on, an always-listen group delivers only commands, mentions and replies; disable it (step 2 above) and re-check before blaming the connector.

**Known limitations**:
- **No automated live gate**: Telegram bots cannot see other bots' messages, so there is no driver-bot round-trip test analogous to Discord's — a guided human-operated HAT is the only live verification instrument for this platform.
- **Group → supergroup migration**: Telegram silently changes a group's chat id when it's promoted to a supergroup. The connector does not track this migration; re-pair the channel (new id) after a promotion.
- **No message history**: the Bot API has no endpoint to fetch past messages, so `fetch_channel_history` is unavailable for Telegram connectors — the tool reports this plainly rather than erroring opaquely.
