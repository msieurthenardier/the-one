"""Tool changes in the middle of a chat (sortie 38).

On a model that takes them, a chat keeps the tool list of its first request
(``messages[0].prefix``) and every later difference is stored in ``tool_changes`` on the
message that ended the request, as ``{"add": schema}`` or ``{"remove": name}`` in our own
schema format. This module reads that state, turns the changes into the API's mid-chat
system messages, and handles an endpoint or a definition that the API refuses.

Pure helpers over ``list[Message]`` and request dicts; no provider or agent import.
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
import re
from collections.abc import Callable
from typing import Any

from the_one.llm._schema_sanitize import UnsanitizableToolSchema
from the_one.llm.base import Message, Role

logger = logging.getLogger(__name__)

INLINE_BETA = "inline-tools-2026-09-15"

Convert = Callable[[dict[str, Any]], dict[str, Any]]

# ``(provider name, model)`` pairs whose endpoint refused mid-chat tool messages
# (process-wide, never persisted).
_NO_INLINE: set[tuple[str, str]] = set()

_TOOLS_PATH_RE = re.compile(r"\btools\.(\d+)\.")
_BLOCK_PATH_RE = re.compile(r"\bmessages\.(\d+)\.content\.(\d+)")
_REFUSAL_WORDS = ("not supported", "not permitted", "not enabled", "not allowed", "unexpected")
_REFUSED_SHAPES = ("tool_addition", "tool_removal", "role")
_DEFINITION_WORDS = ("input_schema", "definition")


def clear_no_inline() -> None:
    """Forget every endpoint that refused mid-chat tool messages (tests)."""
    _NO_INLINE.clear()


def inline_refused(provider: str, model: str) -> bool:
    return (provider, model) in _NO_INLINE


def remember_refusal(provider: str, model: str) -> None:
    _NO_INLINE.add((provider, model))


# ---------------------------------------------------------------- stored state


def definition_of(schema: dict[str, Any]) -> dict[str, Any]:
    """An independent copy of a tool schema, the three fields a definition is made of."""
    return copy.deepcopy(
        {key: schema[key] for key in ("name", "description", "parameters") if key in schema}
    )


def definition_hash(schema: dict[str, Any]) -> str:
    text = json.dumps(definition_of(schema), sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def _apply(state: dict[str, Any], change: dict[str, Any], make: Callable) -> None:
    if "add" in change:
        made = make(change["add"])
        if made is not None:
            state[change["add"]["name"]] = made
    else:
        state.pop(change.get("remove"), None)


def offered_tools(first: list[dict], messages: list[Message]) -> dict[str, dict]:
    """The tools on offer now: the first list with every stored change applied in order."""
    state = {s["name"]: s for s in first}
    for m in messages:
        for change in m.tool_changes or ():
            _apply(state, change, lambda s: s)
    return state


def ever_offered(first: list[dict], messages: list[Message]) -> list[str]:
    names = [s["name"] for s in first]
    for m in messages:
        names.extend(c["add"]["name"] for c in m.tool_changes or () if "add" in c)
    return list(dict.fromkeys(names))


# ---------------------------------------------------------------- the request


def _converted(convert: Convert, schema: dict[str, Any]) -> dict[str, Any] | None:
    try:
        return convert(schema)
    except UnsanitizableToolSchema as exc:
        logger.warning(
            "Dropping tool %r from Anthropic request: unsanitizable input_schema (%s)",
            schema.get("name", "<unnamed>"),
            exc.reason,
        )
        return None


def _system_message(before: dict[str, dict], after: dict[str, dict]) -> dict[str, Any] | None:
    blocks: list[dict[str, Any]] = [
        {"type": "tool_removal", "tool": {"type": "tool_reference", "name": name}}
        for name in before
        if name not in after
    ]
    blocks += [
        {"type": "tool_addition", "tool": {"type": "tool_definition", "definition": definition}}
        for name, definition in after.items()
        if before.get(name) != definition
    ]
    return {"role": "system", "content": blocks} if blocks else None


def weave(
    entries: list[tuple[dict[str, Any], list[dict] | None]],
    sent_tools: list[dict[str, Any]],
    convert: Convert,
    *,
    inline: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """``(messages, tools)`` of a request whose stored messages carry tool changes.

    ``entries`` are the API messages that will be sent, each with its stored changes. With
    ``inline``, the changes between two replies become one system message, just before the
    next reply or at the end, holding the net difference from what was really sent; ``tools``
    stays ``sent_tools``. Without it, no system message is added and ``tools`` is the current
    full list.
    """
    offered = {t["name"]: t for t in sent_tools}
    state = dict(offered)
    out: list[dict[str, Any]] = []

    def flush() -> None:
        nonlocal offered
        if inline:
            message = _system_message(offered, state)
            if message is not None:
                out.append(message)
            offered = dict(state)

    for api, changes in entries:
        if api.get("role") == "assistant":
            flush()
        out.append(api)
        for change in changes or ():
            _apply(state, change, lambda s: _converted(convert, s))
    flush()
    return out, sent_tools if inline else list(state.values())


# ---------------------------------------------------------------- refusals


def refuses_inline(text: str, *, mapped: bool) -> bool:
    """Whether a lowercased 400 refuses mid-chat tool messages as such."""
    if INLINE_BETA.split("-2026")[0] in text:
        return True
    return (
        not mapped
        and any(shape in text for shape in _REFUSED_SHAPES)
        and any(word in text for word in _REFUSAL_WORDS)
    )


def named_definition(text: str, kwargs: dict[str, Any]) -> dict[str, Any] | None:
    """The sent definition a 400 points at (``tools.N`` or ``messages.N.content.M``)."""
    tools = kwargs.get("tools") or []
    match = _TOOLS_PATH_RE.search(text)
    if match and "cache_control" not in text and int(match.group(1)) < len(tools):
        return tools[int(match.group(1))]
    match = _BLOCK_PATH_RE.search(text)
    if not match or not ("input_schema" in text or "definition." in text):
        return None
    try:
        block = kwargs["messages"][int(match.group(1))]["content"][int(match.group(2))]
        return block["tool"]["definition"]
    except (IndexError, KeyError, TypeError):
        return None


def _since_last_reply(messages: list[Message]) -> list[Message]:
    start = max((i for i, m in enumerate(messages) if m.role == Role.ASSISTANT), default=0)
    return messages[start + 1 :]


def reject(
    messages: list[Message], text: str, sent: dict[str, Any] | None, convert: Convert
) -> tuple[list[str], bool]:
    """Take a definition the API refused out of the stored chat and remember it.

    ``sent`` is the definition the error named; without one, an error about a definition
    takes every addition since the last reply (a removal keeps being sent), and any other
    error takes nothing. Returns the names rejected and whether the first tool list changed.
    Works in place, so the list the caller passes as ``tools`` loses the definition too.
    """
    record = messages[0].prefix if messages else None
    if not record or "tools" not in record:
        return [], False
    rejected: dict[tuple[str, str], None] = {}

    def refused(schema: dict[str, Any]) -> bool:
        if sent is None or schema.get("name") != sent.get("name"):
            return False
        if _converted(convert, schema) != sent:
            return False
        rejected[(schema["name"], definition_hash(schema))] = None
        return True

    first_changed = False
    if sent is not None:
        kept = [s for s in record["tools"] if not refused(s)]
        first_changed = len(kept) != len(record["tools"])
        record["tools"][:] = kept
        for m in messages:
            if m.tool_changes:
                left = [c for c in m.tool_changes if not ("add" in c and refused(c["add"]))]
                m.tool_changes = left or None
    elif any(word in text for word in _DEFINITION_WORDS):
        for m in _since_last_reply(messages):
            removals = []
            for change in m.tool_changes or ():
                if "add" in change:
                    rejected[(change["add"]["name"], definition_hash(change["add"]))] = None
                else:
                    removals.append(change)
            m.tool_changes = removals or None
    record["rejected"] = [
        *record.get("rejected", []),
        *({"name": name, "hash": mark} for name, mark in rejected),
    ]
    return [name for name, _ in rejected], first_changed
