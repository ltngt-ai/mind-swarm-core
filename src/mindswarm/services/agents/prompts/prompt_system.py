from pathlib import Path
from typing import TYPE_CHECKING, Any, Optional, cast

import yaml

from mindswarm.core.ai_models import supports_structured_output
from mindswarm.core.exceptions import MindSwarmError
from mindswarm.core.logging import get_logger
from mindswarm.utils.constants import SHARED_AGENTS_CONFIG_DIR

logger = get_logger(__name__)

__all__ = ["PromptSystem", "PromptConfiguration", "Prompt", "PromptNotFoundError"]


class PromptNotFoundError(MindSwarmError):
    """Raised when a prompt cannot be found."""

    pass


# Placeholder classes for testing purposes
class Prompt:
    """Represents a loaded prompt with lazy content loading."""

    def __init__(
        self, category: str, name: str, path: Path, metadata: dict | None = None
    ):
        self.category = category
        self.name = name
        self.path = path
        self._content: str | None = None
        self.metadata = metadata or {}
        self._loader: PromptLoader | None = None  # Will be set by PromptSystem

    @property
    def content(self) -> str:
        """Lazily loads and returns the prompt content."""
        if self._content is None and self._loader:
            self._content = self._loader.load_prompt_content(self.path)
        # In a real implementation, templating would happen here or in get_prompt_content
        return self._content or ""

    def set_loader(self, loader: "PromptLoader") -> None:
        """Sets the loader for lazy content loading."""
        self._loader = loader


class PromptConfiguration:
    """Manages the configuration for the prompt system."""

    def __init__(self, config_data: dict | None = None):
        self._config = config_data or {}

    def get_override_path(self, category: str, name: str) -> str | None:
        """Gets a direct override path from configuration."""
        key = f"{category}.{name}"
        result = self._config.get("prompt_settings", {}).get("overrides", {}).get(key)
        return cast(str | None, result) if result is not None else None

    def get_base_path(self, base_name: str) -> str | None:
        """Gets a base path override from configuration."""
        result = (
            self._config.get("prompt_settings", {}).get("base_paths", {}).get(base_name)
        )
        return cast(str | None, result) if result is not None else None

    def get_definition_path(self, category: str, name: str) -> str | None:
        """Gets a path for a defined prompt not following standard structure."""
        key = f"{category}.{name}"
        result = self._config.get("prompt_settings", {}).get("definitions", {}).get(key)
        return cast(str | None, result) if result is not None else None


class PromptLoader:
    """Handles the actual reading of prompt content from a file."""

    def __init__(self) -> None:
        """Initialize the prompt loader."""
        # Hot reload is now handled at the agent manager level
        self._watcher = None
        try:
            from mindswarm.services.agents.prompt_watcher import get_prompt_watcher

            self._watcher = get_prompt_watcher()
            logger.info("PromptLoader using hot-reload watcher")
        except Exception as e:
            logger.debug(f"PromptLoader not using watcher: {e}")

    def load_prompt_content(self, path: Path) -> str:
        """Load prompt content from file."""
        # Placeholder for legacy code
        try:
            return path.read_text()
        except Exception as e:
            logger.error(f"Failed to load prompt from {path}: {e}")
            return ""

    def resolve_prompt_path(
        self, category: str, name: str, config: PromptConfiguration
    ) -> Path | None:
        """Resolve the actual path to a prompt file."""
        # Legacy placeholder - in real implementation would check override paths etc
        return Path(f"{category}/{name}.prompt.md")


if TYPE_CHECKING:
    from mindswarm.tools.tool_registry import ToolRegistry


class PromptResolver:
    """Legacy placeholder for prompt resolution."""

    def __init__(self, config: PromptConfiguration) -> None:
        """Initialize with configuration."""
        self.config = config

    def resolve(self, category: str, name: str) -> Path | None:
        """Resolve a prompt path."""
        # Legacy placeholder
        return Path(f"{category}/{name}.prompt.md")


class PromptSystem:
    """The central service for accessing and managing prompts."""

    def __init__(
        self,
        prompt_config: PromptConfiguration,
        tool_registry: Optional["ToolRegistry"] = None,
    ):
        self._prompt_config = prompt_config
        self._resolver = PromptResolver(prompt_config)  # Legacy resolver
        self._loader = PromptLoader()  # Use the actual loader for integration
        self._tool_registry = tool_registry  # Store the optional ToolRegistry instance
        self._shared_components: dict[str, Any] = {}
        self._enabled_features = {"core"}  # Core is always enabled
        self._debug_options: set[str] = set()  # Debug options for testing
        self._load_shared_components()
        self._register_shared_component_watchers()

    def _load_shared_components(self) -> None:
        """Load shared prompt components from config/agents/shared/"""
        if SHARED_AGENTS_CONFIG_DIR.exists():
            for component_file in SHARED_AGENTS_CONFIG_DIR.glob("*.yaml"):
                component_name = component_file.stem
                # Skip README files
                if component_name.lower() == "readme":
                    continue
                try:
                    self._load_yaml_component(component_file, component_name)
                except Exception as e:
                    logger.error(
                        f"Failed to load YAML shared component {component_name}: {e}"
                    )

    def _load_yaml_component(self, yaml_file: Path, component_name: str) -> None:
        """Load a YAML prompt component file"""
        # Store the raw data for processing later with context
        with open(yaml_file, encoding="utf-8") as f:
            data = yaml.safe_load(f)

        if not isinstance(data, dict):
            raise ValueError(f"Invalid YAML structure in {yaml_file}")

        # Store the raw component data for later processing
        if not hasattr(self, "_component_raw_data"):
            self._component_raw_data = {}
        self._component_raw_data[component_name] = data

        # For backward compatibility, extract content if it's a simple prompt
        if data.get("type", "simple") == "simple":
            content = data.get("content", "")
            if not content:
                raise ValueError(f"YAML prompt {yaml_file} missing 'content' field")
            self._shared_components[component_name] = content
        else:
            # For new prompt types, store a placeholder
            self._shared_components[
                component_name
            ] = f"[{data.get('type', 'unknown').upper()} PROMPT: {component_name}]"

        # Store metadata if needed
        if "metadata" in data:
            if not hasattr(self, "_component_metadata"):
                self._component_metadata = {}
            self._component_metadata[component_name] = data["metadata"]

        logger.info(
            f"Loaded shared component (YAML): {component_name} (type: {data.get('type', 'simple')})"
        )

    def enable_feature(self, feature: str) -> None:
        """Enable a shared feature for all agents"""
        if feature in self._shared_components:
            self._enabled_features.add(feature)
            logger.info(f"Enabled feature: {feature}")
        else:
            logger.warning(f"Feature {feature} not found in shared components")

    def disable_feature(self, feature: str) -> None:
        """Disable a shared feature"""
        if feature != "core":  # Can't disable core
            self._enabled_features.discard(feature)
            logger.info(f"Disabled feature: {feature}")

    def get_enabled_features(self) -> set:
        """Get the set of enabled features for debugging"""
        return self._enabled_features.copy()

    def get_available_components(self) -> list:
        """Get the list of available shared components"""
        return sorted(self._shared_components.keys())

    def enable_debug_option(self, option: str) -> None:
        """Enable a debug option (e.g., 'single_tool', 'verbose_progress')"""
        self._debug_options.add(option)
        logger.info(f"Enabled debug option: {option}")

        # Automatically load debug_options component if any debug option is enabled
        if self._debug_options and "debug_options" not in self._enabled_features:
            self.enable_feature("debug_options")

    def disable_debug_option(self, option: str) -> None:
        """Disable a debug option"""
        self._debug_options.discard(option)
        logger.info(f"Disabled debug option: {option}")

        # Disable debug_options component if no debug options remain
        if not self._debug_options and "debug_options" in self._enabled_features:
            self.disable_feature("debug_options")

    def get_debug_options(self) -> set:
        """Get the set of active debug options"""
        return self._debug_options.copy()

    def set_debug_mode(
        self,
        single_tool: bool = False,
        verbose_progress: bool = False,
        force_sequential: bool = False,
        explicit_continuation: bool = False,
        force_mailbox_tool: bool = False,
    ) -> None:
        """Convenience method to set multiple debug options at once"""
        # Clear existing debug options
        self._debug_options.clear()

        # Set requested options
        if single_tool:
            self._debug_options.add("single_tool")
        if verbose_progress:
            self._debug_options.add("verbose_progress")
        if force_sequential:
            self._debug_options.add("force_sequential")
        if explicit_continuation:
            self._debug_options.add("explicit_continuation")
        if force_mailbox_tool:
            self._debug_options.add("force_mailbox_tool")

        # Update debug_options feature
        if self._debug_options:
            self.enable_feature("debug_options")
        else:
            self.disable_feature("debug_options")

        logger.info(f"Debug mode set with options: {self._debug_options}")

    def get_prompt(self, category: str, name: str) -> Prompt:
        """
        Retrieves a Prompt object, with content loaded lazily.
        Raises PromptNotFoundError if not found after checking hierarchy.
        """
        # Legacy placeholder - just create a dummy prompt
        # In real implementation, this should use UnifiedTemplateEngine
        prompt_path = Path(f"{category}/{name}.prompt.md")
        prompt = Prompt(category=category, name=name, path=prompt_path)
        prompt.set_loader(self._loader)  # Inject loader for lazy loading
        return prompt

    def get_formatted_prompt(
        self,
        category: str,
        name: str,
        model_name: str | None = None,
        agent_tool_sets: list[str] | None = None,
        **kwargs: Any,
    ) -> str:
        """
        Retrieves the processed and formatted content of a prompt using hierarchical assembly.

        For agents, reads shared_components from the agent YAML file.
        Automatically injects model-specific components based on capabilities.

        Handles parameter injection if templating is supported.
        Raises PromptNotFoundError.
        """
        logger.info(
            f"get_formatted_prompt called: category={category}, name={name}, model={model_name}"
        )

        # Get the main prompt first to access its metadata
        prompt = self.get_prompt(category, name)
        prompt_content = prompt.content

        # Check if this is a template-based agent
        if prompt_content.startswith("[TEMPLATE:"):
            # Extract template path and delegate to template system
            template_path = prompt_content[
                10:-1
            ].strip()  # Remove [TEMPLATE: and ], strip whitespace
            logger.info(
                f"Detected template-based agent, using template: {template_path}"
            )

            # Load agent data to get shared components and other config
            agent_data = {}
            if prompt.path.suffix == ".yaml":
                try:
                    with open(prompt.path, encoding="utf-8") as f:
                        agent_data = yaml.safe_load(f)
                except Exception as e:
                    logger.warning(f"Could not read agent YAML: {e}")

            # Use unified template system if available
            from mindswarm.services.agents.prompts.unified_template_engine import (
                UnifiedTemplateEngine,
            )
            from mindswarm.utils.constants import TEMPLATES_DIR

            if not hasattr(self, "_template_engine"):
                self._template_engine = UnifiedTemplateEngine(TEMPLATES_DIR)

            # Build context for template with all necessary components
            context = kwargs.copy()
            context["shared_components"] = agent_data.get("shared_components", [])
            context["model_name"] = model_name

            # Add tools to context if available
            if self._tool_registry and agent_tool_sets:
                tools = []
                for tool_set in agent_tool_sets:
                    tool_instances = self._tool_registry.get_tools_by_set(tool_set)
                    for tool in tool_instances:
                        tools.append(
                            {
                                "name": tool.name,
                                "description": tool.description,
                                "parameters": self._extract_tool_parameters_inline(
                                    tool
                                ),
                                "category": getattr(tool, "category", None),
                            }
                        )
                context["tools"] = tools

                # Also get tool instructions
                tool_instructions = self._tool_registry.get_ai_prompt_instructions()
                context["tool_instructions"] = tool_instructions

            # Render the template
            try:
                return self._template_engine.render_static_prompt(
                    template_name=f"static/{template_path}", context=context
                )
            except Exception as e:
                logger.error(f"Failed to render template {template_path}: {e}")
                # Fall through to legacy system

        # Try to read shared_components from agent YAML if category is agents
        shared_components_to_use = []
        if category == "agents" and prompt.path.suffix == ".yaml":
            try:
                with open(prompt.path, encoding="utf-8") as f:
                    agent_data = yaml.safe_load(f)
                    shared_components_to_use = agent_data.get("shared_components", [])
                    logger.info(
                        f"Loaded shared_components from agent YAML: {shared_components_to_use}"
                    )
            except Exception as e:
                logger.warning(f"Could not read shared_components from agent YAML: {e}")
                # Fall back to default components
                shared_components_to_use = [
                    "agent_identity",
                    "agent_operating_model",
                    "tool_usage",
                    "communication",
                    "security_standards",
                ]
        else:
            # Default components for non-agent prompts
            shared_components_to_use = [
                "agent_identity",
                "agent_operating_model",
                "tool_usage",
                "communication",
                "security_standards",
            ]

        # Automatically inject model-specific components
        if model_name:
            structured_output_supported = supports_structured_output(model_name)
            logger.debug(
                f"Checking structured output for model '{model_name}': {structured_output_supported}"
            )

            if structured_output_supported:
                if "json_output_format" not in shared_components_to_use:
                    # Insert json_output_format after agent_operating_model
                    try:
                        idx = (
                            shared_components_to_use.index("agent_operating_model") + 1
                        )
                        shared_components_to_use.insert(idx, "json_output_format")
                        logger.info(
                            f"Auto-injected json_output_format for model {model_name}"
                        )
                    except ValueError:
                        # If agent_operating_model not found, add at beginning
                        shared_components_to_use.insert(0, "json_output_format")

            # Note: We could add special handling for models that use empty continuation
            # if we need to override the default behavior in agent_operating_model

        # Define the hierarchical order including placeholders
        hierarchical_order = []
        for component in shared_components_to_use:
            if component == "tool_usage":
                # Insert components before tool_usage
                hierarchical_order.append(component)
                hierarchical_order.append(
                    "__main_prompt__"
                )  # Main prompt after tool_usage header
                hierarchical_order.append(
                    "__tools__"
                )  # Tool instructions after main prompt
            else:
                hierarchical_order.append(component)

        # Ensure main prompt and tools are included if not already
        if "__main_prompt__" not in hierarchical_order:
            # Add after agent_operating_model or at end
            try:
                idx = hierarchical_order.index("agent_operating_model") + 1
                hierarchical_order.insert(idx, "__main_prompt__")
            except ValueError:
                hierarchical_order.append("__main_prompt__")

        if "__tools__" not in hierarchical_order:
            # Add after main prompt
            try:
                idx = hierarchical_order.index("__main_prompt__") + 1
                hierarchical_order.insert(idx, "__tools__")
            except ValueError:
                hierarchical_order.append("__tools__")

        # Start building content parts
        content_parts = []

        # Process components in hierarchical order
        for component_name in hierarchical_order:
            if component_name == "__main_prompt__":
                # Insert the main agent-specific prompt
                logger.info(f"Resolved prompt path: {prompt.path}")
                content_parts.append(prompt_content)
                logger.info(f"Added main prompt content length: {len(prompt_content)}")

            elif component_name == "__tools__":
                # Insert tool instructions - REQUIRED for agents to function
                if not self._tool_registry:
                    raise RuntimeError(
                        "Tool registry not provided to PromptSystem - agents cannot function without tools!"
                    )

                # Get tool instructions for this specific agent
                # Legacy code - just get all tool instructions
                tool_instructions = self._tool_registry.get_ai_prompt_instructions()

                content_parts.append("\n\n## Available Tools\n" + tool_instructions)
                logger.info(f"Added tool instructions ({len(tool_instructions)} chars)")

            elif component_name in self._shared_components:
                # Always add core shared components
                logger.info(f"Adding shared component: {component_name}")

                # Check if this is a new-style prompt that needs processing
                if (
                    hasattr(self, "_component_raw_data")
                    and component_name in self._component_raw_data
                ):
                    raw_data = self._component_raw_data[component_name]
                    prompt_type = raw_data.get("type", "simple")

                    if prompt_type != "simple":
                        # Process using the new prompt types system
                        from .prompt_types import PromptContext

                        # Build context - convert to dict for legacy compatibility
                        prompt_context = PromptContext(
                            model_name=model_name, agent_type=name, metadata=kwargs
                        )
                        # Convert to dict for process method
                        context = {
                            "model_name": prompt_context.model_name,
                            "agent_type": prompt_context.agent_type,
                            "metadata": prompt_context.metadata,
                        }

                        # Process the prompt data
                        from .prompt_types import PROMPT_TYPES

                        if prompt_type in PROMPT_TYPES:
                            prompt_handler = PROMPT_TYPES[prompt_type]
                            try:
                                prompt_handler.validate(raw_data)
                                # Convert context dict back to PromptContext for process method
                                from .prompt_types import PromptContext as PC

                                pc = PC(
                                    model_name=context.get("model_name"),
                                    agent_type=context.get("agent_type"),
                                    metadata=context.get("metadata", {}),
                                )
                                component_content = prompt_handler.process(raw_data, pc)
                            except Exception as e:
                                logger.error(
                                    f"Failed to process {prompt_type} prompt {component_name}: {e}"
                                )
                                # Fall back to stored content
                                component_content = self._shared_components[
                                    component_name
                                ]
                        else:
                            logger.warning(
                                f"Unknown prompt type '{prompt_type}' for {component_name}"
                            )
                            component_content = self._shared_components[component_name]
                    else:
                        # Simple prompt, use stored content
                        component_content = self._shared_components[component_name]
                else:
                    # Legacy prompt, use stored content
                    component_content = self._shared_components[component_name]

                # All components get added as-is since they have their own headers
                content_parts.append("\n\n" + component_content)

        # Only add debug_options if debug mode is active
        # Do NOT add any other globally enabled features - each agent should specify its own
        if "debug_options" in self._enabled_features and self._debug_options:
            if "debug_options" in self._shared_components:
                logger.info("Adding debug_options component")
                component_content = self._shared_components["debug_options"]
                component_content = self._customize_debug_content(component_content)
                content_parts.append("\n\n" + component_content)

        # Combine all parts
        content = "\n".join(content_parts)

        # Handle template parameters
        if kwargs:
            import re

            for key, value in kwargs.items():
                pattern = r"{{{" + re.escape(key) + r"}}}"

                # Use a proper replacement function instead of lambda
                def replace_func(m: Any, v: Any = value) -> str:
                    return str(v)

                content = re.sub(pattern, replace_func, content)

        return content

    def list_prompts(self, category: str | None = None) -> list[tuple[str, str]]:
        """
        Lists available prompts, optionally filtered by category.
        Returns a list of (category, name) tuples.
        Note: This is a simplified listing and does not fully scan directories.
        A real implementation would scan directories based on config and resolution.
        """
        available = []
        # Simulate finding some prompts based on standard structure
        # This would need to be more sophisticated to respect config and resolution hierarchy
        standard_prompts = [
            ("core", "initial_plan"),
            ("core", "subtask_generator"),
            ("agents", "code_generation"),
            # Add other standard prompts here
        ]

        for cat, nm in standard_prompts:
            if category is None or category == cat:
                # In a real implementation, we'd check if this prompt is resolvable
                available.append((cat, nm))

        # Add prompts from definitions in config (simplified)
        definitions = self._prompt_config._config.get("prompt_settings", {}).get(
            "definitions", {}
        )
        for key in definitions:
            cat, nm = key.split(".", 1)
            if category is None or category == cat:
                available.append((cat, nm))

        # Remove duplicates and sort
        available = sorted(set(available))

        return available

    def _customize_debug_content(self, content: str) -> str:
        """Customize debug_options content based on active debug options"""
        lines = content.split("\n")
        active_sections: list[str] = []
        current_section: list[str] = []
        section_name: str | None = None

        for line in lines:
            # Check if this is a section header
            if line.startswith("### "):
                # Save previous section if it was active
                if (
                    current_section
                    and section_name
                    and self._should_include_debug_section(section_name)
                ):
                    active_sections.extend(current_section)

                # Start new section
                section_name = line[4:].strip()
                current_section = [line]
            else:
                current_section.append(line)

        # Don't forget the last section
        if (
            current_section
            and section_name
            and self._should_include_debug_section(section_name)
        ):
            active_sections.extend(current_section)

        # Always include the header and general sections
        result = []
        for line in lines:
            if line.startswith("# Debug Options") or line.startswith("## "):
                result.append(line)
            elif line.startswith("**DEBUG MODE ACTIVE**"):
                result.append(line)
                result.append(
                    f"**Active options**: {', '.join(sorted(self._debug_options))}"
                )
                break

        # Add only the active sections
        if active_sections:
            result.extend([""] + active_sections)

        return "\n".join(result)

    def _should_include_debug_section(self, section_name: str) -> bool:
        """Check if a debug section should be included based on active options"""
        section_map = {
            "Single Tool Execution Mode": "single_tool",
            "Explicit Continuation Signals": "explicit_continuation",
            "Verbose Progress Reporting": "verbose_progress",
            "Force Sequential Processing": "force_sequential",
            "No Optimization": "single_tool",  # Also applies to single_tool mode
            "Force Mailbox Tool Usage": "force_mailbox_tool",
        }

        required_option = section_map.get(section_name)
        return required_option in self._debug_options if required_option else False

    def _register_shared_component_watchers(self) -> None:
        """
        Register for notifications when shared components change.
        Only active in development mode.
        """
        try:
            # Check if we're in development mode
            import os

            if os.environ.get("MINDSWARM_ENV", "").lower() not in [
                "development",
                "dev",
            ]:
                return

            # Try to get the prompt watcher
            from mindswarm.services.agents.prompt_watcher import get_prompt_watcher

            watcher = get_prompt_watcher()

            # Register for each shared component
            for component_name in self._shared_components.keys():
                # Create a proper callback function to avoid lambda type issues
                def make_callback(comp_name: str) -> Any:
                    def callback(content: str) -> None:
                        self._on_shared_component_changed(comp_name, content)

                    return callback

                watcher.register_prompt_listener(
                    category="shared",
                    name=component_name,
                    callback=make_callback(component_name),
                )
                logger.debug(
                    f"Registered watcher for shared component: {component_name}"
                )

            logger.info(
                f"🔥 PromptSystem registered for hot-reload of {len(self._shared_components)} shared components"
            )

        except Exception as e:
            logger.debug(f"Could not register for shared component hot-reload: {e}")

    def _on_shared_component_changed(
        self, component_name: str, new_content: str
    ) -> None:
        """
        Handle shared component change notification.
        Updates the cached component content.

        Args:
            component_name: The component that changed (e.g., "agent_identity")
            new_content: The new content
        """
        try:
            logger.info(f"🔥 Shared component '{component_name}' updated")

            # Update the cached content
            self._shared_components[component_name] = new_content

            # Log preview of new content
            preview = new_content[:100].replace("\n", " ")
            if len(new_content) > 100:
                preview += "..."
            logger.info(f"🔥 Updated shared component cache. Preview: {preview}")

            # Note: Existing agents won't see this change until they're recreated
            # or until we implement a more sophisticated prompt assembly system
            # that rebuilds prompts on each request

        except Exception as e:
            logger.error(f"Failed to update shared component {component_name}: {e}")

    def _extract_tool_parameters_inline(self, tool: Any) -> dict[str, Any]:
        """Extract parameter information from a tool."""
        if hasattr(tool, "parameters_schema"):
            schema = tool.parameters_schema
            if isinstance(schema, dict) and "properties" in schema:
                params = {}
                required = schema.get("required", [])
                for param_name, param_info in schema["properties"].items():
                    params[param_name] = {
                        "description": param_info.get("description", ""),
                        "type": param_info.get("type", "string"),
                        "required": param_name in required,
                        "default": param_info.get("default"),
                    }
                return params
        return {}
