"""
Agent tools loading and hot reload management.

This module contains functions for loading runtime tools, managing hot reload,
and handling component changes for tools and agent types.
"""

import pathlib
from typing import TYPE_CHECKING, Any

from mind_swarm.agent.registry import AgentRegistry
from mind_swarm.core.logging import get_logger

if TYPE_CHECKING:
    from mind_swarm.runtime.hot_reload import ComponentChange

logger = get_logger(__name__)


def create_component_change_handler(
    tool_registry: Any,
    agent_registry: AgentRegistry,
    template_registry: Any,
    runtime_loader: Any,
    runtime_paths: list[pathlib.Path],
) -> Any:
    """Create handler for hot reload component changes.

    Args:
        tool_registry: Tool registry instance
        agent_registry: Agent registry instance
        template_registry: Template registry instance
        runtime_loader: Runtime loader instance
        runtime_paths: List of runtime paths

    Returns:
        Callback function for handling component changes
    """
    from mind_swarm.runtime.hot_reload import ComponentChange

    def on_component_change(change: ComponentChange) -> None:
        """Handle component changes by updating registries."""
        if change.component_type == "tool":
            handle_tool_change(change, tool_registry, runtime_loader)
        elif change.component_type == "agent":
            handle_agent_type_change(
                change, agent_registry, template_registry, runtime_paths
            )
        elif change.component_type == "template":
            handle_template_change(change, template_registry)
        elif change.component_type == "knowledge":
            handle_knowledge_pack_change(change, runtime_loader)

    return on_component_change


def handle_tool_change(
    change: "ComponentChange",
    tool_registry: Any,
    runtime_loader: Any,
) -> None:
    """Handle tool component changes.

    Args:
        change: Component change event
        tool_registry: Tool registry instance
        runtime_loader: Runtime loader instance
    """
    from mind_swarm.runtime.hot_reload import ChangeType

    tool_name = change.component_id

    if change.change_type == ChangeType.DELETED:
        # Remove tool from registry
        logger.info(f"Tool deleted: {tool_name} (registry update pending)")
    else:
        # Reload the specific tool
        logger.info(f"Reloading tool: {tool_name}")

        # Get fresh tool data
        if runtime_loader:
            all_tools = runtime_loader.load_tools()
            if tool_name in all_tools:
                try:
                    # Re-register the tool (will overwrite existing)
                    tool_registry.register_tool(all_tools[tool_name])
                    logger.info(f"Tool {tool_name} reloaded in registry")
                except Exception as e:
                    logger.error(f"Failed to reload tool {tool_name}: {e}")
            else:
                logger.warning(f"Tool {tool_name} not found after reload")


def handle_agent_type_change(
    change: "ComponentChange",
    agent_registry: AgentRegistry,
    template_registry: Any,
    runtime_paths: list[pathlib.Path],
) -> None:
    """Handle agent type component changes.

    Args:
        change: Component change event
        agent_registry: Agent registry instance
        template_registry: Template registry instance
        runtime_paths: List of runtime paths
    """
    from mind_swarm.agent.template_registry import AgentTemplateRegistry
    from mind_swarm.runtime.hot_reload import ChangeType

    agent_type = change.component_id
    logger.info(f"Detected agent type change: {agent_type}")

    if change.change_type == ChangeType.DELETED:
        logger.info(f"Agent type deleted: {agent_type}")
        # Note: AgentRegistry doesn't support removal yet
    else:
        # Reload agent types
        logger.info(f"Reloading agent type: {agent_type}")
        try:
            # Re-initialize the agent registry to pick up changes
            new_agent_registry = AgentRegistry(runtime_paths)
            # Update the reference
            agent_registry._agent_types = new_agent_registry._agent_types
            logger.info(
                f"Agent registry reloaded with {len(agent_registry._agent_types)} types"
            )

            # Also reload template registry
            new_template_registry = AgentTemplateRegistry(agent_registry)
            # Update the agent registry reference
            template_registry.agent_registry = new_template_registry.agent_registry
            logger.info(f"Template registry reloaded for agent type: {agent_type}")
        except Exception as e:
            logger.error(f"Failed to reload agent type {agent_type}: {e}")


def load_runtime_tools(
    config: dict[str, Any],
    tool_registry: Any,
) -> Any:
    """Load tools from the runtime system into the tool registry.

    Args:
        config: Configuration dictionary
        tool_registry: Tool registry instance

    Returns:
        Runtime loader instance or None
    """
    try:
        # Get runtime paths from config
        runtime_paths: list[pathlib.Path] = config.get("runtime_paths", [])

        if not runtime_paths:
            logger.warning("No runtime paths configured for tool loading")
            return None

        # Create runtime loader
        from mind_swarm.runtime.loader import RuntimeLoader

        runtime_loader = RuntimeLoader(runtime_paths)

        # Load and register tools
        loaded_tools = runtime_loader.load_tools()

        # Debug: Show what was actually loaded
        logger.info(f"Successfully loaded tools: {sorted(loaded_tools.keys())}")

        # Debug: Check for communication tools
        comm_tools = {
            k: v
            for k, v in loaded_tools.items()
            if "mail" in k.lower() or "check" in k.lower()
        }
        if comm_tools:
            logger.info(
                f"Communication tools successfully loaded: {list(comm_tools.keys())}"
            )
        else:
            logger.error("NO communication tools were successfully loaded!")
            logger.error(
                "send_mail and check_mail failed to load - agent won't be able to communicate!"
            )

        register_tools(loaded_tools, tool_registry)

        logger.info(f"Loaded {len(loaded_tools)} tools from runtime system")

        return runtime_loader

    except Exception as e:
        logger.error(f"Failed to load runtime tools: {e}")
        return None


def register_tools(loaded_tools: dict[str, dict], tool_registry: Any) -> None:
    """Register loaded tools in the tool registry.

    Args:
        loaded_tools: Dictionary of tool name to tool data
        tool_registry: Tool registry instance
    """
    for tool_name, tool_dict in loaded_tools.items():
        try:
            # Tool dict already contains all needed data (YAML + execute_async)
            tool_registry.register_tool(tool_dict)
            logger.debug(f"Registered runtime tool: {tool_name}")
        except Exception as e:
            logger.warning(f"Failed to register runtime tool {tool_name}: {e}")


def handle_template_change(
    change: "ComponentChange",
    template_registry: Any,
) -> None:
    """Handle template component changes.

    Args:
        change: Component change event
        template_registry: Template registry instance
    """
    from mind_swarm.runtime.hot_reload import ChangeType

    template_path = change.component_id
    logger.info(f"Detected template change: {template_path}")

    if change.change_type == ChangeType.DELETED:
        logger.info(f"Template deleted: {template_path}")
        # Clear from template cache if exists
        if hasattr(template_registry, "_template_cache"):
            template_registry._template_cache.pop(template_path, None)
    else:
        # Clear template from cache to force reload
        if hasattr(template_registry, "_template_cache"):
            template_registry._template_cache.pop(template_path, None)
            logger.info(f"Cleared template cache for: {template_path}")


def handle_knowledge_pack_change(
    change: "ComponentChange",
    runtime_loader: Any,
) -> None:
    """Handle knowledge pack component changes.

    Args:
        change: Component change event
        runtime_loader: Runtime loader instance
    """
    from mind_swarm.runtime.hot_reload import ChangeType

    knowledge_pack_id = change.component_id
    logger.info(f"Detected knowledge pack change: {knowledge_pack_id}")

    if change.change_type == ChangeType.DELETED:
        logger.info(f"Knowledge pack deleted: {knowledge_pack_id}")
        # Remove from loaded components
        component_key = f"knowledge:{knowledge_pack_id}"
        if component_key in runtime_loader.loaded_components:
            del runtime_loader.loaded_components[component_key]
    else:
        # Reload knowledge packs
        component_key = f"knowledge:{knowledge_pack_id}"
        if component_key in runtime_loader.loaded_components:
            del runtime_loader.loaded_components[component_key]
        runtime_loader.load_knowledge()
        logger.info(f"Reloaded knowledge pack: {knowledge_pack_id}")


def enable_hot_reload(
    runtime_loader: Any,
    tool_registry: Any,
    agent_registry: AgentRegistry,
    template_registry: Any,
    runtime_paths: list[pathlib.Path],
) -> None:
    """Enable hot reload for runtime components.

    Args:
        runtime_loader: Runtime loader instance
        tool_registry: Tool registry instance
        agent_registry: Agent registry instance
        template_registry: Template registry instance
        runtime_paths: List of runtime paths
    """
    if not runtime_loader:
        return

    # Create component change handler for registry updates
    on_component_change = create_component_change_handler(
        tool_registry, agent_registry, template_registry, runtime_loader, runtime_paths
    )

    # Enable hot reload with our callback
    hot_reloader = runtime_loader.enable_hot_reload()
    hot_reloader.add_reload_callback(on_component_change)
    logger.info(
        "Hot reload enabled for runtime components (tools, agent types, templates, knowledge packs)"
    )
