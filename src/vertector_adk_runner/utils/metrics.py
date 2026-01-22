"""
Metrics and status tracking for AgentRunner.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import List, Optional


class AgentStatus(Enum):
    """Agent execution status.
    
    Values:
        IDLE: Agent is waiting for work
        RUNNING: Agent is currently executing
        COMPLETED: Agent finished successfully
        FAILED: Agent execution failed
        TIMEOUT: Agent execution exceeded timeout
    """
    IDLE = "idle"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"


@dataclass
class AgentMetrics:
    """Metrics for agent execution.
    
    Tracks invocation counts, success/failure rates, timing, and error history.
    
    Attributes:
        invocation_count: Total number of invocations
        success_count: Number of successful invocations
        failure_count: Number of failed invocations
        total_duration_ms: Total execution time in milliseconds
        average_duration_ms: Average execution time in milliseconds
        last_invocation_time: Timestamp of last invocation
        error_messages: List of recent error messages with timestamps
    """
    invocation_count: int = 0
    success_count: int = 0
    failure_count: int = 0
    total_duration_ms: float = 0.0
    average_duration_ms: float = 0.0
    last_invocation_time: Optional[datetime] = None
    error_messages: List[str] = field(default_factory=list)

    def update(self, duration_ms: float, success: bool, error_msg: Optional[str] = None):
        """Update metrics after an invocation.
        
        Args:
            duration_ms: Duration of the invocation in milliseconds
            success: Whether the invocation succeeded
            error_msg: Optional error message if failed
        """
        self.invocation_count += 1
        self.total_duration_ms += duration_ms
        self.average_duration_ms = self.total_duration_ms / self.invocation_count
        self.last_invocation_time = datetime.now()
        
        if success:
            self.success_count += 1
        else:
            self.failure_count += 1
            if error_msg and len(self.error_messages) < 100:  # Keep last 100 errors
                self.error_messages.append(f"[{datetime.now().isoformat()}] {error_msg}")
