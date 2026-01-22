"""
Example usage of RedisSessionService with AgentRunner.

Prerequisites:
    1. Install with redis extra: pip install vertector-adk-runner[redis]
    2. Run Redis: docker-compose up -d
"""

import asyncio
import os
import sys

# Add src to path if running locally
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../src')))

from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.models.lite_llm import LiteLlm

# Import from the new package structure
try:
    from vertector_adk_runner import AgentRunner, RedisSessionService
except ImportError:
    print("Error: RedisSessionService not found. Install with: pip install vertector-adk-runner[redis]")
    sys.exit(1)


async def main():
    print("=== Redis Session Service Example ===")
    
    # 1. Initialize Redis Service
    # Note: Ensure Redis is running (e.g., via docker-compose up -d)
    try:
        session_service = RedisSessionService(
            host="localhost",
            port=6379,
            session_ttl_seconds=3600,  # 1 hour TTL
            key_prefix="example_app:session:"
        )
        print("✅ Connected to Redis")
    except Exception as e:
        print(f"❌ Failed to connect to Redis: {e}")
        return

    # 2. Setup Agent and Runner
    # Using a mock model for this example
    llm = LiteLlm(model="ollama_chat/ministral-3:8b")
    
    agent = Agent(
        name="persistent_assistant",
        model=llm,
        description="I remember things across sessions",
        instruction="You are a helpful assistant."
    )

    runner = Runner(
        agent=agent,
        app_name="example_app",
        session_service=session_service
    )

    # 3. Create AgentRunner
    # We'll use a specific user_id and session_id to demonstrate persistence
    user_id = "user_alice"
    session_id = "demo_session_123"

    agent_runner = AgentRunner(
        agent=agent,
        runner=runner,
        user_id=user_id,
        session_id=session_id
    )

    print(f"\nUsing Session ID: {agent_runner.session_id}")

    # 4. Interact with the Agent
    try:
        # First interaction
        print("\nSending: 'Hi, I'm Alice. Remember my favorite color is blue.'")
        try:
            response = await agent_runner.call_async("Hi, I'm Alice. Remember my favorite color is blue.")
            print(f"Response: {response}")
        except Exception as e:
            print(f"Interaction failed (is LLM running?): {e}")

        # 5. Verify Session State in Redis
        session = await session_service.get_session(
            app_name="example_app",
            user_id=user_id,
            session_id=session_id
        )
        
        if session:
            print(f"\n✅ Session persisted in Redis:")
            print(f"   Events count: {len(session.events)}")
            print(f"   Last update: {session.last_update_time}")

    finally:
        # Close the first runner
        await agent_runner.close()

    print("\n--- Testing Context Recall (New Runner Instance) ---")
    
    # 6. Verify Recall with a New Runner
    # Simulate a new request coming in (e.g., a new HTTP request)
    # We re-create the runner but point to the SAME session via Redis
    
    runner2 = Runner(
        agent=agent,
        app_name="example_app",
        session_service=session_service
    )
    
    agent_runner2 = AgentRunner(
        agent=agent,
        runner=runner2,
        user_id=user_id,
        session_id=session_id  # REUSE the same session ID
    )
    
    try:
        # Ask a question that requires context from the previous turn
        print("Sending: 'What is my name and favorite color?'")
        response2 = await agent_runner2.call_async("What is my name and favorite color?")
        print(f"Response: {response2}")
        
        # Simple verification
        if "Alice" in response2 and "blue" in response2.lower():
            print("\n✅ SUCCESS: Agent successfully recalled context from Redis!")
        else:
            print("\n⚠️ WARNING: Agent might not have recalled context correctly.")
            
    finally:
        await agent_runner2.close()
        session_service.close()
        print("\n✅ Cleanup complete")


if __name__ == "__main__":
    asyncio.run(main())
