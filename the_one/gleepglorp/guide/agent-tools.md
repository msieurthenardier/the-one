# Agent tools

What an agent can do beyond writing text comes from its tools, chosen on the agent's Tools tab and Knowledge tab.

## Where to find it

Open [Agents](#agents), pick an agent, then open its **Tools** tab. The tab has five sections, top to bottom: **Secrets**, **Sub-agents**, **MCP servers**, **Connectors** and **Built-in tools**.

Changes here save with the agent's **Save** button, except the MCP server credential changes below, which save on their own.

## Built-in tools

Built-in tools come with the app, grouped by kind: **Filesystem**, **Execution** (shell and Python), **Web**, **Connectors** (send to and read from chat platforms) and **Time**.

Each kind and each tool has a switch; the count shows how many are on.
The current time tool stays available even when you limit the others; turn it off here to remove it.

A tool switched off for everyone in [Built-in tools](#settings/tools) in Settings can't be used by any agent.

## Overrides

Each enabled tool has an **Overrides** section giving this agent a narrower setting than the app-wide one, such as fewer allowed folders. An override can only narrow: one that would let the agent do more is refused, and the field shows why.

If the app-wide setting is later tightened, an override that goes too far is trimmed and the tab shows a notice.

The shell and Python tools ignore an agent's path lists; turn them off to keep the agent to those paths.

## Sub-agents

Switch on **Let this agent start sub-agents** to let it hand tasks to short-lived workers. They get this agent's tools and nothing more, and can use any provider and model you have set up, which can cost more. **Running at once** (1 to 20) caps how many run together; the rest wait. It can be changed only while the switch is on. Both take effect with **Save**.

## MCP servers

MCP servers are extra tool servers you add in the Library. Each is a tile with an "Attach" switch that gives the agent its tools. Open a tile to:

- switch off individual tools;
- choose **Override headers** or **Override environment variables** to give this agent its own values, then **Save**. They apply the next time the agent connects;
- choose **Test** to check the connection with this agent's values.

"mcp-servers" explains adding and signing in to a server.

## Connectors

Each Library connector is a tile with this agent's paired people (**Peers**, bots marked **Bot**) and **Channels**, each with a switch.

- The tile's own switch turns on everything nobody has yet, or turns off this agent's. It never takes from another agent.
- **Always listen** replies to every message in a channel, not only mentions. It is checked when you switch a channel on.
- Another agent's entries sit at the bottom. **Take over** moves one here when you save, and **Undo** reverts it.
- Search a channel's name, or choose **Paste an id**, to add it.

**Cancel** discards these choices. A refused choice (such as a person another agent took first) leaves the rest saved and its row says why. Add people and channels in the Library: see "connectors".

## Knowledge

On the **Knowledge** tab, a knowledge base's switch gives the agent a search tool for it; only attached ones can be searched. See "knowledge-bases".

## Secrets

The **Secrets** section lists your secrets with their descriptions and how many tools each is allowed in. Turn one on to let this agent use it; it never sees the value. See "secrets".

## Related topics

- "agents" for the other tabs.
- "settings" for the app-wide tool defaults.
