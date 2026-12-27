"""Sortie 38 leg 1: the models that run the prefix check, the binding request shape, recovery,
reply order, the stored fields and what must not change.

Real SDK clients against ``PrefixAPI`` (the transport), except where a test must fail one
particular attempt, which patches the SDK's ``create``/``stream``.
"""

from __future__ import annotations

import asyncio
import copy
import json
import logging
from typing import Any

import anthropic
import pytest
from _image_helpers import img, result
from _prefix_api import (
    BINDING_REFUSED,
    MISMATCH,
    PrefixAPI,
    recovery_warnings,
    require,
    thinking_sent,
)

from tests.fixtures.tool_schemas import make_bad_request
from the_one.db.codec import (
    decode_messages,
    encode_messages,
    message_to_dict,
    messages_to_ui_events,
)
from the_one.llm import _anthropic_append, _sdk_probe, plan_credentials
from the_one.llm import anthropic_provider as ap
from the_one.llm.anthropic_plan_provider import (
    AnthropicPlanProvider,
    AnthropicPlanTokenProvider,
)
from the_one.llm.anthropic_provider import AnthropicProvider
from the_one.llm.base import Message, ThinkingBlock, ToolCall, ToolResult
from the_one.llm.ollama_provider import OllamaProvider
from the_one.llm.openai_provider import OpenAIProvider
from the_one.llm.openrouter_provider import OpenRouterProvider

MODEL = "claude-sonnet-5-6"
ON = {"thinking_enabled": True}
BETA = _anthropic_append.BINDING_BETA
OAUTH = "oauth-2025-04-20"
CHANGED = MISMATCH.format("tools")
TOOL = {"name": "t", "description": "d", "parameters": {"type": "object"}}
MORE = [TOOL, {**TOOL, "name": "u"}]
CALL = [("thinking", "a"), ("tool", "t", {})]


@pytest.fixture(autouse=True)
def _clean(monkeypatch, caplog):
    monkeypatch.delenv("THE_ONE_ANTHROPIC_EXTENDED_THINKING", raising=False)
    ap._clear_no_thinking_models()
    _anthropic_append.clear_no_binding()
    caplog.set_level(logging.WARNING)
    yield
    ap._clear_no_thinking_models()
    _anthropic_append.clear_no_binding()


@pytest.fixture
def api(monkeypatch) -> PrefixAPI:
    return PrefixAPI().install(monkeypatch)


def _prov(model: str = MODEL, **config: Any) -> AnthropicProvider:
    return AnthropicProvider(model=model, api_key="sk-test", config={**ON, **config})


async def _ask(prov, messages, tools=None, *, stream: bool = False) -> Message:
    if not stream:
        return await prov.complete(messages, tools or [TOOL])
    chunks = [c async for c in prov.stream(messages, tools or [TOOL])]
    return chunks[-1].message


async def _history(api, prov, *, open_call: bool, stream: bool = False) -> list[Message]:
    """A chat whose one reply thought: stopped at its open tool call, or finished."""
    api.script(CALL if open_call else [("thinking", "a"), ("text", "done")])
    messages = [Message.system("sys"), Message.user("go")]
    reply = await _ask(prov, messages, stream=stream)
    messages.append(reply)
    if open_call:
        call = reply.tool_calls[0]
        messages.append(Message.tool(ToolResult(tool_call_id=call.id, content="r")))
    else:
        messages.append(Message.user("next"))
    require(reply.thinking, "the reply did not think")
    return messages


# ---- which models, and what they send ----------------------------------------


@pytest.mark.parametrize(
    "model,expected",
    [
        ("claude-opus-5-5", True),
        ("claude-sonnet-5-5", True),
        ("claude-sonnet-5-6", True),
        ("claude-haiku-5-5", True),
        ("claude-haiku-5-5-20260101", True),
        ("claude-fable-5-1", True),
        ("claude-mythos-5-1", True),
        ("claude-opus-6", True),
        ("claude-sonnet-6-latest", True),
        ("claude-opus-4-8", False),
        ("claude-opus-5", False),
        ("claude-sonnet-5", False),
        ("claude-haiku-4-5", False),
        ("claude-fable-5", False),
        ("claude-mythos-5", False),
        ("claude-newfamily-9", False),
        ("claude-3-5-sonnet-20241022", False),
        ("claude-test", False),
        ("", False),
    ],
)
def test_models_that_run_the_check(model, expected):
    assert _prov(model).checks_prefix is expected


@pytest.mark.parametrize("stream", [False, True])
async def test_a_checking_model_asks_for_the_error(api, stream):
    await _ask(_prov(), [Message.user("go")], stream=stream)
    (body,), (headers,) = api.requests, api.headers
    assert body["thinking"]["block_binding"] == {"prefix_mismatch_behavior": "error"}
    assert headers["anthropic-beta"] == BETA


@pytest.mark.parametrize("model,thinking", [("claude-opus-5", True), (MODEL, False)])
async def test_no_binding_without_the_check_or_without_thinking(api, model, thinking):
    await _ask(_prov(model, thinking_enabled=thinking), [Message.user("go")])
    (body,), (headers,) = api.requests, api.headers
    assert "block_binding" not in body.get("thinking", {})
    assert "anthropic-beta" not in headers


# ---- recovery ----------------------------------------------------------------


@pytest.mark.parametrize("stream", [False, True])
@pytest.mark.parametrize("open_call", [True, False])
async def test_a_mismatch_is_recovered_on_the_same_request(api, caplog, stream, open_call):
    prov = _prov()
    messages = await _history(api, prov, open_call=open_call, stream=stream)

    reply = await _ask(prov, messages, MORE, stream=stream)

    assert reply.content == "ok"
    assert api.violations == ["tools"]
    assert len(api.requests) == 3  # the first turn, the refused one, the retry
    assert thinking_sent(api.requests[2]) == []
    assert messages[2].thinking_withheld and messages[2].thinking  # kept for the transcript
    (warning,) = recovery_warnings(caplog)
    assert warning == (
        f"anthropic: model '{MODEL}' refused thinking from a different conversation; "
        "leaving out the thinking of 1 earlier message(s) and retrying"
    )


async def test_the_recovered_chat_stays_recovered_after_a_save(api, caplog):
    prov = _prov()
    messages = await _history(api, prov, open_call=True)
    messages.append(await _ask(prov, messages, MORE))
    messages.append(Message.user("again"))

    stored = decode_messages(encode_messages(messages))
    await _ask(_prov(), stored, MORE)

    assert api.violations == ["tools"]  # the recovery's one, nothing after it
    assert thinking_sent(api.requests[-1]) == api.replies[1]  # written after it: sent back
    assert len(recovery_warnings(caplog)) == 1


async def test_a_retry_that_fails_leaves_the_marks(api):
    prov = _prov()
    messages = await _history(api, prov, open_call=True)
    api.fail_next(CHANGED, "messages.0: something else")
    with pytest.raises(anthropic.BadRequestError, match="something else"):
        await _ask(prov, messages)
    assert messages[2].thinking_withheld
    assert len(api.requests) == 3


@pytest.mark.parametrize("stream", [False, True])
async def test_a_second_mismatch_is_raised_not_looped(api, stream):
    prov = _prov()
    messages = await _history(api, prov, open_call=True)
    api.fail_next(CHANGED, CHANGED)
    with pytest.raises(anthropic.BadRequestError, match="different conversation"):
        await _ask(prov, messages, stream=stream)
    assert len(api.requests) == 3


async def test_nothing_to_withhold_is_raised(api):
    api.fail_next(CHANGED)
    with pytest.raises(anthropic.BadRequestError):
        await _ask(_prov(), [Message.user("go")])
    assert len(api.requests) == 1


async def test_a_cancelled_retry_leaves_the_marks(api, monkeypatch):
    prov = _prov()
    messages = await _history(api, prov, open_call=True)
    errors = [make_bad_request(CHANGED), asyncio.CancelledError()]

    async def create(**kwargs):
        raise errors.pop(0)

    monkeypatch.setattr(prov.client.beta.messages, "create", create)
    with pytest.raises(asyncio.CancelledError):
        await _ask(prov, messages)
    assert messages[2].thinking_withheld


async def test_nothing_is_retried_once_a_chunk_was_yielded(api, monkeypatch):
    prov = _prov()
    messages = await _history(api, prov, open_call=True)
    calls = []

    async def broken(kwargs):
        calls.append(kwargs)
        yield "chunk"
        raise make_bad_request(CHANGED)

    monkeypatch.setattr(prov, "_stream_inner", broken)
    with pytest.raises(anthropic.BadRequestError):
        [c async for c in prov.stream(messages, [TOOL])]
    assert len(calls) == 1
    assert not messages[2].thinking_withheld


# ---- strips survive the rebuild ----------------------------------------------


async def test_the_cache_strip_survives_recovery(api):
    prov = _prov()
    messages = await _history(api, prov, open_call=True)
    api.fail_next("cache_control: Extra inputs are not permitted", CHANGED)
    await _ask(prov, messages)
    retry = api.requests[-1]
    assert "cache_control" not in retry and isinstance(retry["system"], str)
    assert thinking_sent(retry) == []


async def test_the_thinking_strip_still_works_after_recovery(api):
    prov = _prov()
    messages = await _history(api, prov, open_call=True)
    api.fail_next(CHANGED, "thinking.type: adaptive is not supported")
    await _ask(prov, messages)
    assert "thinking" not in api.requests[-1]
    assert "anthropic-beta" not in api.headers[-1]
    assert MODEL in ap._NO_THINKING_MODELS


async def test_the_image_strip_survives_recovery(api):
    shot = img(1)
    messages = [
        Message.user("hi"),
        Message.assistant("hello", thinking=[ThinkingBlock("thinking", "r", "s")]),
        Message.user("look"),
        Message.assistant("", tool_calls=[ToolCall(id="c1", name="t", arguments={})]),
        result("c1", shot),
    ]
    api.fail_next("messages: image input is not supported", CHANGED)
    await _ask(_prov(), messages)
    assert '"image"' in json.dumps(api.requests[0]["messages"])
    assert '"image"' not in json.dumps(api.requests[-1]["messages"])
    assert shot.withheld  # marked on success, from the first build's images
    assert len(api.requests) == 3


@pytest.mark.parametrize("stream", [False, True])
async def test_the_unknown_argument_strip_survives_recovery(api, monkeypatch, stream):
    prov = _prov(reasoning_effort="low")
    messages = await _history(api, prov, open_call=True)
    sdk = prov.client.beta.messages
    real = sdk.stream if stream else sdk.create
    errors = [
        TypeError("got an unexpected keyword argument 'output_config'"),
        make_bad_request(CHANGED),
    ]
    sent: list[dict] = []

    def call(**kwargs):
        sent.append(kwargs)
        if errors:
            raise errors.pop(0)
        return real(**kwargs)

    async def create(**kwargs):
        return await call(**kwargs)

    monkeypatch.setattr(sdk, "stream" if stream else "create", call if stream else create)
    await _ask(prov, messages, stream=stream)
    assert ["output_config" in k for k in sent] == [True, False, False]


# ---- an endpoint that refuses the binding ------------------------------------


@pytest.mark.parametrize(
    "refusal",
    [BINDING_REFUSED, f"Unexpected value(s) `{BETA}` for the `anthropic-beta` header"],
)
@pytest.mark.parametrize("stream", [False, True])
async def test_a_refused_binding_is_dropped_and_remembered(api, caplog, refusal, stream):
    api.fail_next(refusal)
    await _ask(_prov(), [Message.user("go")], stream=stream)
    await _ask(_prov(), [Message.user("go")], stream=stream)

    first, retry, later = api.requests
    assert "block_binding" in first["thinking"]
    for body in (retry, later):
        assert body["thinking"] == {"type": "adaptive", "display": "summarized"}
    assert all("anthropic-beta" not in h for h in api.headers[1:])
    assert not ap._NO_THINKING_MODELS
    assert len([r for r in caplog.records if "refused" in r.getMessage()]) == 1
    # Per provider and model.
    await _ask(_prov("claude-opus-5-5"), [Message.user("go")])
    assert "block_binding" in api.requests[-1]["thinking"]


async def test_recovery_still_works_without_the_binding(api):
    api.refuse_binding = True
    prov = _prov()
    messages = await _history(api, prov, open_call=True)
    await _ask(prov, messages, MORE)
    assert api.violations == ["tools"]
    assert thinking_sent(api.requests[-1]) == []


# ---- recovery on a model without the check ------------------------------------


async def test_a_model_without_the_check_recovers_too(api, caplog):
    prov = _prov("claude-sonnet-5")
    messages = await _history(api, prov, open_call=True)
    api.fail_next(CHANGED)

    await _ask(prov, messages)

    assert len(api.requests) == 3 and thinking_sent(api.requests[-1]) == []
    assert "anthropic-beta" not in api.headers[-1]
    assert messages[2].thinking_withheld and len(recovery_warnings(caplog)) == 1


# ---- retries are bounded ------------------------------------------------------

EXTRA = {**TOOL, "name": "u"}


def _appended(*changes: dict) -> list[Message]:
    """A chat with a record whose first message carries tool ``changes``."""
    system, user = Message.system("sys"), Message.user("go")
    system.prefix = {"tools": [TOOL], "sources": {}, "rejected": []}
    user.tool_changes = list(changes) or [{"add": EXTRA}]
    return [system, user]


def _plan(model: str) -> AnthropicPlanTokenProvider:
    return AnthropicPlanTokenProvider(model=model, access_token="tok", config=ON)


@pytest.mark.parametrize("make", [_prov, _plan], ids=["key", "plan"])
@pytest.mark.parametrize("model", [MODEL, "claude-opus-4-8"])
@pytest.mark.parametrize("stream", [False, True])
async def test_a_binding_refusal_that_persists_is_raised(api, make, model, stream):
    api.fail_next(*[BINDING_REFUSED] * 10)
    with pytest.raises(anthropic.BadRequestError, match="block_binding"):
        await _ask(make(model), _appended(), stream=stream)
    # Once with the binding beta to take off, where it was on; never again.
    assert len(api.requests) == (2 if model == MODEL else 1)
    assert "inline-tools" in api.headers[-1]["anthropic-beta"]


async def test_no_request_is_retried_without_end(api, monkeypatch):
    monkeypatch.setattr(_anthropic_append.Attempt, "_after_refusal", lambda self, exc: True)
    api.fail_next(*["the same error"] * 100)
    with pytest.raises(anthropic.BadRequestError, match="the same error"):
        await _ask(_prov(), [Message.user("go")])
    assert len(api.requests) == _anthropic_append.MAX_RETRIES + 1


def test_unknown_argument_retries_are_bounded_too(monkeypatch):
    monkeypatch.setattr(
        _anthropic_append.Attempt, "_after_unknown_argument", lambda self, exc: True
    )
    attempt = _anthropic_append.Attempt(_prov(), [], lambda: {"messages": []})
    tries = [attempt.after_type_error(TypeError()) for _ in range(100)]
    assert tries.count(True) == _anthropic_append.MAX_RETRIES


@pytest.mark.parametrize(
    "refusal",
    [
        "tools: Tool names must be unique.",
        "messages.0: too many tool_addition blocks",
        "messages.0: tool_removal names an unknown tool",
    ],
)
async def test_an_error_about_no_definition_takes_no_tool_away(api, refusal):
    messages = _appended()
    api.fail_next(*[refusal] * 10)
    with pytest.raises(anthropic.BadRequestError):
        await _ask(_prov(), messages)
    assert len(api.requests) == 1
    assert messages[0].prefix["rejected"] == []
    assert messages[1].tool_changes == [{"add": EXTRA}]


@pytest.mark.parametrize("added", [True, False])
async def test_an_unnamed_definition_error_keeps_the_removals(api, added):
    removal = {"remove": "t"}
    messages = _appended(*([{"add": EXTRA}] if added else []), removal)
    api.fail_next(*["input_schema: JSON schema is invalid"] * 10)

    with pytest.raises(anthropic.BadRequestError):
        await _ask(_prov(), messages)

    assert len(api.requests) == (2 if added else 1)
    assert messages[1].tool_changes == [removal]
    assert [r["name"] for r in messages[0].prefix["rejected"]] == (["u"] if added else [])


# ---- plan sign-in ------------------------------------------------------------


def _betas(headers) -> set[str]:
    return {v.strip() for v in headers["anthropic-beta"].split(",")}


async def test_a_plan_request_keeps_its_sign_in_beta_across_a_refresh(api, monkeypatch):
    tokens = iter(["plan-one", "plan-two"])

    class Source:
        async def get_access_token(self) -> str:
            return next(tokens)

    monkeypatch.setattr(plan_credentials, "get_credential_source", lambda _id: Source())
    prov = AnthropicPlanProvider(model=MODEL, provider_config_id="cfg", config=ON)
    await _ask(prov, [Message.user("go")])
    await _ask(prov, [Message.user("go")], stream=True)

    assert [h["authorization"] for h in api.headers] == ["Bearer plan-one", "Bearer plan-two"]
    assert [_betas(h) for h in api.headers] == [{OAUTH, BETA}] * 2


async def test_a_plan_token_request_keeps_its_sign_in_beta_when_binding_is_refused(api):
    prov = AnthropicPlanTokenProvider(model=MODEL, access_token="tok", config=ON)
    api.fail_next(BINDING_REFUSED)
    await _ask(prov, [Message.user("go")])
    assert _betas(api.headers[0]) == {OAUTH, BETA}
    assert _betas(api.headers[1]) == {OAUTH}


# ---- reply order -------------------------------------------------------------

MIXED = [
    ("thinking", "a"),
    ("text", "one"),
    ("thinking", "b"),
    ("text", "two"),
    ("tool", "t", {"x": 1}),
]


def _kinds(body: dict, index: int = 1) -> list[str]:
    return [b.get("text", b["type"]) for b in body["messages"][index]["content"]]


@pytest.mark.parametrize("stream", [False, True])
async def test_a_reply_goes_back_in_its_own_order_after_a_save(api, stream):
    prov = _prov()
    api.script(MIXED)
    messages = [Message.user("go")]
    reply = await _ask(prov, messages, stream=stream)
    assert reply.block_order == ["thinking", 3, "thinking", 3, "tool"]
    assert reply.content == "onetwo"
    messages += [reply, Message.tool(ToolResult(reply.tool_calls[0].id, "r"))]

    await _ask(_prov(), decode_messages(encode_messages(messages)))

    assert _kinds(api.requests[-1]) == ["thinking", "one", "thinking", "two", "tool_use"]
    assert api.violations == []


def _ordered(order: list, content: str = "onetwo") -> Message:
    msg = Message.assistant(
        content,
        tool_calls=[ToolCall("c1", "t", {})],
        thinking=[ThinkingBlock("thinking", "a", "s1"), ThinkingBlock("thinking", "b", "s2")],
    )
    msg.block_order = order
    return msg


ORDER = ["thinking", 3, "thinking", 3, "tool"]
USUAL = ["thinking", "thinking", "onetwo", "tool_use"]


def _sent(msg: Message, model: str = MODEL, before: tuple = (), after: tuple = ()) -> list[str]:
    messages = [Message.user("go"), *before, msg, Message.tool(ToolResult("c1", "r")), *after]
    kwargs = _prov(model)._build_kwargs(messages, None, 10)
    return _kinds(kwargs, len(before) + 1)


@pytest.mark.parametrize(
    "order",
    [
        ["thinking", 3, 3, "tool"],  # a thinking block short
        ["thinking", 3, "thinking", 4, "tool"],  # not this text
        ["thinking", 3, "thinking", 3],  # no tool call
    ],
)
def test_an_order_that_does_not_match_falls_back(order):
    assert _sent(_ordered(order)) == USUAL


def test_an_empty_text_part_is_not_sent():
    assert _sent(_ordered([0, "thinking", 6, "thinking", "tool"])) == [
        "thinking",
        "onetwo",
        "thinking",
        "tool_use",
    ]


def test_only_a_checking_model_that_sends_the_thinking_uses_the_order():
    assert _sent(_ordered(ORDER), "claude-opus-5") == USUAL
    withheld = _ordered(ORDER)
    withheld.thinking_withheld = True
    assert _sent(withheld) == ["onetwo", "tool_use"]


def test_an_earlier_turn_that_loses_its_thinking_keeps_the_usual_order():
    """Tool images (sortie 29) leave earlier turns without thinking."""
    shown = (
        Message.user("look"),
        Message.assistant("", tool_calls=[ToolCall("c0", "t", {})]),
        result("c0", img(1)),
    )
    after = (Message.assistant("seen"), Message.user("next"))  # the turn closed
    assert _sent(_ordered(ORDER), before=shown, after=after) == ["onetwo", "tool_use"]


@pytest.mark.parametrize(
    "parts,order",
    [
        ([("thinking", "a"), ("text", "x"), ("tool", "t", {})], None),
        ([("thinking", "a"), ("redacted",), ("text", "x")], None),
        ([("text", "x"), ("tool", "t", {})], None),
        ([("text", "x"), ("thinking", "a")], [1, "thinking"]),
        ([("thinking", "a"), ("text", "x"), ("text", "yz")], ["thinking", 1, 2]),
        (
            [("thinking", "a"), ("tool", "t", {}), ("thinking", "b")],
            ["thinking", "tool", "thinking"],
        ),
    ],
)
async def test_the_order_is_stored_only_when_it_is_not_the_usual_one(api, parts, order):
    api.script(parts)
    assert (await _ask(_prov(), [Message.user("go")])).block_order == order


# ---- the stored fields, and what does not change -----------------------------


def test_the_new_fields_round_trip_and_are_absent_when_unset():
    plain = _ordered(None)
    assert not {"block_order", "thinking_withheld"} & set(message_to_dict(plain))
    marked = _ordered(ORDER)
    marked.thinking_withheld = True
    (back,) = decode_messages(encode_messages([marked]))
    assert back.thinking_withheld is True and back.block_order == ORDER


def test_the_transcript_still_shows_withheld_thinking():
    msg = _ordered(None)
    shown = messages_to_ui_events([msg])
    msg.thinking_withheld = True
    assert messages_to_ui_events([msg]) == shown
    assert [e["type"] for e in shown].count("thinking") == 1


def test_the_doctor_probe_drives_a_checking_model_with_thinking(monkeypatch):
    bound: list[tuple[str, list[str] | None]] = []
    real = _anthropic_append.add_binding

    def spy(provider, kwargs):
        real(provider, kwargs)
        bound.append((provider.model, kwargs.get("betas")))

    monkeypatch.setattr(_anthropic_append, "add_binding", spy)
    _sdk_probe.exercise_sdks()  # raises when a reply or its thinking is lost
    assert bound == [("claude-sonnet-5-5", [BETA])] * 2  # complete and stream


@pytest.mark.parametrize(
    "stored",
    ["x", 1, {"a": 1}, ["text"], [-1], [True], [1.5], [None]],
)
def test_a_field_of_the_wrong_type_counts_as_absent(stored):
    raw = {"role": "assistant", "content": "", "block_order": stored, "thinking_withheld": "yes"}
    (back,) = decode_messages(json.dumps([raw]))
    assert back.block_order is None and back.thinking_withheld is False


def _plain_history(order: list | None) -> list[Message]:
    msg = _ordered(order)
    return [
        Message.system("sys"),
        Message.user("go"),
        msg,
        Message.tool(ToolResult("c1", "r")),
    ]


THINKING = [
    {"type": "thinking", "thinking": "a", "signature": "s1"},
    {"type": "thinking", "thinking": "b", "signature": "s2"},
]
REST = [
    {"type": "text", "text": "onetwo"},
    {"type": "tool_use", "id": "c1", "name": "t", "input": {}},
]


@pytest.mark.parametrize(
    "model,thinks",
    [("claude-opus-5", True), ("claude-sonnet-5", True), ("claude-haiku-4-5", False)],
)
async def test_older_claude_models_send_the_same_request(api, model, thinks):
    api.fail_next("stop here", "stop here")
    for order in (None, ORDER):
        with pytest.raises(anthropic.BadRequestError):
            await _ask(_prov(model), _plain_history(order))
    before, after = api.requests
    assert before == after
    assert after["messages"][1]["content"] == ([*THINKING, *REST] if thinks else REST)
    assert after.get("thinking") == (
        {"type": "adaptive", "display": "summarized"} if thinks else None
    )
    assert all("anthropic-beta" not in h for h in api.headers)


@pytest.mark.parametrize("model", ["claude-opus-5", "claude-sonnet-5", MODEL])
def test_every_claude_model_leaves_out_withheld_thinking(model):
    history = _plain_history(None)
    history[2].thinking_withheld = True
    assert _prov(model)._build_kwargs(history, None, 10)["messages"][1]["content"] == REST


@pytest.mark.parametrize(
    "convert",
    [
        OpenAIProvider(model="gpt-4o", api_key="x")._to_api_message,
        OpenRouterProvider(model="anthropic/claude-sonnet-5-6", api_key="x")._to_api_message,
        OllamaProvider(model="m")._to_api_message,
        OllamaProvider(model="m")._to_native_message,
    ],
)
def test_other_providers_ignore_both_fields(convert):
    plain = _plain_history(None)
    marked = copy.deepcopy(plain)
    marked[2].block_order = ORDER
    marked[2].thinking_withheld = True
    assert [convert(m) for m in marked] == [convert(m) for m in plain]
