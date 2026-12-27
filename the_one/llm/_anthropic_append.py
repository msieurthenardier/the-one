"""Claude's "bound to a different conversation" check (sortie 38): which models run it, the
request shape that asks for the error, reply order, and recovery.

The API ties a thinking block to the system prompt, the tools, every earlier message, the
earlier content of its own reply and the previous thinking block. A request that changed any
of those is refused. Recovery marks all earlier thinking ``thinking_withheld`` (stored with
the chat, never sent again; the transcript still shows it), rebuilds the request with the
same converter later requests use, and sends it once more.

Pure helpers over ``list[Message]`` and request kwargs; no provider import.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from the_one.llm import _anthropic_tools, _image_wire
from the_one.llm.base import Message, Role

if TYPE_CHECKING:  # pragma: no cover
    from the_one.llm.anthropic_provider import AnthropicProvider

logger = logging.getLogger(__name__)

# Asks for an error, never a silent drop, when a thinking block no longer matches.
BINDING_BETA = "thinking-binding-controls-2026-08-01"

_MISMATCH_TEXT = "bound to a different conversation"
_BINDING_REFUSAL_TEXTS = ("thinking-binding-controls", "block_binding")
# A backstop on one request's retries: each must change the request for good, and a real chain
# is a few (one per refused definition at most).
MAX_RETRIES = 50

_VERSION_RE = re.compile(r"^claude-([a-z]+)-(\d+)(?:-(\d{1,3}))?(?:-(?:\d{8}|latest))?$")
_FIRST_CHECKING = {
    "opus": (5, 5),
    "sonnet": (5, 5),
    "haiku": (5, 5),
    "fable": (5, 1),
    "mythos": (5, 1),
}
# Models that take system messages in the middle of a chat.
_FIRST_APPENDING = {
    "opus": (4, 8),
    "sonnet": (5, 5),
    "haiku": (5, 5),
    "fable": (5, 0),
    "mythos": (5, 0),
}

# ``(provider name, model)`` pairs whose endpoint refused the beta or the field
# (process-wide, never persisted).
_NO_BINDING: set[tuple[str, str]] = set()


def clear_no_binding() -> None:
    """Forget every endpoint that refused the binding beta (tests)."""
    _NO_BINDING.clear()


def _at_least(model: str, first_of: dict[str, tuple[int, int]]) -> bool:
    """An id that cannot be parsed is False."""
    m = _VERSION_RE.match(model or "")
    if m is None:
        return False
    first = first_of.get(m.group(1))
    return first is not None and (int(m.group(2)), int(m.group(3) or 0)) >= first


def checks_prefix(model: str) -> bool:
    """True when ``model`` runs the check."""
    return _at_least(model, _FIRST_CHECKING)


def appends_changes(model: str) -> bool:
    """True when ``model`` takes tool changes in the middle of a chat."""
    return _at_least(model, _FIRST_APPENDING)


def _set_beta(provider: AnthropicProvider, kwargs: dict[str, Any], beta: str, *, on: bool) -> None:
    """Add or remove one of our two betas, keeping the other and the provider's own."""
    ours = [b for b in (BINDING_BETA, _anthropic_tools.INLINE_BETA) if b in kwargs.get("betas", [])]
    ours = [b for b in ours if b != beta] + ([beta] if on else [])
    if ours:
        kwargs["betas"] = provider._betas(ours)
    else:
        kwargs.pop("betas", None)


def add_binding(provider: AnthropicProvider, kwargs: dict[str, Any]) -> None:
    """Ask for the mismatch error on a request that carries ``thinking``."""
    if not provider.checks_prefix or (provider.name, provider.model) in _NO_BINDING:
        return
    kwargs["thinking"]["block_binding"] = {"prefix_mismatch_behavior": "error"}
    _set_beta(provider, kwargs, BINDING_BETA, on=True)


def drop_binding(provider: AnthropicProvider, kwargs: dict[str, Any]) -> None:
    """Take the binding beta off a request; any other beta stays."""
    _set_beta(provider, kwargs, BINDING_BETA, on=False)


def add_tool_changes(
    provider: AnthropicProvider,
    kwargs: dict[str, Any],
    entries: list[tuple[dict[str, Any], list[dict] | None]],
) -> None:
    """Put the stored tool changes into a request (``_anthropic_tools.weave``)."""
    inline = not _anthropic_tools.inline_refused(provider.name, provider.model)
    messages, tools = _anthropic_tools.weave(
        entries, kwargs.get("tools", []), provider._to_anthropic_tool, inline=inline
    )
    kwargs["messages"] = messages
    if tools:
        kwargs["tools"] = tools
    else:
        kwargs.pop("tools", None)
    if any(m["role"] == "system" for m in messages):
        _set_beta(provider, kwargs, _anthropic_tools.INLINE_BETA, on=True)


def messages_api(client: Any, kwargs: dict[str, Any]) -> Any:
    """``client.beta.messages`` for a request that names betas, else ``client.messages``."""
    return client.beta.messages if kwargs.get("betas") else client.messages


# ---------------------------------------------------------------- reply order


def with_update(message: dict[str, Any], update: str) -> dict[str, Any]:
    """A user message with a date or notes update as its own text before the user's."""
    content = message["content"]
    if isinstance(content, str):
        content = [{"type": "text", "text": content}] if content else []
    return {**message, "content": [{"type": "text", "text": update}, *content]}


def block_order_of(blocks: list[Any]) -> list[str | int] | None:
    """The order of a reply's parts (``"thinking"``, ``"tool"`` or a text part's length), or
    ``None`` when the usual thinking, text, tool-calls order rebuilds it."""
    order: list[str | int] = []
    for block in blocks:
        if block.type == "text":
            order.append(len(block.text))
        elif block.type == "tool_use":
            order.append("tool")
        elif block.type in ("thinking", "redacted_thinking"):
            order.append("thinking")
    if "thinking" not in order:
        return None
    last_thinking = max(i for i, part in enumerate(order) if part == "thinking")
    interleaved = any(part != "thinking" for part in order[:last_thinking])
    texts = sum(1 for part in order if isinstance(part, int))
    return order if interleaved or texts > 1 else None


def ordered_content(
    msg: Message, thinking: list[dict[str, Any]], tool_uses: list[dict[str, Any]]
) -> list[dict[str, Any]] | None:
    """The reply's API content in its stored order, or ``None`` when ``block_order`` is absent
    or does not match what the message holds now. An empty text part is left out."""
    order = msg.block_order
    if order is None or not isinstance(msg.content, str):
        return None
    lengths = [part for part in order if isinstance(part, int)]
    if (
        order.count("thinking") != len(thinking)
        or order.count("tool") != len(tool_uses)
        or sum(lengths) != len(msg.content)
    ):
        return None
    next_thinking, next_tool = iter(thinking), iter(tool_uses)
    out: list[dict[str, Any]] = []
    at = 0
    for part in order:
        if part == "thinking":
            out.append(next(next_thinking))
        elif part == "tool":
            out.append(next(next_tool))
        elif part:
            out.append({"type": "text", "text": msg.content[at : at + part]})
            at += part
    return out


def first_ordered_index(messages: list[Message]) -> int:
    """The index from which replies keep their stored order. Where earlier turns go without
    thinking (tool images, ``_image_wire.drop_earlier_thinking``) they keep the usual one."""
    if not _image_wire.has_earlier_images(messages):
        return 0
    return max((i for i, m in enumerate(messages) if m.role == Role.USER), default=0)


# ---------------------------------------------------------------- recovery


def withhold_thinking(messages: list[Message]) -> int:
    """Mark every assistant message's thinking as never to be sent again; return how many
    messages were newly marked (0: there is nothing left to recover)."""
    marked = 0
    for m in messages:
        if m.role == Role.ASSISTANT and m.thinking and not m.thinking_withheld:
            m.thinking_withheld = True
            marked += 1
    return marked


class Attempt:
    """One request's bounded retry loop: the kwargs, and what has been stripped from them.

    Thinking and cache strips are remembered by the provider, so a rebuild repeats them.
    The image and unknown-argument strips change only the built request, so they are recorded
    here and applied again after a recovery rebuilds it.
    """

    def __init__(
        self,
        provider: AnthropicProvider,
        messages: list[Message],
        build: Callable[[], dict[str, Any]],
    ) -> None:
        self.provider = provider
        self.messages = messages
        self._build = build
        self.kwargs = build()
        self.had_images = _image_wire.has_image_blocks(self.kwargs["messages"])
        self._images_stripped = False
        self._dropped: set[str] = set()
        self._retries = 0

    def succeeded(self) -> None:
        """A request that only went through without its images marks them withheld."""
        if self.had_images and not _image_wire.has_image_blocks(self.kwargs["messages"]):
            _image_wire.mark_withheld(self.messages)

    def after_bad_request(self, exc: Exception) -> bool:
        """True when the request changed and is worth sending again."""
        return self._retried(lambda: self._after_refusal(exc))

    def after_type_error(self, exc: TypeError) -> bool:
        return self._retried(lambda: self._after_unknown_argument(exc))

    def _retried(self, change: Callable[[], bool]) -> bool:
        """``change()``, at most ``MAX_RETRIES`` times; past that the error is raised."""
        if self._retries >= MAX_RETRIES:
            logger.warning("%s: giving up after %d retries", self.provider.name, MAX_RETRIES)
            return False
        changed = change()
        self._retries += changed
        return changed

    def _after_refusal(self, exc: Exception) -> bool:
        text = str(exc).lower()
        # First: the mismatch text itself names ``block_binding``.
        if _MISMATCH_TEXT in text:
            return self._recover()
        # Before the strips below: "not supported" here is about tools, not thinking.
        if self._refused_tools(text):
            return True
        # Only while the beta is on the request: others stay on it after this one is gone.
        if BINDING_BETA in self.kwargs.get("betas", []) and any(
            t in text for t in _BINDING_REFUSAL_TEXTS
        ):
            self._refuse_binding()
            return True
        had = _image_wire.has_image_blocks(self.kwargs["messages"])
        changed = self.provider._strip_for_bad_request(exc, self.kwargs)
        if had and not _image_wire.has_image_blocks(self.kwargs["messages"]):
            self._images_stripped = True
        return changed

    def _after_unknown_argument(self, exc: TypeError) -> bool:
        before = set(self.kwargs)
        if not self.provider._strip_for_type_error(exc, self.kwargs):
            return False
        self._dropped |= before - set(self.kwargs) - {"cache_control"}
        if "thinking" in self._dropped:
            _set_beta(self.provider, self.kwargs, BINDING_BETA, on=False)
        return True

    def _recover(self) -> bool:
        marked = withhold_thinking(self.messages)
        if not marked:
            return False
        logger.warning(
            "%s: model %r refused thinking from a different conversation; "
            "leaving out the thinking of %d earlier message(s) and retrying",
            self.provider.name,
            self.provider.model,
            marked,
        )
        self._rebuild()
        return True

    def _rebuild(self) -> None:
        """Build the request again from the stored messages, with this attempt's strips."""
        self.kwargs = self._build()
        if self._images_stripped:
            _image_wire.strip_image_blocks(self.kwargs["messages"], "")
        for name in self._dropped:
            self.kwargs.pop(name, None)
        if "thinking" in self._dropped:
            _set_beta(self.provider, self.kwargs, BINDING_BETA, on=False)

    def _refused_tools(self, text: str) -> bool:
        """A refused definition, or refused mid-chat tool messages. Only for a model that
        takes them: elsewhere a rejected tool is reported as before."""
        if not self.provider.appends_changes:
            return False
        sent = _anthropic_tools.named_definition(text, self.kwargs)
        inline = _anthropic_tools.INLINE_BETA in self.kwargs.get("betas", [])
        if inline and _anthropic_tools.refuses_inline(text, mapped=sent is not None):
            _anthropic_tools.remember_refusal(self.provider.name, self.provider.model)
            logger.warning(
                "%s: the endpoint refused %s for model %r; sending the full tool list "
                "(remembered for this process)",
                self.provider.name,
                _anthropic_tools.INLINE_BETA,
                self.provider.model,
            )
            self._rebuild()
            return True
        names, first_changed = _anthropic_tools.reject(
            self.messages, text, sent, self.provider._to_anthropic_tool
        )
        if not names:
            return False
        if first_changed and self.provider.checks_prefix:
            withhold_thinking(self.messages)
        logger.warning(
            "%s: model %r refused the definition of %s; leaving it out until it changes",
            self.provider.name,
            self.provider.model,
            ", ".join(repr(n) for n in names),
        )
        self._rebuild()
        return True

    def _refuse_binding(self) -> None:
        _NO_BINDING.add((self.provider.name, self.provider.model))
        _set_beta(self.provider, self.kwargs, BINDING_BETA, on=False)
        self.kwargs.get("thinking", {}).pop("block_binding", None)
        logger.warning(
            "%s: the endpoint refused %s for model %r; retrying without it "
            "(remembered for this process)",
            self.provider.name,
            BINDING_BETA,
            self.provider.model,
        )
