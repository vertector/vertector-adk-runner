"""
Enterprise-Grade Google ADK Agent Runner Package

This package provides production-ready utilities for running ADK agents with:
- Comprehensive error handling and recovery
- Structured logging with OpenTelemetry support
- Session lifecycle management
- Metrics and observability
- Retry logic with exponential backoff
"""

from .adk_agent_runner import (
    AgentRunner,
    AgentRunnerPool,
    AgentMetrics,
    AgentStatus,
    RunnerConfig,
    get_global_pool,
    create_agent_runner,
)

__all__ = [
    "AgentRunner",
    "AgentRunnerPool",
    "AgentMetrics",
    "AgentStatus",
    "RunnerConfig",
    "get_global_pool",
    "create_agent_runner",
]

__version__ = "0.1.0"
