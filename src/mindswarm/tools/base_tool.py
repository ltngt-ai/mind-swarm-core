"""
Base class for all MindSwarm tools.

This module provides the abstract base class that all tools must extend.
It defines the standard interface for tool execution and metadata.
"""

from abc import ABC, abstractmethod
from typing import Any, TypeVar

from mindswarm.tools.tool_context import ToolContext

T = TypeVar("T")


class BaseTool(ABC):
    """
    Abstract base class for all tools in the MindSwarm project.

    All tools must implement the required properties and methods defined here
    to ensure consistent behavior across the system.

    ## Tool Context System

    Tools receive an execution context (like environment variables) that provides:
    - Agent identity and metadata
    - User session information
    - Current workspace/project context
    - Mail context when processing messages

    This context is automatically injected and available to all tools without
    requiring explicit parameters. Tools can access it via self.context.

    ## YAML-Based Configuration

    All tools use YAML files for their metadata (description, AI prompts, etc).
    This enables hot-reloading of tool configurations without code changes.
    """

    def __init__(self) -> None:
        """Initialize the tool."""
        self._context: ToolContext | None = None
        self._yaml_metadata: dict[str, Any] | None = None

    @property
    def context(self) -> ToolContext | None:
        """
        Get the current execution context.

        The ToolContext provides:
        - Agent identity and metadata
        - User session information
        - Current workspace/project context
        - Direct access to all core services

        Returns:
            ToolContext instance or None
        """
        return self._context

    def set_context(self, context: ToolContext) -> None:
        """
        Set the execution context for this tool.

        This is typically called by the execution framework before
        invoking the tool.

        Args:
            context: A ToolContext instance
        """
        self._context = context

    def set_yaml_metadata(self, yaml_data: dict[str, Any]) -> None:
        """
        Set the YAML metadata for this tool.

        This is called by the loader after loading the YAML file.

        Args:
            yaml_data: The loaded YAML data for this tool
        """
        self._yaml_metadata = yaml_data

    def get_service(self, service_type: type[T]) -> T | None:
        """
        Get a service from the registry.

        Args:
            service_type: The type of service to retrieve

        Returns:
            The service instance or None if not available
        """
        if self._context:
            from mindswarm.services.service_registry import get_service_registry

            return get_service_registry().get(service_type)
        return None

    def require_service(self, service_type: type[T]) -> T:
        """
        Get a required service, raise if not available.

        Args:
            service_type: The type of service to retrieve

        Returns:
            The service instance

        Raises:
            ValueError: If service is not available
        """
        service = self.get_service(service_type)
        if service is None:
            raise ValueError(
                f"Tool {self.name} requires {service_type.__name__} "
                f"but it's not available. Ensure services are properly "
                f"registered during server initialization."
            )
        return service

    def _get_tool_name(self) -> str:
        """
        Get the tool name from class name.
        """
        # Try to extract from class name
        class_name = self.__class__.__name__
        if class_name.endswith("Tool"):
            # Convert CamelCase to snake_case
            import re

            name = re.sub("(.)([A-Z][a-z]+)", r"\1_\2", class_name[:-4])
            name = re.sub("([a-z0-9])([A-Z])", r"\1_\2", name).lower()
            return name
        return class_name.lower()

    @property
    def name(self) -> str:
        """
        A unique, machine-readable identifier for the tool.

        Examples: "read_file", "execute_command", "send_mail"

        Returns:
            Unique identifier string for the tool
        """
        return self._get_tool_name()

    @property
    def description(self) -> str:
        """
        A concise, human-readable description of what the tool does.

        This is loaded from YAML configuration and is required.

        Returns:
            Description string for the tool

        Raises:
            ValueError: If YAML config is missing description
        """
        if not self._yaml_metadata or "description" not in self._yaml_metadata:
            raise ValueError(
                f"Tool {self.name} missing required YAML config with 'description' field"
            )
        return str(self._yaml_metadata["description"])

    @property
    def parameters_schema(self) -> dict[str, Any]:
        """
        Defines the parameters accepted by this tool using JSON Schema format.

        This is loaded from YAML configuration and is required.

        Returns:
            JSON Schema dict defining the tool's parameters

        Raises:
            ValueError: If YAML config is missing parameters_schema
        """
        if not self._yaml_metadata or "parameters_schema" not in self._yaml_metadata:
            raise ValueError(
                f"Tool {self.name} missing required YAML config with 'parameters_schema' field"
            )
        return dict(self._yaml_metadata["parameters_schema"])

    @abstractmethod
    async def execute_async(self, **kwargs: Any) -> dict[str, Any]:
        """
        Execute the tool asynchronously with the provided parameters.

        Tool implementations must override this method to provide their functionality.
        All validation should happen at the beginning of this method.

        Args:
            **kwargs: Parameters as defined in the parameters_schema

        Returns:
            Dictionary containing:
            - status (str): "success" or "error"
            - message (str): Human-readable result or error message
            - Any additional tool-specific data

        The method should not raise exceptions - errors should be returned
        with status="error" and an appropriate message.
        """
        pass

    def validate_parameters(self, **kwargs: Any) -> str | None:
        """
        Validate that all required parameters are present and valid.

        This is a helper method that tools can use to validate inputs
        based on the parameters_schema JSON Schema.

        Args:
            **kwargs: Parameters to validate

        Returns:
            Error message if validation fails, None if valid
        """
        schema = self.parameters_schema
        if not schema or schema.get("type") != "object":
            return None

        properties = schema.get("properties", {})
        required = schema.get("required", [])

        # Check required parameters
        for param_name in required:
            if param_name not in kwargs:
                return f"Required parameter '{param_name}' is missing"

        # Check for additional properties if not allowed
        if schema.get("additionalProperties") is False:
            allowed_params = set(properties.keys())
            provided_params = set(kwargs.keys())
            # Filter out special parameters that are always allowed
            provided_params.discard("_agent_context")
            provided_params.discard("_context")
            extra_params = provided_params - allowed_params
            if extra_params:
                return f"Unknown parameters: {', '.join(extra_params)}"

        return None

    def get_openai_tool_definition(self) -> dict[str, Any]:
        """
        Get the tool definition in OpenAI/OpenRouter format.

        Returns:
            Dictionary with 'type' and 'function' keys for API compatibility
        """
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters_schema,
            },
        }

    def get_ai_prompt_instructions(self) -> str:
        """
        Get instructions for AI on how to use this tool.

        Loaded from YAML configuration (required).

        Returns:
            Instructional text for AI agents

        Raises:
            ValueError: If YAML config is missing ai_prompt
        """
        if not self._yaml_metadata or "ai_prompt" not in self._yaml_metadata:
            raise ValueError(
                f"Tool {self.name} missing required YAML config with 'ai_prompt' field"
            )

        # Build well-formatted instructions
        sections = []

        # Add description if available (separate from ai_prompt)
        if "description" in self._yaml_metadata:
            sections.append(f"**Purpose:** {self._yaml_metadata['description']}")
            sections.append("")

        # Add the main AI prompt instructions
        sections.append("**How to use:**")
        sections.append(self._yaml_metadata["ai_prompt"])

        # Add examples if present with better formatting
        if "examples" in self._yaml_metadata:
            sections.append("\n**Examples:**")
            for i, example in enumerate(self._yaml_metadata["examples"], 1):
                if "description" in example:
                    sections.append(f"\n{i}. {example['description']}:")
                else:
                    sections.append(f"\n{i}. Example {i}:")

                if "code" in example:
                    # Use 'code' field (common format)
                    sections.append(f"```python\n{example['code'].strip()}\n```")
                elif "usage" in example:
                    # Also support 'usage' field for compatibility
                    sections.append(f"```python\n{example['usage'].strip()}\n```")

        # Add tips if present
        if "tips" in self._yaml_metadata:
            sections.append("\n**💡 Tips:**")
            for tip in self._yaml_metadata["tips"]:
                sections.append(f"• {tip}")

        return "\n".join(sections)

    def _extract_arguments(self, kwargs: dict[str, Any]) -> dict[str, Any]:
        """
        Helper method to extract actual arguments from kwargs.

        Handles both direct kwargs and wrapped 'arguments' pattern used by some callers.

        Args:
            kwargs: The keyword arguments passed to execute_async

        Returns:
            The actual arguments to use for tool execution
        """
        if "arguments" in kwargs and isinstance(kwargs["arguments"], dict):
            return kwargs["arguments"]
        else:
            return kwargs

    def __repr__(self) -> str:
        """String representation of the tool."""
        return f"<{self.__class__.__name__} name='{self.name}'>"
