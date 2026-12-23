"""``tests/_api_routes.py`` finds routes in included routers (sortie 34)."""

from __future__ import annotations

from fastapi import APIRouter, FastAPI

from tests._api_routes import iter_routes
from tests.test_seam_routes_403_sweep import _discover_seam_routes


def _nested() -> APIRouter:
    inner = APIRouter(prefix="/c")

    @inner.post("/deep")
    def deep() -> None: ...

    middle = APIRouter(prefix="/b")
    middle.include_router(inner, prefix="/inc")
    outer = APIRouter(prefix="/api")
    outer.include_router(middle)
    return outer


def test_a_route_two_routers_down_is_found_with_its_full_path() -> None:
    nested = _nested()
    assert [path for path, _ in iter_routes(nested.routes)] == ["/api/b/inc/c/deep"]
    app = FastAPI()
    app.include_router(nested)
    assert "/api/b/inc/c/deep" in [path for path, _ in iter_routes(app.routes)]
    assert list(app.openapi()["paths"]) == ["/api/b/inc/c/deep"]


def test_the_seam_sweep_finds_a_seam_in_a_sub_router() -> None:
    seams = APIRouter()

    @seams.post("/_test/hidden")
    def hidden() -> None: ...

    parent = APIRouter(prefix="/api")
    parent.include_router(seams)
    assert _discover_seam_routes(parent) == [("POST", "/api/_test/hidden")]
