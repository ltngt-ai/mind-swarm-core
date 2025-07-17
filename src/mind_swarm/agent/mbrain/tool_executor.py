"""Tool execution utilities for M-Brain modules.

Provides direct tool execution within DSPy pipelines without round trips.
"""

import asyncio
import time
from typing import Any

from mind_swarm.core.logging import get_logger

from .mbrain_journal import MBrainJournal
from .mbrain_state import MBrainState
from .types import ToolDefinition, ToolResult

logger = get_logger(__name__)


class ToolExecutor:
    """Executes tools directly within M-brain modules."""

    def __init__(
        self,
        available_tools: dict[str, ToolDefinition],
        mbrain_state: MBrainState,
        journal: MBrainJournal | None = None,
        current_brain: str | None = None,
        agent_id: str | None = None,
        subspace_name: str | None = None,
        agent_email: str | None = None,
        narrative_logger: Any | None = None,
    ):
        """Initialize tool executor."""
        self.available_tools = available_tools
        self.mbrain_state = mbrain_state
        self.journal = journal
        self.current_brain = current_brain
        self.agent_id = agent_id or "unknown"
        self.subspace_name = subspace_name
        self.agent_email = agent_email
        self.narrative_logger = narrative_logger

    async def execute_tool(
        self,
        tool_name: str,
        arguments: dict[str, object],
        timeout: float | None = None,
    ) -> ToolResult:
        """Execute a tool and return the result.

        Args:
            tool_name: Name of the tool to execute
            arguments: Arguments to pass to the tool
            timeout: Optional timeout in seconds

        Returns:
            ToolResult with success, result, error, and duration_ms
        """
        start_time = time.time()

        # Check if tool exists
        if tool_name not in self.available_tools:
            error = f"Tool '{tool_name}' not available"
            logger.error(error)
            duration_ms = (time.time() - start_time) * 1000
            result: ToolResult = {
                "success": False,
                "result": None,
                "error": error,
                "duration_ms": duration_ms,
            }

            # Record in journal
            if self.journal:
                self.journal.tool_executed(
                    brain_name=self.current_brain or "unknown",
                    tool_name=tool_name,
                    arguments=arguments,
                    result=result,
                    success=False,
                )

            # Log to narrative
            if hasattr(self, "narrative_logger") and self.narrative_logger:
                self.narrative_logger.log_tool_use(
                    self.current_brain or "unknown",
                    tool_name,
                    arguments,
                    f"ERROR: {error}",
                )

            return result

        tool = self.available_tools[tool_name]

        try:
            # Get the execute function
            execute_func = tool.get("execute_async")
            if not execute_func:
                raise ValueError(f"Tool '{tool_name}' has no execute_async function")

            # Create ToolContext for the tool
            from mind_swarm.tools.tool_context import ToolContext

            tool_context = ToolContext(
                agent_id=self.agent_id,
                project_id=self.subspace_name,
                agent_email=self.agent_email,
                agent_type="mbrain",
                metadata={"brain": self.current_brain},
            )

            # Execute with timeout if specified
            tool_result: object
            if timeout:
                tool_result = await asyncio.wait_for(
                    execute_func(tool_context, **arguments), timeout=timeout
                )
            else:
                tool_result = await execute_func(tool_context, **arguments)

            # Calculate duration
            duration_ms = (time.time() - start_time) * 1000

            # Wrap result
            wrapped_result: ToolResult = {
                "success": True,
                "result": tool_result,
                "error": None,
                "duration_ms": duration_ms,
            }

            # Record in state
            self.mbrain_state.add_tool_execution(
                tool_name=tool_name,
                arguments=arguments,
                result=tool_result,
                success=True,
                duration_ms=duration_ms,
            )

            # Record in journal
            if self.journal:
                self.journal.tool_executed(
                    brain_name=self.current_brain or "unknown",
                    tool_name=tool_name,
                    arguments=arguments,
                    result=tool_result,
                    success=True,
                    duration_ms=int(duration_ms),
                )

            logger.info(f"Tool '{tool_name}' executed successfully in {duration_ms}ms")

            # Log to narrative
            if self.narrative_logger:
                self.narrative_logger.log_tool_use(
                    self.current_brain or "unknown", tool_name, arguments, tool_result
                )

            return wrapped_result

        except asyncio.TimeoutError:
            error = f"Tool '{tool_name}' timed out after {timeout}s"
            logger.error(error)
            duration_ms = (time.time() - start_time) * 1000

            # Record failure
            timeout_result: ToolResult = {
                "success": False,
                "result": None,
                "error": error,
                "duration_ms": duration_ms,
            }

            self.mbrain_state.add_tool_execution(
                tool_name=tool_name,
                arguments=arguments,
                result=error,
                success=False,
                duration_ms=duration_ms,
            )

            if self.journal:
                self.journal.tool_executed(
                    brain_name=self.current_brain or "unknown",
                    tool_name=tool_name,
                    arguments=arguments,
                    result=timeout_result,
                    success=False,
                )

            # Log to narrative
            if self.narrative_logger:
                self.narrative_logger.log_tool_use(
                    self.current_brain or "unknown",
                    tool_name,
                    arguments,
                    f"TIMEOUT: {error}",
                )

            return timeout_result

        except Exception as e:
            error = f"Tool '{tool_name}' failed: {str(e)}"
            logger.error(error, exc_info=True)
            duration_ms = (time.time() - start_time) * 1000

            # Record failure
            error_result: ToolResult = {
                "success": False,
                "result": None,
                "error": error,
                "duration_ms": duration_ms,
            }

            self.mbrain_state.add_tool_execution(
                tool_name=tool_name,
                arguments=arguments,
                result=str(e),
                success=False,
                duration_ms=duration_ms,
            )

            if self.journal:
                self.journal.tool_executed(
                    brain_name=self.current_brain or "unknown",
                    tool_name=tool_name,
                    arguments=arguments,
                    result=error_result,
                    success=False,
                )

            # Log to narrative
            if self.narrative_logger:
                self.narrative_logger.log_tool_use(
                    self.current_brain or "unknown",
                    tool_name,
                    arguments,
                    f"ERROR: {error}",
                )

            return error_result

    def execute_tool_sync(
        self,
        tool_name: str,
        arguments: dict[str, object],
        timeout: float | None = None,
    ) -> ToolResult:
        """Synchronous wrapper for tool execution.

        Useful for DSPy modules that don't support async.
        """
        # Get or create event loop
        try:
            loop = asyncio.get_running_loop()
            # We're already in an async context
            raise RuntimeError(
                "Cannot call execute_tool_sync from async context. "
                "Use execute_tool instead."
            )
        except RuntimeError:
            # No running loop, create one
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(
                    self.execute_tool(tool_name, arguments, timeout)
                )
            finally:
                loop.close()

    def batch_execute_tools(
        self,
        executions: list[tuple[str, dict[str, object]]],
        max_concurrent: int = 5,
    ) -> list[ToolResult]:
        """Execute multiple tools concurrently.

        Args:
            executions: List of (tool_name, arguments) tuples
            max_concurrent: Maximum concurrent executions

        Returns:
            List of results in the same order as executions
        """

        async def _batch_execute() -> list[ToolResult]:
            semaphore = asyncio.Semaphore(max_concurrent)

            async def _execute_with_semaphore(
                tool_name: str, arguments: dict[str, object]
            ) -> ToolResult:
                async with semaphore:
                    return await self.execute_tool(tool_name, arguments)

            tasks = [
                _execute_with_semaphore(tool_name, arguments)
                for tool_name, arguments in executions
            ]

            return await asyncio.gather(*tasks)

        # Get or create event loop
        try:
            loop = asyncio.get_running_loop()
            # We're already in an async context
            raise RuntimeError(
                "Cannot call batch_execute_tools from async context. "
                "Use asyncio.gather with execute_tool instead."
            )
        except RuntimeError:
            # No running loop, create one
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                return loop.run_until_complete(_batch_execute())
            finally:
                loop.close()

    def get_available_tools(self) -> dict[str, ToolDefinition]:
        """Get all available tools.

        Returns:
            Dictionary of tool name to ToolDefinition
        """
        return self.available_tools


def create_tool_executor(
    brain_name: str,
    brain_tools: dict[str, ToolDefinition],
    mbrain_state: MBrainState,
    journal: MBrainJournal | None = None,
    agent_id: str | None = None,
    subspace_name: str | None = None,
    agent_email: str | None = None,
    narrative_logger: Any | None = None,
) -> ToolExecutor:
    """Create a tool executor for a specific brain.

    Args:
        brain_name: Name of the brain
        brain_tools: Available tools for this brain
        mbrain_state: M-brain state
        journal: Optional journal for logging
        agent_id: Agent ID for tool context
        subspace_name: Subspace name for tool context
        agent_email: Agent email for tool context
        narrative_logger: Narrative logger for tool execution

    Returns:
        Configured ToolExecutor instance
    """
    return ToolExecutor(
        available_tools=brain_tools,
        mbrain_state=mbrain_state,
        journal=journal,
        current_brain=brain_name,
        agent_id=agent_id,
        subspace_name=subspace_name,
        agent_email=agent_email,
        narrative_logger=narrative_logger,
    )
