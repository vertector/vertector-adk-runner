"""
Configuration classes for AgentRunner.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class RunnerConfig:
    """Configuration for the AgentRunner.
    
    Attributes:
        max_retries: Number of retry attempts on failure (default: 3)
        retry_delay_seconds: Initial delay for exponential backoff (default: 1.0)
        timeout_seconds: Execution timeout in seconds (default: 300.0 = 5 minutes)
        enable_verbose_logging: Enable DEBUG level logging (default: False)
        log_events: Log individual ADK events (default: False)
        session_ttl_seconds: Session time-to-live (default: 3600 = 1 hour)
        max_error_history: Maximum errors to retain in metrics (default: 100)
    """
    max_retries: int = 3
    retry_delay_seconds: float = 1.0
    timeout_seconds: Optional[float] = 300.0  # 5 minutes default
    enable_verbose_logging: bool = False
    log_events: bool = False
    session_ttl_seconds: Optional[int] = 3600  # 1 hour default
    max_error_history: int = 100
