"""Brain coordinator for M-Brain agents.

Orchestrates communication and coordination between multiple brains
in an M-Brain agent architecture.
"""

import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from mind_swarm.agent.ai_execution.ai_loop import AILoop
from mind_swarm.agent.memory.agent_context import AgentContext
from mind_swarm.agent.memory.hierarchical_memory import EventType, HierarchicalMemory
from mind_swarm.communication.mailbox import Mail

from .brain_config import BrainRole, MBrainConfig

logger = logging.getLogger(__name__)


class BrainInterface(Protocol):
    """Protocol for brain instances that can be coordinated."""

    role: BrainRole

    async def process_request(
        self,
        request: str,
        context: dict[str, Any],
        shared_memory: dict[str, Any],
    ) -> dict[str, Any]:
        """Process a request with given context and shared memory."""
        ...

    async def wake(self) -> None:
        """Wake the brain for processing."""
        ...

    async def sleep(self) -> None:
        """Put the brain to sleep."""
        ...


@dataclass
class BrainMessage:
    """Message passed between brains."""

    from_role: BrainRole
    to_role: BrainRole
    message_type: str  # "context_request", "task_delegation", "feedback", etc.
    content: dict[str, Any]
    request_id: str | None = None


@dataclass
class SharedWorkingMemory:
    """Shared memory accessible by all brains."""

    # Current task context
    current_task: str | None = None
    task_progress: dict[str, Any] = field(default_factory=dict)

    # Knowledge brain findings
    relevant_context: list[dict[str, Any]] = field(default_factory=list)
    knowledge_summary: str | None = None

    # Doer brain state
    tools_used: list[str] = field(default_factory=list)
    task_outputs: list[Any] = field(default_factory=list)

    # Inter-brain messages
    pending_messages: list[BrainMessage] = field(default_factory=list)

    # Memory limit management
    def add_context(self, context_item: dict[str, Any], limit: int = 10) -> None:
        """Add context item with size limit."""
        self.relevant_context.append(context_item)
        if len(self.relevant_context) > limit:
            self.relevant_context = self.relevant_context[-limit:]

    def clear_task_data(self) -> None:
        """Clear task-specific data between tasks."""
        self.current_task = None
        self.task_progress.clear()
        self.tools_used.clear()
        self.task_outputs.clear()
        # Keep knowledge findings for continuity


class BrainCoordinator:
    """Coordinates multiple brains in an M-Brain agent."""

    def __init__(
        self,
        config: MBrainConfig,
        agent_context: AgentContext,
    ):
        self.config = config
        self.agent_context = agent_context
        self.brains: dict[BrainRole, Any] = {}  # Will contain BrainDSPyAILoop instances
        self.shared_memory = SharedWorkingMemory()
        self._feedback_loops = 0

        # Initialize hierarchical memory
        self.hierarchical_memory = HierarchicalMemory()

        # Make sure agent_id is accessible via get()
        if hasattr(agent_context, "agent_id") and agent_context.agent_id:
            agent_context._context["agent_id"] = agent_context.agent_id

        # Store hierarchical memory in agent context for tools to access
        agent_context._context["hierarchical_memory"] = self.hierarchical_memory

    def register_brain(self, role: BrainRole, brain: AILoop) -> None:
        """Register a brain instance."""
        if role not in self.config.brains:
            raise ValueError(f"Brain role {role} not in configuration")
        self.brains[role] = brain
        logger.info(f"Registered {role.value} brain")

    async def process_mail(self, mail: Mail) -> str | None:
        """Process incoming mail using all brains."""
        logger.info(f"BrainCoordinator processing mail from {mail.from_address}")

        # Get narrative logger if available
        narrative_logger = self.agent_context.get("narrative_logger")

        # Reset feedback loop counter
        self._feedback_loops = 0

        # Clear previous task data
        self.shared_memory.clear_task_data()
        self.shared_memory.current_task = mail.body

        # Set task in hierarchical memory working context
        self.hierarchical_memory.working.set_task(mail.body)

        # Log brain summary if using enhanced logger
        if narrative_logger and hasattr(narrative_logger, "log_brain_summary"):
            narrative_logger.log_brain_summary(
                self.agent_context.get("agent_id", "unknown"), self.get_brain_states()
            )

        # Wake brains in priority order
        await self._wake_brains_by_priority()

        try:
            # Phase 1: Knowledge brain processes first
            if BrainRole.KNOWLEDGE in self.brains:
                if narrative_logger and hasattr(narrative_logger, "log_brain_phase"):
                    narrative_logger.log_brain_phase(
                        self.agent_context.get("agent_id", "unknown"),
                        "Context Curation",
                        BrainRole.KNOWLEDGE,
                    )
                await self._knowledge_phase(mail)

            # Log transition between brains
            if (
                BrainRole.KNOWLEDGE in self.brains
                and BrainRole.DOER in self.brains
                and narrative_logger
                and hasattr(narrative_logger, "log_brain_transition")
            ):
                narrative_logger.log_brain_transition(
                    self.agent_context.get("agent_id", "unknown"),
                    BrainRole.KNOWLEDGE,
                    BrainRole.DOER,
                )

            # Phase 2: Doer brain executes with curated context
            if BrainRole.DOER in self.brains:
                if narrative_logger and hasattr(narrative_logger, "log_brain_phase"):
                    narrative_logger.log_brain_phase(
                        self.agent_context.get("agent_id", "unknown"),
                        "Task Execution",
                        BrainRole.DOER,
                    )
                response = await self._doer_phase(mail)

                # Log task completion to hierarchical memory
                if response:
                    self.hierarchical_memory.events.log_task_completed(
                        task=mail.body,
                        results={
                            "response": response[:200] + "..."
                            if len(response) > 200
                            else response,
                            "iterations": self._feedback_loops,
                            "tools_used": [
                                tr.tool_name
                                for tr in self.hierarchical_memory.working.tool_results
                            ],
                        },
                    )

                return response

            # Fallback if no doer brain
            return "No doer brain available to process request"

        finally:
            # Put all brains to sleep
            await self._sleep_all_brains()

    async def _wake_brains_by_priority(self) -> None:
        """Wake brains in priority order."""
        sorted_brains = sorted(
            self.config.brains.items(), key=lambda x: x[1].wake_priority
        )

        narrative_logger = self.agent_context.get("narrative_logger")

        for role, config in sorted_brains:
            if role in self.brains:
                logger.info(
                    f"Waking {role.value} brain (priority {config.wake_priority})"
                )

                # Log brain awakening
                if narrative_logger and hasattr(
                    narrative_logger, "log_brain_awakening"
                ):
                    narrative_logger.log_brain_awakening(
                        self.agent_context.get("agent_id", "unknown"),
                        role,
                        f"Priority {config.wake_priority}",
                    )

                await self.brains[role].wake()

    async def _sleep_all_brains(self) -> None:
        """Put all brains to sleep."""
        for role, brain in self.brains.items():
            logger.info(f"Putting {role.value} brain to sleep")
            await brain.sleep()

    async def _knowledge_phase(self, mail: Mail) -> None:
        """Knowledge brain phase - curate context."""
        logger.info("Starting knowledge brain phase")

        knowledge_brain = self.brains[BrainRole.KNOWLEDGE]

        # Process through the knowledge brain's AI loop

        # Create a context provider for the knowledge brain
        knowledge_context = self.agent_context

        # Store doer brain's tools in context so knowledge brain can see them for planning
        if BrainRole.DOER in self.brains:
            doer_brain = self.brains[BrainRole.DOER]
            if hasattr(doer_brain, "agent_context"):
                doer_agent = doer_brain.agent_context.get("agent")
                doer_tool_sets = doer_brain.agent_context.get("brain_tool_sets")
                if (
                    doer_agent
                    and doer_tool_sets
                    and hasattr(doer_agent, "_get_brain_tools")
                ):
                    doer_tools = doer_agent._get_brain_tools(doer_tool_sets)
                    # Store doer tools in knowledge brain's context
                    knowledge_brain.agent_context["doer_brain_tools"] = doer_tools
                    logger.debug(
                        f"Knowledge brain can see {len(doer_tools) if doer_tools else 0} doer brain tools for planning"
                    )

        # Process the request - knowledge brain will use its own tools
        result = await knowledge_brain.process_with_context(
            message=f"Understand the intent and curate practical context for this task: {mail.body}",
            context_provider=knowledge_context,
            store_messages=False,  # Don't pollute main conversation
            # Don't pass tools - let knowledge brain use its own filtered tools
        )

        # Parse the structured response from knowledge brain
        if result and isinstance(result, dict) and "response" in result:
            response_text = result["response"]

            # Extract all structured fields from the knowledge brain response
            # The knowledge brain pipeline formats this in a specific way
            curated_context = ""
            execution_hints = ""
            priority_tools = ""

            if "## Curated Context" in response_text:
                parts = response_text.split("## Curated Context")[1].split(
                    "## Execution Hints"
                )
                curated_context = parts[0].strip() if parts else ""

            if "## Execution Hints" in response_text:
                parts = response_text.split("## Execution Hints")[1].split(
                    "## Priority Tools"
                )
                execution_hints = parts[0].strip() if parts else ""

            if "## Priority Tools" in response_text:
                parts = response_text.split("## Priority Tools")[1]
                priority_tools = parts.strip() if parts else ""

            # Store in shared memory for the coordinator
            self.shared_memory.knowledge_summary = curated_context

            # Store structured data for the doer brain to access
            self.shared_memory.task_progress["curated_context"] = curated_context
            self.shared_memory.task_progress["execution_hints"] = execution_hints
            self.shared_memory.task_progress["priority_tools"] = priority_tools

            # Store as context item
            self.shared_memory.add_context(
                {"source": "knowledge_brain", "content": response_text},
                limit=self.config.memory_size_limit,
            )

            # Update hierarchical memory with curated context
            self.hierarchical_memory.working.curated_context = curated_context

            # Log knowledge acquisition event
            self.hierarchical_memory.events.log_event(
                EventType.KNOWLEDGE_ACQUIRED,
                f"Knowledge brain curated context for: {mail.body[:100]}...",
                details={
                    "curated_context_size": len(curated_context),
                    "execution_hints": execution_hints,
                    "priority_tools": priority_tools,
                },
            )

        logger.info("Knowledge brain completed context curation")

    async def _doer_phase(self, mail: Mail) -> str | None:
        """Doer brain phase - execute task with curated context."""
        logger.info("Starting doer brain phase")

        doer_brain = self.brains[BrainRole.DOER]

        while self._feedback_loops < self.config.max_feedback_loops:
            # Inject curated context into the doer brain's context
            doer_context = self.agent_context

            # Add curated context to the conversation
            if self.shared_memory.knowledge_summary:
                # Create a synthetic message with curated context
                curated_message = f"""[Knowledge Brain Context]
{self.shared_memory.knowledge_summary}

[Task]
{mail.body}"""
            else:
                curated_message = mail.body

            # Inject knowledge brain outputs into doer brain's context
            if hasattr(doer_brain, "agent_context"):
                # Pass the structured outputs from knowledge brain
                doer_brain.agent_context[
                    "curated_context"
                ] = self.shared_memory.task_progress.get("curated_context", "")
                doer_brain.agent_context[
                    "execution_hints"
                ] = self.shared_memory.task_progress.get("execution_hints", "")
                doer_brain.agent_context[
                    "priority_tools"
                ] = self.shared_memory.task_progress.get("priority_tools", "")

            # Process through doer brain
            result = await doer_brain.process_with_context(
                message=curated_message,
                context_provider=doer_context,
                store_messages=True,
            )

            # Check if doer needs more information
            if result and isinstance(result, dict):
                response_text = result.get("response", "")

                # Check for special "NEED_MORE_INFO" signal
                if response_text.startswith("NEED_MORE_INFO:"):
                    self._feedback_loops += 1
                    logger.info(
                        f"Doer requesting more info (loop {self._feedback_loops})"
                    )

                    # Extract what info is needed
                    info_needed = response_text.replace("NEED_MORE_INFO:", "").strip()

                    # Log feedback loop
                    narrative_logger = self.agent_context.get("narrative_logger")
                    if narrative_logger and hasattr(
                        narrative_logger, "log_feedback_loop"
                    ):
                        narrative_logger.log_feedback_loop(
                            self.agent_context.get("agent_id", "unknown"),
                            self._feedback_loops,
                            info_needed,
                        )

                    # Send feedback to knowledge brain
                    if BrainRole.KNOWLEDGE in self.brains:
                        await self._request_more_context(info_needed)
                        continue

                # Normal response
                self.shared_memory.task_outputs.append(response_text)
                return response_text or ""

            break

        # Max feedback loops reached
        logger.warning(f"Max feedback loops ({self.config.max_feedback_loops}) reached")
        return self._compile_partial_response()

    async def _request_more_context(self, info_needed: str) -> None:
        """Request more context from knowledge brain."""
        knowledge_brain = self.brains[BrainRole.KNOWLEDGE]

        # Create a more specific request for the knowledge brain
        specific_request = f"""Find specific information about: {info_needed}

Original task: {self.shared_memory.current_task}

Current context summary: {self.shared_memory.knowledge_summary if self.shared_memory.knowledge_summary else 'None'}"""

        # Process through knowledge brain
        result = await knowledge_brain.process_with_context(
            message=specific_request,
            context_provider=self.agent_context,
            store_messages=False,
        )

        # Add new context to shared memory
        if result and isinstance(result, dict) and "response" in result:
            response_text = result["response"]

            # Extract additional context
            if "## Curated Context" in response_text:
                parts = response_text.split("## Curated Context")[1].split(
                    "## Execution Hints"
                )
                additional_context = parts[0].strip() if parts else response_text

                # Update knowledge summary
                current_summary = self.shared_memory.knowledge_summary or ""
                self.shared_memory.knowledge_summary = (
                    current_summary + "\n\n[Additional Context]\n" + additional_context
                )

            # Store as new context item
            self.shared_memory.add_context(
                {"source": "knowledge_brain_feedback", "content": response_text},
                limit=self.config.memory_size_limit,
            )

    def _compile_partial_response(self) -> str:
        """Compile partial response from outputs."""
        if self.shared_memory.task_outputs:
            return " ".join(str(output) for output in self.shared_memory.task_outputs)
        return "Unable to complete task within feedback limit"

    def get_brain_states(self) -> dict[str, Any]:
        """Get current state of all brains for debugging."""
        states = {}
        for role, _ in self.brains.items():
            states[role.value] = {
                "registered": True,
                "config": self.config.brains[role],
                # Add more state info as needed
            }
        return states
