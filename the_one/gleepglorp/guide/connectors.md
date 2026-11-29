# Connectors

A connector links the app to a chat platform, so people can talk to your agents in Discord or Telegram.

## Add a connector

Open the [Library](#library), choose **Add**, then **Connector**, or go straight to [a new connector](#library/connectors/~new). Under **Identity**, enter a **Name**, choose the platform under **Type**, and paste the bot's **Token**. The **Enabled** switch turns the connector on or off. Choose **Create**.

The **Setup steps** section shows what to do on the platform's side:

- **Discord**: create an application and bot in Discord's developer portal, copy the token when it is shown, turn on the Message Content intent (or it looks connected but silent), and invite the bot to your server with permission to send messages and read message history.
- **Telegram**: create the bot with BotFather and copy its token. Before adding the bot to a group, turn off its privacy mode with the /setprivacy command. Otherwise it sees only commands, mentions and replies there.

## Who the bot answers

Each person and each channel is switched on for one agent, which alone answers it. A message nobody has switched on is dropped without a reply. Agents choose theirs under **Connectors** on the Tools tab: see "agent-tools". A saved connector's Library page sets up who can be chosen, in three sections: **Pairing**, **Paired people** and **Channels**. In a channel the bot replies only when mentioned, unless the channel is always-listen.

## Pairing

To add a person without looking up their id, save the connector and use **Pairing**. Under **Pair with**, choose the agent the person will be switched on for, or leave **No agent yet**. They message the bot directly, you choose **Generate pairing code**, and they reply with the code within 10 minutes. They then appear under **Paired people**.

## Paired people and Channels

**Paired people** lists everyone who has paired, with the agent each is switched on for (or "No agent, DMs dropped"). **Channels** lists the channels the same way ("No agent, messages dropped" when none answers it).

A bot cannot pair. **Add a bot**, under **Paired people**, takes its numeric id (Discord: Developer Mode, right-click the bot, Copy User ID) and the agent to switch it on for. Its row shows a **Bot** chip, or "No agent, ignored". Only that agent answers it, in its own channels.

To add a channel, search its name in the box under **Channels** and choose it, or choose **Paste an id** and enter the channel's id. A channel without a known name shows its id and "name not known yet".

The trash button on a row removes that person or channel for every agent. Press it twice to confirm. These changes apply at once, without **Save**.

## Check the connection

On a saved connector the header shows the connection's state. **Run doctor**, under **Diagnostics**, checks the token and the platform setup and reports what is wrong.

## How conversations work

Each channel, thread or direct message is its own conversation, and it continues for about a day of activity. A person can send exactly /new to start a fresh one. These chats appear in your Chats list with the platform's badge. You can open one and read it, and a new reply from the agent appears there.

An agent on a connector also gets tools to send to and read a channel, only for the people and channels switched on for it.

## Related topics

- "agents" for creating the agent a connector uses.
- "routines" for agents that post on a schedule using their send tool.
- "secrets" for keeping other credentials out of sight.
