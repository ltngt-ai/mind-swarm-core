# M-Brain Memory Architecture

## Overview

The M-Brain memory architecture provides a sophisticated system for multi-brain coordination, memory curation, and task management. This document describes the complete architecture including recent enhancements.

## Core Components

### 1. MBrainState

The central state manager that provides:
- **Unified state** across all brains
- **Brain-specific views** with appropriate context
- **Memory curation** with token budgeting
- **Task management** via shared task list
- **Shared notepad** for freeform communication

### 2. Memory Systems

#### 2.1 Structured Memory

**SharedStaticMemory**: Agent-level identity and configuration
- Agent ID, project ID, email
- Shared knowledge packs
- Brain tool synopses

**BrainMemoryEntry**: Per-brain working memory
- Timestamped entries
- Key-value pairs for flexibility
- Brain-specific context

**CuratedMemory**: Token-aware memory management
- Priority-based items (CRITICAL, IMPORTANT, SUPPLEMENTAL, ARCHIVAL)
- Token counting and budgeting
- Relevance scoring
- Automatic curation based on context

#### 2.2 Freeform Memory (Shared Notepad)

A new addition providing an escape hatch when structured memory is too restrictive:

```python
# Write a note for the other brain
notepad.write(
    content="The user seems frustrated with the project list format. Consider a more friendly response.",
    author_brain="knowledge",
    tags=["user_feedback", "tone"],
    references={"task_id": "task_123"}
)
```

Features:
- **Unstructured notes** between brains
- **Tags** for categorization
- **References** to link to tasks, knowledge items
- **Search** by tags, author, content
- **Update/append** existing notes

### 3. Memory Curation

The `MBrainMemoryCurator` provides intelligent memory management:

#### For Knowledge Brain:
1. Critical items (context, mail)
2. Static knowledge relevant to task
3. Task list state
4. Historical context if space permits
5. Notepad recent entries

#### For Doer Brain:
1. Actionable knowledge from knowledge brain
2. Required parameters
3. Execution context
4. Tool capabilities
5. Relevant notepad entries

### 4. Task Management

The shared `TaskList` provides:
- **Task lifecycle**: PENDING → IN_PROGRESS → COMPLETED/FAILED/BLOCKED
- **Rich context** per task:
  - Curated context from knowledge brain
  - Expanded knowledge
  - Execution hints
  - Required parameters
- **Task updates** via tools (not hardcoded)

## Brain Coordination Flow

### 1. Knowledge → Doer Transition

```python
# Knowledge brain adds task with full context
task = mbrain_state.task_list.add_task(
    description="Send project list to user",
    curated_context={
        "user_email": "user@example.com",
        "format": "JSON",
        "requirements": {...}
    },
    expanded_knowledge="Knowledge about project list formatting...",
    suggested_tools=["list_projects", "send_mail"],
    required_parameters={
        "to": "user@example.com",
        "subject": "Project List"
    }
)

# Write note about special considerations
mbrain_state.notepad.write(
    "User prefers concise responses. Keep email brief.",
    tags=["user_preference"]
)

# Transition with curated memory
curated = mbrain_state.curate_memory_for_brain("doer", context, ...)
```

### 2. Doer Execution

```python
# Doer reads pending tasks
pending = mbrain_state.task_list.get_pending_tasks()

# Mark task in progress
task.mark_in_progress()

# Execute using curated context...

# Update task status
task.mark_completed(result="Email sent successfully")

# Write execution notes
mbrain_state.notepad.write(
    "Project list sent. User responded positively.",
    tags=["execution_result"],
    references={"task_id": task.id}
)
```

### 3. Doer → Knowledge Feedback

```python
# Log execution results
mbrain_state.add_tool_execution("send_mail", args, result)

# Record discovered information
mbrain_state.knowledge.relevant_knowledge["user_format_preference"] = {
    "content": "User prefers JSON with specific fields",
    "source": "execution_observation"
}

# Write notes about gaps
mbrain_state.notepad.write(
    "Need knowledge pack about JSON formatting standards",
    tags=["knowledge_gap", "request"]
)
```

## New Tools for Memory Management

### Notepad Tools
- **notepad_write**: Write notes for brain communication
- **notepad_read**: Read notes (by ID, tags, or recent)
- **notepad_update**: Update/append to existing notes

### Task Tools
- **task_update**: Update task status (in_progress, completed, blocked, failed)
- **task_list**: Get tasks by status (existing)

## Benefits of This Architecture

1. **Flexibility**: Structured memory for reliability + notepad for edge cases
2. **Transparency**: Brains can explain their reasoning via notes
3. **Learning**: Knowledge gaps and execution results feed back
4. **Decoupling**: No hardcoded task management in brain modules
5. **Token Efficiency**: Smart curation based on priority and relevance

## Example: Complex Task Flow

```python
# Knowledge brain identifies complex task
knowledge_note = notepad.write(
    "User wants project creation. This is complex - need to gather:\n" +
    "1. Project name and description\n" +
    "2. Initial team members\n" +
    "3. Repository settings\n" +
    "Breaking into subtasks...",
    tags=["planning", "complex_task"]
)

# Create subtasks
task1 = task_list.add_task("Gather project details from user", ...)
task2 = task_list.add_task("Validate project name availability", ...)
task3 = task_list.add_task("Create project with settings", ...)

# Link tasks via notepad
notepad.write(
    f"Task sequence: {task1.id} → {task2.id} → {task3.id}",
    tags=["task_sequence"],
    references={"tasks": [task1.id, task2.id, task3.id]}
)

# Doer executes and updates
task_update(task1.id, "completed", result="Got name: MindSwarm2")
notepad.write(
    "Project name 'MindSwarm2' provided by user. Proceeding to validation.",
    tags=["progress"],
    references={"task_id": task1.id}
)
```

## Implementation Status

### Completed
- ✅ MBrainState with memory curation
- ✅ Shared notepad implementation
- ✅ Task list with rich context
- ✅ Memory token budgeting
- ✅ Brain-specific views
- ✅ Tools for notepad and task updates

### TODO
- 🔄 Update brain modules to use task_update tool
- 🔄 Implement notepad context in memory curation
- 🔄 Add notepad search to knowledge exploration
- 🔄 Create knowledge packs for new tools
- 🔄 Test with various task complexities

## Best Practices

1. **Use structured memory** for well-defined data (tasks, parameters)
2. **Use notepad** for reasoning, observations, questions
3. **Tag notepad entries** for easy searching
4. **Update tasks promptly** to maintain accurate state
5. **Curate memory** based on current task relevance
6. **Write concise notes** - other brain has limited context

This architecture provides the foundation for sophisticated multi-brain coordination while maintaining flexibility for edge cases and learning from experience.
