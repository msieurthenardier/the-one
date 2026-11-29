# Agent tools

What an agent can do beyond writing text comes from its tools, which you choose on the agent's Tools tab and Knowledge tab.

## Where to find it

Open [Agents](#agents), pick an agent, then open its **Tools** tab. The tab has four sections, from top to bottom: **Secrets**, **MCP servers**, **Connectors** and **Built-in tools**. Attaching knowledge is on the separate **Knowledge** tab.

Changes on these tabs, Connectors included, are saved with the agent's **Save** button, except the MCP server credential changes described below, which save on their own.

## Built-in tools

Built-in tools come with the app and are grouped by kind: **Filesystem**, **Execution** (shell and Python), **Web**, **Connectors** (send to and read from chat platforms) and **Time**.

Each kind has a master switch and each tool has its own. The count shows how many are on. The agent loads tools as it needs them.

The current time tool is always available to the agent, even if you limit its other tools. Turn it off here if you don't want this agent to have it.

A tool that is switched off for everyone in [Built-in tools](#settings/tools) in Settings can't be used by any agent.

## Overrides

Each enabled tool has an **Overrides** section giving this one agent a narrower setting than the app-wide one, such as fewer allowed folders. An override can only narrow: a setting that would let the agent do more is refused, and the field shows why.

If you later tighten the app-wide setting, an override that now goes too far is trimmed to fit, and the tab shows a notice.

The shell and Python tools aren't limited by an agent's path lists. Turn them off for this agent if you want to keep it to those paths.

## MCP servers

MCP servers are extra tool servers you add in the Library. Each appears as a tile with an "Attach" switch that gives the agent its tools. Open a tile to:

- switch off individual tools;
- choose **Override headers** or **Override environment variables** to give this agent its own values, then **Save**. They apply the next time the agent connects;
- choose **Test** to check the connection with this agent's values.

"mcp-servers" explains adding and signing in to a server.

## Connectors

Each Library connector is a tile with this agent's paired people (**Peers**) and **Channels**, each with a switch.

- The tile's own switch turns on everything nobody has yet, or turns off this agent's. It never takes from another agent.
- **Always listen** replies to every message in a channel, not only mentions. It is checked when you switch a channel on.
- Another agent's entries sit at the bottom. **Take over** moves one here when you save, and **Undo** reverts it.
- Search a channel's name, or choose **Paste an id**, to add it.

**Cancel** discards these choices. A refused choice, such as a person another agent took first, leaves the rest saved and the row says why. Add people and channels in the Library: see "connectors".

## Knowledge

On the **Knowledge** tab each knowledge base has a switch that gives the agent a search tool for it. An agent can search only the knowledge bases you attach. See "knowledge-bases".

## Secrets

The **Secrets** section lists your secrets, each with its description and how many tools it is allowed in. Turn one on to let this agent use it. The agent never sees the value. See "secrets".

## Related topics

- "agents" for the other tabs.
- "settings" for the app-wide tool defaults.
