# Migration Guide: From Hook-Based to Composable DSPy

## Overview

This guide helps you migrate from the old hook-based DSPy system to the new composable architecture.

## Key Differences

### Old System (Hook-Based)
```python
class UITaskCompletionModule(AgentTaskCompletionModule):
    def is_task_complete(self, agent_type, current_task, action_taken, ...):
        # Binary decision: complete or not
        return action_taken == "response_generated"

class UIStateTransitionModule(AgentStateTransitionModule):
    def determine_next_state(self, agent_type, current_task, task_complete, ...):
        # Binary state: CONTINUE or WAIT_FOR_MAIL
        return "WAIT_FOR_MAIL" if task_complete else "CONTINUE"
```

**Limitations:**
- Binary decisions only (complete/not complete)
- No inter-module communication
- No way to add intelligence
- Fixed execution order

### New System (Composable)
```python
class UIPatternDetectorModule(ComposableModule):
    def process(self, state: PipelineState) -> PipelineState:
        # Analyze, extract, hint, reason
        if "use the force" in state.input_message.lower():
            state.add_tool_hint("use_force")
            state.add_reasoning("pattern", "Star Wars reference detected")
        return state
```

**Advantages:**
- Modules add intelligence incrementally
- Modules communicate via shared state
- Flexible execution order
- True composition of behaviors

## Migration Steps

### 1. Understand Your Current Modules

First, identify what your hook-based modules are doing:

```python
# Old module doing task completion
class MyTaskCompletionModule(AgentTaskCompletionModule):
    def is_task_complete(self, agent_type, current_task, action_taken, tool_results, context):
        if action_taken == "tools_used" and "send_mail" in tool_results:
            return True
        return False
```

### 2. Convert to Composable Module

Transform the logic into a composable module:

```python
from mind_swarm.agent.ai_execution.dspy_loop.composable_module import ComposableModule
from mind_swarm.agent.ai_execution.dspy_loop.pipeline_state import ModuleType, PipelineState

class MyEmailCompletionChecker(ComposableModule):
    """Checks if email sending completes the task."""

    module_type = ModuleType.VALIDATOR
    module_id = "email_completion_checker"
    module_description = "Validates if sending email completes the current task"
    agent_types = ["my_agent"]  # Specify which agents use this
    priority = 50

    def process(self, state: PipelineState) -> PipelineState:
        # Check if we just sent mail
        for tool_call in state.selected_tools:
            if tool_call.tool_name == "send_mail":
                state.add_reasoning(
                    "task_completion",
                    "Task complete after sending email"
                )
                # Set next state
                state.next_state = "WAIT_FOR_MAIL"

        return state
```

### 3. Add Intelligence

The new system allows you to add smart behavior:

```python
class SmartEmailAnalyzer(ComposableModule):
    """Intelligently analyzes email context."""

    module_type = ModuleType.ANALYZER
    module_id = "smart_email_analyzer"
    agent_types = ["ui", "support"]

    def __init__(self) -> None:
        super().__init__()
        # Use DSPy for intelligent analysis
        self.analyzer = dspy.ChainOfThought(
            "email_content, sender, subject -> "
            "priority, intent, suggested_action, requires_human"
        )

    def process(self, state: PipelineState) -> PipelineState:
        # Extract email info
        email_content = state.input_message
        sender = state.agent_context.get("sender", "unknown")
        subject = state.agent_context.get("subject", "")

        # Intelligent analysis
        result = self.analyzer(
            email_content=email_content,
            sender=sender,
            subject=subject
        )

        # Update state with insights
        state.add_extracted_info("email_priority", result.priority)
        state.add_extracted_info("email_intent", result.intent)
        state.add_reasoning("email_analysis", f"Email intent: {result.intent}")

        # Guide other modules
        if result.priority == "urgent":
            state.add_tool_hint("immediate_response")

        if result.requires_human.lower() == "yes":
            state.add_planning_note("Escalate to human operator")

        return state
```

### 4. Module Placement

Place your new modules in the correct location:

```bash
mind-swarm-runtime/
└── dspy_modules/
    └── composable/
        └── my_agent_modules.py  # Your new modules here
```

### 5. Remove Old Modules

Delete old hook-based module files:

```bash
# Remove old files
rm mind-swarm-runtime/dspy_modules/my_old_modules.py
```

## Common Patterns

### Pattern 1: Task Completion → State Validation

**Old:**
```python
def is_task_complete(self, agent_type, current_task, action_taken, ...):
    return action_taken == "response_generated"
```

**New:**
```python
class ResponseValidator(ComposableModule):
    module_type = ModuleType.VALIDATOR

    def process(self, state: PipelineState) -> PipelineState:
        if state.has_response():
            state.next_state = "WAIT_FOR_MAIL"
            state.add_reasoning("validation", "Response generated, task complete")
        return state
```

### Pattern 2: Tool Usage Detection → Tool Hints

**Old:**
```python
def is_task_complete(self, agent_type, current_task, action_taken, tool_results, ...):
    if "create_project" in tool_results:
        return False  # Continue for project creation
```

**New:**
```python
class ProjectDetector(ComposableModule):
    module_type = ModuleType.ANALYZER

    def process(self, state: PipelineState) -> PipelineState:
        if "create" in state.input_message and "project" in state.input_message:
            state.add_tool_hint("create_project")
            state.add_planning_note("Project creation requested")
        return state
```

### Pattern 3: State Transitions → Smart Planning

**Old:**
```python
def determine_next_state(self, agent_type, current_task, task_complete, ...):
    return "WAIT_FOR_MAIL" if task_complete else "CONTINUE"
```

**New:**
```python
class IntelligentStatePlanner(ComposableModule):
    module_type = ModuleType.PLANNER

    def __init__(self) -> None:
        super().__init__()
        self.planner = dspy.Predict(
            "task, tools_used, response_generated -> next_state, reasoning"
        )

    def process(self, state: PipelineState) -> PipelineState:
        result = self.planner(
            task=state.agent_context.get("current_task", ""),
            tools_used=",".join([t.tool_name for t in state.selected_tools]),
            response_generated="yes" if state.has_response() else "no"
        )

        state.next_state = result.next_state
        state.add_reasoning("state_planning", result.reasoning)

        return state
```

## Testing Your Migration

### 1. Unit Test Modules

```python
def test_my_module():
    # Create test state
    state = PipelineState(
        input_message="Create a new project called MyApp",
        conversation_history=[],
        available_tools=[],
        agent_context={"agent_type": "ui"}
    )

    # Test module
    module = MyModule()
    result = module.process(state)

    # Verify behavior
    assert "create_project" in result.tool_selection_hints
    assert "project_creation" in result.extracted_info.get("intent", "")
```

### 2. Integration Test Pipeline

```python
# Create pipeline with your modules
pipeline = DSPyPipeline([
    MyAnalyzerModule(),
    CoreReasoningModule(),
    MyToolSelector(),
    StandardResponseGenerator(),
])

# Test full pipeline
state = pipeline.create_initial_state(...)
final_state = pipeline.process(state)

assert final_state.has_response()
```

### 3. Verify in Narrative Logs

Run your agent and check the narrative logs:

```
🔄 Starting composable DSPy pipeline with 8 modules
✅ Pipeline complete after 2 iteration(s)
  • my_analyzer: {'patterns_found': 3, 'hints_added': 2}
  • my_tool_selector: {'tools_selected': 1}
```

## Troubleshooting

### Issue: Module Not Loading

**Check:**
1. Module inherits from `ComposableModule`
2. File is in `dspy_modules/composable/`
3. `agent_types` includes your agent

### Issue: Module Not Running

**Check:**
1. `should_run()` method returns True
2. Module type and priority are set correctly
3. No exceptions in module (check logs)

### Issue: State Not Updating

**Check:**
1. Using state update methods correctly
2. Returning the modified state
3. Not overwriting state accidentally

## Benefits After Migration

1. **Easier Debugging**: See exactly what each module contributes
2. **Better Testing**: Test modules in isolation
3. **More Flexible**: Add new behaviors without changing core
4. **Smarter Agents**: Use DSPy for intelligent decisions
5. **Reusable Code**: Share modules between agent types

## Example: Complete Migration

### Before (Hook-Based)

```python
# ui_agent.py
class UITaskCompletionModule(AgentTaskCompletionModule):
    def is_task_complete(self, agent_type, current_task, action_taken, tool_results, context):
        if action_taken == "response_generated":
            return True
        if action_taken == "tools_used" and "send_mail" in str(tool_results):
            return True
        return False

class UIStateTransitionModule(AgentStateTransitionModule):
    def determine_next_state(self, agent_type, current_task, task_complete, messages_sent, context):
        if not task_complete:
            return "CONTINUE"
        return "WAIT_FOR_MAIL"
```

### After (Composable)

```python
# composable/ui_modules.py
from mind_swarm.agent.ai_execution.dspy_loop.composable_module import ComposableModule
from mind_swarm.agent.ai_execution.dspy_loop.pipeline_state import ModuleType, PipelineState

class UITaskAnalyzer(ComposableModule):
    """Analyzes UI agent tasks and determines completion."""

    module_type = ModuleType.ANALYZER
    module_id = "ui_task_analyzer"
    agent_types = ["ui"]
    priority = 90

    def process(self, state: PipelineState) -> PipelineState:
        # Analyze what happened
        mail_sent = any(tc.tool_name == "send_mail" for tc in state.selected_tools)
        response_ready = state.has_response()

        # Add reasoning
        if mail_sent:
            state.add_reasoning("task_analysis", "Mail sent to user")
            state.add_extracted_info("task_complete", True)
        elif response_ready:
            state.add_reasoning("task_analysis", "Response generated")
            state.add_extracted_info("task_complete", True)
        else:
            state.add_reasoning("task_analysis", "Task ongoing")
            state.add_extracted_info("task_complete", False)

        return state

class UIStatePlanner(ComposableModule):
    """Plans next state for UI agent."""

    module_type = ModuleType.PLANNER
    module_id = "ui_state_planner"
    agent_types = ["ui"]
    priority = 20

    def process(self, state: PipelineState) -> PipelineState:
        # Check if task is complete
        if state.extracted_info.get("task_complete", False):
            state.next_state = "WAIT_FOR_MAIL"
            state.add_reasoning("state_planning", "Task complete, waiting for mail")
        else:
            state.next_state = "CONTINUE"
            state.add_reasoning("state_planning", "Task ongoing, continue processing")

        return state
```

The new modules are more intelligent, provide reasoning, and can be enhanced with DSPy for even smarter behavior!
