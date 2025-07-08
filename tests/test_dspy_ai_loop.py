"""Test script for DSPy AI loop functionality."""

import asyncio
import json
from typing import Any, Dict

from mind_swarm.agent.ai_execution.dspy_loop import DSPyAILoop
from mind_swarm.agent.ai_execution.ai_config import AIExecutionConfig
from mind_swarm.core.logging import get_logger
from mind_swarm.dspy_integration.adapters.openrouter import OpenRouterAdapter
from mind_swarm.dspy_integration.core.config import DSPyConfig

logger = get_logger(__name__)


class MockAIService:
    """Mock AI service for testing."""

    async def stream_chat_completion(self, **kwargs):
        """Mock streaming - not used by DSPy loop."""
        yield None


class MockContextProvider:
    """Mock context provider for testing."""

    def __init__(self):
        self.messages = []

    async def retrieve_messages(self):
        return self.messages.copy()

    def store_message(self, message: Dict[str, Any]):
        self.messages.append(message)


async def test_dspy_ai_loop():
    """Test the DSPy AI loop with a simple conversation."""

    # Configure DSPy
    dspy_config = DSPyConfig()
    adapter = OpenRouterAdapter(dspy_config)
    adapter.configure()

    # Create AI config
    ai_config = AIExecutionConfig(
        provider="openrouter",
        model_id="openai/gpt-4o-mini",
        api_key="test",  # Not used by DSPy
        temperature=0.7,
    )

    # Create agent context
    agent_context = {
        "agent_id": "test_research_analyst",
        "agent_type": "research_analyst_dspy",
        "project_id": "test_project",
        "agent_email": "test@test.mind-swarm.ai",
        "system_prompt": """
        You are a Research Analyst agent specializing in comprehensive research.
        Your role is to conduct thorough research and provide clear insights.
        """,
    }

    # Create DSPy AI loop
    ai_loop = DSPyAILoop(
        config=ai_config, ai_service=MockAIService(), agent_context=agent_context
    )

    # Create context provider
    context_provider = MockContextProvider()

    # Define test tools
    tools = [
        {
            "name": "web_search",
            "description": "Search the web for information",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"}
                },
                "required": ["query"],
            },
        },
        {
            "name": "fetch_web_page",
            "description": "Fetch and analyze a web page",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL to fetch"}
                },
                "required": ["url"],
            },
        },
    ]

    # Test message
    test_message = "Please research the latest developments in DSPy framework and its applications in AI systems."

    logger.info("Testing DSPy AI loop with research request...")

    try:
        # Process message
        result = await ai_loop.process_with_context(
            message=test_message, context_provider=context_provider, tools=tools
        )

        logger.info(f"Result: {json.dumps(result, indent=2)}")

        # Check results
        assert "response" in result
        assert "agent_state" in result
        assert "iterations" in result

        logger.info(f"Response: {result['response'][:200]}...")
        logger.info(f"Final state: {result['agent_state']}")
        logger.info(f"Iterations: {result['iterations']}")

        # Check stored messages
        logger.info(f"Total messages stored: {len(context_provider.messages)}")
        for i, msg in enumerate(context_provider.messages):
            logger.info(
                f"Message {i}: role={msg.get('role')}, has_content={bool(msg.get('content'))}, has_tools={bool(msg.get('tool_calls'))}"
            )

        logger.info("✅ DSPy AI loop test completed successfully!")

    except Exception as e:
        logger.error(f"Test failed: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(test_dspy_ai_loop())
