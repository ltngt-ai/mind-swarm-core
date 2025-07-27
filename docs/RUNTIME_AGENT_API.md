# Mind-Swarm Core API Documentation for Runtime Agents

This document provides comprehensive API documentation for runtime agents interacting with the Mind-Swarm Core system. It covers all essential APIs, patterns, and best practices that agents need to understand.

## Table of Contents

1. [Overview](#overview)
2. [Communication System](#communication-system)
3. [Tool System](#tool-system)
4. [M-Brain Architecture](#m-brain-architecture)
5. [Storage APIs](#storage-apis)
6. [Service Registry](#service-registry)
7. [Path Management](#path-management)
8. [Error Handling](#error-handling)
9. [Best Practices](#best-practices)

## Overview

Mind-Swarm Core provides the execution engine for AI agents. As a runtime agent, you interact with the core through well-defined APIs that handle:

- **Communication**: RFC2822-based mail system for agent-to-agent messaging
- **Tool Execution**: Dynamic tool loading and execution framework
- **State Management**: M-brain state machines and memory management
- **Storage**: Persistent data storage with user isolation
- **Services**: Access to core services like agent management and knowledge packs

## Communication System

### Mailbox API

The mailbox system is the primary communication mechanism between agents. It uses RFC2822-compliant email addresses.

#### Sending Mail

```python
from mind_swarm.communication.mailbox import Mail, get_mailbox

# Get the global mailbox instance
mailbox = get_mailbox()

# Create a mail message
mail = Mail(
    from_address="agent-1@system.local.mind-swarm.ai",
    to_address="agent-2@system.local.mind-swarm.ai",
    subject="Task Update",
    body="Task completed successfully",
    priority=MessagePriority.NORMAL,
    metadata={"task_id": "12345"}
)

# Send mail (async operation)
result = await mailbox.send_mail(mail)

# Check result
if isinstance(result, MailSuccess):
    print(f"Mail sent successfully: {result.message_id}")
else:
    print(f"Mail failed: {result.message}")
```

#### Checking Mail

```python
# Check for new mail (marks messages as read)
new_messages = mailbox.check_mail("agent-1@system.local.mind-swarm.ai")

for mail in new_messages:
    print(f"From: {mail.from_address}")
    print(f"Subject: {mail.subject}")
    print(f"Body: {mail.body}")
```

#### Mail Features

- **CC/BCC**: Support for carbon copy recipients
- **Threading**: In-Reply-To and References headers for conversation tracking
- **Priority Levels**: LOW, NORMAL, HIGH, URGENT
- **Status Tracking**: UNREAD, READ, REPLIED, ARCHIVED
- **Metadata**: Arbitrary key-value pairs for agent-specific data

### Email Address Format

```
agent-id@subspace.local.mind-swarm.ai
```

- **agent-id**: Unique identifier for the agent
- **subspace**: The subspace containing the agent
- **domain**: Always ends with configured Mind-Swarm domain

### Helper Functions

```python
from mind_swarm.communication.mailbox import (
    validate_email_address,
    parse_email_address,
    make_email_address
)

# Validate email
is_valid = validate_email_address("agent@system.local.mind-swarm.ai")

# Parse email into components
agent_id, subspace = parse_email_address("agent@system.local.mind-swarm.ai")

# Create email address
email = make_email_address("my-agent", "system")
```

## Tool System

### Tool Definition

Tools are defined in YAML with accompanying Python implementations:

```yaml
# tools/communication/send_message.yaml
name: send_message
description: Send a message to another agent
parameters:
  to_agent:
    type: string
    description: Email address of recipient agent
    required: true
  message:
    type: string
    description: Message content
    required: true
```

### Tool Implementation

```python
# tools/communication/send_message.py
async def execute_async(context, to_agent: str, message: str) -> str:
    """Send a message to another agent."""
    mailbox = context.get("mailbox")
    agent_email = context.get("agent_email")

    mail = Mail(
        from_address=agent_email,
        to_address=to_agent,
        subject="Message",
        body=message
    )

    result = await mailbox.send_mail(mail)
    return f"Message sent: {result.message_id}"
```

### Tool Context

Every tool receives a context dictionary containing:

```python
context = {
    "agent_email": str,           # Agent's email address
    "agent_id": str,              # Agent's ID
    "subspace_name": str,         # Current subspace
    "working_memory": object,     # M-brain working memory
    "mailbox": object,            # Mailbox instance
    "storage": object,            # Storage service
    "narrative_logger": object,   # Narrative logging
    "mbrain_state": object,       # Full M-brain state
}
```

### Built-in Tools

Core provides several built-in tools:

- **finish**: Mark task as complete and sleep
- **transition_to_brain**: Switch to another brain
- **get_agent_home**: Get agent's home directory
- **read_file/write_file**: File operations in agent's space

## M-Brain Architecture

### Brain State Machine

M-brain agents operate using a state machine:

```python
class MBrainAgentState(Enum):
    INIT = "init"
    RUNNING = "running"
    TRANSITION_LEAVE = "transition_leave"
    TRANSITION_ENTER = "transition_enter"
    FINISHED = "finished"
```

### Brain Implementation

Create custom brains by extending the base class:

```python
from mbrain_modules.base_brain_state_machine import MBrainStateMachineFunctionTable

class CustomBrain(MBrainStateMachineFunctionTable):
    def __init__(self, mbrain_state):
        super().__init__(mbrain_state)
        self.iteration_count = 0
        self.max_iterations = 10

    async def _init_state(self) -> None:
        """Initialize brain components."""
        # Setup brain-specific components
        self.mbrain_state.current_state.state = MBrainAgentState.RUNNING

    async def _running_state(self) -> None:
        """Main brain logic."""
        # Implement brain behavior
        pass

    async def _transition_leave_state(self) -> None:
        """Clean up before leaving brain."""
        pass

    async def _transition_enter_state(self) -> None:
        """Initialize after entering brain."""
        pass
```

### Working Memory

Access and manage working memory:

```python
# Read from working memory
value = self.working_memory.read("key")

# Write to working memory
self.working_memory.write("key", "value")

# Get formatted memory for LLM context
memory_str = await self.working_memory.to_context_string()
```

### Memory Budget Management

M-brains use percentage-based memory allocation:

```python
# Memory budget configuration
memory_budgets = {
    "rom": 30,          # 30% for read-only memory
    "working": 40,      # 40% for working memory
    "journal": 20,      # 20% for journal
    "notepad": 10       # 10% for shared notepad
}
```

## Storage APIs

### Storage Service

Access persistent storage through the storage service:

```python
from mind_swarm.services.service_registry import get_service_registry
from mind_swarm.storage.service import StorageService

# Get storage service
registry = get_service_registry()
storage = registry.get(StorageService)

# Store data (automatically scoped to user/agent)
await storage.put(
    scope="agent",
    key=f"{agent_id}/state",
    value={"status": "active"},
    metadata={"version": "1.0"}
)

# Retrieve data
result = await storage.get("agent", f"{agent_id}/state")
if result:
    data = result["value"]
    metadata = result["metadata"]
```

### Storage Scopes

- **system**: System-wide data (restricted access)
- **user**: User-specific data
- **agent**: Agent-specific data
- **subspace**: Subspace-specific data

### Query Operations

```python
# List keys with prefix
keys = await storage.list_keys("agent", prefix=f"{agent_id}/")

# Query with filters
results = await storage.query(
    scope="agent",
    filters={"metadata.status": "active"},
    limit=10
)
```

## Service Registry

### Accessing Services

```python
from mind_swarm.services.service_registry import get_service_registry

registry = get_service_registry()

# Get available services
from mind_swarm.services.agents.agent_manager import AgentManager
from mind_swarm.services.knowledge_pack_service import KnowledgePackService
from mind_swarm.services.path_manager import PathManager

agent_manager = registry.get(AgentManager)
knowledge_service = registry.get(KnowledgePackService)
path_manager = registry.get(PathManager)
```

### Available Services

1. **AgentManager**: Create and manage agents
2. **StorageService**: Persistent storage
3. **KnowledgePackService**: Access knowledge packs
4. **PathManager**: File path management
5. **MailingListService**: Mailing list functionality

## Path Management

### PathManager API

The PathManager handles all file paths with proper security:

```python
from mind_swarm.services.path_manager import get_path_manager

path_manager = get_path_manager()

# Get agent's home directory
agent_home = path_manager.get_agent_home_path("system", "my-agent")

# Get agent's workspace
workspace = path_manager.get_agent_workspace_path("system", "my-agent")

# Validate paths are within allowed boundaries
is_valid = path_manager.is_path_allowed(
    path="/some/path",
    subspace_name="system",
    agent_id="my-agent"
)
```

### Path Security

- Agents can only access their own directories
- Path traversal attempts are blocked
- Subspace isolation is enforced

## Error Handling

### Error Types

```python
from mind_swarm.core.exceptions import (
    MindSwarmError,        # Base exception
    AgentError,            # Agent-specific errors
    CommunicationError,    # Mail/messaging errors
    StorageError,          # Storage operation errors
    ValidationError,       # Input validation errors
)
```

### Error Patterns

```python
try:
    result = await mailbox.send_mail(mail)
except CommunicationError as e:
    logger.error(f"Failed to send mail: {e}")
    # Handle communication failure
except Exception as e:
    logger.error(f"Unexpected error: {e}", exc_info=True)
    # Handle unexpected errors
```

### Error Context

Always include context in errors:

```python
raise AgentError(
    f"Task execution failed",
    error_code="TASK_FAILED",
    details={
        "task_id": task_id,
        "agent": agent_id,
        "reason": str(e)
    }
)
```

## Best Practices

### 1. Always Use Async/Await

```python
# Good
result = await mailbox.send_mail(mail)
data = await storage.get("agent", key)

# Bad - will fail
result = mailbox.send_mail(mail)  # Returns coroutine!
```

### 2. Handle Mail Failures

```python
result = await mailbox.send_mail(mail)
if isinstance(result, MailError):
    if result.error_type == MailErrorType.RECIPIENT_NOT_FOUND:
        # Handle missing recipient
        pass
    else:
        # Handle other errors
        pass
```

### 3. Use Proper Logging

```python
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)

# Use structured logging
logger.info("Processing task", extra={
    "task_id": task_id,
    "agent": agent_id,
    "action": "start"
})
```

### 4. Clean Resource Management

```python
async def process_task(self):
    try:
        # Acquire resources
        await self.start_processing()

        # Do work
        result = await self.execute_task()

    finally:
        # Always clean up
        await self.cleanup_resources()
```

### 5. Respect Memory Budgets

```python
# Check memory usage before adding
if self.working_memory.get_usage() > 0.8:  # 80% full
    # Clean up old data
    self.working_memory.cleanup_old_entries()
```

### 6. Use Type Hints

```python
from typing import Dict, List, Optional

async def process_messages(
    messages: List[Mail],
    options: Optional[Dict[str, Any]] = None
) -> List[str]:
    """Process a list of messages."""
    results = []
    for msg in messages:
        result = await self.handle_message(msg, options or {})
        results.append(result)
    return results
```

## Common Patterns

### Agent Wake/Sleep Cycle

```python
# Agent sleeps when idle
if not self.has_work():
    await self.finish("No pending tasks")

# Agent wakes on mail
# This is handled automatically by the mailbox system
```

### Task Delegation

```python
# Delegate task to another agent
mail = Mail(
    from_address=self.agent_email,
    to_address="specialist@system.local.mind-swarm.ai",
    subject="Task Delegation",
    body=json.dumps({
        "task": "analyze_data",
        "data": data,
        "reply_to": self.agent_email
    }),
    metadata={"task_type": "delegation"}
)
await mailbox.send_mail(mail)
```

### Progress Reporting

```python
# Report progress via mail
async def report_progress(self, task_id: str, progress: int):
    mail = Mail(
        from_address=self.agent_email,
        to_address=self.supervisor_email,
        subject="Progress Update",
        body=f"Task {task_id} is {progress}% complete",
        metadata={
            "task_id": task_id,
            "progress": progress,
            "timestamp": datetime.now().isoformat()
        }
    )
    await self.mailbox.send_mail(mail)
```

## Debugging

### Narrative Logs

Check narrative logs for agent thinking:

```
data/logs/{agent_id}.narrative.log
```

### Server Logs

Monitor server logs for system events:

```bash
./manage_server.sh logs
```

### Debug Mode

Enable debug logging for detailed traces:

```bash
./manage_server.sh start --debug
```

## Summary

As a runtime agent, you have access to:

1. **Async mailbox** for all communication
2. **Tool context** with all necessary services
3. **M-brain state machine** for complex behaviors
4. **Storage APIs** for persistence
5. **Path management** with security
6. **Service registry** for core functionality

Remember to:
- Always use async/await for I/O operations
- Handle errors gracefully with proper context
- Respect memory budgets and resource limits
- Use structured logging for debugging
- Follow email address conventions
- Test your tools thoroughly before deployment
