"""Sub-agent routes (Mission 41 Flight 1, DD2 and DD12), in their own router like
``chat_read_api.py``.

``PUT /api/agents/{name}/subagents`` is the operator's only way to set an agent's sub-agents
switch and limit (the agent routes, ``change_agent`` and GleepGlorp never write them). The two
read routes serve the record: ``GET /api/chat/sessions/{session_id}/subagents`` lists a chat's
runs (``task`` and ``report`` as previews) and ``.../subagents/{run_id}`` returns one run whole
with its steps rendered as the transcript's own events.

The router has no prefix; ``api.py`` attaches it to ``api.router`` (prefix ``/api``) at the
bottom of that module. Handlers reach ``api.py`` helpers through ``_api`` at call time. The body
of the setter is parsed by ``_api._rules_body`` so a 422 never echoes a submitted value; the
read routes check their input by hand with fixed sentences (the app has no
``RequestValidationError`` handler, so a typed ``Query`` would echo the input). Nothing here
logs a task or a report.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, StrictBool, StrictInt

from the_one.db import _subagent_runs, codec
from the_one.naming import is_reserved_agent_name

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


@router.get("/chat/sessions/{session_id}/subagents")
async def list_chat_subagents(session_id: str) -> dict[str, Any]:
    conn = await _api.get_connection()
    await _require_chat(conn, session_id)
    rows = await _subagent_runs.list_for_chat(conn, session_id)
    return {"subagents": [_view(r, whole=False) for r in rows]}


@router.get("/chat/sessions/{session_id}/subagents/{run_id}")
async def get_chat_subagent(session_id: str, run_id: str, request: Request) -> dict[str, Any]:
    after = _parse_after(request)
    conn = await _api.get_connection()
    if not RUN_ID_RE.fullmatch(run_id):
        raise HTTPException(status_code=404, detail=MSG_NO_RUN)
    row = await _subagent_runs.get(conn, session_id, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail=MSG_NO_RUN)
    raw_steps = await _subagent_runs.steps(conn, run_id)
    decoded: list[tuple[int, Any]] = []
    for seq, text in raw_steps:
        try:
            decoded.append((seq, codec.message_from_dict(json.loads(text))))
        except Exception:  # a step that does not decode is skipped, never a 500
            logger.warning("Sub-agent step %s of run %s did not decode; skipped", seq, run_id)
    events = codec.messages_to_ui_events([m for _, m in decoded])
    if after > 0:
        # Render the whole list, then drop the events the steps up to `after` produce: a tool
        # result after the cut keeps the ids of a call before it.
        head = [m for seq, m in decoded if seq <= after]
        events = events[len(codec.messages_to_ui_events(head)) :]
    out = _view(row, whole=True)
    out["events"] = events
    out["last_seq"] = raw_steps[-1][0] if raw_steps else 0
    return out
