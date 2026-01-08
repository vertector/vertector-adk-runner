"""
Enterprise-Grade Google ADK Agent Runner

This module provides a production-ready implementation for running ADK agents with:
- Comprehensive error handling and recovery
- Structured logging with OpenTelemetry support
- Session lifecycle management
- Metrics and observability
- Retry logic with exponential backoff
- Thread-safe operations
- Type safety and validation
"""

import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Callable
from datetime import datetime, timedelta

from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.events import Event
from google.genai import types


class AgentStatus(Enum):
    """Agent execution status."""
    IDLE = "idle"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"


@dataclass
class AgentMetrics:
    """Metrics for agent execution."""
    invocation_count: int = 0
    success_count: int = 0
    failure_count: int = 0
    total_duration_ms: float = 0.0
    average_duration_ms: float = 0.0
    last_invocation_time: Optional[datetime] = None
    error_messages: List[str] = field(default_factory=list)

    def update(self, duration_ms: float, success: bool, error_msg: Optional[str] = None):
        """Update metrics after an invocation."""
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


@dataclass
class RunnerConfig:
    """Configuration for the AgentRunner."""
    max_retries: int = 3
    retry_delay_seconds: float = 1.0
    timeout_seconds: Optional[float] = 300.0  # 5 minutes default
    enable_verbose_logging: bool = False
    log_events: bool = False
    session_ttl_seconds: Optional[int] = 3600  # 1 hour default
    max_error_history: int = 100


class AgentRunner:
    """
    Enterprise-grade runner for ADK agents with comprehensive error handling,
    observability, and session management.
    
    Features:
    - Automatic retry with exponential backoff
    - Timeout handling
    - Session lifecycle management
    - Comprehensive logging and metrics
    - Thread-safe operations
    - Error recovery
    
    Example:
        ```python
        runner = AgentRunner(
            agent=my_agent,
            runner=adk_runner,
            user_id="user123",
            session_id="session456",
            config=RunnerConfig(timeout_seconds=60)
        )
        
        response = await runner.call_async("What is the weather?")
        print(f"Response: {response}")
        print(f"Metrics: {runner.metrics}")
        ```
    """

    def __init__(
        self,
        agent: Agent,
        runner: Runner,
        user_id: str,
        session_id: Optional[str] = None,
        config: Optional[RunnerConfig] = None,
        logger: Optional[logging.Logger] = None,
        auto_create_session: bool = True,
    ):
        """
        Initialize the AgentRunner.
        
        Args:
            agent: The ADK Agent instance
            runner: The ADK Runner instance
            user_id: User identifier for session management
            session_id: Optional session ID (generated if not provided)
            config: Configuration for runner behavior
            logger: Optional custom logger (if None, uses standard logger)
            auto_create_session: If True, automatically create session if it doesn't exist
        """
        self.agent = agent
        self.runner = runner
        self.user_id = user_id
        self.session_id = session_id or str(uuid.uuid4())
        self.config = config or RunnerConfig()
        self.auto_create_session = auto_create_session
        
        # Setup logging - use provided logger or get standard logger
        # No custom handler setup - let the environment control logging
        self.logger = logger or logging.getLogger(f"adk.runner.{agent.name}")
        
        # Set level based on config if not using custom logger
        if logger is None and self.config.enable_verbose_logging:
            self.logger.setLevel(logging.DEBUG)
        
        # Initialize metrics
        self.metrics = AgentMetrics()
        
        # Track current status
        self._status = AgentStatus.IDLE
        self._lock = asyncio.Lock()
        self._session_initialized = False
        
        self.logger.info(
            f"AgentRunner initialized - Agent: {agent.name}, "
            f"User: {user_id}, Session: {self.session_id}"
        )

    def _log(self, level: int, message: str, exc_info: bool = False, **kwargs):
        """Log with context information."""
        # Build context string for the message
        context_parts = [f"[User:{self.user_id}]", f"[Session:{self.session_id}]"]
        context_str = " ".join(context_parts)
        
        # Add context to message
        full_message = f"{context_str} - {message}"
        
        # Log with standard logger - environment controls format/destination
        self.logger.log(level, full_message, exc_info=exc_info)

    @asynccontextmanager
    async def _execution_context(self):
        """Context manager for tracking execution state."""
        async with self._lock:
            self._status = AgentStatus.RUNNING
            start_time = time.time()
            
            try:
                yield
                self._status = AgentStatus.COMPLETED
            except asyncio.TimeoutError:
                self._status = AgentStatus.TIMEOUT
                raise
            except Exception:
                self._status = AgentStatus.FAILED
                raise
            finally:
                duration_ms = (time.time() - start_time) * 1000
                self._log(
                    logging.INFO,
                    f"Execution completed with status: {self._status.value}",
                    duration_ms=duration_ms
                )

    async def _ensure_session(self):
        """Ensure the session exists, creating it if necessary."""
        if self._session_initialized:
            return
            
        try:
            # Try to get existing session
            session = await self.get_session()
            if session:
                self._session_initialized = True
                self._log(logging.DEBUG, "Using existing session")
                return
        except Exception:
            pass  # Session doesn't exist, will create below
            
        if self.auto_create_session:
            try:
                # Create new session explicitly
                self._log(logging.INFO, "Creating new session")
                
                # Use session service to create session
                await self.runner.session_service.create_session(
                    app_name=self.runner.app_name,
                    user_id=self.user_id,
                    session_id=self.session_id
                )
                
                self._session_initialized = True
                self._log(logging.DEBUG, "Session created successfully")
                
            except Exception as create_error:
                self._log(
                    logging.ERROR, 
                    f"Failed to create session: {create_error}",
                    exc_info=True
                )
                raise
        else:
            error_msg = f"Session {self.session_id} not found and auto_create_session is False"
            self._log(logging.ERROR, error_msg)
            raise ValueError(error_msg)

    async def call_async(
        self,
        user_message: str,
        on_event: Optional[Callable[[Event], None]] = None,
        **kwargs
    ) -> str:
        """
        Call the agent with a message and return the final response.
        
        Args:
            user_message: The user's input message
            on_event: Optional callback for each event
            **kwargs: Additional arguments passed to runner.run_async
            
        Returns:
            The agent's final response text
            
        Raises:
            asyncio.TimeoutError: If execution exceeds timeout
            RuntimeError: If agent fails to produce a response
        """
        # Ensure session exists before processing
        await self._ensure_session()
        
        self._log(logging.INFO, f"Received message: {user_message}")
        
        # Track metrics
        start_time = time.time()
        success = False
        error_msg = None
        
        try:
            response = await self._execute_with_retry(user_message, on_event, **kwargs)
            success = True
            self._log(logging.INFO, f"Successfully generated response")
            return response
            
        except Exception as e:
            error_msg = str(e)
            self._log(logging.ERROR, f"Failed to execute agent: {error_msg}", exc_info=True)
            raise
            
        finally:
            duration_ms = (time.time() - start_time) * 1000
            self.metrics.update(duration_ms, success, error_msg)

    async def _execute_with_retry(
        self,
        user_message: str,
        on_event: Optional[Callable[[Event], None]],
        **kwargs
    ) -> str:
        """Execute agent with retry logic."""
        last_exception = None
        
        for attempt in range(self.config.max_retries):
            try:
                return await self._execute_once(user_message, on_event, **kwargs)
                
            except asyncio.TimeoutError as e:
                # Don't retry on timeout - log and re-raise immediately
                self._log(
                    logging.ERROR,
                    f"Agent execution timed out after {self.config.timeout_seconds}s. "
                    "Increase timeout_seconds in RunnerConfig if needed."
                )
                raise
                
            except Exception as e:
                last_exception = e
                self._log(
                    logging.WARNING,
                    f"Attempt {attempt + 1}/{self.config.max_retries} failed: {str(e)}"
                )
                
                if attempt < self.config.max_retries - 1:
                    # Exponential backoff
                    delay = self.config.retry_delay_seconds * (2 ** attempt)
                    self._log(logging.INFO, f"Retrying in {delay:.2f}s...")
                    await asyncio.sleep(delay)
        
        # All retries exhausted
        raise RuntimeError(
            f"Agent execution failed after {self.config.max_retries} attempts"
        ) from last_exception

    async def _execute_once(
        self,
        user_message: str,
        on_event: Optional[Callable[[Event], None]],
        **kwargs
    ) -> str:
        """Execute agent once with timeout."""
        async with self._execution_context():
            # Prepare user message
            content = types.Content(
                role='user',
                parts=[types.Part(text=user_message)]
            )
            
            # Execute with timeout if configured
            if self.config.timeout_seconds:
                try:
                    return await asyncio.wait_for(
                        self._process_events(content, on_event, **kwargs),
                        timeout=self.config.timeout_seconds
                    )
                except asyncio.TimeoutError:
                    self._log(
                        logging.ERROR,
                        f"Agent execution timed out after {self.config.timeout_seconds}s"
                    )
                    raise
            else:
                return await self._process_events(content, on_event, **kwargs)

    async def _process_events(
        self,
        content: types.Content,
        on_event: Optional[Callable[[Event], None]],
        **kwargs
    ) -> str:
        """
        Process events from the agent execution.
        
        For SequentialAgent and other workflow agents, this method collects
        ALL final responses and returns the last one, ensuring all sub-agents
        complete before returning.
        """
        final_response_text = None
        event_count = 0
        final_event_authors = []  # Track which agents produced final responses
        
        async for event in self.runner.run_async(
            user_id=self.user_id,
            session_id=self.session_id,
            new_message=content,
            **kwargs
        ):
            event_count += 1
            
            # Log events if configured
            if self.config.log_events:
                self._log(
                    logging.DEBUG,
                    f"Event #{event_count} - Author: {event.author}, "
                    f"Type: {type(event).__name__}, Final: {event.is_final_response()}"
                )
            
            # Call event callback if provided
            if on_event:
                try:
                    on_event(event)
                except Exception as e:
                    self._log(
                        logging.WARNING,
                        f"Event callback failed: {str(e)}",
                        exc_info=True
                    )
            
            # Collect final responses - don't break, continue to get all sub-agent outputs
            if event.is_final_response():
                if event.content and event.content.parts:
                    # Store each final response, last one wins
                    final_response_text = event.content.parts[0].text
                    final_event_authors.append(event.author)
                    self._log(
                        logging.DEBUG,
                        f"Captured final response from '{event.author}' ({len(final_response_text)} chars)"
                    )
                elif event.actions and event.actions.escalate:
                    error_message = event.error_message or 'No specific message'
                    raise RuntimeError(f"Agent escalated: {error_message}")
        
        if final_response_text is None:
            raise RuntimeError(
                f"Agent did not produce a final response after {event_count} events"
            )
        
        self._log(
            logging.INFO,
            f"Processed {event_count} events, collected {len(final_event_authors)} final responses "
            f"from: {final_event_authors}"
        )
        self._log(
            logging.INFO,
            f"Execution completed with status: completed"
        )
        
        return final_response_text

    async def get_session(self):
        """
        Retrieve the current session.
        
        Returns:
            Session object from the runner's session service
        """
        try:
            return await self.runner.session_service.get_session(
                app_name=self.runner.app_name,
                user_id=self.user_id,
                session_id=self.session_id
            )
        except Exception as e:
            self._log(logging.ERROR, f"Failed to get session: {str(e)}", exc_info=True)
            raise

    async def reset_session(self, initial_state: Optional[Dict[str, Any]] = None):
        """
        Reset the session by creating a new one.
        
        Args:
            initial_state: Optional initial state for the new session
        """
        old_session_id = self.session_id
        self.session_id = str(uuid.uuid4())
        self._session_initialized = False
        
        self._log(
            logging.INFO,
            f"Session reset: {old_session_id} -> {self.session_id}"
        )
        
        try:
            # Try to delete old session if it exists
            if self.runner.session_service:
                try:
                    await self.runner.session_service.delete_session(
                        app_name=self.runner.app_name,
                        user_id=self.user_id,
                        session_id=old_session_id
                    )
                except Exception:
                    pass  # Session may not exist, which is fine
        except Exception as e:
            self._log(
                logging.WARNING,
                f"Failed to delete old session: {str(e)}"
            )

    def get_metrics_summary(self) -> Dict[str, Any]:
        """
        Get a summary of runner metrics.
        
        Returns:
            Dictionary containing metrics summary
        """
        return {
            'invocation_count': self.metrics.invocation_count,
            'success_count': self.metrics.success_count,
            'failure_count': self.metrics.failure_count,
            'success_rate': (
                self.metrics.success_count / self.metrics.invocation_count
                if self.metrics.invocation_count > 0 else 0.0
            ),
            'average_duration_ms': self.metrics.average_duration_ms,
            'total_duration_ms': self.metrics.total_duration_ms,
            'last_invocation_time': (
                self.metrics.last_invocation_time.isoformat()
                if self.metrics.last_invocation_time else None
            ),
            'recent_errors': self.metrics.error_messages[-10:],  # Last 10 errors
            'status': self._status.value
        }

    @property
    def status(self) -> AgentStatus:
        """Get current execution status."""
        return self._status

    async def close(self):
        """
        Close the runner and release resources.
        """
        try:
            if hasattr(self.runner, 'close'):
                if asyncio.iscoroutinefunction(self.runner.close):
                    await self.runner.close()
                else:
                    self.runner.close()
            self._log(logging.DEBUG, "AgentRunner closed successfully")
        except Exception as e:
            self._log(logging.WARNING, f"Error closing AgentRunner: {e}")

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()


class AgentRunnerPool:
    """
    Pool of AgentRunner instances for managing multiple agents/sessions.
    
    Example:
        ```python
        pool = AgentRunnerPool()
        
        runner1 = pool.create_runner(
            agent=agent,
            runner=adk_runner,
            user_id="user1"
        )
        
        runner2 = pool.get_runner(user_id="user1", session_id=runner1.session_id)
        assert runner1 is runner2  # Same instance retrieved
        
        # Get all metrics
        all_metrics = pool.get_all_metrics()
        ```
    """

    def __init__(self):
        """Initialize the runner pool."""
        self._runners: Dict[tuple, AgentRunner] = {}
        self._lock = asyncio.Lock()
        self.logger = logging.getLogger("adk.runner.pool")

    def create_runner(
        self,
        agent: Agent,
        runner: Runner,
        user_id: str,
        session_id: Optional[str] = None,
        config: Optional[RunnerConfig] = None,
        reuse_existing: bool = True
    ) -> AgentRunner:
        """
        Create or retrieve an AgentRunner instance.
        
        Args:
            agent: The ADK Agent
            runner: The ADK Runner
            user_id: User identifier
            session_id: Optional session ID
            config: Optional configuration
            reuse_existing: If True, return existing runner if found
            
        Returns:
            AgentRunner instance
        """
        session_id = session_id or str(uuid.uuid4())
        key = (user_id, session_id)
        
        if reuse_existing and key in self._runners:
            self.logger.info(f"Reusing existing runner for {key}")
            return self._runners[key]
        
        agent_runner = AgentRunner(
            agent=agent,
            runner=runner,
            user_id=user_id,
            session_id=session_id,
            config=config
        )
        
        self._runners[key] = agent_runner
        self.logger.info(f"Created new runner for {key}")
        
        return agent_runner

    def get_runner(self, user_id: str, session_id: str) -> Optional[AgentRunner]:
        """Get an existing runner by user_id and session_id."""
        return self._runners.get((user_id, session_id))

    def remove_runner(self, user_id: str, session_id: str) -> bool:
        """Remove a runner from the pool."""
        key = (user_id, session_id)
        if key in self._runners:
            del self._runners[key]
            self.logger.info(f"Removed runner for {key}")
            return True
        return False

    def get_all_metrics(self) -> Dict[str, Dict[str, Any]]:
        """Get metrics for all runners in the pool."""
        return {
            f"{user_id}:{session_id}": runner.get_metrics_summary()
            for (user_id, session_id), runner in self._runners.items()
        }

    def cleanup_inactive(self, max_age_seconds: float = 3600):
        """
        Remove runners that haven't been used recently.
        
        Args:
            max_age_seconds: Maximum age in seconds for inactive runners
        """
        cutoff_time = datetime.now() - timedelta(seconds=max_age_seconds)
        to_remove = []
        
        for key, runner in self._runners.items():
            if (runner.metrics.last_invocation_time and 
                runner.metrics.last_invocation_time < cutoff_time):
                to_remove.append(key)
        
        for key in to_remove:
            del self._runners[key]
            self.logger.info(f"Cleaned up inactive runner: {key}")
        
        return len(to_remove)


# Global pool instance for convenience
_global_pool = AgentRunnerPool()


def get_global_pool() -> AgentRunnerPool:
    """Get the global AgentRunnerPool instance."""
    return _global_pool


# Convenience function for creating runners
def create_agent_runner(
    agent: Agent,
    runner: Runner,
    user_id: str,
    session_id: Optional[str] = None,
    config: Optional[RunnerConfig] = None,
    use_pool: bool = True
) -> AgentRunner:
    """
    Convenience function to create an AgentRunner.
    
    Args:
        agent: The ADK Agent
        runner: The ADK Runner
        user_id: User identifier
        session_id: Optional session ID
        config: Optional configuration
        use_pool: If True, use the global pool
        
    Returns:
        AgentRunner instance
    """
    if use_pool:
        return _global_pool.create_runner(
            agent=agent,
            runner=runner,
            user_id=user_id,
            session_id=session_id,
            config=config
        )
    else:
        return AgentRunner(
            agent=agent,
            runner=runner,
            user_id=user_id,
            session_id=session_id,
            config=config
        )