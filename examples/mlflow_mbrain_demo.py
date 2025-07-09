#!/usr/bin/env python3
"""
MLflow DSPy Tracking Demo for M-Brain Agents

This example demonstrates how to enable MLflow tracking for M-Brain agents
to visualize DSPy pipeline execution and understand brain coordination.

Requirements:
1. Install MLflow: pip install mlflow>=2.20
2. Start MLflow UI: mlflow ui --port 5000
3. Set environment variable: export MIND_SWARM_MLFLOW_ENABLED=true

Run this script and then check http://localhost:5000 to see the traces.
"""

import asyncio
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import requests

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from mind_swarm.agent.ai_execution.ai_config import AIExecutionConfig  # noqa: E402
from mind_swarm.agent.creation import create_minimal_agent_context  # noqa: E402
from mind_swarm.agent.mbrain import (  # noqa: E402
    BrainConfig,
    BrainCoordinator,
    BrainDSPyAILoop,
    BrainRole,
    MBrainAgent,
    MBrainConfig,
    create_brain_pipeline,
)
from mind_swarm.agent.mbrain.mlflow_integration import get_mlflow_tracker  # noqa: E402
from mind_swarm.agent.registry import AgentTypeInfo  # noqa: E402
from mind_swarm.communication.mailbox import Mail  # noqa: E402
from mind_swarm.core.logging import get_logger, setup_logging  # noqa: E402

# Setup logging
setup_logging("DEBUG")
logger = get_logger(__name__)


async def demo_mbrain_with_mlflow() -> None:
    """Demonstrate M-Brain agent with MLflow tracking."""
    # Enable MLflow tracking
    os.environ["MIND_SWARM_MLFLOW_ENABLED"] = "true"
    os.environ["MLFLOW_TRACKING_URI"] = "http://localhost:5000"

    # Initialize MLflow tracker
    tracker = get_mlflow_tracker(
        tracking_uri="http://localhost:5000",
        experiment_prefix="MBrain_Demo",
        auto_log=True,
    )

    if not tracker:
        logger.error("MLflow not available. Please install: pip install mlflow>=2.20")
        return

    logger.info("MLflow tracking initialized. Check http://localhost:5000 for traces.")

    # Create brain configurations
    knowledge_config = BrainConfig(
        role=BrainRole.KNOWLEDGE,
        model_id="google/gemini-2.0-flash-001",
        temperature=0.3,
        max_context_tokens=32000,
        pipeline_type="knowledge",
    )

    doer_config = BrainConfig(
        role=BrainRole.DOER,
        model_id="google/gemini-2.0-flash-001",
        temperature=0.7,
        max_context_tokens=16000,
        pipeline_type="doer",
    )

    # Create M-Brain configuration
    mbrain_config = MBrainConfig(
        brains={
            BrainRole.KNOWLEDGE: knowledge_config,
            BrainRole.DOER: doer_config,
        },
        max_feedback_loops=3,
        share_narrative_log=True,
    )

    # Create AI loops for each brain
    brain_ai_loops = {}

    for role, config in mbrain_config.brains.items():
        # Create pipeline for this brain
        pipeline = create_brain_pipeline(role)

        # Create AI config
        ai_config = AIExecutionConfig(
            provider="google",
            model_id=config.model_id,
            temperature=config.temperature,
            max_tokens=2000,
            api_key=os.environ.get("GOOGLE_API_KEY", ""),
        )

        # Create brain context
        brain_context = {
            "agent_id": "demo-agent",
            "brain_role": role.value,
            "project_id": "demo-project",
            "agent_type": "demo",
        }

        # Create brain AI loop
        brain_ai_loop = BrainDSPyAILoop(
            config=ai_config,
            ai_service=None,
            agent_context=brain_context,
            pipeline=pipeline,
        )

        brain_ai_loops[role] = brain_ai_loop

    # Create agent info
    agent_info = AgentTypeInfo(
        agent_type="demo",
        description="Demo M-Brain agent with MLflow tracking",
        use_mbrain=True,
        mbrain_config={
            "max_feedback_loops": 3,
            "share_narrative_log": True,
            "brains": {
                "knowledge": {"role": "knowledge"},
                "doer": {"role": "doer"},
            },
        },
    )

    # Create agent context
    context = create_minimal_agent_context(
        agent_id="demo-agent",
        project_id="demo-project",
        agent_info=agent_info,
        template_vars={"name": "MLflow Demo Agent"},
    )

    # Create basic agent config
    @dataclass
    class MockAgentConfig:
        """Minimal agent config for demo."""

        name: str = "MLflow Demo Agent"
        model_name: str = "google/gemini-2.0-flash-001"
        generation_params: dict | None = None

        def __post_init__(self) -> None:
            if self.generation_params is None:
                self.generation_params = {"temperature": 0.7}

    agent_config = MockAgentConfig()

    # Create M-Brain agent (not used directly, but shows full setup)
    _ = MBrainAgent(
        config=agent_config,  # type: ignore
        context=context,
        mbrain_config=mbrain_config,
        brain_ai_loops=brain_ai_loops,  # type: ignore
        agent_registry_info=agent_info,
    )

    logger.info("Created M-Brain agent with MLflow tracking enabled")

    # Create brain coordinator (simplified for demo)
    coordinator = BrainCoordinator(
        mbrain_config,
        brain_ai_loops,  # type: ignore
    )

    # Test some requests
    test_requests = [
        "Help me understand how to implement a REST API in Python",
        "What are the best practices for error handling in async code?",
        "Create a simple example of a decorator pattern",
    ]

    for i, request in enumerate(test_requests):
        logger.info(f"\n{'='*60}")
        logger.info(f"Request {i+1}: {request}")
        logger.info(f"{'='*60}")

        try:
            # Process request through coordinator (simulate as mail)
            mail = Mail(
                from_address="demo@example.com",
                to_address="demo-agent@demo-project.local.mind-swarm.ai",
                subject="Demo Request",
                body=request,
            )
            response = await coordinator.process_mail(mail)
            if response:
                logger.info(f"\nFinal Response: {response[:200]}...")
            else:
                logger.info("\nNo response generated")

            # Log some metrics
            if tracker:
                tracker.log_pipeline_metrics(
                    {
                        "request_number": i + 1,
                        "request_length": len(request),
                        "response_preview": response[:100]
                        if response
                        else "No response",
                    }
                )

        except Exception as e:
            logger.error(f"Error processing request: {e}")

        # Small delay between requests
        await asyncio.sleep(2)

    logger.info("\n" + "=" * 60)
    logger.info("Demo complete! Check MLflow UI at http://localhost:5000")
    logger.info("Look for experiments under 'MBrain_Demo/demo-agent/*'")
    logger.info("=" * 60)


if __name__ == "__main__":
    # Check if MLflow UI is running
    try:
        response = requests.get("http://localhost:5000", timeout=2)
        logger.info("MLflow UI is running at http://localhost:5000")
    except Exception:
        logger.warning("MLflow UI not detected. Starting it now...")
        # Start MLflow UI in background
        mlflow_process = subprocess.Popen(
            ["mlflow", "ui", "--port", "5000"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        time.sleep(3)  # Give it time to start
        logger.info("MLflow UI started at http://localhost:5000")

    # Run the demo
    asyncio.run(demo_mbrain_with_mlflow())
