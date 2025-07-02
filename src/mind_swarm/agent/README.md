# Core Agent Components

This directory contains the fundamental agent components that define what an agent is and how it operates, independent of service-layer management concerns.

## Structure

- **agent.py** - The core Agent class that represents a self-contained intelligent entity
- **config.py** - AgentConfig class that defines agent configuration
- **agent_session.py** - AgentSession and AgentState for tracking agent runtime state
- **template_engine.py** - Template engine for dynamic prompt generation

## Design Principles

1. **Self-Contained** - Agents manage their own:
   - Prompt loading and hot reload
   - Knowledge pack integration
   - Tool filtering
   - Narrative logging
   - State transitions

2. **Service Independence** - These core components don't depend on service layer code
   - Services use agents, not the other way around
   - Agent manager orchestrates but doesn't define what an agent is

3. **Agent-First Architecture** - Agents are autonomous entities that:
   - Load their own prompts
   - Handle their own hot reload events
   - Log their own narrative events
   - Manage their own context

## Usage

```python
from mind_swarm.core.agent import Agent, AgentConfig, AgentSession, AgentState

# The agent is created by services but operates independently
agent = Agent(config, context, ai_loop, agent_info, runtime_paths)

# Agent manages its own lifecycle
await agent.initialize_prompt()
agent.register_hot_reload(hot_reloader)
```
