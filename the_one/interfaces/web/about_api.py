"""About route (sortie 26), in its own router like ``secrets_api.py``.

The router has no prefix; ``api.py`` attaches it to ``api.router`` (prefix ``/api``) at the
bottom of that module. The handler reaches ``api.py`` helpers through ``_api`` at call time, so
tests that patch ``the_one.interfaces.web.api.get_connection`` still apply.

``GET /api/about`` is read-only and credentialed like every route but ``/api/live``. It returns
the running version, runtime facts, the data folder and the project links; no secret.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from the_one.about import gather_about


class _ApiModule:
    """Call-time lookup of ``api.py`` names (no import at load: ``api`` imports this module)."""

    def __getattr__(self, name: str) -> Any:
        from the_one.interfaces.web import api

        return getattr(api, name)


_api = _ApiModule()

router = APIRouter()


@router.get("/about")
async def get_about(request: Request) -> dict[str, Any]:
    conn = await _api.get_connection()
    server = request.scope.get("server")
    address = None
    if (
        isinstance(server, (tuple, list))
        and len(server) == 2
        and isinstance(server[0], str)
        and server[0]
        and isinstance(server[1], int)
        and not isinstance(server[1], bool)
    ):
        address = (server[0], server[1])
    return await gather_about(conn, address)
