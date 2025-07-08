# Composable DSPy Architecture

## Overview

The Composable DSPy Architecture enables Mind-Swarm agents to have modular, extensible intelligence through a pipeline of specialized modules. Instead of a monolithic AI loop, agents can compose different modules to create agent-specific behaviors.

## Key Concepts

### 1. Pipeline-Based Processing

Each agent has a pipeline of modules that process requests sequentially:

```
User Input → Analyzer Modules → Reasoner Modules → Planner Modules
           → Tool Selector → Executor → Response Generator → Output
```

### 2. Shared Pipeline State

Modules communicate through a shared `PipelineState` object that flows through the pipeline:

```python
class PipelineState:
    # Input data
    input_message: str
    conversation_history: list[Message]
    available_tools: list[Tool]

    # Module contributions
    reasoning_context: dict[str, Any]  # Reasoning from modules
    extracted_info: dict[str, Any]     # Extracted information
    tool_selection_hints: list[str]    # Hints for tool selection
    planning_notes: list[str]          # Planning notes

    # Output
    selected_tools: list[ToolCall]
    response: str | None
```

### 3. Module Types

Modules are categorized by their role in the pipeline:

- **ANALYZER**: Extract information from inputs
- **REASONER**: Add reasoning and context
- **PLANNER**: Create action plans
- **TOOL_SELECTOR**: Select and configure tools
- **EXECUTOR**: Execute actions
- **GENERATOR**: Generate responses
- **VALIDATOR**: Validate outputs
- **TRANSFORMER**: Transform data between stages

### 4. Agent-Specific Intelligence

Different agent types have different modules:

```python
# UI Agent Pipeline
ui_modules = [
    UIPatternDetectorModule(),      # Detects "use the force", etc.
    UIEmailAnalyzerModule(),        # Analyzes forwarded emails
    CoreReasoningModule(),          # Standard reasoning
    UIProjectCreationModule(),      # Handles project requests
    UIAgentCoordinationModule(),    # Coordinates multi-agent work
    StandardToolSelector(),         # Selects tools
    StandardResponseGenerator(),    # Generates responses
    UIResponseFormatterModule(),    # Formats for UI display
]

# Project Creator Pipeline
project_modules = [
    ProjectRequirementExtractor(),  # Extracts requirements
    CoreReasoningModule(),         # Standard reasoning
    ProjectSizeEstimator(),        # Estimates project size
    ProjectPlanningModule(),       # Creates project plan
    StandardToolSelector(),        # Selects tools
    ProjectExecutionModule(),      # Executes creation
    StandardResponseGenerator(),   # Generates responses
]
```

## Creating a Module

### 1. Basic Module Structure

```python
from mind_swarm.agent.ai_execution.dspy_loop.composable_module import ComposableModule
from mind_swarm.agent.ai_execution.dspy_loop.pipeline_state import ModuleType, PipelineState

class MyCustomModule(ComposableModule):
    """Description of what this module does."""

    module_type = ModuleType.ANALYZER  # Choose appropriate type
    module_id = "my_custom_module"     # Unique identifier
    module_description = "Analyzes X and extracts Y"
    agent_types = ["ui", "project_creator"]  # Which agents use this
    priority = 90  # Higher runs first within type

    def __init__(self) -> None:
        super().__init__()
        # Initialize any DSPy components
        self.analyzer = dspy.ChainOfThought("input -> analysis, confidence")

    def process(self, state: PipelineState) -> PipelineState:
        """Process the pipeline state."""

        # Read from state
        input_text = state.input_message

        # Do processing (can use DSPy)
        result = self.analyzer(input=input_text)

        # Update state
        state.add_reasoning("my_analysis", result.analysis)
        state.add_extracted_info("confidence", result.confidence)

        # Add hints for other modules
        if "create project" in input_text.lower():
            state.add_tool_hint("create_project")

        # Record contribution
        state.record_module_contribution(
            self.module_id,
            {"analyzed": True, "confidence": result.confidence}
        )

        return state

    def should_run(self, state: PipelineState) -> bool:
        """Determine if this module should run."""
        # Optional: Add conditions
        return len(state.input_message) > 0
```

### 2. Module Communication

Modules communicate by updating the shared state:

```python
# Module A: Detects patterns
class PatternDetector(ComposableModule):
    def process(self, state):
        if "use the force" in state.input_message.lower():
            state.add_tool_hint("use_force")
            state.add_reasoning("pattern", "Star Wars reference detected")
        return state

# Module B: Uses hints from Module A
class HintAwareToolSelector(ComposableModule):
    def process(self, state):
        # Check hints from other modules
        if "use_force" in state.tool_selection_hints:
            state.add_tool_call(
                tool_id="force_push",
                tool_name="use_force",
                arguments={"target": "door"},
                reasoning="Pattern detector suggested this tool"
            )
        return state
```

### 3. Using DSPy in Modules

Modules can leverage DSPy for intelligent processing:

```python
class SmartAnalyzer(ComposableModule):
    def __init__(self) -> None:
        super().__init__()

        # Define DSPy signature
        self.analyzer = dspy.ChainOfThought("""
            user_request, available_tools, conversation_history ->
            intent, required_tools, confidence, reasoning
        """)

    def process(self, state: PipelineState) -> PipelineState:
        # Use DSPy for analysis
        result = self.analyzer(
            user_request=state.input_message,
            available_tools=state.get_available_tools_formatted(),
            conversation_history=state.get_conversation_context()
        )

        # Update state with results
        state.add_reasoning("intent_analysis", result.reasoning)
        state.add_extracted_info("intent", result.intent)

        # Add tool hints
        for tool in result.required_tools.split(","):
            state.add_tool_hint(tool.strip())

        return state
```

## Module Organization

### Directory Structure

```
mind-swarm-runtime/
└── dspy_modules/
    └── composable/
        ├── ui_modules.py          # UI agent modules
        ├── project_creator_modules.py  # Project creator modules
        ├── research_modules.py    # Research agent modules
        └── shared_modules.py      # Shared across agents
```

### Module Discovery

Modules are automatically discovered and loaded:

1. Place module files in `mind-swarm-runtime/dspy_modules/composable/`
2. Define classes that inherit from `ComposableModule`
3. Set `agent_types` to specify which agents use the module
4. Modules are loaded when agents start

## Pipeline Execution

### 1. Module Ordering

Modules execute in order by type, then priority:

```python
type_order = [
    ModuleType.ANALYZER,      # First: analyze input
    ModuleType.REASONER,      # Add reasoning
    ModuleType.PLANNER,       # Plan actions
    ModuleType.TOOL_SELECTOR, # Select tools
    ModuleType.EXECUTOR,      # Execute actions
    ModuleType.GENERATOR,     # Generate response
    ModuleType.VALIDATOR,     # Validate output
    ModuleType.TRANSFORMER,   # Transform as needed
]
```

### 2. Conditional Execution

Modules can conditionally execute:

```python
class ConditionalModule(ComposableModule):
    def should_run(self, state: PipelineState) -> bool:
        # Only run if we need tool selection
        return state.extracted_info.get("action_needed", False)
```

### 3. Error Handling

Modules that fail don't crash the pipeline:

```python
class CriticalModule(ComposableModule):
    def is_critical(self) -> bool:
        """Mark this module as critical."""
        return True  # Pipeline stops if this module fails
```

## Best Practices

### 1. Single Responsibility

Each module should do one thing well:

```python
# Good: Focused module
class EmailForwardDetector(ComposableModule):
    """Detects if an email is forwarded."""

# Bad: Module doing too much
class EmailAnalyzerAndToolSelectorAndResponseGenerator(ComposableModule):
    """Does everything."""
```

### 2. State Updates

Always add context for other modules:

```python
def process(self, state):
    # Good: Add reasoning for transparency
    state.add_reasoning("email_analysis", "Detected forwarded email from CEO")

    # Good: Add hints for other modules
    state.add_tool_hint("high_priority_handler")

    # Good: Extract info for later modules
    state.add_extracted_info("sender_role", "CEO")

    return state
```

### 3. Module Testing

Test modules independently:

```python
def test_pattern_detector():
    state = PipelineState(
        input_message="Use the force to open the door",
        conversation_history=[],
        available_tools=[],
        agent_context={}
    )

    module = UIPatternDetectorModule()
    state = module.process(state)

    assert "use_force" in state.tool_selection_hints
```

## Examples

### Example 1: Pattern Detection

```python
class GeekReferenceModule(ComposableModule):
    """Detects geek culture references and adds appropriate tool hints."""

    module_type = ModuleType.ANALYZER
    module_id = "geek_reference_detector"
    agent_types = ["ui"]

    def __init__(self) -> None:
        super().__init__()
        self.references = {
            "use the force": "force_push",
            "beam me up": "teleport",
            "make it so": "execute_command",
            "i am groot": "translate_groot",
        }

    def process(self, state: PipelineState) -> PipelineState:
        input_lower = state.input_message.lower()

        for reference, tool_hint in self.references.items():
            if reference in input_lower:
                state.add_tool_hint(tool_hint)
                state.add_reasoning(
                    "geek_reference",
                    f"Detected '{reference}' - adding {tool_hint} hint"
                )

        return state
```

### Example 2: Smart Project Size Estimation

```python
class ProjectSizeEstimator(ComposableModule):
    """Estimates project size based on requirements."""

    module_type = ModuleType.ANALYZER
    module_id = "project_size_estimator"
    agent_types = ["project_creator"]

    def __init__(self) -> None:
        super().__init__()
        self.estimator = dspy.ChainOfThought(
            "project_type, requirements -> estimated_size_mb, reasoning"
        )

    def process(self, state: PipelineState) -> PipelineState:
        project_info = state.extracted_info.get("project_data", {})

        if project_info:
            result = self.estimator(
                project_type=project_info.get("type", "unknown"),
                requirements=project_info.get("requirements", "")
            )

            state.add_extracted_info("estimated_size_mb", result.estimated_size_mb)
            state.add_reasoning("size_estimation", result.reasoning)

            # Add planning notes for large projects
            if int(result.estimated_size_mb) > 1000:
                state.add_planning_note("Large project - consider chunking")

        return state
```

## Debugging

### Enable Debug Logging

```python
import logging
logging.getLogger("mind_swarm.agent.ai_execution.dspy_loop").setLevel(logging.DEBUG)
```

### Pipeline Inspection

The narrative log shows module contributions:

```
🔄 Starting composable DSPy pipeline with 8 modules
✅ Pipeline complete after 2 iteration(s)
  • ui_pattern_detector: {'patterns_detected': ['use the force'], 'tool_hints': 1}
  • core_reasoning: {'action_needed': True, 'reasoning_length': 150}
  • standard_tool_selector: {'tools_selected': 1, 'tool_names': ['use_force']}
```

### State Inspection

Add debug output in modules:

```python
def process(self, state):
    logger.debug(f"Current tool hints: {state.tool_selection_hints}")
    logger.debug(f"Extracted info: {state.extracted_info}")
    # ... rest of processing
```

## Future Enhancements

### 1. Module Optimization

Use DSPy's optimization capabilities:

```python
# Collect examples of good module behavior
examples = [
    dspy.Example(
        input_message="Create a new React project",
        correct_tool_hints=["create_project"],
        correct_intent="project_creation"
    )
]

# Optimize module
teleprompter = BootstrapFewShot(metric=my_metric)
optimized_module = teleprompter.compile(
    MyModule(),
    trainset=examples
)
```

### 2. Dynamic Module Loading

Load modules based on context:

```python
if "complex_task" in state.extracted_info:
    pipeline.add_module(AdvancedReasoningModule())
```

### 3. Module Composition

Create higher-level modules from smaller ones:

```python
email_pipeline = ChainedModule([
    EmailForwardDetector(),
    EmailPriorityAnalyzer(),
    EmailActionPlanner(),
], module_id="email_processing_pipeline")
```

## Summary

The Composable DSPy Architecture provides:

1. **Modularity**: Easy to add/remove capabilities
2. **Reusability**: Share modules between agents
3. **Testability**: Test modules in isolation
4. **Flexibility**: Different agents, different behaviors
5. **Intelligence**: Leverage DSPy for smart processing

This architecture enables Mind-Swarm agents to evolve and improve incrementally, with each module contributing its specialized intelligence to the whole.
