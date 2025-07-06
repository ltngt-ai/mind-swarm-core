# Context Management: Agent-First Approach

## Overview
Instead of implementing algorithmic context compaction, we leverage Mind-Swarm's agent-first architecture by creating a specialized **Context Manager Agent** that handles synopsis generation for other agents.

## Design Concept

### Context Manager Agent
- **Type**: `context_manager`
- **Location**: System project (always available)
- **Model**: High-context model (Gemini 1.5 Pro, Claude 3 Opus, GPT-4 Turbo)
- **Purpose**: Generate summaries and manage context for other agents

### How It Works

1. **Agent approaches context limit**:
   ```
   Agent A detects 80% context full
   → Sends mail to context_manager@system
   → Includes agent_id and context request
   ```

2. **Context Manager responds**:
   ```
   Reads Agent A's full context
   → Generates intelligent summary
   → Writes synopsis back to Agent A
   → Agent A continues with compacted context
   ```

### Required Tools

#### For Regular Agents
- `request_context_summary`: Send mail requesting context management

#### For Context Manager Agent
- `read_agent_context`: Read another agent's full context
- `write_agent_synopsis`: Write synopsis to another agent's context
- `get_agent_context_stats`: Check another agent's context usage

### Example Flow

```yaml
# Regular agent (e.g., code_engineer) approaching limit
- Agent detects high context usage
- Sends mail:
  To: context_manager@system
  Subject: Context summary needed
  Body: Agent code_engineer@project needs context summary. Currently at 85% capacity.

# Context Manager agent receives mail
- Reads the requesting agent's context
- Analyzes conversation history
- Identifies key decisions, actions, outcomes
- Generates concise summary preserving important facts
- Writes synopsis back to requesting agent

# Original agent continues
- Receives notification of context update
- Continues operation with compacted context
```

## Implementation Steps

### Phase 1: Create Context Manager Agent Type
```yaml
# mind-swarm-runtime/agent_types/context_manager.yaml
agent_type: context_manager
description: Manages context and generates summaries for other agents
static_template: agent_types/context_manager.j2
starter_pack: context-manager-starter
tool_sets:
  - communication
  - context_management  # New tool set
ai_config:
  model: google/gemini-2.0-flash-exp-001  # 1M context
  temperature: 0.3  # More deterministic for summaries
context_management:
  strategy: tokens
  parameters:
    max_tokens: 900000  # Leave headroom
tags:
  - system
  - context_manager
```

### Phase 2: Create Context Management Tools

```yaml
# tools/context_management/read_agent_context.yaml
name: read_agent_context
description: Read another agent's full conversation context
parameters:
  agent_id:
    type: string
    required: true
  project_id:
    type: string
    required: true
  include_system:
    type: boolean
    default: false
    description: Include system messages in context
```

```yaml
# tools/context_management/write_agent_synopsis.yaml
name: write_agent_synopsis
description: Write a synopsis to another agent's context
parameters:
  agent_id:
    type: string
    required: true
  project_id:
    type: string
    required: true
  synopsis:
    type: string
    required: true
    description: The summary to add
  messages_to_remove:
    type: array
    items:
      type: string
    description: Message IDs that are summarized
```

### Phase 3: Modify Lifecycle Context Check

```python
# In lifecycle.py check_context_policy()
async def check_context_policy(session: AgentSession) -> None:
    # ... existing checks ...

    # Check if approaching limit (80% threshold)
    if should_request_summary(context, strategy, params):
        # Send mail to context manager
        await send_context_summary_request(
            agent_id=session.agent_id,
            project_id=session.project_id,
            usage_info=get_context_usage(context)
        )
        # Continue execution - summary will be async
```

## Advantages of Agent-First Approach

1. **No Algorithm Needed**: The AI agent handles summary generation naturally
2. **Flexible**: Easy to improve by updating the context manager's prompt
3. **Scalable**: Can handle multiple agents concurrently
4. **Intelligent**: Leverages LLM understanding of importance and relevance
5. **Auditable**: All summaries go through mail system
6. **Testable**: Can test context manager like any other agent

## Migration Path

1. **Start Simple**:
   - Create basic context_manager agent
   - Test with one agent type (e.g., ui_agent)
   - Monitor summary quality

2. **Gradual Rollout**:
   - Add context summary requests to more agent types
   - Tune thresholds based on usage
   - Collect feedback through logs

3. **Enhancement**:
   - Add importance detection
   - Implement different summary strategies
   - Add context analytics

## Alternative Approaches

### Distributed Context Management
Instead of one context manager, each project could have its own:
- `context_manager@project` handles all agents in that project
- Better locality and project-specific knowledge
- Reduces system-wide bottleneck

### Self-Summary Pattern
Agents could summarize their own context:
- Add `summarize_my_context` tool
- Agent calls it when approaching limit
- Requires agents to have good context windows

## Next Steps

1. Create `context_manager` agent type definition
2. Implement context management tools
3. Add context summary request logic to lifecycle
4. Create knowledge pack for context management
5. Test with high-volume agents first
