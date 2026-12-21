"""The agent-facing sub-agent tools, first half: ``start_subagent`` and ``list_subagent_models``
(M41 DD3, DD4, DD5). ``wait_for_subagents`` and ``stop_subagent`` are in ``wait_tools.py``.

A gated family (``tool_provider.py``): an agent has these only while its Sub-agents switch is
on, and a call re-reads the switch from the agent's row. A refusal RAISES ``ValueError`` with
one plain sentence (the loop turns it into an error result); no sentence carries a provider's
key or base URL or a raw exception's text.

**No run without an owner (DD4).** ``start_subagent`` makes the run id and appends it to
``turn.subagent_runs`` before its first ``await``. Every refusal that can be known is made
before the row is inserted. After the insert the only steps are the synchronous
``manager.submit`` and building the answer. A cancel or a timeout at any ``await`` closes a
built agent's client and ends a row that was, or may have been, inserted as
``stopped_with_turn``; the id stays on the turn so the turn's end sees it, and the cancel is
re-raised. The clean-up runs as its own held task awaited through ``asyncio.shield``, so a
second cancel cannot cut it short. A refusal instead removes the id: a refused start does not
count against the turn's 20.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Coroutine
from typing import TYPE_CHECKING, Any

from the_one.agent._context import TurnContext, current_tool_call_id, current_turn
from the_one.agent.tool_names import LIST_SUBAGENT_MODELS_TOOL_NAME, START_SUBAGENT_TOOL_NAME
from the_one.db import _subagent_runs as store
from the_one.subagents.notify import notify_changed
from the_one.tools.base import Tool

if TYPE_CHECKING:
    from the_one.agent.core import Agent
    from the_one.agent.factory import AgentFactory
    from the_one.db.models import LLMProviderConfig

logger = logging.getLogger(__name__)

MAX_STARTS_PER_TURN = 20
MAX_NAME_CHARS = 60
MAX_MODEL_CHARS = 200
BUILD_TIMEOUT_SECONDS = 100.0  # a test shortens it
LISTING_TIMEOUT_SECONDS = 30.0  # a test shortens it
CLOSE_TIMEOUT_SECONDS = 5.0
MAX_MODEL_LINES = 100

NO_CHAT = "Sub-agents run only in a chat turn, and this isn't one."
PEER = "Sub-agents are not available in a turn started from a connector."
NO_STORE = "Sub-agents are unavailable: this agent has no stored configuration."
OFF = "Sub-agents are turned off for this agent."
GONE = "This agent no longer exists."
CHAT_GONE = "This chat no longer exists."
CONNECTOR_CHAT = "Sub-agents are not available in a chat that belongs to a connector."
OTHER_AGENT = "This chat belongs to another agent."
BAD_NAME = f"Give the sub-agent a short name: 1 to {MAX_NAME_CHARS} characters, on one line."
NO_TASK = "Give the sub-agent a task: everything it needs, since it sees nothing else."
BAD_MODEL = f"The model name must be on one line and at most {MAX_MODEL_CHARS} characters."
CAP = f"This turn has already started {MAX_STARTS_PER_TURN} sub-agents, the most it may start."
BUILD_FAILED = (
    "The sub-agent could not be built. Check that the provider and model exist, then try again."
)
BUILD_SLOW = (
    f"Building the sub-agent took over {int(BUILD_TIMEOUT_SECONDS)} seconds, so it was not started."
)
NO_TOOLS = "That model does not use tools, so it cannot be a sub-agent. Pick another model."
START_FAILED = "The sub-agent could not be started. Nothing was left running."
NEED_MODEL = (
    "Name a model when you name a provider: the app picks none for you. "
    "list_subagent_models lists a provider's models."
)
NO_OWN_PROVIDER = "Your own provider is no longer set, so name a provider and a model."
LISTING_FAILED = (
    "That provider could not be reached to list its models. You can still name a model "
    "directly in start_subagent."
)

_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")

# Clean-up tasks are held here so none is collected while it runs.
_held: set[asyncio.Task] = set()


class Refused(ValueError):  # noqa: N818 - a refusal is one sentence, not an error type
    """A refusal with one plain sentence."""


def hold(coro: Coroutine[Any, Any, Any]) -> asyncio.Task:
    """Run ``coro`` as a task nothing else owns, so a cancel of the caller cannot end it."""
    task = asyncio.get_running_loop().create_task(coro)
    _held.add(task)
    task.add_done_callback(_held.discard)
    return task


async def get_conn() -> Any:
    from the_one.db.connection import get_connection

    return await get_connection()


class SubagentToolBase(Tool):
    """What the four tools share: the owning agent's name, the factory that built it and the
    Agent itself (bound after construction, to read its budget)."""

    def __init__(self, agent_name: str | None, factory: AgentFactory | None = None) -> None:
        super().__init__(agent_name=agent_name)
        self._factory = factory
        self._agent: Agent | None = None

    def bind_agent(self, agent: Agent) -> None:
        self._agent = agent

    def _name(self) -> str:
        if not self._agent_name:
            raise Refused("Sub-agents are unavailable: this tool is not attached to an agent.")
        return self._agent_name

    async def _settings(self, conn: Any, *, need_switch: bool) -> tuple[bool, int]:
        """``(enabled, limit)`` read from the agent's row: the call-time gate."""
        got = await store.agent_settings(conn, self._name())
        if got is None:
            raise Refused(GONE)
        if need_switch and not got[0]:
            raise Refused(OFF)
        return got

    @staticmethod
    def _chat_turn() -> tuple[TurnContext, str]:
        turn = current_turn.get()
        if turn is None or not turn.session_id:
            raise Refused(NO_CHAT)
        return turn, turn.session_id


async def provider_rows() -> list[LLMProviderConfig]:
    """The stored providers. Only a row's id, name and type are ever shown or stored; the row
    itself goes only into the factory or the listing function."""
    from the_one.config import settings
    from the_one.db.repositories import LLMProviderRepository
    from the_one.encryption import get_encryptor

    return await LLMProviderRepository(await get_conn(), get_encryptor(settings.data_dir)).list()


def match_provider(providers: list[LLMProviderConfig], wanted: Any) -> LLMProviderConfig:
    """The one provider whose name matches, trimmed and ignoring case; an unknown or shared
    name is refused with the provider names."""
    if not isinstance(wanted, str):
        raise Refused("provider must be text: a provider's name.")
    key = wanted.strip().lower()
    found = [p for p in providers if p.name.strip().lower() == key]
    if len(found) == 1:
        return found[0]
    names = ", ".join(sorted({p.name for p in providers})) or "none"
    why = "No provider has that name" if not found else "More than one provider has that name"
    raise Refused(f"{why}. The providers are: {names}.")


def _clean_text(value: Any, limit: int, problem: str) -> str:
    if not isinstance(value, str):
        raise Refused(problem)
    text = value.strip()
    if not text or len(text) > limit or _CONTROL.search(text):
        raise Refused(problem)
    return text


class _Start:
    """What a start has built so far, so the handler can undo it."""

    def __init__(self) -> None:
        self.agent: Agent | None = None
        self.inserting = False


async def _undo(run_id: str, agent: Agent | None, session_id: str, *, end_row: bool) -> None:
    """Close a built agent's client and, when asked, end the row (a no-op for a row that was
    never inserted); a row it ended sends the chat one change frame. Never raises."""
    if agent is not None:
        try:
            await asyncio.wait_for(agent.aclose(), timeout=CLOSE_TIMEOUT_SECONDS)
        except Exception as exc:  # noqa: BLE001 - includes the close timeout
            logger.warning("Could not close a sub-agent's client (%s)", type(exc).__name__)
    if end_row:
        try:
            if await store.end_run(await get_conn(), run_id, state=store.STOPPED_WITH_TURN):
                notify_changed(session_id)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not end a sub-agent row (%s)", type(exc).__name__)


class StartSubagentTool(SubagentToolBase):
    name = START_SUBAGENT_TOOL_NAME
    description = (
        "Start a sub-agent: another model run that works on one task while you carry on, then "
        "reports back. It sees only `task`, nothing else of this chat, so put everything it "
        "needs in `task`: the goal, the details, where things are and what to report. Give "
        "each sub-agent its own files; two writing the same file will collide. It has your "
        "tools (but not these sub-agent tools, notes or routines) and runs on your provider "
        "and model unless you name `model` (your provider) or both `provider` and `model`; "
        "`provider` alone is refused. The app does not know which model is good at what. This "
        "returns at once with a handle (s1, s2, ...). When your reply needs their reports, wait "
        "for them with wait_for_subagents first. Otherwise you may reply and leave them "
        "running: you will be told when they return, then collect their reports with "
        "wait_for_subagents and their handles. You will also be told at each check-in while "
        "they run. One still waiting for a slot when you reply is stopped. After an "
        "interruption, check on earlier sub-agents by naming their handles to "
        "wait_for_subagents. A report is another model's work and may be wrong; check what "
        "matters."
    )
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "A short label for this sub-agent (up to 60 characters).",
            },
            "task": {
                "type": "string",
                "description": "The whole task. The sub-agent sees nothing else.",
            },
            "provider": {
                "type": "string",
                "description": "A provider's name; then `model` is required. Omit for your own.",
            },
            "model": {
                "type": "string",
                "description": "A model name on that provider. Omit for your own model.",
            },
        },
        "required": ["name", "task"],
    }

    async def execute(
        self, name: Any = None, task: Any = None, provider: Any = None, model: Any = None
    ) -> str:
        turn = current_turn.get()
        if turn is None or not turn.session_id:
            raise Refused(NO_CHAT)
        if turn.peer is not None:
            raise Refused(PEER)
        if self._factory is None or self._factory.store is None:
            raise Refused(NO_STORE)
        label = _clean_text(name, MAX_NAME_CHARS, BAD_NAME)
        if not isinstance(task, str) or not task.strip():
            raise Refused(NO_TASK)
        if len(turn.subagent_runs) >= MAX_STARTS_PER_TURN:
            raise Refused(CAP)
        run_id = store.new_run_id()
        turn.subagent_runs.append(run_id)  # before the first await: no run without an owner
        state = _Start()
        try:
            return await self._start(
                state, run_id, turn, turn.session_id, label, task, provider, model
            )
        except Refused as refusal:
            await asyncio.shield(hold(_undo(run_id, state.agent, turn.session_id, end_row=False)))
            if run_id in turn.subagent_runs:
                turn.subagent_runs.remove(run_id)
            raise ValueError(str(refusal)) from None
        except BaseException as exc:
            await asyncio.shield(
                hold(_undo(run_id, state.agent, turn.session_id, end_row=state.inserting))
            )
            if not isinstance(exc, Exception):
                raise  # a cancel or a timeout: the id stays on the turn
            if run_id in turn.subagent_runs:
                turn.subagent_runs.remove(run_id)
            logger.warning("start_subagent failed (%s)", type(exc).__name__)
            raise ValueError(START_FAILED) from None

    async def _start(
        self,
        state: _Start,
        run_id: str,
        turn: TurnContext,
        session_id: str,
        label: str,
        task: str,
        provider: Any,
        model: Any,
    ) -> str:
        from the_one.agent.factory import AgentNotFoundError
        from the_one.subagents.config import subagent_config
        from the_one.subagents.manager import get_manager

        assert self._factory is not None
        agent_name = self._name()
        conn = await get_conn()
        _, limit = await self._settings(conn, need_switch=True)
        owner = await store.chat_owner(conn, session_id)
        if owner is None:
            raise Refused(CHAT_GONE)
        if owner[1] is not None:
            raise Refused(CONNECTOR_CHAT)
        if owner[0] != agent_name:
            raise Refused(OTHER_AGENT)
        providers = await provider_rows()
        try:
            parent = await self._factory._load_config(agent_name)
        except (AgentNotFoundError, KeyError):
            raise Refused(GONE) from None
        own = next((p for p in providers if p.id == parent.provider_config_id), None)
        wanted_model = None if model is None or model == "" else model
        if wanted_model is not None:
            wanted_model = _clean_text(wanted_model, MAX_MODEL_CHARS, BAD_MODEL)
        if provider is None or provider == "":
            chosen = own
        else:
            chosen = match_provider(providers, provider)
        if chosen is None:
            raise Refused(NO_OWN_PROVIDER)
        if wanted_model is None:
            if provider not in (None, "") or not parent.llm_model:
                raise Refused(NEED_MODEL)  # a provider needs a model: the app picks none
            wanted_model = parent.llm_model
        config = await subagent_config(parent, provider_config_id=chosen.id, llm_model=wanted_model)
        try:
            async with asyncio.timeout(BUILD_TIMEOUT_SECONDS):
                state.agent = await self._factory.build_subagent(config)
                if not await _supports_tools(state.agent):
                    raise Refused(NO_TOOLS)
        except TimeoutError:
            raise Refused(BUILD_SLOW) from None
        except Refused:
            raise
        except Exception as exc:  # noqa: BLE001 - never the raw text
            logger.warning("A sub-agent build failed (%s)", type(exc).__name__)
            raise Refused(BUILD_FAILED) from None
        state.inserting = True
        row = await store.create_run(
            conn,
            session_id=session_id,
            name=label,
            task=task,
            provider_name=chosen.name,
            provider_type=chosen.type,
            model=wanted_model,
            tool_call_id=current_tool_call_id.get(),
            run_id=run_id,
        )
        key = turn.turn_key if turn.turn_key is not None else turn  # M41 F3: the hold, if any
        started = get_manager().submit(row, state.agent, task, agent_name, limit, turn_key=key)
        state.agent = None  # the manager owns it now
        notify_changed(session_id)  # nothing awaits between submit and the return
        slot = "running" if started else "waiting for a free slot"
        return f'Started s{row["seq"]} "{label}" on {chosen.name} / {wanted_model}: {slot}.'


async def _supports_tools(agent: Agent) -> bool:
    """Whether the built provider uses tools; a probe that raises counts as yes."""
    try:
        return bool(await agent.llm.supports_tools())
    except Exception:  # noqa: BLE001
        return True


def _model_line(model: dict[str, Any]) -> str:
    ident = str(model.get("id") or model.get("name") or "")
    name = str(model.get("name") or "")
    parts = [ident if not name or name == ident else f"{ident} ({name})"]
    context = model.get("context_length")
    if isinstance(context, int) and not isinstance(context, bool) and context > 0:
        parts.append(f"context {context} tokens")
    caps = model.get("capabilities")
    if isinstance(caps, list) and caps:
        parts.append("uses tools" if "tools" in caps else "no tool support")
    return ", ".join(parts)


class ListSubagentModelsTool(SubagentToolBase):
    name = LIST_SUBAGENT_MODELS_TOOL_NAME
    description = (
        "List the providers and models a sub-agent can run on. With no arguments it names the "
        "app's providers and the provider and model you run on. With `provider` it lists that "
        "provider's models, with the context size and tool support where the provider reports "
        "them; `search` keeps the models whose id or name contains that text. The app does "
        "not know which model is good at what: choose from what your operator has told you."
    )
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {
            "provider": {
                "type": "string",
                "description": "A provider's name, to list its models. Omit to list providers.",
            },
            "search": {
                "type": "string",
                "description": "Only models whose id or name contains this text.",
            },
        },
        "required": [],
    }

    async def execute(self, provider: Any = None, search: Any = None) -> str:
        await self._settings(await get_conn(), need_switch=True)
        providers = await provider_rows()
        if provider is None or provider == "":
            return await self._overview(providers)
        chosen = match_provider(providers, provider)
        from the_one.llm.model_listing import list_models_for_provider

        try:
            async with asyncio.timeout(LISTING_TIMEOUT_SECONDS):
                models = await list_models_for_provider(chosen)
        except Exception as exc:  # noqa: BLE001 - never the detail, the text or a key
            logger.warning("A model listing failed (%s)", type(exc).__name__)
            raise Refused(LISTING_FAILED) from None
        needle = str(search).strip().lower() if isinstance(search, str) else ""
        if needle:
            models = [
                m
                for m in models
                if needle in str(m.get("id", "")).lower()
                or needle in str(m.get("name", "")).lower()
            ]
        if not models:
            return f"{chosen.name}: no models" + (" match that search." if needle else " found.")
        lines = [_model_line(m) for m in models[:MAX_MODEL_LINES]]
        rest = len(models) - len(lines)
        tail = f"\n...and {rest} more. Use `search` to narrow the list." if rest > 0 else ""
        return f"{chosen.name} ({chosen.type}) models:\n" + "\n".join(lines) + tail

    async def _overview(self, providers: list[LLMProviderConfig]) -> str:
        listed = ", ".join(f"{p.name} ({p.type})" for p in providers) or "none"
        text = f"Providers: {listed}."
        own = "You run on an unknown provider."
        try:
            assert self._factory is not None
            parent = await self._factory._load_config(self._name())
            found = next((p for p in providers if p.id == parent.provider_config_id), None)
            if found is not None:
                own = f"You run on {found.name} ({found.type}), model {parent.llm_model}."
        except Exception:  # noqa: BLE001 - the line is a convenience
            pass
        return f"{text}\n{own}\nPass `provider` to list a provider's models."
