"""
Prompt type definitions and handlers for the MindSwarm prompt system.

This module defines different types of prompts (simple, protocol, conditional)
and how they should be processed and included in agent prompts.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class PromptContext:
    """Context information for prompt processing."""

    model_name: str | None = None
    agent_type: str | None = None
    temperature: float | None = None
    metadata: dict[str, Any] | None = None


class PromptType(ABC):
    """Base class for different prompt types."""

    @abstractmethod
    def process(self, data: dict[str, Any], context: PromptContext) -> str:
        """Process the prompt data and return the final text."""
        pass

    @abstractmethod
    def validate(self, data: dict[str, Any]) -> None:
        """Validate the prompt data structure."""
        pass


class SimplePrompt(PromptType):
    """
    Simple prompt type - just returns the content field.
    This is the current default behavior.
    """

    def validate(self, data: dict[str, Any]) -> None:
        if "content" not in data:
            raise ValueError("Simple prompt must have 'content' field")

    def process(self, data: dict[str, Any], context: PromptContext) -> str:
        content = data["content"]
        return str(content)


class ProtocolPrompt(PromptType):
    """
    Protocol prompt type - formats the entire protocol specification.
    Used for UI protocols, communication protocols, etc.
    """

    def validate(self, data: dict[str, Any]) -> None:
        required_fields = ["protocol_name", "version", "format_specification"]
        for field in required_fields:
            if field not in data:
                raise ValueError(f"Protocol prompt must have '{field}' field")

    def process(self, data: dict[str, Any], context: PromptContext) -> str:
        sections = []

        # Header
        sections.append(f"# {data['protocol_name']} Protocol (v{data['version']})")

        # Description
        if "description" in data:
            sections.append(f"\n{data['description']}")

        # Format specification
        sections.append(f"\n## Format Specification\n{data['format_specification']}")

        # Element types (if present)
        if "element_types" in data:
            sections.append("\n## Element Types")
            for element_name, element_spec in data["element_types"].items():
                sections.append(f"\n### {element_name}")
                if "description" in element_spec:
                    sections.append(element_spec["description"])
                if "properties" in element_spec:
                    sections.append("\n**Properties:**")
                    for prop in element_spec["properties"]:
                        sections.append(f"- {prop}")
                if "example" in element_spec:
                    sections.append(f"\n**Example:**\n{element_spec['example']}")

        # Usage guidelines
        if "usage_guidelines" in data:
            sections.append(f"\n## Usage Guidelines\n{data['usage_guidelines']}")

        # AI-specific prompt (always include if present)
        if "ai_prompt" in data:
            sections.append(f"\n## Instructions for You\n{data['ai_prompt']}")

        return "\n".join(sections)


class ConditionalPrompt(PromptType):
    """
    Conditional prompt type - selects content based on conditions.
    Supports model quirks, agent types, and other conditions.
    """

    def validate(self, data: dict[str, Any]) -> None:
        if "variants" not in data:
            raise ValueError("Conditional prompt must have 'variants' field")
        if not isinstance(data["variants"], list):
            raise ValueError("'variants' must be a list")

        for i, variant in enumerate(data["variants"]):
            if "content" not in variant:
                raise ValueError(f"Variant {i} must have 'content' field")

    def process(self, data: dict[str, Any], context: PromptContext) -> str:
        # Default content if specified
        default_content = data.get("default", "")

        # Process variants in order
        for variant in data["variants"]:
            if self._matches_conditions(variant.get("conditions", {}), context):
                content = variant["content"]
                return str(content)

        # Return default if no variant matches
        return str(default_content)

    def _matches_conditions(
        self, conditions: dict[str, Any], context: PromptContext
    ) -> bool:
        """Check if all conditions match the context."""
        for key, expected_value in conditions.items():
            actual_value = None

            # Handle special condition types
            if key == "capabilities":
                # Check model capabilities
                if context.model_name:
                    from mindswarm.core.ai_models import get_ai_model_capabilities

                    capabilities = get_ai_model_capabilities(context.model_name)
                    for cap_name, cap_value in expected_value.items():
                        if capabilities.get(cap_name) != cap_value:
                            return False
                    continue
                else:
                    return False

            elif key == "quirks":
                # Check model quirks
                if context.model_name:
                    from mindswarm.core.ai_models import get_ai_model_capabilities

                    capabilities = get_ai_model_capabilities(context.model_name)
                    quirks = capabilities.get("quirks", {})
                    for quirk_name, quirk_value in expected_value.items():
                        if quirks.get(quirk_name, False) != quirk_value:
                            return False
                    continue
                else:
                    return False

            # Get the actual value from context
            elif key == "model":
                actual_value = context.model_name
            elif key == "agent_type":
                actual_value = context.agent_type
            elif key == "temperature":
                # Temperature is a float, but conditions might use string comparisons
                actual_value = (
                    str(context.temperature)
                    if context.temperature is not None
                    else None
                )
            elif context.metadata and key in context.metadata:
                actual_value = context.metadata[key]

            # Check if it matches
            if isinstance(expected_value, list):
                # Match any value in the list
                if actual_value not in expected_value:
                    return False
            elif isinstance(expected_value, dict) and key not in [
                "capabilities",
                "quirks",
            ]:
                # Handle complex conditions (e.g., {"contains": "gpt"})
                if "contains" in expected_value:
                    if not actual_value or expected_value["contains"] not in str(
                        actual_value
                    ):
                        return False
                elif "startswith" in expected_value:
                    if not actual_value or not str(actual_value).startswith(
                        expected_value["startswith"]
                    ):
                        return False
                elif "endswith" in expected_value:
                    if not actual_value or not str(actual_value).endswith(
                        expected_value["endswith"]
                    ):
                        return False
                elif "gt" in expected_value:
                    if not actual_value or float(actual_value) <= float(
                        expected_value["gt"]
                    ):
                        return False
                elif "lt" in expected_value:
                    if not actual_value or float(actual_value) >= float(
                        expected_value["lt"]
                    ):
                        return False
            else:
                # Exact match
                if actual_value != expected_value:
                    return False

        return True


class CompositePrompt(PromptType):
    """
    Composite prompt type - combines multiple prompts or includes other files.
    Useful for building complex prompts from smaller pieces.
    """

    def validate(self, data: dict[str, Any]) -> None:
        if "sections" not in data:
            raise ValueError("Composite prompt must have 'sections' field")
        if not isinstance(data["sections"], list):
            raise ValueError("'sections' must be a list")

    def process(self, data: dict[str, Any], context: PromptContext) -> str:
        sections = []

        for section in data["sections"]:
            if isinstance(section, str):
                # Simple string content
                sections.append(section)
            elif isinstance(section, dict):
                if "include" in section:
                    # Include another prompt file
                    # This would need integration with the prompt system
                    logger.warning(
                        f"Include directive not yet implemented: {section['include']}"
                    )
                elif "content" in section:
                    # Inline content with optional title
                    if "title" in section:
                        sections.append(f"\n## {section['title']}")
                    sections.append(section["content"])

        return "\n\n".join(sections)


# Registry of prompt types
PROMPT_TYPES: dict[str, PromptType] = {
    "simple": SimplePrompt(),
    "protocol": ProtocolPrompt(),
    "conditional": ConditionalPrompt(),
    "composite": CompositePrompt(),
}


def process_prompt_file(file_path: Path, context: PromptContext) -> str:
    """
    Process a prompt file based on its type.

    Args:
        file_path: Path to the YAML prompt file
        context: Context information for processing

    Returns:
        The processed prompt text
    """
    with open(file_path, encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict):
        raise ValueError(f"Invalid YAML structure in {file_path}")

    # Determine prompt type (default to 'simple' for backwards compatibility)
    prompt_type_name = data.get("type", "simple")

    if prompt_type_name not in PROMPT_TYPES:
        raise ValueError(f"Unknown prompt type: {prompt_type_name}")

    prompt_type = PROMPT_TYPES[prompt_type_name]

    # Validate the data
    prompt_type.validate(data)

    # Process and return
    return prompt_type.process(data, context)
