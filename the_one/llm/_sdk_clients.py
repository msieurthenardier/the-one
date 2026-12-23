"""The one place a Claude or OpenAI SDK client is constructed (sortie 33 DD3, DD3a).

Both SDKs apply ``ANTHROPIC_CUSTOM_HEADERS`` / ``OPENAI_CUSTOM_HEADERS`` over the client's own
credential, so an ``Authorization`` line in either would replace a plan token or an OpenRouter
key. :func:`build_client` resets the client's custom headers to the ones we passed.
``_custom_headers`` is private SDK state; ``tests/test_sdk_credentials.py`` asserts the header
actually sent, so an SDK change fails loudly. ``client.copy()`` and ``client.with_options()``
read the environment again, so ``tests/test_sdk_client_guard.py`` forbids both.

Neither SDK is imported here: callers pass the class or module, and tests substitute mocks.
"""

from __future__ import annotations

import os
from typing import Any

# A Claude client is never built without an explicit credential: with none, anthropic 2.x reads
# the environment and then a sign-in profile on disk. A provider with no key sends this instead
# and gets a 401; a plan provider replaces or refuses it before any request.
NO_CREDENTIAL_PLACEHOLDER = "anthropic-no-credential-set"


def build_client(factory: Any, **kwargs: Any) -> Any:
    """``factory(**kwargs)`` with the SDK's custom headers reset to our ``default_headers``."""
    client = factory(**kwargs)
    client._custom_headers = dict(kwargs.get("default_headers") or {})
    return client


def anthropic_key_client(anthropic_mod: Any, api_key: str | None) -> Any:
    """An API-key Claude client: the stored key, else ``ANTHROPIC_API_KEY``, else a placeholder."""
    return build_client(
        anthropic_mod.AsyncAnthropic,
        api_key=api_key or os.environ.get("ANTHROPIC_API_KEY") or NO_CREDENTIAL_PLACEHOLDER,
    )
