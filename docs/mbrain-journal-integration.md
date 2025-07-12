# M-Brain Enhanced Journal Integration Guide

This guide explains how to integrate the enhanced journal system with existing M-brain agents to get comprehensive structured logging with the new journal viewer.

## Overview

The enhanced journal system provides:
- Structured capture of ALL narrative log data
- JSON-based storage for easy parsing
- Real-time viewing with the journal viewer web UI
- Detailed tracking of LLM calls, memory states, tool executions, and more

## Quick Start

### 1. Update Your M-Brain Agent

Replace the standard narrative logger with the enhanced version:

```python
from mind_swarm.agent.mbrain.journal_integration import create_mbrain_logger

# In your M-brain agent initialization
logger = create_mbrain_logger(
    project_id=self.project_id,
    agent_id=self.agent_id,
    agent_email=self.agent_email,
    agent_type=self.agent_type
)
```

### 2. Use the Logger

The enhanced logger maintains backward compatibility while adding journal entries:

```python
# These work as before, but also create journal entries
logger.log_brain_activation("research_brain", "Starting research phase")
logger.log_llm_call(
    brain_name="research_brain",
    model="claude-3",
    module_context="mind_swarm.agent.research",
    prompt="Analyze this data...",
    response="Based on the analysis...",
    tokens_used={"prompt": 100, "completion": 200, "total": 300}
)
logger.log_memory_state("research_brain", "working", memory_data)
```

### 3. View the Journals

Start the journal viewer:

```bash
cd journal-viewer
./start.sh
```

Navigate to http://localhost:3000 to browse journals.

## Enhanced Logging Methods

### LLM Calls

Capture complete LLM interactions:

```python
logger.log_llm_call(
    brain_name="analysis_brain",
    model="claude-3-opus",
    module_context="mind_swarm.tools.analyze",
    prompt="Your prompt here",
    response="Model response",
    temperature=0.7,
    max_tokens=2000,
    tokens_used={"prompt": 150, "completion": 350, "total": 500},
    duration_ms=1234
)
```

### Memory Snapshots

Track memory state changes:

```python
memory_data = {
    "total_tokens": 1500,
    "entries": [
        {
            "type": "observation",
            "content": "User requested analysis",
            "tokens": 50,
            "priority": 0.9
        }
    ],
    "curation_applied": True,
    "curation_summary": "Removed 3 low-priority entries"
}
logger.log_memory_state("research_brain", "working", memory_data)
```

### Agent Thoughts

Record internal reasoning:

```python
logger.log_agent_thought(
    brain_name="planning_brain",
    thought_type="reasoning",
    content="Need to gather more data before proceeding",
    context={"current_task": "data_analysis"}
)
```

### Tool Execution

Track tool usage:

```python
logger.log_tool_execution(
    brain_name="execution_brain",
    tool_name="web_search",
    arguments={"query": "latest AI research"},
    result={"found": 10, "relevant": 3},
    success=True,
    duration_ms=2500
)
```

## Journal File Structure

Journals are stored in `~/.mind-swarm/journals/` with the format:
- `{project_id}_{agent_id}_{timestamp}.journal` - Main journal file
- `{project_id}_{agent_id}_{timestamp}.summary.json` - Execution summary

Each journal entry is a JSON line with:
```json
{
  "timestamp": "2024-01-15T10:30:45.123Z",
  "entry_type": "llm_call",
  "brain_name": "research_brain",
  "model": "claude-3",
  "module_context": "mind_swarm.agent.research",
  "prompt": "...",
  "response": "...",
  "tokens_used": {"prompt": 100, "completion": 200, "total": 300}
}
```

## Migration Guide

### From Standard MBrainNarrativeLogger

1. Import the enhanced logger:
```python
# Old
from mind_swarm.agent.mbrain.mbrain_narrative_logger import MBrainNarrativeLogger

# New
from mind_swarm.agent.mbrain.journal_integration import create_mbrain_logger
```

2. Update initialization:
```python
# Old
logger = MBrainNarrativeLogger(agent_id=self.agent_id)

# New
logger = create_mbrain_logger(
    project_id=self.project_id,
    agent_id=self.agent_id,
    agent_email=self.agent_email,
    agent_type=self.agent_type
)
```

3. All existing logging calls continue to work unchanged.

### From Basic MBrainJournal

If using the basic journal directly, switch to the enhanced logger which includes both narrative and journal functionality.

## Best Practices

### 1. Log Context
Always include relevant context in your logging calls:

```python
logger.log_brain_activation(
    "research_brain",
    "Starting research phase",
    context={
        "task_id": task.id,
        "previous_brain": "planning_brain",
        "research_topic": topic
    }
)
```

### 2. Track Token Usage
For LLM calls, always track token usage:

```python
tokens = response.usage.dict()  # From API response
logger.log_llm_call(
    brain_name=current_brain,
    model=model_name,
    module_context=self.__module__,
    prompt=prompt,
    response=response.content,
    tokens_used=tokens
)
```

### 3. Memory Snapshots
Take memory snapshots at key decision points:

```python
# Before curation
logger.log_memory_state(brain, "working", {
    "total_tokens": memory.total_tokens,
    "entries": memory.to_list(),
    "curation_applied": False
})

# After curation
logger.log_memory_state(brain, "working", {
    "total_tokens": memory.total_tokens,
    "entries": memory.to_list(),
    "curation_applied": True,
    "curation_summary": f"Reduced from {before} to {after} entries"
})
```

### 4. Error Handling
Log errors with full context:

```python
try:
    result = await tool.execute(args)
    logger.log_tool_execution(
        brain, tool_name, args, result, success=True
    )
except Exception as e:
    logger.enhanced_journal.error_occurred(
        brain_name=brain,
        error_type=type(e).__name__,
        error_message=str(e),
        stack_trace=traceback.format_exc(),
        recovery_action="Retrying with modified parameters"
    )
```

## Performance Considerations

1. **File I/O**: Each journal entry is written immediately. For high-frequency logging, consider batching.

2. **Memory Usage**: The enhanced logger keeps some state in memory. For long-running agents, the base journal handles this efficiently.

3. **Viewer Performance**: The viewer loads entire journal files. Very large sessions (>10k entries) may need pagination.

## Troubleshooting

### Journals Not Appearing
- Check journal directory: `~/.mind-swarm/journals/`
- Ensure `logger.close()` is called or agent shuts down properly
- Verify write permissions on journal directory

### Missing Data in Viewer
- Ensure using enhanced logger, not basic journal
- Check journal file is valid JSON lines format
- Look for errors in browser console

### Real-time Updates Not Working
- Verify WebSocket connection in browser network tab
- Check backend server is running on correct port
- Ensure no proxy/firewall blocking WebSocket
