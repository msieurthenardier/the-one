# Settings

Settings holds the choices that apply to the whole app, not one agent.

The pages are listed down the left of [Settings](#settings/appearance), in three groups.

## Assistant

- [GleepGlorp](#settings/gleepglorp): the built-in assistant's model, its switches, how long its chats are kept, and its saved notes. See "gleepglorp".

## General

- [Appearance](#settings/appearance): choose **Light**, **Dark** or **Auto**. Auto follows your operating system.
- [Startup](#settings/startup): choose whether GleepGlorp starts in the background when you sign in to this computer. It is set in the installed desktop app.
- [Date and time](#settings/date-and-time): pick the time zone agents use when they tell the time. The app shows times in it too. You can use the system's zone, or **Choose a time zone** and search by city, zone or offset. If your browser's zone differs from the chosen one, the page offers a one-step switch. A preview shows what agents will see. An open chat keeps its date.
- [Prompts](#settings/prompts): a read-only view of the text added to an agent's instructions, in order: the platform text, the **Rules**, **Notes** and **Secrets** layers and the date line, then **Sub-agents**, which replaces an agent's own prompt for its sub-agents. Each block says when it applies; rules, notes and secrets show placeholders.
- [Encryption](#settings/encryption): the app stores provider keys, sign-in tokens, server and connector secrets and tool settings encrypted with one key. The page shows when the key last changed and how many stored items it covers. **Rotate encryption key** makes a new key and re-encrypts everything with it. Choose it twice to confirm. The old key is discarded, so this can't be undone.
- [About](#settings/about): the running version and build, Python, operating system and SQLite versions, the data folder, the database schema, when the app started and its address, with links to the release notes, repository and license. **Copy details** copies the facts, not the links, for a bug report.

## Defaults for agents

- [Built-in tools](#settings/tools): the app-wide settings for the tools that come with the app, in tabs by kind. Each tool has a switch, "Enable ... for all agents". A tool that is off here is off for every agent. Select a tool's name to see its description, the **Enabled for all agents** switch and its configuration, such as allowed folders or a search engine. Some tools have a **Test connection** button. If a change would affect agents with their own overrides, the app says how many and asks you to confirm.
- [Knowledge indexing](#settings/knowledge-indexing): the chunk size (200 to 2,000 characters), the chunk overlap (at most half the chunk size), how often folders are re-checked (10 seconds to 24 hours) and whether folders are watched for changes. The embedding model and vector store are shown but fixed by the app. See "knowledge-bases".

## With GleepGlorp

GleepGlorp can propose changes, which you approve. On **Built-in tools** it can switch a tool on or off and set its limits or search engine. On **Date and time** it proposes the time zone. On **Knowledge indexing** it proposes chunk size, overlap and folder watching. It can also fill the Built-in tools and Knowledge indexing forms for you to save. It never sets allowed folders, hosts or API keys.

## Saving

Pages with a form, such as GleepGlorp and Knowledge indexing, have **Save** and **Cancel** at the top. If you leave with unsaved changes, the app asks first. Appearance, Startup, Date and time, and the tool switches save as soon as you choose.

## Related topics

- "agent-tools" for how an agent's tools relate to the app-wide ones.
- "gleepglorp" for the assistant's own page.
