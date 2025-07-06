# Context Management Strategies Overview

## Available Strategies

### 1. **entries** (Implemented ✓)
Simple message count limit with hard reset.

```yaml
context_management:
  strategy: entries
  parameters:
    max_entries: 20  # Reset after 20 messages
```

**Use for**: Simple agents that don't need history
- ui_agent (5 messages)
- code_engineer (20 messages)
- task_assistant (20 messages)

### 2. **timed** (Implemented ✓)
Age-based reset - forgets context after a time period.

```yaml
context_management:
  strategy: timed
  parameters:
    max_age: "2h"  # Reset after 2 hours
    # Formats: "5m" (minutes), "2h" (hours), "1d" (days)
```

**Use for**: Temporary or session-based agents
- Session handlers
- Temporary workers
- Time-boxed tasks

### 3. **tokens** (Implemented ✓)
Token count limit with hard reset.

```yaml
context_management:
  strategy: tokens
  parameters:
    max_tokens: 50000  # Reset at token limit
```

**Use for**: Agents with specific token budgets
- When you know the exact model limits
- For cost control
- When context size matters more than message count

### 4. **automatic** (Implemented ✓)
Smart compaction via context_manager agent.

```yaml
context_management:
  strategy: automatic
  parameters:
    compact_at: 0.8      # Request compaction at 80%
    preserve_recent: 10  # Keep last 10 messages
```

**Use for**: Agents that need to preserve context
- Long-running agents
- Agents handling complex tasks
- When history matters but space is limited

**How it works**:
- Core monitors context usage
- At threshold, sends mail to context_manager@system
- Context manager reads, summarizes, and writes back
- Agent continues with compacted context

### 5. **manual** (Implemented ✓)
Agent manages its own context.

```yaml
context_management:
  strategy: manual
  parameters:
    # No automatic actions - agent decides everything
```

**Use for**: Sophisticated agents
- project_minister (complex decision making)
- Long-running research agents
- Agents that know when context shifts

**How it works**:
- Agent sees context usage in dynamic prompt
- Agent decides when to act
- Uses tools:
  - `request_context_summary` - Ask context_manager for help
  - `clear_old_messages` - Remove old messages by age

**Example**: Agent sees "Context: 7,234/10,000 tokens (72.3%)" and decides to request summary after completing current task

### 6. **adaptive** (Not Implemented)
Dynamic management based on agent behavior.

```yaml
context_management:
  strategy: adaptive
  parameters:
    base_strategy: "entries"
    adapt_based_on: ["task_complexity", "conversation_depth"]
```

**Currently used by**: project_minister, archivist (falls back to no management)

## Strategy Selection Guide

```
Simple agent with fixed workflow?
├─ Yes → entries (message count)
├─ No → Time-bounded tasks?
│   ├─ Yes → timed (age-based)
│   └─ No → Need to preserve context?
│       ├─ No → tokens (hard limit)
│       └─ Yes → Agent can self-manage?
│           ├─ Yes → manual
│           └─ No → automatic
```

## Current Usage

Most agents use `entries`:
- ui_agent: 5 messages (very short context)
- Most task agents: 20 messages
- project_scribe: 50 messages (needs more history)
- root: 999999 messages (never resets)

Several specify `adaptive` but fall back to no management since it's not implemented.
