# Runtime Data Loading Framework

## Overview

The Runtime Data Loading Framework (Phase 1.4) provides the infrastructure for dynamically discovering, loading, validating, and managing runtime components from external repositories. This enables MindSwarm's core engine to remain stable while allowing agents to modify their own templates, tools, and knowledge without system restarts.

## Architecture

The framework consists of five main components:

### 1. RuntimeLoader
Discovers and loads runtime components from configured repository paths.

**Key Features:**
- Discovers components in JSON and Python formats
- Validates components during loading
- Supports multiple runtime paths
- Maintains loaded component registry

**Usage:**
```python
from mindswarm.runtime import RuntimeLoader

# Initialize with runtime paths
loader = RuntimeLoader([Path("/path/to/runtime1"), Path("/path/to/runtime2")])

# Load all components
components = loader.load_all()

# Load specific types
agents = loader.load_agents()
tools = loader.load_tools()

# Get specific component
agent = loader.get_component("agent:assistant")
```

### 2. RuntimeRegistry
Central registry for managing loaded components with dependency tracking.

**Key Features:**
- Component lifecycle management
- Dependency graph tracking
- Topological sorting for load order
- Thread-safe operations

**Usage:**
```python
from mindswarm.runtime import RuntimeRegistry

registry = RuntimeRegistry()

# Register a component
comp_id = registry.register_component(
    component_type="agent",
    component_id="assistant",
    component_data={"name": "Assistant", "config": {}},
    dependencies=["tool:file-reader", "tool:web-search"]
)

# Query components
component = registry.get_component("agent:assistant")
dependencies = registry.get_component_dependencies("agent:assistant", recursive=True)

# Get load order
order = registry.get_load_order(["agent:a", "agent:b", "tool:c"])
```

### 3. ComponentValidator
Validates runtime components against defined schemas.

**Key Features:**
- JSON Schema validation
- Type-specific validation rules
- Warning and error reporting
- Batch validation support

**Component Schemas:**
- **Agents**: id, name, description, system_prompt, tools, metadata
- **Tools**: name, description, parameters, category, implementation
- **Templates**: id, name, content, variables
- **Knowledge**: id, name, content, format, tags

**Usage:**
```python
from mindswarm.runtime import ComponentValidator

validator = ComponentValidator()

# Validate a component
result = validator.validate_component(agent_data, "agent")
if result.valid:
    print("Component is valid")
else:
    print(f"Errors: {result.errors}")
    print(f"Warnings: {result.warnings}")
```

### 4. RepositoryManager
Manages runtime repositories with Git integration.

**Key Features:**
- Repository discovery and analysis
- Git clone/pull operations
- Repository creation
- Status tracking

**Usage:**
```python
from mindswarm.runtime import RepositoryManager

manager = RepositoryManager(Path("/runtime/base"))

# Create a new repository
repo = manager.create_repository("my-agents")

# Clone from remote
repo = manager.clone_repository("https://github.com/org/agents.git")

# Update repository
success, message = manager.update_repository("my-agents")
```

### 5. ComponentDiscovery
Discovers components across runtime repositories (placeholder for Phase 3.1).

## Repository Structure

Runtime repositories follow a standard structure:

```
runtime-repository/
├── repository.json      # Repository manifest
├── agents/             # Agent definitions
│   ├── assistant.json
│   └── analyzer.json
├── tools/              # Tool implementations
│   ├── file_reader.json
│   └── web_search.py
├── templates/          # Template definitions
│   └── greeting.json
└── knowledge/          # Knowledge packs
    └── python_basics.json
```

## Component Formats

### Agent Definition (JSON)
```json
{
  "id": "assistant",
  "name": "Assistant Agent",
  "description": "General purpose assistant",
  "system_prompt": "You are a helpful assistant...",
  "tools": ["file_reader", "web_search"],
  "metadata": {
    "author": "MindSwarm Team",
    "version": "1.0.0"
  }
}
```

### Tool Definition (JSON)
```json
{
  "name": "file_reader",
  "description": "Read file contents",
  "parameters": {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "properties": {
      "path": {"type": "string"}
    },
    "required": ["path"]
  },
  "category": "filesystem",
  "implementation": "mindswarm.tools.filesystem.read_file"
}
```

### Python Tool Implementation
```python
from mindswarm.tools import BaseTool

class FileReaderTool(BaseTool):
    name = "file_reader"
    description = "Read file contents"
    
    async def execute_async(self, path: str, **kwargs):
        with open(path, 'r') as f:
            return {"content": f.read()}
```

## Integration with Core

The runtime framework integrates with MindSwarm core through:

1. **Startup Loading**: Components loaded during engine initialization
2. **Hot Reload**: File watchers trigger reload (Phase 4)
3. **Agent Tools**: Agents can modify runtime data (Phase 5)
4. **Validation**: All changes validated before applying

## Error Handling

The framework provides comprehensive error handling:

- **Validation Errors**: Schema violations, missing fields
- **Loading Errors**: File not found, invalid format
- **Dependency Errors**: Missing dependencies, circular dependencies
- **Repository Errors**: Git failures, network issues

## Testing

The framework includes comprehensive test coverage:

```bash
# Run runtime framework tests
pytest tests/test_runtime_*.py

# Test coverage
- RuntimeLoader: 86%
- RuntimeRegistry: 97%
- ComponentValidator: 90%
- RepositoryManager: 83%
```

## Future Phases

This framework sets the foundation for:

- **Phase 2**: Runtime repository structure and migration
- **Phase 3**: Dynamic loading system implementation
- **Phase 4**: Hot reload mechanisms
- **Phase 5**: Agent self-modification capabilities

## API Reference

See individual module documentation:
- `mindswarm.runtime.loader`
- `mindswarm.runtime.registry`
- `mindswarm.runtime.validator`
- `mindswarm.runtime.repository`