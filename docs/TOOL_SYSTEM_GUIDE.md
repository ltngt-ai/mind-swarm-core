# Tool System Implementation Guide

This guide provides comprehensive documentation for creating and using tools in the Mind-Swarm runtime system. Tools are pure Python functions that extend M-brain agent capabilities.

## Tool Architecture

Tools in Mind-Swarm are Python functions in the runtime repository that M-brain agents can call. They live in:

```
mind-swarm-runtime/
└── mbrain_modules/
    └── tools/
        ├── filesystem.py     # File operations
        ├── mail.py          # Mail/communication tools
        ├── tasks.py         # Task management
        ├── memory.py        # Memory operations
        ├── knowledge/       # Knowledge discovery tools
        └── repo_analysis/   # Repository analysis tools
```

## Tool Implementation Pattern

Tools are async Python functions that receive the M-brain state as their first parameter:

```python
async def tool_name(mbrain: 'MBrainState', param1: str, param2: int = 10) -> str:
    """Tool description for the agent.

    Args:
        mbrain: The M-Brain state (automatically passed)
        param1: Description of parameter
        param2: Optional parameter with default

    Returns:
        Human-readable result string

    Example:
        result = await tool_name(mbrain, "value", 20)
    """
    # Tool implementation
    return "Result"
```

## Real Examples

### Simple Tool - Check Mail

```python
async def check_mail(mbrain: 'MBrainState', limit: int = 10) -> str:
    """Check recent mail messages.

    Args:
        limit: Maximum number of messages to return (default: 10)

    Returns:
        Formatted list of recent mail messages

    Example:
        mail = await check_mail(mbrain, limit=5)
    """
    # Use the conversation history method which accesses the mailbox correctly
    history = mbrain.get_conversation_history(limit=limit, format="simple")

    if "No conversation history" in history:
        return "No mail messages"

    return history
```

### Tool with External Service Access

```python
async def send_mail(mbrain: 'MBrainState', to: str, subject: str, body: str,
                   cc: Optional[List[str]] = None, bcc: Optional[List[str]] = None) -> str:
    """Send a mail message to another agent with optional CC and BCC.

    Args:
        to: Recipient email address (e.g., 'ui_agent@project.local')
        subject: Message subject
        body: Message body
        cc: Optional list of CC recipients
        bcc: Optional list of BCC recipients

    Returns:
        Success or error message
    """
    try:
        from mind_swarm.communication.mailbox import get_mailbox, Mail
        from mind_swarm.core.logging import get_logger

        logger = get_logger(__name__)
        mailbox = get_mailbox()

        mail = Mail(
            to_address=to,
            from_address=mbrain.agent_email,
            subject=subject,
            body=body,
            cc=cc or [],
            bcc=bcc or []
        )

        success = await mailbox.send_mail(mail)

        if success:
            # Log in notepad for other brains to see
            mbrain.notepad.write(
                content=f"Sent mail to {to}: {subject}",
                author_brain=mbrain.current_state.current_brain or "unknown"
            )
            return f"Mail sent to {to}"
        else:
            return f"Failed to send mail to {to}"

    except Exception as e:
        return f"Error sending mail: {str(e)}"
```

### Tool with Sandboxed Execution

```python
async def read_file(mbrain: 'MBrainState', path: str) -> str:
    """Read a file from the agent's sandbox.

    Args:
        mbrain: The M-Brain state
        path: Path to the file (within sandbox)

    Returns:
        File contents or error message

    Example:
        content = await read_file(mbrain, "/work/project/README.md")
        content = await read_file(mbrain, "/home/mayor/notes.txt")
    """
    # Execute the read_file.py script in the sandbox
    from mind_swarm.tools.sandboxed_executor import execute_command_sandboxed
    from mind_swarm.services.path_manager import get_path_manager

    path_manager = get_path_manager()
    subspace_path = path_manager.find_subspace_by_name(mbrain.subspace_name)
    if not subspace_path:
        return f"CRITICAL ERROR: Subspace not found: {mbrain.subspace_name}"

    args = {"path": path}

    cmd_result = await execute_command_sandboxed(
        agent_id=mbrain.agent_id,
        subspace_name=mbrain.subspace_name,
        subspace_path=str(subspace_path),
        command="read_file",
        args=args,
        capture_stdout_stderr=True
    )

    if cmd_result.success:
        return cmd_result.stdout
    else:
        return f"Error reading file: {cmd_result.error}"
```

## MBrain State Access

Tools receive the full M-brain state object which provides access to everything they need:

```python
# Available through mbrain parameter:
mbrain.agent_id           # Agent's unique ID
mbrain.agent_email        # Agent's email address
mbrain.subspace_name      # Current subspace

# Memory components
mbrain.working_memory     # Working memory for this brain
mbrain.notepad           # Shared notepad between brains
mbrain.task_list         # Task management
mbrain.journal           # Agent's journal

# Current state
mbrain.current_state.current_brain    # Active brain name
mbrain.current_state.state           # State machine state

# Services (accessed through imports, not mbrain)
from mind_swarm.communication.mailbox import get_mailbox
from mind_swarm.services.path_manager import get_path_manager
from mind_swarm.storage.service import get_storage_service
```

## Tool Discovery

Tools are automatically discovered by the M-brain system through the `_get_available_tools()` method:

```python
# In base_brain_state_machine.py
def _get_available_tools(self) -> Dict[str, Dict[str, Any]]:
    """Get all available tools for this brain with their metadata."""
    tools = {}

    # Get shared tools from mbrain_state
    shared_tools = getattr(self.mbrain_state, 'shared_tools', {})
    tools.update(shared_tools)

    # Get brain-specific tools
    brain_name = self.mbrain_state.current_state.current_brain
    brain_specific_tools = getattr(self.mbrain_state, f'{brain_name}_tools', {})
    tools.update(brain_specific_tools)

    return tools
```

## Tool Categories

Tools are organized by category in the agent YAML configuration:

```yaml
# agent_types/researcher.yaml
brains:
  knowledge:
    tool_categories:
      - memory         # Working memory tools
      - mail          # Communication tools
      - knowledge     # Knowledge discovery
      - tasks         # Task management
      - filesystem    # File operations
```

## Built-in Tools

### Core Tools (in mbrain.py)

```python
async def finish(mbrain: 'MBrainState', reason: str = "Task completed") -> str:
    """Mark the current task as complete and go to sleep."""

async def transition_to_brain(mbrain: 'MBrainState', brain_name: str) -> str:
    """Transition to another brain (knowledge, doer, optimizer, etc)."""

async def get_agent_home(mbrain: 'MBrainState') -> str:
    """Get the path to the agent's home directory."""
```

### Memory Tools (in memory.py)

```python
async def search_working_memory(mbrain: 'MBrainState', query: str, limit: int = 10) -> str:
    """Search through working memory for relevant information."""

async def summarize_working_memory(mbrain: 'MBrainState') -> str:
    """Get a summary of current working memory contents."""
```

### Task Tools (in tasks.py)

```python
async def create_task(mbrain: 'MBrainState', description: str, priority: str = "medium") -> str:
    """Create a new task in the task list."""

async def update_task(mbrain: 'MBrainState', task_id: str, status: str, notes: str = "") -> str:
    """Update an existing task's status."""

async def list_tasks(mbrain: 'MBrainState', status: Optional[str] = None) -> str:
    """List tasks, optionally filtered by status."""
```

## Knowledge Packs for Tools

Tools can have associated knowledge packs that provide additional context:

```
mind-swarm-runtime/
└── knowledge/
    └── tools/
        ├── filesystem_tools.md      # Documentation for filesystem tools
        ├── mail_tools_advanced.md   # Advanced mail patterns
        └── optimization_tools.md    # DSPy optimization tools
```

## Error Handling

Tools should return human-readable error messages:

```python
async def risky_operation(mbrain: 'MBrainState', target: str) -> str:
    """Perform operation that might fail."""
    try:
        # Attempt operation
        result = await perform_operation(target)
        return f"Successfully completed operation on {target}"

    except FileNotFoundError:
        return f"Error: Could not find {target}"

    except PermissionError:
        return f"Error: No permission to access {target}"

    except Exception as e:
        # Log for debugging but return simple message
        logger.error(f"Unexpected error in risky_operation: {e}", exc_info=True)
        return f"Error: Operation failed - {type(e).__name__}"
```

## Testing Tools

### Unit Testing Pattern

```python
# tests/test_mail_tools.py
import pytest
from mbrain_modules.tools.mail import send_mail, check_mail

class MockMBrainState:
    def __init__(self):
        self.agent_email = "test@system.local.mind-swarm.ai"
        self.notepad = MockNotepad()
        self.current_state = MockCurrentState()

    def get_conversation_history(self, limit=10, format="simple"):
        return "No conversation history"

async def test_check_mail_empty():
    mbrain = MockMBrainState()
    result = await check_mail(mbrain)
    assert result == "No mail messages"
```

### Integration Testing

```python
async def test_mail_tool_integration(live_mbrain_state):
    """Test mail tools with real mbrain state."""
    # Send mail
    result = await send_mail(
        live_mbrain_state,
        to="other@system.local.mind-swarm.ai",
        subject="Test",
        body="Test message"
    )
    assert "Mail sent" in result

    # Check it was received
    history = await check_mail(live_mbrain_state)
    assert "Test message" in history
```

## Best Practices

### 1. Always Return Strings

Tools should return human-readable strings, not complex objects:

```python
# Good
async def get_status(mbrain: 'MBrainState') -> str:
    status = calculate_status()
    return f"Current status: {status['state']} ({status['progress']}% complete)"

# Bad - returns dict
async def get_status(mbrain: 'MBrainState') -> dict:
    return {"state": "running", "progress": 45}
```

### 2. Use Narrative Logger

Log important actions for transparency:

```python
async def important_operation(mbrain: 'MBrainState', target: str) -> str:
    # Get narrative logger if available
    narrative_logger = getattr(mbrain, 'narrative_logger', None)

    if narrative_logger:
        narrative_logger.log_agent_monologue(f"🔧 Starting operation on {target}")

    result = await perform_operation(target)

    if narrative_logger:
        narrative_logger.log_agent_monologue(f"✅ Operation completed: {result}")

    return result
```

### 3. Handle Async Properly

All tools must be async:

```python
# Good - async tool
async def fetch_data(mbrain: 'MBrainState', url: str) -> str:
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            return await response.text()

# Bad - sync tool won't work
def fetch_data(mbrain: 'MBrainState', url: str) -> str:
    return requests.get(url).text()
```

### 4. Validate Inputs

Check parameters before using them:

```python
async def write_file(mbrain: 'MBrainState', path: str, content: str) -> str:
    # Validate inputs
    if not path:
        return "Error: Path cannot be empty"

    if path.startswith("/") or ".." in path:
        return "Error: Invalid path - must be relative and within workspace"

    if len(content) > 10_000_000:  # 10MB
        return "Error: Content too large (max 10MB)"

    # Proceed with operation
    # ...
```

### 5. Use Type Hints

Proper type hints help with documentation and IDE support:

```python
from typing import Optional, List, Dict, Any

async def complex_tool(
    mbrain: 'MBrainState',
    required_param: str,
    optional_param: Optional[int] = None,
    list_param: List[str] = None,
    config: Dict[str, Any] = None
) -> str:
    """Tool with various parameter types."""
    # Implementation
```

## Common Patterns

### Tool Composition

Tools can call other tools through the brain's execute_tool method:

```python
async def composite_operation(mbrain: 'MBrainState', project_name: str) -> str:
    """Create project with multiple steps."""
    results = []

    # Use the brain's tool executor
    brain = mbrain._brain_registry.get(mbrain.current_state.current_brain)
    if not brain:
        return "Error: Could not access current brain"

    # Create directory
    result = await brain.execute_tool("create_directory", {"path": project_name})
    results.append(result)

    # Initialize git
    result = await brain.execute_tool("git_init", {"path": project_name})
    results.append(result)

    # Create README
    result = await brain.execute_tool("write_file", {
        "path": f"{project_name}/README.md",
        "content": f"# {project_name}\n\nCreated by Mind-Swarm"
    })
    results.append(result)

    return "\n".join(results)
```

### Progress Reporting

For long operations, update the notepad:

```python
async def long_operation(mbrain: 'MBrainState', items: List[str]) -> str:
    """Process many items with progress updates."""
    total = len(items)

    for i, item in enumerate(items):
        # Update progress in notepad
        mbrain.notepad.write(
            content=f"Processing item {i+1}/{total}: {item}",
            author_brain=mbrain.current_state.current_brain
        )

        # Process item
        await process_item(item)

    return f"Processed {total} items successfully"
```

## Summary

Key points for tool development in Mind-Swarm:

1. **Simple Interface**: Just `async def tool(mbrain, **params) -> str`
2. **Pure Python**: No YAML definitions needed
3. **MBrain State**: Full access to agent state and services
4. **Auto-discovery**: Tools found by category in runtime
5. **String Returns**: Always return human-readable strings
6. **Error Handling**: Return error messages, don't raise
7. **Async Required**: All tools must be async functions

Tools are the primary way agents interact with the world - keep them simple, focused, and well-documented!
