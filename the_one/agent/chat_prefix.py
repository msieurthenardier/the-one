"""One start per chat (sortie 38).

On a Claude model that takes changes mid-chat (``llm.appends_changes``), a chat keeps the
system prompt and tool list of its first request: both live on ``messages[0]``, stored with
the chat. A tool that is added, changed or withdrawn later is recorded on the message that
ends the next request; a later date or a new or changed note goes before the next user
message. A change to a setting that shapes the prompt, or a deleted note, starts the record
afresh. On every other model and provider nothing here changes a request.
"""

from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from the_one.agent.tool_names import START_SUBAGENT_TOOL_NAME
from the_one.db._notes import parse_notes_block
from the_one.llm._anthropic_append import withhold_thinking
from the_one.llm._anthropic_tools import (
    definition_hash,
    definition_of,
    ever_offered,
    offered_tools,
)
from the_one.llm.base import Message, Role
from the_one.naming import is_reserved_agent_name

if TYPE_CHECKING:  # pragma: no cover
    import aiosqlite

    from the_one.agent.core import Agent

logger = logging.getLogger(__name__)

# ``_compute_visible_schemas`` adds these itself: never loaded (a name sent twice is refused)
# and never withdrawn.
BASELINE_TOOLS = frozenset({"search_tools", "continue"})
_EXEC_TOOLS = ("shell", "python_exec")
# How long a turn waits for a fresh agent after another writer changed the chat.
REBUILD_TIMEOUT_S = 10.0
_NOTES_REPLACED = "[Update: these saved notes replace the earlier ones.]"
_closing: set[asyncio.Task] = set()


def appends(agent: Any) -> bool:
    return getattr(getattr(agent, "llm", None), "appends_changes", False) is True


# ---------------------------------------------------------------- the settings


def _digest(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]


async def _agent_fields(conn: aiosqlite.Connection, name: str) -> dict[str, Any]:
    from the_one.db.repositories import SQLiteAgentStore

    config = await SQLiteAgentStore(conn).load(name)
    return {
        "instructions": config.system_prompt,
        "rich_visuals": config.rich_visuals,
        "notes": config.notes_enabled,
        "knowledge": bool(config.kb_ids),
        # Whether the agent gets the tools: a reserved name never does.
        "subagents": config.subagents_enabled and not is_reserved_agent_name(name),
    }


async def _exec_field(conn: aiosqlite.Connection, name: str) -> dict[str, Any]:
    from the_one.config import settings
    from the_one.db.repositories import SQLiteAgentStore, ToolConfigRepository
    from the_one.encryption import get_encryptor

    config = await SQLiteAgentStore(conn).load(name)
    configs = await ToolConfigRepository(conn, get_encryptor(settings.data_dir)).list()
    off = {c.name for c in configs if not c.enabled}
    return {
        "execution": [t for t in _EXEC_TOOLS if t not in off and config.is_tool_enabled(t)],
    }


async def _rules_field(conn: aiosqlite.Connection, name: str) -> dict[str, Any]:
    from the_one.db.repositories import AgentRuleRepository

    rules = await AgentRuleRepository(conn).list_for_agent(name, enabled_only=True)
    return {"rules": [r.text for r in rules]}


async def _secrets_field(conn: aiosqlite.Connection, name: str) -> dict[str, Any]:
    from the_one.db.repositories import SecretRepository

    async with conn.execute("SELECT secret_ids FROM agents WHERE name = ?", (name,)) as cur:
        row = await cur.fetchone()
    decoded = json.loads(row[0]) if row and row[0] else []
    granted = {g for g in decoded if isinstance(g, str)}
    secrets = await SecretRepository(conn).list() if granted else []
    return {
        "secrets": [
            [ref.key, s.name, s.description, s.allowed_tools]
            for s in secrets
            if s.id in granted
            for ref in s.values
        ]
    }


async def _gleepglorp_fields(conn: aiosqlite.Connection, name: str) -> dict[str, Any]:
    from the_one.gleepglorp.settings import load_settings

    gg = await load_settings(conn)
    return {"web_access": gg.web_access, "memory": gg.memory}


async def read_sources(
    conn: aiosqlite.Connection, name: str, llm: Any, *, gleepglorp: bool = False
) -> dict[str, str]:
    """A hash per stored setting that shapes the prompt. A setting that cannot be read is
    left out: it is then not compared. Nothing is read for a ``llm`` that keeps no record,
    or for ``None`` (a sub-agent, which never adopts a stored chat)."""
    if getattr(llm, "appends_changes", False) is not True:
        return {}
    readers = (
        (_gleepglorp_fields,)
        if gleepglorp
        else (_agent_fields, _exec_field, _rules_field, _secrets_field)
    )
    values: dict[str, Any] = {}
    for reader in readers:
        try:
            values.update(await reader(conn, name))
        except Exception:  # noqa: BLE001 - an unreadable setting is unknown, never an edit
            logger.warning("Could not read %s of %r", reader.__name__, name, exc_info=True)
    return {field: _digest(value) for field, value in values.items()}


def _changed(recorded: dict[str, Any], current: dict[str, str]) -> bool:
    return any(recorded.get(field) != digest for field, digest in current.items())


def _with_subagents_field(
    record: dict[str, Any], history: list[Message], current: dict[str, str]
) -> dict[str, Any]:
    """A record from before the Sub-agents switch was hashed (squawk 0567), given the value
    its tools show: the switch was on if ``start_subagent`` is on offer, or was refused.
    Unchanged while the switch cannot be read."""
    recorded = record.get("sources", {})
    if "subagents" not in current or "subagents" in recorded or "tools" not in record:
        return record
    had = set(offered_tools(record["tools"], history))
    had |= {r["name"] for r in record.get("rejected", [])}
    return {
        **record,
        "sources": {**recorded, "subagents": _digest(START_SUBAGENT_TOOL_NAME in had)},
    }


# ---------------------------------------------------------------- the record


def _wanted(schemas: list[dict], rejected: list[dict]) -> list[dict]:
    """``schemas`` without the definitions the API refused, as they were refused."""
    refused = {(r["name"], r.get("hash")) for r in rejected}
    return [s for s in schemas if (s["name"], definition_hash(s)) not in refused]


def built_from(agent: Agent, prompts: Any, sources: dict[str, str]) -> None:
    """Keep on ``agent`` what its prompt was built from. A layer left out because its read
    failed is not recorded as included, so the next adoption adds it."""
    agent.sources = {k: v for k, v in sources.items() if k not in prompts.unread}
    agent.prompt_notes = prompts.notes
    agent.prompt_date = prompts.date
    agent.pending_update = None


def _record(agent: Agent, visible: list[dict], rejected: list[dict]) -> dict[str, Any]:
    record = {
        "tools": [definition_of(s) for s in _wanted(visible, rejected)],
        "sources": dict(getattr(agent, "sources", None) or {}),
        "rejected": list(rejected),
    }
    for key in ("notes", "date"):
        if (value := getattr(agent, f"prompt_{key}", None)) is not None:
            record[key] = value
    return record


# ---------------------------------------------------------------- date and notes


def _note_lines(block: str | None) -> dict[int, str]:
    return parse_notes_block(block or "") or {}


def _note_deleted(agent: Agent, record: dict[str, Any]) -> bool:
    """Whether a note the model was given is gone. Not known when the notes are."""
    notes = getattr(agent, "prompt_notes", None)
    return notes is not None and bool(_note_lines(record.get("notes")).keys() - _note_lines(notes))


def _update_for(agent: Agent, record: dict[str, Any]) -> dict[str, str] | None:
    """What the model has not been given yet: ``text`` to send, and the record keys it
    brings up to date."""
    update: dict[str, str] = {}
    texts = []
    date = getattr(agent, "prompt_date", None)
    if date is not None and date != record.get("date"):
        texts.append(f"[Update: {date}]")
        update["date"] = date
    notes = getattr(agent, "prompt_notes", None)
    if notes is not None and _note_lines(notes) != _note_lines(record.get("notes")):
        texts.append(f"{_NOTES_REPLACED}\n{notes}")
        update["notes"] = notes
    return {**update, "text": "\n".join(texts)} if texts else None


def _attach_update(agent: Agent) -> None:
    """Put a waiting update on the user message the request ends with, and only then
    record it as given. A request ending with a tool result leaves it waiting."""
    update = getattr(agent, "pending_update", None)
    last = agent.messages[-1]
    if not update or last.role != Role.USER:
        return
    update = dict(update)
    last.context_update = update.pop("text")
    agent.messages[0].prefix.update(update)
    agent.pending_update = None


def before_request(agent: Agent, visible: list[dict]) -> list[dict]:
    """The one call before each request: ``visible`` in, the tools to send out.

    Creates the record at a chat's first request. Later it records how ``visible`` differs
    from what is on offer on the message the request ends with, and returns the first list.
    """
    if not appends(agent):
        return visible
    head = agent.messages[0]
    record = head.prefix or {}
    if "tools" not in record:
        head.prefix = _record(agent, visible, record.get("rejected", []))
        agent.pending_update = None
        return head.prefix["tools"]
    _attach_update(agent)
    offered = offered_tools(record["tools"], agent.messages)
    available = set(agent.tools.tool_names) | BASELINE_TOOLS
    changes: list[dict[str, Any]] = [
        {"add": definition_of(s)}
        for s in _wanted(visible, record.get("rejected", []))
        if s["name"] not in offered or definition_hash(offered[s["name"]]) != definition_hash(s)
    ]
    changes += [{"remove": name} for name in offered if name not in available]
    if changes:
        last = agent.messages[-1]
        last.tool_changes = [*(last.tool_changes or []), *changes]
    return record["tools"]


def _load_offered(agent: Agent, record: dict[str, Any], messages: list[Message]) -> None:
    """Load every tool this chat was ever offered that is still available, with the current
    definition. In place: the search tool shares these containers."""
    available = set(agent.tools.tool_names)
    for name in ever_offered(record.get("tools", []), messages):
        if name in BASELINE_TOOLS or name not in available or name in agent._loaded_tool_names:
            continue
        agent._loaded_schemas.append(agent.tools.get(name).to_schema())
        agent._loaded_tool_names.add(name)


def _start_record(agent: Agent, history: list[Message], rejected: list[dict]) -> None:
    """A new record on the agent's own prompt: no earlier tool change stays, and on a model
    that runs the check no earlier thinking is sent again."""
    for m in history:
        m.tool_changes = m.context_update = None
    agent.pending_update = None
    if agent.llm.checks_prefix:
        withhold_thinking(history)
    head = Message.system(agent.system_prompt)
    head.prefix = _record(agent, agent._compute_visible_schemas(), rejected)
    agent.messages = [head, *history]


def adopt_history(agent: Agent, stored: list[Message], *, compare: bool = True) -> None:
    """Give a built agent a stored chat: its non-system messages, and its record.

    The record is kept, system prompt and tools, unless a setting changed or a note was
    deleted since it was made; a later date or a new note then waits for the next user
    message. ``compare=False`` keeps it without looking: for an agent that may be older than
    the record. A chat with no record keeps the agent's own prompt and starts one.
    """
    history = [m for m in stored if m.role != Role.SYSTEM]
    agent.pending_update = None
    if not appends(agent):
        for m in history:
            m.tool_changes = m.context_update = None
        agent.messages = agent.messages[:1] + history
        return
    system = next((m for m in stored if m.role == Role.SYSTEM), None)
    record = (system.prefix if system is not None else None) or {}
    _load_offered(agent, record, history)
    current = getattr(agent, "sources", None) or {}
    if compare:
        record = _with_subagents_field(record, history, current)
    edited = compare and (
        _changed(record.get("sources", {}), current) or _note_deleted(agent, record)
    )
    if "tools" in record and not edited:
        head = Message.system(system.content)
        head.prefix = record
        agent.messages = [head, *history]
        if compare:
            agent.pending_update = _update_for(agent, record)
        return
    _start_record(agent, history, record.get("rejected", []))


def adopt_stored(agent: Agent, stored: list[Message]) -> None:
    """``adopt_history`` without comparing, which always leaves ``agent`` the whole stored
    chat: a turn saves what the agent holds over the stored row."""
    try:
        adopt_history(agent, stored, compare=False)
    except Exception:  # noqa: BLE001 - the history matters more than the record
        logger.warning("Could not adopt a stored chat's record", exc_info=True)
        head = [m for m in stored if m.role == Role.SYSTEM][:1] if appends(agent) else []
        history = [m for m in stored if m.role != Role.SYSTEM]
        agent.messages = (head or agent.messages[:1]) + history


async def resync_history(
    session: Any,
    factory: Callable[[], Any],
    stored: list[Message],
    *,
    rebuild: bool,
    resuming: bool,
) -> None:
    """Give a cached web ``session`` the chat another writer stored, then, with ``rebuild``
    (a turn is about to start), swap in a fresh agent that compares the chat's record."""
    again = copy.deepcopy(stored) if rebuild else []
    adopt_stored(session.agent, stored)
    if rebuild:  # last: the session already holds the whole chat, whatever happens here
        await refresh_agent(session, factory, again, resuming=resuming)


async def refresh_agent(
    session: Any, factory: Callable[[], Any], stored: list[Message], *, resuming: bool
) -> None:
    """Swap a freshly built agent holding ``stored`` into ``session``. The old one stays on a
    model with no record, in a sign-in pause or resume (they live on the agent), and when the
    build or the comparison fails or the build takes too long."""
    old = session.agent
    if not appends(old) or resuming or getattr(old, "_deferred_tool_calls", None) is not None:
        return
    try:
        agent = await asyncio.wait_for(factory().create(session.agent_name), REBUILD_TIMEOUT_S)
    except Exception:  # noqa: BLE001 - the turn runs on the old agent
        logger.warning("Could not rebuild the agent for chat %s", session.id, exc_info=True)
        return
    try:
        adopt_history(agent, stored)
    except Exception:  # noqa: BLE001 - the turn runs on the old agent
        logger.warning("Could not compare the record of chat %s", session.id, exc_info=True)
        await _close(agent, session.id)
        return
    session.agent = agent
    await _close(old, session.id)


async def _close(agent: Agent, session_id: str) -> None:
    """Close an agent that is no longer used, within the time limit. A cancelled turn does
    not cut the close short."""

    async def close() -> None:
        try:
            await asyncio.wait_for(agent.aclose(), REBUILD_TIMEOUT_S)
        except Exception:  # noqa: BLE001 - closing must not stop the turn
            logger.warning("Could not close an agent of chat %s", session_id, exc_info=True)

    task = asyncio.create_task(close())
    _closing.add(task)  # a task nothing holds can be collected before it ends
    task.add_done_callback(_closing.discard)
    await asyncio.shield(task)


def replace_prompt(agent: Agent) -> None:
    """``agent.system_prompt`` was replaced on a live agent: apply it from the next request."""
    head = agent.messages[0]
    if not appends(agent):
        agent.messages[0] = Message.system(agent.system_prompt)
        return
    record = head.prefix or {}
    history = agent.messages[1:]
    _load_offered(agent, record, history)
    _start_record(agent, history, record.get("rejected", []))
