# Vertector ADK Runner

Enterprise-grade Google ADK Agent Runner with comprehensive error handling, observability, and session management.

## Features

- **Comprehensive Error Handling**: Automatic retry with exponential backoff
- **Timeout Management**: Configurable timeouts with graceful handling
- **Session Lifecycle Management**: Automatic session creation and cleanup
  - **Redis Support**: Production-ready Redis session backend
  - **In-Memory**: Lightweight in-memory session support for testing
- **Observability**: Built-in metrics and structured logging
- **Thread-Safe**: Async-first design with proper locking
- **Production-Ready**: Battle-tested error recovery and resilience
- **Type-Safe**: Full type hints for better IDE support

## Installation

```bash
# Install core package
pip install vertector-adk-runner

# Install with Redis support
pip install vertector-adk-runner[redis]

# Install all features
pip install vertector-adk-runner[all]
```

## Quick Start

```python
import asyncio
from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.models.lite_llm import LiteLlm
from vertector_adk_runner import AgentRunner, RunnerConfig

async def main():
    # 1. Setup ADK components
    # Using LiteLlm as the model interface
    llm = LiteLlm(model="ollama_chat/ministral-3:8b")
    
    agent = Agent(
        name="my_agent",
        model=llm,
        instruction="You are a helpful assistant.",
    )

    session_service = InMemorySessionService()
    adk_runner = Runner(
        agent=agent,
        app_name="my_app",
        session_service=session_service,
    )

    # 2. Create AgentRunner with configuration
    runner = AgentRunner(
        agent=agent,
        runner=adk_runner,
        user_id="user123",
        config=RunnerConfig(
            max_retries=3,
            timeout_seconds=60,
            enable_verbose_logging=True,
        ),
        auto_create_session=True, # Will auto-generate session_id if None
    )

    # 3. Use with context manager for automatic cleanup
    async with runner:
        # Call the agent
        response = await runner.call_async("Hello, how are you?")
        print(f"Response: {response}")

        # Check metrics
        print(f"Metrics: {runner.metrics}")

if __name__ == "__main__":
    asyncio.run(main())
```

## Using Redis Session Service

For production deployments, execute with the Redis backend for persistent sessions:

```python
from vertector_adk_runner import AgentRunner, RedisSessionService

# Initialize Redis Service
session_service = RedisSessionService(
    host="localhost",
    port=6379,
    session_ttl_seconds=3600,
    key_prefix="myapp:session:"
)

# Use in Runner
runner = Runner(
    agent=agent,
    app_name="my_app",
    session_service=session_service
)

# ... interact with agent ...
```

**Prerequisites:**
- `pip install vertector-adk-runner[redis]`
- Running Redis instance (e.g., `docker run -p 6379:6379 redis:7`)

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

# Create a pool manager
pool = AgentRunnerPool()

# Create or retrieve runners for users
runner1 = pool.create_runner(agent, runner, "user1")
runner2 = pool.create_runner(agent, runner, "user2")

# Runners are cached and reused
runner1_again = pool.get_runner("user1", runner1.session_id)
assert runner1 is runner1_again

# Metrics across the pool
stats = pool.get_all_metrics()

# Cleanup inactive runners
pool.cleanup_inactive(max_age_seconds=3600)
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
```

## Package Structure

The package is organized for modularity:

- `vertector_adk_runner.core`: Core runner logic (`AgentRunner`, `AgentRunnerPool`)
- `vertector_adk_runner.sessions`: Session backends (`RedisSessionService`)
- `vertector_adk_runner.utils`: Configuration and metrics types

## Development

```bash
# Clone repository
git clone https://github.com/vertector/vertector-adk-runner.git
cd vertector-adk-runner

# Install development dependencies
pip install -e ".[dev,redis]"

# Run tests
pytest

# Run checks
ruff check src/
black --check src/
mypy src/
```

## License

MIT License - see [LICENSE](LICENSE) for details.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## Support

For issues and questions:
- GitHub Issues: https://github.com/vertector/vertector-adk-runner/issues
- Email: cutetetteh@gmail.com
