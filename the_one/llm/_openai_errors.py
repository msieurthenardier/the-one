"""Keep the response body in OpenAI-family chat errors (sortie 33 DD12).

openai 3.x shortens a status error's text to ``Error code: N - <error.message>``. The rest of
the body matters here: OpenRouter puts the upstream cause in ``error.metadata.raw``, which the
image fallback reads to tell a context-length 400 from a refused image, and the user reads in
the chat. ``str(exc)`` goes back to what 2.x produced; type, ``status_code`` and ``body`` are
untouched.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Iterator

import openai


@contextlib.contextmanager
def full_error_text() -> Iterator[None]:
    """Re-raise any ``openai.APIStatusError`` with the whole response body in its text."""
    try:
        yield
    except openai.APIStatusError as exc:
        text = exc.response.text.strip()
        try:
            message = f"Error code: {exc.status_code} - {json.loads(text)}"
        except ValueError:
            message = text or f"Error code: {exc.status_code}"
        exc.message = message
        exc.args = (message,)
        raise
