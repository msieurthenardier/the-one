"""Each model's own output limit (sortie 30 DD7) and the per-request clamp (AC10).

Provider-free: providers call these with plain values. Sources, in order:

- Anthropic (API key and plan): an older model (4 and below, legacy ``claude-<digit>`` ids) takes
  ``min(16_384, catalog)`` from the id alone with no network call; any other id tries the live
  ``models.retrieve`` listing, then the catalog, then 16,384.
- OpenAI: the models.dev catalog, then 16,384.
- OpenRouter: the listed ``top_provider.max_completion_tokens``, then 16,384.

A lookup never blocks a request: the live call is bounded, every failure falls through, and
results (failures with a TTL) are cached per process. One INFO line per process per
``(provider type, model, value, source)``.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import time
from collections.abc import Awaitable, Callable
from typing import Any

from the_one.llm.model_catalog import output_limit_for

logger = logging.getLogger(__name__)

DEFAULT_LIMIT = 16_384
LIVE_BOUND = 5.0  # seconds, the Anthropic live listing
OPENROUTER_LISTING_BOUND = 10.0  # seconds, the one OpenRouter listing pass (context + limit)
FAILURE_TTL = 600.0  # seconds a failed live lookup is remembered
CLAMP_FLOOR = 1_024
CLAMP_MARGIN = 1_024
CLAMP_SAFETY = 1.15
IMAGE_TOKENS = 2_000

# cache key -> (value or None, expires_at or None). A value is kept for the process; a failure
# (``None``) expires after ``FAILURE_TTL``.
_cache: dict[tuple, tuple[int | None, float | None]] = {}
_logged: set[tuple] = set()


def _now() -> float:
    return time.monotonic()


def _reset_for_tests() -> None:
    _cache.clear()
    _logged.clear()


def fingerprint(secret: Any) -> str:
    """A short hash of a credential, for a cache key. Never the secret itself."""
    if not secret:
        return ""
    return hashlib.sha256(str(secret).encode("utf-8")).hexdigest()[:12]


def log_source(provider_type: str, model: str, value: int, source: str) -> None:
    """The INFO line, once per process per (provider type, model, value, source)."""
    key = (provider_type, model, value, source)
    if key in _logged:
        return
    _logged.add(key)
    logger.info(
        "%s: output limit for model %r is %d tokens (%s)", provider_type, model, value, source
    )


async def _fetch_live_impl(fetch: Callable[[], Awaitable[Any]], bound: float) -> int | None:
    """Await ``fetch()`` for at most ``bound`` seconds; a positive int, else ``None``. Never
    raises (but cancellation propagates)."""
    try:
        value = await asyncio.wait_for(fetch(), bound)
    except Exception:
        return None
    if isinstance(value, int) and not isinstance(value, bool) and value > 0:
        return value
    return None


# The seam the test suite replaces so no unit test reaches the network.
_fetch_live = _fetch_live_impl


async def anthropic_limit(
    provider_type: str,
    cache_key: tuple,
    model: str,
    *,
    older: bool,
    fetch: Callable[[], Awaitable[Any]],
) -> int:
    """The output limit for an Anthropic-format model (API key or plan)."""
    catalog = output_limit_for("anthropic", model)
    if older:
        value = min(DEFAULT_LIMIT, catalog) if catalog else DEFAULT_LIMIT
        log_source(provider_type, model, value, "older model")
        return value

    cached = _cache.get(cache_key)
    live: int | None = None
    if cached is not None and (cached[1] is None or cached[1] > _now()):
        live = cached[0]
    else:
        live = await _fetch_live(fetch, LIVE_BOUND)
        _cache[cache_key] = (live, None if live is not None else _now() + FAILURE_TTL)
    if live is not None:
        log_source(provider_type, model, live, "live listing")
        return live
    if catalog:
        log_source(provider_type, model, catalog, "catalog")
        return catalog
    log_source(provider_type, model, DEFAULT_LIMIT, "default")
    return DEFAULT_LIMIT


def openai_limit(model: str) -> int:
    """The output limit for an OpenAI model: the catalog, then 16,384."""
    value = output_limit_for("openai", model)
    if value:
        log_source("openai", model, value, "catalog")
        return value
    log_source("openai", model, DEFAULT_LIMIT, "default")
    return DEFAULT_LIMIT


def openrouter_limit(model: str, listed: int | None) -> int:
    """The output limit for an OpenRouter model: the listed value, then 16,384."""
    if isinstance(listed, int) and not isinstance(listed, bool) and listed > 0:
        log_source("openrouter", model, listed, "live listing")
        return listed
    log_source("openrouter", model, DEFAULT_LIMIT, "default")
    return DEFAULT_LIMIT


# ── The per-request clamp (OpenAI format) ─────────────────────────────────


def _strip_images(obj: Any, counter: list[int]) -> Any:
    """A copy of ``obj`` with every image payload removed and counted in ``counter[0]``."""
    if isinstance(obj, list):
        return [_strip_images(x, counter) for x in obj]
    if isinstance(obj, dict):
        if obj.get("type") in ("image_url", "image"):
            counter[0] += 1
            return {"type": obj["type"]}
        return {k: _strip_images(v, counter) for k, v in obj.items()}
    return obj


def estimate_prompt_tokens(
    api_messages: list[Any], tools_payload: list[Any] | None, bytes_per_token: float
) -> int:
    """``ceil(text bytes / bytes_per_token * 1.15) + 2_000 per image``. Text bytes are the JSON
    bytes of the messages plus the tool schemas with every image payload removed first, so a
    base64 image is never counted as text."""
    counter = [0]
    stripped = _strip_images([api_messages, tools_payload or []], counter)
    size = len(json.dumps(stripped, default=str).encode("utf-8"))
    return math.ceil(size / bytes_per_token * CLAMP_SAFETY) + IMAGE_TOKENS * counter[0]


def fit_max_tokens(limit: int, context_window: int, prompt_estimate: int) -> int:
    """``max(1_024, min(limit, context_window - prompt_estimate - 1_024))``."""
    return max(CLAMP_FLOOR, min(limit, context_window - prompt_estimate - CLAMP_MARGIN))
