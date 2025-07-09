"""
Module: mindswarm/agents/registry.py
Purpose: AI agent implementation for specialized task handling

This module implements an AI agent that processes user messages
and executes specialized tasks. It integrates with the tool system
and manages conversation context.

Key Components:
- Agent: Represents a specialized AI agent with specific capabilities
- AgentRegistry: Manages available agents and their configurations

Usage:
    agent = Agent()
    result = agent.shortcut()

Dependencies:
- dataclasses
- yaml

Related:
- See docs/archive/refactor_tracking/REFACTOR_CODE_MAP_SUMMARY.md

"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypedDict

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class AIConfig(TypedDict, total=False):
    """AI model configuration."""

    model: str  # AI model to use (e.g., 'google/gemini-2.0-flash-001')
    temperature: float  # Model temperature for response variability (0-2)
    max_tokens: int  # Maximum tokens in response


class ContextManagementParameters(TypedDict, total=False):
    """Parameters for context management strategies."""

    max_entries: int  # For 'entries' strategy
    max_tokens: int  # For 'tokens' strategy
    threshold: float  # For 'adaptive' strategy


class ContextManagement(TypedDict):
    """Context management configuration."""

    strategy: str  # 'entries', 'tokens', or 'adaptive'
    parameters: ContextManagementParameters


@dataclass
class AgentTypeInfo:
    """Information about an agent type template and its configuration"""

    agent_type: str  # Agent type identifier (ui, planner, coder, etc.)
    description: str  # User-facing description of what this agent does

    # UI/Display - TODO: Remove these from backend, should be in frontend only
    color: str = "#888888"  # UI color for agent identification - DEPRECATED
    icon: str = "🤖"  # Icon for UI display - DEPRECATED

    # Capabilities
    tool_sets: list[str] | None = None  # Tool sets from /tools directory
    tags: list[
        str
    ] | None = None  # Tags for categorizing agents (e.g., 'project_council')
    deny_tags: list[str] = field(
        default_factory=list
    )  # Tags to deny from tools (e.g., 'destructive', 'dangerous')

    # AI Configuration
    ai_config: AIConfig | None = None  # AI model configuration
    use_dspy_loop: bool = False  # Whether to use DSPy AI loop instead of standard
    use_mbrain: bool = False  # Whether to use M-Brain architecture
    mbrain_config: dict[str, Any] | None = None  # M-Brain configuration

    # Templates
    static_template: str | None = (
        None  # Path to static template (e.g., "agent_types/ui.j2")
    )
    dynamic_template: str | None = None  # Path to dynamic template for runtime changes
    dynamic_prompt_tags: list[
        str
    ] | None = None  # Tags for selecting dynamic prompt templates

    # Knowledge
    starter_pack: str | None = None  # Default starter pack for this agent type

    # Context Management
    context_management: ContextManagement | None = (
        None  # Context management configuration
    )

    # Metadata
    metadata: dict[
        str, Any
    ] | None = None  # Additional metadata (version, author, etc.)

    # Runtime Enhancement
    enhancement: str | None = (
        None  # Path to enhancement class (e.g., "agent_enhancements.ui.UiEnhancement")
    )


class AgentRegistry:
    """Manages available agent types and their configurations"""

    def __init__(self, runtime_paths: list[Path]):
        self.runtime_paths = runtime_paths
        self._agent_types: dict[str, AgentTypeInfo] = {}
        self._load_default_agent_types()

    def _load_default_agent_types(self) -> None:
        """Load agent types from runtime repositories."""
        try:
            from mind_swarm.runtime.loader import RuntimeLoader

            runtime_loader = RuntimeLoader(self.runtime_paths)
            loaded_agent_types = runtime_loader.load_agent_types()

            if loaded_agent_types:
                logger.info(
                    f"Loaded {len(loaded_agent_types)} agent types from runtime"
                )

                # Convert loaded components to AgentInfo objects
                agents = {}
                for agent_type_id, component in loaded_agent_types.items():
                    agent_data = component.data

                    # Create AgentTypeInfo object
                    agent_info = AgentTypeInfo(
                        agent_type=agent_data.get("agent_type", agent_type_id),
                        description=agent_data.get("description", ""),
                        color=agent_data.get("color", "#888888"),
                        icon=agent_data.get("icon", "🤖"),
                        tool_sets=agent_data.get("tool_sets"),
                        tags=agent_data.get("tags"),
                        deny_tags=agent_data.get("deny_tags", []),
                        ai_config=agent_data.get("ai_config"),
                        use_dspy_loop=agent_data.get("use_dspy_loop", False),
                        use_mbrain=agent_data.get("use_mbrain", False),
                        mbrain_config=agent_data.get("mbrain_config"),
                        static_template=agent_data.get("static_template"),
                        dynamic_template=agent_data.get("dynamic_template"),
                        dynamic_prompt_tags=agent_data.get("dynamic_prompt_tags"),
                        starter_pack=agent_data.get("starter_pack"),
                        context_management=agent_data.get("context_management"),
                        metadata=agent_data.get("metadata"),
                        enhancement=agent_data.get("enhancement"),
                    )
                    # Store by agent_type, not by generated agent_id
                    agents[agent_type_id] = agent_info

                self._agent_types = agents
            else:
                logger.warning("No agent types found in runtime repositories")
                self._agent_types = {}

        except Exception as e:
            logger.error(f"Failed to load agent types from runtime: {e}")
            raise RuntimeError(
                f"Failed to load agent types from runtime paths: {self.runtime_paths}. "
                "Ensure the runtime repository is properly configured with agent_types directory."
            ) from e

        # No need for name mapping anymore - we use agent_type as the key

    def get_agent_type(self, agent_type: str) -> AgentTypeInfo | None:
        """Get agent type by type identifier"""
        return self._agent_types.get(agent_type)

    def list_agent_types(self) -> list[AgentTypeInfo]:
        """List all available agent types"""
        return list(self._agent_types.values())
