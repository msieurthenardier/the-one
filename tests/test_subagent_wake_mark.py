"""The wake mark on a user message (M41 F3 L2, DD9): codec, replay, taint and the outside reader.

The chat search skip and the provider payload have their cases in
``test_chat_search_index.py`` and ``test_llm_provider_cross_provider_history.py``.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from _routine_tools_env import NAME, add_chat, asst, call, done, make_agent, run_turn, setup_agent

from the_one.agent._context import TurnContext
from the_one.agent.taint import SUBAGENT_REPORT_SOURCE, compute_taint
from the_one.db.codec import (
    decode_messages,
    encode_messages,
    message_from_dict,
    message_to_dict,
    messages_to_ui_events,
    read_subagent_wake,
)
from the_one.db.connection import get_connection
from the_one.db.repositories import AgentNoteRepository
from the_one.gleepglorp.outside import _typed_text, collect
from the_one.interfaces.web.app import _bind_turn_user_marks
from the_one.llm.base import Message, Role, ToolCall

WAKE = {"kind": "returned", "handles": ["s1", "s2"], "names": ["Scout", "Writer"]}


def wake_message(text: str = "s1 returned") -> Message:
    msg = Message.user(text)
    msg.subagent_wake = dict(WAKE)
    return msg


# ── the codec ────────────────────────────────────────────────────────────


def test_the_mark_round_trips_and_is_absent_when_unset() -> None:
    assert message_from_dict(message_to_dict(wake_message())).subagent_wake == WAKE
    assert "subagent_wake" not in message_to_dict(Message.user("plain"))
    assert decode_messages(encode_messages([wake_message()]))[0].subagent_wake == WAKE


@pytest.mark.parametrize(
    "value",
    [
        None,
        "returned",
        [],
        {},
        {"kind": "other", "handles": [], "names": []},
        {"kind": "returned", "handles": "s1", "names": []},
        {"kind": "returned", "handles": ["s1"]},
        {"kind": "returned", "handles": ["s1", 2], "names": []},
        {"kind": "checkin", "handles": [], "names": [None]},
    ],
)
def test_an_unknown_value_reads_as_none(value) -> None:
    assert read_subagent_wake(value) is None
    stored = message_to_dict(Message.user("x"))
    stored["subagent_wake"] = value
    assert message_from_dict(stored).subagent_wake is None


def test_a_clean_value_drops_unknown_keys_and_is_copied() -> None:
    raw = {"kind": "checkin", "handles": ["s1"], "names": ["A"], "extra": "x"}
    got = read_subagent_wake(raw)
    assert got == {"kind": "checkin", "handles": ["s1"], "names": ["A"]}
    got["handles"].append("s9")
    assert raw["handles"] == ["s1"]


def test_the_replay_event_carries_the_mark_and_its_content() -> None:
    plain, marked = Message.user("hello"), wake_message("s1 returned: see its report")
    events = messages_to_ui_events([plain, marked])
    assert "subagent_wake" not in events[0]
    assert events[1]["subagent_wake"] == WAKE
    assert events[1]["content"] == "s1 returned: see its report"  # the client draws a notice
    assert events[1]["source"] == "restored"


# ── the bind (the web layer's own helper) ────────────────────────────────


def test_the_bind_sets_the_mark_on_the_turns_user_message_only() -> None:
    agent = SimpleNamespace(messages=[Message.assistant("old"), Message.user("woken")])
    session = SimpleNamespace(agent=agent, platform=None)
    _bind_turn_user_marks(session, 1, None, None, dict(WAKE))  # type: ignore[arg-type]
    assert agent.messages[1].subagent_wake == WAKE
    assert agent.messages[0].subagent_wake is None
    other = SimpleNamespace(agent=SimpleNamespace(messages=[Message.user("x")]), platform=None)
    _bind_turn_user_marks(other, 0, None)  # type: ignore[arg-type]  # three arguments, as before
    assert other.agent.messages[0].subagent_wake is None


# ── the taint ────────────────────────────────────────────────────────────


@pytest.fixture
async def conn(isolated_db):
    c = await get_connection()
    await setup_agent(c)
    await add_chat(c, "sess-1")
    return c


async def notes(conn):
    return await AgentNoteRepository(conn).list_for_agent(NAME)


def save(text: str, cid: str):
    return asst(call(cid, "save_note", text=text))


async def test_a_note_written_in_a_subagent_call_is_untrusted_and_so_is_one_in_a_later_turn(
    conn,
) -> None:
    agent = await make_agent(
        [save("from the wake turn", "n1"), done(), save("later", "n2"), done()]
    )
    # The wake call: untrusted from its first message (the mark is bound only after the step).
    ctx = TurnContext(session_id="sess-1", untrusted_sources=[SUBAGENT_REPORT_SOURCE])
    pre = len(agent.messages)
    await run_turn(agent, "s1 returned", ctx=ctx)
    first = (await notes(conn))[0]
    assert first.untrusted is True and SUBAGENT_REPORT_SOURCE in first.untrusted_sources
    # The app binds the stored mark; a later ordinary turn of the same chat is still flagged.
    _bind_turn_user_marks(SimpleNamespace(agent=agent, platform=None), pre, None, None, WAKE)  # type: ignore[arg-type]
    await run_turn(agent, "thanks, and one more thing")
    later = [n for n in await notes(conn) if n.text == "later"][0]
    assert later.untrusted is True and SUBAGENT_REPORT_SOURCE in later.untrusted_sources


async def test_an_ordinary_turn_with_no_mark_stays_trusted(conn) -> None:
    agent = await make_agent([save("plain", "n1"), done()])
    await run_turn(agent, "hello")
    (note,) = await notes(conn)
    assert note.untrusted is False


def test_compute_taint_reads_the_stored_mark_and_the_current_turns_sources() -> None:
    wake = wake_message()
    agent = SimpleNamespace(
        messages=[
            wake,
            Message.assistant("", tool_calls=[ToolCall(id="k", name="save_note", arguments={})]),
        ]
    )
    assert compute_taint(agent, "k", TurnContext(session_id="s")) == (
        True,
        [SUBAGENT_REPORT_SOURCE],
    )
    wake.subagent_wake = None
    assert compute_taint(agent, "k", TurnContext(session_id="s")) == (False, [])
    ctx = TurnContext(session_id="s", untrusted_sources=[SUBAGENT_REPORT_SOURCE])
    assert compute_taint(agent, "k", ctx) == (True, [SUBAGENT_REPORT_SOURCE])


# ── GleepGlorp's outside reader ──────────────────────────────────────────


def test_a_wake_message_is_not_operator_typed_text() -> None:
    assert _typed_text(Message.user("see https://typed.test/x")) == "see https://typed.test/x"
    marked = wake_message("see https://planted.test/x")
    assert _typed_text(marked) is None
    assert marked.role == Role.USER


def test_the_current_turn_of_an_untrusted_source_drops_its_unmarked_user_message() -> None:
    history = [
        Message.user("old https://a.test"),
        Message.user("now https://b.test"),
        Message.assistant("", tool_calls=[ToolCall(id="c1", name="web_search", arguments={})]),
    ]
    agent = SimpleNamespace(messages=history)
    turn = TurnContext(session_id="s", untrusted_sources=[SUBAGENT_REPORT_SOURCE])
    assert collect(agent, "c1", turn).typed_urls == {"https://a.test"}  # type: ignore[union-attr]
    assert collect(agent, "c1", TurnContext(session_id="s")).typed_urls == {  # type: ignore[union-attr]
        "https://a.test",
        "https://b.test",
    }
