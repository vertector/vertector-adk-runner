"""
Sessions subpackage for vertector-adk-runner.

Contains session service implementations for ADK.
RedisSessionService is available when the 'redis' extra is installed.
"""

__all__ = []

# Conditional import for Redis session service (requires 'redis' extra)
try:
    from .redis import RedisSessionService
    __all__.append("RedisSessionService")
except ImportError:
    pass  # redis not installed, skip
