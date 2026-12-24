"""The MCP source index the agent factory hands to ``search_tools``.

Moved out of ``agent/factory.py`` (M41 F1 L1) so the factory has room under its
size ceiling. ``agent.factory`` imports ``_build_source_index`` at module level, so
``the_one.agent.factory._build_source_index`` still resolves and still patches.
"""

from __future__ import annotations

import logging
from typing import Any

from the_one.agent.config import AgentConfig
from the_one.config import settings
from the_one.self_configuration.constants import override_for

# The WARNING below was emitted on the factory's logger before the move; tests
# filter on that name, so the moved code keeps it.
logger = logging.getLogger("the_one.agent.factory")


async def _build_source_index(
    config: AgentConfig,
    agent_name: str,
    source_index: dict[str, Any],
) -> None:
    """Populate ``source_index`` in-place for each attached MCP source.

    Reads ``_cache.tools`` from the source's config (populated by the
    last successful connection check), applies ``mcp_overrides`` filtering
    via the shared ``filter_mcp_tools_by_override`` helper, and builds a
    synthetic description from the filtered tool short-names. Sources with
    empty ``_cache.tools`` are logged at WARNING and skipped.

    All imports are lazy (inside the function body) to avoid the circular
    import cycle: ``agent.__init__`` → ``agent.factory`` → ``db.repositories``
    → ``agent.config`` → ``agent.__init__``. Any DB/MCP import that transitively
    reaches ``the_one.agent`` must stay lazy here.

    F10 L3: module-level helper so tests can patch
    ``the_one.agent.factory.MCPSourceRepository`` (or
    ``the_one.db.repositories.MCPSourceRepository``) without touching the
    ``MCPToolProvider`` path. The function mutates ``source_index`` (passed
    by reference) rather than returning it so the caller's variable binding
    is preserved.
    """
    # Lazy imports — all of these transitively reach db.repositories which
    # reaches agent.config, triggering the circular-import cycle if imported
    # at module level in factory.py.
    from the_one.db.connection import get_connection
    from the_one.db.repositories import MCPSourceRepository
    from the_one.encryption import get_encryptor
    from the_one.mcp._tool import _normalize_source_name
    from the_one.mcp._tool_provider import filter_mcp_tools_by_override
    from the_one.mcp.types import MCPTool
    from the_one.tools._search_tools import _build_synthetic_description

    conn = await get_connection()
    encryptor = get_encryptor(settings.data_dir)
    repo = MCPSourceRepository(conn, encryptor)
    for source_id in config.mcp_source_ids or []:
        try:
            source = await repo.get(source_id)
        except (KeyError, Exception):
            # KeyError: deleted source — already warned by
            # MCPToolProvider.get_tools_for_agent; skip silently here.
            # Other exceptions (e.g. DB connectivity): log + skip.
            continue
        # Sortie 09 DD4: a stored agent that uses its own credentials on this
        # source reads its per-agent cache (only the build or the route fills it,
        # so a cold row skips the source here); everyone else the shared `_cache`.
        from the_one.mcp._agent_cache import per_agent_tools

        per_agent, per_agent_payload, _ = await per_agent_tools(
            conn, agent_name, config.mcp_overrides, source
        )
        if per_agent:
            cached_tools_payload: list[dict[str, Any]] = per_agent_payload or []
        else:
            cached_tools_payload = source.config.get("_cache", {}).get("tools") or []
        if not cached_tools_payload:
            logger.warning(
                "agent %r: MCP source %r has no cached tools; "
                "reconnect it on its Library page to enable discovery "
                "via search_tools",
                agent_name,
                source.name,
            )
            continue
        # Reconstruct MCPTool objects from cached payload for the filter
        # helper. MCPTool has FIVE required fields; the _cache.tools payload
        # only stores the first three — pass None for output_schema and
        # annotations so the frozen dataclass constructs cleanly.
        cached_mcp_tools = [
            MCPTool(
                name=t["name"],
                description=t.get("description", ""),
                input_schema=t.get("input_schema", {"type": "object", "properties": {}}),
                output_schema=None,
                annotations=None,
            )
            for t in cached_tools_payload
        ]
        override_payload = override_for(config.mcp_overrides, source)
        filtered = filter_mcp_tools_by_override(cached_mcp_tools, source, override_payload)
        prefixed_names = [
            f"mcp__{_normalize_source_name(source.name)}__{mt.name}" for mt in filtered
        ]
        synthetic_description = _build_synthetic_description(
            source.name,
            [mt.name for mt in filtered],
            char_cap=200,
        )
        source_index[source.name] = {
            "synthetic_description": synthetic_description,
            "tool_names_prefixed": prefixed_names,
        }
