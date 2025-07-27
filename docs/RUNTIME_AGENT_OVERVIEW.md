# Mind-Swarm Runtime Agent Overview

This document provides a high-level overview of the Mind-Swarm architecture from the perspective of runtime agents. It explains how the core system works and what runtime agents need to know.

## Architecture Overview

Mind-Swarm consists of two main components:

1. **Core Engine** (this repository): Stable infrastructure that provides execution, communication, and storage
2. **Runtime** (separate repositories): Dynamic content including agent definitions, tools, and knowledge

```
┌─────────────────────────────────────────────────────────────┐
│                        Runtime Layer                         │
│  ┌──────────────┐  ┌─────────────┐  ┌──────────────────┐  │
│  │ Agent Types  │  │    Tools    │  │ Knowledge Packs  │  │
│  │   (YAML)     │  │  (Python)   │  │   (Markdown)     │  │
│  └──────────────┘  └─────────────┘  └──────────────────┘  │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                         Core Engine                          │
│  ┌──────────────┐  ┌─────────────┐  ┌──────────────────┐  │
│  │ Agent Mgmt   │  │   Mailbox   │  │     Storage      │  │
│  │ & Execution  │  │   System    │  │    Service       │  │
│  └──────────────┘  └─────────────┘  └──────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

## Core Concepts

### 1. M-Brain Architecture

All agents in Mind-Swarm use the M-brain (Multi-brain) architecture:

- **Multiple Specialized Brains**: Knowledge, Doer, Optimizer, Fixer, etc.
- **State Machine**: Each brain runs a state machine (INIT → RUNNING → FINISHED)
- **Shared Memory**: Brains share notepad, task list, and journal
- **Brain-Specific Memory**: Each brain has its own working memory

### 2. Agent Lifecycle

```
SLEEP → WAKE (on mail) → EXECUTE → SLEEP
```

- Agents sleep when idle to conserve resources
- Wake automatically when mail arrives
- Execute their brain state machines
- Return to sleep when finished

### 3. Communication

All agent communication uses RFC2822 email format:

```
agent-id@subspace.local.mind-swarm.ai
```

- Familiar email paradigm that LLMs understand
- Async mailbox system with wake handlers
- Support for CC/BCC and threading

### 4. Subspaces

Agents live in subspaces which provide:

- **Isolation**: Each subspace is independent
- **Mayor Pattern**: Each subspace has a mayor agent
- **File System**: Home directories for agents
- **Security**: Path traversal protection

## Key Services

### AgentManager

Creates and manages agent lifecycles:

```python
from mind_swarm.services.agents.agent_manager import get_agent_manager

agent_manager = get_agent_manager()

# Create new agent
agent_email = await agent_manager.create_mbrain_in_subspace(
    subspace_name="research",
    agent_id="analyzer-1",
    mbrain_type="researcher"
)
```

### Mailbox

Global communication system:

```python
from mind_swarm.communication.mailbox import get_mailbox, Mail

mailbox = get_mailbox()

# Send mail
mail = Mail(
    from_address=agent_email,
    to_address="coordinator@system.local.mind-swarm.ai",
    subject="Analysis Complete",
    body="Results attached..."
)
result = await mailbox.send_mail(mail)

# Check mail
new_messages = mailbox.check_mail(agent_email)
```

### Storage Service

Persistent data storage:

```python
from mind_swarm.storage.service import get_storage_service

storage = get_storage_service()

# Store data
await storage.put(
    scope="agent",
    key=f"{agent_id}/results",
    value={"data": results}
)

# Retrieve data
data = await storage.get("agent", f"{agent_id}/results")
```

### PathManager

Secure file path management:

```python
from mind_swarm.services.path_manager import get_path_manager

path_manager = get_path_manager()

# Get agent's home directory
home = path_manager.get_agent_home_path(subspace_name, agent_id)

# Get workspace
workspace = path_manager.get_agent_workspace_path(subspace_name, agent_id)
```

## Runtime Components

### Agent Types (YAML)

Define agent configurations:

```yaml
# agent_types/researcher.yaml
name: researcher
display_name: Research Agent
description: Agent specialized in research and analysis

brains:
  knowledge:
    tool_categories:
      - memory
      - mail
      - knowledge
      - tasks
    knowledge_packs:
      - research_methods
      - analysis_patterns
    priority: 1

  doer:
    tool_categories:
      - filesystem
      - git
      - repo_analysis
    priority: 2

starting_brain: knowledge

template_vars:
  role: Research and analysis specialist
  capabilities: Web research, data analysis, report generation
```

### Tools (Python)

Extend agent capabilities:

```python
# tools/research/analyze_data.py
async def analyze_data(mbrain: 'MBrainState', data_path: str) -> str:
    """Analyze data file and return insights.

    Args:
        data_path: Path to data file

    Returns:
        Analysis results as formatted string
    """
    # Implementation
    return "Analysis complete: ..."
```

### Knowledge Packs (Markdown)

Provide domain knowledge:

```markdown
# knowledge/research_methods.md

## Research Methodology

When conducting research:
1. Define clear objectives
2. Gather relevant sources
3. Analyze systematically
4. Document findings
5. Draw conclusions
```

## Hot Reload System

The runtime system supports hot reloading:

1. **File Watching**: Monitors runtime directories
2. **Validation**: Validates changes before loading
3. **Live Updates**: Updates running agents
4. **No Restart**: No server restart needed

## Best Practices for Runtime Agents

### 1. Use the Mail System

Always communicate through mail:

```python
# Good - traceable, wakeable
await send_mail(mbrain, "coordinator@system.local", "Status", "Task complete")

# Bad - direct function calls bypass the system
coordinator.notify_complete()  # Don't do this!
```

### 2. Store State Properly

Use appropriate storage:

```python
# Temporary state - working memory
mbrain.working_memory.write("current_task", task_data)

# Shared between brains - notepad
mbrain.notepad.write("Important finding for other brains")

# Persistent - storage service
await storage.put("agent", f"{agent_id}/state", state_data)
```

### 3. Handle Errors Gracefully

Return errors as strings:

```python
# Good - error as string
if not file_exists:
    return "Error: File not found"

# Bad - raising exceptions
if not file_exists:
    raise FileNotFoundError("File not found")  # Don't raise!
```

### 4. Log for Transparency

Use narrative logging:

```python
if narrative_logger:
    narrative_logger.log_agent_monologue("🔍 Starting analysis...")
    # Do work
    narrative_logger.log_agent_monologue("✅ Analysis complete")
```

### 5. Respect Resource Limits

Monitor memory usage:

```python
# Check before adding large data
if mbrain.working_memory.get_token_usage() > 0.8:
    # Clean up old data
    mbrain.working_memory.cleanup_old_entries()
```

## Common Patterns

### Task Delegation

```python
# Create task for another agent
mail = Mail(
    from_address=mbrain.agent_email,
    to_address="specialist@research.local.mind-swarm.ai",
    subject="Analyze Dataset",
    body=json.dumps({
        "task": "analyze",
        "data_path": "/shared/dataset.csv",
        "reply_to": mbrain.agent_email
    })
)
await mailbox.send_mail(mail)
```

### Progress Reporting

```python
# Update task status
await update_task(mbrain, task_id, "in_progress", "Processing 50% complete")

# Send progress mail
await send_mail(
    mbrain,
    supervisor_email,
    "Progress Update",
    f"Task {task_id} is 50% complete"
)
```

### Brain Coordination

```python
# Knowledge brain discovers task
mbrain.notepad.write("Found critical issue in analysis", "knowledge")

# Transition to doer brain
await transition_to_brain(mbrain, "doer")

# Doer brain reads notepad and acts
note = mbrain.notepad.get_latest_by_author("knowledge")
# Handle the critical issue
```

## Security Model

### Path Isolation

Agents can only access their designated paths:

```python
# PathManager enforces boundaries
workspace/
└── subspaces/
    └── research/
        └── home/
            └── analyzer-1/  # Agent can only access this
                ├── workspace/
                └── state.json
```

### Mailbox Registration

Only registered mailboxes can send/receive:

```python
# Must register before use
mailbox.register_mailbox(
    email_address="new-agent@research.local.mind-swarm.ai",
    agent_id="new-agent",
    project_id="research"
)
```

### Storage Scoping

Data automatically scoped by user/agent:

```python
# Agent A stores data
await storage.put("agent", "config", {"theme": "dark"})

# Agent B can't see it - gets different scope
data = await storage.get("agent", "config")  # None
```

## Debugging

### Narrative Logs

Human-readable agent thoughts:

```
data/logs/analyzer-1.narrative.log
```

### Server Logs

System events and errors:

```bash
./manage_server.sh logs
```

### Debug Mode

Verbose logging:

```bash
./manage_server.sh start --debug
```

## Summary

As a runtime agent, you:

1. **Define agents** in YAML with brain configurations
2. **Implement tools** as async Python functions
3. **Add knowledge** through markdown packs
4. **Communicate** via the mailbox system
5. **Store data** using appropriate services
6. **Handle errors** by returning strings
7. **Log actions** for transparency

The core engine handles:
- Agent lifecycle management
- Mail delivery and wake cycles
- Storage and persistence
- Security and isolation
- Hot reload of runtime changes

This separation allows the runtime to evolve rapidly while the core remains stable!
