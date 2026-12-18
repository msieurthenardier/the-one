"""M41 F1 L4 (DD1): a tool may declare its own time limit, read at call time.

``Agent._execute_tool`` uses ``getattr(tool, "call_timeout_seconds", None) or`` the
environment's limit; the timeout result keeps its existing format.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from conftest import FakeLLM

from the_one.agent import core
from the_one.agent.core import Agent
from the_one.llm.base import ToolCall
from the_one.tools.base import Tool, ToolRegistry


class _Sleeper(Tool):
    name = "sleeper"
    description = "sleeps"
    parameters: dict[str, Any] = {"type": "object", "properties": {}, "required": []}

    async def execute(self, **kwargs: Any) -> str:
        await asyncio.sleep(0.6)
        return "finished"


class _Declares(_Sleeper):
    call_timeout_seconds = 0.2


class _DeclaresByProperty(_Sleeper):
    @property
    def call_timeout_seconds(self) -> float:
        return 0.2


class _DeclaresLong(_Sleeper):
    call_timeout_seconds = 30.0


def _bare_stub() -> Any:
    """An object with no ``call_timeout_seconds`` at all (a stand-in that is not a ``Tool``)."""

    async def execute(**kwargs: Any) -> str:
        await asyncio.sleep(0.6)
        return "finished"

    return SimpleNamespace(
        name="sleeper",
        execute=execute,
        bind_positional_args=lambda args: args,
        truncation_direction="head",
    )


@pytest.mark.parametrize(
    ("tool", "env_limit", "timed_out"),
    [
        (_Declares(), 30.0, True),  # declared, shorter than the environment's
        (_DeclaresByProperty(), 30.0, True),  # declared as a property, read at call time
        (_DeclaresLong(), 0.2, False),  # declared, longer than the environment's
        (_Sleeper(), 0.2, True),  # no declaration: the environment's limit
        (_bare_stub(), 0.2, True),  # no such attribute at all: the environment's limit
    ],
    ids=["declared", "property", "declared-long", "default", "no-attribute"],
)
async def test_the_declared_limit_wins_and_the_default_is_the_environments(
    monkeypatch, tool, env_limit, timed_out
) -> None:
    monkeypatch.setattr(core, "_get_tool_call_timeout", lambda: env_limit)
    registry = ToolRegistry()
    registry.register(tool)
    agent = Agent(llm=FakeLLM([]), tools=registry, system_prompt="s")
    result = await agent._execute_tool(ToolCall(id="c1", name="sleeper", arguments={}))
    if timed_out:
        assert result.is_error
        assert result.content == "tool sleeper timed out after 0s"
    else:
        assert not result.is_error
        assert result.content == "finished"
