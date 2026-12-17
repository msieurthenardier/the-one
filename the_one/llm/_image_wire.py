"""Tool images on the wire (sortie 29): which images a request carries, their shape for each
provider family, Claude's thinking rule and the one-time fall-back when a model rejects them.

Pure functions over ``list[Message]`` and built API dicts, no provider imports.

The window (DD5) is a rule applied when a request is built: only tool results after the last
``Role.USER`` message, only images that still hold ``data``. Anthropic sends the turn's first
20 stored images (the set only grows within a turn, so the turn's own signed thinking stays
valid); OpenAI-format and Ollama send the latest 4. Both stay inside one byte budget, a greedy
in-order prefix so a later image never flips an earlier one's decision.
"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from the_one.llm.base import Message, Role, StreamChunk, ToolImage

logger = logging.getLogger(__name__)

# Named budgets (DD5). The byte budget counts base64 characters, well under Anthropic's 32 MB
# request cap (user attachments count against it too).
WINDOW_BYTE_BUDGET = 16 * 1024 * 1024
ANTHROPIC_MAX_IMAGES = 20
OPEN_MAX_IMAGES = 4

_THINKING_TYPES = ("thinking", "redacted_thinking")


def is_empty_assistant_api(api_message: Any) -> bool:
    """The one "empty assistant" test (sortie 30 DD4, squawk 0367): an assistant API message
    whose content is an empty string, an empty list or a list of only thinking blocks. The
    API rejects the first two and a thinking-only list is no turn; such a message is never sent."""
    if not isinstance(api_message, dict) or api_message.get("role") != "assistant":
        return False
    content = api_message.get("content")
    if isinstance(content, str):
        return content == ""
    if isinstance(content, list):
        return all(isinstance(b, dict) and b.get("type") in _THINKING_TYPES for b in content)
    return False


def builds_empty_assistant(message: Message) -> bool:
    """``Message``-level twin of ``is_empty_assistant_api``: no text and no tool calls (its
    thinking, if any, is either dropped or sent alone, and is left out either way)."""
    return message.role == Role.ASSISTANT and not message.tool_calls and not message.content


# ``(provider identity, model)`` pairs a live request showed unable to take images
# (process-wide, never persisted; the ``_NO_THINKING_MODELS`` pattern).
_NO_IMAGE_MODELS: set[tuple[str, str]] = set()


def _clear_no_image_models() -> None:
    """Forget every model found unable to see images (tests)."""
    _NO_IMAGE_MODELS.clear()


# ---------------------------------------------------------------- the window (DD5)


def _last_user_index(messages: list[Message]) -> int:
    for i in range(len(messages) - 1, -1, -1):
        if messages[i].role == Role.USER:
            return i
    return -1


def _turn_images(messages: list[Message]) -> list[tuple[str, ToolImage]]:
    """Every tool image of the turn (after the last user message) with its call id, in order."""
    out: list[tuple[str, ToolImage]] = []
    for m in messages[_last_user_index(messages) + 1 :]:
        if m.role == Role.TOOL and m.tool_result is not None:
            out.extend((m.tool_result.tool_call_id, im) for im in m.tool_result.images)
    return out


def window(messages: list[Message], *, policy: str) -> dict[str, list[ToolImage]]:
    """The images this request carries, by tool call id. ``policy`` is ``"anthropic"``
    (stored images only, the turn's first 20) or ``"open"`` (the latest 4, stored or not).

    An image rejected earlier in the turn (``withheld``) makes the rest of the turn image-free.
    """
    turn = _turn_images(messages)
    if any(im.withheld for _, im in turn):
        return {}
    cands = [(cid, im) for cid, im in turn if im.data is not None]
    if policy == "anthropic":
        cands = [(cid, im) for cid, im in cands if im.stored][:ANTHROPIC_MAX_IMAGES]
    else:
        cands = cands[-OPEN_MAX_IMAGES:]
    out: dict[str, list[ToolImage]] = {}
    used = 0
    for cid, im in cands:
        used += len(im.data or "")
        if used > WINDOW_BYTE_BUDGET:
            break
        out.setdefault(cid, []).append(im)
    return out


def mark_withheld(messages: list[Message]) -> None:
    """After an Anthropic request succeeded only without its images: flag them (in memory,
    ``data`` kept) so the rest of the turn is image-free and matches what the model saw."""
    for images in window(messages, policy="anthropic").values():
        for im in images:
            im.withheld = True


# ---------------------------------------------------------------- Anthropic shape (DD7)


def anthropic_tool_result_content(content: str, images: list[ToolImage] | None) -> Any:
    """A ``tool_result`` block's ``content``: the plain string, or text plus image blocks."""
    if not images:
        return content
    return [{"type": "text", "text": content}] + [
        {
            "type": "image",
            "source": {"type": "base64", "media_type": im.media_type, "data": im.data},
        }
        for im in images
    ]


def _image_results(api_message: dict[str, Any]) -> list[dict[str, Any]]:
    content = api_message.get("content")
    if api_message.get("role") != "user" or not isinstance(content, list):
        return []
    return [
        b
        for b in content
        if isinstance(b, dict)
        and b.get("type") == "tool_result"
        and isinstance(b.get("content"), list)
        and any(isinstance(c, dict) and c.get("type") == "image" for c in b["content"])
    ]


def has_image_blocks(api_messages: list[dict[str, Any]]) -> bool:
    return any(_image_results(m) for m in api_messages)


def strip_image_blocks(api_messages: list[dict[str, Any]], error_text: str) -> bool:
    """Replace each image-bearing ``tool_result`` content with its text, in place, when the
    request is the turn's first with images (no assistant message follows the first image
    result) and the failure is not a context-length message. True when something changed."""
    first = next((i for i, m in enumerate(api_messages) if _image_results(m)), None)
    if first is None or is_context_length_message(error_text):
        return False
    if any(m.get("role") == "assistant" for m in api_messages[first + 1 :]):
        return False
    for m in api_messages:
        for block in _image_results(m):
            texts = [c.get("text", "") for c in block["content"] if c.get("type") == "text"]
            block["content"] = "".join(texts)
    return True


# ---------------------------------------------------------------- thinking rule (DD6)


def has_earlier_images(messages: list[Message]) -> bool:
    """True when a tool result before the last user message has image metadata (bytes or not)."""
    cut = _last_user_index(messages)
    return any(
        m.role == Role.TOOL and m.tool_result is not None and m.tool_result.images
        for m in messages[: max(cut, 0)]
    )


def unclosed_after_images(messages: list[Message]) -> bool:
    """DD6 fires and the message just before the last user message is a tool result (a turn
    that ended at the step limit, or a cancel): such a turn goes without ``thinking``."""
    cut = _last_user_index(messages)
    if cut < 1 or not has_earlier_images(messages):
        return False
    before = [m for m in messages[:cut] if m.role != Role.SYSTEM]
    while before and builds_empty_assistant(before[-1]):  # left out of the request (DD4)
        before.pop()
    return bool(before) and before[-1].role == Role.TOOL


def drop_earlier_thinking(
    messages: list[Message], api_messages: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """DD6: when any tool result before the last user message has images, replay no thinking
    block from an assistant message before that user message. ``messages`` are the non-system
    messages ``api_messages`` were built from, one for one. A message left with nothing (a
    thinking-only assistant message, or the empty string it builds when thinking is off) is
    dropped, never sent empty."""
    if not has_earlier_images(messages):
        return api_messages
    cut = _last_user_index(messages)
    out: list[dict[str, Any]] = []
    for i, (m, api) in enumerate(zip(messages, api_messages)):
        if i < cut and m.role == Role.ASSISTANT and m.thinking:
            content = api.get("content")
            if isinstance(content, list):
                kept = [b for b in content if b.get("type") not in _THINKING_TYPES]
                api = {**api, "content": kept}
            if is_empty_assistant_api(api):
                continue
        out.append(api)
    return out


# ---------------------------------------------------------------- OpenAI-format shape (DD7)


def image_user_message(images: list[ToolImage], *, native: bool) -> dict[str, Any]:
    """The extra user message that carries tool images for providers whose tool messages are
    text-only: a line naming the image ids, then the images."""
    text = "Images from the tool results above: " + ", ".join(im.id for im in images) + "."
    if native:
        return {"role": "user", "content": text, "images": [im.data for im in images]}
    parts: list[dict[str, Any]] = [{"type": "text", "text": text}]
    parts.extend(
        {"type": "image_url", "image_url": {"url": f"data:{im.media_type};base64,{im.data}"}}
        for im in images
    )
    return {"role": "user", "content": parts}


def openai_messages(
    messages: list[Message],
    to_api: Callable[[Message], dict[str, Any]],
    images: dict[str, list[ToolImage]] | None,
    *,
    native: bool = False,
) -> list[dict[str, Any]]:
    """Map each message with the provider's own ``to_api``, adding one user image message after
    each run of tool messages that has window images. Without images this is exactly
    ``[to_api(m) for m in messages]``."""
    out: list[dict[str, Any]] = []
    pending: list[ToolImage] = []
    for m in messages:
        if pending and m.role != Role.TOOL:
            out.append(image_user_message(pending, native=native))
            pending = []
        out.append(to_api(m))
        if m.role == Role.TOOL and m.tool_result is not None:
            pending.extend((images or {}).get(m.tool_result.tool_call_id, []))
    if pending:
        out.append(image_user_message(pending, native=native))
    return out


# ---------------------------------------------------------------- fall-back (DD7)

_CONTEXT_LENGTH_RE = re.compile(
    r"context[ _-]?(length|window|size)|maximum context|too many tokens|prompt is too long"
    r"|token limit|exceeds? the (maximum|limit)|reduce the length",
    re.IGNORECASE,
)
_IMAGE_INPUT_RE = re.compile(r"image|modalit", re.IGNORECASE)


def is_context_length_message(message: str) -> bool:
    return bool(_CONTEXT_LENGTH_RE.search(message))


def is_image_rejection(
    status: int | None, message: str, *, ollama: bool = False, openrouter: bool = False
) -> bool:
    """Whether an HTTP failure is plausibly "this model can't take images". Never for a
    context-length message, a connection error or timeout (``status`` None), or the statuses
    401, 403, 404, 408, 409, 429, 503 and 529 (404 only for OpenRouter, and only when its
    message mentions image or modality input)."""
    if status is None or is_context_length_message(message):
        return False
    if status in (400, 415, 422):
        return True
    if status == 500 and ollama:
        return True
    return status == 404 and openrouter and bool(_IMAGE_INPUT_RE.search(message))


def status_and_message(exc: BaseException) -> tuple[int | None, str]:
    status = getattr(exc, "status_code", None)
    if not isinstance(status, int):
        status = getattr(getattr(exc, "response", None), "status_code", None)
    return (status if isinstance(status, int) else None), str(exc)


def first_image_request(messages: list[Message]) -> bool:
    """True when an image-bearing tool result of the turn exists and no assistant message
    follows the first one: once a request with images has succeeded, a later failure is not
    about capability (and stripping images before the turn's own thinking would break it)."""
    seen = False
    for m in messages[_last_user_index(messages) + 1 :]:
        if seen:
            if m.role == Role.ASSISTANT:
                return False
        elif m.role == Role.TOOL and m.tool_result is not None:
            seen = any(im.data is not None for im in m.tool_result.images)
    return seen


Capabilities = Callable[[], Awaitable["frozenset[str] | None"]]


async def _open_images(
    messages: list[Message], key: tuple[str, str], capabilities: Capabilities | None
) -> tuple[dict[str, list[ToolImage]], bool]:
    """The window for an OpenAI-format or Ollama request, and whether the provider reported
    vision. A remembered model, or one whose known capabilities lack ``vision``, gets none."""
    if key in _NO_IMAGE_MODELS:
        return {}, False
    images = window(messages, policy="open")
    if not images or capabilities is None:
        return images, False
    caps = await capabilities()
    if caps is None:
        return images, False
    if "vision" not in caps:
        return {}, False
    return images, True


def _qualifies(exc: Exception, messages: list[Message], key: tuple[str, str]) -> bool:
    """``key[0]`` is ``"<provider name>|<base url>"``; the name picks the provider's extra
    triggers (Ollama's 500, OpenRouter's image 404)."""
    kind = key[0].split("|")[0]
    status, text = status_and_message(exc)
    ok = is_image_rejection(status, text, ollama=kind == "ollama", openrouter=kind == "openrouter")
    return ok and first_image_request(messages)


def _remember(key: tuple[str, str], vision: bool, exc: Exception) -> None:
    logger.warning("model %r rejected image input (%s); retried without images", key[1], exc)
    if not vision:
        _NO_IMAGE_MODELS.add(key)


async def complete_with_fallback(
    once: Callable[[dict[str, list[ToolImage]]], Awaitable[Any]],
    messages: list[Message],
    *,
    key: tuple[str, str],
    capabilities: Capabilities | None = None,
) -> Any:
    """Run ``once(images)`` with the window; when the request fails as an image rejection on
    the turn's first image request, run it once more with ``{}`` and remember the model."""
    images, vision = await _open_images(messages, key, capabilities)
    if not images:
        return await once({})
    try:
        return await once(images)
    except Exception as exc:
        if not _qualifies(exc, messages, key):
            raise
        result = await once({})
        _remember(key, vision, exc)
        return result


async def stream_with_fallback(
    once: Callable[[dict[str, list[ToolImage]]], AsyncIterator[StreamChunk]],
    messages: list[Message],
    *,
    key: tuple[str, str],
    capabilities: Capabilities | None = None,
) -> AsyncIterator[StreamChunk]:
    """``complete_with_fallback`` for a stream: the retry happens only while no chunk has
    been yielded."""
    images, vision = await _open_images(messages, key, capabilities)
    if not images:
        async for chunk in once({}):
            yield chunk
        return
    yielded = False
    try:
        async for chunk in once(images):
            yielded = True
            yield chunk
        return
    except Exception as exc:
        if yielded or not _qualifies(exc, messages, key):
            raise
        failure = exc
    async for chunk in once({}):
        yield chunk
    _remember(key, vision, failure)
