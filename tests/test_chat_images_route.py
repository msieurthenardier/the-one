"""``GET /api/chat/sessions/{session_id}/images/{image_id}`` (sortie 29 leg 3, DD10, AC1).

Bytes and the four byte-serving headers for a stored image; one fixed 404 for a missing image,
another chat's image and malformed ids (no id echoed); a 401 without a credential behind the real
credential gate.
"""

from __future__ import annotations

import io
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from PIL import Image

from tests._api_app import shared_app
from tests._credential_helpers import auth_headers
from tests._schema_template import connect_template_db
from the_one import api_credential
from the_one.api_credential import FileCredentialSource
from the_one.config import settings
from the_one.db.models import ChatSession
from the_one.db.repositories import ChatSessionRepository
from the_one.interfaces.web import chat_read_api
from the_one.interfaces.web.middleware import CredentialGateMiddleware

IMG = "img_0123456789abcdef"
OTHER = "img_fedcba9876543210"


def _png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (3, 2), (200, 30, 30)).save(buf, format="PNG")
    return buf.getvalue()


async def _seed(conn) -> bytes:
    repo = ChatSessionRepository(conn)
    for sid in ("chat-a", "chat-b"):
        await repo.create(ChatSession(id=sid, agent_name="ag", title="t", messages="[]"))
    data = _png()
    await conn.execute(
        "INSERT INTO chat_images VALUES (?, 'chat-a', 'image/png', 3, 2, ?, '2026-01-01')",
        (IMG, data),
    )
    await conn.execute(
        "INSERT INTO chat_images VALUES (?, 'chat-b', 'image/jpeg', 3, 2, x'ffd8', '2026-01-01')",
        (OTHER,),
    )
    await conn.commit()
    return data


@pytest.fixture
async def env(tmp_path):
    conn = await connect_template_db(tmp_path / "route.db")
    data = await _seed(conn)
    with patch("the_one.interfaces.web.api.get_connection", return_value=conn):
        transport = ASGITransport(app=shared_app())
        async with AsyncClient(
            transport=transport, base_url="http://test", headers=auth_headers()
        ) as c:
            yield c, data
    await conn.close()


async def test_the_stored_bytes_come_back_with_the_media_type_and_the_four_headers(env) -> None:
    c, data = env
    r = await c.get(f"/api/chat/sessions/chat-a/images/{IMG}")
    assert r.status_code == 200
    assert r.content == data
    assert r.headers["content-type"] == "image/png"
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["content-security-policy"] == "default-src 'none'"
    assert r.headers["cross-origin-resource-policy"] == "same-origin"


async def test_the_stored_media_type_is_served(env) -> None:
    c, _ = env
    r = await c.get(f"/api/chat/sessions/chat-b/images/{OTHER}")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"


async def test_another_chats_image_is_a_404_that_echoes_nothing(env) -> None:
    c, _ = env
    r = await c.get(f"/api/chat/sessions/chat-b/images/{IMG}")
    assert r.status_code == 404
    assert r.json() == {"detail": "Image not found."}
    assert IMG not in r.text and "chat-b" not in r.text
    # the same answer as a chat that does not exist and an image that does not exist
    assert (await c.get(f"/api/chat/sessions/nope/images/{IMG}")).json() == r.json()
    assert (await c.get("/api/chat/sessions/chat-a/images/img_aaaaaaaaaaaaaaaa")).json() == r.json()


@pytest.mark.parametrize(
    "image_id",
    [
        "img_0123456789abcde",  # 15 hex
        "img_0123456789abcdef0",  # 17 hex
        "img_0123456789ABCDEF",  # upper case
        "img_0123456789abcdeg",  # not hex
        "0123456789abcdef",  # no prefix
        "img_0123456789abcdef.png",
        "img_0123456789abcdef%0a",
    ],
)
async def test_a_malformed_image_id_is_the_same_404(env, image_id: str) -> None:
    c, _ = env
    r = await c.get(f"/api/chat/sessions/chat-a/images/{image_id}")
    assert r.status_code == 404
    assert r.json() == {"detail": "Image not found."}


async def test_no_credential_is_a_401_and_a_credential_reaches_the_bytes(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path)
    monkeypatch.setattr(api_credential, "_cache", {})
    monkeypatch.setattr(api_credential, "_sources", [FileCredentialSource()])
    conn = await connect_template_db(tmp_path / "gate.db")
    data = await _seed(conn)
    app = FastAPI()
    app.include_router(chat_read_api.router, prefix="/api")
    app.add_middleware(CredentialGateMiddleware)
    url = f"/api/chat/sessions/chat-a/images/{IMG}"
    with patch("the_one.interfaces.web.api.get_connection", return_value=conn):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            assert (await c.get(url)).status_code == 401
            ok = await c.get(url, headers=auth_headers())
            assert ok.status_code == 200 and ok.content == data
    await conn.close()
