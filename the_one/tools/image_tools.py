"""The ``view_chat_image`` tool (sortie 29 leg 5): look again at a stored image of this chat.

Not a catalogue built-in: a platform tool every agent has (operator ruling, HAT 2026-12-15),
like ``search_tools``; no per-agent switch. GleepGlorp gets it too. The agent factory
registers and seeds it outside the built-in filters.

The tool is stateless. It reads the chat id from the turn context (the pattern of
``notes/tools.py``) and looks the image up by ``(chat id, image id)``, so another chat's image
is never found. The image goes back as a ``StoredImage``: same id, already persisted, so it is
never stored again and never counts again toward the chat's image cap.
"""

from __future__ import annotations

import base64
import re
from typing import Any

from the_one.agent._context import current_chat_session_id, current_turn
from the_one.tools.base import StoredImage, Tool, ToolOutput, image_marker

VIEW_IMAGE_TOOL_NAME = "view_chat_image"
_ID_RE = re.compile(r"img_[0-9a-f]{16}")
MISS_TEXT = "No stored image {} in this chat."
BAD_ID_TEXT = "No stored image with that id in this chat."


class ViewImageTool(Tool):
    name = VIEW_IMAGE_TOOL_NAME
    description = "Look again at an image a tool returned earlier in this chat by id."
    parameters: dict[str, Any] = {
        "type": "object",
        "properties": {
            "image_id": {
                "type": "string",
                "description": "The image id, like img_0123456789abcdef.",
            }
        },
        "required": ["image_id"],
    }

    async def execute(self, **kwargs: Any) -> str | ToolOutput:
        image_id = kwargs.get("image_id")
        if not isinstance(image_id, str) or not _ID_RE.fullmatch(image_id):
            return BAD_ID_TEXT
        turn = current_turn.get()
        session_id = (
            turn.session_id if turn is not None else None
        ) or current_chat_session_id.get()
        if not session_id:
            return MISS_TEXT.format(image_id)
        from the_one.db import _chat_images
        from the_one.db.connection import get_connection

        conn = await get_connection()
        found = await _chat_images.read_image_with_size(conn, session_id, image_id)
        if found is None:
            return MISS_TEXT.format(image_id)
        media_type, width, height, data = found
        image = StoredImage(
            media_type=media_type,
            data=base64.b64encode(data).decode("ascii"),
            id=image_id,
            width=width,
            height=height,
        )
        return ToolOutput(text=image_marker(0), images=[image])


def view_image_tools(agent_name: str | None = None) -> list[Tool]:
    """``[ViewImageTool]``: every agent and GleepGlorp has it."""
    return [ViewImageTool(agent_name=agent_name)]
