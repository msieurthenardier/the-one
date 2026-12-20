# The app at a glance

The app has four main pages, listed down the left edge: Chats, Agents, Library and Settings.

In a small window, under 768 pixels wide, the app shows one pane at a time: the page's list (in Settings, its menu of pages) or the item you opened. Choose an item to see it; to go back, choose the page's icon on the left again. There the agent's panel in a chat (the button at the right end of the chat's header) fills the area beside the left edge and switches off the buttons behind it until you choose its **Close** button (an X) or press Esc. It starts closed each time you load the app.

## Chats

[Chats](#chats) is where you talk to an agent. The list on the left holds your conversations, newest first. A dot marks a chat with a reply you haven't read yet, and the Chats icon shows how many there are. **Search and filter** above the list finds chats by title, agent or message text, shows only unread chats or chosen agents, and sorts A to Z; **Mark read** acts only on the chats shown. Choose **New chat** to pick who you want to talk to. The picker lists GleepGlorp under "Built in", then your recently used agents, then all your agents.

Inside a chat you can attach images, stop a reply that is running, and open a panel about the agent, with its model, tools and a link to its settings. When an agent starts sub-agents, a dock above the message box lists the live ones, with **Stop** and **Stop all**. Choose a name to read its work, then **Back to chat**; a finished one opens from its name in that turn's work.

## Agents

[Agents](#agents) is where you create and tune assistants. An agent is a model from one of your providers, plus instructions, plus the tools and knowledge you let it use. Pick an agent in the list to edit it, or choose **New** to create one.

## Library

[Library](#library) holds the things agents can use. You add each one once, then choose which agents get it in the agent's own settings. There are five groups:

- **Model providers**: the accounts or servers that run models.
- **Knowledge bases**: folders of documents agents can search.
- **MCP servers**: extra tools from tool servers.
- **Connectors**: links to chat platforms such as Discord and Telegram.
- **Secrets**: values an agent can use in a tool without seeing them.

Use **Add** at the top of the list to add one.

## Settings

Settings covers the whole app:

- **GleepGlorp**: the built-in assistant's model and switches.
- **Appearance**, **Startup**, **Date and time**, **Prompts**, **Encryption** and **About**.
- **Built-in tools** and **Knowledge indexing**, which set defaults for every agent.

## Getting started

Add a model provider in the Library first, because every agent needs one. Then create an agent, and chat with it from Chats. If you get stuck, GleepGlorp can explain the screen you are on and read your app's setup, but it cannot change anything.

## Jumping around

Press **Ctrl K** (**Cmd K** on a Mac), or use the **Jump to** button at the bottom of the left edge, to search for an agent, chat, Library item or Settings page and go straight to it.

## Where to read more

- [Agents](#agents) explains agent settings, and the guide topics "agent-tools", "rules-and-notes", "routines" and "self-configuration" go deeper.
- "model-providers", "mcp-servers", "knowledge-bases", "connectors" and "secrets" cover each Library group.
- "settings" describes each Settings page, and "gleepglorp" covers the assistant itself.
