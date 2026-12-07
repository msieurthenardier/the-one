"""Chat search route (Mission 38 F2, DD1), in its own router like ``chat_read_api.py``.

``GET /api/chat/search?q=<text>`` returns ``{"available", "indexing", "results": [{"id",
"snippet"}]}``. ``q`` is a plain string with no FastAPI constraint: the app has no
``RequestValidationError`` handler, so FastAPI's own 422 would echo the submitted input. A
``q`` over the limit is a hand-built 422 with a fixed message that never contains the text.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from the_one.db import _chat_search, _chat_search_backfill


class _ApiModule:
    """Call-time lookup of ``api.py`` names (no import at load: ``api`` imports this module)."""

    def __getattr__(self, name: str) -> Any:
        from the_one.interfaces.web import api

        return getattr(api, name)


_api = _ApiModule()

router = APIRouter()


def _too_long() -> HTTPException:
    return HTTPException(
        status_code=422,
        detail=[
            {
                "type": "value_error",
                "loc": ["query", "q"],
                "msg": f"q must be at most {_chat_search.MAX_QUERY_CHARS} characters.",
            }
        ],
    )


@router.get("/chat/search")
async def search_chats(q: str = "") -> dict[str, Any]:
    # Length first, before any regex runs over a huge string; the trimmed length after.
    if len(q) > 5 * _chat_search.MAX_QUERY_CHARS:
        raise _too_long()
    conn = await _api.get_connection()
    try:
        found = await _chat_search.search(conn, q)
    except ValueError:
        raise _too_long() from None
    return {
        "available": found.available,
        "indexing": _chat_search_backfill.indexing() and found.available,
        "results": [{"id": sid, "snippet": snippet} for sid, snippet in found.results],
    }
