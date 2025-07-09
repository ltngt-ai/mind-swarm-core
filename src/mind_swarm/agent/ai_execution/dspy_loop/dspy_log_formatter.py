"""Formatter for DSPy logs to make them more readable in narrative logs."""

import json
from typing import Any


def format_dspy_forward(args: tuple, kwargs: dict[str, Any]) -> str:
    """Format DSPy forward call for narrative logging."""
    lines = []

    if args:
        lines.append(f"  Args: {args}")

    # Format kwargs nicely
    if kwargs:
        if "messages" in kwargs:
            lines.append("  Messages:")
            for i, msg in enumerate(kwargs["messages"]):
                role = msg.get("role", "unknown")
                content = msg.get("content", "")

                # Don't truncate content - show full messages

                lines.append(f"    [{i}] {role}:")

                # Check if this is a user message with static_memory field
                if role == "user" and "[[ ## static_memory ## ]]" in content:
                    # Truncate static memory in the logs
                    parts = content.split("[[ ## static_memory ## ]]")
                    if len(parts) > 1:
                        # Find the end of static memory section
                        after_static = parts[1]
                        next_section_idx = after_static.find("[[ ##")
                        if next_section_idx > 0:
                            # Replace static memory content with truncated version
                            static_preview = after_static[:200] + "... [TRUNCATED]"
                            content = (
                                parts[0]
                                + "[[ ## static_memory ## ]]\n"
                                + static_preview
                                + "\n"
                                + after_static[next_section_idx:]
                            )

                # Indent content
                for line in content.split("\n"):
                    lines.append(f"      {line}")

        # Handle other kwargs
        other_kwargs = {k: v for k, v in kwargs.items() if k != "messages"}
        if other_kwargs:
            lines.append(f"  Other kwargs: {other_kwargs}")

    return "\n".join(lines)


def format_dspy_response(result: Any) -> str:
    """Format DSPy response for narrative logging."""
    lines = []

    if hasattr(result, "__dict__"):
        # It's a model response object
        if hasattr(result, "model"):
            lines.append(f"  Model: {getattr(result, 'model', 'unknown')}")

        if hasattr(result, "choices") and result.choices:
            choice = result.choices[0]
            if hasattr(choice, "message") and choice.message:
                msg = choice.message

                # Format the response content
                content = getattr(msg, "content", "")
                if content:
                    lines.append("  Response content:")

                    # Try to detect structured output
                    if "[[" in content:
                        # It's structured output, format it nicely
                        sections = content.split("[[")
                        for section in sections:
                            if section.strip():
                                lines.append(f"    [[{section.rstrip()}")
                    else:
                        # Regular content
                        for line in content.split("\n"):
                            lines.append(f"    {line}")

                # Tool calls if any
                tool_calls = getattr(msg, "tool_calls", None)
                if tool_calls:
                    lines.append(f"  Tool calls: {tool_calls}")

        # Usage info
        if hasattr(result, "usage") and result.usage:
            usage = result.usage
            lines.append("  Token usage:")
            lines.append(f"    - Prompt: {getattr(usage, 'prompt_tokens', 0)}")
            lines.append(f"    - Completion: {getattr(usage, 'completion_tokens', 0)}")
            lines.append(f"    - Total: {getattr(usage, 'total_tokens', 0)}")

    else:
        # Fallback for other types
        try:
            # Try to pretty print as JSON
            formatted = json.dumps(result, indent=2, default=str)
            for line in formatted.split("\n"):
                lines.append(f"  {line}")
        except Exception:
            # Last resort - just convert to string
            lines.append(f"  {str(result)}")

    return "\n".join(lines)


def format_dspy_module_execution(
    module_name: str, input_data: dict, output_data: dict
) -> str:
    """Format DSPy module execution for narrative logging."""
    lines = [f"📦 DSPy Module: {module_name}"]

    # Format input
    if input_data:
        lines.append("  Input:")
        for key, value in input_data.items():
            # Don't truncate - show full input
            lines.append(f"    {key}: {value}")

    # Format output
    if output_data:
        lines.append("  Output:")
        for key, value in output_data.items():
            # Don't truncate - show full output
            lines.append(f"    {key}: {value}")

    return "\n".join(lines)
