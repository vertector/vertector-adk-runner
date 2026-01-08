# Vertector ADK Runner

Enterprise-grade Google ADK Agent Runner with comprehensive error handling, observability, and session management.

## Features

- **Comprehensive Error Handling**: Automatic retry with exponential backoff
- **Timeout Management**: Configurable timeouts with graceful handling
- **Session Lifecycle Management**: Automatic session creation and cleanup
- **Observability**: Built-in metrics and structured logging
- **Thread-Safe**: Async-first design with proper locking
- **Production-Ready**: Battle-tested error recovery and resilience
- **Type-Safe**: Full type hints for better IDE support

## Installation

```bash
# Install from PyPI (when published)
pip install vertector-adk-runner

# Install from GitHub
pip install git+https://github.com/enoch-tetteh/vertector-adk-runner.git

# Install with UV
uv pip install vertector-adk-runner
```

## Quick Start

```python
import asyncio
from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from vertector_adk_runner import AgentRunner, RunnerConfig

async def main():
    # Create your ADK agent
    agent = Agent(
        name="my_agent",
        model="gemini-2.5-flash",
        instruction="You are a helpful assistant.",
    )

    # Setup session service and ADK runner
    session_service = InMemorySessionService()
    adk_runner = Runner(
        agent=agent,
        app_name="my_app",
        session_service=session_service,
    )

    # Create AgentRunner with configuration
    runner = AgentRunner(
        agent=agent,
        runner=adk_runner,
        user_id="user123",
        config=RunnerConfig(
            max_retries=3,
            timeout_seconds=60,
            enable_verbose_logging=True,
        ),
        auto_create_session=True,
    )

    # Use with context manager for automatic cleanup
    async with runner:
        # Call the agent
        response = await runner.call_async("Hello, how are you?")
        print(f"Response: {response}")

        # Check metrics
        print(f"Metrics: {runner.metrics}")

asyncio.run(main())
```

## Configuration

### RunnerConfig

```python
from vertector_adk_runner import RunnerConfig

config = RunnerConfig(
    max_retries=3,                    # Number of retry attempts
    retry_delay_seconds=1.0,          # Initial retry delay (exponential backoff)
    timeout_seconds=300.0,            # Execution timeout (5 minutes)
    enable_verbose_logging=False,     # Enable DEBUG level logging
    log_events=False,                 # Log individual ADK events
    session_ttl_seconds=3600,         # Session time-to-live (1 hour)
    max_error_history=100,            # Max errors to keep in metrics
)
```

## Advanced Usage

### Using AgentRunnerPool

For managing multiple concurrent agents:

```python
from vertector_adk_runner import AgentRunnerPool

pool = AgentRunnerPool(max_workers=10)

# Submit multiple tasks
tasks = [
    pool.submit_task(agent, runner, "user1", "Task 1"),
    pool.submit_task(agent, runner, "user2", "Task 2"),
    pool.submit_task(agent, runner, "user3", "Task 3"),
]

# Wait for all to complete
results = await asyncio.gather(*tasks)

# Cleanup
await pool.shutdown()
```

### Custom Event Handling

```python
from google.adk.events import Event

def my_event_handler(event: Event):
    print(f"Event: {event.type}")
    if hasattr(event, 'content'):
        print(f"Content: {event.content}")

response = await runner.call_async(
    "What is the weather?",
    on_event=my_event_handler,
)
```

### Session Management

```python
# Create runner with specific session ID
runner = AgentRunner(
    agent=agent,
    runner=adk_runner,
    user_id="user123",
    session_id="my-session-id",
    auto_create_session=True,
)

# Get session information
session = await runner.get_session()
print(f"Session state: {session.state}")

# Clear session history
await runner.clear_session()

# Delete session
await runner.delete_session()
```

### Metrics and Observability

```python
# Access metrics after execution
metrics = runner.metrics

print(f"Total invocations: {metrics.invocation_count}")
print(f"Success rate: {metrics.success_count / metrics.invocation_count * 100}%")
print(f"Average duration: {metrics.average_duration_ms:.2f}ms")
print(f"Last invocation: {metrics.last_invocation_time}")

# Get metrics summary
summary = runner.get_metrics_summary()
print(summary)
```

## Error Handling

The runner provides comprehensive error handling with automatic retries:

```python
from vertector_adk_runner import AgentStatus

try:
    response = await runner.call_async("Your message here")
except asyncio.TimeoutError:
    print("Agent execution timed out")
    print(f"Status: {runner.status}")
except RuntimeError as e:
    print(f"Agent failed after all retries: {e}")
    print(f"Error history: {runner.metrics.error_messages}")
```

## API Reference

### AgentRunner

Main class for executing ADK agents with enterprise features.

**Methods:**

- `call_async(user_message, on_event=None, **kwargs)`: Execute agent and return response
- `get_session()`: Retrieve current session
- `clear_session()`: Clear session history
- `delete_session()`: Delete the session
- `get_metrics_summary()`: Get formatted metrics summary
- `reset_metrics()`: Reset all metrics

**Properties:**

- `status`: Current execution status (AgentStatus enum)
- `metrics`: AgentMetrics object with execution statistics
- `session_id`: Current session identifier

### AgentRunnerPool

Pool for managing concurrent agent executions.

**Methods:**

- `submit_task(agent, runner, user_id, message, config=None)`: Submit task to pool
- `shutdown(wait=True)`: Shutdown the pool
- `get_stats()`: Get pool statistics

### AgentMetrics

Metrics tracking for agent executions.

**Attributes:**

- `invocation_count`: Total number of invocations
- `success_count`: Number of successful invocations
- `failure_count`: Number of failed invocations
- `total_duration_ms`: Total execution time
- `average_duration_ms`: Average execution time
- `last_invocation_time`: Timestamp of last invocation
- `error_messages`: List of recent error messages

### AgentStatus

Enum for agent execution status.

**Values:**

- `IDLE`: Agent is idle
- `RUNNING`: Agent is currently executing
- `COMPLETED`: Agent completed successfully
- `FAILED`: Agent execution failed
- `TIMEOUT`: Agent execution timed out

## Development

```bash
# Clone repository
git clone https://github.com/enoch-tetteh/vertector-adk-runner.git
cd vertector-adk-runner

# Install development dependencies
uv pip install -e ".[dev]"

# Run tests
pytest

# Run linting
ruff check src/
black --check src/

# Type checking
mypy src/
```

## License

MIT License - see [LICENSE](LICENSE) for details.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## Support

For issues and questions:
- GitHub Issues: https://github.com/enoch-tetteh/vertector-adk-runner/issues
- Email: cutetetteh@gmail.com

## Acknowledgments

Built for production use with Google Agent Development Kit (ADK).
