"""Placeholder text for MCP content blocks that are not text.

One source for the client's flattened text (``client.py``) and for the text
``MCPClientTool`` rebuilds from the raw blocks when a result holds images (sortie 29 DD2).
"""

from __future__ import annotations

from the_one.tool_images import short_text


def binary_placeholder(kind: str, size: int, mime: str | None) -> str:
    """``[image: N bytes, mime=...]`` or ``[audio: N bytes, mime=...]``."""
    return f"[{kind}: {size} bytes, mime={short_text('None' if mime is None else mime)}]"


def reference_placeholder(kind: str, uri: str) -> str:
    """``[resource_link: URI]`` or ``[resource: URI]``."""
    return f"[{kind}: {uri}]"
