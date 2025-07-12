"""
Agent prompt and knowledge pack loading utilities.

This module contains functions for loading agent prompts, knowledge packs,
template variables, and building tool context for agents.
"""

import pathlib
from pathlib import Path
from typing import Any

from mind_swarm.agent import TemplateEngine
from mind_swarm.communication.mailbox import make_email_address
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


def prepare_template_vars(
    agent_info: Any,
    template_vars: dict[str, str] | None,
    agent_id: str | None,
    project_id: str | None,
) -> dict[str, Any]:
    """Prepare complete template variables for agent prompt.

    Args:
        agent_info: Agent configuration info
        template_vars: User-provided template variables
        agent_id: Agent identifier
        project_id: Project identifier

    Returns:
        Complete template variables dictionary
    """
    # Get model name from AI config
    model_name = None
    if agent_info.ai_config:
        model_name = agent_info.ai_config.get("model_name") or agent_info.ai_config.get(
            "model"
        )

    complete_vars = {
        "agent_id": agent_id or "unknown",
        "agent_type": agent_info.agent_type,
        "project_id": project_id or "unknown",
        "agent_email": (
            make_email_address(agent_id, project_id)
            if agent_id and project_id
            else "unknown@local.mind_swarm.ltngt.ai"
        ),
        "model_name": model_name,
    }

    # Add any provided template vars
    if template_vars:
        complete_vars.update(template_vars)
        # Special handling for user_email context
        if "user_email" in template_vars:
            complete_vars[
                "context_vars"
            ] = f"\\n## Context\\nUser email: {template_vars['user_email']}"

    # Ensure context_vars has a default
    if "context_vars" not in complete_vars:
        complete_vars["context_vars"] = ""

    return complete_vars


async def load_knowledge_packs(
    agent_info: Any,
    template_vars: dict[str, str] | None,
    agent_id: str | None,
) -> tuple[list[str], str | None, str | None]:
    """Load knowledge packs for the agent.

    Args:
        agent_info: Agent configuration info
        template_vars: Template variables that may contain pack IDs
        agent_id: Agent identifier for logging

    Returns:
        Tuple of (knowledge_packs, project_rules, task_rules)
    """
    knowledge_packs: list[str] = []
    project_rules = None
    task_rules = None

    if not template_vars:
        return knowledge_packs, project_rules, task_rules

    try:
        from mind_swarm.services.knowledge_pack_service import (
            get_knowledge_pack_service,
        )

        service = get_knowledge_pack_service()
    except Exception as e:
        logger.warning(f"Could not initialize knowledge pack service: {e}")
        return knowledge_packs, project_rules, task_rules

    # Add project path if available
    if "project_path" in template_vars:
        from pathlib import Path

        service.add_project_path(Path(template_vars["project_path"]))

    # Build list of knowledge pack IDs to load
    pack_ids = []

    # ========================================================================
    # CORE KNOWLEDGE PACKS - Always included for all agents
    # ========================================================================
    # Get packs from "fundamentals" or "core" categories
    core_results = service.browse_by_category("fundamentals", limit=20)
    if not core_results:
        # Try "core" category as fallback
        core_results = service.browse_by_category("core", limit=20)
    
    if core_results:
        core_pack_ids = [result.pack_id for result in core_results]
        logger.info(
            f"Loading {len(core_pack_ids)} core knowledge packs: {core_pack_ids}"
        )
        pack_ids.extend(core_pack_ids)
    else:
        logger.warning("No core/fundamental packs found, knowledge may be limited")

    # ========================================================================
    # AGENT TYPE SPECIFIC PACKS
    # ========================================================================
    # Check if agent_info has a default starter_pack
    if hasattr(agent_info, "starter_pack") and agent_info.starter_pack:
        pack_ids.append(agent_info.starter_pack)
        logger.info(f"Using agent type starter pack: {agent_info.starter_pack}")

    # ========================================================================
    # USER-SPECIFIED ADDITIONAL PACKS
    # ========================================================================
    # Add any additional packs specified in template_vars
    pack_ids_raw: Any = template_vars.get("knowledge_pack_ids", [])
    if isinstance(pack_ids_raw, str):
        additional_packs = [pack_ids_raw]
    else:
        additional_packs = pack_ids_raw

    # Add additional packs to the list
    pack_ids.extend(additional_packs)

    # ========================================================================
    # DEDUPLICATION AND LOADING
    # ========================================================================
    # Remove duplicates while preserving order
    seen = set()
    unique_pack_ids = []
    for x in pack_ids:
        if x not in seen:
            seen.add(x)
            unique_pack_ids.append(x)
    pack_ids = unique_pack_ids

    # Load each pack
    for i, pack_id in enumerate(pack_ids):
        try:
            pack = service.load_pack(pack_id)
            if pack:
                # Add category header for first core pack
                if i == 0:
                    header = "\n" + "#" * 80 + "\n# CORE KNOWLEDGE\n" + "#" * 80
                    knowledge_packs.append(header)

                knowledge_packs.append(pack.to_prompt_content())
                logger.info(f"Loaded knowledge pack '{pack_id}' for agent {agent_id}")
        except Exception as e:
            logger.warning(f"Failed to load knowledge pack '{pack_id}': {e}")

    # ========================================================================
    # TAG-BASED KNOWLEDGE PACKS
    # ========================================================================
    # Load packs by tags if specified
    pack_tags_raw: Any = template_vars.get("knowledge_tags", [])
    pack_tags: list[str] = (
        [pack_tags_raw] if isinstance(pack_tags_raw, str) else pack_tags_raw
    )
    if pack_tags:
        # Add section header for tagged packs
        header = "\n" + "#" * 80 + "\n# TAGGED KNOWLEDGE\n" + "#" * 80
        knowledge_packs.append(header)

        # Search for packs with matching tags
        for tag in pack_tags:
            search_results = service.search_knowledge(tag, limit=10)
            for result in search_results:
                pack = result.pack
                if pack and pack.to_prompt_content() not in knowledge_packs:
                    knowledge_packs.append(pack.to_prompt_content())
                    logger.info(f"Loaded tagged pack '{pack.id}' for agent {agent_id}")

    # ========================================================================
    # CAPABILITY-BASED KNOWLEDGE PACKS
    # ========================================================================
    # Load agent-type specific knowledge (unless disabled)
    if agent_info.agent_type and not template_vars.get("skip_agent_knowledge"):
        # Search for packs relevant to this agent type
        agent_results = service.search_knowledge(agent_info.agent_type, limit=10)
        
        # Also try browsing the "agents" category for agent-specific packs
        agent_category_results = service.browse_by_category("agents", limit=20)
        
        # Combine and deduplicate results
        all_agent_packs = []
        seen_ids = set()
        
        for result in agent_results + agent_category_results:
            if result.pack_id not in seen_ids:
                all_agent_packs.append(result.pack)
                seen_ids.add(result.pack_id)

        # Only add header if we have packs to include
        header_added = False
        for pack in all_agent_packs:
            if pack:
                pack_content = pack.to_prompt_content()
                if pack_content not in knowledge_packs:
                    # Add header before first pack
                    if not header_added:
                        header = (
                            "\n"
                            + "#" * 80
                            + "\n# AGENT TYPE SPECIFIC KNOWLEDGE\n"
                            + "#" * 80
                        )
                        knowledge_packs.append(header)
                        header_added = True

                    knowledge_packs.append(pack_content)
                    logger.info(
                        f"Loaded agent-specific pack '{pack.id}' for agent type '{agent_info.agent_type}'"
                    )

    # ========================================================================
    # PROJECT/TASK SPECIFIC RULES
    # ========================================================================
    # Extract project/task rules if provided
    project_rules = template_vars.get("project_rules")
    task_rules = template_vars.get("task_rules")

    return knowledge_packs, project_rules, task_rules


def build_tool_context(
    agent_info: Any,
    tool_registry: Any,
) -> tuple[list[dict[str, Any]], str, list[tuple[str, str]]]:
    """Build tool context for agent prompt.

    Args:
        agent_info: Agent configuration info
        tool_registry: Tool registry instance

    Returns:
        Tuple of (tools list, tool_instructions, tool_knowledge_pack_ids)
    """
    tools: list[dict[str, Any]] = []
    tool_instructions_parts: list[str] = []
    tool_knowledge_pack_ids: list[tuple[str, str]] = []

    if (
        not tool_registry
        or not hasattr(agent_info, "tool_sets")
        or not agent_info.tool_sets
    ):
        return tools, "", tool_knowledge_pack_ids

    all_tools = tool_registry.get_all_tools()
    logger.info(f"build_tool_context: Found {len(all_tools)} total tools in registry")
    logger.info(f"build_tool_context: Agent tool_sets: {agent_info.tool_sets}")

    # Debug: Show all tool names to see if communication tools exist
    logger.info(
        f"build_tool_context: All tool names in registry: {sorted(all_tools.keys())}"
    )

    # Debug: Check specifically for communication tools
    comm_tools = [name for name in all_tools.keys() if "mail" in name.lower()]
    logger.info(f"build_tool_context: Mail-related tools found: {comm_tools}")

    # Filter tools based on agent's tool_sets and deny_tags
    matched_tools = 0
    for tool_name, tool in all_tools.items():
        # Extract the tool's directory from its source path
        source_path = tool.get("_source_path", "")
        logger.info(
            f"build_tool_context: Tool {tool_name} has source_path: '{source_path}'"
        )
        if source_path:
            # Get the parent directory name
            tool_dir = pathlib.Path(source_path).parent.name
            logger.debug(
                f"Tool {tool_name} in directory: '{tool_dir}' (looking for: {agent_info.tool_sets})"
            )

            # Check if the tool's directory matches any of the agent's tool_sets
            if tool_dir in agent_info.tool_sets:
                # Check if tool has any denied tags
                if agent_info.deny_tags:
                    tool_tags = tool.get("tags", [])
                    if set(tool_tags) & set(agent_info.deny_tags):
                        logger.info(
                            f"Skipping tool {tool_name} - has denied tag(s). "
                            f"Tool tags: {tool_tags}, Deny tags: {agent_info.deny_tags}"
                        )
                        continue

                matched_tools += 1
                logger.debug(f"Including tool {tool_name} from directory {tool_dir}")
                # Extract tool parameters
                parameters = {}
                schema = tool.get("parameters_schema", {})
                if isinstance(schema, dict) and "properties" in schema:
                    required = schema.get("required", [])
                    for param_name, param_info in schema["properties"].items():
                        parameters[param_name] = {
                            "description": param_info.get("description", ""),
                            "type": param_info.get("type", "string"),
                            "required": param_name in required,
                            "default": param_info.get("default"),
                        }

                tools.append(
                    {
                        "name": tool.get("name", "unknown"),
                        "description": tool.get("description", ""),
                        "parameters": parameters,
                        "category": None,
                        "tags": tool.get("tags", []),
                    }
                )
                logger.debug(
                    f"build_tool_context: Added tool {tool_name} to tools list"
                )

                # NEW: Collect knowledge pack IDs for tools
                knowledge_pack_id = tool.get("knowledge_pack")
                if knowledge_pack_id:
                    tool_knowledge_pack_ids.append((knowledge_pack_id, tool_name))
                    logger.debug(
                        f"Added knowledge pack '{knowledge_pack_id}' for tool {tool_name}"
                    )
                elif "ai_prompt" in tool:
                    # Backward compatibility: still support ai_prompt
                    tool_instructions_parts.append(
                        f"### {tool_name}\n{tool['ai_prompt']}"
                    )
                    logger.debug(
                        f"Tool {tool_name} using legacy ai_prompt (consider migrating to knowledge pack)"
                    )
            else:
                logger.debug(
                    f"Skipping tool {tool_name} - directory '{tool_dir}' not in tool_sets {agent_info.tool_sets}"
                )
        else:
            logger.info(
                f"build_tool_context: ❌ NO PATH - Skipping tool {tool_name} - no source_path"
            )

    logger.info(
        f"build_tool_context: Final result - matched {matched_tools} tools out of {len(all_tools)} total tools"
    )

    # Generate tool_instructions
    tool_instructions = (
        "\n\n".join(tool_instructions_parts) if tool_instructions_parts else ""
    )

    logger.info(
        f"Loaded {len(tools)} tools for agent with tool_sets: {agent_info.tool_sets}"
    )

    if tool_knowledge_pack_ids:
        logger.info(
            f"Found {len(tool_knowledge_pack_ids)} tool knowledge packs to load"
        )

    return tools, tool_instructions, tool_knowledge_pack_ids


async def load_agent_prompt(
    agent_info: Any,
    template_vars: dict[str, str] | None = None,
    agent_id: str | None = None,
    project_id: str | None = None,
    config: dict[str, Any] | None = None,
    tool_registry: Any = None,
) -> str:
    """Load agent prompt using the template system with core identity variables."""
    # Prepare template variables
    complete_vars = prepare_template_vars(
        agent_info, template_vars, agent_id, project_id
    )

    # Load knowledge packs
    knowledge_packs, project_rules, task_rules = await load_knowledge_packs(
        agent_info, template_vars, agent_id
    )

    # Don't add knowledge_packs yet - we'll add tool knowledge first
    complete_vars["project_rules"] = project_rules
    complete_vars["task_rules"] = task_rules

    # Check if agent has static_template defined
    if not hasattr(agent_info, "static_template") or not agent_info.static_template:
        # This shouldn't happen in normal operation
        logger.warning(
            f"Agent type {agent_info.agent_type} has no static_template defined"
        )
        return ""

    # Create template engine with runtime template directories
    runtime_paths = config.get("runtime_paths", []) if config else []
    template_dirs = []
    for runtime_path in runtime_paths:
        # Convert string path to Path object
        runtime_path = (
            Path(runtime_path) if isinstance(runtime_path, str) else runtime_path
        )
        template_dir = runtime_path / "templates"
        if template_dir.exists():
            template_dirs.append(template_dir)

    if not template_dirs:
        raise RuntimeError(
            f"No template directories found in runtime paths: {runtime_paths}"
        )

    template_engine = TemplateEngine(template_dirs)

    # Add tool sets to context
    complete_vars["tool_sets"] = getattr(agent_info, "tool_sets", None)

    # Build tools array from tool_sets
    tools, tool_instructions, tool_knowledge_pack_ids = build_tool_context(
        agent_info, tool_registry
    )
    complete_vars["tools"] = tools
    complete_vars["tool_instructions"] = tool_instructions

    # Load tool knowledge packs
    if tool_knowledge_pack_ids:
        try:
            from mind_swarm.services.knowledge_pack_service import (
                get_knowledge_pack_service,
            )

            service = get_knowledge_pack_service()

            # Add section header for tool knowledge
            header = "\n" + "#" * 80 + "\n# TOOL KNOWLEDGE\n" + "#" * 80
            knowledge_packs.append(header)

            missing_packs = []
            for pack_info in tool_knowledge_pack_ids:
                pack_id, tool_name = pack_info

                try:
                    pack = service.load_pack(pack_id)
                    if pack:
                        knowledge_packs.append(pack.to_prompt_content())
                        logger.info(
                            f"Loaded tool knowledge pack '{pack_id}' for agent {agent_id}"
                        )
                    else:
                        missing_packs.append((pack_id, tool_name))
                except Exception as e:
                    logger.error(
                        f"❌ Failed to load tool knowledge pack '{pack_id}' for tool '{tool_name}': {e}"
                    )

            # Report all missing packs at once
            if missing_packs:
                logger.error(
                    f"❌ Missing knowledge packs for {len(missing_packs)} tools:"
                )
                for pack_id, tool_name in missing_packs:
                    logger.error(
                        f"   - Tool '{tool_name}' references non-existent pack '{pack_id}'"
                    )
                logger.error(
                    "   Check tool YAML files and ensure knowledge_pack references are correct"
                )
        except Exception as e:
            logger.warning(f"Could not load tool knowledge packs: {e}")

    # Update template vars with all knowledge
    complete_vars["knowledge_packs"] = knowledge_packs

    # Render the static template
    try:
        # Don't add "static/" prefix if template already starts with it
        template_name = agent_info.static_template
        if not template_name.startswith("static/"):
            template_name = f"static/{template_name}"

        prompt = template_engine.render_static_prompt(
            template_name=template_name,
            context=complete_vars,
        )
        return str(prompt)
    except Exception as e:
        logger.error(f"Failed to render template {agent_info.static_template}: {e}")
        raise RuntimeError(
            f"Failed to load agent template for {agent_info.agent_type}: {e}"
        ) from e
