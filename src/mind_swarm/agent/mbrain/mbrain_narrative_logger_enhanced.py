"""
Enhanced M-brain narrative logger with state tracking and intelligent filtering.

This is a quick-win enhancement that reduces verbosity by:
1. Tracking what's already been shown
2. Showing deltas instead of full state
3. Intelligently summarizing repetitive content
"""

import hashlib
import json
from typing import Any

from .mbrain_narrative_logger import MBrainNarrativeLogger


class MBrainNarrativeLoggerEnhanced(MBrainNarrativeLogger):
    """Enhanced narrative logger with state tracking and intelligent filtering."""

    def __init__(self, agent_id: str, project_id: str, logs_to: str = "mbrain_agents"):
        super().__init__(agent_id, project_id, logs_to)

        # State tracking for reducing repetition
        self.seen_tools: set[str] = set()
        self.last_memory_state: dict[str, Any] = {}
        self.last_task_list_hash: str = ""
        self.tool_list_shown_count: int = 0
        self.repetition_threshold: int = 3

        # Verbosity control
        self.verbosity = self._get_verbosity_level()

    def _get_verbosity_level(self) -> str:
        """Get verbosity level from environment."""
        import os

        return os.environ.get("MBRAIN_LOG_LEVEL", "normal").lower()

    def _hash_content(self, content: Any) -> str:
        """Create a hash of content for comparison."""
        content_str = (
            json.dumps(content, sort_keys=True)
            if isinstance(content, dict)
            else str(content)
        )
        return hashlib.md5(content_str.encode()).hexdigest()[:8]

    def log_memory_state(
        self, memory_type: str, tokens: int, budget_remaining: int
    ) -> None:
        """Log memory state with delta tracking."""
        current_state = {"tokens": tokens, "budget": budget_remaining}

        # Check if this is different from last time
        if memory_type in self.last_memory_state:
            last = self.last_memory_state[memory_type]
            if last["tokens"] == tokens:
                # No change, use compact format
                if self.verbosity != "verbose":
                    self._write_line(f"💭 Memory unchanged: {tokens} tokens", "MEM")
                    return

        # Full format for first time or changes
        self._write_line(f"💭 Memory curated for {memory_type}:", "MEM")

        # Show delta if we have previous state
        if memory_type in self.last_memory_state:
            last = self.last_memory_state[memory_type]
            token_delta = tokens - last["tokens"]
            if token_delta != 0:
                delta_str = f"+{token_delta}" if token_delta > 0 else str(token_delta)
                self._write_line(f"   Total tokens: {tokens} ({delta_str})", "MEM")
            else:
                self._write_line(f"   Total tokens: {tokens}", "MEM")
        else:
            self._write_line(f"   Total tokens: {tokens}", "MEM")

        self._write_line(f"   Budget remaining: {budget_remaining}", "MEM")

        # Update state
        self.last_memory_state[memory_type] = current_state

    def log_tool_list(
        self, brain_name: str, tools: list[str], context: str = ""
    ) -> None:
        """Log available tools with intelligent summarization."""
        tool_set = set(tools)

        # If we've shown the full tool list recently, just show summary
        if (
            self.tool_list_shown_count >= self.repetition_threshold
            and tool_set == self.seen_tools
        ):
            if self.verbosity == "compact":
                self._write_line(
                    f"   ℹ️ Using standard tool set ({len(tools)} tools)", "TOOL"
                )
                return
            else:
                self._write_line(
                    f"   Available tools ({len(tools)} total, same as before)", "TOOL"
                )
                return

        # Show full list but track that we've shown it
        self._write_line(f"   Available tools ({len(tools)} tools):", "TOOL")

        if (
            self.verbosity == "verbose"
            or self.tool_list_shown_count < self.repetition_threshold
        ):
            # Show all tools
            for tool in tools:
                self._write_line(f"      - {tool}", "TOOL")
        else:
            # Show first 5 and last 2
            for tool in tools[:5]:
                self._write_line(f"      - {tool}", "TOOL")
            if len(tools) > 7:
                self._write_line(f"      ... ({len(tools) - 7} more tools) ...", "TOOL")
            for tool in tools[-2:]:
                self._write_line(f"      - {tool}", "TOOL")

        self.seen_tools = tool_set
        self.tool_list_shown_count += 1

    def log_task_list(self, task_summary: str, task_details: list[str]) -> None:
        """Log task list with change detection."""
        # Create hash of current state
        current_hash = self._hash_content(
            {"summary": task_summary, "details": task_details}
        )

        if current_hash == self.last_task_list_hash and self.verbosity != "verbose":
            self._write_line("   📋 Task list unchanged", "TASK")
            return

        # Show full task list
        self._write_line(f"   📋 Task list: {task_summary}", "TASK")
        if task_details and self.verbosity != "compact":
            for detail in task_details[:5]:  # Show max 5 tasks
                self._write_line(f"      {detail}", "TASK")
            if len(task_details) > 5:
                self._write_line(
                    f"      ... and {len(task_details) - 5} more tasks", "TASK"
                )

        self.last_task_list_hash = current_hash

    def log_agent_monologue(self, thought: str) -> None:
        """Log agent's internal monologue with smart formatting."""
        # Override parent method to add intelligence

        # Check for common repetitive patterns
        if "Module" in thought and ":" in thought:
            # Module transitions - always show but can be compact
            self._write_line(thought, "THINK")
        elif thought.startswith("   ") and self.verbosity == "compact":
            # Indented details - skip in compact mode unless important
            if any(
                keyword in thought.lower()
                for keyword in ["error", "failed", "found", "complete", "done"]
            ):
                self._write_line(thought, "THINK")
        else:
            # Normal thoughts
            self._write_line(thought, "THINK")

    def log_dspy_inputs(self, module_name: str, inputs: dict[str, Any]) -> None:
        """Log DSPy module inputs with intelligent summarization."""
        self._write_line(f"🔮 {module_name} inputs:", "DSPY")

        for key, value in inputs.items():
            if isinstance(value, str):
                # Truncate long strings
                if len(value) > 200 and self.verbosity != "verbose":
                    preview = value[:100] + "..." + value[-50:]
                    self._write_line(f"   {key}: {preview}", "DSPY")
                else:
                    self._write_line(f"   {key}: {value}", "DSPY")
            elif isinstance(value, list):
                self._write_line(f"   {key}: [{len(value)} items]", "DSPY")
            elif isinstance(value, dict):
                self._write_line(f"   {key}: {{{len(value)} keys}}", "DSPY")
            else:
                self._write_line(f"   {key}: {value}", "DSPY")

    def log_llm_call(
        self,
        prompt: str,
        response: str,
        model: str | None = None,
        tokens_used: dict[str, int] | None = None,
    ) -> None:
        """Log an LLM call with intelligent filtering of knowledge packs."""

        # Log the LLM call header
        if model:
            self._write_line(f"🤖 LLM Call ({model}):", "LLM")
        else:
            self._write_line("🤖 LLM Call:", "LLM")

        # Log token usage if available
        if tokens_used:
            usage_str = []
            if "input" in tokens_used:
                usage_str.append(f"in={tokens_used['input']}")
            if "output" in tokens_used:
                usage_str.append(f"out={tokens_used['output']}")
            if "total" in tokens_used:
                usage_str.append(f"total={tokens_used['total']}")
            if usage_str:
                self._write_line(f"   Tokens: {', '.join(usage_str)}", "LLM")

        # Process and filter the prompt
        filtered_prompt = self._filter_knowledge_packs(prompt)

        # Log prompt
        self._write_line("   === PROMPT ===", "LLM")
        self._format_and_write_text(filtered_prompt, prefix="   ")

        # Log response (usually much shorter, so less filtering needed)
        self._write_line("   === RESPONSE ===", "LLM")
        if len(response) > 1000 and self.verbosity == "compact":
            # For very long responses in compact mode, truncate
            truncated = response[:500] + "\n   ... [truncated] ...\n" + response[-300:]
            self._format_and_write_text(truncated, prefix="   ")
        else:
            self._format_and_write_text(response, prefix="   ")
        self._write_line("   === END LLM CALL ===", "LLM")

    def _filter_knowledge_packs(self, prompt: str) -> str:
        """Filter knowledge pack content based on verbosity."""
        if self.verbosity == "verbose":
            return prompt  # Show everything in verbose mode

        lines = prompt.split("\n")
        filtered_lines = []
        in_knowledge_pack = False
        knowledge_pack_count = 0
        pack_name = ""

        for i, line in enumerate(lines):
            # Detect knowledge pack boundaries
            if (
                "Knowledge Pack:" in line
                or "## Knowledge Pack" in line
                or ("# Knowledge" in line and "Pack" in line)
                or "expanded_knowledge:" in line
                or ("=====" in line and i > 0 and "Knowledge" in lines[i - 1])
            ):
                in_knowledge_pack = True
                knowledge_pack_count += 1
                pack_name = line.strip()

                if self.verbosity == "compact":
                    # In compact mode, just show count
                    filtered_lines.append(
                        f"   [Knowledge Pack #{knowledge_pack_count}: {pack_name}]"
                    )
                    filtered_lines.append("   [... content hidden in compact mode ...]")
                elif self.verbosity == "normal":
                    # In normal mode, just show header/pack_id
                    # Extract pack_id if present
                    pack_id = ""
                    if "pack_id:" in line:
                        pack_id = line.split("pack_id:")[1].strip().rstrip(")")
                    elif i + 1 < len(lines) and "pack_id:" in lines[i + 1]:
                        # Sometimes pack_id is on next line
                        pack_id = lines[i + 1].split("pack_id:")[1].strip().rstrip(")")

                    if pack_id:
                        filtered_lines.append(f"   [Knowledge Pack: {pack_id}]")
                    else:
                        filtered_lines.append(f"   [Knowledge Pack: {pack_name}]")
                    filtered_lines.append("   [... use pack_id to look up details ...]")
                else:  # verbose mode
                    # Show everything
                    filtered_lines.append(line)
            elif in_knowledge_pack and (
                ("---" in line and len(line.strip()) > 10)  # Section separator
                or "[I" in line  # Truncation marker
                or "[[" in line  # DSPy section marker
            ):
                # End of pack detected
                in_knowledge_pack = False
            elif in_knowledge_pack and self.verbosity in ["compact", "normal"]:
                # Skip content in compact and normal modes
                continue
            elif in_knowledge_pack and self.verbosity == "verbose":
                # Show everything in verbose mode
                filtered_lines.append(line)
            elif not in_knowledge_pack:
                # Regular content, always show
                filtered_lines.append(line)

        # Add summary at the end if we filtered content
        if knowledge_pack_count > 0 and self.verbosity != "verbose":
            filtered_lines.append(
                f"\n   [Filtered {knowledge_pack_count} knowledge packs]"
            )

        return "\n".join(filtered_lines)

    def _format_and_write_text(self, text: str, prefix: str = "") -> None:
        """Format and write multi-line text with proper indentation.

        Override to ensure we use our filtered text properly.
        """
        # For LLM prompts, the text should already be filtered by our log_llm_call
        # Just call parent implementation
        super()._format_and_write_text(text, prefix)
