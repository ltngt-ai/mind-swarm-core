"""M-Brain executor for orchestrating multi-brain agents.

This executor manages the execution flow between different brains,
handles transitions, and coordinates the overall M-brain behavior.
"""

from enum import Enum
from pathlib import Path
from typing import Any, cast

import dspy

from mind_swarm.agent.ai_execution.api_key_utils import load_api_key
from mind_swarm.agent.mbrain.mbrain_memory import MBrainMemoryCurator
from mind_swarm.agent.mbrain.mbrain_narrative_logger import MBrainNarrativeLogger
from mind_swarm.agent.mbrain.mbrain_pipeline import MBrainPipeline
from mind_swarm.agent.memory.hierarchical_memory import HierarchicalMemory
from mind_swarm.core.logging import get_logger
from mind_swarm.tools.tool_registry import get_tool_registry

from .brain_channel import BrainChannel
from .mbrain_journal import MBrainJournal
from .mbrain_registry import MBrainConfig
from .mbrain_state import MBrainState
from .tool_executor import create_tool_executor

logger = get_logger(__name__)


class BrainDecision(Enum):
    """Decision types a brain can make."""

    CONTINUE = "continue"  # Continue with same brain
    TRANSITION = "transition"  # Transition to another brain
    COMPLETE = "complete"  # Task complete

    @classmethod
    def from_str(cls, value: str) -> "BrainDecision":
        for member in cls:
            if member.value == value:
                return member
        raise ValueError(f"Unknown BrainDecision: {value}")


class BrainContext:
    """Execution context for a single brain."""

    def __init__(
        self,
        brain_name: str,
        brain_config: dict[str, Any],
        mbrain_state: MBrainState,
        pipeline: MBrainPipeline,
        tools: dict[str, Any],
        journal: MBrainJournal,
        channel: BrainChannel,
        narrative_logger: MBrainNarrativeLogger,
    ):
        """Initialize brain context."""
        self.brain_name = brain_name
        self.brain_config = brain_config
        self.mbrain_state = mbrain_state
        self.pipeline = pipeline
        self.tools = tools
        self.journal = journal
        self.channel = channel
        self.narrative_logger = narrative_logger

    async def execute(self, mail_content: str) -> tuple[BrainDecision, str | None, str]:
        """Execute the brain's pipeline.

        Args:
            mail_content: JSON formatted mail batch

        Returns:
            Tuple of (decision, next_brain, response)
        """
        # Log brain activation
        if self.journal:
            self.journal.brain_activated(
                brain_name=self.brain_name,
                message=f"Processing mail batch: {mail_content[:100]}...",
                context={"mail_length": len(mail_content)},
            )

        # Execute the pipeline
        result = await self.pipeline.execute(mail_content)

        # Extract decision from result
        response = result.get("response", "")

        # M-brain modules should return decision in their response
        # For now, default to COMPLETE since we're processing mail
        decision_str = "complete"
        next_brain = None

        # Check if the response indicates a transition or continuation
        if isinstance(response, dict):
            decision_str = response.get("decision", "complete")
            next_brain = response.get("next_brain", None)
            # Get the actual text response
            response = response.get("message", str(response))

        decision = BrainDecision.from_str(decision_str)

        # Log brain decision
        if self.journal:
            self.journal.brain_decision(
                brain_name=self.brain_name,
                decision=decision.value,
                next_brain=next_brain,
                reasoning=response[:200] if response else "",
                context={
                    "decision": decision_str,
                    "result_context": result.get("context", {}),
                },
            )

        return decision, next_brain, response


class MBrainExecutor:
    """Orchestrates M-brain execution."""

    def __init__(
        self,
        mbrain_config: MBrainConfig,
        project_id: str,
        agent_id: str,
        runtime_paths: list[str],
        api_key: str = "",
    ):
        """Initialize M-brain executor."""
        self.mbrain_config = mbrain_config
        self.project_id = project_id
        self.agent_id = agent_id
        self.runtime_paths = [Path(p) for p in runtime_paths] if runtime_paths else []
        self.api_key = api_key

        # Generate agent email
        from mind_swarm.communication.mailbox import make_email_address

        self.agent_email = make_email_address(agent_id, project_id)

        # State and brains will be initialized in setup
        self.state: MBrainState | None = None
        self.journal: MBrainJournal | None = None
        self.channel: BrainChannel | None = None
        self.brains: dict[str, BrainContext] = {}
        self.current_brain: str | None = None

        logs_to = mbrain_config.metadata.get("logs_to", "mbrain_agents")
        self.narrative_logger = MBrainNarrativeLogger(
            agent_id=agent_id, project_id=project_id, logs_to=logs_to
        )

    async def setup(self) -> None:
        """Setup the M-brain executor."""
        # Initialize hierarchical memory if available
        hierarchical_memory = None
        if hasattr(self, "hierarchical_memory"):
            hierarchical_memory = self.hierarchical_memory

        # Create hierarchical memory if not provided
        if not hierarchical_memory:
            hierarchical_memory = HierarchicalMemory()

        # Create memory curator
        memory_curator = MBrainMemoryCurator(hierarchical_memory)

        # Get default model from config for context size
        default_model = (
            self.mbrain_config.default_ai_config.get("model")
            if self.mbrain_config.default_ai_config
            else None
        )

        # Initialize state with memory systems and model info
        self.state = MBrainState(
            memory_curator=memory_curator,
            hierarchical_memory=hierarchical_memory,
            model_name=default_model,
        )

        # Initialize journal
        self.journal = MBrainJournal(self.project_id, self.agent_id)

        # Initialize brain channel
        self.channel = BrainChannel()

        # Create brain contexts
        await self._create_brain_contexts()

        # Set starting brain
        self.current_brain = self.mbrain_config.starting_brain
        self.state.current_brain = self.current_brain

        # Log expanded static memory
        if self.narrative_logger:
            self.narrative_logger.log_info("")
            self.narrative_logger.log_info("📚 Brain Static Memory (after expansion):")
            for brain_name, brain_context in self.brains.items():
                brain_config = self.mbrain_config.brains[brain_name]
                static_memory = brain_config.get("static_memory", {})

                # Get the static memory from the pipeline which has the expanded knowledge
                if hasattr(brain_context.pipeline, "static_memory"):
                    static_memory = brain_context.pipeline.static_memory

                self.narrative_logger.log_info(f"   [{brain_name}]:")
                for key, value in static_memory.items():
                    if isinstance(value, list):
                        self.narrative_logger.log_info(
                            f"      {key}: {', '.join(value)}"
                        )
                    else:
                        self.narrative_logger.log_info(f"      {key}: {value}")
            self.narrative_logger.log_info("")

        logger.info(
            f"M-brain executor setup complete with {len(self.brains)} brains, "
            f"starting with '{self.current_brain}'"
        )

        # ASSERT and let the type system know this must be non None now
        assert self.state is not None, "MBrainExecutor.state not initialized"
        assert self.journal is not None, "MBrainExecutor.journal not initialized"
        assert self.channel is not None, "MBrainExecutor.channel not initialized"
        assert self.brains, "MBrainExecutor.brains is empty"
        assert self.current_brain is not None, "MBrainExecutor.current_brain not set"

    async def _create_brain_contexts(self) -> None:
        """Create contexts for all configured brains."""

        tool_registry = get_tool_registry()
        all_tools = tool_registry.get_all_tools()

        # First pass: collect all tools for each brain
        # This allows knowledge brain to know what tools other brains have
        from .types import ToolDefinition

        all_brain_tools: dict[str, dict[str, ToolDefinition]] = {}

        for brain_name, brain_config in self.mbrain_config.brains.items():
            brain_tool_sets = brain_config.get("tool_sets", [])
            brain_tools: dict[str, ToolDefinition] = {}

            if brain_tool_sets:
                from pathlib import Path

                for tool_name, tool in all_tools.items():
                    source_path = tool.get("_source_path", "")
                    if source_path:
                        tool_dir = Path(source_path).parent.name
                        if tool_dir in brain_tool_sets:
                            brain_tools[tool_name] = cast(ToolDefinition, tool)

            all_brain_tools[brain_name] = brain_tools

        # Log brain configuration summary
        if self.narrative_logger:
            self.narrative_logger.log_info("🧠 M-Brain Configuration:")
            self.narrative_logger.log_info(
                f"   Starting brain: {self.mbrain_config.starting_brain}"
            )

            # Log model configuration and memory budget
            if self.state and self.state.model_name:
                self.narrative_logger.log_info("")
                self.narrative_logger.log_info("🤖 Model Configuration:")
                self.narrative_logger.log_info(f"   Model: {self.state.model_name}")
                self.narrative_logger.log_info(
                    f"   Context Length: {self.state.context_length:,} tokens"
                )
                self.narrative_logger.log_info("")
                self.narrative_logger.log_info("💾 Memory Budget (Percentages):")
                budget = self.state.memory_budget
                self.narrative_logger.log_info(
                    f"   System: {budget.system_percent}% ({budget.system_tokens:,} tokens)"
                )
                self.narrative_logger.log_info(
                    f"   Critical: {budget.critical_percent}% ({budget.critical_tokens:,} tokens)"
                )
                self.narrative_logger.log_info(
                    f"   Important: {budget.important_percent}% ({budget.important_tokens:,} tokens)"
                )
                self.narrative_logger.log_info(
                    f"   Supplemental: {budget.supplemental_percent}% ({budget.supplemental_tokens:,} tokens)"
                )
                self.narrative_logger.log_info(
                    f"   Archival: {budget.archival_percent}% ({budget.archival_tokens:,} tokens)"
                )

            self.narrative_logger.log_info("")

            # Log static memory for each brain (before expansion)
            self.narrative_logger.log_info("📚 Brain Static Memory (before expansion):")
            for brain_name, brain_config in self.mbrain_config.brains.items():
                static_memory = brain_config.get("static_memory", {})
                self.narrative_logger.log_info(f"   [{brain_name}]:")
                for key, value in static_memory.items():
                    if isinstance(value, list):
                        self.narrative_logger.log_info(
                            f"      {key}: {', '.join(value)}"
                        )
                    else:
                        self.narrative_logger.log_info(f"      {key}: {value}")
            self.narrative_logger.log_info("")

            # Log brain tools summary
            self.narrative_logger.log_info("🔧 Brain Tools Summary:")
            for brain_name, tools in all_brain_tools.items():
                tool_names = list(tools.keys())
                self.narrative_logger.log_info(
                    f"   {brain_name}: {len(tools)} tools - {', '.join(tool_names[:5])}"
                    + (" ..." if len(tool_names) > 5 else "")
                )
            self.narrative_logger.log_info("")  # Add blank line for readability

        # Second pass: create brain contexts with knowledge of all tools
        for brain_name, brain_config in self.mbrain_config.brains.items():
            # Get AI config for this brain
            ai_config = brain_config.get("ai_config", {})
            default_ai_config = self.mbrain_config.default_ai_config

            # Merge configs (brain-specific overrides default)
            model_id = ai_config.get("model", default_ai_config.get("model"))
            provider = ai_config.get(
                "provider", default_ai_config.get("provider", "openrouter")
            )
            temperature = ai_config.get(
                "temperature", default_ai_config.get("temperature", 0.5)
            )
            max_tokens = ai_config.get(
                "max_tokens", default_ai_config.get("max_tokens", 4096)
            )

            # Create a config dict that includes the passed API key
            config_with_key = {"api_key": self.api_key} if self.api_key else {}
            api_key = load_api_key(config_with_key)

            # DSPy LM is created directly - AIExecutionConfig not needed

            # Create DSPy LM (Language Model) directly
            # DSPy expects specific model names
            dspy_model = f"{provider}/{model_id}"
            lm = dspy.LM(
                model=dspy_model,
                api_key=api_key,
                temperature=temperature,
                max_tokens=max_tokens,
            )

            # Load brain modules
            brain_modules = []
            for module_path in brain_config.get("modules", []):
                try:
                    # Add runtime paths to sys.path for module loading
                    import sys

                    for runtime_path in self.runtime_paths:
                        dspy_modules_path = runtime_path / "dspy_modules"
                        if (
                            dspy_modules_path.exists()
                            and str(dspy_modules_path) not in sys.path
                        ):
                            sys.path.insert(0, str(dspy_modules_path))
                            logger.debug(f"Added {dspy_modules_path} to sys.path")

                    # Dynamic import of brain module
                    parts = module_path.split(".")
                    module_name = ".".join(parts[:-1])
                    class_name = parts[-1]

                    import importlib

                    module = importlib.import_module(module_name)
                    module_class = getattr(module, class_name)
                    brain_modules.append(module_class)

                except Exception as e:
                    logger.error(f"Failed to load module {module_path}: {e}")
                    raise

            # Get tools for this brain from the pre-collected set
            brain_tools = all_brain_tools[brain_name]

            # Get static memory from config
            static_memory = brain_config.get("static_memory", {})

            # Expand knowledge packs if specified
            knowledge_pack_ids = static_memory.get("knowledge_packs", [])
            if knowledge_pack_ids:
                from mind_swarm.services.knowledge_pack_service import (
                    get_knowledge_pack_service,
                )

                try:
                    knowledge_service = get_knowledge_pack_service()

                    # Log available packs
                    if self.narrative_logger:
                        available_packs = knowledge_service.list_pack_ids()
                        self.narrative_logger.log_info(
                            f"   Available knowledge packs: {len(available_packs)} - {', '.join(available_packs[:5])}"
                        )

                    expanded_knowledge = []
                    for pack_id in knowledge_pack_ids:
                        pack = knowledge_service.get_knowledge_pack(pack_id)
                        if pack:
                            # Use to_prompt_content which handles pre-explored sections
                            content = pack.to_prompt_content()
                            expanded_knowledge.append(content)
                        else:
                            if self.narrative_logger:
                                self.narrative_logger.log_info(
                                    f"   ⚠️ Knowledge pack '{pack_id}' not found in registry"
                                )

                    # Add expanded knowledge to static memory
                    if expanded_knowledge:
                        static_memory["expanded_knowledge"] = "\n\n".join(
                            expanded_knowledge
                        )
                        if self.narrative_logger:
                            self.narrative_logger.log_info(
                                f"   ✓ Loaded {len(expanded_knowledge)} knowledge packs for {brain_name}"
                            )
                except Exception as e:
                    if self.narrative_logger:
                        self.narrative_logger.log_info(
                            f"   ⚠️ Failed to load knowledge packs: {str(e)}"
                        )

            # Create M-brain pipeline
            # self.state is guaranteed to be non-None here as it's set in setup()
            assert self.state is not None
            pipeline = MBrainPipeline(
                brain_name=brain_name,
                lm=lm,
                modules=brain_modules,
                mbrain_state=self.state,
                tools=brain_tools,
                tool_executor=create_tool_executor(
                    brain_name=brain_name,
                    brain_tools=brain_tools,
                    mbrain_state=self.state,
                    journal=self.journal,
                    agent_id=self.agent_id,
                    project_id=self.project_id,
                    agent_email=self.agent_email,
                    narrative_logger=self.narrative_logger,
                ),
                brain_channel=self.channel,
                narrative_logger=self.narrative_logger,
                all_brain_tools=all_brain_tools,  # Pass all brain tools
                static_memory=static_memory,  # Pass static memory
            )

            # Create brain context
            # At this point in _create_brain_contexts, journal and channel must exist
            assert self.journal is not None, "journal not initialized"
            assert self.channel is not None, "channel not initialized"
            brain_context = BrainContext(
                brain_name=brain_name,
                brain_config=brain_config,
                mbrain_state=self.state,  # Already asserted non-None above
                pipeline=pipeline,
                tools=brain_tools,
                journal=self.journal,
                channel=self.channel,
                narrative_logger=self.narrative_logger,
            )

            # Register brain with channel
            if self.channel:
                self.channel.register_brain(brain_name)

            self.brains[brain_name] = brain_context

            # Log final tool count to narrative
            if self.narrative_logger:
                self.narrative_logger.log_info(
                    f"   Total tools loaded for {brain_name}: {len(brain_tools)}"
                )

            logger.info(
                f"Created brain '{brain_name}' with {len(brain_tools)} tools "
                f"from sets: {brain_tool_sets}"
            )

    async def process_wake_with_mail(self, mail_content: str) -> dict[str, Any]:
        """Process wake event with mail messages.

        This is called when the M-brain agent is woken due to receiving mail.
        The mail_content contains formatted mail messages that need processing.

        Args:
            mail_content: JSON formatted mail batch containing messages

        Returns:
            Dict with processing results
        """
        if not self.state or not self.brains:
            raise RuntimeError("M-brain executor not setup. Call setup() first.")

        # Reset to starting brain for each wake cycle
        self.current_brain = self.mbrain_config.starting_brain
        self.state.current_brain = self.current_brain

        # Log awakening to narrative
        self.narrative_logger.log_agent_awakening("M-brain agent woken by mail")

        # Log mail received
        try:
            import json

            mail_data = json.loads(mail_content)
            mail_count = mail_data.get("count", 0)
            messages = mail_data.get("messages", [])

            # Create summary of mail
            summary_parts = []
            for msg in messages[:3]:  # First 3 messages
                summary_parts.append(
                    f"From: {msg.get('from', 'unknown')}, Subject: {msg.get('subject', 'no subject')}"
                )
            summary = "; ".join(summary_parts)
            if mail_count > 3:
                summary += f" (and {mail_count - 3} more)"

            self.narrative_logger.log_mail_received(mail_count, summary)
        except (json.JSONDecodeError, KeyError, AttributeError) as e:
            logger.warning(f"Failed to parse mail JSON: {e}")
            self.narrative_logger.log_mail_received(1, "Raw mail content")

        # Log wake event
        if self.journal:
            self.journal.state_changed(
                brain_name="executor",
                state_type="wake",
                change_description="Agent woken with mail",
                new_value={"mail_content": mail_content, "status": "processing"},
            )

        # Execution loop
        max_transitions = 10
        transitions = 0
        current_message = mail_content

        while transitions < max_transitions:
            # Get current brain
            if self.current_brain not in self.brains:
                raise RuntimeError(f"Current brain '{self.current_brain}' not found")

            brain = self.brains[self.current_brain]

            logger.info(
                f"Executing brain '{self.current_brain}' "
                f"(transition {transitions + 1}/{max_transitions})"
            )

            # Log brain activation to narrative
            self.narrative_logger.log_brain_activation(
                self.current_brain, transitions + 1, max_transitions
            )

            # Execute brain with current message (which is mail content)
            logger.debug(
                f"Passing message to brain '{self.current_brain}': {current_message[:200]}..."
            )
            decision, next_brain, response = await brain.execute(current_message)

            # Log brain response (format to 80 columns, no truncation)
            response_str = str(response)
            self.narrative_logger.log_brain_thinking(self.current_brain, response_str)

            # Handle decision
            if decision == BrainDecision.COMPLETE:
                logger.info(
                    f"Mail processing completed by brain '{self.current_brain}'"
                )
                self.narrative_logger.log_agent_monologue(
                    f"✅ {self.current_brain} brain completed mail processing"
                )
                # The final response from the brain
                self.state.execution.final_response = response
                break

            elif decision == BrainDecision.TRANSITION:
                if not next_brain:
                    # Use transition rules with decision context
                    decision_context = {
                        "response": response,
                        "current_brain": self.current_brain,
                        "task_summary": self.state.task_list.get_summary(),
                    }
                    next_brain = self._get_next_brain(decision_context)

                if next_brain and next_brain in self.brains:
                    logger.info(
                        f"Transitioning from '{self.current_brain}' to '{next_brain}'"
                    )
                    self.narrative_logger.log_brain_transition(
                        self.current_brain, next_brain
                    )
                    self.state.record_transition(
                        self.current_brain,
                        next_brain,
                        f"Brain decision: {response[:100]}...",
                    )
                    self.current_brain = next_brain
                    # Pass appropriate message to next brain
                    current_message = response  # Pass response as input to next brain
                    self.narrative_logger.log_agent_monologue(
                        f"➡️ Passing response to {next_brain}: {current_message}"
                    )
                    transitions += 1
                else:
                    logger.warning(
                        f"Invalid transition to '{next_brain}', continuing with current brain"
                    )

            else:  # CONTINUE
                logger.info(f"Brain '{self.current_brain}' continuing execution")
                current_message = response

        if transitions >= max_transitions:
            logger.warning(f"Max transitions ({max_transitions}) reached")

        # Log completion to narrative
        task_summary = self.state.task_list.get_summary()
        self.narrative_logger.log_completion(
            f"Tasks: {task_summary}", len(self.state.transitions)
        )

        # Log task completion
        if self.journal:
            self.journal.state_changed(
                brain_name="executor",
                state_type="task",
                change_description="Task completed",
                new_value={
                    "task_summary": self.state.task_list.get_summary(),
                    "final_response": self.state.execution.final_response,
                    "transitions": len(self.state.transitions),
                },
            )

            # Save journal summary
            self.journal.save_summary()

        # Return execution summary
        return {
            "task_summary": self.state.task_list.get_summary(),
            "response": self.state.execution.final_response,
            "transitions": len(self.state.transitions),
            "tools_executed": len(self.state.execution.tools_executed),
            "final_brain": self.current_brain,
            "journal_file": str(self.journal.journal_file) if self.journal else None,
        }

    def _get_next_brain(self, decision_context: dict[str, Any]) -> str | None:
        """Get next brain based on transition rules.

        Args:
            decision_context: Context from brain decision including next_brain hint

        Returns:
            Name of next brain or None
        """
        # First check if brain explicitly specified next brain
        next_brain = decision_context.get("next_brain")
        if next_brain:
            return str(next_brain)

        # Check configured transitions for current brain
        current_transitions = self.mbrain_config.transitions.get(self.current_brain, [])

        # Transitions in new format: list of {to: brain, condition: text}
        if isinstance(current_transitions, list):
            for transition in current_transitions:
                to_brain = transition.get("to")
                condition = transition.get("condition", "")

                # Check if condition matches context
                context_str = str(decision_context).lower()
                if condition.lower() in context_str:
                    logger.info(
                        f"Transition rule matched: {self.current_brain} -> {to_brain} "
                        f"(condition: {condition})"
                    )
                    return str(to_brain)
        else:
            # Old format compatibility: dict of trigger -> brain
            for trigger, next_brain in current_transitions.items():
                if trigger.lower() in str(decision_context).lower():
                    return str(next_brain)

        # Default transitions if no rules matched
        if self.current_brain == "knowledge":
            return "doer"
        elif self.current_brain == "doer":
            return "knowledge"

        return None

    async def shutdown(self) -> None:
        """Shutdown the executor and cleanup resources."""
        logger.info("Shutting down M-brain executor")
        # Future: cleanup brain contexts, close connections, etc.
