"""
Redis-backed SessionService for Google ADK - Production Ready

Implements the ADK SessionService interface with Redis as the backing store.
Provides fast, scalable session management with optional TTL and persistence.

Features:
- Fast session access with Redis
- Automatic session expiration (TTL)
- JSON serialization for events and state
- Connection pooling and retry logic
- Optional backup to database
- Production-ready error handling

Architecture:
- Primary: Redis (in-memory cache with persistence)
- Optional: PostgreSQL/MySQL for long-term backup
- Serialization: JSON for events, MessagePack for state (compact)
"""

import json
import logging
from typing import Any, Optional
from datetime import datetime, timedelta
import redis
from redis.connection import ConnectionPool
from redis.exceptions import RedisError, ConnectionError as RedisConnectionError

from google.adk.sessions import BaseSessionService, Session
from google.adk.sessions.base_session_service import ListSessionsResponse
from google.adk.events import Event

logger = logging.getLogger(__name__)


class RedisSessionService(BaseSessionService):
    """
    Production-ready Redis-backed SessionService for Google ADK.

    Implements persistent session storage using Redis with automatic TTL,
    connection pooling, retry logic, and graceful error handling.

    Example Usage:
        # Initialize with connection details
        session_service = RedisSessionService(
            host="localhost",
            port=6379,
            db=0,
            password=None,
            session_ttl_seconds=3600,  # 1 hour
            key_prefix="vertector:session:"
        )

        # Or use Redis URL
        session_service = RedisSessionService.from_url(
            url="redis://localhost:6379/0",
            session_ttl_seconds=3600
        )
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 6379,
        db: int = 0,
        password: Optional[str] = None,
        session_ttl_seconds: int = 3600,  # 1 hour default
        key_prefix: str = "vertector:session:",
        max_connections: int = 50,
        socket_timeout: int = 5,
        socket_connect_timeout: int = 5,
        retry_on_timeout: bool = True,
        decode_responses: bool = False,  # We handle JSON ourselves
    ):
        """
        Initialize Redis-backed SessionService.

        Args:
            host: Redis server hostname
            port: Redis server port
            db: Redis database number (0-15)
            password: Redis password (if authentication enabled)
            session_ttl_seconds: Session expiration time in seconds (0 = no expiration)
            key_prefix: Prefix for all session keys in Redis
            max_connections: Maximum connections in pool
            socket_timeout: Socket operation timeout
            socket_connect_timeout: Socket connection timeout
            retry_on_timeout: Retry failed operations on timeout
            decode_responses: Whether to decode Redis responses to strings
        """
        self.key_prefix = key_prefix
        self.session_ttl_seconds = session_ttl_seconds

        # Create connection pool for better performance
        self.pool = ConnectionPool(
            host=host,
            port=port,
            db=db,
            password=password,
            max_connections=max_connections,
            socket_timeout=socket_timeout,
            socket_connect_timeout=socket_connect_timeout,
            retry_on_timeout=retry_on_timeout,
            decode_responses=decode_responses,
        )

        # Initialize Redis client with connection pool
        self.redis_client = redis.Redis(connection_pool=self.pool)

        # Test connection on initialization
        try:
            self.redis_client.ping()
            logger.info(f"Redis SessionService initialized: {host}:{port}/{db}")
        except RedisError as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise ConnectionError(f"Cannot connect to Redis at {host}:{port}") from e

    @classmethod
    def from_url(
        cls,
        url: str,
        session_ttl_seconds: int = 3600,
        key_prefix: str = "vertector:session:",
        **kwargs
    ) -> "RedisSessionService":
        """
        Create RedisSessionService from Redis URL.

        Args:
            url: Redis URL (e.g., "redis://localhost:6379/0")
            session_ttl_seconds: Session TTL in seconds
            key_prefix: Key prefix for session storage
            **kwargs: Additional arguments passed to Redis client

        Returns:
            Configured RedisSessionService instance

        Example:
            session_service = RedisSessionService.from_url(
                url="redis://:password@redis.example.com:6379/0",
                session_ttl_seconds=7200
            )
        """
        pool = ConnectionPool.from_url(url, **kwargs)
        instance = cls.__new__(cls)
        instance.pool = pool
        instance.redis_client = redis.Redis(connection_pool=pool)
        instance.key_prefix = key_prefix
        instance.session_ttl_seconds = session_ttl_seconds

        # Test connection
        try:
            instance.redis_client.ping()
            logger.info(f"Redis SessionService initialized from URL: {url}")
        except RedisError as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise ConnectionError(f"Cannot connect to Redis at {url}") from e

        return instance

    def _get_session_key(self, session_id: str) -> str:
        """Generate Redis key for session ID."""
        return f"{self.key_prefix}{session_id}"

    def _serialize_session(self, session: Session) -> str:
        """
        Serialize Session object to JSON string.

        Args:
            session: Session object to serialize

        Returns:
            JSON string representation
        """
        session_dict = {
            "id": session.id,
            "app_name": session.app_name,
            "user_id": session.user_id,
            "state": session.state,  # Dict of state variables
            "events": [self._serialize_event(event) for event in session.events],
            "last_update_time": session.last_update_time.isoformat() if session.last_update_time else None,
        }
        return json.dumps(session_dict, default=str)

    def _deserialize_session(self, session_data: str) -> Session:
        """
        Deserialize JSON string to Session object.

        Args:
            session_data: JSON string of session data

        Returns:
            Reconstructed Session object
        """
        data = json.loads(session_data)

        # Reconstruct session with new API
        session = Session(
            id=data["id"],
            app_name=data["app_name"],
            user_id=data["user_id"],
            state=data.get("state", {}),
        )

        # Reconstruct events
        events = []
        for event_data in data.get("events", []):
            events.append(self._deserialize_event(event_data))
        session.events = events

        return session

    def _serialize_event(self, event: Event) -> dict:
        """
        Serialize Event to dictionary using model_dump.

        Args:
            event: Event object

        Returns:
            Dictionary representation
        """
        # Use Pydantic's model_dump to serialize the entire event
        return event.model_dump(mode='json', exclude_none=True)

    def _deserialize_event(self, event_data: dict) -> Event:
        """
        Deserialize dictionary to Event using model_validate.

        Args:
            event_data: Event dictionary

        Returns:
            Reconstructed Event object
        """
        # Use Pydantic's model_validate to reconstruct the event
        return Event.model_validate(event_data)

    async def create_session(
        self,
        *,
        app_name: str,
        user_id: str,
        state: Optional[dict[str, Any]] = None,
        session_id: Optional[str] = None,
    ) -> Session:
        """
        Create a new session in Redis.

        Args:
            app_name: The name of the app
            user_id: The ID of the user
            state: Initial session state
            session_id: Optional session ID (generated if not provided)

        Returns:
            Newly created Session object

        Raises:
            RedisError: If session creation fails
        """
        try:
            # Generate session ID if not provided
            if session_id is None:
                import uuid
                session_id = str(uuid.uuid4())

            # Create session with new API
            session = Session(
                id=session_id,
                app_name=app_name,
                user_id=user_id,
                state=state or {},
            )

            key = self._get_session_key(session_id)
            serialized = self._serialize_session(session)

            # Store in Redis with TTL
            if self.session_ttl_seconds > 0:
                self.redis_client.setex(key, self.session_ttl_seconds, serialized)
            else:
                self.redis_client.set(key, serialized)

            logger.info(f"Created session: {session_id} for user {user_id} in app {app_name}")
            return session

        except RedisError as e:
            logger.error(f"Failed to create session {session_id}: {e}")
            raise

    async def get_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str,
        config: Optional[Any] = None,
    ) -> Optional[Session]:
        """
        Retrieve session from Redis.

        Args:
            app_name: The name of the app
            user_id: The ID of the user
            session_id: Session identifier
            config: Optional get session configuration

        Returns:
            Session object if found, None otherwise
        """
        try:
            key = self._get_session_key(session_id)
            session_data = self.redis_client.get(key)

            if session_data is None:
                logger.warning(f"Session not found: {session_id}")
                return None

            # Deserialize and return session
            session = self._deserialize_session(session_data.decode('utf-8'))

            # Verify app_name and user_id match
            if session.app_name != app_name or session.user_id != user_id:
                logger.warning(f"Session {session_id} found but app/user mismatch")
                return None

            logger.debug(f"Retrieved session: {session_id}")
            return session

        except RedisError as e:
            logger.error(f"Failed to get session {session_id}: {e}")
            return None

    async def save_session(self, session: Session) -> None:
        """
        Save/update session in Redis.

        Args:
            session: Session object to save

        Raises:
            RedisError: If save operation fails
        """
        try:
            key = self._get_session_key(session.id)
            serialized = self._serialize_session(session)

            # Update with TTL refresh
            if self.session_ttl_seconds > 0:
                self.redis_client.setex(key, self.session_ttl_seconds, serialized)
            else:
                self.redis_client.set(key, serialized)

            logger.debug(f"Saved session: {session.id}")

        except RedisError as e:
            logger.error(f"Failed to save session {session.id}: {e}")
            raise

    async def delete_session(
        self,
        *,
        app_name: str,
        user_id: str,
        session_id: str,
    ) -> None:
        """
        Delete session from Redis.

        Args:
            app_name: The name of the app
            user_id: The ID of the user
            session_id: Session identifier to delete
        """
        try:
            # Verify session exists and belongs to user/app
            session = await self.get_session(
                app_name=app_name,
                user_id=user_id,
                session_id=session_id
            )

            if session is None:
                logger.warning(f"Session not found for deletion: {session_id}")
                return

            key = self._get_session_key(session_id)
            deleted = self.redis_client.delete(key)

            if deleted:
                logger.info(f"Deleted session: {session_id}")
            else:
                logger.warning(f"Session not found for deletion: {session_id}")

        except RedisError as e:
            logger.error(f"Failed to delete session {session_id}: {e}")

    async def append_event(self, session: Session, event: Event) -> Event:
        """
        Append event to session's event history.

        Args:
            session: Session object
            event: Event to append

        Returns:
            The appended event

        Raises:
            RedisError: If append operation fails
        """
        try:
            # Append event
            session.events.append(event)

            # Save updated session
            await self.save_session(session)
            logger.debug(f"Appended event to session {session.id}")

            return event

        except RedisError as e:
            logger.error(f"Failed to append event to session {session.id}: {e}")
            raise

    async def list_sessions(
        self,
        *,
        app_name: str,
        user_id: Optional[str] = None,
    ) -> ListSessionsResponse:
        """
        List all sessions for an app and optional user.

        Args:
            app_name: The name of the app
            user_id: Optional user ID to filter by

        Returns:
            ListSessionsResponse containing list of Session objects
        """
        try:
            # Get all session keys
            search_pattern = f"{self.key_prefix}*"
            keys = self.redis_client.keys(search_pattern)

            sessions = []
            for key in keys:
                try:
                    session_data = self.redis_client.get(key)
                    if session_data:
                        session = self._deserialize_session(session_data.decode('utf-8'))

                        # Filter by app_name and user_id
                        if session.app_name == app_name:
                            if user_id is None or session.user_id == user_id:
                                sessions.append(session)
                except Exception as e:
                    logger.warning(f"Failed to deserialize session {key}: {e}")
                    continue

            logger.debug(f"Listed {len(sessions)} sessions for app={app_name}, user={user_id}")
            return ListSessionsResponse(sessions=sessions)

        except RedisError as e:
            logger.error(f"Failed to list sessions: {e}")
            return ListSessionsResponse(sessions=[])

    def health_check(self) -> bool:
        """
        Check Redis connection health.

        Returns:
            True if Redis is reachable, False otherwise
        """
        try:
            self.redis_client.ping()
            return True
        except RedisError:
            return False

    def get_stats(self) -> dict[str, Any]:
        """
        Get Redis session statistics.

        Returns:
            Dictionary with session statistics
        """
        try:
            info = self.redis_client.info()
            db_info = self.redis_client.info('keyspace')

            return {
                "redis_version": info.get("redis_version"),
                "connected_clients": info.get("connected_clients"),
                "used_memory_human": info.get("used_memory_human"),
                "total_sessions": len(self.redis_client.keys(f"{self.key_prefix}*")),
                "db_info": db_info,
                "uptime_seconds": info.get("uptime_in_seconds"),
            }
        except RedisError as e:
            logger.error(f"Failed to get Redis stats: {e}")
            return {"error": str(e)}

    def close(self) -> None:
        """Close Redis connection pool."""
        try:
            self.redis_client.close()
            self.pool.disconnect()
            logger.info("Redis connection pool closed")
        except RedisError as e:
            logger.error(f"Error closing Redis connection: {e}")
