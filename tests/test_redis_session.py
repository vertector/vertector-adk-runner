"""
Test script for RedisSessionService.

Run this after starting Redis with: docker-compose up -d
"""

import asyncio
import sys

# Add src to path for local development
sys.path.insert(0, './src')

from vertector_adk_runner import RedisSessionService


async def test_redis_session_service():
    """Test the RedisSessionService with basic operations."""
    
    print("=" * 60)
    print("Testing RedisSessionService")
    print("=" * 60)
    
    # Initialize the session service
    try:
        session_service = RedisSessionService(
            host="localhost",
            port=6379,
            db=0,
            session_ttl_seconds=300,  # 5 minutes for testing
            key_prefix="test:session:"
        )
        print("✅ Connected to Redis successfully")
    except ConnectionError as e:
        print(f"❌ Failed to connect to Redis: {e}")
        print("   Make sure Redis is running: docker-compose up -d")
        return False
    
    # Test health check
    print("\n--- Health Check ---")
    if session_service.health_check():
        print("✅ Redis health check passed")
    else:
        print("❌ Redis health check failed")
        return False
    
    # Test create session
    print("\n--- Create Session ---")
    try:
        session = await session_service.create_session(
            app_name="test_app",
            user_id="test_user_123",
            state={"initial_key": "initial_value"}
        )
        print(f"✅ Created session: {session.id}")
        print(f"   App: {session.app_name}")
        print(f"   User: {session.user_id}")
        print(f"   State: {session.state}")
        session_id = session.id
    except Exception as e:
        print(f"❌ Failed to create session: {e}")
        return False
    
    # Test get session
    print("\n--- Get Session ---")
    try:
        retrieved_session = await session_service.get_session(
            app_name="test_app",
            user_id="test_user_123",
            session_id=session_id
        )
        if retrieved_session:
            print(f"✅ Retrieved session: {retrieved_session.id}")
            print(f"   State: {retrieved_session.state}")
        else:
            print("❌ Session not found")
            return False
    except Exception as e:
        print(f"❌ Failed to get session: {e}")
        return False
    
    # Test save session (update state)
    print("\n--- Update Session State ---")
    try:
        session.state["updated_key"] = "updated_value"
        session.state["counter"] = 42
        await session_service.save_session(session)
        print(f"✅ Saved session with updated state")
        
        # Verify the update
        updated_session = await session_service.get_session(
            app_name="test_app",
            user_id="test_user_123",
            session_id=session_id
        )
        print(f"   New state: {updated_session.state}")
    except Exception as e:
        print(f"❌ Failed to update session: {e}")
        return False
    
    # Test list sessions
    print("\n--- List Sessions ---")
    try:
        # Create another session for the same user
        await session_service.create_session(
            app_name="test_app",
            user_id="test_user_123",
            state={"another": "session"}
        )
        
        response = await session_service.list_sessions(
            app_name="test_app",
            user_id="test_user_123"
        )
        print(f"✅ Found {len(response.sessions)} sessions for user")
        for s in response.sessions:
            print(f"   - {s.id}")
    except Exception as e:
        print(f"❌ Failed to list sessions: {e}")
        return False
    
    # Test Redis stats
    print("\n--- Redis Stats ---")
    try:
        stats = session_service.get_stats()
        print(f"✅ Redis stats:")
        print(f"   Version: {stats.get('redis_version')}")
        print(f"   Memory: {stats.get('used_memory_human')}")
        print(f"   Total sessions: {stats.get('total_sessions')}")
    except Exception as e:
        print(f"❌ Failed to get stats: {e}")
    
    # Test delete session
    print("\n--- Delete Session ---")
    try:
        await session_service.delete_session(
            app_name="test_app",
            user_id="test_user_123",
            session_id=session_id
        )
        print(f"✅ Deleted session: {session_id}")
        
        # Verify deletion
        deleted_session = await session_service.get_session(
            app_name="test_app",
            user_id="test_user_123",
            session_id=session_id
        )
        if deleted_session is None:
            print("✅ Verified session is deleted")
        else:
            print("❌ Session still exists after deletion")
            return False
    except Exception as e:
        print(f"❌ Failed to delete session: {e}")
        return False
    
    # Cleanup
    print("\n--- Cleanup ---")
    session_service.close()
    print("✅ Closed Redis connection")
    
    print("\n" + "=" * 60)
    print("All tests passed! ✅")
    print("=" * 60)
    return True


if __name__ == "__main__":
    success = asyncio.run(test_redis_session_service())
    sys.exit(0 if success else 1)
