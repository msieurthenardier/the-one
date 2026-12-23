"""Limits shared by the two places that start the web server (sortie 35, DD1)."""

from __future__ import annotations

# Seconds the server waits at shutdown for open connections and running requests; then
# ``uvicorn`` cancels them and runs the app's own shutdown steps. Without it one connection
# the server never sees closed (squawk 0545) holds the shutdown for ever. Kept short: the
# desktop app allows 60 s for the whole drain (``shell._graceful_shutdown``).
CONNECTION_WAIT_SECONDS = 5
