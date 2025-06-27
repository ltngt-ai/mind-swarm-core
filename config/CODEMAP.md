# Configuration Directory - Code Map

## Overview
Hierarchical YAML configuration system for MindSwarm. Configurations cascade from defaults through environment-specific settings to runtime overrides.

## Structure

### config.yaml
Main configuration file with system defaults:
```yaml
server:
  host: localhost
  port: 8000
  
workspace_path: ./workspace
  
ai_providers:
  openrouter:
    default_model: openai/gpt-3.5-turbo
    base_url: https://openrouter.ai/api/v1
    
features:
  async_agents: true
  continuation_protocol: true
```

### environments/
Environment-specific overrides:
- `development.yaml` - Local development settings
- `test.yaml` - Test environment configuration  
- `production.yaml` - Production settings

### agents/
Agent prompt configurations organized by type:
- `ui.yaml`, `project_manager.yaml`, `janitor.yaml` - Specific agent prompts
- `shared/` - Reusable prompt components:
  - `agent_identity.yaml` - Core agent identity
  - `tool_usage.yaml` - Tool usage guidelines
  - `communication.yaml` - Mail protocol standards
  - `ui_protocol.yaml` - UI interaction patterns

### tools/
Tool configurations organized by category:
- `agent/` - Agent management tools (create, list, terminate)
- `communication/` - Mail system tools (send, check, reply)
- `readonly_filesystem/` - File reading tools (get_file_content, search_files)
- `write_filesystem/` - File writing tools (write_file)
- `git/` - Git operations (add, commit, diff, etc.)
- `github/` - GitHub API tools (issues, PRs)
- `analysis/` - Code analysis tools (dependencies, structure)
- Each tool has YAML with metadata and AI prompt instructions

## Configuration Loading

### Hierarchy
1. Load base `config.yaml`
2. Merge environment config (based on `MINDSWARM_ENV`)
3. Apply agent-specific settings
4. Apply runtime overrides

### Environment Selection
```bash
# Development (default)
MINDSWARM_ENV=development ./run_server.sh

# Production
MINDSWARM_ENV=production ./run_server.sh

# Test
MINDSWARM_ENV=test pytest
```

## Key Configurations

### Server Settings
- Host and port bindings
- WebSocket configuration
- CORS settings
- Logging levels

### AI Provider Settings
- Provider selection (OpenRouter, etc.)
- Model selection
- API keys (via environment variables)
- Rate limiting

### Storage Settings
- Workspace storage paths
- Database connections
- File storage limits

### Agent Settings
- Default agent templates
- Agent-specific tool sets
- Concurrency limits

## Best Practices

### Security
- Never commit secrets to config files
- Use environment variables for sensitive data
- Different keys for each environment

### Organization
- Group related settings together
- Use meaningful names
- Document non-obvious settings

### Overrides
- Minimize production overrides
- Test with production config locally
- Version control all configs