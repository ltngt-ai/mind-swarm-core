"""Integration layer between DSPy and Mind-Swarm's existing systems."""

import logging
from pathlib import Path
from typing import Any

try:
    from ..agent.prompts.dynamic import TagBasedDynamicPromptProvider
except ImportError:
    # For testing without full Mind-Swarm installation
    class TagBasedDynamicPromptProvider:  # type: ignore[no-redef]
        """Fallback base class for testing without Mind-Swarm installation."""

        def __init__(self, runtime_path: Path | None = None):
            self.runtime_path = runtime_path

        async def generate_dynamic_prompt(self, agent: Any) -> str | None:
            """Fallback method for testing."""
            return None


from .core.config import DSPyConfig
from .modules.prompt_engine import MindSwarmPromptEngine
from .utils.hot_reload import get_optimized_module

logger = logging.getLogger(__name__)


class DSPyEnhancedPromptProvider(TagBasedDynamicPromptProvider):
    """Enhanced prompt provider that uses DSPy optimization when available.

    This class extends the existing TagBasedDynamicPromptProvider to seamlessly
    integrate DSPy optimizations while maintaining backward compatibility.
    """

    def __init__(self, runtime_path: Path | None = None):
        """Initialize the enhanced prompt provider.

        Args:
            runtime_path: Path to runtime directory
        """
        super().__init__(runtime_path)

        self.dspy_config = DSPyConfig()
        self._prompt_engine: MindSwarmPromptEngine | None = None

        # Initialize prompt engine if enabled
        if self.dspy_config.agent_optimization_enabled:
            try:
                self._prompt_engine = MindSwarmPromptEngine()
                logger.info("DSPy prompt optimization enabled")
            except Exception as e:
                logger.warning(f"Failed to initialize DSPy prompt engine: {e}")

    async def generate_dynamic_prompt(self, agent: Any) -> str | None:
        """Generate a dynamic prompt for an agent.

        This method first attempts to use DSPy optimization if available,
        falling back to the traditional template-based approach.

        Args:
            agent: Agent instance

        Returns:
            Generated prompt or None
        """
        agent_type = getattr(agent.agent_registry_info, "agent_type", None)
        if not agent_type:
            return None

        # Try DSPy optimization first
        if self.dspy_config.agent_optimization_enabled:
            dspy_prompt = self._try_dspy_optimization(agent, agent_type)
            if dspy_prompt:
                logger.debug(f"Using DSPy-optimized prompt for {agent_type}")
                return dspy_prompt

        # Fall back to traditional template approach
        logger.debug(f"Using template-based prompt for {agent_type}")
        result = await super().generate_dynamic_prompt(agent)
        return result if isinstance(result, str) or result is None else str(result)

    def _try_dspy_optimization(self, agent: Any, agent_type: str) -> str | None:
        """Attempt to generate prompt using DSPy optimization.

        Args:
            agent: Agent instance
            agent_type: Type of agent

        Returns:
            Optimized prompt or None
        """
        try:
            # Check for hot-reloaded optimized module
            optimized_module = get_optimized_module(agent_type)
            if optimized_module:
                return self._use_optimized_module(agent, optimized_module)

            # Use prompt engine if available
            if self._prompt_engine:
                return self._use_prompt_engine(agent, agent_type)

        except Exception as e:
            logger.error(f"DSPy optimization failed for {agent_type}: {e}")

        return None

    def _use_optimized_module(self, agent: Any, module: Any) -> str | None:
        """Use an optimized DSPy module to generate prompt.

        Args:
            agent: Agent instance
            module: Optimized DSPy module

        Returns:
            Generated prompt or None
        """
        try:
            # Gather context
            context = self._build_dspy_context(agent)

            # Get task info if available
            task_description = getattr(
                agent, "current_task_description", "General operation"
            )

            # Use module to generate optimized prompt
            if hasattr(module, "get_optimized_prompt"):
                result = module.get_optimized_prompt(
                    task_description=task_description, context=context
                )
                return str(result) if result is not None else None
            elif hasattr(module, "generate_foreman_prompt"):
                # Project foreman specific
                result = module.generate_foreman_prompt(
                    project_context=context, task={"description": task_description}
                )
                return str(result) if result is not None else None

        except Exception as e:
            logger.error(f"Failed to use optimized module: {e}")

        return None

    def _use_prompt_engine(self, agent: Any, agent_type: str) -> str | None:
        """Use the prompt engine to generate prompt.

        Args:
            agent: Agent instance
            agent_type: Type of agent

        Returns:
            Generated prompt or None
        """
        try:
            # Get tags from agent
            tags = self._get_agent_tags(agent)

            # Build context
            context = self._build_dspy_context(agent)

            # Get task requirements
            task_requirements = getattr(
                agent, "current_task_requirements", "Operate according to your role"
            )

            # Generate prompt
            if self._prompt_engine is None:
                return None
            prompt_dict = self._prompt_engine.generate_prompt(
                agent_type=agent_type,
                tags=tags,
                context=context,
                task_requirements=task_requirements,
            )

            return prompt_dict.get("full_prompt")

        except Exception as e:
            logger.error(f"Failed to use prompt engine: {e}")

        return None

    def _build_dspy_context(self, agent: Any) -> dict[str, Any]:
        """Build context dictionary for DSPy modules.

        Args:
            agent: Agent instance

        Returns:
            Context dictionary
        """
        context = {}

        # Add agent info
        if hasattr(agent, "agent_id"):
            context["agent_id"] = agent.agent_id

        # Add project info
        if hasattr(agent, "project_id"):
            context["project_id"] = agent.project_id
        elif hasattr(agent, "project"):
            context["project_id"] = getattr(agent.project, "id", None)

        # Add task phase
        if hasattr(agent, "task_phase"):
            context["task_phase"] = agent.task_phase

        # Add team info
        if hasattr(agent, "council_members"):
            context["council_members"] = agent.council_members
        elif hasattr(agent, "team"):
            context["team"] = agent.team

        # Add recent activities
        if hasattr(agent, "recent_messages"):
            context["recent_activities"] = [
                {
                    "type": "message",
                    "from": msg.get("from"),
                    "subject": msg.get("subject"),
                }
                for msg in agent.recent_messages[-5:]  # Last 5 messages
            ]

        return context

    def _get_agent_tags(self, agent: Any) -> list[str]:
        """Get tags for an agent.

        Args:
            agent: Agent instance

        Returns:
            List of tags
        """
        tags: list[str] = []

        # Get from registry info
        if hasattr(agent, "agent_registry_info"):
            tags.extend(getattr(agent.agent_registry_info, "tags", []))

        # Get from agent directly
        if hasattr(agent, "tags"):
            tags.extend(agent.tags)

        # Add derived tags
        if hasattr(agent, "is_council_member") and agent.is_council_member:
            tags.append("council")

        if hasattr(agent, "user_facing") and agent.user_facing:
            tags.append("user_facing")

        # Deduplicate
        return list(set(tags))

    def invalidate_dspy_cache(self, agent_type: str | None = None) -> None:
        """Invalidate DSPy optimization cache.

        Args:
            agent_type: Specific agent type to invalidate, or None for all
        """
        # This would trigger re-optimization or cache clearing
        logger.info(f"Invalidating DSPy cache for: {agent_type or 'all agents'}")

        # In a full implementation, this would:
        # 1. Remove cached optimizations
        # 2. Trigger re-optimization if configured
        # 3. Notify hot-reload system


def setup_dspy_integration() -> None:
    """Set up DSPy integration with Mind-Swarm.

    This function should be called during Mind-Swarm initialization
    to enable DSPy optimizations.
    """
    import traceback

    logger.info("setup_dspy_integration called from:")
    logger.info("".join(traceback.format_stack()))

    from .utils.hot_reload import get_hot_reload_manager

    try:
        # Configure DSPy
        config = DSPyConfig()
        if config.agent_optimization_enabled:
            # Don't configure globally - let each agent configure with its own model
            # Previously: adapter = OpenRouterAdapter(config); adapter.configure()
            logger.info(
                "DSPy integration initialized (global configuration skipped, agents will configure individually)"
            )

            # Start hot-reload if enabled
            if config.enable_hot_reload:
                get_hot_reload_manager()  # Initialize the manager
                logger.info("DSPy hot-reload manager started")

    except Exception as e:
        logger.error(f"Failed to initialize DSPy integration: {e}")
        logger.info("Continuing without DSPy optimization")


def shutdown_dspy_integration() -> None:
    """Shut down DSPy integration.

    This function should be called during Mind-Swarm shutdown.
    """
    from .utils.hot_reload import get_hot_reload_manager

    manager = get_hot_reload_manager()
    if manager is not None:
        manager.stop()
        logger.info("DSPy integration shut down")
