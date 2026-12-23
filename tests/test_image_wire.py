"""Sortie 29 leg 1: the image window and budgets (DD5), Claude's thinking rule (DD6), the
OpenAI-format shaping and the fall-back classifier (DD7). Pure functions, no provider."""

from __future__ import annotations

import pytest
from _image_helpers import B64, call, img, result, thinking, turn_with_images

from the_one.llm import _image_wire as wire
from the_one.llm.base import Message


@pytest.fixture(autouse=True)
def _clean():
    wire._clear_no_image_models()
    yield
    wire._clear_no_image_models()


def _ids(window: dict) -> list[str]:
    return [im.id for images in window.values() for im in images]


# ------------------------------------------------------------------ AC8 the window


def test_anthropic_takes_the_first_20_stored_images_of_the_turn_in_order() -> None:
    images = [img(i) for i in range(25)]
    got = wire.window(turn_with_images(*images), policy="anthropic")
    assert _ids(got) == [im.id for im in images[:20]]


def test_anthropic_skips_images_that_are_not_stored() -> None:
    msgs = turn_with_images(img(1), img(2, stored=False), img(3))
    assert _ids(wire.window(msgs, policy="anthropic")) == [img(1).id, img(3).id]


def test_open_providers_take_the_latest_4_stored_or_not() -> None:
    images = [img(i, stored=i % 2 == 0) for i in range(6)]
    got = wire.window(turn_with_images(*images), policy="open")
    assert _ids(got) == [im.id for im in images[-4:]]


def test_only_tool_results_after_the_last_user_message_count() -> None:
    msgs = [
        Message.user("old turn"),
        call("a"),
        result("a", img(1)),
        Message.assistant("saw it"),
        Message.user("new turn"),
        call("b"),
        result("b", img(2)),
    ]
    assert _ids(wire.window(msgs, policy="anthropic")) == [img(2).id]
    assert _ids(wire.window(msgs, policy="open")) == [img(2).id]


def test_images_without_bytes_are_never_carried_a_restored_window_is_empty() -> None:
    msgs = turn_with_images(img(1, data=None), img(2, data=None))
    assert wire.window(msgs, policy="anthropic") == {}
    assert wire.window(msgs, policy="open") == {}


def test_a_withheld_image_makes_the_rest_of_the_turn_image_free() -> None:
    msgs = turn_with_images(img(1, withheld=True), img(2))
    assert wire.window(msgs, policy="anthropic") == {}
    assert wire.window(msgs, policy="open") == {}


def test_the_byte_budget_is_a_greedy_in_order_prefix(monkeypatch) -> None:
    monkeypatch.setattr(wire, "WINDOW_BYTE_BUDGET", len(B64) * 2 + 1)
    big = img(2, data=B64 * 5)  # does not fit after the first
    small_after = img(3)  # would fit, but a prefix stops at the first that does not
    msgs = turn_with_images(img(1), big, small_after)
    assert _ids(wire.window(msgs, policy="anthropic")) == [img(1).id]


def test_a_later_image_never_flips_an_earlier_anthropic_decision(monkeypatch) -> None:
    monkeypatch.setattr(wire, "WINDOW_BYTE_BUDGET", len(B64) * 3)
    images = [img(i) for i in range(6)]
    seen: list[list[str]] = []
    for n in range(1, 7):
        seen.append(_ids(wire.window(turn_with_images(*images[:n]), policy="anthropic")))
    for before, after in zip(seen, seen[1:]):
        assert after[: len(before)] == before  # the set only grows within a turn


def test_the_open_budget_applies_to_the_latest_four_in_order(monkeypatch) -> None:
    monkeypatch.setattr(wire, "WINDOW_BYTE_BUDGET", len(B64) * 2)
    images = [img(i) for i in range(6)]
    got = wire.window(turn_with_images(*images), policy="open")
    assert _ids(got) == [images[2].id, images[3].id]


def test_images_are_grouped_by_their_tool_call_id() -> None:
    msgs = [
        Message.user("go"),
        call("a", "b"),
        result("a", img(1), img(2)),
        result("b", img(3)),
    ]
    got = wire.window(msgs, policy="open")
    assert {k: [i.id for i in v] for k, v in got.items()} == {
        "a": [img(1).id, img(2).id],
        "b": [img(3).id],
    }


# ------------------------------------------------------------------ shapes


def test_the_anthropic_content_is_a_string_without_images_and_blocks_with() -> None:
    assert wire.anthropic_tool_result_content("text", None) == "text"
    assert wire.anthropic_tool_result_content("text", []) == "text"
    assert wire.anthropic_tool_result_content("text", [img(1)]) == [
        {"type": "text", "text": "text"},
        {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": B64}},
    ]


def test_openai_messages_without_images_are_exactly_the_plain_mapping() -> None:
    msgs = turn_with_images()
    out = wire.openai_messages(msgs, lambda m: {"r": m.role.value}, {})
    assert out == [{"r": "system"}, {"r": "user"}, {"r": "assistant"}, {"r": "tool"}]


def test_one_user_image_message_follows_each_run_of_tool_messages() -> None:
    msgs = [
        Message.user("go"),
        call("a", "b"),
        result("a", img(1)),
        result("b", img(2), img(3)),
        Message.assistant("next"),
    ]
    out = wire.openai_messages(
        msgs, lambda m: {"r": m.role.value}, wire.window(msgs, policy="open")
    )
    assert [m["r"] if "r" in m else "IMAGES" for m in out] == [
        "user",
        "assistant",
        "tool",
        "tool",
        "IMAGES",
        "assistant",
    ]
    extra = out[4]
    assert extra["role"] == "user"
    assert extra["content"][0]["type"] == "text"
    for i in (1, 2, 3):
        assert img(i).id in extra["content"][0]["text"]
    parts = extra["content"][1:]
    assert [p["type"] for p in parts] == ["image_url"] * 3
    assert parts[0]["image_url"]["url"] == f"data:image/png;base64,{B64}"


def test_a_trailing_run_of_tool_messages_still_gets_its_image_message() -> None:
    msgs = turn_with_images(img(1))
    out = wire.openai_messages(
        msgs, lambda m: {"r": m.role.value}, wire.window(msgs, policy="open")
    )
    assert out[-1]["role"] == "user"


def test_the_native_shape_carries_the_base64_in_an_images_array() -> None:
    msgs = turn_with_images(img(1), img(2))
    out = wire.openai_messages(
        msgs, lambda m: {"r": m.role.value}, wire.window(msgs, policy="open"), native=True
    )
    extra = out[-1]
    assert extra["role"] == "user" and isinstance(extra["content"], str)
    assert extra["images"] == [B64, B64]
    assert img(1).id in extra["content"] and img(2).id in extra["content"]


# ------------------------------------------------------------------ AC10, AC11 DD6


def test_the_rule_fires_on_metadata_alone() -> None:
    msgs = [
        Message.user("one"),
        call("a"),
        result("a", img(1, data=None)),
        Message.assistant("ok"),
        Message.user("two"),
    ]
    assert wire.has_earlier_images(msgs)
    # An image in the current turn does not fire it (nothing replays before it).
    assert not wire.has_earlier_images(turn_with_images(img(1)))
    assert not wire.has_earlier_images([Message.user("only")])


def _api(messages: list[Message], thinking_on: bool = True) -> list[dict]:
    """The assistant side of Anthropic's mapping, enough to run the post-filter on."""
    out = []
    for m in messages:
        if m.role.value == "assistant":
            content: list[dict] = []
            if thinking_on:
                content += [{"type": "thinking", "thinking": t.thinking} for t in m.thinking]
            if m.content:
                content.append({"type": "text", "text": m.content})
            content += [{"type": "tool_use", "id": c.id} for c in m.tool_calls]
            out.append({"role": "assistant", "content": content if content else ""})
        else:
            out.append({"role": m.role.value, "content": "x"})
    return out


def test_earlier_thinking_is_dropped_and_the_current_turn_keeps_its_own() -> None:
    msgs = [
        Message.user("one"),
        Message.assistant("", tool_calls=call("a").tool_calls, thinking=thinking("t1")),
        result("a", img(1)),
        Message.assistant("seen", thinking=thinking("t2")),
        Message.user("two"),
        Message.assistant("", tool_calls=call("b").tool_calls, thinking=thinking("t3")),
        result("b"),
    ]
    out = wire.drop_earlier_thinking(msgs, _api(msgs))
    types = [
        [b["type"] for b in m["content"]] if isinstance(m["content"], list) else None for m in out
    ]
    assert types[1] == ["tool_use"]  # t1 gone
    assert types[3] == ["text"]  # t2 gone
    assert types[5] == ["thinking", "tool_use"]  # the current turn's t3 kept


def test_a_thinking_only_assistant_message_is_dropped_not_sent_empty() -> None:
    msgs = [
        Message.user("one"),
        Message.assistant("", thinking=thinking("only")),
        Message.user("two"),
        call("a"),
        result("a", img(1)),
        Message.user("three"),
    ]
    out = wire.drop_earlier_thinking(msgs, _api(msgs))
    assert len(out) == len(msgs) - 1
    assert all(m["content"] not in ("", []) for m in out)


def test_the_empty_string_a_thinking_off_build_produces_is_dropped_too() -> None:
    msgs = [
        Message.user("one"),
        Message.assistant("", thinking=thinking("only")),
        Message.user("two"),
        call("a"),
        result("a", img(1)),
        Message.user("three"),
    ]
    out = wire.drop_earlier_thinking(msgs, _api(msgs, thinking_on=False))
    assert all(m["content"] != "" for m in out)


def test_a_chat_with_no_earlier_image_is_returned_untouched() -> None:
    msgs = [Message.user("one"), Message.assistant("a", thinking=thinking()), Message.user("two")]
    api = _api(msgs)
    assert wire.drop_earlier_thinking(msgs, api) is api


def test_an_unclosed_tool_loop_after_an_image_is_detected_from_the_history() -> None:
    unclosed = [Message.user("one"), call("a"), result("a", img(1)), Message.user("two")]
    assert wire.unclosed_after_images(unclosed)
    closed = [
        Message.user("one"),
        call("a"),
        result("a", img(1)),
        Message.assistant("done"),
        Message.user("two"),
    ]
    assert not wire.unclosed_after_images(closed)
    # System messages between do not hide it.
    assert wire.unclosed_after_images(
        [
            Message.user("one"),
            call("a"),
            result("a", img(1)),
            Message.system("s"),
            Message.user("t"),
        ]
    )
    # No earlier image: not unclosed in DD6's sense.
    assert not wire.unclosed_after_images(
        [Message.user("one"), call("a"), result("a"), Message.user("two")]
    )


# ------------------------------------------------------------------ AC12 classification


@pytest.mark.parametrize("status", [400, 415, 422])
def test_these_statuses_trigger_the_fall_back(status: int) -> None:
    assert wire.is_image_rejection(status, "bad request")


@pytest.mark.parametrize("status", [401, 403, 404, 408, 409, 429, 503, 529, 500, None])
def test_these_never_trigger_it(status) -> None:
    assert not wire.is_image_rejection(status, "image input is not supported")


def test_500_triggers_only_for_ollama() -> None:
    assert wire.is_image_rejection(500, "missing data required for image input", ollama=True)
    assert not wire.is_image_rejection(500, "missing data required for image input")


def test_openrouters_404_triggers_only_when_it_mentions_image_or_modality_input() -> None:
    msg = "No endpoints found that support image input"
    assert wire.is_image_rejection(404, msg, openrouter=True)
    assert wire.is_image_rejection(404, "unsupported input modality", openrouter=True)
    assert not wire.is_image_rejection(404, "model not found", openrouter=True)
    assert not wire.is_image_rejection(404, msg)  # not for any other provider


@pytest.mark.parametrize(
    "message",
    [
        "This model's maximum context length is 8192 tokens",
        "prompt is too long: 300000 tokens",
        "request exceeds the context window",
        "too many tokens",
    ],
)
def test_a_context_length_message_never_triggers_it(message: str) -> None:
    assert wire.is_context_length_message(message)
    assert not wire.is_image_rejection(400, message)


def test_the_first_image_request_is_the_one_before_any_assistant_reply() -> None:
    assert wire.first_image_request(turn_with_images(img(1)))
    after = [*turn_with_images(img(1)), Message.assistant("looking"), call("c2"), result("c2")]
    assert not wire.first_image_request(after)
    # A second image result in the same step is still the first request.
    same_step = [Message.user("go"), call("a", "b"), result("a", img(1)), result("b", img(2))]
    assert wire.first_image_request(same_step)
    assert not wire.first_image_request([Message.user("go"), call("a"), result("a")])


def test_status_and_message_read_the_sdk_and_httpx_shapes() -> None:
    import httpx
    import httpx2
    import openai

    req = httpx.Request("POST", "http://x")
    sdk_response = httpx2.Response(400, request=httpx2.Request("POST", "http://x"))
    sdk = openai.BadRequestError("nope", response=sdk_response, body=None)
    assert wire.status_and_message(sdk)[0] == 400
    http = httpx.HTTPStatusError("m", request=req, response=httpx.Response(500, request=req))
    assert wire.status_and_message(http)[0] == 500
    assert wire.status_and_message(ConnectionError("down")) == (None, "down")
    assert wire.status_and_message(openai.APITimeoutError(request=req))[0] is None


def test_anthropic_image_blocks_are_replaced_by_their_text_once() -> None:
    api = [
        {"role": "user", "content": "go"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "a"}]},
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": "a",
                    "content": wire.anthropic_tool_result_content("the text", [img(1)]),
                }
            ],
        },
    ]
    assert wire.has_image_blocks(api)
    assert wire.strip_image_blocks(api, "invalid image")
    assert api[2]["content"][0]["content"] == "the text"
    assert not wire.has_image_blocks(api)
    assert not wire.strip_image_blocks(api, "invalid image")  # nothing left to strip


def test_the_anthropic_strip_declines_a_context_length_failure_and_a_later_request() -> None:
    def build(extra: list[dict]) -> list[dict]:
        block = {
            "type": "tool_result",
            "tool_use_id": "a",
            "content": wire.anthropic_tool_result_content("t", [img(1)]),
        }
        return [{"role": "user", "content": [block]}, *extra]

    assert not wire.strip_image_blocks(build([]), "prompt is too long: 250000 tokens")
    assert not wire.strip_image_blocks(build([{"role": "assistant", "content": "ok"}]), "bad")
