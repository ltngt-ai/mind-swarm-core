"""Tool Execution for AI Loop.

This module handles tool call execution, strategy determination, and result formatting
for the AI Loop.
"""

import asyncio
import json
from typing import Any

from mind_swarm.agent.ai_execution.ai_config import AgentContext
from mind_swarm.core.logging import get_logger
from mind_swarm.services.service_registry import get_service_registry
from mind_swarm.services.training_data_service import TrainingDataService
from mind_swarm.tools.tool_context import ToolContext
from mind_swarm.tools.tool_registry import get_tool_registry

logger = get_logger(__name__)


class ToolExecutor:
    """Handles tool execution for AI responses."""

    def __init__(self, agent_context: AgentContext):
        """Initialize the tool executor.

        Args:
            agent_context: Required agent context containing project_id, agent_id, etc.
        """
        self.agent_context = agent_context
        self.tool_registry = get_tool_registry()

        # Get training data service if available
        service_registry = get_service_registry()
        self.training_service = service_registry.get(TrainingDataService)

    async def execute_tool_calls(
        self,
        tool_calls: list[dict[str, Any]],
        timeout: float = 120.0,
    ) -> list[Any]:
        """Execute tool calls and return results.

        Args:
            tool_calls: List of tool calls from AI response
            timeout: Timeout for tool execution in seconds

        Returns:
            List of tool execution results
        """
        if not tool_calls:
            return []

        # Determine execution strategy
        strategy = self._determine_tool_strategy(tool_calls)

        if strategy == "sequential":
            return await self._execute_sequential(tool_calls, timeout)
        else:
            return await self._execute_parallel(tool_calls, timeout)

    def _determine_tool_strategy(self, tool_calls: list[dict[str, Any]]) -> str:
        """Determine the best execution strategy for tool calls.

        Some models require sequential execution due to ID issues.

        Args:
            tool_calls: List of tool calls

        Returns:
            'sequential' or 'parallel'
        """
        # Check for duplicate IDs which indicate sequential requirement
        tool_ids = [tc.get("id") for tc in tool_calls if tc.get("id")]
        if len(tool_ids) != len(set(tool_ids)):
            logger.debug("Duplicate tool IDs detected, using sequential execution")
            return "sequential"

        # Default to parallel for better performance
        return "parallel"

    async def _execute_sequential(
        self,
        tool_calls: list[dict[str, Any]],
        timeout: float,
    ) -> list[Any]:
        """Execute tools sequentially.

        Args:
            tool_calls: List of tool calls
            timeout: Timeout for each tool

        Returns:
            List of results
        """
        results = []

        for tool_call in tool_calls:
            try:
                result = await self._execute_single_tool(tool_call, timeout)
                results.append(result)
            except Exception as e:
                logger.error(f"Error executing tool {tool_call.get('id')}: {e}")
                results.append({"tool_call_id": tool_call.get("id"), "error": str(e)})

        return results

    async def _execute_parallel(
        self,
        tool_calls: list[dict[str, Any]],
        timeout: float,
    ) -> list[Any]:
        """Execute tools in parallel.

        Args:
            tool_calls: List of tool calls
            timeout: Timeout for all tools

        Returns:
            List of results
        """
        tasks = []

        for tool_call in tool_calls:
            task = self._execute_single_tool(tool_call, timeout)
            tasks.append(task)

        # Execute all tools in parallel
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Convert exceptions to error results
        processed_results: list[dict[str, Any]] = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                error_result: dict[str, Any] = {
                    "tool_call_id": tool_calls[i].get("id"),
                    "error": str(result),
                }
                processed_results.append(error_result)
            else:
                # Result is already a proper dict from _execute_single_tool
                processed_results.append(result)  # type: ignore[arg-type]

        return processed_results

    async def _execute_single_tool(
        self,
        tool_call: dict[str, Any],
        timeout: float,
    ) -> dict[str, Any]:
        """Execute a single tool call.

        Args:
            tool_call: Tool call specification
            timeout: Execution timeout

        Returns:
            Tool execution result
        """
        tool_id = tool_call.get("id", "unknown")
        function = tool_call.get("function", {})
        tool_name = function.get("name", "")
        arguments_str = function.get("arguments", "{}")

        # Check for missing function name
        if not tool_name:
            logger.error(f"[Tool {tool_id}] Missing function name")
            return {
                "tool_call_id": tool_id,
                "error": f"Missing function name for tool call {tool_id}",
            }

        # Log execution start
        logger.debug(f"[Tool {tool_id}] Executing {tool_name}")

        try:
            # Parse arguments
            try:
                arguments = json.loads(arguments_str)
            except json.JSONDecodeError as e:
                logger.error(f"[Tool {tool_id}] Invalid JSON arguments: {e}")
                return {
                    "tool_call_id": tool_id,
                    "error": f"Invalid JSON arguments: {e}",
                }

            # Get tool from registry
            tool = self.tool_registry.get_tool(tool_name)
            if not tool:
                logger.error(f"[Tool {tool_id}] Tool not found: {tool_name}")
                return {
                    "tool_call_id": tool_id,
                    "error": f"Tool not found: {tool_name}",
                }

            # Log tool use to narrative
            narrative_logger = self.agent_context.get("narrative_logger")
            # Agent context MUST have agent_id
            assert (
                "agent_id" in self.agent_context
            ), "agent_id is required in agent_context"

            if narrative_logger:
                narrative_logger.log_tool_use(
                    agent_id=self.agent_context["agent_id"],
                    tool_name=tool_name,
                    purpose="",  # No specific purpose provided
                    args=arguments,
                    agent_name=str(self.agent_context.get("agent_name", "")) or None,
                )

            # Set tool context - convert AgentContext to ToolContext
            tool_context = ToolContext.from_agent_context(self.agent_context)

            # Get execute_async function from dict-based tool
            execute_async = tool.get("execute_async")
            if not execute_async:
                raise ValueError(f"Tool '{tool_name}' has no execute_async function")

            # Check if we should wrap with training data collection
            if (
                self.training_service
                and self.agent_context.get("agent_type") == "project_foreman"
                and self.agent_context.get("project_id")
            ):
                # Wrap the tool for training data collection
                execute_async = self.training_service.create_tool_wrapper(
                    execute_async,
                    tool_name=tool_name,
                    agent_type="project_foreman",
                    extract_reasoning=self._extract_reasoning_from_context,
                )

            # Execute with timeout - pass context as first parameter
            result = await asyncio.wait_for(
                execute_async(tool_context, **arguments), timeout=timeout
            )

            # Log success to narrative
            if narrative_logger:
                narrative_logger.log_tool_result(
                    agent_id=self.agent_context["agent_id"],
                    tool_name=tool_name,
                    success=True,
                    result=result,
                    agent_name=str(self.agent_context.get("agent_name", "")) or None,
                )

            return {"tool_call_id": tool_id, "output": result}

        except asyncio.TimeoutError:
            logger.error(f"[Tool {tool_id}] Timeout after {timeout}s")
            error_msg = f"Tool execution timed out after {timeout} seconds"
            # Log failure to narrative
            narrative_logger = self.agent_context.get("narrative_logger")
            if narrative_logger:
                narrative_logger.log_tool_result(
                    agent_id=self.agent_context["agent_id"],
                    tool_name=tool_name,
                    success=False,
                    result=error_msg,
                    agent_name=str(self.agent_context.get("agent_name", "")) or None,
                )
            return {
                "tool_call_id": tool_id,
                "error": error_msg,
            }
        except Exception as e:
            logger.error(f"[Tool {tool_id}] Execution error: {e}", exc_info=True)
            # Log failure to narrative
            narrative_logger = self.agent_context.get("narrative_logger")
            if narrative_logger:
                narrative_logger.log_tool_result(
                    agent_id=self.agent_context["agent_id"],
                    tool_name=tool_name,
                    success=False,
                    result=str(e),
                    agent_name=str(self.agent_context.get("agent_name", "")) or None,
                )

            return {"tool_call_id": tool_id, "error": str(e)}

    def _extract_reasoning_from_context(self, context: dict[str, Any]) -> str | None:
        """Extract reasoning from the agent context.

        Looks for reasoning in various places in the context.
        """
        # Handle both dict and object contexts
        if hasattr(context, "__dict__"):
            # Object context - check attributes
            if hasattr(context, "reasoning"):
                return str(context.reasoning)
            if hasattr(context, "last_monologue"):
                return str(context.last_monologue)
            if hasattr(context, "conversation") and isinstance(
                context.conversation, list
            ):
                for msg in reversed(context.conversation[-5:]):
                    if isinstance(msg, dict) and msg.get("role") == "assistant":
                        content = msg.get("content", "")
                        if (
                            "because" in content.lower()
                            or "reasoning:" in content.lower()
                        ):
                            return str(content)
        else:
            # Dictionary context
            if "reasoning" in context:
                return str(context["reasoning"])
            if "last_monologue" in context:
                return str(context["last_monologue"])
            if "conversation" in context and isinstance(context["conversation"], list):
                for msg in reversed(context["conversation"][-5:]):
                    if isinstance(msg, dict) and msg.get("role") == "assistant":
                        content = msg.get("content", "")
                        if (
                            "because" in content.lower()
                            or "reasoning:" in content.lower()
                        ):
                            return str(content)

        return None
