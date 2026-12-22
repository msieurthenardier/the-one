"""Images a tool returns: decode, bound, downscale, re-encode, and name each one (sortie 29).

The agent loop hands a ``ToolOutput`` (text with one marker per image, plus the raw images)
to ``build_tool_result``, which prepares every image off the event loop and returns the
``ToolResult`` the model sees: text with an id-carrying placeholder line in each marker's
place, and the prepared ``ToolImage``s. Only raster bytes this module produced ever leave it.

Pillow is imported inside the functions that need it, never at module top.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import io
import re
import secrets
from dataclasses import dataclass

from the_one.llm.base import Message, ToolImage, ToolResult
from the_one.tools.base import MARKER_CLOSE, MARKER_OPEN, RawImage, StoredImage

# Bounds (DD3). Tune with a recorded reason; the chat cap is the operator's, not tunable.
MAX_DECODED_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 40_000_000  # below Pillow's own decompression-bomb warning (about 89 MP)
MAX_LONG_EDGE = 1568
MAX_AREA = 1_150_000  # about 1.15 megapixels (a 16:9 screenshot lands near 1430x805)
PNG_BYTE_LIMIT = 1_000_000  # a larger PNG is re-encoded as JPEG
JPEG_QUALITY = 85
MAX_STORED_IMAGES = 50  # per chat (operator, 2026-12-15)

_ALLOWED_MEDIA_TYPES = frozenset(
    {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif"}
)
# A tuple: Image.open(formats=...) takes only a list or a tuple, and only these readers run.
_ALLOWED_FORMATS = ("PNG", "JPEG", "WEBP", "GIF")
_FLATTEN_MODES = frozenset({"RGBA", "LA", "PA"})
_PLAIN_MODES = frozenset({"RGB", "L"})

_MARKER_RE = re.compile(f"{MARKER_OPEN}IMG(\\d+){MARKER_CLOSE}")
# What is left of a marker the governor cut in two: any prefix of it, or a lone close.
_STRAY_MARKER_RE = re.compile(f"{MARKER_OPEN}(?:I(?:M(?:G\\d*)?)?)?{MARKER_CLOSE}?|{MARKER_CLOSE}")

_FORMAT_LABELS = {"image/png": "PNG", "image/jpeg": "JPEG"}
# Tool-result text, not platform prompt text (sortie 29 DD12): how the agent shows a stored image.
SHOW_INSTRUCTION = (
    "To show it to the user, put a fenced code block with the info word image "
    "and this id in your reply."
)
LOOK_AGAIN = "To look at it again in a later turn, call view_chat_image with this id."


@dataclass
class Prepared:
    data: str  # base64
    media_type: str
    width: int
    height: int


_SHORT_LIMIT = 40
_UNSAFE_RE = re.compile(f"[\\x00-\\x1f\\x7f{MARKER_OPEN}{MARKER_CLOSE}]")


def short_text(value: object, limit: int = _SHORT_LIMIT) -> str:
    """A server-supplied string made safe to echo to the model: control and marker
    characters stripped, cut at ``limit`` characters with an ellipsis."""
    text = _UNSAFE_RE.sub("", str(value or ""))
    return text if len(text) <= limit else text[:limit] + "…"


class Refusal(Exception):  # noqa: N818 (a refusal, not an error)
    """One image can't be shown; ``str(exc)`` says why in plain words."""


def image_id() -> str:
    return "img_" + secrets.token_hex(8)


def _open(raw_bytes: bytes):  # noqa: ANN202 (a PIL image; Pillow is imported lazily)
    from PIL import Image

    try:
        # formats= keeps every other Pillow reader away from this untrusted data.
        img = Image.open(io.BytesIO(raw_bytes), formats=_ALLOWED_FORMATS)
    except Exception as exc:  # unidentified, truncated header, Pillow's bomb error
        if type(exc).__name__ == "DecompressionBombError":
            raise Refusal("it is far too large to decode") from None
        raise Refusal("it is not a PNG, JPEG, WebP or GIF image") from None
    if img.format not in _ALLOWED_FORMATS:  # the JPEG reader can answer "MPO"
        raise Refusal("only PNG, JPEG, WebP and GIF images are supported")
    if img.width * img.height > MAX_PIXELS:
        raise Refusal(f"it is larger than {MAX_PIXELS // 1_000_000} megapixels")
    return img


def _scaled_size(width: int, height: int) -> tuple[int, int]:
    scale = min(1.0, MAX_LONG_EDGE / max(width, height), (MAX_AREA / (width * height)) ** 0.5)
    return max(1, int(width * scale)), max(1, int(height * scale))


def _flatten(img):  # noqa: ANN001, ANN202
    """RGB copy with any transparency composited onto white (never black)."""
    from PIL import Image

    rgba = img.convert("RGBA")
    out = Image.new("RGB", rgba.size, (255, 255, 255))
    out.paste(rgba, mask=rgba.getchannel("A"))
    return out


def _encode(img, fmt: str, **options) -> bytes:  # noqa: ANN001
    buf = io.BytesIO()
    img.save(buf, format=fmt, **options)
    return buf.getvalue()


def prepare(raw: RawImage) -> Prepared:
    """Decode, bound, downscale and re-encode one image, or raise ``Refusal``.

    Synchronous and CPU-bound: ``build_tool_result`` runs it in a thread. Never raises
    anything but ``Refusal``.
    """
    try:
        return _prepare(raw)
    except Refusal:
        raise
    except Exception:
        raise Refusal("it could not be decoded or resized") from None


def _prepare(raw: RawImage) -> Prepared:
    from PIL import Image

    declared = (raw.media_type or "").split(";")[0].strip().lower()
    if declared not in _ALLOWED_MEDIA_TYPES:
        shown = short_text(declared) or "unknown"
        raise Refusal(f"its type {shown!r} is not a PNG, JPEG, WebP or GIF image")
    if len(raw.data) * 3 // 4 > MAX_DECODED_BYTES + 3:
        raise Refusal("it is larger than 20 MB")
    try:
        raw_bytes = base64.b64decode(raw.data, validate=False)
    except (binascii.Error, ValueError):
        raise Refusal("its data is not valid base64") from None
    if len(raw_bytes) > MAX_DECODED_BYTES:
        raise Refusal("it is larger than 20 MB")
    img = _open(raw_bytes)
    img.load()  # GIF: the first frame
    if img.mode == "P":
        img = img.convert("RGBA" if "transparency" in img.info else "RGB")
    elif img.mode == "1":
        img = img.convert("L")
    elif img.mode == "CMYK":
        img = img.convert("RGB")
    if img.mode not in _PLAIN_MODES | _FLATTEN_MODES:
        raise Refusal(f"its color mode {img.mode!r} is not supported")
    size = _scaled_size(img.width, img.height)
    if size != img.size:
        img = img.resize(size, Image.Resampling.LANCZOS)
    png = _encode(img, "PNG", optimize=True)
    if len(png) <= PNG_BYTE_LIMIT:
        out, media_type = png, "image/png"
    else:
        flat = _flatten(img) if img.mode in _FLATTEN_MODES else img.convert("RGB")
        out, media_type = _encode(flat, "JPEG", quality=JPEG_QUALITY, optimize=True), "image/jpeg"
    return Prepared(base64.b64encode(out).decode("ascii"), media_type, img.width, img.height)


def placeholder_line(image: ToolImage, again: bool = False) -> str:
    """The model-facing line for a prepared image: id, size, format and (for a stored image)
    how to show it and look at it again. A cap-excluded image is not stored, so it can never
    be shown or looked at again: only the "won't be kept" clause. ``again`` is a shown-again
    image (``view_chat_image``): it says so and omits the look-again hint."""
    label = _FORMAT_LABELS.get(image.media_type, image.media_type)
    line = f"[image {image.id}, {image.width}×{image.height} {label}"
    if not image.stored:
        return line + "; this chat's image limit is reached, so it won't be kept]"
    if again:
        return line + f", shown again. {SHOW_INSTRUCTION}]"
    return line + f". {SHOW_INSTRUCTION} {LOOK_AGAIN}]"


def refusal_line(reason: str) -> str:
    return f"[image could not be shown: {reason}]"


def stored_count(history: list[Message]) -> int:
    """Distinct stored image ids: a shown-again image counts once."""
    return len(
        {
            im.id
            for m in history
            if m.tool_result is not None
            for im in m.tool_result.images
            if im.stored
        }
    )


def _join(match: re.Match[str], line: str) -> str:
    """The line, on its own line when it sits against other text."""
    text, start, end = match.string, match.start(), match.end()
    before = "\n" if start and text[start - 1] != "\n" else ""
    after = "\n" if end < len(text) and text[end] != "\n" else ""
    return f"{before}{line}{after}"


async def build_tool_result(
    tool_call_id: str, text: str, raw_images: list[RawImage], history: list[Message]
) -> ToolResult:
    """The ``ToolResult`` for a ``ToolOutput`` whose ``text`` has already been masked and
    governed (DD4). Every image keeps a line: a marker the governor cut gets its line
    appended. A failing image gets a refusal line and no ``ToolImage``; the call never fails.
    """
    held = stored_count(history)
    lines: list[str] = []
    images: list[ToolImage] = []
    for raw in raw_images:
        if isinstance(raw, StoredImage):
            # Shown again (view_chat_image): already prepared and stored; no re-decode, no new id,
            # no cap count, and persisted so a save never inserts it a second time.
            shown = ToolImage(
                id=raw.id,
                media_type=raw.media_type,
                width=raw.width,
                height=raw.height,
                stored=True,
                data=raw.data,
                persisted=True,
            )
            images.append(shown)
            lines.append(placeholder_line(shown, again=True))
            continue
        try:
            prepared = await asyncio.to_thread(prepare, raw)
        except Refusal as exc:
            lines.append(refusal_line(str(exc)))
            continue
        stored = held < MAX_STORED_IMAGES
        held += stored
        image = ToolImage(
            id=image_id(),
            media_type=prepared.media_type,
            width=prepared.width,
            height=prepared.height,
            stored=stored,
            data=prepared.data,
        )
        images.append(image)
        lines.append(placeholder_line(image))
    used: set[int] = set()

    def replace(match: re.Match[str]) -> str:
        i = int(match.group(1))
        if i >= len(lines) or i in used:
            return ""
        used.add(i)
        return _join(match, lines[i])

    text = _MARKER_RE.sub(replace, text)
    text = _STRAY_MARKER_RE.sub("", text)
    missing = [line for i, line in enumerate(lines) if i not in used]
    if missing:
        text = "\n".join(([text] if text else []) + missing)
    return ToolResult(tool_call_id=tool_call_id, content=text, images=images)
