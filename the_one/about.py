"""The facts the About page shows (sortie 26): version, build, runtime, data folder, links.

Import-cheap and independent of the web app. ``gather_about`` returns the payload of
``GET /api/about``; the route only serializes it. Nothing here is secret: no key, token,
credential, provider detail or environment variable.
"""

from __future__ import annotations

import asyncio
import functools
import logging
import platform
import re
import sqlite3
from datetime import UTC, datetime
from typing import Any

import the_one
from the_one.config import settings
from the_one.platform.env import is_frozen

logger = logging.getLogger(__name__)

# The repository URL. Other copies: ``packaging/product.toml`` (homepage) and
# ``the_one/llm/openrouter_provider.py`` (``_APP_URL``).
REPO_URL = "https://github.com/msieurthenardier/the-one"

# Captured when this module is first imported (at app load, seconds before the server is
# ready): the "started" time shown on the page.
STARTED_AT = datetime.now(UTC)

_PLAIN_VERSION = re.compile(r"^\d+\.\d+\.\d+$")


def release_notes_url(version: str) -> str:
    """The tag page for a plain ``X.Y.Z`` release, the releases list for any other version."""
    if _PLAIN_VERSION.match(version):
        return f"{REPO_URL}/releases/tag/v{version}"
    return f"{REPO_URL}/releases"


def release_link(version: str) -> dict[str, str]:
    """The release notes link: its label and URL, decided here so the page shows both as given."""
    url = release_notes_url(version)
    if url == f"{REPO_URL}/releases":
        return {"name": "All releases", "url": url}
    return {"name": f"What’s new in {version}", "url": url}


def _os_string() -> str:
    """A short system string (``Linux 6.1.0 (x86_64)``); never raises."""
    try:
        system = platform.system()
        machine = platform.machine()
        if system == "Darwin":
            mac = platform.mac_ver()[0]
            name = f"macOS {mac}" if mac else f"Darwin {platform.release()}"
        else:
            name = f"{system} {platform.release()}".strip()
        return f"{name} ({machine})" if machine else name
    except Exception:
        return platform.system()


@functools.cache
def _static_facts() -> dict[str, str]:
    """The facts that cannot change while the process runs (``platform`` can be slow)."""
    return {
        "version": the_one.__version__,
        "build": "packaged" if is_frozen() else "source",
        "python": platform.python_version(),
        "os": _os_string(),
        "sqlite": sqlite3.sqlite_version,
    }


async def _schema_version(conn: Any) -> int | None:
    try:
        async with conn.execute("SELECT MAX(version) FROM schema_version") as cur:
            row = await cur.fetchone()
        if row is None or row[0] is None:
            return None
        return int(row[0])
    except Exception:
        logger.debug("about: the schema version could not be read", exc_info=True)
        return None


def _address(address: Any) -> tuple[str, int]:
    """The request socket's (host, port), or the settings values when it is unusable."""
    try:
        host, port = address
    except (TypeError, ValueError):
        return settings.host, int(settings.port)
    if not isinstance(host, str) or not host or isinstance(port, bool) or not isinstance(port, int):
        return settings.host, int(settings.port)
    return host, port


async def gather_about(conn: Any, address: tuple[str, int] | None) -> dict[str, Any]:
    """The About payload. ``address`` is the request socket's (host, port) or ``None``."""
    static = await asyncio.to_thread(_static_facts)
    host, port = _address(address)
    version = static["version"]
    return {
        **static,
        "schema_version": await _schema_version(conn),
        "data_dir": str(settings.data_dir),
        "started_at": STARTED_AT.isoformat(),
        "host": host,
        "port": port,
        "dev_mode": bool(settings.dev_mode),
        "links": {
            "release_notes": release_link(version),
            "repository": REPO_URL,
            "license": {"name": "MIT", "url": f"{REPO_URL}/blob/main/LICENSE"},
        },
    }
