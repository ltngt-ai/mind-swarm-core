# Tool Configuration System

This directory contains YAML configuration files for MindSwarm tools, enabling hot-reloadable tool metadata and AI prompt instructions.

## Overview

Tools can now have their descriptive metadata (description, category, AI prompts) defined in YAML files that can be hot-reloaded during development. This allows you to modify how tools are presented to AI agents without restarting the server.

## File Structure

```
config/tools/
├── README.md (this file)
├── readonly_filesystem/
│   ├── read_file.yaml
│   ├── list_directory.yaml
│   ├── find_pattern.yaml
│   └── ...
├── write_filesystem/
│   └── write_file.yaml
├── communication/
│   ├── send_mail.yaml
│   ├── check_mail.yaml
│   └── reply_mail.yaml
└── ... (subdirectories matching Python module structure)
```

The YAML files are organized in subdirectories that match the Python module structure. For example:
- Python: `mindswarm.tools.readonly_filesystem.read_file`
- YAML: `config/tools/readonly_filesystem/read_file.yaml`

## YAML Format

Each tool configuration file should follow this structure:

```yaml
# Tool metadata
name: tool_name                    # Must match the tool's Python name
description: Brief description     # What the tool does
category: Category Name           # e.g., "File System", "Communication"

# AI prompt instructions
ai_prompt: |
  Detailed instructions for AI agents on how to use this tool.
  Include parameter descriptions and examples.
  
  Parameters:
  - param1 (type): Description
  - param2 (type): Description
  
  Example usage:
  <tool_code>
  tool_name(param1="value", param2=123)
  </tool_code>

# Optional: Examples for specific use cases
examples:
  - description: Example 1 description
    code: tool_name(param1="example")
  - description: Example 2 description
    code: tool_name(param1="other", param2=456)
```

## Hot Reload Support

When running in development mode (`MINDSWARM_ENV=development`):

1. Changes to YAML files are detected automatically
2. Tool metadata is updated without server restart
3. AI agents receive updated prompts immediately
4. Changes are logged in the server logs

## Migration Guide

To migrate an existing tool to use YAML configuration:

1. Create a YAML file named `{tool_name}.yaml` in this directory
2. Copy the tool's metadata from Python to YAML
3. Update the tool class to inherit from both `BaseTool` and `YamlToolMixin`
4. Implement fallback methods for when YAML is not available

Example migration:

```python
from mindswarm.tools.base_tool import BaseTool
from mindswarm.tools.yaml_tool_mixin import YamlToolMixin

class MyTool(YamlToolMixin, BaseTool):
    def __init__(self):
        super().__init__()
        
    # Keep name and parameters_schema in Python
    @property
    def name(self) -> str:
        return 'my_tool'
    
    # Provide fallbacks for YAML properties
    def _get_hardcoded_description(self) -> str:
        return 'Fallback description'
        
    def _get_hardcoded_ai_prompt(self) -> str:
        return 'Fallback AI prompt instructions'
```

## Best Practices

1. **Keep logic in Python**: Only metadata and prompts go in YAML
2. **Maintain fallbacks**: Always implement hardcoded fallbacks
3. **Test both modes**: Ensure tools work with and without YAML
4. **Version control**: Commit both Python and YAML files together
5. **Clear examples**: Provide concrete usage examples in ai_prompt
6. **Category organization**: Tools are organized by category directories

## Debugging

To see hot-reload activity:
```bash
./scripts/logview --logger prompt_watcher --follow
```

To verify a tool is using YAML configuration, check for log messages like:
```
🔥 Tool {tool_name} registered for YAML hot-reload
✅ Reloaded tool config: {tool_name}
```