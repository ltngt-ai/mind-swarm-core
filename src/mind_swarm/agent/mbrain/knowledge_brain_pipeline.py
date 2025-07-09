"""Knowledge Brain Pipeline for M-Brain agents.

This pipeline specializes in context curation, finding relevant information,
and preparing clean context for the doer brain.
"""


import dspy

from mind_swarm.agent.ai_execution.dspy_loop import (
    ComposableModule,
    DSPyPipeline,
    ModuleType,
    PipelineState,
)
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class ContextExtractionSignature(dspy.Signature):
    """Extract relevant context from conversation history."""

    task: str = dspy.InputField(desc="The task to find context for")
    conversation_history: str = dspy.InputField(desc="Recent conversation history")
    available_tools: str = dspy.InputField(desc="List of available tools")

    relevant_context: str = dspy.OutputField(desc="Relevant context items found")
    context_summary: str = dspy.OutputField(desc="Summary of what's relevant and why")
    missing_information: str = dspy.OutputField(
        desc="Information that would be helpful but is missing"
    )


class KnowledgePackSearchSignature(dspy.Signature):
    """Search knowledge packs for relevant information."""

    task: str = dspy.InputField(desc="The task to find knowledge for")
    context_summary: str = dspy.InputField(desc="Summary of current context")
    knowledge_packs: str = dspy.InputField(
        desc="Available knowledge pack titles and descriptions"
    )

    relevant_packs: str = dspy.OutputField(
        desc="Comma-separated list of relevant knowledge pack IDs"
    )
    search_rationale: str = dspy.OutputField(desc="Why these packs are relevant")


class ContextCurationSignature(dspy.Signature):
    """Curate final context for the doer brain."""

    task: str = dspy.InputField(desc="The task to prepare context for")
    relevant_context: str = dspy.InputField(desc="Relevant context found")
    knowledge_content: str = dspy.InputField(desc="Content from knowledge packs")
    missing_information: str = dspy.InputField(desc="Information gaps identified")
    available_tools: str = dspy.InputField(desc="List of available tools")

    curated_context: str = dspy.OutputField(
        desc="Clean, organized context for task execution"
    )
    execution_hints: str = dspy.OutputField(desc="Hints for how to approach the task")
    priority_tools: str = dspy.OutputField(
        desc="Tools most likely to be useful from the available_tools list"
    )


class ContextExtractionModule(ComposableModule):
    """Extract relevant context from conversation history."""

    module_id = "context_extraction"
    module_type = ModuleType.REASONER
    module_description = "Extract relevant context from history"
    priority = 100

    def __init__(self) -> None:
        super().__init__()
        self.extractor = dspy.ChainOfThought(ContextExtractionSignature)

    def process(self, state: PipelineState) -> PipelineState:
        """Extract relevant context."""
        logger.debug("Extracting relevant context")

        # Prepare conversation history string
        history_str = "\n".join(
            [
                f"{msg.role}: {msg.content[:200]}..."
                for msg in state.conversation_history[-10:]  # Last 10 messages
            ]
        )

        # Extract tools (available_tools is always a list)
        if state.available_tools:
            tools_str = ", ".join([tool.name for tool in state.available_tools])
        else:
            tools_str = "none"

        # Extract context
        result = self.extractor(
            task=state.input_message,
            conversation_history=history_str,
            available_tools=tools_str,
        )

        # Store in state
        state.extracted_info["relevant_context"] = result.relevant_context
        state.extracted_info["context_summary"] = result.context_summary
        state.extracted_info["missing_information"] = result.missing_information

        logger.debug(f"Found context: {result.context_summary[:100]}...")

        return state


class KnowledgePackSearchModule(ComposableModule):
    """Search for relevant knowledge packs."""

    module_id = "knowledge_search"
    module_type = ModuleType.REASONER
    module_description = "Search knowledge packs"
    priority = 90

    def __init__(self) -> None:
        super().__init__()
        self.searcher = dspy.ChainOfThought(KnowledgePackSearchSignature)

    def process(self, state: PipelineState) -> PipelineState:
        """Search knowledge packs."""
        logger.debug("Searching knowledge packs")

        # Get knowledge pack info from agent context
        knowledge_packs = state.agent_context.get("knowledge_packs", {})
        if not knowledge_packs:
            logger.debug("No knowledge packs available")
            return state

        # Format pack descriptions
        pack_str = "\n".join(
            [
                f"{pack_id}: {pack.get('title', pack_id)} - {pack.get('description', '')[:100]}"
                for pack_id, pack in knowledge_packs.items()
            ]
        )

        # Search
        result = self.searcher(
            task=state.input_message,
            context_summary=state.extracted_info.get("context_summary", ""),
            knowledge_packs=pack_str,
        )

        # Store results
        state.extracted_info["relevant_pack_ids"] = [
            pid.strip() for pid in result.relevant_packs.split(",") if pid.strip()
        ]
        state.extracted_info["knowledge_rationale"] = result.search_rationale

        logger.debug(f"Found packs: {result.relevant_packs}")

        return state


class ContextCurationModule(ComposableModule):
    """Curate final context for doer brain."""

    module_id = "context_curation"
    module_type = ModuleType.GENERATOR
    module_description = "Curate final context"
    priority = 100

    def __init__(self) -> None:
        super().__init__()
        self.curator = dspy.ChainOfThought(ContextCurationSignature)

    def process(self, state: PipelineState) -> PipelineState:
        """Curate final context."""
        logger.debug("Curating final context")

        # Gather knowledge content
        knowledge_content = ""
        pack_ids = state.extracted_info.get("relevant_pack_ids", [])
        knowledge_packs = state.agent_context.get("knowledge_packs", {})

        for pack_id in pack_ids:
            if pack_id in knowledge_packs:
                pack = knowledge_packs[pack_id]
                knowledge_content += f"\n\n# {pack.get('title', pack_id)}\n"
                knowledge_content += pack.get("content", "")[:500]  # Limit size

        # Extract tools (available_tools is always a list)
        if state.available_tools:
            tools_str = ", ".join([tool.name for tool in state.available_tools])
        else:
            tools_str = "none"

        # Curate context
        result = self.curator(
            task=state.input_message,
            relevant_context=state.extracted_info.get("relevant_context", ""),
            knowledge_content=knowledge_content,
            missing_information=state.extracted_info.get("missing_information", ""),
            available_tools=tools_str,
        )

        # Create response with curated context
        state.response = f"""## Curated Context

{result.curated_context}

## Execution Hints
{result.execution_hints}

## Priority Tools
{result.priority_tools}"""

        # Store for doer brain
        state.extracted_info["curated_context"] = result.curated_context
        state.extracted_info["execution_hints"] = result.execution_hints
        state.extracted_info["priority_tools"] = result.priority_tools

        logger.debug("Context curation complete")

        return state


def create_knowledge_brain_pipeline() -> DSPyPipeline:
    """Create a pipeline for the knowledge brain."""
    pipeline = DSPyPipeline()

    # Add modules in execution order
    pipeline.add_modules(
        [
            ContextExtractionModule(),
            KnowledgePackSearchModule(),
            ContextCurationModule(),
        ]
    )

    return pipeline
