# Context Management Integration Plan

## Overview
This document outlines the plan to integrate and complete the context management strategies for Mind-Swarm agents.

## Current Implementation Status

### Working Strategies
- **entries**: Max message count with hard reset
- **timed**: Max age with hard reset

### Missing Strategies
- **automatic**: Auto-compact/synopsis when context gets full
- **tokens**: Manage by token count
- **adaptive**: Dynamic management based on agent needs
- **manual**: Agent self-manages with tools

## Proposed Architecture

### 1. Strategy Interface
Create a common interface for all context management strategies:

```python
class ContextManagementStrategy(Protocol):
    """Protocol for context management strategies."""

    async def should_manage(self, context: AgentContext) -> tuple[bool, str]:
        """Check if context needs management."""
        ...

    async def manage_context(self, context: AgentContext) -> None:
        """Perform context management (compact, reset, etc.)."""
        ...
```

### 2. Strategy Implementations

#### Automatic Strategy
- Monitor context size using `ContextSizeManager`
- When approaching limits (e.g., 80% full):
  1. Generate synopsis of older messages
  2. Replace old messages with synopsis
  3. Keep recent messages intact
- Requires: Synopsis generation capability

#### Tokens Strategy
- Use existing `ContextSizeManager` for token counting
- Set max_tokens parameter instead of max_entries
- Similar reset behavior but based on estimated tokens

#### Adaptive Strategy
- Combine multiple signals:
  - Token usage
  - Message count
  - Time since last important message
  - Agent activity patterns
- Dynamically adjust thresholds based on agent performance

#### Manual Strategy
- No automatic management
- Provide tools for agents:
  - `compact_context`: Generate synopsis of messages
  - `clear_old_messages`: Remove messages older than N
  - `get_context_stats`: See current usage
  - `export_context`: Save context for later

### 3. Synopsis Generation
Key capability needed for intelligent context management:

```python
class ContextSummarizer:
    """Generate summaries of conversation segments."""

    async def summarize_messages(
        self,
        messages: list[Message],
        max_tokens: int = 500
    ) -> str:
        """Create concise summary of messages."""
        # Use AI to generate summary
        # Include key decisions, actions, outcomes
        # Preserve important context
```

### 4. Integration Points

#### In lifecycle.py
Refactor `check_context_policy()` to use strategy pattern:

```python
async def check_context_policy(session: AgentSession) -> None:
    """Check and apply context management strategy."""
    strategy = get_context_strategy(session.context)
    should_manage, reason = await strategy.should_manage(session.context)

    if should_manage:
        await strategy.manage_context(session.context)
        # Log to narrative
```

#### In agent_context.py
Add methods for synopsis storage:

```python
class AgentContext:
    def add_synopsis(self, synopsis: str, replaced_messages: list[str]) -> None:
        """Add a synopsis that replaces older messages."""
        ...

    def get_synopses(self) -> list[Synopsis]:
        """Get all stored synopses."""
        ...
```

### 5. Configuration Schema Updates

Update schema.yaml to include all strategies:

```yaml
context_management:
  strategy:
    enum: ["automatic", "entries", "timed", "tokens", "adaptive", "manual"]
  parameters:
    # Strategy-specific parameters
    max_entries: integer
    max_tokens: integer
    max_age: string  # Duration like "2h", "1d"
    synopsis_threshold: number  # 0.0-1.0 for automatic
    adaptive_config: object  # For adaptive strategy
```

### 6. Tools for Manual Management

Create new tools in `mind-swarm-runtime/tools/context/`:

- `compact_context.yaml`: Generate and apply synopsis
- `clear_old_messages.yaml`: Remove old messages
- `get_context_stats.yaml`: Show usage statistics
- `export_context.yaml`: Export conversation history

## Implementation Priority

1. **Phase 1**: Wire up existing `ContextSizeManager` for tokens strategy
2. **Phase 2**: Implement synopsis generation capability
3. **Phase 3**: Implement automatic strategy with compaction
4. **Phase 4**: Add manual management tools
5. **Phase 5**: Design and implement adaptive strategy

## Testing Strategy

1. Unit tests for each strategy implementation
2. Integration tests with different agent types
3. Performance tests for synopsis generation
4. End-to-end tests with project council scenarios

## Risks and Mitigations

1. **Synopsis Quality**: AI-generated summaries might lose important details
   - Mitigation: Allow agents to mark "important" messages that shouldn't be summarized

2. **Performance Impact**: Synopsis generation adds latency
   - Mitigation: Async generation, caching, batch processing

3. **Strategy Conflicts**: Different strategies might not play well together
   - Mitigation: Clear precedence rules, validation

## Next Steps

1. Create strategy interface and base classes
2. Implement tokens strategy using existing ContextSizeManager
3. Design synopsis generation approach
4. Update lifecycle.py to use strategy pattern
