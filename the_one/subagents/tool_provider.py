"""Per-agent sub-agent tool provider (M41 DD3).

Returns the four sub-agent tools only while the agent's Sub-agents switch is on
(``config.subagents_enabled``), and never for a reserved agent name (``default``,
``GleepGlorp``). It makes no database call either way. Sibling shape to
:class:`the_one.routines.tool_provider.RoutineToolProvider`; it holds the factory that built the
parent, so a sub-agent is built by that same factory.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from the_one.agent.config import AgentConfig
from the_one.naming import is_reserved_agent_name
from the_one.subagents.tools import ListSubagentModelsTool, StartSubagentTool, SubagentToolBase
from the_one.subagents.wait_tools import StopSubagentTool, WaitForSubagentsTool
from the_one.tools.base import Tool

if TYPE_CHECKING:
    from the_one.agent.factory import AgentFactory


class SubagentToolProvider:
    def __init__(self, factory: AgentFactory | None = None) -> None:
        self.factory = factory

    async def get_tools_for_agent(self, config: AgentConfig, *, agent_name: str) -> list[Tool]:
        if is_reserved_agent_name(agent_name) or not config.subagents_enabled:
            return []
        tools: list[SubagentToolBase] = [
            ListSubagentModelsTool(agent_name, self.factory),
            StartSubagentTool(agent_name, self.factory),
            WaitForSubagentsTool(agent_name, self.factory),
            StopSubagentTool(agent_name, self.factory),
        ]
        return list(tools)
