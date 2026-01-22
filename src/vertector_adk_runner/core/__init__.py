"""
Core subpackage for vertector-adk-runner.

Contains AgentRunner, AgentRunnerPool, and factory functions.
"""

from .runner import (
    AgentRunner,
    AgentRunnerPool,
    get_global_pool,
    create_agent_runner,
)

__all__ = [
    "AgentRunner",
    "AgentRunnerPool",
    "get_global_pool",
    "create_agent_runner",
]
