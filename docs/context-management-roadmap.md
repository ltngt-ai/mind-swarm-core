# Context Management Implementation Roadmap

## Current Architecture Overview

The context management system lives in `mind_swarm/agent/memory/` and consists of:

### Core Components
1. **UnifiedContext** (`unified_context.py`) - The main context dataclass that combines:
   - Messages/conversation history
   - Dynamic content providers
   - File tracking
   - Metadata storage
   - Permissions and resource limits

2. **AgentContext** (`agent_context.py`) - Legacy context provider being migrated to UnifiedContext

3. **ContextSizeManager** (`context_size_manager.py`) - Token estimation and size tracking

4. **Policies** (`policies.py`) - Context management policies with max_age, max_messages, etc.

5. **Lifecycle Integration** (`agent/lifecycle.py`) - Where context policies are checked and applied

### Current Implementation Status

#### Working:
- **entries strategy**: Simple message count limit with hard reset
- **timed strategy**: Age-based reset with duration parsing ("2h", "1d", etc.)
- Basic policy checking in lifecycle
- Token estimation in ContextSizeManager

#### Missing:
- **automatic strategy**: Smart compaction when approaching limits
- **tokens strategy**: Token-based limits (ContextSizeManager exists but not wired)
- **adaptive strategy**: Dynamic management based on agent behavior
- **manual strategy**: Agent self-management with tools
- **Synopsis/compaction**: No summary generation, only hard resets

## Implementation Phases

### Phase 1: Wire Token Strategy (Quick Win)
**Goal**: Connect existing ContextSizeManager to lifecycle checks

```python
# In lifecycle.py check_context_policy()
elif strategy == "tokens":
    max_tokens = params.get("max_tokens")
    if max_tokens:
        size_manager = get_context_size_manager()
        size_info = size_manager.get_context_size_info(
            context,
            session.agent.config.model_name
        )
        if size_info.estimated_tokens > max_tokens:
            should_reset = True
            reason = f"Token limit exceeded ({size_info.estimated_tokens} > {max_tokens})"
```

**Tasks**:
1. Add tokens strategy to lifecycle.py
2. Update schema to include max_tokens parameter
3. Test with different models
4. Add to some agent types (e.g., ui_agent with 4000 tokens)

### Phase 2: Context Compaction Infrastructure
**Goal**: Build foundation for intelligent context management

**New Components**:
1. **ContextCompactor** class in `memory/compactor.py`:
   ```python
   class ContextCompactor:
       async def compact_messages(
           self,
           messages: list[Message],
           target_tokens: int,
           preserve_recent: int = 5
       ) -> tuple[list[Message], list[Synopsis]]:
           """Compact messages into synopsis + recent messages"""
   ```

2. **Synopsis** dataclass in `memory/synopsis.py`:
   ```python
   @dataclass
   class Synopsis:
       summary: str
       message_ids: list[str]  # Original messages summarized
       created_at: datetime
       token_count: int
       importance_preserved: list[str]  # Key facts preserved
   ```

3. **Update UnifiedContext** to store synopses:
   ```python
   @dataclass
   class UnifiedContext:
       # ... existing fields ...
       synopses: list[Synopsis] = field(default_factory=list)
   ```

### Phase 3: Automatic Strategy Implementation
**Goal**: Smart context management that preserves important information

**Components**:
1. **AutomaticContextManager** in `memory/strategies/automatic.py`:
   - Monitor context size continuously
   - Trigger compaction at 80% threshold
   - Use AI to generate summaries
   - Preserve recent messages and important facts

2. **Integration Points**:
   - Hook into message addition to check thresholds
   - Background task for periodic compaction
   - Narrative logging of compaction events

### Phase 4: Manual Management Tools
**Goal**: Give agents control over their own context

**New Tools** in `mind-swarm-runtime/tools/context/`:
1. **compact_my_context.yaml**:
   ```yaml
   name: compact_my_context
   description: Compact older messages into a summary
   parameters:
     preserve_recent:
       type: integer
       default: 10
       description: Number of recent messages to keep
   ```

2. **clear_old_messages.yaml**:
   ```yaml
   name: clear_old_messages
   description: Remove messages older than specified time
   parameters:
     older_than:
       type: string
       description: Duration like "1h" or "2d"
   ```

3. **get_my_context_stats.yaml**:
   ```yaml
   name: get_my_context_stats
   description: Get current context usage statistics
   ```

### Phase 5: Adaptive Strategy
**Goal**: Intelligent context management that learns from agent behavior

**Design Considerations**:
- Track message importance based on agent responses
- Adjust thresholds based on task complexity
- Learn optimal context size for different operations
- Coordinate with other agents' context needs

## Technical Considerations

### Synopsis Generation
- Use fast, efficient models for summarization
- Include key decisions, actions, and outcomes
- Preserve entity references and relationships
- Mark "important" messages that shouldn't be summarized

### Performance
- Async synopsis generation to avoid blocking
- Cache summaries for reuse
- Batch processing for efficiency
- Background tasks for non-critical compaction

### Migration Path
1. Keep existing strategies working
2. Add new strategies incrementally
3. Test thoroughly with different agent types
4. Gradual rollout starting with low-risk agents

## Success Metrics
- Context resets reduced by 50%
- Agent performance maintained with smaller contexts
- Synopsis quality (human evaluation)
- Token usage optimization
- Agent satisfaction (fewer context-related failures)

## Next Steps
1. Create GitHub issues for each phase
2. Start with Phase 1 (token strategy) as quick win
3. Design synopsis generation approach
4. Build compaction infrastructure
5. Implement automatic strategy with careful testing
