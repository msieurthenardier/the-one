"""Why a reply stopped (sortie 30): normalization, the cut-off WARNING, the unfinished-block
drop rule and the one builder of an Anthropic ``Message`` from a final SDK message.

``Message.stop_reason`` is ``"max_tokens"`` or ``"context_window"`` only on a cut-off reply and
``None`` for every other reply. ``cut_off_reason`` is the one predicate every consumer uses.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from typing import Any, TypeVar

from the_one.llm._anthropic_append import block_order_of
from the_one.llm.base import Message, Role, ThinkingBlock, TokenUsage, ToolCall

logger = logging.getLogger(__name__)

T = TypeVar("T")

MAX_TOKENS = "max_tokens"
CONTEXT_WINDOW = "context_window"


def normalize_anthropic(raw: Any) -> str | None:
    """Anthropic ``stop_reason`` -> ``"max_tokens"`` / ``"context_window"`` / ``None``."""
    if raw == "max_tokens":
        return MAX_TOKENS
    if raw == "model_context_window_exceeded":
        return CONTEXT_WINDOW
    return None


def normalize_openai(raw: Any) -> str | None:
    """OpenAI-format ``finish_reason`` -> ``"max_tokens"`` for ``"length"``, else ``None``."""
    return MAX_TOKENS if raw == "length" else None


def cut_off_reason(msg: Message) -> str | None:
    """The reason a reply was cut off, only for an assistant message with no tool calls."""
    if msg.role != Role.ASSISTANT or msg.tool_calls:
        return None
    return msg.stop_reason


def turn_cut_off(messages: Sequence[Message], start: int) -> Message | None:
    """The turn's final assistant message when it was cut off, else ``None``.

    Walks ``messages[start:]`` back to the last assistant message; an earlier cut-off that
    carried tool calls (the loop continued) never counts.
    """
    for msg in reversed(messages[start:]):
        if msg.role == Role.ASSISTANT:
            return msg if cut_off_reason(msg) else None
    return None


def mark_step_limit(messages: Sequence[Message], steps: int) -> Message | None:
    """Record on the last message that its turn ended at the step limit (sortie 39 DD2).

    Call only when the turn that just ended set ``Agent.stopped_at_step_limit``: that flag is
    the proof, so there is no start index (a resume removes the sign-in placeholder before it
    adds the real result, so "the messages added since" can be empty). A system message is
    never marked. Returns the marked message, else ``None``.
    """
    if not messages or messages[-1].role == Role.SYSTEM:
        return None
    messages[-1].step_limit = steps
    return messages[-1]


def log_cut_off(
    provider_name: str,
    model: str,
    raw: Any,
    normalized: str,
    output_tokens: int | None,
) -> None:
    """The one WARNING per cut-off reply (DD3)."""
    what = (
        "filled the context window"
        if normalized == CONTEXT_WINDOW
        else "stopped at the output limit"
    )
    logger.warning(
        "%s: reply from model %r %s (raw %r, %s output tokens)",
        provider_name,
        model,
        what,
        raw,
        output_tokens if output_tokens is not None else "unknown",
    )


def _default_kind(block: Any) -> Any:
    if isinstance(block, str):
        return block
    if isinstance(block, dict):
        return block.get("type")
    return getattr(block, "type", None)


def drop_unfinished_blocks(
    blocks: Sequence[T], kind: Callable[[T], Any] = _default_kind
) -> list[T]:
    """The blocks of a cut-off reply that the model finished (DD2).

    A trailing tool call is removed, then everything after the last remaining tool call. With
    no tool call left, everything is kept. A block the model did not finish (a partial tool
    call's arguments, a thinking block's missing signature) is never replayed or run.
    """
    kept = list(blocks)
    if kept and kind(kept[-1]) == "tool_use":
        kept.pop()
    last_tool = max((i for i, b in enumerate(kept) if kind(b) == "tool_use"), default=None)
    if last_tool is not None:
        kept = kept[: last_tool + 1]
    return kept


def _cache_int(value: Any) -> int:
    """A cache count counts only when it is a real ``int``; None, missing or a test
    ``MagicMock`` count as 0 (sortie 14 DD2)."""
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _usage_from_sdk(u: Any) -> TokenUsage:
    """Map an SDK ``usage`` to ``TokenUsage`` (sortie 14 DD2).

    With caching on, the SDK's ``input_tokens`` is only the uncached remainder, so
    ``TokenUsage.input_tokens`` (the whole prompt, as every consumer reads it) is
    ``input + cache_creation + cache_read``. When both cache counts are 0 the SDK's
    raw ``input_tokens`` object is returned unchanged.
    """
    write = _cache_int(getattr(u, "cache_creation_input_tokens", None))
    read = _cache_int(getattr(u, "cache_read_input_tokens", None))
    raw_input = u.input_tokens
    if write == 0 and read == 0:
        return TokenUsage(input_tokens=raw_input, output_tokens=u.output_tokens)
    return TokenUsage(
        input_tokens=_cache_int(raw_input) + write + read,
        output_tokens=u.output_tokens,
        cache_read_tokens=read,
        cache_write_tokens=write,
    )


def message_from_sdk(final: Any, *, provider_name: str, model: str) -> Message:
    """Build the assistant ``Message`` from a final Anthropic SDK message (both the
    non-streaming response and the streaming ``get_final_message()``)."""
    raw = getattr(final, "stop_reason", None)
    reason = normalize_anthropic(raw)
    blocks = list(final.content)
    if reason is not None:
        blocks = drop_unfinished_blocks(blocks)

    content = ""
    tool_calls: list[ToolCall] = []
    # Signed thinking / redacted_thinking blocks in content order (replayed on the next request).
    thinking_blocks: list[ThinkingBlock] = []
    for block in blocks:
        if block.type == "text":
            content += block.text
        elif block.type == "tool_use":
            tool_calls.append(ToolCall(id=block.id, name=block.name, arguments=block.input))
        elif block.type == "thinking":
            thinking_blocks.append(
                ThinkingBlock(type="thinking", thinking=block.thinking, signature=block.signature)
            )
        elif block.type == "redacted_thinking":
            thinking_blocks.append(ThinkingBlock(type="redacted_thinking", data=block.data))

    usage = _usage_from_sdk(final.usage) if final.usage else None
    if reason is not None:
        log_cut_off(provider_name, model, raw, reason, usage.output_tokens if usage else None)
    msg = Message.assistant(
        content=content,
        tool_calls=tool_calls,
        usage=usage,
        thinking=thinking_blocks,
        stop_reason=reason,
    )
    msg.block_order = block_order_of(blocks)  # sortie 38: after the unfinished-block drop
    return msg
