# Schemas Code Map

## Overview
The schemas module provides core data models for MindSwarm. These schemas define the structure of data used throughout the system while maintaining flexibility for runtime extensions.

## Architecture Decisions
- **Minimal Core Schemas**: Only essential schemas in core, runtime adds domain-specific ones
- **BaseSchema Abstract Class**: Common interface for serialization/deserialization
- **Dataclass-Based**: Using Python dataclasses for simplicity and type hints
- **JSON Serialization**: Built-in support for JSON conversion with datetime handling
- **Flexible Metadata**: All schemas include metadata dict for extensibility

## Key Files

### base.py
- `BaseSchema` - Abstract base class for all schemas
  - `to_dict()` - Convert to dictionary representation
  - `from_dict()` - Create from dictionary (class method)
  - `to_json_dict()` - JSON-safe dictionary conversion
  - Automatic datetime serialization

### session.py
- `Session` - User session model
  - Core identification (session_id, user_id, username)
  - Authentication tokens and expiry
  - Context tracking (current project)
  - Activity timestamps
  - `is_valid()` - Check session validity
  - `update_activity()` - Update last activity time

### task.py
- `Task` - Minimal task representation
  - Core fields (id, project_id, name, description)
  - Assignment tracking (assigned_to agent)
  - Status management (pending, in_progress, completed, failed)
  - Timestamps (created, updated, completed)
  - `update_status()` - Update status with timestamp handling
  - Property methods for state checks

## Common Patterns

### Creating Schemas
```python
from mindswarm.schemas import Task

task = Task(
    id="task123",
    project_id="project123",
    name="Implement feature",
    description="Add new functionality"
)
```

### Serialization
```python
# To dictionary
data = task.to_dict()

# To JSON-safe dictionary
json_data = task.to_json_dict()

# From dictionary
loaded_task = Task.from_dict(data)
```

### Extending with Metadata
```python
task.metadata["priority"] = "high"
task.metadata["tags"] = ["feature", "backend"]
```

## Design Principles

1. **Keep It Simple**: Core schemas are minimal, complexity lives in runtime
2. **Type Safety**: Use type hints and dataclasses for clarity
3. **Immutable IDs**: Core identification fields shouldn't change
4. **Flexible Metadata**: Use metadata dict for runtime-specific data
5. **JSON Compatible**: All schemas must serialize to/from JSON cleanly

## Adding New Schemas

When adding a new schema:
1. Extend `BaseSchema`
2. Use `@dataclass` decorator
3. Implement `to_dict()` and `from_dict()`
4. Include metadata field for flexibility
5. Add appropriate timestamps
6. Create tests in `/tests/test_schemas.py`

## Testing

See `/tests/test_schemas.py` for comprehensive tests covering:
- Schema creation and properties
- Serialization/deserialization
- Timestamp handling
- Metadata flexibility
- State management methods
