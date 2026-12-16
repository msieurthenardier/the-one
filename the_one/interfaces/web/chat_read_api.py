"""Chat read route (Mission 38 F1, DD5), in its own router like ``secrets_api.py``.

``POST /api/chat/sessions/read`` marks a set of chats read: the body carries, per chat, the
``reply_seq`` the caller saw, so a reply that finished after the caller's snapshot stays unread.
The router has no prefix; ``api.py`` attaches it to ``api.router`` (prefix ``/api``) at the bottom
of that module. No pydantic body parameter: the app has no ``RequestValidationError`` handler, so
FastAPI's default 422 would echo the submitted input. The body is validated by hand and every 422
detail is a fixed sentence.

Also holds :func:`strip_read_state`, which the session create and PUT routes call so a client
value for ``reply_seq`` / ``read_seq`` is never stored or echoed.

``GET /api/chat/sessions/{session_id}/images/{image_id}`` (sortie 29 L3, DD10) serves one stored
tool image: the app's first byte-serving route, so its headers are the convention for the next
one (``IMAGE_HEADERS``: ``no-store``, ``nosniff``, a ``default-src 'none'`` CSP and
``Cross-Origin-Resource-Policy: same-origin``). Behind the credential gate like every route (the
transcript's ``<img>`` rides the ``SameSite=Strict`` session cookie). Only the image id's shape is
checked (``img_`` and 16 lowercase hex); the SQL's ``session_id = ?`` scopes ownership, and every
miss (unknown, another chat's, malformed) is the same fixed 404 that echoes no id.
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response

from the_one.db import _chat_images, _read_state


class _ApiModule:
    """Call-time lookup of ``api.py`` names (no import at load: ``api`` imports this module)."""

    def __getattr__(self, name: str) -> Any:
        from the_one.interfaces.web import api

        return getattr(api, name)


_api = _ApiModule()

router = APIRouter()

MAX_READ_ENTRIES = 5000

IMAGE_ID_RE = re.compile(r"img_[0-9a-f]{16}")
# Byte-serving convention (the next such route copies it): never cached (a deleted image must not
# survive in the browser), never sniffed, no sub-resource may load from it, same origin only.
IMAGE_HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def strip_read_state(data: dict[str, Any]) -> None:
    """Drop ``reply_seq`` and ``read_seq`` from request data: the server owns both."""
    data.pop("reply_seq", None)
    data.pop("read_seq", None)


def _bad(msg: str) -> HTTPException:
    return HTTPException(
        status_code=422, detail=[{"type": "value_error", "loc": ["body", "sessions"], "msg": msg}]
    )


def _parse_pairs(data: dict[str, Any]) -> list[tuple[str, int]]:
    sessions = data.get("sessions")
    if not isinstance(sessions, list):
        raise _bad("sessions must be a list.")
    if len(sessions) > MAX_READ_ENTRIES:
        raise _bad(f"At most {MAX_READ_ENTRIES} chats can be marked read in one call.")
    pairs: list[tuple[str, int]] = []
    for entry in sessions:
        if not isinstance(entry, dict):
            raise _bad("Each entry must be an object with id and reply_seq.")
        sid = entry.get("id")
        seen = entry.get("reply_seq")
        if not isinstance(sid, str):
            raise _bad("Each entry needs a string id.")
        # bool is an int subclass in Python; a JSON true is not a count.
        if not isinstance(seen, int) or isinstance(seen, bool) or seen < 0:
            raise _bad("Each entry needs a non-negative integer reply_seq.")
        pairs.append((sid, seen))
    return pairs


@router.post("/chat/sessions/read")
async def mark_chats_read(request: Request) -> dict[str, int]:
    pairs = _parse_pairs(await _api._read_json(request))
    conn = await _api.get_connection()
    return {"marked": await _read_state.mark_read(conn, pairs)}


@router.get("/chat/sessions/{session_id}/images/{image_id}")
async def get_chat_image(session_id: str, image_id: str) -> Response:
    not_found = HTTPException(status_code=404, detail="Image not found.")
    if not IMAGE_ID_RE.fullmatch(image_id):
        raise not_found
    conn = await _api.get_connection()
    found = await _chat_images.read_image(conn, session_id, image_id)
    if found is None:
        raise not_found
    media_type, data = found
    return Response(content=data, media_type=media_type, headers=IMAGE_HEADERS)
