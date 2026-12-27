"""The Claude API's thinking-prefix rule, played at the transport (sortie 38).

:class:`PrefixAPI` answers the real SDK client from memory. It signs every thinking block it
returns, remembers what the block was made with, and answers a request that breaks the rule
with the API's 400. The rule:

- *content*: a sent block's system prompt, tools, earlier messages and earlier content of its
  own reply are the ones it was made with, compared with every thinking block removed and any
  message that leaves empty dropped; ``cache_control`` is ignored and a string equals a
  one-item text list;
- *thinking*: the blocks sent are one unbroken run, each one except the first following the
  block it was made after. Older and newer blocks may be left out.

Replies are scripted with :meth:`PrefixAPI.script`; a part is ``("thinking", text)``,
``("redacted",)``, ``("text", text)`` or ``("tool", name, arguments)``. Thinking parts are
returned only to a request that asked for thinking, as the API does.

A ``system`` message in the middle of the chat adds or removes tools (leg 2). It is refused
without its beta, anywhere but after a user turn and before a reply or at the end, when it
refers to a tool that is not there, and tool names must be unique. A scripted reply may only
call a tool on offer. A ``tool_use`` already in history is never refused.

Every broken request is kept in ``violations`` (its kind: ``system``, ``tools``, ``messages``,
``reply`` or ``thinking``; ``names``, ``beta``, ``placement``, ``reference`` or ``call``), so
a test reads the mismatch itself and not only its effect.
"""

from __future__ import annotations

import json
from collections import deque
from typing import Any

import httpx2
import pytest
from _sdk_wire import capture_sdk_requests

MISMATCH = (
    "messages.1.content.0: Invalid `signature` in `thinking` block. The block is bound to a "
    "different conversation. Remove the block, or set "
    '`thinking.block_binding.prefix_mismatch_behavior` to "drop_block". '
    "The `{}` list differs from the one this block was created with."
)
BINDING_REFUSED = "thinking.adaptive.block_binding: Extra inputs are not permitted"
INLINE_REFUSED = "Unexpected value(s) `inline-tools-2026-09-15` for the `anthropic-beta` header"
_THINKING = ("thinking", "redacted_thinking")


def require(condition: Any, why: str) -> None:
    """A precondition that fails as ``Failed``, never ``AssertionError``: an
    ``xfail(raises=AssertionError)`` test cannot pass on a broken setup."""
    if not condition:
        pytest.fail(why)


def recovery_warnings(caplog: Any) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelname == "WARNING" and "different conversation" in r.getMessage()
    ]


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items() if k != "cache_control"}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def _blocks(content: Any) -> list[dict[str, Any]]:
    if content is None:
        return []
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    return content


def _without_thinking(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for m in messages:
        content = [_clean(b) for b in _blocks(m["content"]) if b["type"] not in _THINKING]
        if content:
            out.append({"role": m["role"], "content": content})
    return out


def _identity(block: dict[str, Any]) -> str:
    return block["signature"] if block["type"] == "thinking" else block["data"]


def thinking_sent(body: dict[str, Any]) -> list[str]:
    """The signatures of the thinking blocks a request body carries, in order."""
    return [
        _identity(b)
        for m in body["messages"]
        for b in _blocks(m["content"])
        if b["type"] in _THINKING
    ]


def _changes(body: dict[str, Any], kind: str) -> list[str]:
    out = []
    for m in body["messages"]:
        if m["role"] == "system":
            for block in m["content"]:
                if block["type"] == kind:
                    tool = block["tool"]
                    out.append(tool.get("name") or tool["definition"]["name"])
    return out


def tools_added(body: dict[str, Any]) -> list[str]:
    """The names a request body's mid-chat messages add, in order."""
    return _changes(body, "tool_addition")


def tools_removed(body: dict[str, Any]) -> list[str]:
    return _changes(body, "tool_removal")


def offered(body: dict[str, Any]) -> tuple[set[str], str | None]:
    """The tools on offer at the end of a request, and the rule its tool changes break."""
    names = [t["name"] for t in body.get("tools") or []]
    if len(names) != len(set(names)):
        return set(names), "names"
    on, known = set(names), set(names)
    messages = body["messages"]
    for i, message in enumerate(messages):
        if message["role"] != "system":
            continue
        before = messages[i - 1]["role"] if i else None
        after = messages[i + 1]["role"] if i + 1 < len(messages) else None
        if before != "user" or after not in (None, "assistant"):
            return on, "placement"
        for block in message["content"]:
            tool = block["tool"]
            if block["type"] == "tool_removal":
                if tool["name"] not in on:
                    return on, "reference"
                on.discard(tool["name"])
                continue
            if tool["type"] == "tool_definition":
                name = tool["definition"]["name"]
            elif tool["name"] in known:
                name = tool["name"]
            else:
                return on, "reference"
            on.add(name)
            known.add(name)
    return on, None


class PrefixAPI:
    """One fake endpoint. Call :meth:`install` before any provider is built."""

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.headers: list[Any] = []
        self.replies: list[list[str]] = []  # the signatures each answered request was given
        self.violations: list[str] = []
        self.refuse_binding = False
        self.refuse_inline = False
        # Models that do not run the thinking check (by id): their thinking is not verified.
        self.unchecked: set[str] = set()
        # Tool name -> whether the refusal of its definition says where it is.
        self.bad_definitions: dict[str, bool] = {}
        self._made: dict[str, dict[str, Any]] = {}
        self._script: deque[list[tuple]] = deque()
        self._failures: deque[str] = deque()

    def install(self, monkeypatch: Any) -> PrefixAPI:
        capture_sdk_requests(monkeypatch, self.handler)
        return self

    def script(self, *replies: list[tuple]) -> None:
        self._script.extend(replies)

    def fail_next(self, *messages: str) -> None:
        """Answer the next request(s) with a 400 carrying each message."""
        self._failures.extend(messages)

    def assert_no_mismatch(self, kind: str) -> None:
        """No request broke the rule. A break of another kind is a broken setup, not this one."""
        require(set(self.violations) <= {kind}, f"expected {kind!r}, got {self.violations}")
        assert self.violations == []

    # ---- the transport ----------------------------------------------------

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.endswith("/models"):
            return httpx2.Response(200, json={"data": [], "has_more": False})
        if "/models/" in path:
            model = path.rsplit("/", 1)[1]
            return httpx2.Response(
                200,
                json={
                    "type": "model",
                    "id": model,
                    "display_name": model,
                    "created_at": "2026-01-01T00:00:00Z",
                    "max_tokens": 64_000,
                    "max_input_tokens": 1_000_000,
                },
            )
        body = json.loads(request.content)
        self.requests.append(body)
        self.headers.append(request.headers)
        if self._failures:
            return self._refuse(self._failures.popleft())
        if self.refuse_binding and "block_binding" in body.get("thinking", {}):
            return self._refuse(BINDING_REFUSED)
        if self.refuse_inline and "inline-tools" in request.headers.get("anthropic-beta", ""):
            return self._refuse(INLINE_REFUSED)
        bad = self._bad_definition(body)
        if bad is not None:
            return self._refuse(bad)
        on, kind = offered(body)
        if any(m["role"] == "system" for m in body["messages"]):
            if "inline-tools-2026-09-15" not in request.headers.get("anthropic-beta", ""):
                kind = "beta"
        if kind is not None:
            self.violations.append(kind)
            return self._refuse(f"messages: the request breaks a rule ({kind})")
        kind = None if body["model"] in self.unchecked else self.broken_rule(body)
        if kind is not None:
            self.violations.append(kind)
            return self._refuse(MISMATCH.format(kind))
        script = self._script[0] if self._script else []
        if any(part[0] == "tool" and part[1] not in on for part in script):
            self.violations.append("call")
            return self._refuse("the scripted reply calls a tool that is not on offer (call)")
        return self._reply(body)

    def _bad_definition(self, body: dict[str, Any]) -> str | None:
        """The API's 400 for a refused definition, or ``None``."""
        sent = [
            (f"tools.{i}.custom", tool["name"]) for i, tool in enumerate(body.get("tools") or [])
        ]
        for i, message in enumerate(body["messages"]):
            if message["role"] != "system":
                continue
            sent += [
                (f"messages.{i}.content.{j}.tool.definition", block["tool"]["definition"]["name"])
                for j, block in enumerate(message["content"])
                if block["type"] == "tool_addition" and "definition" in block["tool"]
            ]
        for path, name in sent:
            if name in self.bad_definitions:
                where = f"{path}." if self.bad_definitions[name] else ""
                return f"{where}input_schema: JSON schema is invalid"
        return None

    @staticmethod
    def _refuse(message: str) -> httpx2.Response:
        error = {"type": "invalid_request_error", "message": message}
        return httpx2.Response(400, json={"type": "error", "error": error})

    # ---- the rule ---------------------------------------------------------

    def broken_rule(self, body: dict[str, Any]) -> str | None:
        system = _clean(_blocks(body.get("system")))
        tools = _clean(body.get("tools") or [])
        messages = body["messages"]
        previous: str | None = None
        for i, message in enumerate(messages):
            content = _blocks(message["content"])
            for j, block in enumerate(content):
                if block["type"] not in _THINKING:
                    continue
                made = self._made.get(_identity(block))
                if made is None or made["block"] != _clean(block):
                    return "thinking"
                if made["system"] != system:
                    return "system"
                if made["tools"] != tools:
                    return "tools"
                if made["messages"] != _without_thinking(messages[:i]):
                    return "messages"
                if made["reply"] != [_clean(b) for b in content[:j] if b["type"] not in _THINKING]:
                    return "reply"
                if previous is not None and made["previous"] != previous:
                    return "thinking"
                previous = _identity(block)
        return None

    # ---- the reply --------------------------------------------------------

    def _reply(self, body: dict[str, Any]) -> httpx2.Response:
        parts = self._script.popleft() if self._script else [("thinking", "t"), ("text", "ok")]
        number = len(self.requests)
        sent = thinking_sent(body)
        previous = sent[-1] if sent else None
        content: list[dict[str, Any]] = []
        signed: list[str] = []
        for index, part in enumerate(parts):
            kind = part[0]
            if kind == "text":
                content.append({"type": "text", "text": part[1]})
            elif kind == "tool":
                content.append(
                    {
                        "type": "tool_use",
                        "id": f"toolu_{number}_{index}",
                        "name": part[1],
                        "input": part[2],
                    }
                )
            elif "thinking" in body:
                identity = f"sig_{number}_{index}"
                block = (
                    {"type": "thinking", "thinking": part[1], "signature": identity}
                    if kind == "thinking"
                    else {"type": "redacted_thinking", "data": identity}
                )
                self._made[identity] = {
                    "block": block,
                    "system": _clean(_blocks(body.get("system"))),
                    "tools": _clean(body.get("tools") or []),
                    "messages": _without_thinking(body["messages"]),
                    "reply": [b for b in content if b["type"] not in _THINKING],
                    "previous": previous,
                }
                previous = identity
                signed.append(identity)
                content.append(block)
        self.replies.append(signed)
        stop = "tool_use" if any(b["type"] == "tool_use" for b in content) else "end_turn"
        message = {
            "id": f"msg_{number}",
            "type": "message",
            "role": "assistant",
            "model": body["model"],
            "content": content,
            "stop_reason": stop,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
        if not body.get("stream"):
            return httpx2.Response(200, json=message)
        return httpx2.Response(
            200, text=_sse(message), headers={"content-type": "text/event-stream"}
        )


def _sse(message: dict[str, Any]) -> str:
    start = {**message, "content": [], "stop_reason": None}
    events: list[dict[str, Any]] = [{"type": "message_start", "message": start}]
    for index, block in enumerate(message["content"]):
        if block["type"] == "text":
            empty = {"type": "text", "text": ""}
            deltas = [{"type": "text_delta", "text": block["text"]}]
        elif block["type"] == "thinking":
            empty = {"type": "thinking", "thinking": "", "signature": ""}
            deltas = [
                {"type": "thinking_delta", "thinking": block["thinking"]},
                {"type": "signature_delta", "signature": block["signature"]},
            ]
        elif block["type"] == "tool_use":
            empty = {**block, "input": {}}
            deltas = [{"type": "input_json_delta", "partial_json": json.dumps(block["input"])}]
        else:
            empty, deltas = block, []
        events.append({"type": "content_block_start", "index": index, "content_block": empty})
        events += [{"type": "content_block_delta", "index": index, "delta": d} for d in deltas]
        events.append({"type": "content_block_stop", "index": index})
    events.append(
        {
            "type": "message_delta",
            "delta": {"stop_reason": message["stop_reason"], "stop_sequence": None},
            "usage": {"output_tokens": 1},
        }
    )
    events.append({"type": "message_stop"})
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
