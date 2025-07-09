"""M-Brain agent implementation.

An agent that uses multiple specialized brains (AILoops) working
symbiotically to process requests.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from mind_swarm.agent.agent import Agent, ProcessMessageResult
from mind_swarm.agent.ai_execution.ai_loop import AILoop
from mind_swarm.agent.config import AgentConfig
from mind_swarm.agent.memory.agent_context import AgentContext
from mind_swarm.agent.registry import AgentTypeInfo
from mind_swarm.communication.mailbox import Mail
from mind_swarm.core.logging import get_logger

from .mbrain.brain_config import BrainRole, MBrainConfig
from .mbrain.brain_coordinator import BrainCoordinator

logger = get_logger(__name__)


class MBrainAgent(Agent):
    """An agent with multiple specialized brains.

    This extends the base Agent class to support multiple AILoops,
    each representing a specialized brain with a specific role.
    """

    def __init__(
        self,
        config: AgentConfig,
        context: AgentContext,
        mbrain_config: MBrainConfig,
        brain_ai_loops: dict[BrainRole, AILoop],
        agent_registry_info: AgentTypeInfo | None = None,
        runtime_paths: list[Path] | None = None,
    ):
        """Initialize an M-Brain agent.

        Args:
            config: Agent configuration
            context: Agent context for storing conversation history
            mbrain_config: M-Brain configuration
            brain_ai_loops: Dictionary mapping brain roles to their AILoop instances
            agent_registry_info: Optional agent info from AgentRegistry
            runtime_paths: Runtime paths for template loading
        """
        # Use the doer brain as the primary AI loop for compatibility
        primary_ai_loop = brain_ai_loops.get(
            BrainRole.DOER,
            next(iter(brain_ai_loops.values())),  # Fallback to first brain
        )

        # Initialize base agent with primary AI loop
        super().__init__(
            config=config,
            context=context,
            ai_loop=primary_ai_loop,
            agent_registry_info=agent_registry_info,
            runtime_paths=runtime_paths,
        )

        # Replace narrative logger with M-Brain version
        from mind_swarm.agent.mbrain.mbrain_narrative_logger import (
            MBrainNarrativeLogger,
        )

        self._narrative_logger = MBrainNarrativeLogger(agent=self)

        # Store M-brain specific attributes
        self.mbrain_config = mbrain_config
        self.brain_ai_loops = brain_ai_loops

        # Create brain coordinator
        self.brain_coordinator = BrainCoordinator(
            config=mbrain_config,
            agent_context=context,
        )

        # Add narrative logger to coordinator's context
        context._context["narrative_logger"] = self._narrative_logger

        # Register all brains with coordinator
        for role, ai_loop in brain_ai_loops.items():
            self.brain_coordinator.register_brain(role, ai_loop)

            # Update each brain's agent context to include narrative logger
            if hasattr(ai_loop, "agent_context"):
                ai_loop.agent_context["narrative_logger"] = self._narrative_logger
                ai_loop.agent_context["brain_role"] = role.value
                # Pass the agent reference so brains can access filtered tools
                ai_loop.agent_context["agent"] = self

        logger.info(
            f"Created M-Brain agent {self.agent_id} with {len(brain_ai_loops)} brains: "
            f"{', '.join(role.value for role in brain_ai_loops.keys())}"
        )

    async def process_mail(self, mail: Mail) -> str | None:
        """Process incoming mail using brain coordinator.

        This method orchestrates the multiple brains to handle the mail.

        Args:
            mail: The incoming mail message

        Returns:
            Response string or None
        """
        # Log the mail reception
        if self._narrative_logger:
            self._narrative_logger.log_mail_received(
                agent_id=self.agent_id,
                from_entity=mail.from_address,
                subject=mail.subject,
                content=mail.body,
            )

        # Use brain coordinator to process
        response = await self.brain_coordinator.process_mail(mail)

        # Log the response
        if response and self._narrative_logger:
            self._narrative_logger.log_agent_monologue(
                self.agent_id, f"Responded to {mail.from_address}: {response[:100]}..."
            )

        return response

    async def process_message(
        self,
        message: str,
        on_stream_chunk: Callable[[str], Any] | None = None,
        **kwargs: Any,
    ) -> ProcessMessageResult:
        """Process a message through the brain coordinator.

        This overrides the base method to use the brain coordinator
        instead of a single AI loop.

        Args:
            message: The message to process
            on_stream_chunk: Optional callback for streaming chunks
            **kwargs: Additional parameters

        Returns:
            The AI response
        """
        logger.debug(
            f"M-Brain agent {self.agent_id} process_message called with: {message[:100]}..."
        )

        # Ensure prompts are initialized for all brains
        if not self._prompt_initialized:
            await self.initialize_prompt()
            # Also initialize prompts for other brains
            for role, _ in self.brain_ai_loops.items():
                if role != BrainRole.DOER:  # Doer was initialized by parent
                    # TODO: Initialize brain-specific prompts
                    pass

        # Create a synthetic mail message for the coordinator
        synthetic_mail = Mail(
            from_address="user@external.local.mind_swarm.ai",
            to_address=f"{self.agent_id}@{self.context.project_id}.local.mind_swarm.ai",
            subject="Direct message",
            body=message,
        )

        try:
            # Process through brain coordinator
            response = await self.brain_coordinator.process_mail(synthetic_mail)

            # Build result
            result: ProcessMessageResult = {
                "response": response or "No response generated",
                "finish_reason": "stop",
                "agent_state": "WAIT_FOR_MAIL",
            }

            # Add usage stats if available
            # TODO: Aggregate usage from all brains

            return result

        except Exception as e:
            logger.error(f"Error in M-Brain processing: {e}", exc_info=True)
            return {
                "response": "",
                "error": str(e),
                "finish_reason": "error",
            }

    def get_brain_states(self) -> dict[str, Any]:
        """Get current state of all brains for debugging."""
        return self.brain_coordinator.get_brain_states()

    async def wake_brains(self) -> None:
        """Wake all brains according to priority."""
        await self.brain_coordinator._wake_brains_by_priority()

    async def sleep_brains(self) -> None:
        """Put all brains to sleep."""
        await self.brain_coordinator._sleep_all_brains()
