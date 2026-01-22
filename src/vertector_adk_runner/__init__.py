"""
Vertector ADK Runner - Enterprise-grade Google ADK Agent Runner

This package provides production-ready utilities for running ADK agents with:
- Comprehensive error handling and recovery
- Structured logging with OpenTelemetry support
- Session lifecycle management
- Metrics and observability
- Retry logic with exponential backoff
"""

from ._version import __version__
from .utils import RunnerConfig, AgentMetrics, AgentStatus
from .core import AgentRunner, AgentRunnerPool, get_global_pool, create_agent_runner

__all__ = [
    # Version
    "__version__",
    # Configuration
    "RunnerConfig",
    # Metrics
    "AgentMetrics",
    "AgentStatus",
    # Core
    "AgentRunner",
    "AgentRunnerPool",
    "get_global_pool",
    "create_agent_runner",
]

# Optional: RedisSessionService (requires redis extra)
try:
    from .sessions import RedisSessionService
    __all__.append("RedisSessionService")
except ImportError:
    pass  # redis not installed, skip
