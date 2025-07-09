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
    ToolCall,
)
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class ContextExtractionSignature(dspy.Signature):
    """Extract relevant context from conversation history."""

    task: str = dspy.InputField(desc="The task to find context for")
    conversation_history: str = dspy.InputField(desc="Recent conversation history")
    available_tools: str = dspy.InputField(desc="List of available tools")
    static_memory: str = dspy.InputField(
        desc="Static knowledge about Mind-Swarm concepts and your capabilities"
    )

    relevant_context: str = dspy.OutputField(
        desc="Relevant context items found. Focus on the actionable content, not minor inconsistencies in wording."
    )
    context_summary: str = dspy.OutputField(
        desc="Summary of what's relevant and why. Be practical - understand the intent behind the task, not just the literal words."
    )
    missing_information: str = dspy.OutputField(
        desc="Information that would be helpful but is missing. Be specific about what information is needed. If the task requires listing, searching, or retrieving specific data that isn't in the conversation history, specify exactly what needs to be found. IMPORTANT: If the user asks to 'list', 'show', 'find', or 'search' for something (like knowledge packs, agents, etc.), that information IS missing and needs to be retrieved. DO NOT nitpick about minor wording inconsistencies - focus on what's needed to complete the actual task."
    )
    needs_knowledge_tools: str = dspy.OutputField(
        desc="yes or no - whether knowledge/memory tools are needed. IMPORTANT: Knowledge brain tools can ONLY help with: listing/exploring knowledge packs, searching state memory, searching event history, retrieving working context, or finding related knowledge. If the task asks about these specific things, tools ARE needed. For anything else (like listing agents, projects, sending mail, etc.), that's the doer brain's job - answer 'no'."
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
    knowledge_content: str = dspy.InputField(
        desc="Content from knowledge packs AND tool exploration results. IMPORTANT: If this contains tool results (e.g., list_knowledge_packs results), you MUST include this information in the curated_context."
    )
    missing_information: str = dspy.InputField(desc="Information gaps identified")
    available_tools: str = dspy.InputField(desc="List of available tools")

    curated_context: str = dspy.OutputField(
        desc="Clean, organized context for task execution. MUST include: 1) What the task requires, 2) Any tool results from knowledge_content (especially list results), 3) Relevant information from history. Be practical and focus on providing the actual data discovered, not just describing what to do."
    )
    execution_hints: str = dspy.OutputField(
        desc="Step-by-step guidance for the DOER BRAIN on HOW to accomplish the task. Be specific about which of the doer brain's tools to use and in what order. Do NOT include knowledge brain actions here - only what the doer brain should do. Be practical and action-oriented."
    )
    priority_tools: str = dspy.OutputField(
        desc="Comma-separated list of tools the doer brain will need to use, in order of importance"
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

        # Get the original task - preserve it for subsequent iterations
        task = state.extracted_info.get("original_task", state.input_message)
        if task and "original_task" not in state.extracted_info:
            state.extracted_info["original_task"] = task

        # For iteration 2+, add context about what has happened
        if state.iteration > 1:
            # Build iteration context
            iteration_context = f"\n\n[Iteration {state.iteration}]"

            # Add tool execution history
            tool_history = []
            for msg in state.conversation_history:
                if msg.role == "tool":
                    tool_history.append(f"- {msg.name}: {msg.content[:200]}...")

            if tool_history:
                iteration_context += "\nPrevious tool executions:\n" + "\n".join(
                    tool_history
                )

            # Add previous reasoning if available
            if "relevant_context" in state.extracted_info:
                iteration_context += f"\nPrevious context found: {state.extracted_info['relevant_context'][:200]}..."

            # Update task with iteration context
            task = task + iteration_context

        # Prepare conversation history string
        history_str = "\n".join(
            [
                f"{msg.role}: {msg.content[:200]}..."
                for msg in state.conversation_history[-10:]  # Last 10 messages
            ]
        )

        # Get pre-formatted static memory string
        static_memory_str = state.agent_context.get("static_memory_content", "")

        # Extract tools (available_tools is always a list)
        if state.available_tools:
            tools_str = ", ".join([tool.name for tool in state.available_tools])
        else:
            tools_str = "none"

        # Extract context
        result = self.extractor(
            task=task,  # Use the updated task with iteration context
            conversation_history=history_str,
            available_tools=tools_str,
            static_memory=static_memory_str,
        )

        # Store in state
        state.extracted_info["relevant_context"] = result.relevant_context
        state.extracted_info["context_summary"] = result.context_summary
        state.extracted_info["missing_information"] = result.missing_information

        # Store whether we need knowledge tools (similar to doer's action_needed)
        needs_tools_str = result.needs_knowledge_tools.lower().strip()
        state.extracted_info["knowledge_action_needed"] = needs_tools_str == "yes"

        logger.debug(f"Found context: {result.context_summary[:100]}...")
        logger.debug(
            f"Needs knowledge tools: {result.needs_knowledge_tools} -> {state.extracted_info['knowledge_action_needed']}"
        )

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
        logger.debug(f"Current extracted_info: {state.extracted_info}")

        # Get knowledge pack info from agent context
        knowledge_packs = state.agent_context.get("knowledge_packs", {})

        # Also include static knowledge packs
        static_packs = state.agent_context.get("static_knowledge_packs", {})
        if static_packs:
            # Merge static packs with regular packs
            knowledge_packs = {**static_packs, **knowledge_packs}
            logger.debug(f"Including {len(static_packs)} static memory packs")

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

        # Get the original task - same pattern as doer brain
        task = state.extracted_info.get("original_task", state.input_message)

        # Search
        result = self.searcher(
            task=task,
            context_summary=state.extracted_info.get("context_summary", ""),
            knowledge_packs=pack_str,
        )

        # Store results
        state.extracted_info["relevant_pack_ids"] = [
            pid.strip() for pid in result.relevant_packs.split(",") if pid.strip()
        ]
        state.extracted_info["knowledge_rationale"] = result.search_rationale

        logger.debug(f"Found packs: {result.relevant_packs}")

        # If no packs found and we have missing information, mark as incomplete
        if not state.extracted_info["relevant_pack_ids"] and state.extracted_info.get(
            "missing_information"
        ):
            state.extracted_info["information_complete"] = False
        else:
            # We found some packs or don't have missing info
            state.extracted_info["information_complete"] = True

        return state


class KnowledgeToolSelectionSignature(dspy.Signature):
    """Select memory/knowledge tools to gather more information."""

    task: str = dspy.InputField(desc="The task requiring information")
    missing_information: str = dspy.InputField(desc="Information gaps identified")
    available_tools: str = dspy.InputField(desc="Available knowledge retrieval tools")
    exploration_history: str = dspy.InputField(desc="What has been explored so far")

    tool_selection: str = dspy.OutputField(desc="Comma-separated list of tools to use")
    tool_arguments: str = dspy.OutputField(
        desc='JSON object mapping tool names to their arguments. Example: {"search_state_memory": {"query": "auth", "filter_by": "features"}}'
    )
    rationale: str = dspy.OutputField(
        desc="Why these tools will help find the missing information"
    )


class KnowledgeToolSelectionModule(ComposableModule):
    """Select knowledge/memory tools to gather information."""

    module_id = "knowledge_tool_selection"
    module_type = ModuleType.TOOL_SELECTOR
    module_description = "Select knowledge retrieval tools"
    priority = 80  # Run after knowledge pack search

    def __init__(self) -> None:
        super().__init__()
        self.selector = dspy.ChainOfThought(KnowledgeToolSelectionSignature)

    def should_run(self, state: PipelineState) -> bool:
        """Run if knowledge action is needed."""
        knowledge_action_needed = state.extracted_info.get(
            "knowledge_action_needed", False
        )
        iteration = state.iteration
        # Don't run if we already have selected tools waiting to execute
        if state.has_selected_tools():
            return False
        # Run if we need knowledge tools and haven't done too many iterations
        logger.debug(
            f"KnowledgeToolSelection.should_run: knowledge_action_needed={knowledge_action_needed}, iteration={iteration}"
        )
        return bool(knowledge_action_needed and iteration <= 3)

    def process(self, state: PipelineState) -> PipelineState:
        """Select knowledge tools to fill information gaps."""
        logger.debug(f"Selecting knowledge tools (iteration {state.iteration})")

        # Get all available tools - the knowledge brain only has memory and knowledge tools
        available_knowledge_tools = []
        for tool in state.available_tools:
            if hasattr(tool, "name"):
                tool_name = tool.name
                tool_desc = tool.description if hasattr(tool, "description") else ""
            elif isinstance(tool, dict):
                tool_name = tool.get("name", "")
                tool_desc = tool.get("description", "")
            else:
                tool_name = ""
                tool_desc = ""

            if tool_name and tool_desc:
                available_knowledge_tools.append(f"{tool_name}: {tool_desc}")

        if not available_knowledge_tools:
            logger.debug("No knowledge tools available")
            return state

        # Build exploration history from all tool uses
        exploration_history = []
        for msg in state.conversation_history:
            if msg.role == "tool":
                exploration_history.append(f"{msg.name}: {msg.content[:100]}...")

        exploration_str = (
            "\n".join(exploration_history)
            if exploration_history
            else "No tools used yet"
        )

        # Get the original task - same pattern as doer brain
        task = state.extracted_info.get("original_task", state.input_message)

        # Select tools
        result = self.selector(
            task=task,
            missing_information=state.extracted_info.get("missing_information", ""),
            available_tools="\n".join(available_knowledge_tools),
            exploration_history=exploration_str,
        )

        # Parse tool arguments
        tool_arguments = {}
        if hasattr(result, "tool_arguments") and result.tool_arguments:
            try:
                import json

                tool_arguments = json.loads(result.tool_arguments)
                logger.debug(f"Parsed tool arguments: {tool_arguments}")
            except json.JSONDecodeError:
                logger.warning(
                    f"Failed to parse tool arguments: {result.tool_arguments}"
                )

        # Create tool calls
        tool_names = [
            name.strip() for name in result.tool_selection.split(",") if name.strip()
        ]

        for tool_name in tool_names:
            # Find tool in available tools
            found_tool = None
            for t in state.available_tools:
                if hasattr(t, "name"):
                    t_name = t.name
                elif isinstance(t, dict):
                    t_name = t.get("name", "")
                else:
                    t_name = ""
                if t_name == tool_name:
                    found_tool = t
                    break

            if found_tool:
                import uuid

                arguments = tool_arguments.get(tool_name, {})

                tool_call = ToolCall(
                    tool_id=f"call_{uuid.uuid4().hex[:8]}",
                    tool_name=tool_name,
                    arguments=arguments,
                    reasoning=result.rationale,
                )
                state.selected_tools.append(tool_call)
                logger.debug(
                    f"Selected knowledge tool: {tool_name} with args: {arguments}"
                )

        # Store rationale
        state.reasoning_context["tool_selection_rationale"] = result.rationale

        return state


class KnowledgeResponseSignature(dspy.Signature):
    """Decide if we have enough information or need to search more."""

    task: str = dspy.InputField(desc="The task requiring information")
    missing_information: str = dspy.InputField(desc="Information gaps identified")
    tool_results: str = dspy.InputField(
        desc="Results from knowledge tool execution if any"
    )
    iteration: str = dspy.InputField(
        desc="Current iteration number and what has been done"
    )
    static_memory: str = dspy.InputField(
        desc="Static knowledge about Mind-Swarm concepts and your capabilities"
    )

    information_complete: str = dspy.OutputField(
        desc="yes or no - whether we have gathered enough information"
    )
    next_action: str = dspy.OutputField(
        desc="What to search for next if information is incomplete"
    )
    confidence: str = dspy.OutputField(
        desc="high, medium, or low confidence in information completeness"
    )


class KnowledgeResponseModule(ComposableModule):
    """Decide if we have enough information or need to continue searching."""

    module_id = "knowledge_response"
    module_type = ModuleType.GENERATOR
    module_description = "Decide if information gathering is complete"
    priority = 70  # Run after tool selection to decide if we need more info

    def __init__(self) -> None:
        super().__init__()
        self.responder = dspy.ChainOfThought(KnowledgeResponseSignature)

    def should_run(self, state: PipelineState) -> bool:
        """Always run to make the final decision about information completeness."""
        # Always run if we don't have a response yet
        # The response module has the final say on whether to continue or stop
        return not state.has_response()

    def process(self, state: PipelineState) -> PipelineState:
        """Decide if we have enough information."""
        logger.debug(f"Knowledge response decision (iteration {state.iteration})")

        # Gather tool results if any
        tool_results = ""
        for msg in state.conversation_history:
            if msg.role == "tool":
                tool_results += f"\n{msg.name}: {msg.content}"

        # Get pre-formatted static memory string
        static_memory_str = state.agent_context.get("static_memory_content", "")

        # Get the original task - same pattern as doer brain
        task = state.extracted_info.get("original_task", state.input_message)

        # Make decision
        result = self.responder(
            task=task,
            missing_information=state.extracted_info.get(
                "missing_information", "None identified"
            ),
            tool_results=tool_results or "No tools executed yet",
            iteration=f"Iteration {state.iteration}: {len([m for m in state.conversation_history if m.role == 'tool'])} knowledge tools used",
            static_memory=static_memory_str,
        )

        # Check if information gathering is complete
        info_complete = result.information_complete.lower().strip() == "yes"

        if info_complete or state.iteration >= 3:
            # We have enough info or hit iteration limit - don't set response yet
            # Let ContextCurationModule run to generate the final response
            logger.debug(
                f"Information gathering complete with {result.confidence} confidence"
            )
            state.extracted_info["information_complete"] = True
            state.extracted_info["knowledge_action_needed"] = False  # Clear flag
            # IMPORTANT: Don't set response here - let ContextCurationModule handle it
        else:
            # Need more information - clear any response to continue iteration
            logger.debug(f"Need more information: {result.next_action}")
            state.response = None  # Clear any response to continue
            state.extracted_info["missing_information"] = result.next_action
            state.extracted_info["information_complete"] = False
            state.extracted_info[
                "knowledge_action_needed"
            ] = True  # Enable tool selection

        state.extracted_info["search_confidence"] = result.confidence

        return state


class ContextCurationModule(ComposableModule):
    """Curate final context for doer brain."""

    module_id = "context_curation"
    module_type = ModuleType.GENERATOR
    module_description = "Curate final context"
    priority = 50  # Run last, after all information gathering

    def __init__(self) -> None:
        super().__init__()
        self.curator = dspy.ChainOfThought(ContextCurationSignature)

    def should_run(self, state: PipelineState) -> bool:
        """Always run to provide final output - just like doer's FocusedResponseModule."""
        # Always run if we don't have a response yet
        # The context curation module has the final say on the output
        return not state.has_response()

    def process(self, state: PipelineState) -> PipelineState:
        """Curate final context."""
        logger.debug(
            f"Curating final context (iteration {state.iteration}, info_complete={state.extracted_info.get('information_complete', 'not set')})"
        )

        # Gather knowledge content
        knowledge_content = ""
        pack_ids = state.extracted_info.get("relevant_pack_ids", [])
        knowledge_packs = state.agent_context.get("knowledge_packs", {})

        # Include static knowledge packs
        static_packs = state.agent_context.get("static_knowledge_packs", {})
        if static_packs:
            knowledge_packs = {**static_packs, **knowledge_packs}

        for pack_id in pack_ids:
            if pack_id in knowledge_packs:
                pack = knowledge_packs[pack_id]
                knowledge_content += f"\n\n# {pack.get('title', pack_id)}\n"
                knowledge_content += pack.get("content", "")[:500]  # Limit size

        # Add all tool results since knowledge brain only has memory/knowledge tools
        tool_results_content = ""
        tool_count = 0
        for msg in state.conversation_history:
            if msg.role == "tool":
                tool_count += 1
                tool_results_content += f"\n\n## {msg.name} Results:\n{msg.content}"
        logger.debug(f"Found {tool_count} tool messages in conversation history")

        # Combine all knowledge sources
        if tool_results_content:
            knowledge_content = (
                knowledge_content
                + "\n\n# Tool Exploration Results"
                + tool_results_content
            )
            logger.debug(
                f"Added tool results to knowledge_content. Total length: {len(knowledge_content)}"
            )
            logger.debug(f"Tool results preview: {tool_results_content[:200]}...")

        # Get ALL tools - both knowledge brain's own tools and doer brain's tools
        all_tool_names = []

        # First, add knowledge brain's own tools
        if state.available_tools:
            for tool in state.available_tools:
                if hasattr(tool, "name"):
                    tool_name = tool.name
                elif isinstance(tool, dict):
                    tool_name = tool.get("name", "")
                else:
                    tool_name = ""
                if tool_name:
                    all_tool_names.append(tool_name)

        # Then add doer brain tools from agent context for planning
        doer_brain_tools = state.agent_context.get("doer_brain_tools", [])
        if doer_brain_tools:
            # Extract tool names from doer brain's tools
            for tool in doer_brain_tools:
                if isinstance(tool, dict) and "function" in tool:
                    tool_name = tool["function"]["name"]
                    if tool_name not in all_tool_names:  # Avoid duplicates
                        all_tool_names.append(tool_name)
            logger.debug(
                f"Knowledge brain sees {len(all_tool_names)} total tools (own + doer's)"
            )

        tools_str = ", ".join(all_tool_names) if all_tool_names else "none"

        # Update missing information based on tool results
        missing_info = state.extracted_info.get("missing_information", "")
        if tool_results_content and state.iteration > 1:
            # We've tried to fill gaps with tools
            missing_info = "Initial gaps addressed through tool exploration"

        # Get the original task - same pattern as doer brain
        task = state.extracted_info.get("original_task", state.input_message)

        # Curate context
        logger.debug(
            f"Calling curator with knowledge_content length: {len(knowledge_content)}"
        )
        logger.debug(f"Knowledge content preview: {knowledge_content[:300]}...")

        result = self.curator(
            task=task,
            relevant_context=state.extracted_info.get("relevant_context", ""),
            knowledge_content=knowledge_content,
            missing_information=missing_info,
            available_tools=tools_str,
        )

        # Store curated info
        state.extracted_info["curated_context"] = result.curated_context
        state.extracted_info["execution_hints"] = result.execution_hints
        state.extracted_info["priority_tools"] = result.priority_tools

        # Only set response if information gathering is complete
        if state.extracted_info.get("information_complete", False):
            # Create response with curated context
            state.response = f"""## Curated Context

{result.curated_context}

## Execution Hints
{result.execution_hints}

## Priority Tools
{result.priority_tools}"""
            logger.debug("Context curation complete - setting final response")
        else:
            # Don't set response - let pipeline continue for more iterations
            logger.debug(
                "Context curation done but need more info - continuing pipeline"
            )

        return state


def create_knowledge_brain_pipeline() -> DSPyPipeline:
    """Create a pipeline for the knowledge brain."""
    pipeline = DSPyPipeline()

    # Add modules in execution order
    # 1. Extract context from conversation history
    # 2. Search knowledge packs for relevant info
    # 3. Select and use knowledge tools if needed
    # 4. Decide if we have enough information
    # 5. Curate final context for doer brain (ALWAYS runs to provide output)
    pipeline.add_modules(
        [
            ContextExtractionModule(),
            KnowledgePackSearchModule(),
            KnowledgeToolSelectionModule(),  # Re-enabled now that we have proper tool separation
            KnowledgeResponseModule(),  # Re-enabled to decide if more info is needed
            ContextCurationModule(),  # MUST always run to provide output to doer
        ]
    )

    return pipeline
