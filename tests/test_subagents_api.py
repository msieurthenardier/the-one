"""Mission 41 Flight 1 leg 2: the sub-agents setter route, the guards on the agent write
routes, and the two read routes of the record (DD2, DD12).
"""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient

from tests._api_app import shared_app
from tests._credential_helpers import auth_headers
from tests._schema_template import connect_template_db
from the_one.db import _subagent_runs, codec
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository, SQLiteAgentStore
from the_one.encryption import Encryptor
from the_one.llm.base import Message, ToolCall, ToolResult

SET = "/api/agents/ag/subagents"


@pytest.fixture
async def client(tmp_path):
    conn = await connect_template_db(tmp_path / "test.db")
    encryptor = Encryptor(Fernet.generate_key(), key_path=tmp_path / "test.key")
    with (
        patch("the_one.interfaces.web.api.get_connection", return_value=conn),
        patch("the_one.interfaces.web.api.get_encryptor", return_value=encryptor),
    ):
        async with AsyncClient(
            transport=ASGITransport(app=shared_app()),
            base_url="http://test",
            headers=auth_headers(),
        ) as c:
            c.conn = conn  # type: ignore[attr-defined]
            c.store = SQLiteAgentStore(conn)  # type: ignore[attr-defined]
            body = {"name": "ag", "description": "d", "subagents_enabled": False}
            resp = await c.post("/api/agents", json=body)
            assert resp.status_code == 201, resp.text
            yield c
    await conn.close()


async def stored(client) -> tuple[bool, int]:
    cfg = await client.store.load("ag")
    return cfg.subagents_enabled, cfg.subagents_limit


# ── the guards on the agent write routes ─────────────────────────────────


async def test_agent_responses_carry_both_fields(client) -> None:
    for resp in (
        await client.get("/api/agents/ag"),
        await client.put("/api/agents/ag", json={"description": "e"}),
    ):
        assert (resp.json()["subagents_enabled"], resp.json()["subagents_limit"]) == (False, 5)
    listed = next(a for a in (await client.get("/api/agents")).json() if a["name"] == "ag")
    assert (listed["subagents_enabled"], listed["subagents_limit"]) == (False, 5)


@pytest.mark.parametrize(
    "body,want",
    [
        ({}, (True, 5)),
        ({"subagents_limit": 9}, (True, 9)),
        ({"subagents_enabled": False}, (False, 5)),
        ({"subagents_enabled": False, "subagents_limit": 1}, (False, 1)),
        ({"subagents_enabled": True, "subagents_limit": 20}, (True, 20)),
    ],
)
async def test_post_stores_sub_agents_on_unless_the_body_says_otherwise(client, body, want) -> None:
    resp = await client.post("/api/agents", json={"name": "fresh", **body})
    assert resp.status_code == 201, resp.text
    assert (resp.json()["subagents_enabled"], resp.json()["subagents_limit"]) == want
    cfg = await client.store.load("fresh")
    assert (cfg.subagents_enabled, cfg.subagents_limit) == want


@pytest.mark.parametrize(
    "key,value",
    [
        ("subagents_enabled", None),
        ("subagents_enabled", "yes"),
        ("subagents_enabled", 1),
        ("subagents_limit", None),
        ("subagents_limit", "9"),
        ("subagents_limit", 0),
        ("subagents_limit", 21),
        ("subagents_limit", 5.5),
        ("subagents_limit", True),
    ],
)
async def test_post_refuses_a_bad_value_on_its_loc_and_stores_nothing(client, key, value) -> None:
    resp = await client.post("/api/agents", json={"name": "fresh", key: value})
    assert resp.status_code == 422
    assert [d["loc"] for d in resp.json()["detail"]] == [[key]]
    assert not await client.store.exists("fresh")


async def test_a_legacy_json_agent_is_imported_off(client, tmp_path, monkeypatch) -> None:
    from the_one.agent.config import AgentConfig
    from the_one.agent.store import FilesystemConfigStore
    from the_one.config import settings
    from the_one.db.migration import migrate_json_to_sqlite

    monkeypatch.setattr(settings, "data_dir", tmp_path / "legacy")
    files = FilesystemConfigStore(settings.agents_dir)
    files.save(AgentConfig(name="old"))
    files.save(AgentConfig(name="named", subagents_enabled=True, subagents_limit=9))
    assert await migrate_json_to_sqlite(client.store) == 2
    for name in ("old", "named"):
        cfg = await client.store.load(name)
        assert (cfg.subagents_enabled, cfg.subagents_limit) == (False, 5), name


async def test_put_cannot_set_or_reset_them_and_a_rename_keeps_them(client) -> None:
    resp = await client.put(
        "/api/agents/ag",
        json={"description": "d", "subagents_enabled": True, "subagents_limit": 9},
    )
    assert resp.status_code == 200
    assert await stored(client) == (False, 5)
    assert (await client.put(SET, json={"enabled": True, "limit": 9})).status_code == 200
    for body in ({"description": "o"}, {"subagents_enabled": False, "subagents_limit": 5}):
        resp = await client.put("/api/agents/ag", json={"description": "d", **body})
        assert resp.status_code == 200
        assert (resp.json()["subagents_enabled"], resp.json()["subagents_limit"]) == (True, 9)
        assert await stored(client) == (True, 9)
    resp = await client.post("/api/agents/ag/rename", json={"new_name": "renamed"})
    assert resp.status_code == 200, resp.text
    cfg = await client.store.load("renamed")
    assert (cfg.subagents_enabled, cfg.subagents_limit) == (True, 9)


# ── the setter route ─────────────────────────────────────────────────────


async def test_setter_sets_only_the_fields_given_and_reads_back(client) -> None:
    resp = await client.put(SET, json={"limit": 9})
    assert (resp.status_code, resp.json()) == (200, {"enabled": False, "limit": 9})
    resp = await client.put(SET, json={"enabled": True})
    assert resp.json() == {"enabled": True, "limit": 9}
    resp = await client.put(SET, json={"enabled": False, "limit": 1, "unknown": "x"})
    assert resp.json() == {"enabled": False, "limit": 1}
    resp = await client.put(SET, json={"enabled": True, "limit": None})  # null is absent
    assert resp.json() == {"enabled": True, "limit": 1}
    assert await stored(client) == (True, 1)


@pytest.mark.parametrize(
    "body,field",
    [
        ({"enabled": "true"}, "enabled"),
        ({"enabled": 1}, "enabled"),
        ({"limit": "5"}, "limit"),
        ({"limit": 5.0}, "limit"),
        ({"limit": True}, "limit"),
        ({"limit": 0}, "limit"),
        ({"limit": 21}, "limit"),
    ],
)
async def test_a_bad_value_is_a_422_on_its_loc_without_an_echo(client, body, field) -> None:
    resp = await client.put(SET, json=body)
    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert isinstance(detail, list) and detail[0]["loc"] == [field] and detail[0]["msg"]
    assert "input" not in resp.text
    assert await stored(client) == (False, 5)


async def test_a_submitted_value_is_not_echoed(client) -> None:
    resp = await client.put(SET, json={"limit": "SUBMITTED-VALUE"})
    assert resp.status_code == 422 and "SUBMITTED-VALUE" not in resp.text


@pytest.mark.parametrize("body", [{}, {"enabled": None, "limit": None}, {"other": 1}])
async def test_a_body_with_neither_key_is_the_string_422(client, body) -> None:
    resp = await client.put(SET, json=body)
    assert (resp.status_code, resp.json()["detail"]) == (422, "Give enabled or limit.")


async def test_a_body_that_is_not_json_or_not_an_object_is_a_422(client) -> None:
    resp = await client.put(SET, content=b"not json", headers={"content-type": "application/json"})
    assert (resp.status_code, resp.json()["detail"]) == (422, "Request body must be JSON")
    for raw in (b"[]", b"[1]", b'"x"', b"5", b"null"):
        resp = await client.put(SET, content=raw, headers={"content-type": "application/json"})
        assert resp.status_code == 422
        assert (resp.json()["detail"][0]["type"], resp.json()["detail"][0]["loc"]) == (
            "model_type",
            [],
        )


async def test_reserved_and_unknown_names_and_the_body_comes_first(client) -> None:
    for name in ("default", "GleepGlorp", "gleepglorp", "DEFAULT"):
        resp = await client.put(f"/api/agents/{name}/subagents", json={"enabled": True})
        assert resp.status_code == 422 and isinstance(resp.json()["detail"], str)
    resp = await client.put("/api/agents/GleepGlorp/subagents", json={"limit": 0})
    assert resp.status_code == 422 and resp.json()["detail"][0]["loc"] == ["limit"]
    resp = await client.put("/api/agents/nobody/subagents", json={"enabled": True})
    assert resp.status_code == 404


@pytest.mark.parametrize(
    "method,path",
    [
        ("PUT", SET),
        ("GET", "/api/chat/sessions/chat1/subagents"),
        ("GET", "/api/chat/sessions/chat1/subagents/sub_" + "0" * 16),
        ("GET", "/api/chat/sessions/chat1/subagents?current=1"),
        ("POST", "/api/chat/sessions/chat1/subagents/stop"),
        ("POST", "/api/chat/sessions/chat1/subagents/sub_" + "0" * 16 + "/stop"),
    ],
)
async def test_every_route_needs_the_credential(tmp_path, monkeypatch, method, path) -> None:
    from the_one import api_credential
    from the_one.config import settings

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(api_credential, "_cache", {})
    monkeypatch.setattr(api_credential, "_sources", [api_credential.FileCredentialSource()])
    from the_one.interfaces.web.app import app  # the real app: its gate is registered

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as c:
        r = await c.request(method, path, json={"enabled": True} if method == "PUT" else None)
    assert r.status_code == 401


# ── the read routes ──────────────────────────────────────────────────────

ROW_KEYS = {
    "id", "handle", "seq", "name", "task", "provider_name", "provider_type", "model", "state",
    "reason", "report", "tool_call_id", "input_tokens", "output_tokens", "step_count",
    "delivered_at", "created_at", "started_at", "ended_at", "last_activity_at",
}  # fmt: skip


def enc(msg: Message) -> str:
    return json.dumps(codec.message_to_dict(msg))


def transcript() -> list[Message]:
    """A user message, an assistant message with two tool calls, their results, a reply."""
    calls = [ToolCall(id="c1", name="a", arguments={}), ToolCall(id="c2", name="b", arguments={})]
    return [
        Message.user("do it"),
        Message.assistant("working", tool_calls=calls),
        Message.tool(ToolResult(tool_call_id="c1", content="r1")),
        Message.tool(ToolResult(tool_call_id="c2", content="r2")),
        Message.assistant("all done"),
    ]


async def bare_run(client, **over):
    kw = dict(
        session_id="chat1",
        name="n",
        task="t",
        provider_name=None,
        provider_type=None,
        model=None,
        tool_call_id=None,
    )
    return await _subagent_runs.create_run(client.conn, **{**kw, **over})


@pytest.fixture
async def seeded(client):
    await ChatSessionRepository(client.conn).create(
        ChatSession(id="chat1", agent_name="ag", title="t", messages='[{"secret": "CHATTEXT"}]')
    )
    run = await bare_run(client, task="T" * 300, provider_name="p", model="m")
    for m in transcript():
        await _subagent_runs.append_step(client.conn, run["id"], enc(m))
    await client.conn.execute(
        "UPDATE subagent_runs SET report = ? WHERE id = ?", ("R" * 200, run["id"])
    )
    await client.conn.commit()
    return run


async def test_the_list_is_in_seq_order_with_previews(client, seeded) -> None:
    second = await bare_run(client, name="two", task="x" * 200)
    resp = await client.get("/api/chat/sessions/chat1/subagents")
    assert resp.status_code == 200
    rows = resp.json()["subagents"]
    assert [r["id"] for r in rows] == [seeded["id"], second["id"]]
    assert [r["handle"] for r in rows] == ["s1", "s2"]
    assert set(rows[0]) == ROW_KEYS
    assert rows[0]["task"] == "T" * 199 + "…"  # 300 characters: cut to 199 and the mark
    assert rows[0]["report"] == "R" * 200  # exactly 200 is not cut
    assert rows[1]["task"] == "x" * 200 and rows[1]["report"] is None
    assert "CHATTEXT" not in resp.text


async def test_the_list_for_a_chat_with_none_and_for_an_unknown_chat(client) -> None:
    await ChatSessionRepository(client.conn).create(ChatSession(id="empty", agent_name="ag"))
    resp = await client.get("/api/chat/sessions/empty/subagents")
    assert (resp.status_code, resp.json()) == (200, {"subagents": []})
    resp = await client.get("/api/chat/sessions/no-such-chat-ID/subagents")
    assert (resp.status_code, resp.json()["detail"]) == (404, "Chat not found.")
    assert "no-such-chat-ID" not in resp.text


async def test_the_detail_has_the_whole_row_events_and_last_seq(client, seeded) -> None:
    resp = await client.get(f"/api/chat/sessions/chat1/subagents/{seeded['id']}")
    assert resp.status_code == 200
    got = resp.json()
    assert set(got) == ROW_KEYS | {"events", "last_seq"}
    assert got["task"] == "T" * 300 and got["report"] == "R" * 200
    assert got["last_seq"] == 5
    expected = codec.messages_to_ui_events(transcript())
    assert [{k: v for k, v in e.items() if k != "ts"} for e in got["events"]] == [
        {k: v for k, v in e.items() if k != "ts"} for e in expected
    ]
    assert "CHATTEXT" not in resp.text


async def test_after_returns_the_tail_of_the_whole_rendering_for_every_n(client, seeded) -> None:
    url = f"/api/chat/sessions/chat1/subagents/{seeded['id']}"
    whole = (await client.get(url)).json()["events"]
    assert len(whole) >= 5
    for n in range(0, 7):
        got = (await client.get(url, params={"after": n})).json()
        cut = len(codec.messages_to_ui_events(transcript()[:n]))
        assert got["events"] == whole[cut:], n
    tail = (await client.get(url, params={"after": 2})).json()["events"]
    result = next(e for e in tail if e["type"] == "tool_result")
    assert result["tool_call_id"] == "c1" and result["parent_message_id"] == "replay-msg-1"
    assert (await client.get(url, params={"after": 5})).json()["events"] == []


@pytest.mark.parametrize("after", ["-1", "x", "1.5", "", "1e2", " 1", "٣"])
async def test_a_bad_after_is_a_fixed_422(client, seeded, after) -> None:
    url = f"/api/chat/sessions/chat1/subagents/{seeded['id']}"
    resp = await client.get(url, params={"after": after})
    assert resp.status_code == 422
    assert resp.json()["detail"] == "after must be a non-negative whole number."


async def test_a_run_with_no_steps_and_a_corrupt_step(client, seeded) -> None:
    bare = await bare_run(client, name="bare")
    got = (await client.get(f"/api/chat/sessions/chat1/subagents/{bare['id']}")).json()
    assert (got["events"], got["last_seq"]) == ([], 0)
    await _subagent_runs.append_step(client.conn, bare["id"], "{not json")
    await _subagent_runs.append_step(client.conn, bare["id"], enc(Message.user("hi")))
    resp = await client.get(f"/api/chat/sessions/chat1/subagents/{bare['id']}")
    assert resp.status_code == 200
    assert [(e["type"], e["content"]) for e in resp.json()["events"]] == [("user", "hi")]
    assert resp.json()["last_seq"] == 2


async def test_every_miss_is_the_same_fixed_404(client, seeded) -> None:
    await ChatSessionRepository(client.conn).create(ChatSession(id="chat2", agent_name="ag"))
    paths = [
        f"/api/chat/sessions/chat2/subagents/{seeded['id']}",  # another chat's run
        "/api/chat/sessions/chat1/subagents/sub_" + "0" * 16,  # unknown
        "/api/chat/sessions/chat1/subagents/not-an-id",  # malformed
        "/api/chat/sessions/nochat/subagents/" + seeded["id"],  # unknown chat
    ]
    for path in paths:
        resp = await client.get(path)
        assert (resp.status_code, resp.json()["detail"]) == (404, "Sub-agent not found."), path
        assert "not-an-id" not in resp.text
