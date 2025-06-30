# Core Infrastructure Code Map

## Overview
The core module provides fundamental infrastructure for the MindSwarm engine, including the communication system, comprehensive logging capabilities, and exception hierarchy.

## Key Files

### Communication System
- `communication/` - RFC2822-compliant mail system for agent communication
  - See `/src/mindswarm/core/communication/CODEMAP.md` for details

### Logging Infrastructure
- `logging.py` - Comprehensive logging system with three layers:
  - **Basic Logging**: Simple structured logging with contextual information
  - **Enhanced Logging**: Multi-file logging, component separation, operation tracking
  - **Narrative Logging**: Human-readable agent activity logs (most important!)

### Exception Hierarchy
- `exceptions.py` - Core exception classes for error handling
  - `MindSwarmError` - Base exception
  - `ConfigurationError` - Configuration issues
  - `ValidationError` - Data validation failures
  - `ComponentError` - Component operation failures
  - `CommunicationError` - Mail/messaging errors
  - `StorageError` - Persistence failures
  - `AuthenticationError` - Auth failures
  - `AuthorizationError` - Permission denied

## Logging System Details

### Three Layers of Logging

1. **Basic Logging** (`setup_logging`, `get_logger`)
   - Structured logging with JSON or console output
   - Component-specific loggers with context
   - Operation tracking with timing

2. **Enhanced Logging** (structured messages, multi-file)
   - `LogMessage` and `EnhancedLogMessage` for rich context
   - File separation by component (server, agent, tool, debug)
   - Port isolation for multiple instances
   - Performance metrics and correlation IDs

3. **Narrative Logging** (`AgentNarrativeLogger`) - **MOST IMPORTANT**
   - Human-readable logs showing what agents think and do
   - Separate `.narrative.log` file per agent
   - Tracks agent thoughts, mail, tool use, state changes
   - Essential for understanding agent behavior

### Common Usage

```python
from mindswarm.core import get_logger, get_narrative_logger

# Structured logging for system events
logger = get_logger(__name__)
logger.info("System event", component="server")

# Narrative logging for agent activity
narrator = get_narrative_logger()
narrator.log_agent_thinking("agent-99", "I need to analyze this file...")
narrator.log_tool_use("agent-99", "read_file", "checking config", {"path": "config.yml"})
narrator.log_agent_monologue("agent-99", "The config shows debug mode is enabled")
```

### Log File Organization

```
logs/
├── mindswarm_server_20240115_120000.log    # Server operations
├── mindswarm_agent_20240115_120000.log     # Agent system events
├── mindswarm_tool_20240115_120000.log      # Tool executions
├── mindswarm_debug_20240115_120000.log     # Everything (debug)
└── agents/                                  # Narrative logs
    ├── agent_project-manager_20240115_120000.narrative.log
    └── agent_file-editor_20240115_120000.narrative.log
```

### Narrative Log Format

```
=== Agent Narrative Log ===
Agent: project-manager
Session: 20240115_120000
========================================

[12:05]
💡 I'm awake! You have mail

📬 Received mail from user@external.local.mindswarm.ltngt.ai
   Subject: Create new project
   "Please create a Python project called 'hello-world'"

🤔 I need to create a new project structure...

🛠️ Creating directory 'hello-world'
   ✓ Result: Directory created

💭 Project created successfully. I should notify the user.

🛠️ Sending mail to 'user@external.local.mindswarm.ltngt.ai'
   Subject: Project created
   ✓ Result: Mail sent

😴 Going to sleep. Task completed
```

## Architecture Principles

1. **Separation of Concerns**: Each logging layer serves a different purpose
2. **Agent-First**: Narrative logging focuses on agent perspective
3. **Structured Data**: All logs can be JSON formatted for analysis
4. **Performance Aware**: Operation timing and metrics tracking
5. **Debug Friendly**: Multiple verbosity levels and component filtering

## Migration Notes

This module consolidates logging from mindswarm-core-private:
- ✅ Basic structured logging
- ✅ Enhanced logging with file separation
- ✅ Agent narrative logger (critical feature)
- ✅ Component-specific loggers
- ✅ Operation tracking
