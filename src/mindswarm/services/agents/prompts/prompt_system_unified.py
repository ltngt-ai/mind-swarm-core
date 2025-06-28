"""
Enhanced PromptSystem that integrates with UnifiedTemplateEngine.

This module extends the existing PromptSystem to use Jinja2 templates
for all prompt generation, providing a smooth migration path.
"""

from typing import Any

import yaml

from mindswarm.core.logging import get_logger
from mindswarm.services.agents.prompts.prompt_system import PromptSystem
from mindswarm.services.agents.prompts.unified_template_engine import (
    UnifiedTemplateEngine,
)

logger = get_logger(__name__)


class PromptSystemUnified(PromptSystem):
    """Enhanced PromptSystem that uses UnifiedTemplateEngine for rendering."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Initialize with template engine support."""
        super().__init__(*args, **kwargs)

        # Initialize template engine
        self._init_template_engine()

        # Map old component names to new template paths
        self._template_mappings = {
            "agent_identity": "base/macros/identity.j2",
            "agent_operating_model": "static/shared/agent_operating_model.j2",
            "communication": "static/shared/communication.j2",
            "tool_usage": "static/shared/tool_usage.j2",
            # Add more mappings as we migrate components
        }

    def _init_template_engine(self) -> None:
        """Initialize the unified template engine."""
        # Find template directory
        from mindswarm.utils.constants import TEMPLATES_DIR

        template_dir = TEMPLATES_DIR
        if not template_dir.exists():
            logger.warning(
                f"Template directory not found at {template_dir}, creating it"
            )
            template_dir.mkdir(parents=True)

        # Also look for legacy prompt locations for backward compatibility
        from mindswarm.utils.constants import AGENTS_CONFIG_DIR

        config_dir = AGENTS_CONFIG_DIR

        self._template_engine = UnifiedTemplateEngine([template_dir, config_dir])
        logger.info(
            f"Initialized unified template engine with paths: {[template_dir, config_dir]}"
        )

    def get_formatted_prompt(
        self,
        category: str,
        name: str,
        model_name: str | None = None,
        agent_tool_sets: list[str] | None = None,
        **kwargs: Any,
    ) -> str:
        """
        Enhanced version that uses Jinja2 templates when available.

        This method first checks if a Jinja2 template exists for the requested
        prompt. If so, it uses the template engine. Otherwise, it falls back
        to the original implementation.
        """
        logger.info(
            f"get_formatted_prompt called: category={category}, name={name}, model={model_name}"
        )

        # Check if we have a Jinja2 template for this agent
        template_path = f"static/agents/{name}.j2"
        if self._template_engine.validate_template(template_path):
            logger.info(f"Using Jinja2 template for {name}")
            return self._render_with_template_engine(
                template_path, category, name, model_name, agent_tool_sets, **kwargs
            )

        # Check for migrated shared components
        use_template_components = self._should_use_template_components(category, name)

        if use_template_components:
            logger.info(f"Using hybrid approach with Jinja2 components for {name}")
            return self._render_hybrid_prompt(
                category, name, model_name, agent_tool_sets, **kwargs
            )

        # Fall back to original implementation
        logger.info(f"Using legacy prompt system for {name}")
        return super().get_formatted_prompt(
            category, name, model_name, agent_tool_sets, **kwargs
        )

    def _should_use_template_components(self, category: str, name: str) -> bool:
        """Check if we should use template-based components."""
        # You can add logic here to gradually migrate agents
        # For now, check if any mapped templates exist
        for _, template in self._template_mappings.items():
            if self._template_engine.validate_template(template):
                return True
        return False

    def _render_with_template_engine(
        self,
        template_path: str,
        category: str,
        name: str,
        model_name: str | None = None,
        agent_tool_sets: list[str] | None = None,
        **kwargs: Any,
    ) -> str:
        """Render a prompt using the unified template engine."""
        # Build context
        context = self._build_template_context(
            category, name, model_name, agent_tool_sets, **kwargs
        )

        # Render template
        try:
            return self._template_engine.render_static_prompt(template_path, context)
        except Exception as e:
            logger.error(f"Error rendering template {template_path}: {e}")
            # Fall back to legacy system
            return super().get_formatted_prompt(
                category, name, model_name, agent_tool_sets, **kwargs
            )

    def _render_hybrid_prompt(
        self,
        category: str,
        name: str,
        model_name: str | None = None,
        agent_tool_sets: list[str] | None = None,
        **kwargs: Any,
    ) -> str:
        """Render using a mix of legacy prompts and Jinja2 components."""
        # Get the main prompt content using legacy system
        prompt = self.get_prompt(category, name)
        prompt_content = prompt.content

        # Get shared components list
        shared_components_to_use = self._get_shared_components_list(
            category, name, prompt
        )

        # Build content parts
        content_parts = []

        # Process each component
        for component in shared_components_to_use:
            # Check if we have a Jinja2 template for this component
            if component in self._template_mappings:
                template_path = self._template_mappings[component]
                if self._template_engine.validate_template(template_path):
                    logger.info(f"Using Jinja2 template for component: {component}")
                    context = self._build_template_context(
                        category, name, model_name, agent_tool_sets, **kwargs
                    )
                    try:
                        component_content = self._template_engine.render_static_prompt(
                            template_path, context
                        )
                        content_parts.append(component_content)
                        continue
                    except Exception as e:
                        logger.warning(
                            f"Failed to render template {template_path}: {e}"
                        )

            # Fall back to legacy component
            if component in self._shared_components:
                logger.debug(f"Using legacy component: {component}")
                content_parts.append(self._shared_components[component])

        # Add main prompt content
        if "__main_prompt__" in prompt_content:
            # Replace placeholder
            prompt_content = prompt_content.replace(
                "__main_prompt__", "\n\n".join(content_parts)
            )
            content_parts = [prompt_content]
        else:
            # Append main content
            content_parts.append(prompt_content)

        # Combine all parts
        content = "\n\n".join(content_parts)

        # Handle template parameters (legacy style)
        if kwargs:
            import re

            for key, value in kwargs.items():
                pattern = r"{{{" + re.escape(key) + r"}}}"

                # Use a proper replacement function instead of lambda
                def replace_func(m: Any, v: Any = value) -> str:
                    return str(v)

                content = re.sub(pattern, replace_func, content)

        return content

    def _build_template_context(
        self,
        category: str,
        name: str,
        model_name: str | None = None,
        agent_tool_sets: list[str] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Build context for template rendering."""
        context: dict[str, Any] = {
            "category": category,
            "name": name,
            "model_name": model_name,
            "agent_tool_sets": agent_tool_sets or [],
        }

        # Add all kwargs
        context.update(kwargs)

        # Add shared components list if not already provided
        if "shared_components" not in context:
            # Try to get shared components from agent YAML
            if category == "agents":
                # Load agent YAML to get shared components
                try:
                    from mindswarm.utils.constants import AGENTS_CONFIG_DIR

                    config_dir = AGENTS_CONFIG_DIR
                    agent_file = config_dir / f"{name}.yaml"
                    if agent_file.exists():
                        import yaml

                        with open(agent_file, encoding="utf-8") as f:
                            agent_data = yaml.safe_load(f)
                            context["shared_components"] = agent_data.get(
                                "shared_components", self._get_default_components()
                            )
                    else:
                        context["shared_components"] = self._get_default_components()
                except Exception as e:
                    logger.warning(f"Could not load shared_components for {name}: {e}")
                    context["shared_components"] = self._get_default_components()
            else:
                context["shared_components"] = []

        # Add tools if available
        if self._tool_registry and agent_tool_sets:
            tools = []
            for tool_set in agent_tool_sets:
                tool_instances = self._tool_registry.get_tools_by_set(tool_set)
                for tool in tool_instances:
                    tools.append(
                        {
                            "name": tool.name,
                            "description": tool.description,
                            "parameters": self._extract_tool_parameters(tool),
                            "category": getattr(tool, "category", None),
                            "tags": getattr(tool, "tags", []),
                        }
                    )
            context["tools"] = tools

        # Add model capabilities
        if model_name:
            from mindswarm.core.ai_models import get_ai_model_capabilities

            context["model_capabilities"] = get_ai_model_capabilities(model_name)

        # Add contacts if available (this would be populated by the agent)
        context["contacts"] = kwargs.get("contacts", {})

        return context

    def _extract_tool_parameters(self, tool: Any) -> dict[str, Any]:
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

    def _get_shared_components_list(
        self, category: str, name: str, prompt: Any
    ) -> list[str]:
        """Get the list of shared components to use."""
        # Try to read from agent YAML
        if category == "agents" and prompt.path.suffix == ".yaml":
            try:
                with open(prompt.path, encoding="utf-8") as f:
                    agent_data = yaml.safe_load(f)
                    components = agent_data.get(
                        "shared_components", self._get_default_components()
                    )
                    return (
                        components
                        if isinstance(components, list)
                        else self._get_default_components()
                    )
            except Exception as e:
                logger.warning(f"Could not read shared_components from agent YAML: {e}")

        return self._get_default_components()

    def _get_default_components(self) -> list[str]:
        """Get default shared components."""
        return [
            "agent_identity",
            "agent_operating_model",
            "tool_usage",
            "communication",
            "security_standards",
        ]
