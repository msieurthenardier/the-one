"""Sub-agent routes (Mission 41 Flight 1, DD2 and DD12), in their own router like
``chat_read_api.py``.

``PUT /api/agents/{name}/subagents`` sets an existing agent's sub-agents switch and limit from
the operator's editor. They are otherwise written only when an agent is created
(``POST /api/agents``, on unless the body says otherwise) and by an approved GleepGlorp change
(``change_agent``); ``PUT /api/agents/{name}`` keeps the stored values and no agent tool can
write them. The two
read routes serve the record: ``GET /api/chat/sessions/{session_id}/subagents`` lists a chat's
runs (``task`` and ``report`` as previews) and ``.../subagents/{run_id}`` returns one run whole
with its steps rendered as the transcript's own events.

The router has no prefix; ``api.py`` attaches it to ``api.router`` (prefix ``/api``) at the
bottom of that module. Handlers reach ``api.py`` helpers through ``_api`` at call time. The body
of the setter is parsed by ``_api._rules_body`` so a 422 never echoes a submitted value; the
read routes check their input by hand with fixed sentences (the app has no
``RequestValidationError`` handler, so a typed ``Query`` would echo the input). Nothing here
logs a task or a report.

M41 F2: ``?current=1`` on the list returns the manager's latest-turn runs with ``activity``,
``tool_calls`` and the chat's ``limit``; ``?after=N`` on the detail decodes only new steps; two
POST routes stop one sub-agent or all of a chat's (``stopped_by_operator``) without ending the
turn. The frame that tells windows to re-read is ``the_one.subagents.notify``.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, StrictBool, StrictInt

from the_one.db import _subagent_runs, codec
from the_one.interfaces.web import _subagents_wiring
from the_one.naming import is_reserved_agent_name
from the_one.subagents.manager import get_manager

logger = logging.getLogger(__name__)


class _ApiModule:
    """Call-time lookup of ``api.py`` names (no import at load: ``api`` imports this module)."""

    def __getattr__(self, name: str) -> Any:
        from the_one.interfaces.web import api

        return getattr(api, name)


_api = _ApiModule()

router = APIRouter()

RUN_ID_RE = re.compile(r"sub_[0-9a-f]{16}")
PREVIEW_CHARS = 200
MSG_GIVE_ONE = "Give enabled or limit."
MSG_RESERVED = "That agent can't start sub-agents."
MSG_NO_CHAT = "Chat not found."
MSG_NO_RUN = "Sub-agent not found."
MSG_BAD_AFTER = "after must be a non-negative whole number."
MSG_BAD_CURRENT = "current must be 1."
MSG_ENDED = "This sub-agent has already ended."


class _SubagentsBody(BaseModel):
    # No model_config: an unknown key is ignored, as the Routines switches' body does.
    enabled: StrictBool | None = None
    limit: StrictInt | None = Field(None, ge=_subagent_runs.LIMIT_MIN, le=_subagent_runs.LIMIT_MAX)


@router.put("/agents/{name}/subagents")
async def set_agent_subagents(name: str, request: Request) -> dict[str, Any]:
    body = await _api._rules_body(request, _SubagentsBody)
    if is_reserved_agent_name(name):
        raise HTTPException(status_code=422, detail=MSG_RESERVED)
    await _api._load_agent_or_404(name)
    if body.enabled is None and body.limit is None:
        raise HTTPException(status_code=422, detail=MSG_GIVE_ONE)
    conn = await _api.get_connection()
    try:
        await _subagent_runs.set_agent_settings(conn, name, enabled=body.enabled, limit=body.limit)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Agent not found: {name}")
    await _subagents_wiring.sync_mark(conn, name)
    _store, fresh = await _api._load_agent_or_404(name)
    return {"enabled": fresh.subagents_enabled, "limit": fresh.subagents_limit}


def _preview(text: str | None) -> str | None:
    if text is None or len(text) <= PREVIEW_CHARS:
        return text
    return text[: PREVIEW_CHARS - 1] + "…"


def _view(row: dict[str, Any], *, whole: bool) -> dict[str, Any]:
    out = {k: v for k, v in row.items() if k != "session_id"}
    out["handle"] = f"s{row['seq']}"
    if not whole:
        out["task"] = _preview(row["task"])
        out["report"] = _preview(row["report"])
    return out


async def _require_chat(conn: Any, session_id: str) -> None:
    async with conn.execute("SELECT 1 FROM chat_sessions WHERE id = ?", (session_id,)) as cur:
        if await cur.fetchone() is None:
            raise HTTPException(status_code=404, detail=MSG_NO_CHAT)


def _parse_after(request: Request) -> int:
    raw = request.query_params.get("after")
    if raw is None:
        return 0
    if not (raw.isascii() and raw.isdigit()):
        raise HTTPException(status_code=422, detail=MSG_BAD_AFTER)
    return int(raw)


def _parse_current(request: Request) -> bool:
    raw = request.query_params.get("current")
    if raw is None:
        return False
    if raw != "1":
        raise HTTPException(status_code=422, detail=MSG_BAD_CURRENT)
    return True


async def _activity(conn: Any, row: dict[str, Any]) -> dict[str, Any] | None:
    """What a running run is doing now, from targeted reads (never the whole step list): none
    stored yet is waiting for the model; the last step that holds tool calls, with calls not
    all answered by the results stored after it, is a tool; otherwise it is thinking."""
    if row["state"] != _subagent_runs.RUNNING:
        return None
    if not row["step_count"]:
        return {"kind": "waiting_for_model"}
    found = await _subagent_runs.last_tool_step(conn, row["id"])
    if found is None:
        return {"kind": "thinking"}
    seq, text = found
    try:
        calls = json.loads(text).get("tool_calls") or []
    except ValueError:
        return {"kind": "thinking"}
    answered = set(await _subagent_runs.answered_tool_call_ids(conn, row["id"], seq))
    unanswered = [c for c in calls if c.get("id") not in answered]
    if not unanswered:
        return {"kind": "thinking"}
    return {"kind": "tool", "name": str(unanswered[0].get("name", "")), "count": len(unanswered)}


@router.get("/chat/sessions/{session_id}/subagents")
async def list_chat_subagents(session_id: str, request: Request) -> dict[str, Any]:
    current = _parse_current(request)
    conn = await _api.get_connection()
    await _require_chat(conn, session_id)
    if not current:
        rows = await _subagent_runs.list_for_chat(conn, session_id)
        return {"subagents": [_view(r, whole=False) for r in rows]}
    manager = get_manager()
    # The latest turn's runs plus every live run of the chat (a run left running by an earlier
    # turn is not in the turn record).
    ids = list(dict.fromkeys([*manager.turn_runs(session_id), *manager.live_ids(session_id)]))
    rows = await _subagent_runs.get_many(conn, session_id, ids)
    background = set(manager.background_ids(session_id))
    counts = await _subagent_runs.tool_call_counts(conn, [r["id"] for r in rows])
    views = []
    for row in rows:
        view = _view(row, whole=False)
        view["background"] = row["id"] in background
        view["tool_calls"] = counts.get(row["id"], 0)
        activity = await _activity(conn, row)
        if activity is not None:
            view["activity"] = activity
        views.append(view)
    return {
        "subagents": views,
        "limit": manager.limit_for(session_id),
        "wakes_paused": _subagents_wiring.wakes_paused(session_id),  # DD8: the cap was reached
    }


def _decode(pairs: list[tuple[int, str]], run_id: str) -> list[tuple[int, Any]]:
    decoded: list[tuple[int, Any]] = []
    for seq, text in pairs:
        try:
            decoded.append((seq, codec.message_from_dict(json.loads(text))))
        except Exception:  # a step that does not decode is skipped, never a 500
            logger.warning("Sub-agent step %s of run %s did not decode; skipped", seq, run_id)
    return decoded


def _render(decoded: list[tuple[int, Any]]) -> list[dict[str, Any]]:
    """Events of the decoded steps, each numbered by its seq (``replay-msg-{seq - 1}``), so a
    step's ids do not depend on what failed to decode or on where a slice starts."""
    return codec.messages_to_ui_events(
        [m for _, m in decoded], message_indices=[seq - 1 for seq, _ in decoded]
    )


async def _events_after(conn: Any, run_id: str, after: int) -> tuple[list[dict[str, Any]], int]:
    """The events of the steps after ``after`` and the last step's seq, decoding only those
    steps and the last decodable step at or before ``after`` that holds tool calls (a tool
    result after the cut keeps its call's ``parent_message_id``)."""
    new = await _subagent_runs.steps_after(conn, run_id, after)
    last = new[-1][0] if new else await _subagent_runs.last_seq(conn, run_id)
    decoded = _decode(new, run_id)
    if not decoded:
        return [], last
    context: list[tuple[int, Any]] = []
    bound = after
    while bound > 0:
        found = await _subagent_runs.last_tool_step(conn, run_id, bound)
        if found is None:
            break
        context = _decode([found], run_id)
        if context:
            break
        bound = found[0] - 1
    events = _render(context + decoded)
    return events[len(_render(context)) :], last


@router.get("/chat/sessions/{session_id}/subagents/{run_id}")
async def get_chat_subagent(session_id: str, run_id: str, request: Request) -> dict[str, Any]:
    after = _parse_after(request)
    conn = await _api.get_connection()
    if not RUN_ID_RE.fullmatch(run_id):
        raise HTTPException(status_code=404, detail=MSG_NO_RUN)
    row = await _subagent_runs.get(conn, session_id, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail=MSG_NO_RUN)
    if after > 0:
        events, last = await _events_after(conn, run_id, after)
    else:
        raw_steps = await _subagent_runs.steps(conn, run_id)
        events = _render(_decode(raw_steps, run_id))
        last = raw_steps[-1][0] if raw_steps else 0
    out = _view(row, whole=True)
    out["events"] = events
    out["last_seq"] = last
    return out


@router.post("/chat/sessions/{session_id}/subagents/stop")
async def stop_chat_subagents(session_id: str) -> dict[str, Any]:
    """Stop every live sub-agent of the chat as stopped by the operator. The chat's turn goes
    on; the parent learns of it at its next wait."""
    conn = await _api.get_connection()
    await _require_chat(conn, session_id)
    stopped = await get_manager().stop_chat(session_id, state=_subagent_runs.STOPPED_BY_OPERATOR)
    return {"stopped": stopped}


@router.post("/chat/sessions/{session_id}/subagents/{run_id}/stop")
async def stop_chat_subagent(session_id: str, run_id: str) -> dict[str, Any]:
    """Stop one sub-agent as stopped by the operator. The row it returns may show another
    ending, if that one came first."""
    conn = await _api.get_connection()
    await _require_chat(conn, session_id)
    if not RUN_ID_RE.fullmatch(run_id):
        raise HTTPException(status_code=404, detail=MSG_NO_RUN)
    row = await _subagent_runs.get(conn, session_id, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail=MSG_NO_RUN)
    if row["state"] not in _subagent_runs.LIVE_STATES:
        raise HTTPException(status_code=409, detail=MSG_ENDED)
    await get_manager().stop_run(session_id, run_id, _subagent_runs.STOPPED_BY_OPERATOR)
    row = await _subagent_runs.get(conn, session_id, run_id)
    if row is None:  # deleted while it stopped
        raise HTTPException(status_code=404, detail=MSG_NO_RUN)
    return _view(row, whole=False)
