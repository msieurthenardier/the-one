"""``PrefixAPI``'s own rule (sortie 38): one test per way to break it, one per allowed omission."""

from __future__ import annotations

import copy
import json

import httpx2
import pytest
from _prefix_api import MISMATCH, PrefixAPI, require, thinking_sent

URL = "https://api.anthropic.com/v1/messages"
TOOL = {"name": "t", "description": "d", "input_schema": {"type": "object"}}
ASK = {"type": "adaptive"}


def _send(api: PrefixAPI, body: dict) -> httpx2.Response:
    return api.handler(httpx2.Request("POST", URL, json=body))


def _body(messages: list, **over) -> dict:
    return {
        "model": "claude-sonnet-5-6",
        "max_tokens": 10,
        "system": "sys",
        "tools": [TOOL],
        "thinking": ASK,
        "messages": messages,
        **over,
    }


def _chat() -> tuple[PrefixAPI, dict]:
    """Two answered turns, and the next request's body: thinking blocks 0, 1 and 2."""
    api = PrefixAPI()
    api.script(
        [("thinking", "a"), ("text", "one"), ("thinking", "b"), ("tool", "t", {})],
        [("thinking", "c"), ("text", "two")],
    )
    messages = [{"role": "user", "content": "q1"}]
    first = _send(api, _body(messages)).json()["content"]
    messages = [
        *messages,
        {"role": "assistant", "content": first},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "x", "content": "r"}]},
    ]
    second = _send(api, _body(messages)).json()["content"]
    messages = [
        *messages,
        {"role": "assistant", "content": second},
        {"role": "user", "content": "q3"},
    ]
    body = _body(copy.deepcopy(messages))
    require(len(thinking_sent(body)) == 3, "three blocks")
    return api, body


HEADERS = {"anthropic-beta": "inline-tools-2026-09-15"}
NEW = {"name": "n", "description": "d", "input_schema": {"type": "object"}}
ADD = {"type": "tool_addition", "tool": {"type": "tool_definition", "definition": NEW}}


def _remove(name: str) -> dict:
    return {"type": "tool_removal", "tool": {"type": "tool_reference", "name": name}}


def _change(*blocks: dict) -> dict:
    return {"role": "system", "content": list(blocks)}


USER = {"role": "user", "content": "q"}
BY_NAME = {"type": "tool_addition", "tool": {"type": "tool_reference", "name": "n"}}
USE = {"type": "tool_use", "id": "x", "name": "gone", "input": {}}
RESULT = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "x", "content": "r"}]}


def _post(api: PrefixAPI, messages: list, headers: dict = HEADERS, **over) -> str | None:
    request = httpx2.Request("POST", URL, json=_body(messages, **over), headers=headers)
    status = api.handler(request).status_code
    return None if status == 200 else api.violations[-1]


@pytest.mark.parametrize(
    "messages",
    [
        [USER, _change(ADD)],
        [USER, _change(_remove("t"))],
        [USER, _change(ADD), {"role": "assistant", "content": "a"}, USER, _change(_remove("n"))],
        # History calling a tool no longer offered, or never declared, is not refused.
        [USER, {"role": "assistant", "content": [USE]}, RESULT],
        [USER, {"role": "assistant", "content": [USE]}, RESULT, _change(ADD)],
    ],
)
def test_allowed_tool_changes(messages):
    assert _post(PrefixAPI(), messages) is None


@pytest.mark.parametrize(
    ("messages", "rule"),
    [
        ([_change(ADD), USER], "placement"),
        ([USER, {"role": "assistant", "content": "a"}, _change(ADD)], "placement"),
        ([USER, _change(ADD), USER], "placement"),
        ([USER, {"role": "assistant", "content": [USE]}, _change(ADD), RESULT], "placement"),
        ([USER, _change(ADD), _change(_remove("n"))], "placement"),
        ([USER, _change(_remove("nope"))], "reference"),
        ([USER, _change(BY_NAME)], "reference"),
    ],
)
def test_refused_tool_changes(messages, rule):
    assert _post(PrefixAPI(), messages) == rule


def test_tool_changes_need_their_beta_and_names_are_unique():
    assert _post(PrefixAPI(), [USER, _change(ADD)], headers={}) == "beta"
    assert _post(PrefixAPI(), [USER], tools=[TOOL, TOOL]) == "names"


@pytest.mark.parametrize("name", ["gone", "t"])
def test_a_new_reply_may_only_call_a_tool_on_offer(name):
    api = PrefixAPI()
    api.script([("tool", name, {})])
    assert _post(api, [USER, _change(_remove("t"))]) == "call"


@pytest.mark.parametrize("edit", ["changed", "moved"])
def test_an_earlier_tool_change_is_part_of_the_conversation(edit):
    api = PrefixAPI()
    messages = [USER, _change(ADD)]
    reply = api.handler(httpx2.Request("POST", URL, json=_body(messages), headers=HEADERS))
    said = {"role": "assistant", "content": reply.json()["content"]}
    assert _post(api, [*messages, said, USER]) is None
    if edit == "changed":
        later = [USER, _change(ADD, _remove("t")), said, USER]
    else:
        later = [USER, said, USER, _change(ADD)]
    assert _post(api, later) == "messages"


def test_the_unchanged_request_is_answered():
    api, body = _chat()
    assert _send(api, body).status_code == 200
    assert api.violations == []


def _system(body):
    body["system"] = "other"


def _tools(body):
    body["tools"] = [TOOL, {**TOOL, "name": "u"}]


def _earlier_message(body):
    body["messages"][0]["content"] = "q1 changed"


def _same_reply(body):
    body["messages"][1]["content"][1]["text"] = "ONE"


def _edited_block(body):
    body["messages"][1]["content"][0]["thinking"] = "edited"


def _unknown_block(body):
    body["messages"][1]["content"][0]["signature"] = "forged"


def _middle_left_out(body):
    del body["messages"][1]["content"][2]


def _reordered(body):
    content = body["messages"][1]["content"]
    content[0], content[2] = content[2], content[0]


@pytest.mark.parametrize(
    "change,kind",
    [
        (_system, "system"),
        (_tools, "tools"),
        (_earlier_message, "messages"),
        (_same_reply, "reply"),
        (_edited_block, "thinking"),
        (_unknown_block, "thinking"),
        (_middle_left_out, "thinking"),
        (_reordered, "reply"),
    ],
)
def test_a_broken_request_is_refused_with_the_apis_error(change, kind):
    api, body = _chat()
    change(body)
    reply = _send(api, body)
    assert reply.status_code == 400
    assert reply.json()["error"]["message"] == MISMATCH.format(kind)
    assert api.violations == [kind]


def _older_left_out(body):
    reply = body["messages"][1]["content"]
    reply[:] = [b for b in reply if b["type"] != "thinking"]


def _newer_left_out(body):
    reply = body["messages"][3]["content"]
    reply[:] = [b for b in reply if b["type"] != "thinking"]


def _all_left_out(body):
    _older_left_out(body)
    _newer_left_out(body)


def _cache_markers_and_list_text(body):
    body["system"] = [{"type": "text", "text": "sys", "cache_control": {"type": "ephemeral"}}]
    body["messages"][0]["content"] = [{"type": "text", "text": "q1"}]
    body["tools"] = [{**TOOL, "cache_control": {"type": "ephemeral"}}]


@pytest.mark.parametrize(
    "change",
    [_older_left_out, _newer_left_out, _all_left_out, _cache_markers_and_list_text],
)
def test_an_allowed_difference_is_answered(change):
    api, body = _chat()
    change(body)
    assert _send(api, body).status_code == 200
    assert api.violations == []


def test_a_message_that_is_only_thinking_is_dropped_from_the_comparison():
    api = PrefixAPI()
    api.script([("thinking", "a")], [("thinking", "b"), ("text", "x")])
    q1, q2 = {"role": "user", "content": "q1"}, {"role": "user", "content": "q2"}
    only = _send(api, _body([q1])).json()["content"]
    messages = [q1, {"role": "assistant", "content": only}, q2]
    second = _send(api, _body(messages)).json()["content"]
    # The thinking-only reply is gone altogether.
    after = _body([q1, q2, {"role": "assistant", "content": second}, q1])
    assert _send(api, after).status_code == 200


def test_thinking_is_returned_only_when_asked_for_and_streams_are_sse():
    api = PrefixAPI()
    plain = _body([{"role": "user", "content": "q"}])
    del plain["thinking"]
    assert [b["type"] for b in _send(api, plain).json()["content"]] == ["text"]
    streamed = _send(api, {**_body([{"role": "user", "content": "q"}]), "stream": True})
    events = [json.loads(line[6:]) for line in streamed.text.splitlines() if line[:6] == "data: "]
    assert {e.get("delta", {}).get("type") for e in events} >= {"signature_delta", "text_delta"}


def test_a_model_is_looked_up_by_id():
    reply = PrefixAPI().handler(
        httpx2.Request("GET", "https://api.anthropic.com/v1/models/claude-sonnet-5-6")
    )
    assert reply.json()["id"] == "claude-sonnet-5-6"


def test_require_fails_without_an_assertion_error():
    with pytest.raises(pytest.fail.Exception):
        require(False, "setup")
