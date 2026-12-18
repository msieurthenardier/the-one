"""A sub-agent's config: the parent's stored config with a few fields changed (M41 DD9)."""

from __future__ import annotations

import logging

from the_one.agent.config import AgentConfig
from the_one.subagents.prompt import SUBAGENT_PROMPT

logger = logging.getLogger(__name__)


async def subagent_config(
    parent: AgentConfig, *, provider_config_id: str | None, llm_model: str
) -> AgentConfig:
    """The copy a sub-agent is built from. ``parent`` is the parent's STORED config.

    Same name (so rules, secret grants, MCP credentials and pooled connections are the
    parent's); the chosen provider and model; the fixed sub-agent text in place of the
    persona; notes, routines self-configuration, sub-agents and rich visuals off; and the
    self-configuration surface's source dropped from ``mcp_source_ids`` and its key from
    ``mcp_overrides``. Everything else is unchanged. A changed list or dict is a new
    container, never the parent's own. A source id whose row cannot be loaded is left in.
    """
    from the_one.config import settings
    from the_one.db.connection import get_connection
    from the_one.db.repositories import MCPSourceRepository
    from the_one.encryption import get_encryptor
    from the_one.self_configuration.constants import is_surface_row

    source_ids = list(parent.mcp_source_ids)
    overrides = dict(parent.mcp_overrides) if parent.mcp_overrides is not None else None
    if source_ids:
        repo = MCPSourceRepository(await get_connection(), get_encryptor(settings.data_dir))
        kept: list[str] = []
        for source_id in source_ids:
            try:
                source = await repo.get(source_id)
            except Exception:  # noqa: BLE001 - leave an unreadable source in place
                kept.append(source_id)
                continue
            if is_surface_row(source):
                if overrides is not None:
                    overrides.pop(source.name, None)
                continue
            kept.append(source_id)
        source_ids = kept
    return parent.model_copy(
        update={
            "provider_config_id": provider_config_id,
            "llm_model": llm_model,
            "system_prompt": SUBAGENT_PROMPT,
            "notes_enabled": False,
            "routines_self_config_enabled": False,
            "subagents_enabled": False,
            "rich_visuals": False,
            "mcp_source_ids": source_ids,
            "mcp_overrides": overrides,
        }
    )
