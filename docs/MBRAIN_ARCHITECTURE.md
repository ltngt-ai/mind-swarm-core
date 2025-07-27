# M-Brain Architecture and State Management

This document provides a comprehensive guide to the M-brain (Multi-brain) architecture in Mind-Swarm, including state management, brain coordination, and implementation details.

## Overview

The M-brain architecture enables agents to have multiple specialized "brains" that work together to accomplish complex tasks. Each brain has its own:

- **Specialized Role**: Knowledge synthesis, task execution, optimization, error fixing
- **State Machine**: Independent execution flow with defined states
- **Working Memory**: Brain-specific context and workspace
- **Tool Access**: Specific tools available to that brain type

## Architecture Components

### 1. MBrainState - The Core Container

```python
class MBrainState:
    """Central state container for M-brain agents."""

    # Agent identity
    agent_id: str                    # Unique agent identifier
    agent_email: str                 # RFC2822 email address
    subspace_name: str               # Subspace the agent belongs to

    # Brain configuration
    brain_configs: dict[str, BrainConfig]  # Available brains
    _brain_registry: dict[str, Brain]      # Instantiated brains

    # Shared memory components
    notepad: Notepad                 # Shared notepad between brains
    task_list: TaskList              # Shared task management
    journal: Journal                 # Agent activity journal

    # Current execution state
    current_state: MBrainCurrentState  # Which brain is active

    # Per-brain working memory
    knowledge_working_memory: WorkingMemory
    doer_working_memory: WorkingMemory
    optimizer_working_memory: WorkingMemory
    fixer_working_memory: WorkingMemory
```

### 2. Brain Types

#### Knowledge Brain
- **Purpose**: Understanding, planning, and knowledge synthesis
- **Tools**: Memory, mail, knowledge discovery, task management
- **Typical Flow**: Analyze request → Create plan → Delegate tasks

#### Doer Brain
- **Purpose**: Execute concrete actions and implementations
- **Tools**: Filesystem, git, code execution, external APIs
- **Typical Flow**: Receive task → Execute actions → Report results

#### Optimizer Brain
- **Purpose**: Improve code quality and performance
- **Tools**: DSPy optimization, analysis tools, benchmarking
- **Typical Flow**: Analyze code → Identify improvements → Apply optimizations

#### Fixer Brain
- **Purpose**: Debug and resolve errors
- **Tools**: Debugging, error analysis, fix application
- **Typical Flow**: Analyze error → Identify root cause → Apply fix

#### Root Brain
- **Purpose**: System-level operations and coordination
- **Tools**: Full system access, brain management
- **Typical Flow**: Handle system tasks → Coordinate brains

### 3. State Machine

Each brain runs through a state machine:

```
INIT → RUNNING → FINISHED
  ↓        ↓         ↓
ERROR ← ─ ─ ─ ─ ─ ─ ┘
```

```python
class BrainStateType(Enum):
    INIT = "init"         # Brain starting up
    RUNNING = "running"   # Brain executing
    FINISHED = "finished" # Brain completed successfully
    ERROR = "error"       # Brain encountered error
```

## Memory Architecture

### 1. Working Memory (Brain-Specific)

Each brain has its own working memory with:

```python
class WorkingMemory:
    def __init__(self, memory_budget: float = 0.4):
        """
        Initialize the working memory.

        Args:
            memory_budget (float): Percentage of context to allocate for memory.
                Must be between 0.0 and 1.0 (inclusive).

        Raises:
            ValueError: If memory_budget is not within the range [0.0, 1.0].
        """
        if not (0.0 <= memory_budget <= 1.0):
            raise ValueError("memory_budget must be between 0.0 and 1.0 (inclusive).")
        self.memory_budget = memory_budget  # Percentage of context
        self.entries: list[MemoryEntry] = []

    def write(self, key: str, value: Any) -> None:
        """Add or update memory entry."""
        # Automatic pruning when over budget
        self._ensure_within_budget()

    def read(self, key: str) -> Any:
        """Retrieve memory entry."""

    def search(self, query: str) -> list[MemoryEntry]:
        """Search memory entries."""
```

### 2. Notepad (Shared Between Brains)

```python
class Notepad:
    """Shared notepad for inter-brain communication."""

    def write(self, content: str, author_brain: str) -> None:
        """Write a note visible to all brains."""

    def get_latest_by_author(self, author_brain: str) -> Optional[str]:
        """Get most recent note from specific brain."""

    def get_all_notes(self) -> list[NoteEntry]:
        """Get all notes in chronological order."""
```

### 3. Memory Budgets

Memory allocation across components:

```yaml
# In agent template_vars
memory_config:
  working_memory_budget: 0.4    # 40% of context
  notepad_budget: 0.15          # 15% of context
  task_list_budget: 0.10        # 10% of context
  conversation_budget: 0.25     # 25% of context
  rom_budget: 0.10              # 10% for brain ROM
```

## Brain Coordination

### 1. Brain Transitions

```python
async def transition_to_brain(mbrain: MBrainState, target_brain: str) -> str:
    """Transition execution to another brain."""
    # Validate target brain exists
    if target_brain not in mbrain.brain_configs:
        return f"Error: Brain '{target_brain}' not configured"

    # Update notepad with transition reason
    current_brain = mbrain.current_state.current_brain
    mbrain.notepad.write(
        f"Transitioning from {current_brain} to {target_brain}",
        author_brain=current_brain
    )

    # Update current state
    mbrain.current_state.current_brain = target_brain
    mbrain.current_state.state = BrainStateType.INIT

    return f"Transitioned to {target_brain} brain"
```

### 2. Brain Communication Patterns

#### Pattern 1: Delegation
```python
# Knowledge brain delegates to doer
await mbrain.notepad.write(
    "Need to implement user authentication feature",
    author_brain="knowledge"
)
await transition_to_brain(mbrain, "doer")
```

#### Pattern 2: Error Escalation
```python
# Doer brain encounters error, escalates to fixer
await mbrain.notepad.write(
    f"Error in file operations: {error_details}",
    author_brain="doer"
)
await transition_to_brain(mbrain, "fixer")
```

#### Pattern 3: Optimization Request
```python
# After implementation, request optimization
await mbrain.notepad.write(
    "Code implemented, please optimize for performance",
    author_brain="doer"
)
await transition_to_brain(mbrain, "optimizer")
```

## State Machine Implementation

### 1. Base Brain State Machine

```python
class BaseBrainStateMachine:
    """Base class for all brain state machines."""

    async def run(self) -> None:
        """Main execution loop."""
        try:
            # Initialize
            self.mbrain_state.current_state.state = BrainStateType.INIT
            await self._handle_init()

            # Run main logic
            self.mbrain_state.current_state.state = BrainStateType.RUNNING
            await self._handle_running()

            # Complete
            self.mbrain_state.current_state.state = BrainStateType.FINISHED
            await self._handle_finished()

        except Exception as e:
            # Error handling
            self.mbrain_state.current_state.state = BrainStateType.ERROR
            await self._handle_error(e)
```

### 2. Brain-Specific Implementation

```python
class KnowledgeBrain(BaseBrainStateMachine):
    async def _handle_running(self) -> None:
        """Knowledge brain main logic."""
        while self.iteration_count < self.max_iterations:
            # Check for stopping conditions
            if await self._should_stop():
                break

            # Get available tools
            tools = self._get_available_tools()

            # Make decision with DSPy
            decision = await self._make_decision(tools)

            # Execute tool
            if decision.tool_name:
                result = await self.execute_tool(
                    decision.tool_name,
                    decision.parameters
                )

                # Update working memory with result
                self.working_memory.write(
                    f"tool_{decision.tool_name}_result",
                    result
                )

            self.iteration_count += 1
```

## Tool Integration

### 1. Tool Discovery

Brains discover available tools based on configuration:

```python
def _get_available_tools(self) -> dict[str, dict[str, Any]]:
    """Get tools available to this brain."""
    tools = {}

    # Get shared tools (available to all brains)
    shared_tools = getattr(self.mbrain_state, 'shared_tools', {})
    tools.update(shared_tools)

    # Get brain-specific tools
    brain_name = self.mbrain_state.current_state.current_brain
    brain_tools = getattr(self.mbrain_state, f'{brain_name}_tools', {})
    tools.update(brain_tools)

    return tools
```

### 2. Tool Execution

```python
async def execute_tool(self, tool_name: str, parameters: dict) -> str:
    """Execute a tool with given parameters."""
    # Get tool function
    tool_func = self.tools.get(tool_name)
    if not tool_func:
        return f"Error: Tool '{tool_name}' not found"

    # Prepare parameters
    params = parameters.copy()
    params['mbrain'] = self.mbrain_state

    # Execute with error handling
    try:
        result = await tool_func(**params)

        # Log to journal
        self.mbrain_state.journal.log(
            f"Executed {tool_name}: {result[:100]}..."
        )

        return result

    except Exception as e:
        error_msg = f"Tool execution failed: {str(e)}"
        self.mbrain_state.notepad.write(error_msg, self.brain_name)
        return error_msg
```

## DSPy Integration

All M-brain decision making uses DSPy:

### 1. Decision Signatures

```python
class ToolSelectionSignature(dspy.Signature):
    """Select next tool to execute."""

    working_memory: str = dspy.InputField(
        desc="Current working memory contents"
    )
    available_tools: str = dspy.InputField(
        desc="List of available tools with descriptions"
    )
    notepad_contents: str = dspy.InputField(
        desc="Shared notepad contents from other brains"
    )

    reasoning: str = dspy.OutputField(
        desc="Reasoning for tool selection"
    )
    tool_name: str = dspy.OutputField(
        desc="Name of tool to execute or 'none'"
    )
    parameters: str = dspy.OutputField(
        desc="JSON parameters for the tool"
    )
```

### 2. Context Formatting

```python
async def _format_working_memory(self) -> str:
    """Format working memory for LLM context."""
    # Get memory entries within budget
    memory_str = self.working_memory.to_context_string(
        self.memory_config.working_memory_budget
    )

    # Add notepad contents
    notepad_str = self.mbrain_state.notepad.to_string(
        self.memory_config.notepad_budget
    )

    # Add recent tasks
    tasks_str = self.mbrain_state.task_list.to_context_string(
        self.memory_config.task_list_budget
    )

    return f"""
    Working Memory:
    {memory_str}

    Notepad:
    {notepad_str}

    Tasks:
    {tasks_str}
    """
```

## Narrative Logging

M-brain provides detailed narrative logs:

```python
class NarrativeLogger:
    def log_agent_monologue(self, thought: str) -> None:
        """Log agent's internal thoughts."""

    def log_tool_use(self, tool: str, params: dict, result: str) -> None:
        """Log tool execution details."""

    def log_brain_transition(self, from_brain: str, to_brain: str) -> None:
        """Log brain transitions."""

    def log_memory_operation(self, op: str, key: str, size: int) -> None:
        """Log memory operations."""
```

Example narrative log:
```
[2024-01-15 10:23:45] 🧠 Knowledge Brain Active
[2024-01-15 10:23:45] 💭 "User wants to analyze repository structure"
[2024-01-15 10:23:46] 🔧 Using tool: create_task
[2024-01-15 10:23:46] 📝 Task created: "Analyze repository structure"
[2024-01-15 10:23:47] 🔄 Transitioning to Doer brain
[2024-01-15 10:23:47] 🧠 Doer Brain Active
[2024-01-15 10:23:48] 🔧 Using tool: analyze_repository
```

## Agent Configuration

### 1. Brain Configuration in YAML

```yaml
# agent_types/analyst.yaml
name: analyst
display_name: Code Analyst

brains:
  knowledge:
    tool_categories:
      - memory
      - mail
      - tasks
      - knowledge
    knowledge_packs:
      - code_analysis_patterns
      - architecture_review
    priority: 1

  doer:
    tool_categories:
      - filesystem
      - repo_analysis
      - git
    priority: 2

  optimizer:
    tool_categories:
      - dspy_optimization
      - performance_analysis
    enabled: true
    priority: 3

starting_brain: knowledge

template_vars:
  max_iterations: 50
  memory_config:
    working_memory_budget: 0.4
    notepad_budget: 0.15
    task_list_budget: 0.1
```

### 2. Runtime Brain Loading

```python
class MBrainRuntimeLoader:
    async def load_brain_implementations(self, mbrain_state: MBrainState):
        """Load brain implementations from runtime."""
        for brain_name, config in mbrain_state.brain_configs.items():
            # Load brain module
            brain_module = await self.load_brain_module(brain_name)

            # Instantiate brain
            brain = brain_module.create_brain(
                mbrain_state=mbrain_state,
                config=config
            )

            # Register in state
            mbrain_state._brain_registry[brain_name] = brain
```

## Error Handling

### 1. Brain-Level Errors

```python
class BrainError(Exception):
    """Base exception for brain errors."""

    def __init__(self, brain_name: str, message: str):
        self.brain_name = brain_name
        self.message = message
        super().__init__(f"{brain_name}: {message}")

class BrainTransitionError(BrainError):
    """Error during brain transition."""
    pass

class BrainExecutionError(BrainError):
    """Error during brain execution."""
    pass
```

### 2. Recovery Patterns

```python
async def _handle_error(self, error: Exception) -> None:
    """Handle brain execution errors."""
    # Log to notepad for other brains
    self.mbrain_state.notepad.write(
        f"ERROR in {self.brain_name}: {str(error)}",
        author_brain=self.brain_name
    )

    # Check if fixer brain available
    if "fixer" in self.mbrain_state.brain_configs:
        # Transition to fixer
        await transition_to_brain(self.mbrain_state, "fixer")
    else:
        # Log and finish
        self.narrative_logger.log_agent_monologue(
            f"❌ Error occurred: {error}, no fixer brain available"
        )
```

## Performance Considerations

### 1. Memory Management

```python
# Automatic memory pruning
class WorkingMemory:
    def _ensure_within_budget(self) -> None:
        """Prune old entries to stay within token budget."""
        while self.get_token_usage() > self.memory_budget:
            # Remove oldest entries first
            if self.entries:
                removed = self.entries.pop(0)
                logger.debug(f"Pruned memory entry: {removed.key}")
```

### 2. Tool Caching

```python
# Cache expensive tool results
class ToolCache:
    def __init__(self, ttl_seconds: int = 300):
        self.cache: dict[str, CacheEntry] = {}
        self.ttl = ttl_seconds

    async def get_or_execute(self, tool_name: str, params: dict) -> str:
        cache_key = f"{tool_name}:{hash(json.dumps(params, sort_keys=True))}"

        # Check cache
        if cache_key in self.cache:
            entry = self.cache[cache_key]
            if time.time() - entry.timestamp < self.ttl:
                return entry.result

        # Execute and cache
        result = await execute_tool(tool_name, params)
        self.cache[cache_key] = CacheEntry(result, time.time())
        return result
```

## Best Practices

### 1. Brain Design

- **Single Responsibility**: Each brain should have one clear purpose
- **Clear Transitions**: Document when and why to transition
- **Error Recovery**: Always have a path to recover from errors
- **Memory Efficiency**: Clean up working memory regularly

### 2. Tool Selection

- **Minimal Tools**: Give each brain only necessary tools
- **Clear Naming**: Use descriptive tool names
- **Consistent Parameters**: Similar tools should have similar interfaces
- **Error Messages**: Return clear, actionable error messages

### 3. State Management

- **Atomic Updates**: Update state in atomic operations
- **Persistent State**: Important state in storage, not just memory
- **State Validation**: Validate state transitions
- **Recovery Points**: Create checkpoints for long operations

### 4. Communication

- **Use Notepad**: For inter-brain communication
- **Use Mail**: For inter-agent communication
- **Clear Messages**: Write clear, structured messages
- **Include Context**: Provide enough context for other brains

## Summary

The M-brain architecture provides:

1. **Specialized Processing**: Different brains for different tasks
2. **Flexible Coordination**: Brains can delegate and collaborate
3. **Robust Error Handling**: Automatic error recovery with fixer brain
4. **Memory Management**: Automatic budgeting and pruning
5. **Tool Integration**: Easy access to specialized tools
6. **Narrative Transparency**: Detailed logs of agent thinking

Key principles:
- Brains are independent but collaborative
- State machines provide structure
- DSPy handles all AI decisions
- Memory budgets prevent context overflow
- Tools extend brain capabilities
- Errors are opportunities for learning
