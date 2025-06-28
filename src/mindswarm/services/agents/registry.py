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

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class AgentInfo:
    """Information about an agent type and its configuration"""

    agent_id: str  # Single letter ID (P, T, C, etc.)
    name: str  # Full name (Pat the Planner)
    agent_type: str  # Agent type identifier (planner, tester, coder)
    description: str  # User-facing description
    prompt_file: str  # Filename in prompts directory
    color: str  # UI color for agent identification
    icon: str = "🤖"  # Icon for UI display
    tool_sets: Optional[list[str]] = None  # Tool sets from tool_sets.yaml
    allow_tools: Optional[list[str]] = None  # Explicitly allowed tool names
    deny_tools: Optional[list[str]] = None  # Explicitly denied tool names
    ai_config: Optional[
        dict[str, Any]
    ] = None  # AI model configuration (model, temperature, etc.)
    static_template: Optional[
        str
    ] = None  # Path to static template (e.g., "agents/task_manager.j2")
    dynamic_template: Optional[
        str
    ] = None  # Path to dynamic template (e.g., "dynamic/task_manager.j2")
    shared_components: Optional[
        list[str]
    ] = None  # List of shared components to include
    context_management: Optional[
        dict[str, Any]
    ] = None  # Context management configuration

    @property
    def shortcut(self) -> str:
        """Returns the keyboard shortcut for this agent"""
        return f"[{self.agent_id}]"


class AgentRegistry:
    """Manages available agents and their configurations"""

    def __init__(self, prompts_dir: Path):
        self.prompts_dir = prompts_dir
        self._agents: dict[str, AgentInfo] = {}
        self._agent_name_to_id_map: dict[
            str, str
        ] = {}  # Maps various names/aliases to agent IDs
        self._load_default_agents()

    def _load_default_agents(self):
        """Load the default agent configurations, overridable from config."""
        # DISABLED: Prompt watcher is broken and caches stale data
        # See GitHub issue for hot-reload functionality
        # Try to use the prompt watcher if available for hot-reloading
        watcher = None
        # try:
        #     from mindswarm.services.agents.prompt_watcher import get_prompt_watcher
        #     watcher = get_prompt_watcher()
        #     logger.info("AgentRegistry using hot-reload watcher")
        # except Exception as e:
        #     logger.debug(f"AgentRegistry not using watcher: {e}")

        # Try to get config from watcher first
        data = None
        # if watcher:
        #     config = watcher.get_agent_config()
        #     if config:
        #         data = config
        #         logger.debug("Loaded agent config from watcher")

        # Always use direct file read until hot-reload is fixed
        if data is None:
            # Load from individual agent YAML files
            import pathlib

            import yaml

            from mindswarm.utils.path import PathManager

            # Create temp path manager just to get app path
            temp_path_manager = PathManager("temp")
            # __file__ is registry.py in src/mindswarm/services/agents/registry.py
            # Go up to project root: agents -> services -> mindswarm -> src -> project root
            temp_path_manager._app_path = pathlib.Path(
                __file__
            ).parent.parent.parent.parent.parent.resolve()
            temp_path_manager._initialized = True

            # Use the prompts_dir passed to the constructor
            agents_dir = self.prompts_dir
            if not agents_dir or not agents_dir.exists():
                logger.warning(
                    f"Agent configuration directory not found at {agents_dir}"
                )
                # Return empty agents instead of raising error
                data = {"agents": {}}
                self._agents = {}
                self._build_name_mapping()
                return

            # Load each agent YAML file
            data = {"agents": {}}
            for yaml_file in agents_dir.glob("*.yaml"):
                # Skip shared components and any other non-agent files
                if yaml_file.name == "agents.yaml" or yaml_file.stem == "README":
                    continue

                try:
                    with open(yaml_file, encoding="utf-8") as f:
                        agent_data = yaml.safe_load(f)

                    # Extract agent type as the ID
                    agent_type = agent_data.get("agent_type", "")
                    if not agent_type:
                        logger.warning(f"Skipping {yaml_file}: missing agent_type")
                        continue

                    agent_id = agent_type.upper()

                    # Create agent config in the format expected by the rest of the code
                    agent_config = {
                        "agent_type": agent_type,
                        "name": agent_data.get(
                            "display_name", agent_type.replace("_", " ").title()
                        ),
                        "description": agent_data.get("description", ""),
                        "prompt_file": yaml_file.name,  # Reference the YAML file itself
                        "static_template": agent_data.get(
                            "static_template"
                        ),  # New: static template reference
                        "dynamic_template": agent_data.get(
                            "dynamic_template"
                        ),  # New: dynamic template reference
                        "color": agent_data.get("color", "#888888"),
                        "icon": agent_data.get("icon", "🤖"),
                        "tool_sets": agent_data.get("tool_sets", []),
                        "allow_tools": agent_data.get("allow_tools"),
                        "deny_tools": agent_data.get("deny_tools"),
                        "ai_config": agent_data.get("ai_config"),
                        "shared_components": agent_data.get(
                            "shared_components", []
                        ),  # Also load shared components
                        "context_management": agent_data.get(
                            "context_management"
                        ),  # Load context management config
                    }
                    data["agents"][agent_id] = agent_config

                except Exception as e:
                    logger.error(f"Failed to load agent config from {yaml_file}: {e}")

        # Process the loaded data
        agents = {}
        for agent_id, agent_cfg in data.get("agents", {}).items():
            agent_info = AgentInfo(
                agent_id=agent_id,
                name=agent_cfg.get("name", agent_cfg["agent_type"].title()),
                agent_type=agent_cfg["agent_type"],
                description=agent_cfg["description"],
                prompt_file=agent_cfg["prompt_file"],
                color=agent_cfg.get("color", "#888888"),
                icon=agent_cfg.get("icon", "🤖"),
                tool_sets=agent_cfg.get("tool_sets"),
                allow_tools=agent_cfg.get("allow_tools"),
                deny_tools=agent_cfg.get("deny_tools"),
                ai_config=agent_cfg.get("ai_config"),
                static_template=agent_cfg.get("static_template"),
                dynamic_template=agent_cfg.get("dynamic_template"),
                shared_components=agent_cfg.get("shared_components", []),
                context_management=agent_cfg.get("context_management"),
            )
            agents[agent_id] = agent_info
        self._agents = agents
        # Build name to ID mapping after loading agents
        self._build_name_mapping()

    def get_agent(self, agent_id: str) -> Optional[AgentInfo]:
        """Get agent by ID"""
        return self._agents.get(agent_id.upper())

    def list_agents(self) -> list[AgentInfo]:
        """List all available agents"""
        return list(self._agents.values())

    def _build_name_mapping(self):
        """Build mapping from various agent names/aliases to agent IDs"""
        self._agent_name_to_id_map.clear()

        for agent_id, agent in self._agents.items():
            # Map the agent ID itself (both upper and lower case)
            self._agent_name_to_id_map[agent_id.lower()] = agent_id.lower()
            self._agent_name_to_id_map[agent_id.upper()] = agent_id.lower()

            # Map the full agent name
            full_name_lower = agent.name.lower()
            self._agent_name_to_id_map[full_name_lower] = agent_id.lower()

            # Map just the first name (e.g., "patricia" from "Patricia the Planner")
            first_name = full_name_lower.split()[0]
            self._agent_name_to_id_map[first_name] = agent_id.lower()

            # Map the agent_type (e.g., "planner")
            if agent.agent_type:
                self._agent_name_to_id_map[agent.agent_type.lower()] = agent_id.lower()

            # Map common variations
            self._agent_name_to_id_map[f"agent {agent_id.lower()}"] = agent_id.lower()
            self._agent_name_to_id_map[f"agent {first_name}"] = agent_id.lower()

    def resolve_agent_name_to_id(self, name: str) -> str:
        """
        Resolve an agent name/alias to its canonical agent ID.

        Args:
            name: Agent name, alias, or ID

        Returns:
            Canonical agent ID (lowercase single letter)

        Raises:
            ValueError: If the agent name cannot be resolved
        """
        if not name:
            raise ValueError("Agent name cannot be empty")

        # Normalize the name
        name_lower = name.lower().strip()

        # Check if it's already in our mapping
        if name_lower in self._agent_name_to_id_map:
            return self._agent_name_to_id_map[name_lower]

        # Try without "the" (e.g., "debbie the debugger" -> "debbie debugger")
        name_without_the = name_lower.replace(" the ", " ")
        if name_without_the in self._agent_name_to_id_map:
            return self._agent_name_to_id_map[name_without_the]

        # Try just the first word
        first_word = name_lower.split()[0] if " " in name_lower else name_lower
        if first_word in self._agent_name_to_id_map:
            return self._agent_name_to_id_map[first_word]

        # If no match found, raise an error
        available_agents = ", ".join(sorted(set(self._agent_name_to_id_map.values())))
        raise ValueError(
            f"Unknown agent: '{name}'. Available agents: {available_agents}"
        )

    def get_canonical_to_id_map(self) -> dict[str, str]:
        """
        Get a mapping from canonical agent names to agent IDs.
        This is useful for compatibility with mailbox system.

        Returns:
            Dict mapping canonical names (e.g., 'alice', 'patricia') to agent IDs ('a', 'p')
        """
        canonical_map = {}
        for agent_id, agent in self._agents.items():
            # Use the first name as the canonical name
            first_name = agent.name.lower().split()[0]
            canonical_map[first_name] = agent_id.lower()
        return canonical_map
