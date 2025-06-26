# Tools Infrastructure Code Map

## Overview
The tools module provides the core infrastructure for tool management in MindSwarm. Tools are the primary way agents interact with their environment and perform actions.

## Architecture Decisions
- **Abstract Base Class**: All tools extend BaseTool for consistent interface
- **Registry Pattern**: Centralized tool management via singleton registry
- **Context System**: Tools receive execution context without explicit parameters
- **JSON Schema**: Parameter validation using standard JSON Schema format
- **OpenAI Compatible**: Tool definitions match OpenAI function calling format

## Key Files

### base_tool.py
- `BaseTool` - Abstract base class for all tools
  - `name` - Unique identifier property
  - `description` - Human-readable description
  - `parameters_schema` - JSON Schema for parameters
  - `category` - Optional categorization
  - `execute_async()` - Main execution method
  - `validate_parameters()` - Parameter validation helper
  - `get_openai_tool_definition()` - OpenAI format export
  - Context management methods

### tool_registry.py
- `ToolRegistry` - Singleton registry for tool management
  - `register_tool()` - Add tool to registry
  - `unregister_tool()` - Remove tool from registry
  - `get_tool()` - Retrieve tool by name
  - `get_tools_by_category()` - Filter by category
  - `search_tools()` - Search by name/description
  - `get_ai_prompt_instructions()` - Generate AI instructions
  - `get_all_tool_definitions()` - Export all in OpenAI format

### tool_discovery.py (in core)
- `ToolDiscovery` - Auto-discovery of tools from directories
  - Scans tool directories by category
  - Loads tool classes dynamically
  - Creates tool sets from discovered tools

## Common Usage

### Creating a Tool
```python
from mindswarm.tools import BaseTool

class MyTool(BaseTool):
    @property
    def name(self) -> str:
        return "my_tool"
    
    @property
    def description(self) -> str:
        return "Does something useful"
    
    @property
    def parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "input": {"type": "string", "description": "Input value"}
            },
            "required": ["input"]
        }
    
    async def execute_async(self, **kwargs) -> Dict[str, Any]:
        # Validate parameters
        error = self.validate_parameters(**kwargs)
        if error:
            return {"status": "error", "message": error}
        
        # Do work
        result = process(kwargs["input"])
        
        return {"status": "success", "result": result}
```

### Registering Tools
```python
from mindswarm.tools import get_tool_registry

registry = get_tool_registry()
registry.register_tool(MyTool())
```

### Using Tools
```python
# Get a tool
tool = registry.get_tool("my_tool")

# Execute with context
tool.set_context({"agent_id": "agent123"})
result = await tool.execute_async(input="test")
```

## Tool Categories

Standard categories for organizing tools:
- `file_ops` - File system operations
- `code_execution` - Command and code execution
- `communication` - Inter-agent communication
- `analysis` - Code and project analysis
- `monitoring` - System monitoring
- `version_control` - Git operations

## Tool Context

Tools receive execution context that includes:
- Agent identity (`agent_id`, `agent_name`)
- Project context (`project_id`, `project_path`)
- User context (`user_id`, `user_email`)
- Additional metadata

## Testing

See `/tests/test_tools.py` for comprehensive tests covering:
- Tool implementation
- Parameter validation
- Registry operations
- Context handling
- AI instruction generation